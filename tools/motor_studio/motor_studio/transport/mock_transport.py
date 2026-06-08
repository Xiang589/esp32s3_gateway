from __future__ import annotations

import math
import struct
import time

from motor_studio.models.app_settings import AppSettings
from motor_studio.models.motor_state import (
    MotorMode,
    MotorRunState,
    MotorState,
    encode_status_payload,
)
from motor_studio.control_policy import is_allowed_when_fault_latched
from motor_studio.protocol.motor_protocol import CommandType, Frame, NackReason, VERSION
from motor_studio.transport.base import TransportBase


class MockTransport(TransportBase):
    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self.settings = settings or AppSettings()
        self.state = MotorState(
            link_alive=False,
            motor_state=MotorRunState.IDLE,
            bus_voltage_mv=24000,
            temperature_cdeg=2850,
        )
        self._connected = False
        self._started = False
        self._last_status_time = time.time()

    def connect(self) -> None:
        self._connected = True
        self.state.link_alive = True
        self._emit_log("Mock transport connected")

    def disconnect(self) -> None:
        self._connected = False
        self._started = False
        self.state.link_alive = False
        self.state.client_connected = False
        self.state.motor_state = MotorRunState.IDLE
        self._emit_log("Mock transport disconnected")
        self._emit_disconnected("Mock transport disconnected")

    def is_connected(self) -> bool:
        return self._connected

    def send_frame(self, frame: Frame) -> None:
        if not self._connected:
            self._emit_error("Mock transport is disconnected")
            return

        self.state.note_tx()
        command = frame.command

        if (
            self.state.fault_flags or self.state.motor_state == MotorRunState.ESTOPPED
        ) and not is_allowed_when_fault_latched(command):
            self._nack(frame, reason=NackReason.FAULT_LATCHED)
            return

        if command == CommandType.PING:
            self._emit_frame(Frame(VERSION, CommandType.PONG, frame.sequence, b""))
            return

        if command == CommandType.GET_STATUS:
            self._ack(frame)
            self.poll_status()
            return

        if command == CommandType.ESTOP:
            self._started = False
            self.state.motor_state = MotorRunState.ESTOPPED
            self.state.fault_flags |= 0x0001
            self._ack(frame)
            return

        if command == CommandType.CLEAR_FAULT:
            self.state.fault_flags = 0
            self.state.motor_state = MotorRunState.IDLE
            self._ack(frame)
            return

        if command == CommandType.START:
            self._started = True
            self.state.motor_state = MotorRunState.RUNNING
            self._ack(frame)
            return

        if command == CommandType.STOP:
            self._started = False
            self.state.motor_state = MotorRunState.STOPPED
            self.state.target_rpm = 0
            self._ack(frame)
            return

        if command == CommandType.SET_MODE and len(frame.payload) >= 1:
            try:
                self.state.motor_mode = MotorMode(frame.payload[0])
            except ValueError:
                self._nack(frame, reason=NackReason.INVALID_PAYLOAD)
                return
            self._ack(frame)
            return

        if command == CommandType.SET_DUTY and len(frame.payload) >= 2:
            duty = struct.unpack("<h", frame.payload[:2])[0]
            self.state.target_rpm = int(max(-self.settings.max_duty, min(self.settings.max_duty, duty)))
            self._ack(frame)
            return

        if command == CommandType.SET_TARGET_RPM and len(frame.payload) >= 4:
            rpm = struct.unpack("<i", frame.payload[:4])[0]
            self._started = True
            self.state.motor_mode = MotorMode.FOC_SPEED
            self.state.motor_state = MotorRunState.RUNNING
            self.state.target_rpm = int(max(self.settings.min_rpm, min(self.settings.max_rpm, rpm)))
            self._ack(frame)
            return

        if command == CommandType.SET_TARGET_POSITION and len(frame.payload) >= 4:
            position = struct.unpack("<i", frame.payload[:4])[0]
            self._started = True
            self.state.motor_mode = MotorMode.FOC_POSITION
            self.state.motor_state = MotorRunState.RUNNING
            self.state.target_position = int(
                max(self.settings.min_position, min(self.settings.max_position, position))
            )
            self._ack(frame)
            return

        if command == CommandType.SET_FOC_VOLTAGE and len(frame.payload) >= 2:
            self.state.motor_mode = MotorMode.FOC_VOLTAGE
            self._ack(frame)
            return

        self._nack(frame, reason=NackReason.UNSUPPORTED_COMMAND)

    def poll_status(self) -> None:
        if not self._connected:
            return

        now = time.time()
        elapsed = max(0.001, now - self._last_status_time)
        self._last_status_time = now

        if self._started and not self.state.fault_flags:
            delta = self.state.target_rpm - self.state.current_rpm
            self.state.current_rpm += int(delta * min(1.0, elapsed * 4.0))
            self.state.current_position += int(self.state.current_rpm * elapsed)
            self.state.angle_raw = int((self.state.current_position / 100.0) % 4096)
            self.state.temperature_cdeg = 2850 + int(abs(self.state.current_rpm) / 20)
        else:
            self.state.current_rpm = int(self.state.current_rpm * 0.8)

        if self.state.motor_mode == MotorMode.FOC_POSITION:
            position_delta = self.state.target_position - self.state.current_position
            self.state.current_position += int(math.copysign(min(abs(position_delta), 50), position_delta))

        payload = encode_status_payload(self.state)
        self.state.note_rx()
        self._emit_frame(Frame(VERSION, CommandType.STATUS_REPORT, 0, payload))

    def _ack(self, request: Frame) -> None:
        self.state.note_rx()
        self._emit_frame(Frame(VERSION, CommandType.ACK, request.sequence, bytes([int(request.command)])))

    def _nack(self, request: Frame, reason: int) -> None:
        self.state.note_rx()
        self._emit_frame(
            Frame(VERSION, CommandType.NACK, request.sequence, bytes([int(request.command), reason & 0xFF]))
        )
