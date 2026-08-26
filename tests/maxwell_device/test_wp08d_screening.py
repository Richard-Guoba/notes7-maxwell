from __future__ import annotations

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from experiments.maxwell_device import artifacts
from scripts import run_wp08d_directional_coupler as campaign


def _source_identity() -> dict[str, object]:
    files = {
        "solver.py": "a" * 64,
        "scripts/run_wp08d_directional_coupler.py": "c" * 64,
    }
    return {
        "producer_schema_version": 2,
        "git_commit": "b" * 40,
        "git_clean": True,
        "solver_source_files": files,
        "solver_source_digest": artifacts._fingerprint(files),
    }


def _record(
    *,
    gap: float = 0.4,
    length: float = 5.0,
    transition: float = 12.0,
    bar: float = 0.49,
    cross: float = 0.50,
    residual: float = 0.01,
) -> dict[str, object]:
    reflected = 0.0
    passive = 1.0 - residual - bar - cross
    return {
        "factors": {
            "gap_um": gap,
            "coupling_length_um": length,
            "transition_length_um": transition,
        },
        "resolution": 10,
        "round": "round1",
        "fingerprint": f"r10-{gap}-{length}-{transition}",
        "source_identity": _source_identity(),
        "geometry_audit": {"accepted": True},
        "metrics": {
            "accepted": True,
            "incident_flux_power": 1.0,
            "physical_port_fluxes": {
                "active_left": reflected,
                "passive_left": passive,
                "bar_right": bar,
                "cross_right": cross,
            },
            "power_balance_residual": residual,
            "total_transmission": bar + cross,
            "power_overshoot": 0.0,
            "total_outgoing_power": 1.0 - residual,
            "field_decay_accepted": True,
            "reference_equivalence_audit": {"accepted": True},
            "output_mode_purities": {"bar_right": 0.97, "cross_right": 0.98},
            "output_mode_purity_usable": {"bar_right": True, "cross_right": True},
            "output_modal_ledgers": {
                "bar_right": {"search_complete": True, "coverage_consistent": True},
                "cross_right": {"search_complete": True, "coverage_consistent": True},
            },
            "aggregate_modal_ledger": {
                "purity": 0.975,
                "purity_usable": True,
                "search_complete": True,
                "coverage_consistent": True,
            },
            "left_port_modal_diagnostics": {
                "active_left": {"search_complete": False},
                "passive_left": {"search_complete": False},
            },
        },
    }


def test_round1_is_exact_bounded_cartesian_grid() -> None:
    """A changed grid must not silently add, omit, or reorder R10 solves."""
    parent = campaign.load_parent()
    candidates = campaign.round1_candidates(parent)

    assert [factors for _, factors, _ in candidates] == [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.2, 0.4, 0.6)
        for length in (2.0, 4.0, 6.0, 8.0, 10.0)
    ]
    assert all(case.solver.resolution == 10 for _, _, case in candidates)
    assert len({json.dumps(case.canonical_record(), sort_keys=True) for _, _, case in candidates}) == 15
    for _, factors, case in candidates:
        parent_record = parent.canonical_record()
        candidate_record = case.canonical_record()
        assert candidate_record["materials"] == parent_record["materials"]
        assert candidate_record["source"] == parent_record["source"]
        assert candidate_record["boundaries"] == parent_record["boundaries"]
        assert campaign.coupler_geometry_audit(case)["factor_record"] == factors


def test_crossing_basin_uses_valid_signed_brackets_and_documented_order() -> None:
    """A worse bracket must not win a deterministic crossing-basin tie break."""
    records = (
        _record(gap=0.4, length=4.0, bar=0.500, cross=0.490),
        _record(gap=0.4, length=6.0, bar=0.490, cross=0.500),
        _record(gap=0.2, length=4.0, bar=0.505, cross=0.495, residual=0.0),
        _record(gap=0.2, length=6.0, bar=0.495, cross=0.505, residual=0.0),
    )

    basin = campaign.select_crossing_basin(records)

    assert basin is not None
    assert basin["factors"] == {"gap_um": 0.2, "coupling_length_um": 4.0}
    assert basin["left_factors"]["coupling_length_um"] == 4.0
    assert basin["right_factors"]["coupling_length_um"] == 6.0
    assert basin["interpolated_crossing_length_um"] == pytest.approx(5.0)
    assert campaign.select_crossing_basin((_record(bar=0.49, cross=0.50),)) is None


