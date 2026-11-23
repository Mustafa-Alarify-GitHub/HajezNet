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
import logging
from typing import List, Dict, Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget,
    QListWidgetItem, QStackedWidget, QLabel, QPushButton, QFrame,
    QMessageBox, QApplication
)
from PySide6.QtGui import QIcon, QFont, QCloseEvent

from ui.i18n.translator import Translator
from ui.widgets.floating_monitor import FloatingMonitorWidget
from ui.widgets.tray_icon import SystemTrayManager, create_app_icon
from ui.views.monitor_view import MonitorView
from ui.views.updates_view import UpdatesView
from ui.views.analytics_view import AnalyticsView
from ui.views.settings_view import SettingsView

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
        self.setWindowTitle("HajezNet - حاجز نت")
        self.resize(1100, 720)
        self.setMinimumSize(850, 550)
        self.setWindowIcon(create_app_icon(64))

        # Apply saved theme
        theme = self.storage.get_setting("theme", "dark")
        self.apply_theme(theme)

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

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
        self.lbl_brand.setStyleSheet("font-size: 17px; font-weight: bold; color: #0078D4;")
        self.lbl_tagline = QLabel(self.translator.tr("app_tagline"))
        self.lbl_tagline.setStyleSheet("font-size: 11px; color: #888888;")
        brand_layout.addWidget(self.lbl_brand)
        brand_layout.addWidget(self.lbl_tagline)
        header_layout.addLayout(brand_layout)

        # SSID Connection Badge
        self.lbl_ssid = QLabel("Connected")
        self.lbl_ssid.setProperty("class", "badge-blue")
        header_layout.addWidget(self.lbl_ssid)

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
        self.btn_whitelist_toggle.setCheckable(True)
        self.btn_whitelist_toggle.setChecked(self._whitelist_mode)
        self.btn_whitelist_toggle.clicked.connect(self.toggle_whitelist_mode)
        self._update_whitelist_button_style()
        header_layout.addWidget(self.btn_whitelist_toggle)

        root_layout.addWidget(header_frame)

        # 3. Main Content Split: Sidebar + Stacked Views
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Sidebar List
        self.sidebar = QListWidget()
        self.sidebar.setProperty("class", "sidebar")
        self.sidebar.setFixedWidth(240)

        self.item_monitor = QListWidgetItem(self.translator.tr("nav_monitor"))
        self.item_updates = QListWidgetItem(self.translator.tr("nav_updates"))
        self.item_analytics = QListWidgetItem(self.translator.tr("nav_analytics"))
        self.item_settings = QListWidgetItem(self.translator.tr("nav_settings"))

        self.sidebar.addItem(self.item_monitor)
        self.sidebar.addItem(self.item_updates)
        self.sidebar.addItem(self.item_analytics)
        self.sidebar.addItem(self.item_settings)

        self.sidebar.currentRowChanged.connect(self._on_sidebar_changed)
        content_layout.addWidget(self.sidebar)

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

        content_layout.addWidget(self.stack)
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

        # 3. Connect Traffic Engine Signals
        aggregator = self.traffic_engine._aggregator_thread
        if aggregator:
            aggregator.stats_updated.connect(self._on_stats_updated)
            aggregator.quota_alert.connect(self._on_quota_alert)

        # 4. Start Traffic Engine
        self.traffic_engine.start()

        # Re-connect signals if aggregator was started inside start()
        if self.traffic_engine._aggregator_thread:
            self.traffic_engine._aggregator_thread.stats_updated.connect(self._on_stats_updated)
            self.traffic_engine._aggregator_thread.quota_alert.connect(self._on_quota_alert)

        # 5. Periodic Network & Profile Checker (every 4 seconds)
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self._check_network_profile)
        self.net_timer.start(4000)
        self._check_network_profile()

    def apply_theme(self, theme_name: str):
        styles_dir = os.path.join(os.path.dirname(__file__), "styles")
        qss_file = os.path.join(styles_dir, f"{theme_name}.qss")
        if os.path.exists(qss_file):
            try:
                with open(qss_file, "r", encoding="utf-8") as f:
                    qss = f.read()
                app = QApplication.instance()
                if app:
                    app.setStyleSheet(qss)
                logger.info(f"Theme {theme_name} applied.")
            except Exception as e:
                logger.error(f"Failed to apply theme {theme_name}: {e}")

    def retranslate_ui(self):
        self.lbl_brand.setText(self.translator.tr("app_name"))
        self.lbl_tagline.setText(self.translator.tr("app_tagline"))
        self.lbl_admin_warning.setText(self.translator.tr("admin_required_banner"))
        self.btn_elevate.setText(self.translator.tr("btn_elevate"))

        self.item_monitor.setText(self.translator.tr("nav_monitor"))
        self.item_updates.setText(self.translator.tr("nav_updates"))
        self.item_analytics.setText(self.translator.tr("nav_analytics"))
        self.item_settings.setText(self.translator.tr("nav_settings"))

        self._update_whitelist_button_style()

    def _on_sidebar_changed(self, row: int):
        self.stack.setCurrentIndex(row)
        if row == 2:
            self.view_analytics.refresh()

    def _on_stats_updated(self, stats_list: List[Dict[str, Any]], dl_speed: float, ul_speed: float):
        # Update header speed badges
        dl_str = self.translator.format_speed(dl_speed)
        ul_str = self.translator.format_speed(ul_speed)
        self.lbl_dl_badge.setText(f"DL: {dl_str}")
        self.lbl_ul_badge.setText(f"UL: {ul_str}")

        # Update Live Monitor View
        self.view_monitor.update_data(stats_list)

        # Update Floating Mini-Widget
        today_dl, today_ul = self.storage.get_today_total_traffic()
        today_total = today_dl + today_ul
        self.floating_widget.update_stats(dl_speed, ul_speed, today_total)

        # Update Tray Tooltip
        self.tray_mgr.update_tooltip(dl_speed, ul_speed)

        # If Whitelist mode is active, enforce outbound firewall block for non-whitelisted apps
        if self._whitelist_mode:
            active_exes = {s["exe_path"] for s in stats_list if s.get("exe_path")}
            whitelisted = self.storage.get_whitelisted_apps()
            self.firewall.apply_whitelist_mode(whitelisted, active_exes)

    def _on_quota_alert(self, alert_type: str, msg: str):
        is_warn = (alert_type != "info")
        self.tray_mgr.show_notification("HajezNet Data Alert", msg, is_warning=is_warn)

    def _check_network_profile(self):
        info = self.net_mgr.check_and_apply_auto_profile()
        conn = info["connection"]
        ssid = conn["ssid"]
        med = conn["medium"]

        self.lbl_ssid.setText(f"{self.translator.tr('status_connected')}: {ssid} ({med})")

        # Auto-engage Whitelist Mode if connecting to configured Hotspot
        if info["changed"] and info["should_whitelist"] and not self._whitelist_mode:
            self.toggle_whitelist_mode()
            self.tray_mgr.show_notification("HajezNet", self.translator.tr("hotspot_auto_msg"))

    def toggle_whitelist_mode(self):
        self._whitelist_mode = not self._whitelist_mode
        self.storage.set_setting("whitelist_mode_enabled", self._whitelist_mode)
        self._update_whitelist_button_style()
        self.tray_mgr.update_whitelist_state(self._whitelist_mode)

        if not self._whitelist_mode:
            # Revert whitelist blocks (keep individual user blocks)
            all_rules = self.storage.get_all_app_rules()
            individually_blocked = {p for p, r in all_rules.items() if r.get("block_mode", 0) > 0}
            self.firewall.disable_whitelist_mode(individually_blocked)

    def _update_whitelist_button_style(self):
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
        self.view_updates.refresh_metered_status()
        self.view_updates.refresh_updaters()
        self.view_analytics.refresh()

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
