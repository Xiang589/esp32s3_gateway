from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

PROJECT_DIR = Path(__file__).resolve().parent
REPO_ROOT = PROJECT_DIR.parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from motor_studio.mqtt_hardware_check import HardwareCheckError, HardwareCheckResult, run_hardware_check
from motor_studio.network_info import format_lan_ipv4_summary, list_lan_ipv4_addresses


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a real ESP32 MQTT hardware acceptance check.")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host used by the PC client.")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port.")
    parser.add_argument("--device-id", default="esp32_001", help="MQTT device_id.")
    parser.add_argument("--channel", type=int, default=3, help="Channel command value to test.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Timeout in seconds for each check step.")
    parser.add_argument("--log-file", default="", help="Optional file to append acceptance output to.")
    parser.add_argument("--summary-json", default="", help="Optional JSON file to write acceptance summary to.")
    parser.add_argument(
        "--wait-offline",
        action="store_true",
        help="After ack and telemetry pass, wait for ESP32 offline status. Power off or disconnect ESP32 when prompted.",
    )
    parser.add_argument(
        "--no-wait-offline",
        dest="wait_offline",
        action="store_false",
        help="Skip the final offline/LWT check. Useful when overriding the root acceptance command defaults.",
    )
    parser.add_argument(
        "--stop-started-broker",
        action="store_true",
        help="Stop Mosquitto if this check started it.",
    )
    return parser.parse_args(argv)


def build_log_callback(log_file: Path | str | None):
    log_path = Path(log_file) if log_file else None

    def log(message: str) -> None:
        print(message)
        if log_path is None:
            return
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as output:
            output.write(message.rstrip() + "\n")

    return log


def result_to_summary_dict(
    result: HardwareCheckResult,
    require_offline: bool,
    error: str | None = None,
    run_context: dict[str, object] | None = None,
    diagnostics: list[str] | None = None,
) -> dict[str, object]:
    payload = asdict(result)
    payload["require_offline"] = require_offline
    payload["passed"] = result.passed(require_offline=require_offline)
    payload["summary"] = result.summary()
    if run_context is not None:
        payload["run"] = run_context
    if error is not None:
        payload["error"] = error
    if diagnostics:
        payload["diagnostics"] = diagnostics
    return payload


def write_summary_json(
    summary_json: Path | str,
    result: HardwareCheckResult,
    require_offline: bool,
    error: str | None = None,
    run_context: dict[str, object] | None = None,
    diagnostics: list[str] | None = None,
) -> None:
    summary_path = Path(summary_json)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    payload = result_to_summary_dict(
        result,
        require_offline,
        error=error,
        run_context=run_context,
        diagnostics=diagnostics,
    )
    summary_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_run_context(args: argparse.Namespace) -> dict[str, object]:
    return {
        "host": args.host,
        "port": args.port,
        "device_id": args.device_id,
        "channel": args.channel,
        "timeout_s": args.timeout,
        "wait_offline": bool(args.wait_offline),
        "stop_started_broker": bool(args.stop_started_broker),
    }


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def finish_run_context(
    run_context: dict[str, object],
    started_monotonic: float,
    result: HardwareCheckResult | None = None,
) -> dict[str, object]:
    if result is not None and result.channel_cmd_id:
        run_context["channel_cmd_id"] = result.channel_cmd_id
    run_context["finished_at_utc"] = utc_timestamp()
    run_context["duration_s"] = round(max(0.0, time.monotonic() - started_monotonic), 3)
    return run_context


def build_failure_diagnostics(result: HardwareCheckResult, args: argparse.Namespace) -> list[str]:
    diagnostics: list[str] = []
    if result.mqtt_connected and result.offline_seen and not result.online_seen:
        diagnostics.append(
            "Only retained offline status was received before online; the ESP32 may be powered off, disconnected, or still using an old broker host."
        )
    if (
        result.channel_command_published
        and result.channel_cmd_id
        and result.ack_cmd_id == result.channel_cmd_id
        and not result.ack_seen
    ):
        diagnostics.append(
            "An ACK was received for this command, but ok/channel did not match the expected command result: "
            f"ack_ok={result.ack_ok}, ack_channel={result.ack_channel}, "
            f"ack_message={result.ack_message or '<empty>'}."
        )
    if result.status_device_id_mismatch or result.telemetry_device_id_mismatch:
        diagnostics.append(
            "Unexpected MQTT payload device_id values were received: "
            f"status={result.status_device_id_mismatch or '<none>'}, "
            f"telemetry={result.telemetry_device_id_mismatch or '<none>'}. "
            f"Expected device_id={args.device_id}; check ESP32 MQTT device_id configuration and retained broker messages."
        )
    if not result.online_seen:
        lan_summary = format_lan_ipv4_summary(list_lan_ipv4_addresses())
        diagnostics.append(
            f"Motor Studio should use broker host {args.host}, but ESP32 firmware must use the PC LAN IPv4 address: {lan_summary}."
        )
    return diagnostics


def main() -> int:
    args = parse_args()
    log = build_log_callback(args.log_file)
    run_context = build_run_context(args)
    run_context["started_at_utc"] = utc_timestamp()
    started_monotonic = time.monotonic()
    try:
        result = run_hardware_check(
            REPO_ROOT,
            host=args.host,
            port=args.port,
            device_id=args.device_id,
            channel=args.channel,
            timeout_s=args.timeout,
            wait_offline=args.wait_offline,
            stop_started_broker=args.stop_started_broker,
            on_log=log,
        )
    except Exception as exc:  # noqa: BLE001 - command boundary reports validation failures.
        log(f"ESP32 MQTT hardware check failed: {exc}")
        if args.summary_json:
            failed_result = exc.result if isinstance(exc, HardwareCheckError) else HardwareCheckResult()
            finish_run_context(run_context, started_monotonic, result=failed_result)
            diagnostics = build_failure_diagnostics(failed_result, args)
            write_summary_json(
                args.summary_json,
                failed_result,
                require_offline=bool(args.wait_offline),
                error=str(exc),
                run_context=run_context,
                diagnostics=diagnostics,
            )
            for diagnostic in diagnostics:
                log(f"Diagnostic: {diagnostic}")
            log(f"Wrote ESP32 MQTT hardware summary JSON: {args.summary_json}")
        return 1

    require_offline = bool(args.wait_offline)
    if args.summary_json:
        finish_run_context(run_context, started_monotonic, result=result)
        write_summary_json(args.summary_json, result, require_offline=require_offline, run_context=run_context)
        log(f"Wrote ESP32 MQTT hardware summary JSON: {args.summary_json}")

    if not result.passed(require_offline=require_offline):
        log(f"ESP32 MQTT hardware check incomplete: {result.summary()}")
        return 1

    log(f"ESP32 MQTT hardware check passed: {result.summary()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
