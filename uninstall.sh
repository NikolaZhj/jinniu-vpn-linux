#!/bin/sh
# 金牛加速器 Linux 卸载脚本
# 用法：sudo ./uninstall.sh
# 停止 VPN、恢复 /etc/resolv.conf（如存在备份），并移除 helper、sudoers、启动器、图标与桌面入口。
set -eu

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
warn() { printf '警告：%s\n' "$*" >&2; }
info() { printf '==> %s\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
    die "请使用 root 运行本脚本（例如：sudo ./uninstall.sh）"
fi

LIB_DIR=/usr/local/lib/jinniu
HELPER_DST="$LIB_DIR/jinniu-helper"
ICON_DST="$LIB_DIR/icon.png"
LAUNCHER=/usr/local/bin/jinniu-vpn
DESKTOP_FILE=/usr/share/applications/jinniu-vpn.desktop
SUDOERS_FILE=/etc/sudoers.d/jinniu-helper
RUN_DIR=/run/jinniu-vpn
LOCK_FILE=/run/jinniu-vpn.lock
CANCEL_FILE=/run/jinniu-vpn.cancel

# 1) 优先调用已安装 helper 走正常停止流程（停 watchdog/openvpn、恢复 DNS、清理运行目录）
if [ -x "$HELPER_DST" ]; then
    info "停止 VPN 连接并恢复 DNS"
    if ! "$HELPER_DST" stop >/dev/null 2>&1; then
        warn "helper stop 未成功，将执行兜底清理"
    fi
fi

# 2) 兜底：清理可能残留的 watchdog 与 openvpn 进程（仅匹配本 helper 管理的实例）
if command -v pkill >/dev/null 2>&1; then
    pkill -TERM -f '/usr/local/lib/jinniu/jinniu-helper _watchdog' >/dev/null 2>&1 || true
    sleep 0.3
    pkill -TERM -f 'openvpn.*/run/jinniu-vpn/current[.]ovpn' >/dev/null 2>&1 || true
    sleep 0.6
    pkill -KILL -f '/usr/local/lib/jinniu/jinniu-helper _watchdog' >/dev/null 2>&1 || true
    pkill -KILL -f 'openvpn.*/run/jinniu-vpn/current[.]ovpn' >/dev/null 2>&1 || true
fi

# 3) 若 DNS 备份仍存在，说明正常流程未完成恢复，直接写回备份内容（保留 /etc/resolv.conf 符号链接）
if [ -f "$RUN_DIR/resolv.conf.bak" ]; then
    info "从备份恢复 /etc/resolv.conf"
    if [ -f /etc/resolv.conf ] || [ -L /etc/resolv.conf ]; then
        cat "$RUN_DIR/resolv.conf.bak" > /etc/resolv.conf || warn "恢复 /etc/resolv.conf 失败，请手动检查 DNS 设置"
    else
        warn "/etc/resolv.conf 不是普通文件，跳过 DNS 恢复"
    fi
fi

info "移除 helper、sudoers、启动器、图标与桌面入口"
rm -f -- "$SUDOERS_FILE" "$LAUNCHER" "$DESKTOP_FILE" "$ICON_DST" "$HELPER_DST"
rm -rf -- "$RUN_DIR"
rm -f -- "$LOCK_FILE" "$CANCEL_FILE"

if [ -d "$LIB_DIR" ]; then
    rmdir -- "$LIB_DIR" 2>/dev/null || warn "$LIB_DIR 非空，已保留目录"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi

if [ -e /etc/sudoers.d/jinniu-helper ]; then
    die "无法删除 $SUDOERS_FILE"
fi

info "卸载完成"
RESOLV_NOW=$(grep -m1 '^[[:space:]]*nameserver' /etc/resolv.conf 2>/dev/null || true)
printf '  当前 DNS: %s\n' "${RESOLV_NOW:-(未读取到 nameserver)}"
printf '  已移除   : %s, %s, %s, %s, %s, %s\n' "$HELPER_DST" "$ICON_DST" "$LAUNCHER" "$DESKTOP_FILE" "$SUDOERS_FILE" "$RUN_DIR"
