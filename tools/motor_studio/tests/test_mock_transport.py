from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.models.motor_state import MotorMode, MotorRunState, decode_status_payload
from motor_studio.protocol.motor_protocol import CommandType, Frame, NackReason
from motor_studio.transport.mock_transport import MockTransport


def test_mock_transport_connects_and_emits_status_report():
    transport = MockTransport()
    received = []
    transport.on_frame_received = received.append

    transport.connect()
    transport.poll_status()

    assert transport.is_connected()
    assert received[-1].command == CommandType.STATUS_REPORT
    snapshot = decode_status_payload(received[-1].payload)
    assert snapshot.link_alive is True


def test_mock_transport_updates_target_rpm_and_acknowledges():
    transport = MockTransport()
    received = []
    transport.on_frame_received = received.append
    transport.connect()

    transport.send_frame(
        Frame(
            version=1,
            command=CommandType.SET_TARGET_RPM,
            sequence=12,
            payload=struct.pack("<i", 1200),
        )
    )
    transport.poll_status()

    assert received[0].command == CommandType.ACK
    assert received[0].sequence == 12
    snapshot = decode_status_payload(received[-1].payload)
    assert snapshot.motor_mode == MotorMode.FOC_SPEED
    assert snapshot.target_rpm == 1200
    assert snapshot.current_rpm > 0


def test_estop_requires_clear_fault_before_start():
    transport = MockTransport()
    received = []
    transport.on_frame_received = received.append
    transport.connect()

    transport.send_frame(Frame(version=1, command=CommandType.ESTOP, sequence=1, payload=b""))
    transport.send_frame(Frame(version=1, command=CommandType.START, sequence=2, payload=b""))
    transport.send_frame(Frame(version=1, command=CommandType.CLEAR_FAULT, sequence=3, payload=b""))
    transport.send_frame(Frame(version=1, command=CommandType.START, sequence=4, payload=b""))

    assert [frame.command for frame in received] == [
        CommandType.ACK,
        CommandType.NACK,
        CommandType.ACK,
        CommandType.ACK,
    ]
    assert transport.state.motor_state == MotorRunState.RUNNING


def test_fault_latched_blocks_motion_commands_but_allows_status_and_stop():
    transport = MockTransport()
    received = []
    transport.on_frame_received = received.append
    transport.connect()

    transport.send_frame(Frame(version=1, command=CommandType.ESTOP, sequence=1, payload=b""))
    for sequence, command, payload in (
        (2, CommandType.PING, b""),
        (3, CommandType.GET_STATUS, b""),
        (4, CommandType.STOP, b""),
        (5, CommandType.SET_TARGET_RPM, struct.pack("<i", 1000)),
        (6, CommandType.SET_TARGET_POSITION, struct.pack("<i", 100)),
        (7, CommandType.SET_DUTY, struct.pack("<h", 100)),
        (8, CommandType.SET_FOC_VOLTAGE, struct.pack("<h", 1000)),
        (9, CommandType.SET_MODE, bytes([MotorMode.FOC_SPEED])),
        (10, CommandType.START, b""),
    ):
        transport.send_frame(Frame(version=1, command=command, sequence=sequence, payload=payload))

    nacks = [frame for frame in received if frame.command == CommandType.NACK]
    blocked_commands = [CommandType(frame.payload[0]) for frame in nacks]

    assert CommandType.PING not in blocked_commands
    assert CommandType.GET_STATUS not in blocked_commands
    assert CommandType.STOP not in blocked_commands
    assert blocked_commands == [
        CommandType.SET_TARGET_RPM,
        CommandType.SET_TARGET_POSITION,
        CommandType.SET_DUTY,
        CommandType.SET_FOC_VOLTAGE,
        CommandType.SET_MODE,
        CommandType.START,
    ]
    assert all(frame.payload[1] == NackReason.FAULT_LATCHED for frame in nacks)
