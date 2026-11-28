# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""(last review id, review count): the stamp the history stores and caches of the charts compare to
know whether reviews were added or deleted since they were read.

The count reads the whole review history (an index scan): each store and cache asked it again, a
dozen times when Deep Dive or the pinned widgets load. It is now read once and kept until the
collection changes (an operation such as an answer or an undo, a sync, another collection), and at
most _TTL seconds, for the changes made without an operation (another add-on, Check Database)."""

import threading
import time

from aqt import mw

_TTL = 2.0
_LOCK = threading.Lock()
_KEPT = {}  # {"col": id of the collection, "at": time.monotonic(), "stamp": (max id, count)}
_CARDS_KEPT = {}  # {"col": id(col), "at": time.monotonic(), "stamp": (count, sum_did, sum_odid)}
_GEN = [0]  # bumped by each change: a stamp read across a change is not kept
_HOOKED = [False]


def drop(*_args, **_kwargs):
    """Forgets the stamp kept (an Anki hook: any arguments)."""
    with _LOCK:
        _KEPT.clear()
        _CARDS_KEPT.clear()
        _GEN[0] += 1


def _hook():
    with _LOCK:
        if _HOOKED[0]:
            return
        _HOOKED[0] = True
    try:
        from aqt import gui_hooks

        for name in ("operation_did_execute", "reviewer_did_answer_card", "sync_did_finish", "collection_did_load"):
            hook = getattr(gui_hooks, name, None)
            if hook is not None:
                hook.append(drop)
    except Exception:
        from ..logger import log_swallowed

        log_swallowed()


def revlog_stamp():
    """(the last review id, the number of reviews), 0 for none. Raises as the query would (no collection)."""
    _hook()
    col = id(mw.col)
    with _LOCK:
        kept, gen = dict(_KEPT), _GEN[0]
    now = time.monotonic()
    if kept.get("col") == col and now - kept["at"] < _TTL:
        return kept["stamp"]
    row = mw.col.db.first("SELECT max(id), count() FROM revlog") or (None, 0)
    stamp = (int(row[0] or 0), int(row[1] or 0))
    with _LOCK:
        if _GEN[0] == gen:
            _KEPT.update(col=col, at=now, stamp=stamp)
    return stamp


def cards_stamp():
    """Lightweight cards-table fingerprint (count, sum(did), sum(odid)) cached for _TTL seconds."""
    _hook()
    col = id(mw.col)
    with _LOCK:
        kept, gen = dict(_CARDS_KEPT), _GEN[0]
    now = time.monotonic()
    if kept.get("col") == col and now - kept["at"] < _TTL:
        return kept["stamp"]
    row = mw.col.db.first("SELECT count(), total(did), total(odid) FROM cards") or (0, 0.0, 0.0)
    stamp = (int(row[0] or 0), int(row[1] or 0), int(row[2] or 0))
    with _LOCK:
        if _GEN[0] == gen:
            _CARDS_KEPT.update(col=col, at=now, stamp=stamp)
    return stamp


_CACHES = []


def register_cache(clear_fn):
    """Register a zero-arg cache-clearing callback invoked by clear_all_metric_caches()."""
    with _LOCK:
        if clear_fn not in _CACHES:
            _CACHES.append(clear_fn)
    return clear_fn


def clear_all_metric_caches():
    """Clear every registered metric cache and drop the cached revlog stamp."""
    drop()
    with _LOCK:
        fns = list(_CACHES)
    for fn in fns:
        try:
            fn()
        except Exception:
            from ..logger import log_swallowed

            log_swallowed()


class RevlogIncrementalCache:
    """Thread-safe per-card revlog store that incrementally refreshes only newly-reviewed cards."""

    def __init__(self, full_read, delta_update, extra_key=None, on_refresh=None):
        self._lock = threading.Lock()
        self._state = {}
        self._full_read = full_read
        self._delta_update = delta_update
        self._extra_key = extra_key
        self._on_refresh = on_refresh
        register_cache(self.clear)

    def clear(self):
        with self._lock:
            self._state.clear()
        if self._on_refresh is not None:
            self._on_refresh()

    def get(self, return_stamp=False):
        max_id, count = revlog_stamp()
        max_id, count = int(max_id or 0), int(count or 0)
        extra = self._extra_key() if self._extra_key is not None else None
        with self._lock:
            st = dict(self._state)
        same = st.get("col") == id(mw.col) and st.get("extra") == extra
        if same and st.get("max_id") == max_id and st.get("count") == count:
            return (st["data"], (max_id, count)) if return_stamp else st["data"]
        data = None
        if same and st.get("max_id") and count >= st.get("count", 0):
            new_rows = mw.col.db.scalar("SELECT count() FROM revlog WHERE id > ?", st["max_id"])
            if int(new_rows or 0) == count - st["count"]:
                data = self._delta_update(st["data"], st["max_id"])
        if data is None:
            data = self._full_read()
        with self._lock:
            self._state.clear()
            self._state.update({"col": id(mw.col), "extra": extra, "max_id": max_id, "count": count, "data": data})
        if self._on_refresh is not None:
            self._on_refresh()
        return (data, (max_id, count)) if return_stamp else data
