# Third-party software

The FrameSync Player installers bundle the following. None of it is modified.

| Component | License | Source |
|---|---|---|
| Windows: libmpv (`libmpv-2.dll`), including FFmpeg, libass and other libraries | GPL-2.0-or-later / GPL-3.0 | mpv commit [`bcde6b93c`](https://github.com/mpv-player/mpv/commit/bcde6b93c), built by [shinchiro/mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake), release `20261111` |
| macOS: libmpv, FFmpeg, libass and the libraries they use | GPL-2.0-or-later / GPL-3.0 and compatible | [Homebrew](https://formulae.brew.sh/formula/mpv), the versions current when the release was built |
| Ubuntu: libmpv, FFmpeg, libass and the libraries they use | GPL-2.0-or-later / GPL-3.0 and compatible | [Ubuntu 24.04](https://packages.ubuntu.com/noble/libmpv2) |
| Qt 6 and PySide6 | LGPL-3.0 | [code.qt.io](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| python-mpv | GPL-2.0-or-later / LGPL-2.1-or-later | [jaseg/python-mpv](https://github.com/jaseg/python-mpv) |
| Python | PSF-2.0 | [python.org](https://www.python.org/downloads/source/) |

Exact versions of the Python packages are recorded in `uv.lock`. The build recipes and dependency versions for the Windows libmpv are in the mpv-winbuild-cmake repository linked above.

The Chinese text of the installer comes from [Inno Setup's translations](https://github.com/jrsoftware/issrc/tree/main/Files/Languages/Unofficial) (`vendor/ChineseSimplified.isl`, maintained by Zhenghan Yang).

FFmpeg's command-line program, which the clip feature uses, is not bundled.
