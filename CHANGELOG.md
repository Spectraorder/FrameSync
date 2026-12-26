# Changelog

[中文](CHANGELOG.zh-CN.md)

## 2.5.0

- FrameSync Player now also runs on macOS (15 or later, Apple silicon) and Ubuntu (24.04 or later). Both have the same features as on Windows, including refresh rate matching and updates. They are new and have been tested automatically, but not yet on many real computers.
- Videos no longer play in slow motion on computers that are too slow to draw every screen refresh, for example without a graphics driver.

## 2.4.0

- Automatic updates. New versions are downloaded in the background, checked, and installed when you close the player, or right away if you click the notice below the playlist. You can turn this off or check by hand in the settings menu.
- The installer follows the language of Windows when updating too.

## 2.3.0

- The player and the installer are available in English and Chinese. They follow the language of Windows; the player's settings menu lets you choose.
- The up and down arrows in the subtitle settings are visible again.

## 2.2.4

- Smoother playback. Frames now follow the monitor's refresh instead of drifting against it, which made motion uneven and could cause stutter.
- Drawing video no longer keeps the interface busy, so other activity is much less likely to cause dropped frames.
- Refresh rate matching picks the highest suitable rate. A 59.94 fps video now plays at 120 or 240 Hz where available, instead of dropping the monitor to 59 Hz.

## 2.2.3

- Fullscreen no longer shows a thin border or rounded corners.

## 2.2.2

- Only one player window opens. Opening another video hands it to the window that is already open, so two windows can no longer overwrite each other's playlist and watch history.

## 2.2.1

- Opening a folder adds it to the playlist instead of replacing what was there, and does not interrupt the current video.

## 2.2.0

- Export clips, either lossless or frame-exact, with a looping preview.
- Hold → to play at 2x speed.
- Arrow keys jump exactly 5 seconds. Faster, keyframe-aligned jumps are available as an option.
- The installer updates an existing copy in place.

## 2.1.0

- More subtitle settings: alignment, margins, background box, and an option to restyle ASS subtitles.
- Subtitle timing offset is saved per video.

## 2.0.0

- Playback now uses mpv: faster seeking, image-based subtitles, full ASS styling and HDR tone mapping.

## 1.x

- First versions: refresh rate matching, playlist with watch history, external and embedded subtitles.
