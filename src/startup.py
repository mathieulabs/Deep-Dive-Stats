# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Deep Dive Stats contributors

from aqt import gui_hooks, mw
from aqt.qt import QAction, QTimer

from .config import ConfigManager, dev_label
from .details.logic.logger import log_error
from .details.logic.logger import log_swallowed
from .i18n import tr


# Where "Report a Bug" sends people: the public repo's issues.
BUG_REPORT_URL = "https://github.com/mathieulabs/Deep-Dive-Stats/issues"


def open_bug_report():
    from aqt.qt import QDesktopServices, QUrl
    QDesktopServices.openUrl(QUrl(BUG_REPORT_URL))


def _copy_debug_info(parent):
    from .details.ui.config.debug_info import copy_debug_info

    copy_debug_info(parent=parent)


# The pages use CSS color-mix() (Chromium 111): older engines draw them without colours.
_MIN_CHROMIUM = 111


def _web_engine_too_old():
    """Name of the web engine when it is too old for the pages (a Qt 5 build, or Anki 23.10.0's
    Chromium 108), else None. None too on Android/iOS (Kioku) and when the version can't be read: never block on a guess."""
    try:
        from aqt.qt import qtmajor

        if qtmajor < 6:
            return "Qt 5"
    except Exception:
        return None
    import sys

    if sys.platform in ("android", "ios"):
        return None
    try:
        from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion

        major = int(str(qWebEngineChromiumVersion()).split(".")[0])
    except Exception:
        return None
    return f"Chromium {major}" if major < _MIN_CHROMIUM else None


def _warn_engine_too_old(engine):
    from aqt.utils import showWarning

    showWarning(tr("Deep Dive Stats needs Anki 23.10.1 or newer, in its standard Qt 6 version. "
                   "This Anki uses {engine}, which is too old to show its pages: the add-on stays off.").format(engine=engine))


def register_hooks():
    try:
        from . import dev_coverage

        dev_coverage.start()
    except Exception:
        pass
    from .details.logic import log_info
    from .const import CURRENT_VERSION
    import sys, platform
    anki_ver = "?"
    try:
        import aqt
        anki_ver = getattr(aqt, 'appVersion', '?')
    except Exception:
        log_swallowed()
    log_info(
        f"=== Deep Dive Stats v{CURRENT_VERSION} started | "
        f"Anki {anki_ver} | Python {sys.version.split()[0]} | "
        f"{platform.system()} {platform.release()} ===",
        tag="STARTUP"
    )
    engine = _web_engine_too_old()
    if engine:
        log_info(f"web engine too old ({engine}): add-on not started", tag="STARTUP")
        gui_hooks.main_window_did_init.append(lambda: _warn_engine_too_old(engine))
        return
    try:
        from .web_ui import startup_probe

        startup_probe.start()
    except Exception:
        log_swallowed()

    gui_hooks.webview_did_receive_js_message.append(on_webview_message)
    gui_hooks.sync_did_finish.append(on_sync_did_finish)
    gui_hooks.top_toolbar_did_init_links.append(on_top_toolbar_did_init_links)

    # Flush buffered debug logs on profile close, since logging is batched.
    try:
        from .details.logic import DeepDiveLogger
        gui_hooks.profile_will_close.append(DeepDiveLogger.flush)
    except Exception:
        log_swallowed()
    gui_hooks.profile_will_close.append(_end_guided_tour_for_profile_close)
    gui_hooks.profile_will_close.append(_close_dialog_for_profile_close)
    gui_hooks.profile_will_close.append(_discard_parked_dialog)
    gui_hooks.profile_will_close.append(_close_web_deep_dive_for_profile_close)
    def _clear_profile_caches(*_args):
        try:
            from .config import clear_config_caches

            clear_config_caches()
        except Exception:
            log_swallowed()
        try:
            from .web_ui import providers as _web_providers

            _web_providers.clear_caches()
        except Exception:
            log_swallowed()
        try:
            from .details.logic.data.core import streaks as _streaks

            _streaks._streak_cache.clear()
            _streaks._all_streaks_cache.clear()
        except Exception:
            log_swallowed()
        try:
            from .details.logic.data.core import revlog_slices as _revlog_slices

            _revlog_slices._BOUNDS_CACHE.clear()
        except Exception:
            log_swallowed()
        try:
            from .details.logic.data.time_view import static as _tv_static

            _tv_static._TIME_VIEW_STATIC_CACHE.clear()
            _tv_static._TIME_VIEW_STATIC_WARMING.clear()
        except Exception:
            log_swallowed()

    gui_hooks.profile_will_close.append(_clear_profile_caches)
    # The language setting is per profile: the next profile reads its own.
    from . import i18n

    gui_hooks.profile_will_close.append(i18n.reset)
    gui_hooks.profile_did_open.append(_seed_rollover)
    # demo recordings (DD_RECORD_PRELOAD=1): Deep Dive's data read a few seconds after the profile opens
    import os as _os

    if _os.environ.get("DD_RECORD_PRELOAD"):
        def _record_preload():
            from .web_ui import window as _web_window

            _web_window.preload_for_record()

        gui_hooks.profile_did_open.append(lambda: mw.progress.single_shot(6000, _record_preload))
    gui_hooks.operation_did_execute.append(_on_operation_for_rollover)
    gui_hooks.theme_did_change.append(_on_anki_theme_change)

    from .config import pinned_widgets_disabled
    if not pinned_widgets_disabled():
        from .details.widgets.pinned.main_menu.manager import MainMenuWidgetManager
        MainMenuWidgetManager.instance().register_hooks()

        # Onigiri hosts the pinned widgets on its own main screen (web_ui/onigiri.py); import lazily on profile open.
        def _onigiri_profile_open():
            from .web_ui import onigiri as onigiri_integration

            onigiri_integration.on_profile_did_open()

        gui_hooks.profile_did_open.append(_onigiri_profile_open)

    add_toolbar_action()
    gui_hooks.profile_did_open.append(apply_shortcut)
    if getattr(mw, "col", None) is not None:
        apply_shortcut()


