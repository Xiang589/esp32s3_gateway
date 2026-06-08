from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QCheckBox,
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
        self.transport_combo.addItems(["MQTT", "Mock", "TCP", "WebSocket", "Serial direct"])
        self.transport_combo.setCurrentText(settings.default_transport)
        self.host_edit = QLineEdit(settings.default_host)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(settings.default_port)
        self.broker_host_edit = QLineEdit(settings.broker_host)
        self.broker_port_spin = QSpinBox()
        self.broker_port_spin.setRange(1, 65535)
        self.broker_port_spin.setValue(settings.broker_port)
        self.device_id_edit = QLineEdit(settings.device_id)
        self.broker_start_button = QPushButton("Start Broker")
        self.broker_stop_button = QPushButton("Stop Broker")
        self.broker_status_label = QLabel("Unknown")
        self.pc_lan_ip_label = QLabel("Not detected")
        self.mqtt_status_label = QLabel("Disconnected")
        self.device_status_label = QLabel("Offline")
        self.channel_spin = QSpinBox()
        self.channel_spin.setRange(0, 255)
        self.channel_set_button = QPushButton("Set Channel")
        self.reboot_button = QPushButton("Reboot")
        self.close_broker_on_exit_check = QCheckBox("Close broker on exit")
        self.close_broker_on_exit_check.setChecked(settings.close_started_broker_on_exit)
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

        broker_buttons = QHBoxLayout()
        broker_buttons.addWidget(self.broker_start_button)
        broker_buttons.addWidget(self.broker_stop_button)

        channel_buttons = QHBoxLayout()
        channel_buttons.addWidget(self.channel_spin)
        channel_buttons.addWidget(self.channel_set_button)
        channel_buttons.addWidget(self.reboot_button)

        layout = QFormLayout(self)
        layout.addRow("Transport", self.transport_combo)
        layout.addRow("Broker host", self.broker_host_edit)
        layout.addRow("Broker port", self.broker_port_spin)
        layout.addRow("PC LAN IP", self.pc_lan_ip_label)
        layout.addRow("Broker", broker_buttons)
        layout.addRow("Broker state", self.broker_status_label)
        layout.addRow("MQTT state", self.mqtt_status_label)
        layout.addRow("Device ID", self.device_id_edit)
        layout.addRow("Device", self.device_status_label)
        layout.addRow("Channel", channel_buttons)
        layout.addRow(self.close_broker_on_exit_check)
        layout.addRow("Host/IP", self.host_edit)
        layout.addRow("Port", self.port_spin)
        layout.addRow("COM", self.com_edit)
        layout.addRow("Baudrate", self.baudrate_spin)
        layout.addRow("Link", self.status_label)
        layout.addRow(buttons)
        self.set_connected(False)

    def transport_name(self) -> str:
        return self.transport_combo.currentText()

    def apply_to_settings(self, settings: AppSettings) -> None:
        settings.default_transport = self.transport_combo.currentText()
        settings.default_host = self.host_edit.text().strip() or settings.default_host
        settings.default_port = self.port_spin.value()
        settings.broker_host = self.broker_host_edit.text().strip() or "127.0.0.1"
        settings.broker_port = self.broker_port_spin.value()
        settings.device_id = self.device_id_edit.text().strip() or "esp32_001"
        settings.close_started_broker_on_exit = self.close_broker_on_exit_check.isChecked()

    def set_connected(self, connected: bool, state: str = "Disconnected") -> None:
        self.connect_button.setEnabled(not connected)
        self.disconnect_button.setEnabled(connected)
        self.status_label.setText(state)

    def set_broker_status(self, state: str) -> None:
        self.broker_status_label.setText(state)

    def set_pc_lan_ip_summary(self, summary: str) -> None:
        self.pc_lan_ip_label.setText(summary)

    def set_mqtt_connected(self, connected: bool, state: str) -> None:
        self.mqtt_status_label.setText(state)
        if self.transport_name() == "MQTT":
            self.connect_button.setEnabled(not connected)
            self.disconnect_button.setEnabled(connected)

    def set_device_status(self, state: str) -> None:
        self.device_status_label.setText(state)
