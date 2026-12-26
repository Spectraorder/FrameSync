"""Fullscreen on macOS and Linux, where the window system does it well by itself (see win_fullscreen.py)."""
from PySide6.QtCore import Qt, QTimer


class QtFullscreen:
    def __init__(self):
        self.saved = None  # (window, its state before, its geometry before)

    def enter(self, window) -> bool:
        if not self.saved:
            self.saved = (window, window.windowState() & ~Qt.WindowFullScreen, window.geometry())
            window.showFullScreen()
        return True

    def exit(self) -> bool:
        if not self.saved:
            return False
        window, state, geometry = self.saved
        self.saved = None
        window.setWindowState(state)

        def settle(tries=12):
            """macOS ignores the request during its own animation, and can leave the window screen-sized."""
            if self.saved or window.isMinimized():
                return
            if window.isFullScreen():
                window.setWindowState(state)
            elif state != Qt.WindowNoState or window.size() == geometry.size():
                return
            else:
                window.setGeometry(geometry)
            if tries:
                QTimer.singleShot(700, lambda: settle(tries - 1))
        QTimer.singleShot(1200, settle)
        return True
