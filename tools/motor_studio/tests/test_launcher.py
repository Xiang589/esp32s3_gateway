from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from launch import (  # noqa: E402
    LauncherError,
    LauncherPaths,
    build_launch_environment,
    discover_paths,
    launch_gui,
    parse_args,
    requirements_are_current,
    requirements_fingerprint,
    write_install_marker,
)


def test_discover_paths_uses_repository_root_venv():
    launch_path = Path(__file__).resolve().parents[1] / "launch.py"

    paths = discover_paths(launch_path)

    assert paths.repo_root == Path(__file__).resolve().parents[3]
    assert paths.tool_dir == Path(__file__).resolve().parents[1]
    assert paths.venv_dir == paths.repo_root / ".venv"
    assert paths.requirements_path == paths.tool_dir / "requirements.txt"
    assert paths.run_script == paths.tool_dir / "run.py"
    assert paths.log_path == paths.tool_dir / "motor_studio_launcher.log"


def test_requirements_marker_detects_current_and_stale_files(tmp_path):
    requirements = tmp_path / "requirements.txt"
    marker = tmp_path / ".requirements.json"
    requirements.write_text("PySide6>=6.6\n", encoding="utf-8")

    assert not requirements_are_current(requirements, marker)

    write_install_marker(requirements, marker)
    assert requirements_are_current(requirements, marker)

    requirements.write_text("PySide6>=6.6\npyserial>=3.5\n", encoding="utf-8")
    assert not requirements_are_current(requirements, marker)


def test_requirements_marker_ignores_invalid_json(tmp_path):
    requirements = tmp_path / "requirements.txt"
    marker = tmp_path / ".requirements.json"
    requirements.write_text("pytest>=8.0\n", encoding="utf-8")
    marker.write_text("{not json", encoding="utf-8")

    assert not requirements_are_current(requirements, marker)


def test_requirements_fingerprint_changes_with_content(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("a\n", encoding="utf-8")
    first = requirements_fingerprint(requirements)
    requirements.write_text("b\n", encoding="utf-8")

    assert first != requirements_fingerprint(requirements)
    assert json.loads(json.dumps({"hash": first}))["hash"] == first


def test_parse_args_passes_unknown_arguments_to_motor_studio():
    args = parse_args(["--console", "--smoke-test", "--profile", "lab"])

    assert args.console is True
    assert args.hidden is False
    assert args.app_args == ["--smoke-test", "--profile", "lab"]


def test_smoke_test_uses_local_appdata():
    launch_path = Path(__file__).resolve().parents[1] / "launch.py"
    paths = discover_paths(launch_path)

    env = build_launch_environment(paths, ["--smoke-test"])

    assert env is not None
    assert env["QT_QPA_PLATFORM"] == "offscreen"
    assert env["APPDATA"] == str(paths.repo_root / "build" / "appdata-launcher-smoke")


def test_hidden_launch_reports_gui_process_that_exits_immediately(tmp_path, monkeypatch):
    scripts_dir = tmp_path / ".venv" / "Scripts"
    scripts_dir.mkdir(parents=True)
    python = scripts_dir / "python.exe"
    python.write_text("", encoding="utf-8")
    run_script = tmp_path / "tools" / "motor_studio" / "run.py"
    run_script.parent.mkdir(parents=True)
    run_script.write_text("", encoding="utf-8")
    paths = LauncherPaths(
        repo_root=tmp_path,
        tool_dir=run_script.parent,
        venv_dir=tmp_path / ".venv",
        requirements_path=run_script.parent / "requirements.txt",
        run_script=run_script,
        log_path=run_script.parent / "motor_studio_launcher.log",
        marker_path=tmp_path / ".venv" / ".motor_studio_requirements.json",
    )

    class ExitedProcess:
        returncode = 7

        def poll(self):
            return self.returncode

    monkeypatch.setattr("launch.subprocess.Popen", lambda *args, **kwargs: ExitedProcess())

    try:
        launch_gui(paths, hidden=True)
    except LauncherError as exc:
        assert "exited during startup with code 7" in str(exc)
    else:
        raise AssertionError("hidden launcher did not report early GUI process exit")
