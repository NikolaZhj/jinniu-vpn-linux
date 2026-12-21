#!/usr/bin/env bash
# 构建 Linux ARM64 .deb 安装包（无需预先安装 dpkg-dev）
# 用法：./packaging/build_deb.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

APP_VERSION="$(sed -n 's/^APP_VERSION = "\([^"]*\)"/\1/p' jinniu_app/constants.py)"
APP_VERSION="${APP_VERSION:-1.0.1}"
PKG="jinniu-vpn"
ARCH="arm64"
DEB_VERSION="${DEB_VERSION:-$APP_VERSION}"
BUILD_ROOT="$ROOT/build/deb/${PKG}_${DEB_VERSION}_${ARCH}"
OUT_DIR="$ROOT/dist"
OUT_FILE="$OUT_DIR/${PKG}_${DEB_VERSION}_${ARCH}.deb"

command -v dpkg-deb >/dev/null 2>&1 || { echo "错误：需要 dpkg-deb（sudo apt-get install -y dpkg）" >&2; exit 1; }

rm -rf "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT/DEBIAN" "$OUT_DIR"

# /opt/jinniu-vpn：应用本体（源码 + 资产）
APP_DST="$BUILD_ROOT/opt/jinniu-vpn"
install -d -m 0755 "$APP_DST"
cp -a jinniu_app assets resources run.sh README.md "$APP_DST/"
find "$APP_DST" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$APP_DST" -type f -name '*.pyc' -delete
chmod 0755 "$APP_DST/run.sh"
find "$APP_DST" -type f -exec chmod 0644 {} +
chmod 0755 "$APP_DST/run.sh" "$APP_DST/jinniu_app/helper/jinniu-helper"

# helper 与图标（沿用 install.sh 的路径，保证与开发模式/旧版安装兼容）
LIB_DIR="$BUILD_ROOT/usr/local/lib/jinniu"
install -d -m 0755 "$LIB_DIR"
install -m 0755 jinniu_app/helper/jinniu-helper "$LIB_DIR/jinniu-helper"
install -m 0644 resources/icon.png "$LIB_DIR/icon.png"

# 启动器
install -d -m 0755 "$BUILD_ROOT/usr/local/bin"
cat > "$BUILD_ROOT/usr/local/bin/jinniu-vpn" <<'LAUNCHER'
#!/bin/sh
# 金牛加速器启动器（由 jinniu-vpn .deb 提供）
exec /opt/jinniu-vpn/run.sh "$@"
LAUNCHER
chmod 0755 "$BUILD_ROOT/usr/local/bin/jinniu-vpn"

# 桌面入口
install -d -m 0755 "$BUILD_ROOT/usr/share/applications"
cat > "$BUILD_ROOT/usr/share/applications/jinniu-vpn.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Version=1.0
Name=金牛加速器
Name[en]=Jinniu VPN
GenericName=VPN 客户端
GenericName[en]=VPN Client
Comment=一键连接金牛加速器 VPN
Comment[en]=One-click Jinniu VPN client
Exec=/usr/local/bin/jinniu-vpn
Icon=/usr/local/lib/jinniu/icon.png
Terminal=false
Categories=Network;
StartupNotify=true
DESKTOP
chmod 0644 "$BUILD_ROOT/usr/share/applications/jinniu-vpn.desktop"

# sudoers 免密规则（仅允许 start/stop/status 由 helper 内部校验）
install -d -m 0755 "$BUILD_ROOT/etc/sudoers.d"
cat > "$BUILD_ROOT/etc/sudoers.d/jinniu-helper" <<'SUDOERS'
# 金牛加速器 VPN helper 免密规则（由 jinniu-vpn .deb 管理，请勿手工修改）
# 允许通过 sudo -n 调用受控 helper；helper 内部校验命令与 OpenVPN 配置。
ALL ALL=(root) NOPASSWD: /usr/local/lib/jinniu/jinniu-helper
SUDOERS
chmod 0440 "$BUILD_ROOT/etc/sudoers.d/jinniu-helper"

# 文档
DOC_DIR="$BUILD_ROOT/usr/share/doc/$PKG"
install -d -m 0755 "$DOC_DIR"
install -m 0644 README.md "$DOC_DIR/README.md"
cat > "$DOC_DIR/copyright" <<'COPYRIGHT'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: jinniu-vpn
Comment: Unofficial Linux ARM64 desktop port of the Jinniu VPN Android client.
Files: *
Copyright: 2026 Jinniu VPN Linux port contributors
License: No license declared
 The port source code is provided as-is for personal use with an existing
 Jinniu VPN subscription. Original brand assets, protocol and services
 belong to their respective owners. This package is not affiliated with
 or endorsed by the original service provider.
COPYRIGHT

# 维护脚本
cat > "$BUILD_ROOT/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
set -e
if [ -f /etc/sudoers.d/jinniu-helper ]; then
    chown root:root /etc/sudoers.d/jinniu-helper
    chmod 0440 /etc/sudoers.d/jinniu-helper
    if command -v visudo >/dev/null 2>&1; then
        if ! visudo -cf /etc/sudoers.d/jinniu-helper >/dev/null 2>&1; then
            echo "警告：/etc/sudoers.d/jinniu-helper 校验失败，请检查该文件" >&2
        fi
    fi
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
exit 0
POSTINST

cat > "$BUILD_ROOT/DEBIAN/prerm" <<'PRERM'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "deconfigure" ]; then
    if [ -x /usr/local/lib/jinniu/jinniu-helper ]; then
        /usr/local/lib/jinniu/jinniu-helper stop >/dev/null 2>&1 || true
    fi
fi
exit 0
PRERM

cat > "$BUILD_ROOT/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
case "$1" in
    remove|purge)
        rm -rf /run/jinniu-vpn /run/jinniu-vpn.cancel /run/jinniu-vpn.lock 2>/dev/null || true
        ;;
