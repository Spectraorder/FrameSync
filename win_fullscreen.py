"""Borderless 'windowed fullscreen' done natively (the way Chrome/mpv do it).

Qt's showFullScreen() round-trips through the normal window when leaving fullscreen from a
maximized window (visible as a small-window flash), and a borderless window that exactly covers
the monitor lets some GPU drivers switch to exclusive fullscreen (black screen with OpenGL).
Here we save the window's style and rectangle, strip the whole frame, cover the monitor, and on
exit put the saved style and rectangle back in one step. The window's maximized state is never
touched, so a maximized window comes back maximized without flashing.

To stay out of exclusive fullscreen the window is one pixel larger than the monitor, on a side
where no other monitor would show it. (An earlier version kept a 1px WS_BORDER instead, which was
visible as a thin frame and made Windows 11 round the corners.)
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, wintypes.UINT]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                               ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), _ENUMPROC, wintypes.LPARAM]

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CAPTION, WS_THICKFRAME, WS_BORDER = 0x00C00000, 0x00040000, 0x00800000
WS_EX_DLGMODALFRAME, WS_EX_WINDOWEDGE, WS_EX_CLIENTEDGE, WS_EX_STATICEDGE = 0x1, 0x100, 0x200, 0x20000
SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0004, 0x0010, 0x0020
MONITOR_DEFAULTTONEAREST = 2
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWA_BORDER_COLOR = 33, 34
DWMWCP_DEFAULT, DWMWCP_DONOTROUND = 0, 1
DWMWA_COLOR_NONE = 0xFFFFFFFE


def _monitor_rects():
    out = []

    def add(_mon, _dc, r, _l):
        out.append((r[0].left, r[0].top, r[0].right, r[0].bottom))
        return True
    user32.EnumDisplayMonitors(None, None, _ENUMPROC(add), 0)
    return out


def cover_rect(mon, others):
    """`mon` grown by one pixel on a side no other monitor touches (bottom first). Rects are l, t, r, b."""
    left, top, right, bottom = mon
    for r in ((left, top, right, bottom + 1), (left, top - 1, right, bottom),
              (left, top, right + 1, bottom), (left - 1, top, right, bottom)):
        if not any(r[0] < o[2] and o[0] < r[2] and r[1] < o[3] and o[1] < r[3] for o in others if o != mon):
            return r
    return left, top, right, bottom + 1


def _dwm_set(hwnd, attr, value):
    """Best effort: these attributes only exist on Windows 11."""
    try:
        v = wintypes.DWORD(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))
    except (AttributeError, OSError):
        pass


class NativeFullscreen:
    def __init__(self):
        self.saved = None  # (hwnd, style, exstyle, RECT)

    @property
    def active(self):
        return self.saved is not None

    def enter(self, window) -> bool:
        if self.saved:
            return True
        hwnd = int(window.winId())
        h = wintypes.HWND(hwnd)
        style = user32.GetWindowLongPtrW(h, GWL_STYLE)
        ex = user32.GetWindowLongPtrW(h, GWL_EXSTYLE)
        rect = wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(rect))
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(user32.MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST), ctypes.byref(mi)):
            return False
        self.saved = (hwnd, style, ex, rect)
        _dwm_set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
        _dwm_set(hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
        user32.SetWindowLongPtrW(h, GWL_STYLE, style & ~(WS_CAPTION | WS_THICKFRAME | WS_BORDER))
        user32.SetWindowLongPtrW(h, GWL_EXSTYLE, ex & ~(WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE |
                                                         WS_EX_CLIENTEDGE | WS_EX_STATICEDGE))
        m = mi.rcMonitor
        left, top, right, bottom = cover_rect((m.left, m.top, m.right, m.bottom), _monitor_rects())
        user32.SetWindowPos(h, None, left, top, right - left, bottom - top,
                            SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        return True

    def exit(self) -> bool:
        """Restore the window. The caller re-applies its own DWM border colour (see style_title_bar)."""
        if not self.saved:
            return False
        hwnd, style, ex, r = self.saved
        self.saved = None
        h = wintypes.HWND(hwnd)
        _dwm_set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DEFAULT)
        user32.SetWindowLongPtrW(h, GWL_STYLE, style)
        user32.SetWindowLongPtrW(h, GWL_EXSTYLE, ex)
        user32.SetWindowPos(h, None, r.left, r.top, r.right - r.left, r.bottom - r.top,
                            SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        return True
