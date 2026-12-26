"""mpv playback engine (libmpv) rendered into a Qt OpenGL widget.

mpv does decoding, audio, A/V sync, scaling (high-quality profile), HDR tone mapping and all
subtitle rendering (SRT/ASS/PGS). We hand it our OpenGL context through the render API so the
picture lands in the QGraphicsView viewport and Qt items (OSD, control overlay) draw on top.

The GUI thread is also the render thread, so it must never wait for mpv: frames are drawn without
blocking until their display time, and the state the UI polls (position, pause, ...) is pushed by mpv
and read from a cache. Playback follows the display's refresh (display-resample) once its rate is known.
"""
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QOpenGLContext

import libmpv
from i18n import tr


def _add_dll_dir():
    """Make libmpv-2.dll findable: next to the frozen exe, or in ./lib when running from source."""
    if not getattr(sys, "frozen", False):
        libmpv.ensure()
    roots = [getattr(sys, "_MEIPASS", None), Path(sys.executable).parent, Path(__file__).resolve().parent]
    for r in roots:
        if not r:
            continue
        r = Path(r).resolve()
        for d in (r, r / "lib"):
            if (d / "libmpv-2.dll").exists():
                os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(d))
                return


_add_dll_dir()
import mpv  # noqa: E402  (needs PATH set first)


