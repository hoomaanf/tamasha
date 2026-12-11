"""
Video surface: a QOpenGLWidget that libmpv renders into through its render API.
This is what makes it work on Wayland *and* X11 (no native window id embedding).
"""
from __future__ import annotations

import mpv
from PyQt6.QtCore import QByteArray, QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QOpenGLContext
from PyQt6.QtOpenGLWidgets import QOpenGLWidget


def _get_proc_address(_ctx, name):
    gl = QOpenGLContext.currentContext()
    if gl is None:
        return 0
    addr = gl.getProcAddress(QByteArray(name))
    return int(addr) if addr is not None else 0


class GLVideoWidget(QOpenGLWidget):
    clicked = pyqtSignal()
    double_clicked = pyqtSignal()
    middle_clicked = pyqtSignal()
    wheel_scrolled = pyqtSignal(int)        # +1 up / -1 down
    mouse_moved = pyqtSignal()
    context_requested = pyqtSignal(QPoint)  # global position
    _frame_ready = pyqtSignal()

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self._player = player
        self._ctx = None
        self._proc_fn = None
        self._skip_release = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._frame_ready.connect(self.update)   # mpv thread -> GUI thread

    # ---- GL / mpv ------------------------------------------------------
    def initializeGL(self):
        self._proc_fn = mpv.MpvGlGetProcAddressFn(_get_proc_address)  # keep a reference!
        self._ctx = mpv.MpvRenderContext(
            self._player.mpv, "opengl",
            opengl_init_params={"get_proc_address": self._proc_fn},
        )
        self._ctx.update_cb = lambda: self._frame_ready.emit()
        self.frameSwapped.connect(self._on_swapped)

    def paintGL(self):
        if self._ctx is None:
            return
        dpr = self.devicePixelRatioF()
        w = max(1, round(self.width() * dpr))
        h = max(1, round(self.height() * dpr))
        self._ctx.update()
        self._ctx.render(
            # QOpenGLWidget's framebuffer has the OpenGL (bottom-left) origin, so the frame
            # must be flipped on the way in; without this the video is upside down.
            flip_y=True,
            opengl_fbo={"w": w, "h": h, "fbo": self.defaultFramebufferObject()},
        )

    def _on_swapped(self):
        report = getattr(self._ctx, "report_swap", None)
        if report:
            report()

    def shutdown(self):
        """Must run before the Player is terminated."""
        if self._ctx is not None:
            self.makeCurrent()
            try:
                self._ctx.free()
            finally:
                self._ctx = None
                self.doneCurrent()

    # ---- input events (the window maps them to actions) ----------------
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if self._skip_release:
                self._skip_release = False
            else:
                self.clicked.emit()
        elif e.button() == Qt.MouseButton.MiddleButton:
            self.middle_clicked.emit()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._skip_release = True
            self.double_clicked.emit()

    def mouseMoveEvent(self, e):
        self.mouse_moved.emit()

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if dy:
            self.wheel_scrolled.emit(1 if dy > 0 else -1)

    def contextMenuEvent(self, e):
        self.context_requested.emit(e.globalPos())
