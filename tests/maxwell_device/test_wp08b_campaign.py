from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.maxwell_device import artifacts
from experiments.maxwell_device.case import load_case
from scripts import run_wp08b_requalification as campaign


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_IDENTITY = {
    "producer_schema_version": 2,
    "git_commit": "a" * 40,
    "git_clean": True,
    "solver_source_files": {"solver.py": "c" * 64},
    "solver_source_digest": "0" * 64,
}


def _case(name: str = "wp08b-smooth-s-bend"):
    return load_case(campaign.CANDIDATE_CASES[name])


def _passing_metrics() -> dict[str, object]:
    return {
        "accepted": True,
        "power_balance_residual": 0.01,
        "total_transmission": 0.98,
        "field_decay_ratio": 0.0005,
        "mode_purity": 0.97,
        "mode_purity_usable": True,
        "power_overshoot": 0.0,
        "nonnegative_reflection_accepted": True,
        "nonnegative_output_fluxes_accepted": True,
        "output_mode_purities": {"out": 0.97},
        "output_mode_purity_usable": {"out": True},
    }


def _record(case, transmission: float) -> dict[str, object]:
    metrics = {**_passing_metrics(), "total_transmission": transmission}
    return {
        "case_id": case.case_id,
        "resolution": case.solver.resolution,
        "metrics": metrics,
        "result_path": f"/results/{case.case_id}/r{case.solver.resolution}",
    }


def test_screen_runs_exact_grids_with_distinct_runs_on_one_parent() -> None:
    calls = []

    def runner(case):
        calls.append(case)
        return _record(case, {10: 0.965, 14: 0.975, 18: 0.98}[case.solver.resolution])

    summary = campaign.run_screening(_case(), SOURCE_IDENTITY, runner)

    assert [case.solver.resolution for case in calls] == [10, 14, 18]
    assert len({case.boundaries.cell_size_um for case in calls}) == 1
    assert len({case.source for case in calls}) == 1
    lineage = summary["convergence_identity"]
    assert len({item["run_fingerprint"] for item in lineage["runs"]}) == 3
    assert len({item["parent_fingerprint"] for item in lineage["runs"]}) == 1
    assert summary["eligible_for_sensitivity"] is True


@pytest.mark.parametrize(
    "mutation",
    [
        {"power_balance_residual": 0.021},
        {"total_transmission": 1.001, "power_overshoot": 0.001},
        {"field_decay_ratio": 0.0011},
        {"mode_purity": 0.94},
        {"mode_purity_usable": False},
        {"nonnegative_output_fluxes_accepted": False},
    ],
)
def test_sensitivity_makes_no_calls_after_any_parent_gate_failure(
    mutation: dict[str, object]
) -> None:
    case = _case()

    def screen_runner(level):
        record = _record(level, 0.98)
        record["metrics"].update(mutation)
        return record

    screening = campaign.run_screening(case, SOURCE_IDENTITY, screen_runner)
    calls = []
    result = campaign.run_sensitivity(
        case, screening, SOURCE_IDENTITY, lambda variant: calls.append(variant)
    )

    assert calls == []
    assert result["classification"] == "not_run_parent_rejected"


def test_y_per_output_purity_and_imbalance_stop_sensitivity() -> None:
    case = _case("wp08b-symmetric-y")

    def runner(level):
        record = _record(level, 0.98)
        record["metrics"].update(
            output_mode_purities={"upper": 0.97, "lower": 0.94},
            output_mode_purity_usable={"upper": True, "lower": True},
        )
        record["imbalance"] = 0.021
        return record

    screening = campaign.run_screening(case, SOURCE_IDENTITY, runner)
    calls = []
    campaign.run_sensitivity(
        case, screening, SOURCE_IDENTITY, lambda variant: calls.append(variant)
    )

    assert calls == []
    assert any("output lower" in failure for failure in screening["failures"])
    assert any("imbalance" in failure for failure in screening["failures"])


@pytest.mark.parametrize("missing", ["purities", "usability", "imbalance"])
def test_y_missing_output_evidence_fails_closed(missing: str) -> None:
    case = _case("wp08b-symmetric-y")

    def runner(level):
        record = _record(level, 0.98)
        record["metrics"].update(
            output_mode_purities={"upper": 0.97, "lower": 0.97},
            output_mode_purity_usable={"upper": True, "lower": True},
        )
        record["imbalance"] = 0.0
        if missing == "purities":
            record["metrics"].pop("output_mode_purities")
        elif missing == "usability":
            record["metrics"].pop("output_mode_purity_usable")
        else:
            record.pop("imbalance")
        return record

    summary = campaign.run_screening(case, SOURCE_IDENTITY, runner)

    assert summary["eligible_for_sensitivity"] is False
    assert any("Y output evidence" in failure for failure in summary["failures"])


