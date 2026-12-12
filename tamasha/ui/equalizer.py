"""
The equalizer window: ten vertical sliders, a preamp and the classic presets.

Modeless on purpose - a graphic equalizer is tuned by ear while something plays.
Every move emits `changed(state)`; the feature module owns persistence and the
debounce that keeps mpv's `af` from being rebuilt on every pixel of a drag.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

from ..core import eq


def _db(tenths: int) -> str:
    """+3.5 / -8 / 0 — the little number above each slider."""
    value = tenths / 10.0
    return "0" if value == 0 else f"{value:+g}"


class EqDialog(QDialog):
    changed = pyqtSignal(dict)

    def __init__(self, state: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Equalizer")
        self.setModal(False)
        self._state = eq.normalize(state)
        self._syncing = False

        self.enabled = QCheckBox("Enabled")
        self.enabled.setChecked(self._state["enabled"])
        self.preset = QComboBox()
        self.preset.addItems(list(eq.PRESETS) + [eq.CUSTOM])
        self.preset.setCurrentText(self._state["preset"])

        self.preamp = self._slider("Preamp (dB)")
        self.bands = [self._slider(f"{label} Hz") for label in eq.BAND_LABELS]
        self.values = [QLabel() for _ in range(len(eq.BANDS) + 1)]   # preamp + one per band
        for label in self.values:
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            label.setMinimumWidth(28)

        reset = QPushButton("Reset")
        close = QPushButton("Close")
        reset.clicked.connect(self._reset)
        close.clicked.connect(self.close)

        top = QHBoxLayout()
        top.addWidget(self.enabled)
        top.addStretch(1)
        top.addWidget(QLabel("Preset:"))
        top.addWidget(self.preset)

        # preamp in column 0, then one column per band
        grid = QGridLayout()
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(2)
        grid.addWidget(self.values[0], 0, 0)
        grid.addWidget(self.preamp, 1, 0)
        for i, band in enumerate(self.bands):
            grid.addWidget(self.values[i + 1], 0, i + 1)
            grid.addWidget(band, 1, i + 1)
        for i, label in enumerate(eq.BAND_LABELS):
            cap = QLabel(label)
            cap.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            grid.addWidget(cap, 2, i + 1)
        pre = QLabel("Pre")
        pre.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        grid.addWidget(pre, 2, 0)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(reset)
        buttons.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addLayout(grid)
        lay.addLayout(buttons)

        self.enabled.toggled.connect(self._on_widget)
        self.preset.currentTextChanged.connect(self._on_preset)
        self.preamp.valueChanged.connect(self._on_widget)
        for band in self.bands:
            band.valueChanged.connect(self._on_widget)
        self.set_state(self._state)          # sliders + labels to the stored curve

    # ---- construction helpers ------------------------------------------
    @staticmethod
    def _slider(tooltip: str) -> QSlider:
        s = QSlider(Qt.Orientation.Vertical)
        s.setObjectName("EqBand")
        s.setRange(-int(eq.GAIN_MAX * 10), int(eq.GAIN_MAX * 10))   # tenths of a dB
        s.setSingleStep(5)                                           # 0.5 dB
        s.setPageStep(10)
        s.setFixedHeight(150)
        s.setMinimumWidth(30)
        s.setToolTip(tooltip)
        return s

    # ---- state in/out ---------------------------------------------------
    def state(self) -> dict:
        return eq.normalize(self._state)

    def set_state(self, state: dict) -> None:
        """Show a curve that changed elsewhere (menu toggle, settings.json)."""
        self._state = eq.normalize(state)
        self._syncing = True
        try:
            self.enabled.setChecked(self._state["enabled"])
            for band, gain in zip(self.bands, self._state["bands"]):
                band.setValue(int(round(gain * 10)))
            self.preamp.setValue(int(round(self._state["preamp"] * 10)))
            self.preset.setCurrentText(self._state["preset"])
        finally:
            self._syncing = False
        self._update_labels()

    def _update_labels(self) -> None:
        self.values[0].setText(_db(self.preamp.value()))
        for label, band in zip(self.values[1:], self.bands):
            label.setText(_db(band.value()))

    # ---- widget handlers -----------------------------------------------
    def _on_widget(self, *_):
        if self._syncing:
            return
        gains = [b.value() / 10.0 for b in self.bands]
        self._state = eq.normalize({
            "enabled": self.enabled.isChecked(),
            "preamp": self.preamp.value() / 10.0,
            "bands": gains,
            "preset": eq.preset_of(gains),
        })
        self._syncing = True                   # moving the combo must not re-apply a preset
        try:
            self.preset.setCurrentText(self._state["preset"])
        finally:
            self._syncing = False
        self._update_labels()
        self.changed.emit(self.state())

    def _on_preset(self, name: str):
        if self._syncing or name == eq.CUSTOM:
            return
        gains = eq.gains_of(name)
        self._syncing = True
        try:
            for band, gain in zip(self.bands, gains):
                band.setValue(int(round(gain * 10)))
        finally:
            self._syncing = False
        self._on_widget()

    def _reset(self) -> None:
        self._syncing = True
        try:
            for band in self.bands:
                band.setValue(0)
            self.preamp.setValue(0)
        finally:
            self._syncing = False
        self._state = eq.normalize({**self._state, "preamp": 0.0, "bands": [0.0] * len(eq.BANDS),
                                    "preset": eq.DEFAULT_PRESET})
        self._syncing = True
        try:
            self.preset.setCurrentText(eq.DEFAULT_PRESET)
        finally:
            self._syncing = False
        self._update_labels()
        self.changed.emit(self.state())