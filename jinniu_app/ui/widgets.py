"""Reusable custom widgets: dialogs, toasts, nav buttons, server cards, power button."""

from __future__ import annotations

import math
from typing import Callable, Iterable

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from ..constants import (
    ACCENT,
    ACCENT_DARK,
    ACCENT_LIGHT,
    ACCENT_SOFT,
    BG,
    BORDER,
    BORDER_SOFT,
    CARD,
    CARD_HOVER,
    CARD_SOFT,
    DANGER,
    GOLD,
    GOLD_LIGHT,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
    country_name,
    flag_path,
)
from . import icons
from .theme import font, qcolor, repolish


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def set_role(btn: QPushButton, role: str) -> QPushButton:
    btn.setProperty("role", role)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    repolish(btn)
    return btn


def make_button(text: str, role: str = "primary", icon_name: str | None = None, height: int = 42, icon_color: str | None = None) -> QPushButton:
    btn = QPushButton(text)
    set_role(btn, role)
    btn.setMinimumHeight(height)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        if icon_color is None:
            icon_color = "#04171E" if role in ("primary", "gold") else TEXT_SOFT
        btn.setIcon(icons.icon(icon_name, icon_color, 18))
        btn.setIconSize(QSize(18, 18))
    return btn


def icon_button(icon_name: str, tooltip: str = "", size: int = 34, icon_size: int = 18, color: str = TEXT_SOFT) -> QPushButton:
    btn = QPushButton()
    set_role(btn, "icon")
    btn.setFixedSize(size, size)
    btn.setIcon(icons.icon(icon_name, color, icon_size))
    btn.setIconSize(QSize(icon_size, icon_size))
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def label(text: str = "", obj: str | None = None, size: int | None = None, weight: int | None = None, color: str | None = None, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    if wrap:
        lbl.setWordWrap(True)
    f = lbl.font()
    if size is not None:
        f.setPixelSize(size)
    if weight is not None:
        f.setWeight(QFont.Weight(weight))
    lbl.setFont(f)
    if color:
        lbl.setStyleSheet(f"color: {color};")
    return lbl


def hspacer() -> QSpacerItem:
    return QSpacerItem(1, 1, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)


def vspacer() -> QSpacerItem:
    return QSpacerItem(1, 1, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# ---------------------------------------------------------------------------
# Layouts
# ---------------------------------------------------------------------------
class FlowLayout(QLayout):
    """Simple wrapping layout for chips and tags."""

    def __init__(self, parent: QWidget | None = None, h_spacing: int = 8, v_spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = effective.x()
        y = effective.y()
        line_h = 0
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h
            if next_x - self._h > effective.right() + 1 and line_h > 0:
                x = effective.x()
                y = y + line_h + self._v
                next_x = x + hint.width() + self._h
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


# ---------------------------------------------------------------------------
# Decorative widgets
# ---------------------------------------------------------------------------
class FlagWidget(QWidget):
    """Rounded country flag loaded from local assets (falls back to code text)."""

    def __init__(self, code: str, size: int = 34, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._code = (code or "").lower()
        self._size = size
        self._pix = QPixmap(flag_path(self._code)) if self._code else QPixmap()
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(0.5, 0.5, self._size - 1, self._size - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, self._size * 0.28, self._size * 0.28)
        if not self._pix.isNull():
            p.save()
            p.setClipPath(path)
            scaled = self._pix.scaled(self._size, self._size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - self._size) / 2
            sy = (scaled.height() - self._size) / 2
            p.drawPixmap(QRectF(0, 0, self._size, self._size), scaled, QRectF(sx, sy, self._size, self._size))
            p.restore()
        else:
            p.fillPath(path, QColor("#2A3240"))
            p.setPen(QColor(TEXT_SOFT))
            f = font(max(10, int(self._size * 0.36)), 700)
            p.setFont(f)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._code.upper()[:2] or "?")
        p.setPen(QPen(QColor(255, 255, 255, 44), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class IconBadge(QFrame):
    """Rounded square with a centered vector icon."""

    def __init__(self, icon_name: str, tone: str = "" , size: int = 40, icon_size: int = 20, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        obj = {
            "": "iconBadge",
            "accent": "iconBadgeAccent",
            "gold": "iconBadgeGold",
            "success": "iconBadgeSuccess",
            "danger": "iconBadgeDanger",
        }.get(tone, "iconBadge")
        self.setObjectName(obj)
        self.setFixedSize(size, size)
        color = {
            "": TEXT_SOFT,
            "accent": ACCENT_LIGHT,
            "gold": GOLD_LIGHT,
            "success": SUCCESS,
            "danger": DANGER,
        }.get(tone, TEXT_SOFT)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, color, icon_size))
        ic.setFixedSize(icon_size, icon_size)
        lay.addWidget(ic)


class Pill(QLabel):
    def __init__(self, text: str, kind: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName({"": "pill", "gold": "pillGold", "muted": "pillMuted", "success": "pillSuccess"}.get(kind, "pill"))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class StatusDot(QWidget):
    def __init__(self, color: str = SUCCESS, size: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._size = size
        self.setFixedSize(size + 4, size + 4)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = self.width() / 2
        halo = QColor(self._color)
        halo.setAlpha(55)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(c - self._size / 2 - 2, c - self._size / 2 - 2, self._size + 4, self._size + 4))
        p.setBrush(self._color)
        p.drawEllipse(QRectF(c - self._size / 2, c - self._size / 2, self._size, self._size))
        p.end()


class Spinner(QWidget):
    def __init__(self, size: int = 28, color: str = ACCENT_LIGHT, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._color = QColor(color)
        self._angle = 0
        self._running = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(size, size)

    def start(self) -> None:
        self._running = True
        self._timer.start(16)
        self.show()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._angle = (self._angle + 7) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._running:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._color, 2.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = (self._size - 5) / 2
        p.drawArc(QRectF((self._size - 2 * r) / 2, (self._size - 2 * r) / 2, 2 * r, 2 * r), -self._angle * 16, 100 * 16)
        p.end()


class NavButton(QAbstractButton):
    """Sidebar navigation entry with an active indicator bar."""

    def __init__(self, icon_name: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._text = text
        self._hover = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        checked = self.isChecked()
        if checked:
            path = QPainterPath()
            path.addRoundedRect(rect.adjusted(0, 1, 0, -1), 12, 12)
            p.fillPath(path, QColor(ACCENT_SOFT))
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(0, 12, 3.5, self.height() - 24), 1.75, 1.75)
            p.fillPath(bar, QColor(ACCENT))
        elif self._hover:
            path = QPainterPath()
            path.addRoundedRect(rect.adjusted(0, 1, 0, -1), 12, 12)
            p.fillPath(path, QColor("#1C212B"))
        icon_color = QColor(ACCENT_LIGHT) if checked else QColor(TEXT_MUTED if not self._hover else TEXT_SOFT)
        icons.paint_icon(p, self._icon_name, QRectF(20, (self.height() - 20) / 2, 20, 20), icon_color)
        p.setFont(font(14, 600 if checked else 500))
        p.setPen(QColor(TEXT if checked else (TEXT_SOFT if self._hover else TEXT_MUTED)))
        p.drawText(QRectF(52, 0, self.width() - 60, self.height()), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._text)
        p.end()


class ConnectionButton(QWidget):
    """Big circular power button with connecting spinner and connected glow."""

    clicked = pyqtSignal()

    def __init__(self, size: int = 210, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._state = "disconnected"  # disconnected | connecting | connected
        self._hover = False
        self._angle = 0
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(20)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击连接 / 断开")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_state(self, state: str) -> None:
        self._state = state
        self._angle = 0
        self.update()

    def state(self) -> str:
        return self._state

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def _tick(self) -> None:
        changed = False
        if self._state == "connecting":
            self._angle = (self._angle + 6) % 360
            changed = True
        if self._state == "connected":
            self._pulse = (self._pulse + 0.012) % 1.0
            changed = True
        if changed:
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        cx = cy = w / 2
        core_r = w * 0.355
        state = self._state
        if state == "connected":
            # soft glow halo
            glow = QRadialGradient(cx, cy, w * 0.5)
            glow.setColorAt(0.0, QColor(35, 209, 139, 110))
            glow.setColorAt(0.55, QColor(0, 183, 238, 55))
            glow.setColorAt(1.0, QColor(0, 183, 238, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QRectF(0, 0, w, w))
            # evolving pulse rings
            for k in range(2):
                phase = (self._pulse + k * 0.5) % 1.0
                r = core_r + 8 + phase * (w * 0.13)
                alpha = int(max(0, (1.0 - phase)) * 95)
                pen = QPen(QColor(57, 210, 255, alpha), 2.0)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        elif state == "connecting":
            glow = QRadialGradient(cx, cy, w * 0.5)
            glow.setColorAt(0.0, QColor(0, 183, 238, 65))
            glow.setColorAt(1.0, QColor(0, 183, 238, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QRectF(0, 0, w, w))
        elif self._hover:
            glow = QRadialGradient(cx, cy, w * 0.5)
            glow.setColorAt(0.0, QColor(0, 183, 238, 42))
            glow.setColorAt(1.0, QColor(0, 183, 238, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QRectF(0, 0, w, w))

        # outer ring track
        track_r = core_r + 11
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 22), 2))
        p.drawEllipse(QRectF(cx - track_r, cy - track_r, 2 * track_r, 2 * track_r))

        # core circle
        core = QRectF(cx - core_r, cy - core_r, 2 * core_r, 2 * core_r)
        if state == "connected":
            grad = QLinearGradient(core.left(), core.top(), core.right(), core.bottom())
            grad.setColorAt(0.0, QColor("#39E6B9"))
            grad.setColorAt(0.55, QColor("#12C7B5"))
            grad.setColorAt(1.0, QColor("#00A7E0"))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(core)
            p.setPen(QPen(QColor(255, 255, 255, 70), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(core.adjusted(2, 2, -2, -2))
            icon_color = QColor("#04231D")
        elif state == "connecting":
            grad = QLinearGradient(core.left(), core.top(), core.right(), core.bottom())
            grad.setColorAt(0.0, QColor("#1A232E"))
            grad.setColorAt(1.0, QColor("#11161D"))
            p.setBrush(grad)
            p.setPen(QPen(QColor(0, 183, 238, 140), 1.6))
            p.drawEllipse(core)
            icon_color = QColor("#5E7A89")
        else:
            grad = QLinearGradient(core.left(), core.top(), core.right(), core.bottom())
            if self._hover:
                grad.setColorAt(0.0, QColor("#222B38"))
                grad.setColorAt(1.0, QColor("#151A22"))
            else:
                grad.setColorAt(0.0, QColor("#1B212B"))
                grad.setColorAt(1.0, QColor("#12161D"))
            p.setBrush(grad)
            p.setPen(QPen(QColor(0, 183, 238, 150 if self._hover else 80), 1.6))
            p.drawEllipse(core)
            icon_color = QColor(ACCENT_LIGHT)

        icon_size = core_r * 1.02
        icons.paint_icon(p, "power", QRectF(cx - icon_size / 2, cy - icon_size / 2, icon_size, icon_size), icon_color, stroke=2.0)

        if state == "connecting":
            # rotating arc just outside the core
            arc_r = core_r + 11
            pen = QPen(QColor(ACCENT_LIGHT), 3.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - arc_r, cy - arc_r, 2 * arc_r, 2 * arc_r), -self._angle * 16, 88 * 16)
        p.end()


# ---------------------------------------------------------------------------
# Interactive rows / cards
# ---------------------------------------------------------------------------
class MenuRow(QFrame):
    clicked = pyqtSignal()

    def __init__(self, icon_name: str, title: str, subtitle: str = "", right_text: str = "", tone: str = "", show_chevron: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("menuRow")
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        lay.addWidget(IconBadge(icon_name, tone, 38, 18))
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        self.title_label = label(title, "cardTitle", 14, 600)
        text_col.addWidget(self.title_label)
        self.subtitle_label: QLabel | None = None
        if subtitle:
            self.subtitle_label = label(subtitle, "muted", 12)
            text_col.addWidget(self.subtitle_label)
        lay.addLayout(text_col, 1)
        self.right_label: QLabel | None = None
        if right_text:
            self.right_label = label(right_text, "dim", 13)
            self.right_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lay.addWidget(self.right_label)
        if show_chevron:
            chev = QLabel()
            chev.setPixmap(icons.pixmap("chevron_right", TEXT_DIM, 16))
            chev.setFixedSize(16, 16)
            lay.addWidget(chev)

    def set_right_text(self, text: str) -> None:
        if self.right_label is not None:
            self.right_label.setText(text)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.setProperty("hover", True)
        repolish(self)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.setProperty("hover", False)
        repolish(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class ServerCard(QFrame):
    """Clickable server node card used in the server list."""

    clicked = pyqtSignal(dict)
    action_clicked = pyqtSignal(dict)

    def __init__(self, node: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.node = node
        self.setObjectName("serverCard")
        self._hover = False
        self._state = "normal"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMinimumHeight(82)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(11)
        self.flag = FlagWidget(node.get("country", ""), 36)
        lay.addWidget(self.flag)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.name_label = label(node.get("name") or node.get("country_name") or "节点", "cardTitle", 14, 700)
        top.addWidget(self.name_label)
        kind = "gold" if node.get("is_premium") else "muted"
        self.tag = Pill("极速" if node.get("is_premium") else "免费", kind)
        top.addWidget(self.tag)
        top.addStretch(1)
        col.addLayout(top)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(5)
        status = int(node.get("status") or 1)
        dot_color = SUCCESS if status == 1 else WARNING
        bottom.addWidget(StatusDot(dot_color, 6))
        self.meta_label = label(f"#{node.get('uid')} · {'空闲' if status == 1 else '繁忙'}", "muted", 12)
        bottom.addWidget(self.meta_label)
        bottom.addStretch(1)
        col.addLayout(bottom)
        lay.addLayout(col, 1)
        self.action_btn = QPushButton()
        set_role(self.action_btn, "icon")
        self.action_btn.setFixedSize(32, 32)
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.setToolTip("连接此线路")
        self.action_btn.clicked.connect(lambda: self.action_clicked.emit(self.node))
        lay.addWidget(self.action_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._apply_state()

    def set_state(self, state: str) -> None:
        """state: normal | selected | connected | busy"""
        if state == self._state:
            return
        self._state = state
        self._apply_state()

    def _apply_state(self) -> None:
        self.setProperty("cardState", self._state)
        repolish(self)
        if self._state == "connected":
            self.action_btn.setIcon(icons.icon("check", SUCCESS, 17))
        elif self._state == "busy":
            self.action_btn.setIcon(icons.icon("refresh", ACCENT_LIGHT, 17))
        elif self._state == "selected":
            self.action_btn.setIcon(icons.icon("power", ACCENT_LIGHT, 17))
        else:
            self.action_btn.setIcon(icons.icon("power", TEXT_DIM, 17))

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.setProperty("hover", True)
        repolish(self)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.setProperty("hover", False)
        repolish(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.node)


class EmptyState(QWidget):
    """Centered placeholder with icon, title, message and optional action."""

    action_clicked = pyqtSignal()

    def __init__(self, icon_name: str, title: str, message: str = "", action_text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 36, 20, 36)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge = IconBadge(icon_name, "accent", 56, 26)
        lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = label(title, "sectionTitle", 16, 700)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.title)
        if message:
            self.msg = label(message, "muted", 13, wrap=True)
            self.msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.msg.setMaximumWidth(420)
            lay.addWidget(self.msg, 0, Qt.AlignmentFlag.AlignHCenter)
        if action_text:
            btn = make_button(action_text, "ghost", "refresh", 38)
            btn.clicked.connect(self.action_clicked.emit)
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            lay.addSpacing(4)


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
class BaseDialog(QDialog):
    """Frameless rounded dialog with a draggable title row and shadow."""

    def __init__(self, parent: QWidget | None, title: str, width: int = 460, icon_name: str | None = None, icon_tone: str = "accent") -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self._drag_offset: QPoint | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 22, 22, 22)
        self.card = QFrame()
        self.card.setObjectName("dialogCard")
        self.card.setFixedWidth(width)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(42)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 170))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        root = QVBoxLayout(self.card)
        root.setContentsMargins(24, 20, 24, 22)
        root.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(11)
        if icon_name:
            header.addWidget(IconBadge(icon_name, icon_tone, 38, 19))
        self.title_label = label(title, "sectionTitle", 17, 700)
        header.addWidget(self.title_label, 1)
        close_btn = icon_button("close", "关闭", 30, 16, TEXT_MUTED)
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(12)
        root.addLayout(self.body)
        self._header_widget = QWidget(self.card)
        self._header_widget.setFixedHeight(38)
        self._header_widget.hide()
        for w in (self.card, self.title_label):
            w.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            return False
        if et == QEvent.Type.MouseMove and self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            return False
        if et == QEvent.Type.MouseButtonRelease:
            self._drag_offset = None
        return super().eventFilter(obj, event)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # Size to the layout's full sizeHint (QDialog.adjustSize() can stop at
        # minimumSizeHint, which squeezes fixed-size children like QR codes).
        self.layout().activate()
        hint = self.sizeHint()
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            hint = hint.boundedTo(QSize(max(340, avail.width() - 32), max(320, avail.height() - 40)))
        self.resize(hint)
        parent = self.parentWidget()
        if parent is not None:
            pg = parent.window().frameGeometry()
            x = pg.x() + (pg.width() - self.width()) // 2
            y = pg.y() + (pg.height() - self.height()) // 2
            self.move(max(0, x), max(0, y))
        elif screen is not None:
            avail = screen.availableGeometry()
            self.move(avail.x() + (avail.width() - self.width()) // 2, avail.y() + (avail.height() - self.height()) // 2)

    def add_buttons(self, buttons: Iterable[QPushButton], align_right: bool = True) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        if align_right:
            row.addStretch(1)
        for b in buttons:
            row.addWidget(b)
        self.body.addLayout(row)
        return row


class MessageDialog(BaseDialog):
    def __init__(self, parent: QWidget | None, title: str, message: str, kind: str = "info", confirm_text: str = "知道了", cancel_text: str | None = None, icon_name: str | None = None) -> None:
        icon_map = {"info": "info", "success": "check", "error": "close", "warning": "info", "question": "info"}
        tone_map = {"info": "accent", "success": "success", "error": "danger", "warning": "gold", "question": "accent"}
        super().__init__(parent, title, width=420, icon_name=icon_name or icon_map.get(kind, "info"), icon_tone=tone_map.get(kind, "accent"))
        self.result_ok = False
        msg = label(message, "", 14, color=TEXT_SOFT, wrap=True)
        msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(msg)
        btns: list[QPushButton] = []
        if cancel_text is not None:
            cancel = make_button(cancel_text, "ghost", height=40)
            cancel.clicked.connect(self.reject)
            btns.append(cancel)
        ok = make_button(confirm_text, "primary", height=40)
        ok.setDefault(True)
        ok.clicked.connect(self._accept)
        btns.append(ok)
        self.add_buttons(btns)

    def _accept(self) -> None:
        self.result_ok = True
        self.accept()

    @classmethod
    def info(cls, parent: QWidget | None, title: str, message: str, confirm_text: str = "知道了") -> None:
        dlg = cls(parent, title, message, kind="info", confirm_text=confirm_text)
        dlg.exec()

    @classmethod
    def success(cls, parent: QWidget | None, title: str, message: str, confirm_text: str = "知道了") -> None:
        dlg = cls(parent, title, message, kind="success", confirm_text=confirm_text)
        dlg.exec()

    @classmethod
    def error(cls, parent: QWidget | None, title: str, message: str, confirm_text: str = "知道了") -> None:
        dlg = cls(parent, title, message, kind="error", confirm_text=confirm_text)
        dlg.exec()

    @classmethod
    def confirm(cls, parent: QWidget | None, title: str, message: str, confirm_text: str = "确定", cancel_text: str = "取消") -> bool:
        dlg = cls(parent, title, message, kind="question", confirm_text=confirm_text, cancel_text=cancel_text)
        dlg.exec()
        return dlg.result_ok


# ---------------------------------------------------------------------------
# Toast notification
# ---------------------------------------------------------------------------
class Toast(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 11, 18, 11)
        lay.setSpacing(9)
        self._icon = QLabel()
        self._icon.setFixedSize(18, 18)
        lay.addWidget(self._icon)
        self._label = label("", "", 13, 500, TEXT)
        lay.addWidget(self._label)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._fade_anim: QPropertyAnimation | None = None
        self.hide()

    def show_message(self, text: str, kind: str = "info", duration: int = 2400) -> None:
        color, icon_name = {
            "info": (ACCENT_LIGHT, "info"),
            "success": (SUCCESS, "check"),
            "error": (DANGER, "close"),
            "warning": (WARNING, "info"),
        }.get(kind, (ACCENT_LIGHT, "info"))
        self._icon.setPixmap(icons.pixmap(icon_name, color, 18))
        self._label.setText(text)
        self._label.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 500;")
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.show()
        self._effect.setOpacity(1.0)
        self._anim.stop()
        self._timer.start(duration)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 34
        self.move(max(0, x), max(0, y))

    def _fade_out(self) -> None:
        self._fade_anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_anim.setDuration(220)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self.hide)
        self._fade_anim.start()


# ---------------------------------------------------------------------------
# Form rows / misc
# ---------------------------------------------------------------------------
class FormField(QWidget):
    """Label + input with an optional leading icon and trailing button."""

    def __init__(self, caption: str, placeholder: str = "", password: bool = False, icon_name: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(7)
        self.caption = label(caption, "", 13, 600, TEXT_SOFT)
        lay.addWidget(self.caption)
        self._row = QFrame()
        self._row.setObjectName("inset")
        self._row.setFixedHeight(46)
        rl = QHBoxLayout(self._row)
        rl.setContentsMargins(12, 0, 8, 0)
        rl.setSpacing(8)
        if icon_name:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon_name, TEXT_MUTED, 17))
            ic.setFixedSize(18, 18)
            rl.addWidget(ic)
        self.input = QLineEdit()
        self.input.setPlaceholderText(placeholder)
        self.input.setFrame(False)
        self.input.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0px; font-size: 14px; color: " + TEXT + "; } QLineEdit:focus { border: none; background: transparent; }")
        if password:
            self.input.setEchoMode(self.input.EchoMode.Password)
        rl.addWidget(self.input, 1)
        self.trailing = QPushButton()
        set_role(self.trailing, "icon")
        self.trailing.setFixedSize(32, 32)
        self.trailing.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trailing.hide()
        rl.addWidget(self.trailing)
        self._row.installEventFilter(self)
        lay.addWidget(self._row)
        self._focused = False
        self.input.installEventFilter(self)
        self._password = password
        if password:
            self._setup_eye()

    def _setup_eye(self) -> None:
        self.trailing.show()
        self.trailing.setIcon(icons.icon("eye", TEXT_MUTED, 17))
        self.trailing.setIconSize(QSize(17, 17))
        self.trailing.setToolTip("显示密码")
        self.trailing.clicked.connect(self._toggle_echo)

    def _toggle_echo(self) -> None:
        if self.input.echoMode() == self.input.EchoMode.Password:
            self.input.setEchoMode(self.input.EchoMode.Normal)
            self.trailing.setIcon(icons.icon("eye_off", TEXT_MUTED, 17))
            self.trailing.setToolTip("隐藏密码")
        else:
            self.input.setEchoMode(self.input.EchoMode.Password)
            self.trailing.setIcon(icons.icon("eye", TEXT_MUTED, 17))
            self.trailing.setToolTip("显示密码")

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.input:
            if event.type() == QEvent.Type.FocusIn:
                self._row.setStyleSheet(f"QFrame#inset {{ border: 1px solid {ACCENT}; background: #121A21; }}")
            elif event.type() == QEvent.Type.FocusOut:
                self._row.setStyleSheet("")
        return super().eventFilter(obj, event)

    def text(self) -> str:
        return self.input.text()

    def set_text(self, text: str) -> None:
        self.input.setText(text)

    def set_error(self, on: bool) -> None:
        if on:
            self._row.setStyleSheet(f"QFrame#inset {{ border: 1px solid {DANGER}; background: rgba(255, 92, 108, 0.06); }}")
        else:
            self._row.setStyleSheet("")


class PageHeader(QWidget):
    """Page title block with optional right-aligned actions."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.title_label = label(title, "pageTitle")
        col.addWidget(self.title_label)
        self.subtitle_label: QLabel | None = None
        if subtitle:
            self.subtitle_label = label(subtitle, "pageSubtitle")
            col.addWidget(self.subtitle_label)
        lay.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget)


__all__ = [
    "BaseDialog",
    "ConnectionButton",
    "EmptyState",
    "FlagWidget",
    "FlowLayout",
    "FormField",
    "IconBadge",
    "MenuRow",
    "MessageDialog",
    "NavButton",
    "PageHeader",
    "Pill",
    "ServerCard",
    "Spinner",
    "StatusDot",
    "Toast",
    "clear_layout",
    "hline",
    "hspacer",
    "icon_button",
    "label",
    "make_button",
    "set_role",
    "vspacer",
]
