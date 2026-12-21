"""Shared exception types (kept dependency-free to avoid import cycles)."""

from __future__ import annotations

from typing import Any


class VpnError(Exception):
    """Raised when the VPN backend cannot start/stop the tunnel."""

    def __init__(self, message: str, log_tail: str = "", raw: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.log_tail = log_tail
        self.raw = raw


__all__ = ["VpnError"]
