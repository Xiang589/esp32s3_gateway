from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.mqtt_client import (
    GatewayTelemetry,
    MqttGatewayClient,
    MqttTopics,
    build_channel_set_payload,
    decode_json_payload,
)


class FakePublishResult:
    def __init__(self, rc: int = 0) -> None:
        self.rc = rc


class FakePahoClient:
    def __init__(self, publish_rc: int = 0) -> None:
        self.subscriptions: list[tuple[str, int]] = []
        self.published: list[tuple[str, str, int]] = []
        self.publish_rc = publish_rc
        self.calls: list[str] = []

    def subscribe(self, topic: str, qos: int = 0) -> None:
        self.subscriptions.append((topic, qos))

    def publish(self, topic: str, payload: str, qos: int = 0):
        self.published.append((topic, payload, qos))
        return FakePublishResult(self.publish_rc)

    def disconnect(self) -> None:
        self.calls.append("disconnect")

    def loop_stop(self) -> None:
        self.calls.append("loop_stop")


class FakeMessage:
    def __init__(self, topic: str, payload: bytes) -> None:
        self.topic = topic
        self.payload = payload


def test_mqtt_topics_match_gateway_topic_contract():
    topics = MqttTopics("esp32_001")

    assert topics.status == "gateway/esp32_001/status"
    assert topics.telemetry == "gateway/esp32_001/telemetry"
    assert topics.event == "gateway/esp32_001/event"
    assert topics.channel_set == "gateway/esp32_001/cmd/channel/set"
    assert topics.reboot == "gateway/esp32_001/cmd/reboot"
    assert topics.ack == "gateway/esp32_001/cmd/ack"


def test_decode_json_payload_accepts_bytes():
    payload = decode_json_payload(b'{"device_id":"esp32_001","status":"online"}')

    assert payload["device_id"] == "esp32_001"
    assert payload["status"] == "online"


def test_gateway_telemetry_from_payload_uses_expected_fields():
    telemetry = GatewayTelemetry.from_payload(
        {
            "device_id": "esp32_001",
            "uptime_ms": 123456,
            "rssi": -48,
            "channel": 3,
            "error_code": 0,
        }
    )

    assert telemetry.device_id == "esp32_001"
    assert telemetry.uptime_ms == 123456
    assert telemetry.rssi == -48
    assert telemetry.channel == 3
    assert telemetry.error_code == 0


def test_build_channel_set_payload():
    payload = build_channel_set_payload("cmd_001", 3)

    assert payload == {"cmd_id": "cmd_001", "channel": 3}


def test_disconnect_callback_accepts_paho_v2_signature():
    events: list[tuple[bool, str]] = []
    client = MqttGatewayClient(
        "127.0.0.1",
        1883,
        "esp32_001",
        on_connected=lambda connected, message: events.append((connected, message)),
    )

    client._handle_disconnect(object(), object(), object(), 0, object())

    assert events == [(False, "Disconnected: 0")]


def test_connect_callback_subscribes_expected_topics_and_qos():
    fake = FakePahoClient()
    events: list[tuple[bool, str]] = []
    logs: list[str] = []
    client = MqttGatewayClient(
        "127.0.0.1",
        1883,
        "esp32_001",
        on_connected=lambda connected, message: events.append((connected, message)),
        on_log=logs.append,
    )

    client._handle_connect(fake, object(), object(), 0)

    assert events == [(True, "Connected")]
    assert ("gateway/esp32_001/status", 1) in fake.subscriptions
    assert ("gateway/esp32_001/telemetry", 0) in fake.subscriptions
    assert ("gateway/esp32_001/event", 0) in fake.subscriptions
    assert ("gateway/esp32_001/cmd/ack", 1) in fake.subscriptions
    assert "MQTT Connected" in logs


def test_malformed_telemetry_payload_is_logged_without_callback_exception():
    telemetry_events: list[GatewayTelemetry] = []
    logs: list[str] = []
    client = MqttGatewayClient(
        "127.0.0.1",
        1883,
        "esp32_001",
        on_telemetry=telemetry_events.append,
        on_log=logs.append,
    )

    client._handle_message(
        object(),
        object(),
        FakeMessage("gateway/esp32_001/telemetry", b'{"device_id":"esp32_001","uptime_ms":"bad"}'),
    )

    assert telemetry_events == []
    assert any("MQTT telemetry decode failed on gateway/esp32_001/telemetry" in entry for entry in logs)


def test_status_and_telemetry_payloads_for_other_device_id_are_ignored():
    status_events: list[dict] = []
    telemetry_events: list[GatewayTelemetry] = []
    logs: list[str] = []
    client = MqttGatewayClient(
        "127.0.0.1",
        1883,
        "esp32_001",
        on_status=status_events.append,
        on_telemetry=telemetry_events.append,
        on_log=logs.append,
    )

    client._handle_message(
        object(),
        object(),
        FakeMessage("gateway/esp32_001/status", b'{"device_id":"esp32_other","status":"online"}'),
    )
    client._handle_message(
        object(),
        object(),
        FakeMessage(
            "gateway/esp32_001/telemetry",
            b'{"device_id":"esp32_other","uptime_ms":123,"rssi":-48,"channel":3,"error_code":0}',
        ),
    )

    assert status_events == []
    assert telemetry_events == []
    assert any("MQTT payload ignored for mismatched device_id=esp32_other" in entry for entry in logs)


def test_publish_channel_and_reboot_use_command_qos_1_and_log_payloads():
    fake = FakePahoClient()
    logs: list[str] = []
    client = MqttGatewayClient("127.0.0.1", 1883, "esp32_001", on_log=logs.append)
    client._client = fake

    client.publish_channel_set("cmd_001", 3)
    client.publish_reboot("cmd_002")

    assert fake.published == [
        ("gateway/esp32_001/cmd/channel/set", '{"cmd_id":"cmd_001","channel":3}', 1),
        ("gateway/esp32_001/cmd/reboot", '{"cmd_id":"cmd_002"}', 1),
    ]
    assert 'TX gateway/esp32_001/cmd/channel/set {"cmd_id":"cmd_001","channel":3}' in logs
    assert 'TX gateway/esp32_001/cmd/reboot {"cmd_id":"cmd_002"}' in logs


def test_publish_raises_when_paho_reports_failure():
    fake = FakePahoClient(publish_rc=4)
    client = MqttGatewayClient("127.0.0.1", 1883, "esp32_001")
    client._client = fake

    try:
        client.publish_channel_set("cmd_001", 3)
    except RuntimeError as exc:
        assert "MQTT publish failed rc=4" in str(exc)
    else:
        raise AssertionError("publish should fail when paho returns non-zero rc")


def test_disconnect_sends_disconnect_before_stopping_loop():
    fake = FakePahoClient()
    client = MqttGatewayClient("127.0.0.1", 1883, "esp32_001")
    client._client = fake

    client.disconnect()

    assert fake.calls == ["disconnect", "loop_stop"]
    assert client._client is None
