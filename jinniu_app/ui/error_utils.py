"""Translate controller/API exceptions into user-facing Chinese messages."""

from __future__ import annotations

from ..api import ApiError, AuthError, NetworkError
from ..constants import API_CODE_MESSAGES
from ..controller import ConnectDenied, ConnectError
from ..vpn import VpnError


def describe_error(exc: BaseException, default: str = "操作失败，请稍后重试") -> str:
    if isinstance(exc, (ConnectDenied, ConnectError)):
        return exc.message or default
    if isinstance(exc, VpnError):
        return exc.message or "VPN 连接失败，请稍后重试"
    if isinstance(exc, AuthError):
        return exc.message or "登录已过期，请重新登录"
    if isinstance(exc, NetworkError):
        return exc.message or "无法连接服务器，请检查网络后重试"
    if isinstance(exc, ApiError):
        if exc.code in API_CODE_MESSAGES and not exc.message:
            return API_CODE_MESSAGES[exc.code]
        return exc.message or default
    if isinstance(exc, (TimeoutError, OSError)):
        return "网络连接失败，请检查网络后重试"
    text = str(exc).strip()
    return text or default


__all__ = ["describe_error"]
