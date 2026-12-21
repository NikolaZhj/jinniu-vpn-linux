"""Application-wide constants, palette, and paths."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "金牛加速器"
APP_NAME_EN = "Jinniu VPN"
APP_VERSION = "1.0.1"
APP_CHANNEL = "linux-arm64"

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
FLAGS_DIR = ASSETS_DIR / "flags"
ICONS_DIR = ASSETS_DIR / "icons"
RESOURCES_DIR = ROOT_DIR / "resources"

CONFIG_DIR = Path(os.environ.get("JINNIU_CONFIG_DIR", str(Path.home() / ".config" / "jinniu-vpn")))
STATE_FILE = CONFIG_DIR / "state.json"
CACHE_DIR = CONFIG_DIR / "cache"
LOG_DIR = CONFIG_DIR / "logs"

# The APK rotates between three equivalent API domains; we do the same.
API_HOSTS = ["xug140e.com", "xxl3v3h.com", "47klqbi.com"]
USER_AGENT = "Dio/5.4.0 (Dart/3.0)"
CHANNEL = "13259"
DECRYPT_INFO = b"ip-list-CGCLXZVSTmXyBOcNTv"
SERVER_PUBLIC_KEY_B64 = "MGzV6mxirek1gJABbzQoZZvD6latFcTRcYwTCafxGjk="
RESPONSE_KEY = b"d1vv7bh0mac44vwer1ey827w5du7krdk"

HELPER_PATH = Path("/usr/local/lib/jinniu/jinniu-helper")
OPENVPN_DNS = ["8.8.8.8", "4.4.4.4"]

# ---------------------------------------------------------------------------
# Palette (matched to the Android app's theme)
# ---------------------------------------------------------------------------
BG = "#0E1116"
BG_DEEP = "#090B0F"
SIDEBAR = "#12151B"
CARD = "#1C1F26"
CARD_HOVER = "#232833"
CARD_SOFT = "#161A21"
BORDER = "#2A303C"
BORDER_SOFT = "#222731"
TEXT = "#F4F6FA"
TEXT_SOFT = "#C6CCDA"
TEXT_MUTED = "#8B93A7"
TEXT_DIM = "#5D6273"
ACCENT = "#00B7EE"
ACCENT_LIGHT = "#39D2FF"
ACCENT_DARK = "#0093C4"
ACCENT_SOFT = "#0D3442"
SUCCESS = "#23D18B"
WARNING = "#F5B942"
DANGER = "#FF5C6C"
GOLD = "#F5C451"
GOLD_LIGHT = "#FFE7A3"
GOLD_DARK = "#B8862B"

FONT_FAMILY = '"Noto Sans CJK SC", "Noto Sans", "DejaVu Sans", sans-serif'
FONT_DISPLAY = '"Noto Sans CJK SC", "Noto Sans", "DejaVu Sans", sans-serif'

# ---------------------------------------------------------------------------
# Countries / regions (code -> (Chinese name, English name))
# ---------------------------------------------------------------------------
COUNTRIES: dict[str, tuple[str, str]] = {
    "au": ("澳大利亚", "Australia"),
    "br": ("巴西", "Brazil"),
    "ca": ("加拿大", "Canada"),
    "de": ("德国", "Germany"),
    "eg": ("埃及", "Egypt"),
    "fr": ("法国", "France"),
    "gb": ("英国", "United Kingdom"),
    "hk": ("香港", "Hong Kong"),
    "jp": ("日本", "Japan"),
    "kh": ("柬埔寨", "Cambodia"),
    "kr": ("韩国", "South Korea"),
    "pl": ("波兰", "Poland"),
    "ru": ("俄罗斯", "Russia"),
    "sg": ("新加坡", "Singapore"),
    "th": ("泰国", "Thailand"),
    "us": ("美国", "United States"),
}


def country_name(code: str) -> str:
    code = (code or "").lower()
    return COUNTRIES.get(code, (code.upper() or "未知", code.upper()))[0]


# Payment channels shown on the VIP page (order matches the app's payment list).
PAY_METHODS = [
    {
        "key": "alipay",
        "name": "支付宝",
        "desc": "人民币支付",
        "icon": "pay_zfb.png",
        "svg": "zfb.svg",
        "menu": "bank_menu",
        "switch": "alipay",
        "currency": "¥",
        "order_type": 6,
    },
    {
        "key": "wx_pay",
        "name": "微信支付",
        "desc": "人民币支付",
        "icon": "pay_wx_pay.png",
        "svg": "wx_pay.svg",
        "menu": "bank_menu",
        "switch": "wx_pay",
        "currency": "¥",
        "order_type": 7,
    },
    {
        "key": "usdt",
        "name": "USDT",
        "desc": "TRC20 网络",
        "icon": "pay_usdt-trc20.png",
        "svg": "usdt-trc20.svg",
        "menu": "usdt_menu",
        "switch": "usdt_pay",
        "currency": "$",
        "order_type": 8,
    },
]

# /api/v1/order/all returns the payment-channel ``order_type`` value used at creation time.
ORDER_CHANNEL_LABELS = {
    "3": "微信支付",
    "4": "USDT",
    "5": "支付宝",
    "6": "支付宝",
    "7": "微信支付",
    "8": "USDT",
    "9": "在线支付",
    "10": "在线支付",
}

ORDER_STATUS_LABELS = {
    0: ("待支付", WARNING),
    1: ("已支付", SUCCESS),
    2: ("已取消", TEXT_MUTED),
    3: ("已过期", TEXT_MUTED),
}

# Order type ("order_type" from /order/all) -> human label.
ORDER_TYPE_LABELS = {
    "1": "30 天套餐", "2": "90 天套餐", "3": "365 天套餐",
    "4": "30 天套餐", "5": "90 天套餐", "6": "365 天套餐",
    "7": "30 天套餐", "8": "90 天套餐", "9": "365 天套餐",
    "10": "30 天套餐", "11": "90 天套餐", "12": "365 天套餐",
    "13": "30 天套餐", "14": "90 天套餐", "15": "365 天套餐",
    "16": "30 天套餐", "17": "90 天套餐", "18": "365 天套餐",
}

# Friendly labels for known API codes.
API_CODE_MESSAGES = {
    -2: "用户名/邮箱或密码错误",
    -4: "该邮箱未注册",
    -15: "验证码错误或已过期",
    -16: "用户名格式不正确（至少 4 位字母或数字）",
    400: "请求参数异常",
    401: "登录已过期，请重新登录",
    404: "请求的资源不存在",
    480: "该用户名已被注册",
    488: "订单服务繁忙，请稍后重试",
    410: "请求过于频繁，请稍后再试",
}


def asset_path(rel: str) -> str:
    """Return an absolute asset path, falling back to the images directory."""
    for base in (ASSETS_DIR, IMAGES_DIR, FLAGS_DIR, ICONS_DIR):
        p = base / rel
        if p.exists():
            return str(p)
    return str(ASSETS_DIR / rel)


def flag_path(code: str) -> str:
    code = (code or "").lower()
    p = FLAGS_DIR / f"ic_flag_{code}.png"
    if p.exists():
        return str(p)
    fallback = FLAGS_DIR / "ic_flag_us.png"
    return str(fallback) if fallback.exists() else ""


def ensure_dirs() -> None:
    for d in (CONFIG_DIR, CACHE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass
