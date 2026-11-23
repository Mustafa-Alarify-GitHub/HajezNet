"""
HajezNet - System Tray Management Module
Provides:
- QSystemTrayIcon with real-time speed tooltips
- Fast context menu actions (Whitelist mode toggle, Widget toggle, Open, Exit)
- Desktop toast/balloon alerts for quotas and traffic spikes
- Programmatic high-DPI icon generator
"""

from PySide6.QtWidgets import QSystemTrayIcon, QMenu
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QPen, QAction
from PySide6.QtCore import Qt, QObject

from ui.i18n.translator import Translator
from db.storage import Storage


import os

def create_app_icon(size: int = 64) -> QIcon:
    """Retrieves or generates a modern shield / barrier icon for HajezNet."""
    # Check assets directory for high-res multi-size .ico or .png
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ico_path = os.path.join(root_dir, "assets", "icon.ico")
    png_path = os.path.join(root_dir, "assets", "icon.png")

    if os.path.exists(ico_path):
        icon = QIcon(ico_path)
        if not icon.isNull():
            return icon
    if os.path.exists(png_path):
        icon = QIcon(png_path)
        if not icon.isNull():
            return icon

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Draw Shield Background
    shield_color = QColor(0, 120, 212)  # Fluent Blue
    painter.setBrush(shield_color)
    painter.setPen(Qt.PenStyle.NoPen)

    # Shield path points
    from PySide6.QtGui import QPainterPath
    path = QPainterPath()
    w, h = float(size), float(size)
    path.moveTo(w * 0.5, h * 0.08)
    path.lineTo(w * 0.88, h * 0.22)
    path.lineTo(w * 0.88, h * 0.60)
    path.quadTo(w * 0.5, h * 0.95, w * 0.5, h * 0.95)
    path.quadTo(w * 0.12, h * 0.60, w * 0.12, h * 0.22)
    path.closeSubpath()
    painter.drawPath(path)

    # Inner network node accent (white lightning / network node)
    painter.setPen(QPen(QColor(255, 255, 255), size / 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    # Draw stylized 'H' or network wave
    painter.drawLine(int(w * 0.35), int(h * 0.35), int(w * 0.35), int(h * 0.65))
    painter.drawLine(int(w * 0.65), int(h * 0.35), int(w * 0.65), int(h * 0.65))
    painter.drawLine(int(w * 0.35), int(h * 0.50), int(w * 0.65), int(h * 0.50))

    painter.end()
    return QIcon(pixmap)


class SystemTrayManager(QObject):
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        self.translator = Translator.get_instance()
        self.storage = Storage.get_instance()

        self.tray_icon = QSystemTrayIcon(self)
        self.icon = create_app_icon(32)
        self.tray_icon.setIcon(self.icon)

        self._init_menu()
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _init_menu(self):
        self.menu = QMenu()
        self.menu.setStyleSheet("""
            QMenu {
                background-color: #262626;
                color: #FFFFFF;
                border: 1px solid #3E3E3E;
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

        # Open Main Window
        self.act_open = QAction(self.translator.tr("tray_open"), self)
        self.act_open.triggered.connect(self.main_window.show_and_activate)
        self.menu.addAction(self.act_open)

        # Toggle Whitelist Mode
        self.act_whitelist = QAction(self.translator.tr("toggle_whitelist"), self)
        self.act_whitelist.setCheckable(True)
        self.act_whitelist.triggered.connect(self.main_window.toggle_whitelist_mode)
        self.menu.addAction(self.act_whitelist)

        # Toggle Floating Mini-Widget
        self.act_widget = QAction(self.translator.tr("tray_toggle_widget"), self)
        self.act_widget.triggered.connect(self.main_window.toggle_floating_widget)
        self.menu.addAction(self.act_widget)

        self.menu.addSeparator()

        # Exit
        self.act_exit = QAction(self.translator.tr("tray_exit"), self)
        self.act_exit.triggered.connect(self.main_window.clean_exit)
        self.menu.addAction(self.act_exit)

        self.tray_icon.setContextMenu(self.menu)

    def update_tooltip(self, dl_kb: float, ul_kb: float):
        dl_str = self.translator.format_speed(dl_kb)
        ul_str = self.translator.format_speed(ul_kb)
        tooltip = f"HajezNet (حاجز نت)\nDL: {dl_str} | UL: {ul_str}"
        self.tray_icon.setToolTip(tooltip)

    def update_whitelist_state(self, active: bool):
        self.act_whitelist.setChecked(active)

    def show_notification(self, title: str, message: str, is_warning: bool = False):
        icon = QSystemTrayIcon.MessageIcon.Warning if is_warning else QSystemTrayIcon.MessageIcon.Information
        self.tray_icon.showMessage(title, message, icon, 4000)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Single click toggles window
            if self.main_window.isVisible():
                self.main_window.hide()
            else:
                self.main_window.show_and_activate()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.main_window.show_and_activate()
