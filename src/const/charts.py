# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Canonical registry of the 12 core charts (types, default labels, and pinned-menu labels)."""

from ..i18n import N_

# (widget_type, default_label, menu_label)
CORE_CHARTS = (
    ("activity", N_("Activity"), N_("Activity")),
    ("retention", N_("Retention"), N_("Retention")),
    ("heatmap", N_("Heatmap"), N_("Heatmap")),
    ("added", N_("Added"), N_("Added")),
    ("distribution", N_("Answer Buttons"), N_("Distribution")),
    ("card_counts", N_("Card Counts"), N_("Card Counts")),
    ("hourly", N_("Hourly Breakdown"), N_("Hourly Breakdown")),
    ("future_due", N_("Future Due"), N_("Future Due")),
    ("review_intervals", N_("Review Intervals"), N_("Review Intervals")),
    ("stability", N_("Stability"), N_("Card Stability")),
    ("difficulty", N_("Difficulty"), N_("Card Difficulty")),
    ("retrievability", N_("Retrievability"), N_("Card Retrievability")),
)

CORE_CHART_TYPES = frozenset(t for t, _d, _m in CORE_CHARTS)
CORE_CHART_DEFAULT_LABELS = {t: d for t, d, _m in CORE_CHARTS}
CORE_CHART_MENU_ITEMS = tuple((t, m) for t, _d, m in CORE_CHARTS)
CORE_CHART_MENU_LABELS = {t: m for t, _d, m in CORE_CHARTS}
