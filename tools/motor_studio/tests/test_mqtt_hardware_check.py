from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.mqtt_client import GatewayTelemetry
import motor_studio.mqtt_hardware_check as mqtt_hardware_check
from motor_studio.mqtt_hardware_check import (
    HardwareCheckObserver,
    HardwareCheckResult,
    run_hardware_check,
)


def test_hardware_check_result_can_require_offline_evidence():
    result = HardwareCheckResult(
        mqtt_connected=True,
        online_seen=True,
        telemetry_seen=True,
        ack_seen=True,
        telemetry_after_command_seen=True,
        offline_seen=False,
        ack_channel=3,
        telemetry_channel=0,
        telemetry_after_command_channel=3,
    )

    assert result.passed(require_offline=False)
    assert not result.passed(require_offline=True)
    assert "offline=no" in result.summary()


def test_hardware_check_observer_tracks_real_device_flow():
    observer = HardwareCheckObserver(expected_channel=3, expected_cmd_id="cmd_current")

    observer.on_connected(True, "Connected")
    observer.on_status({"device_id": "esp32_001", "status": "online"})
    observer.on_telemetry(GatewayTelemetry("esp32_001", 123, -48, 0, 0))
    observer.on_ack({"cmd_id": "cmd_current", "ok": True, "channel": 3})
    observer.on_telemetry(GatewayTelemetry("esp32_001", 456, -48, 3, 0))
    observer.on_status({"device_id": "esp32_001", "status": "offline"})

    assert observer.result.passed(require_offline=True)
    assert observer.result.telemetry_channel == 0
    assert observer.result.telemetry_after_command_channel == 3


def test_hardware_check_observer_rejects_payloads_for_other_device_id():
    observer = HardwareCheckObserver(expected_channel=3, expected_cmd_id="cmd_current")

    observer.on_status({"device_id": "esp32_other", "status": "online"})
    observer.on_telemetry(GatewayTelemetry("esp32_other", 123, -48, 0, 0))

    assert observer.result.online_seen is False
    assert observer.result.telemetry_seen is False
    assert observer.result.status_device_id_mismatch == "esp32_other"
    assert observer.result.telemetry_device_id_mismatch == "esp32_other"
    assert not observer.online_event.is_set()
    assert not observer.telemetry_event.is_set()


def test_hardware_check_observer_ignores_ack_for_previous_command():
    observer = HardwareCheckObserver(expected_channel=3, expected_cmd_id="cmd_current")

    observer.on_ack({"cmd_id": "cmd_old", "ok": True, "channel": 3})

    assert observer.result.ack_seen is False
    assert not observer.ack_event.is_set()


def test_hardware_check_observer_rejects_malformed_ack_without_raising():
    observer = HardwareCheckObserver(expected_channel=3, expected_cmd_id="cmd_current")

    observer.on_ack({"cmd_id": "cmd_current", "ok": True, "channel": "not-a-number"})

    assert observer.result.ack_cmd_id == "cmd_current"
    assert observer.result.ack_channel is None
    assert observer.result.ack_seen is False
    assert not observer.ack_event.is_set()


def test_hardware_check_observer_records_failed_ack_details():
    observer = HardwareCheckObserver(expected_channel=3, expected_cmd_id="cmd_current")

    observer.on_ack({"cmd_id": "cmd_current", "ok": False, "channel": 3, "message": "invalid channel command"})

    assert observer.result.ack_cmd_id == "cmd_current"
    assert observer.result.ack_channel == 3
    assert observer.result.ack_ok is False
    assert observer.result.ack_message == "invalid channel command"
    assert observer.result.ack_seen is False
    assert not observer.ack_event.is_set()


