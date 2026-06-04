from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import struct
import time


class MotorMode(IntEnum):
    OPEN_LOOP = 0
    FOC_VOLTAGE = 1
    FOC_SPEED = 2
    FOC_POSITION = 3


class MotorRunState(IntEnum):
    IDLE = 0
    RUNNING = 1
    STOPPED = 2
    ESTOPPED = 3
    FAULT = 4


STATUS_PAYLOAD_FORMAT = "<?BBIiiiiHHh"


@dataclass
class MotorState:
    link_alive: bool = False
    motor_mode: MotorMode = MotorMode.OPEN_LOOP
    motor_state: MotorRunState = MotorRunState.IDLE
    fault_flags: int = 0
    target_rpm: int = 0
    current_rpm: int = 0
    target_position: int = 0
    current_position: int = 0
    angle_raw: int = 0
    bus_voltage_mv: int = 0
    temperature_cdeg: int = 0
    rx_count: int = 0
    tx_count: int = 0
    last_rx_time: float = 0.0
    last_tx_time: float = 0.0
    protocol_error_count: int = 0

    @property
    def angle_deg(self) -> float:
        return (self.angle_raw % 4096) * 360.0 / 4096.0

    @property
    def bus_voltage(self) -> float:
        return self.bus_voltage_mv / 1000.0

    @property
    def temperature_c(self) -> float:
        return self.temperature_cdeg / 100.0

    def note_rx(self) -> None:
        self.rx_count += 1
        self.last_rx_time = time.time()

    def note_tx(self) -> None:
        self.tx_count += 1
        self.last_tx_time = time.time()


def encode_status_payload(state: MotorState) -> bytes:
    return struct.pack(
        STATUS_PAYLOAD_FORMAT,
        state.link_alive,
        int(state.motor_mode),
        int(state.motor_state),
        state.fault_flags & 0xFFFFFFFF,
        int(state.target_rpm),
        int(state.current_rpm),
        int(state.target_position),
        int(state.current_position),
        int(state.angle_raw) & 0xFFFF,
        int(state.bus_voltage_mv) & 0xFFFF,
        int(state.temperature_cdeg),
    )


def decode_status_payload(payload: bytes) -> MotorState:
    values = struct.unpack(STATUS_PAYLOAD_FORMAT, payload[: struct.calcsize(STATUS_PAYLOAD_FORMAT)])
    return MotorState(
        link_alive=bool(values[0]),
        motor_mode=MotorMode(values[1]),
        motor_state=MotorRunState(values[2]),
        fault_flags=values[3],
        target_rpm=values[4],
        current_rpm=values[5],
        target_position=values[6],
        current_position=values[7],
        angle_raw=values[8],
        bus_voltage_mv=values[9],
        temperature_cdeg=values[10],
    )
