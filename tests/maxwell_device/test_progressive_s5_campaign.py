from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts/run_progressive_s5_qualification.py"


def _module():
    spec = importlib.util.spec_from_file_location("run_progressive_s5", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_selection_freezes_exact_central_candidates_scope_and_budget():
    s5 = _module()
    selection = s5.build_qualification_selection()

    assert selection["candidates"]["s2-single-waveguide"]["case_id"] == "s2-symmetric-taper"
    assert selection["candidates"]["s2-single-waveguide"]["intended_input"] == "in"
    assert selection["candidates"]["s2-single-waveguide"]["function_target"] == "stable-single-channel-transmission"
    assert selection["candidates"]["s3-2x2"]["case_id"] == "s3-varying-gap-coupler"
    assert selection["candidates"]["s3-2x2"]["intended_input"] == "a_in"
    assert selection["candidates"]["s3-2x2"]["function_target"] is None
    assert selection["omitted_families"] == {"s3-1x2": "no eligible object"}
    assert selection["planned_initial_solves"] == 4
    assert selection["maximum_third_grid_checks"] == 2
    assert selection["maximum_identical_retries"] == 2
    assert selection["hard_invocation_limit"] == 24


def test_reuse_ledger_pins_existing_files_and_bundle_hashes():
    s5 = _module()
    selection = s5.build_qualification_selection()
    audit = s5.verify_reuse_ledger(selection)

    assert audit["passed"] is True
    assert audit["stable_source_commit"] == "ae5606ad4bdc2be508ae649107e0a501627cafa8"
    assert audit["s2_taper_grid_resolutions"] == [18, 22]
    assert audit["s3_intended_grid_resolutions"] == [14, 18, 22]
    assert audit["s3_screening_columns"] == ["b_in", "a_out", "b_out"]
    assert all(len(item["sha256"]) == 64 for item in selection["reuse_ledger"])


def test_reuse_ledger_includes_every_selected_candidate_ofat_bundle():
    s5 = _module()
    selection = s5.build_qualification_selection()
    ofat = [
        entry
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat"
    ]

    assert {
        entry["condition"]
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat" and entry["case_id"] == "s2-symmetric-taper"
    } == {
        "pml-low", "pml-high", "padding-low", "padding-high", "monitor-minus",
        "monitor-plus", "decay-strict", "sampling-129", "sampling-513",
    }
    assert {
        entry["condition"]
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat" and entry["case_id"] == "s3-varying-gap-coupler"
    } == {
        "pml-low", "pml-high", "padding-low", "padding-high", "monitor-near",
        "monitor-far", "decay-strict", "sampling-193", "sampling-769",
    }
    assert all(len(entry["sha256"]) == 64 for entry in ofat)


def test_reuse_ledger_detects_changed_declared_bundle_member(tmp_path):
    s5 = _module()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    member = bundle / "result.json"
    member.write_text('{"value": 1}\n', encoding="utf-8")
    manifest = bundle / "manifest.json"
    manifest.write_text(json.dumps({
        "fingerprint": "synthetic-fingerprint",
        "files": [{"path": "result.json", "sha256": s5.sha256_file(member)}],
    }), encoding="utf-8")
    entry = s5._bundle_entry("synthetic", "ofat", {
        "case_id": "synthetic", "condition": "test", "resolution": 1,
        "result_directory": str(bundle),
    })
    member.write_text('{"value": 2}\n', encoding="utf-8")

    audit = s5.verify_reuse_ledger({"reuse_ledger": [entry]})

    assert audit["passed"] is False
    assert any("bundle member hash changed" in error for error in audit["errors"])


@pytest.mark.parametrize("field", ["eligible", "geometry_representation_stable"])
def test_stage_entry_validator_rejects_ineligible_or_unstable_candidates(field):
    s5 = _module()
    stage_selection = s5.read_json(s5.S4_SELECTION)
    invalid = json.loads(json.dumps(stage_selection))
    invalid["selected_families"]["s2-single-waveguide"][field] = False

    with pytest.raises(RuntimeError, match=field):
        s5.validate_stage_entry_selection(invalid)


def test_freeze_selection_rejects_a_different_second_write(tmp_path):
    s5 = _module()
    path = tmp_path / "selection.json"
    selection = s5.build_qualification_selection()

    s5.freeze_selection(path, selection)
    s5.freeze_selection(path, selection)

    changed = dict(selection)
    changed["hard_invocation_limit"] = 25
    try:
        s5.freeze_selection(path, changed)
    except RuntimeError as error:
        assert str(error) == "qualification selection is immutable"
    else:
        raise AssertionError("changed selection must be rejected")


def test_initial_schedule_is_exact_four_solve_contract():
    s5 = _module()
    tasks = s5.build_initial_tasks(s5.build_qualification_selection())

    assert [(t.family_id, t.active_input, t.resolution) for t in tasks] == [
        ("s2-single-waveguide", "out", 22),
        ("s3-2x2", "b_in", 18),
        ("s3-2x2", "a_out", 18),
        ("s3-2x2", "b_out", 18),
    ]


@pytest.mark.parametrize("active_input", ["a_out", "b_out"])
def test_s3_output_source_tasks_reuse_reflected_builder_with_inward_reference_plane(active_input):
    s5 = _module()
    s3 = s5._stage_module("run_progressive_s3_two_waveguide.py")
    task = next(
        task for task in s5.build_initial_tasks(s5.build_qualification_selection())
        if task.active_input == active_input
    )
    expected = s3._source_column_record(
        s3.build_device_records()["s3-varying-gap-coupler"], active_input
    )
    expected["solver"]["resolution"] = 18

    assert task.record["geometry"] == expected["geometry"]
    assert task.record["ports"] == expected["ports"]
    active_port = next(port for port in task.record["ports"] if port["name"] == active_input)
    expected_active = next(port for port in expected["ports"] if port["name"] == active_input)
    assert active_port["direction"] == "toward_device"
    assert active_port["tangent"] == [1.0, 0.0]
    assert active_port["position_um"] == expected_active["position_um"]


def test_third_grid_ranking_is_bounded_and_tie_breaks_by_port_order():
    s5 = _module()
    decisions = {
        "b_in": {"converged": True, "reciprocity_score": 0.004},
        "a_out": {"converged": True, "reciprocity_score": 0.009},
        "b_out": {"converged": True, "reciprocity_score": 0.009},
    }

    tasks = s5.rank_third_grid_tasks(decisions, s5.build_qualification_selection())

    assert [(t.active_input, t.resolution) for t in tasks] == [
        ("a_out", 14), ("b_out", 14),
    ]


def test_third_grid_ranking_uses_frozen_cap_and_only_complementary_columns():
    s5 = _module()
    selection = s5.build_qualification_selection()
    selection["maximum_third_grid_checks"] = 99
    tasks = s5.rank_third_grid_tasks({
        "a_in": {"converged": True, "reciprocity_score": 99.0},
        "unknown": {"converged": True, "reciprocity_score": 98.0},
        "b_in": {"converged": True, "reciprocity_score": 0.003},
        "a_out": {"converged": True, "reciprocity_score": 0.002},
        "b_out": {"converged": True, "reciprocity_score": 0.001},
    }, selection)

    assert [task.active_input for task in tasks] == ["b_in", "a_out"]


def test_claims_enforce_24_run_limit_and_reconcile_interruption(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 23})

    assert s5.claim_invocation(tmp_path, manifest, task, hard_limit=24) == 24
    rows = s5.reconcile_claim_rows(tmp_path, [])
    assert rows[0]["status"] == "failed"
    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s5.claim_invocation(tmp_path, manifest, task._replace(condition="retry-1"), hard_limit=24)


