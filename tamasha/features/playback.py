from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QInputDialog, QLineEdit

from ..core.utils import MEDIA_EXTS, fmt_time, parse_time

FILTER = "Media files (" + " ".join("*" + e for e in sorted(MEDIA_EXTS)) + ");;All files (*)"


def register(ctx):
    A, P, S, st = ctx.actions, ctx.player, ctx.session, ctx.settings

    # ---- open ----
    def open_files():
        start = st.get("general.last_dir") or str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(ctx.window, "Open media", start, FILTER)
        if files:
            st.set("general.last_dir", str(Path(files[0]).parent))
            S.open_paths(files)

    def open_folder():
        start = st.get("general.last_dir") or str(Path.home())
        d = QFileDialog.getExistingDirectory(ctx.window, "Open folder", start)
        if d:
            st.set("general.last_dir", d)
            S.open_paths([d])

    def open_url():
        text, ok = QInputDialog.getText(ctx.window, "Open URL", "URL:", QLineEdit.EchoMode.Normal)
        if ok and text.strip():
            S.open_paths([text.strip()])

    A.add("playback.open_file", "Open file…", open_files, "Ctrl+O")
    A.add("playback.open_folder", "Open folder…", open_folder, "Ctrl+Shift+O")
    A.add("playback.open_url", "Open URL…", open_url, "Ctrl+U")

    # ---- transport ----
    A.add("playback.toggle_pause", "Play / Pause", P.toggle_pause, "Space")
    A.add("playback.stop", "Stop", S.stop, "S")
    A.add("playback.prev", "Previous", S.prev, "PgUp")
    A.add("playback.next", "Next", lambda: S.next(), "PgDown")

    def seeker(key, sign):
        def run():
            P.seek(float(st.get(f"playback.{key}", 5)) * sign)
            P.osd_progress()
        return run

    for key, back, fwd in (
        ("seek_small", "Left", "Right"),
        ("seek_medium", "Ctrl+Left", "Ctrl+Right"),
        ("seek_large", "Shift+Left", "Shift+Right"),
    ):
        label = key.split("_")[1]
        A.add(f"playback.{key.replace('seek_', 'seek_back_')}", f"Back ({label})", seeker(key, -1), back)
        A.add(f"playback.{key.replace('seek_', 'seek_forward_')}", f"Forward ({label})", seeker(key, +1), fwd)

    def goto_time():
        text, ok = QInputDialog.getText(
            ctx.window, "Go to time", f"hh:mm:ss  (duration {fmt_time(P.duration)}):", QLineEdit.EchoMode.Normal
        )
        t = parse_time(text) if ok else None
        if t is not None:
            P.seek(t, "absolute")

    A.add("playback.goto_time", "Go to time…", goto_time, "Ctrl+G")
    A.add("playback.frame_step", "Next frame", P.frame_step, "F")
    A.add("playback.frame_back", "Previous frame", P.frame_back_step, "D")

    # ---- speed ----
    def speed(delta=None):
        def run():
            step = float(st.get("playback.speed_step", 0.1))
            P.set_speed(1.0 if delta is None else P.speed + delta * step)
            P.osd(f"Speed: {P.get('speed', 1.0):.2f}x")
        return run

    A.add("playback.speed_up", "Faster", speed(+1), "C")
    A.add("playback.speed_down", "Slower", speed(-1), "X")
    A.add("playback.speed_reset", "Normal speed", speed(None), "Z")

    # ---- A-B repeat ----
    def ab_loop():
        a, b = P.get("ab-loop-a"), P.get("ab-loop-b")
        a_set, b_set = isinstance(a, (int, float)), isinstance(b, (int, float))
        if not a_set:
            P.set("ab-loop-a", P.position)
            P.osd("A set")
        elif not b_set:
            P.set("ab-loop-b", P.position)
            P.osd("A-B repeat on")
        else:
            P.set("ab-loop-a", "no")
            P.set("ab-loop-b", "no")
            P.osd("A-B repeat off")

    A.add("playback.ab_loop", "A-B repeat", ab_loop, "Ctrl+L")
    A.add("playback.quit", "Exit", lambda: ctx.window.close(), "Ctrl+Q")

    # ---- dynamic submenus ----
    def chapters_menu(menu):
        current = P.get("chapter", -1)
        for i, ch in enumerate(P.chapters):
            act = menu.addAction(f"{i + 1}. {ch.get('title', '')}  ({fmt_time(ch.get('time', 0))})")
            act.setCheckable(True)
            act.setChecked(i == current)
            act.triggered.connect(lambda _=False, i=i: P.set("chapter", i))

    def recent_menu(menu):
        for path in ctx.history.recent(10):
            name = path if "://" in path else Path(path).name
            menu.addAction(name, lambda p=path: S.open_paths([p]))

    ctx.dynamic_menus["chapters"] = chapters_menu
    ctx.dynamic_menus["recent"] = recent_menu
