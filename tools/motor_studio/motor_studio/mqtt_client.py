from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable


try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - exercised on machines without paho-mqtt installed.
    mqtt = None


def decode_json_payload(payload: bytes | str) -> dict[str, Any]:
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("MQTT payload must be a JSON object")
    return data


def build_channel_set_payload(cmd_id: str, channel: int) -> dict[str, Any]:
    return {"cmd_id": cmd_id, "channel": int(channel)}


@dataclass(frozen=True)
class MqttTopics:
    device_id: str

    @property
    def status(self) -> str:
        return f"gateway/{self.device_id}/status"

    @property
    def telemetry(self) -> str:
        return f"gateway/{self.device_id}/telemetry"

    @property
    def event(self) -> str:
        return f"gateway/{self.device_id}/event"

    @property
    def channel_set(self) -> str:
        return f"gateway/{self.device_id}/cmd/channel/set"

    @property
    def reboot(self) -> str:
        return f"gateway/{self.device_id}/cmd/reboot"

    @property
    def ack(self) -> str:
        return f"gateway/{self.device_id}/cmd/ack"


@dataclass(frozen=True)
class GatewayTelemetry:
    device_id: str
    uptime_ms: int
    rssi: int
    channel: int
    error_code: int

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "GatewayTelemetry":
        return cls(
            device_id=str(payload.get("device_id", "")),
            uptime_ms=int(payload.get("uptime_ms", 0)),
            rssi=int(payload.get("rssi", 0)),
            channel=int(payload.get("channel", 0)),
            error_code=int(payload.get("error_code", 0)),
        )


class MqttGatewayClient:
    def __init__(
        self,
        host: str,
        port: int,
        device_id: str,
        on_connected: Callable[[bool, str], None] | None = None,
        on_status: Callable[[dict[str, Any]], None] | None = None,
        on_telemetry: Callable[[GatewayTelemetry], None] | None = None,
        on_ack: Callable[[dict[str, Any]], None] | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.device_id = device_id
        self.topics = MqttTopics(device_id)
        self.on_connected = on_connected
        self.on_status = on_status
        self.on_telemetry = on_telemetry
        self.on_ack = on_ack
        self.on_log = on_log
        self._client = None

    def connect(self) -> None:
        if mqtt is None:
            raise RuntimeError("paho-mqtt is not installed. Install requirements or use MotorStudio-Debug.cmd.")

        self._client = self._create_client()
        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect
        self._client.on_message = self._handle_message
        self._client.connect(self.host, self.port, keepalive=30)
        self._client.loop_start()

    def disconnect(self) -> None:
        if self._client is None:
            return
        self._client.disconnect()
        self._client.loop_stop()
        self._client = None

    def publish_channel_set(self, cmd_id: str, channel: int) -> None:
        self._publish(self.topics.channel_set, build_channel_set_payload(cmd_id, channel), qos=1)

    def publish_reboot(self, cmd_id: str) -> None:
        self._publish(self.topics.reboot, {"cmd_id": cmd_id}, qos=1)

    def _create_client(self):
        try:
            return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        except AttributeError:
            return mqtt.Client()

    def _handle_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        del userdata, flags, properties
        connected = self._reason_code_is_success(reason_code)
        if connected:
            client.subscribe(self.topics.status, qos=1)
            client.subscribe(self.topics.telemetry, qos=0)
            client.subscribe(self.topics.event, qos=0)
            client.subscribe(self.topics.ack, qos=1)
        self._emit_connected(connected, "Connected" if connected else f"Connect failed: {reason_code}")

    def _handle_disconnect(self, client, userdata, *args) -> None:
        del client, userdata
        reason_code = args[1] if len(args) >= 3 else args[0] if args else "unknown"
        self._emit_connected(False, f"Disconnected: {reason_code}")

    def _handle_message(self, client, userdata, message) -> None:
        del client, userdata
        topic = str(message.topic)
        payload_text = message.payload.decode("utf-8", errors="replace")
        self._log(f"RX {topic} {payload_text}")

        try:
            payload = decode_json_payload(message.payload)
        except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
            self._log(f"MQTT payload decode failed on {topic}: {exc}")
            return

        if topic == self.topics.status and self.on_status is not None:
            if not self._payload_matches_device_id(payload, topic):
                return
            self.on_status(payload)
        elif topic == self.topics.telemetry and self.on_telemetry is not None:
            if not self._payload_matches_device_id(payload, topic):
                return
            try:
                telemetry = GatewayTelemetry.from_payload(payload)
            except (TypeError, ValueError) as exc:
                self._log(f"MQTT telemetry decode failed on {topic}: {exc}")
                return
            self.on_telemetry(telemetry)
        elif topic == self.topics.ack and self.on_ack is not None:
            self.on_ack(payload)

    def _publish(self, topic: str, payload: dict[str, Any], qos: int) -> None:
        if self._client is None:
            raise RuntimeError("MQTT client is not connected")
        payload_text = json.dumps(payload, separators=(",", ":"))
        result = self._client.publish(topic, payload_text, qos=qos)
        result_code = getattr(result, "rc", 0)
        if result_code not in (0, None):
            raise RuntimeError(f"MQTT publish failed rc={result_code}")
        self._log(f"TX {topic} {payload_text}")

    def _emit_connected(self, connected: bool, message: str) -> None:
        if self.on_connected is not None:
            self.on_connected(connected, message)
        self._log(f"MQTT {message}")

    def _log(self, message: str) -> None:
        if self.on_log is not None:
            self.on_log(message)

    def _payload_matches_device_id(self, payload: dict[str, Any], topic: str) -> bool:
        payload_device_id = str(payload.get("device_id", ""))
        if payload_device_id == self.device_id:
            return True
        self._log(f"MQTT payload ignored for mismatched device_id={payload_device_id or '<missing>'} on {topic}")
        return False

    @staticmethod
    def _reason_code_is_success(reason_code) -> bool:
        try:
            return int(reason_code) == 0
        except (TypeError, ValueError):
            return str(reason_code).lower() == "success"
