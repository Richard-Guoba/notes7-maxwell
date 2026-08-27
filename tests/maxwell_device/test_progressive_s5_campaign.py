from __future__ import annotations

import csv
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

import numpy as np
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
    for index in range(23):
        _write_started_claim(s5, tmp_path, index)

    assert s5.claim_invocation(tmp_path, manifest, task, hard_limit=24) == 24
    rows = s5.reconcile_claim_rows(tmp_path, [])
    assert rows[0]["status"] == "failed"
    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s5.claim_invocation(tmp_path, manifest, task._replace(condition="retry-1"), hard_limit=24)


def _write_started_claim(s5, output, index):
    s5.write_json(output / "invocation-claims" / f"{index:064x}.json", {
        "schema_version": 1,
        "family_id": "s3-2x2",
        "case_id": "s3-varying-gap-coupler",
        "condition": f"synthetic-{index}",
        "active_input": f"port-{index}",
        "resolution": 18,
        "claimed_unix": float(index),
        "state": "started",
    })


def test_execute_repairs_stale_manifest_from_claims_and_refuses_25th(tmp_path):
    s5 = _module()
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {
        "campaign_id": s5.STUDY_ID,
        "solver_invocations": 23,
        "hard_invocation_limit": 24,
    })
    for index in range(24):
        _write_started_claim(s5, tmp_path, index)
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    called = False

    def solve(_task):
        nonlocal called
        called = True
        return {"status": "accepted"}

    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s5.execute_tasks(tmp_path, manifest_path, [task], solve)

    assert called is False
    assert s5.read_json(manifest_path)["solver_invocations"] == 24


def test_execute_rejects_more_than_24_durable_claims_before_solver(tmp_path):
    s5 = _module()
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {
        "campaign_id": s5.STUDY_ID,
        "solver_invocations": 0,
        "hard_invocation_limit": 24,
    })
    for index in range(25):
        _write_started_claim(s5, tmp_path, index)
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    called = False

    def solve(_task):
        nonlocal called
        called = True
        return {"status": "accepted"}

    with pytest.raises(RuntimeError, match="exceed the hard limit"):
        s5.execute_tasks(tmp_path, manifest_path, [task], solve)

    assert called is False


@pytest.mark.parametrize("malformation", ["duplicate", "missing-active-input"])
def test_claim_count_reconciliation_rejects_ambiguous_claim_evidence(
    tmp_path, malformation
):
    s5 = _module()
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {
        "campaign_id": s5.STUDY_ID,
        "solver_invocations": 0,
    })
    _write_started_claim(s5, tmp_path, 1)
    first = s5.read_json(
        tmp_path / "invocation-claims" / f"{1:064x}.json"
    )
    if malformation == "duplicate":
        s5.write_json(
            tmp_path / "invocation-claims" / f"{2:064x}.json", first
        )
    else:
        first.pop("active_input")
        s5.write_json(
            tmp_path / "invocation-claims" / f"{1:064x}.json", first
        )

    with pytest.raises(RuntimeError, match="claim"):
        s5.reconcile_invocation_count(tmp_path, manifest_path, 24)


def test_claim_count_reconciliation_rejects_manifest_ahead_of_ledger(tmp_path):
    s5 = _module()
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {"solver_invocations": 1})

    with pytest.raises(RuntimeError, match="exceeds the durable claim count"):
        s5.reconcile_invocation_count(tmp_path, manifest_path, 24)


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

    assert [(task.active_input, task.condition) for task in tasks] == [
        ("b_in", "retry-b_in-1")
    ]


def test_retry_tasks_resume_the_second_and_final_identical_attempt():
    s5 = _module()
    rows = [{
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": "retry-1", "active_input": "b_in", "resolution": 18,
        "failure_class": "solver-invocation-failure",
    }]

    tasks = s5.build_retry_tasks(rows, s5.build_qualification_selection())

    assert [(task.active_input, task.condition) for task in tasks] == [
        ("b_in", "retry-b_in-2")
    ]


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
        ("b_in", "retry-b_in-1"), ("a_out", "retry-a_out-2"),
    ]


def test_retry_conditions_are_unique_for_different_active_inputs():
    s5 = _module()
    rows = [
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": f"source-{port}", "active_input": port,
            "resolution": 18, "failure_class": "solver-invocation-failure",
        }
        for port in ("b_in", "a_out")
    ]

    tasks = s5.build_retry_tasks(rows, s5.build_qualification_selection())

    assert [(task.active_input, task.condition) for task in tasks] == [
        ("b_in", "retry-b_in-1"),
        ("a_out", "retry-a_out-1"),
    ]


def test_active_input_retry_condition_resumes_the_next_attempt():
    s5 = _module()
    rows = [{
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": "retry-b_in-1", "active_input": "b_in",
        "resolution": 18, "failure_class": "solver-invocation-failure",
    }]

    tasks = s5.build_retry_tasks(rows, s5.build_qualification_selection())

    assert [(task.active_input, task.condition) for task in tasks] == [
        ("b_in", "retry-b_in-2"),
    ]


def test_retry_orchestration_creates_unique_durable_port_evidence(tmp_path):
    s5 = _module()
    selection = s5.build_qualification_selection()
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {
        "campaign_id": s5.STUDY_ID,
        "solver_invocations": 0,
        "hard_invocation_limit": 24,
    })
    failed = []
    for task in [
        task for task in s5.build_initial_tasks(selection)
        if task.active_input in {"b_in", "a_out"}
    ]:
        s5.claim_invocation(tmp_path, manifest_path, task, hard_limit=24)
        row = s5._normalize_task_row(task, {"status": "failed"})
        s5.complete_invocation_claim(tmp_path, task, row)
        failed.append(row)
    s5.write_json(tmp_path / "summary.json", {
        "schema_version": 1, "campaign_id": s5.STUDY_ID, "runs": failed,
    })

    s5._execute_eligible_retries(
        tmp_path, manifest_path, selection,
        lambda _task: {"status": "accepted"},
    )

    claims = [
        s5.read_json(path)
        for path in sorted((tmp_path / "invocation-claims").glob("*.json"))
    ]
    assert {claim["condition"] for claim in claims if claim["condition"].startswith("retry-")} == {
        "retry-b_in-1", "retry-a_out-1",
    }
    assert len({claim["active_input"] for claim in claims if claim["condition"].startswith("retry-")}) == 2


def _modal_ledger(name: str, *, evanescent_band: int | None = None):
    return {
        "port_name": name,
        "configured_bands": [1, 2, 3, 4],
        "band_records": [
            {
                "band_index": band,
                "classification": "evanescent" if band == evanescent_band else "propagating",
                "incoming_direction_index": 0,
                "outgoing_direction_index": 1,
                "forward_power": 1.0 if band == 1 else 0.0,
            }
            for band in (1, 2, 3, 4)
        ],
        "search_complete": True,
        "coverage_consistent": True,
        "forward_modal_total": 1.0,
    }


def _column_row(*, transmission: float, phase: float, overlap: float):
    ports = ["a_in", "b_in", "a_out", "b_out"]
    return {
        "measurement_valid": True,
        "total_transmission": transmission,
        "reflectance": 0.001,
        "mode_purity": 0.99,
        "power_balance_residual": 0.009,
        "power_overshoot": 0.0,
        "insertion_loss_db": 0.03,
        "field_decay_ratio": 0.0005,
        "mode_purity_usable": True,
        "nonnegative_reflection_accepted": True,
        "nonnegative_output_fluxes_accepted": True,
        "modal_search_complete": True,
        "modal_coverage_consistent": True,
        "expected_physical_ports": ports,
        "port_modal_ledgers": {port: _modal_ledger(port) for port in ports},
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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("measurement_valid", False),
        ("power_overshoot", 0.01),
        ("field_decay_ratio", 0.002),
        ("mode_purity_usable", False),
        ("nonnegative_reflection_accepted", False),
        ("nonnegative_output_fluxes_accepted", False),
        ("modal_search_complete", False),
        ("modal_coverage_consistent", False),
        ("port_modal_ledgers", {}),
    ],
)
def test_s_column_fails_closed_on_invalid_mandatory_measurement_evidence(field, value):
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    low[field] = high[field] = value

    decision = s5.evaluate_s_column(low, high)

    assert decision["status"] == "measurement-invalid"
    assert decision["measurement_valid"] is False


