from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.protocol.crc16 import crc16


def test_crc16_ccitt_false_known_vector():
    assert crc16(b"123456789") == 0x29B1


def test_crc16_empty_payload_uses_initial_value():
    assert crc16(b"") == 0xFFFF
