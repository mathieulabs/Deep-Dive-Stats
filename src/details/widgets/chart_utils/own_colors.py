# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
"""Colors a widget keeps for itself instead of the shared ones of Settings > Colors.

By default every chart and stat card uses the shared colors, so a card type looks the same
everywhere. With "Own colors" ticked in its settings, a widget keeps {color key: hex} of
its own: in its definition for a pinned widget, in its Deep Dive settings for a Deep Dive
chart, in Config.DASH_STAT_COLORS for a Deep Dive stat card. A color it does not set
stays the shared one.

On screen the colors sit on the widget's card (see OWN_COLORS_ATTR): get_color looks them
up from any chart inside it, so a chart that reads its colors again (data update, theme
change) keeps them.
"""

import re

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def clean_own_colors(colors):
    """{color key: hex} with the valid entries of `colors`, or None when it is not a dict
    (no own colors). An empty dict means own colors are on but none is set yet."""
    if not isinstance(colors, dict):
        return None
    return {k: v for k, v in colors.items() if isinstance(k, str) and isinstance(v, str) and _HEX_COLOR_RE.match(v)}
