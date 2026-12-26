"""Automatic updates from the project's GitHub releases.

A newer installer is downloaded in the background and checked against the SHA-256 GitHub publishes for
it. It is installed when the player closes, or right away if the user asks. Only the installed app
updates itself; when running from source there is nothing to replace.
"""
import ctypes
import hashlib
import json
import os
import re
import sys
import tempfile
import tomllib
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

REPO = "Spectraorder/FrameSync"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
if os.environ.get("FRAMESYNC_PROFILE"):  # test profiles may use a local server
    API = os.environ.get("FRAMESYNC_UPDATE_API", API)
    DOWNLOADS = os.environ.get("FRAMESYNC_UPDATE_DOWNLOADS", DOWNLOADS)

CHECK_EVERY_MS = 24 * 3600 * 1000
MAX_TRIES = 2  # automatic attempts per version; after that only when the user asks


def app_version() -> str:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    try:
        return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "0"


def parse_version(text: str) -> tuple:
    """'v2.10.1' -> (2, 10, 1); anything else -> ()"""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return tuple(map(int, m.groups())) if m else ()


def pick_release(data: dict, current: str):
    """(version, url, sha256, size) if `data` (GitHub's release JSON) offers something newer, else None."""
    version = parse_version(str(data.get("tag_name", "")))
    if not version or version <= parse_version(current):
        return None
    name = "FrameSyncPlayer-Setup-{}.{}.{}.exe".format(*version)
    for a in data.get("assets") or []:
        digest = str(a.get("digest") or "")
        url = str(a.get("browser_download_url") or "")
        if a.get("name") == name and url.startswith(DOWNLOADS) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            return ".".join(map(str, version)), url, digest[7:], int(a.get("size") or 0)
    return None


def file_sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Updater(QObject):
    available = Signal(str)         # newer version found, not downloaded yet
    ready = Signal(str)             # downloaded and verified
    upToDate = Signal()
    failed = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.version = app_version()
        self.installed = getattr(sys, "frozen", False) and (Path(sys.executable).parent / "unins000.exe").exists()
        self.release = None          # (version, url, sha256, size)
        self.setup = None            # Path of the verified installer
        self.busy = False
        self.net = QNetworkAccessManager(self)
        self.timer = QTimer(self, interval=CHECK_EVERY_MS, timeout=self.auto_check)

    # ---------------------------------------------------------------- preferences
    @property
    def automatic(self) -> bool:
        return self.settings.value("auto_update", True, type=bool)

    def start(self):
        """Begin checking in the background, a little after startup."""
        if self.installed:
            QTimer.singleShot(5000, self.auto_check)
            self.timer.start()

    def auto_check(self):
        if self.automatic and not self.setup:
            self.check(download=True)

    # ---------------------------------------------------------------- check and download
    def _get(self, url):
        r = QNetworkRequest(QUrl(url))
        r.setRawHeader(b"User-Agent", b"FrameSyncPlayer")
        r.setTransferTimeout(30_000)  # of silence, not of total time
        r.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
        return self.net.get(r)

    def check(self, download: bool):
        if self.busy:
            return
        self.busy = True
        reply = self._get(API)

        def done():
            self.busy = False
            reply.deleteLater()
            if reply.error() != QNetworkReply.NoError:
                self.failed.emit(reply.errorString())
                return
            try:
                self.release = pick_release(json.loads(bytes(reply.readAll())), self.version)
            except (ValueError, AttributeError, TypeError) as e:
                self.failed.emit(str(e))
                return
            if not self.release:
                self.upToDate.emit()
            elif download:
                self.download()
            else:
                self.available.emit(self.release[0])
        reply.finished.connect(done)

    def download(self):
        """Fetch the installer of self.release (or reuse a finished download)."""
        if self.busy or not self.release:
            return
        version, url, sha, size = self.release
        try:
            folder = Path(tempfile.gettempdir()) / "FrameSyncPlayer"
            folder.mkdir(exist_ok=True)
            target = folder / f"FrameSyncPlayer-Setup-{version}.exe"
            for old in folder.glob("FrameSyncPlayer-Setup-*"):
                if old != target:
                    old.unlink(missing_ok=True)
            if target.exists() and file_sha256(target) == sha:
                self.setup = target
                self.ready.emit(version)
                return
            out = open(target.with_suffix(".part"), "wb")
        except OSError as e:
            self.failed.emit(str(e))
            return
        self.busy = True
        hasher = hashlib.sha256()
        reply = self._get(url)
        problem = []

        def read():
            chunk = bytes(reply.readAll())
            hasher.update(chunk)
            try:
                out.write(chunk)
            except OSError as e:
                problem.append(str(e))
                reply.abort()
            if size and out.tell() > size:
                problem.append("download is larger than announced")
                reply.abort()

        def done():
            self.busy = False
            if not problem:
                read()
            out.close()
            reply.deleteLater()
            part = target.with_suffix(".part")
            error = problem[0] if problem else (
                reply.errorString() if reply.error() != QNetworkReply.NoError else
                "checksum mismatch" if hasher.hexdigest() != sha else "")
            try:
                if error:
                    part.unlink(missing_ok=True)
                else:
                    part.replace(target)
            except OSError as e:
                error = error or str(e)
            if error:
                self.failed.emit(error)
            else:
                self.setup = target
                self.ready.emit(version)
        reply.readyRead.connect(read)
        reply.finished.connect(done)

    # ---------------------------------------------------------------- install
    def install_on_close(self) -> bool:
        """Called while the player closes: install a waiting update, unless it keeps failing."""
        if not (self.installed and self.automatic and self.setup):
            return False
        version = self.release[0]
        last, _, n = str(self.settings.value("update_tries", "")).partition(" ")
        tries = int(n) if last == version and n.isdigit() else 0
        if tries >= MAX_TRIES:
            return False
        self.settings.setValue("update_tries", f"{version} {tries + 1}")
        return self.install(relaunch=False)

    def install(self, relaunch: bool) -> bool:
        """Start the installer; the player must exit right after. False if it could not be started."""
        try:
            if not self.setup or file_sha256(self.setup) != self.release[2]:  # changed since it was checked
                self.setup = None
                return False
        except OSError:
            self.setup = None
            return False
        env = QProcessEnvironment.systemEnvironment()
        inside = str(Path(sys.executable).parent).lower()
        for key in env.keys():  # do not hand the packaged Python's settings to the installer and the new version
            if key.upper().startswith("_PYI") or key.upper() == "_MEIPASS2":
                env.remove(key)
        env.insert("PATH", os.pathsep.join(p for p in env.value("PATH").split(os.pathsep)
                                           if not p.lower().startswith(inside)))
        ctypes.windll.kernel32.SetDllDirectoryW(None)  # inherited too, and would keep our own files in use
        p = QProcess(self)
        p.setProgram(str(self.setup))
        p.setArguments(["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
                       + (["/RELAUNCH=1"] if relaunch else []))
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(tempfile.gettempdir())
        started = p.startDetached()
        return bool(started[0] if isinstance(started, tuple) else started)
