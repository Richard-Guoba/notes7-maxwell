from __future__ import annotations

from collections.abc import Mapping
import os
import subprocess
import sys

import pytest

from experiments.maxwell_device.artifacts import _fingerprint
from scripts import run_wp08c_y_qualification as campaign


_SOURCE_FILES = {"solver.py": "c" * 64}
SOURCE_IDENTITY = {
    "producer_schema_version": 2,
    "git_commit": "a" * 40,
    "git_clean": True,
    "solver_source_files": _SOURCE_FILES,
    "solver_source_digest": _fingerprint(_SOURCE_FILES),
}


def _ledger(port: str, desired: float = 49.0, forward: float = 50.0) -> dict[str, object]:
    purity = desired / forward
    return {
        "port_name": port,
        "configured_bands": [1],
        "band_classifications": {"1": "propagating"},
        "desired_forward_modal_power": desired,
        "forward_modal_total": forward,
        "backward_modal_total": 0.1,
        "modal_net_flux": forward - 0.1,
        "signed_monitor_flux": 50.0,
        "modal_coverage_fraction": (forward - 0.1) / 50.0,
        "unrepresented_signed_monitor_flux": 0.1,
        "purity": purity,
        "legacy_forward_mode_over_signed_flux_ratio": desired / 50.0,
        "search_complete": True,
        "coverage_consistent": True,
        "purity_usable": True,
        "purity_accepted": purity >= 0.95,
        "invalidity_reasons": [],
    }


def _record(case, transmission: float = 0.98) -> dict[str, object]:
    upper = _ledger("upper")
    lower = _ledger("lower")
    aggregate = {
        "configured_bands": [1],
        "desired_forward_modal_power": 98.0,
        "forward_modal_total": 100.0,
        "backward_modal_total": 0.2,
        "modal_net_flux": 99.8,
        "signed_monitor_flux": 100.0,
        "modal_coverage_fraction": 0.998,
        "unrepresented_signed_monitor_flux": 0.2,
        "purity": 0.98,
        "legacy_forward_mode_over_signed_flux_ratio": 0.98,
        "search_complete": True,
        "coverage_consistent": True,
        "purity_usable": True,
        "purity_accepted": True,
        "invalidity_reasons": [],
    }
    return {
        "case_id": case.case_id,
        "resolution": case.solver.resolution,
        "metrics": {
            "accepted": True,
            "power_balance_residual": 0.01,
            "power_balance_accepted": True,
            "total_transmission": transmission,
            "field_decay_ratio": 0.0005,
            "field_decay_accepted": True,
            "power_overshoot": 0.0,
            "nonnegative_reflection_accepted": True,
            "nonnegative_output_fluxes_accepted": True,
            "output_fluxes": {"upper": 50.0, "lower": 50.0},
            "output_modal_ledgers": {"upper": upper, "lower": lower},
            "aggregate_modal_ledger": aggregate,
            "mode_purity": 0.98,
            "mode_purity_usable": True,
            "mode_purity_accepted": True,
            "output_mode_purities": {"upper": 0.98, "lower": 0.98},
            "output_mode_purity_usable": {"upper": True, "lower": True},
            "output_mode_purity_accepted": {"upper": True, "lower": True},
            "all_output_mode_purities_accepted": True,
            "modal_search_complete": True,
            "modal_coverage_consistent": True,
            "legacy_forward_mode_over_signed_flux_ratio": 0.98,
        },
        "result_path": f"/results/{case.case_id}/r{case.solver.resolution}",
    }


def _preflight(case, record: Mapping[str, object] | None = None) -> dict[str, object]:
    return campaign.build_preflight(case, SOURCE_IDENTITY, record or _record(case))


def test_preflight_accepts_complete_metric_and_geometry_evidence() -> None:
    case = campaign.load_candidate()
    preflight = _preflight(case)

    assert preflight["accepted"] is True
    assert preflight["geometry_audit"]["accepted"] is True
    assert preflight["metric_audit"]["accepted"] is True
    assert preflight["source_identity"] == SOURCE_IDENTITY


def test_failed_preflight_makes_no_official_solver_calls() -> None:
    case = campaign.load_candidate()
    record = _record(case)
    record["metrics"]["aggregate_modal_ledger"]["search_complete"] = False
    preflight = _preflight(case, record)
    calls = []

    result = campaign.run_convergence(
        case, SOURCE_IDENTITY, preflight, lambda level: calls.append(level)
    )

    assert calls == []
    assert result["classification"] == "not_run_preflight_rejected"


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        (lambda metrics: metrics.update(power_balance_residual=0.0201), "residual"),
        (
            lambda metrics: metrics["output_modal_ledgers"]["upper"].update(
                purity=0.949
            ),
            "upper corrected purity",
        ),
        (
            lambda metrics: metrics.update(
                output_fluxes={"upper": 52.0, "lower": 48.0}
            ),
            "imbalance",
        ),
    ],
)
def test_metric_preflight_rejects_any_fixed_r10_gate(mutation, expected) -> None:
    case = campaign.load_candidate()
    record = _record(case)
    mutation(record["metrics"])

    preflight = _preflight(case, record)

    assert preflight["accepted"] is False
    assert any(expected in failure for failure in preflight["failures"])


