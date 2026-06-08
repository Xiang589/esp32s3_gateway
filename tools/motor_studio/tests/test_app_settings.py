from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.models.app_settings import AppSettings


def test_load_missing_settings_returns_defaults(tmp_path):
    settings = AppSettings.load(tmp_path / "missing.json")

    assert settings.broker_host == "127.0.0.1"
    assert settings.broker_port == 1883
    assert settings.device_id == "esp32_001"
    assert settings.broker_status_refresh_ms == 2000
    assert settings.mqtt_device_timeout_s == 10.0


def test_settings_round_trip_persists_mqtt_fields(tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings(
        broker_host="10.0.0.5",
        broker_port=1884,
        device_id="esp32_lab",
        close_started_broker_on_exit=False,
        mqtt_device_timeout_s=12.5,
    )

    settings.save(path)
    loaded = AppSettings.load(path)

    assert loaded.broker_host == "10.0.0.5"
    assert loaded.broker_port == 1884
    assert loaded.device_id == "esp32_lab"
    assert loaded.close_started_broker_on_exit is False
    assert loaded.mqtt_device_timeout_s == 12.5


def test_load_invalid_setting_types_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        """
        {
          "broker_host": 123,
          "broker_port": "not-a-port",
          "device_id": ["esp32_001"],
          "close_started_broker_on_exit": "yes",
          "mqtt_device_timeout_s": "slow"
        }
        """,
        encoding="utf-8",
    )

    loaded = AppSettings.load(path)

    assert loaded.broker_host == "127.0.0.1"
    assert loaded.broker_port == 1883
    assert loaded.device_id == "esp32_001"
    assert loaded.close_started_broker_on_exit is True
    assert loaded.mqtt_device_timeout_s == 10.0


def test_load_out_of_range_setting_values_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        """
        {
          "default_host": "",
          "default_port": 70000,
          "default_baudrate": 100,
          "broker_host": "",
          "broker_port": 0,
          "device_id": "",
          "default_transport": "Bluetooth",
          "broker_status_refresh_ms": 0,
          "mqtt_device_timeout_s": 0
        }
        """,
        encoding="utf-8",
    )

    loaded = AppSettings.load(path)

    assert loaded.default_host == "192.168.4.1"
    assert loaded.default_port == 3333
    assert loaded.default_baudrate == 115200
    assert loaded.broker_host == "127.0.0.1"
    assert loaded.broker_port == 1883
    assert loaded.device_id == "esp32_001"
    assert loaded.default_transport == "MQTT"
    assert loaded.broker_status_refresh_ms == 2000
    assert loaded.mqtt_device_timeout_s == 10.0
