from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHeaderView, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)


class RuleHistory(QDialog):
    def __init__(self, window, path=""):
        super().__init__(window)
        self.window_owner = window
        self.translate = window.translator.tr
        self.setWindowTitle(self.translate("rule_history"))
        self.resize(960, 480)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(path)
        self.search.setPlaceholderText(self.translate("history_filter"))
        layout.addWidget(self.search)
        self.notice = QLabel()
        layout.addWidget(self.notice)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([self.translate(k) for k in
            ("col_app", "rule_source", "rule_direction", "rule_event", "rule_when", "rule_name")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        reload_button = QPushButton(self.translate("history_refresh"))
        reload_button.clicked.connect(self.refresh)
        actions.addWidget(reload_button)
        self.undo = QPushButton(self.translate("undo_rule"))
        self.undo.clicked.connect(self.undo_selected)
        actions.addWidget(self.undo)
        layout.addLayout(actions)
        self.search.textChanged.connect(self.populate)
        self.table.itemSelectionChanged.connect(lambda: self.undo.setEnabled(bool(self.selected())))
        self.refresh()

    def refresh(self):
        db = self.window_owner.storage
        self.events = db.firewall_history()
        try:
            current = self.window_owner.firewall.get_all_hajeznet_rules()
            self.notice.setText(self.translate("history_note"))
        except Exception as exc:
            current = []
            self.notice.setText(str(exc))
        self.live = {r["name"]: r for r in current}
        seen = {ev["name"] for ev in self.events}
        for rule in current:
            if rule["name"] not in seen:
                self.events.insert(0, dict(name=rule["name"], path=rule["app"], source=rule["source"],
                    network=rule["network"], action="present", direction=rule["direction"], at="—"))
        self.populate()

    def populate(self):
        query = self.search.text().strip().casefold()
        self.table.setRowCount(0)
        self.undo.setEnabled(False)
        for event in self.events:
            if query not in event["path"].casefold():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            rule = self.live.get(event["name"])
            active = rule and rule["enabled"] and event["action"] != "removed"
            state = "present" if active else event["action"]
            source = self.translate("src_" + event["source"])
            if event["network"]:
                source += " · " + event["network"]
            columns = (event["path"], source, self.translate(event["direction"]), self.translate("evt_" + state) + (" · " + self.translate(rule["action"]) if active else ""),
                       event["at"], event["name"])
            for col, value in enumerate(columns):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if col == 0 and active:
                    item.setData(Qt.ItemDataRole.UserRole, rule)
                self.table.setItem(row, col, item)

    def selected(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def undo_selected(self):
        rule = self.selected()
        if not rule:
            return
        if QMessageBox.question(self, self.translate("undo_rule"), self.translate("undo_confirm") + "\n" + rule["name"],
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.window_owner.saver.undo(rule)
        except Exception as exc:
            QMessageBox.warning(self, self.translate("undo_rule"), str(exc))
        self.refresh()
