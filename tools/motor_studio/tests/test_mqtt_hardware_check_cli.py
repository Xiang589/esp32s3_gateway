import importlib.util
import json
from pathlib import Path
from datetime import datetime


def load_cli_module():
    script_path = Path(__file__).resolve().parents[1] / "mqtt_hardware_check.py"
    spec = importlib.util.spec_from_file_location("mqtt_hardware_check_cli", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_hardware_check_cli_accepts_log_file_argument():
    cli = load_cli_module()

    args = cli.parse_args(["--log-file", "build\\mqtt-hardware-acceptance.log"])

    assert args.log_file == "build\\mqtt-hardware-acceptance.log"


def test_hardware_check_cli_accepts_summary_json_argument():
    cli = load_cli_module()

    args = cli.parse_args(["--summary-json", "build\\mqtt-hardware-acceptance.json"])

    assert args.summary_json == "build\\mqtt-hardware-acceptance.json"


def test_hardware_check_cli_no_wait_offline_overrides_wait_offline():
    cli = load_cli_module()

    args = cli.parse_args(["--wait-offline", "--no-wait-offline"])

    assert args.wait_offline is False


def test_hardware_check_cli_log_callback_prints_and_appends(tmp_path, capsys):
    cli = load_cli_module()
    log_file = tmp_path / "acceptance.log"

    log = cli.build_log_callback(log_file)
    log("hello acceptance")

    assert "hello acceptance" in capsys.readouterr().out
    assert log_file.read_text(encoding="utf-8").strip() == "hello acceptance"


def test_hardware_check_cli_writes_summary_json(tmp_path):
    cli = load_cli_module()
    summary_path = tmp_path / "nested" / "acceptance.json"
    result = cli.HardwareCheckResult(
        mqtt_connected=True,
        online_seen=True,
        telemetry_seen=True,
        ack_seen=True,
        telemetry_after_command_seen=True,
        offline_seen=True,
        ack_channel=3,
        ack_ok=True,
        ack_message="channel switched",
        telemetry_channel=0,
        telemetry_after_command_channel=3,
    )

    cli.write_summary_json(summary_path, result, require_offline=True)

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert payload["passed"] is True
    assert payload["require_offline"] is True
    assert payload["mqtt_connected"] is True
    assert payload["online_seen"] is True
    assert payload["telemetry_seen"] is True
    assert payload["ack_seen"] is True
    assert payload["telemetry_after_command_seen"] is True
    assert payload["offline_seen"] is True
    assert payload["ack_channel"] == 3
    assert payload["ack_ok"] is True
    assert payload["ack_message"] == "channel switched"
    assert payload["telemetry_channel"] == 0
    assert payload["telemetry_after_command_channel"] == 3
    assert "mqtt_connected=yes" in payload["summary"]


def test_hardware_check_cli_writes_failed_summary_json_on_exception(tmp_path, monkeypatch):
    cli = load_cli_module()
    summary_path = tmp_path / "failed" / "acceptance.json"

    def fail_check(*args, **kwargs):
        raise RuntimeError("ESP32 online status was not received")

    monkeypatch.setattr(cli, "run_hardware_check", fail_check)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "mqtt_hardware_check.py",
            "--summary-json",
            str(summary_path),
            "--wait-offline",
        ],
    )

    exit_code = cli.main()

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert exit_code == 1
    assert payload["passed"] is False
    assert payload["require_offline"] is True
    assert payload["mqtt_connected"] is False
    assert payload["online_seen"] is False
    assert payload["error"] == "ESP32 online status was not received"
    assert payload["run"]["host"] == "127.0.0.1"
    assert payload["run"]["port"] == 1883
    assert payload["run"]["device_id"] == "esp32_001"
    assert payload["run"]["channel"] == 3
    assert payload["run"]["timeout_s"] == 30.0


def test_hardware_check_cli_failed_summary_json_keeps_partial_result(tmp_path, monkeypatch):
    cli = load_cli_module()
    summary_path = tmp_path / "failed" / "partial.json"
    partial = cli.HardwareCheckResult(mqtt_connected=True, offline_seen=True)

    def fail_check(*args, **kwargs):
        raise cli.HardwareCheckError("ESP32 online status was not received", partial)

    monkeypatch.setattr(cli, "run_hardware_check", fail_check)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "mqtt_hardware_check.py",
            "--summary-json",
            str(summary_path),
        ],
    )

    exit_code = cli.main()

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert exit_code == 1
    assert payload["passed"] is False
    assert payload["mqtt_connected"] is True
    assert payload["offline_seen"] is True
    assert payload["online_seen"] is False
    assert payload["error"] == "ESP32 online status was not received"


