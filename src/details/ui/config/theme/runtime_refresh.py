# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors
from ....logic.logger import log_swallowed
def refresh_live_data_colors(*, parent_dialog, addon_config, self_widget=None, source=None, emit_theme_runtime=True):
    try:
        from ....widgets.pinned.main_menu.manager import MainMenuWidgetManager
        MainMenuWidgetManager.instance().update_styles(config_manager=addon_config)
    except Exception:
        log_swallowed()

    if emit_theme_runtime:
        try:
            from ....widgets.chart_utils.theme import sync_theme_manager_from_config
            sync_theme_manager_from_config(
                addon_config.config,
                emit=True,
                source=source or "data_color_change",
            )
        except Exception:
            log_swallowed()

