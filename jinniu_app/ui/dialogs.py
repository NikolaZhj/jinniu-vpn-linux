"""Dialogs: payment QR, order history, password, safe email, about and agreements."""

from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..constants import (
    ACCENT,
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
)
from . import icons
from .async_utils import run_async
from .error_utils import describe_error
from .theme import qcolor
from .widgets import (
    BaseDialog,
    EmptyState,
    FormField,
    IconBadge,
    MessageDialog,
    Pill,
    Spinner,
    hline,
    label,
    make_button,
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


def _qr_matrix(text: str) -> list[list[bool]] | None:
    try:
        import qrcode  # type: ignore

        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=1, border=2)
        qr.add_data(text)
        qr.make(fit=True)
        return [[bool(v) for v in row] for row in qr.get_matrix()]
    except Exception:
        return None


class QRCodeWidget(QWidget):
    """Renders a QR code with rounded white background; falls back to text."""

    def __init__(self, text: str, size: int = 208, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._size = size
        self._matrix = _qr_matrix(text) if text else None
        self.setFixedSize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(rect, 16, 16)
        if not self._matrix:
            p.setPen(QColor("#444A57"))
            p.setFont(QFont("DejaVu Sans", 10))
            p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), "二维码暂不可用\n请复制链接后打开")
            p.end()
            return
        n = len(self._matrix)
        margin = 14.0
        inner = self.width() - margin * 2
        cell = inner / n
        p.setBrush(QColor("#0B0E13"))
        # draw contiguous runs per row for cleaner output
        for r, row in enumerate(self._matrix):
            y = margin + r * cell
            c = 0
            while c < n:
                if row[c]:
                    start = c
                    while c < n and row[c]:
                        c += 1
                    x = margin + start * cell
                    w = (c - start) * cell
                    p.drawRect(QRectF(x, y, w + 0.35, cell + 0.35))
                else:
                    c += 1
        p.end()


