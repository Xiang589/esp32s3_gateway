from pathlib import Path
import os
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import motor_studio.main_window as main_window_module
from motor_studio.main_window import MainWindow, _resolve_runtime_root
from motor_studio.mqtt_client import GatewayTelemetry


class DummyMqttClient:
    def __init__(self) -> None:
        self.channel_commands: list[tuple[str, int]] = []
        self.reboot_commands: list[str] = []

    def disconnect(self) -> None:
        pass

    def publish_channel_set(self, cmd_id: str, channel: int) -> None:
        self.channel_commands.append((cmd_id, channel))

    def publish_reboot(self, cmd_id: str) -> None:
        self.reboot_commands.append(cmd_id)


class ConnectOnlyMqttClient:
    instances: list["ConnectOnlyMqttClient"] = []

    def __init__(self, *args, **kwargs) -> None:
        del args, kwargs
        self.connected = False
        self.disconnected = False
        ConnectOnlyMqttClient.instances.append(self)

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.disconnected = True


class RecordingBrokerManager:
    def __init__(self) -> None:
        self.started: list[tuple[str, int, Path | None]] = []
        self.config_path = Path("tools/mosquitto/mosquitto.conf.example")

    def default_config_path(self):
        return self.config_path

    def start(self, host, port, config_path=None):
        self.started.append((host, port, config_path))
        return f"Broker started at {host}:{port}"

    def stop(self):
        return "Broker process stopped"


