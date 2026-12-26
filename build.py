"""Build FrameSync Player: icon -> PyInstaller (dist/FrameSyncPlayer) -> Inno Setup installer (installer/).

Usage:  uv run build.py
Needs:  Inno Setup 6 (ISCC.exe) for the installer step.

icon.ico is only drawn again if it has been deleted (after changing player.make_icon).
"""
import io
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import libmpv

ROOT = Path(__file__).resolve().parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
# build in a short path: deep project folders push Qt plugin paths past Windows' 260-char limit
STAGE = Path(os.environ.get("TEMP", "C:/Temp")) / "fsbuild"
DIST = STAGE / "dist" / "FrameSyncPlayer"


def make_ico():
    from PIL import Image
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 (needed for QPixmap)
    sys.path.insert(0, str(ROOT))
    from player import make_icon
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    make_icon().pixmap(256, 256).save(buf, "PNG")
    img = Image.open(io.BytesIO(bytes(buf.data())))
    img.save(ROOT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon.ico written")


def pyinstaller():
    shutil.rmtree(STAGE, ignore_errors=True)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--distpath", str(STAGE / "dist"), "--workpath", str(STAGE / "work"), "--specpath", str(STAGE),
           "--name", "FrameSyncPlayer", "--icon", str(ROOT / "icon.ico"),
           "--exclude-module", "tkinter", "--exclude-module", "unittest",
           "--add-binary", f"{libmpv.ensure()};.",   # mpv playback engine
           "--add-data", f"{ROOT / 'pyproject.toml'};.",  # the app reads its version from it
           str(ROOT / "player.py")]
    subprocess.run(cmd, check=True, cwd=ROOT)
    # trim Qt pieces this app never loads (QML/Quick stack, PDF). opengl32sw.dll stays: it is the
    # software OpenGL fallback the GPU video renderer needs on PCs without a proper GPU driver.
    qt = DIST / "_internal" / "PySide6"
    removed = 0
    for pattern in ("Qt6Quick*.dll", "Qt6Qml*.dll", "Qt6Pdf*.dll", "Qt6VirtualKeyboard*.dll",
                    "plugins/qmltooling", "plugins/multimedia/*quick*", "qml"):
        for f in qt.glob(pattern):
            removed += f.stat().st_size if f.is_file() else sum(x.stat().st_size for x in f.rglob("*") if x.is_file())
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    print(f"trimmed {removed / 1e6:.1f} MB")


def find_iscc():
    for p in (shutil.which("iscc"),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles%\Inno Setup 6\ISCC.exe")):
        if p and Path(p).exists():
            return p
    return None


def installer():
    iscc = find_iscc()
    if not iscc:
        print(f"Inno Setup (ISCC.exe) not found - skipped installer. App folder: {DIST}")
        return
    subprocess.run([iscc, "/Q", f"/DMyAppVersion={VERSION}", f"/DDistDir={DIST}", f"/O{ROOT / 'installer'}",
                    str(ROOT / "installer.iss")], check=True, cwd=ROOT)
    print("installer:", next((ROOT / "installer").glob(f"*{VERSION}.exe")))


if __name__ == "__main__":
    if not (ROOT / "icon.ico").exists():
        make_ico()
    pyinstaller()
    installer()