@pytest.mark.parametrize(
    "field",
    ("power_balance_residual", "mode_purity", "power_overshoot", "field_decay_ratio"),
)
def test_s_column_fails_closed_when_an_absolute_observable_is_missing(field):
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    high.pop(field)

    decision = s5.evaluate_s_column(low, high)

    assert decision["status"] == "measurement-invalid"
    assert decision["measurement_valid"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("power_balance_residual", 0.03),
        ("mode_purity", 0.94),
    ],
)
def test_s_column_rejects_failed_absolute_physical_metrics(field, value):
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    low[field] = high[field] = value

    decision = s5.evaluate_s_column(low, high)

    assert decision["status"] == "rejected-physics"
    assert decision["converged"] is True


def test_s_column_rejects_incomplete_or_directionally_invalid_modal_ledger():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    incomplete = deepcopy(low)
    incomplete["port_modal_ledgers"]["a_in"]["band_records"].pop()
    invalid_direction = deepcopy(low)
    invalid_direction["port_modal_ledgers"]["a_in"]["band_records"][0]["outgoing_direction_index"] = 0

    assert s5.evaluate_s_column(low, incomplete)["status"] == "measurement-invalid"
    assert s5.evaluate_s_column(low, invalid_direction)["status"] == "measurement-invalid"


@pytest.mark.parametrize(
    ("field", "low_value", "high_value", "reason"),
    [
        ("total_transmission", 0.99, 0.96, "transmission drift exceeds 0.02"),
        ("reflectance", 0.001, 0.03, "reflectance drift exceeds 0.02"),
        ("mode_purity", 0.99, 0.96, "mode purity drift exceeds 0.02"),
        ("power_balance_residual", 0.009, 0.035, "power balance residual drift exceeds 0.02"),
        ("insertion_loss_db", 0.03, 0.09, "insertion loss drift exceeds 0.05"),
        ("corrected_phase_rad", 0.10, 0.17, "corrected phase drift exceeds 0.05 rad"),
        ("split_fractions", {"a_out": 0.8, "b_out": 0.2}, {"a_out": 0.77, "b_out": 0.23}, "split fraction drift exceeds 0.02"),
        ("normalized_imbalance", 0.6, 0.63, "normalized imbalance drift exceeds 0.02"),
    ],
)
def test_s_column_gates_every_declared_grid_metric(field, low_value, high_value, reason):
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    low[field], high[field] = low_value, high_value

    decision = s5.evaluate_s_column(low, high)

    assert decision["status"] == "grid-sensitive"
    assert reason in decision["failure_reasons"]


def test_s_column_gates_overlap_and_nonempty_identical_channel_signatures():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    for field, value, status in (
        ("field_overlap", 0.97, "grid-sensitive"),
        ("channel_signature", "", "measurement-invalid"),
        ("channel_signature", "other-bands", "grid-sensitive"),
    ):
        high = deepcopy(low)
        high[field] = value
        decision = s5.evaluate_s_column(low, high)
        assert decision["status"] == status


def test_s_column_wraps_phase_differences_before_gating():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=3.13, overlap=0.995)
    high = _column_row(transmission=0.990, phase=-3.14, overlap=0.995)

    decision = s5.evaluate_s_column(low, high)

    assert decision["status"] == "accepted"
    assert decision["corrected_phase_drift_rad"] == pytest.approx(0.013185307, abs=1e-7)


def _taper_row(*, active_input: str, resolution: int = 22):
    row = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    row.pop("split_fractions")
    row.pop("normalized_imbalance")
    row["expected_physical_ports"] = ["in", "out"]
    row["port_modal_ledgers"] = {
        "in": _modal_ledger("in"),
        "out": _modal_ledger("out"),
    }
    row.update({
        "active_input": active_input,
        "resolution": resolution,
        "internal_field_overlap": 0.0,
    })
    return row


def _taper_pair():
    forward = _taper_row(active_input="in")
    reverse = _taper_row(active_input="out")
    forward["s_parameters"] = {"out:1,in:1": {"real": 0.8, "imag": 0.1}}
    reverse["s_parameters"] = {"in:1,out:1": {"real": 0.8, "imag": 0.1}}
    return forward, reverse


def test_reverse_taper_accepts_exact_r22_mapped_reciprocal_propagation():
    s5 = _module()
    forward, reverse = _taper_pair()

    decision = s5.evaluate_reverse_taper(forward, reverse)

    assert decision["status"] == "accepted"
    assert decision["passed"] is True
    assert decision["port_mapping"] == {"in": "out", "out": "in"}
    assert decision["reciprocal_propagation_error"] == pytest.approx(0.0)
    assert decision["internal_field_overlap"] == 0.0
    assert decision["scope"] == "R22 mapped-port reciprocal single-waveguide propagation"


@pytest.mark.parametrize(
    ("row_name", "field", "value"),
    [
        ("forward", "resolution", 18),
        ("reverse", "resolution", 18),
        ("forward", "active_input", "out"),
        ("reverse", "active_input", "in"),
        ("forward", "active_input", None),
        ("reverse", "power_overshoot", 0.01),
        ("forward", "field_decay_ratio", 0.002),
        ("reverse", "mode_purity_usable", False),
    ],
)
def test_reverse_taper_rejects_wrong_mapping_or_missing_measurement_evidence(row_name, field, value):
    s5 = _module()
    forward, reverse = _taper_pair()
    target = forward if row_name == "forward" else reverse
    if value is None:
        target.pop(field)
    else:
        target[field] = value

    decision = s5.evaluate_reverse_taper(forward, reverse)

    assert decision["status"] == "measurement-invalid"
    assert decision["passed"] is False


def test_reverse_taper_rejects_nonphysical_rows_even_when_their_values_match():
    s5 = _module()
    forward, reverse = _taper_pair()
    forward["power_balance_residual"] = reverse["power_balance_residual"] = 0.03

    decision = s5.evaluate_reverse_taper(forward, reverse)

    assert decision["status"] == "rejected-physics"
    assert decision["passed"] is False


@pytest.mark.parametrize(
    ("forward_amplitude", "reverse_amplitude", "reason"),
    [
        ((0.8, 0.1), (0.8125, 0.1), "mapped-port power reciprocity difference exceeds 0.02"),
        ((0.8, 0.1), (0.8, -0.1), "mapped-port reciprocal propagation difference exceeds 0.02"),
    ],
)
def test_reverse_taper_gates_power_and_complex_reciprocity_independently(forward_amplitude, reverse_amplitude, reason):
    s5 = _module()
    forward, reverse = _taper_pair()
    forward["s_parameters"]["out:1,in:1"] = {"real": forward_amplitude[0], "imag": forward_amplitude[1]}
    reverse["s_parameters"]["in:1,out:1"] = {"real": reverse_amplitude[0], "imag": reverse_amplitude[1]}

    decision = s5.evaluate_reverse_taper(forward, reverse)

    assert decision["status"] == "grid-sensitive"
    assert reason in decision["failure_reasons"]


def test_s_column_requires_exact_explicit_physical_port_ledger_coverage():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    missing_port = deepcopy(low)
    missing_port["port_modal_ledgers"].pop("b_out")
    extra_port = deepcopy(low)
    extra_port["port_modal_ledgers"]["unexpected"] = _modal_ledger("unexpected")
    no_expected_ports = deepcopy(low)
    no_expected_ports.pop("expected_physical_ports")

    for invalid in (missing_port, extra_port, no_expected_ports):
        decision = s5.evaluate_s_column(low, invalid)
        assert decision["status"] == "measurement-invalid"


def test_s_column_accepts_evanescent_requested_bands_and_rejects_malformed_ledger_values():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    high["port_modal_ledgers"]["a_out"] = _modal_ledger("a_out", evanescent_band=4)
    assert s5.evaluate_s_column(low, high)["status"] == "accepted"

    configured_none = deepcopy(low)
    configured_none["port_modal_ledgers"]["a_in"]["configured_bands"] = None
    duplicated_band = deepcopy(low)
    duplicated_band["port_modal_ledgers"]["a_in"]["configured_bands"] = [1, 1, 2, 3, 4]
    non_mapping = deepcopy(low)
    non_mapping["port_modal_ledgers"]["a_in"] = None
    invalid_classification = deepcopy(low)
    invalid_classification["port_modal_ledgers"]["a_in"]["band_records"][0]["classification"] = "unknown"
    for invalid in (configured_none, duplicated_band, non_mapping, invalid_classification):
        assert s5.evaluate_s_column(low, invalid)["status"] == "measurement-invalid"


