# 金牛加速器 · Linux ARM64 / Windows x64 移植版

> 将 Android 应用「金牛加速器」（`com.jinniu.accelerator.sfds14`，v1.0.1）移植为 Linux ARM64 与 Windows x64 桌面客户端。
> 使用原版金牛加速器 VIP 账号登录，直连官方 API 获取线路与 OpenVPN 配置，通过 OpenVPN 建立加密隧道。
>
> 源码仓库：<https://github.com/NikolaZhj/jinniu-vpn-linux> · 安装包下载：[Releases v1.0.1](https://github.com/NikolaZhj/jinniu-vpn-linux/releases/tag/v1.0.1)
>
> Linux ARM64：`jinniu-vpn_1.0.1_arm64.deb`（或源码安装） · Windows x64：`jinniu-vpn_1.0.1_windows_x64.exe`（单文件免安装）

![首页](docs/screenshots/home.png)

| 登录 | 线路专区 | 已连接 |
| --- | --- | --- |
| ![登录](docs/screenshots/login.png) | ![线路专区](docs/screenshots/servers.png) | ![已连接](docs/screenshots/connected.png) |
| **会员中心** | **个人中心** | **购买记录** |
| ![会员中心](docs/screenshots/vip.png) | ![个人中心](docs/screenshots/profile.png) | ![购买记录](docs/screenshots/orders.png) |
| **支付宝支付** | **USDT 支付** | **注册 / 找回密码** |
| ![支付宝支付](docs/screenshots/payment_alipay.png) | ![USDT 支付](docs/screenshots/payment_usdt.png) | ![注册](docs/screenshots/register.png) |

![托盘图标状态](docs/screenshots/tray_icons.png)

（截图使用 demo 演示数据渲染，不代表真实账号信息。）

## 功能

- **账号体系**：用户名 / 邮箱登录、注册、忘记密码、修改密码、安全邮箱绑定、退出登录；自动保存登录态（JWT）。
- **线路专区**：实时读取官方线路列表（极速线路 / 免费线路），按国家/地区筛选，支持卡片或按钮一键切换节点；首页展示快速线路。节点按 uid 升序稳定编号（同一节点在每次刷新后名称不变，如 10342 始终为「日本 01」）。
- **一键连接**：官方接口校验会员状态与连接额度 → 下载并解密 OpenVPN 配置 → root helper 启动 OpenVPN → 数据面连通性探测；支持连接、取消、断开、切换节点；显示远程地址、隧道 IP、连接计时与连接状态。
- **故障线路自动回退与看门狗**：连接后自动探测隧道是否真正可转发数据（TCP 1.1.1.1:443、8.8.8.8:53 与直连 UDP DNS 查询）；若节点能握手但无法上网，自动断开该节点并尝试同国家/其他备用节点（最多 3 个，45 秒预算），失败节点记录 15 分钟；已连接期间每 12 秒探测一次，连续 2 次失败自动断开并恢复系统 DNS 与路由，避免「显示已连接但整机断网」。
- **DNS 与 IPv6 防泄漏**：连接期间将 `/etc/resolv.conf` 内容设为 `8.8.8.8` / `4.4.4.4`（保留原符号链接），并添加 `blackhole default` IPv6 路由，防止 IPv6 流量绕过隧道导致 `chatgpt.com` 等站点连接重置；断开、退出应用或 OpenVPN 异常退出时自动恢复 DNS 与 IPv6 路由。
- **会员中心**：实时读取服务端套餐与价格（30 / 90 / 365 天，支持支付宝、微信支付、USDT-TRC20），下单、二维码 / 链接支付、核对到账、购买记录。
- **个人中心**：账号资料、安全邮箱、修改密码、购买记录、在线客服 / 客服邮箱 / 官网、关于我们、用户协议、隐私政策、清除缓存、退出登录。
- **桌面界面**：PyQt6 深色主题，支持 X11 与 Wayland；复用原版 logo、背景图、国旗、支付图标；中文界面。
- **系统托盘（Steam++ 风格）**：关闭窗口默认最小化到托盘并保持 VPN 连接；托盘图标带状态角标与提示文本，左键恢复主界面，右键菜单可查看状态、一键连接/取消/断开、跳转各页面、切换「关闭窗口时最小化到托盘」、退出应用。
- **跨平台**：Linux ARM64 使用系统 OpenVPN + 受限 root helper；Windows x64 使用原生 OpenVPN 后端（单文件 `.exe` 内置 OpenVPN 2.6.22 与 TAP-Windows6 驱动，首次连接自动安装），两端共用同一套界面、账号、线路与支付逻辑。

## 环境要求

### Linux ARM64

- Linux ARM64（aarch64）桌面环境，X11 或 Wayland（已在 KDE Plasma Wayland 与 xcb 验证）
- Python 3.10+（实测 Python 3.14）
- PyQt6（实测 6.10.2）、cryptography（实测 46.0.5）、qrcode（可选，实测 8.2）
- OpenVPN 2.5+（实测 2.7.0，需带 LZO 支持），`/dev/net/tun` 可用
- `sudo`（仅安装时使用一次，安装后连接/断开由受限 helper 免密完成）

### Windows x64

