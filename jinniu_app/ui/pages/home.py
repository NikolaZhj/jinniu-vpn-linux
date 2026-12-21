"""Home dashboard page: connection control, current route and quick picks."""

from __future__ import annotations

import time
from datetime import datetime

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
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
    APP_NAME,
    BORDER,
    GOLD,
    GOLD_LIGHT,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
    country_name,
)
from ..theme import qcolor
from .. import icons
from ..widgets import (
    ConnectionButton,
    FlagWidget,
    IconBadge,
    Pill,
    ServerCard,
    StatusDot,
    hline,
    label,
    make_button,
)


def _fmt_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class StatCard(QFrame):
    """Compact statistic / promo card used in the dashboard row."""

    def __init__(self, icon_name: str, tone: str, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumHeight(132)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(9)
        top.addWidget(IconBadge(icon_name, tone, 34, 17))
        top.addWidget(label(title, "", 13, 600, TEXT_MUTED))
        top.addStretch(1)
        self.top = top
        lay.addLayout(top)
        self.value_label = label("—", "", 20, 800, TEXT)
        lay.addWidget(self.value_label)
        self.sub_label = label("", "", 12, 400, TEXT_MUTED, wrap=True)
        lay.addWidget(self.sub_label)
        lay.addStretch(1)
        self._lay = lay

    def add_bottom(self, widget: QWidget) -> None:
        self._lay.addWidget(widget)


class HomePage(QWidget):
    connect_requested = pyqtSignal()
    disconnect_requested = pyqtSignal()
    upgrade_requested = pyqtSignal()
    browse_servers_requested = pyqtSignal()
    quick_server_requested = pyqtSignal(dict)
    server_clicked = pyqtSignal(dict)
    mode_info_requested = pyqtSignal()

    def __init__(self, controller, main, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.main = main
        self._vpn_state = "disconnected"
        self._connected_server: dict | None = None
        self._conn_info: dict = {}
        self._progress_text = ""
        self._quick_nodes: list[dict] = []
        self._build_ui()

    # -------------------------------------------------------------------- UI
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
        root.setContentsMargins(28, 24, 28, 26)
        root.setSpacing(18)

        # --- header
        header = QHBoxLayout()
        header.setSpacing(12)
        head_col = QVBoxLayout()
        head_col.setSpacing(4)
        self.greeting_label = label("首页", "pageTitle")
        head_col.addWidget(self.greeting_label)
        self.greeting_sub = label("欢迎使用金牛加速器，畅享极速网络", "pageSubtitle")
        head_col.addWidget(self.greeting_sub)
        header.addLayout(head_col, 1)
        self.vip_pill_holder = QHBoxLayout()
        self.vip_pill_holder.setSpacing(8)
        header.addLayout(self.vip_pill_holder)
        self.vip_upgrade_btn = make_button("升级 VIP", "gold", "crown", height=38)
        self.vip_upgrade_btn.clicked.connect(self.upgrade_requested.emit)
        self.vip_pill_holder.addWidget(self.vip_upgrade_btn)
        root.addLayout(header)

        # --- hero
        hero = QFrame()
        hero.setObjectName("heroCard")
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(26, 22, 24, 22)
        hero_lay.setSpacing(24)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        left.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.connect_btn = ConnectionButton(204)
        self.connect_btn.clicked.connect(self._on_power_clicked)
        left.addWidget(self.connect_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        status_row.addStretch(1)
        self.status_dot = StatusDot(TEXT_DIM, 8)
        status_row.addWidget(self.status_dot)
        self.status_title = label("未连接", "", 21, 800, TEXT)
        status_row.addWidget(self.status_title)
        status_row.addStretch(1)
        left.addLayout(status_row)
        self.status_sub = label("点击上方按钮，一键连接极速线路", "", 13, 400, TEXT_MUTED)
        self.status_sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.status_sub.setWordWrap(True)
        left.addWidget(self.status_sub)
        self.timer_row = QWidget()
        t_lay = QHBoxLayout(self.timer_row)
        t_lay.setContentsMargins(0, 2, 0, 0)
        t_lay.setSpacing(7)
        t_lay.addStretch(1)
        self.timer_label = label("00:00", "", 26, 800, ACCENT_LIGHT)
        t_lay.addWidget(self.timer_label)
        t_lay.addWidget(label("已连接时长", "", 12, 400, TEXT_MUTED))
        t_lay.addStretch(1)
        self.timer_row.hide()
        left.addWidget(self.timer_row)
        self.connect_hint = label("点击按钮开始连接", "", 12, 400, TEXT_DIM)
        self.connect_hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        left.addWidget(self.connect_hint)
        hero_lay.addLayout(left, 1)

        # current route panel
        cur = QFrame()
        cur.setObjectName("inset")
        cur.setFixedWidth(330)
        cur_lay = QVBoxLayout(cur)
        cur_lay.setContentsMargins(18, 16, 18, 16)
        cur_lay.setSpacing(11)
        top_row = QHBoxLayout()
        top_row.addWidget(label("当前线路", "", 13, 600, TEXT_MUTED))
        top_row.addStretch(1)
        switch_btn = make_button("切换线路", "link", height=26)
        switch_btn.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 12px; font-weight: 600; padding: 2px; }}")
        switch_btn.clicked.connect(self.browse_servers_requested.emit)
        top_row.addWidget(switch_btn)
        cur_lay.addLayout(top_row)
        srv_row = QHBoxLayout()
        srv_row.setSpacing(11)
        self._srv_row = srv_row
        self.cur_flag = FlagWidget("hk", 44)
        srv_row.addWidget(self.cur_flag)
        srv_col = QVBoxLayout()
        srv_col.setSpacing(4)
        self.cur_name = label("香港 01", "", 18, 700, TEXT)
        srv_col.addWidget(self.cur_name)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        self.cur_tag = Pill("极速线路", "gold")
        tags.addWidget(self.cur_tag)
        self.cur_uid = label("#10596", "", 12, 500, TEXT_MUTED)
        tags.addWidget(self.cur_uid)
        tags.addStretch(1)
        srv_col.addLayout(tags)
        srv_row.addLayout(srv_col, 1)
        cur_lay.addLayout(srv_row)
        cur_lay.addWidget(hline())

        info_grid = QGridLayout()
        info_grid.setHorizontalSpacing(10)
        info_grid.setVerticalSpacing(9)
        self._info_values: dict[str, QLabel] = {}
        rows = [
            ("协议", "proto", "OpenVPN · UDP"),
            ("加密", "cipher", "AES-256-GCM"),
            ("认证", "auth", "SHA256 · TLS 1.3"),
            ("远程地址", "remote", "连接后显示"),
            ("隧道 IP", "tun_ip", "—"),
            ("连接模式", "mode", "全局模式"),
        ]
        for i, (name, key, default) in enumerate(rows):
            info_grid.addWidget(label(name, "", 12, 400, TEXT_MUTED), i, 0)
            if key == "mode":
                val = QPushButton("全局模式  ›")
                val.setFlat(True)
                val.setCursor(Qt.CursorShape.PointingHandCursor)
                val.setStyleSheet(f"QPushButton {{ color: {TEXT_SOFT}; font-size: 12px; font-weight: 500; padding: 0; text-align: right; }}")
                val.setToolTip("查看连接模式说明")
                val.clicked.connect(self.mode_info_requested.emit)
                info_grid.addWidget(val, i, 1, Qt.AlignmentFlag.AlignRight)
                self._info_values[key] = label("", "", 12)
                self._info_values[key].hide()
            else:
                v = label(default, "", 12, 600, TEXT_SOFT)
                v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                info_grid.addWidget(v, i, 1)
                self._info_values[key] = v
        cur_lay.addLayout(info_grid)
        cur_lay.addStretch(1)
        self.vip_small = label("", "", 12, 500, GOLD_LIGHT, wrap=True)
        cur_lay.addWidget(self.vip_small)
        hero_lay.addWidget(cur, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(hero)

        # --- stat cards
        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.stat_vip = StatCard("crown", "gold", "会员状态")
        vip_more = make_button("查看会员权益  ›", "linkGold", height=26)
        vip_more.setStyleSheet(f"QPushButton {{ color: {GOLD_LIGHT}; font-size: 12px; font-weight: 600; padding: 0; text-align: left; }}")
        vip_more.clicked.connect(self.upgrade_requested.emit)
        self.stat_vip.add_bottom(vip_more)
        stats.addWidget(self.stat_vip, 1)

        self.stat_premium = StatCard("speed", "accent", "极速线路")
        self.stat_premium.sub_label.setText("覆盖香港、日本、新加坡、美国等地区")
        more_routes = make_button("查看全部线路  ›", "link", height=26)
        more_routes.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 12px; font-weight: 600; padding: 0; text-align: left; }}")
        more_routes.clicked.connect(self.browse_servers_requested.emit)
        self.stat_premium.add_bottom(more_routes)
        stats.addWidget(self.stat_premium, 1)

        self.stat_security = StatCard("shield", "success", "安全防护")
        self.stat_security.value_label.setText("AES-256-GCM")
        self.stat_security.sub_label.setText("银行级加密隧道 · DNS 防泄漏 · 自动断线保护")
        stats.addWidget(self.stat_security, 1)
        root.addLayout(stats)

        # --- quick picks
        quick_head = QHBoxLayout()
        quick_head.addWidget(label("快速连接", "sectionTitle"))
        quick_head.addSpacing(6)
        quick_head.addWidget(label("常用极速节点，点击即连", "", 12, 400, TEXT_MUTED))
        quick_head.addStretch(1)
        view_all = make_button("全部线路  ›", "link", height=28)
        view_all.setStyleSheet(f"QPushButton {{ color: {ACCENT_LIGHT}; font-size: 13px; font-weight: 600; padding: 2px; }}")
        view_all.clicked.connect(self.browse_servers_requested.emit)
        quick_head.addWidget(view_all)
        root.addLayout(quick_head)
        self.quick_grid = QGridLayout()
        self.quick_grid.setHorizontalSpacing(12)
        self.quick_grid.setVerticalSpacing(12)
        root.addLayout(self.quick_grid)
        root.addStretch(1)

    # ----------------------------------------------------------------- update
    def set_user(self, user: dict | None, vip: dict) -> None:
        name = (user or {}).get("name") or (user or {}).get("username") or "用户"
        hour = datetime.now().hour
        greet = "早上好" if 5 <= hour < 12 else ("下午好" if 12 <= hour < 18 else "晚上好")
        self.greeting_label.setText(f"{greet}，{name}")
        is_vip = bool(int(vip.get("is_member") or 0))
        exp = str(vip.get("expired_at") or "")
        if is_vip:
            self.greeting_sub.setText("欢迎回来，尊享 VIP 会员权益 · 极速线路无限畅连")
            self.vip_upgrade_btn.setText("续费 VIP")
            self.vip_upgrade_btn.setIcon(icons.icon("crown_fill", "#2A1E05", 18))
            self.stat_vip.value_label.setText("VIP 会员")
            self.stat_vip.value_label.setStyleSheet(f"color: {GOLD_LIGHT};")
            self.stat_vip.sub_label.setText(f"有效期至 {exp or '长期有效'}")
            self.vip_small.setText(f"VIP 会员有效期至 {exp or '长期有效'}")
        else:
            self.greeting_sub.setText("欢迎使用金牛加速器，开通 VIP 解锁全部极速线路")
            self.vip_upgrade_btn.setText("升级 VIP")
            self.stat_vip.value_label.setText("免费用户")
            self.stat_vip.value_label.setStyleSheet(f"color: {TEXT};")
            self.stat_vip.sub_label.setText("开通 VIP 解锁全球极速线路")
            self.vip_small.setText("当前为免费用户，开通 VIP 解锁全部极速线路")

    def set_servers(self, groups: dict) -> None:
        premium = groups.get("premium") or []
        free = groups.get("free") or []
        p_nodes = sum(len(g.get("nodes") or []) for g in premium)
        f_nodes = sum(len(g.get("nodes") or []) for g in free)
        self.stat_premium.value_label.setText(f"{p_nodes} 条")
        self.stat_premium.sub_label.setText(f"覆盖 {len(premium)} 个地区 · 另有 {f_nodes} 条免费线路")
        # quick picks: prefer hk, jp, sg, us premium groups, then any other nodes
        picked: list[dict] = []
        by_cc = {g.get("country"): g for g in premium}
        for cc in ("hk", "jp", "sg", "us", "kr", "gb", "fr", "ca", "th"):
            g = by_cc.get(cc)
            if g and g.get("nodes"):
                picked.append(g["nodes"][0])
            if len(picked) >= 3:
                break
        if len(picked) < 3:
            for g in premium + free:
                for n in g.get("nodes") or []:
                    if n not in picked:
                        picked.append(n)
                    if len(picked) >= 3:
                        break
                if len(picked) >= 3:
                    break
        self._quick_nodes = picked[:3]
        while self.quick_grid.count():
            item = self.quick_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for i, node in enumerate(self._quick_nodes):
            card = ServerCard(node)
            card.clicked.connect(self.quick_server_requested.emit)
            card.action_clicked.connect(self.quick_server_requested.emit)
            self.quick_grid.addWidget(card, 0, i)
        if not self._quick_nodes:
            self.quick_grid.addWidget(label("暂无可用的快速线路，请前往线路专区刷新", "muted", 13), 0, 0)
        self.refresh_selected()

    def refresh_selected(self) -> None:
        node = self.controller.current_server()
        if not node:
            node = {"country": "hk", "name": "香港节点", "uid": 0, "is_premium": True, "status": 1}
        self._update_current_panel(node)
        self._update_quick_states()

    def _update_current_panel(self, node: dict) -> None:
        cc = str(node.get("country") or "").lower()
        self.cur_name.setText(node.get("name") or f"{country_name(cc)}节点")
        self.cur_uid.setText(f"#{node.get('uid')}" if node.get("uid") else "")
        self.cur_tag.setText("极速线路" if node.get("is_premium") else "免费线路")
        self.cur_tag.setObjectName("pillGold" if node.get("is_premium") else "pillMuted")
        self.cur_tag.style().unpolish(self.cur_tag)
        self.cur_tag.style().polish(self.cur_tag)
        if getattr(self, "_cur_country", None) != cc or self.cur_flag.parent() is None:
            new_flag = FlagWidget(cc, 44)
            self._srv_row.removeWidget(self.cur_flag)
            self.cur_flag.deleteLater()
            self.cur_flag = new_flag
            self._cur_country = cc
            self._srv_row.insertWidget(0, new_flag)
        self._info_values["remote"].setText(self._conn_info.get("remote") or "连接后显示")
        self._info_values["tun_ip"].setText(self._conn_info.get("tun_ip") or ("—"))

    def _update_quick_states(self) -> None:
        sel = self.controller.current_server() or {}
        sel_uid = sel.get("uid")
        conn_uid = (self._connected_server or {}).get("uid") if self._vpn_state == "connected" else None
        for i in range(self.quick_grid.count()):
            item = self.quick_grid.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, ServerCard):
                uid = w.node.get("uid")
                if conn_uid is not None and uid == conn_uid:
                    w.set_state("connected")
                elif self._vpn_state == "connecting" and uid == sel_uid:
                    w.set_state("busy")
                elif uid == sel_uid:
                    w.set_state("selected")
                else:
                    w.set_state("normal")

    # ------------------------------------------------------- connection state
    def set_connection_state(self, state: str, server: dict | None = None, info: dict | None = None, progress: str = "") -> None:
        self._vpn_state = state
        self._connected_server = server
        self._conn_info = info or {}
        self._progress_text = progress
        if state == "connecting":
            self.connect_btn.set_state("connecting")
            self.status_dot.set_color(WARNING)
            self.status_title.setText("正在连接…")
            self.status_sub.setText(progress or "正在建立安全隧道，请稍候…")
            self.timer_row.hide()
            self.connect_hint.setText("点击按钮可取消连接")
        elif state == "connected":
            self.connect_btn.set_state("connected")
            self.status_dot.set_color(SUCCESS)
            self.status_title.setText("已连接")
            node = server or self.controller.current_server() or {}
            name = node.get("name") or "极速线路"
            self.status_sub.setText(f"已连接 · {name} · 流量已加密保护")
            self.timer_row.show()
            self.connect_hint.setText("点击按钮断开连接")
            self._tick_timer()
        else:
            self.connect_btn.set_state("disconnected")
            self.status_dot.set_color(TEXT_DIM)
            self.status_title.setText("未连接")
            self.status_sub.setText("点击上方按钮，一键连接极速线路")
            self.timer_row.hide()
            self.connect_hint.setText("点击按钮开始连接")
        self.refresh_selected()

    def set_progress(self, text: str) -> None:
        self._progress_text = text
        if self._vpn_state == "connecting":
            self.status_sub.setText(text)

    def _tick_timer(self) -> None:
        started = float(self._conn_info.get("connected_at") or 0)
        if started <= 0:
            self.timer_label.setText("00:00")
            return
        self.timer_label.setText(_fmt_duration(time.time() - started))

    def tick(self) -> None:
        if self._vpn_state == "connected":
            self._tick_timer()

    # ----------------------------------------------------------------- events
    def _on_power_clicked(self) -> None:
        if self._vpn_state == "connected":
            self.disconnect_requested.emit()
        elif self._vpn_state == "connecting":
            self.main.cancel_connect()
        else:
            self.connect_requested.emit()


__all__ = ["HomePage", "StatCard"]