def _imbalanced_round1_bracket() -> tuple[dict[str, object], dict[str, object]]:
    """Return the legal 8--10 um R10 bracket whose endpoints miss only finalist balance."""
    return (
        _record(gap=0.4, length=8.0, bar=0.55, cross=0.44, residual=0.0),
        _record(gap=0.4, length=10.0, bar=0.44, cross=0.55, residual=0.0),
    )


def test_crossing_basin_allows_adjacent_round1_endpoints_rejected_only_for_imbalance() -> None:
    """A broad bracket may seed refinement even though neither endpoint is a finalist."""
    left, right = _imbalanced_round1_bracket()

    assert campaign.coupler_record_audit(left)["exclusion_reasons"] == [
        "right-output imbalance exceeds 0.02"
    ]
    assert campaign.coupler_record_audit(right)["exclusion_reasons"] == [
        "right-output imbalance exceeds 0.02"
    ]

    basin = campaign.select_crossing_basin((left, right))

    assert basin is not None
    assert basin["factors"] == {"gap_um": 0.4, "coupling_length_um": 8.0}
    assert basin["interpolated_crossing_length_um"] == pytest.approx(9.0)


@pytest.mark.parametrize(
    "failure_category",
    (
        "source_identity",
        "scheduled_identity",
        "geometry",
        "reference",
        "residual",
        "overshoot",
        "physical_flux",
        "right_purity",
        "right_coverage",
        "grid_adjacency",
        "stage_adjacency",
    ),
)
def test_crossing_basin_rejects_each_nonimbalance_gate(failure_category: str) -> None:
    """Basin eligibility relaxes only balance, never a second broad-point requirement."""
    left, right = _imbalanced_round1_bracket()
    metrics = left["metrics"]
    assert isinstance(metrics, dict)
    if failure_category == "source_identity":
        source = left["source_identity"]
        assert isinstance(source, dict)
        source["git_clean"] = False
    elif failure_category == "scheduled_identity":
        left["scheduled_identity_audit"] = {
            "accepted": False,
            "exclusion_reasons": ["test scheduled identity failure"],
        }
    elif failure_category == "geometry":
        left["geometry_audit"] = {"accepted": False}
    elif failure_category == "reference":
        metrics["reference_equivalence_audit"] = {"accepted": False}
    elif failure_category == "residual":
        rejected = _record(gap=0.4, length=8.0, bar=0.55, cross=0.40, residual=0.0200001)
        left = rejected
    elif failure_category == "overshoot":
        rejected = _record(gap=0.4, length=8.0, bar=0.56, cross=0.45, residual=-0.01)
        rejected_metrics = rejected["metrics"]
        assert isinstance(rejected_metrics, dict)
        rejected_metrics["power_overshoot"] = 0.01
        left = rejected
    elif failure_category == "physical_flux":
        ports = metrics["physical_port_fluxes"]
        assert isinstance(ports, dict)
        ports["passive_left"] = -0.01
        metrics["power_balance_residual"] = 0.01
        metrics["total_outgoing_power"] = 0.99
    elif failure_category == "right_purity":
        purities = metrics["output_mode_purities"]
        assert isinstance(purities, dict)
        purities["bar_right"] = 0.949999
    elif failure_category == "right_coverage":
        ledgers = metrics["output_modal_ledgers"]
        assert isinstance(ledgers, dict)
        bar_ledger = ledgers["bar_right"]
        assert isinstance(bar_ledger, dict)
        bar_ledger["coverage_consistent"] = False
    elif failure_category == "grid_adjacency":
        left["factors"] = {"gap_um": 0.4, "coupling_length_um": 6.0, "transition_length_um": 12.0}
    elif failure_category == "stage_adjacency":
        right["round"] = "round2"
    else:
        raise AssertionError(f"unhandled failure category: {failure_category}")

    assert campaign.select_crossing_basin((left, right)) is None


