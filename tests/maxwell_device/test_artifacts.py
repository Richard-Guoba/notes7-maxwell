from __future__ import annotations

import importlib
import json
from pathlib import Path

import numpy as np
import pytest


def _modules():
    try:
        case_module = importlib.import_module("experiments.maxwell_device.case")
        types_module = importlib.import_module("experiments.maxwell_device.types")
        artifacts_module = importlib.import_module("experiments.maxwell_device.artifacts")
    except ModuleNotFoundError:
        pytest.fail("maxwell_device artifact interfaces are not implemented")
    return case_module, types_module, artifacts_module


def test_result_publication_creates_standard_immutable_bundle(
    tmp_path, valid_case_record
):
    case_module, types_module, artifacts_module = _modules()
    case = case_module.DeviceCase.model_validate(valid_case_record)
    result = types_module.BendResult(
        resolution=16,
        incident_power=10.0,
        reflected_power=1.0,
        total_transmitted_power=8.0,
        desired_mode_power=7.6,
        metrics={"accepted": True, "total_transmission": 0.8},
        epsilon=np.ones((4, 5)),
        ez=np.ones((4, 5), dtype=np.complex128) * (1 + 2j),
        x=np.linspace(-1, 1, 4),
        y=np.linspace(-2, 2, 5),
        geometry={"kind": "circular_bend"},
        runtime_seconds=0.25,
    )

    destination = artifacts_module.publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
        solver_output_log="actual solver stdout\nactual solver stderr\n",
        execution_metadata={"execution_id": "immutable-run"},
    )

    expected = {
        "input.json",
        "result.json",
        "fields.npz",
        "permittivity.png",
        "field_ez_magnitude.png",
        "solver.log",
        "run-metadata.log",
        "manifest.json",
    }
    assert {path.name for path in destination.iterdir()} == expected
    assert (destination / "solver.log").read_text(encoding="utf-8") == "actual solver stdout\nactual solver stderr\n"
    assert "execution_id=immutable-run" in (destination / "run-metadata.log").read_text(encoding="utf-8")
    manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
    result_record = json.loads((destination / "result.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 3
    assert manifest["source_identity"]["producer_schema_version"] == 2
    assert len(manifest["source_identity"]["git_commit"]) == 40
    assert len(manifest["source_identity"]["solver_source_digest"]) == 64
    assert result_record["source_identity"] == manifest["source_identity"]
    assert manifest["execution"]["execution_id"] == "immutable-run"
    assert {entry["path"] for entry in manifest["files"]} >= {"solver.log", "run-metadata.log"}
    assert artifacts_module.publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
        solver_output_log="actual solver stdout\nactual solver stderr\n",
    ) == destination


def test_result_publication_persists_optional_campaign_identity_as_first_class_fields(
    tmp_path, valid_case_record
):
    """Campaign stage, condition, case, and candidate identities must not live only in ranking."""
    case_module, types_module, artifacts_module = _modules()
    case = case_module.DeviceCase.model_validate(valid_case_record)
    result = types_module.BendResult(
        resolution=16,
        incident_power=1.0,
        reflected_power=0.0,
        total_transmitted_power=0.9,
        desired_mode_power=0.85,
        metrics={"accepted": True},
        epsilon=np.ones((2, 2)),
        ez=np.ones((2, 2), dtype=np.complex128),
        x=np.array([-1.0, 1.0]),
        y=np.array([-1.0, 1.0]),
        geometry={"kind": "circular_bend"},
        runtime_seconds=0.1,
    )
    execution = {
        "execution_id": "campaign-run",
        "stage": "convergence",
        "condition": "r16",
        "case_id": case.case_id,
        "candidate_fingerprint": "candidate-1",
        "resolution": 16,
    }

    destination = artifacts_module.publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
        execution_metadata=execution,
        stage="convergence",
        condition="r16",
        candidate_fingerprint="candidate-1",
    )
    result_record = json.loads((destination / "result.json").read_text(encoding="utf-8"))
    manifest = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))

    for record in (result_record, manifest):
        assert record["stage"] == "convergence"
        assert record["condition"] == "r16"
        assert record["case_id"] == case.case_id
        assert record["candidate_fingerprint"] == "candidate-1"
        assert record["resolution"] == 16
        assert record["execution"] == execution


def test_source_identity_covers_centerline_geometry_implementation():
    _, _, artifacts_module = _modules()

    assert (
        "notes/07_photon_modes_waveguides_and_loss/experiments/"
        "maxwell_device/geometry_paths.py"
    ) in artifacts_module.SOLVER_SOURCE_FILES


def test_source_identity_covers_wp08c_modal_ledger_and_campaign():
    _, _, artifacts_module = _modules()

    assert (
        "notes/07_photon_modes_waveguides_and_loss/experiments/"
        "maxwell_device/modal_ledger.py"
    ) in artifacts_module.SOLVER_SOURCE_FILES
    assert "scripts/run_wp08c_y_qualification.py" in artifacts_module.SOLVER_SOURCE_FILES


def test_source_identity_covers_wp08d_screening_campaign():
    _, _, artifacts_module = _modules()

    assert "scripts/run_wp08d_directional_coupler.py" in artifacts_module.SOLVER_SOURCE_FILES


def test_source_identity_covers_wp08d_report_assembler():
    _, _, artifacts_module = _modules()

    assert (
        "scripts/assemble_wp08d_directional_coupler_report.py"
        in artifacts_module.SOLVER_SOURCE_FILES
    )


def test_clean_producer_check_includes_untracked_files(tmp_path: Path, monkeypatch):
    _, _, artifacts_module = _modules()
    for relative in artifacts_module.SOLVER_SOURCE_FILES:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("source\n", encoding="utf-8")
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        stdout = "a" * 40 if "rev-parse" in args else ""
        return type("Result", (), {"stdout": stdout})()

    monkeypatch.setattr(artifacts_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(artifacts_module.subprocess, "run", fake_run)

    artifacts_module.producer_identity(require_clean=True)

    status_call = next(args for args in calls if "status" in args)
    assert "--untracked-files=no" not in status_call
