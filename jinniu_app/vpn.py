"""Client for the root-owned jinniu-helper (OpenVPN lifecycle)."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from .constants import HELPER_PATH, IS_WINDOWS, OPENVPN_DNS


class VpnError(Exception):
    """Raised when the helper cannot start/stop the tunnel."""

    def __init__(self, message: str, log_tail: str = "", raw: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.log_tail = log_tail
        self.raw = raw


def _extract_json(text: str) -> dict[str, Any] | None:
    for line in reversed((text or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                v = json.loads(line)
                if isinstance(v, dict):
                    return v
            except Exception:
                continue
    return None


class VpnController:
    """Thin wrapper around `sudo -n /usr/local/lib/jinniu/jinniu-helper`."""

    def __init__(self, helper_path: str | None = None) -> None:
        self.helper_path = str(helper_path or HELPER_PATH)
        self._sudo = shutil.which("sudo") or "/usr/bin/sudo"
        self._available: bool | None = None
        self._unavailable_reason = ""

    def _call(self, command: str, payload: dict[str, Any] | None = None, timeout: float = 45.0) -> dict[str, Any]:
        if not shutil.which(self._sudo) and self._sudo == "sudo":
            raise VpnError("未找到 sudo，无法启动 VPN")
        cmd = [self._sudo, "-n", self.helper_path, command]
        stdin_data = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
        try:
            proc = subprocess.run(
                cmd,
                input=stdin_data,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise VpnError("连接超时，请稍后重试") from exc
        except FileNotFoundError as exc:
            raise VpnError("未找到 sudo 或连接助手") from exc
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        parsed = _extract_json(out)
        if parsed is not None:
            return parsed
        combined = f"{out}\n{err}"
        if "password is required" in combined or "a terminal is required" in combined or "sudo: " in combined:
            self._available = False
            self._unavailable_reason = "未配置免密助手（请运行 install.sh 安装）"
            raise VpnError(self._unavailable_reason)
        if proc.returncode != 0:
            raise VpnError("连接助手执行失败", log_tail=combined[-1500:])
        raise VpnError("连接助手返回了无法识别的内容", log_tail=combined[-1500:])

    def available(self, refresh: bool = False) -> bool:
        if self._available is not None and not refresh:
            return self._available
        try:
            res = self._call("status", timeout=10.0)
            self._available = True
            self._unavailable_reason = ""
            return True
        except VpnError as exc:
            self._available = False
            self._unavailable_reason = exc.message
            return False

    @property
    def unavailable_reason(self) -> str:
        return self._unavailable_reason

    def status(self) -> dict[str, Any]:
        try:
            res = self._call("status", timeout=10.0)
        except VpnError:
            return {
                "running": False,
                "connected": False,
                "tun_ip": "",
                "remote": "",
                "pid": 0,
                "connected_at": 0,
                "log_tail": "",
            }
        return {
            "running": bool(res.get("running")),
            "connected": bool(res.get("connected")),
            "tun_ip": str(res.get("tun_ip") or ""),
            "remote": str(res.get("remote") or ""),
            "pid": int(res.get("pid") or 0),
            "connected_at": float(res.get("connected_at") or 0),
            "log_tail": str(res.get("log_tail") or ""),
        }

    def start(
        self,
        config: str,
        username: str,
        password: str,
        dns: list[str] | None = None,
        progress: Any = None,
        cancelled: Any = None,
    ) -> dict[str, Any]:
        """Start the tunnel through the root helper.

        ``progress`` and ``cancelled`` are accepted for interface parity with
        the Windows controller; the helper is a single blocking call.
        """
        res = self._call(
            "start",
            {
                "config": config,
                "username": username,
                "password": password,
                "dns": list(dns or OPENVPN_DNS),
                "log_level": 4,
            },
            timeout=45.0,
        )
        if not res.get("ok"):
            msg = str(res.get("error") or "VPN 连接失败")
            raise VpnError(msg, log_tail=str(res.get("log_tail") or ""), raw=res)
        return res

    def stop(self) -> dict[str, Any]:
        return self._call("stop", timeout=20.0)


if IS_WINDOWS:
    # Windows uses an in-process controller (OpenVPN + TAP-Windows6 driver).
    from .winvpn import WindowsVpnController as VpnController  # noqa: E402,F811