def test_round2_is_one_combined_design_and_removes_broad_duplicates() -> None:
    """Refinement must stay local instead of growing into a third search grid."""
    basin = {
        "factors": {"gap_um": 0.4, "coupling_length_um": 4.0},
        "interpolated_crossing_length_um": 5.2,
    }
    broad = campaign.round1_candidates(campaign.load_parent())
    completed = {
        (factor["gap_um"], factor["coupling_length_um"], factor["transition_length_um"])
        for _, factor, _ in broad
    }
    candidates = campaign.round2_candidates(
        campaign.load_parent(), basin, completed_factor_keys=completed,
    )

    factors = [factor for _, factor, _ in candidates]
    assert len(factors) <= 19
    assert [factor for factor in factors if factor["transition_length_um"] == 12.0] == [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.3, 0.4, 0.5)
        for length in (4.5, 5.0, 5.5)
    ]
    assert [factor for factor in factors if factor["transition_length_um"] == 14.0] == [
        {"gap_um": 0.4, "coupling_length_um": 5.0, "transition_length_um": 14.0},
        {"gap_um": 0.3, "coupling_length_um": 5.0, "transition_length_um": 14.0},
        {"gap_um": 0.5, "coupling_length_um": 5.0, "transition_length_um": 14.0},
        {"gap_um": 0.4, "coupling_length_um": 4.5, "transition_length_um": 14.0},
        {"gap_um": 0.4, "coupling_length_um": 5.5, "transition_length_um": 14.0},
    ]
    assert [factor for factor in factors if factor["transition_length_um"] == 16.0] == [
        {"gap_um": 0.4, "coupling_length_um": 5.0, "transition_length_um": 16.0},
        {"gap_um": 0.3, "coupling_length_um": 5.0, "transition_length_um": 16.0},
        {"gap_um": 0.5, "coupling_length_um": 5.0, "transition_length_um": 16.0},
        {"gap_um": 0.4, "coupling_length_um": 4.5, "transition_length_um": 16.0},
        {"gap_um": 0.4, "coupling_length_um": 5.5, "transition_length_um": 16.0},
    ]
    assert not {tuple(factor.values()) for factor in factors} & {
        (f["gap_um"], f["coupling_length_um"], f["transition_length_um"])
        for _, f, _ in broad
    }


def test_round2_cap_counts_infrastructure_retry_and_never_retries_physical_failure() -> None:
    """Retry accounting must stop before a 26th invocation and preserve physical failures."""
    parent = campaign.load_parent()
    candidates = campaign.round2_candidates(parent, {"factors": {"gap_um": 0.4}, "interpolated_crossing_length_um": 5.2})
    calls: list[str] = []

    def runner(condition, case):
        calls.append(condition)
        if len(calls) == 1:
            return {"failure_class": "infrastructure"}
        if len(calls) == 3:
            return {"failure_class": "physical"}
        return _record(
            gap=campaign.coupler_geometry_audit(case)["factor_record"]["gap_um"],
            length=campaign.coupler_geometry_audit(case)["factor_record"]["coupling_length_um"],
            transition=campaign.coupler_geometry_audit(case)["factor_record"]["transition_length_um"],
        )

    result = campaign.run_round("round2", candidates, runner, invocation_cap=25)

    assert result["solver_invocation_count"] <= 25
    assert len(calls) == result["solver_invocation_count"]
    assert result["invocation_ledger"][0]["failure_class"] == "infrastructure"
    assert sum(entry["condition"] == candidates[1][0] for entry in result["invocation_ledger"]) == 1


def test_screening_stops_after_round1_without_a_valid_broad_bracket() -> None:
    """A broad screen without a sign change must never start a replacement round."""
    def runner(condition, case):
        factors = campaign.coupler_geometry_audit(case)["factor_record"]
        return _record(
            gap=factors["gap_um"],
            length=factors["coupling_length_um"],
            transition=factors["transition_length_um"],
            bar=0.50,
            cross=0.49,
        )

    summary = campaign.run_screening(campaign.load_parent(), runner)

    assert summary["classification"] == "not_run_no_valid_broad_bracket"
    assert summary["round2"]["classification"] == "not_run_no_valid_broad_bracket"
    assert summary["solver_invocation_count"] == 15


