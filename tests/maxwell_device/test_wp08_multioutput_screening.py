from __future__ import annotations

import json
import hashlib
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from experiments.maxwell_device.case import load_case
from scripts import run_wp08_multioutput_screening as campaign


def _write_reusable_bundle(tmp_path: Path, *, resolution: int = 10, execution_id: str = "producer"):
    case = load_case(campaign.PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json")
    run_case = case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
    source = {"producer_schema_version": 2, "git_commit": "a" * 40, "git_clean": True, "solver_source_files": {"solver.py": "b" * 64}, "solver_source_digest": "a7b6457aea2fba53203a3f1b087e2f08f4fba9a4570f987d7b6807b55693f11c"}
    root = tmp_path / case.case_id / campaign._result_fingerprint(run_case, resolution, {"meep": "test"}, source)
    root.mkdir(parents=True)
    execution = {"execution_id": execution_id}
    (tmp_path / "execution-history").mkdir(exist_ok=True)
    (tmp_path / "execution-history" / f"{execution_id}.json").write_text(json.dumps(execution), encoding="utf-8")
    files = {
        "input.json": json.dumps(run_case.canonical_record()),
        "result.json": json.dumps({"case_id": case.case_id, "resolution": resolution, "solver_versions": {"meep": "test"}, "source_identity": source, "execution": execution, "metrics": {"accepted": False, "total_transmission": 0.8}, "incident_power": 1.0, "reflected_power": 0.1, "total_transmitted_power": 0.8, "desired_mode_power": 0.7, "power_checks": {}, "s_parameters": {}, "multiport_metrics": {}}),
        "fields.npz": "fields",
        "permittivity.png": "permittivity",
        "field_ez_magnitude.png": "field",
        "solver.log": "solver",
        "run-metadata.log": f"execution_id={execution_id}\n",
    }
    for name, contents in files.items():
        (root / name).write_text(contents, encoding="utf-8")
    manifest_files = [
        {"path": name, "bytes": len(contents.encode()), "sha256": hashlib.sha256(contents.encode()).hexdigest()}
        for name, contents in files.items()
    ]
    (root / "manifest.json").write_text(json.dumps({"fingerprint": root.name, "source_identity": source, "execution": execution, "files": manifest_files}), encoding="utf-8")
    return case, run_case, root


def test_symmetric_y_audit_covers_original_transition_pair() -> None:
    case = load_case(campaign.PROJECT_ROOT / "cases/device/wp08-symmetric-y-original-geometry-rejected.json")

    audit = campaign._symmetric_y_audit(case)

    assert audit["transition_pairs"] == [["upper_transition", "lower_transition"]]
    assert audit["branch_mirror_errors_um"]["upper_transition:lower_transition"] == 0.0
    assert audit["source_on_center_error_um"] == 0.0
    assert audit["monitor_equivalence_error_um"] == 0.0
    assert audit["endpoint_tangent_mirror_angles_deg"]["upper_transition:lower_transition"] == {"start_deg": 0.0, "end_deg": 0.0}
    assert audit["branch_joins"]["upper_transition"] == {"start_match_error_um": 0.0, "end_match_error_um": 0.0}


def test_geometry_audit_contains_full_polygons_ports_and_pml_plot_data() -> None:
    case = load_case(campaign.PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json")

    audit, _ = campaign._geometry_audit(case)

    assert {item["name"] for item in audit["plot_polygons"]} >= {"mmi_body", "input_taper", "upper_taper", "lower_taper"}
    assert all(port["monitor_span_um"] == 2.0 for port in audit["ports"])
    assert audit["field_size_um"][0] < audit["cell_size_um"][0]
    assert {lead["port_name"] for lead in audit["added_port_leads"]} == {port.name for port in case.ports}
    assert all(abs(float(lead["outer_edge"])) > 0.5 * audit["cell_size_um"][0 if lead["axis"] == "x" else 1] for lead in audit["added_port_leads"])


def test_existing_result_rejects_unmanifested_or_wrong_input_evidence(tmp_path: Path) -> None:
    case = load_case(campaign.PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json")
    result = tmp_path / case.case_id / "evidence"
    result.mkdir(parents=True)
    (result / "result.json").write_text(json.dumps({"resolution": 10}), encoding="utf-8")

    with pytest.raises(ValueError, match="manifest"):
        campaign._existing_result(tmp_path, case, 10, {"meep": "test"})

    (result / "input.json").write_text(json.dumps({"wrong": "input"}), encoding="utf-8")
    (result / "manifest.json").write_text(json.dumps({"files": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="input"):
        campaign._existing_result(tmp_path, case, 10, {"meep": "test"})


def test_existing_result_accepts_manifest_verified_resolution_specific_input(tmp_path: Path) -> None:
    case, run_case, result = _write_reusable_bundle(tmp_path)

    reused = campaign._existing_result(tmp_path, run_case, 10, {"meep": "test"})

    assert reused is not None
    assert reused["result_path"] == str(result)
    assert reused["producer_solver_log_path"] == str(result / "solver.log")
    assert reused["producer_execution"]["execution_id"] == "producer"


@pytest.mark.parametrize("mutation, message", [
    ("incomplete", "expected entries"),
    ("missing_history", "execution history"),
    ("execution_mismatch", "execution ID"),
    ("missing_solver_log", "manifest hash mismatch"),
])
def test_existing_result_rejects_incomplete_or_inconsistent_producer_evidence(tmp_path: Path, mutation: str, message: str) -> None:
    _case, run_case, root = _write_reusable_bundle(tmp_path)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if mutation == "incomplete":
        manifest["files"] = manifest["files"][:-1]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif mutation == "missing_history":
        (tmp_path / "execution-history" / "producer.json").unlink()
    elif mutation == "execution_mismatch":
        manifest["execution"] = {"execution_id": "different"}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    else:
        (root / "solver.log").unlink()

    with pytest.raises(ValueError, match=message):
        campaign._existing_result(tmp_path, run_case, 10, {"meep": "test"})


def test_forward_coupler_metrics_use_only_named_bar_and_cross_outputs() -> None:
    multiport = {
        "mode_records": [
            {"channel": "bar:1", "direction": "away_from_device", "amplitude": {"power": 3.0, "phase_rad": 0.4}},
            {"channel": "cross:1", "direction": "away_from_device", "amplitude": {"power": 1.0, "phase_rad": -0.2}},
            {"channel": "passive_left:1", "direction": "away_from_device", "amplitude": {"power": 9.0, "phase_rad": 1.0}},
        ]
    }

    metrics = campaign._forward_coupler_metrics(multiport)

    assert metrics["named_forward_selected_mode_split_ratio"] == {"bar": 0.75, "cross": 0.25}
    assert metrics["named_forward_normalized_imbalance"] == 0.5
    assert metrics["named_forward_bar_minus_cross_phase_rad"] == pytest.approx(0.6)


def test_normal_rerun_records_existing_fingerprint_producer_not_attempt(monkeypatch, tmp_path: Path) -> None:
    case, _, _ = _write_reusable_bundle(tmp_path, resolution=10)
    _write_reusable_bundle(tmp_path, resolution=14)
    _write_reusable_bundle(tmp_path, resolution=18)
    monkeypatch.setattr(campaign, "RETAINED_CASES", (campaign.PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json",))
    monkeypatch.setattr(campaign, "solver_versions", lambda: {"meep": "test"})
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: {"git_clean": True})
    monkeypatch.setattr(campaign, "solve_device", lambda _case, resolution: SimpleNamespace(resolution=resolution))
    monkeypatch.setattr(campaign, "publish_result", lambda **kwargs: Path(campaign._existing_result(tmp_path, kwargs["case"], kwargs["result"].resolution, {"meep": "test"})["result_path"]))
    monkeypatch.setattr(sys, "argv", ["campaign", "--output", str(tmp_path)])

    campaign.main()

    summary = json.loads(max(tmp_path.glob("run-summary-*.json"), key=lambda path: path.stat().st_mtime).read_text())
    record = next(item for item in summary["candidates"] if item["case_id"] == case.case_id)["records"][0]
    assert record["deduplicated_existing_bundle"] is True
    assert record["result_execution"]["execution_id"] == "producer"
    assert record["captured_solver_log"].endswith("/solver.log")
    assert Path(record["captured_solver_log"]).is_file()
