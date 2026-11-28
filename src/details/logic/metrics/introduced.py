# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Introduced cards: the first time each card was answered (its first rated review), and the
first answer after each reset ("Forget": a manual entry without ease factor), as Search Stats
Extended counts them. Cramming answers (a filtered deck that does not reschedule: type Filtered,
no ease factor) are left out: the card stays new after them.

introduction_events(cfg, deck, deleted): [(review id in ms, rating 1-4, re-introduced)].

The events of the whole collection are read once (two grouped queries, about a quarter of a
second for a million reviews), then kept: after new reviews only the cards answered since are
read again (a few milliseconds), so a review session never pays the full read again. A deck
is a filter on the cards (one quick query of the cards table)."""

import threading

from aqt import mw

from ..history_provider import HistoryProvider

_LOCK = threading.Lock()
# {"col": id(col), "max_id", "count", "by_card": {cid: [(id, ease, reintro), ...]}}
_STATE = {}


def _full_read():
    """{cid: [(id, ease, reintro)]} of the whole collection (two grouped queries)."""
    by_card = {}
    for rid, ease, cid in mw.col.db.all("""
        SELECT r.id, r.ease, r.cid
        FROM revlog AS r
        JOIN (SELECT cid, MIN(id) AS mid FROM revlog WHERE type < 4 AND ease > 0 AND NOT (type = 3 AND factor = 0) GROUP BY cid) AS m
          ON r.id = m.mid
    """):
        by_card.setdefault(int(cid), []).append((int(rid), int(ease), False))
    first_ids = {e[0] for evs in by_card.values() for e in evs}
    # The first rated review after each reset (several resets in a row: one re-introduction).
    for rid, ease, cid in mw.col.db.all("""
        SELECT DISTINCT n.id, n.ease, n.cid
        FROM (SELECT (SELECT MIN(r.id) FROM revlog AS r
                      WHERE r.cid = f.cid AND r.id > f.id AND r.type < 4 AND r.ease > 0
                        AND NOT (r.type = 3 AND r.factor = 0)) AS nid
              FROM revlog AS f
              WHERE f.type = 4 AND f.factor = 0) AS x
        JOIN revlog AS n ON n.id = x.nid
    """):
        if rid not in first_ids:
            by_card.setdefault(int(cid), []).append((int(rid), int(ease), True))
    for evs in by_card.values():
        evs.sort()
    return by_card


def _card_events(rows):
    """The events of one card from its reviews in order (id, ease, type, factor): the same
    rules as _full_read."""
    out = []
    introduced = False
    seen = False
    for rid, ease, rtype, factor in rows:
        if rtype == 4 and not factor:
            introduced = False
        elif rtype < 4 and ease and ease > 0 and not introduced and not (rtype == 3 and not factor):
            out.append((int(rid), int(ease), seen))
            introduced = seen = True
    return out


def _refresh_cards(by_card, cids):
    """Read again the events of these cards (after new reviews)."""
    from ....utils import sql_id_list

    cids = [int(c) for c in cids]
    for i in range(0, len(cids), 500):
        chunk = cids[i:i + 500]
        rows = {}
        for rid, cid, ease, rtype, factor in mw.col.db.all(
                f"SELECT id, cid, ease, type, factor FROM revlog WHERE cid IN {sql_id_list(chunk)} ORDER BY id"):
            rows.setdefault(int(cid), []).append((rid, ease, rtype, factor))
        for cid in chunk:
            evs = _card_events(rows.get(cid, []))
            if evs:
                by_card[cid] = evs
            else:
                by_card.pop(cid, None)


def _delta_update(prev, last_max_id):
    # Only new reviews (no undo, no deletion): read again the cards answered since.
    by_card = dict(prev)
    _refresh_cards(by_card, mw.col.db.list("SELECT DISTINCT cid FROM revlog WHERE id > ?", last_max_id))
    return by_card


from .revlog_stamp import RevlogIncrementalCache  # noqa: E402

_CACHE = RevlogIncrementalCache(_full_read, _delta_update)


def _all_events():
    return _CACHE.get()


def introduction_events(addon_config, deck_id=None, is_deleted=False):
    by_card = _all_events()
    if is_deleted or deck_id == -1:
        alive = set(mw.col.db.list("SELECT id FROM cards"))
        keep = [c for c in by_card if c not in alive]
    else:
        did_limit = HistoryProvider._get_did_limit(addon_config, deck_id)
        if did_limit.strip():
            keep = mw.col.db.list(f"SELECT cards.id FROM cards WHERE 1 = 1 {did_limit}")
            # Include deleted cards when the selection permits them (All Decks without "deleted"
            # excluded, or multi-deck selection containing "deleted").
            from ....const import Config
            from ....utils import split_excluded
            from ..search_filter import has_active_search

            wants_deleted = False
            if not has_active_search():
                if isinstance(deck_id, list):
                    wants_deleted = "deleted" in deck_id
                elif deck_id in (0, "0", None):
                    _ids, del_excl = split_excluded(addon_config.config.get(Config.EXCLUDED_DECKS, []))
                    wants_deleted = not del_excl
            if wants_deleted:
                alive = set(mw.col.db.list("SELECT id FROM cards"))
                keep = list(keep) + [c for c in by_card if c not in alive]
        else:
            keep = list(by_card)  # the whole collection, deleted cards' history included
    events = []
    for cid in keep:
        events.extend(by_card.get(cid, ()))
    events.sort()
    return events


def introduced_loads(addon_config, deck_id=None, is_deleted=False):
    """Introduced Load: the load each card brings now (1 / its interval,
    review cards only, as Interval Load), placed on the day the card was last introduced (its
    first answer, or the first after its last reset: the life it is in now).
    [(review id in ms, load, mature)], oldest first; deleted cards bring no load."""
    if is_deleted:
        return []
    from .review_intervals import INTERVAL_CARDS_COND

    by_card = _all_events()
    did_limit = HistoryProvider._get_did_limit(addon_config, deck_id)
    out = []
    for cid, ivl in mw.col.db.all(
            f"SELECT cards.id, cards.ivl FROM cards AS cards WHERE {INTERVAL_CARDS_COND} {did_limit}"):
        evs = by_card.get(int(cid))
        if not evs or not ivl:
            continue
        out.append((evs[-1][0], 1.0 / int(ivl), int(ivl) >= 21))
    out.sort()
    return out