- Windows 10 / 11 x64 桌面环境（已在 GitHub Actions `windows-latest` 构建并实测）
- 无需安装 Python、PyQt6 或 OpenVPN：单文件 `.exe` 已内置全部依赖与 OpenVPN 2.6.22 安装包
- 需要管理员权限（UAC）：用于首次连接时安装 OpenVPN / TAP-Windows6 驱动、创建虚拟网卡与配置路由/防火墙规则
- 需能访问官方 API 域名（Cloudflare）

### Linux 依赖安装

Debian / Ubuntu（含 Kylin、UOS 等同类发行版）：

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-pyqt6 python3-cryptography python3-qrcode openvpn
```

其他发行版：用系统包管理器安装 OpenVPN，并用 pip 安装 `PyQt6 cryptography qrcode`。

> 客户端通过 HTTPS 直连官方 API 域名（Cloudflare），无需系统代理；离线或域名不可达时无法登录/刷新线路。

## 安装

### 方式 A：源码安装（开发 / 自定义目录）

```bash
cd jinniu-linux
sudo ./install.sh
```

`install.sh` 会完成以下操作（不修改系统 DNS/路由，也不会自动启动 VPN）：

1. 安装 root 提权助手：`/usr/local/lib/jinniu/jinniu-helper`（root:root 0755）与应用图标 `/usr/local/lib/jinniu/icon.png`。
2. 生成启动器 `/usr/local/bin/jinniu-vpn`（指向当前项目目录的 `run.sh`）与桌面入口 `/usr/share/applications/jinniu-vpn.desktop`。
3. 写入 `/etc/sudoers.d/jinniu-helper`：仅允许免密运行 `jinniu-helper` 的 `start` / `stop` / `status`，并用 `visudo -c` 校验通过。

安装后可通过以下任一方式启动：

- 应用菜单搜索「金牛加速器」或「Jinniu VPN」
- 终端执行 `jinniu-vpn`
- 进入项目目录执行 `./run.sh`（开发方式：`python3 -m jinniu_app`）

> `install.sh` 会记录项目目录的绝对路径；如果移动了 `jinniu-linux/` 目录，请重新执行 `sudo ./install.sh`。

### 方式 B：.deb 安装包（Debian / Ubuntu ARM64）

从 [Releases](https://github.com/NikolaZhj/jinniu-vpn-linux/releases/tag/v1.0.1) 下载 `jinniu-vpn_1.0.1_arm64.deb`（及 `.sha256`），或使用 `dist/` 中的构建产物；也可在源码目录本地构建：

```bash
./packaging/build_deb.sh              # 需要 dpkg-deb；输出 dist/jinniu-vpn_1.0.1_arm64.deb
sudo apt-get install -y ./dist/jinniu-vpn_1.0.1_arm64.deb
# 或：sudo dpkg -i jinniu-vpn_1.0.1_arm64.deb && sudo apt-get -f install
```

- 安装位置：应用本体 `/opt/jinniu-vpn/`；helper 与图标 `/usr/local/lib/jinniu/`；启动器 `/usr/local/bin/jinniu-vpn`；桌面入口 `/usr/share/applications/jinniu-vpn.desktop`；sudoers `/etc/sudoers.d/jinniu-helper`；文档 `/usr/share/doc/jinniu-vpn/`。
- 依赖：`python3 (>= 3.10)`、`python3-pyqt6`、`python3-cryptography`、`python3-qrcode`、`openvpn`、`sudo`、`iproute2`（由 apt 自动补齐）。
- 卸载：`sudo apt-get remove jinniu-vpn`（卸载前会先断开正在运行的 VPN 并恢复 DNS 与 IPv6 路由）；`sudo apt-get purge jinniu-vpn` 额外清理 sudoers 与运行目录；`~/.config/jinniu-vpn/` 用户配置会保留，可手工删除。
- `.deb` 与源码安装共用 helper、图标、启动器、桌面入口和 sudoers 路径；安装后重新启动应用即可使用 `/opt/jinniu-vpn/` 下的版本，移动源码目录不影响 `.deb` 版本。

### 方式 C：Windows x64 单文件 .exe

从 [Releases](https://github.com/NikolaZhj/jinniu-vpn-linux/releases/tag/v1.0.1) 下载 `jinniu-vpn_1.0.1_windows_x64.exe`（及 `.sha256`），双击运行。当前 Release 的 SHA256 为 `9761c8212ca6f7fbf9f0dde99cd394ab7889c86c8431906a37deb6fb547e7ba9`，可在 PowerShell 中用 `Get-FileHash .\jinniu-vpn_1.0.1_windows_x64.exe -Algorithm SHA256` 校验。

1. 首次运行会弹出 UAC 提示（程序清单已请求管理员权限），请选择「是」；若未自动提权，也可右键「以管理员身份运行」。
2. 首次点击连接时，客户端会自动静默安装内置的 OpenVPN 2.6.22（含 TAP-Windows6 驱动），约 20–60 秒，仅需一次；无需手动安装 OpenVPN。
3. 用 VIP 账号登录（用户名或邮箱 + 密码）→ 选择线路 → 一键连接；连接成功后系统托盘出现带状态角标的金牛图标，关闭主窗口默认最小化到托盘并保持连接。
4. 退出应用请使用托盘右键菜单「退出金牛加速器」（或取消「关闭窗口时最小化到托盘」后关闭窗口），退出时会自动断开 VPN 并清理防火墙规则。

- 单文件免安装：无需 Python 或其他依赖；运行数据在 `%APPDATA%\jinniu-vpn\`（`state.json` 保存登录态与选中线路；`run\` 为临时 OpenVPN 配置、凭据与日志，断开即清理）。
- 未做代码签名，Windows SmartScreen 可能提示「Windows 已保护你的电脑」：点击「更多信息」→「仍要运行」。
- 卸载：退出应用后删除 `.exe` 与 `%APPDATA%\jinniu-vpn\`；如需彻底移除 OpenVPN/TAP 驱动，可在「设置 → 应用」中卸载 OpenVPN。
- CI / 本地构建：在 GitHub Actions 手动运行 `Build Windows x64`（workflow_dispatch）或推送 `v*` 标签自动触发；工作流会下载并校验 OpenVPN MSI、用 PyInstaller 打包、执行自检与真实 VIP 端到端测试，再上传 `.exe` 与 `.sha256` 到 Release。本地构建需 Windows x64 + Python 3.12：`pip install -r packaging/windows/requirements-build.txt`，把 `OpenVPN-2.6.22-I001-amd64.msi` 放到 `packaging/windows/`，再执行 `pyinstaller packaging/windows/jinniu-vpn.spec --noconfirm --distpath dist/windows --workpath build/windows`。

## 使用说明

1. **登录**：输入金牛加速器 VIP 账号（用户名或邮箱）与密码；可切换注册、忘记密码。登录即表示同意《用户服务协议》与《隐私政策》。
2. **首页**：查看当前线路、VIP 会员状态与到期时间；点击中央电源按钮一键连接；连接中再次点击可取消；已连接时点击断开；右上角「续费 VIP」进入会员中心，「切换线路」跳转线路专区。
3. **线路专区**：切换「极速线路 / 免费线路」页签，按国家筛选；点击节点卡片或「连接」按钮切换并连接。
4. **会员中心**：选择套餐与支付方式后点击「立即购买」；支付宝/微信弹窗展示二维码与支付链接，USDT 展示 TRC20 地址与二维码；支付完成后点击「我已完成支付」核对到账；「购买记录」查看历史订单。
5. **个人中心**：查看账号信息、换绑安全邮箱、修改密码、购买记录、联系客服、查看关于/协议、清除本地缓存、退出登录。
6. 关闭主窗口默认最小化到系统托盘并保持 VPN 连接；如需退出，请使用托盘右键菜单「退出金牛加速器」或取消勾选「关闭窗口时最小化到托盘」后再关闭窗口（退出时会自动断开 VPN 并恢复系统 DNS、IPv6 路由）。退出登录后主窗口隐藏，仅显示登录窗；托盘可用时关闭登录窗会驻留托盘，点击托盘可重新打开登录窗。
7. 连接某个线路后若提示「原线路无响应，已自动切换至 …」，说明所选节点数据面不可用，客户端已自动换线；若提示「当前线路无响应，已自动断开并恢复网络」，说明连接期间线路失效，客户端已安全断开并恢复上网，请改选其他节点。

### 系统托盘（Steam++ 风格）

应用启动后会常驻系统托盘（已在 KDE Plasma Wayland 的 StatusNotifierItem 环境验证）：

- 关闭主窗口默认隐藏到托盘而不是退出，VPN 连接保持不断开；已连接时托盘提示同步显示节点与计时。
- 托盘图标叠加状态角标：未连接（原图标）、连接中（黄色圆点）、已连接（绿色圆点）；悬停 tooltip 显示状态、当前节点与连接时长。
- 左键单击/双击托盘图标：显示并激活主界面（未登录时唤起登录窗）。
- 右键菜单：显示主界面、状态行（未连接 / 连接中 / 已连接 · 节点 · 计时）、一键连接 / 取消连接 / 断开连接、线路专区、会员中心、个人中心、关闭窗口时最小化到托盘（可勾选，偏好持久化）、退出金牛加速器。
- 托盘菜单「线路专区 / 会员中心 / 个人中心」会直接打开主窗口并切换到对应页面；隐藏状态下点击「一键连接」会按当前选中节点连接。
- 托盘不可用（部分精简桌面环境或没有 StatusNotifier 宿主）时，关闭窗口按原行为退出，不影响正常使用。
- 退出应用（托盘菜单「退出金牛加速器」、取消最小化后关闭窗口、或系统会话结束）会自动断开 VPN 并恢复系统 DNS 与 IPv6 路由。

### 线路健康检测与自动回退

- 每次连接在 OpenVPN 隧道建立后执行 2.8 秒数据面探测：并行测试 TCP 到 `1.1.1.1:443`、TCP 到 `8.8.8.8:53` 及向 `8.8.8.8:53` 发送原始 UDP DNS 查询；任一成功才判定连接可用。探测不依赖系统 DNS，避免被失效隧道卡死。
- 若所选节点握手成功但探测失败：立即停止 OpenVPN、恢复 DNS，将其加入 `failed_nodes`（15 分钟内优先跳过），并按「同国家极速线路 → 其他极速线路（免费线路先尝试同国家/其他免费线路，VIP 用户再尝试同国家极速线路）」顺序最多尝试 3 个备用节点。
- 全部尝试失败时报错「所选线路及备用线路均无响应（已尝试 N 条）」，并保持系统网络与 DNS 处于未连接状态。
- 已连接期间每 12 秒做一次数据面探测，连续 2 次失败视为线路失效：自动断开、停止 OpenVPN、恢复 `/etc/resolv.conf` 与路由，并弹出提示。

### IPv6 防泄漏（ChatGPT 等站点连接重置修复）

OpenVPN 服务端只推送 IPv4 路由，而本机若存在 IPv6 默认路由（如 `default via fe80::1 dev eth0`），浏览器访问同时带 AAAA 记录的站点（如 `chatgpt.com`）时会优先尝试 IPv6 直连，绕过隧道后被重置或超时，表现为 `ERR_CONNECTION_RESET`。客户端在连接成功后自动执行 `ip -6 route add blackhole default metric 1`，让 IPv6 连接快速失败并回退到 IPv4 隧道；断开、退出应用、OpenVPN 异常退出或 watchdog 兜底清理时都会移除该 blackhole 路由并恢复原始 IPv6 默认路由。若本机原本没有 IPv6 默认路由或已有 blackhole 路由，helper 会跳过，不重复添加。

## 连接与提权机制（root helper）

普通用户进程不会直接运行 OpenVPN，提权面被限制在一个只做 VPN 启停的 helper 上：

```text
UI (Gold) ──sudo -n──▶ /usr/local/lib/jinniu/jinniu-helper start  (stdin: JSON)
                         ├─ 校验/清洗 ovpn 配置（白名单内联块 + 危险指令黑名单）
                         ├─ 写入 /run/jinniu-vpn/（0700 root，文件 0600）
                         ├─ 启动 openvpn --daemon，等待 Initialization Sequence Completed（≤25s）
                         ├─ 备份 /etc/resolv.conf 内容并写入 8.8.8.8 / 4.4.4.4
                         ├─ 添加 IPv6 blackhole 默认路由（如系统存在 IPv6 默认路由）
                         ├─ 启动独立 watchdog 进程，异常退出时兜底恢复 DNS、IPv6 路由与清理
                         └─ 输出单行 JSON：tun_ip / remote / pid / connected_at
