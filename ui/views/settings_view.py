"""Application preferences, traffic alerts, and network recovery."""

from PySide6.QtCore import Qt, QRectF, QSignalBlocker
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame,
    QComboBox, QSpinBox, QCheckBox, QPushButton, QMessageBox,
    QScrollArea,
)

from ui.i18n.translator import Translator
from db.storage import Storage
from core.windows_updates import WindowsUpdateManager

class SettingsSwitch(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(42, 27)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        light = QApplication.instance().property("hajezTheme") == "light"
        checked = self.isChecked()
        on_right = checked != (self.layoutDirection() == Qt.LayoutDirection.RightToLeft)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor("#147df5" if checked else "#31435d")
        if light and not checked:
            track = QColor("#647890")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(2, 4, 38, 19), 9.5, 9.5)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(24 if on_right else 5, 7, 13, 13))
        if self.hasFocus():
            painter.setPen(QPen(QColor("#0067c0" if light else "#80bbff"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(0.5, 2.5, 41, 22), 11, 11)
        painter.end()


class SettingsView(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.translator = Translator.get_instance()
        self.storage = Storage.get_instance()
        self.update_mgr = WindowsUpdateManager.get_instance()
        self._alert_fields = []

        self._init_ui()
        self._load_settings()
        self.translator.language_changed.connect(self.retranslate_ui)

    def _init_ui(self):
        self.setObjectName("settingsPage")
        self._labels = []
        self._toggles = []
        self._columns = 0

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("settingsScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        outer = QHBoxLayout(container)
        outer.setContentsMargins(20, 20, 20, 24)
        body = QWidget()
        body.setMaximumWidth(1120)
        outer.addStretch()
        outer.addWidget(body, 100, Qt.AlignmentFlag.AlignTop)
        outer.addStretch()

        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self._label("nav_settings", "pageTitle"))
        self.sections = QGridLayout()
        self.sections.setSpacing(16)
        layout.addLayout(self.sections)

        alerts, alerts_layout = self._card("settings_alerts")
        self.spin_daily_cap = self._limit_field(1, " MB")
        self.chk_daily_cap = self._alert_row(
            alerts_layout, "settings_daily_alert", "settings_daily_alert_desc", self.spin_daily_cap,
            "daily_cap_alert_enabled", "daily_cap_mb",
        )
        self._divider(alerts_layout)
        self.spin_spike = self._limit_field(100, " KB/s")
        self.chk_spike = self._alert_row(
            alerts_layout, "settings_spike_alert", "settings_spike_alert_desc", self.spin_spike,
            "spike_alert_enabled", "spike_alert_threshold_kbps",
        )

        appearance, appearance_layout = self._card("settings_appearance")
        self.combo_lang = QComboBox()
        self.combo_lang.setFixedWidth(148)
        self.combo_lang.addItem("العربية", "ar")
        self.combo_lang.addItem("English", "en")
        self.combo_lang.currentIndexChanged.connect(self._on_language_changed)
        self._preference_row(appearance_layout, "setting_language", self.combo_lang)
        self._divider(appearance_layout)

        self.combo_theme = QComboBox()
        self.combo_theme.setFixedWidth(148)
        self.combo_theme.addItem("", "dark")
        self.combo_theme.addItem("", "light")
        self.combo_theme.currentIndexChanged.connect(self._on_theme_changed)
        self._preference_row(appearance_layout, "setting_theme", self.combo_theme)
        self._divider(appearance_layout)

        self.chk_floating = SettingsSwitch()
        self._toggles.append((self.chk_floating, "setting_floating_widget"))
        self.chk_floating.toggled.connect(self._on_floating_toggled)
        self._preference_row(appearance_layout, "setting_floating_widget", self.chk_floating)
        appearance_layout.addStretch()

        protection, protection_layout = self._card("system_guard_title")
        protection_layout.addWidget(self._label("system_guard_desc", "description"))
        protection_layout.addStretch()
        protection_layout.addWidget(self._label("settings_guard_active", "status"), 0, Qt.AlignmentFlag.AlignLeading)

        recovery, recovery_layout = self._card("factory_reset_title")
        recovery_layout.addWidget(self._label("factory_reset_desc", "description"))
        recovery_layout.addStretch()
        self.btn_reset = QPushButton()
        self.btn_reset.setProperty("class", "btn-danger")
        self.btn_reset.clicked.connect(self._on_factory_reset_clicked)
        recovery_layout.addWidget(self.btn_reset, 0, Qt.AlignmentFlag.AlignLeading)

        self._cards = (alerts, appearance, protection, recovery)
        self._arrange_cards()
        self.scroll.setWidget(container)
        page_layout.addWidget(self.scroll)
        self.retranslate_ui()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange_cards()

    def _arrange_cards(self):
        columns = 2 if self.width() >= 790 else 1
        if columns == self._columns:
            return
        self._columns = columns
        for index, card in enumerate(self._cards):
            self.sections.removeWidget(card)
            self.sections.addWidget(card, index // columns, index % columns)
        self.sections.setColumnStretch(0, 1)
        self.sections.setColumnStretch(1, int(columns == 2))

    def _label(self, key, role="label"):
        label = QLabel()
        label.setWordWrap(True)
        label.setProperty("settingsRole", role)
        self._labels.append((label, key))
        return label

    def _card(self, title):
        card = QFrame()
        card.setObjectName("settingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 15, 16, 15)
        layout.setSpacing(12)
        layout.addWidget(self._label(title, "cardTitle"))
        return card, layout

    def _divider(self, layout):
        divider = QFrame()
        divider.setObjectName("settingsDivider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)

    def _preference_row(self, layout, title, control):
        row = QHBoxLayout()
        row.setSpacing(10)
        heading = self._label(title)
        heading.setBuddy(control)
        row.addWidget(heading, 1)
        row.addWidget(control)
        layout.addLayout(row)

    def _limit_field(self, minimum, suffix):
        field = QSpinBox()
        field.setRange(minimum, 100000)
        field.setSuffix(suffix)
        field.setKeyboardTracking(False)
        field.lineEdit().setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        field.setFixedWidth(114)
        return field

    def _alert_row(self, layout, title, description, field, enabled_key, value_key):
        switch = SettingsSwitch()
        self._toggles.append((switch, title))
        self._preference_row(layout, title, switch)
        details = QHBoxLayout()
        details.setSpacing(10)
        details.addWidget(self._label(description, "description"), 1)
        details.addWidget(field)
        layout.addLayout(details)
        self._alert_fields.append((field, title))

        def toggle_alert(enabled):
            if enabled:
                self.storage.set_setting(value_key, field.value())
            self.storage.set_setting(enabled_key, enabled)
            field.setEnabled(enabled)

        switch.toggled.connect(toggle_alert)
        field.valueChanged.connect(lambda value: self.storage.set_setting(value_key, value))
        return switch

    def _load_settings(self):
        language = self.storage.get_setting("language", "ar")
        theme = self.storage.get_setting("theme", "dark")
        with QSignalBlocker(self.combo_lang), QSignalBlocker(self.combo_theme), QSignalBlocker(self.chk_floating):
            self.combo_lang.setCurrentIndex(max(0, self.combo_lang.findData(language)))
            self.combo_theme.setCurrentIndex(max(0, self.combo_theme.findData(theme)))
            self.chk_floating.setChecked(bool(self.storage.get_setting("floating_widget_visible", True)))

        for switch, field, enabled_key, value_key, default in (
            (self.chk_daily_cap, self.spin_daily_cap, "daily_cap_alert_enabled", "daily_cap_mb", 1000),
            (self.chk_spike, self.spin_spike, "spike_alert_enabled", "spike_alert_threshold_kbps", 5000),
        ):
            enabled = bool(self.storage.get_setting(enabled_key, False))
            with QSignalBlocker(switch), QSignalBlocker(field):
                field.setValue(int(self.storage.get_setting(value_key, default) or default))
                field.setEnabled(enabled)
                switch.setChecked(enabled)

    def retranslate_ui(self):
        self.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if self.translator.current_language == "ar"
            else Qt.LayoutDirection.LeftToRight
        )
        for label, key in self._labels:
            label.setText(self.translator.tr(key))
        for switch, key in self._toggles:
            switch.setAccessibleName(self.translator.tr(key))
        for field, key in self._alert_fields:
            field.setAccessibleName(self.translator.tr(key))
        self.combo_theme.setItemText(0, self.translator.tr("theme_dark"))
        self.combo_theme.setItemText(1, self.translator.tr("theme_light"))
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
