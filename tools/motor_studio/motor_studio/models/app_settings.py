from dataclasses import dataclass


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
