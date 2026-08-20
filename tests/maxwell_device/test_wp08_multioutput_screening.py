from __future__ import annotations

import json
import hashlib
from pathlib import Path

import pytest

from experiments.maxwell_device.case import load_case
from scripts import run_wp08_multioutput_screening as campaign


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
    case = load_case(campaign.PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json")
    run_case = case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": 10})})
    result = tmp_path / case.case_id / "evidence"
    result.mkdir(parents=True)
    input_path = result / "input.json"
    result_path = result / "result.json"
    input_path.write_text(json.dumps(run_case.canonical_record()), encoding="utf-8")
    result_path.write_text(json.dumps({"case_id": case.case_id, "resolution": 10, "execution": {"execution_id": "run"}}), encoding="utf-8")
    files = [
        {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in (input_path, result_path)
    ]
    (result / "manifest.json").write_text(json.dumps({"fingerprint": campaign._result_fingerprint(run_case, 10, {"meep": "test"}), "files": files}), encoding="utf-8")

    reused = campaign._existing_result(tmp_path, run_case, 10, {"meep": "test"})

    assert reused is not None
    assert reused["result_path"] == str(result)
