"""Application controller: API orchestration, server model, and VPN flow."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from .api import ApiError, AuthError, JinniuAPI
from . import netcheck
from .constants import ORDER_CHANNEL_LABELS, ORDER_STATUS_LABELS, ORDER_TYPE_LABELS, country_name
from .state import StateStore
from .vpn import VpnController, VpnError


class ConnectDenied(Exception):
    """logConnect refused the connection (VIP required / free time used up)."""

    def __init__(self, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.data = data or {}


class ConnectError(Exception):
    def __init__(self, message: str, log_tail: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.log_tail = log_tail


class TunnelProbeError(ConnectError):
    """The tunnel handshake completed, but no traffic passes through it."""


FAILED_NODE_TTL = 900.0       # remember recently failed nodes for 15 minutes
MAX_FALLBACK_NODES = 3        # alternate nodes tried after the requested one
FALLBACK_TIME_BUDGET = 45.0   # stop retrying after this many seconds
PROBE_TIMEOUT = 2.8


def normalize_servers(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Turn the allV4 payload into a UI-friendly group list.

    Returns {"premium": [group...], "free": [group...]} where each group is
    {"country", "country_name", "is_premium", "logo", "nodes": [node...]}.
    Each node is {"uid", "country", "country_name", "name", "is_premium",
    "status", "logo"}.
    """
    out: dict[str, list[dict[str, Any]]] = {"premium": [], "free": []}
    for key, is_premium in (("premium", True), ("free", False)):
        groups = data.get(key) or []
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            raw_nodes = group.get("nodes") or []
            if not isinstance(raw_nodes, list):
                continue
            cc = str(group.get("country") or "").lower()
            cname = country_name(cc)
            nodes: list[dict[str, Any]] = []
            # The API returns nodes in a random order on every call.  Sort by
            # uid so a given server always gets the same display name/index
            # (e.g. uid 10342 is always "日本 01"), keeping selection,
            # fallback toasts and the server list consistent across refreshes.
            def _uid_key(item: Any) -> tuple[int, int]:
                try:
                    return (0, int(item.get("uid")))
                except (TypeError, ValueError, AttributeError):
                    return (1, 0)

            raw_nodes = sorted(
                (r for r in raw_nodes if isinstance(r, dict) and r.get("uid") is not None),
                key=_uid_key,
            )
            for idx, raw in enumerate(raw_nodes, 1):
                if not isinstance(raw, dict):
                    continue
                try:
                    uid = int(raw.get("uid"))
                except (TypeError, ValueError):
                    continue
                node_cc = str(raw.get("country") or cc).lower()
                nodes.append(
                    {
                        "uid": uid,
                        "country": node_cc,
                        "country_name": country_name(node_cc),
                        "name": f"{cname} {idx:02d}",
                        "short_name": f"{country_name(node_cc)}节点 {idx:02d}",
                        "is_premium": bool(raw.get("isPremium", is_premium)),
                        "status": int(raw.get("status") or 1),
                        "logo": raw.get("logo") or group.get("logo") or "",
                        "index": idx,
                    }
                )
            if nodes:
                out[key].append(
                    {
                        "country": cc,
                        "country_name": cname,
                        "is_premium": is_premium,
                        "logo": group.get("logo") or "",
                        "nodes": nodes,
                    }
                )
    return out


