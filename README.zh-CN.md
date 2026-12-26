# FrameSync Player

[English](README.md) | **中文**

一款简洁的视频播放器，支持 Windows、macOS 和 Ubuntu，会自动让显示器的刷新率匹配视频的帧率，让 24 帧的电影播放时不再抖动。播放引擎是 [mpv](https://mpv.io)。

**[下载最新版本](../../releases/latest)**

| 系统 | 文件 |
|---|---|
| Windows 10 / 11，64 位 | `FrameSyncPlayer-Setup-….exe` |
| macOS 15 或更高，Apple 芯片（M1 及之后） | `FrameSyncPlayer-…-macOS-arm64.dmg` |
| Ubuntu 24.04 或更高，64 位 Intel/AMD | `framesync-player_…_amd64.deb` |

界面支持中文和英文，默认跟随系统语言，也可以在设置菜单里更改（⚙ → Language / 语言）。

## 功能

**匹配刷新率**
- 读取视频帧率，切换到它的整数倍刷新率（例如 24 帧 → 48、120 或 144 Hz），前提是显示器支持
- 作用于播放器所在的显示器，关闭播放器后恢复原来的刷新率

**播放**
- 画面跟随显示器的刷新节拍，运动更均匀
- mpv 的高画质缩放、硬件解码和 HDR 色调映射
- 方向键正好跳转 5 秒，按住 → 以 2 倍速播放
- 无边框全屏，控制栏自动淡出

**字幕**
- 支持 SRT、ASS/SSA、VTT 和图形字幕（PGS），内嵌或外部均可
- 自动查找视频旁边或 `Subs` 文件夹里的字幕
- 可调字体、颜色、描边、背景框和位置
- 字幕延迟按视频分别保存

**播放列表**
- 可添加整个文件夹，按文件夹分组并可折叠
- 显示看过哪些视频，并从上次的位置继续

**截取片段**
- 边看边标记开始和结束，导出这一段
- 可选无损（直接复制）或精确到帧（重新编码为 H.264）
- 需要 [FFmpeg](https://ffmpeg.org)：加入 `PATH`，或在截取窗口里手动选择

## 快捷键

在 Mac 上用 ⌘ 代替 Ctrl。

| 按键 | 作用 |
|---|---|
| 空格、单击 | 播放 / 暂停 |
| F、双击 | 全屏 |
| ← / → | 跳转 5 秒（加 Shift：30 秒） |
| 按住 → | 2 倍速 |
| ↑ / ↓、滚轮 | 音量 |
| M | 静音 |
| N / P | 下一个 / 上一个视频 |
| L | 显示或隐藏播放列表 |
| S | 切换字幕 |
| Z / X | 字幕提前 / 延后 0.1 秒（加 Shift：1 秒） |
| I / O | 设置片段开始 / 结束 |
| C | 打开截取窗口 |
| Ctrl+O、Ctrl+Shift+O | 添加文件、添加文件夹 |

## 系统要求

- **Windows** 10 或 11，64 位，显卡驱动支持 Vulkan（NVIDIA、AMD、Intel 近几年的驱动都支持）
- **macOS** 15 或更高，Apple 芯片的 Mac
- **Ubuntu** 24.04 或更高，64 位 Intel/AMD。匹配刷新率支持 GNOME（Ubuntu 默认桌面）和 X11 桌面
- [FFmpeg](https://ffmpeg.org)，仅在需要截取片段时使用（Mac 上运行 `brew install ffmpeg`；Ubuntu 安装包会一起装好）

macOS 和 Ubuntu 版刚推出。它们在 GitHub 的机器上做过自动测试，但那些机器没有真正的显示器。如果遇到问题，尤其是切换刷新率方面的，请[反馈](../../issues)。

## 安装

**Windows：** 运行安装程序，不需要管理员权限。安装程序没有代码签名，第一次运行时 SmartScreen 可能会提示风险。如果你信任这个下载，点**更多信息 → 仍要运行**。

**macOS：** 打开磁盘映像，把 FrameSync Player 拖到“应用程序”。应用没有苹果开发者签名，第一次打开会被系统拦下。如果你信任这个下载，打开**系统设置 → 隐私与安全性**，往下滚动，点**仍要打开**。

**Ubuntu：** 用应用中心打开 `.deb` 文件，或在下载文件夹里运行：

```
sudo apt install ./framesync-player_*_amd64.deb
```

播放器会自动保持最新：每天在 GitHub 检查一次新版本，在后台下载，关闭播放器时自动安装。Ubuntu 上安装需要输入密码，所以会显示提示，由你点击更新。不需要的话，在 ⚙ → 自动更新 里关闭。也可以自己安装新版本。设置和播放列表都会保留。

## 从源码运行

需要 [uv](https://docs.astral.sh/uv/)，它会在第一次运行时安装 Python 和依赖。Mac 上还要运行 `brew install mpv`，Ubuntu 上运行 `sudo apt install libmpv2`。然后：

```
uv run player.py
```

项目结构和打包方法见[英文说明](README.md#running-from-source)。

## 许可证

[GPL-3.0-or-later](LICENSE)。安装包内含第三方软件，见 [THIRD_PARTY.md](THIRD_PARTY.md)。
