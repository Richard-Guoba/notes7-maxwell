from __future__ import annotations

from copy import deepcopy

from scripts.assemble_wp08c_y_report import _verify_manifest, _write_outputs, classify_diagnostics

from tests.maxwell_device.test_wp08c_campaign import _record
from scripts import run_wp08c_y_qualification as campaign


def _diagnostics() -> dict[str, object]:
    case = campaign.load_candidate()
    passing = _record(case)
    return {
        "case_id": case.case_id,
        "records": [
            {
                "condition": "baseline",
                "factor": "baseline",
                "geometry_audit": {"accepted": True},
                "result": passing,
            }
        ],
    }


def test_report_fails_closed_when_every_r10_candidate_exceeds_residual() -> None:
    summary = _diagnostics()
    summary["records"][0]["result"]["metrics"]["power_balance_residual"] = 0.027
    summary["records"][0]["result"]["metrics"]["accepted"] = False

    report = classify_diagnostics(summary)

    assert report["qualified"] is False
    assert report["classification"] == "rejected_preflight"
    assert report["official_convergence"] == "not_run_preflight_rejected"
    assert report["sensitivity"] == "not_run_parent_rejected"
    assert "separately authorized" in report["wp09_recommendation"]


def test_report_does_not_treat_legacy_ratio_as_corrected_purity() -> None:
    summary = _diagnostics()
    record = summary["records"][0]["result"]
    record["metrics"]["output_modal_ledgers"]["upper"]["purity"] = 0.94
    record["metrics"]["output_modal_ledgers"]["upper"][
        "legacy_forward_mode_over_signed_flux_ratio"
    ] = 1.04

    report = classify_diagnostics(summary)

    assert report["qualified"] is False
    assert any(
        "corrected purity" in failure
        for failure in report["diagnostics"][0]["failures"]
    )


def test_report_requires_complete_consistent_modal_coverage() -> None:
    for field in ("search_complete", "coverage_consistent"):
        summary = deepcopy(_diagnostics())
        summary["records"][0]["result"]["metrics"]["output_modal_ledgers"][
            "lower"
        ][field] = False

        report = classify_diagnostics(summary)

        assert report["qualified"] is False
        assert report["diagnostics"][0]["metric_preflight_accepted"] is False


def test_permanent_report_outputs_have_a_hashed_manifest(tmp_path) -> None:
    report = classify_diagnostics(_diagnostics())
    report["selected_diagnostic_summary"] = "/results/summary.json"

    _write_outputs(tmp_path, report)

    assert _verify_manifest(tmp_path / "assembled", "manifest.json") == 3
