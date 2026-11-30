import math
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)


LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "HTML": "#E34C26",
    "CSS": "#A371F7",
    "Java": "#B07219",
    "C++": "#F34B7D",
    "C": "#8B949E",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "Dart": "#00B4AB",
    "Shell": "#89E051",
}

FALLBACK_PALETTE = [
    "#58A6FF",
    "#3FB950",
    "#D29922",
    "#BC8CFF",
    "#F778BA",
    "#79C0FF",
    "#FFA657",
]


def get_language_color(lang, index=0):
    if lang in LANGUAGE_COLORS:
        return LANGUAGE_COLORS[lang]
    return FALLBACK_PALETTE[index % len(FALLBACK_PALETTE)]


class _GlowingRingCanvas(QWidget):

    hovered_changed = Signal(int)

    def __init__(self, breakdown=None, parent=None):
        super().__init__(parent)
        self.breakdown = breakdown or []
        self.hovered_index = -1
        self._slice_angles = []
        self.setFixedSize(168, 168)
        self.setMouseTracking(True)

    def set_breakdown(self, breakdown):
        self.breakdown = breakdown or []
        self.hovered_index = -1
        self.update()

    def set_hovered_index(self, idx):
        if self.hovered_index != idx:
            self.hovered_index = idx
            self.update()

    def mouseMoveEvent(self, event):
        if not self.breakdown or not self._slice_angles:
            return

        cx, cy = self.width() / 2.0, self.height() / 2.0
        dx = event.position().x() - cx
        dy = event.position().y() - cy
        dist = math.hypot(dx, dy)

        outer_r = (min(self.width(), self.height()) - 24) / 2.0
        inner_r = outer_r * 0.72

        new_hover = -1
        if inner_r - 4 <= dist <= outer_r + 8:
            angle = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
            for idx, (start_cw, span_cw) in enumerate(self._slice_angles):
                if start_cw <= angle < start_cw + span_cw:
                    new_hover = idx
                    break

        if new_hover != self.hovered_index:
            self.hovered_index = new_hover
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if new_hover != -1
                else Qt.CursorShape.ArrowCursor
            )
            self.hovered_changed.emit(new_hover)
            self.update()

    def leaveEvent(self, event):
        if self.hovered_index != -1:
            self.hovered_index = -1
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.hovered_changed.emit(-1)
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        size = min(self.width(), self.height()) - 24
        base_rect = QRectF(
            (self.width() - size) / 2.0,
            (self.height() - size) / 2.0,
            size,
            size,
        )
        inner_ratio = 0.72
        inner_size = size * inner_ratio
        inner_rect = QRectF(
            (self.width() - inner_size) / 2.0,
            (self.height() - inner_size) / 2.0,
            inner_size,
            inner_size,
        )

        # Subtle background track ring
        track_outer = QPainterPath()
        track_outer.addEllipse(base_rect)
        track_inner = QPainterPath()
        track_inner.addEllipse(inner_rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#1C2128"))
        painter.drawPath(track_outer.subtracted(track_inner))

        total = sum(item.get("percent", 0) for item in self.breakdown)
        self._slice_angles = []
        if total <= 0:
            return

        gap_deg = 2.4 if len(self.breakdown) > 1 else 0.0
        qt_start_deg = 90.0
        cw_cursor = 0.0

        for idx, item in enumerate(self.breakdown):
            pct = item.get("percent", 0)
            raw_span = (pct / total) * 360.0
            self._slice_angles.append((cw_cursor, raw_span))
            cw_cursor += raw_span

            draw_span = max(0.8, raw_span - gap_deg)
            draw_start = qt_start_deg - (gap_deg / 2.0)

            is_hovered = idx == self.hovered_index
            is_dimmed = self.hovered_index != -1 and not is_hovered
            expand = 3.5 if is_hovered else 0.0

            slice_outer = base_rect.adjusted(-expand, -expand, expand, expand)
            slice_inner = inner_rect.adjusted(
                -expand * 0.35, -expand * 0.35, expand * 0.35, expand * 0.35
            )

            outer_path = QPainterPath()
            outer_path.moveTo(slice_outer.center())
            outer_path.arcTo(slice_outer, draw_start, -draw_span)
            outer_path.closeSubpath()

            hole_path = QPainterPath()
            hole_path.addEllipse(slice_inner)
            ring_slice = outer_path.subtracted(hole_path)

            base_color = QColor(get_language_color(item.get("language", ""), idx))
            if is_dimmed:
                base_color.setAlpha(95)
            elif is_hovered:
                base_color = base_color.lighter(115)

            # Soft outer ambient glow for depth
            glow_outer = slice_outer.adjusted(-3.0, -3.0, 3.0, 3.0)
            glow_path = QPainterPath()
            glow_path.moveTo(glow_outer.center())
            glow_path.arcTo(glow_outer, draw_start, -draw_span)
            glow_path.closeSubpath()
            glow_ring = glow_path.subtracted(hole_path)

            glow_color = QColor(base_color)
            glow_color.setAlpha(55 if is_hovered else 28)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow_color)
            painter.drawPath(glow_ring)

            # Main segment fill + subtle bevel rim highlight
            painter.setBrush(base_color)
            rim_color = base_color.lighter(135)
            rim_color.setAlpha(150 if not is_dimmed else 50)
            painter.setPen(QPen(rim_color, 1.0))
            painter.drawPath(ring_slice)

            qt_start_deg -= raw_span

        # Center KPI text (hovered segment or primary language)
        active_idx = self.hovered_index if self.hovered_index != -1 else 0
        active_item = self.breakdown[active_idx]
        active_pct = f"{active_item.get('percent', 0):.1f}%"
        active_lang = active_item.get("language", "")

        pct_font = QFont()
        pct_font.setPointSize(14)
        pct_font.setBold(True)
        painter.setFont(pct_font)
        painter.setPen(QColor("#E6EDF3"))
        pct_rect = QRectF(
            inner_rect.left(), inner_rect.center().y() - 19, inner_rect.width(), 22
        )
        painter.drawText(pct_rect, Qt.AlignmentFlag.AlignCenter, active_pct)

        lang_font = QFont()
        lang_font.setPointSize(9)
        painter.setFont(lang_font)
        painter.setPen(QColor("#8B949E"))
        lang_rect = QRectF(
            inner_rect.left() + 4, inner_rect.center().y() + 3, inner_rect.width() - 8, 16
        )
        painter.drawText(lang_rect, Qt.AlignmentFlag.AlignCenter, active_lang)


