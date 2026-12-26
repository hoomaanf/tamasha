"""
Preferences dialog (PotPlayer-style: page tree on the left, page on the right).
To add a page: write a QWidget with an apply() method and add it in PreferencesDialog.PAGES.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFontDatabase, QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QHBoxLayout, QHeaderView, QKeySequenceEdit, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ..core.settings import DEFAULTS, config_dir
from .theme import apply_theme, available_styles as style_names, current_style


class GeneralPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.single = QCheckBox("Open files in the running window")
        self.single.setChecked(bool(s.get("general.single_instance")))
        self.playlist_autosave = QCheckBox("Remember the playlist between sessions")
        self.playlist_autosave.setChecked(bool(s.get("playlist.autosave", True)))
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
        form.addRow(self.playlist_autosave)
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
        s.set("playlist.autosave", self.playlist_autosave.isChecked())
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


class SubtitlesPage(QWidget):
    PERSIAN_FONTS = ("Vazirmatn", "Vazir", "Sahel", "Shabnam", "Samim", "Noto Naskh Arabic",
                     "Noto Sans Arabic", "DejaVu Sans")

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        d = DEFAULTS["subtitles"]
        form = QFormLayout(self)

        def hbox(*widgets):
            box = QHBoxLayout()
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(6)
            for w in widgets:
                if isinstance(w, str):
                    box.addWidget(QLabel(w))
                else:
                    box.addWidget(w)
            box.addStretch(1)
            host = QWidget()
            host.setLayout(box)
            return host

        # ---- font ----
        self.font = QComboBox()
        self.font.setEditable(True)
        self.font.addItem("sans-serif")
        try:
            families = sorted(set(QFontDatabase.families()))
        except Exception:
            families = []
        for family in families:
            self.font.addItem(family)
        self.font.setCurrentText(str(s.get("subtitles.font", d["font"])))

        self.size = QDoubleSpinBox()
        self.size.setRange(4.0, 400.0)
        self.size.setDecimals(1)
        self.size.setSingleStep(1.0)
        self.size.setValue(float(s.get("subtitles.font_size", d["font_size"])))
        self.bold = QCheckBox("Bold")
        self.bold.setChecked(bool(s.get("subtitles.bold", d["bold"])))
        self.italic = QCheckBox("Italic")
        self.italic.setChecked(bool(s.get("subtitles.italic", d["italic"])))
        form.addRow("Font", self.font)
        form.addRow("Size", hbox(self.size, self.bold, self.italic))

        # ---- colours (mpv uses #AARRGGBB) ----
        self.color = _ColorButton(s.get("subtitles.color", d["color"]), "Subtitle text colour")
        self.outline_color = _ColorButton(s.get("subtitles.outline_color", d["outline_color"]),
                                          "Subtitle outline colour")
        self.back_color = _ColorButton(s.get("subtitles.back_color", d["back_color"]),
                                       "Subtitle shadow / box colour")
        form.addRow("Colours", hbox("Text", self.color, "Outline", self.outline_color,
                                    "Back", self.back_color))

        # ---- outline / shadow ----
        self.outline_size = QDoubleSpinBox()
        self.outline_size.setRange(0.0, 20.0)
        self.outline_size.setSingleStep(0.1)
        self.outline_size.setValue(float(s.get("subtitles.outline_size", d["outline_size"])))
        self.shadow = QDoubleSpinBox()
        self.shadow.setRange(-20.0, 20.0)
        self.shadow.setSingleStep(0.5)
        self.shadow.setValue(float(s.get("subtitles.shadow_offset", d["shadow_offset"])))
        self.blur = QDoubleSpinBox()
        self.blur.setRange(0.0, 20.0)
        self.blur.setSingleStep(0.5)
        self.blur.setValue(float(s.get("subtitles.blur", d["blur"])))
        form.addRow("Style", hbox("Outline", self.outline_size, "Shadow", self.shadow,
                                  "Blur", self.blur))

        self.border_style = QComboBox()
        for label, value in (("Outline + shadow", "outline-and-shadow"),
                             ("Opaque box", "opaque-box"),
                             ("Background box", "background-box")):
            self.border_style.addItem(label, value)
        self._select_data(self.border_style, str(s.get("subtitles.border_style", d["border_style"])))
        form.addRow("Border style", self.border_style)

        # ---- placement ----
        self.position = QDoubleSpinBox()
        self.position.setRange(0.0, 150.0)
        self.position.setSingleStep(1.0)
        self.position.setValue(float(s.get("subtitles.position", d["position"])))
        self.align_x = QComboBox()
        self.align_x.addItems(["left", "center", "right"])
        self.align_x.setCurrentText(str(s.get("subtitles.align_x", d["align_x"])))
        self.align_y = QComboBox()
        self.align_y.addItems(["top", "center", "bottom"])
        self.align_y.setCurrentText(str(s.get("subtitles.align_y", d["align_y"])))
        form.addRow("Position", hbox("Vertical", self.position, "Horizontal", self.align_x,
                                     "Anchor", self.align_y))

        self.margin_x = QSpinBox()
        self.margin_x.setRange(0, 2000)
        self.margin_x.setValue(int(s.get("subtitles.margin_x", d["margin_x"])))
        self.margin_y = QSpinBox()
        self.margin_y.setRange(0, 2000)
        self.margin_y.setValue(int(s.get("subtitles.margin_y", d["margin_y"])))
        form.addRow("Margins", hbox("X", self.margin_x, "Y", self.margin_y))

        # ---- behaviour ----
        self.auto = QComboBox()
        for label, value in (("Off", "no"), ("Exact filename match", "exact"),
                             ("Fuzzy match", "fuzzy"), ("All subtitles in folder", "all")):
            self.auto.addItem(label, value)
        self._select_data(self.auto, str(s.get("subtitles.auto", d["auto"])))
        form.addRow("Auto-load subtitles", self.auto)

        self.codepage = QComboBox()
        self.codepage.setEditable(True)
        self.codepage.addItems(["auto", "utf-8", "cp1256", "windows-1256", "iso-8859-6",
                                "cp1251", "cp1252"])
        self.codepage.setCurrentText(str(s.get("subtitles.codepage", d["codepage"])))
        form.addRow("Text encoding", self.codepage)

        self.ass_override = QComboBox()
        for label, value in (("Scale / position only (mpv default)", "scale"),
                             ("Apply style overrides", "yes"),
                             ("Force all style options", "force"),
                             ("Keep ASS styles", "no"),
                             ("Strip ASS styling", "strip")):
            self.ass_override.addItem(label, value)
        self._select_data(self.ass_override, str(s.get("subtitles.ass_override", d["ass_override"])))
        form.addRow("ASS / SSA subtitles", self.ass_override)

        # ---- preview + presets ----
        self.preview = QLabel("سلام دنیا — نمونه زیرنویس فارسی / Subtitle preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(58)
        form.addRow("Preview", self.preview)

        btn_persian = QPushButton("Persian / RTL preset")
        btn_persian.setToolTip("Pick a Persian-capable font and readable style for Persian subtitles")
        btn_persian.clicked.connect(self._persian_preset)
        btn_reset = QPushButton("Reset to defaults")
        btn_reset.clicked.connect(self._reset_defaults)
        form.addRow(hbox(btn_persian, btn_reset))

        note = QLabel("Persian/Arabic letter shaping and RTL ordering are handled by libass; "
                      "pick a Persian font (e.g. Vazirmatn) or use the preset. Encoding 'auto' "
                      "detects UTF-8/legacy encodings; cp1256 is Windows-1256 Persian.")
        note.setWordWrap(True)
        form.addRow(note)

        for w in (self.color, self.outline_color, self.back_color):
            w.color_changed.connect(self._update_preview)
        self.font.currentTextChanged.connect(self._update_preview)
        self.size.valueChanged.connect(self._update_preview)
        self._update_preview()

    @staticmethod
    def _select_data(combo: QComboBox, value: str) -> None:
        i = combo.findData(value)
        combo.setCurrentIndex(i if i >= 0 else 0)

    def _update_preview(self, *_args) -> None:
        c = self.color.color()
        font = self.font.currentText().strip() or "sans-serif"
        px = max(10, min(32, int(self.size.value() / 2)))
        self.preview.setStyleSheet(
            "background-color: rgba(20,20,24,255);"
            f"color: rgba({c.red()},{c.green()},{c.blue()},{c.alpha()});"
            f"font-family: \"{font}\"; font-size: {px}px; padding: 8px;"
            "border: 1px solid rgba(255,255,255,40);"
        )

    def _persian_preset(self) -> None:
        families = {self.font.itemText(i): self.font.itemText(i) for i in range(self.font.count())}
        lowered = {name.lower(): name for name in families}
        font = next((families[f] for f in self.PERSIAN_FONTS if f in families), None)
        if font is None:
            font = next((lowered[f.lower()] for f in self.PERSIAN_FONTS
                         if f.lower() in lowered), "sans-serif")
        self.font.setCurrentText(font)
        self.size.setValue(44.0)
        self.bold.setChecked(False)
        self.italic.setChecked(False)
        self.outline_size.setValue(2.0)
        self.shadow.setValue(1.0)
        self.blur.setValue(0.0)
        self._select_data(self.border_style, "outline-and-shadow")
        self.position.setValue(95.0)
        self._select_data(self.auto, "fuzzy")
        self.codepage.setCurrentText("auto")
        self._select_data(self.ass_override, "force")
        self._update_preview()

    def _reset_defaults(self) -> None:
        d = DEFAULTS["subtitles"]
        self.font.setCurrentText(str(d["font"]))
        self.size.setValue(float(d["font_size"]))
        self.bold.setChecked(bool(d["bold"]))
        self.italic.setChecked(bool(d["italic"]))
        self.color.set_color(_mpv_to_color(d["color"]))
        self.outline_color.set_color(_mpv_to_color(d["outline_color"]))
        self.back_color.set_color(_mpv_to_color(d["back_color"]))
        self.outline_size.setValue(float(d["outline_size"]))
        self.shadow.setValue(float(d["shadow_offset"]))
        self.blur.setValue(float(d["blur"]))
        self._select_data(self.border_style, d["border_style"])
        self.position.setValue(float(d["position"]))
        self.align_x.setCurrentText(d["align_x"])
        self.align_y.setCurrentText(d["align_y"])
        self.margin_x.setValue(int(d["margin_x"]))
        self.margin_y.setValue(int(d["margin_y"]))
        self._select_data(self.auto, d["auto"])
        self.codepage.setCurrentText(d["codepage"])
        self._select_data(self.ass_override, d["ass_override"])
        self._update_preview()

    def apply(self):
        s = self.ctx.settings
        s.set("subtitles.font", self.font.currentText().strip() or "sans-serif")
        s.set("subtitles.font_size", round(float(self.size.value()), 1))
        s.set("subtitles.bold", self.bold.isChecked())
        s.set("subtitles.italic", self.italic.isChecked())
        s.set("subtitles.color", _color_to_mpv(self.color.color()))
        s.set("subtitles.outline_color", _color_to_mpv(self.outline_color.color()))
        s.set("subtitles.back_color", _color_to_mpv(self.back_color.color()))
        s.set("subtitles.outline_size", round(float(self.outline_size.value()), 2))
        s.set("subtitles.shadow_offset", round(float(self.shadow.value()), 2))
        s.set("subtitles.blur", round(float(self.blur.value()), 2))
        s.set("subtitles.border_style", self.border_style.currentData())
        s.set("subtitles.position", round(float(self.position.value()), 1))
        s.set("subtitles.align_x", self.align_x.currentText())
        s.set("subtitles.align_y", self.align_y.currentText())
        s.set("subtitles.margin_x", int(self.margin_x.value()))
        s.set("subtitles.margin_y", int(self.margin_y.value()))
        s.set("subtitles.auto", self.auto.currentData())
        s.set("subtitles.codepage", self.codepage.currentText().strip() or "auto")
        s.set("subtitles.ass_override", self.ass_override.currentData())


class _ColorButton(QPushButton):
    color_changed = pyqtSignal()

    def __init__(self, initial: str, title: str, parent=None):
        super().__init__(parent)
        self._title = title
        self._color = _mpv_to_color(initial)
        self.setMinimumWidth(96)
        self.clicked.connect(self._pick)
        self._sync()

    def color(self) -> QColor:
        return QColor(self._color)

    def set_color(self, c: QColor) -> None:
        self._color = QColor(c)
        self._sync()
        self.color_changed.emit()

    def _pick(self) -> None:
        c = QColorDialog.getColor(self._color, self, self._title,
                                  QColorDialog.ColorDialogOption.ShowAlphaChannel)
        if c.isValid():
            self.set_color(c)

    def _sync(self) -> None:
        c = self._color
        self.setText(f"#{c.alpha():02X}{c.red():02X}{c.green():02X}{c.blue():02X}")
        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        fg = "#111111" if lum > 150 else "#f5f5f5"
        self.setStyleSheet(
            f"QPushButton {{ background-color: rgba({c.red()},{c.green()},{c.blue()},{c.alpha()});"
            f" color: {fg}; border: 1px solid rgba(128,128,128,160); padding: 3px 6px; }}"
        )


def _mpv_to_color(text: str) -> QColor:
    """mpv colours are '#RRGGBB' or '#AARRGGBB' -> QColor."""
    h = str(text or "").strip().lstrip("#")
    try:
        if len(h) == 8:
            return QColor(int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16), int(h[0:2], 16))
        if len(h) == 6:
            return QColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        pass
    return QColor("white")


def _color_to_mpv(c: QColor) -> str:
    return f"#{c.alpha():02X}{c.red():02X}{c.green():02X}{c.blue():02X}"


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
    PAGES = [("General", GeneralPage), ("Playback", PlaybackPage), ("Video", VideoPage),
             ("Subtitles", SubtitlesPage), ("Audio", AudioPage), ("Hotkeys", HotkeysPage),
             ("Mouse", MousePage), ("Advanced", AdvancedPage)]

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.resize(900, 600)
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
