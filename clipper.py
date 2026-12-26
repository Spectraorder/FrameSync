"""Clip export: cut [start, end] out of the current video with ffmpeg.

Lossless mode mirrors the classic `ffmpeg -ss A -to B -i in -c copy out` (fast, no re-encode; the start
can snap to the previous keyframe). Precise mode re-encodes (H.264 + AAC) and cuts on the exact frame.
Output files are numbered <video name>_01.<ext>, _02 ... and never overwrite anything.
"""
import re
import shutil
from pathlib import Path

from PySide6.QtCore import QProcess, QStandardPaths, Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QRadioButton, QVBoxLayout)

from i18n import tr
from osinfo import IS_WIN, show_in_folder

COPY_FRIENDLY_EXTS = {".mp4", ".mkv", ".mov", ".m4v", ".webm", ".ts", ".m2ts", ".mts", ".avi", ".flv"}


def parse_time(text: str):
    """'1:02:03.5', '02:03', '123.4' -> milliseconds, or None if invalid."""
    t = text.strip().replace("：", ":").replace(",", ".")
    if not t:
        return None
    parts = t.split(":")
    if len(parts) > 3:
        return None
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    if any(n < 0 for n in nums):
        return None
    sec = 0.0
    for n in nums:
        sec = sec * 60 + n
    return int(round(sec * 1000))


def fmt_ms(ms: int) -> str:
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, f = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02}.{f:03}"


def find_ffmpeg(configured: str = "") -> str:
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("ffmpeg")
    if not found and not IS_WIN:  # apps started from the Dock don't get the terminal's PATH
        found = shutil.which("ffmpeg", path="/opt/homebrew/bin:/usr/local/bin:/opt/local/bin")
    return found or ""


def next_output_path(folder: Path, stem: str, ext: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "_", stem).strip() or "clip"
    for n in range(1, 1000):
        cand = folder / f"{safe}_{n:02}{ext}"
        if not cand.exists():
            return cand
    raise RuntimeError(tr("{1}_01 to {2}_999 already exist in {0}").format(folder, safe, safe))


