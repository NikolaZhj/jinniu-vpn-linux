"""Persistent local application state (stored under ~/.config/jinniu-vpn)."""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from .constants import CACHE_DIR, CONFIG_DIR, STATE_FILE, ensure_dirs

DEFAULT_STATE: dict[str, Any] = {
    "device_id": "",
    "token": "",
    "user": None,
    "vip": {"is_member": 0, "expired_at": ""},
    "selected_server": None,
    "selected_group": "premium",
    "favorites": [],
    "language": "zh-CN",
    "last_connected_at": 0,
    "failed_nodes": {},
    "local_proxy_mode": "global",
    "auto_connect": False,
    "minimize_to_tray": True,
    "onboarded": True,
}


class StateStore:
    """Thread-safe JSON state store with 0600 permissions."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or STATE_FILE
        self._lock = threading.RLock()
        self.data: dict[str, Any] = {}
        self.load()

    def load(self) -> dict[str, Any]:
        ensure_dirs()
        with self._lock:
            data = dict(DEFAULT_STATE)
            try:
                if self.path.exists():
                    loaded = json.loads(self.path.read_text("utf-8"))
                    if isinstance(loaded, dict):
                        data.update(loaded)
            except Exception:
                pass
            if not data.get("device_id"):
                data["device_id"] = secrets.token_hex(16)
            self.data = data
            self.save()
            return self.data

    def save(self) -> None:
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), "utf-8")
                try:
                    os.chmod(tmp, 0o600)
                except OSError:
                    pass
                os.replace(tmp, self.path)
            except Exception:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self.data.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> None:
        with self._lock:
            self.data[key] = value
            if save:
                self.save()

    def update(self, values: dict[str, Any], save: bool = True) -> None:
        with self._lock:
            self.data.update(values)
            if save:
                self.save()

    @property
    def device_id(self) -> str:
        return self.get("device_id") or ""

    @property
    def token(self) -> str:
        return self.get("token") or ""

    @property
    def user(self) -> dict[str, Any] | None:
        u = self.get("user")
        return u if isinstance(u, dict) else None

    @property
    def is_logged_in(self) -> bool:
        return bool(self.token and self.user)

    def set_session(self, user: dict[str, Any], token: str) -> None:
        with self._lock:
            self.data["user"] = user
            self.data["token"] = token
            self.save()

    def clear_session(self) -> None:
        with self._lock:
            self.data["token"] = ""
            self.data["user"] = None
            self.data["vip"] = {"is_member": 0, "expired_at": ""}
            self.data["selected_server"] = None
            self.save()

    def set_vip(self, is_member: int, expired_at: str) -> None:
        with self._lock:
            self.data["vip"] = {"is_member": int(is_member or 0), "expired_at": expired_at or ""}
            self.save()

    def cached_json(self, name: str) -> Any:
        p = CACHE_DIR / name
        try:
            if p.exists():
                return json.loads(p.read_text("utf-8"))
        except Exception:
            pass
        return None

    def cache_json(self, name: str, value: Any) -> None:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            (CACHE_DIR / name).write_text(json.dumps(value, ensure_ascii=False), "utf-8")
        except Exception:
            pass

    def clear_cache(self) -> None:
        try:
            for p in CACHE_DIR.glob("*"):
                if p.is_file():
                    p.unlink()
        except Exception:
            pass