def test_run_hardware_check_uses_broker_and_real_mqtt_client(monkeypatch, tmp_path):
    calls: list[tuple[str, object]] = []

    class FakeBrokerManager:
        def __init__(self, repo_root, log):
            self.repo_root = repo_root
            self.process = object()

        def default_config_path(self):
            return self.repo_root / "tools" / "mosquitto" / "mosquitto.conf.example"

        def start(self, host, port, config_path=None):
            calls.append(("broker_start", (host, port, config_path)))
            return "fake broker ready"

        def stop(self):
            calls.append(("broker_stop", None))

    class FakeMqttClient:
        def __init__(
            self,
            host,
            port,
            device_id,
            on_connected=None,
            on_status=None,
            on_telemetry=None,
            on_ack=None,
            on_log=None,
        ):
            self.on_connected = on_connected
            self.on_status = on_status
            self.on_telemetry = on_telemetry
            self.on_ack = on_ack
            calls.append(("client_init", (host, port, device_id)))

        def connect(self):
            calls.append(("connect", None))
            self.on_connected(True, "Connected")
            self.on_status({"device_id": "esp32_001", "status": "online"})
            self.on_telemetry(GatewayTelemetry("esp32_001", 10, -48, 0, 0))

        def publish_channel_set(self, cmd_id, channel):
            calls.append(("publish_channel_set", (cmd_id, channel)))
            self.on_ack({"cmd_id": cmd_id, "ok": True, "channel": channel})
            self.on_telemetry(GatewayTelemetry("esp32_001", 20, -48, channel, 0))

        def disconnect(self):
            calls.append(("disconnect", None))

    monkeypatch.setattr(mqtt_hardware_check, "BrokerManager", FakeBrokerManager)
    monkeypatch.setattr(mqtt_hardware_check, "MqttGatewayClient", FakeMqttClient)

    result = run_hardware_check(
        tmp_path,
        host="127.0.0.1",
        port=1883,
        device_id="esp32_001",
        channel=3,
        timeout_s=0.1,
        wait_offline=False,
        stop_started_broker=True,
    )

    assert result.passed(require_offline=False)
    publish_calls = [payload for name, payload in calls if name == "publish_channel_set"]
    assert len(publish_calls) == 1
    assert publish_calls[0][0].startswith("cmd_hardware_check_")
    assert publish_calls[0][1] == 3
    assert result.channel_cmd_id == publish_calls[0][0]
    assert result.channel_command_published is True
    assert result.ack_cmd_id == publish_calls[0][0]
    assert ("broker_stop", None) in calls


def test_run_hardware_check_requires_offline_when_requested(monkeypatch, tmp_path):
    class FakeBrokerManager:
        process = None

        def __init__(self, repo_root, log):
            pass

        def default_config_path(self):
            return None

        def start(self, host, port, config_path=None):
            return "fake broker ready"

    class FakeMqttClient:
        def __init__(
            self,
            host,
            port,
            device_id,
            on_connected=None,
            on_status=None,
            on_telemetry=None,
            on_ack=None,
            on_log=None,
        ):
            self.on_connected = on_connected
            self.on_status = on_status
            self.on_telemetry = on_telemetry
            self.on_ack = on_ack

        def connect(self):
            self.on_connected(True, "Connected")
            self.on_status({"device_id": "esp32_001", "status": "online"})
            self.on_telemetry(GatewayTelemetry("esp32_001", 10, -48, 0, 0))

        def publish_channel_set(self, cmd_id, channel):
            self.on_ack({"cmd_id": cmd_id, "ok": True, "channel": channel})
            self.on_telemetry(GatewayTelemetry("esp32_001", 20, -48, channel, 0))

        def disconnect(self):
            pass

    monkeypatch.setattr(mqtt_hardware_check, "BrokerManager", FakeBrokerManager)
    monkeypatch.setattr(mqtt_hardware_check, "MqttGatewayClient", FakeMqttClient)

    with pytest.raises(RuntimeError, match="offline status"):
        run_hardware_check(tmp_path, wait_offline=True, timeout_s=0.01)