# ---------------------------------------------------------------------------
# Payment dialogs
# ---------------------------------------------------------------------------
class PaymentDialog(BaseDialog):
    """QR / redirect payment dialog for Alipay, WeChat Pay and USDT (TRC20)."""

    check_paid = pyqtSignal()

    def __init__(self, parent: QWidget | None, order: dict[str, Any], plan: dict[str, Any], method: dict[str, Any]) -> None:
        self.method = method or {}
        self.plan = plan or {}
        self.order = order or {}
        self._is_usdt = self.method.get("key") == "usdt"
        title = "USDT 支付" if self._is_usdt else f"{self.method.get('name', '扫码')}支付"
        super().__init__(parent, title, width=430, icon_name="qr", icon_tone="gold" if self._is_usdt else "accent")
        self._checking = False
        self._closed_ok = False
        self.body.setSpacing(8)
        self._build()

    def _order_no(self) -> str:
        for k in ("order_id", "order_trano_in", "order_no"):
            v = self.order.get(k)
            if v not in (None, "", 0):
                return str(v)
        return ""

    def _build(self) -> None:
        pay_url = str(self.order.get("pay_url") or self.order.get("order_pay_url") or "")
        address = str(self.order.get("address") or "")
        amount = str(self.order.get("amount") or self.plan.get("price") or "")
        currency = "USDT" if self._is_usdt else "¥"

        # amount banner
        top = QFrame()
        top.setObjectName("inset")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 9, 14, 9)
        tl.setSpacing(10)
        icon_file = self.method.get("icon") or ""
        if icon_file:
            pm = QPixmap(asset_path(f"images/{icon_file}"))
            if not pm.isNull():
                ic = QLabel()
                ic.setPixmap(pm.scaled(QSize(30, 30), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                ic.setFixedSize(32, 32)
                tl.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(self.method.get("name", "在线支付"), "", 13, 600, TEXT_SOFT))
        plan_txt = self.plan.get("label") or (f"{self.plan.get('day')} 天 VIP 套餐" if self.plan.get('day') else "VIP 套餐")
        col.addWidget(label(plan_txt, "", 11, 400, TEXT_MUTED))
        tl.addLayout(col, 1)
        amt_txt = f"{amount} {currency}" if (self._is_usdt or not str(amount).startswith("¥")) else f"{amount}"
        if not self._is_usdt and currency == "¥":
            amt_txt = f"¥{amount}"
        amt = label(amt_txt, "", 22, 800, GOLD_LIGHT if self._is_usdt else ACCENT_LIGHT)
        tl.addWidget(amt)
        self.body.addWidget(top)

        # QR
        qr_text = address if (self._is_usdt and address) else pay_url
        if qr_text:
            self.qr_widget = QRCodeWidget(qr_text, 160)
            self.body.addWidget(self.qr_widget, 0, Qt.AlignmentFlag.AlignHCenter)

        if self._is_usdt:
            info = label("请使用 TRC20 钱包向下方地址转入完全一致的金额", "", 11, 500, TEXT_SOFT, wrap=True)
            info.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.body.addWidget(info)
        elif pay_url:
            info = label(f"请使用{self.method.get('name', '手机 App')}扫码，或在浏览器中打开支付页面完成付款", "", 11, 500, TEXT_SOFT, wrap=True)
            info.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.body.addWidget(info)
        else:
            info = label("订单已创建，请稍候查看支付方式；若无法支付请关闭后重试", "", 11, 500, TEXT_SOFT, wrap=True)
            info.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.body.addWidget(info)

        # copyable value box
        copy_val = address if self._is_usdt else pay_url
        if copy_val:
            box = QFrame()
            box.setObjectName("inset")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 7, 10, 7)
            bl.setSpacing(3)
            cap = "收款地址（TRC20）" if self._is_usdt else "支付链接"
            bl.addWidget(label(cap, "", 11, 500, TEXT_MUTED))
            crow = QHBoxLayout()
            crow.setSpacing(8)
            val = QLabel(copy_val)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {TEXT_SOFT}; font-size: 11px; font-family: 'DejaVu Sans Mono', monospace;")
            crow.addWidget(val, 1)
            copy_btn = make_button("复制", "soft", "copy", height=30)
            copy_btn.setMinimumWidth(74)
            crow.addWidget(copy_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            bl.addLayout(crow)
            self.body.addWidget(box)

            def _do_copy() -> None:
                _copy_text(copy_val)
                copy_btn.setText("已复制")
                QTimer.singleShot(1500, lambda: copy_btn.setText("复制"))

            copy_btn.clicked.connect(_do_copy)

        if pay_url and self._is_usdt:
            open_btn = make_button("在浏览器打开支付页面", "soft", "external", height=36)
            open_btn.clicked.connect(lambda: _open_url(pay_url))
            self.body.addWidget(open_btn)
        elif pay_url:
            open_btn = make_button("在浏览器中打开支付页面", "soft", "external", height=36)
            open_btn.clicked.connect(lambda: _open_url(pay_url))
            self.body.addWidget(open_btn)

        order_no = self._order_no()
        if order_no:
            orow = QHBoxLayout()
            orow.addWidget(label("订单号", "", 11, 400, TEXT_MUTED))
            ono = QLabel(str(order_no))
            ono.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            ono.setStyleSheet(f"color: {TEXT_SOFT}; font-size: 12px; font-weight: 600;")
            orow.addWidget(ono)
            orow.addStretch(1)
            self.body.addLayout(orow)

        self.body.addWidget(hline())
        self.check_btn = make_button("我已完成支付", "gold" if self._is_usdt else "primary", "check", height=40)
        self.check_btn.clicked.connect(self._on_check)
        self.body.addWidget(self.check_btn)
        # One stable-height status/hint row: avoids resizing the dialog (and
        # squeezing the QR) when payment check results arrive.
        self.status_label = label("支付完成后点击「我已完成支付」核对到账。\n若未到账，请稍后重试或联系客服。", "", 11, 400, TEXT_DIM, wrap=True)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.status_label.setFixedHeight(42)
        self.body.addWidget(self.status_label)

    def _on_check(self) -> None:
        if self._checking:
            return
        self.set_checking(True)
        self.check_paid.emit()

    def set_checking(self, checking: bool) -> None:
        self._checking = checking
        self.check_btn.setEnabled(not checking)
        if checking:
            self.check_btn.setText("正在核对支付结果…")
            self.status_label.setText("正在核对支付结果，请稍候…")
            self.status_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-weight: 500;")
        else:
            self.check_btn.setText("我已完成支付")

    def show_result(self, ok: bool, message: str) -> None:
        self.set_checking(False)
        self.status_label.setText(message)
        self.status_label.setStyleSheet(f"color: {SUCCESS if ok else WARNING}; font-size: 11px; font-weight: 600;")
        if ok:
            self._closed_ok = True
            QTimer.singleShot(1100, self.accept)


class OrdersDialog(BaseDialog):
    """Purchase history dialog with refresh."""

    def __init__(self, parent: QWidget | None, controller) -> None:
        super().__init__(parent, "购买记录", width=640, icon_name="clock", icon_tone="accent")
        self.controller = controller
        self._loading = False
        head = QHBoxLayout()
        self.count_label = label("", "", 12, 500, TEXT_MUTED)
        head.addWidget(self.count_label)
        head.addStretch(1)
        self.refresh_btn = make_button("刷新", "soft", "refresh", height=32)
        self.refresh_btn.clicked.connect(self.refresh)
        head.addWidget(self.refresh_btn)
        self.body.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setFixedHeight(380)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_host.setObjectName("rootBackground")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(8)
        self.list_lay.addStretch(1)
        self.scroll.setWidget(self.list_host)
        self.body.addWidget(self.scroll)
        self.loading_row = QWidget()
        lr = QHBoxLayout(self.loading_row)
        lr.setContentsMargins(0, 8, 0, 8)
        lr.addStretch(1)
        lr.addWidget(Spinner(20))
        lr.addWidget(label("正在加载购买记录…", "muted", 12))
        lr.addStretch(1)
        self.loading_row.hide()
        self.body.addWidget(self.loading_row)
        self._rows: list[QWidget] = []
        self.refresh()

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.refresh_btn.setEnabled(False)
        self.loading_row.show()
        run_async(self, self.controller.fetch_orders, self._on_loaded, self._on_error)

    def _clear_rows(self) -> None:
        for w in self._rows:
            w.deleteLater()
        self._rows = []

    def _on_loaded(self, orders: list[dict[str, Any]]) -> None:
        self._loading = False
        self.refresh_btn.setEnabled(True)
        self.loading_row.hide()
        self._clear_rows()
        for i in range(self.list_lay.count() - 1, -1, -1):
            item = self.list_lay.itemAt(i)
            w = item.widget() if item else None
            if w is not None:
                w.deleteLater()
        self.list_lay.addStretch(1)
        self.count_label.setText(f"共 {len(orders)} 笔订单")
        if not orders:
            empty = EmptyState("clock", "暂无购买记录", "开通 VIP 后，订单会显示在这里")
            self.list_lay.insertWidget(0, empty)
            self._rows.append(empty)
            return
        for idx, o in enumerate(orders):
            row = self._make_row(o)
            self.list_lay.insertWidget(idx, row)
            self._rows.append(row)

    def _make_row(self, o: dict[str, Any]) -> QFrame:
        row = QFrame()
        row.setObjectName("orderRow")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(7)
        top.addWidget(label(str(o.get("plan") or "VIP 套餐"), "", 14, 700, TEXT))
        top.addWidget(Pill(str(o.get("channel") or "在线支付"), "muted"))
        top.addStretch(1)
        col.addLayout(top)
        meta = f"订单号 {o.get('order_id', '')} · {o.get('pay_time') or '—'}"
        col.addWidget(label(meta, "", 11, 400, TEXT_MUTED))
        rl.addLayout(col, 1)
        amt = str(o.get("amount") or "")
        if amt:
            ch = str(o.get("channel") or "")
            cur = "$" if "USDT" in ch else "¥"
            rl.addWidget(label(f"{cur}{amt}", "", 15, 700, TEXT_SOFT))
        color = str(o.get("status_color") or TEXT_MUTED)
        st = QLabel(str(o.get("status_label") or ""))
        st.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 700; background: rgba(255,255,255,0.05); border-radius: 9px; padding: 4px 10px;")
        rl.addWidget(st)
        return row

    def _on_error(self, exc: BaseException) -> None:
        self._loading = False
        self.refresh_btn.setEnabled(True)
        self.loading_row.hide()
        self.count_label.setText("加载失败")
        msg = describe_error(exc, "加载购买记录失败，请稍后重试")
        err = label(msg, "", 12, 500, DANGER, wrap=True)
        self.list_lay.insertWidget(0, err)
        self._rows.append(err)


# ---------------------------------------------------------------------------
# Account dialogs
# ---------------------------------------------------------------------------
class ChangePasswordDialog(BaseDialog):
    def __init__(self, parent: QWidget | None, controller, on_changed: Callable[[], None] | None = None) -> None:
        super().__init__(parent, "修改密码", width=430, icon_name="lock", icon_tone="accent")
        self.controller = controller
        self.on_changed = on_changed
        self._busy = False
        self.f_old = FormField("当前密码", "请输入当前密码", password=True, icon_name="lock")
        self.f_new = FormField("新密码", "请输入 6 位以上新密码", password=True, icon_name="lock")
        self.f_cfm = FormField("确认新密码", "请再次输入新密码", password=True, icon_name="lock")
        self.body.addWidget(self.f_old)
        self.body.addWidget(self.f_new)
        self.body.addWidget(self.f_cfm)
        self.err = label("", "", 12, 500, DANGER, wrap=True)
        self.err.hide()
        self.body.addWidget(self.err)
        self.save_btn = make_button("确认修改", "primary", "check", height=42)
        self.save_btn.clicked.connect(self._submit)
        cancel = make_button("取消", "ghost", height=42)
        cancel.clicked.connect(self.reject)
        self.add_buttons([cancel, self.save_btn])
        self.f_cfm.input.returnPressed.connect(self._submit)

    def _set_error(self, text: str) -> None:
        self.err.setText(text)
        self.err.setVisible(bool(text))

    def _submit(self) -> None:
        if self._busy:
            return
        old, new, cfm = self.f_old.text(), self.f_new.text(), self.f_cfm.text()
        if not old:
            self._set_error("请输入当前密码")
            return
        if len(new) < 6:
            self._set_error("新密码长度不能少于 6 位")
            return
        if new != cfm:
            self._set_error("两次输入的新密码不一致")
            return
        if new == old:
            self._set_error("新密码不能与当前密码相同")
            return
        self._set_error("")
        user = self.controller.user or {}
        uid = user.get("id")
        if uid is None or not self.controller.token:
            self._set_error("登录状态已失效，请重新登录")
            return
        self._busy = True
        self.save_btn.setEnabled(False)
        self.save_btn.setText("正在提交…")
        run_async(self, lambda: self.controller.api.change_password(uid, old, new, self.controller.token), self._ok, self._fail)

    def _ok(self, _res: Any) -> None:
        self._busy = False
        self.save_btn.setEnabled(True)
        self.save_btn.setText("确认修改")
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass
        MessageDialog.success(self, "修改成功", "登录密码已更新，请妥善保管新密码。")
        self.accept()

    def _fail(self, exc: BaseException) -> None:
        self._busy = False
        self.save_btn.setEnabled(True)
        self.save_btn.setText("确认修改")
        self._set_error(describe_error(exc, "密码修改失败，请检查当前密码后重试"))


class BindEmailDialog(BaseDialog):
    bound = pyqtSignal(str)

    def __init__(self, parent: QWidget | None, controller) -> None:
        self.controller = controller
        current = str((controller.user or {}).get("email") or "")
        self._has_email = bool(current)
        title = "更换安全邮箱" if self._has_email else "绑定安全邮箱"
        super().__init__(parent, title, width=440, icon_name="mail", icon_tone="accent")
        self._cooldown = 0
        self._busy = False
        self._cooldown_timer = QTimer(self)
        self._cooldown_timer.setInterval(1000)
        self._cooldown_timer.timeout.connect(self._tick_cd)
        if self._has_email:
            box = QFrame()
            box.setObjectName("inset")
            bl = QHBoxLayout(box)
            bl.setContentsMargins(14, 11, 14, 11)
            bl.setSpacing(10)
            bl.addWidget(IconBadge("mail", "success", 34, 17))
            c = QVBoxLayout()
            c.setSpacing(2)
            c.addWidget(label("当前安全邮箱", "", 11, 400, TEXT_MUTED))
            c.addWidget(label(current, "", 14, 600, TEXT))
            bl.addLayout(c, 1)
            self.body.addWidget(box)
            self.body.addWidget(label("如需更换，请填写新的邮箱地址并完成验证。安全邮箱可用于找回密码与接收重要通知。", "muted", 12, wrap=True))
        else:
            self.body.addWidget(label("绑定安全邮箱后，可用于找回密码与接收重要通知。", "muted", 12, wrap=True))
        self.f_email = FormField("邮箱地址", "请输入邮箱地址", icon_name="mail")
        self.body.addWidget(self.f_email)
        code_row = QHBoxLayout()
        code_row.setSpacing(8)
        self.f_code = FormField("邮箱验证码", "请输入 6 位验证码", icon_name="shield")
        code_row.addWidget(self.f_code, 1)
        self.send_btn = make_button("发送验证码", "soft", height=46)
        self.send_btn.setMinimumWidth(120)
        self.send_btn.clicked.connect(self._send_code)
        code_row.addWidget(self.send_btn, 0, Qt.AlignmentFlag.AlignBottom)
        self.body.addLayout(code_row)
        self.err = label("", "", 12, 500, DANGER, wrap=True)
        self.err.hide()
        self.body.addWidget(self.err)
        self.bind_btn = make_button("确认绑定", "primary", "check", height=42)
        self.bind_btn.clicked.connect(self._submit)
        cancel = make_button("取消", "ghost", height=42)
        cancel.clicked.connect(self.reject)
        self.add_buttons([cancel, self.bind_btn])

    def _set_error(self, text: str) -> None:
        self.err.setText(text)
        self.err.setVisible(bool(text))

    def _valid_email(self, s: str) -> bool:
        import re
        return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", s))

    def _tick_cd(self) -> None:
        self._cooldown = max(0, self._cooldown - 1)
        if self._cooldown <= 0:
            self._cooldown_timer.stop()
            self.send_btn.setEnabled(True)
            self.send_btn.setText("发送验证码")
        else:
            self.send_btn.setText(f"重新发送 ({self._cooldown}s)")

    def _send_code(self) -> None:
        if self._cooldown > 0:
            return
        email = self.f_email.text().strip()
        if not self._valid_email(email):
            self._set_error("请输入有效的邮箱地址")
            return
        self._set_error("")
        self.send_btn.setEnabled(False)
        self.send_btn.setText("发送中…")
        token = self.controller.token
        run_async(self, lambda: self.controller.api.send_verify(email, "regEmail", token), self._sent, self._send_fail)

    def _sent(self, _res: Any) -> None:
        self._cooldown = 60
        self.send_btn.setText(f"重新发送 ({self._cooldown}s)")
        self._cooldown_timer.start()

    def _send_fail(self, exc: BaseException) -> None:
        self.send_btn.setEnabled(True)
        self.send_btn.setText("发送验证码")
        self._set_error(describe_error(exc, "验证码发送失败，请稍后重试"))

    def _submit(self) -> None:
        if self._busy:
            return
        email = self.f_email.text().strip()
        code = self.f_code.text().strip()
        if not self._valid_email(email):
            self._set_error("请输入有效的邮箱地址")
            return
        if not code:
            self._set_error("请输入邮箱验证码")
            return
        self._set_error("")
        token = self.controller.token
        if not token:
            self._set_error("登录状态已失效，请重新登录")
            return
        self._busy = True
        self.bind_btn.setEnabled(False)
        self.bind_btn.setText("正在绑定…")
        run_async(self, lambda: self.controller.api.bind_email(email, code, token), lambda _r: self._done(email), self._fail)

    def _done(self, email: str) -> None:
        self._busy = False
        self.bind_btn.setEnabled(True)
        self.bind_btn.setText("确认绑定")
        user = dict(self.controller.user or {})
        user["email"] = email
        self.controller.state.set("user", user)
        self.bound.emit(email)
        MessageDialog.success(self, "绑定成功", f"安全邮箱已更新为 {email}")
        self.accept()

    def _fail(self, exc: BaseException) -> None:
        self._busy = False
        self.bind_btn.setEnabled(True)
        self.bind_btn.setText("确认绑定")
        self._set_error(describe_error(exc, "邮箱绑定失败，请检查验证码后重试"))


# ---------------------------------------------------------------------------
# About / agreements
# ---------------------------------------------------------------------------
class AboutDialog(BaseDialog):
    def __init__(self, parent: QWidget | None, config: dict[str, Any] | None = None, logo_path: str = "") -> None:
        super().__init__(parent, "关于我们", width=480, icon_name="info", icon_tone="accent")
        self.config = config or {}
        cfg = self.config.get("data") if isinstance(self.config.get("data"), dict) else self.config
        cfg = cfg or {}
        self.main_site = str(cfg.get("main_site") or "https://jjspeed.com/")
        self.customer_service = str(cfg.get("customer_service") or "")
        self.customer_email = str(cfg.get("customer_email") or "customer@jjspeed.com")
        top = QHBoxLayout()
        top.setSpacing(14)
        if logo_path:
            pm = QPixmap(logo_path)
            if not pm.isNull():
                ic = QLabel()
                ic.setPixmap(pm.scaled(QSize(64, 64), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                ic.setFixedSize(64, 64)
                top.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(label(APP_NAME, "", 20, 800, TEXT))
        col.addWidget(label(f"{APP_PLATFORM} 移植版  v{APP_VERSION}", "", 12, 600, ACCENT_LIGHT))
        col.addWidget(label(f"为金牛加速器 VIP 账号打造的 {APP_PLATFORM} 桌面客户端", "", 12, 400, TEXT_MUTED, wrap=True))
        top.addLayout(col, 1)
        self.body.addLayout(top)
        self.body.addWidget(hline())
        info_rows = [
            ("globe", "官方网站", self.main_site),
            ("mail", "客服邮箱", self.customer_email),
            ("headset", "在线客服", self.customer_service or "暂未配置"),
        ]
        for ic, k, v in info_rows:
            row = QHBoxLayout()
            row.setSpacing(9)
            row.addWidget(IconBadge(ic, "accent", 30, 15))
            row.addWidget(label(k, "", 12, 500, TEXT_MUTED))
            val = QLabel(v)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            val.setStyleSheet(f"color: {TEXT_SOFT}; font-size: 12px; font-weight: 600;")
            row.addWidget(val, 1)
            self.body.addLayout(row)
        self.body.addWidget(hline())
        disc = label(f"本客户端依据 Android 版金牛加速器 1.0.1 移植，仅用于已订阅账号在 {APP_PLATFORM} 桌面端连接使用。所有线路、账号与支付服务均由原服务提供方运营，本客户端不存储您的账号密码与支付信息。", "", 11, 400, TEXT_MUTED, wrap=True)
        self.body.addWidget(disc)
        site_btn = make_button("访问官网", "soft", "external", height=40)
        site_btn.clicked.connect(lambda: _open_url(self.main_site))
        mail_btn = make_button("复制邮箱", "soft", "copy", height=40)
        mail_btn.clicked.connect(lambda: _copy_text(self.customer_email))
        close_btn = make_button("关闭", "primary", height=40)
        close_btn.clicked.connect(self.accept)
        self.add_buttons([site_btn, mail_btn, close_btn])


class AgreementDialog(BaseDialog):
    def __init__(self, parent: QWidget | None, title: str, body_text: str, width: int = 600, height: int = 420) -> None:
        super().__init__(parent, title, width=width, icon_name="shield", icon_tone="accent")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setFixedHeight(height)
        host = QWidget()
        host.setObjectName("rootBackground")
        lay = QVBoxLayout(host)
        lay.setContentsMargins(2, 2, 8, 2)
        txt = label(body_text, "", 13, 400, TEXT_SOFT, wrap=True)
        txt.setTextFormat(Qt.TextFormat.PlainText)
        txt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(txt)
        lay.addStretch(1)
        scroll.setWidget(host)
        self.body.addWidget(scroll)
        ok = make_button("我已阅读", "primary", height=40)
        ok.clicked.connect(self.accept)
        self.add_buttons([ok])


__all__ = [
    "AboutDialog",
    "AgreementDialog",
    "BindEmailDialog",
    "ChangePasswordDialog",
    "OrdersDialog",
    "PaymentDialog",
    "QRCodeWidget",
]
