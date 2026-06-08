from __future__ import annotations

import struct
import sys
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget

from motor_studio.models.app_settings import AppSettings
from motor_studio.broker_manager import BrokerManager
from motor_studio.control_policy import is_allowed_when_fault_latched
from motor_studio.models.motor_state import MotorMode, MotorState, decode_status_payload
from motor_studio.mqtt_client import GatewayTelemetry, MqttGatewayClient
from motor_studio.network_info import detect_lan_ipv4_summary
from motor_studio.protocol.motor_protocol import CommandType, Frame, FrameCodec, NackReason
from motor_studio.transport.base import TransportBase
from motor_studio.transport.mock_transport import MockTransport
from motor_studio.transport.serial_transport import SerialTransport
from motor_studio.transport.tcp_transport import TcpTransport
from motor_studio.widgets.connection_panel import ConnectionPanel
from motor_studio.widgets.control_panel import ControlPanel
from motor_studio.widgets.log_panel import LogPanel
from motor_studio.widgets.plot_panel import PlotPanel
from motor_studio.widgets.telemetry_panel import TelemetryPanel
from motor_studio.widgets.tuning_panel import TuningPanel


class _TransportSignalBridge(QObject):
    frame_received = Signal(object)
    error_received = Signal(str)
    log_received = Signal(str)
    disconnected = Signal(str)
    mqtt_connected = Signal(bool, str)
    mqtt_status = Signal(dict)
    mqtt_telemetry = Signal(object)
    mqtt_ack = Signal(dict)


def _looks_like_runtime_root(path: Path) -> bool:
    return (
        (path / "tools" / "mosquitto").exists()
        or (path / "tools" / "motor_studio").exists()
        or (path / "sdkconfig.defaults").exists()
    )


