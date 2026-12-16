"""
HajezNet - Windows Update & Background Bloat Controller View
Provides:
- Real-time status cards and toggles for Windows Update (wuauserv, UsoSvc), BITS, DoSvc
- Temporary 'Allow for X hours' timer for Windows Update
- Forced Metered Connection toggles (Wi-Fi & Ethernet via DefaultMediaCost registry)
- Silent Background Updaters Scanner with 1-click firewall blocking
"""

import logging
from typing import Dict, Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QScrollArea, QMessageBox, QAbstractItemView
)

from ui.i18n.translator import Translator
from core.windows_updates import WindowsUpdateManager, MANAGED_SERVICES

logger = logging.getLogger("HajezNet.UpdatesView")


class ServiceCard(QFrame):
    def __init__(self, service_name: str, label_key: str, update_mgr: WindowsUpdateManager, parent=None):
        super().__init__(parent)
        self.service_name = service_name
        self.temp_timer = QTimer(self)
        self.temp_timer.setSingleShot(True)
        self.temp_timer.timeout.connect(lambda: self.update_mgr.set_service_state("wuauserv", False))
        self.label_key = label_key
        self.update_mgr = update_mgr
        self.translator = Translator.get_instance()

        self.setProperty("class", "card")
        self._init_ui()
        self.refresh()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)

        # Info column
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)

        self.lbl_title = QLabel(self.translator.tr(self.label_key))
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 14px;")
        info_layout.addWidget(self.lbl_title)

        self.lbl_sys_name = QLabel(f"Service: {self.service_name}")
        self.lbl_sys_name.setStyleSheet("color: #888888; font-size: 11px;")
        info_layout.addWidget(self.lbl_sys_name)

        layout.addLayout(info_layout)
        layout.addStretch()

        # Status Badge
        self.lbl_status = QLabel("Checking...")
        self.lbl_status.setProperty("class", "badge-blue")
        layout.addWidget(self.lbl_status)

        # Action Buttons
        self.btn_toggle = QPushButton(self.translator.tr("btn_disable_service"))
        self.btn_toggle.clicked.connect(self._on_toggle_clicked)
        layout.addWidget(self.btn_toggle)

        if self.service_name == "wuauserv":
            self.btn_temp = QPushButton(self.translator.tr("btn_allow_temp"))
            self.btn_temp.clicked.connect(self._on_temp_clicked)
            layout.addWidget(self.btn_temp)

    def refresh(self):
        status_info = self.update_mgr.get_service_status(self.service_name)
        status = status_info.get("status", "UNKNOWN")
        start_type = status_info.get("start_type", "UNKNOWN")

        if start_type == "DISABLED" or status == "STOPPED":
            self.lbl_status.setText(self.translator.tr("service_status_disabled" if start_type == "DISABLED" else "service_status_stopped"))
            self.lbl_status.setProperty("class", "badge-red")
            self.btn_toggle.setText(self.translator.tr("btn_enable_service"))
            self.btn_toggle.setProperty("class", "btn-success")
        else:
            self.lbl_status.setText(self.translator.tr("service_status_running"))
            self.lbl_status.setProperty("class", "badge-green")
            self.btn_toggle.setText(self.translator.tr("btn_disable_service"))
            self.btn_toggle.setProperty("class", "btn-danger")

        # Re-apply stylesheet to update badge
        self.lbl_status.style().unpolish(self.lbl_status)
        self.lbl_status.style().polish(self.lbl_status)
        self.btn_toggle.style().unpolish(self.btn_toggle)
        self.btn_toggle.style().polish(self.btn_toggle)

    def _on_toggle_clicked(self):
        status_info = self.update_mgr.get_service_status(self.service_name)
        currently_enabled = (status_info.get("start_type") != "DISABLED" and status_info.get("status") == "RUNNING")
        new_state = not currently_enabled
        success = self.update_mgr.set_service_state(self.service_name, new_state)
        if not success:
            QMessageBox.warning(self, "Service Control", "Operation failed. Administrator privileges may be required.")
        self.refresh()

    def _on_temp_clicked(self):
        # Enable service and start a 2-hour timer to re-disable
        self.update_mgr.set_service_state("wuauserv", True)
        self.update_mgr.set_service_state("UsoSvc", True)
        self.refresh()
        QMessageBox.information(
            self,
            "Temporary Windows Update",
            "Windows Update has been temporarily enabled. It will automatically disable again after 2 hours."
        )
        # 2 hours = 7,200,000 ms
        self.temp_timer.start(7200000)


class UpdatesView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.translator = Translator.get_instance()
        self.update_mgr = WindowsUpdateManager.get_instance()

        self._service_cards = []
        self._init_ui()
        self.translator.language_changed.connect(self.retranslate_ui)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(16)

        # 1. Section: Windows Update & Core Services
        lbl_sec1 = QLabel(self.translator.tr("nav_updates"))
        lbl_sec1.setStyleSheet("font-size: 16px; font-weight: bold; color: #0078D4;")
        layout.addWidget(lbl_sec1)

        services_map = [
            ("wuauserv", "service_wuauserv"),
            ("UsoSvc", "service_usosvc"),
            ("BITS", "service_bits"),
            ("DoSvc", "service_dosvc")
        ]

        for s_name, label_key in services_map:
            card = ServiceCard(s_name, label_key, self.update_mgr)
            self._service_cards.append(card)
            layout.addWidget(card)

        # 2. Section: Forced Metered Connection
        metered_card = QFrame()
        metered_card.setProperty("class", "card")
        m_layout = QVBoxLayout(metered_card)
        m_layout.setSpacing(8)

        lbl_metered_title = QLabel(self.translator.tr("metered_section_title"))
        lbl_metered_title.setStyleSheet("font-weight: bold; font-size: 14px;")
        m_layout.addWidget(lbl_metered_title)

        lbl_metered_desc = QLabel(self.translator.tr("metered_desc"))
        lbl_metered_desc.setStyleSheet("color: #888888; font-size: 12px;")
        lbl_metered_desc.setWordWrap(True)
        m_layout.addWidget(lbl_metered_desc)

        toggles_layout = QHBoxLayout()

        self.chk_wifi = QCheckBox(self.translator.tr("metered_wifi"))
        self.chk_wifi.toggled.connect(self._on_metered_wifi_toggled)
        toggles_layout.addWidget(self.chk_wifi)

        self.chk_ethernet = QCheckBox(self.translator.tr("metered_ethernet"))
        self.chk_ethernet.toggled.connect(self._on_metered_ethernet_toggled)
        toggles_layout.addWidget(self.chk_ethernet)

        toggles_layout.addStretch()
        m_layout.addLayout(toggles_layout)
        layout.addWidget(metered_card)

        # 3. Section: Silent Background Updaters Scanner
        updaters_card = QFrame()
        updaters_card.setProperty("class", "card")
        u_layout = QVBoxLayout(updaters_card)
        u_layout.setSpacing(8)

        u_top = QHBoxLayout()
        lbl_updaters_title = QLabel(self.translator.tr("updaters_section_title"))
        lbl_updaters_title.setStyleSheet("font-weight: bold; font-size: 14px;")
        u_top.addWidget(lbl_updaters_title)
        u_top.addStretch()

        self.btn_rescan = QPushButton("Scan Now")
        self.btn_rescan.clicked.connect(self.refresh_updaters)
        u_top.addWidget(self.btn_rescan)
        u_layout.addLayout(u_top)

        lbl_updaters_desc = QLabel(self.translator.tr("updaters_desc"))
        lbl_updaters_desc.setStyleSheet("color: #888888; font-size: 12px;")
        u_layout.addWidget(lbl_updaters_desc)

        self.updaters_table = QTableWidget()
        self.updaters_table.setColumnCount(4)
        self.updaters_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.updaters_table.verticalHeader().setVisible(False)
        self.updaters_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.updaters_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.updaters_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.updaters_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.updaters_table.setMinimumHeight(180)
        u_layout.addWidget(self.updaters_table)

        layout.addWidget(updaters_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        self.refresh_metered_status()
        self.refresh_updaters()

    def retranslate_ui(self):
        for card in self._service_cards:
            card.lbl_title.setText(self.translator.tr(card.label_key))
            card.refresh()

        self.chk_wifi.setText(self.translator.tr("metered_wifi"))
        self.chk_ethernet.setText(self.translator.tr("metered_ethernet"))
        self.updaters_table.setHorizontalHeaderLabels([
            self.translator.tr("col_app"),
            "Executable Path",
            "Status",
            "Action"
        ])

    def refresh_metered_status(self):
        status = self.update_mgr.get_metered_status()
        self.chk_wifi.blockSignals(True)
        self.chk_ethernet.blockSignals(True)
        self.chk_wifi.setChecked(status.get("WiFi", False))
        self.chk_ethernet.setChecked(status.get("Ethernet", False))
        self.chk_wifi.blockSignals(False)
        self.chk_ethernet.blockSignals(False)

    def _on_metered_wifi_toggled(self, checked: bool):
        success = self.update_mgr.set_metered_connection("WiFi", checked)
        if not success:
            QMessageBox.warning(self, "Permission Denied", "Setting metered connection requires Administrator privileges.")
            self.refresh_metered_status()

    def _on_metered_ethernet_toggled(self, checked: bool):
        success = self.update_mgr.set_metered_connection("Ethernet", checked)
        if not success:
            QMessageBox.warning(self, "Permission Denied", "Setting metered connection requires Administrator privileges.")
            self.refresh_metered_status()

    def refresh_updaters(self):
        updaters = self.update_mgr.scan_background_updaters()
        self.updaters_table.setRowCount(len(updaters))

        headers = ["Updater", "Path", "Status", "Action"]
        self.updaters_table.setHorizontalHeaderLabels(headers)

        for row_idx, u in enumerate(updaters):
            item_name = QTableWidgetItem(u["name"])
            item_path = QTableWidgetItem(u["path"])
            status_text = "Blocked" if u["is_blocked"] else "Active"
            item_status = QTableWidgetItem(status_text)
            if u["is_blocked"]:
                item_status.setForeground(Qt.GlobalColor.red)
            else:
                item_status.setForeground(Qt.GlobalColor.green)

            btn = QPushButton(self.translator.tr("btn_unblock_updater") if u["is_blocked"] else self.translator.tr("btn_block_updater"))
            btn.setProperty("class", "btn-success" if u["is_blocked"] else "btn-danger")
            btn.clicked.connect(lambda _, uid=u["id"], blk=not u["is_blocked"]: self._on_toggle_updater(uid, blk))

            self.updaters_table.setItem(row_idx, 0, item_name)
            self.updaters_table.setItem(row_idx, 1, item_path)
            self.updaters_table.setItem(row_idx, 2, item_status)
            self.updaters_table.setCellWidget(row_idx, 3, btn)

    def _on_toggle_updater(self, updater_id: str, should_block: bool):
        self.update_mgr.toggle_updater_block(updater_id, should_block)
        self.refresh_updaters()
