from __future__ import annotations

import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from typing import Callable, IO


class BrokerManager:
    def __init__(self, repo_root: Path, log_callback: Callable[[str], None] | None = None) -> None:
        self.repo_root = repo_root
        self.log_callback = log_callback
        self.process: subprocess.Popen[bytes] | None = None
        self._output_log: IO[bytes] | None = None

    @property
    def output_log_path(self) -> Path:
        return self.repo_root / "tools" / "mosquitto" / "mosquitto_runtime.log"

    def default_config_path(self) -> Path | None:
        config_dir = self.repo_root / "tools" / "mosquitto"
        config_path = config_dir / "mosquitto.conf"
        example_path = config_dir / "mosquitto.conf.example"
        if config_path.exists():
            return config_path
        if example_path.exists():
            return example_path
        return None

    @staticmethod
    def is_port_open(host: str, port: int, timeout: float = 0.5) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    @staticmethod
    def config_listener_ports(config_path: Path) -> set[int]:
        ports: set[int] = set()
        try:
            lines = config_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return ports

        for line in lines:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2 or parts[0].lower() not in {"listener", "port"}:
                continue
            try:
                ports.add(int(parts[1]))
            except ValueError:
                continue
        return ports

    def _candidate_directories(self) -> tuple[Path, ...]:
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        return (
            self.repo_root / "tools" / "mosquitto",
            self.repo_root / "third_party" / "mosquitto",
            program_files / "mosquitto",
            program_files_x86 / "mosquitto",
        )

    def find_mosquitto(self) -> Path | None:
        for directory in self._candidate_directories():
            for executable in ("mosquitto.exe", "mosquitto.cmd", "mosquitto.bat"):
                candidate = directory / executable
                if candidate.exists():
                    return candidate

        path_candidate = shutil.which("mosquitto")
        if path_candidate:
            return Path(path_candidate)
        return None

    def prepare_working_directory(self, mosquitto: Path, config_path: Path | None) -> Path:
        if config_path is None or not config_path.exists():
            return mosquitto.parent

        working_directory = config_path.parent
        (working_directory / "data").mkdir(parents=True, exist_ok=True)
        return working_directory

    def start(self, host: str, port: int, config_path: Path | None = None) -> str:
        if self.is_port_open(host, port):
            return f"Broker already reachable at {host}:{port}"

        mosquitto = self.find_mosquitto()
        if mosquitto is None:
            raise RuntimeError(
                "mosquitto executable was not found in tools/mosquitto, third_party/mosquitto, PATH, "
                "or the default Program Files Mosquitto directory"
            )

        command = [str(mosquitto)]
        if config_path is not None and config_path.exists():
            listener_ports = self.config_listener_ports(config_path)
            if listener_ports and port not in listener_ports:
                ports_text = ", ".join(str(listener_port) for listener_port in sorted(listener_ports))
                raise RuntimeError(
                    f"{config_path} listens on {ports_text}, but Motor Studio requested {port}. "
                    "Update Broker port or edit the Mosquitto config listener."
                )
            command.extend(["-c", str(config_path)])
        else:
            command.extend(["-p", str(port)])

        working_directory = self.prepare_working_directory(mosquitto, config_path)
        self._close_output_log()
        self.output_log_path.parent.mkdir(parents=True, exist_ok=True)
        self._output_log = self.output_log_path.open("ab")
        self._output_log.write(
            f"\n--- Starting Mosquitto: {' '.join(command)} ---\n".encode("utf-8", errors="replace")
        )
        self._output_log.flush()

        creationflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        try:
            self.process = subprocess.Popen(
                command,
                cwd=working_directory,
                stdout=self._output_log,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
        except Exception:
            self._close_output_log()
            raise
        self._log(f"Started local Mosquitto process pid={self.process.pid}; output: {self.output_log_path}")

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if self.is_port_open(host, port):
                return f"Broker started at {host}:{port}"
            if self.process.poll() is not None:
                self._close_output_log()
                raise RuntimeError(f"Mosquitto exited with code {self.process.returncode}. See {self.output_log_path}")
            time.sleep(0.1)

        self._stop_process()
        raise RuntimeError(f"Mosquitto did not open {host}:{port} within 3 seconds. See {self.output_log_path}")

    def stop(self) -> str:
        if self.process is None:
            return "No broker process was started by Motor Studio"
        if self.process.poll() is not None:
            self._close_output_log()
            return f"Broker process already exited with code {self.process.returncode}"

        self._stop_process()
        return "Broker process stopped"

    def _stop_process(self) -> None:
        if self.process is None:
            self._close_output_log()
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3.0)
        self._close_output_log()

    def _close_output_log(self) -> None:
        if self._output_log is not None:
            self._output_log.close()
            self._output_log = None

    def _log(self, message: str) -> None:
        if self.log_callback is not None:
            self.log_callback(message)
