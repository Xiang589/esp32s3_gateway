from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Any, Callable

from motor_studio.broker_manager import BrokerManager
from motor_studio.mqtt_client import GatewayTelemetry, MqttGatewayClient
from motor_studio.mqtt_simulator import MqttDeviceSimulator, SimulatorConfig


def wait_until(predicate: Callable[[], bool], timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


@dataclass
class LoopbackResult:
    mqtt_connected: bool = False
    online_seen: bool = False
    telemetry_seen: bool = False
    ack_seen: bool = False
    telemetry_after_command_seen: bool = False
    offline_seen: bool = False
    ack_channel: int | None = None
    telemetry_channel: int | None = None
    telemetry_after_command_channel: int | None = None

    def passed(self) -> bool:
        return (
            self.mqtt_connected
            and self.online_seen
            and self.telemetry_seen
            and self.ack_seen
            and self.telemetry_after_command_seen
            and self.offline_seen
        )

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


class LoopbackObserver:
    def __init__(self, expected_channel: int) -> None:
        self.expected_channel = expected_channel
        self.result = LoopbackResult()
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
        status = str(payload.get("status", "")).lower()
        if status == "online":
            self.result.online_seen = True
            self.online_event.set()
        elif status == "offline":
            self.result.offline_seen = True
            self.offline_event.set()

    def on_telemetry(self, telemetry: GatewayTelemetry) -> None:
        self.result.telemetry_seen = True
        if self.result.telemetry_channel is None:
            self.result.telemetry_channel = telemetry.channel
        if self.result.ack_seen and telemetry.channel == self.expected_channel:
            self.result.telemetry_after_command_seen = True
            self.result.telemetry_after_command_channel = telemetry.channel
            self.telemetry_after_command_event.set()
        self.telemetry_event.set()

    def on_ack(self, payload: dict[str, Any]) -> None:
        self.result.ack_channel = int(payload.get("channel", -1))
        self.result.ack_seen = bool(payload.get("ok")) and self.result.ack_channel == self.expected_channel
        if self.result.ack_seen:
            self.ack_event.set()


def run_loopback_check(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 1883,
    device_id: str = "esp32_001",
    channel: int = 3,
    timeout_s: float = 8.0,
    on_log: Callable[[str], None] | None = None,
) -> LoopbackResult:
    def log(message: str) -> None:
        if on_log is not None:
            on_log(message)

    manager = BrokerManager(repo_root, log)
    broker_message = manager.start(host, port, config_path=manager.default_config_path())
    log(broker_message)

    observer = LoopbackObserver(expected_channel=channel)
    simulator = MqttDeviceSimulator(
        SimulatorConfig(host=host, port=port, device_id=device_id, telemetry_period_s=0.25),
        on_log=log,
    )
    simulator_thread = threading.Thread(target=simulator.run_forever, name="mqtt-device-simulator", daemon=True)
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
        simulator_thread.start()
        client.connect()
        if not observer.connected_event.wait(timeout_s):
            raise RuntimeError("MQTT client did not connect")
        if not observer.online_event.wait(timeout_s):
            raise RuntimeError("Simulator online status was not received")
        if not observer.telemetry_event.wait(timeout_s):
            raise RuntimeError("Simulator telemetry was not received")

        client.publish_channel_set("cmd_loopback", channel)
        if not observer.ack_event.wait(timeout_s):
            raise RuntimeError("Channel set ACK was not received")
        if not observer.telemetry_after_command_event.wait(timeout_s):
            raise RuntimeError("Telemetry with updated channel was not received after command ACK")

        simulator.stop()
        simulator_thread.join(timeout=timeout_s)
        if not observer.offline_event.wait(timeout_s):
            raise RuntimeError("Simulator offline status was not received")
        return observer.result
    finally:
        simulator.stop()
        if simulator_thread.is_alive():
            simulator_thread.join(timeout=1.0)
        client.disconnect()
        if manager.process is not None:
            manager.stop()
