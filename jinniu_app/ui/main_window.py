"""Main application window: sidebar navigation, pages and VPN state machine."""

from __future__ import annotations

import threading
import time

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..api import AuthError, NetworkError
from ..constants import (
    APP_NAME,
    APP_PLATFORM,
    APP_VERSION,
    BORDER_SOFT,
    DANGER,
    GOLD,
    GOLD_LIGHT,
    ICONS_DIR,
    IS_WINDOWS,
    RESOURCES_DIR,
    ROOT_DIR,
    SIDEBAR,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
    ensure_dirs,
)
from ..controller import (
    AppController,
    ConnectDenied,
    ConnectError,
    default_server,
    flatten_servers,
)
from ..netcheck import DEFAULT_PROBE_TIMEOUT, probe_tunnel
from ..vpn import VpnError
from . import icons, theme
from .async_utils import run_async
from .error_utils import describe_error
from .login_window import LoginWindow
from .pages import HomePage, ProfilePage, ServersPage, VipPage
from .tray import TrayIcon
from .widgets import MessageDialog, NavButton, Toast, label


PROBE_INTERVAL = 12.0   # seconds between data-plane health probes
PROBE_FAILURES = 2      # consecutive failed probes before auto-disconnecting


def _fmt_clock(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class UserCard(QFrame):
    """Clickable account card at the bottom of the sidebar."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebarUser")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QFrame#sidebarUser { background: #1A1F29; border: 1px solid #262C38; border-radius: 14px; }"
            "QFrame#sidebarUser:hover { background: #202633; border-color: #333C4C; }"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(10)
        self.avatar = QLabel("金")
        self.avatar.setFixedSize(38, 38)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #14465A, stop:1 #0B2834);"
            "border: 1px solid #236179; border-radius: 19px; color: #39D2FF; font-size: 15px; font-weight: 800;"
        )
        lay.addWidget(self.avatar)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self.name_label = QLabel("未登录")
        self.name_label.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 700;")
        self.vip_label = QLabel("登录后同步会员权益")
        self.vip_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; font-weight: 500;")
        col.addWidget(self.name_label)
        col.addWidget(self.vip_label)
        lay.addLayout(col, 1)
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron_right", TEXT_DIM, 16))
        chev.setFixedSize(16, 16)
        lay.addWidget(chev)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class MainWindow(QMainWindow):
    """Top-level window wiring the controller to the four pages."""

    def __init__(self, controller: AppController, app: QApplication) -> None:
        super().__init__()
        self.controller = controller
        self.app = app
        self._toast_widget: Toast | None = None
        self._login_win: LoginWindow | None = None
        self._closing = False

        # VPN state machine
        self._state = "disconnected"  # disconnected | connecting | connected
        self._connect_node: dict | None = None
        self._connected_info: dict | None = None
        self._connect_gen = 0
        self._cancel_requested = False
        self._connect_emitter = None
        self._connect_cancel: threading.Event | None = None
        self._health_busy = False
        self._probe_busy = False
        self._probe_failures = 0
        self._next_probe_at = 0.0
        self._loading_servers = False
        self._bootstrap_busy = False
        self._tray_hint_shown = False
        self._minimize_to_tray = bool(self.controller.state.get("minimize_to_tray", True))

        self.setWindowTitle(APP_NAME)
        icon_file = RESOURCES_DIR / "icon.png"
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))
        self.resize(1180, 760)
        self.setMinimumSize(1040, 690)

        self._build_ui()
        self._build_timer()
        self._center_window(self)

        # System tray (KDE StatusNotifier on Wayland): left click restores the
        # window, right click opens the connection menu, closing the window
        # hides it to the tray (like Steam++) while the VPN keeps running.
        self._tray = TrayIcon(self, minimize_to_tray=self._minimize_to_tray)
        self._tray.show_requested.connect(self._tray_show_window)
        self._tray.toggle_connect_requested.connect(self._tray_toggle_connect)
        self._tray.page_requested.connect(self._tray_open_page)
        self._tray.quit_requested.connect(self._quit_app)
        self._tray.minimize_to_tray_toggled.connect(self._on_minimize_to_tray_toggled)
        self._tray.show()
        self._update_tray()

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("rootBackground")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- sidebar
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(236)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(16, 20, 16, 16)
        sl.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(44, 44)
        logo_pm = QPixmap(str(ICONS_DIR / "jinniu-64.png"))
        if not logo_pm.isNull():
            logo.setPixmap(
                logo_pm.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(1)
        btitle = QLabel(APP_NAME)
        btitle.setStyleSheet(f"color: {TEXT}; font-size: 17px; font-weight: 800;")
        bsub = QLabel(f"JINNIU VPN · {APP_PLATFORM}")
        bsub.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 9px; font-weight: 600;")
        bcol.addWidget(btitle)
        bcol.addWidget(bsub)
        brand.addLayout(bcol, 1)
        sl.addLayout(brand)
        sl.addSpacing(16)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self._nav_buttons: list[NavButton] = []
        for i, (icon_name, text) in enumerate(
            (
                ("home", "首页"),
                ("globe", "线路专区"),
                ("crown", "会员中心"),
                ("user", "个人中心"),
            )
        ):
            btn = NavButton(icon_name, text)
            btn.setChecked(i == 0)
            self.nav_group.addButton(btn, i)
            self._nav_buttons.append(btn)
            sl.addWidget(btn)
        sl.addStretch(1)

        # connection status card
        status_card = QFrame()
        status_card.setObjectName("sidebarStatus")
        status_card.setStyleSheet(
            "QFrame#sidebarStatus { background: #171B22; border: 1px solid #242A35; border-radius: 14px; }"
        )
        scl = QVBoxLayout(status_card)
        scl.setContentsMargins(12, 10, 12, 10)
        scl.setSpacing(3)
        st_row = QHBoxLayout()
        st_row.setSpacing(6)
        self.side_dot = QLabel("●")
        self.side_dot.setStyleSheet(f"color: {TEXT_DIM}; font-size: 11px;")
        self.side_title = QLabel("未连接")
        self.side_title.setStyleSheet(f"color: {TEXT_SOFT}; font-size: 12px; font-weight: 700;")
        st_row.addWidget(self.side_dot)
        st_row.addWidget(self.side_title)
        st_row.addStretch(1)
        self.side_time = QLabel("")
        self.side_time.setStyleSheet(f"color: {SUCCESS}; font-size: 11px; font-weight: 700;")
        self.side_time.hide()
        st_row.addWidget(self.side_time)
        scl.addLayout(st_row)
        self.side_sub = QLabel("点击首页按钮开始连接")
        self.side_sub.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; font-weight: 500;")
        self.side_sub.setWordWrap(True)
        scl.addWidget(self.side_sub)
        sl.addWidget(status_card)
        sl.addSpacing(8)

        self.user_card = UserCard()
        self.user_card.clicked.connect(lambda: self._go_page(3))
        sl.addWidget(self.user_card)
        sl.addSpacing(4)
        ver = QLabel(f"v{APP_VERSION} · {APP_PLATFORM} 移植版")
        ver.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        ver.setStyleSheet(f"color: {TEXT_DIM}; font-size: 9px; font-weight: 500;")
        sl.addWidget(ver)

        root.addWidget(sidebar)

        # ---------------- content stack
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.home = HomePage(self.controller, self)
        self.servers = ServersPage(self.controller, self)
        self.vip = VipPage(self.controller, self)
        self.profile = ProfilePage(self.controller, self)
        self.pages = [self.home, self.servers, self.vip, self.profile]
        for page in self.pages:
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

        self._toast_widget = Toast(central)
        self.nav_group.idClicked.connect(self._go_page)

        # ---------------- signals
        self.home.connect_requested.connect(self._on_home_connect)
        self.home.disconnect_requested.connect(self._on_disconnect_requested)
        self.home.upgrade_requested.connect(lambda: self._go_page(2))
        self.home.browse_servers_requested.connect(lambda: self._go_page(1))
        self.home.quick_server_requested.connect(self._connect_to)
        self.home.server_clicked.connect(self._on_server_clicked)
        self.home.mode_info_requested.connect(self._show_mode_info)

        self.servers.connect_requested.connect(self._connect_to)
        self.servers.refresh_requested.connect(lambda: self._refresh_servers(force=True))
        self.servers.upgrade_requested.connect(lambda: self._go_page(2))

        self.vip.login_required.connect(lambda: self._open_login("请先登录账号后再购买会员"))
        self.vip.vip_changed.connect(self._on_vip_changed)

        self.profile.logout_requested.connect(self._logout)
        self.profile.upgrade_requested.connect(lambda: self._go_page(2))
        self.profile.profile_changed.connect(self._on_profile_changed)

    def _build_timer(self) -> None:
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_second)
        self._timer.start()

    def _center_window(self, win: QWidget, over_main: bool = False) -> None:
        screen = QApplication.primaryScreen()
        cx = cy = None
        if over_main and self.isVisible():
            c = self.frameGeometry().center()
            cx, cy = c.x(), c.y()
        elif screen is not None:
            c = screen.availableGeometry().center()
            cx, cy = c.x(), c.y()
        if cx is not None and cy is not None:
            win.move(cx - win.width() // 2, cy - win.height() // 2)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._toast_widget is not None:
            self._toast_widget.reposition()

    # ------------------------------------------------------------------ toast
    def _toast(self, text: str, kind: str = "info", duration: int = 2400) -> None:
        if self._toast_widget is None or self._closing:
            return
        self._toast_widget.reposition()
        self._toast_widget.show_message(text, kind, duration)
        # When the window is hidden in the tray the in-window toast is invisible,
        # so mirror important messages to a desktop notification.
        if self._tray is not None and self._tray.available and not self.isVisible():
            if self._login_win is None or not self._login_win.isVisible():
                self._tray.notify(text, kind, max(duration, 2800))

    # -------------------------------------------------------------- lifecycle
    def start(self) -> None:
        """Called once after the window is constructed to decide login vs main."""
        ensure_dirs()
        self._sync_from_cache()
        if self.controller.state.is_logged_in:
            self._show_main()
            self._bootstrap(show_toast=False)
        else:
            self._open_login()

    def _show_main(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()

    def _sync_from_cache(self) -> None:
        user = self.controller.user if self.controller.token else None
        vip = self.controller.vip if self.controller.token else {"is_member": 0, "expired_at": ""}
        self.home.set_user(user, vip)
        groups = self.controller.server_groups
        self.home.set_servers(groups)
        self.servers.set_servers(groups)
        self.profile.refresh()
        self.vip.refresh()
        self._update_sidebar_user()
        self._apply_state_ui()

    def _sync_from_controller(self) -> None:
        user = self.controller.user if self.controller.token else None
        vip = self.controller.vip if self.controller.token else {"is_member": 0, "expired_at": ""}
        self.home.set_user(user, vip)
        groups = self.controller.server_groups
        if not self.controller.current_server():
            pick = default_server(groups)
            if pick:
                self.controller.select_server(pick)
        self.home.set_servers(groups)
        self.servers.set_servers(groups)
        self.profile.refresh()
        self.vip.refresh()
        self._update_sidebar_user()
        self._apply_state_ui()

    def _apply_state_ui(self) -> None:
        if self._state == "connected":
            node = (self._connected_info or {}).get("server") or self.controller.current_server()
            self.home.set_connection_state("connected", node, info=self._connected_info)
            self.servers.set_connection_state("connected", node)
        elif self._state == "connecting":
            self.home.set_connection_state("connecting", self._connect_node, progress="正在准备安全连接…")
            self.servers.set_connection_state("connecting", self._connect_node)
        else:
            self.home.set_connection_state("disconnected")
            self.servers.set_connection_state("disconnected")
        self._update_sidebar_status()

    # ------------------------------------------------------------------- nav
    def _go_page(self, index: int) -> None:
        if index < 0 or index >= len(self.pages):
            return
        self.stack.setCurrentIndex(index)
        btn = self.nav_group.button(index)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        if index == 0:
            self.home.refresh_selected()
        elif index == 1:
            self.servers.refresh_selected()
            if not flatten_servers(self.controller.server_groups) and not self._loading_servers:
                self._refresh_servers(force=False)
        elif index == 2:
            self.vip.refresh()
            if not self.controller.config:
                self._ensure_config_async()
        elif index == 3:
            self.profile.refresh()
            if not self.controller.config:
                self._ensure_config_async()
        if self._toast_widget is not None:
            self._toast_widget.reposition()

    def _ensure_config_async(self) -> None:
        def ok(_cfg) -> None:
            self.vip.refresh()
            self.profile.refresh()

        run_async(self, lambda: self.controller.load_config(force=True), ok, lambda _e: None)

    # --------------------------------------------------------------- sidebar
    def _update_sidebar_user(self) -> None:
        c = self.user_card
        if not self.controller.token or not self.controller.user:
            c.avatar.setText("金")
            c.name_label.setText("未登录")
            c.vip_label.setText("登录后同步会员权益")
            c.vip_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; font-weight: 500;")
            return
        user = self.controller.user or {}
        name = str(user.get("name") or user.get("username") or "用户")
        c.avatar.setText(name.strip()[:1].upper() or "金")
        c.name_label.setText(name)
        vip = self.controller.vip or {}
        if int(vip.get("is_member") or 0):
            exp = str(vip.get("expired_at") or "")
            c.vip_label.setText(f"VIP 会员 · 至 {exp[:10]}" if exp else "VIP 会员 · 长期有效")
            c.vip_label.setStyleSheet(f"color: {GOLD_LIGHT}; font-size: 10px; font-weight: 600;")
        else:
            c.vip_label.setText("免费用户 · 每日有限免费时长")
            c.vip_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; font-weight: 500;")

    def _update_sidebar_status(self) -> None:
        if self._state == "connected":
            node = (self._connected_info or {}).get("server") or self.controller.current_server() or {}
            self.side_dot.setStyleSheet(f"color: {SUCCESS}; font-size: 11px;")
            self.side_title.setText("已连接")
            self.side_sub.setText(node.get("name") or "极速线路")
            self.side_time.show()
            self._update_sidebar_clock()
        elif self._state == "connecting":
            node = self._connect_node or {}
            self.side_dot.setStyleSheet(f"color: {WARNING}; font-size: 11px;")
            self.side_title.setText("正在连接…")
            self.side_sub.setText(node.get("name") or "正在建立安全隧道")
            self.side_time.hide()
        else:
            self.side_dot.setStyleSheet(f"color: {TEXT_DIM}; font-size: 11px;")
            self.side_title.setText("未连接")
            self.side_sub.setText("点击首页按钮开始连接")
            self.side_time.hide()
        self._update_tray()

    def _update_sidebar_clock(self) -> None:
        info = self._connected_info or {}
        started = float(info.get("connected_at") or 0)
        if started > 0 and self._state == "connected":
            self.side_time.setText(_fmt_clock(time.time() - started))
        else:
            self.side_time.setText("")

    def _on_second(self) -> None:
        if self._closing:
            return
        if self._state == "connected":
            self.home.tick()
            self._update_sidebar_clock()
            self._update_tray()
            self._health_check()

    # ------------------------------------------------------------- data loads
    def _update_user_ui(self) -> None:
        user = self.controller.user if self.controller.token else None
        vip = self.controller.vip if self.controller.token else {"is_member": 0, "expired_at": ""}
        self.home.set_user(user, vip)
        self._update_sidebar_user()
        self._update_tray()

    def _bootstrap(self, show_toast: bool = False) -> None:
        if self._bootstrap_busy:
            return
        self._bootstrap_busy = True

        def job() -> dict:
            auth_failed = False
            info = None
            if self.controller.token:
                try:
                    info = self.controller.refresh_vip()
                except AuthError:
                    auth_failed = True
                except Exception:
                    pass
            config_err = None
            servers_err = None
            try:
                self.controller.load_config(force=True)
            except Exception as exc:  # noqa: BLE001
                config_err = exc
            try:
                self.controller.load_servers(force=True)
            except Exception as exc:  # noqa: BLE001
                servers_err = exc
            return {"auth_failed": auth_failed, "config_err": config_err, "servers_err": servers_err}

        def ok(res: dict) -> None:
            self._bootstrap_busy = False
            if self._closing:
                return
            if not self.controller.token:
                self._open_login()
                return
            if res.get("auth_failed"):
                self._session_expired()
                return
            self._sync_from_controller()
            errs = [e for e in (res.get("config_err"), res.get("servers_err")) if e is not None]
            if errs and show_toast:
                self._toast("部分数据加载失败：" + describe_error(errs[0]), "warning")

        def err(exc: BaseException) -> None:
            self._bootstrap_busy = False
            if self._closing:
                return
            self._sync_from_controller()
            if show_toast:
                self._toast("刷新失败：" + describe_error(exc), "error")

        run_async(self, job, ok, err)

    def _refresh_servers(self, force: bool = False) -> None:
        if self._loading_servers:
            return
        self._loading_servers = True
        self.servers.set_loading(True)

        def job():
            return self.controller.load_servers(force=force)

        def ok(groups) -> None:
            self._loading_servers = False
            self.servers.set_loading(False)
            if self._closing:
                return
            if not self.controller.current_server():
                pick = default_server(groups)
                if pick:
                    self.controller.select_server(pick)
            self.home.set_servers(groups)
            self.servers.set_servers(groups)
            self._apply_state_ui()
            self._update_sidebar_user()
            if force:
                self._toast("线路列表已更新", "success")

        def err(exc: BaseException) -> None:
            self._loading_servers = False
            self.servers.set_loading(False)
            if self._closing:
                return
            if isinstance(exc, AuthError):
                self._session_expired()
                return
            self._toast("刷新线路失败：" + describe_error(exc, "请检查网络后重试"), "error")

        run_async(self, job, ok, err)

    # ------------------------------------------------------------- login flow
    def _open_login(self, reason: str | None = None) -> None:
        if self._login_win is not None and self._login_win.isVisible():
            self._login_win.raise_()
            self._login_win.activateWindow()
            return
        win = LoginWindow(self.controller, None)
        win.logged_in.connect(self._on_logged_in)
        win.closed.connect(self._on_login_closed)
        self._login_win = win
        was_visible = self.isVisible()
        self._center_window(win, over_main=was_visible)
        # Only the login window should be visible while logged out; when the user
        # closes it without logging in, _on_login_closed quits the app.
        if was_visible:
            self.hide()
        if reason:
            win.show_notice(reason)
        win.show()
        win.raise_()
        win.activateWindow()
        self._update_tray()

    def _on_login_closed(self) -> None:
        self._login_win = None
        if self._closing:
            return
        if not self.controller.token and not self.isVisible():
            # With a tray available the app stays resident like Steam++, so the
            # user can reopen the login window from the tray icon at any time.
            if self._can_minimize_to_tray():
                self._to_tray_hint()
            else:
                self._shutdown()

    def _on_logged_in(self, user: dict) -> None:
        win = self._login_win
        self._login_win = None
        if win is not None:
            win.blockSignals(True)
            win.close()
            win.deleteLater()
        if self._closing:
            return
        self._show_main()
        self._update_user_ui()
        self._sync_from_cache()
        self._go_page(0)
        self._bootstrap(show_toast=False)
        name = (user or {}).get("name") or (user or {}).get("username") or "用户"
        self._toast(f"欢迎回来，{name}", "success")

    def _session_expired(self, message: str = "登录已过期，请重新登录") -> None:
        if self._state != "disconnected":
            self._set_disconnected()
        self.controller.state.clear_session()
        self._update_user_ui()
        self.profile.refresh()
        self.vip.refresh()
        if self.isVisible():
            MessageDialog.info(self, "登录已过期", message, "重新登录")
        self._open_login()

    def _logout(self) -> None:
        if self._state == "connecting":
            self._cancel_requested = True
            self._connect_gen += 1
        if self._state != "disconnected":
            self._set_disconnected()

        def done(_res=None) -> None:
            if self._closing:
                return
            self._sync_from_cache()
            self.home.refresh_selected()
            self.servers.refresh_selected()
            self._toast("已退出登录", "info")
            self._open_login()

        run_async(self, self.controller.logout, done, lambda _e: done())

    # ------------------------------------------------------------- connection
    def _safe_stop(self) -> None:
        try:
            self.controller.disconnect()
        except Exception:
            pass

    def _on_home_connect(self) -> None:
        if self._state == "connected":
            self._on_disconnect_requested()
            return
        if self._state == "connecting":
            self.cancel_connect()
            return
        if not self.controller.token:
            self._open_login("请先登录账号后再连接 VPN")
            return
        node = self.controller.current_server() or default_server(self.controller.server_groups)
        if not node:
            self._toast("暂无可用的线路，请先刷新线路列表", "warning")
            self._go_page(1)
            return
        self._connect_to(node)

    def _on_disconnect_requested(self) -> None:
        if self._state == "connecting":
            self.cancel_connect()
            return
        if self._state != "connected":
            return
        self._set_disconnected()
        self._toast("已断开连接", "info")

        def fail(exc: BaseException) -> None:
            if not self._closing:
                self._toast("断开连接时出现异常：" + describe_error(exc, "请稍后重试"), "warning")

        run_async(self, self._safe_stop, None, fail)

    def _on_server_clicked(self, node: dict) -> None:
        self.controller.select_server(node)
        self.home.refresh_selected()
        self.servers.refresh_selected()
        self._go_page(1)

    def _connect_to(self, node: dict | None = None) -> None:
        if self._closing:
            return
        if not self.controller.token:
            self._open_login("请先登录账号后再连接 VPN")
            return
        if self._state == "connecting":
            self._toast("正在连接中，请稍候…", "info", 1600)
            return
        node = node or self.controller.current_server() or default_server(self.controller.server_groups)
        if not node:
            MessageDialog.info(
                self,
                "暂无可用线路",
                "线路列表为空，请前往线路专区刷新后重试。",
                "刷新线路",
            )
            self._go_page(1)
            self._refresh_servers(force=True)
            return
        if self._state == "connected":
            cur = (self._connected_info or {}).get("server") or self.controller.current_server() or {}
            if cur.get("uid") == node.get("uid"):
                self._toast("当前已连接该线路", "info", 1600)
                return
            try:
                self.controller.disconnect()
            except Exception:
                pass
            self._connected_info = None
            self._state = "disconnected"

        self.controller.select_server(node)
        self._connect_node = node
        self._connect_gen += 1
        gen = self._connect_gen
        self._cancel_requested = False
        self._connect_cancel = threading.Event()
        self._state = "connecting"
        self.home.set_connection_state("connecting", node, progress="正在准备安全连接…")
        self.servers.set_connection_state("connecting", node)
        self._update_sidebar_status()
        self.profile.refresh()

        def job(progress) -> dict:
            if not self.controller.vpn.available(refresh=True):
                fallback = "未找到 OpenVPN 组件，请重新安装金牛加速器" if IS_WINDOWS else "连接助手不可用，请运行 install.sh 安装"
                raise VpnError(self.controller.vpn.unavailable_reason or fallback)
            return self.controller.connect(node, progress, cancelled=self._connect_cancel)

        def on_progress(text: str) -> None:
            if gen != self._connect_gen or self._closing:
                return
            self.home.set_progress(text)
            if self._state == "connecting":
                self.side_sub.setText(text)

        def on_ok(info: dict) -> None:
            self._on_connect_ok(gen, info)

        def on_err(exc: BaseException) -> None:
            self._on_connect_err(gen, exc)

        self._connect_emitter = run_async(self, job, on_ok, on_err, on_progress=on_progress, with_progress=True)

    def cancel_connect(self) -> None:
        if self._state != "connecting":
            return
        self._cancel_requested = True
        if self._connect_cancel is not None:
            self._connect_cancel.set()
        self._connect_gen += 1
        self._set_disconnected()
        self._toast("已取消连接", "info")
        run_async(self, self._safe_stop, None, lambda _e: None)

    def _set_disconnected(self) -> None:
        self._state = "disconnected"
        self._connect_node = None
        self._connected_info = None
        self._health_busy = False
        self._probe_busy = False
        self._probe_failures = 0
        self._next_probe_at = 0.0
        self._cancel_requested = False
        self.home.set_connection_state("disconnected")
        self.servers.set_connection_state("disconnected")
        self._update_sidebar_status()
        self.profile.refresh()

    def _on_connect_ok(self, gen: int, info: dict) -> None:
        if self._closing:
            return
        if gen != self._connect_gen or self._cancel_requested:
            run_async(self, self._safe_stop, None, lambda _e: None)
            return
        self._cancel_requested = False
        node = info.get("server") or self._connect_node or self.controller.current_server() or {}
        self._state = "connected"
        self._connect_node = node
        self._connected_info = info
        self._health_busy = False
        self._probe_busy = False
        self._probe_failures = 0
        self._next_probe_at = time.time() + PROBE_INTERVAL
        self._update_user_ui()
        self.home.set_connection_state("connected", node, info=info)
        self.servers.set_connection_state("connected", node)
        self._update_sidebar_status()
        self._update_sidebar_user()
        self.profile.refresh()
        self.vip.refresh()
        if info.get("auto_switched"):
            self._toast(f"原线路无响应，已自动切换至 {node.get('name') or '可用线路'}", "success", 3600)
        else:
            self._toast(f"连接成功 · {node.get('name') or '极速线路'}", "success")

    def _on_connect_err(self, gen: int, exc: BaseException) -> None:
        if self._closing or gen != self._connect_gen:
            return
        if self._cancel_requested:
            self._cancel_requested = False
            self._set_disconnected()
            run_async(self, self._safe_stop, None, lambda _e: None)
            return
        self._set_disconnected()
        if isinstance(exc, AuthError):
            self._session_expired(str(exc.message or "登录已过期，请重新登录"))
            return
        # A connection started from the tray menu may fail while the main window
        # is hidden; bring it up so the detail dialog has a visible parent.
        if not self.isVisible() and self._tray is not None and self._tray.available:
            self._show_main()
        if isinstance(exc, ConnectDenied):
            msg = exc.message or "当前无法连接该线路"
            if "VIP" in msg or "会员" in msg or "免费时长" in msg:
                if MessageDialog.confirm(self, "无法连接", msg, "前往会员中心", "取消"):
                    self._go_page(2)
            else:
                MessageDialog.info(self, "无法连接", msg)
            return
        if isinstance(exc, VpnError):
            msg = exc.message or "VPN 连接失败"
            if IS_WINDOWS:
                if "管理员" in msg or "权限" in msg:
                    MessageDialog.error(
                        self,
                        "需要管理员权限",
                        f"{msg}\n\n请关闭本程序，右键点击「金牛加速器」图标，选择「以管理员身份运行」后重试。",
                    )
                else:
                    detail = msg
                    tail = (exc.log_tail or "").strip()
                    if tail:
                        detail += "\n\n诊断日志（末尾）：\n" + tail[-600:]
                    MessageDialog.error(self, "连接失败", detail)
                return
            if "install.sh" in msg or "助手" in msg or "sudo" in msg:
                MessageDialog.error(
                    self,
                    "连接助手不可用",
                    f"{msg}\n\n请在应用目录运行安装脚本后重试：\n\n    cd {ROOT_DIR}\n    sudo ./install.sh",
                )
            else:
                detail = msg
                tail = (exc.log_tail or "").strip()
                if tail:
                    detail += "\n\n诊断日志（末尾）：\n" + tail[-600:]
                MessageDialog.error(self, "连接失败", detail)
            return
        if isinstance(exc, ConnectError):
            detail = exc.message or "VPN 连接失败"
            tail = (exc.log_tail or "").strip()
            if tail:
                detail += "\n\n诊断日志（末尾）：\n" + tail[-600:]
            MessageDialog.error(self, "连接失败", detail)
            return
        MessageDialog.error(self, "连接失败", describe_error(exc, "连接失败，请稍后重试"))

    def _health_check(self) -> None:
        if self._state != "connected":
            return
        if not self._health_busy:
            self._health_busy = True
            gen = self._connect_gen

            def ok(st: dict) -> None:
                self._health_busy = False
                if self._closing or gen != self._connect_gen or self._state != "connected":
                    return
                if not st.get("running"):
                    self._on_tunnel_lost()

            def err(_exc: BaseException) -> None:
                self._health_busy = False

            run_async(self, self.controller.connection_status, ok, err)

        # Data-plane watchdog: a node can keep the OpenVPN control channel up
        # while silently dropping every packet.  In that state DNS (pointed at
        # 8.8.8.8 through the tunnel) fails and the whole desktop appears
        # offline, so probe real traffic and tear the tunnel down if it stays
        # dead for two consecutive checks.
        if self._probe_busy or time.time() < self._next_probe_at:
            return
        self._probe_busy = True
        self._next_probe_at = time.time() + PROBE_INTERVAL
        gen = self._connect_gen

        def probe() -> tuple[bool, str]:
            return probe_tunnel(DEFAULT_PROBE_TIMEOUT)

        def probe_ok(res: tuple[bool, str]) -> None:
            self._probe_busy = False
            if self._closing or gen != self._connect_gen or self._state != "connected":
                return
            alive = bool(res[0]) if isinstance(res, tuple) and res else bool(res)
            if alive:
                self._probe_failures = 0
                return
            self._probe_failures += 1
            if self._probe_failures >= PROBE_FAILURES:
                self._on_tunnel_unresponsive()

        def probe_err(_exc: BaseException) -> None:
            self._probe_busy = False

        run_async(self, probe, probe_ok, probe_err)

    def _on_tunnel_lost(self) -> None:
        node = (self._connected_info or {}).get("server") or self._connect_node or {}
        self._set_disconnected()
        try:
            self.controller.mark_node_failed(node.get("uid"))
        except Exception:
            pass
        self._toast("VPN 连接已断开，请检查网络后重新连接", "warning", 3200)

    def _on_tunnel_unresponsive(self) -> None:
        if self._state != "connected":
            return
        node = (self._connected_info or {}).get("server") or self._connect_node or {}
        self._set_disconnected()
        try:
            self.controller.mark_node_failed(node.get("uid"))
        except Exception:
            pass
        self._toast("当前线路无响应，已自动断开并恢复网络，请切换其他线路", "warning", 4200)
        run_async(self, self._safe_stop, None, lambda _e: None)

    # ------------------------------------------------------------------ tray
    def _update_tray(self) -> None:
        tray = getattr(self, "_tray", None)
        if tray is None or not tray.available:
            return
        node = (
            (self._connected_info or {}).get("server")
            or self._connect_node
            or self.controller.current_server()
            or {}
        )
        started = float((self._connected_info or {}).get("connected_at") or 0)
        seconds = max(0.0, time.time() - started) if self._state == "connected" and started > 0 else 0.0
        tray.update_state(self._state, node=node, connected_seconds=seconds, logged_in=bool(self.controller.token))

    def _can_minimize_to_tray(self) -> bool:
        return bool(
            self._minimize_to_tray
            and getattr(self, "_tray", None) is not None
            and self._tray.available
        )

    def _to_tray_hint(self) -> None:
        if self._tray_hint_shown:
            return
        self._tray_hint_shown = True
        if self._tray is not None and self._tray.available:
            self._tray.notify(
                "金牛加速器已最小化到系统托盘，VPN 连接会继续保持。\n点击托盘图标可恢复窗口。",
                "info",
                3400,
            )

    def _on_minimize_to_tray_toggled(self, checked: bool) -> None:
        self._minimize_to_tray = bool(checked)
        self.controller.state.set("minimize_to_tray", self._minimize_to_tray)
        if self._minimize_to_tray:
            self._toast("关闭窗口时将最小化到系统托盘，VPN 连接保持不断开", "info", 3200)

    def _tray_show_window(self) -> None:
        if self._closing:
            return
        if self._login_win is not None and self._login_win.isVisible():
            self._login_win.raise_()
            self._login_win.activateWindow()
            return
        if not self.controller.token:
            self._open_login()
            return
        if self.isMinimized():
            self.showNormal()
        self._show_main()

    def _tray_open_page(self, index: int) -> None:
        if self._closing:
            return
        if not self.controller.token:
            self._open_login("请先登录账号")
            return
        if self.isMinimized():
            self.showNormal()
        self._show_main()
        self._go_page(index)

    def _tray_toggle_connect(self) -> None:
        if self._closing:
            return
        if not self.controller.token:
            self._tray_show_window()
            return
        if self._state == "connected":
            self._on_disconnect_requested()
            return
        if self._state == "connecting":
            self.cancel_connect()
            return
        node = self.controller.current_server() or default_server(self.controller.server_groups)
        if not node:
            self._tray_open_page(1)
            self._refresh_servers(force=True)
            return
        self._connect_to(node)

    def _quit_app(self) -> None:
        if self._closing:
            return
        self._shutdown()

    def _shutdown(self) -> None:
        """Tear down VPN/UI and exit the process (tray quit, close-to-quit, logout fallback)."""
        if self._closing:
            return
        was_connecting = self._state == "connecting"
        self._closing = True
        self._timer.stop()
        self._cancel_requested = True
        if self._connect_cancel is not None:
            self._connect_cancel.set()
        self._connect_gen += 1
        if self._tray is not None:
            try:
                self._tray.hide()
            except Exception:
                pass
        if self._login_win is not None:
            try:
                self._login_win.blockSignals(True)
                self._login_win.close()
            except Exception:
                pass
            self._login_win = None
        # Let an in-flight connect worker observe cancellation (so it cannot
        # start a tunnel after we tear down), then stop any helper process.
        if was_connecting:
            lock = getattr(self.controller, "_connect_lock", None)
            if lock is not None:
                acquired = False
                try:
                    acquired = lock.acquire(timeout=8.0)
                except Exception:
                    acquired = False
                if acquired:
                    try:
                        lock.release()
                    except Exception:
                        pass
        try:
            if self.controller.token or self._state != "disconnected" or was_connecting:
                self.controller.disconnect()
        except Exception:
            pass
        self._state = "disconnected"
        QApplication.quit()

    def _show_mode_info(self) -> None:
        MessageDialog.info(
            self,
            "连接模式",
            "本客户端默认使用「全局模式」：连接后设备的全部网络流量都会经过加密隧道转发。\n\n"
            "原 Android 版的「指定应用」分流依赖系统 VPNService，本移植版暂未实现；如需访问特定地区的服务，请选择对应地区的线路。",
        )

    # ---------------------------------------------------------------- events
    def _on_vip_changed(self) -> None:
        self._update_user_ui()
        self.home.refresh_selected()
        self.profile.refresh()
        self.vip.refresh()

    def _on_profile_changed(self) -> None:
        self._update_user_ui()
        self.profile.refresh()
        self.vip.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing:
            event.accept()
            return
        if self._can_minimize_to_tray():
            # Like Steam++: closing the window keeps the app (and VPN) running
            # in the system tray; quit explicitly from the tray menu.
            event.ignore()
            self.hide()
            self._to_tray_hint()
            return
        event.accept()
        self._shutdown()


__all__ = ["MainWindow"]
