from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QFileDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class TuningPanel(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Tuning", parent)
        self.fields: dict[str, QDoubleSpinBox] = {}
        form = QFormLayout()
        for name in (
            "velocity_pid.kp",
            "velocity_pid.ki",
            "velocity_pid.kd",
            "velocity_pid.output_limit",
            "position_pid.kp",
            "position_pid.ki",
            "position_pid.kd",
            "position_pid.output_limit",
            "ramp.acceleration_limit",
            "voltage.limit",
        ):
            spin = QDoubleSpinBox()
            spin.setDecimals(4)
            spin.setRange(0.0, 100000.0)
            spin.setSingleStep(0.01)
            self.fields[name] = spin
            form.addRow(name, spin)

        self.save_button = QPushButton("Save profile")
        self.load_button = QPushButton("Load profile")
        self.export_button = QPushButton("Export config JSON")
        self.save_button.setEnabled(False)
        self.load_button.setEnabled(False)
        self.save_button.setToolTip("Profile persistence is reserved until STM32 parameter commands are finalized.")
        self.load_button.setToolTip("Profile persistence is reserved until STM32 parameter commands are finalized.")

        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.load_button)
        buttons.addWidget(self.export_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        self.export_button.clicked.connect(self.export_json)

    def as_dict(self) -> dict[str, float]:
        return {name: spin.value() for name, spin in self.fields.items()}

    def export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export config JSON", "motor_profile.json", "JSON (*.json)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as output:
            json.dump(self.as_dict(), output, indent=2)