def test_retry_tasks_only_retry_solver_invocation_failures_twice():
    s5 = _module()
    rows = [
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "source-b_in", "active_input": "b_in", "resolution": 18,
            "failure_class": "solver-invocation-failure", "retry_count": 0,
        },
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "source-a_out", "active_input": "a_out", "resolution": 18,
            "failure_class": "grid-sensitive", "retry_count": 0,
        },
        {
            "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
            "condition": "reverse-out", "active_input": "out", "resolution": 22,
            "failure_class": "solver-invocation-failure", "retry_count": 2,
        },
    ]

    tasks = s5.build_retry_tasks(rows, s5.build_qualification_selection())

    assert [(task.active_input, task.condition) for task in tasks] == [("b_in", "retry-1")]


def test_retry_tasks_resume_the_second_and_final_identical_attempt():
    s5 = _module()
    rows = [{
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": "retry-1", "active_input": "b_in", "resolution": 18,
        "failure_class": "solver-invocation-failure",
    }]

    tasks = s5.build_retry_tasks(rows, s5.build_qualification_selection())

    assert [(task.active_input, task.condition) for task in tasks] == [("b_in", "retry-2")]


def test_retry_tasks_apply_frozen_per_task_and_campaign_wide_caps():
    s5 = _module()
    selection = s5.build_qualification_selection()
    selection["maximum_identical_retries"] = 99
    rows = [
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "source-b_in", "active_input": "b_in", "resolution": 18,
            "failure_class": "solver-invocation-failure",
        },
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "retry-1", "active_input": "a_out", "resolution": 18,
            "failure_class": "solver-invocation-failure",
        },
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "source-b_out", "active_input": "b_out", "resolution": 18,
            "failure_class": "solver-invocation-failure",
        },
        {
            "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
            "condition": "retry-2", "active_input": "out", "resolution": 22,
            "failure_class": "solver-invocation-failure",
        },
    ]

    tasks = s5.build_retry_tasks(rows, selection)

    assert [(task.active_input, task.condition) for task in tasks] == [
        ("b_in", "retry-1"), ("a_out", "retry-2"),
    ]


