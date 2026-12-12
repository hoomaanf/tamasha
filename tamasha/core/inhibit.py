"""
Holding the screen and the machine awake while media plays.

mpv's own --stop-screensaver is no help here: it needs a video output that owns a
window, and Tamasha renders through libmpv inside its own OpenGL widget, so mpv
never creates one. We therefore take the inhibitor locks ourselves over D-Bus,
the way other players do:

  * org.freedesktop.login1 with "idle" - the system must not act on being idle
    (the "it suspends itself in the middle of a film" case). "sleep" is left out
    on purpose: a suspend or a shutdown the user asks for still works.
  * the desktop session - org.freedesktop.ScreenSaver (KDE, XFCE, Cinnamon, MATE)
    or org.gnome.SessionManager (GNOME): no blanking, no locking itself.

Locks are held only while something is really playing: a paused player hands the
screen back, and everything is released on exit (or by the session, if we die).
All of this is best effort - a session without D-Bus simply gets no inhibition.
"""
from __future__ import annotations

import sys

from PyQt6.QtCore import QMetaType, QObject, QTimer, QVariant

from .. import APP_ID, APP_NAME

try:                                    # QtDBus ships with PyQt6, but not with every build of it
    from PyQt6.QtDBus import QDBus, QDBusConnection, QDBusMessage
except ImportError:                     # pragma: no cover
    QDBus = QDBusConnection = QDBusMessage = None

LOGIND_SERVICE = "org.freedesktop.login1"
LOGIND_PATH = "/org/freedesktop/login1"
LOGIND_INTERFACE = "org.freedesktop.login1.Manager"
LOGIND_WHAT = "idle"
LOGIND_MODE = "block"

# "Do not blank, do not lock" calls, tried in order; the first that accepts us wins.
# GNOME is separate because its flags argument says *what* is being inhibited.
SCREENSAVER_CALLS = (
    ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver"),
    ("org.cinnamon.ScreenSaver", "/", "org.cinnamon.ScreenSaver"),
    ("org.mate.ScreenSaver", "/", "org.mate.ScreenSaver"),
    ("org.xfce.ScreenSaver", "/", "org.xfce.ScreenSaver"),
)
GNOME_SERVICE = "org.gnome.SessionManager"
GNOME_PATH = "/org/gnome/SessionManager"
GNOME_INTERFACE = "org.gnome.SessionManager"
GNOME_IDLE_FLAG = 8                     # 4 = inhibit logout, 8 = inhibit idle

REASON = "Playing media"
CONNECTION_NAME = "tamasha-inhibit"     # our own session connection (see _release_session)
CALL_TIMEOUT_MS = 2000                  # never let a stuck service freeze the GUI thread
CHECK_MS = 5000                         # mpv does not report every pause change (see Player.open)


def _uint(value: int) -> QVariant:
    """
    D-Bus methods that take a 'u' (UnInhibit cookies, GNOME's flags) need a real
    uint32: PyQt sends a plain Python int as 'i', and a strict peer such as KWin
    then answers "no such method" because of the signature mismatch.
    """
    v = QVariant(int(value))
    v.convert(QMetaType(QMetaType.Type.UInt.value))
    return v


