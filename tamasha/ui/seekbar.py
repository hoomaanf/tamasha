from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QSlider, QStyle, QStyleOptionSlider, QToolTip

from ..core.utils import fmt_time


class SeekBar(QSlider):
    """Click anywhere to jump. Values are milliseconds.

    Decoration state (chapter ticks, A-B region) is pushed in by feature modules;
    the widget only draws it, so features never have to touch this file.
    """

    preview = pyqtSignal(float)            # while dragging (seconds)
    committed = pyqtSignal(float)          # on release (seconds)
    hovered = pyqtSignal(float, QPoint)    # hook for thumbnail previews: (seconds, global pos)
    hover_left = pyqtSignal()              # pointer left the bar

    TICK_H = 4                             # chapter tick height (px, drawn above the groove)
    BOOKMARK_H = 4                         # bookmark tick height (px, drawn below the groove)

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setObjectName("SeekBar")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setRange(0, 0)
        self.setMinimumHeight(22)          # keeps room for the chapter ticks above the groove
        self.dragging = False
        self._chapters: list[dict] = []
        self._bookmarks: list[float] = []
        self._ab: tuple[float, float] = (-1.0, -1.0)

    # ---- state pushed by features --------------------------------------
    def set_chapters(self, chapters) -> None:
        """chapters: mpv chapter-list entries (time, title)."""
        self._chapters = [c for c in (chapters or []) if isinstance(c, dict)]
        self.update()

    def set_bookmarks(self, times) -> None:
        """Bookmark positions in seconds (per file); drawn as golden ticks."""
        self._bookmarks = [float(t) for t in (times or [])]
        self.update()

    def set_ab(self, a: float, b: float) -> None:
        """A-B repeat points in seconds; negative = unset."""
        a, b = float(a), float(b)
        if (a, b) != self._ab:
            self._ab = (a, b)
            self.update()

    def chapter_title_at(self, sec: float) -> str:
        """Title of the chapter that contains `sec` ('' when there is none)."""
        title = ""
        best = -1.0
        for ch in self._chapters:
            t = float(ch.get("time", 0.0) or 0.0)
            if t <= sec and t >= best:
                best = t
                title = str(ch.get("title") or "")
        return title

    # ---- geometry ------------------------------------------------------
    def set_duration(self, sec: float) -> None:
        self.setMaximum(int(max(0.0, sec) * 1000))

    def set_position(self, sec: float) -> None:
        if not self.dragging:
            self.setValue(int(sec * 1000))

    def _x_of(self, sec: float) -> float:
        """Pixel x for a media time (same mapping as click-to-jump)."""
        return float(QStyle.sliderPositionFromValue(
            self.minimum(), self.maximum(), int(round(sec * 1000)), max(1, self.width()), False))

    def _value_at(self, x: float) -> int:
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(x), max(1, self.width()), False)

    def _groove_rect(self) -> QRectF:
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        r = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderGroove, self)
        if r.isNull() or r.height() <= 0:
            r = QRect(0, max(0, (self.height() - 6) // 2), self.width(), 6)
        return QRectF(r)

    # ---- painting ------------------------------------------------------
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.maximum() <= 0 or self.width() <= 0:
            return
        p = QPainter(self)
        groove = self._groove_rect()
        a, b = self._ab
        if a >= 0.0 and b > a:
            x0, x1 = self._x_of(a), self._x_of(b)
            p.fillRect(QRectF(x0, groove.top() - 1.0, max(1.0, x1 - x0), groove.height() + 2.0),
                       QColor(130, 190, 255, 95))
            p.setPen(QPen(QColor(225, 240, 255, 235)))
            for x in (x0, x1):
                p.drawLine(QPoint(int(x), int(groove.top()) - 4), QPoint(int(x), int(groove.bottom()) + 4))
        if self._chapters:
            p.setPen(QPen(QColor(170, 170, 182)))
            for ch in self._chapters:
                x = int(self._x_of(float(ch.get("time", 0.0) or 0.0)))
                p.drawLine(x, 2, x, 2 + self.TICK_H)
        if self._bookmarks:
            p.setPen(QPen(QColor(240, 190, 80)))
            y = int(groove.bottom()) + 1
            for t in self._bookmarks:
                x = int(self._x_of(t))
                p.drawLine(x, y, x, y + self.BOOKMARK_H)

    # ---- input ---------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.maximum() > 0:
            self.dragging = True
            v = self._value_at(e.position().x())
            self.setValue(v)
            self.preview.emit(v / 1000)
            e.accept()
        else:
            e.ignore()

    def mouseMoveEvent(self, e):
        if self.maximum() <= 0:
            return
        v = self._value_at(e.position().x())
        sec = v / 1000
        gp = e.globalPosition().toPoint()
        self.hovered.emit(sec, gp)
        title = self.chapter_title_at(sec)
        QToolTip.showText(gp, f"{fmt_time(sec)}  —  {title}" if title else fmt_time(sec), self)
        if self.dragging:
            self.setValue(v)
            self.preview.emit(sec)

    def mouseReleaseEvent(self, e):
        if self.dragging and e.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            self.committed.emit(self.value() / 1000)

    def leaveEvent(self, e):
        QToolTip.hideText()
        self.hover_left.emit()
        super().leaveEvent(e)

    def wheelEvent(self, e):
        e.ignore()
