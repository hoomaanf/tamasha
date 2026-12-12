"""
Preferences dialog (PotPlayer-style: page tree on the left, page on the right).
To add a page: write a QWidget with an apply() method and add it in PreferencesDialog.PAGES.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
    QHeaderView, QKeySequenceEdit, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core.settings import config_dir
from .theme import apply_theme, available_styles as style_names, current_style


class GeneralPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.single = QCheckBox("Open files in the running window")
        self.single.setChecked(bool(s.get("general.single_instance")))
        self.follow = QCheckBox("Follow the desktop appearance (style, colours, icons)")
        self.follow.setChecked(bool(s.get("ui.follow_system", True)))

        self.style = QComboBox()
        self.style.addItem("Follow the desktop", "auto")
        for name in style_names():
            self.style.addItem(name, name)
        current = str(s.get("ui.style", "auto") or "auto")
        self.style.setCurrentIndex(max(0, self.style.findData(current)))

        self.skin = QComboBox()
        skins = ["dark", "light"]
        d = config_dir() / "skins"
        if d.is_dir():
            skins += sorted(p.stem for p in d.glob("*.qss"))
        self.skin.addItems(dict.fromkeys(skins))
        self.skin.setCurrentText(s.get("ui.skin", "dark"))

        self.system_icons = QCheckBox("Use the desktop icon theme (Breeze, Papirus, …)")
        self.system_icons.setChecked(bool(s.get("ui.system_icons", True)))

        form.addRow(self.single)
        form.addRow(self.follow)
        form.addRow("Widget style", self.style)
        form.addRow("Skin", self.skin)
        form.addRow(self.system_icons)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        form.addRow(self.note)
        form.addRow(QLabel("Custom skins: " + str(config_dir() / "skins") + "/<name>.qss"))

        self.follow.toggled.connect(lambda _on: self._sync_enabled())
        self.style.currentIndexChanged.connect(lambda _i: self._sync_enabled())
        self._sync_enabled()          # last: it needs the note label

    def _sync_enabled(self) -> None:
        """Following the desktop = native style + desktop palette; skins are Fusion based."""
        following = self.follow.isChecked()
        self.style.setEnabled(following)
        self.skin.setEnabled(not following)
        if following:
            chosen = self.style.currentData() or "auto"
            where = "the desktop style" if chosen == "auto" else f"{chosen}"
            self.note.setText(f"Using {where} (now: {current_style(self.ctx.app)}) with the desktop "
                              "colours and palette. Tamasha's own skins are used when this is switched off.")
        else:
            self.note.setText("Tamasha skin (Fusion based): the skin below decides the colours, "
                              "icons follow the skin.")

    def apply(self):
        s = self.ctx.settings
        s.set("general.single_instance", self.single.isChecked())
        s.set("ui.follow_system", self.follow.isChecked())
        s.set("ui.style", self.style.currentData() or "auto")
        s.set("ui.skin", self.skin.currentText())
        s.set("ui.system_icons", self.system_icons.isChecked())
        apply_theme(self.ctx.app, s)


class PlaybackPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.resume = QCheckBox("Resume where I stopped")
        self.resume.setChecked(bool(s.get("playback.resume")))
        self.autonext = QCheckBox("Play the next item automatically")
        self.autonext.setChecked(bool(s.get("playback.autoplay_next")))
        self.keep_awake = QCheckBox("Keep the screen and the computer awake while playing")
        self.keep_awake.setChecked(bool(s.get("playback.keep_awake", True)))
        self.repeat = QComboBox()
        self.repeat.addItems(["off", "all", "one"])
        self.repeat.setCurrentText(s.get("playback.repeat", "off"))
        self.seeks = {}
        form.addRow(self.resume)
        form.addRow(self.autonext)
        form.addRow(self.keep_awake)
        form.addRow("Repeat", self.repeat)
        for key, label in (("seek_small", "Small seek (s)"), ("seek_medium", "Medium seek (s)"), ("seek_large", "Large seek (s)")):
            sp = QSpinBox()
            sp.setRange(1, 3600)
            sp.setValue(int(s.get(f"playback.{key}", 5)))
            self.seeks[key] = sp
            form.addRow(label, sp)
        self.step = QDoubleSpinBox()
        self.step.setRange(0.01, 1.0)
        self.step.setSingleStep(0.05)
        self.step.setValue(float(s.get("playback.speed_step", 0.1)))
        form.addRow("Speed step", self.step)
        form.addRow(QLabel("Keeping awake stops idle blanking and idle suspend; a suspend or a "
                           "shutdown you ask for still works."))

    def apply(self):
        s = self.ctx.settings
        s.set("playback.resume", self.resume.isChecked())
        s.set("playback.autoplay_next", self.autonext.isChecked())
        s.set("playback.keep_awake", self.keep_awake.isChecked())
        s.set("playback.repeat", self.repeat.currentText())
        for key, sp in self.seeks.items():
            s.set(f"playback.{key}", sp.value())
        s.set("playback.speed_step", round(self.step.value(), 2))


class VideoPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        form = QFormLayout(self)
        self.hwdec = QComboBox()
        self.hwdec.setEditable(True)
        self.hwdec.addItems(["auto-safe", "auto", "no", "vaapi", "nvdec", "vulkan"])
        self.hwdec.setCurrentText(ctx.settings.get("video.hwdec", "auto-safe"))
        form.addRow("Hardware decoding", self.hwdec)
        form.addRow(QLabel("Applies immediately; 'no' = software decoding."))

        self.shaders_dir = config_dir() / "shaders"
        self.shaders_dir.mkdir(parents=True, exist_ok=True)
        open_shaders = QPushButton("Open folder")
        open_shaders.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.shaders_dir))))
        form.addRow("Shaders", open_shaders)
        form.addRow(QLabel("Pick them in Video → Shaders; drop .hook/.glsl files into " + str(self.shaders_dir)))

        self.visualizer = QComboBox()
        self.visualizer.addItem("Off", "off")
        for mode, label in (("bars", "Bars"), ("waves", "Waves"), ("scope", "Scope")):
            self.visualizer.addItem(label, mode)
        current = str(ctx.settings.get("video.visualizer", "bars") or "bars")
        self.visualizer.setCurrentIndex(max(0, self.visualizer.findData(current)))
        form.addRow("Audio visualization", self.visualizer)
        form.addRow(QLabel("What to show for audio files that have no cover art (real videos are\n"
                           "never touched). Also in Video → Visualization."))

    def apply(self):
        v = self.hwdec.currentText().strip() or "auto-safe"
        if v != self.ctx.settings.get("video.hwdec"):
            self.ctx.settings.set("video.hwdec", v)
            self.ctx.player.set("hwdec", v)
        self.ctx.settings.set("video.visualizer", self.visualizer.currentData() or "bars")


class AudioPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.step = QSpinBox()
        self.step.setRange(1, 25)
        self.step.setValue(int(s.get("audio.volume_step", 5)))
        self.vmax = QSpinBox()
        self.vmax.setRange(100, 400)
        self.vmax.setValue(int(s.get("audio.volume_max", 200)))
        form.addRow("Volume step (%)", self.step)
        form.addRow("Maximum volume (%)", self.vmax)
        form.addRow(QLabel("Maximum volume takes effect after restart."))
        self.equalizer = QPushButton("Equalizer…")
        self.equalizer.clicked.connect(lambda: self.ctx.actions.trigger("audio.equalizer_settings"))
        form.addRow(self.equalizer)

    def apply(self):
        self.ctx.settings.set("audio.volume_step", self.step.value())
        self.ctx.settings.set("audio.volume_max", self.vmax.value())


class HotkeysPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        reg = ctx.actions
        self.ids = sorted(reg.ids(), key=lambda i: (i.split(".")[0], reg.qaction(i).text()))
        self.editors: dict[str, QKeySequenceEdit] = {}
        self.initial: dict[str, str] = {}

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search actions…")
        self.search.textChanged.connect(self._filter)
        self.table = QTableWidget(len(self.ids), 3)
        self.table.setHorizontalHeaderLabels(["Action", "Shortcut", "Note"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        for r, id in enumerate(self.ids):
            act = reg.qaction(id)
            self.table.setItem(r, 0, QTableWidgetItem(f"{act.text().replace('&', '')}   [{id}]"))
            ed = QKeySequenceEdit()
            ed.setMaximumSequenceLength(1)
            keys = reg.current_keys(id)
            ed.setKeySequence(QKeySequence(keys[0] if keys else ""))
            self.initial[id] = ed.keySequence().toString()
            self.editors[id] = ed
            self.table.setCellWidget(r, 1, ed)
            self.table.setItem(r, 2, QTableWidgetItem(""))
        for ed in self.editors.values():
            ed.keySequenceChanged.connect(self._check)

        b_clear = QPushButton("Clear selected")
        b_reset = QPushButton("Reset selected")
        b_all = QPushButton("Reset all")
        b_clear.clicked.connect(lambda: self._for_selected(lambda id: ""))
        b_reset.clicked.connect(lambda: self._for_selected(lambda id: (reg.default_keys(id) or [""])[0]))
        b_all.clicked.connect(lambda: [self._set(id, (reg.default_keys(id) or [""])[0]) for id in self.ids])
        row = QHBoxLayout()
        for b in (b_clear, b_reset, b_all):
            row.addWidget(b)
        row.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addWidget(self.search)
        lay.addWidget(self.table, 1)
        lay.addLayout(row)
        self._check()

    def _set(self, id, key):
        self.editors[id].setKeySequence(QKeySequence(key))

    def _for_selected(self, fn):
        for r in {i.row() for i in self.table.selectedIndexes()}:
            id = self.ids[r]
            self._set(id, fn(id))

    def _filter(self, text):
        t = text.lower()
        for r, id in enumerate(self.ids):
            self.table.setRowHidden(r, bool(t) and t not in self.table.item(r, 0).text().lower())

    def _check(self, *_):
        seen: dict[str, list[int]] = {}
        for r, id in enumerate(self.ids):
            k = self.editors[id].keySequence().toString()
            if k:
                seen.setdefault(k, []).append(r)
        for r in range(len(self.ids)):
            self.table.item(r, 2).setText("")
            self.table.item(r, 0).setBackground(QColor(0, 0, 0, 0))
        for k, rows in seen.items():
            if len(rows) > 1:
                for r in rows:
                    self.table.item(r, 2).setText("Conflict")
                    self.table.item(r, 0).setBackground(QColor(120, 40, 40))

    def apply(self):
        reg, s = self.ctx.actions, self.ctx.settings
        overrides = dict(s.get("hotkeys") or {})
        for id in self.ids:
            now = self.editors[id].keySequence().toString()
            if now == self.initial[id]:
                continue                    # untouched row: keep whatever was stored (multi-key defaults survive)
            keys = [now] if now else []
            if keys == reg.default_keys(id):
                overrides.pop(id, None)
            else:
                overrides[id] = keys
            reg.set_shortcuts(id, keys)
            self.initial[id] = now
        s.set("hotkeys", overrides)


class MousePage(QWidget):
    GESTURES = [("click", "Left click"), ("double_click", "Double click"), ("middle_click", "Middle click"),
                ("wheel_up", "Wheel up"), ("wheel_down", "Wheel down")]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        reg = ctx.actions
        form = QFormLayout(self)
        self.combos: dict[str, QComboBox] = {}
        ids = sorted(reg.ids())
        for g, label in self.GESTURES:
            cb = QComboBox()
            cb.addItem("(nothing)", "")
            for id in ids:
                cb.addItem(f"{reg.qaction(id).text().replace('&', '')}   [{id}]", id)
            cb.setCurrentIndex(max(0, cb.findData(ctx.settings.get(f"mouse.{g}", ""))))
            self.combos[g] = cb
            form.addRow(label, cb)

    def apply(self):
        for g, cb in self.combos.items():
            self.ctx.settings.set(f"mouse.{g}", cb.currentData() or "")


class AdvancedPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Raw mpv options, one per line:  name=value   (e.g. sub-codepage=cp1256)"))
        self.edit = QPlainTextEdit()
        opts = ctx.settings.get("mpv_options") or {}
        self.edit.setPlainText("\n".join(f"{k}={v}" for k, v in opts.items()))
        lay.addWidget(self.edit, 1)
        lay.addWidget(QLabel("Applied immediately where mpv allows it; the rest on next start."))

    def apply(self):
        opts = {}
        for line in self.edit.toPlainText().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip():
                    opts[k.strip()] = v.strip()
        self.ctx.settings.set("mpv_options", opts)
        for k, v in opts.items():
            self.ctx.player.set(k, v)


class PreferencesDialog(QDialog):
    PAGES = [("General", GeneralPage), ("Playback", PlaybackPage), ("Video", VideoPage), ("Audio", AudioPage),
             ("Hotkeys", HotkeysPage), ("Mouse", MousePage), ("Advanced", AdvancedPage)]

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.resize(820, 560)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setFixedWidth(170)
        self.stack = QStackedWidget()
        self.pages = []
        for i, (title, cls) in enumerate(self.PAGES):
            page = cls(ctx)
            self.pages.append(page)
            self.stack.addWidget(page)
            self.tree.addTopLevelItem(QTreeWidgetItem([title]))
        self.tree.currentItemChanged.connect(lambda cur, _p: self.stack.setCurrentIndex(self.tree.indexOfTopLevelItem(cur)))
        self.tree.setCurrentItem(self.tree.topLevelItem(0))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._apply)

        top = QHBoxLayout()
        top.addWidget(self.tree)
        top.addWidget(self.stack, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(top, 1)
        lay.addWidget(buttons)

    def _apply(self):
        for p in self.pages:
            p.apply()

    def _ok(self):
        self._apply()
        self.accept()