def build_command(ffmpeg: str, src: str, out: str, start_ms: int, end_ms: int, precise: bool):
    a, b = start_ms / 1000, end_ms / 1000
    common = [ffmpeg, "-hide_banner", "-nostdin", "-n", "-progress", "pipe:1", "-nostats"]
    if precise:
        return common + ["-ss", f"{a:.3f}", "-i", src, "-t", f"{b - a:.3f}",
                         "-map", "0:v:0", "-map", "0:a?", "-sn", "-dn",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
    cmd = common + ["-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", src]
    if Path(src).suffix.lower() in (".mkv", ".webm"):
        cmd += ["-map", "0"]   # Matroska can hold every track (all audio + subtitle tracks)
    return cmd + ["-c", "copy", "-avoid_negative_ts", "make_zero", out]


class ClipDialog(QDialog):
    """Non-modal clip panel bound to the player window."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.proc = None
        self.out_path = None
        self.setWindowTitle(tr("Export clip"))
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        form = QFormLayout()
        form.setVerticalSpacing(8)
        v.addLayout(form)

        self.lbl_video = QLabel()
        self.lbl_video.setWordWrap(True)
        form.addRow(tr("Video"), self.lbl_video)

        def time_row(label, mark_slot):
            edit = QLineEdit()
            edit.setPlaceholderText(tr("h:m:s, for example 00:09:59"))
            here = QPushButton(tr("Current position"))
            here.setToolTip(tr("Use the playback position (shortcuts I / O)"))
            here.clicked.connect(mark_slot)
            row = QHBoxLayout()
            row.addWidget(edit, 1)
            row.addWidget(here)
            form.addRow(label, row)
            edit.textChanged.connect(self._times_changed)
            return edit

        self.ed_start = time_row(tr("Start"), lambda: self.win.mark_clip_start())
        self.ed_end = time_row(tr("End"), lambda: self.win.mark_clip_end())
        self.lbl_len = QLabel()
        self.lbl_len.setStyleSheet("color:#9a9aa2;")
        form.addRow("", self.lbl_len)

        self.rb_copy = QRadioButton(tr("Lossless and fast (original quality; may start at an earlier keyframe)"))
        self.rb_precise = QRadioButton(tr("Exact to the frame (re-encodes to H.264/MP4, slower)"))
        self.mode = QButtonGroup(self)
        self.mode.addButton(self.rb_copy)
        self.mode.addButton(self.rb_precise)
        mv = QVBoxLayout()
        mv.addWidget(self.rb_copy)
        mv.addWidget(self.rb_precise)
        form.addRow(tr("Mode"), mv)
        precise = self.win.settings.value("clip_precise", False, type=bool)
        (self.rb_precise if precise else self.rb_copy).setChecked(True)
        self.rb_precise.toggled.connect(lambda on: self.win.settings.setValue("clip_precise", on))

        self.ed_dir = QLineEdit()
        self.ed_dir.setReadOnly(True)
        bdir = QPushButton(tr("Change…"))
        bdir.clicked.connect(self.choose_dir)
        drow = QHBoxLayout()
        drow.addWidget(self.ed_dir, 1)
        drow.addWidget(bdir)
        form.addRow(tr("Save to"), drow)

        self.lbl_ff = QLabel()
        self.lbl_ff.setWordWrap(True)
        self.lbl_ff.setStyleSheet("color:#9a9aa2; font-size:11px;")
        bff = QPushButton(tr("Choose ffmpeg.exe…"))
        bff.clicked.connect(self.choose_ffmpeg)
        frow = QHBoxLayout()
        frow.addWidget(self.lbl_ff, 1)
        frow.addWidget(bff)
        form.addRow("FFmpeg", frow)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        v.addWidget(self.progress)
        self.lbl_status = QLabel(tr("The original video is never changed."))
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setAlignment(Qt.AlignCenter)
        v.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        self.b_preview = QPushButton(tr("Loop preview"))
        self.b_preview.setCheckable(True)
        self.b_preview.toggled.connect(self.toggle_preview)
        self.b_open = QPushButton(tr("Open folder"))
        self.b_open.clicked.connect(self.open_folder)
        self.b_play = QPushButton(tr("Play clip"))
        self.b_play.clicked.connect(self.play_clip)
        for b in (self.b_open, self.b_play):
            b.hide()
        self.b_run = QPushButton(tr("Export"))
        self.b_run.setObjectName("primary")
        self.b_run.setDefault(True)
        self.b_run.clicked.connect(self.run)
        btns.addWidget(self.b_preview)
        btns.addStretch(1)
        btns.addWidget(self.b_open)
        btns.addWidget(self.b_play)
        btns.addWidget(self.b_run)
        v.addLayout(btns)
        self.setStyleSheet("QPushButton#primary { background:#4f6ff0; color:white; padding:6px 18px; }"
                           "QPushButton#primary:hover { background:#6383ff; }"
                           "QPushButton#primary:disabled { background:#33333a; color:#777; }"
                           "QLineEdit { background:#222226; border:1px solid #33333a; border-radius:5px; padding:4px; }"
                           "QProgressBar { background:#2a2a30; border:none; border-radius:3px; }"
                           "QProgressBar::chunk { background:#6e8bff; border-radius:3px; }"
                           "QLabel, QRadioButton { background:transparent; }")

    # ---------------------------------------------------------------- state
    def refresh(self):
        w = self.win
        path = w.playlist[w.current] if 0 <= w.current < len(w.playlist) else None
        self.lbl_video.setText(Path(path).name if path else tr("(no video playing)"))
        a, b = w.clip_range
        self._set_text(self.ed_start, fmt_ms(a) if a is not None else "")
        self._set_text(self.ed_end, fmt_ms(b) if b is not None else "")
        self.ed_dir.setText(self.output_dir())
        ff = find_ffmpeg(w.settings.value("ffmpeg_path", ""))
        self.lbl_ff.setText(ff if ff else tr("FFmpeg not found: install it or choose ffmpeg.exe"))
        self.lbl_ff.setStyleSheet(f"color:{'#9a9aa2' if ff else '#ff8a8a'}; font-size:11px;")
        self._times_changed()

    @staticmethod
    def _set_text(edit, text):
        if edit.text() != text and not edit.hasFocus():
            edit.blockSignals(True)
            edit.setText(text)
            edit.blockSignals(False)

    def _times_changed(self):
        a, b = parse_time(self.ed_start.text()), parse_time(self.ed_end.text())
        # typed values become the marks (shown on the progress bar)
        self.win.set_clip_range(a, b, from_dialog=True)
        if a is None or b is None:
            self.lbl_len.setText(tr("Press I for the start and O for the end, or type the times"))
            ok = False
        elif b <= a:
            self.lbl_len.setText(tr("The end must be after the start"))
            ok = False
        else:
            dur = self.win.engine.duration_ms()
            if dur and b > dur + 500:
                self.lbl_len.setText(tr("The end is past the end of the video ({0})").format(fmt_ms(dur)))
                ok = False
            else:
                self.lbl_len.setText(tr("Clip length {0}").format(fmt_ms(b - a)))
                ok = True
        running = self.proc is not None
        self.b_run.setEnabled(ok and not running and self.win.current >= 0)
        self.b_preview.setEnabled(ok)

    def output_dir(self) -> str:
        d = self.win.settings.value("clip_dir", "")
        if not d:
            videos = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation) or str(Path.home())
            d = str(Path(videos) / tr("FrameSync Clips"))
        return d

    def choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose where to save clips"), self.output_dir())
        if d:
            self.win.settings.setValue("clip_dir", d)
            self.ed_dir.setText(d)

    def choose_ffmpeg(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("Choose ffmpeg.exe"), "", 
                                           tr("ffmpeg (ffmpeg.exe);;Programs (*.exe)") if IS_WIN else "")
        if f:
            self.win.settings.setValue("ffmpeg_path", f)
            self.refresh()

    # ---------------------------------------------------------------- preview
    def toggle_preview(self, on):
        a, b = parse_time(self.ed_start.text()), parse_time(self.ed_end.text())
        if on and a is not None and b is not None and b > a:
            self.win.engine.set_ab_loop(a, b)
            self.b_preview.setText(tr("Stop preview"))
        else:
            self.win.engine.set_ab_loop(None, None)
            self.b_preview.setText(tr("Loop preview"))

    # ---------------------------------------------------------------- export
    def run(self):
        w = self.win
        a, b = parse_time(self.ed_start.text()), parse_time(self.ed_end.text())
        if not (0 <= w.current < len(w.playlist)) or a is None or b is None or b <= a:
            return
        ff = find_ffmpeg(w.settings.value("ffmpeg_path", ""))
        if not ff:
            self.lbl_status.setText(tr("FFmpeg not found. Click “Choose ffmpeg.exe…”."))
            return
        src = w.playlist[w.current]
        precise = self.rb_precise.isChecked()
        ext = ".mp4" if precise else (Path(src).suffix.lower() if Path(src).suffix.lower() in COPY_FRIENDLY_EXTS
                                      else ".mkv")
        try:
            self.out_path = next_output_path(Path(self.output_dir()), Path(src).stem, ext)
        except (OSError, RuntimeError) as e:
            self.lbl_status.setText(tr("Can't write to that folder: {0}").format(e))
            return
        cmd = build_command(ff, src, str(self.out_path), a, b, precise)
        self._dur = (b - a) * 1000  # microseconds
        self._log = []
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.SeparateChannels)
        self.proc.readyReadStandardOutput.connect(self._on_progress)
        self.proc.readyReadStandardError.connect(
            lambda: self._log.append(bytes(self.proc.readAllStandardError()).decode("utf-8", "replace")))
        self.proc.finished.connect(self._on_finished)
        # (Qt starts console programs with CREATE_NO_WINDOW when the app has no console: no ffmpeg window)
        self.progress.setValue(0)
        self.progress.show()
        for b_ in (self.b_open, self.b_play):
            b_.hide()
        self.lbl_status.setText(tr("Exporting…") if not precise else tr("Re-encoding, please wait…"))
        self.b_run.setEnabled(False)
        self.proc.start(cmd[0], cmd[1:])

    def _on_progress(self):
        text = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        for m in re.finditer(r"out_time_(?:us|ms)=(\d+)", text):
            if self._dur > 0:
                self.progress.setValue(min(1000, int(int(m.group(1)) / self._dur * 1000)))

    def _on_finished(self, code, _status):
        ok = code == 0 and self.out_path and self.out_path.exists() and self.out_path.stat().st_size > 0
        self.proc = None
        self.progress.setValue(1000 if ok else 0)
        if ok:
            self.lbl_status.setText(tr("Done: {0}").format(self.out_path))
            for b_ in (self.b_open, self.b_play):
                b_.show()
            self.win.show_osd(f"Clip saved: {self.out_path.name}", 2500)
        else:
            tail = "".join(self._log)[-600:].strip()
            self.lbl_status.setText(tr("Export failed.") + (f"\n{tail}" if tail else ""))
            if self.out_path and self.out_path.exists() and self.out_path.stat().st_size == 0:
                try:
                    self.out_path.unlink()
                except OSError:
                    pass
        self._times_changed()

    def open_folder(self):
        if self.out_path:
            show_in_folder(str(self.out_path))

    def play_clip(self):
        if self.out_path and self.out_path.exists():
            self.win.add_paths([str(self.out_path)])

    def closeEvent(self, e):
        if self.b_preview.isChecked():
            self.b_preview.setChecked(False)
        super().closeEvent(e)
