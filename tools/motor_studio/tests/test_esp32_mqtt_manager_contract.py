from pathlib import Path


def mqtt_manager_source() -> str:
    repo_root = Path(__file__).resolve().parents[3]
    return (repo_root / "components" / "mqtt_manager" / "mqtt_manager.c").read_text(encoding="utf-8")


def test_mqtt_manager_builds_gateway_topic_contract():
    source = mqtt_manager_source()

    assert '"gateway/%s/%s"' in source
    assert 'build_topic(s_status_topic, sizeof(s_status_topic), "status")' in source
    assert 'build_topic(s_telemetry_topic, sizeof(s_telemetry_topic), "telemetry")' in source
    assert 'build_topic(s_channel_set_topic, sizeof(s_channel_set_topic), "cmd/channel/set")' in source
    assert 'build_topic(s_reboot_topic, sizeof(s_reboot_topic), "cmd/reboot")' in source
    assert 'build_topic(s_ack_topic, sizeof(s_ack_topic), "cmd/ack")' in source


def test_mqtt_manager_uses_required_qos_and_retain_contracts():
    source = mqtt_manager_source()

    assert "return publish_json(s_status_topic, root, 1, 1);" in source
    assert "return publish_json(s_telemetry_topic, root, 0, 0);" in source
    assert "return publish_json(s_ack_topic, root, 1, 0);" in source


def test_mqtt_manager_configures_lwt_and_command_subscriptions():
    source = mqtt_manager_source()

    assert ".session.last_will.topic = s_status_topic" in source
    assert ".session.last_will.msg = s_lwt_payload" in source
    assert ".session.last_will.qos = 1" in source
    assert ".session.last_will.retain = 1" in source
    assert "esp_mqtt_client_subscribe(s_client, s_channel_set_topic, 1)" in source
    assert "esp_mqtt_client_subscribe(s_client, s_reboot_topic, 1)" in source


def test_invalid_channel_ack_preserves_command_id_for_traceability():
    source = mqtt_manager_source()

    assert "const char *cmd_id_text" in source
    assert 'publish_ack(cmd_id_text, false, "invalid channel command")' in source
