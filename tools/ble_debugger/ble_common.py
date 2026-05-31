"""Shared helpers for the ESP32-S3 BLE desktop debugger tools."""

from __future__ import annotations

import asyncio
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
DEMO_CHARACTERISTIC_NOT_FOUND_MESSAGE = (
    f"Demo characteristic {DEMO_CHARACTERISTIC_UUID} was not found. "
    "Windows may be using a stale BLE cache, or the ESP32 firmware is not the expected build."
)
DEMO_CHARACTERISTIC_TROUBLESHOOTING = (
    "Close all BLE clients.",
    f"Remove the paired {TARGET_DEVICE_NAME} device from Windows Bluetooth settings.",
    "Turn Windows Bluetooth off and on.",
    "Power-cycle the ESP32.",
    "Confirm the board is flashed with the feature/ble-time-sync firmware.",
)

SCAN_TIMEOUT_SECONDS = 8.0
NOTIFY_WAIT_SECONDS = 3.0
GATT_READ_RETRIES = 3
GATT_READ_RETRY_DELAY_SECONDS = 0.5
TIME_COMMAND_PREFIX = "TIME"


class DemoCharacteristicNotFoundError(ValueError):
    """Raised when the expected ESP32-S3 demo GATT characteristic is absent."""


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


def bleak_client_kwargs() -> dict[str, object]:
    """Return BleakClient options shared by the CLI and GUI tools."""
    return {"winrt": {"address_type": "public", "use_cached_services": False}}


async def read_gatt_char_with_retry(
    client: object,
    characteristic: object,
    *,
    retries: int = GATT_READ_RETRIES,
    delay_seconds: float = GATT_READ_RETRY_DELAY_SECONDS,
) -> bytes:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return bytes(await client.read_gatt_char(characteristic))
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= retries:
                raise
            await asyncio.sleep(delay_seconds)

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("GATT read retry count must be at least 1")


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


def demo_characteristic_troubleshooting_text() -> str:
    lines = ["Troubleshooting:"]
    lines.extend(f"- {line}" for line in DEMO_CHARACTERISTIC_TROUBLESHOOTING)
    return "\n".join(lines)


def iter_characteristics(services: Iterable[object]) -> Iterable[object]:
    for service in services:
        for characteristic in getattr(service, "characteristics", []) or []:
            yield characteristic


def pick_demo_characteristic(characteristics: Sequence[object], *, allow_fallback: bool = False) -> object:
    """Pick the demo characteristic from Bleak characteristics.

    By default, only the known ESP32-S3 demo characteristic UUID is accepted.
    Fallback selection is intentionally opt-in because Windows can expose only
    standard GATT characteristics from stale cache state.
    """
    for characteristic in characteristics:
        uuid = str(getattr(characteristic, "uuid", "")).lower()
        if uuid == DEMO_CHARACTERISTIC_UUID:
            return characteristic

    if not allow_fallback:
        raise DemoCharacteristicNotFoundError(DEMO_CHARACTERISTIC_NOT_FOUND_MESSAGE)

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
        raise DemoCharacteristicNotFoundError(DEMO_CHARACTERISTIC_NOT_FOUND_MESSAGE)

    return best


def find_device_by_name(devices: Sequence[object], target_name: str = TARGET_DEVICE_NAME) -> object | None:
    for device in devices:
        if getattr(device, "name", None) == target_name:
            return device
    return None
