"""Vector icons painted with QPainter (no external icon theme required)."""

from __future__ import annotations

import math
from functools import lru_cache

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from ..constants import ACCENT, TEXT


def _pen(p: QPainter, color: QColor, width: float = 1.9) -> None:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _draw(name: str, p: QPainter, color: QColor) -> None:
    """Draw icon *name* in a 24x24 logical box."""
    _pen(p, color)
    if name == "home":
        p.drawPolyline([QPointF(3.2, 11), QPointF(12, 3.6), QPointF(20.8, 11)])
        p.drawPolyline([QPointF(5.6, 9.8), QPointF(5.6, 20.2), QPointF(18.4, 20.2), QPointF(18.4, 9.8)])
        p.drawPolyline([QPointF(10, 20.2), QPointF(10, 14.4), QPointF(14, 14.4), QPointF(14, 20.2)])
    elif name == "globe":
        p.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        p.drawEllipse(QPointF(12, 12), 3.7, 8.6)
        p.drawLine(QPointF(3.4, 12), QPointF(20.6, 12))
        p.drawArc(QRectF(4.4, 5.2, 15.2, 13.6), 20 * 16, 140 * 16)
        p.drawArc(QRectF(4.4, 5.2, 15.2, 13.6), 200 * 16, 140 * 16)
    elif name == "crown":
        path = QPainterPath()
        path.moveTo(3.2, 8.0)
        path.lineTo(7.6, 11.8)
        path.lineTo(12.0, 4.8)
        path.lineTo(16.4, 11.8)
        path.lineTo(20.8, 8.0)
        path.lineTo(19.0, 18.8)
        path.lineTo(5.0, 18.8)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(5.8, 21.0), QPointF(18.2, 21.0))
    elif name == "crown_fill":
        path = QPainterPath()
        path.moveTo(3.0, 7.6)
        path.lineTo(7.5, 11.4)
        path.lineTo(12.0, 4.2)
        path.lineTo(16.5, 11.4)
        path.lineTo(21.0, 7.6)
        path.lineTo(19.2, 19.2)
        path.lineTo(4.8, 19.2)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)
        p.setBrush(Qt.BrushStyle.NoBrush)
        _pen(p, color, 1.7)
        p.drawLine(QPointF(6.0, 21.4), QPointF(18.0, 21.4))
    elif name == "user":
        p.drawEllipse(QPointF(12, 8.0), 4.1, 4.1)
        path = QPainterPath()
        path.moveTo(4.2, 20.4)
        path.cubicTo(4.2, 15.8, 7.6, 13.9, 12.0, 13.9)
        path.cubicTo(16.4, 13.9, 19.8, 15.8, 19.8, 20.4)
        p.drawPath(path)
    elif name == "power":
        p.drawArc(QRectF(4.1, 5.0, 15.8, 15.8), 128 * 16, 284 * 16)
        p.drawLine(QPointF(12, 2.6), QPointF(12, 11.3))
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12, 2.8)
        path.lineTo(19.8, 5.8)
        path.lineTo(19.8, 11.4)
        path.cubicTo(19.8, 16.2, 16.4, 19.9, 12, 21.3)
        path.cubicTo(7.6, 19.9, 4.2, 16.2, 4.2, 11.4)
        path.lineTo(4.2, 5.8)
        path.closeSubpath()
        p.drawPath(path)
        p.drawPolyline([QPointF(8.4, 11.8), QPointF(11.0, 14.4), QPointF(15.6, 9.4)])
    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        p.drawPolyline([QPointF(12, 6.8), QPointF(12, 12.2), QPointF(15.6, 14.2)])
    elif name == "wifi":
        for r in (4.2, 7.9, 11.6):
            p.drawArc(QRectF(12 - r, 18.2 - r, 2 * r, 2 * r), 38 * 16, 104 * 16)
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12, 18.4), 1.5, 1.5)
    elif name == "chevron_right":
        p.drawPolyline([QPointF(9.0, 5.4), QPointF(15.6, 12.0), QPointF(9.0, 18.6)])
    elif name == "chevron_down":
        p.drawPolyline([QPointF(5.4, 9.0), QPointF(12.0, 15.6), QPointF(18.6, 9.0)])
    elif name == "arrow_left":
        p.drawLine(QPointF(19.2, 12), QPointF(4.8, 12))
        p.drawPolyline([QPointF(11.0, 5.8), QPointF(4.8, 12.0), QPointF(11.0, 18.2)])
    elif name == "arrow_right":
        p.drawLine(QPointF(4.8, 12), QPointF(19.2, 12))
        p.drawPolyline([QPointF(13.0, 5.8), QPointF(19.2, 12.0), QPointF(13.0, 18.2)])
    elif name == "check":
        p.drawPolyline([QPointF(4.6, 12.6), QPointF(9.5, 17.4), QPointF(19.4, 6.9)])
    elif name == "close":
        p.drawLine(QPointF(6.0, 6.0), QPointF(18.0, 18.0))
        p.drawLine(QPointF(18.0, 6.0), QPointF(6.0, 18.0))
    elif name == "copy":
        p.drawRoundedRect(QRectF(8.6, 8.6, 10.8, 10.8), 2.2, 2.2)
        p.drawPolyline([QPointF(15.6, 5.4), QPointF(5.4, 5.4), QPointF(5.4, 15.6)])
    elif name == "refresh":
        p.drawArc(QRectF(4.4, 4.4, 15.2, 15.2), 55 * 16, 285 * 16)
        p.drawPolyline([QPointF(17.6, 2.6), QPointF(17.7, 6.9), QPointF(13.5, 6.6)])
    elif name == "eye":
        path = QPainterPath()
        path.moveTo(2.4, 12.0)
        path.cubicTo(5.4, 7.2, 8.6, 5.8, 12.0, 5.8)
        path.cubicTo(15.4, 5.8, 18.6, 7.2, 21.6, 12.0)
        path.cubicTo(18.6, 16.8, 15.4, 18.2, 12.0, 18.2)
        path.cubicTo(8.6, 18.2, 5.4, 16.8, 2.4, 12.0)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 3.1, 3.1)
    elif name == "eye_off":
        path = QPainterPath()
        path.moveTo(2.4, 12.0)
        path.cubicTo(5.4, 7.2, 8.6, 5.8, 12.0, 5.8)
        path.cubicTo(15.4, 5.8, 18.6, 7.2, 21.6, 12.0)
        path.cubicTo(18.6, 16.8, 15.4, 18.2, 12.0, 18.2)
        path.cubicTo(8.6, 18.2, 5.4, 16.8, 2.4, 12.0)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 3.1, 3.1)
        p.drawLine(QPointF(4.2, 4.2), QPointF(19.8, 19.8))
    elif name == "mail":
        p.drawRoundedRect(QRectF(3.2, 5.2, 17.6, 13.6), 2.4, 2.4)
        p.drawPolyline([QPointF(4.2, 7.0), QPointF(12.0, 13.1), QPointF(19.8, 7.0)])
    elif name == "lock":
        p.drawRoundedRect(QRectF(4.8, 10.4, 14.4, 10.2), 2.4, 2.4)
        path = QPainterPath()
        path.moveTo(8.0, 10.4)
        path.lineTo(8.0, 8.0)
        path.cubicTo(8.0, 5.4, 9.8, 3.8, 12.0, 3.8)
        path.cubicTo(14.2, 3.8, 16.0, 5.4, 16.0, 8.0)
        path.lineTo(16.0, 10.4)
        p.drawPath(path)
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12, 15.2), 1.5, 1.5)
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.7, 8.7)
        p.drawLine(QPointF(12, 11.0), QPointF(12, 16.6))
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12, 7.8), 1.15, 1.15)
    elif name == "headset":
        path = QPainterPath()
        path.moveTo(4.4, 14.0)
        path.lineTo(4.4, 11.6)
        path.cubicTo(4.4, 7.2, 7.8, 4.2, 12.0, 4.2)
        path.cubicTo(16.2, 4.2, 19.6, 7.2, 19.6, 11.6)
        path.lineTo(19.6, 14.0)
        p.drawPath(path)
        p.drawRoundedRect(QRectF(2.8, 13.2, 4.4, 7.4), 2.0, 2.0)
        p.drawRoundedRect(QRectF(16.8, 13.2, 4.4, 7.4), 2.0, 2.0)
        p.drawArc(QRectF(12.4, 16.2, 7.2, 5.4), 250 * 16, 110 * 16)
    elif name == "logout":
        p.drawPolyline([QPointF(10.0, 4.6), QPointF(5.4, 4.6), QPointF(5.4, 19.4), QPointF(10.0, 19.4)])
        p.drawLine(QPointF(9.6, 12.0), QPointF(19.4, 12.0))
        p.drawPolyline([QPointF(15.2, 7.8), QPointF(19.4, 12.0), QPointF(15.2, 16.2)])
    elif name == "trash":
        p.drawLine(QPointF(4.4, 6.8), QPointF(19.6, 6.8))
        p.drawPolyline([QPointF(9.2, 6.8), QPointF(9.2, 4.6), QPointF(14.8, 4.6), QPointF(14.8, 6.8)])
        p.drawPolyline([QPointF(6.4, 6.8), QPointF(7.4, 19.6), QPointF(16.6, 19.6), QPointF(17.6, 6.8)])
        p.drawLine(QPointF(10.2, 10.4), QPointF(10.2, 16.4))
        p.drawLine(QPointF(13.8, 10.4), QPointF(13.8, 16.4))
    elif name == "sparkle":
        path = QPainterPath()
        path.moveTo(12, 2.6)
        path.cubicTo(12.8, 8.0, 15.8, 11.0, 21.4, 12.0)
        path.cubicTo(15.8, 13.0, 12.8, 16.0, 12, 21.4)
        path.cubicTo(11.2, 16.0, 8.2, 13.0, 2.6, 12.0)
        path.cubicTo(8.2, 11.0, 11.2, 8.0, 12, 2.6)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)
    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(13.4, 2.2)
        path.lineTo(5.0, 13.6)
        path.lineTo(11.0, 13.6)
        path.lineTo(10.2, 21.8)
        path.lineTo(19.0, 10.0)
        path.lineTo(12.8, 10.0)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)
    elif name == "speed":
        p.drawArc(QRectF(3.6, 4.4, 16.8, 16.8), 0 * 16, 180 * 16)
        p.drawLine(QPointF(12, 13.4), QPointF(16.8, 8.0))
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12, 13.6), 1.5, 1.5)
        p.drawLine(QPointF(4.4, 19.8), QPointF(19.6, 19.8))
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.0, 3.0)
        p.drawEllipse(QPointF(12, 12), 6.9, 6.9)
        for i in range(8):
            a = math.radians(i * 45)
            x1, y1 = 12 + 8.4 * math.cos(a), 12 + 8.4 * math.sin(a)
            x2, y2 = 12 + 10.2 * math.cos(a), 12 + 10.2 * math.sin(a)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif name == "qr":
        for x, y in ((3.8, 3.8), (14.2, 3.8), (3.8, 14.2)):
            p.drawRoundedRect(QRectF(x, y, 6.0, 6.0), 1.2, 1.2)
            p.setBrush(color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(QRectF(x + 2.0, y + 2.0, 2.0, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            _pen(p, color, 1.7)
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        for x, y in ((14.4, 14.4), (17.6, 14.4), (14.4, 17.6), (18.2, 18.2), (17.6, 17.6)):
            p.drawRect(QRectF(x, y, 1.8, 1.8))
    elif name == "external":
        p.drawPolyline([QPointF(13.8, 4.4), QPointF(19.6, 4.4), QPointF(19.6, 10.2)])
        p.drawLine(QPointF(19.6, 4.4), QPointF(11.0, 13.0))
        p.drawPolyline([QPointF(9.4, 5.8), QPointF(5.4, 5.8), QPointF(5.4, 18.6), QPointF(18.2, 18.6), QPointF(18.2, 14.6)])
    elif name == "location":
        path = QPainterPath()
        path.moveTo(12.0, 21.4)
        path.cubicTo(12.0, 21.4, 5.4, 15.4, 5.4, 10.2)
        path.cubicTo(5.4, 6.6, 8.3, 4.0, 12.0, 4.0)
        path.cubicTo(15.7, 4.0, 18.6, 6.6, 18.6, 10.2)
        path.cubicTo(18.6, 15.4, 12.0, 21.4, 12.0, 21.4)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 10.1), 2.5, 2.5)
    elif name == "calendar":
        p.drawRoundedRect(QRectF(3.6, 5.2, 16.8, 15.2), 2.6, 2.6)
        p.drawLine(QPointF(3.6, 9.6), QPointF(20.4, 9.6))
        p.drawLine(QPointF(8.2, 3.4), QPointF(8.2, 6.4))
        p.drawLine(QPointF(15.8, 3.4), QPointF(15.8, 6.4))
    elif name == "server":
        p.drawRoundedRect(QRectF(3.6, 4.2, 16.8, 6.0), 1.8, 1.8)
        p.drawRoundedRect(QRectF(3.6, 13.8, 16.8, 6.0), 1.8, 1.8)
        p.setBrush(color)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(7.2, 7.2), 1.1, 1.1)
        p.drawEllipse(QPointF(7.2, 16.8), 1.1, 1.1)
    elif name == "apps":
        for x, y in ((4.0, 4.0), (13.6, 4.0), (4.0, 13.6), (13.6, 13.6)):
            p.drawRoundedRect(QRectF(x, y, 6.4, 6.4), 1.8, 1.8)
    elif name == "star":
        path = QPainterPath()
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = 9.4 if i % 2 == 0 else 4.2
            pt = QPointF(12 + r * math.cos(ang), 12 + r * math.sin(ang))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)
    elif name == "wallet":
        p.drawRoundedRect(QRectF(3.4, 5.8, 17.2, 13.0), 2.6, 2.6)
        p.drawLine(QPointF(3.8, 9.4), QPointF(20.2, 9.4))
        p.drawRoundedRect(QRectF(14.2, 11.8, 6.4, 4.0), 1.4, 1.4)
    elif name == "swap":
        p.drawPolyline([QPointF(4.4, 8.2), QPointF(19.4, 8.2), QPointF(15.6, 4.6)])
        p.drawPolyline([QPointF(19.6, 15.8), QPointF(4.6, 15.8), QPointF(8.4, 19.4)])
    elif name == "user_edit":
        p.drawEllipse(QPointF(9.6, 8.0), 3.8, 3.8)
        path = QPainterPath()
        path.moveTo(3.0, 20.2)
        path.cubicTo(3.0, 15.9, 6.0, 14.0, 9.8, 14.0)
        path.cubicTo(11.0, 14.0, 12.2, 14.2, 13.2, 14.6)
        p.drawPath(path)
        p.drawLine(QPointF(14.8, 18.8), QPointF(20.6, 13.0))
        p.drawPolyline([QPointF(17.6, 12.8), QPointF(20.8, 12.8), QPointF(20.8, 16.0)])
    else:
        p.drawEllipse(QPointF(12, 12), 8.0, 8.0)


@lru_cache(maxsize=256)
def pixmap(name: str, color: str = TEXT, size: int = 20, stroke: float = 1.9) -> QPixmap:
    dpr = 2.0
    px = int(round(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(size / 24.0, size / 24.0)
    _draw(name, p, QColor(color) if not isinstance(color, QColor) else color)
    p.end()
    return pm


@lru_cache(maxsize=256)
def icon(name: str, color: str = TEXT, size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))


def paint_icon(p: QPainter, name: str, rect: QRectF, color: QColor, stroke: float = 1.9) -> None:
    """Paint an icon directly inside *rect* using the current painter."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(rect.x(), rect.y())
    p.scale(rect.width() / 24.0, rect.height() / 24.0)
    _draw(name, p, color)
    p.restore()
