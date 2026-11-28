# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from aqt import mw
from ... import Period


def warmup_selected_decks(cache, deck_ids, cfg=None):
    if cfg is None:
        from .....config import ConfigManager

        cfg = ConfigManager(mw)

    targets = set()
    targets.add(None)

    for did in (deck_ids or []):
        if did is None:
            targets.add(None)
            continue
        targets.add(did)
        for parent_did, leaves in cache.hier_map.items():
            try:
                if did in leaves:
                    targets.add(parent_did)
            except Exception:
                continue

    for did in targets:
        if is_deck_effectively_empty(cache, did):
            continue
        cache.get_context(did, Period.TOTAL, cfg=cfg, allow_sync_check=False)
        cache.get_context(did, Period.YEAR, cfg=cfg, allow_sync_check=False)
        cache.get_context(did, Period.LAST_YEAR, cfg=cfg, allow_sync_check=False)
        cache.get_context(did, Period.MONTH, cfg=cfg, allow_sync_check=False)


def is_deck_effectively_empty(cache, did):
    try:
        deck_cache = cache.cache.get(did, {})
        total_ctx = deck_cache.get(Period.TOTAL, {})
        if not total_ctx:
            return False
        stats = total_ctx.get("stats") or {}
        total_reviews = int(stats.get("total_reviews", 0) or 0)
        return total_reviews == 0
    except Exception:
        return False
