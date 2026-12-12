from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class AppContext:
    """Everything a feature module needs. Passed to every `register(ctx)`."""

    app: Any
    settings: Any
    actions: Any
    player: Any
    playlist: Any
    history: Any
    session: Any
    bookmarks: Any = None
    window: Any = None  # set when MainWindow is created (features must use it lazily)
    # Right-click menu layout (see ui/menus.py). Features/plugins may edit it.
    menu_layout: list = field(default_factory=list)
    # name -> fn(QMenu): fills a submenu at the moment the context menu opens
    dynamic_menus: dict[str, Callable] = field(default_factory=dict)
    _down: bool = False

    def shutdown(self) -> None:
        if self._down:
            return
        self._down = True
        self.session.shutdown()
        if self.bookmarks is not None:
            self.bookmarks.save()
        if self.window is not None:
            self.window.video.shutdown()   # free the GL render context BEFORE terminating mpv
        self.player.shutdown()
        self.settings.save()
