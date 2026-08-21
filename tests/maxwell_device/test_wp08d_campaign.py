from __future__ import annotations

import math
from copy import deepcopy
import hashlib
import json

import pytest

from experiments.maxwell_device import artifacts
from scripts import run_wp08d_directional_coupler as campaign


def _source_identity() -> dict[str, object]:
    files = {"solver.py": "a" * 64, campaign.WP08D_RUNNER_SOURCE: "b" * 64}
    return {
        "producer_schema_version": 2,
        "git_commit": "c" * 40,
        "git_clean": True,
        "solver_source_files": files,
        "solver_source_digest": artifacts._fingerprint(files),
    }


def _metrics(*, transmission: float = 0.99, residual: float = 0.01) -> dict[str, object]:
    bar = transmission / 2.0
    cross = transmission - bar
    passive = 1.0 - residual - transmission
    return {
        "accepted": True,
        "incident_flux_power": 1.0,
        "physical_port_fluxes": {
            "active_left": 0.0,
            "passive_left": passive,
            "bar_right": bar,
            "cross_right": cross,
        },
        "power_balance_residual": residual,
        "total_transmission": transmission,
        "total_outgoing_power": 1.0 - residual,
        "power_overshoot": 0.0,
        "field_decay_accepted": True,
        "reference_equivalence_audit": {"accepted": True},
        "output_mode_purities": {"bar_right": 0.97, "cross_right": 0.98},
        "output_mode_purity_usable": {"bar_right": True, "cross_right": True},
        "output_modal_ledgers": {
            "bar_right": {
                "search_complete": True,
                "coverage_consistent": True,
                "purity": 0.97,
                "modal_coverage_fraction": 0.99,
            },
            "cross_right": {
                "search_complete": True,
                "coverage_consistent": True,
                "purity": 0.98,
                "modal_coverage_fraction": 0.99,
            },
        },
        "aggregate_modal_ledger": {
            "purity": 0.975,
            "purity_usable": True,
            "search_complete": True,
            "coverage_consistent": True,
        },
        "left_port_modal_diagnostics": {
            "active_left": {"search_complete": False, "purity": None},
            "passive_left": {"search_complete": False, "purity": None},
        },
    }


def _finalist(case, source: dict[str, object]) -> dict[str, object]:
    screening_case = case.model_copy(
        update={"solver": case.solver.model_copy(update={"resolution": 10})}
    )
    factors = campaign.coupler_geometry_audit(screening_case)["factor_record"]
    geometry = campaign.coupler_geometry_audit(screening_case)
    return {
        "condition": "round2-finalist",
        "round": "round2",
        "factors": factors,
        "resolution": 10,
        "source_identity": source,
        "geometry_audit": geometry,
        "metrics": _metrics(),
        "fingerprint": campaign.screening_fingerprint(screening_case, factors, source, geometry),
    }


def _screening(case, source: dict[str, object]) -> dict[str, object]:
    finalist = _finalist(case, source)
    assert campaign.coupler_record_audit(finalist)["accepted"] is True
    return {
        "classification": "screening_candidate_selected",
        "finalist_selection": {"accepted": True, "finalist": finalist},
        "finalist": finalist,
    }


def test_convergence_stops_without_one_selected_passing_finalist() -> None:
    """Replacing a rejected screen with an official grid run must be impossible."""
    calls: list[int] = []
    case = campaign.load_parent()

    summary = campaign.run_convergence(
        case,
        {"classification": "not_run_screen_rejected", "finalist": None},
        _source_identity(),
        lambda level: calls.append(level.solver.resolution),
    )

    assert calls == []
    assert summary["classification"] == "not_run_screen_rejected"
    assert summary["eligible_for_sensitivity"] is False


