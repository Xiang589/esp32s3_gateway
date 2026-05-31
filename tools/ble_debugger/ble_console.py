"""CLI BLE verifier for the ESP32-S3 BLE GATT demo."""

from __future__ import annotations

import argparse
import asyncio
import sys

try:
    from bleak import BleakClient, BleakScanner
except ImportError as exc:  # pragma: no cover - exercised on machines without bleak
    BleakClient = None
    BleakScanner = None
    BLEAK_IMPORT_ERROR = exc
else:
    BLEAK_IMPORT_ERROR = None

try:
    from . import ble_common
except ImportError:  # pragma: no cover - used when running this file directly
    import ble_common


def describe_device(device: object) -> str:
    name = getattr(device, "name", None) or "<unnamed>"
    address = getattr(device, "address", "<unknown address>")
    rssi = getattr(device, "rssi", None)
    rssi_text = "?" if rssi is None else str(rssi)
    return f"{name} [{address}] RSSI={rssi_text}"


async def resolve_services(client: object) -> object:
    services = getattr(client, "services", None)
    if services is not None:
        return services

    get_services = getattr(client, "get_services", None)
    if get_services is None:
        raise RuntimeError("Bleak client does not expose discovered services")

    return await get_services()


def print_services(services: object) -> None:
    print("GATT services and characteristics:")
    for service in services:
        service_uuid = getattr(service, "uuid", "unknown")
        print(f"- service {service_uuid}")
        for characteristic in getattr(service, "characteristics", []) or []:
            print(f"  - characteristic {ble_common.characteristic_summary(characteristic)}")


async def run(args: argparse.Namespace) -> int:
    if BLEAK_IMPORT_ERROR is not None:
        print(
            "ERROR: Python package 'bleak' is not installed. "
            "Run: pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2

    print(f"Scanning for BLE devices for {args.scan_timeout:.1f}s...")
    devices = await BleakScanner.discover(timeout=args.scan_timeout)
    if not devices:
        print("ERROR: No BLE devices found. Confirm Windows Bluetooth is enabled.")
        return 1

    print("Discovered devices:")
    for index, device in enumerate(devices, start=1):
        print(f"{index:2d}. {describe_device(device)}")

    target = ble_common.find_device_by_name(devices, args.name)
    if target is None:
        print(f"ERROR: Target BLE device '{args.name}' was not found.")
        return 1

    print(f"Connecting to {describe_device(target)}...")
    async with BleakClient(target, **ble_common.bleak_client_kwargs()) as client:
        if not client.is_connected:
            print("ERROR: BLE client did not report a connected state.")
            return 1

        print("Connected.")
        services = await resolve_services(client)

        characteristics = list(ble_common.iter_characteristics(services))
        try:
            characteristic = ble_common.pick_demo_characteristic(characteristics)
        except ble_common.DemoCharacteristicNotFoundError as exc:
            print_services(services)
            print(f"ERROR: {exc}")
            print(ble_common.demo_characteristic_troubleshooting_text())
            return 1

        if not args.send_time:
            print_services(services)
        print(f"Selected demo characteristic: {ble_common.characteristic_summary(characteristic)}")

        notify_started = False
        notify_event = asyncio.Event()

        def on_notify(sender: object, data: bytearray) -> None:
            payload = bytes(data)
            print(f"Notify from {sender}:")
            print(ble_common.format_payload(payload))
            notify_event.set()

        if args.no_notify:
            print("Notify subscribe skipped by --no-notify.")
        elif ble_common.supports_notify(characteristic):
            print("Subscribing to notify before write...")
            try:
                await client.start_notify(characteristic, on_notify)
            except Exception as exc:
                print("WARNING: Notify subscribe failed, continuing with read/write verification")
                print(f"WARNING: {exc.__class__.__name__}: {exc}")
            else:
                notify_started = True
        else:
            print("Characteristic does not advertise notify support.")

        if args.send_time:
            print("Initial read skipped for --send-time.")
        else:
            data = await ble_common.read_gatt_char_with_retry(client, characteristic)
            print("Initial read:")
            print(ble_common.format_payload(data))

        if args.send_time:
            write_text = ble_common.current_time_sync_command(tz_offset_min=args.tz_offset_min)
            print(f"Time sync command: {write_text}")
        else:
            write_text = args.write

        write_data = ble_common.text_to_bytes(write_text)
        print(f"Write string: {write_text}")
        print(f"Write HEX: {ble_common.bytes_to_hex(write_data)}")
        await client.write_gatt_char(
            characteristic,
            write_data,
            response=ble_common.uses_write_response(characteristic),
        )

        if notify_started:
            try:
                await asyncio.wait_for(notify_event.wait(), timeout=args.notify_timeout)
            except asyncio.TimeoutError:
                print(f"No notify received within {args.notify_timeout:.1f}s.")

        data = await ble_common.read_gatt_char_with_retry(client, characteristic)
        print("Read after write:")
        print(ble_common.format_payload(data))
        read_text = ble_common.bytes_to_utf8(data)
        if args.send_time and read_text.startswith("TIME_OK:"):
            print("Verification OK: time sync returned TIME_OK.")
        elif args.send_time:
            print("WARNING: Time sync did not return TIME_OK.")
        elif data == ble_common.text_to_bytes(ble_common.EXPECTED_PONG_TEXT):
            print("Verification OK: write 'ping' returned 'pong'.")
        else:
            print("WARNING: Read value was not 'pong'.")

        if notify_started:
            await client.stop_notify(characteristic)
            print("Notify subscription stopped.")

    print("Disconnected.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verify the ESP32-S3 BLE GATT demo.")
    parser.add_argument("--name", default=ble_common.TARGET_DEVICE_NAME, help="target BLE device name")
    parser.add_argument("--write", default=ble_common.DEFAULT_WRITE_TEXT, help="UTF-8 string to write")
    parser.add_argument(
        "--scan-timeout",
        type=float,
        default=ble_common.SCAN_TIMEOUT_SECONDS,
        help="BLE scan timeout in seconds",
    )
    parser.add_argument(
        "--notify-timeout",
        type=float,
        default=ble_common.NOTIFY_WAIT_SECONDS,
        help="notify wait timeout in seconds",
    )
    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="skip notify subscription and only run read/write verification",
    )
    parser.add_argument(
        "--send-time",
        action="store_true",
        help="send PC time with TIME:<epoch>:<tz_offset_min> instead of the default ping write",
    )
    parser.add_argument(
        "--tz-offset-min",
        type=int,
        default=None,
        help="timezone offset minutes for --send-time; defaults to the PC local timezone",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("Interrupted by user.")
        return 130
    except Exception as exc:
        print(f"ERROR: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