def apply_shortcut(*_args):
    """Keyboard shortcut that opens the Deep Dive window (Settings > General)."""
    try:
        from aqt.qt import QKeySequence, QShortcut
        from .const import Config

        seq = str(ConfigManager(mw).config.get(Config.OPEN_SHORTCUT, "") or "")
        shortcut = getattr(mw, "_deep_dive_shortcut", None)
        if shortcut is None:
            shortcut = QShortcut(QKeySequence(), mw)
            shortcut.activated.connect(on_show_details)
            mw._deep_dive_shortcut = shortcut
        shortcut.setKey(QKeySequence(seq))
        open_action = getattr(mw, "_deep_dive_open_action", None)
        if open_action is not None:
            hint = QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText)
            open_action.setText(tr("Open Deep Dive") + (f"\t{hint}" if hint else ""))
        # The profile is open: the add-on's language is known, the menu can use it.
        retranslate = getattr(mw, "_deep_dive_retranslate_menu", None)
        if callable(retranslate):
            retranslate()
    except Exception:
        log_swallowed()


def add_toolbar_action():
    """Adds a button to the main menu bar to open Deep Dive."""
    from aqt.qt import QMenu

    try:
        existing_action = getattr(mw, "_deep_dive_action", None)
        if existing_action is not None:
            return
    except Exception:
        log_swallowed()

    action = QAction(dev_label("Deep Dive"), mw)
    action.setToolTip(dev_label("Deep Dive Stats"))

    menu = QMenu(mw)

    open_action = menu.addAction(tr("Open Deep Dive"))
    open_action.triggered.connect(on_show_details)
    mw._deep_dive_open_action = open_action

    def on_open_settings():
        global _settings_open_guard
        from .details.ui.config import find_visible_settings_dialog

        if bool(_settings_open_guard):
            return

        try:
            existing_cfg = find_visible_settings_dialog()
            if existing_cfg is not None:
                try:
                    existing_cfg.raise_()
                    existing_cfg.activateWindow()
                except Exception:
                    log_swallowed()
                return
        except Exception:
            log_swallowed()

        if _web_deep_dive is not None:
            # the Deep Dive window open: its settings preview live there
            try:
                if _web_deep_dive.isVisible():
                    _web_deep_dive._open_settings("General")
                    return
            except Exception:
                log_swallowed()

        # Create a lightweight host dialog for settings only.
        _settings_open_guard = True
        try:
            from aqt.qt import QDialog
            from .details.logic.tabs import get_tabs_config, save_tabs_config

            class _SettingsHost(QDialog):
                def __init__(self, cfg_manager, parent=None):
                    super().__init__(parent or mw)
                    self.addon_config = cfg_manager

                def get_tabs_config(self):
                    return get_tabs_config(self.addon_config)

                def save_tabs_config(self, tabs_data):
                    save_tabs_config(self.addon_config, tabs_data)

                def update_dashboard_visibility(self):
                    return

                def refresh_styles(self):
                    return

            conf_manager = ConfigManager(mw)
            host = _SettingsHost(conf_manager, parent=mw)
            from .web_ui.settings import open_settings_window

            try:
                open_settings_window(host, "General")
            finally:
                host.deleteLater()
        except Exception:
            log_swallowed()
        finally:
            _settings_open_guard = False

    settings_action = menu.addAction(tr("Settings"))
    settings_action.triggered.connect(on_open_settings)

    menu.addSeparator()

    def on_clear_cache():
        from .details.logic import log_info
        log_info("User triggered Clear Cache.", tag="CACHE")
        _discard_parked_dialog()
        try:
            from .details.logic.metrics.fsrs_history import clear_caches

            clear_caches()  # (the FSRS charts' caches: their file goes with the others below)
        except Exception:
            log_swallowed()

        def on_reinit_done():
            try:
                from .web_ui import providers as _web_providers

                _web_providers.clear_caches()
            except Exception:
                pass
            if _web_deep_dive is not None:
                try:
                    if _web_deep_dive.isVisible():
                        _web_deep_dive.bridge.push("refresh")
                except RuntimeError:
                    pass
                except Exception:
                    log_swallowed()
            if _current_dialog:
                try:
                    _current_dialog.refresh_data()
                except Exception:
                    pass
        from .details.logic.history_cache import GlobalHistoryCache

        GlobalHistoryCache.clear_all_cache(callback=on_reinit_done)

    def on_troubleshooting():
        import os
        from .details.logic import DeepDiveLogger
        from .details.ui.theme.icons import get_svg_icon
        from .qss import set_qss
        from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QTextEdit,
                            QPushButton, QLabel, QApplication, QMessageBox,
                            QSize, Qt, QTimer, QGridLayout)

        DeepDiveLogger.flush()
        log_dir = DeepDiveLogger._get_log_dir()
        log_file = os.path.join(log_dir, "debug.log")
        try:
            if os.path.exists(log_file):
                with open(log_file, "r", encoding="utf-8") as f:
                    content = f.read()
                if not content.strip():
                    content = tr("(No logs yet)")
            else:
                content = tr("(Log file not found. Logs will appear after the next Anki restart.)")
        except Exception as e:
            content = tr("Error reading logs: {error}", error=e)

        dlg = QDialog(mw)
        dlg.setWindowTitle(tr("Deep Dive Troubleshooting"))
        from .window_icon import addon_icon

        addon_icon(dlg)
        dlg.resize(900, 600)
        # a phone: the buttons on two columns, the path broken where it must
        screen = mw.screen() or mw.app.primaryScreen()
        narrow = screen is not None and screen.availableGeometry().width() < 600

        layout = QVBoxLayout(dlg)

        path_row = QHBoxLayout()
        path_icon = QLabel()
        path_icon.setPixmap(get_svg_icon("file-text", color="#808080", size=14).pixmap(14, 14))
        path_row.addWidget(path_icon)
        label = QLabel(log_file.replace(os.sep, os.sep + "​") if narrow else log_file)
        set_qss(label, "color: gray; font-size: 11px;")
        if narrow:
            label.setWordWrap(True)
        path_row.addWidget(label, 1 if narrow else 0)
        copy_path_btn = QPushButton()
        copy_path_btn.setIcon(get_svg_icon("copy", size=14, context_ref=dlg))
        copy_path_btn.setIconSize(QSize(14, 14))
        copy_path_btn.setFixedSize(24, 24)
        copy_path_btn.setFlat(True)
        copy_path_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_path_btn.setToolTip(tr("Copy path"))
        def _reset_copy_icon():
            try:
                copy_path_btn.setIcon(get_svg_icon("copy", size=14, context_ref=dlg))
            except RuntimeError:
                pass

        def do_copy_path():
            QApplication.clipboard().setText(log_file)
            copy_path_btn.setIcon(get_svg_icon("check", size=14, context_ref=dlg))
            QTimer.singleShot(1200, _reset_copy_icon)
        copy_path_btn.clicked.connect(do_copy_path)
        path_row.addWidget(copy_path_btn)
        path_row.addStretch()
        layout.addLayout(path_row)

        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(content)
        set_qss(text_edit, "font-family: monospace; font-size: 12px;")
        layout.addWidget(text_edit)
        from aqt.qt import QTimer as _QT
        _QT.singleShot(0, lambda: text_edit.verticalScrollBar().setValue(
            text_edit.verticalScrollBar().maximum()))

        btn_row = QHBoxLayout()

        report_btn = QPushButton(' ' + tr('Report a Bug'))
        report_btn.setIcon(get_svg_icon("bug", size=16, context_ref=dlg))
        report_btn.setToolTip(tr("Copies the debug info, then opens the bug report page: paste it there"))

        def do_report():
            _copy_debug_info(dlg)
            open_bug_report()

        report_btn.clicked.connect(do_report)
        btn_row.addWidget(report_btn)

        debug_btn = QPushButton(' ' + tr('Copy Debug Info'))
        debug_btn.setIcon(get_svg_icon("file-text", size=16, context_ref=dlg))
        debug_btn.setToolTip(tr("Versions, settings and the latest errors, to paste in a bug report"))
        debug_btn.clicked.connect(lambda _=False: _copy_debug_info(dlg))
        btn_row.addWidget(debug_btn)

        save_logs_btn = QPushButton(' ' + tr('Save Logs'))
        save_logs_btn.setIcon(get_svg_icon("save", size=16, context_ref=dlg))
        save_logs_btn.setToolTip(tr("The whole log in one file, to send with a bug report"))

        def do_save_logs():
            from .details.ui.config.debug_info import save_logs

            save_logs(dlg)

        save_logs_btn.clicked.connect(lambda _=False: do_save_logs())
        btn_row.addWidget(save_logs_btn)

        btn_row.addStretch()

        clear_cache_btn = QPushButton(' ' + tr('Clear Cache'))
        clear_cache_btn.setIcon(get_svg_icon("trash", color="#ffffff", size=16))
        set_qss(clear_cache_btn,
            "QPushButton { background-color: #c0392b; color: white; font-weight: bold; "
            "border-radius: 4px; padding: 4px 12px; }"
            "QPushButton:hover { background-color: #e74c3c; }"
        )
        def do_clear_cache():
            reply = QMessageBox.question(
                dlg, tr("Clear Cache"),
                tr("Are you sure you want to clear the Deep Dive cache?\n"
                "It will be rebuilt automatically (may take a few seconds)."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                on_clear_cache()
                dlg.accept()
        clear_cache_btn.clicked.connect(do_clear_cache)
        btn_row.addWidget(clear_cache_btn)

        clear_logs_btn = QPushButton(' ' + tr('Clear Logs'))
        clear_logs_btn.setIcon(get_svg_icon("eraser", color="#ffffff", size=16))
        set_qss(clear_logs_btn,
            "QPushButton { background-color: #7f8c8d; color: white; font-weight: bold; "
            "border-radius: 4px; padding: 4px 12px; }"
            "QPushButton:hover { background-color: #95a5a6; }"
        )
        def do_clear_logs():
            reply = QMessageBox.question(
                dlg, tr("Clear Logs"),
                tr("Are you sure you want to clear the debug log file?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                from .details.logic import DeepDiveLogger
                DeepDiveLogger.clear_logs()
                text_edit.setPlainText(tr("(Logs cleared)"))
                clear_logs_btn.setText(' ' + tr('Logs Cleared'))
                clear_logs_btn.setIcon(get_svg_icon("check", color="#ffffff", size=16))
                clear_logs_btn.setEnabled(False)
        clear_logs_btn.clicked.connect(do_clear_logs)
        btn_row.addWidget(clear_logs_btn)

        close_btn = QPushButton(tr("Close"))
        close_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(close_btn)

        if narrow:
            grid = QGridLayout()
            for b in (report_btn, debug_btn, save_logs_btn, clear_cache_btn, clear_logs_btn, close_btn):
                btn_row.removeWidget(b)
            for i, b in enumerate((report_btn, debug_btn, save_logs_btn, clear_cache_btn, clear_logs_btn, close_btn)):
                grid.addWidget(b, i // 2, i % 2)
            layout.addLayout(grid)
        else:
            layout.addLayout(btn_row)
        # One height for the whole row: the styled Clear Cache / Clear Logs buttons set it.
        row_btns = (report_btn, debug_btn, save_logs_btn, clear_cache_btn, clear_logs_btn, close_btn)
        for b in row_btns:
            b.ensurePolished()
        row_h = max(clear_cache_btn.sizeHint().height(), clear_logs_btn.sizeHint().height())
        for b in row_btns:
            b.setFixedHeight(row_h)
        dlg.exec()

    def on_guided_tour():
        from .web_ui import tour

        tour.start(force=True)

    tour_action = menu.addAction(tr("Guided Tour"))
    tour_action.triggered.connect(on_guided_tour)

    def on_deep_dive_tour():
        on_show_details()
        tries = [0]

        def kick():
            dlg = _web_deep_dive
            if dlg is None or not getattr(dlg, "webview", None):
                if tries[0] < 30:
                    tries[0] += 1
                    QTimer.singleShot(150, kick)
                return
            try:
                if getattr(dlg, "_went", False):
                    dlg.webview.eval("window.DD && DD.startTour && DD.startTour()")
                elif tries[0] < 40:
                    tries[0] += 1
                    QTimer.singleShot(150, kick)
            except RuntimeError:
                pass

        QTimer.singleShot(180, kick)

    dd_tour_action = menu.addAction(tr("Deep Dive Tour"))
    dd_tour_action.triggered.connect(on_deep_dive_tour)

    troubleshooting_action = menu.addAction(tr("Troubleshooting..."))
    troubleshooting_action.triggered.connect(on_troubleshooting)
    from .web_ui import pinned as _web_pinned

    _web_pinned.install()
    try:  # a widget's settings as a web page
        from .web_ui import widget_settings as _web_widget_settings

        _web_widget_settings.install()
    except Exception:
        log_swallowed()
    report_action = menu.addAction(tr("Report a Bug"))
    report_action.triggered.connect(open_bug_report)

    def on_rate():
        from .details.ui.details_dialog import links
        from .details.ui.details_dialog.rate_prompt import mark_rated

        links.open_link(links.RATE_URL)
        mark_rated()  # the banner in Deep Dive no longer asks

    def on_github():
        from .details.ui.details_dialog import links

        links.open_link(links.GITHUB_URL)

    menu.addSeparator()
    github_action = menu.addAction(tr("Star on GitHub"))
    github_action.triggered.connect(on_github)
    rate_action = menu.addAction(tr("Rate this add-on"))
    rate_action.triggered.connect(on_rate)

    def _retranslate_menu():
        # The menu is built before the profile opens, when the add-on's own language
        # setting cannot be read yet: its texts are set again each time it opens.
        hint = open_action.text().partition("\t")[2]
        open_action.setText(tr("Open Deep Dive") + (f"\t{hint}" if hint else ""))
        settings_action.setText(tr("Settings"))
        tour_action.setText(tr("Guided Tour"))
        dd_tour_action.setText(tr("Deep Dive Tour"))
        troubleshooting_action.setText(tr("Troubleshooting..."))
        report_action.setText(tr("Report a Bug"))
        github_action.setText(tr("Star on GitHub"))
        rate_action.setText(tr("Rate this add-on"))

    menu.aboutToShow.connect(_retranslate_menu)
    mw._deep_dive_retranslate_menu = _retranslate_menu

    # On macOS, Qt moves menu bar entries it takes for "Settings", "About"... into the app
    # menu: "Settings" then replaced Anki's own Preferences.
    for entry in [action] + menu.actions():
        entry.setMenuRole(QAction.MenuRole.NoRole)

    action.setMenu(menu)
    mw._deep_dive_menu = menu

    if hasattr(mw.form, 'menubar'):
        mw.form.menubar.addAction(action)

    if hasattr(mw.form, 'mainToolBar'):
        mw.form.mainToolBar.addAction(action)

        from aqt.qt import QToolButton
        button = mw.form.mainToolBar.widgetForAction(action)
        if isinstance(button, QToolButton):
            from aqt.qt import Qt
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

    mw._deep_dive_action = action


# Singleton reference: keeps the window alive and makes sure a single instance
_current_dialog = None
_settings_open_guard = False

_last_rollover = None


def _seed_rollover(*_args):
    global _last_rollover
    try:
        from . import utils

        utils._ROLLOVER_CACHE[0] = None
        _last_rollover = utils.rollover_hour()
    except Exception:
        log_swallowed()


def _on_operation_for_rollover(changes, handler=None):
    """When Anki's "next day starts at" changes, the daily bins of the cache are
    wrong: rebuild it and refresh what is on screen."""
    global _last_rollover
    if not getattr(changes, "config", False):
        return
    try:
        from . import utils

        utils._ROLLOVER_CACHE[0] = None
        new = utils.rollover_hour()
    except Exception:
        return
    if _last_rollover is None:
        _last_rollover = new
        return
    if new == _last_rollover:
        return
    _last_rollover = new
    try:
        from .details.logic import log_info

        log_info(f"Rollover hour changed to {new}: rebuilding stats", tag="STARTUP")
    except Exception:
        log_swallowed()
    try:
        from .details.logic.history_cache import GlobalHistoryCache
        from .details.widgets.pinned.widget_factory.utils import PinnedDataManager

        _discard_parked_dialog()
        PinnedDataManager.clear()
        GlobalHistoryCache.clear_all_cache(callback=lambda *_a: mw.taskman.run_on_main(_refresh_after_rollover))
    except Exception:
        log_swallowed()


def _refresh_after_rollover():
    try:
        from .config import pinned_widgets_disabled

        if not pinned_widgets_disabled():
            from .details.widgets.pinned.main_menu.manager import MainMenuWidgetManager

            if MainMenuWidgetManager.instance_exists():
                MainMenuWidgetManager.instance().refresh()
    except Exception:
        log_swallowed()


# Deep Dive window kept hidden after it is closed, with the state it was closed in. Reopening shows
# it instantly when nothing it displays can have changed; otherwise it is destroyed and a fresh one
# is built.
_parked_dialog = None
_parked_signature = None


def _on_anki_theme_change():
    """Anki switched between light and dark (by hand, or following the system): restyle an
    open Stats window. Without this only its cards followed and the charts kept the old theme."""

    def _restyle():
        dlg = _current_dialog
        if dlg is None:
            return
        try:
            if not dlg.isVisible():
                return
            from .details.widgets.chart_utils.theme import sync_theme_manager_from_config, theme_already_synced

            conf = dlg.addon_config.config
            if not theme_already_synced(conf):
                sync_theme_manager_from_config(conf, emit=True, source="anki_theme_change")
            dlg.refresh_styles()
        except RuntimeError:
            pass  # window already deleted
        except Exception:
            log_swallowed()

    # After Anki has finished applying its own palette.
    QTimer.singleShot(0, _restyle)


def _end_guided_tour_for_profile_close(*_args):
    try:
        from .details.widgets.common.guided_tour import end_for_profile_close

        end_for_profile_close()
    except Exception:
        log_swallowed()


def _close_dialog_for_profile_close(*_args):
    """Close the Deep Dive window before its profile's collection goes away: left open, it
    kept reading a closed collection (and Anki reports it as a window not closed)."""
    global _current_dialog
    dlg = _current_dialog
    if dlg is None:
        return
    try:
        if dlg.isVisible():
            dlg.close()  # parks it (see _on_dialog_finished); _discard_parked_dialog runs next
        if _current_dialog is dlg:
            _current_dialog = None
            dlg.deleteLater()
    except RuntimeError:
        _current_dialog = None  # already deleted
    except Exception:
        log_swallowed()


def _discard_parked_dialog(*_args):
    global _parked_dialog, _parked_signature, _web_deep_dive
    dlg = _parked_dialog
    _parked_dialog = None
    _parked_signature = None
    if dlg is not None:
        try:
            dlg.deleteLater()
        except RuntimeError:
            pass
    wdlg = _web_deep_dive
    if wdlg is not None:
        try:
            if not wdlg.isVisible():
                _web_deep_dive = None
                if hasattr(wdlg, "dispose"):
                    wdlg.dispose()
                wdlg.close()
                wdlg.deleteLater()
            else:
                wdlg._reuse_signature = None
        except RuntimeError:
            _web_deep_dive = None
        except Exception:
            log_swallowed()


def open_details_for(deck=None, period_range=None):
    """Open the Deep Dive on a given deck (or decks) and period.

    deck: a deck id, -1 for deleted cards, a list of deck ids and/or "deleted", or None for the whole collection.
    period_range: a Period value, or None to keep the one the window already uses.
    """
    ids = deck
    if isinstance(ids, list):
        nums = [d for d in ids if isinstance(d, int)]
        if "deleted" in ids and not nums:
            ids = -1
        elif len(ids) == 1 and nums:
            ids = nums[0]
        elif not ids:
            ids = None
    _open_web_on(ids, period_range)


_web_deep_dive = None


def on_show_details():
    """Open the Deep Dive window."""
    open_web_deep_dive()


def _anki_night_mode():
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        return None


def on_sync_did_finish():
    """Trigger integrity check after sync."""
    from .details.logic import log_info
    log_info("Anki sync finished. Scheduling integrity check in 1.5s.", tag="SYNC")
    from .details.logic.history_cache import GlobalHistoryCache
    from aqt.qt import QTimer
    QTimer.singleShot(1500, lambda: GlobalHistoryCache().verify_integrity())


def _web_signature():
    """What the parked web window was built from: the collection state, the selected deck, the theme, and config."""
    try:
        import os

        from .config import addon_config as _addon_config

        cfg_path = getattr(_addon_config(), "_config_path", None)
        cfg_mtime = os.path.getmtime(cfg_path) if cfg_path and os.path.exists(cfg_path) else None
        return (
            mw.col.db.scalar("select mod from col"),
            mw.col.db.scalar("select max(id) from revlog"),
            int(mw.col.decks.selected()),
            _anki_night_mode(),
            _web_files_stamp(),
            cfg_mtime,
        )
    except Exception:
        return None


def _web_files_stamp():
    """The last change of the page's files (a source checkout only): an edited page is loaded again, not reused."""
    from .config import is_dev_build

    if not is_dev_build():
        return None
    import os

    base = os.path.join(os.path.dirname(__file__), "web_ui", "web")
    try:
        return max(os.path.getmtime(os.path.join(r, f)) for r, _d, fs in os.walk(base) for f in fs)
    except ValueError:
        return None


def _open_web_on(ids, period_range):
    """The web window on a deck (0: the whole collection, -1: deleted cards) and a period. Several decks are not a
    scope of the web window: it opens on the whole collection then."""
    from .const import Config

    deck = 0 if ids is None or isinstance(ids, list) else int(ids)
    dlg = _web_deep_dive
    try:
        if dlg is not None and dlg.isVisible():
            dlg.open_scope(deck, period_range)
            dlg.raise_()
            dlg.activateWindow()
            return
    except RuntimeError:
        pass
    # a new window opens on the scope the config holds (window._initial_scope)
    from .details.widgets.pinned.widget_factory.utils import _addon_config

    cfg = _addon_config()
    cfg.config[Config.DETAILS_DEEP_DIVE_IDENTIFIER] = {0: "[[TOTAL]]", -1: "Deleted Cards"}.get(deck, deck)
    if period_range is not None:
        cfg.config[Config.DETAILS_DEEP_DIVE_PERIOD_RANGE] = period_range
    cfg.write_config()
    open_web_deep_dive(fresh=True)


def _close_web_deep_dive_for_profile_close(*_args):
    """The web Deep Dive window goes with its profile: left open, it kept the previous
    profile's data and took the next profile's theme half way (a light profile after a dark one: dark charts and
    backdrop under light bars and text)."""
    global _web_deep_dive
    dlg, _web_deep_dive = _web_deep_dive, None
    if dlg is None:
        return
    try:
        if hasattr(dlg, "dispose"):
            dlg.dispose()
        dlg.close()
        dlg.deleteLater()
    except RuntimeError:
        pass
    except Exception:
        log_swallowed()


def _drop_idle_web_deep_dive(dlg):
    global _web_deep_dive
    if _web_deep_dive is dlg:
        _web_deep_dive = None


def open_web_deep_dive(fresh=False):
    """The Deep Dive window. Kept briefly hidden after closing on desktop (30 s) for instant reopen, then disposed
    to free its Chromium webview memory (disposed immediately on Android/Kioku)."""
    global _web_deep_dive
    try:
        from .web_ui import tour
        from .web_ui.window import WebDeepDiveDialog

        tour.stop()  # the main screen's tour does not run on behind the window

        dlg = _web_deep_dive
        sig = _web_signature()
        if dlg is not None:
            try:
                if getattr(dlg, "_disposed", False):
                    dlg = None
                else:
                    dlg.isVisible()
            except RuntimeError:
                dlg = None  # already deleted
        if not fresh and dlg is not None and getattr(dlg, "_reuse_signature", None) == sig and sig is not None:
            if hasattr(dlg, "_cancel_idle_dispose"):
                dlg._cancel_idle_dispose()
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            return
        if dlg is not None:
            try:
                if hasattr(dlg, "dispose"):
                    dlg.dispose()
                dlg.close()
                dlg.deleteLater()
            except RuntimeError:
                pass
        _web_deep_dive = WebDeepDiveDialog(mw)
        _web_deep_dive._reuse_signature = sig
        _web_deep_dive._on_idle_dispose = _drop_idle_web_deep_dive
        _web_deep_dive.show_when_ready()  # (seen once its page has painted)
    except Exception as e:
        log_error(f"Error opening Deep Dive: {e}")


def on_webview_message(handled, message, context):
    if message == 'sts_show_details':
        on_show_details()
        return (True, None)
    return handled


def on_top_toolbar_did_init_links(links: list, toolbar):
    """Inject the Deep Dive button into Anki's top bar."""
    from .const import Config, ASSETS_DIR
    import os
    import base64

    conf_manager = ConfigManager(mw)
    toolbar_style_key = getattr(Config, "TOOLBAR_BUTTON_STYLE", "Toolbar_Button_Style")
    toolbar_style_logo = getattr(Config, "TOOLBAR_STYLE_LOGO", "logo")
    toolbar_style_text = getattr(Config, "TOOLBAR_STYLE_TEXT", "text")
    toolbar_style_none = getattr(Config, "TOOLBAR_STYLE_NONE", "none")
    button_style = conf_manager.config.get(toolbar_style_key, toolbar_style_logo)

    if button_style == toolbar_style_none or not conf_manager.config.get(Config.SHOW_TOP_TOOLBAR_BUTTON, True):
        return

    if button_style == toolbar_style_text:
        import html as _html

        custom_text = str(conf_manager.config.get(getattr(Config, "TOOLBAR_BUTTON_TEXT", "Toolbar_Button_Text"), "") or "").strip()
        content_html = _html.escape(custom_text or dev_label("Deep Dive"))
    else:
        icon_path = os.path.join(ASSETS_DIR, "logo_icon.svg")
        try:
            with open(icon_path, "rb") as f:
                svg_data = f.read()
            b64_icon = base64.b64encode(svg_data).decode('utf-8')
            icon_url = f"data:image/svg+xml;base64,{b64_icon}"
            content_html = f'<img src="{icon_url}" style="height: 24px; width: 24px;">'
        except Exception:
            content_html = "Deep Dive"

    # The logo needs a slight downward centering, the text needs a bold weight
    extra_style = "font-weight: bold;" if button_style == toolbar_style_text else "transform: translateY(2.5px);"

    html = (
        f'<a class="nav-link" href="#" onclick="pycmd(\'sts_show_details\'); return false;" '
        f'title="{dev_label("Deep Dive Stats")}" style="color: inherit; text-decoration: none; display: inline-flex; align-items: center; padding: 0 10px; {extra_style}">'
        f'{content_html}</a>'
    )

    # Try to insert between "Stats" and "Sync" (links are usually [Decks, Add, Browse, Stats, Sync]).
    if len(links) >= 1:
        links.insert(-1, html)
    else:
        links.append(html)

