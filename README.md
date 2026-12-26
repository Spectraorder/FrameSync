# FrameSync Player

**English** | [中文](README.zh-CN.md)

A clean video player for Windows that switches your monitor's refresh rate to match the frame rate of the video, so 24 fps film plays without judder. Playback is powered by [mpv](https://mpv.io).

**[Download the latest installer](../../releases/latest)** (Windows 10/11, 64-bit)

The interface is available in English and Chinese. It follows the language of Windows, and you can change it in the settings menu (⚙ → Language).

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
- Needs [FFmpeg](https://ffmpeg.org) on your `PATH`, or pick `ffmpeg.exe` in the clip panel

## Shortcuts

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

- Windows 10 or 11, 64-bit
- An NVIDIA, AMD or Intel graphics driver with Vulkan support (any recent one has it)
- [FFmpeg](https://ffmpeg.org), only if you want to export clips

## Installing

Run the installer from the [releases page](../../releases/latest). It needs no administrator rights.

The player keeps itself up to date: it looks for a new release on GitHub once a day, downloads it in the background and installs it when you close the player. To turn this off, use ⚙ → Update automatically. Running a newer installer yourself also works. Settings and playlist are kept.

The installer is not code-signed, so Windows SmartScreen may warn you the first time. Choose **More info → Run anyway** if you trust this download.

## Running from source

You need Windows 10 or 11 and [uv](https://docs.astral.sh/uv/), which installs Python and the dependencies the first time:

```
uv run player.py
```

To build the installer, install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run:

```
uv run build.py
```

The result is written to `installer/`. Pushing a tag such as `v2.2.3` builds the installer on GitHub and publishes it as a release.

### Project layout

| File | Purpose |
|---|---|
| `player.py` | Main window, playlist, controls, subtitle settings |
| `mpv_engine.py` | Wrapper around libmpv, rendering into a Qt OpenGL view |
| `libmpv.py`, `vendor/` | The mpv library, unpacked on first use |
| `display_mode.py` | Refresh rate detection and switching |
| `win_fullscreen.py` | Borderless fullscreen |
| `clipper.py` | Clip export with FFmpeg |
| `subtitles.py` | Finds external subtitle files |
| `updater.py` | Automatic updates from GitHub releases |
| `i18n.py` | Interface text in English and Chinese |
| `single_instance.py` | Hands files to the window that is already open |
| `build.py`, `installer.iss` | Packaging with PyInstaller and Inno Setup |

Set the environment variable `FRAMESYNC_PROFILE` to any name to run with separate settings, which is useful for testing.

## License

[GPL-3.0-or-later](LICENSE). The installer bundles third-party software; see [THIRD_PARTY.md](THIRD_PARTY.md).
