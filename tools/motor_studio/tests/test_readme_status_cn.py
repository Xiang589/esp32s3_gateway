from pathlib import Path


def test_chinese_status_readme_has_acceptance_audit_table():
    repo_root = Path(__file__).resolve().parents[3]
    readme = (repo_root / "README_MQTT_STATUS_CN.md").read_text(encoding="utf-8")

    assert "## 逐项验收审计" in readme
    assert "双击打开上位机 GUI" in readme
    assert "启动或连接本机 MQTT Broker" in readme
    assert "ESP32 上电后连接 Wi-Fi 和 Broker" in readme
    assert "真实 ESP32 硬件" in readme
    assert "保持未完成" in readme
    assert "畸形 ACK" in readme
    assert "ACK payload" in readme
    assert "畸形 telemetry" in readme
    assert "payload device_id" in readme
    assert "GUI 也会忽略" in readme
    assert "无待确认命令的 ACK" in readme
    assert "ack_ok" in readme
    assert "ack_channel" in readme
    assert "ack_message" in readme
    assert "status_device_id_mismatch" in readme
    assert "telemetry_device_id_mismatch" in readme
    assert "131 passed" in readme
    assert "ESP32 MQTT 固件合约测试" in readme
    assert "telemetry QoS 0" in readme
    assert "LWT retain" in readme
    assert "短超时真实硬件验收尝试" in readme
    assert "ESP32 online status was not received" in readme
    assert "Only retained offline status was received before online" in readme