def test_run_hardware_check_error_preserves_partial_result(monkeypatch, tmp_path):
    class FakeBrokerManager:
        process = None

        def __init__(self, repo_root, log):
            pass

        def default_config_path(self):
            return None

        def start(self, host, port, config_path=None):
            return "fake broker ready"

    class FakeMqttClient:
        def __init__(
            self,
            host,
            port,
            device_id,
            on_connected=None,
            on_status=None,
            on_telemetry=None,
            on_ack=None,
            on_log=None,
        ):
            self.on_connected = on_connected
            self.on_status = on_status

        def connect(self):
            self.on_connected(True, "Connected")
            self.on_status({"device_id": "esp32_001", "status": "offline"})

        def disconnect(self):
            pass

    monkeypatch.setattr(mqtt_hardware_check, "BrokerManager", FakeBrokerManager)
    monkeypatch.setattr(mqtt_hardware_check, "MqttGatewayClient", FakeMqttClient)

    with pytest.raises(RuntimeError, match="online status") as exc_info:
        run_hardware_check(tmp_path, timeout_s=0.01)

    assert exc_info.value.result.mqtt_connected is True
    assert exc_info.value.result.offline_seen is True
    assert exc_info.value.result.online_seen is False
    assert exc_info.value.result.channel_command_published is False


def test_run_hardware_check_ignores_retained_offline_before_offline_phase(monkeypatch, tmp_path):
    class FakeBrokerManager:
        process = None

        def __init__(self, repo_root, log):
            pass

        def default_config_path(self):
            return None

        def start(self, host, port, config_path=None):
            return "fake broker ready"

    class FakeMqttClient:
        def __init__(
            self,
            host,
            port,
            device_id,
            on_connected=None,
            on_status=None,
            on_telemetry=None,
            on_ack=None,
            on_log=None,
        ):
            self.on_connected = on_connected
            self.on_status = on_status
            self.on_telemetry = on_telemetry
            self.on_ack = on_ack

        def connect(self):
            self.on_connected(True, "Connected")
            self.on_status({"device_id": "esp32_001", "status": "offline"})
            self.on_status({"device_id": "esp32_001", "status": "online"})
            self.on_telemetry(GatewayTelemetry("esp32_001", 10, -48, 0, 0))

        def publish_channel_set(self, cmd_id, channel):
            self.on_ack({"cmd_id": cmd_id, "ok": True, "channel": channel})
            self.on_telemetry(GatewayTelemetry("esp32_001", 20, -48, channel, 0))

        def disconnect(self):
            pass

    monkeypatch.setattr(mqtt_hardware_check, "BrokerManager", FakeBrokerManager)
    monkeypatch.setattr(mqtt_hardware_check, "MqttGatewayClient", FakeMqttClient)

    with pytest.raises(RuntimeError, match="offline status") as exc_info:
        run_hardware_check(tmp_path, wait_offline=True, timeout_s=0.01)

    assert exc_info.value.result.online_seen is True
    assert exc_info.value.result.ack_seen is True
    assert exc_info.value.result.offline_seen is False


def test_run_hardware_check_rejects_ack_for_previous_command(monkeypatch, tmp_path):
    class FakeBrokerManager:
        process = None

        def __init__(self, repo_root, log):
            pass

        def default_config_path(self):
            return None

        def start(self, host, port, config_path=None):
            return "fake broker ready"

    class FakeMqttClient:
        def __init__(
            self,
            host,
            port,
            device_id,
            on_connected=None,
            on_status=None,
            on_telemetry=None,
            on_ack=None,
            on_log=None,
        ):
            self.on_connected = on_connected
            self.on_status = on_status
            self.on_telemetry = on_telemetry
            self.on_ack = on_ack

        def connect(self):
            self.on_connected(True, "Connected")
            self.on_status({"device_id": "esp32_001", "status": "online"})
            self.on_telemetry(GatewayTelemetry("esp32_001", 10, -48, 0, 0))

        def publish_channel_set(self, cmd_id, channel):
            self.on_ack({"cmd_id": "cmd_old", "ok": True, "channel": channel})
            self.on_telemetry(GatewayTelemetry("esp32_001", 20, -48, channel, 0))

        def disconnect(self):
            pass

    monkeypatch.setattr(mqtt_hardware_check, "BrokerManager", FakeBrokerManager)
    monkeypatch.setattr(mqtt_hardware_check, "MqttGatewayClient", FakeMqttClient)

    with pytest.raises(RuntimeError, match="ACK") as exc_info:
        run_hardware_check(tmp_path, timeout_s=0.01)

    assert exc_info.value.result.ack_seen is False
    assert exc_info.value.result.telemetry_after_command_seen is False
