from pathlib import Path


def test_root_readme_lists_current_mqtt_artifacts_and_hardware_gap():
    repo_root = Path(__file__).resolve().parents[3]
    readme = (repo_root / "README.md").read_text(encoding="utf-8")

    assert "components/mqtt_manager/" in readme
    assert "tools/motor_studio/" in readme
    assert "tools/mosquitto/" in readme
    assert "MotorStudio.vbs" in readme
    assert "Run-ESP32-MQTT-Acceptance.cmd" in readme
    assert "## 当前未完成的 MQTT 验收" in readme
    assert "真实 ESP32 硬件" in readme
