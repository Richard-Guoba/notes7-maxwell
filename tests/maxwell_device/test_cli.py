from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = PROJECT_ROOT / "bin" / "notes7-device"


def test_check_validates_case_without_running_meep(tmp_path, valid_case_record):
    if not LAUNCHER.is_file():
        pytest.fail("bin/notes7-device is not implemented")
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps(valid_case_record), encoding="utf-8")

    completed = subprocess.run(
        [str(LAUNCHER), "check", str(case_path)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    record = json.loads(completed.stdout)
    assert record["case_id"] == "circular_bend_pilot"
    assert record["status"] == "valid"
    assert record["research_experiment"] is False
