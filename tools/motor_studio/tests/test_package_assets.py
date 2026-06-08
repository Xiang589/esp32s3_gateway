from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from package_assets import copy_runtime_assets


def test_copy_runtime_assets_includes_mosquitto_config_without_local_outputs(tmp_path):
    repo_root = tmp_path / "repo"
    source_dir = repo_root / "tools" / "mosquitto"
    source_dir.mkdir(parents=True)
    (source_dir / "mosquitto.conf.example").write_text("listener 1883 0.0.0.0\n", encoding="utf-8")
    (source_dir / "README.md").write_text("# Local Mosquitto\n", encoding="utf-8")
    (source_dir / "data").mkdir()
    (source_dir / "data" / "mosquitto.db").write_text("local broker state", encoding="utf-8")
    (source_dir / "mosquitto_runtime.log").write_text("local log", encoding="utf-8")
    dist_app_dir = tmp_path / "dist" / "MotorStudio"

    copied = copy_runtime_assets(repo_root, dist_app_dir)

    assert dist_app_dir / "tools" / "mosquitto" / "mosquitto.conf.example" in copied
    assert dist_app_dir / "tools" / "mosquitto" / "README.md" in copied
    assert (dist_app_dir / "tools" / "mosquitto" / "mosquitto.conf.example").read_text(encoding="utf-8") == (
        "listener 1883 0.0.0.0\n"
    )
    assert not (dist_app_dir / "tools" / "mosquitto" / "data").exists()
    assert not (dist_app_dir / "tools" / "mosquitto" / "mosquitto_runtime.log").exists()


def test_package_script_copies_runtime_assets():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Package-MotorStudio.cmd").read_text(encoding="utf-8")

    assert "tools\\motor_studio\\package_assets.py" in script


def test_package_script_accepts_no_pause_in_any_argument_position():
    repo_root = Path(__file__).resolve().parents[3]
    script = (repo_root / "Package-MotorStudio.cmd").read_text(encoding="utf-8")

    assert ":parse_args" in script
    assert "if \"%~1\"==\"\" goto after_parse_args" in script
    assert "shift" in script
