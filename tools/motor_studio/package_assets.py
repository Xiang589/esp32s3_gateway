from __future__ import annotations

from pathlib import Path
import shutil


RUNTIME_ASSET_FILES = (
    Path("tools") / "mosquitto" / "mosquitto.conf.example",
    Path("tools") / "mosquitto" / "README.md",
)


def copy_runtime_assets(repo_root: Path, dist_app_dir: Path) -> list[Path]:
    copied: list[Path] = []
    for relative_path in RUNTIME_ASSET_FILES:
        source = repo_root / relative_path
        if not source.exists():
            continue
        destination = dist_app_dir / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append(destination)
    return copied


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    dist_app_dir = repo_root / "dist" / "MotorStudio"
    copied = copy_runtime_assets(repo_root, dist_app_dir)
    for path in copied:
        print(f"Copied {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
