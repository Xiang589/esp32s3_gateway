from __future__ import annotations

from dataclasses import dataclass
import json
import threading
import time
from typing import Any, Callable

from motor_studio.mqtt_client import MqttTopics, decode_json_payload


try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - exercised on machines without paho-mqtt installed.
    mqtt = None


def compact_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, separators=(",", ":"))


def build_online_status(device_id: str, ip: str = "192.168.1.123", fw_version: str = "0.1.0") -> dict[str, Any]:
    return {
        "device_id": device_id,
        "status": "online",
        "fw_version": fw_version,
        "ip": ip,
    }


def build_offline_status(device_id: str) -> dict[str, Any]:
    return {
        "device_id": device_id,
        "status": "offline",
    }


def build_telemetry(device_id: str, uptime_ms: int, rssi: int, channel: int, error_code: int = 0) -> dict[str, Any]:
    return {
        "device_id": device_id,
        "uptime_ms": int(uptime_ms),
        "rssi": int(rssi),
        "channel": int(channel),
        "error_code": int(error_code),
    }


def build_ack(cmd_id: str, ok: bool, channel: int, message: str) -> dict[str, Any]:
    return {
        "cmd_id": cmd_id,
        "ok": bool(ok),
        "channel": int(channel),
        "message": message,
    }


@dataclass
class SimulatorConfig:
    host: str = "127.0.0.1"
    port: int = 1883
    device_id: str = "esp32_001"
    ip: str = "192.168.1.123"
    telemetry_period_s: float = 2.0
    rssi: int = -48
    channel: int = 0


class MqttDeviceSimulator:
    def __init__(self, config: SimulatorConfig, on_log: Callable[[str], None] | None = None) -> None:
        self.config = config
        self.topics = MqttTopics(config.device_id)
        self.on_log = on_log
        self._client = self._create_client()
        self._start_time = time.monotonic()
        self._running = False
        self._connected_event = threading.Event()

    def run_forever(self) -> None:
        self._running = True
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self.configure_last_will()
        self._client.connect(self.config.host, self.config.port, keepalive=30)
        self._client.loop_start()
        try:
            while self._running:
                if not self._connected_event.wait(timeout=self.config.telemetry_period_s):
                    continue
                try:
                    self.publish_telemetry()
                except RuntimeError as exc:
                    self._connected_event.clear()
                    self._log(f"Simulator telemetry publish failed: {exc}")
                time.sleep(self.config.telemetry_period_s)
        finally:
            try:
                if self._connected_event.is_set():
                    self.publish_offline(wait=True)
            except RuntimeError as exc:
                self._log(f"Simulator offline publish failed: {exc}")
            finally:
                self._client.disconnect()
                self._client.loop_stop()

    def stop(self) -> None:
        self._running = False

    def configure_last_will(self) -> None:
        self._client.will_set(
            self.topics.status,
            compact_json(build_offline_status(self.config.device_id)),
            qos=1,
            retain=True,
        )

    def publish_online(self) -> None:
        self._publish(self.topics.status, build_online_status(self.config.device_id, ip=self.config.ip), qos=1, retain=True)

    def publish_offline(self, wait: bool = False) -> None:
        self._publish(self.topics.status, build_offline_status(self.config.device_id), qos=1, retain=True, wait=wait)

    def publish_telemetry(self) -> None:
        uptime_ms = int((time.monotonic() - self._start_time) * 1000)
        self._publish(
            self.topics.telemetry,
            build_telemetry(self.config.device_id, uptime_ms, self.config.rssi, self.config.channel),
            qos=0,
            retain=False,
        )

    def _create_client(self):
        if mqtt is None:
            raise RuntimeError("paho-mqtt is not installed. Install tools/motor_studio/requirements.txt first.")
        try:
            return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:
            return mqtt.Client()

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        del userdata, flags, properties
        if self._reason_code_is_success(reason_code):
            self._connected_event.set()
            client.subscribe(self.topics.channel_set, qos=1)
            client.subscribe(self.topics.reboot, qos=1)
            self.publish_online()
            self._log(f"Simulator connected to {self.config.host}:{self.config.port}")
        else:
            self._connected_event.clear()
            self._log(f"Simulator connect failed: {reason_code}")

    def _on_disconnect(self, client, userdata, *args) -> None:
        del client, userdata, args
        self._connected_event.clear()
        self._log("Simulator disconnected")

    def _on_message(self, client, userdata, message) -> None:
        del client, userdata
        try:
            payload = decode_json_payload(message.payload)
        except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
            self._publish(self.topics.ack, build_ack("", False, self.config.channel, f"invalid json: {exc}"), qos=1, retain=False)
            return

        topic = str(message.topic)
        cmd_id = str(payload.get("cmd_id", ""))
        if topic == self.topics.channel_set:
            try:
                channel = int(payload.get("channel", self.config.channel))
            except (TypeError, ValueError):
                self._publish(self.topics.ack, build_ack(cmd_id, False, self.config.channel, "invalid channel command"), qos=1, retain=False)
                return
            if channel < 0 or channel > 255:
                self._publish(self.topics.ack, build_ack(cmd_id, False, self.config.channel, "invalid channel command"), qos=1, retain=False)
                return
            self.config.channel = channel
            self._publish(self.topics.ack, build_ack(cmd_id, True, self.config.channel, "channel switched"), qos=1, retain=False)
        elif topic == self.topics.reboot:
            self._publish(self.topics.ack, build_ack(cmd_id, True, self.config.channel, "reboot command reserved"), qos=1, retain=False)

    def _publish(self, topic: str, payload: dict[str, Any], qos: int, retain: bool, wait: bool = False) -> None:
        payload_text = compact_json(payload)
        result = self._client.publish(topic, payload_text, qos=qos, retain=retain)
        result_code = getattr(result, "rc", 0)
        if result_code not in (0, None):
            raise RuntimeError(f"Simulator publish failed rc={result_code}")
        wait_for_publish = getattr(result, "wait_for_publish", None)
        if wait and callable(wait_for_publish):
            wait_for_publish(timeout=2.0)
        self._log(f"SIM TX {topic} {payload_text}")

    def _log(self, message: str) -> None:
        if self.on_log is not None:
            self.on_log(message)

    @staticmethod
    def _reason_code_is_success(reason_code) -> bool:
        try:
            return int(reason_code) == 0
        except (TypeError, ValueError):
            return str(reason_code).lower() == "success"
