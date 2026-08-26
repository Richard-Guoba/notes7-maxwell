from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = PROJECT_ROOT / "bin" / "notes7-device"


def test_launcher_reports_isolated_meep_profile():
    if not LAUNCHER.is_file():
        pytest.fail("bin/notes7-device is not implemented")

    completed = subprocess.run(
        [str(LAUNCHER), "info"],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    record = json.loads(completed.stdout)
    assert record["environment"] == "maxwell-device"
    assert record["python"].endswith("/.environments/maxwell-device/bin/python")
    assert record["meep_version"] == "1.34.0"
