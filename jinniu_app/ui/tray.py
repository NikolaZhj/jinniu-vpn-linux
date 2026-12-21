"""System tray icon and menu (KDE StatusNotifier / XEmbed) for 金牛加速器.

Behaves like Steam++ / Watt Toolkit: the app keeps running in the system tray,
left-clicking the tray icon restores the window, right-clicking opens a menu
with connection controls, page shortcuts, a close-to-tray preference and quit.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QObject, QSize, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from ..constants import APP_NAME, ACCENT, RESOURCES_DIR, SUCCESS, WARNING


def _fmt_clock(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class TrayIcon(QObject):
    """Wraps QSystemTrayIcon with a status-aware icon and menu."""

    show_requested = pyqtSignal()
    toggle_connect_requested = pyqtSignal()
    page_requested = pyqtSignal(int)
    quit_requested = pyqtSignal()
    minimize_to_tray_toggled = pyqtSignal(bool)

    def __init__(self, parent: QObject | None = None, icon_path: Path | None = None, minimize_to_tray: bool = True) -> None:
        super().__init__(parent)
        self._icon_path = Path(icon_path) if icon_path else RESOURCES_DIR / "icon.png"
        self._minimize_to_tray = bool(minimize_to_tray)
        self._state = "disconnected"
        self._logged_in = False
        self._node_name = ""
        self._last_tooltip = ""
        self._last_status = ""
        self._last_toggle = ""
        self._last_icon_key = ""
        self._tray: QSystemTrayIcon | None = None
        self._menu: QMenu | None = None
        self._act_show: QAction | None = None
        self._act_status: QAction | None = None
        self._act_toggle: QAction | None = None
        self._act_minimize: QAction | None = None
        self._act_quit: QAction | None = None
        self._icons: dict[str, QIcon] = {}
        self._available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        if not self._available:
            return

        self._icons = self._build_icons()
        self._tray = QSystemTrayIcon(self)
        self._tray.setIcon(self._icons["idle"])
        self._tray.setToolTip(APP_NAME)
        self._menu = self._build_menu()
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        self._tray.messageClicked.connect(self.show_requested.emit)

    # ------------------------------------------------------------------ API
    @property
    def available(self) -> bool:
        return self._available and self._tray is not None

    @property
    def menu(self) -> QMenu | None:
        return self._menu

    @property
    def minimize_to_tray(self) -> bool:
        return self._minimize_to_tray

    def show(self) -> None:
        if self._tray is not None:
            self._tray.show()

    def hide(self) -> None:
        if self._tray is not None:
            self._tray.hide()

    def notify(self, message: str, kind: str = "info", msecs: int = 3200, title: str = APP_NAME) -> None:
        """Show a desktop notification through the tray (when supported)."""
        if self._tray is None or not QSystemTrayIcon.supportsMessages():
            return
        icon = {
            "success": QSystemTrayIcon.MessageIcon.Information,
            "warning": QSystemTrayIcon.MessageIcon.Warning,
            "error": QSystemTrayIcon.MessageIcon.Critical,
        }.get(kind, QSystemTrayIcon.MessageIcon.Information)
        self._tray.showMessage(title, message, icon, max(1500, int(msecs)))

    def update_state(self, state: str, node: dict | None = None, connected_seconds: float = 0.0, logged_in: bool = False) -> None:
        """Refresh icon, tooltip and menu labels from the VPN state machine."""
        self._state = state
        self._logged_in = bool(logged_in)
        self._node_name = str((node or {}).get("name") or "")
        if self._tray is None:
            return

        if not self._logged_in:
            icon_key = "idle"
            tooltip = f"{APP_NAME}\n未登录 · 点击打开登录窗口"
            status = "状态：未登录"
            toggle = "登录账号…"
        elif state == "connected":
            icon_key = "connected"
            name = self._node_name or "极速线路"
            clock = _fmt_clock(connected_seconds)
            tooltip = f"{APP_NAME}\n已连接 · {name} · {clock}"
            status = f"状态：已连接 · {name} · {clock}"
            toggle = "断开连接"
        elif state == "connecting":
            icon_key = "connecting"
            name = self._node_name
            suffix = f" {name}" if name else ""
            tooltip = f"{APP_NAME}\n正在连接…{suffix}"
            status = f"状态：正在连接…{suffix}"
            toggle = "取消连接"
        else:
            icon_key = "idle"
            tooltip = f"{APP_NAME}\n未连接 · 点击托盘图标打开主界面"
            status = "状态：未连接"
            toggle = "一键连接"

        if icon_key != self._last_icon_key:
            self._tray.setIcon(self._icons.get(icon_key, self._icons["idle"]))
            self._last_icon_key = icon_key
        if tooltip != self._last_tooltip:
            self._tray.setToolTip(tooltip)
            self._last_tooltip = tooltip
        if self._menu is not None:
            if status != self._last_status:
                self._act_status.setText(status)
                self._last_status = status
            if toggle != self._last_toggle:
                self._act_toggle.setText(toggle)
                self._last_toggle = toggle
            self._act_toggle.setEnabled(True)

    def set_minimize_to_tray(self, checked: bool) -> None:
        self._minimize_to_tray = bool(checked)
        if self._act_minimize is not None:
            self._act_minimize.blockSignals(True)
            self._act_minimize.setChecked(self._minimize_to_tray)
            self._act_minimize.blockSignals(False)

    # --------------------------------------------------------------- internals
    def _build_icons(self) -> dict[str, QIcon]:
        base = QIcon(str(self._icon_path)) if self._icon_path.exists() else QIcon()
        size = 64
        plain = base.pixmap(QSize(size, size))
        if plain.isNull():
            plain = QPixmap(size, size)
            plain.fill(QColor(ACCENT))
        return {
            "idle": QIcon(plain),
            "connected": QIcon(self._with_badge(plain, QColor(SUCCESS))),
            "connecting": QIcon(self._with_badge(plain, QColor(WARNING))),
        }

    @staticmethod
    def _with_badge(base: QPixmap, color: QColor) -> QPixmap:
        pm = QPixmap(base)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = pm.width()
        radius = max(9.0, w * 0.23)
        cx = w - radius - 1.0
        cy = w - radius - 1.0
        # White ring keeps the status dot readable on top of the dark logo.
        painter.setPen(QPen(QColor("#FFFFFF"), max(2.5, w * 0.06)))
        painter.setBrush(color)
        painter.drawEllipse(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))
        painter.end()
        return pm

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setObjectName("trayMenu")

        self._act_show = QAction("显示主界面", menu)
        self._act_show.triggered.connect(lambda _checked=False: self.show_requested.emit())
        menu.addAction(self._act_show)
        menu.setDefaultAction(self._act_show)
        menu.addSeparator()

        self._act_status = QAction("状态：未连接", menu)
        self._act_status.setEnabled(False)
        menu.addAction(self._act_status)

        self._act_toggle = QAction("一键连接", menu)
        self._act_toggle.triggered.connect(lambda _checked=False: self.toggle_connect_requested.emit())
        menu.addAction(self._act_toggle)
        menu.addSeparator()

        self._page_actions: list[QAction] = []
        for text, index in (("线路专区", 1), ("会员中心", 2), ("个人中心", 3)):
            act = QAction(text, menu)
            act.triggered.connect(lambda _checked=False, idx=index: self.page_requested.emit(idx))
            menu.addAction(act)
            self._page_actions.append(act)
        menu.addSeparator()

        self._act_minimize = QAction("关闭窗口时最小化到托盘", menu)
        self._act_minimize.setCheckable(True)
        self._act_minimize.setChecked(self._minimize_to_tray)
        self._act_minimize.toggled.connect(self._on_minimize_toggled)
        menu.addAction(self._act_minimize)
        menu.addSeparator()

        self._act_quit = QAction("退出金牛加速器", menu)
        self._act_quit.triggered.connect(lambda _checked=False: self.quit_requested.emit())
        menu.addAction(self._act_quit)
        self._last_status = "状态：未连接"
        self._last_toggle = "一键连接"
        return menu

    def _on_minimize_toggled(self, checked: bool) -> None:
        self._minimize_to_tray = bool(checked)
        self.minimize_to_tray_toggled.emit(self._minimize_to_tray)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.MiddleClick,
        ):
            self.show_requested.emit()


__all__ = ["TrayIcon"]
