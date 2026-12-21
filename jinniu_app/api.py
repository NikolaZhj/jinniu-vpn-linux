"""HTTP client for the Jinniu (金牛加速器) backend."""

from __future__ import annotations

import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from .constants import API_CODE_MESSAGES, API_HOSTS, CHANNEL, USER_AGENT
from .crypto import decrypt_response, encrypt_request


class ApiError(Exception):
    """A business or protocol error returned by the backend."""

    def __init__(self, message: str, code: Any = None, raw: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.raw = raw


class NetworkError(ApiError):
    """The backend could not be reached."""


class AuthError(ApiError):
    """The session token is missing or expired."""


def _message_for_code(res: dict[str, Any]) -> str:
    code = res.get("code")
    msg = res.get("msg") or res.get("message") or ""
    if msg and msg not in ("success", "fail", "error"):
        return str(msg)
    try:
        if code in API_CODE_MESSAGES:
            return API_CODE_MESSAGES[code]
    except TypeError:
        pass
    return "请求失败，请稍后重试"


class JinniuAPI:
    """Thread-safe-enough API facade (one instance per app).

    Cloudflare sits in front of the API and blocks Python's default urllib
    user agent, so every request advertises the same UA as the Android app.
    The three API hostnames are equivalent and tried in order.
    """

    def __init__(self, state=None, hosts: list[str] | None = None, timeout: float = 20.0) -> None:
        self.state = state
        self.hosts = list(hosts or API_HOSTS)
        self.timeout = timeout
        self._ssl_ctx = ssl.create_default_context()
        # Prefer the last host that worked for faster subsequent calls.
        saved = state.get("api_host") if state is not None else None
        if saved and saved in self.hosts:
            self.hosts.remove(saved)
            self.hosts.insert(0, saved)

    # ------------------------------------------------------------------ http
    def _remember_host(self, host: str) -> None:
        if self.hosts and self.hosts[0] == host:
            return
        if host in self.hosts:
            self.hosts.remove(host)
            self.hosts.insert(0, host)
        if self.state is not None:
            try:
                self.state.set("api_host", host)
            except Exception:
                pass

    def _raw_request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, str, str]:
        """Perform one logical request, rotating hosts on transport failures.

        Returns (status, content_type, text). Raises NetworkError if every
        host is unreachable.
        """
        last_err: Exception | None = None
        attempts = list(self.hosts)
        for idx, host in enumerate(attempts):
            url = f"https://{host}{path}"
            req_headers = {
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
            if headers:
                req_headers.update(headers)
            request = urllib.request.Request(url, data=body, headers=req_headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout, context=self._ssl_ctx) as resp:
                    raw = resp.read()
                    ctype = resp.headers.get("Content-Type", "")
                    self._remember_host(host)
                    return int(resp.status), ctype, raw.decode("utf-8", "replace")
            except urllib.error.HTTPError as exc:
                try:
                    raw = exc.read()
                except Exception:
                    raw = b""
                ctype = exc.headers.get("Content-Type", "") if exc.headers else ""
                text = raw.decode("utf-8", "replace")
                status = int(exc.code)
                # Cloudflare / gateway errors: try another API domain.
                if status in (520, 521, 522, 523, 524, 525, 526, 502, 503, 504) and idx + 1 < len(attempts):
                    last_err = ApiError(f"服务器暂时不可用（HTTP {status}）", code=status)
                    continue
                self._remember_host(host)
                return status, ctype, text
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, ssl.SSLError, OSError) as exc:
                last_err = exc
                continue
        raise NetworkError("网络连接失败，请检查网络后重试") from last_err

    def _parse_json(self, status: int, ctype: str, text: str, *, allow_html: bool = False) -> dict[str, Any]:
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
            return {"code": 200, "msg": "success", "data": data}
        except Exception:
            pass
        if status == 401:
            raise AuthError("登录已过期，请重新登录", code=401)
        if status >= 500 or "text/html" in ctype:
            raise ApiError("服务器响应异常，请稍后重试", code=status, raw=text[:500])
        raise ApiError("服务器返回了无法识别的内容", code=status, raw=text[:300])

    def _request_json(
        self,
        method: str,
        path: str,
        payload: Any = None,
        token: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        body: bytes | None = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif method.upper() == "POST":
            body = b"{}"
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        old_timeout = self.timeout
        if timeout is not None:
            self.timeout = timeout
        try:
            status, ctype, text = self._raw_request(method, path, body, headers)
        finally:
            self.timeout = old_timeout
        res = self._parse_json(status, ctype, text)
        if res.get("code") == 401 or (res.get("status") == "error" and str(res.get("message", "")).lower() == "unauthorized"):
            raise AuthError(str(res.get("message") or "登录已过期，请重新登录"), code=401, raw=res)
        return res

    def _v4_request(self, path: str, payload: Any, token: str | None = None) -> dict[str, Any]:
        """POST to one of the encrypted V4 endpoints and decrypt its response."""
        encrypted = encrypt_request(payload)
        headers = {"Content-Type": "text/plain"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        status, ctype, text = self._raw_request("POST", path, encrypted.encode("ascii"), headers)
        if status != 200:
            # Try to surface the API's JSON error, if any.
            try:
                j = json.loads(text)
                if isinstance(j, dict):
                    raise ApiError(_message_for_code(j), code=j.get("code", status), raw=j)
            except ApiError:
                raise
            except Exception:
                pass
            raise ApiError("服务器响应异常，请稍后重试", code=status, raw=text[:400])
        try:
            plain = decrypt_response(text)
        except Exception as exc:
            raise ApiError("线路数据解密失败，请稍后重试", raw=text[:400]) from exc
        try:
            res = json.loads(plain)
        except Exception:
            return {"code": 200, "msg": "success", "data": plain, "_raw": plain}
        if not isinstance(res, dict):
            return {"code": 200, "msg": "success", "data": res}
        if res.get("code") == 401 or (res.get("status") == "error" and str(res.get("message", "")).lower() == "unauthorized"):
            raise AuthError(str(res.get("message") or "登录已过期，请重新登录"), code=401, raw=res)
        return res

    # ------------------------------------------------------------- public API
    def login(self, identifier: str, password: str, device: str) -> dict[str, Any]:
        identifier = (identifier or "").strip()
        key = "email" if "@" in identifier else "username"
        res = self._request_json(
            "POST", "/api/v1/login", {key: identifier, "password": password, "device": device}
        )
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        data = res.get("data")
        if not isinstance(data, dict) or not data.get("auth", {}).get("token"):
            raise ApiError("登录响应异常，请稍后重试", raw=res)
        return data

    def register(self, username: str, password: str, device: str) -> dict[str, Any]:
        res = self._request_json(
            "POST",
            "/api/v3/register",
            {"username": username, "password": password, "device": device, "channel": CHANNEL},
        )
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        return res.get("data") or {}

    def get_info(self, token: str) -> dict[str, Any]:
        res = self._request_json("POST", "/api/v1/getInfo", {}, token=token)
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        return res.get("data") or {}

    def logout(self, token: str) -> None:
        try:
            self._request_json("POST", "/api/v1/logout", {}, token=token)
        except AuthError:
            pass

    def get_config(self) -> dict[str, Any]:
        res = self._request_json("GET", "/api/v1/config")
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        return res.get("data") or {}

    def get_banner(self) -> Any:
        res = self._request_json("GET", "/api/v1/banner")
        return res.get("data") if res.get("code") == 200 else []

    def get_packages(self) -> Any:
        res = self._request_json("GET", "/api/v1/get/packages")
        return res.get("data") if res.get("code") == 200 else []

    def get_routes(self) -> Any:
        res = self._request_json("GET", "/api/v1/routes")
        return res.get("data") if res.get("code") == 200 else []

    def get_servers(self, token: str | None = None) -> dict[str, Any]:
        res = self._v4_request(
            "/api/DpySmWIlN",
            {"f": "", "ia": "all_nodes", "xKYPfqW": int(time.time())},
            token=token,
        )
        data = res.get("data")
        if not isinstance(data, dict) or not ("premium" in data or "free" in data):
            raise ApiError("服务器列表格式异常，请稍后重试", raw=res)
        return data

    def log_connect(self, server_id: int, user_id: Any, device_id: str, token: str, ip: str = "") -> dict[str, Any]:
        res = self._v4_request(
            "/api/mQZyedKPqtxArHCH",
            {"server_id": server_id, "user_id": user_id, "device_id": device_id, "ip": ip, "pt": "android"},
            token=token,
        )
        data = res.get("data")
        if not isinstance(data, dict):
            raise ApiError("连接授权响应异常，请稍后重试", raw=res)
        return data

    def download_config(self, server_id: int, token: str, type_: str = "") -> str:
        res = self._v4_request("/api/RXuYxWOTBrVEIgWL", {"id": int(server_id), "type": type_}, token=token)
        data = res.get("data")
        if isinstance(data, str):
            config = data
        else:
            raise ApiError("线路配置响应异常，请稍后重试", raw=res)
        config = config.strip()
        if config.startswith("{") or config.startswith("["):
            try:
                j = json.loads(config)
                if isinstance(j, dict) and isinstance(j.get("data"), str):
                    config = j["data"]
                elif isinstance(j, dict):
                    raise ApiError(_message_for_code(j), code=j.get("code"), raw=j)
            except ApiError:
                raise
            except Exception:
                pass
        if not config or "remote" not in config:
            raise ApiError("获取到的线路配置无效，请切换节点重试")
        return config

    def send_verify(self, email: str, send_type: str, token: str | None = None) -> None:
        res = self._request_json(
            "POST", "/api/v1/sendVerify", {"email": email, "send_type": send_type}, token=token
        )
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)

    def reset_password(self, email: str, verifycode: str, new_password: str) -> None:
        res = self._request_json(
            "POST",
            "/api/v1/reset",
            {"email": email, "verifycode": verifycode, "new_password": new_password},
        )
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)

    def change_password(self, user_id: Any, old_password: str, new_password: str, token: str) -> None:
        res = self._request_json(
            "POST",
            "/api/v1/change",
            {"user_id": user_id, "password": old_password, "new_password": new_password},
            token=token,
        )
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)

    def bind_email(self, email: str, code: str, token: str) -> None:
        res = self._request_json("POST", "/api/v1/regEmail", {"code": code, "email": email}, token=token)
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)

    def get_orders(self, token: str) -> list[dict[str, Any]]:
        res = self._request_json("POST", "/api/v1/order/all", {}, token=token)
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        data = res.get("data")
        return data if isinstance(data, list) else []

    def create_order(self, token: str, user_id: Any, device_id: str, service_id: int, order_type: int) -> dict[str, Any]:
        payload = {
            "device": device_id,
            "user_id": user_id,
            "type": str(order_type),
            "service_id": int(service_id),
            "channel": CHANNEL,
        }
        res = self._request_json("POST", "/api/v1/order/create", payload, token=token)
        if res.get("code") != 200:
            raise ApiError(_message_for_code(res), code=res.get("code"), raw=res)
        data = res.get("data")
        if isinstance(data, list):
            data = data[0] if data else {}
        if not isinstance(data, dict) or not data:
            raise ApiError("创建订单失败，请稍后重试", raw=res)
        return data
