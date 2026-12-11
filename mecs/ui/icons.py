"""Programmatic line icons for the module rail.

Drawn with QPainter at 2x and rendered in two modes — muted ink for normal
items, azure for the selected item — so the rail reads like a real product
nav without shipping asset files.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

_SIZE = 18
_SCALE = 2  # render at 2x for crisp strokes on retina
# Achromatic: dim slate at rest, pure silver when active (the "Obsidian" nav).
_NORMAL = QColor("#5c5c5c")
_SELECTED = QColor("#ffffff")


def _canvas() -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(_SIZE * _SCALE, _SIZE * _SCALE)
    pixmap.setDevicePixelRatio(_SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pixmap, painter


def _pen(color: QColor, width: float = 1.5) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw_evidence(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawRoundedRect(QRectF(4, 2.5, 10, 13), 1.5, 1.5)
    p.drawLine(QPointF(6.5, 6.5), QPointF(11.5, 6.5))
    p.drawLine(QPointF(6.5, 9), QPointF(11.5, 9))
    p.drawLine(QPointF(6.5, 11.5), QPointF(9.5, 11.5))


def _draw_entities(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    # tag shape
    p.drawPolygon(
        QPointF(3, 4), QPointF(9.5, 4), QPointF(15, 9), QPointF(9.5, 14), QPointF(3, 14)
    )
    p.drawEllipse(QPointF(6.4, 9), 1.2, 1.2)


def _draw_graph(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.3))
    a, b, d = QPointF(4.5, 13), QPointF(9, 4.5), QPointF(13.5, 12)
    p.drawLine(a, b)
    p.drawLine(b, d)
    p.drawLine(a, d)
    for point in (a, b, d):
        p.drawEllipse(point, 2.0, 2.0)


def _draw_timeline(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawEllipse(QPointF(9, 9), 6.2, 6.2)
    p.drawLine(QPointF(9, 5.8), QPointF(9, 9.2))
    p.drawLine(QPointF(9, 9.2), QPointF(11.6, 10.8))


def _draw_conclusion(p: QPainter, c: QColor) -> None:
    # Crosshair-on-target: the determination icon.
    p.setPen(_pen(c))
    p.drawEllipse(QPointF(9, 9), 4.9, 4.9)
    p.drawEllipse(QPointF(9, 9), 1.5, 1.5)
    p.drawLine(QPointF(9, 1.9), QPointF(9, 5.3))
    p.drawLine(QPointF(9, 12.7), QPointF(9, 16.1))
    p.drawLine(QPointF(1.9, 9), QPointF(5.3, 9))
    p.drawLine(QPointF(12.7, 9), QPointF(16.1, 9))


def _draw_reports(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawRoundedRect(QRectF(3.5, 3.5, 11, 11), 1.5, 1.5)
    p.drawLine(QPointF(6.2, 11.8), QPointF(6.2, 9.4))
    p.drawLine(QPointF(9.0, 11.8), QPointF(9.0, 6.6))
    p.drawLine(QPointF(11.8, 11.8), QPointF(11.8, 8.2))


def _draw_models(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.3))
    p.drawRoundedRect(QRectF(5, 5, 8, 8), 1.5, 1.5)
    p.drawRect(QRectF(7.6, 7.6, 2.8, 2.8))
    for offset in (6.5, 9, 11.5):
        p.drawLine(QPointF(offset, 2.2), QPointF(offset, 4.4))
        p.drawLine(QPointF(offset, 13.6), QPointF(offset, 15.8))
        p.drawLine(QPointF(2.2, offset), QPointF(4.4, offset))
        p.drawLine(QPointF(13.6, offset), QPointF(15.8, offset))


def _draw_settings(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.4))
    p.drawEllipse(QPointF(9, 9), 3.0, 3.0)
    import math

    for i in range(8):
        angle = math.pi / 4 * i
        inner = QPointF(9 + 4.6 * math.cos(angle), 9 + 4.6 * math.sin(angle))
        outer = QPointF(9 + 6.6 * math.cos(angle), 9 + 6.6 * math.sin(angle))
        p.drawLine(inner, outer)


_DRAWERS: dict[str, Callable[[QPainter, QColor], None]] = {
    "Evidence": _draw_evidence,
    "Entities": _draw_entities,
    "Graph": _draw_graph,
    "Timeline": _draw_timeline,
    "Conclusion": _draw_conclusion,
    "Reports": _draw_reports,
    "Models": _draw_models,
    "Settings": _draw_settings,
}


def module_icon(name: str) -> QIcon:
    """Icon for a rail module; empty QIcon for unknown names.

    Case-insensitive so uppercase rail labels (EVIDENCE, GRAPH…) still resolve.
    """
    drawer = _DRAWERS.get(name) or _DRAWERS.get(name.strip().title())
    if drawer is None:
        return QIcon()
    icon = QIcon()
    for color, mode in ((_NORMAL, QIcon.Mode.Normal), (_SELECTED, QIcon.Mode.Selected)):
        pixmap, painter = _canvas()
        drawer(painter, color)
        painter.end()
        icon.addPixmap(pixmap, mode)
    return icon
