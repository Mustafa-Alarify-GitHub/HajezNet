"""
HajezNet - Data Quotas, Analytics & Usage Trends View
Features:
- Custom high-DPI QPainter horizontal bar chart for top apps
- Custom high-DPI QPainter area/bar chart for 7-day usage trends
- Quota progress indicator (daily & monthly caps)
- Network SSID segmentation selector
"""

import math
import logging
from typing import List, Dict, Any, Optional

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QComboBox, QProgressBar, QScrollArea, QSpinBox, QPushButton
)
from PySide6.QtGui import (
    QPainter, QColor, QFont, QPen, QBrush, QLinearGradient, QPainterPath
)

from ui.i18n.translator import Translator
from db.storage import Storage

logger = logging.getLogger("HajezNet.AnalyticsView")


class TopAppsBarChart(QWidget):
    """Horizontal stacked bar chart showing top bandwidth-consuming applications."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(220)
        self.data: List[Dict[str, Any]] = []
        self.translator = Translator.get_instance()

    def set_data(self, data: List[Dict[str, Any]]):
        self.data = data[:8]  # Show top 8
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        if not self.data:
            painter.setPen(QColor(150, 150, 150))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No usage data recorded yet.")
            return

        max_val = max((d.get("grand_total", 0) for d in self.data), default=1)
        if max_val <= 0:
            max_val = 1

        bar_height = max(18, int((h - 20) / max(1, len(self.data)) - 8))
        label_width = 140
        chart_width = w - label_width - 90

        font = painter.font()
        font.setPointSize(9)
        painter.setFont(font)

        y = 10
        for item in self.data:
            app_name = item.get("app_name", "Unknown")
            dl = item.get("total_dl", 0)
            ul = item.get("total_ul", 0)
            tot = item.get("grand_total", 0)

            # Draw Label
            painter.setPen(QColor(220, 220, 220))
            painter.drawText(QRectF(10, y, label_width - 20, bar_height),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             app_name)

            # Bar background track
            track_rect = QRectF(label_width, y + 2, chart_width, bar_height - 4)
            painter.setBrush(QColor(45, 45, 45))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(track_rect, 4, 4)

            # Stacked DL and UL bars
            ratio_dl = dl / max_val
            ratio_ul = ul / max_val

            w_dl = max(0.0, chart_width * ratio_dl)
            w_ul = max(0.0, chart_width * ratio_ul)

            # Draw DL segment (Green)
            if w_dl > 0:
                dl_rect = QRectF(label_width, y + 2, w_dl, bar_height - 4)
                painter.setBrush(QColor(46, 204, 113))
                painter.drawRoundedRect(dl_rect, 4, 4)

            # Draw UL segment (Blue)
            if w_ul > 0:
                ul_rect = QRectF(label_width + w_dl, y + 2, w_ul, bar_height - 4)
                painter.setBrush(QColor(52, 152, 219))
                painter.drawRoundedRect(ul_rect, 4, 4)

            # Value string
            tot_str = self.translator.format_bytes(tot)
            painter.setPen(QColor(180, 180, 180))
            painter.drawText(QRectF(label_width + chart_width + 10, y, 80, bar_height),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             tot_str)

            y += bar_height + 8


class DailyTrendChart(QWidget):
    """Area / line chart showing daily traffic trend over the last 7 days."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self.data: List[Dict[str, Any]] = []
        self.translator = Translator.get_instance()

    def set_data(self, data: List[Dict[str, Any]]):
        self.data = data
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        margin_left = 60
        margin_right = 20
        margin_top = 20
        margin_bottom = 30

        chart_w = w - margin_left - margin_right
        chart_h = h - margin_top - margin_bottom

        if not self.data:
            painter.setPen(QColor(150, 150, 150))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No daily trend history yet.")
            return

        # Max traffic for scaling
        max_bytes = max(((d.get("total_dl", 0) + d.get("total_ul", 0)) for d in self.data), default=1)
        if max_bytes <= 0:
            max_bytes = 1

        # Draw grid lines & Y-axis labels
        painter.setPen(QPen(QColor(50, 50, 50), 1, Qt.PenStyle.DashLine))
        num_grids = 4
        for i in range(num_grids + 1):
            gy = margin_top + (chart_h / num_grids) * i
            painter.drawLine(int(margin_left), int(gy), int(w - margin_right), int(gy))
            val_at_grid = max_bytes * (1.0 - (i / num_grids))
            painter.setPen(QColor(130, 130, 130))
            painter.drawText(QRectF(5, gy - 8, margin_left - 10, 16),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             self.translator.format_bytes(int(val_at_grid)))
            painter.setPen(QPen(QColor(50, 50, 50), 1, Qt.PenStyle.DashLine))

        n = len(self.data)
        x_step = chart_w / max(1, n - 1) if n > 1 else chart_w

        dl_points = []
        total_points = []

        for idx, d in enumerate(self.data):
            x = margin_left + idx * x_step
            dl = d.get("total_dl", 0)
            tot = dl + d.get("total_ul", 0)

            y_tot = margin_top + chart_h - (tot / max_bytes * chart_h)
            y_dl = margin_top + chart_h - (dl / max_bytes * chart_h)

            total_points.append(QPointF(x, y_tot))
            dl_points.append(QPointF(x, y_dl))

            # X label (date)
            date_short = d.get("date", "")[5:]  # MM-DD
            painter.setPen(QColor(160, 160, 160))
            painter.drawText(QRectF(x - 25, h - margin_bottom + 5, 50, 20),
                             Qt.AlignmentFlag.AlignCenter, date_short)

        # Draw Area gradient for total
        if total_points:
            area_path = QPainterPath()
            area_path.moveTo(margin_left, margin_top + chart_h)
            for pt in total_points:
                area_path.lineTo(pt)
            area_path.lineTo(total_points[-1].x(), margin_top + chart_h)
            area_path.closeSubpath()

            grad = QLinearGradient(0, margin_top, 0, margin_top + chart_h)
            grad.setColorAt(0, QColor(0, 120, 212, 120))
            grad.setColorAt(1, QColor(0, 120, 212, 10))
            painter.fillPath(area_path, QBrush(grad))

            # Draw smooth stroke
            painter.setPen(QPen(QColor(0, 120, 212), 2))
            for i in range(len(total_points) - 1):
                painter.drawLine(total_points[i], total_points[i + 1])

            # Draw points
            painter.setBrush(QColor(0, 120, 212))
            for pt in total_points:
                painter.drawEllipse(pt, 3, 3)


