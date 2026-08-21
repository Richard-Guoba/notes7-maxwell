from __future__ import annotations

import math

import pytest

from scripts import run_wp08c_y_qualification as campaign


def test_wp08c_case_is_y_only_and_preserves_fixed_gates() -> None:
    case = campaign.load_candidate()

    assert case.case_id == "wp08c-symmetric-y"
    assert case.solver.convergence_resolutions == [10, 14, 18]
    assert case.acceptance.power_tolerance == 0.02
    assert case.acceptance.max_resolution_transmission_drift == 0.02
    assert case.acceptance.minimum_mode_purity == 0.95
    assert campaign.CANDIDATE_CASE.name == "wp08c-symmetric-y.json"
    assert "s-bend" not in campaign.CANDIDATE_CASE.name
    assert "mmi" not in campaign.CANDIDATE_CASE.name
    assert "coupler" not in campaign.CANDIDATE_CASE.name


def test_y_audit_derives_monitor_lead_and_pml_clearances() -> None:
    audit = campaign.y_geometry_monitor_audit(campaign.load_candidate())

    assert audit["output_monitor_distance_from_split_um"] == {
        "upper": pytest.approx(21.5),
        "lower": pytest.approx(21.5),
    }
    assert audit["uniform_lead_before_monitor_um"] == {
        "upper": pytest.approx(5.5),
        "lower": pytest.approx(5.5),
    }
    assert audit["uniform_lead_after_monitor_um"] == {
        "upper": pytest.approx(2.5),
        "lower": pytest.approx(2.5),
    }
    assert audit["monitor_to_pml_inner_distance_um"] == {
        "upper": pytest.approx(1.5),
        "lower": pytest.approx(1.5),
    }
    assert audit["lead_end_to_pml_inner_distance_um"] == {
        "upper": pytest.approx(-1.0),
        "lower": pytest.approx(-1.0),
    }
    assert audit["branch_output_lead_continuity_error_um"] == 0.0
    assert audit["throat_branch_boundary_error_um"] == 0.0
    assert audit["maximum_branch_mirror_error_um"] == 0.0
    assert audit["output_outward_tangents"] == {
        "upper": [1.0, 0.0],
        "lower": [1.0, 0.0],
    }
    assert audit["output_mode_search_bands"] == {
        "upper": [1],
        "lower": [1],
    }
    assert audit["accepted"] is True


def test_normalized_imbalance_uses_positive_outward_signed_flux() -> None:
    result = campaign.normalized_output_imbalance(
        {"upper": 51.0, "lower": 49.0}
    )

    assert result == {
        "upper_outward_signed_flux": 51.0,
        "lower_outward_signed_flux": 49.0,
        "numerator": 2.0,
        "denominator": 100.0,
        "imbalance": 0.02,
        "usable": True,
        "accepted": True,
        "invalidity_reasons": [],
    }


@pytest.mark.parametrize(
    ("fluxes", "reason"),
    [
        ({"upper": 1.0}, "output flux evidence must contain exactly upper and lower"),
        ({"upper": 1.0, "lower": 1.0, "extra": 1.0}, "output flux evidence must contain exactly upper and lower"),
        ({"upper": 1.0, "lower": -1.0}, "output fluxes must be positive"),
        ({"upper": math.nan, "lower": 1.0}, "output fluxes must be finite"),
    ],
)
def test_normalized_imbalance_rejects_invalid_denominator_inputs(
    fluxes: dict[str, float], reason: str
) -> None:
    result = campaign.normalized_output_imbalance(fluxes)

    assert result["usable"] is False
    assert result["accepted"] is False
    assert reason in result["invalidity_reasons"]

