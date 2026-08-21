from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from scripts import assemble_wp08_qualification_report as report


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_report_bundle(root: Path) -> tuple[dict[str, object], Path]:
    case = report.DeviceCase.model_validate(json.loads((report.PROJECT_ROOT / "cases/device/wp08-directional-coupler-conventional-v2-candidate.json").read_text()))
    source = {"producer_schema_version": 2, "git_commit": "a" * 40, "git_clean": True, "solver_source_files": {"solver.py": "b" * 64}, "solver_source_digest": "a7b6457aea2fba53203a3f1b087e2f08f4fba9a4570f987d7b6807b55693f11c"}
    fingerprint = report.result_fingerprint(case=case, resolution=18, solver_versions={"meep": "test"}, source_identity=source, study_id=None, parent_case=None)
    root = root.parent / fingerprint
    root.mkdir()
    metrics = {
        "accepted": False,
        "qualified": False,
        "total_transmission": 0.8,
        "power_balance_residual": 0.1,
        "field_decay_ratio": 0.0005,
        "mode_purity": 0.9,
        "mode_purity_usable": True,
        "reference_geometry_equivalent": False,
        "selected_output_mode_powers": {"bar:1": 1.0, "cross:1": 3.0},
    }
    execution = {"execution_id": "producer"}
    result = {
        "case_id": "wp08-directional-coupler-conventional-v2-candidate",
        "resolution": 18,
        "solver_versions": {"meep": "test"},
        "source_identity": source,
        "study_id": None,
        "parent_case": None,
        "metrics": metrics,
        "execution": execution,
        "multiport_metrics": {
            "mode_records": [
                {"channel": "bar:1", "direction": "away_from_device", "amplitude": {"power": 1.0, "phase_rad": 0.2}},
                {"channel": "cross:1", "direction": "away_from_device", "amplitude": {"power": 3.0, "phase_rad": 1.2}},
            ],
            "splitting_ratio": {"bar": 0.25, "cross": 0.75},
            "imbalance": 0.5,
            "output_phase_difference_rad": -1.0,
        },
    }
    _write_json(root / "input.json", case.canonical_record())
    _write_json(root / "result.json", result)
    (root / "fields.npz").write_bytes(b"fields")
    (root / "permittivity.png").write_bytes(b"permittivity")
    (root / "field_ez_magnitude.png").write_bytes(b"field")
    (root / "solver.log").write_text("solver\n", encoding="utf-8")
    (root / "run-metadata.log").write_text(f"case_id={case.case_id}\nresolution=18\nfingerprint={fingerprint}\nexecution_id=producer\n", encoding="utf-8")
    files = []
    for path in sorted(root.iterdir()):
        files.append({"path": path.name, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    _write_json(root / "manifest.json", {"fingerprint": root.name, "source_identity": source, "execution": execution, "files": files})
    record = {
        "resolution": 18,
        "result_path": str(root),
        "fingerprint": root.name,
        "metrics": copy.deepcopy(metrics),
        "producer_execution_id": "producer",
        "aggregation_execution_id": "producer",
        "deduplicated_existing_bundle": False,
        "forward_coupler_metrics": {
            "available": True,
            "excludes_port": "passive_left",
            "named_forward_selected_mode_split_ratio": {"bar": 0.25, "cross": 0.75},
            "named_forward_normalized_imbalance": 0.5,
            "named_forward_bar_minus_cross_phase_rad": -1.0,
        },
    }
    return record, root


@pytest.mark.skipif(os.environ.get("WP08_RUN_ARTIFACT_AUDIT") != "1", reason="explicit configured artifact-tree integration audit")
def test_assembly_matches_authoritative_machine_evidence() -> None:
    evidence = report.assemble()

    assert evidence["outcome"] == {
        "qualified_cases": 0,
        "accepted_screening_records": 0,
        "rejected_screening_records": 21,
        "rejected_geometry_or_comparison_cases": 4,
        "authoritative_sensitivity_records": 40,
        "authoritative_sensitivity_rejected": 40,
        "authoritative_sensitivity_failed": 0,
        "historical_task4_rejected": 32,
        "historical_task4_failed": 8,
    }
    assert len(evidence["grid_screening"]) == 22
    assert len(evidence["sensitivity_records"]) == 40
    assert {row["classification"] for row in evidence["sensitivity_records"]} == {"rejected"}

    conclusions = {row["case_id"]: row for row in evidence["sensitivity_conclusions"]}
    coupler = conclusions["wp08-directional-coupler-conventional-v2-candidate"]
    assert coupler["classification"] == "convergence-failing rejection"
    assert coupler["r14_to_r18_transmission_drift"] == 0.02751784928279155
    assert coupler["lineage_status"] == "validated_exact_lineage"
    assert conclusions["wp08-straight-screening"]["lineage_status"] == "missing_exact_lineage"
    assert conclusions["wp08-circular-bend-screening"]["lineage_status"] == "unverified_exact_lineage"
    assert conclusions["wp08-straight-screening"]["maximum_deltas"]["total_transmission"] == 0.03008551739186527

    comparisons = evidence["independent_comparisons"]
    assert len(comparisons) == 6
    assert {row["ruling"] for row in comparisons} == {"rejected_non_equivalent", "absent_planned"}
    assert all(row["numerical_difference"] is None for row in comparisons)
    assert all(row["numerical_difference_applicability"] == "not_applicable" for row in comparisons)

    plots = evidence["plot_inventory"]
    assert len(plots) == 100
    assert len({row["path"] for row in plots}) == 100
    assert all(Path(row["path"]).is_file() for row in plots)

    historical = evidence["historical_task4"]
    assert historical["summary_path"].endswith("campaign-summary-d0088616201375a72b7d.json")
    assert historical["record_counts"] == {"rejected": 32, "failed": 8}
    assert len(historical["circular_failures"]) == 8
    assert all(Path(row["captured_solver_log"]).is_file() for row in historical["circular_failures"])
    assert all(len(row["captured_solver_log_sha256"]) == 64 for row in historical["circular_failures"])

    preliminary = evidence["preliminary_infrastructure_failures"]
    assert len(preliminary) == 10
    assert all(str(report.RESULT_ROOT) in row["archived_path"] for row in preliminary)
    assert all(not row["archived_path"].startswith("/tmp/") for row in preliminary)
    assert all(Path(row["archived_path"]).is_file() for row in preliminary)
    assert all(len(row["sha256"]) == 64 for row in preliminary)
    assert all(row["original_path"].startswith("/tmp/") for row in preliminary)

    assert all(
        {"mode_purity_usable", "accepted", "qualified", "reference_geometry_equivalent", "forward_phase_difference_rad"}
        <= set(row)
        for row in evidence["sensitivity_records"]
    )


@pytest.mark.parametrize(
    ("mutation", "match"),
    (
        ("manifest_size", "manifest size"),
        ("manifest_hash", "manifest hash"),
        ("decay", "summary/result metrics"),
        ("usability", "summary/result metrics"),
        ("accepted", "summary/result metrics"),
        ("qualified", "summary/result metrics"),
        ("equivalence", "summary/result metrics"),
        ("producer", "producer execution"),
        ("aggregation", "aggregation/producer execution"),
        ("split", "forward metrics"),
        ("phase", "forward metrics"),
    ),
)
def test_bundle_validation_rejects_exported_field_or_manifest_drift(
    tmp_path: Path, mutation: str, match: str
) -> None:
    record, root = _write_report_bundle(tmp_path / "fingerprint")
    if mutation == "manifest_size":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["files"][0]["bytes"] += 1
        _write_json(root / "manifest.json", manifest)
    elif mutation == "manifest_hash":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["files"][0]["sha256"] = "0" * 64
        _write_json(root / "manifest.json", manifest)
    elif mutation in {"decay", "usability", "accepted", "qualified", "equivalence"}:
        key = {
            "decay": "field_decay_ratio", "usability": "mode_purity_usable",
            "accepted": "accepted", "qualified": "qualified",
            "equivalence": "reference_geometry_equivalent",
        }[mutation]
        record["metrics"][key] = not record["metrics"][key] if isinstance(record["metrics"][key], bool) else 0.0006
    elif mutation == "producer":
        record["producer_execution_id"] = "different"
    elif mutation == "aggregation":
        record["aggregation_execution_id"] = "different"
    elif mutation == "split":
        record["forward_coupler_metrics"]["named_forward_selected_mode_split_ratio"]["bar"] = 0.2
    elif mutation == "phase":
        record["forward_coupler_metrics"]["named_forward_bar_minus_cross_phase_rad"] = -0.9
    with pytest.raises(ValueError, match=match):
        report._grid_row(
            "multioutput",
            "wp08-directional-coupler-conventional-v2-candidate",
            "rejected_screening_evidence",
            record,
            drift=0.03,
        )


def test_outcome_counts_are_derived_from_records() -> None:
    outcome = report._derive_outcome(
        grid_rows=[
            {"resolution": 10, "accepted": False, "qualified": False},
            {"resolution": 14, "accepted": True, "qualified": False},
            {"resolution": None, "accepted": False, "qualified": False},
        ],
        rejected_cases=[{"case_id": "geometry"}],
        sensitivity_records=[{"classification": "rejected"}, {"classification": "failed"}],
        historical_records=[{"classification": "rejected"}, {"classification": "failed"}],
    )
    assert outcome == {
        "qualified_cases": 0,
        "accepted_screening_records": 1,
        "rejected_screening_records": 1,
        "rejected_geometry_or_comparison_cases": 1,
        "authoritative_sensitivity_records": 2,
        "authoritative_sensitivity_rejected": 1,
        "authoritative_sensitivity_failed": 1,
        "historical_task4_rejected": 1,
        "historical_task4_failed": 1,
    }


@pytest.mark.skipif(os.environ.get("WP08_RUN_ARTIFACT_AUDIT") != "1", reason="explicit configured artifact-tree integration audit")
def test_table_writer_is_deterministic(tmp_path: Path) -> None:
    evidence = report.assemble()
    first = tmp_path / "first"
    second = tmp_path / "second"
    report.write_tables(evidence, first)
    report.write_tables(evidence, second)

    names = {
        "qualification-evidence.json",
        "grid-screening.csv",
        "sensitivity-records.csv",
        "sensitivity-conclusions.csv",
        "plot-inventory.csv",
        "evidence-inventory.csv",
        "historical-task4-failures.csv",
        "preliminary-infrastructure-failures.csv",
    }
    assert {path.name for path in first.iterdir()} == names
    assert {path.name for path in second.iterdir()} == names
    assert {path.name: path.read_bytes() for path in first.iterdir()} == {
        path.name: path.read_bytes() for path in second.iterdir()
    }
