"""Linux display modes: GNOME (Ubuntu's desktop, Wayland and X11) through Mutter's D-Bus interface,
other X11 desktops through xrandr. Both tools are asked fresh every time; a call takes a few milliseconds.
"""
import json
import os
import re
import subprocess

from display_common import Mode, shown_hz
from i18n import tr

BUS = ["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.DisplayConfig",
       "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig"]
TEMPORARY = "1"  # not saved to monitors.xml and no "keep these settings?" question

_original = {}  # connector -> Mode before we first changed it


def _run(cmd) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=10, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OSError(str(e)) from e
    if p.returncode:
        raise OSError((p.stderr or p.stdout).strip() or f"{cmd[0]} failed")
    return p.stdout


# ---------------------------------------------------------------------------- GNOME
class Mutter:
    @staticmethod
    def state():
        serial, monitors, logical, props = json.loads(_run(BUS + ["GetCurrentState"]))["data"]
        return serial, monitors, logical, props

    @staticmethod
    def _value(props, key, default=None):
        return props[key]["data"] if key in props else default

    @classmethod
    def _modes(cls, monitor):
        """[(Mode, scales, is it the current one)]"""
        out = []
        for mode_id, w, h, hz, _preferred_scale, scales, props in monitor[1]:
            variable = cls._value(props, "refresh-rate-mode", "fixed")
            out.append((Mode(w, h, 32, shown_hz(hz), bool(cls._value(props, "is-interlaced", False)), hz,
                             (variable,), mode_id), scales, bool(cls._value(props, "is-current", False))))
        return out

    @classmethod
    def _monitor(cls, state, device):
        for m in state[1]:
            if m[0][0] == device:
                return m
        raise OSError(tr("Can't read the current display mode of {0}").format(device))

    @classmethod
    def device(cls, screen) -> str:
        _, monitors, logical, _ = cls.state()
        connectors = [m[0][0] for m in monitors]
        if screen.name() in connectors:
            return screen.name()
        g = screen.geometry()  # Xwayland may use names of its own
        for lm in logical:
            if (lm[0], lm[1]) == (g.x(), g.y()) and lm[5]:
                return lm[5][0][0]
        return logical[0][5][0][0] if len(logical) == 1 else screen.name()

    @classmethod
    def current(cls, device) -> Mode:
        for mode, _, current in cls._modes(cls._monitor(cls.state(), device)):
            if current:
                return mode
        raise OSError(tr("Can't read the current display mode of {0}").format(device))

    @classmethod
    def modes(cls, device):
        return [m for m, _, _ in cls._modes(cls._monitor(cls.state(), device))]

    @classmethod
    def apply(cls, device, mode: Mode) -> bool:
        """Send the whole layout back with one monitor's mode changed (Mutter has no smaller request)."""
        serial, monitors, logical, props = cls.state()
        by_name = {m[0][0]: m for m in monitors}
        args = ["ApplyMonitorsConfig", "uua(iiduba(ssa{sv}))a{sv}", str(serial), TEMPORARY, str(len(logical))]
        for x, y, scale, transform, primary, members, _ in logical:
            entries = []
            for connector, *_ in members:
                monitor = by_name[connector]
                chosen = next(((m, s) for m, s, current in cls._modes(monitor)
                               if (m.id == mode.id if connector == device else current)), None)
                if chosen is None:
                    return False
                if connector == device and chosen[1]:
                    scale = min(chosen[1], key=lambda s: abs(s - scale))  # must be one the new mode lists
                entries += [connector, chosen[0].id, *cls._keep(monitor[2])]
            args += [str(x), str(y), repr(float(scale)), str(transform), "true" if primary else "false",
                     str(len(members)), *entries]
        if cls._value(props, "supports-changing-layout-mode", False) and "layout-mode" in props:
            args += ["1", "layout-mode", "u", str(cls._value(props, "layout-mode"))]
        else:
            args += ["0"]
        _run(BUS + args)
        return True

    @classmethod
    def _keep(cls, props):
        """Settings such as HDR that Mutter resets unless they are sent along, as a D-Bus a{sv}."""
        out = []
        if cls._value(props, "is-underscanning", False):
            out += ["underscanning", "b", "true"]
        for key in ("color-mode", "rgb-range"):
            if key in props:
                out += [key, "u", str(cls._value(props, key))]
        return [str(len(out) // 3), *out]


# ---------------------------------------------------------------------------- other X11 desktops
class XRandr:
    @staticmethod
    def parse(text):
        """{output: [(Mode, is it the current one)]} from `xrandr --query`"""
        outputs, modes = {}, None
        for line in text.splitlines():
            if head := re.match(r"(\S+) (connected|disconnected)", line):
                modes = outputs.setdefault(head[1], []) if head[2] == "connected" else None
            elif modes is not None and (m := re.match(r"\s+((\d+)x(\d+)(i?)\S*)\s+(.*)", line)):
                for rate, mark in re.findall(r"(\d+\.\d+)\s?([* ]?)", m[5]):
                    hz = float(rate)
                    modes.append((Mode(int(m[2]), int(m[3]), 24, shown_hz(hz), bool(m[4]), hz, (), (m[1], rate)),
                                  mark == "*"))
        return outputs

    @classmethod
    def _output(cls, device):
        modes = cls.parse(_run(["xrandr", "--query"])).get(device)
        if not modes:
            raise OSError(tr("Can't read the current display mode of {0}").format(device))
        return modes

    @staticmethod
    def device(screen) -> str:
        return screen.name()

    @classmethod
    def current(cls, device) -> Mode:
        for mode, current in cls._output(device):
            if current:
                return mode
        raise OSError(tr("Can't read the current display mode of {0}").format(device))

    @classmethod
    def modes(cls, device):
        return [m for m, _ in cls._output(device)]

    @staticmethod
    def apply(device, mode: Mode) -> bool:
        name, rate = mode.id
        _run(["xrandr", "--output", device, "--mode", name, "--rate", rate])
        return True


_backend = None


def _os():
    global _backend
    if _backend is None:
        try:
            Mutter.state()
            _backend = Mutter
        except (OSError, ValueError, KeyError):
            if os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("DISPLAY"):
                raise OSError(tr("This desktop doesn't let apps change the refresh rate")) from None
            _backend = XRandr
    return _backend


def device_for_window(widget) -> str:
    try:
        return _os().device(widget.screen())
    except OSError:
        return widget.screen().name()  # the calls below report the problem


def device_name(device: str) -> str:
    return device


def current_mode(device: str) -> Mode:
    return _os().current(device)


def list_modes(device: str) -> list[Mode]:
    return sorted(set(_os().modes(device)), key=lambda m: (m.width, m.height, m.effective_hz))


def set_mode(device: str, mode: Mode) -> bool:
    try:
        _original.setdefault(device, _os().current(device))
        return _os().apply(device, mode)
    except OSError as e:
        print(f"display: {e}")
        return False


def restore(device: str) -> bool:
    mode = _original.pop(device, None)
    if mode is None:
        return True
    try:
        return _os().apply(device, mode)
    except OSError as e:
        print(f"display: {e}")
        return False
