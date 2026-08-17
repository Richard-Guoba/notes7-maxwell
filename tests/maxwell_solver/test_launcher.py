from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess


def test_launcher_uses_project_2d_environment(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(
        Path(__file__).resolve().parents[2] / "bin",
        project / "bin",
    )
    python = project / ".environments" / "maxwell-2d" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        "#!/bin/sh\n"
        "printf '{\"pythonpath\":\"%s\",\"arg1\":\"%s\","
        "\"arg2\":\"%s\",\"arg3\":\"%s\"}' "
        '"$PYTHONPATH" "$1" "$2" "$3"\n',
        encoding="utf-8",
    )
    python.chmod(0o755)
    notes_root = project / "notes" / "07_photon_modes_waveguides_and_loss"
    notes_root.mkdir(parents=True)

    completed = subprocess.run(
        [project / "bin" / "notes7-maxwell", "list-backends"],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "pythonpath": str(notes_root),
        "arg1": "-m",
        "arg2": "experiments.maxwell_solver.cli",
        "arg3": "list-backends",
    }


def test_launcher_reports_missing_environment(tmp_path: Path) -> None:
    project = tmp_path / "project"
    shutil.copytree(
        Path(__file__).resolve().parents[2] / "bin",
        project / "bin",
    )

    completed = subprocess.run(
        [project / "bin" / "notes7-maxwell", "list-backends"],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 127
    assert "2D environment Python is missing" in completed.stderr

