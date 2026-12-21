"""Servers page: premium / free route tabs, region filter and node cards."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...constants import (
    ACCENT_LIGHT,
    GOLD_LIGHT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    country_name,
    flag_path,
)
from .. import icons
from ..theme import repolish
from ..widgets import (
    EmptyState,
    FlowLayout,
    ServerCard,
    Spinner,
    hline,
    label,
    make_button,
)


class ServersPage(QWidget):
    connect_requested = pyqtSignal(dict)
    refresh_requested = pyqtSignal()
    upgrade_requested = pyqtSignal()

    def __init__(self, controller, main, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.main = main
        self._groups: dict = {"premium": [], "free": []}
        self._tab = "premium"
        self._country = "all"
        self._cards: dict[int, ServerCard] = {}
        self._vpn_state = "disconnected"
        self._connected_node: dict | None = None
        self._busy_node: dict | None = None
        self._loading = False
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
        root.setSpacing(16)

        # header
        header = QHBoxLayout()
        header.setSpacing(12)
        head_col = QVBoxLayout()
        head_col.setSpacing(4)
        head_col.addWidget(label("线路专区", "pageTitle"))
        self.subtitle = label("选择全球极速节点，一键畅连", "pageSubtitle")
        head_col.addWidget(self.subtitle)
        header.addLayout(head_col, 1)
        self.refresh_btn = make_button("刷新线路", "soft", "refresh", height=38)
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        header.addWidget(self.refresh_btn, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(header)

        # tabs + filter bar
        bar = QHBoxLayout()
        bar.setSpacing(12)
        seg_wrap = QFrame()
        seg_wrap.setObjectName("segWrap")
        seg_lay = QHBoxLayout(seg_wrap)
        seg_lay.setContentsMargins(4, 4, 4, 4)
        seg_lay.setSpacing(2)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_premium = QPushButton("极速线路")
        self.tab_free = QPushButton("免费线路")
        for i, btn in enumerate((self.tab_premium, self.tab_free)):
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("role", "seg")
            btn.setMinimumHeight(34)
            self.tab_group.addButton(btn, i)
            seg_lay.addWidget(btn)
        self.tab_premium.setChecked(True)
        self.tab_group.idClicked.connect(self._on_tab_clicked)
        bar.addWidget(seg_wrap)
        bar.addStretch(1)
        self.count_label = label("", "", 12, 500, TEXT_MUTED)
        bar.addWidget(self.count_label)
        root.addLayout(bar)

        # free hint banner (visible on free tab)
        self.free_hint = QFrame()
        self.free_hint.setObjectName("noticeBar")
        fh = QHBoxLayout(self.free_hint)
        fh.setContentsMargins(14, 9, 12, 9)
        fh.setSpacing(8)
        fh.addWidget(QLabel("ⓘ"))
        fh.addWidget(label("免费线路每日提供有限时长，开通 VIP 可无限畅连全部极速线路", "", 12, 500, GOLD_LIGHT), 1)
        up = QPushButton("开通 VIP  ›")
        up.setCursor(Qt.CursorShape.PointingHandCursor)
        up.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {GOLD_LIGHT}; font-size: 12px; font-weight: 700; padding: 2px 4px; }}")
        up.clicked.connect(self.upgrade_requested.emit)
        fh.addWidget(up)
        self.free_hint.hide()
        root.addWidget(self.free_hint)

        # country filter chips
        self.chips_host = QWidget()
        self.chips_layout = FlowLayout(self.chips_host, h_spacing=8, v_spacing=8)
        root.addWidget(self.chips_host)

        # loading row
        self.loading_row = QWidget()
        lr = QHBoxLayout(self.loading_row)
        lr.setContentsMargins(0, 8, 0, 8)
        lr.setSpacing(10)
        lr.addStretch(1)
        lr.addWidget(Spinner(22))
        lr.addWidget(label("正在获取最新线路…", "muted", 13))
        lr.addStretch(1)
        self.loading_row.hide()
        root.addWidget(self.loading_row)

        # grid host
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(12)
        root.addWidget(self.grid_host)
        root.addStretch(1)

        self._empty = EmptyState("globe", "暂无可用线路", "请检查网络连接后刷新线路，或稍后再试", "刷新线路")
        self._empty.action_clicked.connect(self.refresh_requested.emit)
        self._empty.hide()
        root.addWidget(self._empty)

    # ------------------------------------------------------------------ data
    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.refresh_btn.setEnabled(not loading)
        self.refresh_btn.setText("刷新中…" if loading else "刷新线路")
        self.loading_row.setVisible(loading and not self._groups.get("premium") and not self._groups.get("free"))

    def set_servers(self, groups: dict) -> None:
        self._groups = {"premium": groups.get("premium") or [], "free": groups.get("free") or []}
        p_nodes = sum(len(g.get("nodes") or []) for g in self._groups["premium"])
        f_nodes = sum(len(g.get("nodes") or []) for g in self._groups["free"])
        self.tab_premium.setText(f"极速线路  {p_nodes}")
        self.tab_free.setText(f"免费线路  {f_nodes}")
        if self._tab == "premium" and not self._groups["premium"] and self._groups["free"]:
            self._tab = "free"
        elif self._tab == "free" and not self._groups["free"] and self._groups["premium"]:
            self._tab = "premium"
        (self.tab_free if self._tab == "free" else self.tab_premium).setChecked(True)
        self._country = "all"
        self._rebuild()

    def _current_groups(self) -> list[dict]:
        return self._groups.get(self._tab) or []

    def _all_nodes(self) -> list[dict]:
        out: list[dict] = []
        for g in self._current_groups():
            out.extend(g.get("nodes") or [])
        return out

    def _rebuild(self) -> None:
        self.free_hint.setVisible(self._tab == "free")
        self._build_chips()
        self._build_grid()
        self._update_count()
        self._apply_states()

    def _build_chips(self) -> None:
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        nodes = self._all_nodes()
        if not nodes:
            return
        counts: dict[str, int] = {}
        order: list[str] = []
        for g in self._current_groups():
            cc = str(g.get("country") or "").lower()
            if cc and cc not in order:
                order.append(cc)
            counts[cc] = counts.get(cc, 0) + len(g.get("nodes") or [])
        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        self._chips: dict[str, QPushButton] = {}
        all_btn = self._make_chip("all", "全部", len(nodes), None)
        self._chip_group.addButton(all_btn)
        self.chips_layout.addWidget(all_btn)
        self._chips["all"] = all_btn
        for cc in order:
            btn = self._make_chip(cc, country_name(cc), counts.get(cc, 0), cc)
            self._chip_group.addButton(btn)
            self.chips_layout.addWidget(btn)
            self._chips[cc] = btn
        target = self._chips.get(self._country) or self._chips["all"]
        target.setChecked(True)
        if target is self._chips["all"]:
            self._country = "all"

    def _make_chip(self, key: str, text: str, count: int, flag: str | None) -> QPushButton:
        btn = QPushButton(f"{text}  {count}")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setProperty("role", "chip")
        btn.setMinimumHeight(32)
        if flag:
            p = flag_path(flag)
            if p:
                btn.setIcon(QIcon(p))
                btn.setIconSize(QSize(18, 18))
        btn.clicked.connect(lambda _=False, k=key: self._on_country_clicked(k))
        return btn

    def _build_grid(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._cards = {}
        nodes = self._all_nodes()
        if self._country != "all":
            nodes = [n for n in nodes if str(n.get("country") or "").lower() == self._country]
        self._empty.setVisible(not nodes and not self._loading)
        self.grid_host.setVisible(bool(nodes) or self._loading)
        cols = 3
        for i, node in enumerate(nodes):
            card = ServerCard(node)
            card.clicked.connect(self._on_card_clicked)
            card.action_clicked.connect(self._on_card_clicked)
            self.grid.addWidget(card, i // cols, i % cols)
            self._cards[int(node.get("uid") or 0)] = card
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)

    def _update_count(self) -> None:
        nodes = self._all_nodes()
        if self._country != "all":
            nodes = [n for n in nodes if str(n.get("country") or "").lower() == self._country]
        regions = len({str(n.get("country") or "").lower() for n in nodes})
        kind = "极速" if self._tab == "premium" else "免费"
        self.count_label.setText(f"共 {len(nodes)} 条{kind}线路 · {regions} 个地区")

    # ------------------------------------------------------------- selection
    def set_connection_state(self, state: str, node: dict | None = None) -> None:
        self._vpn_state = state
        if state == "connected":
            self._connected_node = node
            self._busy_node = None
        elif state == "connecting":
            self._busy_node = node
        else:
            self._connected_node = None
            self._busy_node = None
        self._apply_states()

    def refresh_selected(self) -> None:
        self._apply_states()

    def _apply_states(self) -> None:
        sel = self.controller.current_server() or {}
        sel_uid = self.controller.server_uid(sel) if hasattr(self.controller, "server_uid") else sel.get("uid")
        conn_uid = (self._connected_node or {}).get("uid") if self._vpn_state == "connected" else None
        busy_uid = (self._busy_node or {}).get("uid") if self._vpn_state == "connecting" else None
        for uid, card in self._cards.items():
            if conn_uid is not None and uid == conn_uid:
                card.set_state("connected")
            elif busy_uid is not None and uid == busy_uid:
                card.set_state("busy")
            elif sel_uid is not None and uid == sel_uid:
                card.set_state("selected")
            else:
                card.set_state("normal")

    # ----------------------------------------------------------------- events
    def _on_tab_clicked(self, idx: int) -> None:
        new_tab = "premium" if idx == 0 else "free"
        if new_tab == self._tab:
            return
        self._tab = new_tab
        self._country = "all"
        self._rebuild()

    def _on_country_clicked(self, key: str) -> None:
        self._country = key
        self._build_grid()
        self._update_count()
        self._apply_states()

    def _on_card_clicked(self, node: dict) -> None:
        self.connect_requested.emit(node)

    def switch_tab(self, tab: str, country: str = "all") -> None:
        if tab not in ("premium", "free"):
            return
        self._tab = tab
        self._country = country
        (self.tab_free if tab == "free" else self.tab_premium).setChecked(True)
        self._rebuild()


__all__ = ["ServersPage"]