from pathlib import Path


def test_setup_check_script_explains_gui_and_esp32_broker_hosts():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert "Motor Studio broker host: 127.0.0.1" in script
    assert "ESP32 broker host: use one of the LAN IPv4 addresses above" in script


def test_setup_check_script_points_to_mosquitto_install_locations():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert "https://mosquitto.org/download/" in script
    assert "tools\\mosquitto\\mosquitto.exe" in script
    assert "third_party\\mosquitto\\mosquitto.exe" in script


def test_setup_check_script_checks_windows_firewall_rule_for_esp32_clients():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert "ESP32 Gateway MQTT 1883" in script
    assert "netsh advfirewall firewall show rule" in script
    assert "netsh advfirewall firewall add rule" in script


def test_setup_check_script_lists_serial_ports_for_esp32_flash_monitor():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert "serial.tools.list_ports" in script
    assert "Espressif native USB" in script
    assert "CH340 USB serial" in script


def test_setup_check_script_uses_delayed_expansion_for_x86_program_files_path():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert "setlocal EnableDelayedExpansion" in script
    assert "!PF86!\\mosquitto\\mosquitto.exe" in script


def test_setup_check_script_accepts_no_pause_in_any_argument_position():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Check-MQTT-Setup.cmd").read_text(encoding="utf-8")

    assert ":parse_args" in script
    assert "if \"%~1\"==\"\" goto after_parse_args" in script
    assert "shift" in script
