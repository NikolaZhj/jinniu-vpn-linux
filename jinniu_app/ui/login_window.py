"""Login / registration / password-reset window."""

from __future__ import annotations

import re

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..constants import (
    ACCENT,
    ACCENT_LIGHT,
    APP_NAME,
    APP_NAME_EN,
    APP_PLATFORM,
    APP_PLATFORM_SHORT,
    APP_VERSION,
    BG,
    ICONS_DIR,
    IMAGES_DIR,
    RESOURCES_DIR,
    TEXT,
    TEXT_MUTED,
    TEXT_SOFT,
    asset_path,
)
from .async_utils import run_async
from .error_utils import describe_error
from .theme import apply_theme, font
from .widgets import (
    FormField,
    IconBadge,
    MessageDialog,
    label,
    make_button,
)


class BrandPanel(QWidget):
    """Left decorative panel with brand identity and feature highlights."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._map = QPixmap(asset_path("map.png"))
        self._logo = QPixmap(str(ICONS_DIR / "jinniu-128.png"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(44, 46, 40, 34)
        lay.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(14)
        logo = QLabel()
        if not self._logo.isNull():
            logo.setPixmap(self._logo.scaled(74, 74, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        logo.setFixedSize(74, 74)
        brand_row.addWidget(logo)
        brand_col = QVBoxLayout()
        brand_col.setContentsMargins(0, 0, 0, 0)
        brand_col.setSpacing(4)
        name = label(APP_NAME, "", 28, 800, TEXT)
        en = QLabel(APP_NAME_EN.upper())
        en_font = font(11, 600)
        en_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.6)
        en.setFont(en_font)
        en.setStyleSheet(f"color: {ACCENT_LIGHT};")
        brand_col.addWidget(name)
        brand_col.addWidget(en)
        brand_row.addLayout(brand_col)
        brand_row.addStretch(1)
        lay.addLayout(brand_row)

        lay.addSpacing(46)
        headline = label("畅连全球\n极速随行", "", 34, 800, TEXT)
        headline.setStyleSheet(f"color: {TEXT}; line-height: 140%;")
        lay.addWidget(headline)
        lay.addSpacing(14)
        sub = label(f"金牛加速器 {APP_PLATFORM} 桌面版，为你的每一次连接保驾护航。", "", 14, 400, TEXT_MUTED, wrap=True)
        sub.setMaximumWidth(330)
        lay.addWidget(sub)
        lay.addSpacing(38)

        features = [
            ("bolt", "覆盖全球的极速线路"),
            ("shield", "AES-256 银行级加密"),
            ("power", "一键连接，简单易用"),
        ]
        for icon_name, text in features:
            row = QHBoxLayout()
            row.setSpacing(12)
            badge = IconBadge(icon_name, "accent", 34, 17)
            row.addWidget(badge)
            row.addWidget(label(text, "", 14, 500, TEXT_SOFT))
            row.addStretch(1)
            lay.addLayout(row)
            lay.addSpacing(12)

        lay.addStretch(1)
        foot = label(f"{APP_PLATFORM_SHORT} · 桌面客户端  v{APP_VERSION}", "", 12, 400, "#6E7A8C")
        lay.addWidget(foot)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(self.rect())
        grad = QLinearGradient(0, 0, rect.width(), rect.height())
        grad.setColorAt(0.0, QColor("#0B1E29"))
        grad.setColorAt(0.5, QColor("#0B141C"))
        grad.setColorAt(1.0, QColor("#0A0E14"))
        p.fillRect(rect, grad)

        glow = QRadialGradient(rect.width() * 0.18, rect.height() * 0.12, rect.width() * 0.95)
        glow.setColorAt(0.0, QColor(0, 183, 238, 68))
        glow.setColorAt(0.55, QColor(0, 183, 238, 18))
        glow.setColorAt(1.0, QColor(0, 183, 238, 0))
        p.fillRect(rect, glow)

        gold_glow = QRadialGradient(rect.width() * 0.92, rect.height() * 0.9, rect.width() * 0.6)
        gold_glow.setColorAt(0.0, QColor(245, 196, 81, 34))
        gold_glow.setColorAt(1.0, QColor(245, 196, 81, 0))
        p.fillRect(rect, gold_glow)

        # subtle decorative rings
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, r in enumerate((120, 180, 245)):
            p.setPen(QColor(255, 255, 255, 10 if i else 16))
            p.drawEllipse(QPointF(rect.width() - 30, 40), r, r)

        # dotted world map near the bottom
        if not self._map.isNull():
            mw = rect.width() * 1.08
            mh = mw * self._map.height() / max(1, self._map.width())
            target = QRectF(-14, rect.height() - mh * 0.86, mw, mh)
            p.setOpacity(0.16)
            p.drawPixmap(target, self._map, QRectF(self._map.rect()))
            p.setOpacity(1.0)

        # right edge divider
        p.setPen(QColor(255, 255, 255, 14))
        p.drawLine(int(rect.width()) - 1, 0, int(rect.width()) - 1, int(rect.height()))
        p.end()


class LoginWindow(QWidget):
    logged_in = pyqtSignal(dict)
    closed = pyqtSignal()

    def __init__(self, controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._busy = False
        self._forgot_step = 1
        self._forgot_email = ""
        self._allow_close = False
        self.setWindowTitle(f"{APP_NAME} - 登录")
        icon_file = RESOURCES_DIR / "icon.png"
        if icon_file.exists():
            self.setWindowIcon(QIcon(str(icon_file)))
        self.setMinimumSize(940, 620)
        self.resize(1000, 660)
        self.setStyleSheet(f"QWidget#loginRoot {{ background: {BG}; }}")

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(BrandPanel())

        right = QWidget()
        right.setObjectName("loginRoot")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(56, 36, 56, 30)
        right_lay.setSpacing(0)
        right_lay.addStretch(1)

        self.stack = QStackedWidget()
        self.stack.setFixedWidth(388)
        self.stack.setSizePolicy(self.stack.sizePolicy().horizontalPolicy(), self.stack.sizePolicy().verticalPolicy())
        right_lay.addWidget(self.stack, 0, Qt.AlignmentFlag.AlignHCenter)

        self._build_login_page()
        self._build_register_page()
        self._build_forgot_page()
        self.stack.addWidget(self._login_page)
        self.stack.addWidget(self._register_page)
        self.stack.addWidget(self._forgot_page)

        right_lay.addStretch(1)
        footer = label("© 2026 金牛加速器 · 保留所有权利", "", 12, 400, "#4E5668")
        footer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        right_lay.addWidget(footer, 0, Qt.AlignmentFlag.AlignHCenter)

        root.addWidget(right, 1)

        self._center_on_screen()
        self._prefill()

    # ------------------------------------------------------------------ pages
    def _heading(self, title: str, subtitle: str) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        col.addWidget(label(title, "", 26, 800, TEXT))
        col.addWidget(label(subtitle, "", 13, 400, TEXT_MUTED, wrap=True))
        return col

    def _build_login_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        lay.addLayout(self._heading("欢迎回来", "登录你的金牛加速器账号，开启极速网络体验"))
        lay.addSpacing(4)

        self.login_user = FormField("账号", "请输入用户名或邮箱", icon_name="user")
        self.login_pass = FormField("密码", "请输入密码", password=True, icon_name="lock")
        lay.addWidget(self.login_user)
        lay.addWidget(self.login_pass)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.login_error = label("", "errorLabel", wrap=True)
        self.login_error.hide()
        row.addWidget(self.login_error, 1)
        forgot = make_button("忘记密码？", "link", height=28)
        forgot.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 13px; padding: 2px 0; }}")
        forgot.clicked.connect(lambda: self._switch_page(2))
        row.addWidget(forgot, 0, Qt.AlignmentFlag.AlignRight)
        lay.addLayout(row)

        self.login_btn = make_button("登 录", "primary", height=46)
        self.login_btn.setDefault(True)
        self.login_btn.clicked.connect(self._do_login)
        lay.addWidget(self.login_btn)

        join_row = QHBoxLayout()
        join_row.setSpacing(4)
        join_row.addStretch(1)
        join_row.addWidget(label("还没有账号？", "", 13, 400, TEXT_MUTED))
        reg_link = make_button("立即注册", "link", height=28)
        reg_link.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 13px; font-weight: 600; padding: 2px; }}")
        reg_link.clicked.connect(lambda: self._switch_page(1))
        join_row.addWidget(reg_link)
        join_row.addStretch(1)
        lay.addLayout(join_row)

        lay.addSpacing(6)
        agree = QLabel()
        agree.setTextFormat(Qt.TextFormat.RichText)
        agree.setWordWrap(True)
        agree.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        service_url = self._config_url("service_url", "/service")
        private_url = self._config_url("private_url", "/protocol")
        agree.setText(
            f'<span style="color:{TEXT_MUTED}; font-size:12px;">登录即代表同意 </span>'
            f'<a href="{service_url}" style="color:{ACCENT_LIGHT}; text-decoration:none;">《用户服务协议》</a>'
            f'<span style="color:{TEXT_MUTED}; font-size:12px;"> 与 </span>'
            f'<a href="{private_url}" style="color:{ACCENT_LIGHT}; text-decoration:none;">《隐私政策》</a>'
        )
        agree.setOpenExternalLinks(True)
        lay.addWidget(agree)

        for field, action in ((self.login_user, self._do_login), (self.login_pass, self._do_login)):
            field.input.returnPressed.connect(action)
        self._login_page = page

    def _build_register_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addLayout(self._heading("创建账号", "注册金牛加速器，新用户可享免费线路体验"))
        lay.addSpacing(2)

        self.reg_user = FormField("用户名", "4 位以上字母或数字", icon_name="user")
        self.reg_pass = FormField("密码", "请输入 6 位以上密码", password=True, icon_name="lock")
        self.reg_pass2 = FormField("确认密码", "请再次输入密码", password=True, icon_name="lock")
        lay.addWidget(self.reg_user)
        lay.addWidget(self.reg_pass)
        lay.addWidget(self.reg_pass2)

        self.reg_error = label("", "errorLabel", wrap=True)
        self.reg_error.hide()
        lay.addWidget(self.reg_error)

        self.reg_btn = make_button("注册并登录", "primary", height=46)
        self.reg_btn.clicked.connect(self._do_register)
        lay.addWidget(self.reg_btn)
        for field in (self.reg_user, self.reg_pass, self.reg_pass2):
            field.input.returnPressed.connect(self._do_register)

        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch(1)
        row.addWidget(label("已有账号？", "", 13, 400, TEXT_MUTED))
        back = make_button("返回登录", "link", height=28)
        back.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 13px; font-weight: 600; padding: 2px; }}")
        back.clicked.connect(lambda: self._switch_page(0))
        row.addWidget(back)
        row.addStretch(1)
        lay.addLayout(row)
        self._register_page = page

    def _build_forgot_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addLayout(self._heading("找回密码", "通过注册邮箱验证并重置登录密码"))
        lay.addSpacing(2)

        self.forgot_email = FormField("注册邮箱", "请输入注册时绑定的邮箱", icon_name="mail")
        lay.addWidget(self.forgot_email)

        self.forgot_code_row = QWidget()
        code_lay = QHBoxLayout(self.forgot_code_row)
        code_lay.setContentsMargins(0, 0, 0, 0)
        code_lay.setSpacing(8)
        self.forgot_code = FormField("邮箱验证码", "请输入 6 位验证码", icon_name="shield")
        code_lay.addWidget(self.forgot_code, 1)
        self.send_code_btn = make_button("发送验证码", "ghost", height=46)
        self.send_code_btn.setMinimumWidth(112)
        self.send_code_btn.clicked.connect(self._send_code)
        code_lay.addWidget(self.send_code_btn, 0, Qt.AlignmentFlag.AlignBottom)
        self.forgot_code_row.hide()
        lay.addWidget(self.forgot_code_row)

        self.forgot_new = FormField("新密码", "请输入 6 位以上新密码", password=True, icon_name="lock")
        self.forgot_new2 = FormField("确认新密码", "请再次输入新密码", password=True, icon_name="lock")
        self.forgot_new.hide()
        self.forgot_new2.hide()
        lay.addWidget(self.forgot_new)
        lay.addWidget(self.forgot_new2)

        self.forgot_error = label("", "errorLabel", wrap=True)
        self.forgot_error.hide()
        self.forgot_info = label("", "", 12, 500, ACCENT_LIGHT, wrap=True)
        self.forgot_info.hide()
        lay.addWidget(self.forgot_error)
        lay.addWidget(self.forgot_info)

        self.forgot_btn = make_button("发送验证码", "primary", height=46)
        self.forgot_btn.clicked.connect(self._do_forgot)
        lay.addWidget(self.forgot_btn)
        self.forgot_email.input.returnPressed.connect(self._do_forgot)
        self.forgot_code.input.returnPressed.connect(self._do_forgot)
        self.forgot_new.input.returnPressed.connect(self._do_forgot)

        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch(1)
        row.addWidget(label("想起密码了？", "", 13, 400, TEXT_MUTED))
        back = make_button("返回登录", "link", height=28)
        back.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 13px; font-weight: 600; padding: 2px; }}")
        back.clicked.connect(lambda: self._switch_page(0))
        row.addWidget(back)
        row.addStretch(1)
        lay.addLayout(row)
        self._forgot_page = page

    # ----------------------------------------------------------------- helpers
    def _config_url(self, key: str, path: str) -> str:
        cfg = self.controller.config if isinstance(getattr(self.controller, "config", None), dict) else {}
        val = str(cfg.get(key) or path)
        if val.startswith("http://") or val.startswith("https://"):
            return val
        base = str(cfg.get("main_site") or "https://jjspeed.com/").rstrip("/")
        if not val.startswith("/"):
            val = "/" + val
        return base + val

    def _center_on_screen(self) -> None:
        screen = self.screen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.x() + (geo.width() - self.width()) // 2, geo.y() + (geo.height() - self.height()) // 2)

    def _prefill(self) -> None:
        last = ""
        try:
            last = str(self.controller.state.get("last_username", "") or "")
        except Exception:
            last = ""
        if last:
            self.login_user.set_text(last)
            self.login_pass.input.setFocus()
        else:
            self.login_user.input.setFocus()

    def _switch_page(self, index: int) -> None:
        self._clear_errors()
        if index == 2:
            self._reset_forgot()
        self.stack.setCurrentIndex(index)
        if index == 0:
            self.login_user.input.setFocus()
        elif index == 1:
            self.reg_user.input.setFocus()
        else:
            self.forgot_email.input.setFocus()

    def _clear_errors(self) -> None:
        for lbl in (self.login_error, self.reg_error, self.forgot_error):
            lbl.setText("")
            lbl.hide()
        self.forgot_info.setText("")
        self.forgot_info.hide()
        for field in (self.login_user, self.login_pass, self.reg_user, self.reg_pass, self.reg_pass2, self.forgot_email):
            field.set_error(False)

    def _reset_forgot(self) -> None:
        self._forgot_step = 1
        self._forgot_email = ""
        self.forgot_email.input.setReadOnly(False)
        self.forgot_email.input.setEnabled(True)
        self.forgot_code_row.hide()
        self.forgot_new.hide()
        self.forgot_new2.hide()
        self.forgot_btn.setText("发送验证码")
        self.forgot_code.set_text("")
        self.forgot_new.set_text("")
        self.forgot_new2.set_text("")
        self.send_code_btn.setEnabled(True)
        self.send_code_btn.setText("发送验证码")

    def _set_busy(self, busy: bool, btn=None, busy_text: str = "") -> None:
        self._busy = busy
        for b in (self.login_btn, self.reg_btn, self.forgot_btn, self.send_code_btn):
            b.setEnabled(not busy)
        if btn is not None:
            if busy:
                btn.setProperty("_idle_text", btn.text())
                btn.setText(busy_text)
            else:
                idle = btn.property("_idle_text")
                if idle:
                    btn.setText(str(idle))

    def _show_error(self, which: str, text: str) -> None:
        lbl = {"login": self.login_error, "reg": self.reg_error, "forgot": self.forgot_error}[which]
        lbl.setStyleSheet("")
        lbl.setText(text)
        lbl.show()

    def show_notice(self, text: str) -> None:
        """Show an informational notice on the login form (e.g. login required)."""
        if not text:
            return
        self._clear_errors()
        self.login_error.setStyleSheet(f"color: {ACCENT_LIGHT}; font-size: 12px; font-weight: 600;")
        self.login_error.setText(text)
        self.login_error.show()

    # ------------------------------------------------------------------ actions
    def _do_login(self) -> None:
        if self._busy:
            return
        self._clear_errors()
        account = self.login_user.text().strip()
        password = self.login_pass.text()
        if not account:
            self.login_user.set_error(True)
            self._show_error("login", "请输入用户名或邮箱")
            self.login_user.input.setFocus()
            return
        if not password:
            self.login_pass.set_error(True)
            self._show_error("login", "请输入密码")
            self.login_pass.input.setFocus()
            return
        self._set_busy(True, self.login_btn, "登录中…")

        def work():
            return self.controller.login(account, password)

        def ok(user):
            self._set_busy(False, self.login_btn)
            try:
                self.controller.state.set("last_username", account)
            except Exception:
                pass
            self.logged_in.emit(user)

        def err(exc):
            self._set_busy(False, self.login_btn)
            self._show_error("login", describe_error(exc, "登录失败，请检查账号或密码"))
            self.login_pass.set_error(True)

        run_async(self, work, ok, err)

    def _do_register(self) -> None:
        if self._busy:
            return
        self._clear_errors()
        username = self.reg_user.text().strip()
        password = self.reg_pass.text()
        password2 = self.reg_pass2.text()
        if not re.fullmatch(r"[A-Za-z0-9]{4,}", username):
            self.reg_user.set_error(True)
            self._show_error("reg", "用户名需为 4 位以上字母或数字")
            self.reg_user.input.setFocus()
            return
        if len(password) < 6:
            self.reg_pass.set_error(True)
            self._show_error("reg", "密码长度不能少于 6 位")
            self.reg_pass.input.setFocus()
            return
        if password != password2:
            self.reg_pass2.set_error(True)
            self._show_error("reg", "两次输入的密码不一致")
            self.reg_pass2.input.setFocus()
            return
        self._set_busy(True, self.reg_btn, "注册中…")

        def work():
            self.controller.register(username, password)
            return self.controller.login(username, password)

        def ok(user):
            self._set_busy(False, self.reg_btn)
            try:
                self.controller.state.set("last_username", username)
            except Exception:
                pass
            self.logged_in.emit(user)

        def err(exc):
            self._set_busy(False, self.reg_btn)
            self._show_error("reg", describe_error(exc, "注册失败，请稍后重试"))

        run_async(self, work, ok, err)

    def _validate_forgot_email(self) -> bool:
        email = self.forgot_email.text().strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            self.forgot_email.set_error(True)
            self._show_error("forgot", "请输入有效的邮箱地址")
            self.forgot_email.input.setFocus()
            return False
        return True

    def _send_code(self, advance: bool = False) -> None:
        if self._busy:
            return
        self._clear_errors()
        if not self._validate_forgot_email():
            return
        email = self.forgot_email.text().strip()
        self._set_busy(True, self.send_code_btn, "发送中…")

        def ok(_res):
            self._set_busy(False, self.send_code_btn)
            self.forgot_info.setText("验证码已发送，请查收邮箱（含垃圾邮件箱）")
            self.forgot_info.show()
            if advance and self._forgot_step == 1:
                self._forgot_step = 2
                self._forgot_email = email
                self.forgot_email.input.setEnabled(False)
                self.forgot_code_row.show()
                self.forgot_new.show()
                self.forgot_new2.show()
                self.forgot_btn.setText("重置密码")
                self.forgot_code.input.setFocus()

        def err(exc):
            self._set_busy(False, self.send_code_btn)
            self._show_error("forgot", describe_error(exc, "验证码发送失败，请稍后重试"))

        run_async(self, lambda: self.controller.api.send_verify(email, "find"), ok, err)

    def _do_forgot(self) -> None:
        if self._busy:
            return
        self._clear_errors()
        if not self._validate_forgot_email():
            return
        email = self.forgot_email.text().strip()
        if self._forgot_step == 1:
            self._send_code(advance=True)
            return
        code = self.forgot_code.text().strip()
        new_password = self.forgot_new.text()
        new_password2 = self.forgot_new2.text()
        if not code:
            self.forgot_code.set_error(True)
            self._show_error("forgot", "请输入邮箱验证码")
            self.forgot_code.input.setFocus()
            return
        if len(new_password) < 6:
            self.forgot_new.set_error(True)
            self._show_error("forgot", "新密码长度不能少于 6 位")
            self.forgot_new.input.setFocus()
            return
        if new_password != new_password2:
            self.forgot_new2.set_error(True)
            self._show_error("forgot", "两次输入的新密码不一致")
            self.forgot_new2.input.setFocus()
            return
        self._set_busy(True, self.forgot_btn, "提交中…")

        def work():
            self.controller.api.reset_password(self._forgot_email, code, new_password)

        def ok(_res):
            self._set_busy(False, self.forgot_btn)
            MessageDialog.success(self, "密码重置成功", "请使用新密码重新登录。", "去登录")
            self.login_user.set_text(self._forgot_email)
            self.login_pass.set_text("")
            self._switch_page(0)
            self.login_pass.input.setFocus()

        def err(exc):
            self._set_busy(False, self.forgot_btn)
            self._show_error("forgot", describe_error(exc, "密码重置失败，请稍后重试"))

        run_async(self, work, ok, err)

    # ------------------------------------------------------------------- close
    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed.emit()
        event.accept()


__all__ = ["BrandPanel", "LoginWindow"]
