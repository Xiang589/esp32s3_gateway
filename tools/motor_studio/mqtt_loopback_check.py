from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
REPO_ROOT = PROJECT_DIR.parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from motor_studio.mqtt_loopback import run_loopback_check


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a Mosquitto + MQTT GUI contract loopback check.")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host.")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port.")
    parser.add_argument("--device-id", default="esp32_001", help="MQTT device_id.")
    parser.add_argument("--channel", type=int, default=3, help="Channel command value to test.")
    parser.add_argument("--timeout", type=float, default=8.0, help="Timeout in seconds for each check step.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = run_loopback_check(
            REPO_ROOT,
            host=args.host,
            port=args.port,
            device_id=args.device_id,
            channel=args.channel,
            timeout_s=args.timeout,
            on_log=print,
        )
    except Exception as exc:  # noqa: BLE001 - command boundary reports validation failures.
        print(f"MQTT loopback check failed: {exc}")
        print("Install Mosquitto or place mosquitto.exe/cmd/bat under tools/mosquitto, then retry.")
        return 1

    print(f"MQTT loopback check passed: {result.summary()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