def test_sensitivity_variants_are_six_valid_one_factor_changes() -> None:
    case = _case()
    screening = campaign.run_screening(
        case, SOURCE_IDENTITY, lambda level: _record(level, 0.98)
    )
    calls = []

    def runner(variant):
        calls.append(variant)
        return _record(variant, 0.98)

    result = campaign.run_sensitivity(case, screening, SOURCE_IDENTITY, runner)

    assert [item["condition"] for item in result["records"]] == [
        "pml_low",
        "pml_high",
        "padding_low",
        "padding_high",
        "ports_toward_0.25um",
        "ports_away_0.25um",
    ]
    assert len(calls) == 6
    assert all(item["lineage"]["unchanged_parent_case_id"] == case.case_id for item in result["records"])
    assert result["classification"] == "qualified"


def test_sensitivity_requires_backend_acceptance() -> None:
    case = _case()
    screening = campaign.run_screening(
        case, SOURCE_IDENTITY, lambda level: _record(level, 0.98)
    )

    def runner(variant):
        record = _record(variant, 0.98)
        record["metrics"]["accepted"] = False
        return record

    result = campaign.run_sensitivity(case, screening, SOURCE_IDENTITY, runner)

    assert result["classification"] == "rejected_sensitivity"
    assert all(
        "backend acceptance is false" in failure for failure in result["failures"]
    )


def test_stale_qualified_sensitivity_does_not_match_newer_screen(tmp_path: Path) -> None:
    old_screen = tmp_path / "screen-old" / "summary.json"
    new_screen = tmp_path / "screen-new" / "summary.json"
    sensitivity_path = tmp_path / "sensitivity" / "summary.json"
    screening = {
        "execution": {"execution_id": "new"},
        "source_identity": SOURCE_IDENTITY,
    }
    sensitivity = {
        "classification": "qualified",
        "parent_screening_summary": str(old_screen),
        "parent_screening_execution_id": "old",
        "parent_screening_source_identity": SOURCE_IDENTITY,
    }

    assert campaign._sensitivity_matches_screening(
        new_screen, screening, sensitivity_path, sensitivity
    ) is False


def test_port_sensitivity_planes_remain_separated_from_fixed_source() -> None:
    variants = campaign._sensitivity_variants(_case())
    port_variants = [variant for _, factor, variant in variants if factor == "port"]

    assert {
        abs(displacement)
        for variant in port_variants
        for displacement in variant.solver.monitor_displacements_um.values()
    } == {0.25}


def test_euler_is_required_fallback_only_when_s_bend_does_not_qualify() -> None:
    assert campaign.required_bend_cases({"eligible_for_sensitivity": False}) == [
        "wp08b-euler-fallback"
    ]
    assert campaign.required_bend_cases({"eligible_for_sensitivity": True}) == []


def test_source_digest_changes_when_wp08b_lineage_code_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for relative in artifacts.SOLVER_SOURCE_FILES:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("unchanged\n", encoding="utf-8")
    lineage_path = (
        tmp_path
        / "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/qualification.py"
    )
    lineage_path.parent.mkdir(parents=True, exist_ok=True)
    lineage_path.write_text("first\n", encoding="utf-8")
    campaign_path = tmp_path / "scripts/run_wp08b_requalification.py"
    campaign_path.parent.mkdir(parents=True, exist_ok=True)
    campaign_path.write_text("campaign\n", encoding="utf-8")
    monkeypatch.setattr(artifacts, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        artifacts.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=("a" * 40 + "\n") if "rev-parse" in args[0] else ""
        ),
    )

    first = artifacts.producer_identity(require_clean=True)
    lineage_path.write_text("second\n", encoding="utf-8")
    second = artifacts.producer_identity(require_clean=True)

    assert first["solver_source_digest"] != second["solver_source_digest"]
    assert str(lineage_path.relative_to(tmp_path)) in first["solver_source_files"]
    assert str(campaign_path.relative_to(tmp_path)) in first["solver_source_files"]
