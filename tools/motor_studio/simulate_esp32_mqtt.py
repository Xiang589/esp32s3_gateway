from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from motor_studio.mqtt_simulator import MqttDeviceSimulator, SimulatorConfig


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulate an ESP32 Gateway MQTT client.")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host.")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port.")
    parser.add_argument("--device-id", default="esp32_001", help="MQTT device_id.")
    parser.add_argument("--ip", default="192.168.1.123", help="Simulated ESP32 IP address.")
    parser.add_argument("--period", type=float, default=2.0, help="Telemetry publish period in seconds.")
    parser.add_argument("--rssi", type=int, default=-48, help="Simulated RSSI.")
    parser.add_argument("--channel", type=int, default=0, help="Initial channel.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    simulator = MqttDeviceSimulator(
        SimulatorConfig(
            host=args.host,
            port=args.port,
            device_id=args.device_id,
            ip=args.ip,
            telemetry_period_s=args.period,
            rssi=args.rssi,
            channel=args.channel,
        ),
        on_log=print,
    )
    try:
        simulator.run_forever()
    except KeyboardInterrupt:
        simulator.stop()
        print("Simulator stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
