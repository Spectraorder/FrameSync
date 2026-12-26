"""FrameSync Player: a clean video player that matches the monitor's refresh rate to the video."""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import (QPropertyAnimation, QSize, QEasingCurve, QEvent, QPointF, QVariantAnimation, QRectF, QSettings, Qt, QTimer)
from PySide6.QtGui import (QAction, QActionGroup, QDesktopServices, QColor, QCursor, QGuiApplication, QIcon, QLinearGradient, QPixmap, QFont, QFontDatabase, QFontMetricsF, QKeySequence, QPainter, QPainterPath,
                           QPen, QShortcut)
from PySide6.QtCore import QLocale, QUrl
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QAbstractSpinBox, QLineEdit, QComboBox, QGraphicsOpacityEffect, QApplication, QCheckBox, QColorDialog, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFontComboBox, QFormLayout, QGraphicsItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton,
                               QSizePolicy, QSlider, QSpinBox, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

import display_mode as dm
import i18n
import icons
from i18n import tr
from mpv_engine import MpvEngine
from clipper import ClipDialog, fmt_ms
from subtitles import SUB_EXTS, find_external_subs
import selftest
from single_instance import InstanceServer, hand_off, server_name
from osinfo import IS_LINUX, IS_MAC, IS_WIN, SUBTITLE_FONT, open_folder, show_in_folder, ui_family, ui_points
from updater import Updater

if IS_WIN:
    from win_fullscreen import NativeFullscreen
else:
    from qt_fullscreen import QtFullscreen as NativeFullscreen

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts", ".m2ts",
              ".mts", ".mpg", ".mpeg", ".3gp", ".rmvb", ".vob", ".ogv"}
# Windows icon-font glyphs (Segoe Fluent Icons on Win11, MDL2 Assets on Win10); elsewhere icons.py draws them
IC = dict(play="\ue768", pause="\ue769", prev="\ue892", next="\ue893", vol="\ue767", mute="\ue74f",
          gear="\ue713", list="\ue8fd", full="\ue740", folder="\ue8b7", add="\ue710", trash="\ue74d",
          close="\ue711", check="\ue73e", down="\ue70d", left="\ue76b", right="\ue76c", exitfull="\ue73f", cut="\ue8c6")


def icon_font(pt: int) -> QFont:
    fams = QFontDatabase.families()
    f = QFont(next((n for n in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if n in fams), "Segoe UI Symbol"))
    f.setPointSize(pt)
    return f


