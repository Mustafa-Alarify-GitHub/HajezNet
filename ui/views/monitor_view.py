"""
HajezNet - Live Network Monitor View
Displays:
- Real-time multi-threaded network monitor table
- App icons, svchost sub-services, live speeds, session & today's totals
- Expandable connection details panel (remote endpoints, protocols)
- Actions: Firewall blocking, speed limits (token bucket), whitelisting, open location, kill process
- System process protection confirmation dialog
"""

import os
import sys
import subprocess
import logging
from typing import List, Dict, Any, Optional

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QLineEdit, QPushButton, QLabel, QSplitter, QHeaderView, QMenu,
    QMessageBox, QDialog, QSpinBox, QComboBox, QFormLayout, QFrame,
    QAbstractItemView, QListView, QStackedWidget, QButtonGroup, QStyle
)
from PySide6.QtGui import QIcon, QColor, QFont

from ui.widgets.dashboard import Waves, TrafficCell, symbol_icon
from ui.i18n.translator import Translator
from core.firewall import FirewallManager
from core.process_mapper import ProcessMapper
from db.storage import Storage

logger = logging.getLogger("HajezNet.MonitorView")


class SpeedLimitDialog(QDialog):
    def __init__(self, parent, app_name: str, cur_dl: int = 0, cur_ul: int = 0):
        super().__init__(parent)
        self.translator = Translator.get_instance()
        self.setWindowTitle(f"{self.translator.tr('limit_dialog_title')} - {app_name}")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)

        form = QFormLayout()

        self.spin_dl = QSpinBox()
        self.spin_dl.setRange(0, 1000000)
        self.spin_dl.setValue(cur_dl)
        self.spin_dl.setSuffix(" KB/s")
        form.addRow(self.translator.tr("limit_dl_label"), self.spin_dl)

        self.spin_ul = QSpinBox()
        self.spin_ul.setRange(0, 1000000)
        self.spin_ul.setValue(cur_ul)
        self.spin_ul.setSuffix(" KB/s")
        form.addRow(self.translator.tr("limit_ul_label"), self.spin_ul)

        self.combo_timer = QComboBox()
        self.combo_timer.addItem(self.translator.tr("limit_timer_none"), 0)
        self.combo_timer.addItem(self.translator.tr("limit_timer_15m"), 15)
        self.combo_timer.addItem(self.translator.tr("limit_timer_1h"), 60)
        self.combo_timer.addItem(self.translator.tr("limit_timer_4h"), 240)
        form.addRow(self.translator.tr("limit_timer_label"), self.combo_timer)

        layout.addLayout(form)

        btn_box = QHBoxLayout()
        self.btn_save = QPushButton(self.translator.tr("btn_save"))
        self.btn_save.setProperty("class", "btn-primary")
        self.btn_save.clicked.connect(self.accept)

        self.btn_cancel = QPushButton(self.translator.tr("btn_cancel"))
        self.btn_cancel.clicked.connect(self.reject)

        btn_box.addStretch()
        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_save)
        layout.addLayout(btn_box)

    def get_values(self):
        return (
            self.spin_dl.value(),
            self.spin_ul.value(),
            self.combo_timer.currentData()
        )


