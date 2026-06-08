from pathlib import Path


def test_mqtt_acceptance_cmd_ensures_dependencies_before_running_check():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert "MotorStudio-Debug.cmd --smoke-test --no-pause" in script
    assert ".venv\\Scripts\\python.exe" in script
    assert "tools\\motor_studio\\mqtt_hardware_check.py" in script


def test_mqtt_acceptance_cmd_defaults_to_full_local_hardware_check():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert "--host 127.0.0.1" in script
    assert "--port 1883" in script
    assert "--device-id esp32_001" in script
    assert "--channel 3" in script
    assert "--wait-offline" in script
    assert "--log-file build\\mqtt-hardware-acceptance.log" in script
    assert "--summary-json build\\mqtt-hardware-acceptance.json" in script


def test_mqtt_acceptance_cmd_accepts_no_pause_and_custom_arguments():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert "setlocal EnableDelayedExpansion" in script
    assert 'if /I "%~1"=="--no-pause"' in script
    assert "set HAS_ARGS=1" in script
    assert "set USER_ARGS=!USER_ARGS! \"%~1\"" in script


def test_mqtt_acceptance_cmd_appends_custom_arguments_after_default_arguments():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert 'set "DEFAULT_ARGS=--host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --wait-offline --log-file build\\mqtt-hardware-acceptance.log --summary-json build\\mqtt-hardware-acceptance.json"' in script
    assert 'set "RUN_ARGS=!DEFAULT_ARGS! !USER_ARGS!"' in script
    assert "mqtt_hardware_check.py !RUN_ARGS!" in script


def test_mqtt_acceptance_cmd_can_skip_default_offline_check_with_custom_argument():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert "--wait-offline" in script
    assert 'set "RUN_ARGS=!DEFAULT_ARGS! !USER_ARGS!"' in script
    assert "no-wait-offline" not in script


def test_mqtt_acceptance_cmd_does_not_label_help_as_passed_acceptance():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Run-ESP32-MQTT-Acceptance.cmd").read_text(encoding="utf-8")

    assert 'if /I "%~1"=="--help" set "SHOW_HELP=1"' in script
    assert 'if /I "%~1"=="-h" set "SHOW_HELP=1"' in script
    assert 'if "%SHOW_HELP%"=="1" exit /b 0' in script
