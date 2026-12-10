"""Gráfica de velocidad ligera dibujada con QPainter."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..i18n import tr
from ..utils import fmt_speed
from . import theme

HISTORY = 180  # segundos


class SpeedHistory:
    __slots__ = ("down", "up")

    def __init__(self):
        self.down = deque([0] * HISTORY, maxlen=HISTORY)
        self.up = deque([0] * HISTORY, maxlen=HISTORY)

    def push(self, down: float, up: float) -> None:
        self.down.append(down)
        self.up.append(up)


def _nice_max(v: float) -> float:
    """Máximo del eje redondeado en unidades binarias (KB/MB/GB) para que las marcas queden limpias."""
    if v <= 0:
        return 100 * 1024
    unit = 1.0
    while v / unit >= 1024:
        unit *= 1024
    return _nice(v / unit) * unit


def _nice(v: float) -> float:
    steps = [1, 2, 4, 5, 8, 10]
    mag = 1.0
    while mag * 10 <= v:
        mag *= 10
    while mag > v:
        mag /= 10
    for s in steps:
        if s * mag >= v:
            return s * mag
    return 10 * mag  # pragma: no cover


class SpeedGraph(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.history: SpeedHistory | None = None
        self.title = ""
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def set_history(self, history: SpeedHistory | None, title: str = "") -> None:
        self.history = history
        self.title = title
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        p.fillRect(r, QColor(theme.BG_2))
        left, top, right, bottom = 76, 30, 14, 22
        plot = QRectF(left, top, max(10, r.width() - left - right), max(10, r.height() - top - bottom))

        h = self.history
        down = list(h.down) if h else [0] * HISTORY
        up = list(h.up) if h else [0] * HISTORY
        vmax = _nice_max(max(max(down), max(up)) * 1.1)

        small = QFont(self.font())
        small.setPointSizeF(max(7.5, small.pointSizeF() - 1.5))
        p.setFont(small)
        grid_pen = QPen(QColor(theme.BORDER), 1, Qt.DashLine)
        for i in range(5):
            y = plot.top() + plot.height() * i / 4
            p.setPen(grid_pen)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(theme.TEXT_DIM))
            val = vmax * (4 - i) / 4
            p.drawText(QRectF(0, y - 8, left - 8, 16), Qt.AlignRight | Qt.AlignVCenter,
                       fmt_speed(val) or "0")
        p.setPen(QColor(theme.TEXT_DIM))
        p.drawText(QRectF(plot.left(), plot.bottom() + 4, 120, 16), Qt.AlignLeft, tr("hace {n} min", n=HISTORY // 60))
        p.drawText(QRectF(plot.right() - 120, plot.bottom() + 4, 120, 16), Qt.AlignRight, tr("ahora"))

        for series, color in ((up, theme.UP), (down, theme.DOWN)):
            self._draw_series(p, plot, series, vmax, QColor(color))

        # Leyenda
        big = QFont(self.font())
        big.setBold(True)
        p.setFont(big)
        x = plot.left()
        if self.title:
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(x, 4, plot.width() * 0.5, 22), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(plot.width() * 0.5)))
        txt_d = f"↓ {fmt_speed(down[-1]) or '0 B/s'}"
        txt_u = f"↑ {fmt_speed(up[-1]) or '0 B/s'}"
        fm = p.fontMetrics()
        xr = plot.right()
        p.setPen(QColor(theme.UP))
        w = fm.horizontalAdvance(txt_u)
        p.drawText(QRectF(xr - w, 4, w, 22), Qt.AlignVCenter, txt_u)
        xr -= w + 18
        p.setPen(QColor(theme.DOWN))
        w = fm.horizontalAdvance(txt_d)
        p.drawText(QRectF(xr - w, 4, w, 22), Qt.AlignVCenter, txt_d)
        p.end()

    @staticmethod
    def _draw_series(p: QPainter, plot: QRectF, data: list, vmax: float, color: QColor) -> None:
        n = len(data)
        if n < 2:
            return
        dx = plot.width() / (n - 1)
        path = QPainterPath()
        for i, v in enumerate(data):
            x = plot.left() + i * dx
            y = plot.bottom() - (min(v, vmax) / vmax) * plot.height()
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(plot.right(), plot.bottom())
        fill.lineTo(plot.left(), plot.bottom())
        fill.closeSubpath()
        grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
        c1 = QColor(color)
        c1.setAlpha(90)
        c2 = QColor(color)
        c2.setAlpha(5)
        grad.setColorAt(0, c1)
        grad.setColorAt(1, c2)
        p.fillPath(fill, grad)
        p.setPen(QPen(color, 2))
        p.drawPath(path)
