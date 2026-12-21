#!/bin/sh
# 金牛加速器 Linux 安装脚本
# 用法：sudo ./install.sh
# 仅安装 helper、sudoers 免密规则、桌面入口与图标，不修改 DNS 或网络配置。
set -eu

DESKTOP_TMP=""
SUDOERS_TMP=""

cleanup_tmp() {
    if [ -n "${DESKTOP_TMP:-}" ]; then rm -f -- "$DESKTOP_TMP"; fi
    if [ -n "${SUDOERS_TMP:-}" ]; then rm -f -- "$SUDOERS_TMP"; fi
}
trap cleanup_tmp EXIT HUP INT TERM

die() { printf '错误：%s\n' "$*" >&2; exit 1; }
warn() { printf '警告：%s\n' "$*" >&2; }
info() { printf '==> %s\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
    die "请使用 root 运行本脚本（例如：sudo ./install.sh）"
fi

SELF=$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")
APP_DIR=$(CDPATH= cd -- "$(dirname -- "$SELF")" && pwd -P) || die "无法确定安装目录"

LIB_DIR=/usr/local/lib/jinniu
HELPER_DST="$LIB_DIR/jinniu-helper"
ICON_DST="$LIB_DIR/icon.png"
LAUNCHER=/usr/local/bin/jinniu-vpn
DESKTOP_FILE=/usr/share/applications/jinniu-vpn.desktop
SUDOERS_FILE=/etc/sudoers.d/jinniu-helper

SRC_HELPER="$APP_DIR/jinniu_app/helper/jinniu-helper"
[ -f "$SRC_HELPER" ] || die "未找到 helper 源文件：$SRC_HELPER"

PYTHON_BIN=/usr/bin/python3
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN=$(command -v python3 2>/dev/null || true)
fi
if [ -z "$PYTHON_BIN" ] || [ ! -x "$PYTHON_BIN" ]; then
    die "未找到 python3（helper 运行依赖）"
fi

VISUDO_BIN=$(command -v visudo 2>/dev/null || true)
if [ -z "$VISUDO_BIN" ] || [ ! -x "$VISUDO_BIN" ]; then
    VISUDO_BIN=/usr/sbin/visudo
fi
[ -x "$VISUDO_BIN" ] || die "未找到 visudo，无法校验 sudoers 配置"

"$PYTHON_BIN" - "$SRC_HELPER" <<'PYCHECK' || die "helper 源文件语法检查失败"
import ast
import sys

src = open(sys.argv[1], encoding="utf-8").read()
if not src.startswith("#!"):
    raise SystemExit("helper 缺少 shebang")
ast.parse(src, filename=sys.argv[1])
PYCHECK

if [ ! -f "$APP_DIR/run.sh" ]; then
    warn "未找到 $APP_DIR/run.sh，启动器安装后可能无法启动应用"
elif [ ! -x "$APP_DIR/run.sh" ]; then
    warn "$APP_DIR/run.sh 当前不可执行，请运行 chmod +x 后再启动应用"
fi
if [ ! -f "$APP_DIR/jinniu_app/__main__.py" ]; then
    warn "未找到 $APP_DIR/jinniu_app/__main__.py，请确认应用文件完整"
fi

# 已有旧版 helper 运行时先优雅停止，避免升级后遗留旧进程或旧 DNS 备份。
if [ -x "$HELPER_DST" ]; then
    info "停止旧版 VPN 连接（如存在）"
    "$HELPER_DST" stop >/dev/null 2>&1 || warn "旧版 helper 停止失败，将继续安装"
fi

info "安装 helper 与图标到 $LIB_DIR"
install -d -o root -g root -m 0755 -- "$LIB_DIR"
install -o root -g root -m 0755 -- "$SRC_HELPER" "$HELPER_DST"

ICON_SRC=""
for cand in "$APP_DIR/resources/icon.png" "$APP_DIR/assets/icons/jinniu-512.png" "$APP_DIR/assets/icons/jinniu-256.png" "$APP_DIR/assets/icons/jinniu-128.png"; do
    if [ -f "$cand" ]; then
        ICON_SRC=$cand
        break
    fi
done
if [ -n "$ICON_SRC" ]; then
    install -o root -g root -m 0644 -- "$ICON_SRC" "$ICON_DST"
else
    warn "未找到图标源文件，跳过图标安装；桌面入口图标可能无法显示"
fi

info "安装启动器 $LAUNCHER"
install -d -o root -g root -m 0755 -- /usr/local/bin
"$PYTHON_BIN" - "$APP_DIR" "$LAUNCHER" <<'PYLAUNCH' || die "写入启动器失败"
import os
import shlex
import sys
import tempfile

app_dir, launcher = sys.argv[1], sys.argv[2]
target = os.path.join(app_dir, "run.sh")
content = (
    "#!/bin/sh\n"
    "# 金牛加速器启动器（由 install.sh 生成）\n"
    "exec %s \"$@\"\n" % shlex.quote(target)
)
directory = os.path.dirname(launcher) or "."
fd, tmp = tempfile.mkstemp(prefix=".jinniu-vpn.", dir=directory)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.flush()
        os.fsync(fh.fileno())
    os.chmod(tmp, 0o755)
    os.chown(tmp, 0, 0)
    os.replace(tmp, launcher)
except BaseException:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
PYLAUNCH

info "安装桌面入口 $DESKTOP_FILE"
install -d -o root -g root -m 0755 -- /usr/share/applications
DESKTOP_TMP=$(mktemp "${TMPDIR:-/tmp}/jinniu-vpn.desktop.XXXXXX")
cat > "$DESKTOP_TMP" <<'DESKTOP'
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
chmod 0644 "$DESKTOP_TMP"
install -o root -g root -m 0644 -- "$DESKTOP_TMP" "$DESKTOP_FILE"
rm -f -- "$DESKTOP_TMP"
DESKTOP_TMP=""
if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$DESKTOP_FILE" >/dev/null 2>&1 || warn "desktop 文件校验存在警告（不影响使用）"
fi

info "配置 sudoers 免密规则 $SUDOERS_FILE"
install -d -o root -g root -m 0755 -- /etc/sudoers.d
SUDOERS_TMP=$(mktemp "/etc/sudoers.d/.jinniu-helper.XXXXXX")
cat > "$SUDOERS_TMP" <<'SUDOERS'
# 金牛加速器 VPN helper 免密规则（由 jinniu-linux/install.sh 管理，请勿手工修改）
# 允许通过 sudo -n 调用受控 helper；helper 内部校验命令与 OpenVPN 配置。
ALL ALL=(root) NOPASSWD: /usr/local/lib/jinniu/jinniu-helper
SUDOERS
chown root:root "$SUDOERS_TMP"
chmod 0440 "$SUDOERS_TMP"
if ! "$VISUDO_BIN" -cf "$SUDOERS_TMP" >/dev/null 2>&1; then
    "$VISUDO_BIN" -cf "$SUDOERS_TMP" >&2 || true
    die "sudoers 语法校验失败，已中止安装"
fi
mv -f -- "$SUDOERS_TMP" "$SUDOERS_FILE"
SUDOERS_TMP=""
chown root:root "$SUDOERS_FILE"
chmod 0440 "$SUDOERS_FILE"
if ! "$VISUDO_BIN" -c >/dev/null 2>&1; then
    warn "visudo 全量校验未通过，请检查 $SUDOERS_FILE"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi

info "安装完成"
printf '  helper : %s\n' "$HELPER_DST"
printf '  sudoers: %s\n' "$SUDOERS_FILE"
printf '  启动器 : %s\n' "$LAUNCHER"
printf '  桌面   : %s\n' "$DESKTOP_FILE"
printf '  图标   : %s\n' "$ICON_DST"
printf '\n验证：sudo -n %s status\n' "$HELPER_DST"