def flatten_servers(groups: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for key in ("premium", "free"):
        for g in groups.get(key, []):
            result.extend(g.get("nodes", []))
    return result


def default_server(groups: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    """Pick a sensible default server: Hong Kong premium, else first premium/free."""
    premium = groups.get("premium") or []
    for g in premium:
        if g.get("country") == "hk" and g.get("nodes"):
            return g["nodes"][0]
    if premium and premium[0].get("nodes"):
        return premium[0]["nodes"][0]
    free = groups.get("free") or []
    for g in free:
        if g.get("country") == "hk" and g.get("nodes"):
            return g["nodes"][0]
    for g in free:
        if g.get("nodes"):
            return g["nodes"][0]
    return None


def find_server(groups: dict[str, list[dict[str, Any]]], uid: Any) -> dict[str, Any] | None:
    try:
        uid = int(uid)
    except Exception:
        return None
    for node in flatten_servers(groups):
        if int(node.get("uid", -1)) == uid:
            return node
    return None


def server_from_state(selected: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(selected, dict) or not selected.get("uid"):
        return None
    cc = str(selected.get("country") or "").lower()
    return {
        "uid": int(selected["uid"]),
        "country": cc,
        "country_name": country_name(cc),
        "name": selected.get("name") or f"{country_name(cc)}节点",
        "is_premium": bool(selected.get("is_premium", True)),
        "status": int(selected.get("status") or 1),
    }


class AppController:
    """Owns state, API client and VPN controller; used by the UI layer."""

    def __init__(self, state: StateStore | None = None) -> None:
        self.state = state or StateStore()
        self.api = JinniuAPI(self.state)
        self.vpn = VpnController()
        self.config: dict[str, Any] = self.state.cached_json("config.json") or {}
        cached_servers = self.state.cached_json("servers.json") or {}
        self.server_groups: dict[str, list[dict[str, Any]]] = normalize_servers(cached_servers) if cached_servers else {"premium": [], "free": []}
        self._connect_lock = threading.Lock()
        self._connecting = False
        self._connected_info: dict[str, Any] | None = None
        self._cancel_event: threading.Event | None = None

    # ----------------------------------------------------------- session/auth
    @property
    def user(self) -> dict[str, Any] | None:
        return self.state.user

    @property
    def token(self) -> str:
        return self.state.token

    @property
    def vip(self) -> dict[str, Any]:
        v = self.state.get("vip") or {}
        return {"is_member": int(v.get("is_member") or 0), "expired_at": v.get("expired_at") or ""}

    @property
    def is_vip(self) -> bool:
        return bool(self.vip.get("is_member"))

    def login(self, identifier: str, password: str) -> dict[str, Any]:
        data = self.api.login(identifier, password, self.state.device_id)
        token = data["auth"]["token"]
        user = {
            "id": data.get("id"),
            "username": data.get("username") or data.get("name") or identifier,
            "name": data.get("name") or data.get("username") or identifier,
            "email": data.get("email") or "",
            "status": data.get("status"),
            "expired_at": data.get("expired_at") or "",
        }
        self.state.set_session(user, token)
        # Best effort profile refresh (VIP flag / expiry).
        try:
            info = self.api.get_info(token)
            self.state.set_vip(info.get("is_member", 0), info.get("expired_at", ""))
            if info.get("expired_at"):
                user["expired_at"] = info.get("expired_at")
                self.state.set("user", user)
        except AuthError:
            raise
        except ApiError:
            if data.get("expired_at"):
                self.state.set_vip(1 if self._expiry_valid(data.get("expired_at")) else 0, data.get("expired_at"))
        return user

    @staticmethod
    def _expiry_valid(expired_at: str) -> bool:
        try:
            ts = time.mktime(time.strptime(expired_at, "%Y-%m-%d %H:%M:%S"))
            return ts > time.time()
        except Exception:
            return True

    def register(self, username: str, password: str) -> dict[str, Any]:
        return self.api.register(username, password, self.state.device_id)

    def refresh_vip(self) -> dict[str, Any]:
        info = self.api.get_info(self.token)
        self.state.set_vip(info.get("is_member", 0), info.get("expired_at", ""))
        user = self.state.user or {}
        if info.get("expired_at"):
            user["expired_at"] = info.get("expired_at")
            self.state.set("user", user)
        return info

    def logout(self) -> None:
        try:
            self.disconnect()
        except Exception:
            pass
        token = self.token
        try:
            if token:
                self.api.logout(token)
        except Exception:
            pass
        self.state.clear_session()

    # ----------------------------------------------------------- config/cache
    def load_config(self, force: bool = False) -> dict[str, Any]:
        if self.config and not force:
            return self.config
        cfg = self.api.get_config()
        self.config = cfg
        self.state.cache_json("config.json", cfg)
        return cfg

    def load_servers(self, force: bool = False) -> dict[str, list[dict[str, Any]]]:
        if not force and flatten_servers(self.server_groups):
            return self.server_groups
        tok = self.token or None
        try:
            data = self.api.get_servers(tok)
        except AuthError:
            data = self.api.get_servers(None)
        self.server_groups = normalize_servers(data)
        self.state.cache_json("servers.json", data)
        return self.server_groups

    def select_server(self, node: dict[str, Any]) -> None:
        self.state.set(
            "selected_server",
            {
                "uid": node.get("uid"),
                "country": node.get("country"),
                "name": node.get("name"),
                "is_premium": node.get("is_premium"),
                "status": node.get("status", 1),
            },
        )
        self.state.set("selected_group", "premium" if node.get("is_premium") else "free")

    def current_server(self) -> dict[str, Any] | None:
        node = server_from_state(self.state.get("selected_server"))
        if node:
            # Prefer fresh metadata from the current server list when available.
            fresh = find_server(self.server_groups, node["uid"])
            if fresh:
                return fresh
        return node

    # ---------------------------------------------------------- node health
    def _failed_nodes(self) -> dict[str, float]:
        raw = self.state.get("failed_nodes") or {}
        now = time.time()
        out: dict[str, float] = {}
        if isinstance(raw, dict):
            for key, stamp in raw.items():
                try:
                    ts = float(stamp)
                except (TypeError, ValueError):
                    continue
                if now - ts < FAILED_NODE_TTL:
                    out[str(key)] = ts
        return out

    def mark_node_failed(self, uid: Any, failed: bool = True) -> None:
        """Remember (or clear) a node that just failed a handshake/probe."""
        if uid is None:
            return
        failed_map = self._failed_nodes()
        key = str(uid)
        if failed:
            failed_map[key] = time.time()
        else:
            failed_map.pop(key, None)
        self.state.set("failed_nodes", failed_map)

    def failed_node_uids(self) -> set[int]:
        result: set[int] = set()
        for key in self._failed_nodes():
            try:
                result.add(int(key))
            except (TypeError, ValueError):
                pass
        return result

    def _fallback_candidates(self, node: dict[str, Any], exclude: set[int]) -> list[dict[str, Any]]:
        """Pick alternate nodes after *node* failed, in preference order.

        Same region within the same tier comes first, then the rest of the
        tier.  A VIP user who picked a free node also gets premium nodes in
        the same region as a last resort.  Nodes that recently failed are
        skipped so retries do not loop on the same bad node.
        """
        groups = self.server_groups
        if not flatten_servers(groups):
            try:
                self.load_servers()
                groups = self.server_groups
            except Exception:
                pass
        failed = self.failed_node_uids()
        seen = set(exclude)
        home_country = str(node.get("country") or "").lower()
        node_is_premium = bool(node.get("is_premium"))
        tiers: list[tuple[str, bool]] = []
        if node_is_premium:
            tiers.append(("premium", True))
            tiers.append(("premium", False))
        else:
            tiers.append(("free", True))
            tiers.append(("free", False))
            if self.is_vip:
                tiers.append(("premium", True))
        picked: list[dict[str, Any]] = []
        for tier, same_country in tiers:
            for group in groups.get(tier) or []:
                if same_country and str(group.get("country") or "").lower() != home_country:
                    continue
                for candidate in group.get("nodes") or []:
                    try:
                        uid = int(candidate.get("uid"))
                    except (TypeError, ValueError):
                        continue
                    if uid in seen or uid in failed:
                        continue
                    if int(candidate.get("status") or 1) != 1:
                        continue
                    seen.add(uid)
                    picked.append(candidate)
                    if len(picked) >= MAX_FALLBACK_NODES:
                        return picked
        return picked

    @staticmethod
    def _is_retryable_error(exc: ConnectError) -> bool:
        if isinstance(exc, TunnelProbeError):
            return True
        msg = (exc.message or "").lower()
        non_retryable = (
            "已取消",
            "认证失败",
            "用户名或密码",
            "配置错误",
            "tun/tap",
            "助手",
            "sudo",
            "install.sh",
            "管理员",
            "权限",
            "组件安装",
            "openvpn 组件",
            "openvpn 安装",
            "未找到 openvpn",
            "tap-windows",
            "msiexec",
            "驱动",
            "auth_failed",
        )
        return not any(word in msg for word in non_retryable)

    # ------------------------------------------------------------- VPN flow
    def connect(
        self,
        node: dict[str, Any],
        progress: Callable[[str], None] | None = None,
        cancelled: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Connect to *node*: logConnect -> download -> helper start -> probe.

        If the requested node establishes a tunnel but cannot pass traffic
        (or the handshake times out), up to MAX_FALLBACK_NODES alternate
        nodes are tried automatically.  The returned dict carries
        auto_switched and tried so the UI can explain what happened.

        Runs synchronously; call from a worker thread.
        """
        with self._connect_lock:
            self._connecting = True
            self._cancel_event = cancelled
            try:
                return self._connect_locked(node, progress)
            finally:
                self._connecting = False
                self._cancel_event = None

    def _cancelled(self) -> bool:
        ev = self._cancel_event
        return bool(ev is not None and ev.is_set())

    def _notify(self, cb: Callable[[str], None] | None, text: str) -> None:
        if cb:
            try:
                cb(text)
            except Exception:
                pass

    def _connect_locked(self, node: dict[str, Any], progress: Callable[[str], None] | None) -> dict[str, Any]:
        user = self.user
        token = self.token
        if not user or not token:
            raise AuthError("请先登录账号", code=401)
        # Stop any existing tunnel before switching servers.
        try:
            st = self.vpn.status()
            if st.get("running"):
                self._notify(progress, "正在断开当前线路…")
                self.vpn.stop()
        except VpnError:
            pass
        self._connected_info = None

        started = time.monotonic()
        candidates: list[dict[str, Any]] = [node]
        try:
            exclude = {int(node.get("uid"))}
        except (TypeError, ValueError):
            exclude = set()
        candidates.extend(self._fallback_candidates(node, exclude))

        tried: list[dict[str, Any]] = []
        last_exc: ConnectError | None = None
        for index, candidate in enumerate(candidates):
            if self._cancelled():
                raise ConnectError("已取消连接")
            uid = candidate.get("uid")
            if index > 0:
                if time.monotonic() - started > FALLBACK_TIME_BUDGET:
                    break
                self._notify(
                    progress,
                    f"原线路无响应，正在尝试备用线路 {candidate.get('name') or ''}（{index}/{len(candidates) - 1}）…",
                )
            try:
                info = self._attempt_connect(candidate, progress)
            except ConnectDenied as exc:
                if index == 0:
                    raise
                tried.append({"uid": uid, "name": candidate.get("name"), "error": exc.message})
                last_exc = ConnectError(exc.message)
                continue
            except ConnectError as exc:
                if self._cancelled():
                    raise ConnectError("已取消连接") from exc
                tried.append({"uid": uid, "name": candidate.get("name"), "error": exc.message})
                last_exc = exc
                retryable = self._is_retryable_error(exc)
                if retryable:
                    self.mark_node_failed(uid, True)
                if index == 0 and not retryable:
                    raise
                if not retryable:
                    break
                continue
            info["auto_switched"] = index > 0
            info["requested_server"] = node
            info["tried"] = tried
            if index > 0:
                info["switched_from"] = node.get("name") or ""
            self.mark_node_failed(uid, False)
            return info

        msg = "所选线路及备用线路均无响应"
        if tried:
            msg += f"（已尝试 {len(tried)} 条）"
        msg += "，请稍后重试或切换其他线路"
        if self._cancelled():
            raise ConnectError("已取消连接")
        raise ConnectError(msg, last_exc.log_tail if last_exc is not None else "")

    def _attempt_connect(self, node: dict[str, Any], progress: Callable[[str], None] | None) -> dict[str, Any]:
        """One connect attempt: logConnect -> download -> helper start -> probe."""
        user = self.user
        token = self.token
        if not user or not token:
            raise AuthError("请先登录账号", code=401)
        uid = int(node.get("uid"))

        def stop_quietly() -> None:
            try:
                self.vpn.stop()
            except VpnError:
                pass

        if self._cancelled():
            raise ConnectError("已取消连接")

        self._notify(progress, "正在获取线路授权…")
        lc = self.api.log_connect(uid, user.get("id"), self.state.device_id, token)
        if self._cancelled():
            raise ConnectError("已取消连接")
        if not lc.get("can_connect"):
            is_member = bool(lc.get("is_member"))
            if not node.get("is_premium") and not is_member:
                msg = "今日免费时长已经用完，开通 VIP 可免除该限制"
            elif node.get("is_premium") and not is_member:
                msg = "此功能需要订阅 VIP 才能使用"
            else:
                msg = "节点异常，请切换网络或选择其他线路"
            raise ConnectDenied(msg, lc)
        uname = str(lc.get("user_name") or "")
        passwd = str(lc.get("passwd") or "")
        if not uname or not passwd:
            raise ConnectError("未获取到有效的线路凭据，请稍后重试")

        self._notify(progress, "正在下载节点配置…")
        config = self.api.download_config(uid, token)
        if self._cancelled():
            raise ConnectError("已取消连接")

        self._notify(progress, "正在建立安全隧道…")
        self.state.set("last_connected_at", time.time())
        try:
            res = self.vpn.start(
                config,
                uname,
                passwd,
                progress=lambda text: self._notify(progress, text),
                cancelled=self._cancelled,
            )
        except VpnError as exc:
            if self._cancelled():
                raise ConnectError("已取消连接") from exc
            raise ConnectError(exc.message, exc.log_tail) from exc
        if self._cancelled():
            stop_quietly()
            raise ConnectError("已取消连接")
        self._notify(progress, "正在检测隧道连通性…")
        probe_ok, probe_detail = netcheck.probe_tunnel(PROBE_TIMEOUT)
        if self._cancelled():
            stop_quietly()
            self._connected_info = None
            raise ConnectError("已取消连接")
        if not probe_ok:
            stop_quietly()
            self._connected_info = None
            raise TunnelProbeError(
                "线路已建立隧道但无法传输数据（节点无响应）",
                log_tail=f"probe: {probe_detail}",
            )
        info = {
            "server": node,
            "tun_ip": str(res.get("tun_ip") or ""),
            "remote": str(res.get("remote") or ""),
            "pid": int(res.get("pid") or 0),
            "connected_at": float(res.get("connected_at") or time.time()),
            "user_name": uname,
            "is_try": bool(lc.get("is_try")),
            "probe": probe_detail,
        }
        self._connected_info = info
        self.select_server(node)
        # Refresh VIP state from logConnect in case it changed.
        try:
            self.state.set_vip(1 if lc.get("is_member") else 0, self.vip.get("expired_at", ""))
        except Exception:
            pass
        return info

    def disconnect(self) -> None:
        try:
            self.vpn.stop()
        except VpnError:
            pass
        self._connected_info = None

    def connection_status(self) -> dict[str, Any]:
        return self.vpn.status()

    # ------------------------------------------------------------ orders/vip
    def _plan_for_amount(self, amount: Any, order_type: str) -> str:
        """Best-effort plan label for an order-history row."""
        amt = str(amount or "").strip()
        if amt:
            cfg = self.config or {}
            data = cfg.get("data") if isinstance(cfg.get("data"), dict) else cfg
            android = (data or {}).get("android") or {}
            for menu in ("bank_menu", "usdt_menu", "digital_menu"):
                for item in android.get(menu) or []:
                    if not isinstance(item, dict):
                        continue
                    if str(item.get("price")) == amt:
                        day = item.get("day") or item.get("title") or ""
                        return f"{day} 天套餐" if day else "VIP 套餐"
            return f"VIP 套餐（{amt}）"
        return ORDER_TYPE_LABELS.get(order_type, f"套餐 #{order_type}" if order_type else "VIP 套餐")

    def fetch_orders(self) -> list[dict[str, Any]]:
        if not self.token:
            raise AuthError("请先登录账号", code=401)
        raw = self.api.get_orders(self.token)
        out: list[dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            status = int(item.get("status") or 0)
            label, color = ORDER_STATUS_LABELS.get(status, ("处理中", "#8B93A7"))
            otype = str(item.get("order_type") or "")
            amount = item.get("amount") or ""
            channel = ORDER_CHANNEL_LABELS.get(otype, f"通道 {otype}" if otype else "在线支付")
            out.append(
                {
                    "order_id": item.get("order_id"),
                    "pay_time": item.get("pay_time") or "",
                    "status": status,
                    "status_label": label,
                    "status_color": color,
                    "order_type": otype,
                    "plan": self._plan_for_amount(amount, otype),
                    "amount": str(amount),
                    "channel": channel,
                    "pay_url": item.get("pay_url") or "",
                    "address": item.get("address") or "",
                }
            )
        return out

    def create_order(self, service_id: int, order_type: int) -> dict[str, Any]:
        user = self.user
        if not user or not self.token:
            raise AuthError("请先登录账号", code=401)
        return self.api.create_order(self.token, user.get("id"), self.state.device_id, service_id, order_type)


__all__ = [
    "AppController",
    "ConnectDenied",
    "ConnectError",
    "TunnelProbeError",
    "flatten_servers",
    "default_server",
    "find_server",
    "normalize_servers",
    "server_from_state",
]
