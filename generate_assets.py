"""
Icon generator script for HajezNet.
Renders high-resolution vector-like graphics using PySide6 QPainter,
and exports multi-resolution Windows .ico and .png assets.
"""

import os
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (
    QImage, QPainter, QColor, QLinearGradient, QRadialGradient,
    QPainterPath, QPen, QBrush, QFont
)
from PIL import Image

def generate_icon():
    assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    os.makedirs(assets_dir, exist_ok=True)
    
    png_path = os.path.join(assets_dir, "icon.png")
    ico_path = os.path.join(assets_dir, "icon.ico")
    
    size = 512
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    w = float(size)
    h = float(size)

    # 1. Subtle Outer Glow
    glow_path = QPainterPath()
    glow_path.moveTo(w * 0.50, h * 0.04)
    glow_path.lineTo(w * 0.92, h * 0.20)
    glow_path.lineTo(w * 0.92, h * 0.60)
    glow_path.quadTo(w * 0.50, h * 0.97, w * 0.50, h * 0.97)
    glow_path.quadTo(w * 0.08, h * 0.60, w * 0.08, h * 0.20)
    glow_path.closeSubpath()

    glow_grad = QRadialGradient(w * 0.5, h * 0.5, w * 0.5)
    glow_grad.setColorAt(0.0, QColor(0, 150, 255, 60))
    glow_grad.setColorAt(0.9, QColor(0, 120, 212, 10))
    glow_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.fillPath(glow_path, QBrush(glow_grad))

    # 2. Main Shield Body
    shield_path = QPainterPath()
    shield_path.moveTo(w * 0.50, h * 0.07)
    shield_path.lineTo(w * 0.88, h * 0.22)
    shield_path.lineTo(w * 0.88, h * 0.58)
    shield_path.quadTo(w * 0.50, h * 0.94, w * 0.50, h * 0.94)
    shield_path.quadTo(w * 0.12, h * 0.58, w * 0.12, h * 0.22)
    shield_path.closeSubpath()

    # Fluent Blue Metallic Gradient
    shield_grad = QLinearGradient(0, h * 0.07, 0, h * 0.94)
    shield_grad.setColorAt(0.0, QColor(16, 124, 219))   # Win11 bright fluent blue
    shield_grad.setColorAt(0.5, QColor(0, 90, 180))     # Rich blue
    shield_grad.setColorAt(1.0, QColor(0, 45, 110))     # Deep navy

    painter.setPen(QPen(QColor(96, 205, 255, 220), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QBrush(shield_grad))
    painter.drawPath(shield_path)

    # 3. Inner Shield Inset Line (Refined Win11 bevel)
    inner_path = QPainterPath()
    inner_path.moveTo(w * 0.50, h * 0.12)
    inner_path.lineTo(w * 0.83, h * 0.25)
    inner_path.lineTo(w * 0.83, h * 0.55)
    inner_path.quadTo(w * 0.50, h * 0.88, w * 0.50, h * 0.88)
    inner_path.quadTo(w * 0.17, h * 0.55, w * 0.17, h * 0.25)
    inner_path.closeSubpath()

    painter.setPen(QPen(QColor(255, 255, 255, 45), 3, Qt.PenStyle.SolidLine))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(inner_path)

    # 4. Network Circuit & Shield Node Motif (Center Emblem)
    # Center core circle / gatekeeper
    cx, cy = w * 0.50, h * 0.48
    
    # Circuit connection lines
    circuit_pen = QPen(QColor(110, 220, 255, 200), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(circuit_pen)
    
    # Connecting nodes
    # Top-Left node
    n1 = QPointF(w * 0.32, h * 0.36)
    # Top-Right node
    n2 = QPointF(w * 0.68, h * 0.36)
    # Center node
    nc = QPointF(cx, cy)
    # Bottom node
    n3 = QPointF(cx, h * 0.72)

    painter.drawLine(n1, nc)
    painter.drawLine(n2, nc)
    painter.drawLine(nc, n3)

    # Draw Nodes (Cyan Glowing Circles)
    node_brush = QBrush(QColor(255, 255, 255))
    node_border = QPen(QColor(0, 195, 255), 5)
    painter.setBrush(node_brush)
    painter.setPen(node_border)

    painter.drawEllipse(n1, 14, 14)
    painter.drawEllipse(n2, 14, 14)
    painter.drawEllipse(n3, 14, 14)

    # 5. Central Lock / Barrier Gate Emblem
    # Central Lock Body
    lock_rect = QRectF(cx - 36, cy - 24, 72, 60)
    lock_grad = QLinearGradient(0, cy - 24, 0, cy + 36)
    lock_grad.setColorAt(0.0, QColor(255, 255, 255))
    lock_grad.setColorAt(1.0, QColor(220, 240, 255))

    painter.setPen(QPen(QColor(0, 120, 212), 4))
    painter.setBrush(QBrush(lock_grad))
    painter.drawRoundedRect(lock_rect, 12, 12)

    # Lock Shackle (top loop)
    shackle_pen = QPen(QColor(255, 255, 255), 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(shackle_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    shackle_path = QPainterPath()
    shackle_path.moveTo(cx - 20, cy - 20)
    shackle_path.lineTo(cx - 20, cy - 42)
    shackle_path.arcTo(QRectF(cx - 20, cy - 62, 40, 40), 180, -180)
    shackle_path.lineTo(cx + 20, cy - 20)
    painter.drawPath(shackle_path)

    # Lock Keyhole
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 90, 180))
    painter.drawEllipse(QPointF(cx, cy + 2), 6, 6)
    painter.drawRect(QRectF(cx - 3, cy + 4, 6, 14))

    # 6. Bi-directional Traffic Flow Indicator Arrows (Download / Upload)
    # Left arrow (Download - Green)
    dl_arrow_pen = QPen(QColor(46, 204, 113, 230), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(dl_arrow_pen)
    painter.drawLine(int(w * 0.24), int(h * 0.44), int(w * 0.24), int(h * 0.56))
    painter.drawLine(int(w * 0.20), int(h * 0.52), int(w * 0.24), int(h * 0.56))
    painter.drawLine(int(w * 0.28), int(h * 0.52), int(w * 0.24), int(h * 0.56))

    # Right arrow (Upload - Orange/Yellow)
    ul_arrow_pen = QPen(QColor(243, 156, 18, 230), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(ul_arrow_pen)
    painter.drawLine(int(w * 0.76), int(h * 0.56), int(w * 0.76), int(h * 0.44))
    painter.drawLine(int(w * 0.72), int(h * 0.48), int(w * 0.76), int(h * 0.44))
    painter.drawLine(int(w * 0.80), int(h * 0.48), int(w * 0.76), int(h * 0.44))

    painter.end()

    # Save 512x512 Master PNG
    image.save(png_path, "PNG")
    print(f"Saved high-res icon PNG to {png_path}")

    # Generate Multi-size .ico using PIL
    pil_img = Image.open(png_path)
    icon_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    pil_img.save(ico_path, format="ICO", sizes=icon_sizes)
    print(f"Saved Windows Multi-Resolution ICO to {ico_path}")

if __name__ == "__main__":
    generate_icon()
