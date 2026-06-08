from __future__ import annotations

import argparse
from dataclasses import dataclass
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Sequence


@dataclass(frozen=True)
class LauncherPaths:
    repo_root: Path
    tool_dir: Path
    venv_dir: Path
    requirements_path: Path
    run_script: Path
    log_path: Path
    marker_path: Path

    @property
    def venv_python(self) -> Path:
        return self.venv_dir / "Scripts" / "python.exe"

    @property
    def venv_pythonw(self) -> Path:
        return self.venv_dir / "Scripts" / "pythonw.exe"


class LauncherError(RuntimeError):
    pass


def discover_paths(launch_path: Path | None = None) -> LauncherPaths:
    launch_path = (launch_path or Path(__file__)).resolve()
    tool_dir = launch_path.parent
    repo_root = tool_dir.parents[1]
    venv_dir = repo_root / ".venv"
    return LauncherPaths(
        repo_root=repo_root,
        tool_dir=tool_dir,
        venv_dir=venv_dir,
        requirements_path=tool_dir / "requirements.txt",
        run_script=tool_dir / "run.py",
        log_path=tool_dir / "motor_studio_launcher.log",
        marker_path=venv_dir / ".motor_studio_requirements.json",
    )


def requirements_fingerprint(requirements_path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(requirements_path.read_bytes())
    return digest.hexdigest()


def requirements_are_current(requirements_path: Path, marker_path: Path) -> bool:
    if not requirements_path.exists() or not marker_path.exists():
        return False

    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    return marker.get("requirements_hash") == requirements_fingerprint(requirements_path)


def write_install_marker(requirements_path: Path, marker_path: Path) -> None:
    marker_path.parent.mkdir(parents=True, exist_ok=True)
    marker = {
        "requirements_hash": requirements_fingerprint(requirements_path),
        "python": sys.version.split()[0],
    }
    marker_path.write_text(json.dumps(marker, indent=2), encoding="utf-8")


def append_log(log_path: Path, message: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log:
        log.write(message.rstrip() + "\n")


def run_checked(command: Sequence[str], paths: LauncherPaths, description: str, hidden: bool) -> None:
    append_log(paths.log_path, f"Running: {' '.join(command)}")
    if hidden:
        with paths.log_path.open("a", encoding="utf-8") as log:
            result = subprocess.run(
                list(command),
                cwd=paths.repo_root,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
    else:
        result = subprocess.run(list(command), cwd=paths.repo_root, check=False)

    if result.returncode != 0:
        raise LauncherError(f"{description} failed with exit code {result.returncode}")


def ensure_dependencies(paths: LauncherPaths, hidden: bool) -> None:
    if not paths.requirements_path.exists():
        raise LauncherError(f"Missing requirements file: {paths.requirements_path}")
    if not paths.run_script.exists():
        raise LauncherError(f"Missing Motor Studio entrypoint: {paths.run_script}")

    if not paths.venv_python.exists():
        run_checked(
            [sys.executable, "-m", "venv", str(paths.venv_dir)],
            paths,
            "Creating Python virtual environment",
            hidden,
        )

    if not paths.venv_python.exists():
        raise LauncherError(f"Virtual environment Python was not created: {paths.venv_python}")

    if not requirements_are_current(paths.requirements_path, paths.marker_path):
        run_checked(
            [str(paths.venv_python), "-m", "pip", "install", "-r", str(paths.requirements_path)],
            paths,
            "Installing Motor Studio dependencies",
            hidden,
        )
        write_install_marker(paths.requirements_path, paths.marker_path)


def build_launch_environment(paths: LauncherPaths, app_args: Sequence[str]) -> dict[str, str] | None:
    if "--smoke-test" not in app_args:
        return None

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["APPDATA"] = str(paths.repo_root / "build" / "appdata-launcher-smoke")
    return env


def launch_gui(paths: LauncherPaths, hidden: bool, app_args: Sequence[str] = ()) -> int:
    python_exe = paths.venv_pythonw if hidden and paths.venv_pythonw.exists() else paths.venv_python
    if not python_exe.exists():
        raise LauncherError(f"Missing Python executable: {python_exe}")

    command = [str(python_exe), str(paths.run_script), *app_args]
    env = build_launch_environment(paths, app_args)
    append_log(paths.log_path, f"Launching Motor Studio: {' '.join(command)}")

    if hidden:
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with paths.log_path.open("a", encoding="utf-8") as log:
            process = subprocess.Popen(
                command,
                cwd=paths.repo_root,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
                env=env,
            )
            if "--smoke-test" in app_args:
                return process.wait()

            time.sleep(0.5)
            if process.poll() not in (None, 0):
                raise LauncherError(f"Motor Studio exited during startup with code {process.returncode}")
        return 0

    return subprocess.call(command, cwd=paths.repo_root, env=env)


def show_hidden_error(message: str) -> None:
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, message, "Motor Studio", 0x10)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Launch Motor Studio with a local virtual environment.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--hidden", action="store_true", help="Launch GUI with no console window.")
    mode.add_argument("--console", action="store_true", help="Keep console output visible.")
    args, app_args = parser.parse_known_args(argv)
    args.app_args = app_args
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    hidden = bool(args.hidden and not args.console)
    paths = discover_paths()

    try:
        ensure_dependencies(paths, hidden=hidden)
        return launch_gui(paths, hidden=hidden, app_args=args.app_args)
    except Exception as exc:  # noqa: BLE001 - launcher boundary writes diagnostics for users.
        message = f"Motor Studio launcher failed: {exc}"
        append_log(paths.log_path, message)
        if hidden:
            show_hidden_error(f"{message}\n\nSee:\n{paths.log_path}")
        else:
            print(message)
            print(f"See: {paths.log_path}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
