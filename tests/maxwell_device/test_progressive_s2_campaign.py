from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types

import numpy as np
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts/run_progressive_s2_single_waveguide.py"


def _module():
    spec = importlib.util.spec_from_file_location("run_progressive_s2", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_baseline_cases_realize_the_three_frozen_s2_geometries():
    s2 = _module()

    records = s2.build_baseline_records()
    audit = s2.preflight_geometry(records)

    assert set(records) == {
        "s2-cubic-smoothstep",
        "s2-polygon-dogleg",
        "s2-symmetric-taper",
    }
    assert audit["passed"] is True
    assert audit["solver_invocations"] == 0
    dogleg_evidence = audit["evidence"]["s2-polygon-dogleg"]
    assert dogleg_evidence["ports"]["in"]["physical_position_um"] == [-6.0, 0.0]
    assert dogleg_evidence["ports"]["in"]["outward_normal"] == [-1.0, 0.0]
    assert dogleg_evidence["ports"]["out"]["physical_position_um"] == [18.0, 1.0]
    assert dogleg_evidence["ports"]["out"]["outward_normal"] == [1.0, 0.0]
    assert dogleg_evidence["ports"]["in"]["device_distance_um"] == pytest.approx(6.0)
    assert dogleg_evidence["ports"]["out"]["device_distance_um"] == pytest.approx(6.0)
    assert dogleg_evidence["minimum_monitor_to_cell_edge_um"] > 1.0
    assert audit["checks"] == {
        "s2-cubic-smoothstep": {
            "path_continuity": True,
            "width_positive": True,
            "lead_uniformity": True,
            "port_samples_valid": True,
            "port_directions_valid": True,
            "source_monitor_distance_valid": True,
            "pml_clearance_valid": True,
        },
        "s2-polygon-dogleg": {
            "path_continuity": True,
            "width_positive": True,
            "lead_uniformity": True,
            "port_samples_valid": True,
            "port_directions_valid": True,
            "source_monitor_distance_valid": True,
            "pml_clearance_valid": True,
        },
        "s2-symmetric-taper": {
            "path_continuity": True,
            "width_positive": True,
            "lead_uniformity": True,
            "port_samples_valid": True,
            "port_directions_valid": True,
            "source_monitor_distance_valid": True,
            "pml_clearance_valid": True,
        },
    }

    cubic = records["s2-cubic-smoothstep"]
    assert cubic["geometry"]["paths"][1]["kind"] == "polynomial"
    assert cubic["geometry"]["paths"][1]["x_coefficients"] == [0.0, 12.0]
    assert cubic["geometry"]["paths"][1]["y_coefficients"] == [0.0, 0.0, 3.0, -2.0]

    dogleg = records["s2-polygon-dogleg"]
    assert [path["kind"] for path in dogleg["geometry"]["paths"]] == [
        "straight", "straight", "straight", "straight", "straight"
    ]
    assert dogleg["geometry"]["paths"][2]["start"] == [4.0, 0.0]
    assert dogleg["geometry"]["paths"][2]["end"] == [8.0, 1.0]
    assert dogleg["geometry"]["paths"][2]["minimum_radius_um"] is None

    taper = records["s2-symmetric-taper"]
    widths = taper["geometry"]["paths"][1]["width_um"]
    assert len(widths) == 257
    assert widths[0] == pytest.approx(0.66)
    assert widths[128] == pytest.approx(0.90)
    assert widths[-1] == pytest.approx(0.66)

    for record in records.values():
        assert record["ports"][0]["position_um"] == [-6.0, 0.0]
        assert record["ports"][1]["position_um"][0] == 18.0
        assert all(port["mode_band"] == {"first": 1, "last": 4} for port in record["ports"])


def test_geometry_preflight_isolates_and_restores_cached_experiments_modules(monkeypatch):
    s2 = _module()
    sentinel = types.ModuleType("experiments")
    sentinel.__path__ = []
    sentinel_device = types.ModuleType("experiments.maxwell_device")
    monkeypatch.setitem(sys.modules, "experiments", sentinel)
    monkeypatch.setitem(sys.modules, "experiments.maxwell_device", sentinel_device)

    audit = s2.preflight_geometry(s2.build_baseline_records())

    assert audit["passed"] is True
    assert sys.modules["experiments"] is sentinel
    assert sys.modules["experiments.maxwell_device"] is sentinel_device


def test_initial_plan_changes_only_resolution_and_stays_inside_budget():
    s2 = _module()
    records = s2.build_baseline_records()

    tasks = s2.build_initial_tasks(records)

    assert [(task.case_id, task.resolution) for task in tasks] == [
        (case_id, resolution)
        for case_id in (
            "s2-cubic-smoothstep",
            "s2-polygon-dogleg",
            "s2-symmetric-taper",
        )
        for resolution in (10, 14, 18)
    ]
    assert len(tasks) == 9
    assert s2.HARD_INVOCATION_LIMIT == 41
    for task in tasks:
        changed = s2.structural_changes(records[task.case_id], task.record)
        assert set(changed) <= {"solver.resolution"}
        assert task.record["solver"]["resolution"] == task.resolution


def _valid_metrics(transmission: float, phase: float) -> dict[str, object]:
    def ledger(name: str) -> dict[str, object]:
        records = [
            {
                "band_index": band,
                "classification": "propagating",
                "incoming_direction_index": 0 if name == "in" else 1,
                "outgoing_direction_index": 1 if name == "in" else 0,
                "forward_power": 1.0 if band == 1 else 0.0,
            }
            for band in (1, 2, 3, 4)
        ]
        return {
            "port_name": name,
            "configured_bands": [1, 2, 3, 4],
            "band_records": records,
            "search_complete": True,
            "coverage_consistent": True,
            "forward_modal_total": 1.0,
        }

    return {
        "total_transmission": transmission,
        "reflectance": 0.01,
        "power_balance_residual": 0.01,
        "power_overshoot": 0.0,
        "mode_purity": 0.99,
        "mode_purity_usable": True,
        "insertion_loss_db": 0.04,
        "field_decay_ratio": 0.0005,
        "modal_search_complete": True,
        "modal_coverage_consistent": True,
        "port_modal_ledgers": {"in": ledger("in"), "out": ledger("out")},
        "nonnegative_reflection_accepted": True,
        "nonnegative_output_fluxes_accepted": True,
        "desired_output_mode": {"phase_rad": phase},
    }


def test_convergence_accepts_valid_levels_and_rejects_excess_drift():
    s2 = _module()
    levels = {
        10: _valid_metrics(0.94, 0.10),
        14: _valid_metrics(0.95, 0.12),
        18: _valid_metrics(0.96, 0.14),
    }

    accepted = s2.evaluate_convergence(levels, field_overlap=0.995)
    assert accepted["status"] == "accepted"
    assert accepted["converged"] is True
    assert accepted["failure_reasons"] == []

    levels[18] = _valid_metrics(0.91, 0.14)
    rejected = s2.evaluate_convergence(levels, field_overlap=0.995)
    assert rejected["status"] == "grid-sensitive"
    assert "transmission drift exceeds 0.02" in rejected["failure_reasons"]

    levels[22] = _valid_metrics(0.915, 1.15)
    rescued = s2.evaluate_convergence(
        levels,
        field_overlap=0.995,
        comparison_pair=(18, 22),
        corrected_phase_drift=0.02,
    )
    assert rescued["status"] == "accepted"
    assert rescued["comparison_pair"] == [18, 22]
    assert rescued["corrected_phase_drift_rad"] == pytest.approx(0.02)


def test_converged_finite_residual_is_rejected_physics_not_measurement_invalid():
    s2 = _module()
    levels = {
        resolution: _valid_metrics(0.96 + index * 0.002, 0.10 + index * 0.01)
        for index, resolution in enumerate((10, 14, 18))
    }
    for metrics in levels.values():
        metrics["power_balance_residual"] = 0.038

    decision = s2.evaluate_convergence(levels, field_overlap=0.995)

    assert decision["status"] == "rejected-physics"
    assert decision["converged"] is True
    assert decision["measurement_valid"] is True
    assert "R18: power residual exceeds 0.02" in decision["physical_rejection_reasons"]


def test_incomplete_per_port_band_ledger_is_measurement_invalid():
    s2 = _module()
    levels = {
        resolution: _valid_metrics(0.96, 0.10)
        for resolution in (10, 14, 18)
    }
    levels[18]["port_modal_ledgers"]["out"]["band_records"].pop()

    decision = s2.evaluate_convergence(levels, field_overlap=0.995)

    assert decision["status"] == "measurement-invalid"
    assert decision["converged"] is False
    assert any("out" in reason and "band 1-4" in reason for reason in decision["failure_reasons"])


def test_input_signed_flux_coverage_does_not_replace_aggregate_coverage_gate():
    s2 = _module()
    levels = {
        resolution: _valid_metrics(0.96, 0.10)
        for resolution in (10, 14, 18)
    }
    for metrics in levels.values():
        metrics["port_modal_ledgers"]["in"]["coverage_consistent"] = False

    decision = s2.evaluate_convergence(levels, field_overlap=0.995)

    assert decision["status"] == "accepted"


def test_band_four_at_one_percent_of_intended_output_stops_purity_qualification():
    s2 = _module()
    levels = {
        resolution: _valid_metrics(0.96, 0.10)
        for resolution in (10, 14, 18)
    }
    for metrics in levels.values():
        output = metrics["port_modal_ledgers"]["out"]
        output["band_records"][3]["forward_power"] = 0.02
        output["forward_modal_total"] = 1.02

    decision = s2.evaluate_convergence(levels, field_overlap=0.995)

    assert decision["status"] == "measurement-invalid"
    assert any("band 4" in reason and "1%" in reason for reason in decision["failure_reasons"])


def test_evanescent_band_four_does_not_trigger_propagating_coverage_cutoff():
    s2 = _module()
    levels = {
        resolution: _valid_metrics(0.96, 0.10)
        for resolution in (10, 14, 18)
    }
    for metrics in levels.values():
        output = metrics["port_modal_ledgers"]["out"]
        output["band_records"][3].update({
            "classification": "evanescent", "forward_power": 0.02
        })
        output["forward_modal_total"] = 1.02

    assert s2.evaluate_convergence(levels, field_overlap=0.995)["status"] == "accepted"


def test_level_status_keeps_finite_physical_rejection_distinct():
    s2 = _module()
    metrics = _valid_metrics(0.96, 0.10)
    metrics["power_balance_residual"] = 0.038

    status, reasons = s2.classify_level(metrics)

    assert status == "rejected-physics"
    assert reasons == ["power residual exceeds 0.02"]


def test_refresh_row_classification_updates_reused_bundle_status():
    s2 = _module()
    row = {"status": "measurement-invalid", "failure_reasons": "old"}
    metrics = _valid_metrics(0.96, 0.10)
    metrics["power_balance_residual"] = 0.038

    refreshed = s2.refresh_row_classification(row, metrics)

    assert refreshed["status"] == "rejected-physics"
    assert refreshed["failure_reasons"] == "power residual exceeds 0.02"
    assert row["status"] == "measurement-invalid"


def test_final_status_preserves_stable_negative_control():
    s2 = _module()

    assert s2.final_case_status("rejected-physics", []) == (
        "rejected-physics", True
    )
    assert s2.final_case_status("rejected-physics", ["padding drift"]) == (
        "sensitivity-failed", False
    )
    assert s2.s2_function_qualified("accepted") is False


def test_reverse_reciprocal_field_overlap_is_diagnostic_not_a_gate():
    s2 = _module()

    assert s2.requires_geometry_field_overlap("y-mirror") is True
    assert s2.requires_geometry_field_overlap("sampling-129") is True
    assert s2.requires_geometry_field_overlap("x-reversed-reciprocal") is False


def test_phase_aligned_overlap_removes_only_one_global_complex_phase():
    s2 = _module()
    coarse_x = np.array([0.0, 1.0, 2.0])
    coarse_y = np.array([0.0, 1.0])
    fine_x = np.linspace(0.0, 2.0, 5)
    fine_y = np.linspace(0.0, 1.0, 3)
    coarse = coarse_x[:, None] + 2j * coarse_y[None, :]
    fine = (fine_x[:, None] + 2j * fine_y[None, :]) * np.exp(0.731j)

    overlap = s2.phase_aligned_field_overlap(
        coarse_x, coarse_y, coarse, fine_x, fine_y, fine
    )

    assert overlap == pytest.approx(1.0, abs=1e-12)
    assert s2.corrected_phase_difference(0.2, 0.2 + 1.3 * 0.5, 1.3, 0.5) == pytest.approx(0.0)

    distorted = fine.copy()
    distorted[fine_x > 1.0] *= 4.0
    interior = s2.phase_aligned_field_overlap(
        coarse_x, coarse_y, coarse, fine_x, fine_y, distorted,
        region=(0.0, 1.0, 0.0, 1.0),
    )
    assert interior == pytest.approx(1.0, abs=1e-12)


def test_grid_phase_correction_removes_independent_input_and_output_gauges():
    s2 = _module()

    corrected = s2.grid_phase_difference(
        lower_s_phase=0.2,
        upper_s_phase=-0.1,
        input_field_phase_shift=-0.05,
        output_field_phase_shift=-0.37,
    )

    assert corrected == pytest.approx(0.02)
    x, y = s2.physical_field_coordinates(
        np.array([-2.0, 0.0]), np.array([-1.0, 1.0]), (-7.25, -0.5)
    )
    assert x.tolist() == [5.25, 7.25]
    assert y.tolist() == [-0.5, 1.5]

    assert s2.followup_phase_difference(
        baseline_phase=-0.56,
        variant_phase=-0.559999,
        monitor_displacement_um=0.0,
        variant_beta_rad_per_um=7.45,
    ) == pytest.approx(0.000001)
    assert abs(s2.followup_phase_difference(
        baseline_phase=-0.5676585934602744,
        variant_phase=-3.069670116324057,
        monitor_displacement_um=-0.5,
        variant_beta_rad_per_um=7.505469694505658,
    )) < 0.05


def test_preflight_publishes_frozen_inputs_without_solving(tmp_path):
    s2 = _module()
    output = tmp_path / "s2"

    assert s2.main(["--output", str(output), "--preflight-only"]) == 0

    manifest = s2.read_json(output / "campaign-manifest.json")
    assert manifest["status"] == "preflight_passed"
    assert manifest["planned_initial_solves"] == 9
    assert manifest["hard_invocation_limit"] == 41
    assert manifest["solver_invocations"] == 0
    assert manifest["preflight"]["passed"] is True
    assert sorted(path.name for path in (output / "inputs" / "baseline").glob("*.json")) == [
        "s2-cubic-smoothstep-R10.json",
        "s2-cubic-smoothstep-R14.json",
        "s2-cubic-smoothstep-R18.json",
        "s2-polygon-dogleg-R10.json",
        "s2-polygon-dogleg-R14.json",
        "s2-polygon-dogleg-R18.json",
        "s2-symmetric-taper-R10.json",
        "s2-symmetric-taper-R14.json",
        "s2-symmetric-taper-R18.json",
    ]


def test_followup_plan_contains_exact_ofat_and_representation_checks():
    s2 = _module()
    records = s2.build_baseline_records()

    tasks = s2.build_followup_tasks(records, set(records))

    assert len(tasks) == 27
    assert len(s2.build_initial_tasks(records)) + len(tasks) == 36
    by_case: dict[str, list[object]] = {}
    for task in tasks:
        by_case.setdefault(task.case_id, []).append(task)
        assert task.resolution == 18
    assert [task.condition for task in by_case["s2-cubic-smoothstep"]] == [
        "pml-low", "pml-high", "padding-low", "padding-high",
        "monitor-minus", "monitor-plus", "decay-strict",
        "sampling-129", "sampling-513",
    ]
    assert [task.condition for task in by_case["s2-polygon-dogleg"]][-2:] == [
        "y-mirror", "x-reversed-reciprocal"
    ]
    assert [task.condition for task in by_case["s2-symmetric-taper"]][-2:] == [
        "sampling-129", "sampling-513"
    ]

    taper_low = next(
        task for task in tasks
        if task.case_id == "s2-symmetric-taper" and task.condition == "sampling-129"
    )
    assert len(taper_low.record["geometry"]["paths"][1]["width_um"]) == 129
    assert taper_low.record["geometry"]["paths"][1]["samples"] == 129

    decay = next(task for task in tasks if task.condition == "decay-strict")
    assert s2.structural_changes(records[decay.case_id], decay.record) == [
        "solver.decay_by"
    ]


def test_execute_tasks_reuses_finished_rows_and_enforces_hard_limit():
    s2 = _module()
    records = s2.build_baseline_records()
    tasks = s2.build_initial_tasks(records)[:3]
    existing = [{
        "case_id": tasks[0].case_id,
        "condition": tasks[0].condition,
        "resolution": tasks[0].resolution,
        "status": "accepted",
    }]
    executed: list[str] = []

    def solve(task):
        executed.append(task.condition)
        return {
            "case_id": task.case_id,
            "condition": task.condition,
            "resolution": task.resolution,
            "status": "accepted",
        }

    rows, new_invocations = s2.execute_tasks(
        tasks, existing_rows=existing, solve_task=solve, invocation_count=39
    )

    assert new_invocations == 2
    assert executed == ["R14", "R18"]
    assert len(rows) == 3
    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s2.execute_tasks(
            tasks, existing_rows=[], solve_task=solve, invocation_count=40
        )


def test_claim_invocation_persists_count_before_solver_runs(tmp_path):
    s2 = _module()
    record = s2.build_baseline_records()["s2-cubic-smoothstep"]
    task = s2.SolveTask("s2-cubic-smoothstep", "R10", 10, record)
    manifest_path = tmp_path / "campaign-manifest.json"
    s2.write_json(manifest_path, {"solver_invocations": 0})

    count = s2.claim_invocation(tmp_path, manifest_path, task)

    assert count == 1
    assert s2.read_json(manifest_path)["solver_invocations"] == 1
    claims = list((tmp_path / "invocation-claims").glob("*.json"))
    assert len(claims) == 1
    assert s2.read_json(claims[0])["condition"] == "R10"
    with pytest.raises(RuntimeError, match="already claimed"):
        s2.claim_invocation(tmp_path, manifest_path, task)


def test_completed_claim_recovers_row_after_summary_write_crash(tmp_path):
    s2 = _module()
    record = s2.build_baseline_records()["s2-cubic-smoothstep"]
    task = s2.SolveTask("s2-cubic-smoothstep", "R10", 10, record)
    manifest_path = tmp_path / "campaign-manifest.json"
    s2.write_json(manifest_path, {"solver_invocations": 0})
    s2.claim_invocation(tmp_path, manifest_path, task)
    expected = {
        "case_id": task.case_id,
        "condition": task.condition,
        "resolution": task.resolution,
        "status": "accepted",
    }
    s2.complete_invocation_claim(tmp_path, task, expected)

    recovered = s2.reconcile_claim_rows(tmp_path, [])

    assert recovered == [expected]


def test_reconcile_backfills_old_claim_from_existing_summary_row(tmp_path):
    s2 = _module()
    record = s2.build_baseline_records()["s2-cubic-smoothstep"]
    task = s2.SolveTask("s2-cubic-smoothstep", "R10", 10, record)
    manifest_path = tmp_path / "campaign-manifest.json"
    s2.write_json(manifest_path, {"solver_invocations": 0})
    s2.claim_invocation(tmp_path, manifest_path, task)
    row = {
        "case_id": task.case_id, "condition": task.condition,
        "resolution": task.resolution, "status": "accepted",
    }

    s2.reconcile_claim_rows(tmp_path, [row])

    claim = s2.read_json(next((tmp_path / "invocation-claims").glob("*.json")))
    assert claim["state"] == "completed"
    assert claim["row"] == row
