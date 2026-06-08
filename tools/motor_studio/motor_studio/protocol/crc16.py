"""CRC16 implementation matching the ESP32 Gateway UART protocol draft."""

CRC16_INITIAL = 0xFFFF
CRC16_POLY = 0x1021


def crc16(data: bytes) -> int:
    """Return CRC-16/CCITT-FALSE for data."""
    crc = CRC16_INITIAL
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ CRC16_POLY) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc
