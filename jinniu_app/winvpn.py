"""Windows OpenVPN lifecycle: bundled MSI bootstrap, TAP-Windows6, management.

The Linux build delegates tunnel management to the root-owned
``jinniu-helper``.  On Windows the application itself runs elevated (UAC
manifest / ShellExecute "runas"), installs the bundled OpenVPN MSI on first
use, ensures a TAP-Windows6 adapter exists, and supervises ``openvpn.exe``.

Design notes
------------
* tap-windows6 is used instead of Wintun: the Wintun driver requires SYSTEM
  privileges (interactive service), which a normal elevated process cannot
  provide when spawning openvpn.exe directly.
* ``--block-outside-dns`` is enabled through the generated config so Windows
  uses the DNS servers pushed by the VPN (8.8.8.8 / 4.4.4.4).
* OpenVPN's ``--block-ipv6`` only answers IPv6 packets that already arrive on
  the TUN device; it does not stop host IPv6 traffic from leaking around the
  IPv4-only tunnel.  A Windows Firewall outbound rule blocks IPv6 while the
  tunnel is up and is removed on disconnect / crash cleanup.
* The management interface on a random loopback port is used to request a
  graceful ``SIGTERM``; ``taskkill /F`` is only the fallback.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .constants import CONFIG_DIR, IS_WINDOWS, OPENVPN_MSI_NAME, ROOT_DIR
from .errors import VpnError

CREATE_NO_WINDOW = 0x08000000
RUN_DIR = CONFIG_DIR / "run"
CONFIG_FILE = RUN_DIR / "current.ovpn"
CREDS_FILE = RUN_DIR / "creds.txt"
LOG_FILE = RUN_DIR / "openvpn.log"
ERR_FILE = RUN_DIR / "openvpn-stderr.log"
STATE_FILE = RUN_DIR / "state.json"
MSI_LOG_FILE = RUN_DIR / "openvpn-msi.log"

IPV6_RULE_NAME = "JinniuVPN-Block-IPv6"
CONNECT_TIMEOUT = 40.0
STOP_TIMEOUT = 8.0
MSI_TIMEOUT = 300.0
MIN_OPENVPN_VERSION = (2, 6, 0)

# Inline blocks that may appear in a server config.  Everything else between
# angle brackets is dropped, as are directives that could execute code or
# alter the tunnel bookkeeping we manage ourselves.
INLINE_BLOCKS = {
    "ca",
    "cert",
    "key",
    "tls-crypt",
    "tls-auth",
    "dh",
    "extra-certs",
    "peer-fingerprint",
    "secret",
    "connection",
}
BANNED_DIRECTIVES = {
    "user",
    "group",
    "persist-key",
    "cd",
    "chroot",
    "daemon",
    "log",
    "log-append",
    "writepid",
    "status",
    "management",
    "management-client-user",
    "management-client-group",
    "management-hold",
    "management-query-passwords",
    "management-external-key",
    "management-external-cert",
    "plugin",
    "script-security",
    "up",
    "down",
    "route-up",
    "route-pre-down",
    "ipchange",
    "learn-address",
    "auth-user-pass-verify",
    "client-connect",
    "client-disconnect",
    "tls-verify",
    "setenv",
    "service",
    "windows-driver",
    "block-outside-dns",
    "block-ipv6",
    "auth-retry",
}


# ---------------------------------------------------------------------------
# Small cross-platform helpers (most are only meaningful on Windows)
# ---------------------------------------------------------------------------
def is_admin() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _hidden_kwargs() -> dict[str, Any]:
    if not IS_WINDOWS:
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return {"creationflags": CREATE_NO_WINDOW, "startupinfo": si}


def _run_hidden(args: list[str], timeout: float = 60.0, cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=cwd,
        **_hidden_kwargs(),
    )


def _read_text(path: Path, max_bytes: int = 0) -> str:
    try:
        with open(path, "rb") as fh:
            if max_bytes:
                try:
                    fh.seek(0, os.SEEK_END)
                    size = fh.tell()
                    fh.seek(max(0, size - max_bytes))
                except OSError:
                    pass
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def _tail_text(text: str, max_chars: int = 1800) -> str:
    text = (text or "").replace("\x00", "").strip()
    if len(text) > max_chars:
        text = text[-max_chars:]
    return text


def _read_tail(path: Path, max_chars: int = 1800) -> str:
    return _tail_text(_read_text(path, max_bytes=max_chars * 4), max_chars)


_kernel32: Any = None


def _get_kernel32() -> Any:
    global _kernel32
    if _kernel32 is None:
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k.GetExitCodeProcess.restype = ctypes.c_int
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        k.CloseHandle.restype = ctypes.c_int
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        _kernel32 = k
    return _kernel32


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if not IS_WINDOWS:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        k = _get_kernel32()
        handle = k.OpenProcess(0x1000, 0, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_uint32(0)
        ok = k.GetExitCodeProcess(handle, ctypes.byref(code))
        k.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    except Exception:
        return False


def block_ipv6() -> tuple[bool, str]:
    """Add a Windows Firewall rule blocking outbound IPv6 (2000::/3)."""
    if not IS_WINDOWS:
        return False, "not windows"
    try:
        _run_hidden(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={IPV6_RULE_NAME}"],
            timeout=10.0,
        )
        res = _run_hidden(
            [
                "netsh",
                "advfirewall",
                "firewall",
                "add",
                "rule",
                f"name={IPV6_RULE_NAME}",
                "dir=out",
                "action=block",
                "protocol=any",
                "remoteip=2000::/3",
                "profile=any",
                "enable=yes",
            ],
            timeout=20.0,
        )
    except Exception as exc:  # noqa: BLE001 - best effort, report detail
        return False, str(exc)
    detail = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
    return res.returncode == 0, detail


def unblock_ipv6() -> bool:
    """Remove the IPv6 blocking firewall rule (idempotent)."""
    if not IS_WINDOWS:
        return False
    try:
        res = _run_hidden(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={IPV6_RULE_NAME}"],
            timeout=10.0,
        )
        return res.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Config / log parsing (pure functions; unit-testable on any platform)
# ---------------------------------------------------------------------------
def build_windows_config(config_text: str, creds_path: Path, extra_lines: list[str] | None = None) -> str:
    """Sanitize a server .ovpn config and add Windows-specific options."""
    out: list[str] = []
    in_inline: str | None = None
    skip_until: str | None = None
    for raw in (config_text or "").splitlines():
        line = raw.strip()
        low = line.lower()
        if in_inline is not None:
            out.append(raw)
            if low == f"</{in_inline}>":
                in_inline = None
            continue
        if skip_until is not None:
            if low == f"</{skip_until}>":
                skip_until = None
            continue
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        m = re.match(r"^<([a-z0-9_-]+)>$", low)
        if m:
            tag = m.group(1)
            if tag in INLINE_BLOCKS:
                in_inline = tag
                out.append(raw)
            else:
                skip_until = tag
            continue
        token = low.split(None, 1)[0]
        if token.startswith("--"):
            token = token[2:]
        if token in BANNED_DIRECTIVES or token == "auth-user-pass":
            continue
        out.append(line)
    if in_inline is not None:
        raise ValueError(f"unterminated inline block <{in_inline}>")
    if skip_until is not None:
        raise ValueError(f"unterminated inline block <{skip_until}>")
    # OpenVPN treats backslashes in config files as shell escapes, so a
    # Windows path must be written with doubled backslashes (see the
    # "Bad backslash usage" warning in OpenVPN's option parser).
    creds_arg = str(creds_path).replace("\\", "/")
    out.append(f'auth-user-pass "{creds_arg}"')
    out.append("windows-driver tap-windows6")
    out.append("block-outside-dns")
    out.append("verb 4")
    if extra_lines:
        out.extend(extra_lines)
    return "\n".join(out) + "\n"


def parse_remote(config_text: str) -> str:
    for raw in (config_text or "").splitlines():
        m = re.match(r"^\s*remote\s+(\S+)\s+(\d+)", raw)
        if m:
            return f"{m.group(1)}:{m.group(2)}"
    return ""


def parse_tun_ip(log_text: str) -> str:
    text = log_text or ""
    m = re.search(r"ifconfig\s+(\d{1,3}(?:\.\d{1,3}){3})", text)
    if m:
        return m.group(1)
    m = re.search(r"TUN subnet mode network/local/netmask\s*=\s*[\d.]+/(\d{1,3}(?:\.\d{1,3}){3})/", text)
    if m:
        return m.group(1)
    m = re.search(r"TUN IPv4:\s*(\d{1,3}(?:\.\d{1,3}){3})", text)
    if m:
        return m.group(1)
    m = re.search(r"IPv4\s+(\d{1,3}(?:\.\d{1,3}){3})", text)
    return m.group(1) if m else ""


def _pick_management_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _mgmt_command(port: int, command: str, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout) as sock:
            sock.settimeout(timeout)
            try:
                sock.sendall((command + "\n").encode("ascii"))
                sock.recv(512)
            except OSError:
                pass
            return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------
class WindowsVpnController:
    """OpenVPN lifecycle manager for the Windows build (runs elevated)."""

    def __init__(self) -> None:
        self._available: bool | None = None
        self._unavailable_reason = ""
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._pid = 0
        self._mgmt_port = 0
        self._ipv6_blocked = False
        self._starting = False
        self._start_cancel = threading.Event()

    # ------------------------------------------------------------ discovery
    @staticmethod
    def _find_openvpn() -> Path | None:
        env = os.environ.get("JINNIU_OPENVPN_EXE")
        cands: list[Path] = []
        if env:
            cands.append(Path(env))
        for var in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(var)
            if base:
                cands.append(Path(base) / "OpenVPN" / "bin" / "openvpn.exe")
        which = shutil.which("openvpn")
        if which:
            cands.append(Path(which))
        for p in cands:
            try:
                if p.is_file():
                    return p
            except OSError:
                continue
        return None

    @staticmethod
    def _find_msi() -> Path | None:
        env = os.environ.get("JINNIU_OPENVPN_MSI")
        cands: list[Path] = []
        if env:
            cands.append(Path(env))
        cands.extend(
            [
                ROOT_DIR / OPENVPN_MSI_NAME,
                ROOT_DIR / "packaging" / "windows" / OPENVPN_MSI_NAME,
                Path(__file__).resolve().parent.parent / "packaging" / "windows" / OPENVPN_MSI_NAME,
            ]
        )
        for p in cands:
            try:
                if p.is_file():
                    return p
            except OSError:
                continue
        return None

    @staticmethod
    def _tapctl_path(exe: Path) -> Path | None:
        for cand in (exe.with_name("tapctl.exe"), exe.parent.parent / "bin" / "tapctl.exe"):
            try:
                if cand.is_file():
                    return cand
            except OSError:
                continue
        which = shutil.which("tapctl")
        return Path(which) if which else None

    @staticmethod
    def _openvpn_version(exe: Path) -> tuple[int, int, int] | None:
        try:
            res = _run_hidden([str(exe), "--version"], timeout=15.0)
        except Exception:
            return None
        text = (res.stdout or "") + "\n" + (res.stderr or "")
        m = re.search(r"OpenVPN\s+(\d+)\.(\d+)(?:\.(\d+))?", text)
        if not m:
            return None
        return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))

    @staticmethod
    def _tapctl_list(tapctl: Path | None) -> tuple[list[str], str, int]:
        if tapctl is None:
            return [], "", -1
        try:
            res = _run_hidden([str(tapctl), "list"], timeout=15.0)
        except Exception as exc:  # noqa: BLE001 - diagnostics only
            return [], str(exc), -1
        raw = ((res.stdout or "") + ("\n" + res.stderr if res.stderr else "")).strip()
        adapters: list[str] = []
        for line in raw.splitlines():
            s = line.strip()
            if not s:
                continue
            if re.search(r"\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?", s) or re.search(
                r"tap0901|wintun|ovpn-dco", s, re.I
            ):
                adapters.append(s)
        return adapters, raw, res.returncode

    # ------------------------------------------------------------ lifecycle
    def _notify(self, progress: Callable[[str], None] | None, text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    @staticmethod
    def _cancelled(cancelled: Callable[[], bool] | None) -> bool:
        try:
            return bool(cancelled and cancelled())
        except Exception:
            return False

    @property
    def unavailable_reason(self) -> str:
        return self._unavailable_reason

    def available(self, refresh: bool = False) -> bool:
        if self._available is not None and not refresh:
            return self._available
        self._unavailable_reason = ""
        if not is_admin():
            self._available = False
            self._unavailable_reason = "需要管理员权限：请右键点击「金牛加速器」图标，选择「以管理员身份运行」"
            return False
        if self._find_openvpn() is not None or self._find_msi() is not None:
            self._available = True
            return True
        self._available = False
        self._unavailable_reason = "未找到 OpenVPN 组件，请重新安装金牛加速器"
        return False

    def ensure_openvpn(self, progress: Callable[[str], None] | None = None) -> Path:
        """Ensure OpenVPN >= 2.6 and a TAP-Windows6 adapter are installed."""
        if not is_admin():
            raise VpnError("需要管理员权限：请右键点击「金牛加速器」图标，选择「以管理员身份运行」")
        self._notify(progress, "正在检查 OpenVPN 组件…")
        exe = self._find_openvpn()
        if exe is not None:
            ver = self._openvpn_version(exe)
            if ver is not None and ver >= MIN_OPENVPN_VERSION:
                self._ensure_tap_adapter(self._tapctl_path(exe), progress)
                return exe
        msi = self._find_msi()
        if msi is None:
            raise VpnError(f"未找到 OpenVPN 安装包（{OPENVPN_MSI_NAME}），请重新安装金牛加速器")
        self._notify(progress, "首次使用，正在安装 OpenVPN 驱动组件（约 20–60 秒）…")
        try:
            RUN_DIR.mkdir(parents=True, exist_ok=True)
            MSI_LOG_FILE.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise VpnError("无法准备 OpenVPN 安装目录", log_tail=str(exc)) from exc
        try:
            res = _run_hidden(
                ["msiexec.exe", "/i", str(msi), "/qn", "/norestart", "/l*v", str(MSI_LOG_FILE)],
                timeout=MSI_TIMEOUT,
            )
        except subprocess.TimeoutExpired as exc:
            raise VpnError("OpenVPN 组件安装超时，请稍后重试", log_tail=_read_tail(MSI_LOG_FILE, 1200)) from exc
        except OSError as exc:
            raise VpnError("无法启动 OpenVPN 安装程序（msiexec）", log_tail=str(exc)) from exc
        if res.returncode not in (0, 3010):
            raise VpnError(
                f"OpenVPN 组件安装失败（msiexec 返回 {res.returncode}）",
                log_tail=_read_tail(MSI_LOG_FILE, 1200),
            )
        exe = self._find_openvpn()
        if exe is None:
            raise VpnError(
                "OpenVPN 组件安装完成，但未找到 openvpn.exe；请重启电脑后重试",
                log_tail=_read_tail(MSI_LOG_FILE, 1200),
            )
        ver = self._openvpn_version(exe)
        if ver is None or ver < MIN_OPENVPN_VERSION:
            raise VpnError(f"OpenVPN 版本不兼容（需要 2.6 或更高版本，当前：{ver}）")
        self._ensure_tap_adapter(self._tapctl_path(exe), progress)
        return exe

    def _ensure_tap_adapter(
        self, tapctl: Path | None, progress: Callable[[str], None] | None = None
    ) -> tuple[list[str], str]:
        adapters, raw, _rc = self._tapctl_list(tapctl)
        if adapters:
            return adapters, raw
        if tapctl is None:
            return [], raw
        self._notify(progress, "正在创建 TAP 虚拟网卡…")
        try:
            res = _run_hidden(
                [str(tapctl), "create", "--hwid", r"root\tap0901", "--name", "JinniuVPN"],
                timeout=60.0,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as VpnError
            raise VpnError("创建 TAP 虚拟网卡失败", log_tail=str(exc)) from exc
        detail = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
        adapters, raw2, _rc2 = self._tapctl_list(tapctl)
        if res.returncode != 0 and not adapters:
            raise VpnError(
                "创建 TAP 虚拟网卡失败，请确认以管理员身份运行并已安装 OpenVPN TAP 驱动",
                log_tail=(detail + "\n" + raw2)[-1500:],
            )
        return adapters, raw2 or detail

    # ------------------------------------------------------------ state I/O
    def _read_state(self) -> dict[str, Any]:
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self, state: dict[str, Any]) -> None:
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STATE_FILE)

    @staticmethod
    def _disconnected_status(log_tail: str = "") -> dict[str, Any]:
        return {
            "running": False,
            "connected": False,
            "tun_ip": "",
            "remote": "",
            "pid": 0,
            "connected_at": 0,
            "log_tail": log_tail,
        }

    def _cleanup_stale(self, state: dict[str, Any]) -> None:
        with self._lock:
            if self._proc is not None and self._proc.poll() is not None:
                self._proc = None
            self._pid = 0
        if state.get("ipv6_blocked") or self._ipv6_blocked:
            unblock_ipv6()
            self._ipv6_blocked = False
        for p in (STATE_FILE, CONFIG_FILE, CREDS_FILE):
            try:
                p.unlink()
            except OSError:
                pass

    def status(self) -> dict[str, Any]:
        state = self._read_state()
        with self._lock:
            proc = self._proc
            pid = int(state.get("pid") or self._pid or 0)
        if pid <= 0:
            # On a fresh process (e.g. after a crash) clear any stale firewall
            # rule / run files left behind by a previous session.  Skip this
            # while our own start() is in progress: it calls status() before
            # launching OpenVPN and manages its own files.
            if not self._starting:
                if state:
                    self._cleanup_stale(state)
                else:
                    unblock_ipv6()
            return self._disconnected_status(_read_tail(LOG_FILE, 600) if state else "")
        if proc is not None and proc.poll() is not None:
            alive = False
        else:
            alive = _pid_alive(pid)
        if not alive:
            self._cleanup_stale(state)
            return self._disconnected_status(_read_tail(LOG_FILE, 600))
        if not state:
            # start() is still waiting for OpenVPN to finish initializing.
            return {
                "running": True,
                "connected": False,
                "tun_ip": "",
                "remote": "",
                "pid": pid,
                "connected_at": 0,
                "log_tail": _read_tail(LOG_FILE, 600),
            }
        return {
            "running": True,
            "connected": bool(state.get("connected_at")),
            "tun_ip": str(state.get("tun_ip") or ""),
            "remote": str(state.get("remote") or ""),
            "pid": pid,
            "connected_at": float(state.get("connected_at") or 0),
            "log_tail": _read_tail(LOG_FILE, 800),
        }

    # ------------------------------------------------------------ start/stop
    def start(
        self,
        config: str,
        username: str,
        password: str,
        dns: list[str] | None = None,
        progress: Callable[[str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        if not is_admin():
            raise VpnError("需要管理员权限：请右键点击「金牛加速器」图标，选择「以管理员身份运行」")
        with self._lock:
            if self._starting:
                raise VpnError("正在建立连接，请稍候")
            self._starting = True
            self._start_cancel = threading.Event()
        try:
            return self._start_locked(config, username, password, progress, cancelled)
        finally:
            with self._lock:
                self._starting = False

    def _start_locked(
        self,
        config: str,
        username: str,
        password: str,
        progress: Callable[[str], None] | None,
        cancelled: Callable[[], bool] | None,
    ) -> dict[str, Any]:
        try:
            if self.status().get("running"):
                self._notify(progress, "正在断开当前线路…")
                self.stop()
        except VpnError:
            pass
        try:
            RUN_DIR.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise VpnError("无法创建临时运行目录", log_tail=str(exc)) from exc
        for p in (STATE_FILE, CONFIG_FILE, CREDS_FILE, LOG_FILE, ERR_FILE):
            try:
                p.unlink()
            except OSError:
                pass

        exe = self.ensure_openvpn(progress)
        if self._start_cancel.is_set() or self._cancelled(cancelled):
            raise VpnError("连接已取消")

        try:
            CREDS_FILE.write_text(f"{username}\n{password}\n", encoding="utf-8")
            try:
                os.chmod(CREDS_FILE, 0o600)
            except OSError:
                pass
        except OSError as exc:
            raise VpnError("无法写入线路凭据", log_tail=str(exc)) from exc
        try:
            sanitized = build_windows_config(config, CREDS_FILE)
        except ValueError as exc:
            raise VpnError("配置错误：无法解析节点配置", log_tail=str(exc)) from exc
        try:
            CONFIG_FILE.write_text(sanitized, encoding="utf-8")
            try:
                os.chmod(CONFIG_FILE, 0o600)
            except OSError:
                pass
        except OSError as exc:
            raise VpnError("无法写入 OpenVPN 配置", log_tail=str(exc)) from exc

        remote = parse_remote(config)
        port = _pick_management_port()
        args = [
            str(exe),
            "--config",
            str(CONFIG_FILE),
            "--log",
            str(LOG_FILE),
            "--management",
            "127.0.0.1",
            str(port),
        ]
        self._notify(progress, "正在启动 OpenVPN 隧道…")
        err_handle = None
        try:
            try:
                err_handle = open(ERR_FILE, "wb")
            except OSError:
                err_handle = None
            proc = subprocess.Popen(
                args,
                cwd=str(RUN_DIR),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle if err_handle is not None else subprocess.DEVNULL,
                close_fds=True,
                **_hidden_kwargs(),
            )
        except OSError as exc:
            raise VpnError("无法启动 OpenVPN 进程", log_tail=str(exc)) from exc
        finally:
            if err_handle is not None:
                try:
                    err_handle.close()
                except OSError:
                    pass

        with self._lock:
            self._proc = proc
            self._pid = proc.pid
            self._mgmt_port = port
            self._ipv6_blocked = False

        if self._start_cancel.is_set():
            self._stop_process(proc, port, None)
            raise VpnError("连接已取消")

        # Block host IPv6 before waiting for the handshake to minimise leaks.
        ipv6_ok, _ipv6_detail = block_ipv6()
        self._ipv6_blocked = ipv6_ok

        started_at = time.time()
        deadline = time.monotonic() + CONNECT_TIMEOUT
        failure = ""
        connected = False
        while time.monotonic() < deadline:
            if self._start_cancel.is_set() or self._cancelled(cancelled):
                failure = "连接已取消"
                break
            if proc.poll() is not None:
                failure = f"OpenVPN 进程已退出（代码 {proc.returncode}）"
                break
            log_text = _read_text(LOG_FILE)
            low = log_text.lower()
            if "initialization sequence completed" in low:
                connected = True
                break
            if "auth_failed" in low or "auth failure" in low:
                failure = "认证失败：用户名或密码错误"
                break
            if "there are no tap-windows adapters" in low or "all tap-windows adapters" in low:
                failure = "未找到可用的 TAP 虚拟网卡，请确认已安装 OpenVPN 驱动"
                break
            time.sleep(0.25)

        log_text = _read_text(LOG_FILE)
        err_text = _read_text(ERR_FILE)
        if err_text:
            log_text = (log_text.rstrip() + "\n[stderr]\n" + err_text).strip()
        else:
            log_text = log_text.strip()
        if not connected:
            self._stop_process(proc, port, None)
            unblock_ipv6()
            self._ipv6_blocked = False
            for p in (STATE_FILE, CONFIG_FILE, CREDS_FILE):
                try:
                    p.unlink()
                except OSError:
                    pass
            with self._lock:
                self._proc = None
                self._pid = 0
                self._mgmt_port = 0
            low = log_text.lower()
            msg = failure
            if not msg:
                if "auth_failed" in low or "auth failure" in low:
                    msg = "认证失败：用户名或密码错误"
                elif "tls" in low and ("error" in low or "failed" in low):
                    msg = "TLS 握手失败，请稍后重试或切换其他线路"
                elif "fatal" in low:
                    msg = "OpenVPN 启动失败"
                else:
                    msg = "连接超时，请稍后重试或切换其他线路"
            elif "进程已退出" in msg and "auth_failed" in low:
                msg = "认证失败：用户名或密码错误"
            raise VpnError(msg, log_tail=_tail_text(log_text, 1800))

        tun_ip = parse_tun_ip(log_text)
        connected_at = time.time()
        state = {
            "pid": proc.pid,
            "tun_ip": tun_ip,
            "remote": remote,
            "connected_at": connected_at,
            "started_at": started_at,
            "mgmt_port": port,
            "ipv6_blocked": ipv6_ok,
            "log": str(LOG_FILE),
            "config": str(CONFIG_FILE),
        }
        self._write_state(state)
        return {
            "ok": True,
            "running": True,
            "connected": True,
            "tun_ip": tun_ip,
            "remote": remote,
            "pid": proc.pid,
            "connected_at": connected_at,
            "ipv6_blocked": ipv6_ok,
        }

    def _stop_process(self, proc: subprocess.Popen | None, port: int, state: dict[str, Any] | None) -> None:
        pid = int(proc.pid) if proc is not None else int((state or {}).get("pid") or 0)
        mgmt_port = int(port or (state or {}).get("mgmt_port") or 0)
        if pid > 0 and _pid_alive(pid):
            if mgmt_port:
                _mgmt_command(mgmt_port, "signal SIGTERM", timeout=2.0)
            deadline = time.monotonic() + STOP_TIMEOUT
            while time.monotonic() < deadline and _pid_alive(pid):
                if proc is not None:
                    proc.poll()
                time.sleep(0.15)
            if _pid_alive(pid) and IS_WINDOWS:
                try:
                    _run_hidden(["taskkill.exe", "/PID", str(pid), "/T", "/F"], timeout=10.0)
                except Exception:
                    pass
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline and _pid_alive(pid):
                    time.sleep(0.1)
        if proc is not None:
            try:
                proc.wait(timeout=1.5)
            except Exception:
                pass

    def stop(self) -> dict[str, Any]:
        self._start_cancel.set()
        state = self._read_state()
        with self._lock:
            proc = self._proc
            pid = self._pid
            port = self._mgmt_port
        target_pid = int(state.get("pid") or pid or 0)
        target_port = int(state.get("mgmt_port") or port or 0)
        if target_pid > 0 and _pid_alive(target_pid):
            self._stop_process(proc, target_port, state)
        unblock_ipv6()
        self._ipv6_blocked = False
        for p in (STATE_FILE, CONFIG_FILE, CREDS_FILE, ERR_FILE):
            try:
                p.unlink()
            except OSError:
                pass
        with self._lock:
            self._proc = None
            self._pid = 0
            self._mgmt_port = 0
        return {"ok": True, "stopped": True}


__all__ = [
    "WindowsVpnController",
    "build_windows_config",
    "parse_remote",
    "parse_tun_ip",
    "is_admin",
    "block_ipv6",
    "unblock_ipv6",
]
