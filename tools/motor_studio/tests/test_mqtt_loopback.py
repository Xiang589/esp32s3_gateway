from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.mqtt_client import GatewayTelemetry
import motor_studio.mqtt_loopback as mqtt_loopback
from motor_studio.mqtt_loopback import LoopbackObserver, LoopbackResult, run_loopback_check, wait_until


def test_loopback_result_passed_requires_all_steps():
    assert LoopbackResult(
        mqtt_connected=True,
        online_seen=True,
        telemetry_seen=True,
        ack_seen=True,
        telemetry_after_command_seen=True,
        offline_seen=True,
    ).passed()
    assert not LoopbackResult(mqtt_connected=True, online_seen=True).passed()


def test_loopback_result_summary_lists_acceptance_steps():
    result = LoopbackResult(
        mqtt_connected=True,
        online_seen=True,
        telemetry_seen=True,
        ack_seen=True,
        telemetry_after_command_seen=True,
        offline_seen=False,
        ack_channel=3,
        telemetry_channel=3,
        telemetry_after_command_channel=3,
    )

    assert result.summary() == (
        "mqtt_connected=yes, online=yes, telemetry=yes(channel=3), "
        "ack=yes(channel=3), telemetry_after_command=yes(channel=3), offline=no"
    )


def test_loopback_observer_tracks_expected_flow():
    observer = LoopbackObserver(expected_channel=3)

    observer.on_connected(True, "Connected")
    observer.on_status({"status": "online"})
    observer.on_telemetry(GatewayTelemetry("esp32_001", 123, -48, 2, 0))
    observer.on_ack({"ok": True, "channel": 3})
    observer.on_telemetry(GatewayTelemetry("esp32_001", 456, -48, 3, 0))
    observer.on_status({"status": "offline"})

    assert observer.result.passed()
    assert observer.result.telemetry_channel == 2
    assert observer.result.telemetry_after_command_channel == 3
    assert observer.result.ack_channel == 3


def test_loopback_observer_keeps_connected_evidence_after_normal_disconnect():
    observer = LoopbackObserver(expected_channel=3)

    observer.on_connected(True, "Connected")
    observer.on_connected(False, "Disconnected: Normal disconnection")

    assert observer.result.mqtt_connected is True
    assert observer.connected_event.is_set()


def test_loopback_observer_rejects_wrong_ack_channel():
    observer = LoopbackObserver(expected_channel=3)

    observer.on_ack({"ok": True, "channel": 2})

    assert observer.result.ack_seen is False
    assert not observer.ack_event.is_set()


def test_wait_until_returns_true_when_predicate_eventually_passes():
    attempts = {"count": 0}

    def predicate() -> bool:
        attempts["count"] += 1
        return attempts["count"] >= 2

    assert wait_until(predicate, timeout_s=1.0)


def test_loopback_uses_broker_default_config_path(tmp_path, monkeypatch):
    repo_root = tmp_path / "repo"
    example = repo_root / "tools" / "mosquitto" / "mosquitto.conf.example"
    example.parent.mkdir(parents=True)
    example.write_text("listener 1883 0.0.0.0\n", encoding="utf-8")
    captured: dict[str, Path | None] = {}

    class FakeBrokerManager:
        def __init__(self, repo_root_arg, log):
            self.repo_root = repo_root_arg
            self.process = None

        def default_config_path(self):
            return example

        def start(self, host, port, config_path=None):
            del host, port
            captured["config_path"] = config_path
            raise RuntimeError("stop before network setup")

    monkeypatch.setattr(mqtt_loopback, "BrokerManager", FakeBrokerManager)

    with pytest.raises(RuntimeError, match="stop before network setup"):
        run_loopback_check(repo_root)

    assert captured["config_path"] == example
