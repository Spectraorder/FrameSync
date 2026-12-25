"""Single-instance support: a second launch hands its files to the running player and exits.

Two players writing the same settings overwrite each other's playlist and watch history, so only
one may run per user (and per settings profile, so tests never talk to the user's real player).
Transport: a QLocalServer named pipe, private to this Windows user.
"""
import getpass
import json
import os
import re

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def server_name(profile: str) -> str:
    user = re.sub(r"[^A-Za-z0-9_.-]", "_", getpass.getuser() or "user")
    return f"FrameSyncPlayer-{profile}-{user}"


def hand_off(name: str, paths: list[str], timeout_ms: int = 500) -> bool:
    """If a player is already running, send it `paths` and return True (caller should exit)."""
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(timeout_ms):
        return False
    try:  # let the running window come to the front (we are the process the user just started)
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    except (AttributeError, OSError):
        pass
    msg = json.dumps({"paths": [os.path.abspath(p) for p in paths]}).encode("utf-8") + b"\n"
    sock.write(msg)
    sock.flush()
    if sock.bytesToWrite() > 0:
        sock.waitForBytesWritten(timeout_ms)
    sock.disconnectFromServer()
    if sock.state() != QLocalSocket.UnconnectedState:
        sock.waitForDisconnected(timeout_ms)
    return True


class InstanceServer(QObject):
    """Listens for later launches; emits the paths they were opened with (may be empty)."""
    received = Signal(list)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(name)  # clears a stale endpoint after a crash (no-op on Windows)
        self.ok = self.server.listen(name)
        self.server.newConnection.connect(self._accept)
        self._buffers = {}

    def _accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self._buffers[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._done(s))
            if sock.bytesAvailable():  # data may have arrived before the signals were connected
                self._read(sock)

    def _read(self, sock):
        self._buffers[sock] = self._buffers.get(sock, b"") + bytes(sock.readAll())
        if self._buffers[sock].endswith(b"\n"):
            self._done(sock)

    def _done(self, sock):
        if sock not in self._buffers:
            return
        data = self._buffers.pop(sock) + bytes(sock.readAll())  # whatever arrived with the disconnect
        try:
            paths = json.loads(data.decode("utf-8").strip() or "{}").get("paths", [])
        except (ValueError, UnicodeDecodeError):
            paths = []
        self.received.emit([p for p in paths if isinstance(p, str)])
        sock.deleteLater()
