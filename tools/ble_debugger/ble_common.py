"""Shared helpers for the ESP32-S3 BLE desktop debugger tools."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, Sequence

TARGET_DEVICE_NAME = "ESP32S3_BLE_TEST"
DEFAULT_WRITE_TEXT = "ping"
EXPECTED_PONG_TEXT = "pong"
DEFAULT_READ_TEXT = "hello from esp32s3"

# UUIDs come from components/app_ble/app_ble.c. The ESP-IDF NimBLE macro stores
# UUID bytes little-endian, so this is the client-visible UUID string.
DEMO_SERVICE_UUID = "9ecadc24-0ee5-a9e0-93f3-a3b50100406e"
DEMO_CHARACTERISTIC_UUID = "9ecadc24-0ee5-a9e0-93f3-a3b50200406e"

SCAN_TIMEOUT_SECONDS = 8.0
NOTIFY_WAIT_SECONDS = 3.0
TIME_COMMAND_PREFIX = "TIME"


def bytes_to_hex(data: bytes | bytearray | memoryview) -> str:
    """Return uppercase, space-separated hex bytes."""
    return " ".join(f"{byte:02X}" for byte in bytes(data))


def bytes_to_utf8(data: bytes | bytearray | memoryview) -> str:
    """Decode bytes as UTF-8, returning a readable marker for binary data."""
    raw = bytes(data)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return f"<invalid UTF-8: {exc}>"


def text_to_bytes(text: str) -> bytes:
    return text.encode("utf-8")


def local_tz_offset_minutes(now: datetime | None = None) -> int:
    local_now = now.astimezone() if now is not None else datetime.now().astimezone()
    offset = local_now.utcoffset()
    if offset is None:
        return 0
    return int(offset.total_seconds() // 60)


def build_time_sync_command(epoch_seconds: int, tz_offset_min: int) -> str:
    return f"{TIME_COMMAND_PREFIX}:{int(epoch_seconds)}:{int(tz_offset_min)}"


def current_time_sync_command(
    now: datetime | None = None,
    tz_offset_min: int | None = None,
) -> str:
    current = now if now is not None else datetime.now().astimezone()
    epoch_seconds = int(current.timestamp())
    offset_min = local_tz_offset_minutes(current) if tz_offset_min is None else int(tz_offset_min)
    return build_time_sync_command(epoch_seconds, offset_min)


def format_payload(data: bytes | bytearray | memoryview) -> str:
    raw = bytes(data)
    return f"HEX: {bytes_to_hex(raw)}\nUTF-8: {bytes_to_utf8(raw)}"


def normalized_properties(characteristic: object) -> set[str]:
    properties = getattr(characteristic, "properties", []) or []
    return {str(prop).lower() for prop in properties}


def supports_write(characteristic: object) -> bool:
    props = normalized_properties(characteristic)
    return "write" in props or "write-without-response" in props


def supports_notify(characteristic: object) -> bool:
    return "notify" in normalized_properties(characteristic)


def uses_write_response(characteristic: object) -> bool:
    return "write" in normalized_properties(characteristic)


def characteristic_handle(characteristic: object) -> str:
    handle = getattr(characteristic, "handle", None)
    return "unknown" if handle is None else str(handle)


def characteristic_summary(characteristic: object) -> str:
    uuid = str(getattr(characteristic, "uuid", "unknown"))
    props = ", ".join(sorted(normalized_properties(characteristic))) or "none"
    return f"{uuid} handle={characteristic_handle(characteristic)} props=[{props}]"


def iter_characteristics(services: Iterable[object]) -> Iterable[object]:
    for service in services:
        for characteristic in getattr(service, "characteristics", []) or []:
            yield characteristic


def pick_demo_characteristic(characteristics: Sequence[object]) -> object:
    """Pick the demo characteristic from Bleak characteristics.

    Preference order:
    1. the known ESP32-S3 demo characteristic UUID
    2. read + write + notify
    3. read + write, including write-without-response
    """
    best = None
    best_score = -1

    for characteristic in characteristics:
        props = normalized_properties(characteristic)
        if "read" not in props or not supports_write(characteristic):
            continue

        uuid = str(getattr(characteristic, "uuid", "")).lower()
        score = 10
        if supports_notify(characteristic):
            score += 20
        if "write" in props:
            score += 5
        if uuid == DEMO_CHARACTERISTIC_UUID:
            score += 100

        if score > best_score:
            best = characteristic
            best_score = score

    if best is None:
        raise ValueError("No characteristic with read/write properties was found")

    return best


def find_device_by_name(devices: Sequence[object], target_name: str = TARGET_DEVICE_NAME) -> object | None:
    for device in devices:
        if getattr(device, "name", None) == target_name:
            return device
    return None
