from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.mqtt_simulator import (
    MqttDeviceSimulator,
    SimulatorConfig,
    build_ack,
    build_offline_status,
    build_online_status,
    build_telemetry,
    compact_json,
)


def test_simulator_status_payloads_match_contract():
    assert build_online_status("esp32_001", ip="192.168.1.123") == {
        "device_id": "esp32_001",
        "status": "online",
        "fw_version": "0.1.0",
        "ip": "192.168.1.123",
    }
    assert build_offline_status("esp32_001") == {
        "device_id": "esp32_001",
        "status": "offline",
    }


def test_simulator_telemetry_and_ack_payloads_match_contract():
    assert build_telemetry("esp32_001", 123456, -48, 3, 0) == {
        "device_id": "esp32_001",
        "uptime_ms": 123456,
        "rssi": -48,
        "channel": 3,
        "error_code": 0,
    }
    assert build_ack("cmd_001", True, 3, "channel switched") == {
        "cmd_id": "cmd_001",
        "ok": True,
        "channel": 3,
        "message": "channel switched",
    }


def test_compact_json_uses_no_extra_spaces():
    assert compact_json({"cmd_id": "cmd_001", "channel": 3}) == '{"cmd_id":"cmd_001","channel":3}'


def test_simulator_configures_retained_offline_last_will(monkeypatch):
    class FakeClient:
        def __init__(self) -> None:
            self.will: tuple[str, str, int, bool] | None = None

        def will_set(self, topic: str, payload: str, qos: int, retain: bool) -> None:
            self.will = (topic, payload, qos, retain)

    fake_client = FakeClient()
    monkeypatch.setattr(MqttDeviceSimulator, "_create_client", lambda self: fake_client)
    simulator = MqttDeviceSimulator(SimulatorConfig(device_id="esp32_001"))

    simulator.configure_last_will()

    assert fake_client.will == (
        "gateway/esp32_001/status",
        '{"device_id":"esp32_001","status":"offline"}',
        1,
        True,
    )
