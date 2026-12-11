"""
The action registry is the backbone of the app.

Everything the user can do (menu entry, toolbar button, hotkey, mouse gesture)
is an *action* with a stable id such as "playback.toggle_pause".
Features register actions; the UI only ever refers to ids.
"""
from __future__ import annotations

import traceback
from typing import Callable, Iterable

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence


class ActionRegistry(QObject):
    action_added = pyqtSignal(QAction)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._actions: dict[str, QAction] = {}
        self._default_keys: dict[str, list[str]] = {}

    # ---- registration -------------------------------------------------
    def add(
        self,
        id: str,
        text: str,
        callback: Callable,
        shortcut: str | Iterable[str] = (),
        checkable: bool = False,
        checked: bool = False,
    ) -> QAction:
        act = QAction(text, self)
        act.setObjectName(id)
        act.setCheckable(checkable)
        if checkable:
            act.setChecked(checked)
        act.setShortcutContext(Qt.ShortcutContext.WindowShortcut)

        default = [shortcut] if isinstance(shortcut, str) else list(shortcut)
        self._default_keys[id] = [k for k in default if k]
        override = (self._settings.get("hotkeys") or {}).get(id)
        keys = self._default_keys[id] if override is None else ([override] if isinstance(override, str) else list(override))
        act.setShortcuts([QKeySequence(k) for k in keys if k])

        def _run(checked_state=False, cb=callback):
            try:
                cb(checked_state) if checkable else cb()
            except Exception:
                traceback.print_exc()

        act.triggered.connect(_run)
        self._actions[id] = act
        self.action_added.emit(act)
        return act

    # ---- lookup / control ---------------------------------------------
    def qaction(self, id: str) -> QAction | None:
        return self._actions.get(id)

    def ids(self) -> list[str]:
        return list(self._actions)

    def default_keys(self, id: str) -> list[str]:
        return list(self._default_keys.get(id, []))

    def current_keys(self, id: str) -> list[str]:
        act = self._actions.get(id)
        return [s.toString() for s in act.shortcuts()] if act else []

    def set_shortcuts(self, id: str, keys: list[str]) -> None:
        act = self._actions.get(id)
        if act is not None:
            act.setShortcuts([QKeySequence(k) for k in keys if k])

    def all(self) -> list[QAction]:
        return list(self._actions.values())

    def trigger(self, id: str) -> None:
        act = self._actions.get(id)
        if act is None:
            print(f"[actions] unknown action id: {id}")
            return
        act.trigger()

    def set_checked(self, id: str, value: bool) -> None:
        """Update a checkable action's state without running its callback."""
        act = self._actions.get(id)
        if act is not None and act.isChecked() != value:
            act.blockSignals(True)
            act.setChecked(value)
            act.blockSignals(False)

    def tooltip(self, id: str) -> str:
        act = self._actions.get(id)
        if act is None:
            return ""
        text = act.text().replace("&", "")
        keys = act.shortcut().toString()
        return f"{text} ({keys})" if keys else text

    def conflicts(self) -> dict[str, list[str]]:
        seen: dict[str, list[str]] = {}
        for id, act in self._actions.items():
            for seq in act.shortcuts():
                seen.setdefault(seq.toString(), []).append(id)
        return {k: v for k, v in seen.items() if len(v) > 1}