class MonitorView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.translator = Translator.get_instance()
        self.firewall = FirewallManager.get_instance()
        self.storage = Storage.get_instance()
        self.process_mapper = ProcessMapper.get_instance()

        self.samples = {}
        self._cached_data: List[Dict[str, Any]] = []
        self._selected_item_data: Optional[Dict[str, Any]] = None

        self._init_ui()
        self.translator.language_changed.connect(self.retranslate_ui)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(18)

        summary = QHBoxLayout()
        summary.setSpacing(14)
        self.metrics = {}
        for key in ("col_session", "session_ul", "session_dl", "active_apps"):
            card = Waves({"session_dl": "#21bd82", "session_ul": "#258bef"}.get(key, "#836ade"))
            card.setMinimumHeight(94)
            card.setObjectName("metricCard")
            layout = QHBoxLayout(card)
            icon = QLabel()
            code, color = {"col_session": (0xe9ec, "#a38dff"), "active_apps": (0xe81e, "#909fff"),
                           "session_ul": (0xe74a, "#58afff"), "session_dl": (0xe74b, "#54d79a")}[key]
            icon.setPixmap(symbol_icon(code, color, 26).pixmap(26, 26))
            icon.setObjectName(key)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setFixedSize(48, 48)
            layout.addWidget(icon)
            layout.addStretch()
            labels = QVBoxLayout()
            caption = QLabel()
            value = QLabel("0" if key == "active_apps" else "0 B")
            value.setObjectName("metricValue")
            for label in (caption, value):
                label.setAlignment(Qt.AlignmentFlag.AlignRight)
                labels.addWidget(label)
            layout.addLayout(labels)
            self.metrics[key] = (caption, value)
            summary.addWidget(card, 1)
        main_layout.addLayout(summary)

        # Top Bar: Search & Action Filters
        top_bar = QHBoxLayout()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.translator.tr("search_placeholder"))
        self.search_edit.textChanged.connect(self._apply_filter)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMaximumWidth(340)
        self.search_edit.setMinimumWidth(140)
        self.search_edit.addAction(symbol_icon(0xe721, "#889db9"),
                                   QLineEdit.ActionPosition.LeadingPosition)
        top_bar.addWidget(self.search_edit, 1)

        top_bar.addStretch()
        self.filter_combo = QComboBox()
        for key in ("filter_all", "filter_blocked", "filter_limited"):
            self.filter_combo.addItem("", key)
        self.filter_combo.currentIndexChanged.connect(self._apply_filter)
        top_bar.addWidget(self.filter_combo)
        self.display_buttons = QButtonGroup(self)
        for mode, glyph in ((1, "⊞"), (0, "☷")):
            button = QPushButton(glyph)
            button.setObjectName("displayControl")
            button.setFixedWidth(36)
            button.setCheckable(True)
            self.display_buttons.addButton(button, mode)
            button.setChecked(mode == 0)
            top_bar.addWidget(button)
        self.refresh_button = QPushButton("⟳")
        self.refresh_button.setObjectName("displayControl")
        self.refresh_button.setFixedWidth(36)
        self.refresh_button.clicked.connect(self._apply_filter)
        top_bar.addWidget(self.refresh_button)


        # Splitter: Table on top, Details panel on bottom
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Table Container
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setObjectName("processTable")
        for col in (3, 4, 7):
            self.table.setItemDelegateForColumn(col, TrafficCell(self.table))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(20, 20))

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)  # App Name
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)  # PID
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # Service
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # DL Speed
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # UL Speed
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)  # Session
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)  # Today
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)  # Rules

        self.table.itemSelectionChanged.connect(self._on_row_selected)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)

        panel = QFrame()
        panel.setObjectName("processPanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.addLayout(top_bar)
        views = QStackedWidget()
        views.addWidget(self.table)
        self.tiles = QListView()
        self.tiles.setViewMode(QListView.ViewMode.IconMode)
        self.tiles.setMovement(QListView.Movement.Static)
        self.tiles.setResizeMode(QListView.ResizeMode.Adjust)
        self.tiles.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tiles.setGridSize(QSize(140, 68))
        self.tiles.setIconSize(QSize(24, 24))
        self.tiles.setModel(self.table.model())
        self.tiles.setSelectionModel(self.table.selectionModel())
        self.tiles.clicked.connect(lambda index: self.table.selectRow(index.row()))
        views.addWidget(self.tiles)
        self.display_buttons.idClicked.connect(views.setCurrentIndex)
        panel_layout.addWidget(views)
        splitter.addWidget(panel)

        # Bottom Panel: Connection Details & App Actions
        self.details_panel = QFrame()
        self.details_panel.setObjectName("detailsPanel")
        self.details_panel.setProperty("class", "card")
        details_layout = QVBoxLayout(self.details_panel)
        details_layout.setContentsMargins(10, 8, 10, 8)

        # Details Header & Action Buttons Row
        details_header_row = QHBoxLayout()

        self.lbl_details_title = QLabel(self.translator.tr("details_title"))
        self.lbl_details_title.setStyleSheet("font-weight: bold; font-size: 13px;")
        self.details_toggle = QPushButton("⌄")
        self.details_toggle.setObjectName("displayControl")
        self.details_toggle.setFixedWidth(26)
        self.details_toggle.setCheckable(True)
        self.details_toggle.setChecked(True)
        details_header_row.addWidget(self.details_toggle)
        details_header_row.addWidget(self.lbl_details_title)
        details_header_row.addStretch()

        # Action Buttons
        self.btn_block = QPushButton(self.translator.tr("btn_block_out"))
        self.btn_block.clicked.connect(self._on_toggle_block)
        details_header_row.addWidget(self.btn_block)

        self.btn_limit = QPushButton(self.translator.tr("btn_set_limit"))
        self.btn_limit.clicked.connect(self._on_set_limit)
        details_header_row.addWidget(self.btn_limit)

        self.btn_whitelist = QPushButton(self.translator.tr("btn_whitelist"))
        self.btn_whitelist.clicked.connect(self._on_toggle_whitelist)
        details_header_row.addWidget(self.btn_whitelist)

        self.btn_folder = QPushButton(self.translator.tr("btn_open_folder"))
        self.btn_folder.clicked.connect(self._on_open_folder)
        details_header_row.addWidget(self.btn_folder)

        self.btn_kill = QPushButton(self.translator.tr("btn_kill_process"))
        self.btn_kill.setProperty("class", "btn-danger")
        self.btn_kill.clicked.connect(self._on_kill_process)
        details_header_row.addWidget(self.btn_kill)

        details_layout.addLayout(details_header_row)

        # Connection endpoints sub-table
        self.conn_table = QTableWidget()
        self.conn_table.setObjectName("connectionTable")
        self.conn_table.setColumnCount(4)
        self.conn_table.verticalHeader().setVisible(False)
        self.conn_table.setShowGrid(False)
        self.conn_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.conn_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.conn_table.setMinimumHeight(104)
        self.conn_table.setMaximumHeight(150)
        self.details_toggle.toggled.connect(self.conn_table.setVisible)
        self.details_toggle.toggled.connect(lambda expanded: self.details_toggle.setText("⌄" if expanded else "›"))
        for button, code in ((self.btn_block, 0xe733), (self.btn_limit, 0xec4a), (self.btn_whitelist, 0xe710),
                             (self.btn_folder, 0xe838), (self.btn_kill, 0xe711)):
            button.setIcon(symbol_icon(code, "#89a1bd", 14))
        details_layout.addWidget(self.conn_table)
        self.empty_connections = QLabel(self.conn_table.viewport())
        self.empty_connections.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_connections.setWordWrap(True)
        self.empty_connections.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        empty_layout = QHBoxLayout(self.conn_table.viewport())
        empty_layout.setContentsMargins(12, 4, 8, 4)
        empty_message = QVBoxLayout()
        empty_message.setSpacing(4)
        empty_layout.addLayout(empty_message, 1)
        self.empty_icon = QLabel()
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.empty_icon.setPixmap(symbol_icon(0xe71b, "#8ba4c5", 24).pixmap(24, 24))
        empty_message.addStretch()
        empty_message.addWidget(self.empty_icon)
        empty_message.addWidget(self.empty_connections)
        empty_message.addStretch()
        self.usage_summary = QLabel(self.conn_table.viewport())
        self.usage_summary.setObjectName("usageSummary")
        self.usage_summary.setMinimumHeight(50)
        self.usage_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.usage_summary.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        empty_layout.addWidget(self.usage_summary, 0, Qt.AlignmentFlag.AlignVCenter)

        splitter.addWidget(self.details_panel)
        splitter.setSizes([460, 185])

        main_layout.addWidget(splitter)

        self.retranslate_ui()

    def retranslate_ui(self):
        for mode, key in ((1,"grid_view"),(0,"list_view")):
            button = self.display_buttons.button(mode)
            button.setToolTip(self.translator.tr(key))
            button.setAccessibleName(button.toolTip())
        self.refresh_button.setToolTip(self.translator.tr("history_refresh"))
        self.refresh_button.setAccessibleName(self.refresh_button.toolTip())
        for key, (caption, _) in self.metrics.items():
            caption.setText(self.translator.tr(key))
        for index in range(self.filter_combo.count()):
            self.filter_combo.setItemText(index, self.translator.tr(self.filter_combo.itemData(index)))
        self.details_toggle.setAccessibleName(self.translator.tr("details_title"))
        self.lbl_details_title.setText(self.translator.tr("details_title"))
        # Update Table Headers
        headers = [
            self.translator.tr("col_app"),
            self.translator.tr("col_pid"),
            self.translator.tr("col_service"),
            self.translator.tr("col_dl_speed"),
            self.translator.tr("col_ul_speed"),
            self.translator.tr("col_session"),
            self.translator.tr("col_today"),
            self.translator.tr("col_rules")
        ]
        self.table.setHorizontalHeaderLabels(headers)

        self.empty_connections.setText(self.translator.tr("details_empty"))
        conn_headers = [
            self.translator.tr("details_proto"),
            self.translator.tr("details_local"),
            self.translator.tr("details_remote"),
            self.translator.tr("details_status")
        ]
        self.conn_table.setHorizontalHeaderLabels(conn_headers)
        self.search_edit.setPlaceholderText(self.translator.tr("search_placeholder"))
        self._update_action_buttons()

    def update_data(self, stats_list: List[Dict[str, Any]]):
        """Called by Aggregator worker thread every 500ms."""
        self.metrics["active_apps"][1].setText(str(len(stats_list)))
        self.samples = {
            (row["pid"], row["exe_path"]): [
                (self.samples.get((row["pid"], row["exe_path"]), [[], []])[col] + [row[key]])[-12:]
                for col, key in enumerate(("speed_dl_kb", "speed_ul_kb"))
            ] for row in stats_list
        }
        self._cached_data = stats_list
        self._apply_filter()

    def _apply_filter(self):
        query = self.search_edit.text().strip().lower()
        filtered = []
        for item in self._cached_data:
            mode = self.filter_combo.currentData()
            if mode == "filter_blocked" and not item.get("block_mode"):
                continue
            if mode == "filter_limited" and not (item.get("dl_limit_kbps") or item.get("ul_limit_kbps")):
                continue
            if not query:
                filtered.append(item)
            else:
                name_match = query in item["name"].lower()
                pid_match = query in str(item["pid"])
                svc_match = any(query in s.lower() for s in item.get("services", []))
                if name_match or pid_match or svc_match:
                    filtered.append(item)

        self._populate_table(filtered)

    def _populate_table(self, items: List[Dict[str, Any]]):
        selected_pid = self._selected_item_data["pid"] if self._selected_item_data else None

        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        try:
            if self.table.rowCount() != len(items):
                self.table.setRowCount(len(items))

            self.table.clearSelection()
            for row_idx, item in enumerate(items):
                pid = item["pid"]
                name = item["name"]
                exe_path = item["exe_path"]
                services = ", ".join(item.get("services", [])) or "-"

                dl_str = self.translator.format_speed(item["speed_dl_kb"])
                ul_str = self.translator.format_speed(item["speed_ul_kb"])
                sess_str = self.translator.format_bytes(item["session_dl"] + item["session_ul"])
                today_str = self.translator.format_bytes(item["today_total"])
                rule_badge_str, rule_color = self._format_rule_badge(item)

                # Col 0: App Name & Icon
                item_name = self.table.item(row_idx, 0)
                if not item_name:
                    item_name = QTableWidgetItem(name)
                    icon = self.process_mapper.get_process_icon(exe_path)
                    if icon:
                        item_name.setIcon(icon)
                    self.table.setItem(row_idx, 0, item_name)
                else:
                    if item_name.text() != name:
                        item_name.setText(name)
                        icon = self.process_mapper.get_process_icon(exe_path)
                        if icon:
                            item_name.setIcon(icon)
                item_name.setData(Qt.ItemDataRole.UserRole, item)

                # Col 1: PID
                item_pid = self.table.item(row_idx, 1)
                if not item_pid:
                    item_pid = QTableWidgetItem(str(pid))
                    item_pid.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row_idx, 1, item_pid)
                elif item_pid.text() != str(pid):
                    item_pid.setText(str(pid))

                # Col 2: Services
                item_svc = self.table.item(row_idx, 2)
                if not item_svc:
                    item_svc = QTableWidgetItem(services)
                    self.table.setItem(row_idx, 2, item_svc)
                elif item_svc.text() != services:
                    item_svc.setText(services)

                # Col 3: DL Speed
                item_dl = self.table.item(row_idx, 3)
                if not item_dl:
                    item_dl = QTableWidgetItem(dl_str)
                    item_dl.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(row_idx, 3, item_dl)
                elif item_dl.text() != dl_str:
                    item_dl.setText(dl_str)
                item_dl.setForeground(QColor("#4ECA83") if item["speed_dl_kb"] > 0.1 else QColor("#8C8C8C"))

                # Col 4: UL Speed
                item_ul = self.table.item(row_idx, 4)
                if not item_ul:
                    item_ul = QTableWidgetItem(ul_str)
                    item_ul.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(row_idx, 4, item_ul)
                elif item_ul.text() != ul_str:
                    item_ul.setText(ul_str)
                item_ul.setForeground(QColor("#4CC2FF") if item["speed_ul_kb"] > 0.1 else QColor("#8C8C8C"))

                history = self.samples.get((pid, exe_path), [[], []])
                item_dl.setData(Qt.ItemDataRole.UserRole, history[0])
                item_ul.setData(Qt.ItemDataRole.UserRole, history[1])

                # Col 5: Session Total
                item_sess = self.table.item(row_idx, 5)
                if not item_sess:
                    item_sess = QTableWidgetItem(sess_str)
                    item_sess.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(row_idx, 5, item_sess)
                elif item_sess.text() != sess_str:
                    item_sess.setText(sess_str)

                # Col 6: Today's Total
                item_today = self.table.item(row_idx, 6)
                if not item_today:
                    item_today = QTableWidgetItem(today_str)
                    item_today.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.table.setItem(row_idx, 6, item_today)
                elif item_today.text() != today_str:
                    item_today.setText(today_str)

                # Col 7: Rule Badge
                item_rule = self.table.item(row_idx, 7)
                if not item_rule:
                    item_rule = QTableWidgetItem(rule_badge_str)
                    item_rule.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row_idx, 7, item_rule)
                elif item_rule.text() != rule_badge_str:
                    item_rule.setText(rule_badge_str)
                item_rule.setForeground(rule_color)

                # Restore selection if PID matches
                if selected_pid and pid == selected_pid:
                    self.table.selectRow(row_idx)
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)
        self._on_row_selected()

    def _format_rule_badge(self, item: Dict[str, Any]) -> tuple:
        parts = []
        color = QColor("#39c981")
        b_mode = item.get("block_mode", 0)
        if b_mode == 1:
            parts.append(self.translator.tr("rule_blocked_out"))
            color = QColor("#FF6B6B")
        elif b_mode == 2:
            parts.append(self.translator.tr("rule_blocked_in"))
            color = QColor("#FF6B6B")
        elif b_mode == 3:
            parts.append(self.translator.tr("rule_blocked_both"))
            color = QColor("#FF6B6B")

        dl_lim = item.get("dl_limit_kbps", 0)
        ul_lim = item.get("ul_limit_kbps", 0)
        if dl_lim > 0 or ul_lim > 0:
            parts.append(f"{self.translator.tr('rule_limit')}: {dl_lim}/{ul_lim} KB/s")
            color = QColor("#F8B042")

        if item.get("is_whitelisted", False):
            parts.append(self.translator.tr("rule_whitelisted"))
            color = QColor("#4CC2FF")

        text = " | ".join(parts) if parts else self.translator.tr("rule_allowed")
        return (text, color)

    def _on_row_selected(self):
        sel_items = self.table.selectedItems()
        if not sel_items:
            self.lbl_details_title.setText(self.translator.tr("details_title"))
            self._selected_item_data = None
            self._update_action_buttons()
            self._update_connection_details([])
            return

        first_item = self.table.item(sel_items[0].row(), 0)
        if first_item:
            self._selected_item_data = first_item.data(Qt.ItemDataRole.UserRole)
            self._update_action_buttons()
            if self._selected_item_data:
                self.lbl_details_title.setText(f"{self.translator.tr('details_title')} {self._selected_item_data['name']} (PID: {self._selected_item_data['pid']})")
                self._update_connection_details(self._selected_item_data.get("connections", []))

    def _update_action_buttons(self):
        has_sel = self._selected_item_data is not None
        self.btn_block.setEnabled(has_sel)
        self.btn_limit.setEnabled(has_sel)
        self.btn_whitelist.setEnabled(has_sel)
        self.btn_folder.setEnabled(has_sel and bool(self._selected_item_data.get("exe_path")))
        self.btn_kill.setEnabled(has_sel)

        if has_sel:
            b_mode = self._selected_item_data.get("block_mode", 0)
            if b_mode > 0:
                self.btn_block.setText(self.translator.tr("btn_unblock"))
                self.btn_block.setProperty("class", "btn-success")
            else:
                self.btn_block.setText(self.translator.tr("btn_block_out"))
                self.btn_block.setProperty("class", "btn-danger")

            is_w = self._selected_item_data.get("is_whitelisted", False)
            self.btn_whitelist.setText(
                self.translator.tr("btn_remove_whitelist") if is_w else self.translator.tr("btn_whitelist")
            )

    def _update_connection_details(self, connections: List[Dict[str, Any]]):
        self.empty_icon.setVisible(not connections)
        self.usage_summary.setVisible(not connections)
        self.empty_connections.setVisible(not connections)
        self.conn_table.setRowCount(len(connections))
        for row_idx, c in enumerate(connections):
            proto = c.get("proto", "TCP")
            laddr = f"{c['laddr'][0]}:{c['laddr'][1]}" if c.get("laddr") else "-"
            raddr = f"{c['raddr'][0]}:{c['raddr'][1]}" if c.get("raddr") else "-"
            status = c.get("status", "-")

            self.conn_table.setItem(row_idx, 0, QTableWidgetItem(proto))
            self.conn_table.setItem(row_idx, 1, QTableWidgetItem(laddr))
            self.conn_table.setItem(row_idx, 2, QTableWidgetItem(raddr))
            self.conn_table.setItem(row_idx, 3, QTableWidgetItem(status))

    # ==========================================
    # App Actions
    # ==========================================

    def _on_toggle_block(self):
        if not self._selected_item_data:
            return

        exe_path = self._selected_item_data["exe_path"]
        app_name = self._selected_item_data["name"]
        curr_mode = self._selected_item_data.get("block_mode", 0)

        if curr_mode > 0:
            # Unblock
            if not self.firewall.unblock_app(exe_path):
                QMessageBox.warning(self, "Windows Firewall", self.translator.tr("fw_failed"))
                return
            self.storage.set_app_rule(exe_path, app_name, block_mode=0)
            self._selected_item_data["block_mode"] = 0
        else:
            # Check system process guard
            if self.firewall.is_critical_process(exe_path):
                reply = QMessageBox.warning(
                    self,
                    "System Process Guard",
                    self.translator.tr("confirm_system_block"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )
                if reply != QMessageBox.StandardButton.Yes:
                    return

            if not self.firewall.block_app(exe_path, app_name, mode=1):
                QMessageBox.warning(self, "Windows Firewall", self.translator.tr("fw_failed"))
                return
            self.storage.set_app_rule(exe_path, app_name, block_mode=1)
            self._selected_item_data["block_mode"] = 1

        self._update_action_buttons()

    def _on_set_limit(self):
        if not self._selected_item_data:
            return

        exe_path = self._selected_item_data["exe_path"]
        app_name = self._selected_item_data["name"]
        cur_dl = self._selected_item_data.get("dl_limit_kbps", 0)
        cur_ul = self._selected_item_data.get("ul_limit_kbps", 0)

        dialog = SpeedLimitDialog(self, app_name, cur_dl, cur_ul)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            dl_lim, ul_lim, _ = dialog.get_values()
            self.storage.set_app_rule(exe_path, app_name, dl_limit_kbps=dl_lim, ul_limit_kbps=ul_lim)
            self._selected_item_data["dl_limit_kbps"] = dl_lim
            self._selected_item_data["ul_limit_kbps"] = ul_lim
            self._update_action_buttons()

    def _on_toggle_whitelist(self):
        if not self._selected_item_data:
            return

        exe_path = self._selected_item_data["exe_path"]
        app_name = self._selected_item_data["name"]
        cur_w = self._selected_item_data.get("is_whitelisted", False)
        new_w = 0 if cur_w else 1

        self.storage.set_app_rule(exe_path, app_name, is_whitelisted=new_w)
        self._selected_item_data["is_whitelisted"] = bool(new_w)
        self._update_action_buttons()

    def _on_open_folder(self):
        if not self._selected_item_data:
            return
        exe = self._selected_item_data.get("exe_path")
        if exe and os.path.exists(exe):
            if sys.platform == "win32":
                subprocess.run(["explorer", f"/select,{os.path.normpath(exe)}"])
            elif sys.platform == "darwin":
                subprocess.run(["open", "-R", exe])
            else:
                subprocess.run(["xdg-open", os.path.dirname(os.path.abspath(exe))])

    def _on_kill_process(self):
        if not self._selected_item_data:
            return
        pid = self._selected_item_data["pid"]
        name = self._selected_item_data["name"]

        reply = QMessageBox.question(
            self,
            self.translator.tr("btn_kill_process"),
            f"{self.translator.tr('confirm_kill_msg')}\n{name} (PID: {pid})",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                import psutil
                p = psutil.Process(pid)
                p.terminate()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to terminate process: {e}")

    def _show_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if not item:
            return
        self.table.selectRow(item.row())
        menu = QMenu(self)
        path = self._selected_item_data["exe_path"]
        menu.addAction(self.translator.tr("rule_history"), lambda: self.window().show_rule_history(path))
        act_block = menu.addAction(self.translator.tr("btn_block_out"), self._on_toggle_block)
        act_limit = menu.addAction(self.translator.tr("btn_set_limit"), self._on_set_limit)
        act_whitelist = menu.addAction(self.translator.tr("btn_whitelist"), self._on_toggle_whitelist)
        menu.addSeparator()
        act_folder = menu.addAction(self.translator.tr("btn_open_folder"), self._on_open_folder)
        act_kill = menu.addAction(self.translator.tr("btn_kill_process"), self._on_kill_process)
        menu.exec(self.table.viewport().mapToGlobal(pos))
