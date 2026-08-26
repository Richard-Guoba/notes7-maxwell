from __future__ import annotations

import os
from pathlib import Path
import sys

from scripts import run_wp08_bend_screening as campaign


def test_execution_record_uses_absolute_runtime_and_relevant_environment(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["scripts/run_wp08_bend_screening.py", "--output", "/results"])
    monkeypatch.setenv("PYTHONPATH", "package-path")
    monkeypatch.setenv("MPLCONFIGDIR", "/results/matplotlib")

    record = campaign._execution_record()

    assert record["interpreter"] == str(Path(sys.executable).resolve())
    assert record["cwd"] == str(tmp_path.resolve())
    assert record["argv"] == ["scripts/run_wp08_bend_screening.py", "--output", "/results"]
    assert record["command_argv"] == [
        str(Path(sys.executable).resolve()),
        str((campaign.PROJECT_ROOT / "scripts/run_wp08_bend_screening.py").resolve()),
        "--output",
        "/results",
    ]
    assert record["environment"] == {
        "MPLCONFIGDIR": "/results/matplotlib",
        "PYTHONPATH": "package-path",
    }


def test_solver_output_capture_preserves_stdout_and_stderr(tmp_path) -> None:
    log_path = tmp_path / "solver-output.log"

    with campaign._capture_solver_output(log_path):
        os.write(1, b"solver stdout\n")
        os.write(2, b"solver stderr\n")

    assert log_path.read_text(encoding="utf-8") == "solver stdout\nsolver stderr\n"