class Inhibitor(QObject):
    """
    Keeps the screen and the machine awake while `player` is playing.

    `settings.changed` is watched, so toggling playback.keep_awake (Preferences,
    menu, settings.json) takes effect immediately. `refresh()` re-reads the world
    and also runs on a timer, because mpv does not always report a pause change.
    """

    def __init__(self, settings, player=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.player = player
        self._fd = None                 # logind: holding the descriptor IS holding the lock
        self._cookie = None             # desktop: the cookie it handed us
        self._cookie_call = None        # (service, path, interface) that handed it to us
        self._conn = None               # our own session-bus connection
        self._warned: set[str] = set()

        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

        settings.changed.connect(self._on_setting)
        if player is not None:
            player.pause_changed.connect(lambda _paused: self.refresh())
            player.stopped.connect(self.refresh)
            player.file_loaded.connect(lambda _path: self.refresh())
        self.refresh()

    # ---- public --------------------------------------------------------
    def refresh(self) -> None:
        """Hold the locks while media is playing, give them back otherwise."""
        if self._wanted():
            self._hold()
        else:
            self.release()

    def release(self) -> None:
        """Drop every lock (pause, stop, preference off, exit)."""
        self._release_logind()
        self._release_session()

    def shutdown(self) -> None:
        """App exit: stop watching, then give the locks back for good."""
        self._timer.stop()
        self.release()

    def is_inhibited(self) -> bool:
        return self._fd is not None or self._cookie is not None

    # ---- state ---------------------------------------------------------
    def _wanted(self) -> bool:
        p, s = self.player, self.settings
        if p is None or QDBusConnection is None:
            return False
        if not s.get("playback.keep_awake", True):
            return False
        return bool(p.path) and not p.is_paused()

    def _on_setting(self, key: str) -> None:
        if key == "playback.keep_awake":
            self.refresh()

    def _hold(self) -> None:
        if self._fd is None:
            self._acquire_logind()
        if self._cookie is None:
            self._acquire_session()

    # ---- logind: the machine may not suspend itself ---------------------
    def _acquire_logind(self) -> None:
        reply = self._call(QDBusConnection.systemBus(), LOGIND_SERVICE, LOGIND_PATH,
                           LOGIND_INTERFACE, "Inhibit",
                           LOGIND_WHAT, APP_NAME, REASON, LOGIND_MODE)
        if reply is None or not reply.arguments():
            return
        fd = reply.arguments()[0]
        if getattr(fd, "fileDescriptor", lambda: -1)() < 0:
            self._warn("logind", f"unexpected answer: {fd!r}")
            return
        self._fd = fd                   # keep the object: the lock lives as long as its descriptor

    def _release_logind(self) -> None:
        self._fd = None                 # closing the descriptor takes the lock back

    # ---- desktop session: the screen may not blank or lock --------------
    def _acquire_session(self) -> None:
        conn = self._open()
        if conn is None:
            return
        for service, path, interface in SCREENSAVER_CALLS:
            cookie = self._cookie_from(self._call(conn, service, path, interface, "Inhibit",
                                                 APP_NAME, REASON, warn=False))
            if cookie is not None:
                self._cookie, self._cookie_call = cookie, (service, path, interface)
                return
        cookie = self._cookie_from(self._call(conn, GNOME_SERVICE, GNOME_PATH, GNOME_INTERFACE,
                                             "Inhibit", APP_ID, _uint(0), REASON,
                                             _uint(GNOME_IDLE_FLAG), warn=False))
        if cookie is not None:
            self._cookie, self._cookie_call = cookie, (GNOME_SERVICE, GNOME_PATH, GNOME_INTERFACE)
            return
        self._warn("desktop", "no screensaver service answered; the screen may still blank")

    def _release_session(self) -> None:
        if self._cookie is not None and self._conn is not None:
            service, path, interface = self._cookie_call
            reply = self._call(self._conn, service, path, interface, "UnInhibit",
                               _uint(self._cookie), warn=False)
            if reply is None:           # e.g. an implementation without UnInhibit: dropping the
                self._drop_connection()  # connection releases everything it holds for us
        self._cookie = None
        self._cookie_call = None

    @staticmethod
    def _cookie_from(reply) -> int | None:
        if reply is None or not reply.arguments():
            return None
        cookie = reply.arguments()[0]
        return int(cookie) if isinstance(cookie, int) else None

    def _open(self):
        """A session connection of our own, kept for as long as we need it."""
        if self._conn is not None and not self._conn.isConnected():
            self._drop_connection()     # the bus went away (restart): start over
        if self._conn is None:
            conn = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, CONNECTION_NAME)
            if conn.isConnected():
                self._conn = conn
            else:
                self._warn("session bus", "not reachable")
        return self._conn

    def _drop_connection(self) -> None:
        if self._conn is not None:
            QDBusConnection.disconnectFromBus(CONNECTION_NAME)
            self._conn = None

    # ---- plumbing ------------------------------------------------------
    def _call(self, conn, service, path, interface, method, *args, warn: bool = True):
        """One blocking D-Bus call; None - plus at most one message per service - on failure."""
        if conn is None or not conn.isConnected():
            return None
        msg = QDBusMessage.createMethodCall(service, path, interface, method)
        msg.setArguments(list(args))
        try:
            reply = conn.call(msg, QDBus.CallMode.Block, CALL_TIMEOUT_MS)
        except Exception as e:
            if warn:
                self._warn(service, str(e))
            return None
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            if warn:
                self._warn(service, reply.errorMessage())
            return None
        return reply

    def _warn(self, where: str, text: str) -> None:
        if where in self._warned:
            return
        self._warned.add(where)
        print(f"[inhibit] {where}: {text}", file=sys.stderr)
