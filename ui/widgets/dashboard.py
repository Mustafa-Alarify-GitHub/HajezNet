"""Painted dashboard surfaces and the HajezNet window caption."""
import math
from functools import lru_cache
from PySide6.QtCore import Qt, QPointF, QRectF, QSize
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QIcon, QPixmap, QFont
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QStyledItemDelegate, QStyleOptionViewItem, QStyle)


def symbol_icon(code, color, size=20):
    """Use the Windows symbol font for consistent single-color interface icons."""
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(3)
    painter = QPainter(pixmap)
    font = QFont("Segoe MDL2 Assets")
    font.setPixelSize(size - 2)
    painter.setFont(font)
    painter.setPen(QColor(color))
    if code == 0xe9ec:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        for x, height in ((.08, .5), (.40, .86), (.72, .66)):
            painter.drawRoundedRect(QRectF(size*x, size*(.94-height), size*.19, size*height), 1.3, 1.3)
    else:
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, chr(code))
    painter.end()
    return QIcon(pixmap)


class Caption(QFrame):
    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setObjectName("caption")
        self.setFixedHeight(32)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 0, 0)
        layout.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(window.windowIcon().pixmap(18, 18))
        layout.addWidget(logo)
        title = QLabel(window.windowTitle())
        for widget in (title, logo):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title)
        layout.addStretch()
        self.controls = []
        for symbol, callback in (("−", window.showMinimized), ("□", self.toggle_size), ("×", window.close)):
            button = QPushButton(symbol)
            button.setObjectName("closeCaption" if symbol == "×" else "captionButton")
            button.setFixedSize(40, 30)
            button.clicked.connect(callback)
            layout.addWidget(button)
            self.controls.append(button)

    def toggle_size(self):
        if self.host.isMaximized():
            self.host.showNormal()
        else:
            self.host.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.host.windowHandle():
            self.host.windowHandle().startSystemMove()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_size()


class Waves(QFrame):
    def __init__(self, color, rail=False):
        super().__init__()
        self.tint = QColor(color)
        self.rail = rail

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self.rail:
            for line in range(26):
                path = QPainterPath()
                for x in range(0, w + 4, 3):
                    y = h - 65 + 25 * math.sin(x / w * 6 - line * .055) + line * 1.65 - x / w * 20
                    if x == 0:
                        path.moveTo(x, y)
                    else:
                        path.lineTo(x, y)
                color = QColor(self.tint)
                color.setAlpha(28 + line)
                p.setPen(QPen(color, .7))
                p.drawPath(path)
        else:
            path = QPainterPath()
            path.moveTo(2, h-2)
            path.cubicTo(w*.22,h-57,w*.30,h+7,w*.48,h-22)
            path.cubicTo(w*.70,h-51,w*.70,h+10,w-2,h-8)
            path.lineTo(w-2,h-2)
            path.closeSubpath()
            gradient = QLinearGradient(0,h-34,0,h)
            color = QColor(self.tint)
            color.setAlpha(46)
            gradient.setColorAt(0,color)
            color.setAlpha(3)
            gradient.setColorAt(1,color)
            p.fillPath(path,gradient)
        p.end()


@lru_cache(maxsize=256)
def _sparkline(samples, download, device_pixel_ratio):
    pixmap = QPixmap(math.ceil(32 * device_pixel_ratio), math.ceil(14 * device_pixel_ratio))
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if not any(samples):
        painter.setPen(QPen(QColor("#8191a5"), 1))
        painter.drawLine(QPointF(1, 13), QPointF(31, 13))
    else:
        color = QColor("#24b36a" if download else "#318ef2")
        painter.setPen(QPen(color, 1))
        path = QPainterPath()
        peak = max(1, *samples)
        for index, value in enumerate((0,) * (12 - len(samples)) + samples):
            x = 1 + index * 30 / 11
            y = 13 - value / peak * 12
            if index:
                path.lineTo(x, y)
            else:
                path.moveTo(x, y)
        painter.drawPath(path)
        path.lineTo(31, 13)
        path.closeSubpath()
        color.setAlpha(80)
        painter.fillPath(path, color)
    painter.end()
    return pixmap


class TrafficCell(QStyledItemDelegate):
    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        painter.save()
        rect = QRectF(option.rect).adjusted(5, 3, -5, -3)
        light = QApplication.instance().property("hajezTheme") == "light"
        if index.column() == 7:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            color = index.data(Qt.ItemDataRole.ForegroundRole).color()
            bg = QColor(color)
            bg.setAlpha(32)
            width = min(rect.width(), opt.fontMetrics.horizontalAdvance(text) + 30)
            box = QRectF(rect.center().x()-width/2, rect.center().y()-10, width, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(box, 10, 10)
            painter.setBrush(color.darker(150) if light else color)
            painter.drawEllipse(box.right()-14, box.center().y()-3, 6, 6)
            rect = box.adjusted(3,0,-12,0)
        else:
            samples = index.data(Qt.ItemDataRole.UserRole) or []
            chart_left = rect.right() - 30
            pixmap = _sparkline(tuple(samples), index.column() == 3, painter.device().devicePixelRatioF())
            painter.drawPixmap(QPointF(chart_left - 1, rect.center().y() - 7), pixmap)
            rect.setRight(chart_left - 3)
        painter.setPen(QColor("#182c46" if light else "#edf3ff"))
        text = opt.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, max(0, int(rect.width())))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option,index)
        return QSize(size.width() + (26 if index.column()==7 else 38), size.height())
