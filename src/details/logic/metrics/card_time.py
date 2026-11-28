# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Time per card: the time spent on each card over all its reviews.

The times of the whole collection are read once (one grouped query of the review history),
then kept: after new reviews only the cards answered since are summed again, as for Learning
Steps per Card (logic.metrics.learning_steps). A deck is a filter on the cards."""

from aqt import mw

from .revlog_stamp import RevlogIncrementalCache

MAX_SECONDS = 3600  # cards of an hour or more in the last bar

_QUERY = "SELECT cid, SUM(time) FROM revlog {where} GROUP BY cid"


def _full_read():
    return {int(cid): int(ms or 0) for cid, ms in mw.col.db.all(_QUERY.format(where=""))}


def _delta_update(prev, last_max_id):
    from ....utils import sql_id_list

    by_card = dict(prev)
    cids = [int(c) for c in mw.col.db.list("SELECT DISTINCT cid FROM revlog WHERE id > ?", last_max_id)]
    for i in range(0, len(cids), 500):
        chunk = cids[i:i + 500]
        for cid, ms in mw.col.db.all(_QUERY.format(where=f"WHERE cid IN {sql_id_list(chunk)}")):
            by_card[int(cid)] = int(ms or 0)
    return by_card


_CACHE = RevlogIncrementalCache(_full_read, _delta_update)


def _all_times():
    return _CACHE.get()


def time_distribution(addon_config, deck_id=None, where=""):
    """{"distribution": {seconds: cards}, "total": cards, "zero": 0, "sum": seconds} of the cards
    already studied (not new) of the decks, as Lapses / Reviews per Card. Seconds from 1 (a card
    answered in under a second is in the first bar) to MAX_SECONDS; "sum" is the real time."""
    from ..history_provider import HistoryProvider

    by_card = _all_times()
    did_limit = HistoryProvider._get_did_limit(addon_config, deck_id)
    dist, total_ms = {}, 0
    for cid in mw.col.db.list(f"SELECT cards.id FROM cards WHERE cards.type > 0 {did_limit} {where}"):
        ms = by_card.get(int(cid))
        if not ms or ms <= 0:
            continue  # no timed answer (imported without its history, a due date set by hand)
        n = min(MAX_SECONDS, max(1, int(round(ms / 1000.0))))
        dist[n] = dist.get(n, 0) + 1
        total_ms += ms
    return {"distribution": dist, "total": sum(dist.values()), "zero": 0, "sum": total_ms / 1000.0}
