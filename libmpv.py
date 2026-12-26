"""Finds libmpv, the playback engine, for python-mpv.

Windows: the DLL is over GitHub's 100 MB file limit, so the repository carries the upstream archive in
vendor/ and the DLL is unpacked into lib/ the first time it is needed.
macOS and Linux: the library of the system's package manager (Homebrew's mpv, Ubuntu's libmpv2).
The packaged app brings its own copy on every system.
"""
import ctypes.util
import os
import subprocess
import sys
from pathlib import Path

from osinfo import IS_MAC, IS_WIN

ROOT = Path(__file__).resolve().parent
DLL = ROOT / "lib" / "libmpv-2.dll"
NAME = "libmpv-2.dll" if IS_WIN else "libmpv.2.dylib" if IS_MAC else "libmpv.so.2"


def ensure() -> Path:
    """Path of the library on the machine that builds or runs the source."""
    if IS_WIN:
        return _unpack()
    folders = ["/opt/homebrew/lib", "/usr/local/lib"] if IS_MAC else [
        "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu", "/usr/lib64", "/usr/lib"]
    for folder in folders:
        if (Path(folder) / NAME).exists():
            return Path(folder) / NAME
    raise FileNotFoundError(f"{NAME} not found. Install it with: " +
                            ("brew install mpv" if IS_MAC else "sudo apt install libmpv2"))


def _unpack() -> Path:
    if DLL.exists():
        return DLL
    archive = next((ROOT / "vendor").glob("mpv-dev-x86_64-*.7z"), None)
    if archive is None:
        raise FileNotFoundError(f"{DLL} is missing and there is no mpv archive in {ROOT / 'vendor'}")
    DLL.parent.mkdir(exist_ok=True)
    # Windows' own tar reads .7z; other tools named tar on PATH may not
    tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    try:
        subprocess.run([str(tar), "-xf", str(archive), DLL.name], cwd=DLL.parent, check=True)
    except subprocess.CalledProcessError:
        DLL.unlink(missing_ok=True)  # never leave a half-written DLL behind
        raise
    return DLL


def prepare():
    """Make `import mpv` load the right library."""
    if getattr(sys, "frozen", False):
        path = Path(sys._MEIPASS).resolve() / NAME
    else:
        path = ensure()
    if IS_WIN:  # python-mpv searches PATH
        os.environ["PATH"] = str(path.parent) + os.pathsep + os.environ.get("PATH", "")
        os.add_dll_directory(str(path.parent))
    else:  # python-mpv asks find_library, which doesn't know our folder or Homebrew's
        system = ctypes.util.find_library
        ctypes.util.find_library = lambda name: str(path) if name == "mpv" else system(name)
