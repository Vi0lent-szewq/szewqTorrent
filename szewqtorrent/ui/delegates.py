"""Delegados de pintado rápidos para la tabla."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from ..i18n import N_
from ..models import VIEW_ROLE
from . import theme

_COLORS = {k: QColor(c) for k, c in theme.STATUS_COLORS.items()}
_TRACK = QColor(theme.BG_3)
_TEXT = QColor(theme.TEXT)
_SEL = QColor("#2a3b5e")
_HOVER = QColor("#232a3a")


def _paint_bg(painter, option):
    if option.state & QStyle.State_Selected:
        painter.fillRect(option.rect, _SEL)
    elif option.state & QStyle.State_MouseOver:
        painter.fillRect(option.rect, _HOVER)


class ProgressDelegate(QStyledItemDelegate):
    """Barra de progreso redondeada con el color del estado."""

    def paint(self, painter: QPainter, option, index):
        v = index.data(VIEW_ROLE)
        if v is None:
            return super().paint(painter, option, index)
        painter.save()
        _paint_bg(painter, option)
        painter.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(8, 0, -8, 0)
        h = min(16.0, r.height() - 8)
        bar = QRectF(r.left(), r.center().y() - h / 2, r.width(), h)
        path = QPainterPath()
        path.addRoundedRect(bar, h / 2, h / 2)
        painter.fillPath(path, _TRACK)
        frac = max(0.0, min(1.0, v.progress))
        if frac > 0:
            fill = QRectF(bar.left(), bar.top(), max(h, bar.width() * frac), h)
            fp = QPainterPath()
            fp.addRoundedRect(fill, h / 2, h / 2)
            color = QColor(_COLORS.get(v.category, _COLORS["downloading"]))
            if v.status_text == N_("Verificando"):
                color = QColor(theme.WARN)
            color.setAlpha(210)
            painter.fillPath(fp, color)
        painter.setPen(_TEXT)
        f = painter.font()
        f.setPointSizeF(max(7.5, f.pointSizeF() - 1))
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(bar, Qt.AlignCenter, f"{frac * 100:.1f}%")
        painter.restore()


class NameDelegate(QStyledItemDelegate):
    """Nombre con un punto de color según el estado."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        v = index.data(VIEW_ROLE)
        if v is not None:
            option.features |= option.ViewItemFeature.HasDecoration
            option.icon = theme.icon_from_pixmap(theme.STATUS_COLORS.get(v.category, theme.TEXT_DIM))
            option.decorationSize = QSize(10, 10)
