import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ble_common
import ble_console
import ble_debugger_gui


def fake_char(uuid, properties, handle=7):
    return SimpleNamespace(uuid=uuid, properties=properties, handle=handle)


class BleCommonTests(unittest.TestCase):
    def test_bytes_to_hex_formats_uppercase_space_separated_bytes(self):
        self.assertEqual(ble_common.bytes_to_hex(b"ping"), "70 69 6E 67")
        self.assertEqual(ble_common.bytes_to_hex(b"pong"), "70 6F 6E 67")

    def test_bytes_to_utf8_reports_invalid_binary_data(self):
        self.assertEqual(ble_common.bytes_to_utf8(b"hello from esp32s3"), "hello from esp32s3")
        self.assertIn("invalid UTF-8", ble_common.bytes_to_utf8(b"\xff\xfe"))

    def test_characteristic_picker_prefers_known_demo_uuid(self):
        chars = [
            fake_char("11111111-1111-1111-1111-111111111111", ["read", "write", "notify"], 10),
            fake_char(ble_common.DEMO_CHARACTERISTIC_UUID.upper(), ["read", "write", "notify"], 11),
        ]

        selected = ble_common.pick_demo_characteristic(chars)

        self.assertEqual(selected.uuid.lower(), ble_common.DEMO_CHARACTERISTIC_UUID)
        self.assertEqual(selected.handle, 11)

    def test_characteristic_picker_raises_without_known_demo_uuid_by_default(self):
        chars = [
            fake_char("11111111-1111-1111-1111-111111111111", ["read"], 10),
            fake_char("22222222-2222-2222-2222-222222222222", ["read", "write"], 11),
            fake_char("33333333-3333-3333-3333-333333333333", ["notify", "read", "write"], 12),
        ]

        with self.assertRaisesRegex(
            ble_common.DemoCharacteristicNotFoundError,
            ble_common.DEMO_CHARACTERISTIC_UUID,
        ):
            ble_common.pick_demo_characteristic(chars)

    def test_characteristic_picker_allows_fallback_only_when_requested(self):
        chars = [
            fake_char("44444444-4444-4444-4444-444444444444", ["read", "write-without-response", "notify"], 15),
        ]

        selected = ble_common.pick_demo_characteristic(chars, allow_fallback=True)

        self.assertEqual(selected.handle, 15)

    def test_characteristic_picker_does_not_select_standard_gatt_database_hash(self):
        chars = [
            fake_char("00002b29-0000-1000-8000-00805f9b34fb", ["read", "write"], 12),
        ]

        with self.assertRaisesRegex(
            ble_common.DemoCharacteristicNotFoundError,
            "Windows may be using a stale BLE cache",
        ):
            ble_common.pick_demo_characteristic(chars)

    def test_cli_parser_supports_no_notify_flag(self):
        parser = ble_console.build_parser()

        default_args = parser.parse_args([])
        no_notify_args = parser.parse_args(["--no-notify"])

        self.assertFalse(default_args.no_notify)
        self.assertTrue(no_notify_args.no_notify)

    def test_build_time_sync_command_uses_epoch_and_timezone_offset(self):
        command = ble_common.build_time_sync_command(1780231234, 480)

        self.assertEqual(command, "TIME:1780231234:480")
        self.assertEqual(ble_common.bytes_to_hex(command.encode("utf-8")), "54 49 4D 45 3A 31 37 38 30 32 33 31 32 33 34 3A 34 38 30")

    def test_current_time_sync_command_uses_pc_time_and_optional_offset(self):
        now = datetime.fromtimestamp(1780231234, tz=timezone.utc)

        command = ble_common.current_time_sync_command(now=now, tz_offset_min=480)

        self.assertEqual(command, "TIME:1780231234:480")

    def test_cli_parser_supports_send_time_and_tz_offset(self):
        parser = ble_console.build_parser()

        args = parser.parse_args(["--send-time", "--tz-offset-min", "480"])

        self.assertTrue(args.send_time)
        self.assertEqual(args.tz_offset_min, 480)

    def test_gui_missing_bleak_message_points_to_windows_scripts(self):
        self.assertEqual(
            ble_debugger_gui.MISSING_BLEAK_LOG_MESSAGE,
            "ERROR: Python package 'bleak' is not installed.\n"
            "Recommended: run install.bat, then run_gui.bat.",
        )
        self.assertEqual(
            ble_debugger_gui.MISSING_BLEAK_STATUS,
            "Missing bleak - run install.bat",
        )

    def test_bleak_client_kwargs_disable_winrt_cached_services(self):
        kwargs = ble_common.bleak_client_kwargs()

        self.assertEqual(
            kwargs["winrt"],
            {"address_type": "public", "use_cached_services": False},
        )


if __name__ == "__main__":
    unittest.main()