def test_hardware_check_cli_failed_summary_json_explains_retained_offline(tmp_path, monkeypatch):
    cli = load_cli_module()
    summary_path = tmp_path / "failed" / "retained-offline.json"
    partial = cli.HardwareCheckResult(mqtt_connected=True, offline_seen=True)

    def fail_check(*args, **kwargs):
        raise cli.HardwareCheckError("ESP32 online status was not received", partial)

    monkeypatch.setattr(cli, "run_hardware_check", fail_check)
    monkeypatch.setattr(cli, "list_lan_ipv4_addresses", lambda: ["192.168.1.45"], raising=False)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "mqtt_hardware_check.py",
            "--summary-json",
            str(summary_path),
        ],
    )

    exit_code = cli.main()

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert exit_code == 1
    assert payload["diagnostics"] == [
        "Only retained offline status was received before online; the ESP32 may be powered off, disconnected, or still using an old broker host.",
        "Motor Studio should use broker host 127.0.0.1, but ESP32 firmware must use the PC LAN IPv4 address: 192.168.1.45.",
    ]


def test_hardware_check_cli_diagnostics_explain_malformed_current_ack():
    cli = load_cli_module()
    args = cli.parse_args([])
    partial = cli.HardwareCheckResult(
        channel_cmd_id="cmd_current",
        channel_command_published=True,
        mqtt_connected=True,
        online_seen=True,
        telemetry_seen=True,
        ack_cmd_id="cmd_current",
        ack_channel=None,
        ack_ok=False,
        ack_message="invalid channel command",
    )

    diagnostics = cli.build_failure_diagnostics(partial, args)

    assert diagnostics == [
        "An ACK was received for this command, but ok/channel did not match the expected command result: "
        "ack_ok=False, ack_channel=None, ack_message=invalid channel command."
    ]


def test_hardware_check_cli_diagnostics_explain_device_id_mismatch():
    cli = load_cli_module()
    args = cli.parse_args(["--device-id", "esp32_001"])
    partial = cli.HardwareCheckResult(
        mqtt_connected=True,
        status_device_id_mismatch="esp32_other",
        telemetry_device_id_mismatch="esp32_lab",
    )

    diagnostics = cli.build_failure_diagnostics(partial, args)

    assert (
        "Unexpected MQTT payload device_id values were received: "
        "status=esp32_other, telemetry=esp32_lab. "
        "Expected device_id=esp32_001; check ESP32 MQTT device_id configuration and retained broker messages."
    ) in diagnostics


def test_hardware_check_cli_summary_json_includes_run_context(tmp_path, monkeypatch):
    cli = load_cli_module()
    summary_path = tmp_path / "context" / "acceptance.json"

    def successful_check(
        repo_root,
        host,
        port,
        device_id,
        channel,
        timeout_s,
        wait_offline,
        stop_started_broker,
        on_log,
    ):
        del repo_root, on_log
        assert host == "10.0.0.5"
        assert port == 1884
        assert device_id == "esp32_lab"
        assert channel == 7
        assert timeout_s == 12.5
        assert wait_offline is True
        assert stop_started_broker is True
        return cli.HardwareCheckResult(
            channel_cmd_id="cmd_current",
            channel_command_published=True,
            mqtt_connected=True,
            online_seen=True,
            telemetry_seen=True,
            ack_seen=True,
            telemetry_after_command_seen=True,
            offline_seen=True,
            ack_channel=7,
            ack_cmd_id="cmd_current",
            telemetry_channel=0,
            telemetry_after_command_channel=7,
        )

    monkeypatch.setattr(cli, "run_hardware_check", successful_check)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "mqtt_hardware_check.py",
            "--host",
            "10.0.0.5",
            "--port",
            "1884",
            "--device-id",
            "esp32_lab",
            "--channel",
            "7",
            "--timeout",
            "12.5",
            "--wait-offline",
            "--stop-started-broker",
            "--summary-json",
            str(summary_path),
        ],
    )

    exit_code = cli.main()

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert payload["run"]["host"] == "10.0.0.5"
    assert payload["run"]["port"] == 1884
    assert payload["run"]["device_id"] == "esp32_lab"
    assert payload["run"]["channel"] == 7
    assert payload["run"]["timeout_s"] == 12.5
    assert payload["run"]["wait_offline"] is True
    assert payload["run"]["stop_started_broker"] is True
    assert payload["run"]["channel_cmd_id"] == "cmd_current"
    assert payload["channel_command_published"] is True
    assert payload["ack_cmd_id"] == "cmd_current"


def test_hardware_check_cli_summary_json_includes_timing_metadata(tmp_path, monkeypatch):
    cli = load_cli_module()
    summary_path = tmp_path / "timing" / "acceptance.json"

    def successful_check(*args, **kwargs):
        return cli.HardwareCheckResult(
            mqtt_connected=True,
            online_seen=True,
            telemetry_seen=True,
            ack_seen=True,
            telemetry_after_command_seen=True,
        )

    monkeypatch.setattr(cli, "run_hardware_check", successful_check)
    monkeypatch.setattr(
        cli.sys,
        "argv",
        [
            "mqtt_hardware_check.py",
            "--summary-json",
            str(summary_path),
        ],
    )

    exit_code = cli.main()

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    started_at = datetime.fromisoformat(payload["run"]["started_at_utc"])
    finished_at = datetime.fromisoformat(payload["run"]["finished_at_utc"])
    assert exit_code == 0
    assert started_at.tzinfo is not None
    assert finished_at.tzinfo is not None
    assert finished_at >= started_at
    assert payload["run"]["duration_s"] >= 0
