from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QWidget,
)

from ..core.playlist_io import (
    PLAYLIST_EXTS,
    PLAYLIST_FILTER,
    read_playlist_file,
    save_playlist_file,
)
from ..core.settings import config_dir
from ..core.utils import MEDIA_EXTS, is_url

try:                                    # the dialog module is imported lazily; keep the page optional
    from ..ui.preferences import PreferencesDialog
except Exception:                       # pragma: no cover - only if ui.preferences is refactored
    PreferencesDialog = None

REPEAT_MODES = ["off", "all", "one"]
MEDIA_FILTER = "Media files (" + " ".join("*" + e for e in sorted(MEDIA_EXTS)) + ");;All files (*)"


class PlaylistPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.auto = QCheckBox("Calculate the playlist's total time automatically")
        self.auto.setChecked(bool(s.get("playlist.auto_duration", True)))
        form.addRow(self.auto)
        form.addRow(QLabel("Each item's length and the playlist total are read in the background by a\n"
                           "hidden mpv instance and cached, so a second run is instant. With this off,\n"
                           "the times are only calculated when you double-click the line under the\n"
                           "playlist (or Playlist menu → Recalculate the total time)."))

    def apply(self) -> None:
        self.ctx.settings.set("playlist.auto_duration", self.auto.isChecked())


