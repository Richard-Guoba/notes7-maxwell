from __future__ import annotations

import json
from pathlib import Path


def test_check_reports_valid_case_and_capabilities(rectangular_case_path: Path, capsys) -> None:
    from experiments.maxwell_modes.cli import main

    assert main(["check", str(rectangular_case_path)]) == 0
    record = json.loads(capsys.readouterr().out)

    assert record["status"] == "valid"
    assert record["case_id"] == "rectangular-smoke"
    assert record["backend"] == "femwell"
    assert record["geometry_regions"] == ["core"]
    assert record["capability_limitations"]


def test_help_exposes_required_commands(capsys) -> None:
    import pytest

    from experiments.maxwell_modes.cli import main

    with pytest.raises(SystemExit) as raised:
        main(["--help"])
    assert raised.value.code == 0
    help_text = capsys.readouterr().out
    for command in ("check", "solve", "converge", "capabilities"):
        assert command in help_text
