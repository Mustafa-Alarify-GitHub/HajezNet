"""
HajezNet - Main Application Window
Coordinates:
- Sidebar navigation and view switching (Monitor, Updates, Analytics, Settings)
- Status header (Connected SSID, Whitelist Mode Kill-Switch, Speed Badges)
- UAC elevation notification banner
- Mini Floating Widget and System Tray Icon
- Clean shutdown and fail-safe driver release
"""

import os
import sys
from html import escape
import logging
from typing import List, Dict, Any

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget,
    QListWidgetItem, QStackedWidget, QLabel, QPushButton, QFrame,
    QMessageBox, QApplication
)
from PySide6.QtGui import QIcon, QFont, QCloseEvent, QDesktopServices

from ui.i18n.translator import Translator
from ui.widgets.floating_monitor import FloatingMonitorWidget
from ui.widgets.tray_icon import SystemTrayManager, create_app_icon
from ui.widgets.dashboard import Caption, Waves, symbol_icon
from ui.views.monitor_view import MonitorView
from ui.views.updates_view import UpdatesView
from ui.views.analytics_view import AnalyticsView
from ui.views.settings_view import SettingsView

from core.saver import Saver
from ui.views.rule_history import RuleHistory
from core.admin import is_admin, request_admin_elevation
from core.traffic_engine import TrafficEngine
from core.network_profiles import NetworkProfileManager
from core.firewall import FirewallManager
from db.storage import Storage

