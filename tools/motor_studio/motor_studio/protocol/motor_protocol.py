"""Byte-framed PC protocol for the ESP32 Gateway path.

This module deliberately uses explicit bytes instead of C struct layout.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Iterable

from .crc16 import crc16

SOF0 = 0xA5
SOF1 = 0x5A
VERSION = 0x01
MAX_PAYLOAD_LEN = 64
HEADER_LEN = 6
CRC_LEN = 2


class CommandType(IntEnum):
    PING = 0x01
    PONG = 0x02
    START = 0x03
    STOP = 0x04
    ESTOP = 0x05
    CLEAR_FAULT = 0x06
    SET_MODE = 0x07
    SET_DUTY = 0x08
    SET_TARGET_RPM = 0x09
    SET_TARGET_POSITION = 0x0A
    GET_STATUS = 0x0B
    STATUS_REPORT = 0x0C
    ACK = 0x0D
    NACK = 0x0E
    SET_FOC_VOLTAGE = 0x0F


class NackReason(IntEnum):
    FAULT_LATCHED = 1
    STM32_OFFLINE = 2
    UNSUPPORTED_COMMAND = 3
    INVALID_PAYLOAD = 4
    UART_QUEUE_FULL = 5


class ProtocolErrorCode(IntEnum):
    PAYLOAD_TOO_LONG = 1
    BUFFER_TOO_SHORT = 2
    CRC_MISMATCH = 3
    UNKNOWN_COMMAND = 4


class ProtocolError(ValueError):
    def __init__(self, code: ProtocolErrorCode, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Frame:
    version: int
    command: CommandType
    sequence: int
    payload: bytes = b""


def _command_from_byte(value: int) -> CommandType:
    try:
        return CommandType(value)
    except ValueError as exc:
        raise ProtocolError(
            ProtocolErrorCode.UNKNOWN_COMMAND,
            f"unknown command type 0x{value:02x}",
        ) from exc


def encode_frame(
    command: CommandType,
    sequence: int,
    payload: bytes = b"",
    version: int = VERSION,
) -> bytes:
    if len(payload) > MAX_PAYLOAD_LEN:
        raise ProtocolError(
            ProtocolErrorCode.PAYLOAD_TOO_LONG,
            f"payload length {len(payload)} exceeds {MAX_PAYLOAD_LEN}",
        )
    if not 0 <= sequence <= 0xFF:
        raise ProtocolError(ProtocolErrorCode.BUFFER_TOO_SHORT, "sequence must fit in one byte")

    header = bytes([SOF0, SOF1, version & 0xFF, int(command) & 0xFF, sequence & 0xFF, len(payload)])
    crc_input = header[2:] + payload
    crc = crc16(crc_input)
    return header + payload + bytes([crc & 0xFF, (crc >> 8) & 0xFF])


class FrameDecoder:
    WAIT_SOF0 = 0
    WAIT_SOF1 = 1
    VERSION = 2
    COMMAND = 3
    SEQUENCE = 4
    LENGTH = 5
    PAYLOAD = 6
    CRC_LOW = 7
    CRC_HIGH = 8

    def __init__(self) -> None:
        self.error_count = 0
        self._reset()

    def _reset(self) -> None:
        self._state = self.WAIT_SOF0
        self._version = VERSION
        self._command = CommandType.PING
        self._sequence = 0
        self._length = 0
        self._payload = bytearray()
        self._crc_low = 0

    def feed(self, data: Iterable[int] | bytes) -> list[Frame]:
        frames: list[Frame] = []
        for byte in data:
            frame = self.feed_byte(byte)
            if frame is not None:
                frames.append(frame)
        return frames

    def feed_byte(self, byte: int) -> Frame | None:
        byte &= 0xFF

        if self._state == self.WAIT_SOF0:
            if byte == SOF0:
                self._state = self.WAIT_SOF1
            return None

        if self._state == self.WAIT_SOF1:
            if byte == SOF1:
                self._state = self.VERSION
            elif byte != SOF0:
                self._reset()
            return None

        if self._state == self.VERSION:
            self._version = byte
            self._state = self.COMMAND
            return None

        if self._state == self.COMMAND:
            try:
                self._command = _command_from_byte(byte)
            except ProtocolError:
                self.error_count += 1
                self._reset()
            else:
                self._state = self.SEQUENCE
            return None

        if self._state == self.SEQUENCE:
            self._sequence = byte
            self._state = self.LENGTH
            return None

        if self._state == self.LENGTH:
            if byte > MAX_PAYLOAD_LEN:
                self.error_count += 1
                self._reset()
                if byte == SOF0:
                    self._state = self.WAIT_SOF1
                return None
            self._length = byte
            self._payload.clear()
            self._state = self.CRC_LOW if byte == 0 else self.PAYLOAD
            return None

        if self._state == self.PAYLOAD:
            self._payload.append(byte)
            if len(self._payload) >= self._length:
                self._state = self.CRC_LOW
            return None

        if self._state == self.CRC_LOW:
            self._crc_low = byte
            self._state = self.CRC_HIGH
            return None

        if self._state == self.CRC_HIGH:
            received_crc = self._crc_low | (byte << 8)
            crc_input = bytes(
                [self._version, int(self._command), self._sequence, self._length]
            ) + bytes(self._payload)
            expected_crc = crc16(crc_input)
            if received_crc != expected_crc:
                self.error_count += 1
                self._reset()
                return None

            frame = Frame(
                version=self._version,
                command=self._command,
                sequence=self._sequence,
                payload=bytes(self._payload),
            )
            self._reset()
            return frame

        self._reset()
        return None


class FrameCodec:
    def __init__(self) -> None:
        self._next_sequence = 0

    def next_sequence(self) -> int:
        sequence = self._next_sequence
        self._next_sequence = (self._next_sequence + 1) & 0xFF
        return sequence

    def build_command(self, command: CommandType, payload: bytes = b"") -> Frame:
        return Frame(version=VERSION, command=command, sequence=self.next_sequence(), payload=payload)

    def encode(self, frame: Frame) -> bytes:
        return encode_frame(frame.command, frame.sequence, frame.payload, frame.version)

    def match_ack(self, response: Frame, request: Frame) -> bool:
        if response.command not in (CommandType.ACK, CommandType.NACK):
            return False
        if response.sequence != request.sequence:
            return False
        if not response.payload:
            return True
        return response.payload[0] == int(request.command)
