from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from motor_studio.models.app_settings import AppSettings
from motor_studio.models.motor_state import MotorMode


class ControlPanel(QGroupBox):
    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__("Control", parent)
        self.start_button = QPushButton("START")
        self.stop_button = QPushButton("STOP")
        self.estop_button = QPushButton("ESTOP")
        self.estop_button.setObjectName("estopButton")
        self.clear_fault_button = QPushButton("CLEAR FAULT")
        self.get_status_button = QPushButton("GET STATUS")
        self.ping_button = QPushButton("PING")
        self.apply_button = QPushButton("Apply")

        self.mode_combo = QComboBox()
        self.mode_combo.addItems([mode.name for mode in MotorMode if mode != MotorMode.UNKNOWN])
        self.duty_spin = QSpinBox()
        self.duty_spin.setRange(0, settings.max_duty)
        self.foc_voltage_spin = QDoubleSpinBox()
        self.foc_voltage_spin.setRange(0.0, 48.0)
        self.foc_voltage_spin.setDecimals(3)
        self.target_rpm_spin = QSpinBox()
        self.target_rpm_spin.setRange(settings.min_rpm, settings.max_rpm)
        self.target_position_spin = QSpinBox()
        self.target_position_spin.setRange(settings.min_position, settings.max_position)
        self.rpm_step_spin = QSpinBox()
        self.rpm_step_spin.setRange(1, 1000)
        self.rpm_step_spin.setValue(100)
        self.position_step_spin = QSpinBox()
        self.position_step_spin.setRange(1, 100000)
        self.position_step_spin.setValue(1000)

        self.reverse_fast_button = QPushButton("<<")
        self.reverse_step_button = QPushButton("<")
        self.jog_stop_button = QPushButton("0")
        self.forward_step_button = QPushButton(">")
        self.forward_fast_button = QPushButton(">>")

        quick = QGridLayout()
        quick.addWidget(self.start_button, 0, 0)
        quick.addWidget(self.stop_button, 0, 1)
        quick.addWidget(self.estop_button, 0, 2)
        quick.addWidget(self.clear_fault_button, 1, 0)
        quick.addWidget(self.get_status_button, 1, 1)
        quick.addWidget(self.ping_button, 1, 2)

        form = QFormLayout()
        form.addRow("Mode", self.mode_combo)
        form.addRow("Duty", self.duty_spin)
        form.addRow("FOC voltage / Uq", self.foc_voltage_spin)
        form.addRow("Target RPM", self.target_rpm_spin)
        form.addRow("Target position", self.target_position_spin)
        form.addRow("RPM step", self.rpm_step_spin)
        form.addRow("Position step", self.position_step_spin)
        form.addRow(self.apply_button)

        jogging = QHBoxLayout()
        jogging.addWidget(QLabel("Jog"))
        for button in (
            self.reverse_fast_button,
            self.reverse_step_button,
            self.jog_stop_button,
            self.forward_step_button,
            self.forward_fast_button,
        ):
            jogging.addWidget(button)

        layout = QVBoxLayout(self)
        layout.addLayout(quick)
        layout.addLayout(form)
        layout.addLayout(jogging)
        self.set_connected(False)

    def selected_mode(self) -> MotorMode:
        return MotorMode[self.mode_combo.currentText()]

    def set_connected(self, connected: bool, faulted: bool = False) -> None:
        for button in (
            self.start_button,
            self.apply_button,
            self.reverse_fast_button,
            self.reverse_step_button,
            self.jog_stop_button,
            self.forward_step_button,
            self.forward_fast_button,
        ):
            button.setEnabled(connected and not faulted)
        for button in (self.stop_button, self.get_status_button, self.ping_button):
            button.setEnabled(connected)
        self.clear_fault_button.setEnabled(connected)
        self.estop_button.setEnabled(connected)