@pytest.mark.parametrize(
    "mutation",
    [
        ("right_purity", 0.949999),
        ("aggregate_purity", 0.949999),
        ("imbalance", 0.0200001),
        ("overshoot", 0.000001),
        ("missing_port", None),
        ("incomplete_right_search", None),
        ("inconsistent_right_coverage", None),
        ("dirty_lineage", None),
        ("nonfinite", float("nan")),
    ],
)
def test_audit_excludes_every_invalid_right_or_physical_gate(mutation) -> None:
    """Each literal fixed gate must exclude a near miss on its raw value."""
    record = _record(bar=0.50, cross=0.49)
    kind, value = mutation
    metrics = record["metrics"]
    if kind == "right_purity":
        metrics["output_mode_purities"]["bar_right"] = value
    elif kind == "aggregate_purity":
        metrics["aggregate_modal_ledger"]["purity"] = value
    elif kind == "imbalance":
        metrics["physical_port_fluxes"]["bar_right"] = 0.99 * (1.0 + value) / 2.0
        metrics["physical_port_fluxes"]["cross_right"] = 0.99 * (1.0 - value) / 2.0
    elif kind == "overshoot":
        metrics["physical_port_fluxes"]["bar_right"] = 0.51
        metrics["physical_port_fluxes"]["cross_right"] = 0.50
        metrics["power_balance_residual"] = -0.01
        metrics["total_transmission"] = 1.01
        metrics["total_outgoing_power"] = 1.01
        metrics["power_overshoot"] = 0.01
    elif kind == "missing_port":
        metrics["physical_port_fluxes"].pop("passive_left")
    elif kind == "incomplete_right_search":
        metrics["output_modal_ledgers"]["bar_right"]["search_complete"] = False
    elif kind == "inconsistent_right_coverage":
        metrics["output_modal_ledgers"]["bar_right"]["coverage_consistent"] = False
    elif kind == "dirty_lineage":
        record["source_identity"]["git_clean"] = False
    elif kind == "nonfinite":
        metrics["physical_port_fluxes"]["bar_right"] = value

    audit = campaign.coupler_record_audit(record)
    assert audit["accepted"] is False
    assert audit["exclusion_reasons"]


def test_audit_rejects_only_residual_above_threshold_with_consistent_raw_fluxes() -> None:
    """Residual rejection must not rely on an unphysical negative passive-left flux."""
    baseline = _record(bar=0.50, cross=0.49)
    assert campaign.coupler_record_audit(baseline)["accepted"] is True

    record = _record(bar=0.49, cross=0.48, residual=0.0200001)
    metrics = record["metrics"]
    metrics["physical_port_fluxes"]["passive_left"] = 1.0 - 0.0200001 - 0.49 - 0.48
    metrics["total_transmission"] = 0.97
    metrics["total_outgoing_power"] = 1.0 - 0.0200001

    audit = campaign.coupler_record_audit(record)

    assert audit["accepted"] is False
    assert audit["exclusion_reasons"] == ["absolute signed residual exceeds 0.02"]


def test_audit_rejects_negative_passive_left_with_every_other_gate_valid() -> None:
    """The passive-left physical flux is a signed physical gate, not a modal diagnostic."""
    record = _record(bar=0.50, cross=0.49)
    metrics = record["metrics"]
    metrics["physical_port_fluxes"]["passive_left"] = -0.001
    metrics["power_balance_residual"] = 0.011
    metrics["total_outgoing_power"] = 0.989

    audit = campaign.coupler_record_audit(record)

    assert audit["accepted"] is False
    assert any("negative" in reason for reason in audit["exclusion_reasons"])


def test_left_modal_diagnostics_are_preserved_but_do_not_gate_finalist() -> None:
    """An incomplete left modal diagnostic must not exclude a physically valid output."""
    record = _record()

    audit = campaign.coupler_record_audit(record)

    assert audit["accepted"] is True
    assert audit["left_port_modal_diagnostics"] == record["metrics"]["left_port_modal_diagnostics"]
    assert campaign.select_finalist((record,)) is record


def test_finalist_order_is_exact_and_unique() -> None:
    """Each score operand must break the finalist tie in the stated order."""
    baseline = _record()
    worse_imbalance = _record(gap=0.6, bar=0.51, cross=0.49)
    worse_residual = _record(gap=0.5, residual=0.015)
    lower_minimum_purity = _record(gap=0.31)
    lower_minimum_purity["metrics"]["output_mode_purities"]["bar_right"] = 0.96
    lower_aggregate_purity = _record(gap=0.32)
    lower_aggregate_purity["metrics"]["aggregate_modal_ledger"]["purity"] = 0.97
    lower_transmission = _record(gap=0.33, bar=0.48, cross=0.49, residual=0.03)
    lower_transmission["metrics"]["power_balance_residual"] = 0.02
    lower_transmission["metrics"]["physical_port_fluxes"]["passive_left"] = 0.01
    longer_transition = _record(gap=0.34, transition=14.0)
    longer_length = _record(gap=0.35, length=6.0)
    smaller_gap = _record(gap=0.36)

    finalist = campaign.select_finalist((
        worse_imbalance, worse_residual, lower_minimum_purity,
        lower_aggregate_purity, lower_transmission, longer_transition,
        longer_length, smaller_gap, baseline,
    ))

    assert finalist is baseline