def register(ctx):
    A, P, S, st = ctx.actions, ctx.player, ctx.session, ctx.settings
    pl = ctx.playlist

    def toggle(on):
        ctx.window.playlist_dock.setVisible(on)
        st.set("ui.playlist_visible", on)

    def cycle_repeat():
        cur = st.get("playback.repeat", "off")
        nxt = REPEAT_MODES[(REPEAT_MODES.index(cur) + 1) % len(REPEAT_MODES)] if cur in REPEAT_MODES else "off"
        st.set("playback.repeat", nxt)
        P.osd(f"Repeat: {nxt}")

    def shuffle(on):
        st.set("playback.shuffle", on)
        P.osd("Shuffle: " + ("on" if on else "off"))

    A.add("playlist.toggle", "Show playlist", toggle, "F6", checkable=True,
          checked=bool(st.get("ui.playlist_visible")))
    A.add("playlist.cycle_repeat", "Repeat mode (off / all / one)", cycle_repeat, "Ctrl+R")
    A.add("playlist.toggle_shuffle", "Shuffle", shuffle, "Ctrl+H", checkable=True,
          checked=bool(st.get("playback.shuffle")))

    # ---- manual playlist files (M3U/M3U8/XSPF) -------------------------
    def open_playlist():
        start = st.get("general.last_dir") or str(Path.home())
        filename, _ = QFileDialog.getOpenFileName(ctx.window, "Open playlist", start, PLAYLIST_FILTER)
        if not filename:
            return
        try:
            items = read_playlist_file(filename)
        except Exception as e:
            QMessageBox.warning(ctx.window, "Open playlist", f"Could not read playlist:\n{e}")
            return
        if not items:
            QMessageBox.information(ctx.window, "Open playlist", "This playlist has no entries.")
            return
        st.set("general.last_dir", str(Path(filename).parent))
        pl.replace(items)
        first = next((i for i, item in enumerate(items)
                      if is_url(item) or Path(item).is_file()), 0)
        S.play_index(first)
        P.osd(f"Playlist loaded: {len(items)} item(s)")

    def save_playlist():
        if not pl.items:
            QMessageBox.information(ctx.window, "Save playlist", "The playlist is empty.")
            return
        start_dir = st.get("general.last_dir") or str(Path.home())
        default = str(Path(start_dir) / "playlist.m3u8")
        filename, selected = QFileDialog.getSaveFileName(ctx.window, "Save playlist", default, PLAYLIST_FILTER)
        if not filename:
            return
        target = Path(filename)
        if target.suffix.lower() not in PLAYLIST_EXTS:
            target = Path(str(target) + (".xspf" if "XSPF" in selected.upper() else ".m3u8"))
        try:
            saved = save_playlist_file(target, pl.items)
        except Exception as e:
            QMessageBox.warning(ctx.window, "Save playlist", f"Could not save playlist:\n{e}")
            return
        st.set("general.last_dir", str(saved.parent))
        P.osd(f"Playlist saved: {saved.name}")

    # ---- append without replacing the current list ----------------------
    def add_files():
        start = st.get("general.last_dir") or str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(ctx.window, "Add files to playlist", start, MEDIA_FILTER)
        if not files:
            return
        st.set("general.last_dir", str(Path(files[0]).parent))
        before = len(pl.items)
        S.open_paths(files, append=True, play=False)
        P.osd(f"Added {len(pl.items) - before} item(s) to playlist")

    def add_folder():
        start = st.get("general.last_dir") or str(Path.home())
        folder = QFileDialog.getExistingDirectory(ctx.window, "Add folder to playlist", start)
        if not folder:
            return
        st.set("general.last_dir", folder)
        before = len(pl.items)
        S.open_paths([folder], append=True, play=False)
        P.osd(f"Added {len(pl.items) - before} item(s) to playlist")

    def add_url():
        text, ok = QInputDialog.getText(ctx.window, "Add URL to playlist", "URL:", QLineEdit.EchoMode.Normal)
        if not ok or not text.strip():
            return
        before = len(pl.items)
        S.open_paths([text.strip()], append=True, play=False)
        P.osd(f"Added {len(pl.items) - before} item(s) to playlist")

    # ---- edit helpers ---------------------------------------------------
    def undo():
        if pl.undo():
            P.osd("Playlist undo")

    def sort_name():
        pl.sort("name")
        P.osd("Playlist sorted by name")

    def sort_path():
        pl.sort("path")
        P.osd("Playlist sorted by path")

    A.add("playlist.open", "Open playlist…", open_playlist)
    A.add("playlist.save", "Save playlist…", save_playlist)
    A.add("playlist.add_files", "Add files to playlist…", add_files)
    A.add("playlist.add_folder", "Add folder to playlist…", add_folder)
    A.add("playlist.add_url", "Add URL to playlist…", add_url)
    A.add("playlist.undo", "Undo playlist change", undo)
    A.add("playlist.sort_name", "Sort playlist by name", sort_name)
    A.add("playlist.sort_path", "Sort playlist by path", sort_path)
    A.add("playlist.clear", "Clear playlist", pl.clear)

    def sync_state() -> None:
        act = A.qaction("playlist.undo")
        if act is not None:
            act.setEnabled(pl.can_undo())

    pl.changed.connect(sync_state)
    sync_state()

    # ---- remember the playlist between runs -----------------------------
    state_file = config_dir() / "playlist.m3u8"

    def autosave_enabled() -> bool:
        return bool(st.get("playlist.autosave", True))

    def save_state():
        if not autosave_enabled():
            return
        try:
            save_playlist_file(state_file, pl.items)
        except Exception as e:
            print(f"[playlist] autosave failed: {e}")

    def restore_state():
        if not autosave_enabled() or not state_file.is_file():
            return
        try:
            items = read_playlist_file(state_file)
        except Exception as e:
            print(f"[playlist] could not restore saved playlist: {e}")
            return
        if items:
            pl.replace(items, undo=False)

    save_timer = QTimer(ctx.app)
    save_timer.setSingleShot(True)
    save_timer.setInterval(400)
    save_timer.timeout.connect(save_state)

    restore_state()

    def on_playlist_changed() -> None:
        if autosave_enabled():
            save_timer.start()

    pl.changed.connect(on_playlist_changed)
    ctx.app.aboutToQuit.connect(save_state)

    def on_setting_changed(key: str) -> None:
        if key != "playlist.autosave":
            return
        if autosave_enabled():
            save_timer.start()
        else:
            save_timer.stop()
            try:
                state_file.unlink(missing_ok=True)
            except OSError:
                pass

    st.changed.connect(on_setting_changed)

    if PreferencesDialog is not None and not any(t == "Playlist" for t, _c in PreferencesDialog.PAGES):
        PreferencesDialog.PAGES.append(("Playlist", PlaylistPage))