def style_title_bar(hwnd: int, caption="#141416", text="#c8c8d0", border="#2a2a30"):
    """Dark native title bar via DWM (Windows 11 colours; Windows 10 falls back to dark mode)."""
    try:
        import ctypes
        dwm = ctypes.windll.dwmapi

        def setattr_(attr, value):
            v = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))

        def colorref(hex_):
            c = QColor(hex_)
            return c.red() | (c.green() << 8) | (c.blue() << 16)

        setattr_(20, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE
        setattr_(35, colorref(caption))  # DWMWA_CAPTION_COLOR
        setattr_(36, colorref(text))  # DWMWA_TEXT_COLOR
        setattr_(34, colorref(border))  # DWMWA_BORDER_COLOR
    except (AttributeError, OSError):
        pass


def make_icon(sizes=(16, 24, 32, 48, 64, 128, 256)) -> QIcon:
    """App icon: gradient tile + play triangle inside a 'sync' arc (frame-rate matching)."""
    icon = QIcon()
    for size in sizes:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 256, size / 256)
        g = QLinearGradient(0, 0, 256, 256)
        g.setColorAt(0, QColor("#5b7cff"))
        g.setColorAt(1, QColor("#9b5cff"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
        # sync arc with arrow head
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 150), 14, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(48, 48, 160, 160), 75 * 16, 290 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 150))
        arrow = QPainterPath()
        arrow.moveTo(138, 30)
        arrow.lineTo(138, 72)
        arrow.lineTo(174, 51)
        arrow.closeSubpath()
        p.drawPath(arrow)
        # play triangle (rounded corners)
        tri = QPainterPath()
        tri.moveTo(110, 92)
        tri.lineTo(110, 164)
        tri.lineTo(170, 128)
        tri.closeSubpath()
        p.setPen(QPen(QColor("white"), 16, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("white"))
        p.drawPath(tri)
        p.end()
        icon.addPixmap(pm)
    return icon


def draw_glyph(p: QPainter, ch: str, center: QPointF, px: float, color):
    """Draw an icon-font glyph centred on its actual ink bounds (fonts don't centre glyphs reliably)."""
    if IS_WIN:
        f = icon_font(10)
        f.setPixelSize(max(1, round(px)))
        path = QPainterPath()
        path.addText(0, 0, f, ch)
    else:
        path = icons.path(next(name for name, c in IC.items() if c == ch), px)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(center - path.boundingRect().center())
    p.fillPath(path, QColor(color))
    p.restore()


def glyph_pixmap(ch: str, px: float, color, box: int) -> QPixmap:
    screen = QGuiApplication.primaryScreen()
    dpr = screen.devicePixelRatio() if screen else 1.0
    pm = QPixmap(round(box * dpr), round(box * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_glyph(p, ch, QPointF(box / 2, box / 2), px, color)
    p.end()
    return pm


def set_glyph(btn, ch: str, px: float = 16, normal="#b8b8c0", hover="#ffffff", box: int = 20):
    icon = QIcon()
    icon.addPixmap(glyph_pixmap(ch, px, normal, box), QIcon.Normal)
    icon.addPixmap(glyph_pixmap(ch, px, hover, box), QIcon.Active)
    btn.setText("")
    btn.setIcon(icon)
    btn.setIconSize(QSize(box, box))
    btn.setAutoRaise(True)
    btn.setToolButtonStyle(Qt.ToolButtonIconOnly)


def style_sheet() -> str:
    """STYLE_SHEET with its arrow images. Qt style sheets only take images as files, so draw them once."""
    css = STYLE_SHEET if IS_WIN else STYLE_SHEET.replace("'Segoe UI'", f"'{ui_family()}'")
    try:
        folder = Path(tempfile.gettempdir()) / "FrameSyncPlayer"
        folder.mkdir(exist_ok=True)
    except OSError:
        return css  # no arrows, but the player still starts
    for name, points in (("ARROW_UP", ((4, 26), (20, 10), (36, 26))), ("ARROW_DOWN", ((4, 14), (20, 30), (36, 14)))):
        pm = QPixmap(40, 40)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#c8c8d0"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(x, y) for x, y in points])
        p.end()
        file = folder / f"{name.lower()}.png"
        pm.save(str(file))
        css = css.replace(name, f'"{file.as_posix()}"')
    return css


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def fmt_time(ms: int) -> str:
    s = max(0, ms // 1000)
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"


def parse_rate(r: str) -> float:
    try:
        n, d = r.split("/")
        return float(n) / float(d) if float(d) else 0.0
    except (ValueError, AttributeError):
        return 0.0


# ----------------------------------------------------------------------------- subtitle rendering
class OsdText(QGraphicsItem):
    """Top-left status text: white with a dark outline so it reads on any picture."""

    def __init__(self):
        super().__init__()
        self._text, self._path, self._rect = "", QPainterPath(), QRectF()
        self.font = QFont(ui_family())
        self.font.setPixelSize(20)
        self.font.setBold(True)
        self.setZValue(20)

    def text(self):
        return self._text

    def setText(self, text):
        if text == self._text:
            return
        self.prepareGeometryChange()
        self._text = text
        path = QPainterPath()
        fm = QFontMetricsF(self.font)
        y = 0.0
        for line in text.split("\n") if text else []:
            path.addText(0, y + fm.ascent(), self.font, line)
            y += fm.lineSpacing()
        self._path = path
        self._rect = path.boundingRect().adjusted(-4, -4, 4, 4)
        self.update()

    def boundingRect(self):
        return self._rect

    def paint(self, p, *_):
        if self._path.isEmpty():
            return
        p.setRenderHint(QPainter.Antialiasing)
        p.strokePath(self._path, QPen(QColor(0, 0, 0, 200), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(self._path, QColor("#ffffff"))


def use_modern_gl(fmt: QSurfaceFormat):
    """macOS gives OpenGL 2.1 unless asked, too old for mpv's better scalers."""
    fmt.setVersion(4, 1)
    fmt.setProfile(QSurfaceFormat.CoreProfile)


class VideoView(QGraphicsView):
    """Video is drawn on the GPU as the view background; subtitles/OSD are scene items on top."""

    def __init__(self, on_resize, on_double_click):
        super().__init__()
        gl = QOpenGLWidget()
        fmt = QSurfaceFormat()
        fmt.setSamples(4)          # smooth subtitle outlines on the GL paint engine
        fmt.setSwapInterval(1)     # vsync
        if IS_MAC:
            use_modern_gl(fmt)
        gl.setFormat(fmt)
        self.setViewport(gl)
        self.gl = gl
        self.engine = None
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setScene(QGraphicsScene(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self._on_resize, self._on_dbl = on_resize, on_double_click
        self.on_click = None
        self.on_wheel = None

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("black"))
        if self.engine is None:
            return
        dpr = self.viewport().devicePixelRatioF()
        ctx = self.gl.context()
        if ctx is not None and getattr(self, "_ctx_hooked", None) is not ctx:
            # free mpv's GL objects if Qt ever recreates the context (e.g. window re-creation)
            ctx.aboutToBeDestroyed.connect(self.engine.release_gl)
            self._ctx_hooked = ctx
        painter.beginNativePainting()
        self.engine.render(self.gl.defaultFramebufferObject(),
                           round(self.viewport().width() * dpr), round(self.viewport().height() * dpr))
        painter.endNativePainting()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.scene().setSceneRect(0, 0, self.viewport().width(), self.viewport().height())
        self._on_resize()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.on_click:
            self.on_click()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._on_dbl()

    def wheelEvent(self, e):
        if self.on_wheel:
            self.on_wheel(e.angleDelta().y())
        e.accept()


class SeekSlider(QSlider):
    """Slider that jumps to the clicked position and highlights the clip range (I / O marks)."""
    clip = (None, None)

    def set_clip(self, a, b):
        self.clip = (a, b)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        a, b = self.clip
        if (a is None and b is None) or self.maximum() <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        span = self.width() - 12
        x = lambda v: 6 + span * min(max(v, 0), self.maximum()) / self.maximum()  # noqa: E731
        y = self.height() / 2
        if a is not None and b is not None and b > a:
            p.fillRect(QRectF(x(a), y - 4, x(b) - x(a), 8), QColor(255, 196, 64, 150))
        for v in (a, b):
            if v is not None:
                p.fillRect(QRectF(x(v) - 1.5, y - 8, 3, 16), QColor("#ffc440"))
        p.end()
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(e.position().x()), self.width())
            self.setValue(v)
            self.sliderMoved.emit(v)
        super().mousePressEvent(e)


# ----------------------------------------------------------------------------- subtitle settings dialog
class ColorButton(QPushButton):
    def __init__(self, color: QColor, on_change):
        super().__init__()
        self.color, self._cb = QColor(color), on_change
        self.setFixedWidth(60)
        self.clicked.connect(self._pick)
        self._refresh()

    def _refresh(self):
        self.setStyleSheet(f"background:{self.color.name()}; border:1px solid #666; border-radius:4px; min-height:20px")

    def set_color(self, c):
        self.color = QColor(c)
        self._refresh()

    def _pick(self):
        c = QColorDialog.getColor(self.color, self, tr("Choose a color"))
        if c.isValid():
            self.color = c
            self._refresh()
            self._cb()


class SubtitleSettingsDialog(QDialog):
    """Live-applied subtitle style, position and timing. Delay is per video and saved automatically."""

    def __init__(self, win: "Player"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(tr("Subtitle settings"))
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        form.setVerticalSpacing(8)

        def section(title):
            lbl = QLabel(title)
            lbl.setStyleSheet("color:#9aa6d8; font-weight:bold; padding-top:8px; background:transparent;")
            form.addRow(lbl)

        # text
        section(tr("Text"))
        self.font_box = QFontComboBox()
        self.size = QSpinBox(minimum=10, maximum=200, suffix=" px (1080p)")
        self.bold = QCheckBox(tr("Bold"))
        self.color = ColorButton(QColor("#ffffff"), self.apply)
        form.addRow(tr("Font"), self.font_box)
        form.addRow(tr("Size"), self.size)
        form.addRow("", self.bold)
        form.addRow(tr("Text color"), self.color)

        # outline & background
        section(tr("Outline and background"))
        self.ocolor = ColorButton(QColor("#000000"), self.apply)
        self.outline = QDoubleSpinBox(minimum=0, maximum=10, singleStep=0.5)
        self.background = QCheckBox(tr("Show a background box (easier to read on bright scenes)"))
        self.bcolor = ColorButton(QColor("#000000"), self.apply)
        self.bopacity = QSpinBox(minimum=0, maximum=100, singleStep=10, suffix=tr(" % opaque"))
        brow = QHBoxLayout()
        brow.addWidget(self.bcolor)
        brow.addWidget(self.bopacity, 1)
        form.addRow(tr("Outline color"), self.ocolor)
        form.addRow(tr("Outline width"), self.outline)
        form.addRow("", self.background)
        form.addRow(tr("Background box"), brow)

        # position
        section(tr("Position"))
        self.align_y = QComboBox()
        self.align_y.addItem(tr("Bottom"), "bottom")
        self.align_y.addItem(tr("Top"), "top")
        self.margin = QSpinBox(minimum=0, maximum=80, suffix=tr(" % of picture height"))
        self.align_x = QComboBox()
        self.align_x.addItem(tr("Center"), "center")
        self.align_x.addItem(tr("Left"), "left")
        self.align_x.addItem(tr("Right"), "right")
        self.margin_x = QSpinBox(minimum=0, maximum=45, suffix=tr(" % of picture width"))
        self.margin_x.setToolTip(tr("Distance from the left or right edge (when aligned left or right)"))
        form.addRow(tr("Vertical position"), self.align_y)
        form.addRow(tr("Distance from top/bottom"), self.margin)
        form.addRow(tr("Horizontal alignment"), self.align_x)
        form.addRow(tr("Distance from left/right"), self.margin_x)

        # timing
        section(tr("Timing"))
        self.delay = QDoubleSpinBox(minimum=-600, maximum=600, singleStep=0.05, decimals=2, suffix=tr(" s"))
        self.delay.setToolTip(tr("Positive = subtitles later, negative = earlier"))
        form.addRow(tr("Subtitle delay"), self.delay)
        steps = QHBoxLayout()
        steps.setSpacing(4)
        for label, d in (("−1s", -1.0), ("−0.1s", -0.1), ("+0.1s", 0.1), ("+1s", 1.0)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, d=d: self.delay.setValue(round(self.delay.value() + d, 2)))
            steps.addWidget(b)
        reset = QPushButton(tr("Reset"))
        reset.clicked.connect(lambda: self.delay.setValue(0))
        steps.addWidget(reset)
        form.addRow("", steps)
        self.delay_note = QLabel()
        self.delay_note.setStyleSheet("color:#7a7a84; font-size:11px; background:transparent;")
        self.delay_note.setWordWrap(True)
        form.addRow("", self.delay_note)

        # advanced
        section(tr("Advanced"))
        self.ass_override = QCheckBox(tr("Use this style and position for ASS subtitles too"))
        self.ass_override.setToolTip(tr("ASS subtitles bring their own fonts and layout; tick this to override them"))
        form.addRow("", self.ass_override)

        btns = QDialogButtonBox(QDialogButtonBox.Close)
        btns.button(QDialogButtonBox.Close).setText(tr("Close"))
        restore = btns.addButton(tr("Restore defaults"), QDialogButtonBox.ResetRole)
        restore.clicked.connect(self.restore_defaults)
        btns.rejected.connect(self.close)
        form.addRow(btns)

        self._loading = True
        self.load_values()
        self._loading = False
        self.font_box.currentFontChanged.connect(self.apply)
        for w in (self.size, self.margin, self.margin_x, self.bopacity):
            w.valueChanged.connect(self.apply)
        self.outline.valueChanged.connect(self.apply)
        for w in (self.bold, self.background, self.ass_override):
            w.toggled.connect(self.apply)
        for w in (self.align_y, self.align_x):
            w.currentIndexChanged.connect(self.apply)
        self.delay.valueChanged.connect(self._delay_changed)

    def load_values(self):
        s = self.win.sub_style
        self.font_box.setCurrentFont(QFont(s["family"]))
        self.size.setValue(s["size"])
        self.bold.setChecked(s["bold"])
        self.color.set_color(s["color"])
        self.ocolor.set_color(s["outline_color"])
        self.outline.setValue(s["outline"])
        self.background.setChecked(s["background"])
        self.bcolor.set_color(s["back_color"])
        self.bopacity.setValue(s["back_opacity"])
        self.align_y.setCurrentIndex(max(0, self.align_y.findData(s["align_y"])))
        self.margin.setValue(s["margin"])
        self.align_x.setCurrentIndex(max(0, self.align_x.findData(s["align_x"])))
        self.margin_x.setValue(s["margin_x"])
        self.ass_override.setChecked(s["ass_override"])
        self.sync_delay()
        self._update_enabled()

    def sync_delay(self):
        """Reflect the player's current delay (also called after Z/X or when the video changes)."""
        self.delay.blockSignals(True)
        self.delay.setValue(self.win.sub_delay / 1000)
        self.delay.blockSignals(False)
        name = Path(self.win.playlist[self.win.current]).name if 0 <= self.win.current < len(self.win.playlist) else None
        self.delay_note.setText(tr("Applies to this video only, saved automatically: {0}").format(name) if name else tr("Open a video to adjust it; saved separately for each video"))

    def _update_enabled(self):
        self.bcolor.setEnabled(self.background.isChecked())
        self.bopacity.setEnabled(self.background.isChecked())
        self.margin_x.setEnabled(self.align_x.currentData() != "center")

    def _delay_changed(self, v):
        self.win.set_sub_delay(int(round(v * 1000)))

    def apply(self, *_):
        if self._loading:
            return
        self._update_enabled()
        self.win.sub_style.update(
            family=self.font_box.currentFont().family(), size=self.size.value(), bold=self.bold.isChecked(),
            color=self.color.color.name(), outline_color=self.ocolor.color.name(), outline=self.outline.value(),
            background=self.background.isChecked(), back_color=self.bcolor.color.name(),
            back_opacity=self.bopacity.value(), align_y=self.align_y.currentData(), margin=self.margin.value(),
            align_x=self.align_x.currentData(), margin_x=self.margin_x.value(),
            ass_override=self.ass_override.isChecked())
        self.win.apply_sub_style()

    def restore_defaults(self):
        self.win.sub_style = dict(DEFAULT_STYLE)
        self._loading = True
        self.load_values()
        self._loading = False
        self.win.apply_sub_style()


# ----------------------------------------------------------------------------- playlist rows
ROLE_KIND = Qt.UserRole        # 'hdr' (folder header) or 'vid'
ROLE_VAL = Qt.UserRole + 1     # folder path, or index into Player.playlist
WATCHED_AT = 0.92  # fraction of duration after which a video counts as watched


class PlaylistDelegate(QStyledItemDelegate):
    """Draws each entry with a status mark and brightness that reflects watch state."""
    ACCENT = QColor("#6e8bff")

    def __init__(self, win: "Player"):
        super().__init__(win.list)
        self.win = win
        self.f_title = QFont(ui_family())
        self.f_title.setPixelSize(13)
        self.f_title_b = QFont(self.f_title)
        self.f_title_b.setBold(True)
        self.f_meta = QFont(ui_family())
        self.f_meta.setPixelSize(11)

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), 30 if idx.data(ROLE_KIND) == "hdr" else 44)

    def _paint_header(self, p, opt, idx):
        w = self.win
        folder = idx.data(ROLE_VAL)
        members = [i for i, x in enumerate(w.playlist) if str(Path(x).parent) == folder]
        seen = sum(1 for i in members if w.watch.get(w.playlist[i], {}).get("done"))
        collapsed = folder in w.collapsed
        r = QRectF(opt.rect).adjusted(0, 3, 0, -1)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if opt.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#1b1b20"))
            p.drawRoundedRect(r, 7, 7)
        draw_glyph(p, IC["right"] if collapsed else IC["down"], QPointF(r.left() + 14, r.center().y()), 10, "#8a8a94")
        has_current = 0 <= w.current < len(w.playlist) and w.current in members
        p.setFont(self.f_title_b)
        p.setPen(QColor("#e4e4ea") if has_current else QColor("#c4c4cc"))
        count = tr("{0}/{1} watched").format(seen, len(members))
        count_w = QFontMetricsF(self.f_meta).horizontalAdvance(count) + 2
        name_r = QRectF(r.left() + 30, r.top(), r.width() - 30 - count_w - 48, r.height())
        p.drawText(name_r, Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(self.f_title_b).elidedText(idx.data(Qt.DisplayRole), Qt.ElideMiddle, name_r.width()))
        p.setFont(self.f_meta)
        p.setPen(QColor("#6a6a74"))
        p.drawText(QRectF(r.right() - 38 - count_w, r.top(), count_w, r.height()), Qt.AlignRight | Qt.AlignVCenter, count)
        p.restore()

    def paint(self, p: QPainter, opt, idx):
        w = self.win
        if idx.data(ROLE_KIND) == "hdr":
            return self._paint_header(p, opt, idx)
        row = idx.data(ROLE_VAL)
        if row is None or row >= len(w.playlist):
            return
        path = w.playlist[row]
        st = w.watch.get(path, {})
        dur, pos = st.get("dur", 0), st.get("pos", 0)
        frac = pos / dur if dur else 0.0
        current, done = row == w.current, st.get("done", False)
        playing = current and w.engine.is_playing()
        hover = bool(opt.state & QStyle.State_MouseOver)

        r = QRectF(opt.rect).adjusted(12, 1, 0, -1)   # indented under its folder header
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if current:
            p.setBrush(QColor("#232a45"))
            p.drawRoundedRect(r, 8, 8)
            p.setBrush(self.ACCENT)
            p.drawRoundedRect(QRectF(r.left() + 3, r.top() + 10, 3, r.height() - 20), 1.5, 1.5)
        elif hover:
            p.setBrush(QColor("#1e1e23"))
            p.drawRoundedRect(r, 8, 8)

        # status mark
        c = QPointF(r.left() + 22, r.center().y())
        if current:
            draw_glyph(p, IC["pause"] if playing else IC["play"], c, 13, self.ACCENT)
            title_col, meta_col = QColor("#ffffff"), QColor("#9aa6d8")
            meta = tr("Playing") if playing else tr("Paused")
            if dur:
                meta += f" · {fmt_time(w.engine.position_ms())} / {fmt_time(dur)}"
        elif done:
            draw_glyph(p, IC["check"], c, 12, "#4a4a52")
            title_col, meta_col, meta = QColor("#5c5c66"), QColor("#45454c"), tr("Watched")
        elif frac > 0.01:
            rr = QRectF(c.x() - 6, c.y() - 6, 12, 12)
            p.setPen(QPen(QColor("#3a3a42"), 2))
            p.drawEllipse(rr)
            p.setPen(QPen(QColor("#b0b0bc"), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rr, 90 * 16, -int(360 * 16 * frac))
            title_col, meta_col = QColor("#a8a8b2"), QColor("#6a6a74")
            meta = tr("Stopped at {0} / {1} · {2}%").format(fmt_time(pos), fmt_time(dur), int(frac * 100))
        else:
            p.setBrush(self.ACCENT)
            p.setPen(Qt.NoPen)
            p.drawEllipse(c, 3.5, 3.5)
            title_col, meta_col, meta = QColor("#ececf0"), QColor("#70707a"), tr("Not watched")

        text_r = r.adjusted(40, 0, -36, 0)
        title_r = QRectF(text_r.left(), r.top() + 3, text_r.width(), 19)
        meta_r = QRectF(text_r.left(), r.top() + 21, text_r.width(), 15)
        tf = self.f_title_b if current else self.f_title
        p.setFont(tf)
        p.setPen(title_col)
        name = QFontMetricsF(tf).elidedText(Path(path).name, Qt.ElideMiddle, title_r.width())
        p.drawText(title_r, Qt.AlignLeft | Qt.AlignVCenter, name)
        p.setFont(self.f_meta)
        p.setPen(meta_col)
        p.drawText(meta_r, Qt.AlignLeft | Qt.AlignVCenter, meta)
        p.restore()


# ----------------------------------------------------------------------------- main window
DEFAULT_STYLE = {"family": SUBTITLE_FONT, "size": 52, "bold": True, "color": "#ffffff",
                 "outline_color": "#000000", "outline": 2.5, "margin": 6,
                 "align_y": "bottom", "align_x": "center", "margin_x": 3,
                 "background": False, "back_color": "#000000", "back_opacity": 60,
                 "ass_override": False}

STYLE_SHEET = """
QWidget { background:#0e0e10; color:#d4d4d8; }
QToolTip { background:#26262b; color:#eee; border:1px solid #3a3a40; padding:4px 8px; border-radius:6px; }

/* control bar */
#controls { background:#121214; }
#controls[overlay="true"] { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(0,0,0,0), stop:0.35 rgba(0,0,0,110), stop:1 rgba(0,0,0,200)); }
#controls QToolButton { background:transparent; color:#b8b8c0; border:none; border-radius:8px; }
#controls QToolButton:hover { background:rgba(255,255,255,0.08); color:#ffffff; }
#controls QToolButton:pressed { background:rgba(255,255,255,0.14); }
QToolButton::menu-indicator { image:none; width:0; }
#controls #playBtn { background:#f4f4f5; color:#111113; border-radius:21px; }
#controls #playBtn:hover { background:#ffffff; color:#000; }
#controls #playBtn:pressed { background:#d8d8dc; }
#subBtn { font-family:'Segoe UI'; font-size:10px; font-weight:bold; }
#controls #subBtn { border:1.5px solid #6a6a72; border-radius:5px; min-width:28px; max-width:28px; min-height:18px; max-height:18px; margin:0 6px; padding:0; }
#controls #subBtn:hover { border-color:#ffffff; background:transparent; }
#time { color:#9a9aa2; font-family:'Segoe UI'; font-size:12px; background:transparent; }

/* sliders */
QSlider { background:transparent; }
QSlider::groove:horizontal { height:4px; background:#2e2e34; border-radius:2px; }
QSlider::sub-page:horizontal { background:#6e8bff; border-radius:2px; }
QSlider::add-page:horizontal { background:#2e2e34; border-radius:2px; }
QSlider::handle:horizontal { background:#ffffff; width:12px; height:12px; margin:-4px 0; border-radius:6px; }
QSlider::handle:horizontal:hover { width:14px; height:14px; margin:-5px 0; border-radius:7px; }
#vol::sub-page:horizontal { background:#c8c8d0; }
#vol::handle:horizontal { width:10px; height:10px; margin:-3px 0; border-radius:5px; }

/* playlist panel */
#panel, #panelHeader { background:#151518; }
#panelTitle { color:#e4e4e7; font-size:14px; font-weight:bold; background:transparent; }
#panelHeader QToolButton { background:transparent; color:#9a9aa2; border:none; border-radius:6px; }
#panelHeader QToolButton:hover { background:rgba(255,255,255,0.08); color:#fff; }
QListWidget { border:none; background:#151518; outline:none; padding:0 6px 6px 6px; }
#delBtn { background:transparent; color:#8a8a92; border:none; border-radius:13px; }
#delBtn:hover { background:#3a2228; color:#ff6b7a; }
#updateBar { background:#2c3a78; color:#ffffff; border:none; border-radius:8px; margin:8px; padding:9px; }
#updateBar:hover { background:#384a96; }
#updateBar:disabled { background:#23232a; color:#9a9aa2; }
#edge { background:#121214; color:#6a6a72; border:none; border-left:1px solid #1d1d21; }
#edge:hover { background:#1b1b1f; color:#fff; }
QScrollBar:vertical { background:transparent; width:8px; margin:2px; }
QScrollBar::handle:vertical { background:#2e2e34; border-radius:3px; min-height:30px; }
QScrollBar::handle:vertical:hover { background:#45454d; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { height:0; background:none; }

/* menus & dialogs */
QMenu { background:#1c1c20; border:1px solid #2e2e34; border-radius:8px; padding:6px; }
QMenu::item { padding:7px 28px 7px 26px; border-radius:5px; }
QMenu::item:selected { background:#2a2f45; }
QMenu::item:disabled { color:#5a5a62; }
QMenu::separator { height:1px; background:#2e2e34; margin:5px 8px; }
QMenu::indicator { width:14px; height:14px; left:6px; }
QDialog { background:#18181b; }
QDialog QLabel, QDialog QCheckBox { background:transparent; }
QDialog QAbstractSpinBox { padding-right:44px; }
QDialog QAbstractSpinBox::up-button, QDialog QAbstractSpinBox::down-button { subcontrol-origin:border; width:20px; border:none; border-radius:4px; background:transparent; }
QDialog QAbstractSpinBox::up-button { subcontrol-position:center right; right:22px; height:20px; }
QDialog QAbstractSpinBox::down-button { subcontrol-position:center right; right:2px; height:20px; }
QDialog QAbstractSpinBox::up-button:hover, QDialog QAbstractSpinBox::down-button:hover { background:#36363d; }
QDialog QAbstractSpinBox::up-arrow { image:url(ARROW_UP); width:10px; height:10px; }
QDialog QAbstractSpinBox::down-arrow { image:url(ARROW_DOWN); width:10px; height:10px; }
QDialog QAbstractSpinBox::up-arrow:disabled, QDialog QAbstractSpinBox::down-arrow:disabled { image:none; }
QRadioButton { background:transparent; spacing:8px; }
QRadioButton::indicator { width:12px; height:12px; border-radius:7px; border:2px solid #6a6a72; background:transparent; }
QRadioButton::indicator:hover { border-color:#9aa6d8; }
QRadioButton::indicator:checked { border:4px solid #6e8bff; width:8px; height:8px; border-radius:7px; background:#ffffff; }
QDialog QSpinBox:disabled, QDialog QDoubleSpinBox:disabled, QDialog QPushButton:disabled, QDialog QLabel:disabled { color:#55555c; }
QDialog QPushButton { background:#2a2a30; border:none; border-radius:6px; padding:6px 16px; }
QDialog QPushButton:hover { background:#36363d; }
QDialog QSpinBox, QDialog QDoubleSpinBox, QDialog QFontComboBox, QDialog QComboBox { background:#222226; border:1px solid #33333a; border-radius:5px; padding:4px; }
"""


class Player(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FrameSync Player")
        self.resize(1280, 760)
        self.setAcceptDrops(True)
        # FRAMESYNC_PROFILE lets tests use their own settings so they never touch the user's real ones
        self.settings = QSettings("FrameSyncPlayer", os.environ.get("FRAMESYNC_PROFILE", "Player"))
        i18n.set_language(self.settings.value("language", ""))
        self.updater = Updater(self.settings, self)
        self._update_asked = self._update_wanted = self._update_started = False

        self.playlist: list[str] = []
        self.current = -1
        self.collapsed: set[str] = set()
        self._items: dict[int, QListWidgetItem] = {}
        self._click_toggled = False
        self.clip_range = (None, None)
        self._clip_dlg = None
        self._right_down = False
        self._right_held = False
        self._hold_timer = QTimer(self, singleShot=True, interval=300, timeout=self._start_fast_forward)
        self._fs = False
        self._fs_toggled = 0.0
        self._native_fs = NativeFullscreen()
        self._fs_sync = QTimer(self, singleShot=True, interval=1000, timeout=self._follow_window_state)
        self.info = {"fps": 0.0}
        self._loading = False
        self._was_playing = False
        self.ext_subs: list[str] = []
        self.sub_delay = 0
        self.switched_devices: set[str] = set()
        self._resume_ms = 0
        self._save_tick = 0
        try:
            self.watch: dict = json.loads(self.settings.value("watch", "{}"))
        except (TypeError, json.JSONDecodeError):
            self.watch = {}
        try:
            self.sub_style = {**DEFAULT_STYLE, **json.loads(self.settings.value("sub_style", "{}"))}
        except (TypeError, json.JSONDecodeError):
            self.sub_style = dict(DEFAULT_STYLE)

        # media: mpv does decoding, audio, scaling and subtitles
        self.engine = MpvEngine(self)
        self._volume = int(round(float(self.settings.value("volume", 0.8)) * 100))
        self.engine.set_volume(self._volume)
        self.engine.exact_seeks = not self.settings.value("fast_seek", False, type=bool)
        if not self.settings.value("hq_scaling", True, type=bool):
            self.engine.m.command("apply-profile", "fast")

        # video scene
        self.view = VideoView(self._layout_scene, self._video_double_click)
        self.view.on_click = self._video_click
        self.view.on_wheel = lambda d: self.vol.setValue(self.vol.value() + (5 if d > 0 else -5)) if d else None
        self.view.engine = self.engine
        self.engine.frameReady.connect(self.view.viewport().update)
        self.view.gl.frameSwapped.connect(self.engine.report_swap)
        self.osd = OsdText()
        self.view.scene().addItem(self.osd)
        self.osd_timer = QTimer(self, singleShot=True, timeout=lambda: self.osd.setText(""))
        self.hint = QGraphicsSimpleTextItem(tr("Drop videos or a folder here, or click “Open folder” on the right"))
        self.hint.setBrush(QColor("#666"))
        self.hint.setFont(QFont("Microsoft YaHei" if IS_WIN else ui_family(), ui_points(14)))
        self.view.scene().addItem(self.hint)

        self._build_controls()
        self._build_playlist()

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        left = QWidget()
        self.video_area, self._video_layout = left, None
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        self._video_layout = lv
        lv.addWidget(self.view, 1)
        lv.addWidget(self.controls)
        root.addWidget(left, 1)
        # thin strip shown when the playlist is folded; click to unfold
        self.edge = QToolButton(toolTip=tr("Show playlist (L)"), objectName="edge")
        set_glyph(self.edge, IC["left"], 11, "#6a6a72", "#ffffff", 14)
        self.edge.setFixedWidth(18)
        self.edge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.edge.setFocusPolicy(Qt.NoFocus)
        self.edge.clicked.connect(lambda: self.set_playlist_open(True))
        root.addWidget(self.edge)
        root.addWidget(self.playlist_panel)
        self.setCentralWidget(central)
        self._list_open = True
        self.set_playlist_open(self.settings.value("show_playlist", True, type=bool), animate=False)

        # signals
        self.engine.fileLoaded.connect(self._start_loaded)
        self.engine.endOfFile.connect(self._on_eof)
        self.engine.errorOccurred.connect(lambda msg: self.show_osd(msg, 5000))
        self.tick = QTimer(self, interval=40, timeout=self._on_tick)
        self.tick.start()
        self.hide_timer = QTimer(self, singleShot=True, interval=3000, timeout=self._autohide)
        self._last_cursor = None
        self._fade_anim = None
        self.video_area.installEventFilter(self)
        QApplication.instance().installEventFilter(self)
        self._shortcuts()
        self.apply_sub_style()

    # ------------------------------------------------------------------ UI construction
    def _btn(self, text, tip, slot=None, w=36):
        b = QToolButton(text=text, toolTip=tip)
        b.setFocusPolicy(Qt.NoFocus)
        if len(text) == 1:
            b.setFixedSize(36, 36)  # must match nothing in QSS: size lives here only
            set_glyph(b, text)
        if slot:
            b.clicked.connect(slot)
        return b

    def _build_controls(self):
        self.controls = QWidget(objectName="controls")
        self.controls.setFixedHeight(78)
        v = QVBoxLayout(self.controls)
        v.setContentsMargins(14, 4, 14, 8)
        v.setSpacing(0)
        self.seek = SeekSlider(Qt.Horizontal, objectName="seek")
        self.seek.setFixedHeight(18)
        self.seek.setFocusPolicy(Qt.NoFocus)
        self.seek.setCursor(Qt.PointingHandCursor)
        self.seek.sliderMoved.connect(lambda ms: self.engine.seek_abs(ms))
        v.addWidget(self.seek)
        h = QHBoxLayout()
        h.setSpacing(4)
        v.addLayout(h)
        self.b_prev = self._btn(IC["prev"], tr("Previous (P)"), self.play_prev)
        self.b_play = self._btn(IC["play"], tr("Play / pause (Space)"), self.toggle_play)
        self.b_play.setObjectName("playBtn")
        self.b_play.setFixedSize(42, 42)
        set_glyph(self.b_play, IC["play"], 16, "#111113", "#000000")
        self.b_next = self._btn(IC["next"], tr("Next (N)"), self.play_next)
        self.lbl_time = QLabel("00:00 / 00:00", objectName="time")
        self.b_vol = self._btn(IC["vol"], tr("Mute (M)"), self.toggle_mute)
        self.vol = QSlider(Qt.Horizontal, maximum=100, value=self._volume, objectName="vol")
        self.vol.setFixedWidth(90)
        self.vol.setFocusPolicy(Qt.NoFocus)
        self.vol.valueChanged.connect(self._on_volume)
        self.b_clip = self._btn(IC["cut"], tr("Export clip (C); I sets the start, O the end"), self.open_clip)
        self.b_sub = self._btn("CC", tr("Subtitles (S to switch)"), w=40)
        self.b_sub.setObjectName("subBtn")
        self.b_sub.setPopupMode(QToolButton.InstantPopup)
        self.sub_menu = QMenu(self)
        self.sub_menu.aboutToShow.connect(self._fill_sub_menu)
        self.b_sub.setMenu(self.sub_menu)
        self.b_set = self._btn(IC["gear"], tr("Settings"))
        self.b_set.setPopupMode(QToolButton.InstantPopup)
        self.b_set.setMenu(self._build_settings_menu())
        self.b_list = self._btn(IC["list"], tr("Playlist (L)"), self.toggle_playlist)
        self.b_full = self._btn(IC["full"], tr("Fullscreen (F / double-click)"), self.toggle_fullscreen)
        for w in (self.b_prev, self.b_play, self.b_next):
            h.addWidget(w)
        h.addSpacing(10)
        h.addWidget(self.lbl_time)
        h.addStretch(1)
        for w in (self.b_vol, self.vol):
            h.addWidget(w)
        h.addSpacing(10)
        for w in (self.b_clip, self.b_sub, self.b_set, self.b_list, self.b_full):
            h.addWidget(w)

    def _build_settings_menu(self):
        m = QMenu(self)
        self.act_auto = QAction(tr("Match refresh rate to frame rate"), self, checkable=True,
                                checked=self.settings.value("auto_switch", True, type=bool))
        self.act_auto.toggled.connect(self._on_auto_toggled)
        self.act_low = QAction(tr("Prefer the lowest matching rate (24 Hz rather than 120 Hz)"), self, checkable=True,
                               checked=self.settings.value("prefer_lowest", False, type=bool))
        self.act_low.toggled.connect(lambda c: self.settings.setValue("prefer_lowest", c))
        m.addAction(self.act_auto)
        m.addAction(self.act_low)
        self.act_hq = QAction(tr("High-quality scaling (turn off if an older PC stutters)"), self, checkable=True,
                              checked=self.settings.value("hq_scaling", True, type=bool))
        self.act_hq.toggled.connect(self._on_hq_toggled)
        m.addAction(self.act_hq)
        self.act_fastseek = QAction(tr("Fast seeking (arrow keys jump to keyframes: quicker, but not exactly 5 s)"), self, checkable=True,
                                    checked=self.settings.value("fast_seek", False, type=bool))
        self.act_fastseek.toggled.connect(self._on_fastseek_toggled)
        m.addAction(self.act_fastseek)
        m.addSeparator()
        m.addAction(tr("Restore the normal refresh rate"), self.restore_display)
        m.addAction(tr("Show this monitor's refresh rates…"), self.show_modes)
        m.addSeparator()
        self._add_language_menu(m)
        self._add_update_menu(m)
        return m

    PANEL_W = 300

    def _build_playlist(self):
        self.playlist_panel = QWidget(objectName="panel")
        self.playlist_panel.setFixedWidth(self.PANEL_W)
        v = QVBoxLayout(self.playlist_panel)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bar = QWidget(objectName="panelHeader")
        bar.setFixedHeight(48)
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(16, 6, 8, 6)
        hb.setSpacing(2)
        self.lbl_list = QLabel(tr("Playlist"), objectName="panelTitle")
        hb.addWidget(self.lbl_list, 1)
        for text, tip, slot in ((IC["folder"], tr("Open folder (Ctrl+Shift+O)"), self.open_folder),
                                (IC["add"], tr("Add files (Ctrl+O)"), self.open_files),
                                (IC["right"], tr("Hide playlist (L)"), lambda: self.set_playlist_open(False))):
            b = QToolButton(toolTip=tip)
            set_glyph(b, text, 14, "#9a9aa2", "#ffffff", 18)
            b.setFixedSize(32, 32)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(slot)
            hb.addWidget(b)
        v.addWidget(bar)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setMouseTracking(True)
        self.list.viewport().installEventFilter(self)
        self.list.verticalScrollBar().valueChanged.connect(lambda _: self.del_btn.hide())
        self.list.setItemDelegate(PlaylistDelegate(self))
        self.list.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.list.itemClicked.connect(self._on_item_clicked)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        v.addWidget(self.list, 1)
        self.b_update = QPushButton(objectName="updateBar")  # appears when a new version is waiting
        self.b_update.setFocusPolicy(Qt.NoFocus)
        self.b_update.setCursor(Qt.PointingHandCursor)
        self.b_update.clicked.connect(self.update_now)
        self.b_update.hide()
        v.addWidget(self.b_update)
        # one floating ✕ that follows whichever row the mouse is over
        self.del_btn = QToolButton(self.list.viewport(), toolTip=tr("Remove from list"), objectName="delBtn")
        set_glyph(self.del_btn, IC["close"], 10, "#8a8a92", "#ff6b7a", 12)
        self.del_btn.setFixedSize(26, 26)
        self.del_btn.setFocusPolicy(Qt.NoFocus)
        self.del_btn.setCursor(Qt.PointingHandCursor)
        self.del_btn.hide()
        self._hover_item = None
        self.del_btn.clicked.connect(self._delete_hovered)

    def _update_hover(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            self.del_btn.hide()
            self._hover_item = None
            return
        self._hover_item = it
        self.del_btn.setToolTip(tr("Remove the whole folder") if it.data(ROLE_KIND) == "hdr" else tr("Remove from list"))
        r = self.list.visualItemRect(it)
        self.del_btn.move(r.right() - self.del_btn.width() - 8, r.center().y() - self.del_btn.height() // 2)
        self.del_btn.show()
        self.del_btn.raise_()

    def _delete_hovered(self):
        it = getattr(self, "_hover_item", None)
        if it is not None:
            if it.data(ROLE_KIND) == "hdr":
                self.remove_folder(it.data(ROLE_VAL))
            else:
                self.remove_index(it.data(ROLE_VAL))
        self.del_btn.hide()
        self._hover_item = None
        self._update_hover(self.list.viewport().mapFromGlobal(QCursor.pos()))

    def set_playlist_open(self, open_, animate=True):
        self._list_open = open_
        self.settings.setValue("show_playlist", open_)
        self.del_btn.hide()
        end = self.PANEL_W if open_ else 0
        if open_:
            self.edge.hide()
            self.playlist_panel.show()

        def finish():
            if not open_:
                self.playlist_panel.hide()
                self.edge.show()

        if not animate:
            self.playlist_panel.setFixedWidth(end)
            finish()
            return
        anim = QVariantAnimation(self, startValue=self.playlist_panel.width(), endValue=end, duration=200)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(lambda w: self.playlist_panel.setFixedWidth(int(w)))
        anim.finished.connect(finish)
        self._panel_anim = anim
        anim.start()

    def _shortcuts(self):
        keys = {
            "Space": self.toggle_play, "F": self.toggle_fullscreen, "Escape": self.exit_fullscreen,
            "Left": lambda: self.seek_rel(-5000),
            "I": self.mark_clip_start, "O": self.mark_clip_end, "C": self.open_clip,
            "Shift+Right": lambda: self.seek_rel(30000), "Shift+Left": lambda: self.seek_rel(-30000),
            "Up": lambda: self.vol.setValue(self.vol.value() + 5), "Down": lambda: self.vol.setValue(self.vol.value() - 5),
            "M": self.toggle_mute, "N": self.play_next, "P": self.play_prev, "L": self.toggle_playlist,
            "Z": lambda: self.adjust_delay(-100), "X": lambda: self.adjust_delay(100),
            "Shift+Z": lambda: self.adjust_delay(-1000), "Shift+X": lambda: self.adjust_delay(1000),
            "Ctrl+O": self.open_files, "Ctrl+Shift+O": self.open_folder,
            "S": self.cycle_subtitle,
        }
        for k, fn in keys.items():
            QShortcut(QKeySequence(k), self, activated=fn, context=Qt.ApplicationShortcut)

    # ------------------------------------------------------------------ layout & OSD
    def _layout_scene(self):
        w, h = self.view.viewport().width(), self.view.viewport().height()
        br = self.hint.boundingRect()
        self.hint.setPos((w - br.width()) / 2, (h - br.height()) / 2)
        self.osd.setPos(20, 16)
        self.apply_sub_style(save=False)

    def apply_sub_style(self, save=True):
        self.engine.apply_sub_style(self.sub_style)
        self.engine.set_sub_delay(self.sub_delay)
        if save:
            self.settings.setValue("sub_style", json.dumps(self.sub_style))

    def show_osd(self, text, ms=2500):
        self.osd.setText(text)
        self.osd_timer.start(ms)

    # ------------------------------------------------------------------ playlist
    @staticmethod
    def _scan_folder(root: Path) -> list[str]:
        """All videos under root (subfolders included), folders and files in natural order."""
        out = []
        for d, dirs, files in os.walk(root):
            dirs[:] = sorted((x for x in dirs if not x.startswith(".")), key=natural_key)
            out += [os.path.join(d, f) for f in sorted(files, key=natural_key)
                    if Path(f).suffix.lower() in VIDEO_EXTS]
        return out

    def add_paths(self, paths, play_first=True):
        files = []
        for p in paths:
            p = Path(p)
            if p.is_dir():
                files += self._scan_folder(p)
            elif p.suffix.lower() in VIDEO_EXTS:
                files.append(str(p))
            elif p.suffix.lower() in SUB_EXTS and self.current >= 0:
                self.load_external_sub(str(p))
        files = [os.path.normpath(f) for f in files]
        new = [f for f in dict.fromkeys(files) if f not in self.playlist]
        self._set_playlist(self.playlist + new)
        if not files:
            return
        nothing_playing = self.current < 0 or not self.engine.has_media()
        added_folder = any(Path(p).is_dir() for p in paths)
        if play_first and (nothing_playing or (not added_folder and files[0] in new)):
            # nothing on screen yet, or the user picked specific video files: play right away
            self.play_index(self.playlist.index(files[0]))
        else:
            # a folder added while watching: keep playing, just show where it went
            self.show_osd(f"Added {len(new)} videos" if new else "Already in playlist", 2000)
            first = new[0] if new else files[0]
            hdr = next((self.list.item(i) for i in range(self.list.count())
                        if self.list.item(i).data(ROLE_KIND) == "hdr"
                        and self.list.item(i).data(ROLE_VAL) == str(Path(first).parent)), None)
            if hdr is not None:
                self.list.scrollToItem(hdr, QListWidget.PositionAtTop)

    def _set_playlist(self, paths, current_path=None):
        """Store the list grouped by folder (play order == display order) and rebuild the view."""
        if current_path is None and 0 <= self.current < len(self.playlist):
            current_path = self.playlist[self.current]
        groups: dict[str, list[str]] = {}
        for x in paths:
            groups.setdefault(str(Path(x).parent), []).append(x)
        self.playlist = [x for g in groups.values() for x in g]
        self.current = self.playlist.index(current_path) if current_path in self.playlist else -1
        self.collapsed &= set(groups)
        self._rebuild_list(groups)
        self._save_session()

    def _rebuild_list(self, groups=None):
        if groups is None:
            groups = {}
            for x in self.playlist:
                groups.setdefault(str(Path(x).parent), []).append(x)
        names = [Path(f).name or f for f in groups]
        self.list.clear()
        self._items = {}
        i = 0
        for folder, members in groups.items():
            name = Path(folder).name or folder
            if names.count(name) > 1:  # two folders with the same name: show the parent too
                name = f"{Path(folder).parent.name}/{name}"
            hdr = QListWidgetItem(name)
            hdr.setData(ROLE_KIND, "hdr")
            hdr.setData(ROLE_VAL, folder)
            hdr.setToolTip(folder)
            self.list.addItem(hdr)
            for path in members:
                it = QListWidgetItem(Path(path).name)
                it.setData(ROLE_KIND, "vid")
                it.setData(ROLE_VAL, i)
                it.setToolTip(path)
                self.list.addItem(it)
                it.setHidden(folder in self.collapsed)
                self._items[i] = it
                i += 1
        self._update_list_label()
        self._highlight_current()

    def _on_item_clicked(self, it):
        if it.data(ROLE_KIND) == "hdr":
            self.set_folder_collapsed(it.data(ROLE_VAL), it.data(ROLE_VAL) not in self.collapsed)

    def _on_item_double_clicked(self, it):
        if it.data(ROLE_KIND) == "vid":
            self.play_index(it.data(ROLE_VAL))

    def set_folder_collapsed(self, folder, collapsed):
        (self.collapsed.add if collapsed else self.collapsed.discard)(folder)
        for i, path in enumerate(self.playlist):
            if str(Path(path).parent) == folder and i in self._items:
                self._items[i].setHidden(collapsed)
        self.list.viewport().update()
        self._save_session()

    def _save_session(self):
        cur = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        self.settings.setValue("session", json.dumps(
            {"playlist": self.playlist, "current": cur, "collapsed": sorted(self.collapsed)}))

    def restore_session(self):
        """Bring back last time's playlist (files that still exist), selecting the last video."""
        try:
            data = json.loads(self.settings.value("session", "{}"))
        except (TypeError, json.JSONDecodeError):
            return
        paths = [x for x in data.get("playlist", []) if os.path.isfile(x)]
        if not paths:
            return
        self.collapsed = set(data.get("collapsed", []))
        cur = data.get("current")
        self._set_playlist(paths, current_path=cur if cur in paths else None)
        if self.current >= 0:
            self.hint.setText(tr("Press Space or click here to resume"))
            self._layout_scene()

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choose a video folder"), self.settings.value("last_dir", ""))
        if d:
            self.settings.setValue("last_dir", d)
            self.add_paths([d])  # appends; "Clear list" in the right-click menu starts over

    def open_files(self):
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTS))
        files, _ = QFileDialog.getOpenFileNames(self, tr("Choose videos"), self.settings.value("last_dir", ""),
                                                tr("Videos ({0});;All files (*)").format(exts))
        if files:
            self.settings.setValue("last_dir", str(Path(files[0]).parent))
            self.add_paths(files)

    def clear_playlist(self):
        self.engine.stop()
        self.playlist.clear()
        self.list.clear()
        self._items = {}
        self.current = -1
        self.collapsed.clear()
        self.view.viewport().update()
        self.ext_subs = []
        self.hint.show()
        self._update_list_label()
        self._save_session()

    def _update_list_label(self):
        self.lbl_list.setText(tr("Playlist ({0})").format(len(self.playlist)) if self.playlist else tr("Playlist"))

    def _list_menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            return
        m = QMenu(self)
        if it.data(ROLE_KIND) == "hdr":
            folder = it.data(ROLE_VAL)
            first = next((i for i, x in enumerate(self.playlist) if str(Path(x).parent) == folder), -1)
            m.addAction(tr("Play this folder"), lambda: self.play_index(first))
            m.addAction(tr("Expand") if folder in self.collapsed else tr("Collapse"),
                        lambda: self.set_folder_collapsed(folder, folder not in self.collapsed))
            m.addAction(tr("Collapse all"), lambda: [self.set_folder_collapsed(str(Path(x).parent), True) for x in self.playlist])
            m.addAction(tr("Expand all"), lambda: [self.set_folder_collapsed(str(Path(x).parent), False) for x in self.playlist])
            m.addSeparator()
            m.addAction(tr("Remove this folder from the list"), lambda: self.remove_folder(folder))
            m.addAction(tr("Open in File Explorer"), lambda: open_folder(folder))
        else:
            row = it.data(ROLE_VAL)
            m.addAction(tr("Play"), lambda: self.play_index(row))
            m.addAction(tr("Remove from list"), lambda: self.remove_index(row))
            done = self.watch.get(self.playlist[row], {}).get("done")
            m.addAction(tr("Mark as not watched") if done else tr("Mark as watched"), lambda: self.set_watched(row, not done))
            m.addAction(tr("Show in File Explorer"),
                        lambda: show_in_folder(self.playlist[row]))
        m.addSeparator()
        m.addAction(tr("Clear list"), self.clear_playlist)
        m.exec(self.list.mapToGlobal(pos))

    def remove_index(self, row):
        self._remove_paths({self.playlist[row]})

    def remove_folder(self, folder):
        self._remove_paths({x for x in self.playlist if str(Path(x).parent) == folder})

    def _remove_paths(self, gone):
        cur = self.playlist[self.current] if 0 <= self.current < len(self.playlist) else None
        if cur in gone:
            self.engine.stop()
            self.view.viewport().update()
            self.current = -1
            cur = None
        self._set_playlist([x for x in self.playlist if x not in gone], current_path=cur)
        if not self.playlist:
            self.hint.show()

    def _highlight_current(self):
        it = self._items.get(self.current)
        if it is not None:
            self.list.setCurrentItem(it)
            if not it.isHidden():
                self.list.scrollToItem(it)
        else:
            self.list.clearSelection()
        self.list.viewport().update()

    # ------------------------------------------------------------------ playback
    def play_index(self, idx):
        if not (0 <= idx < len(self.playlist)):
            return
        self.current = idx
        path = self.playlist[idx]
        folder = str(Path(path).parent)
        if folder in self.collapsed:
            self.set_folder_collapsed(folder, False)
        self._highlight_current()
        self._save_session()
        self.hint.hide()
        self.setWindowTitle(f"{Path(path).name} — FrameSync Player")
        self.info = {"fps": 0.0}
        self.ext_subs = find_external_subs(path)
        st = self.watch.get(path, {})
        self.set_sub_delay(st.get("sub_delay", 0), osd=False)
        self.engine.set_ab_loop(None, None)
        self.set_clip_range(None, None)
        self._resume_ms = st.get("pos", 0) if (not st.get("done") and st.get("pos", 0) > 10000
                                                 and st.get("dur", 0) - st.get("pos", 0) > 15000) else 0
        self._loading = True
        # opened paused: playback starts in _start_loaded once the display mode matches the frame rate
        self.engine.load(path, start_sec=self._resume_ms / 1000, paused=True)

    def play_next(self):
        if self.current + 1 < len(self.playlist):
            self.play_index(self.current + 1)

    def play_prev(self):
        if self.current > 0:
            self.play_index(self.current - 1)

    def toggle_play(self):
        """Play/pause from any source (Space, button, click on the picture) shows the state top-left."""
        if self.engine.is_playing():
            self.engine.pause()
            self.show_osd("Paused", 1200)
            return
        if self.current >= 0 and not self.engine.has_media():
            self.play_index(self.current)  # restored session: nothing loaded yet
        elif self.current >= 0:
            self.engine.play()
        elif self.playlist:
            self.play_index(0)
        else:
            return
        self.show_osd("Playing", 1200)

    def seek_rel(self, ms):
        if self.current < 0 or not self.engine.has_media():
            return
        dur = self.engine.duration_ms()
        target = max(0, min(dur, self.engine.position_ms() + ms))
        self.engine.seek_rel(ms / 1000)
        self.show_osd(f"{'+' if ms > 0 else '-'}{abs(ms) // 1000}s   {fmt_time(target)} / {fmt_time(dur)}", 1200)

    def toggle_mute(self):
        self.engine.set_muted(not self.engine.is_muted())
        set_glyph(self.b_vol, IC["mute"] if self.engine.is_muted() else IC["vol"])
        self.show_osd("Muted" if self.engine.is_muted() else f"Volume {self.vol.value()}%", 1200)

    def _on_volume(self, v):
        self._volume = v
        self.engine.set_volume(v)
        if self.engine.is_muted():  # changing the volume unmutes, like most players
            self.engine.set_muted(False)
            set_glyph(self.b_vol, IC["vol"])
        self.show_osd(f"Volume {v}%", 1200)

    def _save_watch(self):
        self.settings.setValue("watch", json.dumps(self.watch))
        self.list.viewport().update()

    def _video_click(self):
        """Single click on the picture: pause / play (reverted if it turns into a double-click)."""
        self._click_toggled = self.current >= 0 or bool(self.playlist)
        if self._click_toggled:
            self.toggle_play()

    def _video_double_click(self):
        if self._click_toggled:  # undo the pause from the first click of the double-click
            self.toggle_play()
            self.osd.setText("")
        self._click_toggled = False
        self.toggle_fullscreen()

    def set_watched(self, row, done):
        path = self.playlist[row]
        e = self.watch.setdefault(path, {})
        e.update(done=done, pos=0)
        self._save_watch()

    def _on_state(self, playing: bool):
        self.list.viewport().update()
        set_glyph(self.b_play, IC["pause"] if playing else IC["play"], 16, "#111113", "#000000")

    def _on_eof(self):
        if 0 <= self.current < len(self.playlist):
            e = self.watch.setdefault(self.playlist[self.current], {})
            e.update(done=True, pos=0)
            self._save_watch()
        self.play_next()

    def _start_loaded(self):
        """File is open (paused): add subtitles, match the display to the frame rate, then play."""
        if not self._loading:
            return
        self._loading = False
        self._setup_subtitles()
        self.info["fps"] = self.engine.fps()
        self.seek.setRange(0, self.engine.duration_ms())
        if self._resume_ms:
            QTimer.singleShot(1800, lambda t=self._resume_ms: self.show_osd(tr("Resuming from {0}").format(fmt_time(t)), 3000))
            self._resume_ms = 0
        delay = self.sync_display(self.info["fps"])
        QTimer.singleShot(delay, self.engine.play)

    def _on_tick(self):
        self.engine.check_presented()
        pos = self.engine.position_ms()
        dur = self.engine.duration_ms()
        if self.seek.maximum() != dur:
            self.seek.setRange(0, dur)
        if not self.seek.isSliderDown():
            self.seek.setValue(pos)
        playing = self.engine.is_playing()
        if playing != self._was_playing:
            self._was_playing = playing
            self._on_state(playing)
        if 0 <= self.current < len(self.playlist) and dur > 0 and pos > 0 and playing:
            e = self.watch.setdefault(self.playlist[self.current], {})
            e["pos"], e["dur"] = pos, dur
            if pos / dur >= WATCHED_AT:
                e["done"] = True
            self._save_tick += 1
            if self._save_tick % 25 == 0:  # ~1 s
                self.list.viewport().update()
            if self._save_tick % 125 == 0:  # ~5 s
                self.settings.setValue("watch", json.dumps(self.watch))
        self.lbl_time.setText(f"{fmt_time(pos)}  /  {fmt_time(dur)}")

    # ------------------------------------------------------------------ display-mode switching
    def _update_display_fps(self, *_):
        """Tell mpv how fast the monitor under the window refreshes (it changes with moves and mode switches)."""
        hz = self.screen().refreshRate()
        if hz != getattr(self, "_display_fps", None):
            self._display_fps = hz
            self.engine.set_display_fps(hz)

    def _device(self):
        return dm.device_for_window(self)

    def sync_display(self, fps: float) -> int:
        """Switch refresh rate to match fps. Returns ms to wait before starting playback."""
        if not self.act_auto.isChecked() or not fps:
            self.show_osd(f"{fps:.3f} fps" if fps else "")
            return 0
        dev = self._device()
        try:
            cur = dm.current_mode(dev)
            target = dm.choose_mode(fps, dev, prefer_lowest=self.act_low.isChecked())
        except OSError as e:
            self.show_osd(str(e))
            return 0
        if target is None:
            if dev in self.switched_devices:
                dm.restore(dev)
                self.switched_devices.discard(dev)
                self.show_osd(tr("{0:.3f} fps · no matching rate, back to normal ({1} Hz)").format(fps, dm.current_mode(dev).hz), 4000)
                return 1500
            self.show_osd(tr("{0:.3f} fps · no matching rate, staying at {1} Hz").format(fps, cur.hz), 4000)
            return 0
        if target.hz == cur.hz:
            self.show_osd(tr("{0:.3f} fps · {1} Hz already matches").format(fps, cur.hz), 3000)
            return 0
        if dm.set_mode(dev, target):
            self.switched_devices.add(dev)
            self.show_osd(tr("{0:.3f} fps · refresh rate {1} Hz → {2} Hz").format(fps, cur.hz, target.hz), 4000)
            return 1500
        self.show_osd(tr("{0:.3f} fps · couldn't switch to {1} Hz").format(fps, target.hz), 4000)
        return 0

    def restore_display(self):
        for dev in list(self.switched_devices):
            dm.restore(dev)
        self.switched_devices.clear()
        try:
            self.show_osd(tr("Normal refresh rate restored ({0} Hz)").format(dm.current_mode(self._device()).hz))
        except OSError:
            pass

    def _on_fastseek_toggled(self, on):
        self.settings.setValue("fast_seek", on)
        self.engine.exact_seeks = not on

    def _add_language_menu(self, m):
        sub = m.addMenu("Language / 语言")  # readable whichever language is showing
        group = QActionGroup(sub)
        chosen = self.settings.value("language", "")
        for code, name in (("", tr("Same as Windows")), *i18n.LANGUAGES.items()):
            a = sub.addAction(name)
            a.setCheckable(True)
            a.setChecked(code == chosen)
            a.triggered.connect(lambda _=False, c=code: self._on_language(c))
            group.addAction(a)

    # ------------------------------------------------------------------ updates
    def _add_update_menu(self, m):
        u = self.updater
        m.addSeparator()
        if u.installed:
            a = m.addAction(tr("Update automatically"))
            a.setCheckable(True)
            a.setChecked(u.automatic)
            a.toggled.connect(self._on_auto_update)
        m.addAction(tr("Check for updates (this is {0})").format(u.version), self._check_updates)
        u.available.connect(self._on_update_available)
        u.ready.connect(self._on_update_ready)
        u.upToDate.connect(lambda: self._update_reply(tr("This is the latest version ({0})").format(u.version)))
        u.failed.connect(lambda e: self._update_failed(e))
        u.installedNow.connect(self._on_package_installed)

    def _update_reply(self, text):
        """Results are shown only if the user asked; background checks stay quiet."""
        if self._update_asked:
            self._update_asked = False
            self.show_osd(text, 4000)

    def _check_updates(self):
        self._update_asked = True
        self.show_osd(tr("Checking for updates…"), 10000)
        self.updater.check(download=False)

    def _on_auto_update(self, on):
        self.settings.setValue("auto_update", on)
        if on:
            self.updater.auto_check()

    def _on_update_available(self, version):
        self._update_reply(tr("Version {0} is available").format(version))
        self.b_update.setEnabled(True)
        self.b_update.setText(tr("Version {0} is available · Update now").format(version))
        self.b_update.show()

    def _on_update_ready(self, version):
        if self._update_wanted:
            self._install_update()
            return
        self.b_update.setEnabled(True)
        self.b_update.setText(tr("Version {0} is ready · Update now").format(version))
        self.b_update.setToolTip("" if IS_LINUX else tr("Otherwise it is installed when you close the player"))
        self.b_update.show()

    def _update_failed(self, error):
        asked = self._update_asked or self._update_wanted
        self._update_asked = self._update_wanted = False
        if self.updater.release and self.b_update.isVisible():  # offer it again
            if self.updater.setup:
                self._on_update_ready(self.updater.release[0])
            else:
                self._on_update_available(self.updater.release[0])
        if asked:
            self.show_osd(tr("Couldn't update: {0}").format(error), 5000)

    def update_now(self):
        if not self.updater.installed:  # running from source: nothing to replace, show the release instead
            QDesktopServices.openUrl(QUrl("https://github.com/Spectraorder/FrameSync/releases/latest"))
        elif self.updater.setup:
            self._install_update()
        else:
            self._update_wanted = True
            self.b_update.setEnabled(False)
            self.b_update.setText(tr("Downloading the update…"))
            self.updater.download()

    def _install_update(self):
        self._update_wanted = False
        if IS_LINUX:  # asks for the password first; the player closes once the package is installed
            self.b_update.setEnabled(False)
            self.b_update.setText(tr("Installing the update…"))
            self._update_wanted = True  # report it if this fails or is cancelled
            self.updater.install_package()
        elif self.updater.install(relaunch=True):
            self._update_started = True
            self.close()
        else:
            self._update_wanted = True  # tells _update_failed to report it
            self._update_failed(tr("the installer could not be started"))

    def _on_package_installed(self):
        self._update_started = True
        self.close()

    def _on_language(self, code):
        self.settings.setValue("language", code)
        self.show_osd(tr("The language changes the next time you start the player"), 4000)

    def _on_hq_toggled(self, on):
        self.settings.setValue("hq_scaling", on)
        self.engine.m.command("apply-profile", "high-quality" if on else "fast")
        self.show_osd(tr("High-quality scaling: on") if on else tr("High-quality scaling: off"))

    def _on_auto_toggled(self, on):
        self.settings.setValue("auto_switch", on)
        if on and self.info.get("fps"):
            self.sync_display(self.info["fps"])
        elif not on:
            self.restore_display()

    def show_modes(self):
        dev = self._device()
        try:
            cur = dm.current_mode(dev)
        except OSError as e:
            self.show_osd(str(e), 5000)
            return
        rates = sorted({m.hz for m in dm.list_modes(dev) if (m.width, m.height) == (cur.width, cur.height)})
        fps = self.info.get("fps") or 0
        best = dm.choose_mode(fps, dev, self.act_low.isChecked()) if fps else None
        msg = (tr("Monitor: {0}\nNow: {1}\nRefresh rates at this resolution: {2}").format(dm.device_name(dev), cur, ', '.join(f'{r}Hz' for r in rates))
               + (tr("\n\nThis video: {0:.3f} fps → best match {1} Hz").format(fps, best.hz) if best else ""))
        d = QDialog(self)
        d.setWindowTitle(tr("Display mode"))
        v = QVBoxLayout(d)
        lbl = QLabel(msg)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(lbl)
        d.exec()

    # ------------------------------------------------------------------ subtitles
    LANG_ALIASES = {"zh": ("zh", "chi", "zho", "chs", "cht", "cn", "sc", "tc"), "en": ("en", "eng"),
                    "ja": ("ja", "jpn", "jp"), "ko": ("ko", "kor"), "fr": ("fr", "fre", "fra"),
                    "de": ("de", "ger", "deu"), "es": ("es", "spa"), "ru": ("ru", "rus")}

    def _setup_subtitles(self):
        """Add external files, then pick: first external file > embedded track in system language > first track."""
        for path in self.ext_subs:
            try:
                self.engine.add_sub(path, select=False)
            except Exception as e:
                print("sub-add failed:", path, e)
        tracks = self.engine.sub_tracks()
        if not tracks:
            self.engine.select_sub(None)
            return
        ext = [t for t in tracks if t.get("external")]
        if ext:
            self.engine.select_sub(ext[0]["id"])
            return
        sys_lang = QLocale.system().name().split("_")[0].lower()
        wanted = self.LANG_ALIASES.get(sys_lang, (sys_lang,))
        pick = next((t for t in tracks if str(t.get("lang", "")).lower().startswith(wanted)), tracks[0])
        self.engine.select_sub(pick["id"])

    def _track_label(self, t):
        if t.get("external"):
            return Path(t.get("external-filename") or t.get("title") or "").name or tr("External #{0}").format(t['id'])
        parts = []
        lang = t.get("lang")
        if lang:
            loc = QLocale(lang)
            parts.append(loc.nativeLanguageName() if loc.language() != QLocale.C else lang)
        if t.get("title"):
            parts.append(str(t["title"]))
        codec = str(t.get("codec") or "")
        kind = tr(" (image-based)") if codec in ("hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle") else ""
        return tr("Embedded #{0}: {1}{2}").format(t['id'], ' · '.join(parts) or tr("untitled"), kind)

    def select_sub(self, sid):
        self.engine.select_sub(sid)
        if sid is None:
            self.show_osd(tr("Subtitles: off"))
        else:
            t = next((t for t in self.engine.sub_tracks() if t["id"] == sid), None)
            self.show_osd(tr("Subtitles: {0}").format(self._track_label(t) if t else sid))

    def load_external_sub(self, path, announce=True):
        if not self.engine.has_media():
            return
        try:
            self.engine.add_sub(path, select=True)
        except Exception as e:
            self.show_osd(tr("Couldn't load subtitles: {0}").format(e))
            return
        if path not in self.ext_subs:
            self.ext_subs.append(path)
        if announce:
            self.show_osd(tr("Subtitles: {0}").format(Path(path).name))

    def choose_sub_file(self):
        start = str(Path(self.playlist[self.current]).parent) if self.current >= 0 else ""
        f, _ = QFileDialog.getOpenFileName(self, tr("Choose a subtitle file"), start,
                                           tr("Subtitles (*.srt *.ass *.ssa *.vtt *.sup *.sub *.idx);;All files (*)"))
        if f:
            self.load_external_sub(f)

    def _fill_sub_menu(self):
        m = self.sub_menu
        m.clear()
        cur = self.engine.selected_sid() if self.engine.has_media() else None
        a = m.addAction(tr("Off"), lambda: self.select_sub(None))
        a.setCheckable(True)
        a.setChecked(cur is None)
        tracks = self.engine.sub_tracks() if self.engine.has_media() else []
        for title, group in ((tr("Subtitle files"), [t for t in tracks if t.get("external")]),
                             (tr("Embedded subtitles"), [t for t in tracks if not t.get("external")])):
            if group:
                m.addSection(title)
                for t in group:
                    a = m.addAction(self._track_label(t), lambda sid=t["id"]: self.select_sub(sid))
                    a.setCheckable(True)
                    a.setChecked(cur == t["id"])
        m.addSeparator()
        m.addAction(tr("Load a subtitle file…"), self.choose_sub_file).setEnabled(self.current >= 0)
        m.addSeparator()
        m.addAction(tr("Show 0.1 s earlier (Z)"), lambda: self.adjust_delay(-100))
        m.addAction(tr("Show 0.1 s later (X)"), lambda: self.adjust_delay(100))
        r = m.addAction(tr("Reset delay (now {0:+.2f} s)").format(self.sub_delay / 1000), lambda: self.set_sub_delay(0))
        r.setEnabled(self.sub_delay != 0)
        m.addSeparator()
        m.addAction(tr("Subtitle settings…"), self.open_sub_settings)

    def cycle_subtitle(self):
        if not self.engine.has_media():
            return
        ids = [None] + [t["id"] for t in self.engine.sub_tracks()]
        cur = self.engine.selected_sid()
        nxt = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else None
        self.select_sub(nxt)

    # ------------------------------------------------------------------ clipping
    def set_clip_range(self, a, b, from_dialog=False):
        self.clip_range = (a, b)
        self.seek.set_clip(a, b)
        if not from_dialog and self._clip_dlg is not None and self._clip_dlg.isVisible():
            self._clip_dlg.refresh()

    def mark_clip_start(self):
        if self.current < 0 or not self.engine.has_media():
            return
        a, b = self.engine.position_ms(), self.clip_range[1]
        if b is not None and b <= a:
            b = None
        self.set_clip_range(a, b)
        self.show_osd(f"Clip start {fmt_ms(a)}", 1500)

    def mark_clip_end(self):
        if self.current < 0 or not self.engine.has_media():
            return
        a, b = self.clip_range[0], self.engine.position_ms()
        if a is not None and b <= a:
            a = None
        self.set_clip_range(a, b)
        self.show_osd(f"Clip end {fmt_ms(b)}", 1500)

    def open_from_other_launch(self, paths):
        """Another launch (shortcut, Explorer "Open", drag onto the icon) handed us its files."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if paths:
            self.add_paths(paths)

    def open_clip(self):
        if self._clip_dlg is None:
            self._clip_dlg = ClipDialog(self)
        self._clip_dlg.refresh()
        self._clip_dlg.show()
        self._clip_dlg.raise_()
        self._clip_dlg.activateWindow()

    # ------------------------------------------------------------------ hold → for 2x
    def _start_fast_forward(self):
        if self._right_down and self.engine.has_media():
            self._right_held = True
            self.engine.set_speed(2.0)
            if not self.engine.is_playing():
                self.engine.play()
            self.osd_timer.stop()
            self.osd.setText("2x \u25b6\u25b6" if IS_WIN else "2x \u00bb")

    def _right_key(self, pressed):
        if pressed:
            self._right_down, self._right_held = True, False
            self._hold_timer.start()
        else:
            self._right_down = False
            self._hold_timer.stop()
            if self._right_held:
                self._right_held = False
                self.engine.set_speed(1.0)
                self.show_osd("1x", 800)
            else:
                self.seek_rel(5000)

    def open_sub_settings(self):
        if getattr(self, "_sub_dlg", None) is None:
            self._sub_dlg = SubtitleSettingsDialog(self)
        self._sub_dlg.load_values()
        self._sub_dlg.show()
        self._sub_dlg.raise_()

    def adjust_delay(self, ms):
        self.set_sub_delay(self.sub_delay + ms)

    def set_sub_delay(self, ms, osd=True):
        """Subtitle delay for the current video (positive = later). Saved per video."""
        self.sub_delay = int(ms)
        self.engine.set_sub_delay(self.sub_delay)
        if 0 <= self.current < len(self.playlist):
            e = self.watch.setdefault(self.playlist[self.current], {})
            if self.sub_delay:
                e["sub_delay"] = self.sub_delay
            else:
                e.pop("sub_delay", None)
            self.settings.setValue("watch", json.dumps(self.watch))
        if osd:
            self.show_osd(f"Subtitle delay {self.sub_delay / 1000:+.2f}s", 1500)
        dlg = getattr(self, "_sub_dlg", None)
        if dlg is not None and dlg.isVisible():
            dlg.sync_delay()

    # ------------------------------------------------------------------ window behaviour
    def toggle_playlist(self):
        if not self._fs:
            self.set_playlist_open(not self._list_open)

    def toggle_fullscreen(self):
        self._fs_toggled = time.monotonic()
        if self._fs:
            self.exit_fullscreen()
        else:
            self._enter_fullscreen_layout()
            if not self._native_fs.enter(self):
                self.showFullScreen()  # fallback if the native path is unavailable

    def _enter_fullscreen_layout(self):
        self._fs = True
        self.playlist_panel.hide()
        self.edge.hide()
        set_glyph(self.b_full, IC["exitfull"])
        self._set_controls_overlay(True)
        self._last_cursor = QCursor.pos()
        self.hide_timer.start()

    def changeEvent(self, e):
        super().changeEvent(e)
        if not IS_WIN and e.type() == QEvent.WindowStateChange and hasattr(self, "_fs_sync"):
            self._fs_sync.start()  # once the system's own animation is over

    def _follow_window_state(self):
        """macOS and Linux can change fullscreen without us, e.g. with the green window button."""
        if time.monotonic() - self._fs_toggled < 5:  # our own change may still be on its way
            self._fs_sync.start()
            return
        if self.isFullScreen() and not self._fs:
            self._enter_fullscreen_layout()
        elif self._fs and not self.isFullScreen() and not self.isMinimized():
            self.exit_fullscreen()

    def _set_controls_overlay(self, on):
        """Fullscreen: the control bar floats over the video (no relayout) and can fade out."""
        c = self.controls
        if on:
            self._video_layout.removeWidget(c)
            c.setParent(self.video_area)
            c.setProperty("overlay", True)
            eff = QGraphicsOpacityEffect(c)
            eff.setOpacity(1.0)
            c.setGraphicsEffect(eff)
            self._place_overlay()
            c.show()
            c.raise_()
        else:
            if self._fade_anim:
                self._fade_anim.stop()
            c.setGraphicsEffect(None)
            c.setProperty("overlay", False)
            self._video_layout.addWidget(c)
            c.show()
        c.style().unpolish(c)
        c.style().polish(c)

    def _place_overlay(self):
        if self.controls.property("overlay"):
            a = self.video_area
            self.controls.setGeometry(0, a.height() - self.controls.height(), a.width(), self.controls.height())

    def _fade_controls(self, show):
        eff = self.controls.graphicsEffect()
        if not isinstance(eff, QGraphicsOpacityEffect):
            return
        target = 1.0 if show else 0.0
        if self._fade_anim and self._fade_anim.endValue() == target and \
                self._fade_anim.state() == QPropertyAnimation.Running:
            return
        if self._fade_anim:
            self._fade_anim.stop()
        if show:
            self.controls.show()
            self.controls.raise_()
            self.view.viewport().unsetCursor()
        a = QPropertyAnimation(eff, b"opacity", self)
        a.setDuration(180 if show else 450)
        a.setStartValue(eff.opacity())
        a.setEndValue(target)
        if not show:
            a.finished.connect(lambda: (self.controls.hide(), self.view.viewport().setCursor(Qt.BlankCursor))
                               if self._fs and eff.opacity() < 0.01 else None)
        self._fade_anim = a
        a.start()

    def exit_fullscreen(self):
        if self._fs:
            self._fs = False
            self._fs_toggled = time.monotonic()
            self.hide_timer.stop()
            self._set_controls_overlay(False)
            if not self._native_fs.exit():  # restores saved style + rect in one step (no flash)
                self.showNormal()
            style_title_bar(int(self.winId()))  # fullscreen switched the DWM border colour off
            self.controls.show()
            self.view.viewport().unsetCursor()
            set_glyph(self.b_full, IC["full"])
            self.set_playlist_open(self._list_open, animate=False)

    def _autohide(self):
        if not self._fs:
            return
        menus_open = QApplication.activePopupWidget() is not None
        over_bar = self.controls.isVisible() and self.controls.rect().contains(self.controls.mapFromGlobal(QCursor.pos()))
        if menus_open or over_bar or self.seek.isSliderDown():
            self.hide_timer.start()
            return
        self._fade_controls(False)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.KeyPress, QEvent.KeyRelease) and ev.key() == Qt.Key_Right \
                and ev.modifiers() == Qt.NoModifier and QApplication.activeWindow() is self \
                and not isinstance(QApplication.focusWidget(), (QLineEdit, QAbstractSpinBox)):
            if not ev.isAutoRepeat():
                self._right_key(ev.type() == QEvent.KeyPress)
            return True  # tap = +5s, hold = 2x (handled on release / timer)
        if hasattr(self, "list") and obj is self.list.viewport():
            if ev.type() == QEvent.MouseMove:
                self._update_hover(ev.position().toPoint())
            elif ev.type() == QEvent.Leave:
                self.del_btn.hide()
        if obj is getattr(self, "video_area", None) and ev.type() == QEvent.Resize:
            self._place_overlay()
        if ev.type() == QEvent.MouseMove and self._fs:
            pos = QCursor.pos()
            if pos != self._last_cursor:  # ignore synthetic moves (e.g. from layout changes)
                self._last_cursor = pos
                self._fade_controls(True)
                self.hide_timer.start()
        return False

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        subs = [p for p in paths if Path(p).suffix.lower() in SUB_EXTS]
        vids = [p for p in paths if p not in subs]
        if vids:
            self.add_paths(vids)
        for s in subs:
            if self.current >= 0:
                self.load_external_sub(s)

    def showEvent(self, e):
        super().showEvent(e)
        style_title_bar(int(self.winId()))
        if not getattr(self, "_screen_hooked", False):
            self._screen_hooked = True
            self.windowHandle().screenChanged.connect(self._update_display_fps)
            app = QApplication.instance()
            app.screenAdded.connect(lambda s: s.refreshRateChanged.connect(self._update_display_fps))
            for s in app.screens():
                s.refreshRateChanged.connect(self._update_display_fps)
        self._update_display_fps()

    def closeEvent(self, e):
        self._save_session()
        self.engine.stop()
        self.restore_display()
        self.settings.setValue("watch", json.dumps(self.watch))
        self.settings.setValue("volume", self._volume / 100)
        self.view.gl.makeCurrent()        # mpv's GL resources must be freed with the context current
        self.engine.terminate()
        self.view.gl.doneCurrent()
        if not self._update_started and not QApplication.instance().isSavingSession():  # not while Windows shuts down
            self._update_started = self.updater.install_on_close()
        self.settings.sync()
        super().closeEvent(e)


class App(QApplication):
    """macOS hands over files (double-click, drop on the Dock icon) as events, not as arguments."""

    def __init__(self, argv):
        super().__init__(argv)
        self.waiting = []    # files that arrived before the window existed
        self.open_files = None

    def event(self, e):
        if e.type() == QEvent.FileOpen and e.file():
            if self.open_files:
                self.open_files([e.file()])
            else:
                self.waiting.append(e.file())
            return True
        return super().event(e)


def main():
    test = selftest.arguments(sys.argv)  # --self-test runs with its own settings
    files = [] if test else sys.argv[1:]
    if IS_MAC:  # the window must use the same OpenGL version as the video to show it
        fmt = QSurfaceFormat.defaultFormat()
        use_modern_gl(fmt)
        QSurfaceFormat.setDefaultFormat(fmt)
    app = App(sys.argv)
    app.setApplicationName("FrameSync Player")
    if not IS_WIN:
        app.setStyle("Fusion")  # the system styles don't mix well with our style sheet
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # dark title bar
        app.setDesktopFileName("framesync-player")
    # only one player per user: a second launch passes its files to the running one and exits
    pipe = server_name(os.environ.get("FRAMESYNC_PROFILE", "Player"))
    if hand_off(pipe, files):
        sys.exit(0)
    try:  # own taskbar identity so Windows shows our icon instead of python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FrameSync.Player")
    except (AttributeError, OSError):
        pass
    if not IS_MAC:  # there the Dock shows the icon of the app bundle
        app.setWindowIcon(make_icon())
    app.setFont(QFont(ui_family(), ui_points(10)))
    app.setStyleSheet(style_sheet())
    w = Player()
    w.instance_server = InstanceServer(pipe, w)
    w.instance_server.received.connect(w.open_from_other_launch)
    w.show()
    if test:
        selftest.start(w, *test)
    else:
        w.updater.start()
        w.restore_session()
    files += app.waiting
    app.open_files = w.open_from_other_launch
    if files:
        w.add_paths(files)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