def test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse(tmp_path) -> None:
    """Existing evidence must be validated in place, never overwritten or trusted by path."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    fingerprint = campaign.result_fingerprint(
        case=case, resolution=case.solver.resolution, solver_versions=versions,
        source_identity=source, study_id=campaign.STUDY_ID, parent_case=None,
    )
    root = tmp_path / fingerprint
    root.mkdir()
    history = tmp_path / "execution-history" / "evidence-1.json"
    history.parent.mkdir()
    execution = {"execution_id": "evidence-1", "execution_history_path": str(history)}
    history.write_text(json.dumps(execution), encoding="utf-8")
    (root / "input.json").write_text(json.dumps(case.canonical_record()), encoding="utf-8")
    result = {
        "case_id": case.case_id, "resolution": case.solver.resolution,
        "metrics": _metrics(), "source_identity": source, "execution": execution,
        "incident_power": 1.0, "reflected_power": 0.0,
        "total_transmitted_power": 0.99, "desired_mode_power": 0.97,
        "study_id": campaign.STUDY_ID, "parent_case": None,
        "solver_versions": versions,
    }
    (root / "result.json").write_text(json.dumps(result), encoding="utf-8")
    for name in ("fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "run-metadata.log"):
        (root / name).write_bytes(b"evidence")
    files = [
        {"path": path.name, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in root.iterdir()
    ]
    (root / "manifest.json").write_text(json.dumps({"fingerprint": fingerprint, "source_identity": source, "study_id": campaign.STUDY_ID, "parent_case": None, "execution": execution, "files": files}), encoding="utf-8")

    validated = campaign._validate_bundle(root, case, versions, source)
    assert validated["producer_execution"] == execution
    assert validated["result_fingerprint"] == fingerprint

    (root / "solver.log").write_text("corrupt", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        campaign._validate_bundle(root, case, versions, source)


def test_cli_stage_order_fails_closed_without_a_verified_predecessor(tmp_path, monkeypatch) -> None:
    """The usable stage commands may not start a solve when their ancestor is absent."""
    source = _source_identity()
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    calls = []
    monkeypatch.setattr(campaign, "solve_device", lambda *args: calls.append(args))

    with pytest.raises(ValueError, match="preflight requires exactly one immutable prior summary"):
        campaign.main(["screen-round1", "--output", str(tmp_path)])
    assert calls == []


def test_raw_drift_above_fixed_boundary_rejects_without_tolerance_coercion() -> None:
    """A literal 0.0200001 raw convergence drift cannot be rounded into acceptance."""
    parent = campaign.candidate_case(campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0)
    source = _source_identity()
    summary = campaign.run_convergence(
        parent, _screening(parent, source), source,
        lambda level: {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: 0.9900001}[level.solver.resolution])},
    )
    assert summary["eligible_for_sensitivity"] is False
    assert any("drift exceeds" in failure for failure in summary["failures"])


def test_stage_summary_reader_requires_summary_hash_and_aggregation_history(tmp_path) -> None:
    """A predecessor may not be selected by directory name without its own immutable evidence."""
    source = _source_identity()
    root = tmp_path / "screen-round1" / "execution"
    root.mkdir(parents=True)
    execution = {"execution_id": "execution", "execution_history_path": str(tmp_path / "history.json")}
    (tmp_path / "history.json").write_text(json.dumps(execution), encoding="utf-8")
    summary = {"stage": "screen-round1", "source_identity": source, "execution": execution, "summary": {"classification": "completed"}}
    (root / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (root / "campaign-manifest.json").write_text(json.dumps({"source_identity": source, "files": []}), encoding="utf-8")

    with pytest.raises(ValueError, match="summary.json"):
        campaign._read_stage_summary(tmp_path, "screen-round1", source)


def test_partial_sensitivity_vector_is_a_finite_structured_rejection() -> None:
    """Absent physical-port operands must not crash arithmetic or create NaN evidence."""
    record = {"metrics": {**_metrics(), "physical_port_fluxes": {"active_left": 0.0}}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_vector(record)


def test_sensitivity_recomputes_rejection_despite_forged_eligible_flag() -> None:
    """A caller cannot promote a bad R18 record by changing cached audit booleans."""
    parent = campaign.candidate_case(campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0)
    source = _source_identity()
    convergence = campaign.run_convergence(parent, _screening(parent, source), source, lambda level: {"metrics": _metrics(transmission={10: .97, 14: .97, 18: math.nextafter(.99, 0.0)}[level.solver.resolution])})
    convergence["records"][-1]["metrics"]["physical_port_fluxes"]["bar_right"] = -0.01
    convergence["records"][-1]["candidate_audit"] = {"accepted": True}
    convergence["eligible_for_sensitivity"] = True
    result = campaign.run_sensitivity(parent, convergence, source, lambda _: {"metrics": _metrics(transmission=.97)})
    assert result["classification"] == "not_run_parent_rejected"
    assert any("negative" in reason for reason in result["parent_failures"])


def test_convergence_freezes_the_selected_parent_and_checks_raw_r14_r18_drift() -> None:
    """Only R10/R14/R18 of one serialized finalist may establish convergence."""
    parent = campaign.load_parent()
    selected = campaign.candidate_case(
        parent, gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0
    )
    source = _source_identity()
    calls: list[int] = []

    def runner(level):
        calls.append(level.solver.resolution)
        return {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: math.nextafter(0.99, 0.0)}[level.solver.resolution])}

    summary = campaign.run_convergence(selected, _screening(selected, source), source, runner)

    assert calls == [10, 14, 18]
    assert summary["r14_to_r18_transmission_drift"] == pytest.approx(0.02)
    assert summary["eligible_for_sensitivity"] is True
    assert summary["convergence_identity"]["changed_paths"] == ["solver.resolution"]
    assert all(record["candidate_audit"]["accepted"] is True for record in summary["records"])


def test_sensitivity_variants_are_exactly_six_ofat_changes() -> None:
    """A sensitivity variant must not alter geometry, material, source, or more than one factor."""
    parent = campaign.load_parent().model_copy(
        update={"solver": campaign.load_parent().solver.model_copy(update={"resolution": 18})}
    )
    variants = campaign.sensitivity_variants(parent)

    assert [(condition, factor) for condition, factor, _ in variants] == [
        ("pml_low", "pml"), ("pml_high", "pml"),
        ("padding_low", "padding"), ("padding_high", "padding"),
        ("ports_toward_0.25um", "port"), ("ports_away_0.25um", "port"),
    ]
    for _, factor, variant in variants:
        lineage = campaign.validate_sensitivity_variant(parent, variant, factor, _source_identity())
        assert variant.geometry == parent.geometry
        assert variant.materials == parent.materials
        assert variant.source == parent.source
        if factor == "port":
            assert set(variant.solver.monitor_displacements_um.values()) in ({0.25}, {-0.25})
        assert lineage["changed_paths"]


def test_sensitivity_declares_every_raw_delta_and_rejects_missing_or_nonfinite_values() -> None:
    """A sensitivity comparison may not silently omit an unfavorable raw metric."""
    parent = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0
    )
    source = _source_identity()
    convergence = campaign.run_convergence(
        parent,
        _screening(parent, source),
        source,
        lambda level: {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: math.nextafter(0.99, 0.0)}[level.solver.resolution])},
    )

    result = campaign.run_sensitivity(
        parent,
        convergence,
        source,
        lambda variant: {"metrics": _metrics(transmission=0.97)},
    )

    assert len(result["records"]) == 6
    assert result["classification"] == "qualified"
    deltas = result["records"][0]["comparison"]["deltas"]
    assert set(deltas) == set(campaign.SENSITIVITY_METRICS)
    assert all(value <= 0.02 for value in deltas.values())
    assert "left_port_modal_diagnostics" in result["records"][0]["result"]["metrics"]

    baseline = convergence["records"][-1]
    missing = {"metrics": {key: value for key, value in _metrics(transmission=0.97).items() if key != "physical_port_fluxes"}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_deltas(baseline, missing)

    nonfinite = {"metrics": {**_metrics(transmission=0.97), "total_transmission": math.nan}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_deltas(baseline, nonfinite)