def _resolve_runtime_root(module_file: str) -> Path:
    module_path = Path(module_file).resolve()
    executable_dir = Path(sys.executable).resolve().parent
    candidates = [Path.cwd().resolve(), executable_dir, *module_path.parents]
    for candidate in candidates:
        if _looks_like_runtime_root(candidate):
            return candidate
    return module_path.parents[3]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Motor Studio - ESP32 Gateway Prototype")
        self.settings = AppSettings.load()
        self.codec = FrameCodec()
        self.transport: TransportBase | None = None
        self.mqtt_client: MqttGatewayClient | None = None
        self.state = MotorState()
        self._last_apply_time = 0.0
        self._fault_latched = False
        self._mqtt_last_seen_time = 0.0
        self._mqtt_device_online = False
        self._mqtt_command_sequence = 0
        self._pending_mqtt_command_ids: set[str] = set()
        self._transport_bridge = _TransportSignalBridge(self)
        self._repo_root = _resolve_runtime_root(__file__)

        self.connection_panel = ConnectionPanel(self.settings)
        self.control_panel = ControlPanel(self.settings)
        self.telemetry_panel = TelemetryPanel()
        self.plot_panel = PlotPanel()
        self.tuning_panel = TuningPanel()
        self.log_panel = LogPanel()
        self.broker_manager = BrokerManager(self._repo_root, self._transport_bridge.log_received.emit)

        self.status_timer = QTimer(self)
        self.status_timer.setInterval(int(1000 / self.settings.status_query_hz))
        self.status_timer.timeout.connect(self._poll_transport)

        self.broker_status_timer = QTimer(self)
        self.broker_status_timer.setInterval(self.settings.broker_status_refresh_ms)
        self.broker_status_timer.timeout.connect(self._refresh_broker_status)

        self.mqtt_watchdog_timer = QTimer(self)
        self.mqtt_watchdog_timer.setInterval(1000)
        self.mqtt_watchdog_timer.timeout.connect(self._check_mqtt_device_timeout)

        self._build_layout()
        self._wire_signals()
        self._wire_transport_bridge()
        self._apply_styles()
        self._set_safe_state()
        self.connection_panel.set_pc_lan_ip_summary(detect_lan_ipv4_summary())
        self._refresh_broker_status()
        self.broker_status_timer.start()
        self.mqtt_watchdog_timer.start()

    def _build_layout(self) -> None:
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.connection_panel)
        left_layout.addWidget(self.control_panel)
        left_layout.addWidget(self.tuning_panel)
        left_layout.addStretch(1)

        tabs = QTabWidget()
        tabs.addTab(self.plot_panel, "Plots")
        tabs.addTab(self.telemetry_panel, "Telemetry")
        tabs.addTab(self.log_panel, "Logs")

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(tabs)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.addWidget(splitter)
        self.setCentralWidget(root)

    def _wire_signals(self) -> None:
        cp = self.control_panel
        self.connection_panel.broker_start_button.clicked.connect(self._start_broker)
        self.connection_panel.broker_stop_button.clicked.connect(self._stop_broker)
        self.connection_panel.connect_button.clicked.connect(self._connect_transport)
        self.connection_panel.disconnect_button.clicked.connect(self._disconnect_transport)
        self.connection_panel.channel_set_button.clicked.connect(self._send_mqtt_channel_set)
        self.connection_panel.reboot_button.clicked.connect(self._send_mqtt_reboot)
        cp.start_button.clicked.connect(lambda: self._send_simple(CommandType.START))
        cp.stop_button.clicked.connect(lambda: self._send_simple(CommandType.STOP))
        cp.estop_button.clicked.connect(lambda: self._send_simple(CommandType.ESTOP, bypass_fault=True))
        cp.clear_fault_button.clicked.connect(lambda: self._send_simple(CommandType.CLEAR_FAULT, bypass_fault=True))
        cp.get_status_button.clicked.connect(lambda: self._send_simple(CommandType.GET_STATUS))
        cp.ping_button.clicked.connect(lambda: self._send_simple(CommandType.PING))
        cp.apply_button.clicked.connect(self._apply_targets)
        cp.reverse_fast_button.clicked.connect(lambda: self._jog_rpm(-5))
        cp.reverse_step_button.clicked.connect(lambda: self._jog_rpm(-1))
        cp.jog_stop_button.clicked.connect(lambda: self._set_target_rpm(0))
        cp.forward_step_button.clicked.connect(lambda: self._jog_rpm(1))
        cp.forward_fast_button.clicked.connect(lambda: self._jog_rpm(5))

    def _wire_transport_bridge(self) -> None:
        self._transport_bridge.frame_received.connect(self._on_frame)
        self._transport_bridge.error_received.connect(self._on_error)
        self._transport_bridge.log_received.connect(self._log)
        self._transport_bridge.disconnected.connect(self._on_transport_disconnected)
        self._transport_bridge.mqtt_connected.connect(self._on_mqtt_connected)
        self._transport_bridge.mqtt_status.connect(self._on_mqtt_status)
        self._transport_bridge.mqtt_telemetry.connect(self._on_mqtt_telemetry)
        self._transport_bridge.mqtt_ack.connect(self._on_mqtt_ack)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QPushButton#estopButton {
                background-color: #b91c1c;
                color: white;
                font-weight: 700;
            }
            QGroupBox {
                font-weight: 600;
            }
            """
        )

    def _connect_transport(self) -> None:
        transport_name = self.connection_panel.transport_name()
        self.connection_panel.apply_to_settings(self.settings)
        self._save_settings()
        if transport_name == "MQTT":
            self._connect_mqtt()
            return

        try:
            if transport_name == "Mock":
                transport = MockTransport(self.settings)
            elif transport_name == "TCP":
                transport = TcpTransport(self.connection_panel.host_edit.text(), self.connection_panel.port_spin.value())
            elif transport_name == "Serial direct":
                transport = SerialTransport(
                    self.connection_panel.com_edit.text(),
                    self.connection_panel.baudrate_spin.value(),
                )
            else:
                self._log("WebSocket transport is reserved for a later phase.")
                return

            transport.on_frame_received = self._transport_bridge.frame_received.emit
            transport.on_error = self._transport_bridge.error_received.emit
            transport.on_log = self._transport_bridge.log_received.emit
            transport.on_disconnected = self._transport_bridge.disconnected.emit
            self.connection_panel.set_connected(False, "Connecting")
            transport.connect()
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports transport failures.
            self.connection_panel.set_connected(False, "Disconnected")
            QMessageBox.warning(self, "Connection failed", str(exc))
            self._log(f"Connection failed: {exc}")
            return

        self.transport = transport
        self._fault_latched = False
        self.connection_panel.set_connected(True, "Connected")
        self.control_panel.set_connected(True)
        self.status_timer.start()
        self._log(f"{transport_name} transport connected")
        self._send_simple(CommandType.PING)

    def _connect_mqtt(self) -> None:
        if self.mqtt_client is not None:
            self.mqtt_client.disconnect()
        self._pending_mqtt_command_ids.clear()

        if not self._ensure_broker_ready_for_mqtt():
            self.connection_panel.set_mqtt_connected(False, "Disconnected")
            self.connection_panel.set_connected(False, "Disconnected")
            return

        client = MqttGatewayClient(
            self.settings.broker_host,
            self.settings.broker_port,
            self.settings.device_id,
            on_connected=self._transport_bridge.mqtt_connected.emit,
            on_status=self._transport_bridge.mqtt_status.emit,
            on_telemetry=self._transport_bridge.mqtt_telemetry.emit,
            on_ack=self._transport_bridge.mqtt_ack.emit,
            on_log=self._transport_bridge.log_received.emit,
        )
        self.connection_panel.set_mqtt_connected(True, "Connecting")
        try:
            client.connect()
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports MQTT failures.
            self.connection_panel.set_mqtt_connected(False, "Disconnected")
            QMessageBox.warning(self, "MQTT connection failed", str(exc))
            self._log(f"MQTT connection failed: {exc}")
            return

        self.mqtt_client = client
        self.connection_panel.set_connected(True, "Connecting")
        self.control_panel.set_connected(False)

    def _ensure_broker_ready_for_mqtt(self) -> bool:
        host = self.settings.broker_host
        port = self.settings.broker_port
        if BrokerManager.is_port_open(host, port):
            self.connection_panel.set_broker_status(f"Reachable at {host}:{port}")
            return True

        try:
            message = self.broker_manager.start(host, port, config_path=self.broker_manager.default_config_path())
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports broker failures.
            self.connection_panel.set_broker_status("Unavailable")
            QMessageBox.warning(
                self,
                "Broker start failed",
                f"MQTT broker is not reachable and could not be started.\n\n{exc}",
            )
            self._log(f"Broker start failed before MQTT connect: {exc}")
            return False

        self.connection_panel.set_broker_status(message)
        self._log(message)
        return True

    def _disconnect_transport(self) -> None:
        if self.mqtt_client is not None:
            self.mqtt_client.disconnect()
            self.mqtt_client = None
            self.connection_panel.set_mqtt_connected(False, "Disconnected")
            self._mqtt_last_seen_time = 0.0
            self._mqtt_device_online = False
            self._pending_mqtt_command_ids.clear()
            self.connection_panel.set_device_status("Offline")
        if self.transport is not None:
            self.transport.disconnect()
        self.transport = None
        self.status_timer.stop()
        self._set_safe_state()

    def _start_broker(self) -> None:
        self.connection_panel.apply_to_settings(self.settings)
        self._save_settings()
        config_path = self.broker_manager.default_config_path()
        try:
            message = self.broker_manager.start(
                self.settings.broker_host,
                self.settings.broker_port,
                config_path=config_path,
            )
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports broker failures.
            self.connection_panel.set_broker_status("Unavailable")
            QMessageBox.warning(self, "Broker start failed", str(exc))
            self._log(f"Broker start failed: {exc}")
            return

        self.connection_panel.set_broker_status(message)
        self._log(message)

    def _stop_broker(self) -> None:
        message = self.broker_manager.stop()
        self.connection_panel.set_broker_status(message)
        self._log(message)
        self._refresh_broker_status()

    def _refresh_broker_status(self) -> None:
        host = self.connection_panel.broker_host_edit.text().strip() or "127.0.0.1"
        port = self.connection_panel.broker_port_spin.value()
        if BrokerManager.is_port_open(host, port):
            self.connection_panel.set_broker_status(f"Reachable at {host}:{port}")
        else:
            self.connection_panel.set_broker_status(f"Not running at {host}:{port}")

    def _note_mqtt_device_seen(self) -> None:
        self._mqtt_last_seen_time = time.monotonic()
        self._mqtt_device_online = True
        self.connection_panel.set_device_status("online")

    def _check_mqtt_device_timeout(self) -> None:
        if self.mqtt_client is None or not self._mqtt_device_online or self._mqtt_last_seen_time <= 0:
            return

        if time.monotonic() - self._mqtt_last_seen_time <= self.settings.mqtt_device_timeout_s:
            return

        self._mqtt_device_online = False
        self.state.link_alive = False
        self.connection_panel.set_device_status("Offline (timeout)")
        self.telemetry_panel.update_state(self.state)
        self._log(f"MQTT device timeout: no status, telemetry, or ack for {self.settings.mqtt_device_timeout_s:.1f}s")

    def _set_safe_state(self) -> None:
        self.connection_panel.set_connected(False, "Disconnected")
        self.control_panel.set_connected(False)
        self.state.link_alive = False
        self.telemetry_panel.update_state(self.state)

    def _send_simple(self, command: CommandType, bypass_fault: bool = False) -> None:
        self._send_command(command, b"", bypass_fault=bypass_fault)

    def _send_command(self, command: CommandType, payload: bytes, bypass_fault: bool = False) -> None:
        if self.transport is None or not self.transport.is_connected():
            self._log("Command ignored: not connected")
            return
        if self._fault_latched and not bypass_fault and not is_allowed_when_fault_latched(command):
            self._log(f"Command blocked while fault latched: {command.name} requires CLEAR_FAULT")
            return

        request = self.codec.build_command(command, payload)
        self.transport.send_frame(request)
        self.state.note_tx()
        self.telemetry_panel.update_state(self.state)
        self._log(f"TX {command.name} seq={request.sequence} len={len(payload)}")

        if command == CommandType.ESTOP:
            self._fault_latched = True
            self.control_panel.set_connected(True, faulted=True)
        elif command == CommandType.CLEAR_FAULT:
            self._fault_latched = False
            self.control_panel.set_connected(True, faulted=False)

    def _send_mqtt_channel_set(self) -> None:
        if self.mqtt_client is None:
            self._log("MQTT channel command ignored: not connected")
            return

        channel = self.connection_panel.channel_spin.value()
        cmd_id = self._next_mqtt_cmd_id()
        try:
            self.mqtt_client.publish_channel_set(cmd_id, channel)
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports MQTT publish failures.
            self._log(f"MQTT channel command failed: {exc}")
            return
        self._pending_mqtt_command_ids.add(cmd_id)
        self.state.note_tx()
        self.telemetry_panel.update_state(self.state)

    def _send_mqtt_reboot(self) -> None:
        if self.mqtt_client is None:
            self._log("MQTT reboot command ignored: not connected")
            return

        cmd_id = self._next_mqtt_cmd_id()
        try:
            self.mqtt_client.publish_reboot(cmd_id)
        except Exception as exc:  # noqa: BLE001 - GUI boundary reports MQTT publish failures.
            self._log(f"MQTT reboot command failed: {exc}")
            return
        self._pending_mqtt_command_ids.add(cmd_id)
        self.state.note_tx()
        self.telemetry_panel.update_state(self.state)

    def _next_mqtt_cmd_id(self) -> str:
        self._mqtt_command_sequence += 1
        return f"cmd_{int(time.time() * 1000)}_{self._mqtt_command_sequence}"

    def _apply_targets(self) -> None:
        now = time.monotonic()
        if now - self._last_apply_time < 1.0 / self.settings.apply_rate_hz:
            self._log("Apply throttled")
            return
        self._last_apply_time = now

        mode = self.control_panel.selected_mode()
        self._send_command(CommandType.SET_MODE, bytes([int(mode)]))
        if mode == MotorMode.FOC_SPEED:
            self._set_target_rpm(self.control_panel.target_rpm_spin.value())
        elif mode == MotorMode.FOC_POSITION:
            payload = struct.pack("<i", self.control_panel.target_position_spin.value())
            self._send_command(CommandType.SET_TARGET_POSITION, payload)
        elif mode == MotorMode.FOC_VOLTAGE:
            payload = struct.pack("<h", int(self.control_panel.foc_voltage_spin.value() * 1000))
            self._send_command(CommandType.SET_FOC_VOLTAGE, payload)
        else:
            payload = struct.pack("<h", self.control_panel.duty_spin.value())
            self._send_command(CommandType.SET_DUTY, payload)

    def _jog_rpm(self, multiplier: int) -> None:
        current = self.control_panel.target_rpm_spin.value()
        step = self.control_panel.rpm_step_spin.value() * multiplier
        self._set_target_rpm(current + step)

    def _set_target_rpm(self, rpm: int) -> None:
        rpm = max(self.settings.min_rpm, min(self.settings.max_rpm, rpm))
        self.control_panel.target_rpm_spin.setValue(rpm)
        self.control_panel.mode_combo.setCurrentText(MotorMode.FOC_SPEED.name)
        self._send_command(CommandType.SET_TARGET_RPM, struct.pack("<i", rpm))

    def _poll_transport(self) -> None:
        if isinstance(self.transport, MockTransport):
            self.transport.poll_status()
        elif self.transport is not None and self.transport.is_connected():
            self._send_command(CommandType.GET_STATUS, b"")

    def _on_frame(self, frame: Frame) -> None:
        self.state.note_rx()
        if frame.command == CommandType.STATUS_REPORT:
            snapshot = decode_status_payload(frame.payload)
            snapshot.rx_count = self.state.rx_count
            snapshot.tx_count = self.state.tx_count
            snapshot.last_rx_time = self.state.last_rx_time
            snapshot.last_tx_time = self.state.last_tx_time
            snapshot.protocol_error_count += self.state.protocol_error_count
            self.state = snapshot
            link_state = "Gateway Alive" if snapshot.link_alive else "Connected"
            if snapshot.fault_flags:
                link_state = "Fault"
                self._fault_latched = True
            if snapshot.protocol_error_count:
                self._log(f"STATUS_REPORT protocol_errors={snapshot.protocol_error_count}")
            self.connection_panel.set_connected(True, link_state)
            self.control_panel.set_connected(True, faulted=self._fault_latched)
            self.telemetry_panel.update_state(self.state)
            self.plot_panel.append_state(self.state)
        elif frame.command == CommandType.ACK:
            self._log(f"RX ACK seq={frame.sequence} payload={frame.payload.hex()}")
        elif frame.command == CommandType.NACK:
            self._log(f"RX NACK seq={frame.sequence} {self._format_nack(frame)}")
        elif frame.command == CommandType.PONG:
            self.connection_panel.set_connected(True, "Gateway Alive")
            self._log(f"RX PONG seq={frame.sequence}")
        else:
            self._log(f"RX {frame.command.name} seq={frame.sequence} len={len(frame.payload)}")

    def _on_error(self, message: str) -> None:
        self.state.protocol_error_count += 1
        self.connection_panel.set_connected(self.transport is not None, "Fault")
        self.telemetry_panel.update_state(self.state)
        self._log(f"ERROR {message}")

    def _on_transport_disconnected(self, message: str) -> None:
        if self.transport is not None:
            self._log(message)
        self.transport = None
        self.status_timer.stop()
        self._set_safe_state()

    def _on_mqtt_connected(self, connected: bool, message: str) -> None:
        self.connection_panel.set_mqtt_connected(connected, message)
        self.connection_panel.set_connected(connected, "MQTT" if connected else "Disconnected")
        if not connected:
            self._mqtt_last_seen_time = 0.0
            self._mqtt_device_online = False
            self._pending_mqtt_command_ids.clear()
            self.state.link_alive = False
            self.connection_panel.set_device_status("Offline")
            self.telemetry_panel.update_state(self.state)

    def _on_mqtt_status(self, payload: dict[str, Any]) -> None:
        self.state.note_rx()
        status = str(payload.get("status", "unknown"))
        self.connection_panel.set_device_status(status)
        self.state.link_alive = status.lower() == "online"
        if self.state.link_alive:
            self._note_mqtt_device_seen()
        else:
            self._mqtt_last_seen_time = 0.0
            self._mqtt_device_online = False
        self.telemetry_panel.update_state(self.state)
        self._log(f"Device status {payload}")

    def _on_mqtt_telemetry(self, telemetry: GatewayTelemetry) -> None:
        self.state.note_rx()
        self.state.link_alive = True
        self._note_mqtt_device_seen()
        self.telemetry_panel.update_state(self.state)
        self.telemetry_panel.update_mqtt_telemetry(telemetry)
        self.connection_panel.channel_spin.setValue(max(0, min(255, telemetry.channel)))

    def _on_mqtt_ack(self, payload: dict[str, Any]) -> None:
        cmd_id = str(payload.get("cmd_id", "")).strip()
        if not self._pending_mqtt_command_ids:
            self._log(f"RX MQTT ACK ignored with no pending command cmd_id={cmd_id or '<missing>'} {payload}")
            return
        if self._pending_mqtt_command_ids and cmd_id not in self._pending_mqtt_command_ids:
            self._log(f"RX MQTT ACK ignored for unexpected cmd_id={cmd_id or '<missing>'} {payload}")
            return
        if cmd_id:
            self._pending_mqtt_command_ids.discard(cmd_id)

        self.state.note_rx()
        self.state.link_alive = True
        self._note_mqtt_device_seen()
        self.telemetry_panel.update_state(self.state)
        self._log(f"RX MQTT ACK {payload}")

    def _format_nack(self, frame: Frame) -> str:
        command = "unknown"
        reason = "unknown"
        if frame.payload:
            try:
                command = CommandType(frame.payload[0]).name
            except ValueError:
                command = f"0x{frame.payload[0]:02X}"
        if len(frame.payload) >= 2:
            try:
                reason = NackReason(frame.payload[1]).name
            except ValueError:
                reason = f"reason=0x{frame.payload[1]:02X}"
        return f"command={command} reason={reason} payload={frame.payload.hex()}"

    def _log(self, message: str) -> None:
        self.log_panel.append_log(message)

    def _save_settings(self) -> None:
        try:
            self.settings.save()
        except OSError as exc:
            self._log(f"Settings save failed: {exc}")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt method name.
        self.connection_panel.apply_to_settings(self.settings)
        self._save_settings()
        if self.mqtt_client is not None:
            self.mqtt_client.disconnect()
            self.mqtt_client = None
        if self.settings.close_started_broker_on_exit:
            self.broker_manager.stop()
        super().closeEvent(event)