```

- `start`：stdin JSON `{config, username, password, dns?, log_level?}`；配置中 `auth-user-pass` 自动替换为 `/run/jinniu-vpn/creds.txt`，并去掉 `user` / `group` 以便管理网络。
- `start` 成功写入 DNS 后即记录 `ipv6_blocked` 状态并添加 IPv6 blackhole 路由，后续失败会回滚；OpenVPN 异常退出时 watchdog 与 `stop` 都会恢复 IPv6 路由、`/etc/resolv.conf` 并清理运行目录。
- `stop`：同步停止 watchdog 与 openvpn、移除 IPv6 blackhole 路由、恢复 `/etc/resolv.conf`、删除 `/run/jinniu-vpn` 后返回。
- `status`：只读返回 `running / connected / tun_ip / remote / pid / connected_at / log_tail`；若 openvpn 与 watchdog 均已异常退出，会先兜底恢复 IPv6 路由与 DNS 再返回未运行。
- 安全措施：`/run/jinniu-vpn` 与锁文件仅 root 可访问；拒绝 `up/down/script-security/plugin/management/daemon/log/writepid/cd/chroot/setenv` 等危险 OpenVPN 指令；sudoers 只授权该 helper 可执行文件，不通配任意命令。
- 已知限制：单实例（并发 `start` 最多等待约 35 秒）；仅全局隧道；依赖 `/etc/resolv.conf` 为普通文件或指向普通文件的符号链接；异常 `kill -9` 后 OpenVPN 自建的服务器 `/32` 主机路由可能残留（正常断开不残留）；IPv6 blackhole 需系统存在 `ip -6 route` 与默认 IPv6 路由（无 IPv6 网络时自动跳过）。

## Windows 连接机制（原生 OpenVPN）

Windows 版不依赖 Linux helper，而是由提权后的应用进程直接管理 OpenVPN：

```text
jinniu-vpn.exe (UAC 管理员)
  ├─ 首次连接：检查 openvpn.exe ≥ 2.6 与 TAP 网卡；缺失时 msiexec /i 内置 MSI /qn 静默安装 OpenVPN 2.6.22
  ├─ 清洗配置：去除 user/group/persist-key 等非 Windows 指令，auth-user-pass 指向 %APPDATA%\jinniu-vpn\run\creds.txt
  │            追加 windows-driver tap-windows6、block-outside-dns、verb 4
  ├─ 启动 openvpn.exe --config ... --management 127.0.0.1 <随机端口>（隐藏控制台）
  ├─ 添加 Windows 防火墙出站规则 JinniuVPN-Block-IPv6（阻止 2000::/3 IPv6 直连泄漏）
  ├─ 轮询日志直到 Initialization Sequence Completed（≤30s）；解析隧道 IP 与 remote
  └─ 断开：management signal SIGTERM → 等待退出 → taskkill /F 兜底 → 删除 IPv6 防火墙规则与临时文件
