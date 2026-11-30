# Moonlight for fnOS

[English](#english) · [简体中文](#简体中文)

## 简体中文

把 x86-64 飞牛 NAS 接到电视，通过飞牛网页面板启动、重启或关闭 Moonlight HDMI 会话。Weston 使用 DRM/KMS，将 Moonlight 画面直接从 NAS 的 HDMI 接口输出到电视。NAS 无需另行安装 Linux 桌面环境。支持安装 Moonlight 原版和 Moonlight V+，按当前发行版查询 GitHub 正式版更新，并在卸载客户端时保留配对与设置。

### 兼容范围

| 项目 | 要求 |
| --- | --- |
| 系统 | x86-64 fnOS、systemd、Python 3.11 和飞牛应用网关 |
| 显示 | 可用的 DRM/KMS 显卡、连接至 NAS 的 HDMI 或 DisplayPort、空闲 Linux VT |
| HDMI 会话 | Weston、seatd、dbus-run-session、chvt 和 fuser。原版还需要 Xwayland |
| 下载 | curl 和访问 GitHub API、GitHub Release 资产的网络 |

首个公开版本是预览版。是否能启动、硬解、输出 HDMI 音频及可用的分辨率和刷新率取决于显卡、Linux 驱动、Weston 和电视。应用检测缺失的基础组件。系统组件由设备管理员准备。使用现有 seatd 服务时，应用账户需要能访问其 socket。

### 第三方应用商店

在 **FnDepot** 或 **Moo** 的应用源管理中添加本仓库，然后搜索 **Moonlight for fnOS**。应用源提供 x86-64 预览版，HDMI 会话控制需要 root 权限。

### 安装和使用

1. 从 [Releases](../../releases) 下载 `moonlight-fnos-1.2.0-x86.fpk` 和对应的 SHA-256 校验文件。
2. 在飞牛应用中心选择「手动安装」，安装 FPK。
3. 以管理员身份从飞牛桌面打开 **Moonlight for fnOS**。在「版本管理」选择原版或 V+，再点击「安装最新版」。
4. 连接电视，点击「启动」，在电视端与 Sunshine 主机配对。

两个发行版使用独立的配置目录。安装更新时，正在运行的会话会重启。应用会先下载、校验并解包新版本，再切换运行文件。卸载客户端可保留应用中的配对数据。卸载整个 FPK 前，请按飞牛的卸载提示备份应用数据。

遇到 HDMI 问题，可查看应用的数据目录中的 `client/weston.log` 和 NAS 上的 `journalctl -u moonlight-fnos-client.service`。在设备上配置 Weston 时，可编辑应用数据目录中的 `client/weston.ini`。

Android TV 或 Google TV 可直接旁加载 [Moonlight Android APK](https://github.com/moonlight-stream/moonlight-android/releases)。ARM 版 fnOS 无需参与这条串流路线。

## English

Connect an x86-64 fnOS NAS to a TV and start, restart, or stop the Moonlight HDMI session from the fnOS web panel. Weston uses DRM/KMS to send Moonlight video directly from the NAS’s HDMI port to the TV. No Linux desktop environment is required. Install either upstream Moonlight or Moonlight V+, check for stable GitHub releases from the installed edition, and retain pairing and settings when removing the client.

### Compatibility

| Area | Requirements |
| --- | --- |
| Host | x86-64 fnOS, systemd, Python 3.11, and the fnOS application gateway |
| Display | A DRM/KMS GPU, HDMI or DisplayPort connected to the NAS, and a free Linux virtual terminal |
| HDMI session | Weston, seatd, dbus-run-session, chvt, and fuser. Upstream Moonlight also requires Xwayland |
| Downloads | curl and network access to GitHub's API and release assets |

The first public build is a preview. Startup, hardware decoding, HDMI audio, resolution, and refresh rate depend on the GPU, Linux drivers, Weston, and the display. The panel reports missing host components. Install those components through your host's normal administration process. If your existing seatd service is running, the app's service account needs access to its socket.

### Third-party stores

Add this repository in the application source settings of **FnDepot** or **Moo**, then search for **Moonlight for fnOS**. The source carries the x86-64 preview, which requires root privileges for HDMI session control.

### Install and use

1. Download `moonlight-fnos-1.2.0-x86.fpk` and its SHA-256 checksum from [Releases](../../releases).
2. Open the fnOS App Center and install the FPK using manual installation.
3. As an administrator, open **Moonlight for fnOS** from the desktop. Select an edition under 版本管理 (Versions), then choose 安装最新版 (Install latest). The panel currently uses Chinese.
4. Connect the TV, choose 启动 (Start), and pair with Sunshine from the TV.

Each edition uses a separate profile. Installing an update restarts a running session. The app downloads, verifies, and extracts the new release before switching versions. Removing the client preserves its profiles. Back up the app's data before removing the entire FPK.

For HDMI problems, check `client/weston.log` in the app's data directory and `journalctl -u moonlight-fnos-client.service` on the NAS. You can adjust Weston through `client/weston.ini` in the app's data directory.

For an Android TV or Google TV, sideload the [Moonlight Android APK](https://github.com/moonlight-stream/moonlight-android/releases). This setup runs the client directly on the TV.

### 构建 / Build

在有飞牛 `fnpack` 的 Linux 主机上运行 / Run on Linux with fnOS `fnpack` installed.

```sh
sh build.sh dist
```

This project packages an independent fnOS control panel. Its installer downloads the matching AppImage from [Moonlight PC](https://github.com/moonlight-stream/moonlight-qt) or [Moonlight V+](https://github.com/qiin2333/moonlight-qt) and verifies the SHA-256 digest provided by GitHub.
