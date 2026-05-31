"""Tkinter BLE debugger for the ESP32-S3 BLE GATT demo."""

from __future__ import annotations

import asyncio
import queue
import threading
import tkinter as tk
from collections.abc import Awaitable, Callable
from tkinter import ttk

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


MISSING_BLEAK_LOG_MESSAGE = (
    "ERROR: Python package 'bleak' is not installed.\n"
    "Recommended: run install.bat, then run_gui.bat."
)
MISSING_BLEAK_STATUS = "Missing bleak - run install.bat"
NOT_CONNECTED_MESSAGE = "Not connected. Use one-shot operation or reconnect."


class UserVisibleError(RuntimeError):
    """An expected operator-facing error that should be logged without a traceback label."""


class BleDebuggerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ESP32-S3 BLE Debugger")
        self.root.geometry("920x640")

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.devices: list[object] = []
        self.client: object | None = None
        self.characteristic: object | None = None
        self.notify_started = False
        self.closing = False

        self.status_var = tk.StringVar(value="Disconnected")
        self.char_var = tk.StringVar(value="Characteristic: none")
        self.target_name_var = tk.StringVar(value=ble_common.TARGET_DEVICE_NAME)
        self.write_text_var = tk.StringVar(value=ble_common.DEFAULT_WRITE_TEXT)

        self.loop = asyncio.new_event_loop()
        self.loop_thread = threading.Thread(target=self.run_loop, name="ble-asyncio", daemon=True)
        self.loop_thread.start()

        self.build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.poll_ui_queue)

        if BLEAK_IMPORT_ERROR is not None:
            self.emit_log(MISSING_BLEAK_LOG_MESSAGE)
            self.status_var.set(MISSING_BLEAK_STATUS)

    def build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=10)
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=2)
        main.rowconfigure(2, weight=1)

        controls = ttk.Frame(main)
        controls.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        ttk.Label(controls, text="Target").grid(row=0, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.target_name_var, width=24).grid(
            row=0, column=1, sticky="w", padx=(6, 14)
        )
        ttk.Label(controls, text="Write").grid(row=0, column=2, sticky="w")
        ttk.Entry(controls, textvariable=self.write_text_var, width=12).grid(
            row=0, column=3, sticky="w", padx=(6, 14)
        )

        buttons = ttk.Frame(main)
        buttons.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        button_defs = [
            ("Scan", self.on_scan),
            ("Connect", self.on_connect),
            ("Disconnect", self.on_disconnect),
            ("Read", self.on_read),
            ("Write ping", self.on_write_ping),
            ("Send PC Time", self.on_send_pc_time),
            ("Subscribe Notify", self.on_subscribe_notify),
            ("Clear Log", self.on_clear_log),
        ]
        for col, (text, command) in enumerate(button_defs):
            ttk.Button(buttons, text=text, command=command).grid(row=0, column=col, padx=(0, 6))

        left = ttk.Frame(main)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)
        ttk.Label(left, text="Devices").grid(row=0, column=0, sticky="w")
        list_frame = ttk.Frame(left)
        list_frame.grid(row=1, column=0, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.device_list = tk.Listbox(list_frame, height=18)
        self.device_list.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.device_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.device_list.configure(yscrollcommand=scrollbar.set)

        right = ttk.Frame(main)
        right.grid(row=2, column=1, sticky="nsew")
        right.rowconfigure(3, weight=1)
        right.columnconfigure(0, weight=1)
        ttk.Label(right, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        ttk.Label(right, textvariable=self.char_var).grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Label(right, text="Log").grid(row=2, column=0, sticky="w", pady=(10, 0))
        log_frame = ttk.Frame(right)
        log_frame.grid(row=3, column=0, sticky="nsew")
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=24, wrap="word")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        log_scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scrollbar.set)

    def run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def emit(self, kind: str, value: object) -> None:
        self.ui_queue.put((kind, value))

    def emit_log(self, message: str) -> None:
        self.emit("log", message)

    def poll_ui_queue(self) -> None:
        while True:
            try:
                kind, value = self.ui_queue.get_nowait()
            except queue.Empty:
                break

            if kind == "log":
                self.append_log(str(value))
            elif kind == "devices":
                self.update_devices(list(value))
            elif kind == "status":
                self.status_var.set(str(value))
            elif kind == "characteristic":
                self.char_var.set(str(value))
            elif kind == "future":
                self.handle_future(value)

        if not self.closing:
            self.root.after(100, self.poll_ui_queue)

    def append_log(self, message: str) -> None:
        self.log_text.insert("end", message.rstrip() + "\n")
        self.log_text.see("end")

    def update_devices(self, devices: list[object]) -> None:
        self.devices = devices
        self.device_list.delete(0, "end")
        for device in devices:
            name = getattr(device, "name", None) or "<unnamed>"
            address = getattr(device, "address", "<unknown address>")
            rssi = getattr(device, "rssi", None)
            rssi_text = "?" if rssi is None else str(rssi)
            self.device_list.insert("end", f"{name} [{address}] RSSI={rssi_text}")

    def handle_future(self, future: object) -> None:
        try:
            future.result()
        except asyncio.CancelledError:
            self.append_log("Operation cancelled.")
        except UserVisibleError as exc:
            self.append_log(str(exc))
            self.status_var.set("Not connected")
        except Exception as exc:
            self.append_log(f"ERROR: {exc.__class__.__name__}: {exc}")
            self.status_var.set("Error")

    def submit(self, coro: object) -> None:
        if BLEAK_IMPORT_ERROR is not None:
            close = getattr(coro, "close", None)
            if close is not None:
                close()
            self.emit_log(MISSING_BLEAK_LOG_MESSAGE)
            return

        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        future.add_done_callback(lambda done: self.emit("future", done))

    async def resolve_services_for_client(self, client: object) -> object:
        services = getattr(client, "services", None)
        if services is not None:
            return services

        get_services = getattr(client, "get_services", None)
        if get_services is None:
            raise RuntimeError("Bleak client does not expose discovered services")

        return await get_services()

    async def resolve_services(self) -> object:
        if self.client is None:
            raise UserVisibleError(NOT_CONNECTED_MESSAGE)
        return await self.resolve_services_for_client(self.client)

    def emit_services(self, services: object) -> None:
        for service in services:
            service_uuid = getattr(service, "uuid", "unknown")
            self.emit_log(f"Service: {service_uuid}")
            for characteristic in getattr(service, "characteristics", []) or []:
                self.emit_log(f"  Characteristic: {ble_common.characteristic_summary(characteristic)}")

    def on_scan(self) -> None:
        self.submit(self.scan_ble())

    def on_connect(self) -> None:
        selected = self.device_list.curselection()
        device = self.devices[selected[0]] if selected else ble_common.find_device_by_name(
            self.devices, self.target_name_var.get()
        )
        if device is None:
            self.emit_log("ERROR: Select a device or run Scan until the target is visible.")
            return

        self.submit(self.connect_ble(device))

    def on_disconnect(self) -> None:
        self.submit(self.disconnect_ble())

    def on_read(self) -> None:
        self.submit(self.read_once_ble())

    def on_write_ping(self) -> None:
        self.submit(self.write_ping_once_ble())

    def on_send_pc_time(self) -> None:
        self.submit(self.send_pc_time_once_ble())

    def on_subscribe_notify(self) -> None:
        self.submit(self.subscribe_notify_ble())

    def on_clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    async def scan_ble(self) -> None:
        self.emit("status", "Scanning")
        self.emit_log(f"Scanning for {self.target_name_var.get()}...")
        devices = await BleakScanner.discover(timeout=ble_common.SCAN_TIMEOUT_SECONDS)
        self.emit("devices", devices)
        self.emit("status", f"Scan complete: {len(devices)} devices")
        for device in devices:
            name = getattr(device, "name", None) or "<unnamed>"
            address = getattr(device, "address", "<unknown address>")
            self.emit_log(f"Found: {name} [{address}]")

    async def connect_ble(self, device: object) -> None:
        await self.disconnect_ble(log_if_idle=False)
        name = getattr(device, "name", None) or "<unnamed>"
        address = getattr(device, "address", "<unknown address>")
        self.emit("status", f"Connecting to {name}")
        self.emit_log(f"Connecting to {name} [{address}]...")

        self.client = BleakClient(device, **ble_common.bleak_client_kwargs())
        await self.client.connect()
        if not self.client.is_connected:
            raise RuntimeError("BLE client did not report a connected state")

        services = await self.resolve_services()
        characteristics = list(ble_common.iter_characteristics(services))
        self.emit_services(services)

        try:
            self.characteristic = ble_common.pick_demo_characteristic(characteristics)
        except ble_common.DemoCharacteristicNotFoundError as exc:
            self.characteristic = None
            self.emit("status", "Demo characteristic not found")
            self.emit("characteristic", "Characteristic: none")
            self.emit_log(f"ERROR: {exc}")
            self.emit_log(ble_common.demo_characteristic_troubleshooting_text())
            if self.client.is_connected:
                await self.client.disconnect()
            self.client = None
            self.emit_log("Disconnected because the expected demo characteristic was not found.")
            return

        self.emit("status", f"Connected to {name}")
        self.emit(
            "characteristic",
            "Characteristic: " + ble_common.characteristic_summary(self.characteristic),
        )
        self.emit_log("Connected.")

    async def disconnect_ble(self, log_if_idle: bool = True) -> None:
        if self.client is None:
            if log_if_idle:
                self.emit_log("No active BLE connection.")
            return

        try:
            if self.notify_started and self.characteristic is not None and self.client.is_connected:
                await self.client.stop_notify(self.characteristic)
        finally:
            self.notify_started = False

        if self.client.is_connected:
            await self.client.disconnect()

        self.client = None
        self.characteristic = None
        self.emit("status", "Disconnected")
        self.emit("characteristic", "Characteristic: none")
        self.emit_log("Disconnected.")

    def require_connection(self) -> tuple[object, object]:
        if self.client is None or not self.client.is_connected:
            raise UserVisibleError(NOT_CONNECTED_MESSAGE)
        if self.characteristic is None:
            raise UserVisibleError(NOT_CONNECTED_MESSAGE)
        return self.client, self.characteristic

    async def run_one_shot_ble(
        self,
        operation_name: str,
        operation: Callable[[object, object], Awaitable[None]],
    ) -> None:
        await self.disconnect_ble(log_if_idle=False)

        target_name = self.target_name_var.get()
        self.emit("status", f"{operation_name}: scanning")
        self.emit_log(f"{operation_name}: scanning for {target_name}...")
        devices = await BleakScanner.discover(timeout=ble_common.SCAN_TIMEOUT_SECONDS)
        self.emit("devices", devices)

        device = ble_common.find_device_by_name(devices, target_name)
        if device is None:
            self.emit("status", "Target not found")
            self.emit_log(f"ERROR: Target BLE device '{target_name}' was not found.")
            return

        name = getattr(device, "name", None) or "<unnamed>"
        address = getattr(device, "address", "<unknown address>")
        self.emit("status", f"{operation_name}: connecting")
        self.emit_log(f"{operation_name}: connecting to {name} [{address}]...")

        client = BleakClient(device, **ble_common.bleak_client_kwargs())
        self.client = client
        self.characteristic = None
        try:
            await client.connect()
            if not client.is_connected:
                raise RuntimeError("BLE client did not report a connected state")

            services = await self.resolve_services_for_client(client)
            characteristics = list(ble_common.iter_characteristics(services))

            try:
                characteristic = ble_common.pick_demo_characteristic(characteristics)
            except ble_common.DemoCharacteristicNotFoundError as exc:
                self.emit_services(services)
                self.emit("status", "Demo characteristic not found")
                self.emit("characteristic", "Characteristic: none")
                self.emit_log(f"ERROR: {exc}")
                self.emit_log(ble_common.demo_characteristic_troubleshooting_text())
                return

            self.characteristic = characteristic
            self.emit(
                "characteristic",
                "Characteristic: " + ble_common.characteristic_summary(characteristic),
            )
            self.emit_log("Selected demo characteristic: " + ble_common.characteristic_summary(characteristic))
            await operation(client, characteristic)
        finally:
            self.notify_started = False
            if getattr(client, "is_connected", False):
                await client.disconnect()
            if self.client is client:
                self.client = None
                self.characteristic = None
            self.emit("status", "Disconnected")
            self.emit("characteristic", "Characteristic: none")
            self.emit_log(f"{operation_name}: disconnected.")

    async def read_once_ble(self) -> None:
        await self.run_one_shot_ble("Read", self.read_from_characteristic)

    async def write_ping_once_ble(self) -> None:
        await self.run_one_shot_ble("Write ping", self.write_ping_to_characteristic)

    async def send_pc_time_once_ble(self) -> None:
        await self.run_one_shot_ble("Send PC Time", self.send_pc_time_to_characteristic)

    async def read_from_characteristic(self, client: object, characteristic: object) -> None:
        data = await ble_common.read_gatt_char_with_retry(client, characteristic)
        self.emit_log("Read:")
        self.emit_log(ble_common.format_payload(data))

    async def write_ping_to_characteristic(self, client: object, characteristic: object) -> None:
        text = self.write_text_var.get()
        data = ble_common.text_to_bytes(text)
        self.emit_log(f"Write string: {text}")
        self.emit_log(f"Write HEX: {ble_common.bytes_to_hex(data)}")
        await client.write_gatt_char(
            characteristic,
            data,
            response=ble_common.uses_write_response(characteristic),
        )
        response = await ble_common.read_gatt_char_with_retry(client, characteristic)
        self.emit_log("Read after write:")
        self.emit_log(ble_common.format_payload(response))
        if response == ble_common.text_to_bytes(ble_common.EXPECTED_PONG_TEXT):
            self.emit_log("Verification OK: write 'ping' returned 'pong'.")
        else:
            self.emit_log("WARNING: Read value was not 'pong'.")

    async def send_pc_time_to_characteristic(self, client: object, characteristic: object) -> None:
        command = ble_common.current_time_sync_command()
        data = ble_common.text_to_bytes(command)
        self.emit_log(f"Time sync command: {command}")
        self.emit_log(f"Write HEX: {ble_common.bytes_to_hex(data)}")
        await client.write_gatt_char(
            characteristic,
            data,
            response=ble_common.uses_write_response(characteristic),
        )
        response = await ble_common.read_gatt_char_with_retry(client, characteristic)
        self.emit_log("Read after time sync:")
        self.emit_log(ble_common.format_payload(response))
        response_text = ble_common.bytes_to_utf8(response)
        if response_text.startswith("TIME_OK:"):
            self.emit_log("Verification OK: time sync returned TIME_OK.")
        else:
            self.emit_log("WARNING: Time sync did not return TIME_OK.")

    async def read_ble(self) -> None:
        client, characteristic = self.require_connection()
        data = await ble_common.read_gatt_char_with_retry(client, characteristic)
        self.emit_log("Read:")
        self.emit_log(ble_common.format_payload(data))

    async def write_ping_ble(self) -> None:
        client, characteristic = self.require_connection()
        text = self.write_text_var.get()
        data = ble_common.text_to_bytes(text)
        self.emit_log(f"Write string: {text}")
        self.emit_log(f"Write HEX: {ble_common.bytes_to_hex(data)}")
        await client.write_gatt_char(
            characteristic,
            data,
            response=ble_common.uses_write_response(characteristic),
        )
        self.emit_log("Write complete.")

    async def send_pc_time_ble(self) -> None:
        client, characteristic = self.require_connection()
        command = ble_common.current_time_sync_command()
        data = ble_common.text_to_bytes(command)
        self.emit_log(f"Time sync command: {command}")
        self.emit_log(f"Write HEX: {ble_common.bytes_to_hex(data)}")
        await client.write_gatt_char(
            characteristic,
            data,
            response=ble_common.uses_write_response(characteristic),
        )
        response = await ble_common.read_gatt_char_with_retry(client, characteristic)
        self.emit_log("Read after time sync:")
        self.emit_log(ble_common.format_payload(response))
        response_text = ble_common.bytes_to_utf8(response)
        if response_text.startswith("TIME_OK:"):
            self.emit_log("Verification OK: time sync returned TIME_OK.")
        else:
            self.emit_log("WARNING: Time sync did not return TIME_OK.")

    async def subscribe_notify_ble(self) -> None:
        client, characteristic = self.require_connection()
        if not ble_common.supports_notify(characteristic):
            self.emit_log("Characteristic does not advertise notify support.")
            return
        if self.notify_started:
            self.emit_log("Notify is already subscribed.")
            return

        def on_notify(sender: object, data: bytearray) -> None:
            payload = bytes(data)
            self.emit_log(f"Notify from {sender}:")
            self.emit_log(ble_common.format_payload(payload))

        try:
            await client.start_notify(characteristic, on_notify)
        except Exception as exc:
            self.notify_started = False
            self.emit_log("WARNING: Notify subscribe failed, continuing with read/write verification")
            self.emit_log(f"WARNING: {exc.__class__.__name__}: {exc}")
            return

        self.notify_started = True
        self.emit_log("Notify subscribed.")

    def on_close(self) -> None:
        self.closing = True
        try:
            future = asyncio.run_coroutine_threadsafe(self.disconnect_ble(log_if_idle=False), self.loop)
            future.result(timeout=5)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.loop_thread.join(timeout=2)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    app = BleDebuggerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
