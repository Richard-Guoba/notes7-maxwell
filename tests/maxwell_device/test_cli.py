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


def test_invalid_case_returns_nonzero_machine_readable_final_record(tmp_path):
    case_path = tmp_path / "invalid.json"
    case_path.write_text("{}", encoding="utf-8")

    completed = subprocess.run(
        [str(LAUNCHER), "check", str(case_path)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode != 0
    record = json.loads(completed.stdout)
    assert record["status"] == "failed"
    assert record["error_type"] == "ValidationError"


@pytest.mark.parametrize("name", ["straight_path_demo.json", "two_output_parallel_demo.json"])
def test_path_demonstration_cases_pass_check_without_meep(name):
    completed = subprocess.run(
        [str(LAUNCHER), "check", str(PROJECT_ROOT / "cases" / "device" / name)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    record = json.loads(completed.stdout)
    assert record["status"] == "valid"
    assert record["geometry"]["canonical_geometry"]["paths"]