def test_finalist_ranking_dimensions_are_independently_ordered() -> None:
    """Each score dimension wins before every later tie-break, including transmission."""
    baseline = _record(gap=0.4, length=5.0, transition=12.0, bar=0.495, cross=0.495)

    worse_imbalance = _record(gap=0.6, length=4.0, transition=10.0, bar=0.50, cross=0.49)
    worse_residual = _record(gap=0.6, length=4.0, transition=10.0, bar=0.49, cross=0.49, residual=0.02)
    lower_minimum_purity = _record(gap=0.6, length=4.0, transition=10.0, bar=0.495, cross=0.495)
    lower_minimum_purity["metrics"]["output_mode_purities"]["bar_right"] = 0.96
    lower_aggregate_purity = _record(gap=0.6, length=4.0, transition=10.0, bar=0.495, cross=0.495)
    lower_aggregate_purity["metrics"]["aggregate_modal_ledger"]["purity"] = 0.97
    lower_transmission = _record(gap=0.6, length=4.0, transition=10.0, bar=0.49, cross=0.49)
    lower_transmission["metrics"]["physical_port_fluxes"]["passive_left"] = 0.01
    lower_transmission["metrics"]["total_transmission"] = 0.98
    longer_transition = _record(gap=0.6, length=4.0, transition=14.0, bar=0.495, cross=0.495)
    longer_length = _record(gap=0.6, length=6.0, transition=12.0, bar=0.495, cross=0.495)
    smaller_gap = _record(gap=0.3, length=5.0, transition=12.0, bar=0.495, cross=0.495)

    for competitor in (
        worse_imbalance, worse_residual, lower_minimum_purity,
        lower_aggregate_purity, lower_transmission, longer_transition,
        longer_length, smaller_gap,
    ):
        assert campaign.select_finalist((baseline, competitor)) is baseline


def _scheduled_record(condition, case, *, round_name: str, **kwargs):
    factors = campaign.coupler_geometry_audit(case)["factor_record"]
    record = _record(
        gap=factors["gap_um"],
        length=factors["coupling_length_um"],
        transition=factors["transition_length_um"],
        **kwargs,
    )
    record["round"] = round_name
    record["geometry_audit"] = campaign.coupler_geometry_audit(case)
    record["fingerprint"] = campaign.screening_fingerprint(
        case, factors, record["source_identity"], campaign.coupler_geometry_audit(case)
    )
    return record


def test_screening_rejects_when_round2_has_no_passing_point_without_round1_fallback() -> None:
    """A broad-screen pass is a basin seed, never a substitute finalist."""
    def runner(condition, case):
        factors = campaign.coupler_geometry_audit(case)["factor_record"]
        if condition.startswith("round1"):
            return _scheduled_record(
                condition,
                case,
                round_name="round1",
                bar=0.50 if factors["coupling_length_um"] <= 2.0 else 0.49,
                cross=0.49 if factors["coupling_length_um"] <= 2.0 else 0.50,
            )
        record = _scheduled_record(condition, case, round_name="round2")
        record["metrics"]["accepted"] = False
        return record

    summary = campaign.run_screening(campaign.load_parent(), runner)

    assert summary["round1"]["candidate_audits"]
    assert summary["round2"]["records"]
    assert summary["classification"] == "not_run_screen_rejected"
    assert summary["finalist"] is None


def test_round2_cap_stops_before_a_twenty_sixth_infrastructure_retry() -> None:
    """The invocation counter must be incremented before, and capped before, calls."""
    candidates = campaign.round2_candidates(
        campaign.load_parent(),
        {"factors": {"gap_um": 0.4}, "interpolated_crossing_length_um": 5.2},
    )
    calls = []

    def runner(condition, case):
        calls.append((condition, case))
        return {"failure_class": "infrastructure"}

    summary = campaign.run_round("round2", candidates, runner, invocation_cap=25)

    assert summary["classification"] == "stopped_round2_invocation_cap"
    assert len(calls) == 25
    assert summary["solver_invocation_count"] == 25
    assert [entry["invocation"] for entry in summary["invocation_ledger"]] == list(range(1, 26))