class _LegendRow(QFrame):

    hovered = Signal(int)

    def __init__(self, index, lang, pct, color, parent=None):
        super().__init__(parent)
        self.index = index
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_active(False)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 12, 7)
        row.setSpacing(10)

        dot = QFrame()
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(f"background-color: {color}; border-radius: 4px; border: none;")

        name_lbl = QLabel(lang)
        name_lbl.setStyleSheet(
            "color: #E6EDF3; font-size: 13px; font-weight: 600; background: transparent; border: none;"
        )

        pct_lbl = QLabel(f"{pct:.1f}%")
        pct_lbl.setStyleSheet(
            "color: #8B949E; font-size: 13px; font-weight: 500; background: transparent; border: none;"
        )

        row.addWidget(dot)
        row.addWidget(name_lbl)
        row.addStretch()
        row.addWidget(pct_lbl)

    def set_active(self, active):
        if active:
            self.setStyleSheet("QFrame { background-color: #21262D; border: none; }")
        else:
            self.setStyleSheet("QFrame { background-color: transparent; border: none; }")

    def enterEvent(self, event):
        self.hovered.emit(self.index)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered.emit(-1)
        super().leaveEvent(event)


class LanguagePieChart(QWidget):

    def __init__(self, breakdown=None, parent=None):
        super().__init__(parent)
        self._rows = []

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(12)

        header = QLabel("Language breakdown")
        header.setStyleSheet(
            "color: #8B949E; font-size: 13px; font-weight: 600; background: transparent;"
        )
        outer_layout.addWidget(header)

        content_row = QHBoxLayout()
        content_row.setContentsMargins(0, 0, 0, 0)
        content_row.setSpacing(28)

        self.canvas = _GlowingRingCanvas(breakdown or [])
        self.canvas.hovered_changed.connect(self._sync_hover)
        content_row.addWidget(self.canvas, alignment=Qt.AlignmentFlag.AlignVCenter)

        # Grouped bordered legend box matching Option 3
        self.legend_card = QFrame()
        self.legend_card.setStyleSheet("""
            QFrame#legendGroupCard {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 8px;
            }
        """)
        self.legend_card.setObjectName("legendGroupCard")

        self.legend_layout = QVBoxLayout(self.legend_card)
        self.legend_layout.setContentsMargins(0, 4, 0, 4)
        self.legend_layout.setSpacing(0)

        content_row.addWidget(self.legend_card, 1, alignment=Qt.AlignmentFlag.AlignVCenter)
        outer_layout.addLayout(content_row)

        self.set_breakdown(breakdown or [])

    def _sync_hover(self, active_idx):
        self.canvas.set_hovered_index(active_idx)
        for idx, row in enumerate(self._rows):
            row.set_active(idx == active_idx)

    def set_breakdown(self, breakdown):
        self.canvas.set_breakdown(breakdown)
        self._rows = []

        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not breakdown:
            self.legend_card.hide()
            return

        self.legend_card.show()
        for idx, item in enumerate(breakdown):
            if idx > 0:
                divider = QFrame()
                divider.setFixedHeight(1)
                divider.setStyleSheet("background-color: #21262D; border: none;")
                self.legend_layout.addWidget(divider)

            lang = item.get("language", "Unknown")
            pct = item.get("percent", 0)
            color = get_language_color(lang, idx)

            row = _LegendRow(idx, lang, pct, color)
            row.hovered.connect(self._sync_hover)
            self._rows.append(row)
            self.legend_layout.addWidget(row)