def test_main_window_starts_with_mqtt_controls(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(main_window_module, "detect_lan_ipv4_summary", lambda: "192.168.1.45", raising=False)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.connection_panel.transport_name() == "MQTT"
    assert window.connection_panel.broker_port_spin.value() == 1883
    assert window.connection_panel.device_id_edit.text() == "esp32_001"
    assert window.connection_panel.pc_lan_ip_label.text() == "192.168.1.45"
    assert window.connection_panel.reboot_button.text() == "Reboot"
    assert window.broker_status_timer.isActive()
    assert window.mqtt_watchdog_timer.isActive()

    window.close()
    app.processEvents()


def test_main_window_uses_working_repo_root_when_packaged(tmp_path, monkeypatch):
    repo_root = tmp_path / "repo"
    (repo_root / "tools" / "mosquitto").mkdir(parents=True)
    (repo_root / "tools" / "motor_studio").mkdir(parents=True)
    packaged_file = repo_root / "dist" / "MotorStudio" / "_internal" / "motor_studio" / "main_window.py"
    packaged_file.parent.mkdir(parents=True)
    packaged_file.write_text("", encoding="utf-8")
    monkeypatch.chdir(repo_root)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(main_window_module, "__file__", str(packaged_file))
    app = QApplication.instance() or QApplication([])

    window = MainWindow()

    assert window._repo_root == repo_root

    window.close()
    app.processEvents()


def test_runtime_root_uses_packaged_executable_directory_when_module_is_temporary(tmp_path, monkeypatch):
    package_dir = tmp_path / "dist" / "MotorStudio"
    (package_dir / "tools" / "mosquitto").mkdir(parents=True)
    exe = package_dir / "MotorStudio.exe"
    exe.write_text("", encoding="utf-8")
    module_file = tmp_path / "_MEI12345" / "motor_studio" / "main_window.py"
    module_file.parent.mkdir(parents=True)
    module_file.write_text("", encoding="utf-8")
    empty_cwd = tmp_path / "empty"
    empty_cwd.mkdir()
    monkeypatch.chdir(empty_cwd)
    monkeypatch.setattr(sys, "executable", str(exe))

    assert _resolve_runtime_root(str(module_file)) == package_dir


def test_main_window_keeps_mqtt_link_state_connecting_until_callback(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    ConnectOnlyMqttClient.instances.clear()
    monkeypatch.setattr(main_window_module.BrokerManager, "is_port_open", staticmethod(lambda host, port: True))
    monkeypatch.setattr(main_window_module, "MqttGatewayClient", ConnectOnlyMqttClient)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    window._connect_mqtt()

    assert ConnectOnlyMqttClient.instances[-1].connected is True
    assert window.connection_panel.mqtt_status_label.text() == "Connecting"
    assert window.connection_panel.status_label.text() == "Connecting"

    window._on_mqtt_connected(True, "Connected")

    assert window.connection_panel.mqtt_status_label.text() == "Connected"
    assert window.connection_panel.status_label.text() == "MQTT"

    window.close()
    app.processEvents()


def test_main_window_starts_local_broker_before_mqtt_connect_when_port_is_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    ConnectOnlyMqttClient.instances.clear()
    monkeypatch.setattr(main_window_module.BrokerManager, "is_port_open", staticmethod(lambda host, port: False))
    monkeypatch.setattr(main_window_module, "MqttGatewayClient", ConnectOnlyMqttClient)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    broker = RecordingBrokerManager()
    window.broker_manager = broker

    window._connect_mqtt()

    assert broker.started == [("127.0.0.1", 1883, broker.config_path)]
    assert ConnectOnlyMqttClient.instances[-1].connected is True
    assert window.connection_panel.broker_status_label.text() == "Broker started at 127.0.0.1:1883"

    window.close()
    app.processEvents()


def test_main_window_updates_mqtt_status_telemetry_and_ack_log(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    window._on_mqtt_status({"device_id": "esp32_001", "status": "online"})
    window._on_mqtt_telemetry(GatewayTelemetry("esp32_001", 123456, -48, 7, 0))
    window._on_mqtt_ack({"cmd_id": "cmd_001", "ok": True, "channel": 7, "message": "channel switched"})

    assert window.connection_panel.device_status_label.text() == "online"
    assert window.telemetry_panel.labels["mqtt_device_id"].text() == "esp32_001"
    assert window.telemetry_panel.labels["mqtt_uptime_ms"].text() == "123456"
    assert window.telemetry_panel.labels["mqtt_rssi"].text() == "-48"
    assert window.telemetry_panel.labels["mqtt_channel"].text() == "7"
    assert window.telemetry_panel.labels["mqtt_error_code"].text() == "0"
    assert "RX MQTT ACK" in window.log_panel.text.toPlainText()

    window._on_mqtt_status({"device_id": "esp32_001", "status": "offline"})

    assert window.connection_panel.device_status_label.text() == "offline"
    assert window.state.link_alive is False

    window.close()
    app.processEvents()


def test_main_window_mqtt_disconnect_clears_device_link_state(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    window._on_mqtt_status({"device_id": "esp32_001", "status": "online"})
    window._on_mqtt_telemetry(GatewayTelemetry("esp32_001", 123456, -48, 7, 0))

    assert window.state.link_alive is True

    window._on_mqtt_connected(False, "Disconnected: network error")

    assert window.connection_panel.mqtt_status_label.text() == "Disconnected: network error"
    assert window.connection_panel.device_status_label.text() == "Offline"
    assert window.state.link_alive is False

    window.close()
    app.processEvents()


def test_main_window_mqtt_command_and_topic_logs_reach_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    fake_client = DummyMqttClient()
    window.mqtt_client = fake_client
    window.connection_panel.channel_spin.setValue(9)

    window._send_mqtt_channel_set()
    window._send_mqtt_reboot()
    window._transport_bridge.log_received.emit('TX gateway/esp32_001/cmd/channel/set {"cmd_id":"cmd_001","channel":9}')
    window._transport_bridge.log_received.emit('RX gateway/esp32_001/telemetry {"device_id":"esp32_001"}')
    window._transport_bridge.log_received.emit('RX gateway/esp32_001/cmd/ack {"cmd_id":"cmd_001","ok":true}')
    app.processEvents()

    assert fake_client.channel_commands
    assert fake_client.channel_commands[-1][1] == 9
    assert fake_client.reboot_commands
    log_text = window.log_panel.text.toPlainText()
    assert "TX gateway/esp32_001/cmd/channel/set" in log_text
    assert "RX gateway/esp32_001/telemetry" in log_text
    assert "RX gateway/esp32_001/cmd/ack" in log_text

    window.close()
    app.processEvents()


def test_main_window_generates_unique_mqtt_command_ids_with_same_clock_tick(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(main_window_module.time, "time", lambda: 1234.0)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    fake_client = DummyMqttClient()
    window.mqtt_client = fake_client

    window._send_mqtt_channel_set()
    window._send_mqtt_reboot()

    assert fake_client.channel_commands[-1][0] != fake_client.reboot_commands[-1]

    window.close()
    app.processEvents()


def test_main_window_ignores_mqtt_ack_for_old_command_id_while_pending(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    fake_client = DummyMqttClient()
    window.mqtt_client = fake_client
    window.connection_panel.channel_spin.setValue(9)

    window._send_mqtt_channel_set()
    pending_cmd_id = fake_client.channel_commands[-1][0]
    rx_before_ack = window.state.rx_count

    window._on_mqtt_ack({"cmd_id": "cmd_old", "ok": True, "channel": 9, "message": "stale"})

    assert window.state.rx_count == rx_before_ack
    assert "ignored" in window.log_panel.text.toPlainText()

    window._on_mqtt_ack({"cmd_id": pending_cmd_id, "ok": True, "channel": 9, "message": "current"})

    assert window.state.rx_count == rx_before_ack + 1
    assert "current" in window.log_panel.text.toPlainText()

    window.close()
    app.processEvents()


def test_main_window_ignores_mqtt_ack_when_no_command_is_pending(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    rx_before_ack = window.state.rx_count

    window._on_mqtt_ack({"cmd_id": "cmd_stray", "ok": True, "channel": 9, "message": "stray"})

    assert window.state.rx_count == rx_before_ack
    assert window.state.link_alive is False
    assert "ignored" in window.log_panel.text.toPlainText()

    window.close()
    app.processEvents()


def test_main_window_marks_mqtt_device_offline_after_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.settings.mqtt_device_timeout_s = 0.1
    window.mqtt_client = DummyMqttClient()
    window._mqtt_device_online = True
    window._mqtt_last_seen_time = time.monotonic() - 1.0
    window.state.link_alive = True

    window._check_mqtt_device_timeout()

    assert window.connection_panel.device_status_label.text() == "Offline (timeout)"
    assert window.state.link_alive is False

    window.close()
    app.processEvents()