def test_infrastructure_label_with_physical_result_is_rejected_without_retry() -> None:
    """A completed physical result cannot be reclassified as retryable infrastructure."""
    condition, _, case = campaign.round1_candidates(campaign.load_parent())[0]
    calls = []

    def runner(current_condition, current_case):
        calls.append(current_condition)
        record = _scheduled_record(current_condition, current_case, round_name="round1")
        record["failure_class"] = "infrastructure"
        return record

    summary = campaign.run_round("round1", ((condition, campaign.round1_candidates(campaign.load_parent())[0][1], case),), runner)

    assert calls == [condition]
    assert summary["invocation_ledger"][0]["failure_class"] == "contradictory_failure_classification"
    assert summary["records"][0]["candidate_audit"]["accepted"] is False


def test_crossing_basin_requires_exact_grid_neighbors_without_bridging_missing_lengths() -> None:
    """A sign change across an omitted or off-grid length is not a broad-screen bracket."""
    skipped = (
        _record(gap=0.4, length=2.0, bar=0.50, cross=0.49),
        _record(gap=0.4, length=6.0, bar=0.49, cross=0.50),
    )
    off_grid = (
        _record(gap=0.4, length=4.0, bar=0.50, cross=0.49),
        _record(gap=0.4, length=5.0, bar=0.49, cross=0.50),
    )

    assert campaign.select_crossing_basin(skipped) is None
    assert campaign.select_crossing_basin(off_grid) is None


@pytest.mark.parametrize(
    ("mutation", "expected_reason"),
    [
        ("factors", "runner factors do not match the scheduled factors"),
        ("resolution", "runner resolution does not match scheduled R10"),
        ("source_identity", "source identity is missing or unverified"),
        ("geometry_audit", "runner geometry audit does not match scheduled geometry"),
        ("fingerprint", "runner fingerprint does not match canonical scheduled identity"),
        ("missing_source_identity", "source identity is missing"),
        ("missing_geometry_audit", "runner geometry audit is missing"),
        ("missing_fingerprint", "runner fingerprint does not match canonical scheduled identity"),
    ],
)
def test_run_round_rejects_each_scheduled_identity_component_independently(
    mutation, expected_reason
) -> None:
    """Every required scheduled identity field is checked from an otherwise valid record."""
    parent = campaign.load_parent()
    factors = {"gap_um": 0.2, "coupling_length_um": 2.0, "transition_length_um": 12.0}
    case = campaign._r10_case(campaign.candidate_case(parent, **factors))
    condition = "round1-gap-0.2-length-2.0"

    def runner(_condition, current_case):
        record = _scheduled_record(condition, current_case, round_name="round1")
        if mutation == "factors":
            record["factors"] = {"gap_um": 0.6, "coupling_length_um": 10.0, "transition_length_um": 12.0}
        elif mutation == "resolution":
            record["resolution"] = 14
        elif mutation == "source_identity":
            record["source_identity"]["git_clean"] = False
        elif mutation == "geometry_audit":
            record["geometry_audit"] = {**record["geometry_audit"], "accepted": False}
        elif mutation == "fingerprint":
            record["fingerprint"] = "stale-identity"
        elif mutation == "missing_source_identity":
            record.pop("source_identity")
        elif mutation == "missing_geometry_audit":
            record.pop("geometry_audit")
        elif mutation == "missing_fingerprint":
            record.pop("fingerprint")
        return record

    summary = campaign.run_round("round1", ((condition, factors, case),), runner)
    record = summary["records"][0]
    scheduled = record["scheduled_identity_audit"]

    assert record["factors"] == factors
    assert record["resolution"] == 10
    assert record["geometry_audit"] == campaign.coupler_geometry_audit(case)
    assert scheduled["accepted"] is False
    assert expected_reason in scheduled["exclusion_reasons"]
    assert record["candidate_audit"]["accepted"] is False


def test_finalist_rejects_equal_rank_and_duplicate_identity_as_ambiguous() -> None:
    """A tied or duplicated passing finalist must fail closed rather than use input order."""
    first = _record(gap=0.4, length=5.0)
    second = _record(gap=0.4, length=5.0)
    second["fingerprint"] = "a-distinct-but-equal-score"

    selection = campaign.finalist_selection_audit((first, second))

    assert selection["accepted"] is False
    assert selection["classification"] == "ambiguous_finalist_rank"
    assert campaign.select_finalist((first, second)) is None

    second["fingerprint"] = first["fingerprint"]
    duplicate = campaign.finalist_selection_audit((first, second))
    assert duplicate["accepted"] is False
    assert duplicate["classification"] == "ambiguous_finalist_identity"


