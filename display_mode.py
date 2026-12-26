"""Windows display-mode (refresh rate) enumeration and switching via ctypes."""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass

from i18n import tr

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_CURRENT_SETTINGS = -1
CDS_FULLSCREEN = 0x00000004          # temporary change, auto-restored when the process exits
CDS_TEST = 0x00000002
DISP_CHANGE_SUCCESSFUL = 0
DM_DISPLAYFREQUENCY = 0x00400000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_BITSPERPEL = 0x00040000
DM_DISPLAYFLAGS = 0x00200000
DM_INTERLACED = 0x00000002
MONITOR_DEFAULTTONEAREST = 2


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODEW)]
user32.ChangeDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(DEVMODEW), wintypes.HWND,
                                            wintypes.DWORD, ctypes.c_void_p]
user32.ChangeDisplaySettingsExW.restype = wintypes.LONG
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]


@dataclass(frozen=True)
class Mode:
    width: int
    height: int
    bpp: int
    hz: int
    interlaced: bool

    @property
    def effective_hz(self) -> float:
        """Windows reports NTSC rates as 23/29/59/119...; their real value is (n+1)/1.001."""
        nxt = self.hz + 1
        if nxt % 24 == 0 or nxt % 30 == 0:
            return nxt / 1.001
        return float(self.hz)

    def __str__(self):
        return f"{self.width}x{self.height} @ {self.hz}Hz" + (" (i)" if self.interlaced else "")


def device_for_window(hwnd: int) -> str:
    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(MONITORINFOEXW)
    user32.GetMonitorInfoW(hmon, ctypes.byref(info))
    return info.szDevice


def _devmode_to_mode(dm: DEVMODEW) -> Mode:
    return Mode(dm.dmPelsWidth, dm.dmPelsHeight, dm.dmBitsPerPel, dm.dmDisplayFrequency,
                bool(dm.dmDisplayFlags & DM_INTERLACED))


def current_mode(device: str) -> Mode:
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    if not user32.EnumDisplaySettingsW(device, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        raise OSError(tr("Can't read the current display mode of {0}").format(device))
    return _devmode_to_mode(dm)


def list_modes(device: str) -> list[Mode]:
    modes, i = set(), 0
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    while user32.EnumDisplaySettingsW(device, i, ctypes.byref(dm)):
        modes.add(_devmode_to_mode(dm))
        i += 1
    return sorted(modes, key=lambda m: (m.width, m.height, m.hz))


def choose_mode(fps: float, device: str, prefer_lowest: bool = False,
                tolerance: float = 0.003) -> Mode | None:
    """Pick a mode at the current resolution whose refresh rate is an integer multiple of fps.

    Returns None if no suitable mode exists. Among matches, the highest multiple wins (or the lowest, if
    prefer_lowest), then the smallest timing error. Higher is better: 59.94 fps at 240 Hz keeps the desktop
    responsive and gives each frame several refreshes, and playback absorbs the 0.1% difference to 59.94 Hz.
    """
    if not fps or fps <= 0:
        return None
    cur = current_mode(device)
    candidates = [m for m in list_modes(device)
                  if m.width == cur.width and m.height == cur.height
                  and m.bpp == cur.bpp and not m.interlaced]
    best, best_key = None, None
    for m in candidates:
        k = round(m.effective_hz / fps)
        if k < 1:
            continue
        err = abs(m.effective_hz - k * fps) / (k * fps)
        if err > tolerance:
            continue
        key = (k if prefer_lowest else -k, round(err, 5))
        if best_key is None or key < best_key:
            best, best_key = m, key
    return best


def set_mode(device: str, mode: Mode) -> bool:
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    user32.EnumDisplaySettingsW(device, ENUM_CURRENT_SETTINGS, ctypes.byref(dm))
    dm.dmPelsWidth, dm.dmPelsHeight = mode.width, mode.height
    dm.dmBitsPerPel = mode.bpp
    dm.dmDisplayFrequency = mode.hz
    dm.dmDisplayFlags = DM_INTERLACED if mode.interlaced else 0
    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL | DM_DISPLAYFREQUENCY | DM_DISPLAYFLAGS
    if user32.ChangeDisplaySettingsExW(device, ctypes.byref(dm), None, CDS_TEST, None) != DISP_CHANGE_SUCCESSFUL:
        return False
    return user32.ChangeDisplaySettingsExW(device, ctypes.byref(dm), None,
                                           CDS_FULLSCREEN, None) == DISP_CHANGE_SUCCESSFUL


def restore(device: str) -> bool:
    """Return the device to its registry (default) mode."""
    return user32.ChangeDisplaySettingsExW(device, None, None, 0, None) == DISP_CHANGE_SUCCESSFUL
