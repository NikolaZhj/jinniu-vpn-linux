"""Profile page: account overview, security settings, support and preferences."""

from __future__ import annotations

import time

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...constants import (
    ACCENT_LIGHT,
    APP_NAME,
    APP_PLATFORM,
    APP_VERSION,
    DANGER,
    GOLD_LIGHT,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
    asset_path,
    country_name,
)
from .. import icons
from ..dialogs import (
    AboutDialog,
    BindEmailDialog,
    ChangePasswordDialog,
    OrdersDialog,
)
from ..widgets import (
    IconBadge,
    MenuRow,
    PageHeader,
    Pill,
    hline,
    label,
    make_button,
    set_role,
)


def _copy_text(text: str) -> None:
    cb = QApplication.clipboard()
    if cb is not None:
        cb.setText(text)


def _open_url(url: str) -> bool:
    if not url:
        return False
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return QDesktopServices.openUrl(QUrl(url))


class ProfilePage(QWidget):
    logout_requested = pyqtSignal()
    upgrade_requested = pyqtSignal()
    profile_changed = pyqtSignal()

    def __init__(self, controller, main, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.main = main
        self._toast_timers: list[QTimer] = []
        self._build_ui()

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName("rootBackground")
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(18)

        header = PageHeader("个人中心", "管理账号信息、安全设置与偏好")
        self.refresh_btn = make_button("刷新", "soft", "refresh", height=38)
        self.refresh_btn.clicked.connect(self.refresh_profile)
        header.add_action(self.refresh_btn)
        root.addWidget(header)

        # account card
        card = QFrame()
        card.setObjectName("card")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(22, 20, 22, 20)
        cl.setSpacing(16)
        self.avatar = QLabel("金")
        self.avatar.setFixedSize(66, 66)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setStyleSheet(
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #123B4C, stop:1 #0B2531);"
            f"border: 1px solid #1F566B; border-radius: 33px; color: {ACCENT_LIGHT}; font-size: 26px; font-weight: 800;"
        )
        cl.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(5)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self.name_label = label("—", "", 20, 800, TEXT)
        name_row.addWidget(self.name_label)
        self.vip_pill = Pill("免费用户", "muted")
        name_row.addWidget(self.vip_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        name_row.addStretch(1)
        col.addLayout(name_row)
        self.id_label = label("", "", 12, 500, TEXT_MUTED)
        col.addWidget(self.id_label)
        self.email_label = label("", "", 12, 500, TEXT_SOFT)
        col.addWidget(self.email_label)
        self.expiry_label = label("", "", 12, 400, TEXT_MUTED)
        col.addWidget(self.expiry_label)
        cl.addLayout(col, 1)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.upgrade_btn = make_button("会员中心", "gold", "crown_fill", height=36)
        self.upgrade_btn.clicked.connect(self.upgrade_requested.emit)
        right.addWidget(self.upgrade_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.conn_hint = label("", "", 11, 400, TEXT_MUTED)
        self.conn_hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(self.conn_hint)
        cl.addLayout(right)
        root.addWidget(card)

        # account & security
        root.addWidget(label("账号与安全", "sectionTitle"))
        sec = QFrame()
        sec.setObjectName("card")
        sec_lay = QVBoxLayout(sec)
        sec_lay.setContentsMargins(6, 6, 6, 6)
        sec_lay.setSpacing(0)
        self.row_email = MenuRow("mail", "安全邮箱", "用于找回密码与接收重要通知", "未绑定", tone="accent")
        self.row_email.clicked.connect(self._open_bind_email)
        sec_lay.addWidget(self.row_email)
        sec_lay.addWidget(hline())
        self.row_password = MenuRow("lock", "修改密码", "定期更换密码，保护账号安全", "", tone="accent")
        self.row_password.clicked.connect(self._open_change_password)
        sec_lay.addWidget(self.row_password)
        sec_lay.addWidget(hline())
        self.row_orders = MenuRow("clock", "购买记录", "查看历史订单与支付状态", "", tone="gold")
        self.row_orders.clicked.connect(self._open_orders)
        sec_lay.addWidget(self.row_orders)
        root.addWidget(sec)

        # support
        root.addWidget(label("服务与支持", "sectionTitle"))
        sup = QFrame()
        sup.setObjectName("card")
        sup_lay = QVBoxLayout(sup)
        sup_lay.setContentsMargins(6, 6, 6, 6)
        sup_lay.setSpacing(0)
        self.row_service = MenuRow("headset", "客服中心", "在线客服，快速解决订阅与使用问题", "", tone="accent")
        self.row_service.clicked.connect(self._open_service)
        sup_lay.addWidget(self.row_service)
        sup_lay.addWidget(hline())
        self.row_mail = MenuRow("mail", "联系客服邮箱", "发送邮件至客服邮箱", "", tone="accent")
        self.row_mail.clicked.connect(self._copy_email)
        sup_lay.addWidget(self.row_mail)
        sup_lay.addWidget(hline())
        self.row_about = MenuRow("info", "关于我们", "版本信息、官网与免责声明", "", tone="")
        self.row_about.clicked.connect(self._open_about)
        sup_lay.addWidget(self.row_about)
        root.addWidget(sup)

        # general
        root.addWidget(label("通用设置", "sectionTitle"))
        gen = QFrame()
        gen.setObjectName("card")
        gen_lay = QVBoxLayout(gen)
        gen_lay.setContentsMargins(6, 6, 6, 6)
        gen_lay.setSpacing(0)
        self.row_lang = MenuRow("globe", "语言", "界面显示语言", "简体中文", tone="")
        self.row_lang.clicked.connect(self._open_language)
        gen_lay.addWidget(self.row_lang)
        gen_lay.addWidget(hline())
        self.row_cache = MenuRow("trash", "清除缓存", "清除本地配置与线路缓存", "", tone="")
        self.row_cache.clicked.connect(self._clear_cache)
        gen_lay.addWidget(self.row_cache)
        root.addWidget(gen)

        # logout
        logout_row = QHBoxLayout()
        logout_row.setSpacing(12)
        self.logout_btn = make_button("退出登录", "danger", "logout", height=44)
        self.logout_btn.clicked.connect(self._logout)
        logout_row.addWidget(self.logout_btn, 1)
        root.addLayout(logout_row)
        ver = label(f"{APP_NAME} · {APP_PLATFORM} 移植版 v{APP_VERSION} · 账号数据仅保存在本机", "", 11, 400, TEXT_DIM)
        ver.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        root.addWidget(ver)
        root.addStretch(1)

    # ---------------------------------------------------------------- refresh
    def refresh(self) -> None:
        self._update_account()
        self._update_rows()

    def refresh_profile(self) -> None:
        """Refresh VIP state from the server, then repaint."""
        self.refresh()

        def job() -> dict:
            return self.controller.refresh_vip()

        from ..async_utils import run_async
        from ..error_utils import describe_error
        from ..widgets import MessageDialog

        def ok(_info) -> None:
            self.refresh()
            self.profile_changed.emit()

        def fail(exc: BaseException) -> None:
            MessageDialog.error(self.window(), "刷新失败", describe_error(exc, "无法获取最新账号信息，请检查网络后重试"))

        run_async(self, job, ok, fail)

    def _update_account(self) -> None:
        user = self.controller.user or {}
        vip = self.controller.vip or {}
        is_vip = bool(int(vip.get("is_member") or 0))
        exp = str(vip.get("expired_at") or "")
        name = str(user.get("name") or user.get("username") or "用户")
        initial = name.strip()[:1].upper() if name.strip() else "金"
        self.avatar.setText(initial)
        self.name_label.setText(name)
        uid = user.get("id")
        self.id_label.setText(f"账号 ID：{uid}" if uid is not None else "账号 ID：—")
        email = str(user.get("email") or "")
        if email:
            self.email_label.setText(f"{email}")
        else:
            self.email_label.setText("尚未绑定安全邮箱")
        if is_vip:
            self.vip_pill.setText("VIP 会员")
            self.vip_pill.setObjectName("pillGold")
            self.expiry_label.setText(f"会员有效期至 {exp or '长期有效'}")
            self.expiry_label.setStyleSheet(f"color: {GOLD_LIGHT}; font-size: 12px; font-weight: 500;")
            self.upgrade_btn.setText("续费 VIP")
        else:
            self.vip_pill.setText("免费用户")
            self.vip_pill.setObjectName("pillMuted")
            self.expiry_label.setText("开通 VIP，解锁全球极速线路与无限时长")
            self.expiry_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 12px; font-weight: 400;")
            self.upgrade_btn.setText("开通 VIP")
        self.vip_pill.style().unpolish(self.vip_pill)
        self.vip_pill.style().polish(self.vip_pill)
        # connection hint
        try:
            st = self.controller.connection_status()
            if st.get("running"):
                node = self.controller.current_server() or {}
                self.conn_hint.setText(f"已连接 · {node.get('name') or '极速线路'}")
                self.conn_hint.setStyleSheet(f"color: {SUCCESS}; font-size: 11px; font-weight: 600;")
            else:
                self.conn_hint.setText("当前未连接")
                self.conn_hint.setStyleSheet(f"color: {TEXT_DIM}; font-size: 11px; font-weight: 500;")
        except Exception:
            self.conn_hint.setText("")

    def _update_rows(self) -> None:
        user = self.controller.user or {}
        email = str(user.get("email") or "")
        self.row_email.set_right_text(email if email else "未绑定")
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        cfg = data or {}
        mail = str(cfg.get("customer_email") or "customer@jjspeed.com")
        self.row_mail.set_right_text(mail)
        self.row_email.set_right_text(email if email else "未绑定")

    def _flash_row(self, row: MenuRow, text: str, revert: str, ms: int = 1600) -> None:
        row.set_right_text(text)
        t = QTimer(self)
        t.setSingleShot(True)
        t.timeout.connect(lambda: row.set_right_text(revert))
        t.start(ms)
        self._toast_timers.append(t)

    # ---------------------------------------------------------------- actions
    def _open_bind_email(self) -> None:
        dlg = BindEmailDialog(self.window(), self.controller)
        dlg.bound.connect(self._on_email_bound)
        dlg.exec()

    def _on_email_bound(self, email: str) -> None:
        self.refresh()
        self.profile_changed.emit()

    def _open_change_password(self) -> None:
        dlg = ChangePasswordDialog(self.window(), self.controller)
        dlg.exec()

    def _open_orders(self) -> None:
        if not self.controller.token:
            return
        dlg = OrdersDialog(self.window(), self.controller)
        dlg.exec()

    def _open_about(self) -> None:
        dlg = AboutDialog(self.window(), self.controller.config, asset_path("images/vpn_logo.png"))
        dlg.exec()

    def _open_service(self) -> None:
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        url = str((data or {}).get("customer_service") or "")
        if not url:
            from ..widgets import MessageDialog

            MessageDialog.info(self.window(), "客服中心", "暂未配置在线客服地址，您可以通过客服邮箱联系我们。")
            return
        _open_url(url)

    def _copy_email(self) -> None:
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        email = str((data or {}).get("customer_email") or "customer@jjspeed.com")
        _copy_text(email)
        self._flash_row(self.row_mail, "已复制到剪贴板", email)

    def _open_language(self) -> None:
        from ..widgets import MessageDialog

        MessageDialog.info(
            self.window(),
            "语言",
            "当前版本界面语言为简体中文。\n\n繁体中文与 English 界面将在后续版本中提供，敬请期待。",
        )

    def _clear_cache(self) -> None:
        from ..widgets import MessageDialog

        if not MessageDialog.confirm(self.window(), "清除缓存", "将清除本地保存的套餐配置与线路列表缓存，不会影响您的账号与登录状态。确定继续吗？", "清除", "取消"):
            return
        self.controller.state.clear_cache()
        self.row_cache.set_right_text("已清除")
        self._toast_timers.append(self._delayed_reset_cache_row())
        MessageDialog.success(self.window(), "缓存已清除", "本地缓存已清除，刷新页面后将重新从服务器获取最新配置与线路。")
        self.profile_changed.emit()

    def _delayed_reset_cache_row(self) -> QTimer:
        t = QTimer(self)
        t.setSingleShot(True)
        t.timeout.connect(lambda: self.row_cache.set_right_text(""))
        t.start(1800)
        return t

    def _logout(self) -> None:
        from ..widgets import MessageDialog

        if not MessageDialog.confirm(
            self.window(),
            "退出登录",
            "退出登录后将断开当前 VPN 连接，并清除本机保存的登录状态。确定要退出吗？",
            "退出登录",
            "取消",
        ):
            return
        self.logout_requested.emit()


__all__ = ["ProfilePage"]
