"""Refresh rate detection and switching: picks the mode, the system's own module does the rest.

A backend provides device_for_window(widget), device_name(device), current_mode(device),
list_modes(device), set_mode(device, mode) and restore(device), and raises OSError if it can't.
Switching is always temporary: nothing is written to the system's saved display settings.
"""
from display_common import Mode
from osinfo import IS_MAC, IS_WIN

if IS_WIN:
    import display_win as _os
elif IS_MAC:
    import display_mac as _os
else:
    import display_linux as _os

device_for_window = _os.device_for_window
device_name = _os.device_name
current_mode = _os.current_mode
list_modes = _os.list_modes
set_mode = _os.set_mode
restore = _os.restore


def choose_mode(fps: float, device, prefer_lowest: bool = False,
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
                  and m.bpp == cur.bpp and m.variant == cur.variant and not m.interlaced]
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
