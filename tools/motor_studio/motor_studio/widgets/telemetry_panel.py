from __future__ import annotations

import time

from PySide6.QtWidgets import QFormLayout, QGroupBox, QLabel, QWidget

from motor_studio.models.motor_state import MotorState
from motor_studio.mqtt_client import GatewayTelemetry


class TelemetryPanel(QGroupBox):
    FIELDS = [
        "link_alive",
        "motor_mode",
        "motor_state",
        "fault_flags",
        "target_rpm",
        "current_rpm",
        "target_position",
        "current_position",
        "angle_raw",
        "angle_deg",
        "bus_voltage",
        "temperature",
        "rx_count",
        "tx_count",
        "last_rx_time",
        "last_tx_time",
        "protocol_error_count",
        "mqtt_device_id",
        "mqtt_uptime_ms",
        "mqtt_rssi",
        "mqtt_channel",
        "mqtt_error_code",
    ]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Telemetry", parent)
        self.labels: dict[str, QLabel] = {}
        layout = QFormLayout(self)
        for field in self.FIELDS:
            label = QLabel("-")
            self.labels[field] = label
            layout.addRow(field, label)

    def update_state(self, state: MotorState) -> None:
        self.labels["link_alive"].setText(str(state.link_alive))
        self.labels["motor_mode"].setText(state.motor_mode.name)
        self.labels["motor_state"].setText(state.motor_state.name)
        self.labels["fault_flags"].setText(f"0x{state.fault_flags:08X}")
        self.labels["target_rpm"].setText(str(state.target_rpm))
        self.labels["current_rpm"].setText(str(state.current_rpm))
        self.labels["target_position"].setText(str(state.target_position))
        self.labels["current_position"].setText(str(state.current_position))
        self.labels["angle_raw"].setText(str(state.angle_raw))
        self.labels["angle_deg"].setText(f"{state.angle_deg:.2f}")
        self.labels["bus_voltage"].setText(f"{state.bus_voltage:.2f} V")
        self.labels["temperature"].setText(f"{state.temperature_c:.2f} C")
        self.labels["rx_count"].setText(str(state.rx_count))
        self.labels["tx_count"].setText(str(state.tx_count))
        self.labels["last_rx_time"].setText(self._format_time(state.last_rx_time))
        self.labels["last_tx_time"].setText(self._format_time(state.last_tx_time))
        self.labels["protocol_error_count"].setText(str(state.protocol_error_count))

    def update_mqtt_telemetry(self, telemetry: GatewayTelemetry) -> None:
        self.labels["mqtt_device_id"].setText(telemetry.device_id)
        self.labels["mqtt_uptime_ms"].setText(str(telemetry.uptime_ms))
        self.labels["mqtt_rssi"].setText(str(telemetry.rssi))
        self.labels["mqtt_channel"].setText(str(telemetry.channel))
        self.labels["mqtt_error_code"].setText(str(telemetry.error_code))

    @staticmethod
    def _format_time(timestamp: float) -> str:
        if timestamp <= 0:
            return "-"
        return time.strftime("%H:%M:%S", time.localtime(timestamp))