class AnalyticsView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.translator = Translator.get_instance()
        self.storage = Storage.get_instance()

        self._init_ui()
        self.refresh()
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
        layout.setSpacing(14)

        # Header & SSID Filter Row
        hdr_row = QHBoxLayout()
        self.lbl_title = QLabel(self.translator.tr("analytics_title"))
        self.lbl_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #0078D4;")
        hdr_row.addWidget(self.lbl_title)
        hdr_row.addStretch()

        self.combo_ssid = QComboBox()
        self.combo_ssid.addItem(self.translator.tr("filter_all"), None)
        self.combo_ssid.currentIndexChanged.connect(self.refresh)
        hdr_row.addWidget(self.combo_ssid)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self.refresh)
        hdr_row.addWidget(self.btn_refresh)

        layout.addLayout(hdr_row)

        # 1. Quota Progress Card
        quota_card = QFrame()
        quota_card.setProperty("class", "card")
        q_layout = QVBoxLayout(quota_card)

        self.lbl_quota_header = QLabel(self.translator.tr("quota_title"))
        self.lbl_quota_header.setStyleSheet("font-weight: bold; font-size: 14px;")
        q_layout.addWidget(self.lbl_quota_header)

        self.progress_quota = QProgressBar()
        self.progress_quota.setTextVisible(True)
        self.progress_quota.setFixedHeight(22)
        q_layout.addWidget(self.progress_quota)

        self.lbl_quota_stats = QLabel("Used: 0 MB / Cap: 0 MB")
        self.lbl_quota_stats.setStyleSheet("color: #AAAAAA; font-size: 12px;")
        q_layout.addWidget(self.lbl_quota_stats)

        layout.addWidget(quota_card)

        # 2. Top Bandwidth Consuming Apps Chart
        top_apps_card = QFrame()
        top_apps_card.setProperty("class", "card")
        top_layout = QVBoxLayout(top_apps_card)

        self.lbl_top_apps = QLabel(self.translator.tr("top_apps_title"))
        self.lbl_top_apps.setStyleSheet("font-weight: bold; font-size: 14px;")
        top_layout.addWidget(self.lbl_top_apps)

        self.chart_top_apps = TopAppsBarChart()
        top_layout.addWidget(self.chart_top_apps)

        layout.addWidget(top_apps_card)

        # 3. Daily Usage Trends Chart
        trend_card = QFrame()
        trend_card.setProperty("class", "card")
        trend_layout = QVBoxLayout(trend_card)

        self.lbl_daily_trend = QLabel(self.translator.tr("daily_trend_title"))
        self.lbl_daily_trend.setStyleSheet("font-weight: bold; font-size: 14px;")
        trend_layout.addWidget(self.lbl_daily_trend)

        self.chart_trend = DailyTrendChart()
        trend_layout.addWidget(self.chart_trend)

        layout.addWidget(trend_card)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def retranslate_ui(self):
        self.lbl_title.setText(self.translator.tr("analytics_title"))
        self.lbl_quota_header.setText(self.translator.tr("quota_title"))
        self.lbl_top_apps.setText(self.translator.tr("top_apps_title"))
        self.lbl_daily_trend.setText(self.translator.tr("daily_trend_title"))
        self.refresh()

    def refresh(self):
        selected_ssid = self.combo_ssid.currentData()

        # Update SSID dropdown options from database
        profiles = self.storage.get_all_network_profiles()
        current_ssids = {self.combo_ssid.itemData(i) for i in range(self.combo_ssid.count())}
        for p in profiles:
            s = p["ssid"]
            if s not in current_ssids:
                self.combo_ssid.addItem(s, s)

        # Load Top Apps
        top_apps = self.storage.get_top_apps(days=7, limit=8, ssid=selected_ssid)
        self.chart_top_apps.set_data(top_apps)

        # Load Daily Trend
        trend_data = self.storage.get_daily_trend(days=7, ssid=selected_ssid)
        self.chart_trend.set_data(trend_data)

        # Load Quota Progress
        cap_enabled = self.storage.get_setting("daily_cap_alert_enabled", False)
        daily_cap_mb = float(self.storage.get_setting("daily_cap_mb", 1000)) if cap_enabled else 0
        today_dl, today_ul = self.storage.get_today_total_traffic(ssid=selected_ssid)
        used_mb = (today_dl + today_ul) / (1024.0 * 1024.0)

        self.progress_quota.setVisible(daily_cap_mb > 0)
        if daily_cap_mb > 0:
            pct = min(100, int((used_mb / daily_cap_mb) * 100))
            self.progress_quota.setValue(pct)
            self.lbl_quota_stats.setText(
                f"{self.translator.tr('quota_used')}: {used_mb:.1f} MB | {self.translator.tr('quota_daily')}: {daily_cap_mb:.0f} MB ({pct}%)"
            )
            if pct >= 100:
                self.progress_quota.setStyleSheet("QProgressBar::chunk { background-color: #E74C3C; border-radius: 4px; }")
            elif pct >= 80:
                self.progress_quota.setStyleSheet("QProgressBar::chunk { background-color: #F39C12; border-radius: 4px; }")
            else:
                self.progress_quota.setStyleSheet("QProgressBar::chunk { background-color: #2ECC71; border-radius: 4px; }")
        else:
            self.progress_quota.setValue(0)
            self.lbl_quota_stats.setText(
                f"{self.translator.tr('quota_used')}: {used_mb:.1f} MB · {self.translator.tr('quota_disabled')}"
            )
