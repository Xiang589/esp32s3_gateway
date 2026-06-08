from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import Any, Callable
import uuid

from motor_studio.broker_manager import BrokerManager
from motor_studio.mqtt_client import GatewayTelemetry, MqttGatewayClient


@dataclass
class HardwareCheckResult:
    channel_cmd_id: str | None = None
    channel_command_published: bool = False
    mqtt_connected: bool = False
    online_seen: bool = False
    telemetry_seen: bool = False
    ack_seen: bool = False
    telemetry_after_command_seen: bool = False
    offline_seen: bool = False
    ack_channel: int | None = None
    ack_cmd_id: str | None = None
    ack_ok: bool | None = None
    ack_message: str | None = None
    telemetry_channel: int | None = None
    telemetry_after_command_channel: int | None = None
    status_device_id_mismatch: str | None = None
    telemetry_device_id_mismatch: str | None = None

    def passed(self, require_offline: bool = False) -> bool:
        base_passed = (
            self.mqtt_connected
            and self.online_seen
            and self.telemetry_seen
            and self.ack_seen
            and self.telemetry_after_command_seen
        )
        return base_passed and (self.offline_seen or not require_offline)

    def summary(self) -> str:
        def yn(value: bool) -> str:
            return "yes" if value else "no"

        return (
            f"mqtt_connected={yn(self.mqtt_connected)}, "
            f"online={yn(self.online_seen)}, "
            f"telemetry={yn(self.telemetry_seen)}(channel={self.telemetry_channel}), "
            f"ack={yn(self.ack_seen)}(channel={self.ack_channel}), "
            f"telemetry_after_command={yn(self.telemetry_after_command_seen)}"
            f"(channel={self.telemetry_after_command_channel}), "
            f"offline={yn(self.offline_seen)}"
        )


class HardwareCheckError(RuntimeError):
    def __init__(self, message: str, result: HardwareCheckResult) -> None:
        super().__init__(message)
        self.result = result


class HardwareCheckObserver:
    def __init__(self, expected_channel: int, expected_cmd_id: str, expected_device_id: str = "esp32_001") -> None:
        self.expected_channel = expected_channel
        self.expected_cmd_id = expected_cmd_id
        self.expected_device_id = expected_device_id
        self.result = HardwareCheckResult()
        self.result.channel_cmd_id = expected_cmd_id
        self.connected_event = threading.Event()
        self.online_event = threading.Event()
        self.telemetry_event = threading.Event()
        self.ack_event = threading.Event()
        self.telemetry_after_command_event = threading.Event()
        self.offline_event = threading.Event()

    def on_connected(self, connected: bool, message: str) -> None:
        del message
        if connected:
            self.result.mqtt_connected = True
            self.connected_event.set()

    def on_status(self, payload: dict[str, Any]) -> None:
        payload_device_id = str(payload.get("device_id", ""))
        if payload_device_id != self.expected_device_id:
            self.result.status_device_id_mismatch = payload_device_id or "<missing>"
            return
        status = str(payload.get("status", "")).lower()
        if status == "online":
            self.result.online_seen = True
            self.online_event.set()
        elif status == "offline":
            self.result.offline_seen = True
            self.offline_event.set()

    def on_telemetry(self, telemetry: GatewayTelemetry) -> None:
        if telemetry.device_id != self.expected_device_id:
            self.result.telemetry_device_id_mismatch = telemetry.device_id or "<missing>"
            return
        self.result.telemetry_seen = True
        if self.result.telemetry_channel is None:
            self.result.telemetry_channel = telemetry.channel
        if self.result.ack_seen and telemetry.channel == self.expected_channel:
            self.result.telemetry_after_command_seen = True
            self.result.telemetry_after_command_channel = telemetry.channel
            self.telemetry_after_command_event.set()
        self.telemetry_event.set()

    def on_ack(self, payload: dict[str, Any]) -> None:
        self.result.ack_cmd_id = str(payload.get("cmd_id", ""))
        self.result.ack_ok = bool(payload.get("ok"))
        self.result.ack_message = str(payload.get("message", ""))
        try:
            self.result.ack_channel = int(payload.get("channel", -1))
        except (TypeError, ValueError):
            self.result.ack_channel = None
        self.result.ack_seen = (
            bool(payload.get("ok"))
            and self.result.ack_channel == self.expected_channel
            and self.result.ack_cmd_id == self.expected_cmd_id
        )
        if self.result.ack_seen:
            self.ack_event.set()

    def reset_offline_evidence(self) -> None:
        self.result.offline_seen = False
        self.offline_event.clear()


def run_hardware_check(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 1883,
    device_id: str = "esp32_001",
    channel: int = 3,
    timeout_s: float = 30.0,
    wait_offline: bool = False,
    stop_started_broker: bool = False,
    on_log: Callable[[str], None] | None = None,
) -> HardwareCheckResult:
    def log(message: str) -> None:
        if on_log is not None:
            on_log(message)

    manager = BrokerManager(repo_root, log)
    broker_message = manager.start(host, port, config_path=manager.default_config_path())
    log(broker_message)

    cmd_id = f"cmd_hardware_check_{uuid.uuid4().hex[:8]}"
    observer = HardwareCheckObserver(expected_channel=channel, expected_cmd_id=cmd_id, expected_device_id=device_id)
    client = MqttGatewayClient(
        host,
        port,
        device_id,
        on_connected=observer.on_connected,
        on_status=observer.on_status,
        on_telemetry=observer.on_telemetry,
        on_ack=observer.on_ack,
        on_log=log,
    )

    try:
        client.connect()
        if not observer.connected_event.wait(timeout_s):
            raise HardwareCheckError("MQTT client did not connect", observer.result)
        if not observer.online_event.wait(timeout_s):
            raise HardwareCheckError("ESP32 online status was not received", observer.result)
        if not observer.telemetry_event.wait(timeout_s):
            raise HardwareCheckError("ESP32 telemetry was not received", observer.result)

        client.publish_channel_set(cmd_id, channel)
        observer.result.channel_command_published = True
        if not observer.ack_event.wait(timeout_s):
            raise HardwareCheckError("Channel set ACK was not received from ESP32", observer.result)
        if not observer.telemetry_after_command_event.wait(timeout_s):
            raise HardwareCheckError(
                "Telemetry with updated channel was not received after command ACK",
                observer.result,
            )

        if wait_offline:
            observer.reset_offline_evidence()
            log("Power off or disconnect ESP32 now; waiting for offline status.")
            if not observer.offline_event.wait(timeout_s):
                raise HardwareCheckError("ESP32 offline status was not received", observer.result)

        return observer.result
    finally:
        client.disconnect()
        if stop_started_broker and manager.process is not None:
            manager.stop()