def test_unexpected_runner_exception_propagates_without_retry() -> None:
    """Programming/data errors are never silently reclassified as infrastructure."""
    condition, factors, case = campaign.round1_candidates(campaign.load_parent())[0]
    calls = []

    def runner(_condition, _case):
        calls.append(_condition)
        raise RuntimeError("bad runner data")

    with pytest.raises(RuntimeError, match="bad runner data"):
        campaign.run_round("round1", ((condition, factors, case),), runner)
    assert calls == [condition]


def test_physical_failure_class_rejects_otherwise_passing_metrics() -> None:
    """A physical failure label is terminal evidence even if metrics look acceptable."""
    record = _record()
    record["failure_class"] = "physical"

    audit = campaign.coupler_record_audit(record)

    assert audit["accepted"] is False
    assert any("physical failure" in reason for reason in audit["exclusion_reasons"])


def test_crossing_basin_stage_filters_each_record_in_both_input_orders() -> None:
    """Round-2 records never enter a broad bracket regardless of the trailing record."""
    r1_left = _record(gap=0.4, length=4.0, bar=0.50, cross=0.49)
    r1_right = _record(gap=0.4, length=6.0, bar=0.49, cross=0.50)
    r2_left = _record(gap=0.2, length=4.0, bar=0.50, cross=0.49, residual=0.0)
    r2_right = _record(gap=0.2, length=6.0, bar=0.49, cross=0.50, residual=0.0)
    r2_left["round"] = "round2"
    r2_right["round"] = "round2"

    trailing_round2 = campaign.select_crossing_basin((r1_left, r1_right, r2_left))
    trailing_round1 = campaign.select_crossing_basin((r2_left, r2_right, r1_left, r1_right))

    assert trailing_round2 is not None
    assert trailing_round1 is not None
    assert trailing_round2["factors"]["gap_um"] == 0.4
    assert trailing_round1["factors"]["gap_um"] == 0.4


def test_finalist_recomputes_raw_audit_instead_of_trusting_embedded_audit() -> None:
    """A stale passing candidate_audit cannot hide a rejected physical record."""
    record = _record()
    record["metrics"]["accepted"] = False
    record["candidate_audit"] = {"accepted": True, "score_operands": {}}

    selection = campaign.finalist_selection_audit((record,))

    assert selection["accepted"] is False
    assert selection["classification"] == "not_run_screen_rejected"


def test_cap_with_unresolved_round2_candidates_rejects_early_passing_record() -> None:
    """An incomplete capped round cannot promote its first passing physical result."""
    calls = []

    def runner(condition, case):
        factors = campaign.coupler_geometry_audit(case)["factor_record"]
        if condition.startswith("round1"):
            return _scheduled_record(
                condition,
                case,
                round_name="round1",
                bar=0.50 if factors["coupling_length_um"] <= 2.0 else 0.49,
                cross=0.49 if factors["coupling_length_um"] <= 2.0 else 0.50,
            )
        calls.append(condition)
        if len(calls) == 1:
            return _scheduled_record(condition, case, round_name="round2")
        return {"failure_class": "infrastructure"}

    summary = campaign.run_screening(campaign.load_parent(), runner)

    assert summary["round2"]["classification"] == "stopped_round2_invocation_cap"
    assert summary["round2"]["unresolved_factor_keys"]
    assert summary["classification"] == "not_run_screen_incomplete_round2"
    assert summary["finalist"] is None


def test_source_digest_covers_wp08d_campaign(tmp_path, monkeypatch) -> None:
    """Changing the campaign implementation must change producer source identity."""
    for relative in artifacts.SOLVER_SOURCE_FILES:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("unchanged\n", encoding="utf-8")
    campaign_path = tmp_path / "scripts/run_wp08d_directional_coupler.py"
    monkeypatch.setattr(artifacts, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        artifacts.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=("a" * 40 + "\n") if "rev-parse" in args[0] else ""
        ),
    )

    first = artifacts.producer_identity(require_clean=True)
    campaign_path.write_text("changed\n", encoding="utf-8")
    second = artifacts.producer_identity(require_clean=True)

    assert first["solver_source_digest"] != second["solver_source_digest"]
