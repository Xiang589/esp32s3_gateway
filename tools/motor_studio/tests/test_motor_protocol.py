from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.protocol.crc16 import crc16
from motor_studio.protocol.motor_protocol import (
    CommandType,
    Frame,
    FrameCodec,
    FrameDecoder,
    NackReason,
    ProtocolError,
    encode_frame,
)


def test_encode_frame_matches_gateway_wire_format():
    encoded = encode_frame(CommandType.PING, sequence=7, payload=b"")

    assert encoded[:6] == bytes([0xA5, 0x5A, 0x01, CommandType.PING, 7, 0])
    expected_crc = crc16(encoded[2:6])
    assert encoded[-2:] == struct.pack("<H", expected_crc)


def test_decoder_recovers_from_noise_before_valid_frame():
    encoded = encode_frame(CommandType.PONG, sequence=9, payload=b"ok")
    decoder = FrameDecoder()

    frames = decoder.feed(b"\x00\x11\xA5\x00" + encoded)

    assert frames == [Frame(version=1, command=CommandType.PONG, sequence=9, payload=b"ok")]


def test_decoder_reports_crc_error_and_resynchronizes():
    bad = bytearray(encode_frame(CommandType.GET_STATUS, sequence=3, payload=b""))
    bad[-1] ^= 0x55
    good = encode_frame(CommandType.STATUS_REPORT, sequence=4, payload=b"\x01")
    decoder = FrameDecoder()

    frames = decoder.feed(bytes(bad) + good)

    assert frames == [Frame(version=1, command=CommandType.STATUS_REPORT, sequence=4, payload=b"\x01")]
    assert decoder.error_count == 1


def test_encoder_rejects_payloads_over_limit():
    oversized = bytes(range(65))

    try:
        encode_frame(CommandType.SET_DUTY, sequence=1, payload=oversized)
    except ProtocolError as exc:
        assert "payload" in str(exc).lower()
    else:
        raise AssertionError("oversized payload was accepted")


def test_codec_assigns_sequence_and_matches_ack():
    codec = FrameCodec()
    command_frame = codec.build_command(CommandType.START)
    ack_frame = Frame(
        version=1,
        command=CommandType.ACK,
        sequence=command_frame.sequence,
        payload=bytes([CommandType.START]),
    )

    assert command_frame.sequence == 0
    assert codec.build_command(CommandType.STOP).sequence == 1
    assert codec.match_ack(ack_frame, command_frame) is True


def test_protocol_command_and_nack_reason_values_match_gateway_contract():
    assert CommandType.SET_FOC_VOLTAGE == 0x0F
    assert NackReason.FAULT_LATCHED == 1
    assert NackReason.STM32_OFFLINE == 2
    assert NackReason.UNSUPPORTED_COMMAND == 3
    assert NackReason.INVALID_PAYLOAD == 4
