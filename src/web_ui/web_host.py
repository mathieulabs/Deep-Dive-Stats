# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Shared helpers for web-based views and dialogs (asset URLs, web i18n catalog, time-span lists)."""

from urllib.parse import quote

WEB_DIR = "src/web_ui/web"


def asset_url(addon, name):
    return f"/_addons/{quote(addon)}/{WEB_DIR}/{name}"


def web_i18n():
    try:
        from ..i18n import web_catalog

        return web_catalog()
    except Exception:
        return {}


def deduped_time_spans(cfg=None):
    """Return [(label, int(range), days)] from the user's tabs config, deduplicating non-custom periods."""
    from ..const import Period
    from ..details.logic.tabs import get_tabs_config
    from ..i18n import N_, tr_name

    out, seen = [], set()
    for tab in get_tabs_config(cfg):
        r = tab.get("range")
        if r is None:
            continue
        days = tab.get("days") if r == Period.CUSTOM else None
        if r != Period.CUSTOM:
            if r in seen:
                continue
            seen.add(r)
        out.append((tr_name(tab.get("title") or N_("Stats")), int(r), days))
    return out