logger = logging.getLogger("HajezNet.MainWindow")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.translator = Translator.get_instance()
        self.storage = Storage.get_instance()
        self.firewall = FirewallManager.get_instance()
        self.net_mgr = NetworkProfileManager.get_instance()
        self.traffic_engine = TrafficEngine.get_instance()

        self.saver = Saver(self.storage, self.firewall)
        pending = self.saver.trial()
        if pending:
            try:
                self.saver.expire(pending["token"], interrupted=True)
            except Exception:
                logger.exception("Pending rollback will retry")
        self._whitelist_mode = bool(self.storage.get_setting("whitelist_mode_enabled", False))
        self._minimized_to_tray_notified = False
        self.floating_widget = None
        self.tray_mgr = None

        self._init_window()
        self._init_ui()
        self._init_subsystems()
        self.retranslate_ui()
        self.translator.language_changed.connect(self.retranslate_ui)

    def _init_window(self):
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("HajezNet - حاجز نت")
        self.resize(1360, 790)
        self.setMinimumSize(850, 550)
        self.setWindowIcon(create_app_icon(64))

        # Apply saved theme
        theme = self.storage.get_setting("theme", "dark")
        self.apply_theme(theme)

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        central_widget.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.caption = Caption(self)
        root_layout.addWidget(self.caption)

        # 1. Admin Elevation Banner (only shown if not running elevated)
        self.admin_banner = QFrame()
        self.admin_banner.setProperty("class", "admin-banner")
        banner_layout = QHBoxLayout(self.admin_banner)
        banner_layout.setContentsMargins(16, 8, 16, 8)

        self.lbl_admin_warning = QLabel(self.translator.tr("admin_required_banner"))
        self.lbl_admin_warning.setStyleSheet("font-weight: bold; color: #D4A000;")
        banner_layout.addWidget(self.lbl_admin_warning)
        banner_layout.addStretch()

        self.btn_elevate = QPushButton(self.translator.tr("btn_elevate"))
        self.btn_elevate.setProperty("class", "btn-primary")
        self.btn_elevate.clicked.connect(self._on_elevate_clicked)
        banner_layout.addWidget(self.btn_elevate)

        root_layout.addWidget(self.admin_banner)
        if is_admin():
            self.admin_banner.hide()

        # 2. Header Bar
        header_frame = QFrame()
        header_frame.setObjectName("headerFrame")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(14)

        # Brand
        brand_layout = QVBoxLayout()
        self.lbl_brand = QLabel(self.translator.tr("app_name"))
        self.lbl_brand.setStyleSheet("font-size: 20px; font-weight: bold;")
        self.lbl_tagline = QLabel(self.translator.tr("app_tagline"))
        self.lbl_tagline.setStyleSheet("font-size: 11px; color: #888888;")
        self.lbl_brand.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.lbl_tagline.setAlignment(Qt.AlignmentFlag.AlignLeft)
        brand_layout.addWidget(self.lbl_brand)
        brand_layout.addWidget(self.lbl_tagline)
        self.lbl_tagline.setWordWrap(True)

        # SSID Connection Badge
        connection = QFrame()
        connection.setObjectName("connectionBadge")
        connection_layout = QHBoxLayout(connection)
        connection_layout.setContentsMargins(12, 0, 12, 0)
        connection_icon = QLabel()
        connection_icon.setPixmap(symbol_icon(0xe839, "#328bed", 19).pixmap(19, 19))
        self.lbl_ssid = QLabel()
        self.lbl_ssid.setTextFormat(Qt.TextFormat.RichText)
        connection_layout.addWidget(connection_icon)
        connection_layout.addWidget(self.lbl_ssid)
        header_layout.addWidget(connection)

        header_layout.addStretch()

        # Aggregate Speed Badges
        self.lbl_dl_badge = QLabel("DL: 0.0 KB/s")
        self.lbl_dl_badge.setProperty("class", "badge-green")
        header_layout.addWidget(self.lbl_dl_badge)

        self.lbl_ul_badge = QLabel("UL: 0.0 KB/s")
        self.lbl_ul_badge.setProperty("class", "badge-blue")
        header_layout.addWidget(self.lbl_ul_badge)

        # Whitelist / Hotspot Master Switch
        self.btn_whitelist_toggle = QPushButton(self.translator.tr("toggle_whitelist"))
        self.btn_whitelist_toggle.setIcon(symbol_icon(0xea18, "#ffffff", 18))
        self.btn_whitelist_toggle.setCheckable(True)
        self.btn_whitelist_toggle.setChecked(self._whitelist_mode)
        self.btn_whitelist_toggle.clicked.connect(self.toggle_whitelist_mode)
        self._update_whitelist_button_style()
        header_layout.addWidget(self.btn_whitelist_toggle)



        # 3. Main Content Split: Sidebar + Stacked Views
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Sidebar List
        self.sidebar = QListWidget()
        self.sidebar.setProperty("class", "sidebar")

        self.item_monitor = QListWidgetItem(self.translator.tr("nav_monitor"))
        self.item_updates = QListWidgetItem(self.translator.tr("nav_updates"))
        self.item_analytics = QListWidgetItem(self.translator.tr("nav_analytics"))
        self.item_settings = QListWidgetItem(self.translator.tr("nav_settings"))

        self.sidebar.addItem(self.item_monitor)
        self.sidebar.addItem(self.item_updates)
        self.sidebar.addItem(self.item_analytics)
        self.sidebar.addItem(self.item_settings)

        self.sidebar.currentRowChanged.connect(self._on_sidebar_changed)
        rail = Waves("#187bea", rail=True)
        rail.setObjectName("navigationRail")
        self.rail = rail
        rail.setFixedWidth(232)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(12, 24, 12, 16)
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(36, 36))
        identity = QHBoxLayout()
        identity.addWidget(logo)
        identity.addLayout(brand_layout, 1)
        rail_layout.addLayout(identity)
        rail_layout.addSpacing(22)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rail_layout.addWidget(self.sidebar, 1)
        self.btn_theme = QPushButton()
        self.btn_theme.clicked.connect(self._switch_theme)
        self.btn_history = QPushButton()
        self.btn_history.clicked.connect(lambda: self.show_rule_history())
        rail_layout.addWidget(self.btn_history)
        header_layout.insertWidget(2, self.btn_theme)
        self.btn_theme.setFixedSize(40, 36)
        self.btn_theme.setStyleSheet("padding: 0; font-size: 21px;")
        self.btn_restore = QPushButton()
        rail_layout.addWidget(self.btn_restore)
        rail_layout.addSpacing(16)
        self.lbl_developer = QLabel()
        self.lbl_developer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_developer.setWordWrap(True)
        rail_layout.addWidget(self.lbl_developer)
        self.btn_developer_site = QPushButton("firesoft.dev")
        self.btn_developer_site.setObjectName("developerSite")
        self.btn_developer_site.setFlat(True)
        self.btn_developer_site.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_developer_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://firesoft.dev/")))
        rail_layout.addWidget(self.btn_developer_site)
        content_layout.addWidget(rail)

        # Stacked Views
        self.stack = QStackedWidget()

        self.view_monitor = MonitorView(self)
        self.view_updates = UpdatesView(self)
        self.view_analytics = AnalyticsView(self)
        self.view_settings = SettingsView(self, self)

        self.stack.addWidget(self.view_monitor)
        self.stack.addWidget(self.view_updates)
        self.stack.addWidget(self.view_analytics)
        self.stack.addWidget(self.view_settings)

        self.btn_restore.clicked.connect(self.view_settings._on_factory_reset_clicked)
        column = QVBoxLayout()
        column.setSpacing(0)
        column.addWidget(header_frame)
        self.trial_bar = QFrame()
        trial_layout = QHBoxLayout(self.trial_bar)
        self.trial_label = QLabel()
        self.trial_label.setWordWrap(True)
        trial_layout.addWidget(self.trial_label, 1)
        self.btn_confirm = QPushButton()
        self.btn_confirm.clicked.connect(self.confirm_trial)
        trial_layout.addWidget(self.btn_confirm)
        self.btn_cancel_trial = QPushButton()
        self.btn_cancel_trial.clicked.connect(self.toggle_whitelist_mode)
        trial_layout.addWidget(self.btn_cancel_trial)
        self.trial_bar.hide()
        column.addWidget(self.trial_bar)
        column.addWidget(self.stack, 1)
        content_layout.addLayout(column, 1)
        root_layout.addLayout(content_layout)

        self.sidebar.setCurrentRow(0)

    def _init_subsystems(self):
        # 1. Floating Mini Widget
        self.floating_widget = FloatingMonitorWidget(self)
        show_floating = bool(self.storage.get_setting("floating_widget_visible", True))
        if show_floating:
            self.floating_widget.show()

        # 2. System Tray
        self.tray_mgr = SystemTrayManager(self)
        self.tray_mgr.update_whitelist_state(self._whitelist_mode)

        self.traffic_engine.start()
        aggregator = self.traffic_engine._aggregator_thread
        aggregator.stats_updated.connect(self._on_stats_updated)
        aggregator.quota_alert.connect(self._on_quota_alert)

        # 5. Periodic Network & Profile Checker (every 4 seconds)
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self._check_network_profile)
        self.trial_timer = QTimer(self)
        self.trial_timer.timeout.connect(self.sync_saver)
        self.trial_timer.start(500)
        self.net_timer.start(4000)
        self._check_network_profile()

    def _switch_theme(self):
        combo = self.view_settings.combo_theme
        combo.setCurrentIndex(1 - combo.currentIndex())

    def apply_theme(self, theme_name: str):
        styles_dir = os.path.join(os.path.dirname(__file__), "styles")
        qss_file = os.path.join(styles_dir, f"{theme_name}.qss")
        if os.path.exists(qss_file):
            try:
                with open(qss_file, "r", encoding="utf-8") as f:
                    qss = f.read()
                app = QApplication.instance()
                if app:
                    app.setProperty("hajezTheme", theme_name)
                    app.setStyleSheet(qss)
                    if hasattr(self, "btn_theme"):
                        self.btn_theme.setText("☾" if theme_name == "light" else "☼")
                logger.info(f"Theme {theme_name} applied.")
            except Exception as e:
                logger.error(f"Failed to apply theme {theme_name}: {e}")

    def retranslate_ui(self):
        self.btn_history.setText(self.translator.tr("rule_history"))
        self.btn_confirm.setText(self.translator.tr("trial_keep"))
        self.btn_cancel_trial.setText(self.translator.tr("trial_cancel"))
        self.btn_restore.setText(self.translator.tr("btn_factory_reset"))
        self.btn_theme.setText("☾" if self.storage.get_setting("theme", "dark") == "light" else "☼")
        self.btn_theme.setToolTip(self.translator.tr("theme_switch"))
        self.btn_theme.setAccessibleName(self.btn_theme.toolTip())
        for button, key in zip(self.caption.controls, ("window_min", "window_size", "window_close")):
            button.setAccessibleName(self.translator.tr(key))
            button.setToolTip(button.accessibleName())
        for page in (self.view_settings, self.view_updates, self.view_analytics):
            page.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.translator.current_language == "ar"
                                    else Qt.LayoutDirection.LeftToRight)
        self.lbl_brand.setText(self.translator.tr("app_name"))
        self.lbl_tagline.setText(self.translator.tr("app_tagline"))
        self.lbl_developer.setText(self.translator.tr("developed_by_firesoft"))
        self.btn_developer_site.setToolTip(self.translator.tr("visit_firesoft"))
        self.btn_developer_site.setAccessibleName(self.btn_developer_site.toolTip())
        self.lbl_admin_warning.setText(self.translator.tr("admin_required_banner"))
        self.btn_elevate.setText(self.translator.tr("btn_elevate"))

        for item, code, key in ((self.item_monitor, 0xe9d9, "nav_monitor"), (self.item_updates, 0xe80a, "nav_updates"),
                                (self.item_analytics, 0xe9ec, "nav_analytics"), (self.item_settings, 0xe713, "nav_settings")):
            item.setIcon(symbol_icon(code, "#6598c8"))
            item.setText(self.translator.tr(key))
        self._update_whitelist_button_style()

    def _on_sidebar_changed(self, row: int):
        self.stack.setCurrentIndex(row)
        if row == 2:
            self.view_analytics.refresh()

    def _on_stats_updated(self, stats_list: List[Dict[str, Any]], dl_speed: float, ul_speed: float):
        # Update header speed badges
        dl_str = self.translator.format_speed(dl_speed)
        ul_str = self.translator.format_speed(ul_speed)
        self.lbl_dl_badge.setText(f"↓  DL: {dl_str}")
        self.lbl_ul_badge.setText(f"↑  UL: {ul_str}")

        # Update Live Monitor View
        self.view_monitor.update_data(stats_list)
        dl, ul = self.traffic_engine.session_totals
        for key, value in (("col_session", dl + ul), ("session_dl", dl), ("session_ul", ul)):
            self.view_monitor.metrics[key][1].setText(self.translator.format_bytes(value))
        if not self.traffic_engine.windivert_active:
            for badge in (self.lbl_dl_badge, self.lbl_ul_badge):
                badge.setText("—")
                badge.setToolTip(self.translator.tr("capture_off"))

        # Update Floating Mini-Widget
        today_dl, today_ul = self.storage.get_today_total_traffic()
        today_total = today_dl + today_ul
        self.floating_widget.update_stats(dl_speed, ul_speed, today_total)
        self.view_monitor.usage_summary.setText(
            f"{self.lbl_dl_badge.text()}      {self.lbl_ul_badge.text()}\n"
            f"{self.translator.tr('col_today')}  {self.translator.format_bytes(today_total)}"
        )

        # Update Tray Tooltip
        self.tray_mgr.update_tooltip(dl_speed, ul_speed)

        # If Whitelist mode is active, enforce outbound firewall block for non-whitelisted apps
        if self._whitelist_mode:
            active_exes = {s["exe_path"] for s in stats_list if s.get("exe_path")}
            try:
                self.saver.enforce(active_exes)
            except Exception:
                logger.exception("Saver enforcement failed")

    def _on_quota_alert(self, alert_type: str, msg: str):
        is_warn = (alert_type != "info")
        self.tray_mgr.show_notification("HajezNet Data Alert", msg, is_warning=is_warn)

    def _check_network_profile(self):
        info = self.net_mgr.check_and_apply_auto_profile()
        conn = info["connection"]
        ssid = conn["ssid"]
        med = conn["medium"]

        if med == "Disconnected":
            self.lbl_ssid.setText(self.translator.tr("status_disconnected"))
            self.lbl_ssid.setToolTip("")
        else:
            from PySide6.QtGui import QFontMetrics
            name = escape(QFontMetrics(self.lbl_ssid.font()).elidedText(ssid, Qt.TextElideMode.ElideRight, 140))
            status = escape(self.translator.tr("status_connected"))
            self.lbl_ssid.setText(f'<span dir="ltr">{name}</span>'
                                  f' &nbsp;<span style="color:#2aad69">{status} · ●</span>')
            self.lbl_ssid.setToolTip(f"{ssid} ({med}) · {conn.get('ip_address', '')}")

        # Auto-engage Whitelist Mode if connecting to configured Hotspot
        skipped = self.storage.get_setting("saver_skipped", None)
        if info["changed"] and skipped and skipped != ssid:
            self.storage.set_setting("saver_skipped", None)
        if info["changed"] and info["should_whitelist"] and not self._whitelist_mode and skipped != ssid:
            self.toggle_whitelist_mode(network=ssid)

    def show_rule_history(self, path=""):
        RuleHistory(self, path).exec()

    def sync_saver(self):
        trial = self.saver.trial()
        if trial:
            remaining = self.saver.remaining(trial)
            if not remaining:
                try:
                    self.saver.expire(trial["token"])
                except Exception:
                    logger.exception("Rollback pending")
            self.trial_label.setText(self.translator.tr("trial_count").format(remaining))
        self.trial_bar.setVisible(bool(self.saver.trial()))
        enabled = bool(self.storage.get_setting("whitelist_mode_enabled", False))
        if self._whitelist_mode != enabled:
            self._whitelist_mode = enabled
            self._update_whitelist_button_style()
            self.tray_mgr.update_whitelist_state(enabled)

    def confirm_trial(self):
        trial = self.saver.trial()
        if trial:
            self.saver.confirm(trial["token"])
        self.sync_saver()

    def toggle_whitelist_mode(self, checked=False, *, network=""):
        try:
            if self._whitelist_mode or self.saver.trial():
                self.saver.stop()
            elif self.saver.begin(network):
                self.show_and_activate()
        except Exception as exc:
            QMessageBox.warning(self, self.translator.tr("toggle_whitelist"),
                                self.translator.tr("saver_failed") + "\n" + str(exc))
        self.sync_saver()
        self._update_whitelist_button_style()

    def _update_whitelist_button_style(self):
        self.btn_whitelist_toggle.setChecked(self._whitelist_mode)
        if self._whitelist_mode:
            self.btn_whitelist_toggle.setText(self.translator.tr("status_whitelist_on"))
            self.btn_whitelist_toggle.setProperty("class", "btn-danger")
        else:
            self.btn_whitelist_toggle.setText(self.translator.tr("toggle_whitelist"))
            self.btn_whitelist_toggle.setProperty("class", "btn-primary")

        self.btn_whitelist_toggle.style().unpolish(self.btn_whitelist_toggle)
        self.btn_whitelist_toggle.style().polish(self.btn_whitelist_toggle)

    def toggle_floating_widget(self):
        if self.floating_widget.isVisible():
            self.floating_widget.hide()
            self.storage.set_setting("floating_widget_visible", False)
        else:
            self.floating_widget.show()
            self.storage.set_setting("floating_widget_visible", True)

    def _on_elevate_clicked(self):
        if request_admin_elevation():
            # If elevation launched successfully, exit this non-admin instance cleanly
            self.clean_exit()

    def show_and_activate(self):
        self.showNormal()
        self.activateWindow()

    def refresh_all_views(self):
        for card in self.view_updates._service_cards:
            card.refresh()
        self.view_updates.refresh_metered_status()
        self.view_updates.refresh_updaters()
        self.view_analytics.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "rail"):
            self.rail.setFixedWidth(max(185, min(285, round(self.width() / 6))))

    def changeEvent(self, event):
        super().changeEvent(event)
        if hasattr(self, "caption") and event.type() == event.Type.WindowStateChange:
            self.caption.controls[1].setText("❐" if self.isMaximized() else "□")

    def nativeEvent(self, kind, message):
        # Give Windows the physical edge coordinates for native border resizing.
        if sys.platform == "win32" and not self.isMaximized() and not self.isFullScreen():
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x84:  # WM_NCHITTEST
                rect = wintypes.RECT()
                if ctypes.windll.user32.GetWindowRect(msg.hWnd, ctypes.byref(rect)):
                    x = ctypes.c_short(msg.lParam & 0xffff).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xffff).value
                    border = round(5 * self.devicePixelRatioF())
                    if rect.left <= x < rect.right and rect.top <= y < rect.bottom:
                        horizontal = -1 if x < rect.left+border else int(x >= rect.right-border)
                        vertical = -1 if y < rect.top+border else int(y >= rect.bottom-border)
                        hit = {(-1,-1):13, (0,-1):12, (1,-1):14, (-1,0):10,
                               (1,0):11, (-1,1):16, (0,1):15, (1,1):17}.get((horizontal, vertical))
                        if hit:
                            return True, hit
        return super().nativeEvent(kind, message)

    def closeEvent(self, event: QCloseEvent):
        # Minimize to system tray on close instead of exiting
        if self.tray_mgr.tray_icon.isVisible():
            if not self._minimized_to_tray_notified:
                self.tray_mgr.show_notification(
                    "HajezNet",
                    "Application is minimized to the system tray and continuing background protection."
                )
                self._minimized_to_tray_notified = True
            self.hide()
            event.ignore()
        else:
            self.clean_exit()
            event.accept()

    def clean_exit(self):
        logger.info("Executing clean exit...")
        self.traffic_engine.shutdown()
        QApplication.instance().quit()
