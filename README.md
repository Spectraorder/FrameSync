# FrameSync Player

**English** | [中文](README.zh-CN.md)

A clean video player for Windows, macOS and Ubuntu that switches your monitor's refresh rate to match the frame rate of the video, so 24 fps film plays without judder. Playback is powered by [mpv](https://mpv.io).

**[Download the latest version](../../releases/latest)**

| System | File |
|---|---|
| Windows 10 / 11, 64-bit | `FrameSyncPlayer-Setup-….exe` |
| macOS 15 or later, Apple silicon (M1 and newer) | `FrameSyncPlayer-…-macOS-arm64.dmg` |
| Ubuntu 24.04 or later, 64-bit Intel/AMD | `framesync-player_…_amd64.deb` |

The interface is available in English and Chinese. It follows the language of your system, and you can change it in the settings menu (⚙ → Language).

## Features

**Refresh rate matching**
- Reads the video's frame rate and switches to a refresh rate that is a whole multiple of it (for example 24 fps → 48, 120 or 144 Hz), if your monitor has one
- Works on the monitor the player is on, and restores your normal refresh rate when you close it

**Playback**
- Frames paced by the monitor's refresh for even motion
- High-quality scaling, hardware decoding and HDR tone mapping from mpv
- Frame-exact ±5 s jumps, hold → for 2x speed
- Borderless fullscreen with controls that fade out

**Subtitles**
- SRT, ASS/SSA, VTT and image-based (PGS) subtitles, embedded or external
- Finds subtitle files next to the video or in a `Subs` folder
- Adjustable font, colors, outline, background box and position
- Timing offset, saved per video

**Playlist**
- Add whole folders, grouped in a collapsible list
- Shows what you have watched and resumes where you stopped

**Clips**
- Mark a start and end while watching and export the section
- Lossless (stream copy) or frame-exact (re-encoded to H.264)
- Needs [FFmpeg](https://ffmpeg.org) on your `PATH`, or pick it in the clip panel

## Shortcuts

On a Mac, use ⌘ instead of Ctrl.

| Key | Action |
|---|---|
| Space, click | Play / pause |
| F, double-click | Fullscreen |
| ← / → | Jump 5 s (Shift: 30 s) |
| Hold → | 2x speed |
| ↑ / ↓, mouse wheel | Volume |
| M | Mute |
| N / P | Next / previous video |
| L | Show or hide the playlist |
| S | Switch subtitle track |
| Z / X | Subtitles 0.1 s earlier / later (Shift: 1 s) |
| I / O | Set clip start / end |
| C | Open the clip panel |
| Ctrl+O, Ctrl+Shift+O | Add files, add a folder |

## Requirements

- **Windows** 10 or 11, 64-bit, with an NVIDIA, AMD or Intel graphics driver that supports Vulkan (any recent one does)
- **macOS** 15 or later on a Mac with Apple silicon
- **Ubuntu** 24.04 or later, 64-bit Intel/AMD. Refresh rate matching works on GNOME, Ubuntu's standard desktop, and on X11 desktops
- [FFmpeg](https://ffmpeg.org), only if you want to export clips (`brew install ffmpeg` on a Mac; the Ubuntu package installs it)

The macOS and Ubuntu versions are new. They are tested automatically on GitHub's machines, which have no real monitor, so please [report](../../issues) anything odd, above all with switching the refresh rate.

## Installing

**Windows:** run the installer. It needs no administrator rights. It is not code-signed, so SmartScreen may warn you the first time. Choose **More info → Run anyway** if you trust this download.

**macOS:** open the disk image and drag FrameSync Player to Applications. The app is not signed with an Apple developer certificate, so macOS blocks it the first time. If you trust this download, open **System Settings → Privacy & Security**, scroll down and choose **Open Anyway**.

**Ubuntu:** open the `.deb` file with App Center, or run this in the folder you downloaded it to:

```
sudo apt install ./framesync-player_*_amd64.deb
```

The player keeps itself up to date: it looks for a new release on GitHub once a day, downloads it in the background and installs it when you close the player. On Ubuntu it shows a notice instead, because installing needs your password. To turn this off, use ⚙ → Update automatically. Installing a newer version yourself also works. Settings and playlist are kept.

## Running from source

You need [uv](https://docs.astral.sh/uv/), which installs Python and the dependencies the first time. On a Mac also run `brew install mpv`, on Ubuntu `sudo apt install libmpv2`. Then:

```
uv run player.py
```

To build the installer for the system you are on (on Windows this needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```
uv run build.py
```

The result is written to `installer/`. Pushing a tag such as `v2.5.0` builds and checks all three on GitHub and publishes them as a release.

### Project layout

| File | Purpose |
|---|---|
| `player.py` | Main window, playlist, controls, subtitle settings |
| `mpv_engine.py` | Wrapper around libmpv, rendering into a Qt OpenGL view |
| `libmpv.py`, `vendor/` | Finds the mpv library (on Windows, unpacks it on first use) |
| `display_mode.py` | Chooses the refresh rate |
| `display_win.py`, `display_mac.py`, `display_linux.py` | Read and switch it on each system |
| `win_fullscreen.py`, `qt_fullscreen.py` | Fullscreen on Windows, and elsewhere |
| `osinfo.py`, `icons.py` | Fonts, file manager and icons on each system |
| `clipper.py` | Clip export with FFmpeg |
| `subtitles.py` | Finds external subtitle files |
| `updater.py` | Automatic updates from GitHub releases |
| `i18n.py` | Interface text in English and Chinese |
| `single_instance.py` | Hands files to the window that is already open |
| `build.py`, `installer.iss` | Packaging for each system |
| `selftest.py`, `tests/` | Checks of the packaged app |

`--self-test VIDEO REPORT.json` plays a video, tries the main functions and writes a report. GitHub runs it on every system before a release.

Set the environment variable `FRAMESYNC_PROFILE` to any name to run with separate settings, which is useful for testing.

## License

[GPL-3.0-or-later](LICENSE). The installers bundle third-party software; see [THIRD_PARTY.md](THIRD_PARTY.md).
