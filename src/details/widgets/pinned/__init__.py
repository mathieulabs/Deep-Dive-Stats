# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors

"""Pinned widgets package.

- WidgetRegistry: logic.widget_registry
(The deck and view pickers are dialogs of the page itself: web_ui/web/dialogs.js.)
"""

from .store import WidgetRegistry

__all__ = ["WidgetRegistry"]
