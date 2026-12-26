"""`--self-test VIDEO REPORT.json`: play a video, try the main functions, write what happened, quit.

Used by the GitHub builds to check the packaged app on systems nobody is sitting in front of. The video
should be at least 90 s long. Runs with separate settings, muted. With FRAMESYNC_TEST_UPDATE set to "close"
or "now" it instead waits for an update from a test server and installs it that way.
"""
import faulthandler
import json
import os
import platform
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QSslSocket

import display_mode as dm


def arguments(argv):
    """(video, report) if this is a test run, else None. Call before anything reads the settings."""
    if len(argv) == 4 and argv[1] == "--self-test":
        os.environ.setdefault("FRAMESYNC_PROFILE", "SelfTest")
        return Path(argv[2]).resolve(), Path(argv[3]).resolve()
    return None


class Test:
    def __init__(self, w, video, report):
        self.w, self.e, self.video, self.report = w, w.engine, video, report
        self.checks, self.info = [], {}
        w.settings.clear()
        w.watch = {}
        self.e.set_volume(0)

    def check(self, name, ok, detail=""):
        self.checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    def picture(self, name):
        """Save the window, and say how many different colours the video area shows (black = 1)."""
        shot = self.w.grab().toImage()
        shot.save(str(self.report.with_name(f"{self.report.stem}-{name}.png")))
        view = self.w.view.gl.grabFramebuffer()
        return len({view.pixel(x * view.width() // 24, y * view.height() // 24)
                    for x in range(1, 24) for y in range(1, 24)})

    def steps(self):
        """A generator: yields how many seconds to wait before going on."""
        w, e = self.w, self.e
        screen = w.screen()
        self.info.update(system=platform.platform(), qt=qVersion(), window_system=QGuiApplication.platformName(),
                         version=w.updater.version, installed=w.updater.installed, mpv=str(e.m.mpv_version),
                         screen=f"{screen.name()} {screen.size().width()}x{screen.size().height()} "
                                f"{screen.refreshRate():.3f} Hz x{screen.devicePixelRatio():g}")
        try:
            dev = dm.device_for_window(w)
            cur, modes = dm.current_mode(dev), dm.list_modes(dev)
            self.info["display"] = f"{dm.device_name(dev)}: {cur}, {len(modes)} modes, 24 fps -> {dm.choose_mode(24, dev)}"
            self.check("display modes readable", cur in modes, self.info["display"])
            self.check("setting a display mode works", dm.set_mode(dev, cur) and dm.restore(dev))
            others = [m for m in modes if (m.width, m.height, m.variant) == (cur.width, cur.height, cur.variant)
                      and m.hz != cur.hz and not m.interlaced]
            others = others or [m for m in modes if (m.width, m.height) != (cur.width, cur.height) and m.width >= 800
                                and not m.interlaced]  # at least try switching
            if others:
                dm.set_mode(dev, others[0])
                yield 2
                now = dm.current_mode(dev)
                dm.restore(dev)
                yield 2
                self.check("display mode changes and returns", now == others[0] and dm.current_mode(dev) == cur,
                           f"{cur} -> {now} -> {dm.current_mode(dev)}")
        except OSError as err:
            self.info["display"] = f"unavailable: {err}"
        self.check("secure connections available", QSslSocket.supportsSsl(), QSslSocket.sslLibraryVersionString())

        w.resize(900, 560)
        w.move(screen.geometry().center() - w.rect().center())
        w.act_auto.setChecked(True)
        w.add_paths([str(self.video)])
        for _ in range(40):
            yield 0.5
            if e.position_ms() > 500:
                break
        self.check("plays", e.is_playing() and e.position_ms() > 500, (e.position_ms(), e.duration_ms()))
        self.info["graphics"] = e.renderer
        self.info["playback"] = f"hwdec {e.m.hwdec_current}, {e.fps():g} fps, sync {e.m.video_sync}"
        self.check("picture visible", (n := self.picture("window")) > 5, f"{n} colours")
        yield 4  # time to notice that drawing is too slow here
        self.info["sync"] = e.m.video_sync
        a, t = e.position_ms(), time.monotonic()
        yield 4
        rate = (e.position_ms() - a) / 1000 / (time.monotonic() - t)
        self.check("runs at normal speed", 0.85 < rate < 1.15, f"{rate:.3f}x")
        w.toggle_play()
        yield 0.5
        a = e.position_ms()
        yield 0.7
        self.check("pause holds", not e.is_playing() and abs(e.position_ms() - a) < 60)
        w.seek_rel(5000)
        yield 1.5
        self.check("jumps 5 s", 4900 < e.position_ms() - a < 5100, e.position_ms() - a)
        w.toggle_play()

        before = w.size()
        w.toggle_fullscreen()
        yield 3
        self.check("fullscreen covers the screen", w._fs and w.width() >= screen.size().width()
                   and w.height() >= screen.size().height() - 40, (w.size().toTuple(), screen.size().toTuple()))
        self.check("picture visible in fullscreen", (n := self.picture("fullscreen")) > 5, f"{n} colours")
        w.exit_fullscreen()
        trace = []
        for i in range(24):
            yield 0.5
            trace.append(f"{i / 2 + 0.5:g}s {w.width()}x{w.height()} {w.windowState().value} {int(w._fs)}")
            if i > 13 and abs(w.height() - before.height()) < 5:
                break
        self.info["leaving fullscreen"] = " | ".join(trace)
        self.check("fullscreen ends cleanly", not w._fs and not w.isFullScreen() and w.controls.isVisible()
                   and abs(w.width() - before.width()) < 5 and abs(w.height() - before.height()) < 5, (before.toTuple(), w.size().toTuple()))

        srt = self.report.with_name("test.srt")
        srt.write_text("1\n00:00:00,000 --> 00:10:00,000\nSubtitle 字幕\n", encoding="utf-8")
        w.load_external_sub(str(srt))
        yield 1
        self.check("subtitle shows", "字幕" in (e.m.sub_text or ""), e.m.sub_text)
        self.picture("subtitle")

        w.settings.setValue("clip_dir", str(self.report.parent / "clips"))
        w.set_clip_range(1000, 3000)
        w.open_clip()
        dlg = w._clip_dlg
        dlg.rb_precise.setChecked(True)
        yield 0.5
        dlg.run()
        for _ in range(120):
            yield 0.5
            if dlg.proc is None:
                break
        out = dlg.out_path
        self.check("clip exported", out and out.exists() and out.stat().st_size > 1000, dlg.lbl_status.text())
        dlg.close()

    def update_steps(self, how):
        u, w = self.w.updater, self.w
        self.info.update(version=u.version, installed=u.installed)
        u.failed.connect(lambda e: self.info.update(error=e))
        yield 0.5
        u.auto_check()
        for _ in range(240):
            yield 0.5
            if u.setup or "error" in self.info:
                break
        self.check("update downloaded and verified", u.setup, self.info.get("error", ""))
        if u.setup and how == "now":
            self.write()  # the player quits by itself from here
            w.update_now()
            yield 120
            self.check("quit for the update", False, self.info.get("error", ""))

    def write(self):
        self.report.write_text(json.dumps({"ok": bool(self.checks) and all(c["ok"] for c in self.checks),
                                           **self.info, "checks": self.checks}, indent=1, ensure_ascii=False), encoding="utf-8")

    def run(self):
        self.trace = open(self.report.with_suffix(".trace"), "w")
        faulthandler.dump_traceback_later(120, file=self.trace)  # where it is if it hangs
        how = os.environ.get("FRAMESYNC_TEST_UPDATE")
        steps = self.update_steps(how) if how else self.steps()

        def go():
            try:
                QTimer.singleShot(int(next(steps) * 1000), go)
                return
            except StopIteration:
                pass
            except Exception:
                self.check("test ran to the end", False, traceback.format_exc()[-1500:])
            self.write()
            self.w.close()
        QTimer.singleShot(1500, go)


def start(window, video, report):
    window._self_test = Test(window, video, report)
    window._self_test.run()
