from dataclasses import asdict, dataclass, fields
import json
import os
from pathlib import Path


@dataclass
class AppSettings:
    max_duty: int = 10000
    min_rpm: int = -3000
    max_rpm: int = 3000
    min_position: int = -360000
    max_position: int = 360000
    apply_rate_hz: float = 20.0
    status_query_hz: float = 10.0
    default_host: str = "192.168.4.1"
    default_port: int = 3333
    default_baudrate: int = 115200
    broker_host: str = "127.0.0.1"
    broker_port: int = 1883
    device_id: str = "esp32_001"
    close_started_broker_on_exit: bool = True
    default_transport: str = "MQTT"
    broker_status_refresh_ms: int = 2000
    mqtt_device_timeout_s: float = 10.0

    @staticmethod
    def default_config_path() -> Path:
        app_data = os.environ.get("APPDATA")
        if app_data:
            return Path(app_data) / "ESP32Gateway" / "motor_studio_settings.json"
        return Path.home() / ".esp32_gateway" / "motor_studio_settings.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "AppSettings":
        settings_path = path or cls.default_config_path()
        if not settings_path.exists():
            return cls()

        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()

        defaults = cls()
        values = asdict(defaults)
        for field in fields(cls):
            if field.name not in data:
                continue
            value = data[field.name]
            default_value = getattr(defaults, field.name)
            if _matches_default_type(value, default_value) and _is_valid_setting_value(field.name, value):
                values[field.name] = value
        return cls(**values)

    def save(self, path: Path | None = None) -> None:
        settings_path = path or self.default_config_path()
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


def _matches_default_type(value, default_value) -> bool:
    if isinstance(default_value, bool):
        return isinstance(value, bool)
    if isinstance(default_value, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default_value, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default_value, str):
        return isinstance(value, str)
    return isinstance(value, type(default_value))


def _is_valid_setting_value(name: str, value) -> bool:
    if name in {"default_host", "broker_host", "device_id"}:
        return bool(value.strip())
    if name in {"default_port", "broker_port"}:
        return 1 <= value <= 65535
    if name == "default_baudrate":
        return 9600 <= value <= 3000000
    if name in {"apply_rate_hz", "status_query_hz", "mqtt_device_timeout_s"}:
        return value > 0
    if name == "broker_status_refresh_ms":
        return value > 0
    if name == "default_transport":
        return value in {"MQTT", "Mock", "TCP", "WebSocket", "Serial direct"}
    return True
