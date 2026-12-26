"""What differs between Windows, macOS and Linux outside of display switching and fullscreen."""
import os
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

if IS_LINUX and getattr(sys, "frozen", False):
    # The packaged app's library path is only meant for this process (which has read it already).
    # Programs we start, such as ffmpeg or the file manager, must use the system's libraries.
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)

SUBTITLE_FONT = "Microsoft YaHei" if IS_WIN else "PingFang SC" if IS_MAC else "Noto Sans CJK SC"


def ui_family() -> str:
    """Font of the interface. Call after the QApplication exists."""
    if IS_WIN:
        return "Microsoft YaHei UI"
    from PySide6.QtGui import QFontDatabase
    return QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()


def ui_points(pt: int) -> int:
    """The same visual size everywhere: a point is 1/72 inch on macOS and 1/96 inch elsewhere."""
    return round(pt * 96 / 72) if IS_MAC else pt


def open_folder(folder: str):
    if IS_WIN:
        subprocess.Popen(["explorer", os.path.normpath(folder)])
    elif IS_MAC:
        subprocess.Popen(["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])


def show_in_folder(path: str):
    """Open the file manager with this file selected."""
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif IS_MAC:
        subprocess.Popen(["open", "-R", path])
    else:
        try:
            done = subprocess.run(
                ["busctl", "--user", "call", "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                 "org.freedesktop.FileManager1", "ShowItems", "ass", "1", Path(path).resolve().as_uri(), ""],
                timeout=5, capture_output=True).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            done = False
        if not done:
            open_folder(str(Path(path).parent))
