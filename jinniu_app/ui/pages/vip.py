"""VIP membership page: status, plans, payment methods, benefits and support."""

from __future__ import annotations

import time
from typing import Any, Callable

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...constants import (
    ACCENT,
    ACCENT_LIGHT,
    BORDER,
    DANGER,
    GOLD,
    GOLD_LIGHT,
    PAY_METHODS,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
    asset_path,
)
from .. import icons
from ..async_utils import run_async
from ..dialogs import OrdersDialog, PaymentDialog
from ..error_utils import describe_error
from ..theme import repolish
from ..widgets import (
    EmptyState,
    IconBadge,
    PageHeader,
    Pill,
    clear_layout,
    hline,
    label,
    make_button,
    set_role,
)


def _clickthrough(widget: QWidget) -> QWidget:
    """Let mouse presses on decorative children reach the parent button."""
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return widget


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


def _parse_expiry(expired_at: str) -> float:
    try:
        return time.mktime(time.strptime(str(expired_at), "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return 0.0


def _fmt_remaining(expired_at: str) -> tuple[str, bool]:
    """Return (human remaining duration, expired_flag)."""
    ts = _parse_expiry(expired_at)
    if ts <= 0:
        return "—", False
    diff = ts - time.time()
    if diff <= 0:
        return "已到期", True
    days = int(diff // 86400)
    hours = int((diff % 86400) // 3600)
    if days >= 1:
        return (f"{days} 天" if hours == 0 else f"{days} 天 {hours} 小时"), False
    minutes = int(diff // 60)
    if hours >= 1:
        return f"{hours} 小时 {minutes % 60} 分钟", False
    return f"{minutes} 分钟", False


def _fmt_expiry_date(expired_at: str) -> str:
    s = str(expired_at or "").strip()
    if not s:
        return "长期有效"
    try:
        return time.strftime("%Y-%m-%d", time.strptime(s, "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return s


class PlanCard(QPushButton):
    """Selectable VIP plan card (embeds labels inside a checkable button)."""

    def __init__(self, plan: dict[str, Any], currency: str, base_price: float | None = None, tag: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plan = plan
        self.currency = currency
        self.setCheckable(True)
        set_role(self, "plan")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        day = self._day()
        try:
            price = float(str(plan.get("price") or 0))
        except Exception:
            price = 0.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(6)
        title = _clickthrough(label(f"{day} 天", "", 15, 700, TEXT))
        top.addWidget(title)
        top.addStretch(1)
        if tag:
            tag_l = _clickthrough(QLabel(tag))
            if tag in ("推荐", "最划算"):
                tag_l.setStyleSheet("color: #1B1505; background: #F5C451; border-radius: 8px; padding: 2px 8px; font-size: 10px; font-weight: 800;")
            else:
                tag_l.setStyleSheet(f"color: {TEXT_MUTED}; background: rgba(255,255,255,0.06); border-radius: 8px; padding: 2px 8px; font-size: 10px; font-weight: 700;")
            top.addWidget(tag_l)
        lay.addLayout(top)
        price_row = QHBoxLayout()
        price_row.setSpacing(4)
        sym = "$" if currency == "$" else "¥"
        price_txt = f"{sym}{price:g}" if price else f"{sym}—"
        price_l = _clickthrough(label(price_txt, "", 24, 800, GOLD_LIGHT if currency == "$" else ACCENT_LIGHT))
        price_row.addWidget(price_l)
        price_row.addWidget(_clickthrough(label("/ 期", "", 11, 500, TEXT_MUTED)), 0, Qt.AlignmentFlag.AlignBottom)
        price_row.addStretch(1)
        lay.addLayout(price_row)
        # per-day price and discount
        sub_txt = ""
        if day and price:
            per_day = price / day
            sub_txt = f"折合 {sym}{per_day:.2f}/天"
            if base_price and price > 0 and day > 0 and base_price > 0:
                base_daily = base_price / 30.0 if base_price else 0.0
                if base_daily > 0 and per_day < base_daily:
                    pct = int(round((1 - per_day / base_daily) * 100))
                    if pct >= 3:
                        sub_txt += f" · 省 {pct}%"
        sub = _clickthrough(label(sub_txt or "VIP 会员套餐", "", 11, 400, TEXT_MUTED))
        lay.addWidget(sub)
        self._all_children = [title, price_l, sub]

    def _day(self) -> int:
        for key in ("day", "title"):
            v = self.plan.get(key)
            try:
                n = int(str(v))
                if n > 0:
                    return n
            except Exception:
                continue
        return 0


class PayMethodButton(QPushButton):
    """Selectable payment channel button with icon and description."""

    def __init__(self, method: dict[str, Any], enabled: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.method = method
        self.setCheckable(True)
        set_role(self, "pay")
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.setMinimumHeight(62)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setEnabled(enabled)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(9)
        icon_file = str(method.get("icon") or "")
        pm = QPixmap(asset_path(f"images/{icon_file}")) if icon_file else QPixmap()
        icon_l = QLabel()
        if not pm.isNull():
            icon_l.setPixmap(pm.scaled(QSize(28, 28), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            icon_l.setFixedSize(30, 30)
        else:
            icon_l.setPixmap(icons.pixmap("wallet", ACCENT_LIGHT if enabled else TEXT_DIM, 22))
            icon_l.setFixedSize(30, 30)
        icon_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _clickthrough(icon_l)
        lay.addWidget(icon_l)
        col = QVBoxLayout()
        col.setSpacing(1)
        name = _clickthrough(label(str(method.get("name") or ""), "", 13, 700, TEXT if enabled else TEXT_DIM))
        desc_txt = str(method.get("desc") or "") if enabled else "暂不可用"
        desc = _clickthrough(label(desc_txt, "", 11, 400, TEXT_MUTED if enabled else TEXT_DIM))
        col.addWidget(name)
        col.addWidget(desc)
        lay.addLayout(col, 1)


class VipPage(QWidget):
    """VIP subscription page."""

    login_required = pyqtSignal()
    vip_changed = pyqtSignal()

    def __init__(self, controller, main, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.main = main
        self._method_key: str = ""
        self._selected_day: int = 0
        self._method_buttons: list[PayMethodButton] = []
        self._method_group: QButtonGroup | None = None
        self._plan_buttons: list[PlanCard] = []
        self._plan_group: QButtonGroup | None = None
        self._plans: list[dict[str, Any]] = []
        self._busy = False
        self._checking_paid = False
        self._build_ui()

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        body = QWidget()
        body.setObjectName("rootBackground")
        self.scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(18)

        # header
        header = PageHeader("会员中心", "订阅 VIP，畅享全球极速线路与专属权益")
        self.orders_btn = make_button("购买记录", "soft", "clock", height=38)
        self.orders_btn.clicked.connect(self._open_orders)
        header.add_action(self.orders_btn)
        root.addWidget(header)

        # VIP status card
        self.vip_card = QFrame()
        self.vip_card.setObjectName("vipCard")
        self.vip_card.setMinimumHeight(158)
        vc = QHBoxLayout(self.vip_card)
        vc.setContentsMargins(24, 20, 24, 20)
        vc.setSpacing(18)
        self.crown_badge = IconBadge("crown_fill", "gold", 62, 32)
        vc.addWidget(self.crown_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        mid = QVBoxLayout()
        mid.setSpacing(6)
        title_row = QHBoxLayout()
        title_row.setSpacing(9)
        self.vip_title = label("VIP 会员", "", 24, 800, GOLD_LIGHT)
        title_row.addWidget(self.vip_title)
        self.vip_pill = Pill("生效中", "gold")
        title_row.addWidget(self.vip_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        mid.addLayout(title_row)
        self.vip_expiry = label("", "", 13, 600, TEXT_SOFT)
        mid.addWidget(self.vip_expiry)
        self.vip_desc = label("尊享全球极速线路、无限时长与专属客服", "", 12, 400, TEXT_MUTED, wrap=True)
        mid.addWidget(self.vip_desc)
        vc.addLayout(mid, 1)
        right = QVBoxLayout()
        right.setSpacing(4)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.rem_caption = label("剩余有效期", "", 11, 500, TEXT_MUTED)
        self.rem_caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(self.rem_caption)
        self.rem_label = label("—", "", 22, 800, GOLD_LIGHT)
        self.rem_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        right.addWidget(self.rem_label)
        self.upgrade_btn = make_button("续费 VIP", "gold", "crown_fill", height=36)
        self.upgrade_btn.clicked.connect(self._scroll_to_plans)
        right.addWidget(self.upgrade_btn, 0, Qt.AlignmentFlag.AlignRight)
        vc.addLayout(right)
        root.addWidget(self.vip_card)

        # plans section
        self.plans_anchor = QWidget()
        anchor_lay = QVBoxLayout(self.plans_anchor)
        anchor_lay.setContentsMargins(0, 0, 0, 0)
        anchor_lay.setSpacing(10)
        sec = QHBoxLayout()
        sec.addWidget(label("选择套餐", "sectionTitle"))
        sec.addSpacing(6)
        self.plan_hint = label("价格与活动以服务器实时配置为准", "", 12, 400, TEXT_MUTED)
        sec.addWidget(self.plan_hint)
        sec.addStretch(1)
        anchor_lay.addLayout(sec)
        self.plan_row = QHBoxLayout()
        self.plan_row.setSpacing(12)
        anchor_lay.addLayout(self.plan_row)
        self.plan_empty = EmptyState("crown", "套餐信息暂不可用", "请检查网络后刷新重试", "重新加载")
        self.plan_empty.action_clicked.connect(self._reload_config)
        self.plan_empty.hide()
        anchor_lay.addWidget(self.plan_empty)
        root.addWidget(self.plans_anchor)

        # payment methods
        pay_sec = QHBoxLayout()
        pay_sec.addWidget(label("选择支付方式", "sectionTitle"))
        pay_sec.addSpacing(6)
        pay_sec.addWidget(label("支付完成后会员权益将自动到账", "", 12, 400, TEXT_MUTED))
        pay_sec.addStretch(1)
        root.addLayout(pay_sec)
        self.pay_row = QHBoxLayout()
        self.pay_row.setSpacing(12)
        root.addLayout(self.pay_row)

        # buy row
        buy_card = QFrame()
        buy_card.setObjectName("card")
        bl = QHBoxLayout(buy_card)
        bl.setContentsMargins(20, 16, 20, 16)
        bl.setSpacing(16)
        bl_col = QVBoxLayout()
        bl_col.setSpacing(4)
        self.summary_label = label("", "", 15, 700, TEXT)
        bl_col.addWidget(self.summary_label)
        self.summary_sub = label("", "", 12, 400, TEXT_MUTED, wrap=True)
        bl_col.addWidget(self.summary_sub)
        bl.addLayout(bl_col, 1)
        self.buy_btn = make_button("立即购买", "gold", "crown_fill", height=48)
        self.buy_btn.setMinimumWidth(180)
        self.buy_btn.clicked.connect(self._on_buy)
        bl.addWidget(self.buy_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(buy_card)
        self.notice_label = label("", "", 12, 500, WARNING, wrap=True)
        self.notice_label.hide()
        root.addWidget(self.notice_label)

        # benefits
        root.addWidget(label("会员专属权益", "sectionTitle"))
        self.benefits_row = QHBoxLayout()
        self.benefits_row.setSpacing(12)
        root.addLayout(self.benefits_row)
        self._build_benefits()

        # support
        support = QFrame()
        support.setObjectName("inset")
        sl = QHBoxLayout(support)
        sl.setContentsMargins(18, 14, 18, 14)
        sl.setSpacing(12)
        sl.addWidget(IconBadge("headset", "accent", 38, 19))
        scol = QVBoxLayout()
        scol.setSpacing(2)
        scol.addWidget(label("遇到支付或订阅问题？", "", 13, 700, TEXT))
        self.support_sub = label("联系在线客服或发送邮件至客服邮箱，我们会尽快为您处理", "", 12, 400, TEXT_MUTED, wrap=True)
        scol.addWidget(self.support_sub)
        sl.addLayout(scol, 1)
        self.service_btn = make_button("在线客服", "soft", "headset", height=36)
        self.service_btn.clicked.connect(self._open_service)
        sl.addWidget(self.service_btn)
        self.email_btn = make_button("复制邮箱", "soft", "mail", height=36)
        self.email_btn.clicked.connect(self._copy_email)
        sl.addWidget(self.email_btn)
        root.addWidget(support)
        root.addStretch(1)

    def _build_benefits(self) -> None:
        benefit_defs = [
            ("bolt", "gold", "极速专线", "premium", "覆盖香港、日本、新加坡、美国等地区的高质量 VIP 线路"),
            ("clock", "accent", "无限时长", "unlimited", "免除每日免费时长限制，全天候畅享稳定加速"),
            ("globe", "success", "全球覆盖", "coverage", "多个国家与地区入口，智能选择更优连接路径"),
            ("headset", "accent", "专属客服", "support", "在线客服与邮箱支持，订阅与使用问题快速响应"),
        ]
        self._benefit_values: dict[str, QLabel] = {}
        for ic, tone, title, key, desc in benefit_defs:
            card = QFrame()
            card.setObjectName("card")
            card.setMinimumHeight(128)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(7)
            top = QHBoxLayout()
            top.setSpacing(8)
            top.addWidget(IconBadge(ic, tone, 34, 17))
            top.addWidget(label(title, "", 13, 700, TEXT))
            top.addStretch(1)
            cl.addLayout(top)
            val = label("", "", 12, 600, ACCENT_LIGHT if tone == "accent" else (GOLD_LIGHT if tone == "gold" else SUCCESS), wrap=True)
            cl.addWidget(val)
            cl.addWidget(label(desc, "", 11, 400, TEXT_MUTED, wrap=True))
            cl.addStretch(1)
            self._benefit_values[key] = val
            self.benefits_row.addWidget(card, 1)

    # ----------------------------------------------------------------- config
    @property
    def _android(self) -> dict[str, Any]:
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        if not isinstance(data, dict):
            return {}
        android = data.get("android")
        return android if isinstance(android, dict) else {}

    def _menus(self) -> dict[str, list[dict[str, Any]]]:
        android = self._android
        out: dict[str, list[dict[str, Any]]] = {}
        for key in ("bank_menu", "usdt_menu", "digital_menu"):
            items = android.get(key) or []
            plans: list[dict[str, Any]] = []
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and it.get("id") is not None and it.get("price") is not None:
                        plans.append(it)
            out[key] = plans
        return out

    def _switch(self) -> dict[str, Any]:
        sw = self._android.get("switch")
        return sw if isinstance(sw, dict) else {}

    def _method_enabled(self, method: dict[str, Any]) -> bool:
        sw = self._switch()
        key = str(method.get("switch") or "")
        if key not in sw:
            return True
        try:
            return int(sw.get(key)) != 0
        except Exception:
            return True

    def _current_method(self) -> dict[str, Any] | None:
        for m in PAY_METHODS:
            if m.get("key") == self._method_key:
                return m
        return None

    def _current_plan(self) -> dict[str, Any] | None:
        btn = self._checked_plan_button()
        if btn is not None:
            return btn.plan
        for p in self._plans:
            if self._plan_day(p) == self._selected_day:
                return p
        return self._plans[0] if self._plans else None

    def _checked_plan_button(self) -> PlanCard | None:
        for b in self._plan_buttons:
            if b.isChecked():
                return b
        return None

    def _checked_method_button(self) -> PayMethodButton | None:
        for b in self._method_buttons:
            if b.isChecked():
                return b
        return None

    @staticmethod
    def _plan_day(plan: dict[str, Any]) -> int:
        for key in ("day", "title"):
            try:
                n = int(str(plan.get(key)))
                if n > 0:
                    return n
            except Exception:
                continue
        return 0

    # ---------------------------------------------------------------- refresh
    def refresh(self) -> None:
        self._update_vip_card()
        self._rebuild_methods()
        self._rebuild_plans()
        self._update_benefits()
        self._update_summary()

    def _update_vip_card(self) -> None:
        vip = self.controller.vip or {}
        is_vip = bool(int(vip.get("is_member") or 0))
        exp = str(vip.get("expired_at") or "")
        rem, expired = _fmt_remaining(exp)
        active = is_vip and not expired
        if active:
            self.vip_title.setText("VIP 会员")
            self.vip_pill.setText("生效中")
            self.vip_pill.setObjectName("pillGold")
            self.vip_expiry.setText(f"有效期至 {exp or '长期有效'}")
            self.vip_desc.setText("尊享全球极速线路、无限时长与专属客服")
            self.rem_caption.setText("剩余有效期")
            self.rem_label.setText(rem)
            self.rem_label.setStyleSheet(f"color: {GOLD_LIGHT}; font-size: 22px; font-weight: 800;")
            self.upgrade_btn.setText("续费 VIP")
            self.upgrade_btn.setIcon(icons.icon("crown_fill", "#2A1E05", 16))
        elif is_vip and expired:
            self.vip_title.setText("VIP 已到期")
            self.vip_pill.setText("已到期")
            self.vip_pill.setObjectName("pillMuted")
            self.vip_expiry.setText(f"到期时间 {exp or '—'}")
            self.vip_desc.setText("续费 VIP 即可恢复极速线路与全部会员权益")
            self.rem_caption.setText("有效期状态")
            self.rem_label.setText("已到期")
            self.rem_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 20px; font-weight: 800;")
            self.upgrade_btn.setText("续费 VIP")
            self.upgrade_btn.setIcon(icons.icon("crown_fill", "#2A1E05", 16))
        else:
            self.vip_title.setText("尚未开通 VIP")
            self.vip_pill.setText("未开通")
            self.vip_pill.setObjectName("pillMuted")
            self.vip_expiry.setText("开通 VIP，解锁全球极速线路、无限时长与全部会员权益")
            self.vip_desc.setText("当前为免费用户，仅可使用免费线路与每日免费时长")
            self.rem_caption.setText("会员状态")
            self.rem_label.setText("—")
            self.rem_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 20px; font-weight: 800;")
            self.upgrade_btn.setText("立即开通")
            self.upgrade_btn.setIcon(icons.icon("crown_fill", "#2A1E05", 16))
        repolish(self.vip_pill)

    def _rebuild_methods(self) -> None:
        if self._method_group is not None:
            for b in self._method_buttons:
                self._method_group.removeButton(b)
        clear_layout(self.pay_row)
        self._method_buttons = []
        self._method_group = QButtonGroup(self)
        self._method_group.setExclusive(True)
        enabled_keys = [m["key"] for m in PAY_METHODS if self._method_enabled(m)]
        if self._method_key not in enabled_keys:
            self._method_key = enabled_keys[0] if enabled_keys else (PAY_METHODS[0]["key"] if PAY_METHODS else "")
        for m in PAY_METHODS:
            enabled = self._method_enabled(m)
            btn = PayMethodButton(m, enabled)
            btn.setProperty("methodKey", m["key"])
            self._method_group.addButton(btn)
            btn.setChecked(m["key"] == self._method_key)
            btn.toggled.connect(lambda checked, key=m["key"]: self._on_method_toggled(key, checked))
            self._method_buttons.append(btn)
            self.pay_row.addWidget(btn, 1)
        if not PAY_METHODS:
            self.pay_row.addWidget(label("暂无可用支付方式", "muted", 12))

    def _on_method_toggled(self, key: str, checked: bool) -> None:
        if not checked:
            return
        if self._method_key == key and self._plan_buttons:
            return
        self._method_key = key
        self._rebuild_plans()
        self._update_summary()

    def _rebuild_plans(self) -> None:
        if self._plan_group is not None:
            for b in self._plan_buttons:
                self._plan_group.removeButton(b)
        clear_layout(self.plan_row)
        self._plan_buttons = []
        self._plan_group = QButtonGroup(self)
        self._plan_group.setExclusive(True)
        method = self._current_method()
        menu_key = str(method.get("menu") or "bank_menu") if method else "bank_menu"
        currency = str(method.get("currency") or "¥") if method else "¥"
        plans = self._menus().get(menu_key, [])
        self._plans = plans
        if not plans:
            self.plan_empty.show()
            if method is not None and not self._method_enabled(method):
                self.plan_empty.title.setText("该支付方式暂不可用")
            else:
                self.plan_empty.title.setText("套餐信息暂不可用")
            self.plan_empty.msg.setText("请稍后刷新页面，或切换其他支付方式")
            return
        self.plan_empty.hide()
        base_price: float | None = None
        for p in plans:
            if self._plan_day(p) == 30:
                try:
                    base_price = float(str(p.get("price") or 0))
                except Exception:
                    base_price = None
                break
        if base_price is None and plans:
            try:
                base_price = float(str(plans[0].get("price") or 0))
            except Exception:
                base_price = None
        n = len(plans)
        days = [self._plan_day(p) for p in plans]
        if self._selected_day not in days:
            # Prefer the 90-day plan by default, like the Android app; else the first plan.
            if 90 in days:
                self._selected_day = 90
            else:
                self._selected_day = days[min(1, n - 1)] if n > 1 else days[0]
        for idx, p in enumerate(plans):
            day = self._plan_day(p)
            tag = ""
            if n >= 3:
                if idx == n - 1:
                    tag = "最划算"
                elif idx == 1:
                    tag = "推荐"
                elif idx == 0:
                    tag = "月付"
            elif n == 2:
                tag = "推荐" if idx == 1 else "月付"
            btn = PlanCard(p, currency, base_price, tag)
            self._plan_group.addButton(btn)
            btn.setChecked(day == self._selected_day)
            btn.toggled.connect(lambda checked, plan=p: self._on_plan_toggled(plan, checked))
            self._plan_buttons.append(btn)
            self.plan_row.addWidget(btn, 1)

    def _on_plan_toggled(self, plan: dict[str, Any], checked: bool) -> None:
        if not checked:
            return
        day = self._plan_day(plan)
        if day:
            self._selected_day = day
        self._update_summary()

    def _update_benefits(self) -> None:
        groups = self.controller.server_groups or {}
        premium = groups.get("premium") or []
        free = groups.get("free") or []
        p_nodes = sum(len(g.get("nodes") or []) for g in premium)
        p_countries = len(premium)
        f_nodes = sum(len(g.get("nodes") or []) for g in free)
        if p_nodes:
            self._benefit_values["premium"].setText(f"{p_countries} 个地区 · {p_nodes} 条极速线路")
        else:
            self._benefit_values["premium"].setText("多地优质入口 · 高峰期稳定连接")
        self._benefit_values["unlimited"].setText("免除每日免费时长限制")
        if p_nodes or f_nodes:
            total = p_nodes + f_nodes
            self._benefit_values["coverage"].setText(f"极速 + 免费共 {total} 条线路可选")
        else:
            self._benefit_values["coverage"].setText("多国家与地区入口可选")
        self._benefit_values["support"].setText("在线客服 + 邮箱支持")

    def _update_summary(self) -> None:
        method = self._current_method()
        plan = self._current_plan()
        if method is None or plan is None:
            self.summary_label.setText("请选择套餐与支付方式")
            self.summary_sub.setText("套餐信息加载后即可购买")
            self.buy_btn.setEnabled(False)
            return
        day = self._plan_day(plan)
        cur = str(method.get("currency") or "¥")
        sym = "$" if cur == "$" else "¥"
        price = str(plan.get("price") or "")
        self.summary_label.setText(f"已选：{day} 天 VIP 套餐 · {method.get('name')} · {sym}{price}")
        self.buy_btn.setEnabled(not self._busy)
        if not self._method_enabled(method):
            self.summary_sub.setText(f"{method.get('name')} 通道当前不可用，请选择其他支付方式")
            self.buy_btn.setEnabled(False)
        elif not self.controller.token:
            self.summary_sub.setText("请先登录账号后再购买 VIP 套餐")
        else:
            self.summary_sub.setText("支付完成后请点击「我已完成支付」，会员权益将自动到账")

    # ---------------------------------------------------------------- actions
    def _scroll_to_plans(self) -> None:
        QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(self.plans_anchor, 0, 140))

    def _open_orders(self) -> None:
        if not self.controller.token:
            self.login_required.emit()
            return
        dlg = OrdersDialog(self.window(), self.controller)
        dlg.exec()

    def _open_service(self) -> None:
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        url = str((data or {}).get("customer_service") or "")
        if not url:
            self._show_notice("未配置在线客服地址，请通过客服邮箱联系我们", WARNING)
            return
        _open_url(url)

    def _copy_email(self) -> None:
        cfg = self.controller.config or {}
        data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
        email = str((data or {}).get("customer_email") or "customer@jjspeed.com")
        _copy_text(email)
        self.email_btn.setText("已复制")
        QTimer.singleShot(1600, lambda: self.email_btn.setText("复制邮箱"))

    def _show_notice(self, text: str, color: str = WARNING) -> None:
        self.notice_label.setText(text)
        self.notice_label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self.notice_label.setVisible(bool(text))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.buy_btn.setEnabled(not busy)
        if busy:
            self.buy_btn.setText("正在创建订单…")
            self.buy_btn.setIcon(icons.icon("clock", "#2A1E05", 18))
        else:
            self.buy_btn.setText("立即购买")
            self.buy_btn.setIcon(icons.icon("crown_fill", "#2A1E05", 18))
            self._update_summary()

    def _on_buy(self) -> None:
        if self._busy:
            return
        if not self.controller.token or not self.controller.user:
            self.login_required.emit()
            return
        self._show_notice("")
        method = self._current_method()
        plan = self._current_plan()
        if method is None or plan is None:
            self._show_notice("套餐信息尚未加载完成，请稍后重试", WARNING)
            self._reload_config()
            return
        if not self._method_enabled(method):
            self._show_notice(f"{method.get('name')} 通道当前不可用，请选择其他支付方式", WARNING)
            return
        try:
            sid = int(plan.get("id"))
            otype = int(method.get("order_type"))
        except Exception:
            self._show_notice("套餐参数异常，请刷新后重试", DANGER)
            return
        self._set_busy(True)
        run_async(
            self,
            lambda: self.controller.create_order(sid, otype),
            lambda order: self._on_order_created(order, method, plan),
            self._on_order_failed,
        )

    def _reload_config(self) -> None:
        run_async(
            self,
            lambda: self.controller.load_config(force=True),
            lambda _cfg: self.refresh(),
            lambda exc: self._show_notice(describe_error(exc, "套餐信息加载失败，请检查网络后重试"), DANGER),
        )

    def _on_order_created(self, order: Any, method: dict[str, Any], plan: dict[str, Any]) -> None:
        self._set_busy(False)
        if not isinstance(order, dict):
            order = {}
        data = dict(order)
        if not data.get("amount"):
            data["amount"] = str(plan.get("price") or "")
        if not data.get("order_id"):
            for k in ("order_trano_in", "order_no"):
                if data.get(k):
                    data["order_id"] = data[k]
                    break
        dlg = PaymentDialog(self.window(), data, plan, method)
        dlg.check_paid.connect(lambda: self._check_paid(dlg))
        dlg.exec()

    def _on_order_failed(self, exc: BaseException) -> None:
        self._set_busy(False)
        msg = describe_error(exc, "创建订单失败，请稍后重试")
        if "订单服务繁忙" in msg or "488" in msg:
            msg = "当前支付通道繁忙或暂不可用，请稍后重试或更换其他支付方式"
        self._show_notice(msg, DANGER)

    def _check_paid(self, dlg: PaymentDialog) -> None:
        if self._checking_paid:
            return
        self._checking_paid = True
        old_vip = dict(self.controller.vip or {})
        order_no = dlg._order_no()

        def job() -> tuple[dict[str, Any], list[dict[str, Any]]]:
            info = self.controller.refresh_vip()
            orders = self.controller.fetch_orders()
            return info, orders

        run_async(
            self,
            job,
            lambda res: self._paid_result(dlg, res, old_vip, order_no),
            lambda exc: self._paid_error(dlg, exc),
        )

    def _paid_result(self, dlg: PaymentDialog, res: Any, old_vip: dict[str, Any], order_no: str) -> None:
        self._checking_paid = False
        info, orders = res if isinstance(res, tuple) and len(res) == 2 else ({}, [])
        paid = False
        matched = False
        for o in orders or []:
            if not isinstance(o, dict):
                continue
            if order_no and str(o.get("order_id")) == str(order_no):
                matched = True
                if int(o.get("status") or 0) == 1:
                    paid = True
                break
        new_vip = self.controller.vip or {}
        new_member = bool(int(new_vip.get("is_member") or 0))
        old_member = bool(int(old_vip.get("is_member") or 0))
        old_exp = str(old_vip.get("expired_at") or "")
        new_exp = str(new_vip.get("expired_at") or "")
        if not matched:
            # If the order history could not be matched, fall back to a VIP change.
            if new_member and (not old_member or new_exp != old_exp):
                paid = True
        elif not paid and new_member and new_exp and new_exp != old_exp:
            paid = True
        self._update_vip_card()
        if paid:
            self.refresh()
            self._show_notice("支付成功，VIP 会员权益已生效", SUCCESS)
            if dlg is not None and dlg.isVisible():
                try:
                    dlg.show_result(True, "支付成功，会员权益已生效")
                except RuntimeError:
                    pass
            self.vip_changed.emit()
        else:
            if old_member and old_exp and new_exp == old_exp:
                msg = "暂未查询到该订单的支付结果，请完成支付后稍候重试"
            else:
                msg = "暂未查询到支付结果，请确认已完成支付后稍候重试"
            if dlg is not None and dlg.isVisible():
                try:
                    dlg.show_result(False, msg)
                except RuntimeError:
                    pass

    def _paid_error(self, dlg: PaymentDialog, exc: BaseException) -> None:
        self._checking_paid = False
        msg = describe_error(exc, "查询支付结果失败，请稍后重试")
        if dlg is not None and dlg.isVisible():
            try:
                dlg.show_result(False, msg)
            except RuntimeError:
                pass


__all__ = ["PayMethodButton", "PlanCard", "VipPage"]