esac
if [ "$1" = "purge" ]; then
    rm -f /etc/sudoers.d/jinniu-helper
fi
exit 0
POSTRM
chmod 0755 "$BUILD_ROOT/DEBIAN/postinst" "$BUILD_ROOT/DEBIAN/prerm" "$BUILD_ROOT/DEBIAN/postrm"

# 统一规范权限（目录 0755、文件 0644，再恢复可执行/敏感文件权限）
find "$BUILD_ROOT" -type d -exec chmod 0755 {} +
find "$BUILD_ROOT" -type f -exec chmod 0644 {} +
chmod 0755 "$APP_DST/run.sh" "$APP_DST/jinniu_app/helper/jinniu-helper" \
    "$LIB_DIR/jinniu-helper" "$BUILD_ROOT/usr/local/bin/jinniu-vpn" \
    "$BUILD_ROOT/DEBIAN/postinst" "$BUILD_ROOT/DEBIAN/prerm" "$BUILD_ROOT/DEBIAN/postrm"
chmod 0440 "$BUILD_ROOT/etc/sudoers.d/jinniu-helper"

INSTALLED_SIZE="$(du -sk "$BUILD_ROOT/opt" "$BUILD_ROOT/usr" "$BUILD_ROOT/etc" 2>/dev/null | awk '{s+=$1} END {print s+0}')"

cat > "$BUILD_ROOT/DEBIAN/control" <<CONTROL
Package: $PKG
Version: $DEB_VERSION
Section: net
Priority: optional
Architecture: $ARCH
Maintainer: Jinniu VPN Linux Port <jinniu-linux@localhost>
Installed-Size: $INSTALLED_SIZE
Depends: python3 (>= 3.10), python3-pyqt6, python3-cryptography, python3-qrcode, openvpn, sudo, iproute2
Recommends: desktop-file-utils
Description: 金牛加速器 Linux ARM64 桌面客户端
 Unofficial Linux ARM64 desktop port of the Jinniu VPN Android client.
 Supports VIP account login, server list, OpenVPN tunnel with automatic
 fallback, DNS/IPv6 leak protection, system tray, and order history.
 .
 This package is not affiliated with or endorsed by the original provider.
CONTROL
chmod 0644 "$BUILD_ROOT/DEBIAN/control"

rm -f "$OUT_FILE"
dpkg-deb --root-owner-group --build "$BUILD_ROOT" "$OUT_FILE" >/dev/null
( cd "$OUT_DIR" && sha256sum "$(basename "$OUT_FILE")" > "$(basename "$OUT_FILE").sha256" )

echo "已生成：$OUT_FILE"
echo "大小：$(du -h "$OUT_FILE" | cut -f1)"
cat "$OUT_FILE.sha256"
