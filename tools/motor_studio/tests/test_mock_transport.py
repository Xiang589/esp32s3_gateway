from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.models.motor_state import MotorMode, MotorRunState, decode_status_payload
from motor_studio.protocol.motor_protocol import CommandType, Frame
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
