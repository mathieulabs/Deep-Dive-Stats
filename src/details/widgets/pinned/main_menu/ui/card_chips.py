# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""The period and deck labels of a pinned card ("Past Month", "Japanese"), drawn by the web block (pinned.js):
their text, and the menus a click on them opens (the period, the decks). Both can be turned off (Settings > Pinned
Widgets, or "Hide these labels")."""

from .....ui import Config, Period
from aqt import mw
from ... import WidgetRegistry
from .....logic.logger import log_swallowed
from ......i18n import N_, tr, tr_n, tr_name


# Charts whose data has no period (counts, forecasts, the calendar has its own buttons).
from ....charts.more_charts import NO_SPAN_TYPES as _MORE_NO_SPAN

NO_SPAN_TYPES = (
    "card_counts", "heatmap", "future_due", "review_intervals",
    "stability", "difficulty", "retrievability", *_MORE_NO_SPAN,
)


def _text_uses_widget_span(widget_def):
    """True when a text_label has at least one period-dependent variable without an explicit :span override."""
    try:
        from ...widget_factory.builders.text_label import _TEMPLATE_RE, shown_template
        from .....logic.stat_cards import HISTORY_DERIVED_FIELDS

        tmpl = shown_template(widget_def.get("template") or "")
        for m in _TEMPLATE_RE.finditer(tmpl):
            var = m.group("var")
            if not m.group("span") and var in HISTORY_DERIVED_FIELDS and var not in ("streak", "longest_streak"):
                return True
    except Exception:
        log_swallowed()
    return False


def has_time_span(widget_def):
    if not isinstance(widget_def, dict) or widget_def.get("type") in NO_SPAN_TYPES:
        return False
    if widget_def.get("type") == "text_label":
        return _text_uses_widget_span(widget_def)
    from .....logic.stat_cards import DECK_STATE_STAT_KEYS

    key = widget_def.get("stat_key")
    if key in (Config.DASH_SHOW_STREAK, Config.DEEP_DIVE_SHOW_STREAK, Config.DASH_SHOW_LONGEST_STREAK):
        return False
    return key not in DECK_STATE_STAT_KEYS


def _explicit_decks(widget_def):
    deck_ids = widget_def.get("deck_ids")
    if deck_ids:
        return list(deck_ids)
    did = widget_def.get("deck_id")
    if isinstance(did, int) and did != 0:
        return [did]
    return None


def deck_text(manager, widget_def):
    """The deck(s) the widget reads, or "" when it follows the current deck."""
    decks = _explicit_decks(widget_def)
    if not decks:
        return ""
    from ...widget_factory.utils import _resolve_deck_ids

    context = getattr(manager, "_current_deck_id", None)
    resolved = _resolve_deck_ids(decks, context)
    if resolved == context:
        return ""
    if isinstance(resolved, list) and len(resolved) == 1:
        resolved = resolved[0]
    if resolved == -1 or resolved == "deleted":
        return tr_name(N_("Deleted Cards"))
    if isinstance(resolved, int):
        try:
            return mw.col.decks.name(resolved).split("::")[-1]
        except Exception:
            return ""
    return tr_n("{n} deck", "{n} decks", len(resolved))


# -- What the menus change (web_ui/web_menus.py) --------------------------------------------

def _latest(widget_def):
    """The widget's saved definition now: a menu can be built from one read before a change
    (a period picked a moment ago, its screen not rebuilt yet)."""
    wid = widget_def.get("id")
    return next((d for d in WidgetRegistry.get_all() if d.get("id") == wid), widget_def)


def set_span(manager, widget_def, span, days=None):
    updates = {"time_span": span}
    if days is not None:
        updates["custom_days"] = days
    manager._update_span_bulk(widget_def["id"], updates)


def apply_span_to_all(manager, widget_def):
    """Give every widget that has a period the period of this one."""
    norm = manager._normalized_widget_def(_latest(widget_def))
    span = norm.get("time_span", Period.TOTAL)
    days = norm.get("custom_days") if span == Period.CUSTOM else None
    import time

    token = int(time.time() * 1000)
    WidgetRegistry.update_many({
        d["id"]: {"time_span": span, "custom_days": days, "_timespan_token": token}
        for d in WidgetRegistry.get_all()
        if has_time_span(d) and d.get("id")
    })
    manager.refresh()


# -- The labels ---------------------------------------------------------------------------


def _set_labels(manager, on):
    try:
        manager._get_config_manager().set_value(Config.PINNED_CARD_LABELS, bool(on))
    except Exception:
        log_swallowed()


def hide_card_labels(manager):
    """Turn the labels off, with a note saying where they come back (and Undo)."""
    _set_labels(manager, False)
    try:
        from .undo_toast import show_undo_toast

        show_undo_toast(tr("Labels hidden. Settings > Pinned Widgets shows them again."),
                        lambda: _set_labels(manager, True))
    except Exception:
        log_swallowed()