def _matrix_rows():
    ports = ["a_in", "b_in", "a_out", "b_out"]
    matrix = np.asarray([
        [0.1, 0.2, 0.2, 0.2],
        [0.2, 0.1, 0.2, 0.2],
        [0.2, 0.2, 0.1, 0.2],
        [0.2, 0.2, 0.2, 0.1],
    ], dtype=complex)
    rows = []
    for column, source in enumerate(ports):
        rows.append({
            "active_input": source,
            "resolution": 22,
            "s_parameters": {
                f"{output}:1,{source}:1": {
                    "real": float(matrix[row, column].real),
                    "imag": float(matrix[row, column].imag),
                }
                for row, output in enumerate(ports)
            },
        })
    return rows, matrix


def test_grid_s_matrix_reuses_s3_port_order_diagnostics_and_scope():
    s5 = _module()
    rows, expected = _matrix_rows()

    record = s5.assemble_grid_s_matrix(rows, 22)

    assert record["resolution"] == 22
    assert record["port_order"] == ["a_in", "b_in", "a_out", "b_out"]
    assert np.allclose(record["matrix"], expected)
    assert record["diagnostics"]["passed"] is True
    assert record["diagnostics"]["scope"] == "physical-port band-1 single-grid screening submatrix"
    assert record["scope"] == "physical-port band-1 common-gauge S matrix"


def test_grid_s_matrix_rejects_missing_or_duplicate_columns():
    s5 = _module()
    rows, _matrix = _matrix_rows()

    with pytest.raises(ValueError, match="requires exactly one column per physical port"):
        s5.assemble_grid_s_matrix(rows[:-1], 22)
    with pytest.raises(ValueError, match="multiple S-matrix columns for a_in"):
        s5.assemble_grid_s_matrix(rows + [deepcopy(rows[0])], 22)


def test_reciprocity_contributions_return_each_complementary_column_worst_pair_error():
    s5 = _module()
    rows, _matrix = _matrix_rows()
    record = s5.assemble_grid_s_matrix(rows, 22)
    record["matrix"][2, 1] = 0.6
    record["matrix"][1, 2] = 0.5

    contributions = s5.reciprocity_contributions(record)

    assert contributions == {
        "b_in": pytest.approx(0.11),
        "a_out": pytest.approx(0.11),
        "b_out": pytest.approx(0.0),
    }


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


def test_coupler_intended_input_and_matrix_labels_are_independent():
    s5 = _module()
    intended_only = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=True,
        coupler_ofat_passed=True,
        coupler_columns_converged=False,
        matrix_diagnostics_passed=False,
    )
    ofat_stopped = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=True,
        coupler_ofat_passed=False,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )

    assert intended_only["s3-2x2"]["intended_input_status"] == "numerically-qualified"
    assert intended_only["s3-2x2"]["matrix_status"] == "not-qualified-physical-port-band-1-s-matrix"
    assert ofat_stopped["s3-2x2"]["intended_input_status"] == "ofat-failed"
    assert ofat_stopped["s3-2x2"]["matrix_status"] == "ofat-failed"


@pytest.mark.parametrize("taper_ofat_passed,taper_reverse_passed", [(False, True), (True, False), (False, False)])
def test_taper_function_label_requires_both_ofat_and_reverse_evidence(taper_ofat_passed, taper_reverse_passed):
    s5 = _module()

    decision = s5.evaluate_qualification(
        taper_ofat_passed=taper_ofat_passed,
        taper_reverse_passed=taper_reverse_passed,
        coupler_ofat_passed=True,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )

    assert decision["s2-single-waveguide"]["function_qualified"] is False


@pytest.mark.parametrize("taper_ofat_passed", [True, False])
def test_taper_measurement_invalid_label_precedes_reciprocity_and_ofat_labels(taper_ofat_passed):
    s5 = _module()

    decision = s5.evaluate_qualification(
        taper_ofat_passed=taper_ofat_passed,
        taper_reverse_passed=False,
        taper_reverse_status="measurement-invalid",
        coupler_ofat_passed=True,
        coupler_columns_converged=False,
        matrix_diagnostics_passed=True,
    )

    assert decision["s2-single-waveguide"]["status"] == "measurement-invalid"
    assert decision["s2-single-waveguide"]["function_qualified"] is False


def test_taper_valid_but_nonreciprocal_evidence_keeps_reciprocity_failure_label():
    s5 = _module()

    decision = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=False,
        taper_reverse_status="grid-sensitive",
        coupler_ofat_passed=True,
        coupler_columns_converged=False,
        matrix_diagnostics_passed=True,
    )

    assert decision["s2-single-waveguide"]["status"] == "reverse-reciprocity-failed"


def test_taper_measurement_invalid_status_blocks_upgrade_even_if_pass_bit_is_inconsistent():
    s5 = _module()

    decision = s5.evaluate_qualification(
        taper_ofat_passed=True,
        taper_reverse_passed=True,
        taper_reverse_status="measurement-invalid",
        coupler_ofat_passed=True,
        coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
    )

    assert decision["s2-single-waveguide"]["status"] == "measurement-invalid"
    assert decision["s2-single-waveguide"]["function_qualified"] is False
    assert decision["s2-single-waveguide"]["numerically_qualified"] is False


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


