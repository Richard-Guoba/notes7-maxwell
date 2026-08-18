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
        "source": {
            "polarization": {"value": "LP01", "unit": "label"},
            "gaussian_width": {"value": 4.1, "unit": "um"},
            "amplitude": {"real": 1.0, "imag": 0.0},
        },
        "solver": {"target_modes": 1},
        "outputs": {"fields": True, "plots": True},
        "acceptance": {
            "root_residual": {"operator": "lt", "limit": 1e-12},
            "normalization_error": {"operator": "lt", "limit": 1e-6},
            "source_normalization_error": {"operator": "lt", "limit": 1e-6},
            "probability_closure_error": {"operator": "lt", "limit": 1e-12},
            "overlap_amplitude": {"operator": "ge", "limit": 0.9},
        },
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


@pytest.mark.parametrize(
    ("case_name", "path", "value", "message"),
    [
        (
            "1b_slab_fem.json",
            ("case_id",),
            "renamed_slab",
            "unsupported FEMWELL case_id",
        ),
        (
            "1c_rectangular.json",
            ("solver", "accepted_parameter_sha256"),
            "0" * 64,
            "accepted parameter hash mismatch",
        ),
        (
            "2a_uniform_pair.json",
            ("solver", "accepted_guide_parameter_sha256"),
            "0" * 64,
            "accepted 1C guide parameter hash mismatch",
        ),
        (
            "3d_pec_cavity_te101.json",
            ("geometry", "length_x", "value"),
            31.0,
            "materialized locked case",
        ),
        (
            "3d_pec_cavity_te101.json",
            ("case_id",),
            "renamed_cavity",
            "materialized locked case",
        ),
        (
            "1b_slab_analytic.json",
            ("solver", "root_tolerance", "value"),
            0.0,
            "root_tolerance.value must be positive",
        ),
        (
            "1b_slab_analytic.json",
            ("solver", "grid_spacing", "value"),
            -0.1,
            "grid_spacing.value must be positive",
        ),
    ],
)
def test_check_rejects_cases_the_selected_backend_cannot_execute(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case_name: str,
    path: tuple[str, ...],
    value: object,
    message: str,
) -> None:
    project = Path(__file__).resolve().parents[2]
    record = json.loads((project / "cases" / case_name).read_text(encoding="utf-8"))
    target = record
    for component in path[:-1]:
        target = target[component]
    target[path[-1]] = value
    case_path = tmp_path / case_name
    case_path.write_text(json.dumps(record), encoding="utf-8")

    assert _cli().main(["check", str(case_path)]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["stage"] == "input-validation"
    assert message in error["message"]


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
