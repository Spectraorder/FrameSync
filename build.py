"""Build FrameSync Player with PyInstaller and package it for the system this runs on, into installer/.

Usage:  uv run build.py
Windows   FrameSyncPlayer-Setup-X.Y.Z.exe      needs Inno Setup 6 (ISCC.exe)
macOS     FrameSyncPlayer-X.Y.Z-macOS-*.dmg    needs Homebrew's mpv
Ubuntu    framesync-player_X.Y.Z_amd64.deb     needs libmpv2

icon.ico is only drawn again if it has been deleted (after changing player.make_icon).
"""
import io
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

import libmpv
from osinfo import IS_LINUX, IS_MAC, IS_WIN
from updater import LINUX_FOLDER, asset_name

ROOT = Path(__file__).resolve().parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
VERSION = PROJECT["version"]
# build in a short path: deep project folders push Qt plugin paths past Windows' 260-char limit
STAGE = Path(tempfile.gettempdir()) / "fsbuild"
DIST = STAGE / "dist" / "FrameSyncPlayer"
OUT = ROOT / "installer" / asset_name(VERSION)


def draw_icon(size: int, scale: float = 1.0):
    """The app icon as a PIL image; scale < 1 leaves a transparent margin."""
    from PIL import Image
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QGuiApplication
    if IS_LINUX or IS_MAC:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    draw_icon.app = QGuiApplication.instance() or QGuiApplication([])  # QPixmap needs one
    from player import make_icon
    inner = round(size * scale)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    make_icon((inner,)).pixmap(inner, inner).save(buf, "PNG")
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste(Image.open(io.BytesIO(bytes(buf.data()))), ((size - inner) // 2,) * 2)
    return img


def make_ico():
    draw_icon(256).save(ROOT / "icon.ico",
                        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon.ico written")


def pyinstaller():
    shutil.rmtree(STAGE, ignore_errors=True)
    STAGE.mkdir(parents=True)
    icon = ROOT / "icon.ico"
    if IS_MAC:
        icon = STAGE / "icon.png"
        draw_icon(1024, 0.86).save(icon)  # Mac icons have a margin
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--distpath", str(STAGE / "dist"), "--workpath", str(STAGE / "work"), "--specpath", str(STAGE),
           "--name", "FrameSyncPlayer", "--icon", str(icon),
           "--exclude-module", "tkinter", "--exclude-module", "unittest",
           "--add-binary", f"{libmpv.ensure()}{os.pathsep}.",   # mpv playback engine
           "--add-data", f"{ROOT / 'pyproject.toml'}{os.pathsep}.",  # the app reads its version from it
           *(["--osx-bundle-identifier", "io.github.spectraorder.framesync"] if IS_MAC else []),
           str(ROOT / "player.py")]
    subprocess.run(cmd, check=True, cwd=ROOT)


def trim(qt: Path, patterns):
    """Remove Qt pieces this app never loads (QML/Quick stack, PDF)."""
    removed = 0
    for pattern in patterns:
        for f in qt.glob(pattern):
            removed += f.stat().st_size if f.is_file() else sum(x.stat().st_size for x in f.rglob("*") if x.is_file())
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    print(f"trimmed {removed / 1e6:.1f} MB")


# ---------------------------------------------------------------------------- Windows
def find_iscc():
    for p in (shutil.which("iscc"),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles%\Inno Setup 6\ISCC.exe")):
        if p and Path(p).exists():
            return p
    return None


def windows_installer():
    # opengl32sw.dll stays: it is the software OpenGL fallback the GPU video renderer needs on PCs
    # without a proper GPU driver
    trim(DIST / "_internal" / "PySide6", ("Qt6Quick*.dll", "Qt6Qml*.dll", "Qt6Pdf*.dll", "Qt6VirtualKeyboard*.dll",
                                          "plugins/qmltooling", "plugins/multimedia/*quick*", "qml"))
    iscc = find_iscc()
    if not iscc:
        print(f"Inno Setup (ISCC.exe) not found - skipped installer. App folder: {DIST}")
        return
    subprocess.run([iscc, "/Q", f"/DMyAppVersion={VERSION}", f"/DDistDir={DIST}", f"/O{OUT.parent}",
                    str(ROOT / "installer.iss")], check=True, cwd=ROOT)


# ---------------------------------------------------------------------------- macOS
def mac_image():
    app = STAGE / "image" / "FrameSync Player.app"
    app.parent.mkdir()
    shutil.move(STAGE / "dist" / "FrameSyncPlayer.app", app)
    info = app / "Contents" / "Info.plist"
    plist = plistlib.loads(info.read_bytes())
    plist.update({
        "CFBundleName": "FrameSync Player", "CFBundleDisplayName": "FrameSync Player",
        "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
        "CFBundleLocalizations": ["en", "zh-Hans"], "CFBundleDevelopmentRegion": "en",
        "LSApplicationCategoryType": "public.app-category.video",
        "LSMinimumSystemVersion": platform.mac_ver()[0].split(".")[0] + ".0",  # Homebrew builds for the system it runs on
        "NSHighResolutionCapable": True,
        "CFBundleDocumentTypes": [{"CFBundleTypeName": "Video", "CFBundleTypeRole": "Viewer",
                                   "LSHandlerRank": "Alternate",
                                   "LSItemContentTypes": ["public.movie", "public.video", "org.matroska.mkv"]}]})
    info.write_bytes(plistlib.dumps(plist))
    foreign = {line.split()[0] for f in app.rglob("*") if f.is_file() and not f.is_symlink() and
               (f.suffix in (".dylib", ".so") or f.parent.name == "MacOS")
               for line in subprocess.run(["otool", "-L", f], capture_output=True, text=True).stdout.splitlines()[1:]
               if line.strip().startswith(("/opt/", "/usr/local/"))}
    if foreign:
        sys.exit(f"the app would need libraries that are not in it: {sorted(foreign)}")
    # not a Developer ID: this only makes the changed bundle valid again
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", app], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    (app.parent / "Applications").symlink_to("/Applications")
    for attempt in range(5):  # "Resource busy" now and then
        if subprocess.run(["hdiutil", "create", "-ov", "-quiet", "-volname", "FrameSync Player", "-fs", "HFS+",
                           "-format", "UDZO", "-srcfolder", app.parent, OUT]).returncode == 0:
            return
        time.sleep(5 * (attempt + 1))
    sys.exit("hdiutil failed")


# ---------------------------------------------------------------------------- Ubuntu
# These must match the graphics driver, sound server and compiler runtime of the machine the app runs on
SYSTEM_LIBS = re.compile(r"lib(stdc\+\+|gcc_s|va|va-\w+|vdpau|drm|drm_\w+|gbm|vulkan|OpenCL|GL\w*|EGL|OpenGL|"
                         r"wayland-\w+|X11|X11-xcb|xcb|asound|pulse|pulsecommon-[\d.]+|pulse-simple|pipewire-[\d.]+|jack|"
                         r"fontconfig|ssl|crypto|dbus-1|systemd|udev)\.so")

DESKTOP = """[Desktop Entry]
Type=Application
Name=FrameSync Player
Comment=Video player that matches the monitor's refresh rate to the video
Comment[zh_CN]=让显示器刷新率与视频帧率匹配的播放器
Exec=framesync-player %F
Icon=framesync-player
Terminal=false
Categories=AudioVideo;Video;Player;Qt;
StartupWMClass=framesync-player
MimeType=video/mp4;video/x-matroska;video/webm;video/quicktime;video/x-msvideo;video/mpeg;video/mp2t;video/x-flv;video/x-ms-wmv;video/3gpp;video/ogg;
"""


def linux_packages(folder: Path) -> list[str]:
    """Ubuntu packages with the libraries that files in `folder` need and `folder` doesn't have."""
    have = {f.name for f in folder.rglob("*")}
    needed = set()
    for f in folder.rglob("*"):
        if f.is_file() and not f.is_symlink() and f.open("rb").read(4) == b"\x7fELF":
            text = subprocess.run(["readelf", "-d", f], capture_output=True, text=True).stdout
            needed |= set(re.findall(r"\(NEEDED\).*\[(.+)\]", text))
    known = dict(re.findall(r"^\s+(\S+) \(.*x86-64.*\) => (\S+)$",
                            subprocess.run(["/sbin/ldconfig", "-p"], capture_output=True, text=True).stdout, re.M))
    packages = set()
    for lib in sorted(needed - have):
        if lib not in known:
            print(f"note: {lib} is needed by an optional part and not available here")
            continue
        for path in (known[lib], os.path.realpath(known[lib]), "/usr" + known[lib]):
            found = subprocess.run(["dpkg-query", "-S", path], capture_output=True, text=True).stdout
            if found:
                packages.add(found.split(":")[0])
                break
        else:
            sys.exit(f"no package owns {known[lib]}")
    return sorted(packages)


def ubuntu_package():
    internal = DIST / "_internal"
    trim(internal / "PySide6" / "Qt", ("lib/libQt6Quick*", "lib/libQt6Qml*", "lib/libQt6Pdf*", "lib/libQt6VirtualKeyboard*",
                                       "plugins/qmltooling", "plugins/platforminputcontexts/libqtvirtualkeyboard*", "qml"))
    for f in internal.glob("lib*.so*"):
        if SYSTEM_LIBS.match(f.name):
            f.unlink()
    root = STAGE / "deb"
    target = root / LINUX_FOLDER.lstrip("/")
    target.parent.mkdir(parents=True)
    shutil.copytree(DIST, target, symlinks=True)
    (root / "usr/bin").mkdir(parents=True)
    (root / "usr/bin/framesync-player").symlink_to(f"{LINUX_FOLDER}/FrameSyncPlayer")
    (root / "usr/share/applications").mkdir(parents=True)
    (root / "usr/share/applications/framesync-player.desktop").write_text(DESKTOP, encoding="utf-8")
    for size in (48, 128, 256):
        folder = root / f"usr/share/icons/hicolor/{size}x{size}/apps"
        folder.mkdir(parents=True)
        draw_icon(size).save(folder / "framesync-player.png")
    doc = root / "usr/share/doc/framesync-player"
    doc.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", doc / "copyright")
    shutil.copy(ROOT / "THIRD_PARTY.md", doc)
    libc = os.confstr("CS_GNU_LIBC_VERSION").split()[1]
    depends = [p for p in linux_packages(target) if p != "libc6"]
    # pkexec installs updates, busctl (systemd) switches the refresh rate on GNOME
    depends += [f"libc6 (>= {libc})", "libgl1-mesa-dri", "libssl3t64 | libssl3", "systemd", "pkexec | policykit-1"]
    size = sum(f.stat().st_size for f in root.rglob("*") if f.is_file() and not f.is_symlink()) // 1024
    (root / "DEBIAN").mkdir()
    (root / "DEBIAN/control").write_text(f"""Package: framesync-player
Version: {VERSION}
Architecture: amd64
Maintainer: Spectraorder <67780872+Spectraorder@users.noreply.github.com>
Installed-Size: {size}
Depends: {", ".join(depends)}
Recommends: ffmpeg, fonts-noto-cjk, x11-xserver-utils
Section: video
Priority: optional
Homepage: https://github.com/Spectraorder/FrameSync
Description: {PROJECT["description"]}
""", encoding="utf-8")
    print("depends:", ", ".join(depends))
    subprocess.run(["chmod", "-R", "u=rwX,go=rX", root], check=True)
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", root, OUT], check=True)


if __name__ == "__main__":
    if IS_WIN and not (ROOT / "icon.ico").exists():
        make_ico()
    OUT.parent.mkdir(exist_ok=True)
    pyinstaller()
    if IS_WIN:
        windows_installer()
    elif IS_MAC:
        mac_image()
    else:
        ubuntu_package()
    if OUT.exists():
        print(f"installer: {OUT} ({OUT.stat().st_size / 1e6:.0f} MB)")
