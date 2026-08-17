from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import zipfile


def test_project_builds_wheel_with_maxwell_package(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[2]
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            str(project),
            "--no-deps",
            "--no-build-isolation",
            "--ignore-requires-python",
            "--wheel-dir",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    wheel = next(tmp_path.glob("notes7_maxwell-*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert "experiments/maxwell_solver/runner.py" in names
    entry_points = next(name for name in names if name.endswith("/entry_points.txt"))
    with zipfile.ZipFile(wheel) as archive:
        text = archive.read(entry_points).decode("utf-8")
    assert "notes7-maxwell = experiments.maxwell_solver.cli:main" in text