class MpvEngine(QObject):
    """Thin Qt-friendly wrapper. mpv events arrive on mpv's thread; signals hop to the GUI thread."""

    frameReady = Signal()       # new frame to draw -> repaint viewport
    fileLoaded = Signal()
    endOfFile = Signal()        # reached the end naturally
    errorOccurred = Signal(str)
    playbackRestart = Signal()  # playback resumed after load/seek

    def __init__(self, parent=None):
        super().__init__(parent)
        self.m = mpv.MPV(
            vo="libmpv",
            hwdec="auto-safe",
            profile="high-quality",          # spline36 / ewa scalers, dither, correct downscaling
            keep_open="no",
            idle="yes",
            input_default_bindings="no",
            input_vo_keyboard="no",
            osc="no",
            osd_level="0",
            sub_auto="no",                   # the player adds external subtitle files itself
            sub_ass_override="yes",
            hr_seek="default",               # relative (arrow-key) seeks snap to keyframes = instant
            demuxer_max_back_bytes="64MiB",  # keep recent data cached so back-seeks are instant too
            cache="yes",
            audio_display="no",
            log_handler=None,
        )
        self._state = {"time-pos": None, "duration": None, "pause": False, "idle-active": True}
        for name in self._state:
            self.m.observe_property(name, self._on_property)
        self._display_fps = 0.0
        self._paced = False       # following the display's refresh right now
        self._last_swap = 0.0
        self.ctx = None
        self._get_proc = mpv.MpvGlGetProcAddressFn(self._proc_address)

        @self.m.event_callback("file-loaded")
        def _fl(_e):
            self.fileLoaded.emit()

        @self.m.event_callback("end-file")
        def _ef(e):
            try:
                data = e.data
                reason = getattr(data, "reason", None)
                err = getattr(data, "error", 0)
            except Exception:
                reason, err = None, 0
            if reason == mpv.MpvEventEndFile.EOF:
                self.endOfFile.emit()
            elif reason == mpv.MpvEventEndFile.ERROR:
                self.errorOccurred.emit(tr("Can't play this file (mpv error {0})").format(err))

        @self.m.event_callback("playback-restart")
        def _pr(_e):
            self.playbackRestart.emit()

    def _on_property(self, name, value):
        self._state[name] = value  # on mpv's thread; a dict store is atomic

    # ---------------------------------------------------------------- GL
    @staticmethod
    def _proc_address(_ctx, name):
        c = QOpenGLContext.currentContext()
        if c is None:
            return 0
        addr = c.getProcAddress(name.decode() if isinstance(name, bytes) else name)
        return int(addr or 0)

    def render(self, fbo: int, w: int, h: int):
        """Call with the GL context current (inside native painting)."""
        if self.ctx is None:
            self.ctx = mpv.MpvRenderContext(self.m, "opengl",
                                            opengl_init_params={"get_proc_address": self._get_proc})
            self.ctx.update_cb = self.frameReady.emit
        self.ctx.render(flip_y=True, opengl_fbo={"w": w, "h": h, "fbo": fbo}, block_for_target_time=False)

    def report_swap(self):
        """Call after every buffer swap: mpv derives the display's timing from it."""
        self._last_swap = time.monotonic()
        if self.ctx is not None:
            self.ctx.report_swap()
        if self._display_fps and not self._paced:
            self._set_paced(True)

    def check_presented(self):
        """Call regularly. Without swaps (minimized window, locked screen) display pacing would hold
        playback back, sound included, so fall back to the audio clock until frames are shown again."""
        if self._paced and self.is_playing() and time.monotonic() - self._last_swap > 0.5:
            self._set_paced(False)

    def _set_paced(self, on: bool):
        self._paced = on
        self.m.video_sync = "display-resample" if on else "audio"

    def set_display_fps(self, hz: float):
        """Refresh rate of the display the picture is on. Frames are then paced by its refresh, with
        audio resampled by a fraction of a percent, instead of drifting against it (uneven motion)."""
        self._display_fps = hz if hz and hz > 1 else 0.0
        self.m.override_display_fps = self._display_fps
        self._last_swap = time.monotonic()
        self._set_paced(bool(self._display_fps))

    def release_gl(self):
        if self.ctx is not None:
            self.ctx.free()
            self.ctx = None

    # ---------------------------------------------------------------- playback
    def load(self, path: str, start_sec: float = 0.0, paused: bool = True):
        self.m.pause = self._state["pause"] = paused
        self._state.update({"time-pos": None, "duration": None, "idle-active": False})
        opts = {"start": f"{start_sec:.3f}"} if start_sec > 0 else {}
        self.m.loadfile(path, "replace", **opts)

    def stop(self):
        self.m.command("stop")
        self._state["idle-active"] = True

    def has_media(self) -> bool:
        return not self._state["idle-active"]

    def is_playing(self) -> bool:
        return self.has_media() and not self._state["pause"]

    def play(self):
        self._last_swap = time.monotonic()  # nothing was drawn while paused
        self.m.pause = self._state["pause"] = False

    def pause(self):
        self.m.pause = self._state["pause"] = True

    def position_ms(self) -> int:
        t = self._state["time-pos"]
        return int(t * 1000) if t else 0

    def duration_ms(self) -> int:
        d = self._state["duration"]
        return int(d * 1000) if d else 0

    def seek_abs(self, ms: int, exact=True):
        if self.has_media():
            self.m.command("seek", ms / 1000.0, "absolute+exact" if exact else "absolute+keyframes")

    exact_seeks = True  # arrow-key jumps land exactly (+5s means +5s); False = snap to keyframes (faster)

    def seek_rel(self, sec: float):
        if self.has_media():
            self.m.command("seek", sec, "relative+exact" if self.exact_seeks else "relative+keyframes")

    def set_speed(self, x: float):
        self.m.speed = x

    def set_ab_loop(self, a_ms, b_ms):
        """Loop [a, b] (clip preview); None clears the loop."""
        if a_ms is None or b_ms is None:
            self.m["ab-loop-a"] = "no"
            self.m["ab-loop-b"] = "no"
            return
        self.m["ab-loop-a"] = a_ms / 1000
        self.m["ab-loop-b"] = b_ms / 1000
        self.seek_abs(a_ms)
        self.play()

    def fps(self) -> float:
        for prop in ("container_fps", "estimated_vf_fps"):
            try:
                v = getattr(self.m, prop)
                if v and v > 1:
                    return float(v)
            except Exception:
                pass
        return 0.0

    # ---------------------------------------------------------------- audio
    def set_volume(self, v: int):
        self.m.volume = max(0, min(100, int(v)))

    def set_muted(self, on: bool):
        self.m.mute = bool(on)

    def is_muted(self) -> bool:
        return bool(self.m.mute)

    # ---------------------------------------------------------------- subtitles
    def sub_tracks(self):
        return [t for t in (self.m.track_list or []) if t.get("type") == "sub"]

    def selected_sid(self):
        sid = self.m.sid
        return None if sid in (False, "no", None) else sid

    def select_sub(self, sid):
        self.m.sid = "no" if sid is None else sid

    def add_sub(self, path: str, select=True):
        self.m.command("sub-add", path, "select" if select else "auto")

    def set_sub_delay(self, ms: int):
        self.m.sub_delay = ms / 1000.0

    def apply_sub_style(self, s: dict):
        """Our style dict -> mpv properties.

        Sizes are px at 1080p, margins are % of the picture (vertical: of the height, horizontal: of the
        width); mpv measures in 'scaled pixels' where the picture is 720 high (1280 wide at 16:9).
        """
        k = 720 / 1080
        props = {
            "sub-font": s["family"],
            "sub-font-size": max(8, round(s["size"] * k)),
            "sub-bold": bool(s["bold"]),
            "sub-color": s["color"],
            "sub-border-color": s["outline_color"],
            "sub-border-size": round(s["outline"] * k, 2),
            "sub-align-y": s.get("align_y", "bottom"),
            "sub-margin-y": max(0, round(s["margin"] / 100 * 720)),
            "sub-align-x": s.get("align_x", "center"),
            "sub-margin-x": max(0, round(s.get("margin_x", 3) / 100 * 1280)),
            "sub-ass-override": "force" if s.get("ass_override") else "yes",
        }
        if s.get("background"):
            alpha = max(0, min(255, round(s.get("back_opacity", 60) / 100 * 255)))
            props["sub-border-style"] = "background-box"
            props["sub-back-color"] = f"#{alpha:02X}{s.get('back_color', '#000000').lstrip('#').upper()}"
        else:
            props["sub-border-style"] = "outline-and-shadow"
        for name, value in props.items():
            try:
                self.m[name] = value
            except Exception as e:  # an option renamed in some mpv build must not break the rest
                print(f"mpv: cannot set {name}={value!r}: {e}")

    def terminate(self):
        try:
            self.release_gl()
        finally:
            self.m.terminate()
