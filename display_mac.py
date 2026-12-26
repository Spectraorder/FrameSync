"""macOS display modes via CoreGraphics. macOS undoes the change by itself when the player exits."""
import ctypes
from ctypes import POINTER, byref, c_bool, c_double, c_int32, c_long, c_size_t, c_uint32, c_void_p

from PySide6.QtGui import QGuiApplication

from display_common import Mode, shown_hz
from i18n import tr

CG = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
CF = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")


class CGPoint(ctypes.Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


def _declare(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, list(args)


_declare(CG, "CGMainDisplayID", c_uint32)
_declare(CG, "CGGetDisplaysWithPoint", c_int32, CGPoint, c_uint32, POINTER(c_uint32), POINTER(c_uint32))
_declare(CG, "CGDisplayCopyDisplayMode", c_void_p, c_uint32)
_declare(CG, "CGDisplayCopyAllDisplayModes", c_void_p, c_uint32, c_void_p)
_declare(CG, "CGDisplaySetDisplayMode", c_int32, c_uint32, c_void_p, c_void_p)
_declare(CG, "CGDisplayModeRetain", c_void_p, c_void_p)
_declare(CG, "CGDisplayModeRelease", None, c_void_p)
_declare(CG, "CGDisplayModeGetWidth", c_size_t, c_void_p)
_declare(CG, "CGDisplayModeGetHeight", c_size_t, c_void_p)
_declare(CG, "CGDisplayModeGetPixelWidth", c_size_t, c_void_p)
_declare(CG, "CGDisplayModeGetPixelHeight", c_size_t, c_void_p)
_declare(CG, "CGDisplayModeGetRefreshRate", c_double, c_void_p)
_declare(CG, "CGDisplayModeGetIOFlags", c_uint32, c_void_p)
_declare(CG, "CGDisplayModeGetIODisplayModeID", c_int32, c_void_p)
_declare(CG, "CGDisplayModeIsUsableForDesktopGUI", c_bool, c_void_p)
_declare(CG, "CGRestorePermanentDisplayConfiguration", None)
_declare(CF, "CFArrayGetCount", c_long, c_void_p)
_declare(CF, "CFArrayGetValueAtIndex", c_void_p, c_void_p, c_long)
_declare(CF, "CFDictionaryCreate", c_void_p, c_void_p, POINTER(c_void_p), POINTER(c_void_p), c_long, c_void_p, c_void_p)
_declare(CF, "CFRelease", None, c_void_p)

INTERLACED = 0x40  # kDisplayModeInterlacedFlag

_original = {}  # display -> the mode it had before we first changed it (a retained CGDisplayMode)


def device_for_window(widget) -> int:
    center = widget.screen().geometry().center()  # Qt and CoreGraphics share the same desktop coordinates
    ids, n = (c_uint32 * 4)(), c_uint32()
    if CG.CGGetDisplaysWithPoint(CGPoint(center.x(), center.y()), 4, ids, byref(n)) == 0 and n.value:
        return ids[0]
    return CG.CGMainDisplayID()


def device_name(device: int) -> str:
    for s in QGuiApplication.screens():
        c = s.geometry().center()
        ids, n = (c_uint32 * 4)(), c_uint32()
        if CG.CGGetDisplaysWithPoint(CGPoint(c.x(), c.y()), 4, ids, byref(n)) == 0 and device in ids[:n.value]:
            return s.name()
    return str(device)


def _to_mode(ref) -> Mode:
    hz = CG.CGDisplayModeGetRefreshRate(ref) or 60.0  # built-in 60 Hz panels report 0
    return Mode(CG.CGDisplayModeGetWidth(ref), CG.CGDisplayModeGetHeight(ref), 32, shown_hz(hz),
                bool(CG.CGDisplayModeGetIOFlags(ref) & INTERLACED), hz,
                (CG.CGDisplayModeGetPixelWidth(ref), CG.CGDisplayModeGetPixelHeight(ref)),  # Retina or not
                CG.CGDisplayModeGetIODisplayModeID(ref))


def current_mode(device: int) -> Mode:
    ref = CG.CGDisplayCopyDisplayMode(device)
    if not ref:
        raise OSError(tr("Can't read the current display mode of {0}").format(device_name(device)))
    try:
        return _to_mode(ref)
    finally:
        CG.CGDisplayModeRelease(ref)


def _each_mode(device, use):
    """Call use(ref) for every mode until it returns something, and return that."""
    # by default Retina modes hide behind their low-resolution twins
    key = c_void_p.in_dll(CG, "kCGDisplayShowDuplicateLowResolutionModes")
    true = c_void_p.in_dll(CF, "kCFBooleanTrue")
    options = CF.CFDictionaryCreate(
        None, (c_void_p * 1)(key.value), (c_void_p * 1)(true.value), 1,
        ctypes.addressof(ctypes.c_char.in_dll(CF, "kCFTypeDictionaryKeyCallBacks")),
        ctypes.addressof(ctypes.c_char.in_dll(CF, "kCFTypeDictionaryValueCallBacks")))
    array = CG.CGDisplayCopyAllDisplayModes(device, options)
    CF.CFRelease(options)
    if not array:
        return None
    try:
        for i in range(CF.CFArrayGetCount(array)):
            ref = CF.CFArrayGetValueAtIndex(array, i)
            if CG.CGDisplayModeIsUsableForDesktopGUI(ref):
                found = use(ref)
                if found is not None:
                    return found
    finally:
        CF.CFRelease(array)
    return None


def list_modes(device: int) -> list[Mode]:
    modes = set()
    _each_mode(device, lambda ref: modes.add(_to_mode(ref)))
    return sorted(modes, key=lambda m: (m.width, m.height, m.hz, m.id))


def set_mode(device: int, mode: Mode) -> bool:
    if device not in _original:
        _original[device] = CG.CGDisplayCopyDisplayMode(device)
    return bool(_each_mode(device, lambda ref: CG.CGDisplaySetDisplayMode(device, ref, None) == 0
                           if _to_mode(ref) == mode else None))


def restore(device: int) -> bool:
    ref = _original.pop(device, None)
    if ref:
        ok = CG.CGDisplaySetDisplayMode(device, ref, None) == 0
        CG.CGDisplayModeRelease(ref)
        if ok:
            return True
    CG.CGRestorePermanentDisplayConfiguration()
    return True
