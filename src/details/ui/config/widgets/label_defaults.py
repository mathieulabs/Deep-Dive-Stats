# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from __future__ import annotations


from .....const.charts import CORE_CHART_DEFAULT_LABELS, CORE_CHART_TYPES
from ....logic.stat_cards import STAT_CARD_INFO_MAP, get_stat_card_default_title
from .....i18n import tr, N_, tr_name


def resolve_widget_type(dialog) -> str:
    """Resolve a stable widget type even for old saved entries with type='unknown'."""
    wtype = str(getattr(dialog, "type", "") or "").strip().lower()
    if wtype and wtype != "unknown":
        return wtype

    raw_id = str((dialog.widget_def or {}).get("id", "") or "").strip().lower()
    if raw_id.endswith("_g"):
        raw_id = raw_id[:-2]
    if raw_id and (raw_id in CORE_CHART_TYPES or raw_id in ("stat_card", "text_label")):
        return raw_id

    return wtype or "widget"


# Default name of each widget type, stored in English and shown with tr_name().
DEFAULT_LABELS = {
    **CORE_CHART_DEFAULT_LABELS,
    "text_label": N_("Text Widget"),
}
# Names that older versions saved when pinning a chart from the Deep Dive.
OLD_PINNED_NAMES = (N_("Hourly"), N_("Distribution"))


def get_default_label(dialog) -> str:
    """Identify the default label for the current widget type/metric."""
    wtype = resolve_widget_type(dialog)
    if wtype == "stat_card":
        stat_key = dialog.widget_def.get("stat_key")
        if stat_key not in STAT_CARD_INFO_MAP:
            return tr("Stat Card")
        return get_stat_card_default_title(stat_key)

    return tr_name(DEFAULT_LABELS.get(wtype, wtype.replace("_", " ").title()))
