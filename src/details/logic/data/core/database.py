# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Database query functions for statistics fetching."""

from .....utils import excluded_days_clause, get_logical_day_sql, home_deck_sql, revlog_id_range_sql, revlog_ms_sql
from aqt import mw
from ... import REVLOG_RESCHED
from .forecast import deck_new_limit


def fetch_data(start_ms, end_ms, prev_start_ms, prev_end_ms, did_limit, range_type, spark_precision, show_trends, precomputed_static=None):
    """
    Fetches the main statistics and previous statistics (if trends enabled).
    """
    from ...logger import log_debug

    home = home_deck_sql()
    range_clause = revlog_id_range_sql(start_ms, end_ms)
    query = f"""
        SELECT {home}, 
               SUM(CASE WHEN revlog.time > 0 THEN revlog.time ELSE 0 END), 
               COUNT(revlog.id), 
               SUM(CASE WHEN revlog.ease > 1 THEN 1 ELSE 0 END),
               SUM(CASE WHEN revlog.ease > 0 AND NOT (revlog.type = 3 AND revlog.factor = 0) AND (revlog.type = 1 OR revlog.lastIvl <= -86400 OR revlog.lastIvl >= 1) AND revlog.lastIvl < 21 AND revlog.ease > 1 THEN 1 ELSE 0 END),
               SUM(CASE WHEN revlog.ease > 0 AND NOT (revlog.type = 3 AND revlog.factor = 0) AND (revlog.type = 1 OR revlog.lastIvl <= -86400 OR revlog.lastIvl >= 1) AND revlog.lastIvl < 21 THEN 1 ELSE 0 END),
               SUM(CASE WHEN revlog.ease > 0 AND NOT (revlog.type = 3 AND revlog.factor = 0) AND (revlog.type = 1 OR revlog.lastIvl <= -86400 OR revlog.lastIvl >= 1) AND revlog.lastIvl >= 21 AND revlog.ease > 1 THEN 1 ELSE 0 END),
               SUM(CASE WHEN revlog.ease > 0 AND NOT (revlog.type = 3 AND revlog.factor = 0) AND (revlog.type = 1 OR revlog.lastIvl <= -86400 OR revlog.lastIvl >= 1) AND revlog.lastIvl >= 21 THEN 1 ELSE 0 END),
               SUM(CASE WHEN revlog.ease = 1 THEN 1 ELSE 0 END), -- Again
               SUM(CASE WHEN revlog.ease = 2 THEN 1 ELSE 0 END), -- Hard
               SUM(CASE WHEN revlog.ease = 3 THEN 1 ELSE 0 END), -- Good
               SUM(CASE WHEN revlog.ease = 4 THEN 1 ELSE 0 END), -- Easy
               GROUP_CONCAT(DISTINCT {get_logical_day_sql(revlog_ms_sql())}) -- List of Active Day indices
        FROM revlog
        LEFT JOIN cards ON revlog.cid = cards.id
        WHERE revlog.type < {REVLOG_RESCHED}
        AND {range_clause}
        {did_limit} {excluded_days_clause()}
        GROUP BY {home}
        ORDER BY 2 DESC
    """
    results = mw.col.db.all(query)
    log_debug(f"[DATABASE] Main query returned {len(results)} rows", tag="DATABASE")

    prev_stats_map = {}
    if show_trends:
        prev_query = query.replace(range_clause, revlog_id_range_sql(prev_start_ms, prev_end_ms))
        prev_results = mw.col.db.all(prev_query)
        for pr in prev_results:
            prev_stats_map[pr[0]] = pr

    if precomputed_static:
        deck_limits = dict(precomputed_static.get("deck_limits", {}) or {})
        remaining_new_map = dict(precomputed_static.get("remaining_new_map", {}) or {})
    else:
        deck_limits = {}
        for d in mw.col.decks.all_names_and_ids():
            deck_limits[d.id] = deck_new_limit(mw.col, d.id)

        new_cards_query = f"""
            SELECT (CASE WHEN odid > 0 THEN odid ELSE did END), COUNT(*) FROM cards WHERE type = 0 {did_limit} GROUP BY 1
        """
        new_cards_results = mw.col.db.all(new_cards_query)
        remaining_new_map = dict(new_cards_results)

    activity_map = {}
    retention_maps = {"all": {}, "young": {}, "mature": {}}
    bin_labels = []
    bin_count = 0

    return results, prev_stats_map, activity_map, retention_maps, deck_limits, remaining_new_map, bin_labels, bin_count, start_ms, end_ms


def fetch_dids_with_data():
    """Fetch all deck IDs that have at least one review."""
    # Walk the small cards table and probe revlog through its cid index instead of
    # scanning and joining the whole revlog (about 40x faster on 160k reviews).
    query = f"""
        SELECT DISTINCT {home_deck_sql()}
        FROM cards
        WHERE EXISTS (
            SELECT 1 FROM revlog
            WHERE revlog.cid = cards.id AND revlog.type < ?
        )
    """
    return [row[0] for row in mw.col.db.all(query, REVLOG_RESCHED)]