def test_convergence_runs_exact_grids_on_one_parent_after_preflight() -> None:
    case = campaign.load_candidate()
    calls = []

    def runner(level):
        calls.append(level)
        return _record(level, {10: 0.97, 14: 0.98, 18: 0.99}[level.solver.resolution])

    summary = campaign.run_convergence(
        case, SOURCE_IDENTITY, _preflight(case), runner
    )

    assert [level.solver.resolution for level in calls] == [10, 14, 18]
    assert len({level.boundaries.cell_size_um for level in calls}) == 1
    assert summary["r14_to_r18_transmission_drift"] == pytest.approx(0.01)
    assert summary["eligible_for_sensitivity"] is True


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("power_balance_residual",), 0.021),
        (("aggregate_modal_ledger", "purity"), 0.94),
        (("output_modal_ledgers", "lower", "purity"), 0.94),
        (("aggregate_modal_ledger", "search_complete"), False),
        (("aggregate_modal_ledger", "coverage_consistent"), False),
    ],
)
def test_any_fixed_grid_failure_prevents_sensitivity(path, value) -> None:
    case = campaign.load_candidate()

    def runner(level):
        record = _record(level)
        target = record["metrics"]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        return record

    convergence = campaign.run_convergence(
        case, SOURCE_IDENTITY, _preflight(case), runner
    )
    calls = []
    sensitivity = campaign.run_sensitivity(
        case,
        convergence,
        SOURCE_IDENTITY,
        lambda variant: calls.append(variant),
    )

    assert calls == []
    assert convergence["eligible_for_sensitivity"] is False
    assert sensitivity["classification"] == "not_run_parent_rejected"


def test_diagnostic_variants_are_ordered_one_factor_changes() -> None:
    case = campaign.load_candidate()
    variants = campaign.diagnostic_variants(case)

    assert [(condition, factor) for condition, factor, _ in variants] == [
        ("baseline", "baseline"),
        ("monitors_toward_split_0.5um", "monitor_distance"),
        ("monitors_away_from_split_0.5um", "monitor_distance"),
        ("output_leads_longer_2um", "output_lead_length"),
        ("pml_distance_farther_1um", "pml_distance"),
        ("padding_high", "padding"),
        ("branches_longer_4um", "branch_adiabaticity"),
        ("branch_separation_reduced_1.5um", "branch_separation"),
    ]
    for condition, factor, variant in variants:
        validation = campaign.validate_diagnostic_variant(case, variant, factor)
        assert validation["accepted"] is True
        assert validation["condition_factor"] == factor
        assert variant.acceptance == case.acceptance
        assert variant.source == case.source
        assert variant.materials == case.materials
        if factor != "branch_adiabaticity":
            if factor != "branch_separation":
                assert variant.geometry.paths[1] == case.geometry.paths[1]
                assert variant.geometry.paths[2] == case.geometry.paths[2]
        else:
            baseline_audit = campaign.y_geometry_monitor_audit(case)
            variant_audit = campaign.y_geometry_monitor_audit(variant)
            for field in (
                "uniform_lead_before_monitor_um",
                "uniform_lead_after_monitor_um",
                "monitor_to_pml_inner_distance_um",
                "lead_end_to_pml_inner_distance_um",
            ):
                assert variant_audit[field] == baseline_audit[field]
        if factor == "branch_separation":
            assert variant.geometry.paths[1].offset_um == 2.0
            assert variant.geometry.paths[2].offset_um == -2.0
            assert variant.ports[1].position_um[1] == 2.25
            assert variant.ports[2].position_um[1] == -2.25


def test_diagnostic_variant_rejects_an_unapproved_gate_change() -> None:
    case = campaign.load_candidate()
    changed = case.model_copy(
        update={
            "acceptance": case.acceptance.model_copy(update={"power_tolerance": 0.03})
        }
    )

    with pytest.raises(ValueError, match="diagnostic changes disallowed fields"):
        campaign.validate_diagnostic_variant(case, changed, "pml_distance")


def test_run_diagnostics_builds_metric_preflight_from_baseline() -> None:
    case = campaign.load_candidate()
    calls = []

    def runner(condition, variant):
        calls.append((condition, variant.solver.resolution))
        return _record(variant)

    summary = campaign.run_diagnostics(case, SOURCE_IDENTITY, runner)

    assert calls == [
        ("baseline", 10),
        ("monitors_toward_split_0.5um", 10),
        ("monitors_away_from_split_0.5um", 10),
        ("output_leads_longer_2um", 10),
        ("pml_distance_farther_1um", 10),
        ("padding_high", 10),
        ("branches_longer_4um", 10),
        ("branch_separation_reduced_1.5um", 10),
    ]
    assert summary["preflight"]["accepted"] is True
    assert summary["records"][0]["condition"] == "baseline"
    assert summary["records"][0]["lineage"]["condition_factor"] == "baseline"
    assert all(item["result"]["resolution"] == 10 for item in summary["records"])


def test_main_routes_diagnose_to_requested_output(monkeypatch, tmp_path) -> None:
    calls = []
    monkeypatch.setattr(
        campaign,
        "_run_diagnostics_stage",
        lambda output: calls.append(output) or 0,
    )

    assert campaign.main(["diagnose", "--output", str(tmp_path)]) == 0
    assert calls == [tmp_path.resolve()]


def test_direct_script_entrypoint_resolves_sibling_runner() -> None:
    completed = subprocess.run(
        [sys.executable, "scripts/run_wp08c_y_qualification.py", "--help"],
        cwd=campaign.PROJECT_ROOT,
        env={
            **os.environ,
            "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "diagnose" in completed.stdout
