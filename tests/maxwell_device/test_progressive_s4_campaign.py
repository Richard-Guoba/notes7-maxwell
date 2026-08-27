from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts/run_progressive_s4_parameter_laws.py"


def _module():
    spec = importlib.util.spec_from_file_location("run_progressive_s4", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_entry_selection_omits_ineligible_families_and_freezes_two_winners():
    s4 = _module()

    selection = s4.build_stage_entry_selection()

    assert selection["omitted_families"] == {
        "s1-cross-section": "no eligible object",
        "s3-1x2": "no eligible object",
    }
    assert set(selection["selected_families"]) == {
        "s2-single-waveguide",
        "s3-2x2",
    }
    assert selection["selected_families"]["s2-single-waveguide"]["case_id"] == (
        "s2-symmetric-taper"
    )
    assert selection["selected_families"]["s3-2x2"]["case_id"] == (
        "s3-varying-gap-coupler"
    )
    assert selection["selected_families"]["s2-single-waveguide"]["q_score"] == (
        48.72380927162901
    )
    assert selection["selected_families"]["s3-2x2"]["q_score"] == (
        45.74404704905606
    )
    assert all(
        family["q_score"] >= 0.0
        for family in selection["selected_families"].values()
    )
    assert s4.hard_invocation_limit(selection) == 28


def test_selected_sweeps_have_exact_values_geometry_maps_and_24_new_tasks():
    s4 = _module()

    families = s4.build_parameter_families(s4.build_stage_entry_selection())
    tasks = s4.build_initial_tasks(families)

    taper = families["s2-single-waveguide"]
    varying = families["s3-2x2"]
    assert taper["parameter_values_um"] == [0.675, 0.7875, 0.9, 1.0125, 1.125]
    assert taper["formal_resolutions"] == [10, 14, 18]
    assert varying["parameter_values_um"] == [0.3, 0.35, 0.4, 0.45, 0.5]
    assert varying["formal_resolutions"] == [14, 18, 22]
    assert len(tasks) == 24
    assert all(task.parameter_factor != 1.0 for task in tasks)

    taper_low = taper["records_by_factor"]["0.75"]
    taper_path = next(
        path for path in taper_low["geometry"]["paths"]
        if path["name"] == "symmetric_taper"
    )
    assert max(taper_path["width_um"]) == pytest.approx(0.675)
    assert taper_path["width_um"][0] == pytest.approx(0.66)
    assert taper_path["width_um"][-1] == pytest.approx(0.66)

    varying_low = varying["records_by_factor"]["0.75"]
    a_approach = next(
        path for path in varying_low["geometry"]["paths"]
        if path["name"] == "a_approach"
    )
    b_approach = next(
        path for path in varying_low["geometry"]["paths"]
        if path["name"] == "b_approach"
    )
    assert sum(a_approach["y_coefficients"]) == pytest.approx(-0.48)
    assert sum(b_approach["y_coefficients"]) == pytest.approx(0.48)


def test_parameter_law_requires_effect_above_uncertainty_and_grid_consistent_trend():
    s4 = _module()
    points = [
        {
            "factor": factor,
            "channel_signature": "bands-1-4",
            "metrics_by_resolution": {
                10: {"total_transmission": base - 0.01},
                14: {"total_transmission": base - 0.001},
                18: {"total_transmission": base},
            },
        }
        for factor, base in zip(
            (0.75, 0.875, 1.0, 1.125, 1.25),
            (0.80, 0.84, 0.88, 0.92, 0.96),
        )
    ]

    law = s4.evaluate_parameter_law(
        points, {"total_transmission": 0.02}
    )

    metric = law["metrics"]["total_transmission"]
    assert metric["status"] == "resolved-monotonic-increasing"
    assert metric["endpoint_change"] == pytest.approx(0.16)
    assert metric["resolution_threshold"] == pytest.approx(0.02)


def test_parameter_law_reports_unresolved_and_segments_channel_changes():
    s4 = _module()
    points = [
        {
            "factor": factor,
            "channel_signature": "one-mode" if factor < 1.0 else "two-mode",
            "metrics_by_resolution": {
                10: {"mode_purity": value - 0.002},
                14: {"mode_purity": value - 0.001},
                18: {"mode_purity": value},
            },
        }
        for factor, value in zip(
            (0.75, 0.875, 1.0, 1.125, 1.25),
            (0.980, 0.982, 0.981, 0.983, 0.984),
        )
    ]

    law = s4.evaluate_parameter_law(points, {"mode_purity": 0.02})

    assert law["segmented"] is True
    assert law["segments"] == [[0.75, 0.875], [1.0, 1.125, 1.25]]
    assert law["metrics"]["mode_purity"]["status"] == "unresolved-within-tested-range"


def test_preflight_only_freezes_selection_and_inputs_without_solver_claims(tmp_path):
    s4 = _module()
    output = tmp_path / "s4"

    assert s4.main(["--output", str(output), "--preflight-only"]) == 0

    manifest = json.loads((output / "campaign-manifest.json").read_text())
    selection = json.loads((output / "stage-entry-selection.json").read_text())
    assert manifest["status"] == "preflight_passed"
    assert manifest["solver_invocations"] == 0
    assert manifest["hard_invocation_limit"] == 28
    assert manifest["planned_initial_solves"] == 24
    assert selection == s4.build_stage_entry_selection()
    assert len(list((output / "inputs" / "initial").glob("*.json"))) == 24
    assert not (output / "invocation-claims").exists()


def test_durable_claims_enforce_reduced_hard_limit_and_reconcile_rows(tmp_path):
    s4 = _module()
    families = s4.build_parameter_families(s4.build_stage_entry_selection())
    first, second = s4.build_initial_tasks(families)[:2]
    output = tmp_path / "campaign"
    manifest_path = output / "campaign-manifest.json"
    s4.write_json(manifest_path, {"solver_invocations": 27})

    assert s4.claim_invocation(output, manifest_path, first, hard_limit=28) == 28
    row = {
        "family_id": first.family_id,
        "case_id": first.case_id,
        "condition": first.condition,
        "resolution": first.resolution,
        "status": "accepted",
    }
    s4.complete_invocation_claim(output, first, row)
    assert s4.reconcile_claim_rows(output, []) == [row]

    with pytest.raises(RuntimeError, match="hard invocation limit"):
        s4.claim_invocation(output, manifest_path, second, hard_limit=28)


def test_central_reuse_and_fine_plan_are_family_bounded():
    s4 = _module()
    families = s4.build_parameter_families(s4.build_stage_entry_selection())

    reuse = s4.build_central_reuse_rows()
    fine = s4.build_fine_tasks(
        families,
        {
            "s2-single-waveguide": {
                "0.75": {"converged": False, "normalized_exceedance": 2.0},
                "1.25": {"converged": False, "normalized_exceedance": 1.2},
            },
            "s3-2x2": {
                "0.75": {"converged": True, "normalized_exceedance": 0.0},
                "1.25": {"converged": False, "normalized_exceedance": 1.1},
            },
        },
    )

    assert len(reuse) == 7
    assert {row["family_id"] for row in reuse} == {
        "s2-single-waveguide",
        "s3-2x2",
    }
    assert all(row["parameter_factor"] == 1.0 for row in reuse)
    assert [(task.family_id, task.parameter_factor, task.resolution) for task in fine] == [
        ("s2-single-waveguide", 1.25, 22),
        ("s3-2x2", 1.25, 26),
    ]


def test_reused_central_points_retain_upstream_convergence_evidence():
    s4 = _module()
    families = s4.build_parameter_families(s4.build_stage_entry_selection())

    decisions = s4.evaluate_campaign_points(
        s4.build_central_reuse_rows(), families
    )

    taper = decisions["s2-single-waveguide"]["1"]
    varying = decisions["s3-2x2"]["1"]
    assert taper["converged"] is True
    assert taper["comparison_pair"] == [18, 22]
    assert varying["converged"] is True
    assert varying["comparison_pair"] == [18, 22]
    assert set(taper["metrics_by_resolution"]) == {10, 14, 18, 22}
    assert set(varying["metrics_by_resolution"]) == {14, 18, 22}


def test_report_artifacts_disclose_selection_laws_and_limits(tmp_path):
    s4 = _module()
    selection = s4.build_stage_entry_selection()
    laws = {
        "s2-single-waveguide": {
            "segmented": False,
            "metrics": {
                "total_transmission": {
                    "status": "resolved-monotonic-increasing",
                    "endpoint_change": 0.12,
                }
            },
        }
    }

    s4.write_campaign_artifacts(
        tmp_path,
        selection=selection,
        rows=[],
        point_decisions={},
        laws=laws,
        invocation_count=0,
    )

    assert json.loads((tmp_path / "parameter-laws.json").read_text()) == laws
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["solver_invocations"] == 0
    assert summary["hard_invocation_limit"] == 28
    report = (tmp_path / "research-report.md").read_text()
    assert "s2-symmetric-taper" in report
    assert "s3-varying-gap-coupler" in report
    assert "s1-cross-section" in report
    assert "no extrapolation" in report.lower()
