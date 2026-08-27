from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess

import numpy as np
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts/run_progressive_s3_two_waveguide.py"


def _module():
    spec = importlib.util.spec_from_file_location("run_progressive_s3", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_baseline_records_realize_the_three_frozen_s3_devices():
    s3 = _module()

    records = s3.build_device_records()

    assert set(records) == {
        "s3-asymmetric-dc",
        "s3-varying-gap-coupler",
        "s3-asymmetric-y",
    }

    dc = records["s3-asymmetric-dc"]
    assert [port["name"] for port in dc["ports"]] == ["a_in", "b_in", "a_out", "b_out"]
    assert [port["width_um"] for port in dc["ports"]] == [0.66, 0.60, 0.66, 0.60]
    assert [port["position_um"] for port in dc["ports"]] == [
        [-6.0, -2.53],
        [-6.0, 2.53],
        [36.0, -2.53],
        [36.0, 2.53],
    ]
    dc_coupling = [path for path in dc["geometry"]["paths"] if "coupling" in path["name"]]
    assert [(path["start"], path["end"], path["width_um"]) for path in dc_coupling] == [
        ([12.0, -0.515], [18.0, -0.515], 0.66),
        ([12.0, 0.515], [18.0, 0.515], 0.60),
    ]

    varying = records["s3-varying-gap-coupler"]
    assert not any("coupling" in path["name"] for path in varying["geometry"]["paths"])
    assert [port["position_um"][0] for port in varying["ports"]] == [-6.0, -6.0, 30.0, 30.0]
    upper = next(path for path in varying["geometry"]["paths"] if path["name"] == "a_approach")
    lower = next(path for path in varying["geometry"]["paths"] if path["name"] == "b_approach")
    assert upper["y_coefficients"][-3:] == pytest.approx([20.0, -30.0, 12.0])
    assert lower["y_coefficients"][-3:] == pytest.approx([-20.0, 30.0, -12.0])

    y_case = records["s3-asymmetric-y"]
    assert [port["position_um"] for port in y_case["ports"]] == [
        [-6.0, 0.0],
        [20.0, 1.30],
        [20.0, -0.78],
    ]
    assert y_case["geometry"]["polygons"] == [
        {
            "kind": "polygon",
            "name": "connected_throat",
            "vertices": [[-0.5, -0.33], [0.5, -0.33], [0.5, 0.33], [-0.5, 0.33]],
        }
    ]

    for record in records.values():
        assert record["solver"]["decay_by"] == 0.001
        assert record["boundaries"] == {"pml_um": 1.0, "padding_um": 1.5, "cell_size_um": None}
        assert all(port["mode_band"] == {"first": 1, "last": 4} for port in record["ports"])


def test_device_preflight_proves_connectivity_ports_and_clearance_without_solving():
    s3 = _module()

    audit = s3.preflight_device_geometry(s3.build_device_records())

    assert audit["passed"] is True
    assert audit["solver_invocations"] == 0
    assert audit["checks"] == {
        "s3-asymmetric-dc": {
            "schema_valid": True,
            "path_continuity": True,
            "access_coupling_overlap": True,
            "uniform_monitor_neighbourhood": True,
            "outward_normals_valid": True,
            "reference_plane_distance_valid": True,
            "pml_clearance_valid": True,
        },
        "s3-varying-gap-coupler": {
            "schema_valid": True,
            "path_continuity": True,
            "access_coupling_overlap": True,
            "uniform_monitor_neighbourhood": True,
            "outward_normals_valid": True,
            "reference_plane_distance_valid": True,
            "pml_clearance_valid": True,
        },
        "s3-asymmetric-y": {
            "schema_valid": True,
            "path_continuity": True,
            "connected_throat": True,
            "uniform_monitor_neighbourhood": True,
            "outward_normals_valid": True,
            "reference_plane_distance_valid": True,
            "pml_clearance_valid": True,
        },
    }
    dc = audit["evidence"]["s3-asymmetric-dc"]
    assert dc["minimum_edge_gap_um"] == pytest.approx(0.40)
    assert dc["ports"]["a_in"]["outward_normal"] == [-1.0, 0.0]
    assert dc["ports"]["b_in"]["outward_normal"] == [-1.0, 0.0]
    assert dc["ports"]["a_out"]["outward_normal"] == [1.0, 0.0]
    assert dc["ports"]["b_out"]["outward_normal"] == [1.0, 0.0]
    throat = audit["evidence"]["s3-asymmetric-y"]["throat_overlap_area_um2"]
    assert set(throat) == {"input_lead", "upper_branch", "lower_branch"}
    assert all(area > 0.0 for area in throat.values())


def test_mode_block_preflight_records_frozen_driver_overlay_rejection_without_solving():
    s3 = _module()

    audit = s3.preflight_mode_block()

    assert audit["solver_invocations"] == 0
    assert audit["stage_status"] == "unsupported"
    assert audit["invocation_count_semantics"] == "one maxwell solve command is one solver invocation"
    assert audit["objects"] == {
        "isolated-guide-b-0p60": {
            "adapter_overlay_accepted": True,
            "driver_record_accepted": False,
            "status": "unsupported",
            "reason": "frozen 1C driver rejects a parameter record that differs from its approved baseline",
        },
        "unequal-pair-0p66-0p60-gap-0p40": {
            "adapter_overlay_accepted": False,
            "driver_record_accepted": False,
            "status": "unsupported",
            "reason": "the common Maxwell schema rejects the required negative width mismatch before the frozen 2A driver",
        },
    }


def test_initial_device_plan_changes_only_resolution_and_respects_stage_budget():
    s3 = _module()
    records = s3.build_device_records()

    tasks = s3.build_initial_device_tasks(records)

    assert [(task.case_id, task.condition, task.resolution) for task in tasks] == [
        (case_id, "grid", resolution)
        for case_id, resolutions in (
            ("s3-asymmetric-dc", (14, 18, 22)),
            ("s3-varying-gap-coupler", (14, 18, 22)),
            ("s3-asymmetric-y", (10, 14, 18)),
        )
        for resolution in resolutions
    ]
    for task in tasks:
        assert set(s3.structural_changes(records[task.case_id], task.record)) <= {"solver.resolution"}
        assert task.record["solver"]["resolution"] == task.resolution
    assert s3.maximum_solver_invocations(mode_block_supported=True) == 60
    assert s3.maximum_solver_invocations(mode_block_supported=False) == 49


def _device_metrics(transmission: float, upper_fraction: float, phase: float) -> dict[str, object]:
    def ledger(name: str) -> dict[str, object]:
        return {
            "port_name": name,
            "configured_bands": [1, 2, 3, 4],
            "band_records": [
                {
                    "band_index": band,
                    "classification": "propagating",
                    "incoming_direction_index": 0 if name == "in" else 1,
                    "outgoing_direction_index": 1 if name == "in" else 0,
                    "forward_power": 1.0 if band == 1 else 0.0,
                }
                for band in (1, 2, 3, 4)
            ],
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
        "insertion_loss_db": -10.0 * np.log10(transmission),
        "field_decay_ratio": 0.0005,
        "modal_search_complete": True,
        "modal_coverage_consistent": True,
        "port_modal_ledgers": {name: ledger(name) for name in ("in", "upper", "lower")},
        "nonnegative_reflection_accepted": True,
        "nonnegative_output_fluxes_accepted": True,
        "multiport_metrics": {
            "splitting_fractions": {"upper": upper_fraction, "lower": 1.0 - upper_fraction},
            "normalized_imbalance": abs(2.0 * upper_fraction - 1.0),
            "output_phase_difference_rad": phase,
        },
    }


def test_device_convergence_gates_split_phase_field_and_physical_quality():
    s3 = _module()
    levels = {
        10: _device_metrics(0.94, 0.62, 0.10),
        14: _device_metrics(0.95, 0.61, 0.12),
        18: _device_metrics(0.96, 0.60, 0.14),
    }

    accepted = s3.evaluate_device_convergence(levels, field_overlap=0.995)
    assert accepted["status"] == "accepted"
    assert accepted["comparison_pair"] == [14, 18]
    assert accepted["corrected_phase_drift_rad"] == pytest.approx(0.02)

    split_sensitive = dict(levels)
    split_sensitive[18] = _device_metrics(0.96, 0.56, 0.14)
    decision = s3.evaluate_device_convergence(split_sensitive, field_overlap=0.995)
    assert decision["status"] == "grid-sensitive"
    assert "split fraction drift exceeds 0.02" in decision["failure_reasons"]

    rejected = {resolution: dict(metrics) for resolution, metrics in levels.items()}
    for metrics in rejected.values():
        metrics["power_balance_residual"] = 0.035
    decision = s3.evaluate_device_convergence(rejected, field_overlap=0.995)
    assert decision["status"] == "rejected-physics"
    assert decision["converged"] is True


def test_followup_plan_applies_seven_ofat_and_two_sampling_variants_per_converged_device():
    s3 = _module()
    records = s3.build_device_records()
    decisions = {
        case_id: {"status": "accepted", "converged": True, "comparison_pair": [18, record["solver"]["resolution"]]}
        for case_id, record in records.items()
    }

    tasks = s3.build_device_followup_tasks(records, decisions)

    assert len(tasks) == 27
    assert {
        condition for condition in (task.condition for task in tasks)
    } == {
        "pml-low",
        "pml-high",
        "padding-low",
        "padding-high",
        "monitor-near",
        "monitor-far",
        "decay-strict",
        "sampling-193",
        "sampling-769",
    }
    for case_id in records:
        case_tasks = [task for task in tasks if task.case_id == case_id]
        assert all(task.resolution == records[case_id]["solver"]["resolution"] for task in case_tasks)
        monitor_tasks = [task for task in case_tasks if task.condition.startswith("monitor-")]
        output_names = {port["name"] for port in records[case_id]["ports"] if port["role"] == "forward_output"}
        assert all(set(task.record["solver"]["monitor_displacements_um"]) == output_names for task in monitor_tasks)
        sampling = {task.condition: task for task in case_tasks if task.condition.startswith("sampling-")}
        for condition, count in (("sampling-193", 193), ("sampling-769", 769)):
            assert sampling[condition].record["geometry"]["sampling_density"] == count
            assert {
                path["samples"]
                for path in sampling[condition].record["geometry"]["paths"]
                if "lead" not in path["name"]
            } == {count}


def test_s_matrix_plan_freezes_all_remaining_physical_port_columns_without_geometry_change():
    s3 = _module()
    records = s3.build_device_records()

    tasks, manifest = s3.build_s_matrix_tasks(records, set(records))
    audit = s3.preflight_s_matrix_columns(records, tasks)

    assert len(tasks) == 8
    assert audit["passed"] is True
    assert audit["solver_invocations"] == 0
    assert manifest["phase_gauge"] == "exp(-i omega t) with each coefficient referenced at its declared physical port plane"
    assert {case_id: columns for case_id, columns in manifest["columns"].items()} == {
        "s3-asymmetric-dc": ["a_in", "b_in", "a_out", "b_out"],
        "s3-varying-gap-coupler": ["a_in", "b_in", "a_out", "b_out"],
        "s3-asymmetric-y": ["in", "upper", "lower"],
    }
    for task in tasks:
        ports = {port["name"]: port for port in task.record["ports"]}
        active = next(name for name, port in ports.items() if port["kind"] == "input")
        assert ports[active]["kind"] == "input"
        assert ports[active]["role"] == "active_input"
        assert sum(port["kind"] == "input" for port in ports.values()) == 1
        if task.case_id in {"s3-asymmetric-dc", "s3-varying-gap-coupler"} and active.endswith("_out"):
            assert task.condition == f"source-reflected-{active}"
            assert ports[active]["position_um"][0] < 0.0
        active_x = ports[active]["position_um"][0]
        for name, port in ports.items():
            if name == active:
                continue
            expected_role = (
                "unexcited_input_return"
                if port["position_um"][0] == active_x
                else "forward_output"
            )
            assert port["role"] == expected_role


def test_screening_s_matrix_assembly_and_registered_diagnostics():
    s3 = _module()
    ports = ["p1", "p2", "p3"]
    expected = np.asarray(
        [
            [0.10 + 0.00j, 0.00 + 0.70j, 0.20 + 0.00j],
            [0.00 + 0.70j, 0.10 + 0.00j, 0.00 + 0.10j],
            [0.20 + 0.00j, 0.00 + 0.10j, 0.10 + 0.00j],
        ]
    )
    columns = {}
    for column, source in enumerate(ports):
        columns[source] = {
            "s_parameters": {
                f"{output}:1,{source}:1": {
                    "real": float(expected[row, column].real),
                    "imag": float(expected[row, column].imag),
                }
                for row, output in enumerate(ports)
            }
        }

    matrix = s3.assemble_screening_s_matrix(ports, columns)
    diagnostics = s3.screening_s_diagnostics(matrix)

    assert np.allclose(matrix, expected)
    assert diagnostics["passed"] is True
    assert diagnostics["maximum_singular_value"] <= 1.02
    assert diagnostics["maximum_power_reciprocity_difference"] == pytest.approx(0.0)
    assert diagnostics["maximum_complex_reciprocity_difference"] == pytest.approx(0.0)

    nonreciprocal = expected.copy()
    nonreciprocal[0, 1] = 0.90
    nonreciprocal[1, 0] = 0.10
    diagnostics = s3.screening_s_diagnostics(nonreciprocal)
    assert diagnostics["passed"] is False
    assert diagnostics["maximum_power_reciprocity_difference"] == pytest.approx(0.80)


def test_preflight_only_publishes_frozen_s3_inputs_and_zero_invocation_manifest(tmp_path):
    s3 = _module()
    output = tmp_path / "s3"

    assert s3.main(["--output", str(output), "--preflight-only"]) == 0

    manifest = s3.read_json(output / "campaign-manifest.json")
    assert manifest["status"] == "preflight_passed"
    assert manifest["solver_invocations"] == 0
    assert manifest["planned_initial_device_solves"] == 9
    assert manifest["maximum_planned_solves_after_mode_preflight"] == 49
    assert manifest["hard_invocation_limit"] == 60
    assert manifest["preflight"]["mode_block"]["stage_status"] == "unsupported"
    assert manifest["preflight"]["device_geometry"]["passed"] is True
    assert manifest["preflight"]["s_matrix_columns"]["passed"] is True
    assert len(list((output / "inputs" / "grid").glob("*.json"))) == 9
    assert (output / "inputs" / "s-matrix-assembly-manifest.json").is_file()


def test_direct_cli_defines_the_complete_campaign_before_entering_main(tmp_path):
    output = tmp_path / "direct-s3"

    completed = subprocess.run(
        [
            "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python",
            str(SCRIPT),
            "--output",
            str(output),
            "--preflight-only",
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output / "campaign-manifest.json").is_file()


def test_invocation_claim_is_durable_and_enforces_the_sixty_solve_limit(tmp_path):
    s3 = _module()
    output = tmp_path / "campaign"
    output.mkdir()
    manifest_path = output / "campaign-manifest.json"
    s3.write_json(manifest_path, {"solver_invocations": 59})
    tasks = s3.build_initial_device_tasks(s3.build_device_records())

    assert s3.claim_invocation(output, manifest_path, tasks[0]) == 60
    claim = next((output / "invocation-claims").glob("*.json"))
    assert s3.read_json(claim)["state"] == "started"
    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s3.claim_invocation(output, manifest_path, tasks[1])


def test_execute_tasks_resumes_completed_rows_without_repeating_a_solver_call():
    s3 = _module()
    tasks = s3.build_initial_device_tasks(s3.build_device_records())[:2]
    existing = {
        "case_id": tasks[0].case_id,
        "condition": tasks[0].condition,
        "resolution": tasks[0].resolution,
        "status": "accepted",
    }
    calls = []

    def solve(task):
        calls.append(task)
        return {
            "case_id": task.case_id,
            "condition": task.condition,
            "resolution": task.resolution,
            "status": "accepted",
        }

    rows, added = s3.execute_tasks(tasks, existing_rows=[existing], solve_task=solve, invocation_count=1)

    assert added == 1
    assert calls == [tasks[1]]
    assert rows[0] == existing


def test_result_metrics_normalizes_backend_splitter_names_for_s3_gates():
    s3 = _module()
    raw = {
        "metrics": {"total_transmission": 0.96, "mode_purity": 0.99},
        "multiport_metrics": {
            "splitting_ratio": {"upper": 0.62, "lower": 0.38},
            "imbalance": 0.24,
            "output_phase_difference_rad": 0.31,
        },
        "s_parameters": {
            "upper:1,in:1": {"real": 0.7, "imag": 0.1},
            "lower:1,in:1": {"real": 0.5, "imag": -0.2},
        },
    }

    metrics = s3.result_metrics(raw)

    assert metrics["multiport_metrics"] == {
        "splitting_fractions": {"upper": 0.62, "lower": 0.38},
        "normalized_imbalance": 0.24,
        "output_phase_difference_rad": 0.31,
    }
    assert metrics["physical_port_band1_s_parameters"] == raw["s_parameters"]


def test_bundle_field_overlap_interpolates_physical_coordinates_and_removes_global_phase(tmp_path):
    s3 = _module()

    def bundle(name, x, y, phase):
        path = tmp_path / name
        path.mkdir()
        xx, yy = np.meshgrid(x, y, indexing="ij")
        field = np.exp(-((xx - 1.0) ** 2 + yy**2)) * np.exp(1j * phase)
        np.savez(path / "fields.npz", x=x, y=y, ez=field)
        s3.write_json(path / "result.json", {"geometry": {"coordinate_shift": [-2.0, 0.5]}})
        return path

    coarse = bundle("coarse", np.linspace(-1.0, 5.0, 61), np.linspace(-2.0, 2.0, 41), 0.2)
    fine = bundle("fine", np.linspace(-1.0, 5.0, 121), np.linspace(-2.0, 2.0, 81), 1.1)

    overlap = s3.phase_aligned_bundle_overlap(coarse, fine, region=(-0.5, 3.5, -1.0, 1.0))

    assert overlap == pytest.approx(1.0, abs=2e-4)


def test_result_metrics_derives_desired_band1_output_phase_when_backend_summary_is_null():
    s3 = _module()
    raw = {
        "metrics": {},
        "ports": [
            {"name": "in", "role": "active_input"},
            {"name": "upper", "role": "forward_output"},
            {"name": "lower", "role": "forward_output"},
        ],
        "multiport_metrics": {
            "splitting_ratio": {"upper": 0.6, "lower": 0.4},
            "imbalance": 0.2,
            "output_phase_difference_rad": None,
        },
        "s_parameters": {
            "upper:1,in:1": {"real": 1.0, "imag": 0.0},
            "lower:1,in:1": {"real": 0.0, "imag": 1.0},
        },
    }

    metrics = s3.result_metrics(raw)

    assert metrics["multiport_metrics"]["output_phase_difference_rad"] == pytest.approx(np.pi / 2.0)


def test_grid_relative_phase_removes_independent_output_port_gauge_changes():
    s3 = _module()

    corrected = s3.corrected_relative_output_phase_drift(
        lower_relative_phase=0.20,
        upper_relative_phase=0.47,
        first_output_field_phase_shift=0.10,
        second_output_field_phase_shift=0.35,
    )

    assert corrected == pytest.approx(0.02)


def test_final_device_status_preserves_stable_negative_physics_but_not_sensitivity_failure():
    s3 = _module()

    assert s3.final_device_status("rejected-physics", []) == ("rejected-physics", True)
    assert s3.final_device_status("accepted", ["sampling drift"]) == ("sensitivity-failed", False)
