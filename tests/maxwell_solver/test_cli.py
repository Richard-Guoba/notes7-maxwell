from __future__ import annotations

import json
from pathlib import Path

import pytest


def valid_case() -> dict:
    return {
        "schema_version": 1,
        "case_id": "cli_case",
        "analysis_type": "analytic_mode",
        "geometry": {
            "kind": "circular_step_index",
            "radius": {"value": 4.1, "unit": "um"},
        },
        "materials": {
            "core_refractive_index": {"value": 1.45, "unit": "1"},
            "cladding_refractive_index": {"value": 1.444, "unit": "1"},
        },
        "wavelength": {"vacuum": {"value": 1.55, "unit": "um"}},
        "boundary_conditions": {"radial": "decay_at_infinity"},
        "source": {},
        "solver": {},
        "outputs": {},
        "acceptance": {},
    }


def _cli():
    from experiments.maxwell_solver import cli

    return cli


def test_check_validates_without_an_installed_environment(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "case.json"
    path.write_text(json.dumps(valid_case()), encoding="utf-8")

    exit_code = _cli().main(["check", str(path)])

    assert exit_code == 0
    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "valid"
    assert record["case_id"] == "cli_case"
    assert record["backend"] == "scipy-analytic"
    assert record["environment"] == "maxwell-2d"
    assert record["case"]["solver"]["profile"] == "production"


def test_cli_reports_structured_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = valid_case()
    raw["analysis_type"] = "fdtd"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    exit_code = _cli().main(["check", str(path)])

    assert exit_code == 2
    error = json.loads(capsys.readouterr().err)
    assert error["schema_version"] == 1
    assert error["status"] == "failed"
    assert error["stage"] == "input-validation"
    assert error["error_type"] == "CaseValidationError"
    assert "unsupported analysis_type: fdtd" in error["message"]
    assert error["timestamp_utc"].endswith("+00:00")


def test_list_backends_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _cli().main(["list-backends", "--json"]) == 0

    records = json.loads(capsys.readouterr().out)
    assert [item["name"] for item in records] == [
        "scipy-analytic",
        "femwell-2d",
        "dolfinx-3d",
    ]
    assert records[1]["analysis_types"] == [
        "coupled_waveguide_mode_2d",
        "waveguide_mode_2d",
    ]


def test_solver_command_publishes_an_accepted_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "case.json"
    path.write_text(json.dumps(valid_case()), encoding="utf-8")
    output = tmp_path / "output"

    exit_code = _cli().main(["solve", str(path), "--output", str(output)])

    assert exit_code == 0
    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "accepted"
    assert Path(record["artifact_directory"]).is_dir()


def test_help_names_every_supported_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as raised:
        _cli().main(["--help"])

    assert raised.value.code == 0
    help_text = capsys.readouterr().out
    for command in (
        "check",
        "solve",
        "converge",
        "plot",
        "verify-environment",
        "list-backends",
    ):
        assert command in help_text
