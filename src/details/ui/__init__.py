# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from ...config import Config, ConfigManager
from ...const import (
    ADAPTIVE_CHART_BINNING,
    CHART_BINNING_SCALE,
    COLOR_DEFAULTS,
    LAST_YEAR,
    REVLOG_RESCHED,
    Period,
    STAT_KEY_TO_COLOR_KEY,
    ThemePalettes,
    get_chart_color,
    get_color,
)
from ...utils import format_hours, rollover_hour, excluded_decks_clause


def __getattr__(name):
    if name == "StyledMenu":
        from .shared.menu import StyledMenu
        return StyledMenu
    if name == "get_svg_icon":
        from .theme.icons import get_svg_icon
        return get_svg_icon
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ADAPTIVE_CHART_BINNING",
    "CHART_BINNING_SCALE",
    "Config",
    "COLOR_DEFAULTS",
    "LAST_YEAR",
    "REVLOG_RESCHED",
    "Period",
    "STAT_KEY_TO_COLOR_KEY",
    "StyledMenu",
    "ThemePalettes",
    "ConfigManager",
    "excluded_decks_clause",
    "format_hours",
    "rollover_hour",
    "get_chart_color",
    "get_color",
    "get_svg_icon",
]
