"""Tunnel data-plane health probes that do not depend on the system resolver.

After OpenVPN reports "Initialization Sequence Completed" the control channel
may be up while the data plane is dead (a faulty upstream node).  These probes
use hard-coded public IPs so a broken tunnel cannot be masked by a stale
resolv.conf, and a dead tunnel can never hang on DNS timeouts.
"""

from __future__ import annotations

import concurrent.futures
import socket
import struct
import time

PROBE_TCP_TARGETS: tuple[tuple[str, int], ...] = (("1.1.1.1", 443), ("8.8.8.8", 53))
PROBE_DNS_SERVER = "8.8.8.8"
PROBE_DNS_NAME = "www.baidu.com"
DEFAULT_PROBE_TIMEOUT = 2.8


def _tcp_reachable(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _dns_packet(name: str) -> bytes:
    qname = b"".join(bytes([len(part)]) + part.encode("ascii") for part in name.split(".")) + b"\x00"
    # ID 0x4A4E ("JN"), standard query, recursion desired, one question.
    header = struct.pack("!HHHHHH", 0x4A4E, 0x0100, 1, 0, 0, 0)
    return header + qname + struct.pack("!HH", 1, 1)


def _dns_ok(timeout: float) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(_dns_packet(PROBE_DNS_NAME), (PROBE_DNS_SERVER, 53))
            data, _addr = sock.recvfrom(512)
            return len(data) >= 12
    except OSError:
        return False


def probe_tunnel(timeout: float = DEFAULT_PROBE_TIMEOUT) -> tuple[bool, str]:
    """Return ``(ok, detail)``; *ok* if TCP or raw DNS works through the tunnel.

    The TCP and DNS probes run in parallel and share one deadline, so the
    worst case is roughly *timeout* + a small scheduling margin.
    """
    started = time.monotonic()
    deadline = started + max(0.5, timeout) + 0.8
    result = {"tcp": False, "dns": False}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3, thread_name_prefix="jinniu-probe") as pool:
        futures = {
            "tcp": pool.submit(_tcp_reachable, PROBE_TCP_TARGETS[0][0], PROBE_TCP_TARGETS[0][1], timeout),
            "tcp2": pool.submit(_tcp_reachable, PROBE_TCP_TARGETS[1][0], PROBE_TCP_TARGETS[1][1], timeout),
            "dns": pool.submit(_dns_ok, timeout),
        }
        for key, fut in futures.items():
            try:
                value = bool(fut.result(timeout=max(0.05, deadline - time.monotonic())))
            except Exception:
                value = False
            if key == "tcp2":
                result["tcp"] = result["tcp"] or value
            else:
                result[key] = value
    ok = result["tcp"] or result["dns"]
    elapsed = time.monotonic() - started
    detail = f"tcp={'ok' if result['tcp'] else 'fail'} dns={'ok' if result['dns'] else 'fail'} ({elapsed:.1f}s)"
    return ok, detail


__all__ = ["probe_tunnel", "DEFAULT_PROBE_TIMEOUT"]