def _column_row(*, transmission: float, phase: float, overlap: float):
    return {
        "total_transmission": transmission,
        "reflectance": 0.001,
        "mode_purity": 0.99,
        "power_balance_residual": 0.009,
        "insertion_loss_db": 0.03,
        "corrected_phase_rad": phase,
        "split_fractions": {"a_out": 0.8, "b_out": 0.2},
        "normalized_imbalance": 0.6,
        "field_overlap": overlap,
        "channel_signature": "bands-1-4",
    }


def test_two_grid_columns_gate_every_declared_metric():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=1.0)
    high = _column_row(transmission=0.995, phase=0.12, overlap=0.995)
    accepted = s5.evaluate_s_column(low, high)
    assert accepted["status"] == "accepted"
    assert accepted["converged"] is True

    bad = _column_row(transmission=0.950, phase=0.30, overlap=0.95)
    rejected = s5.evaluate_s_column(low, bad)
    assert rejected["status"] == "grid-sensitive"
    assert "transmission drift exceeds 0.02" in rejected["failure_reasons"]
    assert "corrected phase drift exceeds 0.05 rad" in rejected["failure_reasons"]
    assert "field overlap below 0.98" in rejected["failure_reasons"]


def test_labels_never_upgrade_coupler_to_function_or_all_column_qualification():
    s5 = _module()
    decision = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=True,
        coupler_ofat_passed=True,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )
    assert decision["s2-single-waveguide"]["function_qualified"] is True
    assert decision["s3-2x2"]["function_qualified"] is False
    assert decision["s3-2x2"]["intended_input_status"] == "numerically-qualified"
    assert decision["s3-2x2"]["matrix_status"] == "converged-physical-port-band-1-s-matrix"
    assert decision["s3-2x2"]["all_column_numerically_qualified"] is False
    assert decision["s3-2x2"]["full_scattering_operator_unitary"] is False


def test_any_ofat_failure_stops_candidate_upgrade():
    s5 = _module()
    decision = s5.evaluate_qualification(
        taper_ofat_passed=False,
        taper_reverse_passed=True,
        coupler_ofat_passed=False,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )
    assert decision["s2-single-waveguide"]["status"] == "ofat-failed"
    assert decision["s2-single-waveguide"]["function_qualified"] is False
    assert decision["s3-2x2"]["intended_input_status"] == "ofat-failed"
