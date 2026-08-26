from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_launcher_uses_only_the_project_maxwell_2d_environment(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "bin").mkdir(parents=True)
    (project / ".environments" / "maxwell-2d" / "bin").mkdir(parents=True)
    launcher = project / "bin" / "notes7-modes"
    shutil.copy2(PROJECT_ROOT / "bin" / "notes7-modes", launcher)
    fake_python = project / ".environments" / "maxwell-2d" / "bin" / "python"
    fake_python.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "print(json.dumps({'argv': sys.argv, 'pythonpath': os.environ.get('PYTHONPATH'), 'nousersite': os.environ.get('PYTHONNOUSERSITE')}))\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    completed = subprocess.run(
        [launcher, "capabilities"], text=True, capture_output=True, check=True
    )
    record = json.loads(completed.stdout)

    assert record["argv"][1:] == ["-m", "experiments.maxwell_modes", "capabilities"]
    assert record["pythonpath"] == str(project / "notes" / "07_photon_modes_waveguides_and_loss")
    assert record["nousersite"] == "1"