def test_preflight_freezes_selection_and_four_inputs_without_claims(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"

    assert s5.main(["--output", str(output), "--preflight-only"]) == 0

    manifest = json.loads((output / "campaign-manifest.json").read_text())
    frozen = json.loads((output / "qualification-selection.json").read_text())
    assert manifest["status"] == "preflight_passed"
    assert manifest["solver_invocations"] == 0
    assert manifest["planned_initial_solves"] == 4
    assert frozen == s5.build_qualification_selection()
    assert len(list((output / "inputs" / "initial").glob("*.json"))) == 4
    assert not (output / "invocation-claims").exists()


def test_preflight_refuses_changed_frozen_selection(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"
    assert s5.main(["--output", str(output), "--preflight-only"]) == 0
    path = output / "qualification-selection.json"
    changed = json.loads(path.read_text())
    changed["hard_invocation_limit"] = 25
    path.write_text(json.dumps(changed), encoding="utf-8")

    with pytest.raises(RuntimeError, match="immutable"):
        s5.main(["--output", str(output), "--preflight-only"])


def test_resumed_preflight_rejects_an_unexpected_fifth_initial_input(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"
    assert s5.main(["--output", str(output), "--preflight-only"]) == 0
    s5.write_json(output / "inputs" / "initial" / "unexpected.json", {})

    with pytest.raises(RuntimeError, match="initial input"):
        s5.main(["--output", str(output), "--preflight-only"])


def test_resumed_preflight_rejects_a_changed_initial_input(tmp_path):
    s5 = _module()
    output = tmp_path / "s5"
    assert s5.main(["--output", str(output), "--preflight-only"]) == 0
    path = (
        output / "inputs" / "initial" /
        "02-s3-2x2-source-b_in-R18.json"
    )
    changed = s5.read_json(path)
    changed["solver"]["resolution"] = 22
    s5.write_json(path, changed)

    with pytest.raises(RuntimeError, match="initial input"):
        s5.main(["--output", str(output), "--preflight-only"])


@pytest.mark.parametrize(
    "mutation",
    ["position", "tangent", "path-sample", "width", "mode-bands"],
)
def test_task_record_audit_rejects_changed_canonical_port_fields(mutation):
    s5 = _module()
    tasks = s5.build_initial_tasks(s5.build_qualification_selection())
    changed = deepcopy(tasks[1].record)
    port = changed["ports"][1]
    if mutation == "position":
        port["position_um"][0] += 0.125
    elif mutation == "tangent":
        port["tangent"][0] *= -1.0
    elif mutation == "path-sample":
        port["sample_index"] += 1
    elif mutation == "width":
        port["width_um"] += 0.05
    else:
        port["mode_band"]["last"] = 3
    tasks[1] = tasks[1]._replace(record=changed)

    audit = s5._task_record_audit(tasks)

    assert audit["passed"] is False
    assert any(
        "canonical physical-port" in error for error in audit["errors"]
    )


def test_execute_tasks_resumes_and_uses_frozen_record_ports(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[1]
    manifest_path = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest_path, {
        "campaign_id": s5.STUDY_ID,
        "solver_invocations": 0,
        "hard_invocation_limit": 24,
    })
    calls = 0

    def solve(_task):
        nonlocal calls
        calls += 1
        return {
            "status": "accepted",
            "expected_physical_ports": ["observed-only"],
            "port_modal_ledgers": {"observed-only": {}},
        }

    first = s5.execute_tasks(tmp_path, manifest_path, [task], solve)
    resumed = s5.execute_tasks(
        tmp_path,
        manifest_path,
        [task],
        lambda _task: (_ for _ in ()).throw(AssertionError("must resume")),
    )

    expected_ports = [port["name"] for port in task.record["ports"]]
    assert first == resumed
    assert first[0]["expected_physical_ports"] == expected_ports
    assert calls == 1
    assert s5.read_json(manifest_path)["solver_invocations"] == 1


def test_full_campaign_completes_only_after_publication_inventory_verification(
    tmp_path, monkeypatch
):
    s5 = _module()
    output = tmp_path / "s5"
    events = []

    monkeypatch.setattr(
        s5,
        "_solver_adapter",
        lambda _output: lambda _task: {"status": "accepted"},
        raising=False,
    )

    def analyze(_output, _manifest_path, _selection, _solve_task):
        events.append("analyzed")
        manifest = s5.read_json(_manifest_path)
        manifest["solver_invocations"] = 3
        s5.write_json(_manifest_path, manifest)
        return {
            "rows": [],
            "column_decisions": {},
            "matrix_records": {},
            "candidate_decisions": {},
        }

    def publish(_output, **kwargs):
        events.append("published")
        assert kwargs["invocation_count"] == 4
        return []

    def verify(_inventory):
        events.append("verified")

    monkeypatch.setattr(s5, "_analyze_campaign", analyze, raising=False)
    monkeypatch.setattr(s5, "write_campaign_artifacts", publish, raising=False)
    monkeypatch.setattr(s5, "verify_plot_inventory", verify, raising=False)

    assert s5.main(["--output", str(output)]) == 0

    manifest = s5.read_json(output / "campaign-manifest.json")
    assert events == ["analyzed", "published", "verified"]
    assert manifest["status"] == "completed"
    assert manifest["solver_invocations"] == 4
    assert len(list((output / "invocation-claims").glob("*.json"))) == 4


def test_full_cli_refuses_before_solver_when_publication_is_unavailable(
    tmp_path, monkeypatch
):
    s5 = _module()
    output = tmp_path / "s5"
    monkeypatch.setattr(
        s5,
        "_solver_adapter",
        lambda _output: (_ for _ in ()).throw(
            AssertionError("solver must not be activated")
        ),
    )
    monkeypatch.setattr(s5, "write_campaign_artifacts", None)
    monkeypatch.setattr(s5, "verify_plot_inventory", None)

    with pytest.raises(RuntimeError, match="publication interfaces are unavailable"):
        s5.main(["--output", str(output)])

    assert not (output / "invocation-claims").exists()
    assert s5.read_json(output / "campaign-manifest.json")["solver_invocations"] == 0


def test_artifacts_disclose_gates_scope_and_plot_hashes(tmp_path, monkeypatch):
    s5 = _module()
    selection = s5.build_qualification_selection()
    decisions = {
        "s2-single-waveguide": {
            "status": "function-qualified",
            "label": "function-qualified stable single-channel transmission",
        },
        "s3-2x2": {
            "status": "numerically-qualified",
            "label": "numerically-qualified intended-input response",
            "matrix_status": "converged-physical-port-band-1-s-matrix",
        },
    }
    rows = [{
        "family_id": "s2-single-waveguide",
        "case_id": "s2-symmetric-taper",
        "condition": "reverse-out",
        "active_input": "out",
        "resolution": 22,
        "status": "accepted",
        "total_transmission": 0.99,
        "reflectance": 0.001,
        "mode_purity": 0.99,
        "power_balance_residual": 0.009,
        "insertion_loss_db": 0.04,
        "corrected_phase_rad": 0.01,
    }]
    column_decisions = {
        port: {"status": "accepted", "converged": True, "reciprocity_score": 0.001}
        for port in ("a_in", "b_in", "a_out", "b_out")
    }
    identity_real = [[1.0 if row == column else 0.0 for column in range(4)] for row in range(4)]
    zeros = [[0.0 for column in range(4)] for row in range(4)]
    matrix_records = {
        resolution: {
            "resolution": resolution,
            "port_order": ["a_in", "b_in", "a_out", "b_out"],
            "matrix_real": identity_real,
            "matrix_imag": zeros,
            "matrix_magnitude": identity_real,
            "matrix_phase_rad": zeros,
            "diagnostics": {
                "maximum_singular_value": 1.0,
                "maximum_power_reciprocity_difference": 0.0,
                "maximum_complex_reciprocity_difference": 0.0,
                "passed": True,
            },
        }
        for resolution in (18, 22)
    }
    monkeypatch.setattr(
        s5,
        "_verified_publication_state",
        lambda _output, _selection, _rows: {
            "rows": rows, "column_decisions": column_decisions,
            "matrix_records": matrix_records, "candidate_decisions": decisions,
        },
    )

    inventory = s5.write_campaign_artifacts(
        tmp_path,
        selection=selection,
        rows=rows,
        column_decisions=column_decisions,
        matrix_records=matrix_records,
        candidate_decisions=decisions,
        invocation_count=4,
    )

    required = {
        "qualification-summary.json",
        "qualification-gates.csv",
        "qualification-provenance.json",
        "s-matrix-columns.csv",
        "research-report.md",
        "plot-inventory.json",
    }
    assert required <= {path.name for path in tmp_path.iterdir()}
    assert inventory
    assert all(len(item["sha256"]) == 64 for item in inventory)
    report = (tmp_path / "research-report.md").read_text()
    assert "function-qualified stable single-channel transmission" in report
    assert "numerically-qualified intended-input response" in report
    assert "not an all-column numerically-qualified S matrix" in report
    assert "not full scattering-operator unitarity" in report
    stored_inventory = s5.read_json(tmp_path / "plot-inventory.json")
    assert all(item["path"].startswith("plots/") for item in stored_inventory["plots"])
    assert all("source_reuse_ledger" in item for item in stored_inventory["plots"])
    assert all("source_reuse_ledger" in item for item in stored_inventory["unavailable"])


def test_artifact_gate_csv_explains_measurement_invalid_matrix_columns(tmp_path, monkeypatch):
    s5 = _module()
    selection = s5.build_qualification_selection()
    rows = []
    column_decisions = {}
    conditions = {
        "a_in": "grid", "b_in": "source-b_in",
        "a_out": "source-reflected-a_out", "b_out": "source-reflected-b_out",
    }
    for port in s5.PORT_ORDER:
        low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
        high = deepcopy(low)
        high["port_modal_ledgers"][port]["coverage_consistent"] = False
        for resolution, row in ((18, low), (22, high)):
            row.update({
                "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
                "condition": conditions[port], "active_input": port,
                "resolution": resolution,
            })
            rows.append(row)
        column_decisions[port] = s5.evaluate_s_column(low, high)
        assert column_decisions[port]["status"] == "measurement-invalid"
    matrix = [[1.0 if row == column else 0.0 for column in range(4)] for row in range(4)]
    zeros = [[0.0 for _column in range(4)] for _row in range(4)]
    matrix_records = {
        resolution: {
            "resolution": resolution, "port_order": list(s5.PORT_ORDER),
            "matrix_real": matrix, "matrix_imag": zeros,
            "matrix_magnitude": matrix, "matrix_phase_rad": zeros,
            "diagnostics": {
                "maximum_singular_value": 1.0,
                "maximum_power_reciprocity_difference": 0.0,
                "maximum_complex_reciprocity_difference": 0.0,
                "passed": True,
            },
            "scope": "physical-port band-1 common-gauge S matrix",
        }
        for resolution in (18, 22)
    }
    candidate_decisions = {
        "s2-single-waveguide": {"status": "measurement-invalid", "function_qualified": False},
        "s3-2x2": {
            "status": "numerically-qualified",
            "intended_input_status": "numerically-qualified",
            "matrix_status": "not-qualified-physical-port-band-1-s-matrix",
            "function_qualified": False,
            "all_column_numerically_qualified": False,
            "full_scattering_operator_unitary": False,
        },
    }
    trusted = {
        "rows": rows, "column_decisions": column_decisions,
        "matrix_records": matrix_records, "candidate_decisions": candidate_decisions,
    }
    monkeypatch.setattr(
        s5, "_verified_publication_state",
        lambda _output, _selection, _rows: trusted,
    )

    s5.write_campaign_artifacts(
        tmp_path, selection=selection, rows=rows,
        column_decisions=column_decisions, matrix_records=matrix_records,
        candidate_decisions=candidate_decisions, invocation_count=4,
    )

    with (tmp_path / "qualification-gates.csv").open(newline="") as stream:
        gates = list(csv.DictReader(stream))
    for port in s5.PORT_ORDER:
        by_metric = {
            gate["gate_metric"]: gate
            for gate in gates if gate["condition_or_column"] == port
        }
        assert by_metric["measurement validity"]["status"] == "failed"
        assert by_metric["R22 modal coverage"]["status"] == "failed"
        assert by_metric["R18/R22 channel identity"]["status"] == "passed"
        assert by_metric["corrected mode-purity usability"]["status"] == "passed"
        assert by_metric["nonnegative flux"]["status"] == "passed"
    assert not any(
        gate["gate_metric"] in {
            "function_qualified", "all_column_numerically_qualified",
            "full_scattering_operator_unitary",
        }
        for gate in gates
    )


def test_plot_inventory_rejects_missing_or_changed_png(tmp_path):
    s5 = _module()
    png = tmp_path / "plots" / "gate-utilization.png"
    png.parent.mkdir()
    png.write_bytes(b"png")
    inventory = [{"path": str(png), "sha256": s5.sha256_file(png)}]

    s5.verify_plot_inventory(inventory)

    png.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="plot inventory hash mismatch"):
        s5.verify_plot_inventory(inventory)


def test_artifact_publication_refuses_unverified_reuse_evidence(tmp_path):
    s5 = _module()
    selection = s5.build_qualification_selection()
    selection["reuse_ledger"][0]["sha256"] = "0" * 64

    with pytest.raises(RuntimeError, match="reuse evidence audit failed"):
        s5.write_campaign_artifacts(
            tmp_path,
            selection=selection,
            rows=[],
            column_decisions={},
            matrix_records={},
            candidate_decisions={},
            invocation_count=0,
        )


def test_reconcile_claim_rows_rejects_cached_row_that_differs_from_completed_claim(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    row = s5._normalize_task_row(task, {"status": "accepted", "total_transmission": 0.99})
    s5.complete_invocation_claim(tmp_path, task, row)
    cached = dict(row)
    cached["total_transmission"] = 0.5

    with pytest.raises(RuntimeError, match="differs from completed durable claim"):
        s5.reconcile_claim_rows(tmp_path, [cached])


def test_ofat_changes_use_matching_family_case_and_resolution_baseline():
    s5 = _module()
    rows = [
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "grid", "active_input": "a_in", "resolution": 18,
            "status": "accepted", "total_transmission": 0.80, "reflectance": 0.10,
            "mode_purity": 0.80, "power_balance_residual": 0.10,
            "insertion_loss_db": 1.0,
        },
        {
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "grid", "active_input": "a_in", "resolution": 22,
            "status": "accepted", "total_transmission": 0.98, "reflectance": 0.01,
            "mode_purity": 0.99, "power_balance_residual": 0.01,
            "insertion_loss_db": 0.1,
        },
    ]
    rows.extend({
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": condition, "active_input": "a_in", "resolution": 22,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "insertion_loss_db": 0.1,
    } for condition in s5.S3_OFAT_CONDITIONS)
    rows.extend({
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": condition, "active_input": "in", "resolution": 18,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "insertion_loss_db": 0.1,
    } for condition in ("R18", *s5.S2_OFAT_CONDITIONS))

    changes, reason = s5._ofat_change_rows(rows)

    assert reason is None
    coupler = next(item for item in changes if item["family"] == "s3-2x2" and item["metric"] == "total_transmission")
    assert coupler["baseline_resolution"] == 22
    assert coupler["change"] == pytest.approx(0.01)


def test_matrix_unavailable_reason_rejects_missing_diagnostics():
    s5 = _module()
    matrix = [[1.0 if row == column else 0.0 for column in range(4)] for row in range(4)]

    reason = s5._matrix_unavailable_reason({
        "port_order": list(s5.PORT_ORDER), "matrix_real": matrix, "matrix_imag": matrix,
        "matrix_magnitude": matrix, "matrix_phase_rad": matrix,
    })

    assert reason == "matrix diagnostics are missing or malformed"


def test_publication_rejects_tampered_supplied_matrix_or_decision(tmp_path, monkeypatch):
    s5 = _module()
    selection = s5.build_qualification_selection()
    trusted = {
        "rows": [], "column_decisions": {}, "matrix_records": {},
        "candidate_decisions": {"s2-single-waveguide": {"status": "trusted"}},
    }
    monkeypatch.setattr(
        s5, "_verified_publication_state", lambda _output, _selection, _rows: trusted,
        raising=False,
    )

    with pytest.raises(RuntimeError, match="supplied matrix records differ"):
        s5.write_campaign_artifacts(
            tmp_path / "matrix", selection=selection, rows=[], column_decisions={},
            matrix_records={18: {}}, candidate_decisions=trusted["candidate_decisions"],
            invocation_count=0,
        )
    with pytest.raises(RuntimeError, match="supplied candidate decisions differ"):
        s5.write_campaign_artifacts(
            tmp_path / "decision", selection=selection, rows=[], column_decisions={},
            matrix_records={}, candidate_decisions={"s2-single-waveguide": {"status": "tampered"}},
            invocation_count=0,
        )


def test_gate_utilization_rows_use_observed_thresholds_and_limit_direction():
    s5 = _module()
    utilization = s5._gate_utilization_rows([
        {"candidate": "s3-2x2", "condition_or_column": "a_in", "gate_metric": "power residual", "observed_value_or_change": "0.01", "threshold": "<= 0.02", "units": "dimensionless", "status": "passed"},
        {"candidate": "s3-2x2", "condition_or_column": "a_in", "gate_metric": "mode purity", "observed_value_or_change": "0.99", "threshold": ">= 0.95", "units": "dimensionless", "status": "passed"},
    ])

    assert utilization == [
        {"label": "a_in: power residual", "utilization": 0.5, "direction": "upper"},
        {"label": "a_in: mode purity", "utilization": pytest.approx(0.95 / 0.99), "direction": "lower"},
    ]


def test_recomputed_taper_decision_uses_same_internal_overlap_as_campaign(monkeypatch):
    s5 = _module()
    forward, reverse = _taper_pair()
    monkeypatch.setattr(s5, "_stage_module", lambda _name: type("S2", (), {"_row_overlap": staticmethod(lambda _left, _right: 0.987)})())

    decision = s5._taper_reverse_decision_with_overlap(forward, reverse)

    assert decision["internal_field_overlap"] == pytest.approx(0.987)


def test_completed_retry_supersedes_interrupted_claim_but_active_claim_blocks_publication(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    retry = task._replace(condition="retry-out-1")
    s5.claim_invocation(tmp_path, manifest, retry, hard_limit=24)
    row = s5._normalize_task_row(retry, {"status": "accepted"})
    s5.complete_invocation_claim(tmp_path, retry, row)

    assert [item["condition"] for item in s5.reconcile_claim_rows(tmp_path, [])] == ["retry-out-1"]

    active = task._replace(condition="retry-out-2")
    s5.claim_invocation(tmp_path, manifest, active, hard_limit=24)
    with pytest.raises(RuntimeError, match="unresolved active durable claim"):
        s5._publication_claim_rows(tmp_path)


def test_publication_rejects_superseded_claim_without_completed_retry(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    claim_path = s5._invocation_claim_path(tmp_path, task)
    forged = s5.read_json(claim_path)
    forged.update({"state": "superseded", "superseded_by": "missing-retry.json"})
    s5.write_json(claim_path, forged)

    with pytest.raises(RuntimeError, match="superseded claim does not reference a completed retry"):
        s5._publication_claim_rows(tmp_path)


def test_ofat_gate_rows_never_mark_failed_upstream_check_as_passed(monkeypatch):
    s5 = _module()
    rows = [{
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": condition, "active_input": "in", "resolution": 18,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "field_decay_ratio": 0.0001, "insertion_loss_db": 0.1,
        "corrected_phase_rad": 0.0,
    } for condition in ("R18", *s5.S2_OFAT_CONDITIONS)]
    monkeypatch.setattr(s5, "_ofat_authoritative_checks", lambda *_args: {("s2-single-waveguide", "pml-low"): {"passed": False}})

    gates = s5._gate_rows(rows, {}, {}, {})

    failed = [gate for gate in gates if gate["condition_or_column"].startswith("pml-low")]
    assert failed and all(gate["status"] != "passed" for gate in failed)


def test_ofat_phase_gate_uses_authoritative_monitor_corrected_drift(monkeypatch):
    s5 = _module()
    rows = [{
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": condition, "active_input": "in", "resolution": 18,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "field_decay_ratio": 0.0001, "insertion_loss_db": 0.1,
        "corrected_phase_rad": 0.0 if condition == "R18" else 2.50,
    } for condition in ("R18", *s5.S2_OFAT_CONDITIONS)]
    monkeypatch.setattr(
        s5, "_ofat_authoritative_checks",
        lambda *_args: {("s2-single-waveguide", "monitor-minus"): {
            "corrected_phase_drift_rad": 0.029, "passed": True,
        }},
    )

    gates = s5._gate_rows(rows, {}, {}, {})
    phase = next(gate for gate in gates if gate["condition_or_column"] == "monitor-minus:R18" and gate["gate_metric"] == "OFAT corrected_phase_drift_rad")

    assert phase["observed_value_or_change"] == "0.029"
    assert phase["status"] == "passed"


def test_ofat_missing_required_metric_is_exported_as_unavailable(monkeypatch):
    s5 = _module()
    rows = [{
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": condition, "active_input": "in", "resolution": 18,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "field_decay_ratio": 0.0001, "insertion_loss_db": 0.1,
    } for condition in ("R18", *s5.S2_OFAT_CONDITIONS)]
    next(row for row in rows if row["condition"] == "pml-low").pop("field_decay_ratio")
    monkeypatch.setattr(s5, "_ofat_authoritative_checks", lambda *_args: {})

    gates = s5._gate_rows(rows, {}, {}, {})
    missing = next(gate for gate in gates if gate["condition_or_column"] == "pml-low:R18" and gate["gate_metric"] == "OFAT field_decay_ratio change")

    assert missing["status"] == "unavailable"
    assert missing["observed_value_or_change"] == "unavailable"


def test_publication_rejects_duplicate_claim_identity(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    claim_path = s5._invocation_claim_path(tmp_path, task)
    duplicate_path = claim_path.parent / ("f" * 64 + ".json")
    s5.write_json(duplicate_path, s5.read_json(claim_path))

    with pytest.raises(RuntimeError, match="duplicate invocation claim identity"):
        s5._publication_claim_rows(tmp_path)


def test_publication_accepts_only_the_valid_immediate_retry_chain(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    retry = task._replace(condition=f"retry-{task.active_input}-1")
    s5.claim_invocation(tmp_path, manifest, retry, hard_limit=24)
    row = s5._normalize_task_row(retry, {"status": "accepted"})
    s5.complete_invocation_claim(tmp_path, retry, row)

    assert [item["condition"] for item in s5._publication_claim_rows(tmp_path)] == [retry.condition]


def test_publication_rejects_supersession_to_arbitrary_same_key_claim(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    arbitrary = task._replace(condition="other-completed-attempt")

    with pytest.raises(RuntimeError, match="noncanonical original claim condition"):
        s5.claim_invocation(tmp_path, manifest, arbitrary, hard_limit=24)


def test_publication_rejects_skipped_retry_attempt_in_supersession_chain(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    skipped = task._replace(condition=f"retry-{task.active_input}-2")

    with pytest.raises(RuntimeError, match="retry claim has no immediate predecessor"):
        s5.claim_invocation(tmp_path, manifest, skipped, hard_limit=24)


def test_ofat_missing_coupler_fractions_are_exported_as_unavailable(monkeypatch):
    s5 = _module()
    rows = [{
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": condition, "active_input": "a_in", "resolution": 22,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "field_decay_ratio": 0.0001, "insertion_loss_db": 0.1,
        "normalized_imbalance": 0.5,
    } for condition in ("grid", *s5.S3_OFAT_CONDITIONS)]
    monkeypatch.setattr(s5, "_ofat_authoritative_checks", lambda *_args: {})

    gates = s5._gate_rows(rows, {}, {}, {})
    fractions = [
        gate for gate in gates
        if gate["condition_or_column"] == "pml-low:R22"
        and gate["gate_metric"].startswith("OFAT split_fraction:")
    ]

    assert {gate["gate_metric"] for gate in fractions} == {
        f"OFAT split_fraction:{channel} change"
        for channel in s5._coupler_split_fraction_channels()
    }
    assert all(gate["status"] == "unavailable" for gate in fractions)
    assert all(gate["observed_value_or_change"] == "unavailable" for gate in fractions)


def test_publication_rejects_noncanonical_original_claim_condition(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    claim_path = s5._invocation_claim_path(tmp_path, task)
    forged = s5.read_json(claim_path)
    forged["condition"] = "other-attempt"
    s5.write_json(claim_path, forged)

    with pytest.raises(RuntimeError, match="noncanonical original claim condition"):
        s5._publication_claim_rows(tmp_path)


def test_publication_accepts_two_interrupted_retries_before_completed_terminal(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    retry_one = task._replace(condition=f"retry-{task.active_input}-1")
    retry_two = task._replace(condition=f"retry-{task.active_input}-2")
    s5.claim_invocation(tmp_path, manifest, retry_one, hard_limit=24)
    s5.claim_invocation(tmp_path, manifest, retry_two, hard_limit=24)
    row = s5._normalize_task_row(retry_two, {"status": "accepted"})
    s5.complete_invocation_claim(tmp_path, retry_two, row)

    claims = {
        path.name: s5.read_json(path)
        for path in (tmp_path / "invocation-claims").glob("*.json")
    }
    assert [item["condition"] for item in s5._publication_claim_rows(tmp_path)] == [retry_two.condition]
    assert claims[s5._invocation_claim_path(tmp_path, task).name]["superseded_by"] == s5._invocation_claim_path(tmp_path, retry_one).name
    assert claims[s5._invocation_claim_path(tmp_path, retry_one).name]["superseded_by"] == s5._invocation_claim_path(tmp_path, retry_two).name


def test_publication_rejects_branched_supersession_chain(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    retry_one = task._replace(condition=f"retry-{task.active_input}-1")
    retry_two = task._replace(condition=f"retry-{task.active_input}-2")
    s5.claim_invocation(tmp_path, manifest, retry_one, hard_limit=24)
    s5.claim_invocation(tmp_path, manifest, retry_two, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, retry_two, s5._normalize_task_row(retry_two, {"status": "accepted"}))
    original_path = s5._invocation_claim_path(tmp_path, task)
    forged = s5.read_json(original_path)
    forged["superseded_by"] = s5._invocation_claim_path(tmp_path, retry_two).name
    s5.write_json(original_path, forged)

    with pytest.raises(RuntimeError, match="correctly named later retry"):
        s5._publication_claim_rows(tmp_path)


def test_publication_rejects_retry_gap_even_after_completed_original(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, task, s5._normalize_task_row(task, {"status": "failed"}))
    skipped = task._replace(condition=f"retry-{task.active_input}-2")

    with pytest.raises(RuntimeError, match="retry claim has no immediate predecessor"):
        s5.claim_invocation(tmp_path, manifest, skipped, hard_limit=24)


def test_ofat_partial_shared_coupler_fraction_omission_is_unavailable_per_contract_channel(monkeypatch):
    s5 = _module()
    shared = {"a_out": 0.6, "b_in": 0.1}
    rows = [{
        "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
        "condition": condition, "active_input": "a_in", "resolution": 22,
        "status": "accepted", "total_transmission": 0.99, "reflectance": 0.01,
        "mode_purity": 0.99, "power_balance_residual": 0.01,
        "field_decay_ratio": 0.0001, "insertion_loss_db": 0.1,
        "normalized_imbalance": 0.5, "splitting_fractions": shared,
    } for condition in ("grid", *s5.S3_OFAT_CONDITIONS)]
    monkeypatch.setattr(s5, "_ofat_authoritative_checks", lambda *_args: {})

    gates = s5._gate_rows(rows, {}, {}, {})
    missing = next(gate for gate in gates if gate["condition_or_column"] == "pml-low:R22" and gate["gate_metric"] == "OFAT split_fraction:b_out change")

    assert missing["status"] == "unavailable"
    assert missing["observed_value_or_change"] == "unavailable"


def test_claim_invocation_refuses_retry_three_and_out_of_order_retry(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})

    with pytest.raises(RuntimeError, match="immediate predecessor"):
        s5.claim_invocation(tmp_path, manifest, task._replace(condition=f"retry-{task.active_input}-1"), hard_limit=24)
    with pytest.raises(RuntimeError, match="exceeds the maximum"):
        s5.claim_invocation(tmp_path, manifest, task._replace(condition=f"retry-{task.active_input}-3"), hard_limit=24)


def test_claim_invocation_enforces_the_global_two_retry_budget(tmp_path):
    s5 = _module()
    tasks = s5.build_initial_tasks(s5.build_qualification_selection())
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    for task in tasks[:3]:
        s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
        s5.complete_invocation_claim(tmp_path, task, s5._normalize_task_row(task, {"status": "failed"}))
    for task in tasks[:2]:
        s5.claim_invocation(tmp_path, manifest, task._replace(condition=f"retry-{task.active_input}-1"), hard_limit=24)

    with pytest.raises(RuntimeError, match="global maximum"):
        s5.claim_invocation(tmp_path, manifest, tasks[2]._replace(condition=f"retry-{tasks[2].active_input}-1"), hard_limit=24)


def test_publication_rejects_completed_retry_timestamp_forgery(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, task, s5._normalize_task_row(task, {"status": "failed"}))
    retry = task._replace(condition=f"retry-{task.active_input}-1")
    s5.claim_invocation(tmp_path, manifest, retry, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, retry, s5._normalize_task_row(retry, {"status": "accepted"}))
    original = s5.read_json(s5._invocation_claim_path(tmp_path, task))
    retry_path = s5._invocation_claim_path(tmp_path, retry)
    forged = s5.read_json(retry_path)
    forged["claimed_unix"] = original["claimed_unix"] - 1.0
    s5.write_json(retry_path, forged)

    with pytest.raises(RuntimeError, match="not claimed after its immediate predecessor"):
        s5._publication_claim_rows(tmp_path)


def test_publication_accepts_ordered_completed_retry_sequence(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, task, s5._normalize_task_row(task, {"status": "failed"}))
    retry_one = task._replace(condition=f"retry-{task.active_input}-1")
    s5.claim_invocation(tmp_path, manifest, retry_one, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, retry_one, s5._normalize_task_row(retry_one, {"status": "failed"}))
    retry_two = task._replace(condition=f"retry-{task.active_input}-2")
    s5.claim_invocation(tmp_path, manifest, retry_two, hard_limit=24)
    s5.complete_invocation_claim(tmp_path, retry_two, s5._normalize_task_row(retry_two, {"status": "accepted"}))

    assert {row["condition"] for row in s5._publication_claim_rows(tmp_path)} == {
        task.condition, retry_one.condition, retry_two.condition,
    }


def test_publication_accepts_completed_failed_original_interrupted_retry_then_completed_retry(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    s5.complete_invocation_claim(
        tmp_path, task, s5._normalize_task_row(task, {"status": "failed"})
    )
    retry_one = task._replace(condition=f"retry-{task.active_input}-1")
    retry_two = task._replace(condition=f"retry-{task.active_input}-2")
    s5.claim_invocation(tmp_path, manifest, retry_one, hard_limit=24)
    s5.claim_invocation(tmp_path, manifest, retry_two, hard_limit=24)
    s5.complete_invocation_claim(
        tmp_path, retry_two,
        s5._normalize_task_row(retry_two, {"status": "accepted"}),
    )

    original_claim = s5.read_json(s5._invocation_claim_path(tmp_path, task))
    retry_one_claim = s5.read_json(s5._invocation_claim_path(tmp_path, retry_one))
    published = s5._publication_claim_rows(tmp_path)

    assert original_claim["state"] == "completed"
    assert "superseded_by" not in original_claim
    assert retry_one_claim["state"] == "superseded"
    assert retry_one_claim["superseded_by"] == s5._invocation_claim_path(tmp_path, retry_two).name
    assert {row["condition"] for row in published} == {task.condition, retry_two.condition}


@pytest.mark.parametrize("attempt", [0, 1])
def test_claim_invocation_rejects_wrong_case_for_canonical_original_and_retry(tmp_path, attempt):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    if attempt:
        s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
        task = task._replace(condition=f"retry-{task.active_input}-1")
    forged = task._replace(case_id="s2-another-taper")

    with pytest.raises(RuntimeError, match="noncanonical claim case"):
        s5.claim_invocation(tmp_path, manifest, forged, hard_limit=24)


def test_selection_preregisters_tasks_policy_gates_scope_and_runtime_identity():
    s5 = _module()

    selection = s5.build_qualification_selection()
    audit = s5.validate_qualification_selection(selection)

    assert selection["schema_version"] == 2
    assert selection["physical_port_order"] == ["a_in", "b_in", "a_out", "b_out"]
    assert [task["active_input"] for task in selection["initial_tasks"]] == [
        "out", "b_in", "a_out", "b_out",
    ]
    assert all(len(task["canonical_task_sha256"]) == 64 for task in selection["initial_tasks"])
    assert all(len(task["input_record_sha256"]) == 64 for task in selection["initial_tasks"])
    assert selection["adaptive_task_policy"] == {
        "eligible_active_inputs": ["b_in", "a_out", "b_out"],
        "maximum_tasks": 2,
        "ranking_metric": "maximum per-column power/common-gauge complex reciprocity contribution",
        "ranking_order": "descending",
        "resolution": 14,
        "schedule_only_after_all_R18_R22_columns_accept": True,
        "tie_break_port_order": ["a_in", "b_in", "a_out", "b_out"],
    }
    assert selection["gate_thresholds"]["no_raw_power_overshoot_max"] == 0.0
    assert selection["gate_thresholds"]["insertion_loss_grid_drift_max_db"] == 0.05
    assert selection["gate_thresholds"]["sampling_field_overlap_min"] == 0.99
    assert selection["reporting_scope"]["matrix"] == "physical-port band-1 common-gauge S matrix"
    assert selection["environment_identity"]["interpreter"] == s5.EXPECTED_INTERPRETER
    assert len(selection["analysis_source_identity"]["sha256"]) == 64
    assert audit["status"] == "complete"
    assert audit["passed"] is True


@pytest.mark.parametrize(
    ("field", "mutate"),
    [
        ("initial_tasks", lambda value: value[:-1]),
        ("physical_port_order", lambda value: list(reversed(value))),
        ("gate_thresholds", lambda value: {**value, "power_balance_residual_max": 0.2}),
        ("reporting_scope", lambda value: {**value, "matrix": "full operator"}),
        ("environment_identity", lambda value: {**value, "interpreter": "/wrong/python"}),
        ("analysis_source_identity", lambda value: {**value, "sha256": "0" * 64}),
    ],
)
def test_selection_validation_rejects_preregistration_drift(field, mutate):
    s5 = _module()
    selection = s5.build_qualification_selection()
    selection[field] = mutate(selection[field])

    with pytest.raises(RuntimeError, match="preregistration"):
        s5.validate_qualification_selection(selection)


def test_legacy_selection_audit_discloses_every_absent_preregistration_field():
    s5 = _module()
    selection = s5.build_qualification_selection()
    for field in s5.REQUIRED_PREREGISTRATION_FIELDS:
        selection.pop(field, None)
    selection["schema_version"] = 1

    audit = s5.validate_qualification_selection(selection, allow_legacy=True)

    assert audit["passed"] is True
    assert audit["status"] == "legacy-incomplete"
    assert audit["legacy_fields_absent"] == list(s5.REQUIRED_PREREGISTRATION_FIELDS)


def test_new_claim_binds_frozen_selection_task_and_input_record_hashes(tmp_path):
    s5 = _module()
    selection = s5.build_qualification_selection()
    task = s5.build_initial_tasks(selection)[0]
    s5.freeze_selection(tmp_path / "qualification-selection.json", selection)
    s5._materialize_initial_inputs(tmp_path, s5.build_initial_tasks(selection), resumable=False)
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})

    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)

    claim = s5.read_json(s5._invocation_claim_path(tmp_path, task))
    assert claim["schema_version"] == 2
    assert claim["selection_sha256"] == s5._selection_sha256(selection)
    assert claim["canonical_task_sha256"] == s5._task_record_sha256(task)
    assert claim["input_record_sha256"] == s5._input_record_sha256(task.record)
    assert len(claim["input_file_sha256"]) == 64


def test_permanent_legacy_claims_fail_closed_against_bundles_and_publish_hash_ledger():
    s5 = _module()
    output = s5.DEFAULT_OUTPUT
    selection = s5.read_json(output / "qualification-selection.json")

    ledger = s5.audit_terminal_evidence(output, selection)

    assert ledger["passed"] is True
    assert ledger["selection"]["status"] == "legacy-incomplete"
    assert ledger["selection"]["sha256"] == "e5c80132a982145b93cd3e3f3b9754af3a46e3b06d8b66c7cd5bdc33643e9f9e"
    assert len(ledger["claims"]) == 4
    assert all(item["row_reconstruction_matches"] is True for item in ledger["claims"])
    assert all(item["claim_filename_matches"] is True for item in ledger["claims"])
    assert all(item["bundle_members_verified"] is True for item in ledger["claims"])
    assert all("canonical_task_sha256" in item["legacy_claim_fields_absent"] for item in ledger["claims"])


def test_terminal_evidence_rejects_a_claim_row_that_differs_from_result_json(tmp_path):
    s5 = _module()
    source = s5.DEFAULT_OUTPUT
    selection = s5.read_json(source / "qualification-selection.json")
    (tmp_path / "invocation-claims").mkdir()
    claim_path = sorted((source / "invocation-claims").glob("*.json"))[0]
    claim = s5.read_json(claim_path)
    claim["row"]["total_transmission"] = 0.123456789
    s5.write_json(tmp_path / "invocation-claims" / claim_path.name, claim)

    with pytest.raises(RuntimeError, match="reconstructed normalized row"):
        s5.audit_terminal_evidence(tmp_path, selection)


def test_publication_repairs_completed_retry_crash_window_without_accepting_forgery(tmp_path):
    s5 = _module()
    task = s5.build_initial_tasks(s5.build_qualification_selection())[0]
    retry = task._replace(condition=f"retry-{task.active_input}-1")
    manifest = tmp_path / "campaign-manifest.json"
    s5.write_json(manifest, {"solver_invocations": 0})
    s5.claim_invocation(tmp_path, manifest, task, hard_limit=24)
    s5.claim_invocation(tmp_path, manifest, retry, hard_limit=24)
    retry_path = s5._invocation_claim_path(tmp_path, retry)
    retry_claim = s5.read_json(retry_path)
    retry_claim.update({
        "state": "completed",
        "completed_unix": retry_claim["claimed_unix"] + 1.0,
        "row": s5._normalize_task_row(retry, {"status": "accepted"}),
    })
    s5.write_json(retry_path, retry_claim)

    published = s5._publication_claim_rows(tmp_path)

    repaired = s5.read_json(s5._invocation_claim_path(tmp_path, task))
    assert repaired["state"] == "superseded"
    assert repaired["superseded_by"] == retry_path.name
    assert [row["condition"] for row in published] == [retry.condition]


def test_candidate_scoped_upstream_blocking_skips_only_dependent_tasks():
    s5 = _module()
    selection = s5.build_qualification_selection()
    statuses = s5._candidate_evidence_statuses({
        "errors_by_candidate": {
            "s2-single-waveguide": ["S2 bundle hash mismatch"],
            "s3-2x2": [],
        },
        "global_errors": [],
    })

    tasks = s5._eligible_tasks(s5.build_initial_tasks(selection), statuses)

    assert statuses["s2-single-waveguide"]["status"] == "blocked-upstream-evidence"
    assert statuses["s3-2x2"]["status"] == "eligible"
    assert {task.family_id for task in tasks} == {"s3-2x2"}


def test_terminal_labels_distinguish_blocked_evidence_and_exhausted_solver_failure():
    s5 = _module()

    blocked = s5.evaluate_qualification(
        taper_ofat_passed=True, taper_reverse_passed=True,
        coupler_ofat_passed=True, coupler_columns_converged=True,
        matrix_diagnostics_passed=True,
        candidate_terminal_statuses={
            "s2-single-waveguide": "blocked-upstream-evidence",
            "s3-2x2": "failed",
        },
    )

    assert blocked["s2-single-waveguide"]["status"] == "blocked-upstream-evidence"
    assert blocked["s2-single-waveguide"]["function_qualified"] is False
    assert blocked["s3-2x2"]["status"] == "failed"
    assert blocked["s3-2x2"]["matrix_status"] == "failed"


def test_gate_rows_export_scope_overshoot_db_units_and_one_reverse_diagnostic_pair():
    s5 = _module()
    low = _column_row(transmission=0.990, phase=0.10, overlap=0.995)
    high = deepcopy(low)
    high["insertion_loss_db"] = 0.04
    for resolution, row in ((18, low), (22, high)):
        row.update({
            "family_id": "s3-2x2", "case_id": "s3-varying-gap-coupler",
            "condition": "grid", "active_input": "a_in", "resolution": resolution,
        })
    forward, reverse = _taper_pair()
    forward.update({
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": "R22",
    })
    reverse.update({
        "family_id": "s2-single-waveguide", "case_id": "s2-symmetric-taper",
        "condition": "reverse-out",
    })
    reverse_decision = s5.evaluate_reverse_taper(forward, reverse)
    gates = s5._gate_rows(
        [low, high, forward, reverse],
        {"s2-single-waveguide": {"reverse_decision": reverse_decision}},
        {"a_in": s5.evaluate_s_column(low, high)}, {},
    )

    assert gates and all(gate["scope"] in {
        "intended-input", "matrix-column", "reverse/diagnostic", "OFAT",
    } for gate in gates)
    overshoot = [gate for gate in gates if gate["gate_metric"] == "no raw power overshoot"]
    assert len(overshoot) == 4
    assert all(gate["threshold"] == "<= 0.0" for gate in overshoot)
    insertion = next(gate for gate in gates if gate["gate_metric"] == "insertion_loss_db grid change")
    assert insertion["units"] == "dB"
    assert insertion["scope"] == "matrix-column"
    assert sum(gate["gate_metric"] == "power_reciprocity_difference" for gate in gates) == 1
    assert sum(gate["gate_metric"] == "reciprocal_propagation_error" for gate in gates) == 1


def test_ofat_plot_values_are_threshold_normalized_and_grouped_by_family_metric():
    s5 = _module()
    changes = [
        {"family": "s2-single-waveguide", "condition": "pml-low", "metric": "insertion_loss_db", "change": 0.01},
        {"family": "s2-single-waveguide", "condition": "pml-high", "metric": "insertion_loss_db", "change": -0.02},
        {"family": "s3-2x2", "condition": "sampling-193", "metric": "mode_purity", "change": 0.005},
    ]

    groups = s5._ofat_plot_groups(changes)

    assert list(groups) == [
        ("s2-single-waveguide", "insertion_loss_db"),
        ("s3-2x2", "mode_purity"),
    ]
    assert [item["threshold_utilization"] for item in groups[("s2-single-waveguide", "insertion_loss_db")]] == [
        pytest.approx(0.5), pytest.approx(1.0),
    ]
    assert groups[("s3-2x2", "mode_purity")][0]["threshold_utilization"] == pytest.approx(0.5)


def test_republish_only_cli_never_activates_the_solver(tmp_path, monkeypatch):
    s5 = _module()
    events = []
    monkeypatch.setattr(
        s5, "republish_campaign",
        lambda output: events.append(("republished", output)) or {
            "status": "completed", "solver_invocations": 4,
        },
        raising=False,
    )
    monkeypatch.setattr(
        s5, "_solver_adapter",
        lambda _output: (_ for _ in ()).throw(AssertionError("solver activated")),
    )

    assert s5.main(["--output", str(tmp_path), "--republish-only"]) == 0
    assert events == [("republished", tmp_path.resolve())]


def test_preflight_records_one_blocked_candidate_and_audits_only_eligible_tasks(
    tmp_path, monkeypatch,
):
    s5 = _module()
    audited = []
    monkeypatch.setattr(s5, "verify_reuse_ledger", lambda _selection: {
        "passed": False,
        "errors": ["S2 immutable bundle hash changed"],
        "errors_by_candidate": {
            "s2-single-waveguide": ["S2 immutable bundle hash changed"],
            "s3-2x2": [],
        },
        "global_errors": [],
    })
    monkeypatch.setattr(s5, "_upstream_status_audit", lambda _selection: {
        "passed": True, "errors": [],
        "errors_by_candidate": {
            "s2-single-waveguide": [], "s3-2x2": [],
        },
        "global_errors": [],
    })
    monkeypatch.setattr(
        s5, "_task_record_audit",
        lambda tasks: audited.extend(task.family_id for task in tasks) or {
            "passed": True, "errors": [], "tasks": [],
        },
    )

    manifest = s5.preflight_campaign(tmp_path / "s5")

    statuses = manifest["preflight"]["candidate_evidence_statuses"]
    assert statuses["s2-single-waveguide"]["status"] == "blocked-upstream-evidence"
    assert statuses["s3-2x2"]["status"] == "eligible"
    assert set(audited) == {"s3-2x2"}


def test_recomputed_state_labels_exhausted_complementary_solver_failure():
    s5 = _module()
    selection = s5.read_json(s5.DEFAULT_OUTPUT / "qualification-selection.json")
    reused = s5._upstream_qualification_rows(selection)
    campaign_rows = s5._publication_claim_rows(s5.DEFAULT_OUTPUT)
    failed = [dict(row) for row in campaign_rows]
    failed_column = next(row for row in failed if row["active_input"] == "b_in")
    failed_column.update({
        "status": "failed", "failure_class": "solver-invocation-failure",
        "failure_reasons": "synthetic exhausted failure",
    })

    state = s5._recomputed_qualification_state(selection, reused, failed)

    assert state["candidate_decisions"]["s3-2x2"]["status"] == "failed"
    assert state["candidate_decisions"]["s3-2x2"]["matrix_status"] == "failed"
    assert state["matrix_records"] == {}
