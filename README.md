# Moonlight for fnOS

[简体中文](#简体中文) · [English](#english)

> **安装前请确认**　当前为预览版，仅支持 x86-64 飞牛 NAS。应用以 `root` 权限运行，在面板启动 Moonlight 时会通过 Weston（DRM/KMS）接管 NAS 的 HDMI 会话。Moo 的 ARM 应用列表不会显示此应用。

> **Before you install**　This preview supports x86-64 fnOS NAS devices only. The app runs as `root` and takes over the NAS HDMI session through Weston (DRM/KMS) when you start Moonlight from the panel. Moo hides this app on ARM devices.

## 简体中文

**用飞牛 NAS 给电视串流游戏。** 如果电视的网络或解码性能拖慢了串流，就把这两项工作交给 NAS。更快的有线连接可以跑更高的串流码率，更快的硬件解码可以缩短解码延迟。

`游戏电脑（Sunshine） → 局域网 → 飞牛 NAS（Moonlight 接收并解码） → HDMI → 电视`

Weston 直接通过 NAS 的 HDMI 接口把画面送到电视。电视的 HDMI 输入支持游戏模式时，还可以减少显示端的输入延迟。

### 网页上一键安装和控制

以前手动搭建这套方案，往往要先装 Linux 桌面环境、再配置 Moonlight，开关还得去电视前操作或敲命令。现在装好 FPK、备齐系统组件后，打开飞牛网页面板，就能安装 **Moonlight 原版**或 **Moonlight V+**，并一键**启动、重启或关闭**。Weston 会按需启动，NAS 无需安装 Linux 桌面环境。

![飞牛网页面板上的 HDMI 会话和 Moonlight 版本管理](docs/store-preview.png)

### 快速开始

1. 从 GitHub 下载 x86-64 预览版 FPK，再到飞牛「应用中心 → 手动安装」上传文件。 [下载 FPK 和校验文件](https://github.com/Lansingd/moonlight-fnos/releases)
2. 用飞牛管理员账号打开应用，在「版本管理」选择原版或 V+，点击「安装最新版」。
3. 用 HDMI 把 NAS 接到电视，切到对应输入。回到飞牛网页点「启动」，然后在电视显示的 Moonlight 界面与运行 Sunshine 的电脑配对。

面板按已安装的发行版检查更新，安装前会校验下载的文件。卸载 Moonlight 客户端会保留配对和设置。

### 运行要求

- **NAS**需要 x86-64 fnOS、systemd、Python 3.11、飞牛应用网关，以及支持 DRM/KMS 的显卡和空闲的 Linux 虚拟终端。HDMI 会话管理需要 root 权限。
- **底层组件**需要 Weston、seatd、`dbus-run-session`、`chvt` 和 `fuser`，Moonlight 原版还需要 Xwayland。面板会提示缺少哪些组件。复用已有的 seatd 时，应用账号需要有权访问它的 socket。
- **下载安装**需要 curl 和 NAS 能访问 GitHub API 及 Release 下载地址。

硬解、HDMI 音频、输出分辨率和刷新率取决于 NAS 的显卡、驱动和电视。排查黑屏或启动失败时，可查看应用数据目录下的 `client/weston.log`，或运行 `journalctl -u moonlight-fnos-client.service`。需要调整 Weston 时，可编辑 `client/weston.ini`。

## English

**Stream PC games to your TV through your fnOS NAS.** If your TV’s Ethernet port, Wi‑Fi, or decoder is the bottleneck, running Moonlight on the NAS lets you use a faster wired connection for higher streaming bitrates and a faster hardware decoder for lower latency.

`Gaming PC (Sunshine) → LAN → fnOS NAS (Moonlight receives and decodes) → HDMI → TV`

Weston sends the picture directly to the TV through the NAS’s HDMI port. If the TV offers Game Mode on that HDMI input, enabling it can also reduce display input lag.

### Install and control from the web panel

A manual setup often meant installing a Linux desktop environment, configuring Moonlight yourself, and using the TV or a terminal to start and stop it. Once the FPK and its system dependencies are in place, the fnOS web panel lets you install **upstream Moonlight** or **Moonlight V+** and **start, restart, or stop** the HDMI session with one click. The app starts Weston as needed. No Linux desktop environment is required.

### Quick start

1. Download the x86-64 preview FPK from GitHub, then upload it using **Manual installation** in the fnOS App Center. [FPK downloads and checksums](https://github.com/Lansingd/moonlight-fnos/releases)
2. Open the app as a fnOS administrator. Choose upstream Moonlight or V+ under **版本管理** (Versions) and click **安装最新版** (Install latest). The web panel uses Chinese labels.
3. Connect the NAS to the TV over HDMI and select that input. Click **启动** (Start) in the web panel, then pair with the Sunshine PC from the Moonlight screen on your TV.

The panel checks for updates from the installed edition and verifies the download. Uninstalling the Moonlight client preserves pairing and settings.

### Requirements

- **NAS** with x86-64 fnOS, systemd, Python 3.11, the fnOS application gateway, a DRM/KMS-capable GPU, and a free Linux virtual terminal. HDMI session management requires root privileges.
- **System components** include Weston, seatd, `dbus-run-session`, `chvt`, and `fuser`. Upstream Moonlight also requires Xwayland. The panel reports missing components. When reusing an existing seatd service, the app account needs access to its socket.
- **Downloads** require curl and NAS access to the GitHub API and Release assets.

Hardware decoding, HDMI audio, resolution, and refresh rate depend on the GPU, its driver, and the TV. If the session fails or the screen stays black, check `client/weston.log` in the app data directory or run `journalctl -u moonlight-fnos-client.service`. Edit `client/weston.ini` to adjust Weston.

## 构建 / Build

在装有飞牛 `fnpack` 的 Linux 主机上构建。 / Build on Linux with fnOS `fnpack` installed.

```sh
sh build.sh dist
```

面板从所选项目下载 Linux AppImage，并校验 SHA-256。

The panel downloads the Linux AppImage from the selected project and verifies its SHA-256 digest. [Moonlight PC](https://github.com/moonlight-stream/moonlight-qt) · [Moonlight V+](https://github.com/qiin2333/moonlight-qt)