```

- **OpenVPN / TAP 自动安装**：`ensure_openvpn()` 检查系统中已安装的 OpenVPN（≥ 2.6）与 TAP 适配器；缺失时静默安装内置的 `OpenVPN-2.6.22-I001-amd64.msi`，并通过 `tapctl list` 检查适配器；如仍无适配器，则执行 `tapctl create --hwid root\tap0901 --name JinniuVPN` 创建。仅首次连接需要安装，后续直接复用。
- **配置清洗**：由官方下发的 ovpn 配置经白名单内联块校验后，移除 `user/group/persist-key` 等 Linux 指令，`auth-user-pass` 改为绝对路径凭据文件，并追加 `windows-driver tap-windows6`、`block-outside-dns` 与 `verb 4`。
- **DNS 防泄漏**：OpenVPN 的 `block-outside-dns` 在隧道外阻止明文 DNS，解析走服务端推送的 `8.8.8.8` / `4.4.4.4`。
- **IPv6 防泄漏**：连接开始后通过 `netsh advfirewall firewall add rule ... dir=out action=block protocol=any remoteip=2000::/3` 添加名为 `JinniuVPN-Block-IPv6` 的出站规则，让 IPv6 连接快速失败并回退 IPv4；断开、退出或检测到上次异常残留时删除该规则。
- **进程与清理**：停止时先通过 management 端口发送 `signal SIGTERM`，超时后 `taskkill /F` 兜底；临时配置、凭据与状态文件位于 `%APPDATA%\jinniu-vpn\run\`，断开即删除；若进程被强杀，下次启动/连接前会清理残留的防火墙规则与文件。日志位于 `%APPDATA%\jinniu-vpn\run\openvpn.log`。
- **与 Linux 版差异**：Windows 版以管理员权限运行 GUI 进程，不安装 Windows 服务；应用退出（托盘「退出金牛加速器」）会断开隧道并清理；同样仅支持全局隧道，应用可最小化到托盘常驻。

## 项目结构

```text
jinniu-linux/
├── jinniu_app/
│   ├── __main__.py            # 应用入口（--version / --self-test / --e2e；Windows 自动 UAC 提权）
│   ├── constants.py           # 配色、国家/地区、支付方式、API 域名与协议常量（跨平台路径）
│   ├── crypto.py              # V4Crypto：请求 X25519+HKDF-SHA256+AES-GCM、响应信封解密
│   ├── api.py                 # 官方 HTTP API 客户端（三域名回退、JWT、Dio UA）
│   ├── state.py               # 本地状态（Linux ~/.config/jinniu-vpn、Windows %APPDATA%\jinniu-vpn）
│   ├── vpn.py                 # VPN 后端选择：Linux helper / Windows WindowsVpnController
│   ├── winvpn.py              # Windows 原生 OpenVPN 后端（MSI 安装、TAP、配置清洗、IPv6 防火墙、进程管理）
│   ├── netcheck.py            # 隧道数据面探测（TCP + 原始 UDP DNS）
│   ├── controller.py          # 应用状态与业务编排（登录、线路、连接回退、订单）
│   ├── helper/jinniu-helper   # Linux root 提权助手（纯 Python 标准库）
│   └── ui/                    # PyQt6 界面：登录窗、主窗、四页、对话框、组件、主题、图标、系统托盘（tray.py）
├── assets/                    # 原版图片、国旗、支付图标、应用图标
├── docs/screenshots/          # 脱敏截图（demo 数据）
├── resources/icon.png|icon.ico # 应用图标（Linux / Windows）
├── packaging/
│   ├── build_deb.sh           # 构建 Linux ARM64 .deb（输出到 dist/）
│   └── windows/               # Windows 构建：entry.py、jinniu-vpn.spec、requirements-build.txt
├── .github/workflows/build-windows.yml  # GitHub Actions：构建 Windows x64 exe、自检、E2E、发布 Release
├── install.sh / uninstall.sh  # Linux 安装 / 卸载脚本
├── run.sh                     # Linux 源码启动脚本
└── README.md
```

逆向分析产物（APK 解包、`libapp.so` AOT 分析、blutter 输出、协议探测脚本等）位于上级目录 `../analysis/`，不参与客户端运行。

## 协议与逆向说明（供维护参考）

- **API 域名**：`xug140e.com`、`xxl3v3h.com`、`47klqbi.com`（三者等价，客户端自动回退）；User-Agent 使用 `Dio/5.4.0 (Dart/3.0)`；接口前缀 `/api`。
- **鉴权**：`POST /api/v1/login`（`username|email` + `password` + `device`）返回 JWT；后续请求带 `Authorization: Bearer <token>`。会员状态：`POST /api/v1/getInfo`。
- **加密线路接口**（请求体为 base64 的 V4 密文，响应为 base64 信封）：
  - `POST /api/DpySmWIlN`（allV4）：线路列表；
  - `POST /api/mQZyedKPqtxArHCH`（logConnect）：会员校验与 OpenVPN 临时凭据 `user_name` / `passwd`；
  - `POST /api/RXuYxWOTBrVEIgWL`（download）：按节点 `id` 下载加密的 OpenVPN 配置。
- 请求：X25519 ECDH（服务端公钥）+ HKDF-SHA256 + AES-GCM；响应：预置密钥的 nonce/mac/ciphertext 信封。
- **常规接口**：`/api/v1/config`（套餐、价格、支付开关、客服/官网等动态配置）、`/api/v1/routes`、`/api/v1/banner`、`/api/v1/get/packages`、`/api/v1/order/all|create|get`、`/api/v1/change`、`/api/v1/logout`、`/api/v1/sendVerify`、`/api/v1/reset`、`/api/v1/regEmail`、`/api/v3/register` 等。
- **支付通道**：`order/create` 的 `type` 对应支付方式（6=支付宝、7=微信支付、8=USDT-TRC20），`service_id` 为 `/api/v1/config` 中对应套餐菜单 id；价格/套餐/开关均动态读取，不在客户端硬编码。
- **OpenVPN**：配置由官方下发（`client` / `dev tun` / `proto udp` / `cipher AES-256-GCM` / `auth SHA256` / `tls-crypt` / `auth-user-pass`），连接时附加 logConnect 返回的临时凭据；服务端推送 DNS `8.8.8.8`、`4.4.4.4`、`114.114.114.114`，客户端实际使用 `8.8.8.8` 与 `4.4.4.4`。
- 协议常量集中在 `jinniu_app/constants.py`。如果官方更换密钥、域名或接口，需要同步更新。

## 与 Android 原版的差异与限制

- **已实现**：登录 / 注册 / 找回密码、VIP 状态、线路列表与节点选择、OpenVPN 连接与断开、故障线路探测回退与看门狗、DNS 与 IPv6 防泄漏、会员套餐支付（支付宝 / 微信 / USDT）、购买记录、个人中心（安全邮箱、修改密码、客服、关于、协议、清除缓存、退出）、系统托盘（状态角标、菜单控制、关闭窗口最小化到托盘）。
- **未实现**：广告与免费时长激励逻辑、Google Play 内购、推送通知、应用内版本更新、多语言切换（固定中文）、指定应用分流 / 分应用代理（仅全局模式）、开机自启。
- 原版 Android 的 `libgojni.so`（Go shadowsocks/DoH 相关）与 `libopenvpn.so` 未移植；Linux 端直接使用系统 OpenVPN 2.7 与官方下发的 ovpn 配置；Windows 端使用内置 OpenVPN 2.6.22（TAP-Windows6）。
- 平台实现差异：Linux 通过 root helper 管理 OpenVPN 与 DNS/IPv6 路由；Windows 由提权后的应用进程直接管理 `openvpn.exe`、TAP 网卡与防火墙规则，不安装后台服务。
- 托盘依赖桌面环境提供 StatusNotifierItem 宿主（KDE Plasma、GNOME 扩展等）；无托盘时关闭窗口直接退出并断开 VPN。
- 支付走原服务端网页/二维码通道：支付宝、微信生成支付链接/二维码，USDT 提供 TRC20 地址与二维码；微信通道当前服务端返回 488（通道不可用）；支付与到账由原服务提供方处理，客户端只轮询订单状态。
- 注册 / 找回密码 / 安全邮箱依赖原服务邮件系统；新注册账号可能处于未激活状态，VIP 权益以官方 `is_member` 返回为准。
- 界面为桌面端重新设计（PyQt6），布局与交互参考 Android 版，并非逐像素复刻。
- 服务端协议、线路状态、价格、支付通道可能随时调整；若官方变更加密协议或接口，需要相应更新客户端。
- Linux ARM64 已实机验证；Windows x64 通过 GitHub Actions `windows-latest` 构建、自检与真实账号端到端连接验证。代码为纯 Python，其他架构需自行适配打包与系统依赖。

## 隐私与安全

- 账号密码只用于登录请求，不落盘；本地状态保存在 Linux `~/.config/jinniu-vpn/state.json`（0600）或 Windows `%APPDATA%\jinniu-vpn\state.json`，包含 token、用户公开资料、设备 ID、选中线路与接口缓存；「清除缓存」可清除本地配置/线路缓存，「退出登录」会清除会话 token。
- OpenVPN 配置与临时凭据：Linux 只写入 root-only 的 `/run/jinniu-vpn`（断开即删除，日志仅 root 可读）；Windows 写入当前用户 `%APPDATA%\jinniu-vpn\run\`（断开即删除配置/凭据，仅保留日志供排查），文件通过 `os.chmod` 尽力收紧权限。
- Windows 版以管理员权限运行（用于安装 TAP 驱动、管理路由与防火墙规则），仅修改名为 `JinniuVPN-Block-IPv6` 的防火墙规则与 OpenVPN 创建的 TAP 适配器路由；退出/断开时恢复。
- Windows 版首次连接会安装内置的官方 OpenVPN 2.6.22 MSI（来自 `swupdate.openvpn.net`，CI 中校验 SHA-256；MSI 不提交到 git 仓库，仅打包进 exe）。
- 客户端不包含遥测/统计；除官方 API、支付链接与首次连接时的 OpenVPN 官方安装包外不访问其他网络资源。
- CI 的真实账号端到端测试通过 GitHub Actions Secrets（`JINNIU_USER` / `JINNIU_PASS`）注入，不写入仓库或构建产物；E2E 报告只输出 user_id，不输出用户名与密码。
- **免责声明**：本移植版仅供学习研究及已订阅账号在 Linux 桌面端使用；请遵守当地法律法规及原服务条款；账号、网络与法律风险由使用者自行承担。本移植版与官方无关联。

## 测试记录（Linux ARM64 实机）

- 环境：Ubuntu 26.04 aarch64、内核 6.12、KDE Plasma Wayland；OpenVPN 2.7.0；Python 3.14.4；PyQt6 6.10.2。
- 账号：VIP 账号登录成功，`getInfo` 返回 `is_member=1`（到期 2027-01-18），线路接口返回 84 条极速线路（9 个地区）+ 38 条免费线路（3 个地区）。
- 连接：香港节点（remote `118.107.46.159:1159`）约 4.2 秒连接成功，`tun0=10.3.1.33`；`ipinfo.io` 返回 `118.107.46.159` / Hong Kong / AS152194；连接期间 `/etc/resolv.conf` 为 `8.8.8.8` / `4.4.4.4`；断开后恢复 `114.114.114.114`，百度 200，无残留 openvpn / tun0。
- 数据面故障回退：日本节点 10342（`104.233.161.219:2219`）可完成 OpenVPN 握手但无法转发任何流量；连接它时在探测阶段被识别（约 3 秒），客户端自动停止该隧道并切换到 10343（`104.233.161.220:2220`，`tun0=10.3.1.25`），最终约 12–18 秒连接成功并通过 `ipinfo.io` / 百度验证；原节点记入 `failed_nodes`。
- 看门狗：模拟已连接线路数据面失效（探测连续失败），约 23–25 秒后客户端自动断开，提示「当前线路无响应，已自动断开并恢复网络」，`/etc/resolv.conf` 恢复为 `114.114.114.114`，直连百度 200，helper 状态为未运行。
- 节点健康抽样：香港 10593/10594/10596、日本 10343/10344、新加坡 10577/10580、韩国 10338、美国 10326、英国 10638、免费澳大利亚 10553 均验证可正常转发流量。
- IPv6 防泄漏：连接香港 10594 时出现 `blackhole default dev lo metric 1`，断开后 IPv6 默认路由、`/etc/resolv.conf` 与服务器 `/32` 路由全部恢复；连接美国 10325 后 `chatgpt.com` 连续 3 次 200、`google.com` 200、`api.openai.com` 401（未带 Key 的正常响应）、`ipinfo.io` 出口 `142.4.122.150`（San Jose, US）；香港节点访问 `chatgpt.com` 返回 403（Cloudflare 地区/IP 限制，非连接重置）。
- 系统托盘（真实 KDE Plasma Wayland）：托盘图标可见、tooltip 与菜单正确；关闭窗口隐藏到托盘且 VPN 保持连接；DBus `Activate`/菜单可恢复主窗口；隐藏状态下从托盘菜单连接美国 10325 成功，`chatgpt.com` 200；已连接状态关闭窗口后连接保持；隐藏状态下断开、切换最小化开关、托盘退出均正确清理 helper、IPv6 路由与 DNS。
- GUI 端到端：登录窗 → 主窗数据加载 → 连接 → 断开 → 关闭窗口隐藏到托盘（取消最小化开关后关闭即退出并断开）；退出登录 → 登录窗 → 关闭登录窗退出（托盘可用时驻留托盘）；重新登录成功。
- 异常恢复：`kill -9 openvpn` 后 <0.5 秒自动恢复 DNS 与路由；`kill -9 openvpn` + watchdog 后由 `status` 触发兜底清理。
- 安装/卸载：`install.sh` 可重复执行；`uninstall.sh` 幂等，在 VPN 连接中卸载会先断开并恢复网络。

## 测试记录（Windows x64 CI）

Windows 版无法在当前 Linux ARM64 主机上直接运行，构建与端到端验证由 GitHub Actions `windows-latest`（Windows Server 2025，10.0.26100）完成，工作流见 [`.github/workflows/build-windows.yml`](.github/workflows/build-windows.yml)。

- 构建：Python 3.12.10 x64 + PyInstaller onefile，Release 产物 `jinniu-vpn_1.0.1_windows_x64.exe`（47,763,625 字节，SHA256 `9761c8212ca6f7fbf9f0dde99cd394ab7889c86c8431906a37deb6fb547e7ba9`）；构建后 `--version` 冒烟测试确认可在 Windows 启动并输出版本（`金牛加速器 1.0.1 (Windows x64)`）。
- 自检（`--self-test --install-openvpn`）：资源文件、配置清洗、OpenVPN 2.6.22 MSI 静默安装（`openvpn.exe` / `tapctl.exe`、TAP-Windows6 网卡枚举）、IPv6 防火墙规则增删回环、API 配置读取、offscreen 登录窗口截图全部通过。
- 端到端（`--e2e`，真实 VIP 账号经 Actions Secrets 注入，报告不输出用户名与密码）：
  - 登录成功（`user_id=919140`，`is_member=1`，到期 2027-01-18）；线路接口返回 84 条极速线路（9 个地区）+ 38 条免费线路（3 个地区）。
  - 连接香港 02（uid 10594，`118.107.46.159:1159`）耗时 8.77 秒，`tun_ip=10.3.1.33`，数据面探测 `tcp=ok dns=ok (0.2s)`。
  - 隧道内 `ipinfo.io` 200（出口 `118.107.46.159` / Hong Kong / AS152194）、Google `generate_204` 204、系统 DNS 解析成功；`chatgpt.com` / `api.openai.com` 返回 403 为香港节点 Cloudflare 地区限制，非连接重置（美国节点在 Linux 端实测 200）。
  - 连接期间 IPv6 防火墙规则存在；断开耗时 0.22 秒，OpenVPN 进程退出、百度直连 200、IPv6 规则已移除。
- 踩坑记录：OpenVPN 配置文件会把反斜杠当作 shell 转义符，Windows 凭据路径必须写成正斜杠（或双反斜杠），否则 OpenVPN 在解析阶段直接退出（已修复并加入自检断言）。

## 常见问题

- **登录提示网络错误？** 确认设备可访问上述三个 API 域名（Cloudflare）且系统时间正确；客户端会自动轮换域名重试。
- **连接失败提示认证失败 / 无可用线路？** 确认 VIP 未过期；`logConnect` 返回 `can_connect=false` 时可能为免费时长用尽或账号在其他设备重新登录导致 token 失效，请重新登录后再试。
- **连上 VPN 后浏览器打不开网页 / 提示 `DNS_PROBE_FINISHED_NO_INTERNET`？** 通常是所选节点服务端数据面故障（可握手但不转发流量），而 DNS 被切到隧道内导致整机解析失败。当前版本会在连接时自动探测并回退到其他可用节点；若连接期间线路失效，看门狗会自动断开并恢复系统 DNS，此时改选其他线路（如香港、日本 02/03）即可。若旧版本出现该问题，可断开连接或等待看门狗触发，`/etc/resolv.conf` 会恢复为原来的 DNS。
- **访问 ChatGPT / OpenAI 提示 `ERR_CONNECTION_RESET` 或超时？** 这是 IPv6 泄漏导致的：OpenVPN 仅推送 IPv4 路由，本机 IPv6 直连会让 `chatgpt.com` 的 AAAA 连接被重置。当前版本在连接时自动添加 IPv6 blackhole 路由并回退 IPv4，断开后恢复；如旧版本或旧 helper 仍出现该问题，请重新执行 `sudo ./install.sh` 并重新连接。另请注意节点地区：香港节点访问 `chatgpt.com` 可能返回 403（Cloudflare 限制），建议选择美国或日本节点（如美国 01 / 日本 02/03）。
- **提示连接助手不可用？** 重新执行 `sudo ./install.sh`；可用 `sudo -n /usr/local/lib/jinniu/jinniu-helper status` 自检。连接失败详情会显示在界面提示中（含 OpenVPN 日志摘要）。
- **支付后未到账？** 支付宝 / 微信到账可能有延迟，稍等后点击「我已完成支付」重试；USDT 需转账金额与地址完全一致并等待链上确认；仍失败请联系官方客服。
- **如何重置客户端状态？** 退出应用后删除 `~/.config/jinniu-vpn/state.json`（需重新登录），或在个人中心「清除缓存」清除线路/配置缓存。
- **如何卸载？** 执行 `sudo ./uninstall.sh`（连接中会先断开并恢复 DNS），随后可删除项目目录与 `~/.config/jinniu-vpn/`。

### Windows 常见问题

- **Windows 提示「Windows 已保护你的电脑」（SmartScreen）？** 单文件 exe 未做代码签名。请确认从本仓库 Release 下载并核对 `.sha256`，然后点击「更多信息」→「仍要运行」。
- **每次启动都弹 UAC？** 正常现象：Windows 版需要管理员权限来安装 TAP 驱动、创建虚拟网卡、修改路由与防火墙规则；请选择「是」。
- **首次连接停在「正在检查 OpenVPN 组件 / 正在安装 OpenVPN 驱动组件」？** 首次连接会静默安装内置的 OpenVPN 2.6.22 与 TAP-Windows6 驱动（约 20–60 秒，慢时可达数分钟），仅需一次。失败时查看 `%APPDATA%\jinniu-vpn\run\openvpn-msi.log` 与 `openvpn.log`，或手动安装 OpenVPN 2.6+ 后重试。
- **连上后 ChatGPT / Google 仍然连接重置？** Windows 版连接期间会添加 `JinniuVPN-Block-IPv6` 出站防火墙规则阻止 IPv6 直连并回退 IPv4。若异常退出导致残留，重新连接/断开或执行 `netsh advfirewall firewall delete rule name="JinniuVPN-Block-IPv6"` 即可；节点地区同样会影响 ChatGPT（香港节点可能 403，建议美国/日本节点）。
- **Windows 日志和配置在哪？** `%APPDATA%\jinniu-vpn\`：`run\openvpn.log`（OpenVPN 日志）、`run\openvpn-msi.log`（首次安装日志）、`logs\app.log`、`state.json`。
- **Windows 如何卸载？** 退出应用后删除 exe 与 `%APPDATA%\jinniu-vpn\`；如需移除 OpenVPN/TAP 驱动，在「设置 → 应用」中卸载 OpenVPN；若残留 TAP 网卡，可用 `C:\Program Files\OpenVPN\bin\tapctl.exe list` / `tapctl.exe delete "JinniuVPN"` 清理。

## 致谢

- 原 Android 应用「金牛加速器」及服务提供方（账号、线路、支付服务）。
- 开源组件：PyQt6、cryptography、qrcode、OpenVPN。

---

版本：1.0.1 · Linux ARM64 / Windows x64 移植版 · 与官方无关联
