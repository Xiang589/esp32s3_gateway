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
    UNKNOWN = 255


class MotorRunState(IntEnum):
    IDLE = 0
    RUNNING = 1
    STOPPED = 2
    ESTOPPED = 3
    FAULT = 4
    UNKNOWN = 255


STATUS_PAYLOAD_VERSION = 2
STATUS_PAYLOAD_FORMAT_V1 = "<?BBIiiiiHHh"
STATUS_PAYLOAD_FORMAT_V2 = "<BBBBBBBIiiiiHHhIII"
STATUS_PAYLOAD_FORMAT = STATUS_PAYLOAD_FORMAT_V1


@dataclass
class MotorState:
    link_alive: bool = False
    wifi_connected: bool = False
    client_connected: bool = False
    stm32_link_alive: bool = False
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
    last_rx_tick: int = 0
    last_tx_tick: int = 0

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
        STATUS_PAYLOAD_FORMAT_V2,
        STATUS_PAYLOAD_VERSION,
        int(bool(state.link_alive)),
        int(bool(state.wifi_connected)),
        int(bool(state.client_connected)),
        int(bool(state.stm32_link_alive)),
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
        int(state.protocol_error_count) & 0xFFFFFFFF,
        int(state.last_rx_tick) & 0xFFFFFFFF,
        int(state.last_tx_tick) & 0xFFFFFFFF,
    )


def _enum_or_unknown(enum_type: type[IntEnum], value: int) -> tuple[IntEnum, int]:
    try:
        return enum_type(value), 0
    except ValueError:
        return enum_type.UNKNOWN, 1


def decode_status_payload(payload: bytes) -> MotorState:
    if not payload:
        return MotorState(
            motor_mode=MotorMode.UNKNOWN,
            motor_state=MotorRunState.UNKNOWN,
            protocol_error_count=1,
        )

    if payload[0] == STATUS_PAYLOAD_VERSION:
        v2_size = struct.calcsize(STATUS_PAYLOAD_FORMAT_V2)
        if len(payload) < v2_size:
            return MotorState(
                motor_mode=MotorMode.UNKNOWN,
                motor_state=MotorRunState.UNKNOWN,
                protocol_error_count=1,
            )
        values = struct.unpack(STATUS_PAYLOAD_FORMAT_V2, payload[:v2_size])
        motor_mode, mode_error = _enum_or_unknown(MotorMode, values[5])
        motor_state, state_error = _enum_or_unknown(MotorRunState, values[6])
        return MotorState(
            link_alive=bool(values[1]),
            wifi_connected=bool(values[2]),
            client_connected=bool(values[3]),
            stm32_link_alive=bool(values[4]),
            motor_mode=motor_mode,
            motor_state=motor_state,
            fault_flags=values[7],
            target_rpm=values[8],
            current_rpm=values[9],
            target_position=values[10],
            current_position=values[11],
            angle_raw=values[12],
            bus_voltage_mv=values[13],
            temperature_cdeg=values[14],
            protocol_error_count=values[15] + mode_error + state_error,
            last_rx_tick=values[16],
            last_tx_tick=values[17],
        )

    v1_size = struct.calcsize(STATUS_PAYLOAD_FORMAT_V1)
    if len(payload) < v1_size:
        return MotorState(
            motor_mode=MotorMode.UNKNOWN,
            motor_state=MotorRunState.UNKNOWN,
            protocol_error_count=1,
        )

    values = struct.unpack(STATUS_PAYLOAD_FORMAT_V1, payload[:v1_size])
    motor_mode, mode_error = _enum_or_unknown(MotorMode, values[1])
    motor_state, state_error = _enum_or_unknown(MotorRunState, values[2])
    return MotorState(
        link_alive=bool(values[0]),
        stm32_link_alive=bool(values[0]),
        motor_mode=motor_mode,
        motor_state=motor_state,
        fault_flags=values[3],
        target_rpm=values[4],
        current_rpm=values[5],
        target_position=values[6],
        current_position=values[7],
        angle_raw=values[8],
        bus_voltage_mv=values[9],
        temperature_cdeg=values[10],
        protocol_error_count=mode_error + state_error,
    )
