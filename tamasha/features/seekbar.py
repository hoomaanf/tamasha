"""
Stage A: PotPlayer-style seek bar.

  * a thumbnail preview that follows the cursor while hovering / dragging the
    seek bar. Frames come from `ctx.player.thumbnails` (a second hidden mpv
    instance, see core/player.py), are cached in 5 s steps and shown in a
    frameless overlay widget. Off for URLs and audio-only files.
  * chapter marks drawn on the bar, chapter title in the hover tooltip.
  * the A-B repeat region highlighted on the bar.

The seek bar widget itself (ui/seekbar.py) only draws what features push into it.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QTimer, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPalette, QPen
from PyQt6.QtWidgets import QCheckBox, QFormLayout, QLabel, QSpinBox, QWidget

from ..core.utils import AUDIO_EXTS, fmt_time, is_url

try:                                    # the dialog module is imported lazily elsewhere; keep it optional
    from ..ui.preferences import PreferencesDialog
except Exception:                       # pragma: no cover - only if ui.preferences is refactored
    PreferencesDialog = None


class ThumbnailOverlay(QWidget):
    """Frameless box with a preview frame and its time, floating over the video area."""

    PAD = 4
    GAP = 8                             # gap between the box and the seek bar

    def __init__(self, parent):
        super().__init__(parent)
        # it must never take mouse events away from the video surface or the seek bar
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._image: QImage | None = None
        self._text = ""
        self._font = QFont(self.font())
        self._font.setPointSizeF(max(8.0, self.font().pointSizeF() - 1.0))
        self.hide()

    def set_frame(self, image: QImage, text: str) -> None:
        self._image = image
        self._text = text
        fm = QFontMetrics(self._font)
        self.resize(image.width() + 2 * self.PAD, image.height() + fm.height() + 2 * self.PAD + 2)
        self.update()

    def place(self, x_center: int, bar_top: int) -> None:
        """Show the box centred on x_center (parent coords), sitting above bar_top."""
        pw = self.parentWidget().width()
        x = int(min(max(0, x_center - self.width() // 2), max(0, pw - self.width())))
        self.move(x, max(0, bar_top - self.GAP - self.height()))
        self.show()
        self.raise_()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # follow the skin: dark box on a dark skin, light box on a light one
        pal = self.palette()
        box = QColor(pal.color(QPalette.ColorRole.Window))
        box.setAlpha(235)
        border = QColor(pal.color(QPalette.ColorRole.Shadow))
        border.setAlpha(190)
        p.setPen(QPen(border))
        p.setBrush(box)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        if self._image is None:
            return
        p.drawImage(self.PAD, self.PAD, self._image)
        p.setFont(self._font)
        p.setPen(pal.color(QPalette.ColorRole.WindowText))
        p.drawText(QRect(self.PAD, self.PAD + self._image.height(), self.width() - 2 * self.PAD,
                         self.height() - self._image.height() - 2 * self.PAD),
                   int(Qt.AlignmentFlag.AlignCenter), self._text)


class SeekBarFeature(QObject):
    """Wires the thumbnail preview, chapter marks and the A-B region to the seek bar."""

    def __init__(self, ctx):
        super().__init__(ctx.window if ctx.window is not None else ctx.app)
        self.ctx = ctx
        self.seek = None
        self.overlay: ThumbnailOverlay | None = None
        self._chapters: list[dict] = []
        self._ab: tuple[float, float] = (-1.0, -1.0)
        self._pending: tuple[str, float, QPoint] | None = None
        self._connected = False
        self._hover_seq = 0

        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.timeout.connect(self._request)

        P = ctx.player
        P.chapters_changed.connect(self._on_chapters)
        P.ab_loop_changed.connect(self._on_ab)
        P.file_loaded.connect(lambda _p: self._reset())
        P.stopped.connect(self._reset)
        ctx.settings.changed.connect(self._on_setting)

    # ---- setup ---------------------------------------------------------
    def attach(self) -> None:
        """Called once the main window exists (the loader runs before it is built)."""
        w = self.ctx.window
        if w is None or self.seek is not None:
            return
        try:
            self.seek = w.controls.seek
        except AttributeError:
            print("[seekbar] no seek bar in the main window, seek bar extras disabled")
            return
        self.seek.hovered.connect(self._on_hover)
        self.seek.hover_left.connect(self._hide)
        self.seek.committed.connect(self._on_committed)
        self.seek.installEventFilter(self)      # fullscreen auto-hide hides the whole bar
        self._refresh_marks()

    def eventFilter(self, obj, ev):
        if obj is self.seek and ev.type() == QEvent.Type.Hide:
            self._hide()
        return False

    # ---- state from the player -----------------------------------------
    def _on_chapters(self, chapters) -> None:
        self._chapters = list(chapters or [])
        self._refresh_marks()

    def _on_ab(self, a: float, b: float) -> None:
        self._ab = (float(a), float(b))
        self._refresh_marks()

    def _on_setting(self, key: str) -> None:
        if not key.startswith("seekbar."):
            return
        if key == "seekbar.preview" and not self.ctx.settings.get("seekbar.preview", True):
            self._hide()
        self._refresh_marks()

    def _refresh_marks(self) -> None:
        if self.seek is None:
            return
        s = self.ctx.settings
        self.seek.set_chapters(self._chapters if s.get("seekbar.chapter_marks", True) else [])
        a, b = self._ab if s.get("seekbar.ab_region", True) else (-1.0, -1.0)
        self.seek.set_ab(a, b)

    # ---- thumbnails ----------------------------------------------------
    def _provider(self):
        p = self.ctx.player.thumbnails
        if not self._connected:
            p.ready.connect(self._on_ready)
            self._connected = True
        return p

    def _allowed(self) -> bool:
        if not self.ctx.settings.get("seekbar.preview", True):
            return False
        p = self.ctx.player
        path = p.path
        if not path or is_url(path):
            return False
        if Path(path).suffix.lower() in AUDIO_EXTS:
            return False
        return p.has_video()                    # cover art in an mp3 is not a video

    def _on_hover(self, sec: float, global_pos: QPoint) -> None:
        if not self._allowed():
            self._hide()                    # audio-only / URL / previews off: nothing to show
            return
        dur = self.ctx.player.duration
        if dur > 0:
            sec = max(0.0, min(sec, dur - 0.6))     # a frame exactly at EOF cannot be grabbed
        self._hover_seq += 1
        provider = self._provider()
        bucket = provider.bucket_of(sec)
        path = self.ctx.player.path or ""
        self._pending = (path, bucket, global_pos)
        cached = provider.lookup(path, bucket)
        if cached is not None:
            self._delay.stop()
            self._show(cached, bucket, global_pos)
            return
        self._delay.start(int(self.ctx.settings.get("seekbar.preview_delay_ms", 120)))

    def _request(self) -> None:
        if self._pending is None:
            return
        path, bucket, _pos = self._pending
        self._provider().request(path, bucket, int(self.ctx.settings.get("seekbar.preview_width", 240)))

    def _on_ready(self, path: str, bucket: float, image) -> None:
        if self._pending is None or image is None:
            return
        if path != self._pending[0] or abs(bucket - self._pending[1]) > 1e-6:
            return                              # superseded by a newer hover
        self._show(image, bucket, self._pending[2])

    def _show(self, image: QImage, bucket: float, global_pos: QPoint) -> None:
        if self.seek is None:
            return
        central = self.ctx.window.centralWidget()
        if central is None:
            return
        if self.overlay is None:
            self.overlay = ThumbnailOverlay(central)
        title = self.seek.chapter_title_at(bucket)
        self.overlay.set_frame(image, f"{fmt_time(bucket)}  —  {title}" if title else fmt_time(bucket))
        self.overlay.place(central.mapFromGlobal(global_pos).x(),
                           self.seek.mapTo(central, QPoint(0, 0)).y())

    def _on_committed(self, _sec: float) -> None:
        seq = self._hover_seq                                  # keep it while drag-seeking
        QTimer.singleShot(500, lambda: self._hide_if_idle(seq))

    def _hide_if_idle(self, seq: int) -> None:
        if self.seek is None or self.overlay is None or not self.overlay.isVisible():
            return
        if self._hover_seq != seq:          # pointer came back / kept moving: the preview is wanted
            return
        if self.seek.dragging or self.seek.underMouse():
            return
        self._hide()

    def _hide(self) -> None:
        self._delay.stop()
        self._pending = None
        if self.overlay is not None:
            self.overlay.hide()

    def _reset(self) -> None:
        self._hide()


class SeekBarPage(QWidget):
    """Preferences page for the seek bar extras."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.preview = QCheckBox("Thumbnail preview while hovering the seek bar")
        self.preview.setChecked(bool(s.get("seekbar.preview", True)))
        self.width = QSpinBox()
        self.width.setRange(120, 640)
        self.width.setSingleStep(20)
        self.width.setSuffix(" px")
        self.width.setValue(int(s.get("seekbar.preview_width", 240)))
        self.delay = QSpinBox()
        self.delay.setRange(0, 1000)
        self.delay.setSingleStep(20)
        self.delay.setSuffix(" ms")
        self.delay.setValue(int(s.get("seekbar.preview_delay_ms", 120)))
        self.chapters = QCheckBox("Draw chapter marks on the seek bar")
        self.chapters.setChecked(bool(s.get("seekbar.chapter_marks", True)))
        self.ab = QCheckBox("Highlight the A-B repeat region")
        self.ab.setChecked(bool(s.get("seekbar.ab_region", True)))
        form.addRow(self.preview)
        form.addRow("Thumbnail width", self.width)
        form.addRow("Hover delay", self.delay)
        form.addRow(self.chapters)
        form.addRow(self.ab)
        form.addRow(QLabel("Thumbnails are rendered by a second, hidden mpv instance and cached in\n"
                           "5-second steps. They are switched off for URLs and audio-only files,\n"
                           "and never shown while nothing is playing."))

    def apply(self) -> None:
        s = self.ctx.settings
        s.set("seekbar.preview", self.preview.isChecked())
        s.set("seekbar.preview_width", self.width.value())
        s.set("seekbar.preview_delay_ms", self.delay.value())
        s.set("seekbar.chapter_marks", self.chapters.isChecked())
        s.set("seekbar.ab_region", self.ab.isChecked())


def register(ctx):
    feature = SeekBarFeature(ctx)
    QTimer.singleShot(0, feature.attach)      # the main window is built after feature loading
    if PreferencesDialog is not None and not any(t == "Seek bar" for t, _c in PreferencesDialog.PAGES):
        PreferencesDialog.PAGES.append(("Seek bar", SeekBarPage))
