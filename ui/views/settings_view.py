"""
HajezNet - Application Settings & Preferences View
Provides:
- Language switcher (Arabic RTL & English LTR)
- Theme switcher (Windows 11 Dark / Light)
- Data quota & spike alert configuration
- Floating Mini-Widget toggle
- Hotspot networks manager
- System Process Guard information
- One-Click Factory Restore (Reset All to Windows Defaults)
"""

import logging
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QComboBox, QSpinBox, QCheckBox, QPushButton, QMessageBox,
    QScrollArea, QFormLayout
)

from ui.i18n.translator import Translator
from db.storage import Storage
from core.windows_updates import WindowsUpdateManager

logger = logging.getLogger("HajezNet.SettingsView")


class SettingsView(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.translator = Translator.get_instance()
        self.storage = Storage.get_instance()
        self.update_mgr = WindowsUpdateManager.get_instance()

        self._init_ui()
        self._load_settings()
        self.translator.language_changed.connect(self.retranslate_ui)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(16)

        self.lbl_title = QLabel(self.translator.tr("settings_title"))
        self.lbl_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #0078D4;")
        layout.addWidget(self.lbl_title)

        # 1. Appearance & Language Card
        app_card = QFrame()
        app_card.setProperty("class", "card")
        app_layout = QFormLayout(app_card)
        app_layout.setSpacing(12)

        self.lbl_lang = QLabel(self.translator.tr("setting_language"))
        self.combo_lang = QComboBox()
        self.combo_lang.addItem("العربية (Arabic - RTL)", "ar")
        self.combo_lang.addItem("English (LTR)", "en")
        self.combo_lang.currentIndexChanged.connect(self._on_language_changed)
        app_layout.addRow(self.lbl_lang, self.combo_lang)

        self.lbl_theme = QLabel(self.translator.tr("setting_theme"))
        self.combo_theme = QComboBox()
        self.combo_theme.addItem(self.translator.tr("theme_dark"), "dark")
        self.combo_theme.addItem(self.translator.tr("theme_light"), "light")
        self.combo_theme.currentIndexChanged.connect(self._on_theme_changed)
        app_layout.addRow(self.lbl_theme, self.combo_theme)

        self.chk_floating = QCheckBox(self.translator.tr("setting_floating_widget"))
        self.chk_floating.toggled.connect(self._on_floating_toggled)
        app_layout.addRow("", self.chk_floating)

        layout.addWidget(app_card)

        # 2. Data Caps & Alerts Card
        quota_card = QFrame()
        quota_card.setProperty("class", "card")
        quota_layout = QFormLayout(quota_card)
        quota_layout.setSpacing(12)

        self.lbl_daily_cap = QLabel(self.translator.tr("quota_daily") + " (MB):")
        self.spin_daily_cap = QSpinBox()
        self.spin_daily_cap.setRange(0, 100000)
        self.spin_daily_cap.setSuffix(" MB")
        self.spin_daily_cap.valueChanged.connect(lambda v: self.storage.set_setting("daily_cap_mb", v))
        quota_layout.addRow(self.lbl_daily_cap, self.spin_daily_cap)

        self.lbl_spike_thresh = QLabel(self.translator.tr("setting_spike_alert"))
        self.spin_spike = QSpinBox()
        self.spin_spike.setRange(100, 100000)
        self.spin_spike.setSuffix(" KB/s")
        self.spin_spike.valueChanged.connect(lambda v: self.storage.set_setting("spike_alert_threshold_kbps", v))
        quota_layout.addRow(self.lbl_spike_thresh, self.spin_spike)

        layout.addWidget(quota_card)

        # 3. System Process Protection Guard Card
        guard_card = QFrame()
        guard_card.setProperty("class", "card")
        g_layout = QVBoxLayout(guard_card)
        g_layout.setSpacing(6)

        self.lbl_guard_title = QLabel(self.translator.tr("system_guard_title"))
        self.lbl_guard_title.setStyleSheet("font-weight: bold; font-size: 14px;")
        g_layout.addWidget(self.lbl_guard_title)

        self.lbl_guard_desc = QLabel(self.translator.tr("system_guard_desc"))
        self.lbl_guard_desc.setStyleSheet("color: #888888; font-size: 12px;")
        self.lbl_guard_desc.setWordWrap(True)
        g_layout.addWidget(self.lbl_guard_desc)

        lbl_guard_status = QLabel("Active & Enforcing Confirmation on Critical Processes")
        lbl_guard_status.setProperty("class", "badge-green")
        g_layout.addWidget(lbl_guard_status)

        layout.addWidget(guard_card)

        # 4. Factory Reset Card (Reset All to Windows Defaults)
        reset_card = QFrame()
        reset_card.setProperty("class", "card")
        r_layout = QVBoxLayout(reset_card)
        r_layout.setSpacing(8)

        self.lbl_reset_title = QLabel(self.translator.tr("factory_reset_title"))
        self.lbl_reset_title.setStyleSheet("font-weight: bold; font-size: 14px; color: #E74C3C;")
        r_layout.addWidget(self.lbl_reset_title)

        self.lbl_reset_desc = QLabel(self.translator.tr("factory_reset_desc"))
        self.lbl_reset_desc.setStyleSheet("color: #888888; font-size: 12px;")
        self.lbl_reset_desc.setWordWrap(True)
        r_layout.addWidget(self.lbl_reset_desc)

        self.btn_reset = QPushButton(self.translator.tr("btn_factory_reset"))
        self.btn_reset.setProperty("class", "btn-danger")
        self.btn_reset.setFixedHeight(36)
        self.btn_reset.clicked.connect(self._on_factory_reset_clicked)
        r_layout.addWidget(self.btn_reset)

        layout.addWidget(reset_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _load_settings(self):
        curr_lang = self.storage.get_setting("language", "ar")
        idx = self.combo_lang.findData(curr_lang)
        if idx >= 0:
            self.combo_lang.blockSignals(True)
            self.combo_lang.setCurrentIndex(idx)
            self.combo_lang.blockSignals(False)

        curr_theme = self.storage.get_setting("theme", "dark")
        idx_t = self.combo_theme.findData(curr_theme)
        if idx_t >= 0:
            self.combo_theme.blockSignals(True)
            self.combo_theme.setCurrentIndex(idx_t)
            self.combo_theme.blockSignals(False)

        floating_visible = bool(self.storage.get_setting("floating_widget_visible", True))
        self.chk_floating.blockSignals(True)
        self.chk_floating.setChecked(floating_visible)
        self.chk_floating.blockSignals(False)

        daily_cap = int(self.storage.get_setting("daily_cap_mb", 1000))
        self.spin_daily_cap.setValue(daily_cap)

        spike = int(self.storage.get_setting("spike_alert_threshold_kbps", 5000))
        self.spin_spike.setValue(spike)

    def retranslate_ui(self):
        self.lbl_title.setText(self.translator.tr("settings_title"))
        self.lbl_lang.setText(self.translator.tr("setting_language"))
        self.lbl_theme.setText(self.translator.tr("setting_theme"))
        self.chk_floating.setText(self.translator.tr("setting_floating_widget"))
        self.lbl_daily_cap.setText(self.translator.tr("quota_daily") + " (MB):")
        self.lbl_spike_thresh.setText(self.translator.tr("setting_spike_alert"))
        self.lbl_guard_title.setText(self.translator.tr("system_guard_title"))
        self.lbl_guard_desc.setText(self.translator.tr("system_guard_desc"))
        self.lbl_reset_title.setText(self.translator.tr("factory_reset_title"))
        self.lbl_reset_desc.setText(self.translator.tr("factory_reset_desc"))
        self.btn_reset.setText(self.translator.tr("btn_factory_reset"))

    def _on_language_changed(self, index):
        lang_code = self.combo_lang.itemData(index)
        self.storage.set_setting("language", lang_code)
        self.translator.switch_language(lang_code)

    def _on_theme_changed(self, index):
        theme = self.combo_theme.itemData(index)
        self.storage.set_setting("theme", theme)
        self.main_window.apply_theme(theme)

    def _on_floating_toggled(self, checked: bool):
        self.storage.set_setting("floating_widget_visible", checked)
        widget = getattr(self.main_window, "floating_widget", None)
        if widget:
            if checked:
                widget.show()
            else:
                widget.hide()

    def _on_factory_reset_clicked(self):
        reply = QMessageBox.warning(
            self,
            self.translator.tr("factory_reset_title"),
            self.translator.tr("confirm_reset_msg"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            include_legacy = False
            if any(self.storage.get_system_backup(k) for k in ("services", "metered_registry")):
                include_legacy = QMessageBox.question(self, self.translator.tr("factory_reset_title"),
                    self.translator.tr("legacy_restore"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
            window = self.main_window
            window._whitelist_mode = False
            window._update_whitelist_button_style()
            window.tray_mgr.update_whitelist_state(False)
            window.traffic_engine.limiters = {}
            for card in window.view_updates._service_cards:
                card.temp_timer.stop()
            try:
                removed, errors = self.update_mgr.reset_all_to_defaults(include_legacy)
            except Exception as exc:
                removed, errors = 0, [str(exc)]
            window.refresh_all_views()
            title = self.translator.tr("factory_reset_title")
            if errors:
                QMessageBox.warning(self, title, self.translator.tr("restore_failed") + "\n" + "\n".join(errors))
            else:
                QMessageBox.information(self, title, self.translator.tr("restored").format(removed))
