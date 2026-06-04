from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)

from motor_studio.models.app_settings import AppSettings


class ConnectionPanel(QGroupBox):
    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__("Connection", parent)
        self.transport_combo = QComboBox()
        self.transport_combo.addItems(["Mock", "TCP", "WebSocket", "Serial direct"])
        self.host_edit = QLineEdit(settings.default_host)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(settings.default_port)
        self.com_edit = QLineEdit("COM1")
        self.baudrate_spin = QSpinBox()
        self.baudrate_spin.setRange(9600, 3000000)
        self.baudrate_spin.setValue(settings.default_baudrate)
        self.connect_button = QPushButton("Connect")
        self.disconnect_button = QPushButton("Disconnect")
        self.status_label = QLabel("Disconnected")

        buttons = QHBoxLayout()
        buttons.addWidget(self.connect_button)
        buttons.addWidget(self.disconnect_button)

        layout = QFormLayout(self)
        layout.addRow("Transport", self.transport_combo)
        layout.addRow("Host/IP", self.host_edit)
        layout.addRow("Port", self.port_spin)
        layout.addRow("COM", self.com_edit)
        layout.addRow("Baudrate", self.baudrate_spin)
        layout.addRow("Link", self.status_label)
        layout.addRow(buttons)
        self.set_connected(False)

    def transport_name(self) -> str:
        return self.transport_combo.currentText()

    def set_connected(self, connected: bool, state: str = "Disconnected") -> None:
        self.connect_button.setEnabled(not connected)
        self.disconnect_button.setEnabled(connected)
        self.status_label.setText(state)
