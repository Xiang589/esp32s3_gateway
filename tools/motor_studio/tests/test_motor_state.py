from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.models.motor_state import (
    STATUS_PAYLOAD_FORMAT_V1,
    STATUS_PAYLOAD_FORMAT_V2,
    STATUS_PAYLOAD_VERSION,
    MotorMode,
    MotorRunState,
    MotorState,
    decode_status_payload,
    encode_status_payload,
)


def test_decode_short_status_payload_returns_unknown_without_crashing():
    state = decode_status_payload(b"\x02")

    assert state.motor_mode == MotorMode.UNKNOWN
    assert state.motor_state == MotorRunState.UNKNOWN
    assert state.protocol_error_count == 1


def test_decode_status_payload_tolerates_unknown_mode_and_state_values():
    payload = struct.pack(
        STATUS_PAYLOAD_FORMAT_V1,
        True,
        0xAA,
        0xBB,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
    )

    state = decode_status_payload(payload)

    assert state.motor_mode == MotorMode.UNKNOWN
    assert state.motor_state == MotorRunState.UNKNOWN
    assert state.protocol_error_count == 2


def test_status_payload_v2_round_trips_gateway_fields():
    state = MotorState(
        link_alive=True,
        wifi_connected=True,
        client_connected=True,
        stm32_link_alive=False,
        motor_mode=MotorMode.FOC_SPEED,
        motor_state=MotorRunState.RUNNING,
        fault_flags=0x12,
        target_rpm=1200,
        current_rpm=100,
        target_position=2000,
        current_position=1500,
        angle_raw=123,
        bus_voltage_mv=24000,
        temperature_cdeg=3150,
        protocol_error_count=7,
        last_rx_tick=1000,
        last_tx_tick=2000,
    )

    payload = encode_status_payload(state)
    decoded = decode_status_payload(payload)

    assert payload[0] == STATUS_PAYLOAD_VERSION
    assert len(payload) == struct.calcsize(STATUS_PAYLOAD_FORMAT_V2)
    assert decoded.wifi_connected is True
    assert decoded.client_connected is True
    assert decoded.stm32_link_alive is False
    assert decoded.protocol_error_count == 7
    assert decoded.last_rx_tick == 1000
    assert decoded.last_tx_tick == 2000


def test_legacy_status_payload_v1_still_decodes():
    payload = struct.pack(
        STATUS_PAYLOAD_FORMAT_V1,
        True,
        MotorMode.OPEN_LOOP,
        MotorRunState.IDLE,
        0,
        10,
        9,
        8,
        7,
        6,
        24000,
        2800,
    )

    state = decode_status_payload(payload)

    assert state.link_alive is True
    assert state.stm32_link_alive is True
    assert state.target_rpm == 10
    assert state.bus_voltage_mv == 24000
