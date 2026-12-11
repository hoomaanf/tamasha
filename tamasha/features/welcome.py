"""
Idle screen: what a player shows when nothing is loaded.

Tamasha can be started empty - this overlay sits on the video area with the logo,
a drop hint and buttons until a file is opened, and comes back when playback is
stopped. Clicking it behaves like clicking the video (pause / fullscreen / menu),
and files can be dropped straight onto it.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QSize, QTimer, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME
from ..ui import icons
from ..ui.theme import signals as theme_signals

TITLE_COLOR = "#ffffff"
TEXT_COLOR = "#b3b3c0"
LOGO_PX = 96     # the artwork is wide (an eye), so it needs a bit more room


class WelcomeOverlay(QWidget):
    """Logo + hint + Open buttons, laid over the video area while nothing is loaded."""

    def __init__(self, ctx, parent: QWidget):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("WelcomeOverlay")
        self.setAutoFillBackground(False)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(icons.app_icon().pixmap(QSize(LOGO_PX, LOGO_PX)))

        title = QLabel(APP_NAME)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setPointSizeF(font.pointSizeF() + 10)
        font.setBold(True)
        title.setFont(font)
        title.setStyleSheet(f"color: {TITLE_COLOR};")

        hint = QLabel("Drop a video, a music file or a folder here")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"color: {TEXT_COLOR};")

        keys = QLabel("Ctrl+O open · Ctrl+U URL · Space play/pause · Enter fullscreen · F5 preferences")
        keys.setAlignment(Qt.AlignmentFlag.AlignCenter)
        keys.setStyleSheet(f"color: {TEXT_COLOR};")

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self._buttons: list[tuple[QPushButton, str]] = []
        for action_id, text, icon_name in (("playback.open_file", "Open file…", "folder_open"),
                                           ("playback.open_url", "Open URL…", "url")):
            button = QPushButton(text)
            button.setIcon(icons.icon(icon_name))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # window shortcuts keep working
            button.setMinimumWidth(130)
            button.clicked.connect(lambda _=False, a=action_id: ctx.actions.trigger(a))
            self._buttons.append((button, icon_name))
            row.addWidget(button)
        row.addStretch(1)
        theme_signals.changed.connect(self._on_theme_changed)   # re-tint the button icons

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(6)
        lay.addStretch(1)
        lay.addWidget(logo)
        lay.addWidget(title)
        lay.addSpacing(4)
        lay.addWidget(hint)
        lay.addLayout(row)
        lay.addSpacing(4)
        lay.addWidget(keys)
        lay.addStretch(1)

    def _on_theme_changed(self, _skin: str) -> None:
        for button, icon_name in self._buttons:
            button.setIcon(icons.icon(icon_name))

    # clicking the idle screen acts on the video (pause / fullscreen / menu / volume)
    def mouseReleaseEvent(self, e):
        video = self.ctx.window.video
        if e.button() == Qt.MouseButton.LeftButton:
            video.clicked.emit()
        elif e.button() == Qt.MouseButton.MiddleButton:
            video.middle_clicked.emit()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.ctx.window.video.double_clicked.emit()

    def contextMenuEvent(self, e):
        self.ctx.window.video.context_requested.emit(e.globalPos())

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if dy:
            self.ctx.window.video.wheel_scrolled.emit(1 if dy > 0 else -1)


class Welcome(QObject):
    """Keeps the overlay sized to the video area and in sync with the player."""

    def __init__(self, ctx):
        super().__init__(ctx.window if ctx.window is not None else ctx.app)
        self.ctx = ctx
        self.overlay: WelcomeOverlay | None = None
        self._want: bool | None = None
        ctx.player.file_loaded.connect(lambda _p: self.update())
        ctx.player.position_changed.connect(lambda _s: self.update())
        ctx.player.stopped.connect(self.update)

    def attach(self) -> None:
        """Called once the main window exists (feature loading happens before that)."""
        window = self.ctx.window
        if window is None or self.overlay is not None:
            return
        try:
            central = window.centralWidget()
            window.video.installEventFilter(self)   # keep the overlay on the video rect
        except AttributeError:
            print("[welcome] no video surface, idle screen disabled")
            return
        self.overlay = WelcomeOverlay(self.ctx, central)
        self._sync()
        self.update()

    def eventFilter(self, obj, ev):
        if obj is self.ctx.window.video and ev.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._sync()
        return False

    def update(self) -> None:
        if self.overlay is None:
            return
        want = self.ctx.player.path is None
        if want != self._want:
            self._want = want
            self.overlay.setVisible(want)
            if want:
                self._sync()

    def _sync(self) -> None:
        if self.overlay is None:
            return
        self.overlay.setGeometry(self.ctx.window.video.geometry())
        self.overlay.raise_()


def register(ctx):
    welcome = Welcome(ctx)
    QTimer.singleShot(0, welcome.attach)            # the main window is built after feature loading
