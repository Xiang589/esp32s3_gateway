from __future__ import annotations

import struct
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QMessageBox, QSplitter, QTabWidget, QVBoxLayout, QWidget

from motor_studio.models.app_settings import AppSettings
from motor_studio.control_policy import is_allowed_when_fault_latched
from motor_studio.models.motor_state import MotorMode, MotorState, decode_status_payload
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


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Motor Studio - ESP32 Gateway Prototype")
        self.settings = AppSettings()
        self.codec = FrameCodec()
        self.transport: TransportBase | None = None
        self.state = MotorState()
        self._last_apply_time = 0.0
        self._fault_latched = False
        self._transport_bridge = _TransportSignalBridge(self)

        self.connection_panel = ConnectionPanel(self.settings)
        self.control_panel = ControlPanel(self.settings)
        self.telemetry_panel = TelemetryPanel()
        self.plot_panel = PlotPanel()
        self.tuning_panel = TuningPanel()
        self.log_panel = LogPanel()

        self.status_timer = QTimer(self)
        self.status_timer.setInterval(int(1000 / self.settings.status_query_hz))
        self.status_timer.timeout.connect(self._poll_transport)

        self._build_layout()
        self._wire_signals()
        self._wire_transport_bridge()
        self._apply_styles()
        self._set_safe_state()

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
        self.connection_panel.connect_button.clicked.connect(self._connect_transport)
        self.connection_panel.disconnect_button.clicked.connect(self._disconnect_transport)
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

    def _disconnect_transport(self) -> None:
        if self.transport is not None:
            self.transport.disconnect()
        self.transport = None
        self.status_timer.stop()
        self._set_safe_state()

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
