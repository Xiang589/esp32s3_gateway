from pathlib import Path
import pytest
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.broker_manager import BrokerManager


def unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def wait_for_port(host: str, port: int, timeout_s: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if BrokerManager.is_port_open(host, port, timeout=0.2):
            return True
        time.sleep(0.05)
    return False


def write_fake_broker(tmp_path: Path) -> None:
    broker_dir = tmp_path / "tools" / "mosquitto"
    broker_dir.mkdir(parents=True)
    script = broker_dir / "fake_broker.py"
    script.write_text(
        "\n".join(
            [
                "import argparse",
                "import socket",
                "import time",
                "",
                "parser = argparse.ArgumentParser()",
                "parser.add_argument('-p', type=int, default=1883)",
                "args = parser.parse_args()",
                "with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:",
                "    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)",
                "    server.bind(('127.0.0.1', args.p))",
                "    server.listen(1)",
                "    server.settimeout(0.2)",
                "    while True:",
                "        try:",
                "            conn, _ = server.accept()",
                "            conn.close()",
                "        except socket.timeout:",
                "            pass",
                "        time.sleep(0.01)",
            ]
        ),
        encoding="utf-8",
    )
    wrapper = broker_dir / "mosquitto.cmd"
    wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")


def write_exiting_broker(tmp_path: Path) -> None:
    broker_dir = tmp_path / "tools" / "mosquitto"
    broker_dir.mkdir(parents=True)
    script = broker_dir / "fake_broker.py"
    script.write_text(
        "\n".join(
            [
                "import sys",
                "print('fake broker startup failed', file=sys.stderr, flush=True)",
                "raise SystemExit(7)",
            ]
        ),
        encoding="utf-8",
    )
    wrapper = broker_dir / "mosquitto.cmd"
    wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")


def test_port_open_detects_listening_socket():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        assert BrokerManager.is_port_open("127.0.0.1", port, timeout=0.2) is True


def test_port_open_returns_false_for_unused_port():
    port = unused_port()

    assert BrokerManager.is_port_open("127.0.0.1", port, timeout=0.2) is False


def test_find_mosquitto_prefers_repo_tools_directory(tmp_path, monkeypatch):
    exe = tmp_path / "tools" / "mosquitto" / "mosquitto.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("PATH", "")

    manager = BrokerManager(tmp_path)

    assert manager.find_mosquitto() == exe


def test_find_mosquitto_accepts_local_cmd_wrapper(tmp_path, monkeypatch):
    wrapper = tmp_path / "tools" / "mosquitto" / "mosquitto.cmd"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("@echo off\r\n", encoding="utf-8")
    monkeypatch.setenv("PATH", "")

    manager = BrokerManager(tmp_path)

    assert manager.find_mosquitto() == wrapper


def test_find_mosquitto_accepts_program_files_install(tmp_path, monkeypatch):
    install_dir = tmp_path / "Program Files" / "mosquitto"
    exe = install_dir / "mosquitto.exe"
    install_dir.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "Program Files (x86)"))

    manager = BrokerManager(tmp_path)

    assert manager.find_mosquitto() == exe


def test_prepare_working_directory_uses_config_dir_and_creates_data(tmp_path):
    mosquitto = tmp_path / "Program Files" / "mosquitto" / "mosquitto.exe"
    config = tmp_path / "repo" / "tools" / "mosquitto" / "mosquitto.conf"
    config.parent.mkdir(parents=True)
    config.write_text("listener 1883 0.0.0.0\npersistence_location ./data/\n", encoding="utf-8")
    manager = BrokerManager(tmp_path / "repo")

    working_directory = manager.prepare_working_directory(mosquitto, config)

    assert working_directory == config.parent
    assert (config.parent / "data").is_dir()


def test_default_config_prefers_local_conf_then_example(tmp_path):
    manager = BrokerManager(tmp_path)
    config_dir = tmp_path / "tools" / "mosquitto"
    example = config_dir / "mosquitto.conf.example"
    config = config_dir / "mosquitto.conf"
    config_dir.mkdir(parents=True)

    assert manager.default_config_path() is None

    example.write_text("listener 1883 0.0.0.0\n", encoding="utf-8")
    assert manager.default_config_path() == example

    config.write_text("listener 1883 0.0.0.0\n", encoding="utf-8")
    assert manager.default_config_path() == config


def test_config_listener_ports_parse_listener_and_legacy_port_lines(tmp_path):
    config = tmp_path / "mosquitto.conf"
    config.write_text(
        "\n".join(
            [
                "# first lab listener",
                "listener 1883 0.0.0.0",
                "listener 8883",
                "port 1884",
                "listener not-a-port",
            ]
        ),
        encoding="utf-8",
    )

    assert BrokerManager.config_listener_ports(config) == {1883, 1884, 8883}


def test_start_rejects_config_that_does_not_listen_on_requested_port(tmp_path, monkeypatch):
    write_fake_broker(tmp_path)
    monkeypatch.setenv("PATH", "")
    config = tmp_path / "tools" / "mosquitto" / "mosquitto.conf.example"
    config.write_text("listener 1883 0.0.0.0\n", encoding="utf-8")
    manager = BrokerManager(tmp_path)

    with pytest.raises(RuntimeError) as exc_info:
        manager.start("127.0.0.1", 1884, config_path=config)

    assert "listens on 1883, but Motor Studio requested 1884" in str(exc_info.value)
    assert manager.process is None


def test_start_and_stop_launches_local_broker_process(tmp_path, monkeypatch):
    write_fake_broker(tmp_path)
    monkeypatch.setenv("PATH", "")
    port = unused_port()
    manager = BrokerManager(tmp_path)

    message = manager.start("127.0.0.1", port)

    try:
        assert message == f"Broker started at 127.0.0.1:{port}"
        assert wait_for_port("127.0.0.1", port) is True
    finally:
        stop_message = manager.stop()

    assert stop_message == "Broker process stopped"


def test_start_captures_broker_output_log(tmp_path, monkeypatch):
    write_fake_broker(tmp_path)
    monkeypatch.setenv("PATH", "")
    port = unused_port()
    manager = BrokerManager(tmp_path)

    manager.start("127.0.0.1", port)

    try:
        assert manager.output_log_path.exists()
        assert "Starting Mosquitto" in manager.output_log_path.read_text(encoding="utf-8")
    finally:
        manager.stop()


def test_start_failure_points_to_broker_output_log(tmp_path, monkeypatch):
    write_exiting_broker(tmp_path)
    monkeypatch.setenv("PATH", "")
    port = unused_port()
    manager = BrokerManager(tmp_path)

    with pytest.raises(RuntimeError) as exc_info:
        manager.start("127.0.0.1", port)

    assert str(manager.output_log_path) in str(exc_info.value)
    assert "fake broker startup failed" in manager.output_log_path.read_text(encoding="utf-8")
