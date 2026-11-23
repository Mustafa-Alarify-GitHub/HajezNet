"""
HajezNet - Floating Mini-Widget
Draggable, frameless, always-on-top compact widget showing:
- Real-time Download and Upload speeds
- Today's cumulative network usage
- Right-click menu and double-click to restore main window
"""

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QMenu, QGraphicsDropShadowEffect
)
from PySide6.QtGui import QColor, QFont, QAction, QMouseEvent

from ui.i18n.translator import Translator
from db.storage import Storage


class FloatingMonitorWidget(QWidget):
    def __init__(self, main_window=None):
        super().__init__()
        self.main_window = main_window
        self.storage = Storage.get_instance()
        self.translator = Translator.get_instance()

        self._drag_pos = QPoint()

        self._init_ui()
        self._load_position()

    def _init_ui(self):
        # Frameless, Always on Top, Tool window (no taskbar button)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(220, 54)

        # Container
        self.container = QWidget(self)
        self.container.setObjectName("floatingContainer")
        self.container.setStyleSheet("""
            QWidget#floatingContainer {
                background-color: rgba(24, 24, 24, 0.94);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 8px;
            }
        """)

        # Drop shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 3)
        self.container.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(2)

        # Speed Row
        speed_layout = QHBoxLayout()
        speed_layout.setSpacing(8)

        # Download label
        self.lbl_dl = QLabel("DL: 0.0 KB/s")
        self.lbl_dl.setStyleSheet("color: #4ECA83; font-weight: bold; font-size: 11px;")
        speed_layout.addWidget(self.lbl_dl)

        # Upload label
        self.lbl_ul = QLabel("UL: 0.0 KB/s")
        self.lbl_ul.setStyleSheet("color: #4CC2FF; font-weight: bold; font-size: 11px;")
        speed_layout.addWidget(self.lbl_ul)

        layout.addLayout(speed_layout)

        # Sub-row: Today's Total
        self.lbl_total = QLabel("Today: 0 MB")
        self.lbl_total.setStyleSheet("color: #8C8C8C; font-size: 10px;")
        layout.addWidget(self.lbl_total)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.container)

    def update_stats(self, dl_kb: float, ul_kb: float, today_total_bytes: int):
        dl_str = self.translator.format_speed(dl_kb)
        ul_str = self.translator.format_speed(ul_kb)
        tot_str = self.translator.format_bytes(today_total_bytes)

        self.lbl_dl.setText(f"DL: {dl_str}")
        self.lbl_ul.setText(f"UL: {ul_str}")
        self.lbl_total.setText(f"{self.translator.tr('col_today')}: {tot_str}")

    # ==========================================
    # Mouse & Drag Handling
    # ==========================================

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._drag_pos
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._save_position()

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if self.main_window:
            self.main_window.showNormal()
            self.main_window.activateWindow()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #282828;
                color: #FFFFFF;
                border: 1px solid #444444;
                border-radius: 6px;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 20px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #0078D4;
            }
        """)

        act_show = QAction(self.translator.tr("tray_open"), self)
        act_show.triggered.connect(lambda: self.main_window.showNormal() if self.main_window else None)
        menu.addAction(act_show)

        menu.addSeparator()

        act_hide = QAction(self.translator.tr("tray_toggle_widget"), self)
        act_hide.triggered.connect(self.hide)
        menu.addAction(act_hide)

        menu.exec(event.globalPos())

    def _save_position(self):
        pos = self.pos()
        self.storage.set_setting("floating_pos", {"x": pos.x(), "y": pos.y()})

    def _load_position(self):
        pos_data = self.storage.get_setting("floating_pos", None)
        if isinstance(pos_data, dict):
            self.move(pos_data.get("x", 100), pos_data.get("y", 100))
        else:
            from PySide6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            if screen:
                geom = screen.availableGeometry()
                self.move(geom.width() - 250, geom.height() - 90)
            else:
                self.move(100, 100)
