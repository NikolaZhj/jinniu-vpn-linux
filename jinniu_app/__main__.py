"""Entry point for the 金牛加速器 desktop client (Linux ARM64 / Windows x64)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

if __package__ in (None, ""):  # allow `python3 jinniu_app/__main__.py`
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "jinniu_app"
    import jinniu_app  # noqa: F401


# ---------------------------------------------------------------------------
# Small bootstrap helpers (stdlib only; Qt is imported lazily)
# ---------------------------------------------------------------------------
def _attach_console() -> None:
    """Attach to the parent console so a windowed Windows .exe can print."""
    if not sys.platform.startswith("win"):
        return
    if getattr(sys, "stdout", None) is not None:
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
            sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
    except Exception:
        pass


def _emit(text: str, output: str | None = None) -> None:
    data = text if text.endswith("\n") else text + "\n"
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
    out = getattr(sys, "stdout", None)
    if out is not None:
        try:
            out.write(data)
            out.flush()
        except Exception:
            pass


def _message_box(title: str, text: str, error: bool = False) -> None:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
            ctypes.windll.user32.MessageBoxW(None, text, title, flags)
            return
        except Exception:
            pass
    err = getattr(sys, "stderr", None)
    if err is not None:
        try:
            err.write(f"{title}: {text}\n")
        except Exception:
            pass


def _version_text() -> str:
    from .constants import APP_NAME, APP_PLATFORM, APP_VERSION

    return f"{APP_NAME} {APP_VERSION} ({APP_PLATFORM})"


def _pump(app, seconds: float = 0.6) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.03)


def _elevate() -> bool:
    """Re-launch the current app elevated via UAC. Returns True if launched."""
    from .constants import APP_NAME, ROOT_DIR

    if not sys.platform.startswith("win"):
        return False
    import ctypes
    import subprocess

    if getattr(sys, "frozen", False):
        exe = sys.executable
        params = subprocess.list2cmdline(sys.argv[1:])
        cwd = str(Path(exe).resolve().parent)
    else:
        exe = sys.executable
        params = subprocess.list2cmdline(["-m", "jinniu_app", *sys.argv[1:]])
        cwd = str(ROOT_DIR)
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
    if rc <= 32:
        _message_box(
            f"{APP_NAME} 需要管理员权限",
            "金牛加速器需要管理员权限来创建 VPN 虚拟网卡并配置路由。\n\n"
            "请右键点击「金牛加速器」图标，选择「以管理员身份运行」。",
            error=True,
        )
        return False
    return True


# ---------------------------------------------------------------------------
# Self test (CI / diagnostics, no login required)
# ---------------------------------------------------------------------------
def _run_self_test(output: str | None, screenshot: str | None, install_openvpn: bool, keep_temp: bool) -> int:
    if not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    temp_dir: str | None = None
    if not os.environ.get("JINNIU_CONFIG_DIR"):
        temp_dir = tempfile.mkdtemp(prefix="jinniu-selftest-")
        os.environ["JINNIU_CONFIG_DIR"] = temp_dir

    report: dict = {"mode": "self-test", "ok": False, "checks": {}, "errors": [], "warnings": []}
    app = None
    window = None
    try:
        import platform

        from . import constants as C

        report["version"] = C.APP_VERSION
        report["platform"] = platform.platform()
        report["python"] = sys.version.split()[0]
        report["app_platform"] = C.APP_PLATFORM
        report["is_windows"] = C.IS_WINDOWS
        report["frozen"] = bool(getattr(sys, "frozen", False))
        report["config_dir"] = str(C.CONFIG_DIR)
        report["root_dir"] = str(C.ROOT_DIR)

        # 1. bundled assets
        expected = [
            "resources/icon.png",
            "resources/icon.ico",
            "assets/images/vpn_logo.png",
            "assets/images/pay_zfb.png",
            "assets/images/pay_usdt-trc20.png",
            "assets/images/map.png",
            "assets/images/ic_background.jpg",
            "assets/flags/ic_flag_hk.png",
            "assets/flags/ic_flag_us.png",
            "assets/flags/ic_flag_jp.png",
            "assets/flags/ic_flag_us.png",
        ]
        missing = [rel for rel in expected if not (C.ROOT_DIR / rel).is_file()]
        report["checks"]["assets"] = {"ok": not missing, "missing": sorted(set(missing))}

        # 2. Windows VPN helpers (pure functions + firewall rule round-trip)
        from . import winvpn

        report["vpn"] = {
            "class": type(winvpn.WindowsVpnController).__name__,
            "admin": winvpn.is_admin(),
        }
        sample = (
            "client\n"
            "dev tun\n"
            "proto udp\n"
            "remote 1.2.3.4 1194\n"
            "user nobody\n"
            "group nogroup\n"
            "persist-key\n"
            "auth-user-pass\n"
            "plugin /evil/plugin.so\n"
            "up /tmp/evil.sh\n"
            "<ca>\n-----BEGIN CERTIFICATE-----\nABC\n-----END CERTIFICATE-----\n</ca>\n"
            "<connection>\nremote 5.6.7.8 443\n</connection>\n"
        )
        creds = Path(r"C:\ProgramData\Jinniu VPN\creds file.txt")
        sanitized = winvpn.build_windows_config(sample, creds)
        creds_in_config = str(creds).replace("\\", "/")
        auth_lines = [ln for ln in sanitized.splitlines() if ln.lower().startswith("auth-user-pass")]
        sanitize_ok = (
            "user nobody" not in sanitized
            and "group nogroup" not in sanitized
            and "persist-key" not in sanitized
            and "plugin" not in sanitized
            and "up /tmp/evil.sh" not in sanitized
            and auth_lines == ['auth-user-pass "' + creds_in_config + '"']
            and "\\" not in (auth_lines[0] if auth_lines else "")
            and "windows-driver tap-windows6" in sanitized
            and "block-outside-dns" in sanitized
            and "<ca>" in sanitized
        )
        report["checks"]["config_sanitize"] = {
            "ok": sanitize_ok,
            "remote": winvpn.parse_remote(sanitized),
            "tun_ip": winvpn.parse_tun_ip("ifconfig 10.3.1.33 255.255.255.0"),
        }
        if not sanitize_ok:
            report["errors"].append("config sanitize check failed")

        if C.IS_WINDOWS:
            if winvpn.is_admin():
                ipv6_ok, ipv6_detail = winvpn.block_ipv6()
                add_rc = winvpn._run_hidden(
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={winvpn.IPV6_RULE_NAME}"],
                    timeout=15.0,
                ).returncode
                removed = winvpn.unblock_ipv6()
                show_rc = winvpn._run_hidden(
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={winvpn.IPV6_RULE_NAME}"],
                    timeout=15.0,
                ).returncode
                report["checks"]["ipv6_firewall"] = {
                    "ok": bool(ipv6_ok and add_rc == 0 and removed and show_rc != 0),
                    "block_detail": ipv6_detail[:300],
                    "show_after_add_rc": add_rc,
                    "remove_ok": removed,
                    "show_after_remove_rc": show_rc,
                }
                if not report["checks"]["ipv6_firewall"]["ok"]:
                    report["errors"].append("IPv6 firewall rule round-trip failed")
            else:
                report["warnings"].append("not running as administrator; skipped IPv6 firewall test")

        # 3. Qt UI + login window screenshot
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication

        from .constants import APP_NAME, RESOURCES_DIR, ensure_dirs
        from .controller import AppController
        from .ui import theme
        from .ui.main_window import MainWindow

        ensure_dirs()
        try:
            QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        except Exception:
            pass
        app = QApplication(["jinniu-vpn"])
        app.setApplicationName("jinniu-vpn")
        app.setApplicationDisplayName(APP_NAME)
        app.setOrganizationName("Jinniu")
        app.setQuitOnLastWindowClosed(False)
        icon_file = RESOURCES_DIR / ("icon.ico" if C.IS_WINDOWS else "icon.png")
        if icon_file.exists():
            app.setWindowIcon(QIcon(str(icon_file)))
        theme.apply_theme(app)

        controller = AppController()
        vpn_obj = controller.vpn
        report["vpn"]["class"] = type(vpn_obj).__name__
        try:
            report["vpn"]["available"] = bool(vpn_obj.available(refresh=True))
            report["vpn"]["unavailable_reason"] = str(getattr(vpn_obj, "unavailable_reason", "") or "")
            find_openvpn = getattr(vpn_obj, "_find_openvpn", None)
            find_msi = getattr(vpn_obj, "_find_msi", None)
            report["vpn"]["openvpn_exe"] = str(find_openvpn()) if callable(find_openvpn) and find_openvpn() else ""
            report["vpn"]["msi"] = str(find_msi()) if callable(find_msi) and find_msi() else ""
        except Exception as exc:  # noqa: BLE001 - diagnostics
            report["warnings"].append(f"vpn discovery failed: {exc}")

        if install_openvpn and C.IS_WINDOWS:
            if not winvpn.is_admin():
                report["errors"].append("--install-openvpn requires administrator privileges")
            else:
                progress: list[str] = []
                try:
                    exe = vpn_obj.ensure_openvpn(progress=progress.append)
                    tapctl = winvpn.WindowsVpnController._tapctl_path(exe)
                    adapters, raw, rc = winvpn.WindowsVpnController._tapctl_list(tapctl)
                    report["vpn"]["openvpn_exe"] = str(exe)
                    report["vpn"]["openvpn_version"] = list(winvpn.WindowsVpnController._openvpn_version(exe) or ())
                    report["vpn"]["tapctl"] = str(tapctl) if tapctl else ""
                    report["vpn"]["tap_adapters"] = adapters
                    report["vpn"]["tapctl_list_raw"] = raw[:1500]
                    report["vpn"]["tapctl_list_rc"] = rc
                    report["checks"]["openvpn_install"] = {
                        "ok": bool(exe.is_file() and (adapters or rc == 0)),
                        "progress": progress,
                    }
                    if not report["checks"]["openvpn_install"]["ok"]:
                        report["errors"].append("OpenVPN installed but no TAP adapter was found")
                except Exception as exc:  # noqa: BLE001
                    report["checks"]["openvpn_install"] = {"ok": False, "error": str(exc)}
                    report["errors"].append(f"OpenVPN install failed: {exc}")

        window = MainWindow(controller, app)
        window.start()
        _pump(app, 1.2)
        view = window._login_win if window._login_win is not None and window._login_win.isVisible() else window
        _pump(app, 0.4)
        report["ui"] = {
            "view": type(view).__name__,
            "visible": bool(view.isVisible()),
            "size": [int(view.width()), int(view.height())],
        }
        if screenshot:
            shot = Path(screenshot)
            shot.parent.mkdir(parents=True, exist_ok=True)
            saved = view.grab().save(str(shot))
            report["ui"]["screenshot"] = str(shot)
            report["ui"]["screenshot_ok"] = bool(saved and shot.is_file() and shot.stat().st_size > 1000)
            if not report["ui"]["screenshot_ok"]:
                report["errors"].append("screenshot was not saved")

        # 4. Backend reachability (non-fatal: CI runners are online, but an
        #    API outage must not fail a build smoke test).
        try:
            cfg = controller.api.get_config()
            data = cfg.get("data") if isinstance(cfg, dict) and isinstance(cfg.get("data"), dict) else cfg
            report["checks"]["api_config"] = {
                "ok": isinstance(data, dict) and bool(data),
                "keys": sorted(data.keys())[:12] if isinstance(data, dict) else [],
            }
        except Exception as exc:  # noqa: BLE001
            report["warnings"].append(f"API config fetch failed (non-fatal): {exc}")
            report["checks"]["api_config"] = {"ok": False, "error": str(exc)}

        failed = [name for name, val in report["checks"].items() if isinstance(val, dict) and not val.get("ok", True)]
        report["failed_checks"] = failed
        report["ok"] = not failed and not report["errors"]
    except Exception:  # noqa: BLE001 - always produce a report
        report["errors"].append(traceback.format_exc())
        report["ok"] = False
    finally:
        try:
            if window is not None:
                window._closing = True
                window.close()
            if app is not None:
                app.processEvents()
                app.quit()
        except Exception:
            pass
        if temp_dir and not keep_temp:
            shutil.rmtree(temp_dir, ignore_errors=True)

    _emit(json.dumps(report, ensure_ascii=False, indent=2), output)
    return 0 if report.get("ok") else 1


# ---------------------------------------------------------------------------
# End-to-end test (CI: real VIP login -> connect -> traffic -> disconnect)
# ---------------------------------------------------------------------------
def _http_get(url: str, timeout: float = 10.0) -> tuple[int, str]:
    import ssl
    import urllib.error
    import urllib.request

    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JinniuVPN-SelfTest"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return int(resp.status), resp.read(4096).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


def _run_e2e(output: str | None, keep_temp: bool) -> int:
    username = os.environ.get("JINNIU_USER", "")
    password = os.environ.get("JINNIU_PASS", "")
    temp_dir: str | None = None
    if not os.environ.get("JINNIU_CONFIG_DIR"):
        temp_dir = tempfile.mkdtemp(prefix="jinniu-e2e-")
        os.environ["JINNIU_CONFIG_DIR"] = temp_dir

    report: dict = {"mode": "e2e", "ok": False, "steps": {}, "errors": []}
    try:
        import platform
        import socket

        from . import constants as C
        from . import netcheck
        from .controller import AppController

        report["version"] = C.APP_VERSION
        report["platform"] = platform.platform()
        report["is_windows"] = C.IS_WINDOWS
        report["frozen"] = bool(getattr(sys, "frozen", False))
        if C.IS_WINDOWS:
            from .winvpn import is_admin

            report["admin"] = bool(is_admin())
        else:
            report["admin"] = True

        if not username or not password:
            report["errors"].append("JINNIU_USER / JINNIU_PASS environment variables are required for --e2e")
            raise RuntimeError("missing credentials")

        controller = AppController()
        report["steps"]["vpn_available"] = bool(controller.vpn.available(refresh=True))
        report["steps"]["vpn_unavailable_reason"] = str(getattr(controller.vpn, "unavailable_reason", "") or "")

        user = controller.login(username, password)
        report["steps"]["login"] = {
            "ok": True,
            "user_id": user.get("id"),
            "vip": controller.vip,
        }
        cfg = controller.load_config(force=True)
        report["steps"]["config"] = {"ok": bool(cfg), "keys": sorted((cfg.get("data") or cfg).keys())[:16] if isinstance(cfg, dict) else []}
        groups = controller.load_servers(force=True)
        report["steps"]["servers"] = {
            "premium": sum(len(g.get("nodes") or []) for g in groups.get("premium", [])),
            "free": sum(len(g.get("nodes") or []) for g in groups.get("free", [])),
            "premium_groups": [g.get("country") for g in groups.get("premium", [])],
            "free_groups": [g.get("country") for g in groups.get("free", [])],
        }
        all_nodes = [n for g in groups.get("premium", []) + groups.get("free", []) for n in (g.get("nodes") or [])]
        prefer_uids = [10594, 10593, 10596, 10343, 10344, 10325, 10580, 10577, 10338, 10638]
        node = None
        for uid in prefer_uids:
            node = next((n for n in all_nodes if int(n.get("uid") or 0) == uid), None)
            if node is not None:
                break
        if node is None:
            node = next((n for n in all_nodes if int(n.get("status") or 0) == 1), None)
        if node is None:
            raise RuntimeError("no server available")

        progress: list[str] = []
        connect_started = time.time()
        try:
            info = controller.connect(node, progress=progress.append)
        except Exception as exc:  # noqa: BLE001 - captured in the JSON report
            diag: dict = {
                "error": str(exc),
                "error_type": type(exc).__name__,
                "log_tail": str(getattr(exc, "log_tail", "") or ""),
                "progress": progress[-12:],
            }
            try:
                st = controller.vpn.status()
                diag["vpn_status"] = {
                    k: st.get(k) for k in ("running", "connected", "pid", "tun_ip", "remote", "log_tail")
                }
            except Exception as st_exc:  # noqa: BLE001
                diag["vpn_status_error"] = str(st_exc)
            run_dir = C.CONFIG_DIR / "run"
            try:
                diag["run_files"] = sorted(p.name for p in run_dir.glob("*")) if run_dir.is_dir() else []
                logs: dict = {}
                for name in ("openvpn.log", "openvpn-stderr.log", "openvpn-msi.log"):
                    p = run_dir / name
                    if p.is_file():
                        logs[name] = p.read_text(encoding="utf-8", errors="replace")[-5000:]
                diag["run_logs"] = logs
            except Exception as fs_exc:  # noqa: BLE001
                diag["run_logs_error"] = str(fs_exc)
            if C.IS_WINDOWS:
                try:
                    from .winvpn import _run_hidden

                    vpn = controller.vpn
                    exe = vpn._find_openvpn()
                    diag["openvpn_exe"] = str(exe) if exe else ""
                    diag["openvpn_version"] = vpn._openvpn_version(exe) if exe else None
                    if exe:
                        tapctl = vpn._tapctl_path(exe)
                        adapters, raw, rc = vpn._tapctl_list(tapctl)
                        diag["tapctl"] = {"rc": rc, "adapters": adapters, "raw": raw[-1200:]}
                        try:
                            show = _run_hidden([str(exe), "--show-adapters"], timeout=15.0)
                            diag["show_adapters"] = ((show.stdout or "") + "\n" + (show.stderr or "")).strip()[-2000:]
                        except Exception as sa_exc:  # noqa: BLE001
                            diag["show_adapters_error"] = str(sa_exc)
                except Exception as env_exc:  # noqa: BLE001
                    diag["env_error"] = str(env_exc)
            report["steps"]["connect"] = {"ok": False, "requested_uid": node.get("uid"), **diag}
            raise
        connect_seconds = round(time.time() - connect_started, 2)
        server = info.get("server") or node
        report["steps"]["connect"] = {
            "ok": True,
            "seconds": connect_seconds,
            "requested_uid": node.get("uid"),
            "requested_name": node.get("name"),
            "server": {"uid": server.get("uid"), "name": server.get("name"), "country": server.get("country")},
            "auto_switched": bool(info.get("auto_switched")),
            "tried": info.get("tried") or [],
            "tun_ip": info.get("tun_ip"),
            "remote": info.get("remote"),
            "probe": info.get("probe"),
            "progress_tail": progress[-8:],
        }

        # Data plane checks through the tunnel.
        probe_ok, probe_detail = netcheck.probe_tunnel(timeout=5.0)
        dns_ok = False
        dns_detail = ""
        try:
            infos = socket.getaddrinfo("www.google.com", 443, proto=socket.IPPROTO_TCP)
            dns_ok = bool(infos)
            dns_detail = f"{len(infos)} addresses"
        except Exception as exc:  # noqa: BLE001
            dns_detail = str(exc)
        ip_code, ip_body = _http_get("https://ipinfo.io/json")
        ip_data: dict = {}
        try:
            ip_data = json.loads(ip_body) if ip_code == 200 else {}
        except Exception:
            pass
        g_code, _ = _http_get("https://www.google.com/generate_204")
        openai_code, _ = _http_get("https://api.openai.com/", timeout=12.0)
        chatgpt_code, _ = _http_get("https://chatgpt.com/", timeout=12.0)
        report["steps"]["tunnel"] = {
            "probe_ok": probe_ok,
            "probe": probe_detail,
            "dns_resolve_ok": dns_ok,
            "dns_detail": dns_detail,
            "ipinfo_status": ip_code,
            "ipinfo": {k: ip_data.get(k) for k in ("ip", "city", "region", "country", "org")} if ip_data else {},
            "google_204_status": g_code,
            "api_openai_status": openai_code,
            "chatgpt_status": chatgpt_code,
        }
        tunnel_ok = bool(probe_ok and dns_ok and ip_code == 200 and g_code == 204)
        if not tunnel_ok:
            report["errors"].append("tunnel data-plane checks failed")

        # IPv6 firewall rule should exist while connected on Windows.
        if C.IS_WINDOWS:
            try:
                from . import winvpn

                show = winvpn._run_hidden(
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={winvpn.IPV6_RULE_NAME}"],
                    timeout=15.0,
                )
                report["steps"]["ipv6_block"] = {"present": show.returncode == 0}
            except Exception as exc:  # noqa: BLE001
                report["steps"]["ipv6_block"] = {"present": False, "error": str(exc)}

        # Disconnect and verify host network is restored.
        disconnect_started = time.time()
        controller.disconnect()
        disconnect_seconds = round(time.time() - disconnect_started, 2)
        st = controller.connection_status()
        direct_code, direct_body = _http_get("https://www.baidu.com/")
        direct_ok = direct_code == 200
        ipv6_clean = True
        if C.IS_WINDOWS:
            try:
                from . import winvpn

                show = winvpn._run_hidden(
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={winvpn.IPV6_RULE_NAME}"],
                    timeout=15.0,
                )
                ipv6_clean = show.returncode != 0
            except Exception:
                ipv6_clean = False
        report["steps"]["disconnect"] = {
            "ok": bool(not st.get("running") and direct_ok and ipv6_clean),
            "seconds": disconnect_seconds,
            "status_running": bool(st.get("running")),
            "baidu_status": direct_code,
            "ipv6_rule_removed": ipv6_clean,
        }
        if not report["steps"]["disconnect"]["ok"]:
            report["errors"].append("disconnect cleanup checks failed")

        report["ok"] = not report["errors"]
    except Exception as exc:  # noqa: BLE001
        report["errors"].append(f"{exc}\n{traceback.format_exc()}")
        report["ok"] = False
        try:
            controller.disconnect()  # type: ignore[name-defined]
        except Exception:
            pass
    finally:
        if temp_dir and not keep_temp:
            shutil.rmtree(temp_dir, ignore_errors=True)

    _emit(json.dumps(report, ensure_ascii=False, indent=2), output)
    return 0 if report.get("ok") else 1


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jinniu-vpn", description="金牛加速器 (Jinniu VPN) 桌面客户端")
    parser.add_argument("--version", action="store_true", help="显示版本信息并退出")
    parser.add_argument("--self-test", action="store_true", help="运行内建自检（UI/资源/OpenVPN 组件/IPv6 防火墙）并退出")
    parser.add_argument("--e2e", action="store_true", help="运行真实账号端到端连接测试（需要 JINNIU_USER / JINNIU_PASS）")
    parser.add_argument("--install-openvpn", action="store_true", help="自检时安装并检查 OpenVPN 组件与 TAP 网卡")
    parser.add_argument("--output", metavar="FILE", help="将版本/自检/端到端测试结果写入文件")
    parser.add_argument("--screenshot", metavar="FILE", help="自检时保存登录窗口截图")
    parser.add_argument("--keep-temp", action="store_true", help="保留自检/测试使用的临时配置目录")
    parser.add_argument("--no-elevate", action="store_true", help="Windows 下不自动请求管理员权限（仅用于自检）")
    args = parser.parse_args(argv)

    if args.version and not (args.self_test or args.e2e):
        _attach_console()
        _emit(_version_text(), args.output)
        return 0

    if args.self_test:
        _attach_console()
        return _run_self_test(args.output, args.screenshot, args.install_openvpn, args.keep_temp)

    if args.e2e:
        _attach_console()
        return _run_e2e(args.output, args.keep_temp)

    # Normal GUI launch. On Windows the app needs administrator rights to
    # install the OpenVPN/TAP driver and manage routes; PyInstaller's
    # manifest requests elevation, and this fallback covers dev runs.
    from .constants import APP_NAME, IS_WINDOWS, RESOURCES_DIR, ensure_dirs

    _attach_console()
    if IS_WINDOWS and not args.no_elevate:
        from . import winvpn

        if not winvpn.is_admin():
            if _elevate():
                return 0
            return 1

    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    from .controller import AppController
    from .ui import theme
    from .ui.main_window import MainWindow

    ensure_dirs()
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass

    app = QApplication(sys.argv[:1] if argv is not None else sys.argv)
    app.setApplicationName("jinniu-vpn")
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("Jinniu")
    app.setDesktopFileName("jinniu-vpn")
    app.setQuitOnLastWindowClosed(False)
    icon_file = RESOURCES_DIR / ("icon.ico" if IS_WINDOWS else "icon.png")
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))
    theme.apply_theme(app)

    controller = AppController()
    window = MainWindow(controller, app)
    window.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
