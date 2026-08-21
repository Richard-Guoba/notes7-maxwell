from __future__ import annotations

from scripts import run_wp08_sensitivity_campaign as campaign


def test_fixed_design_has_eight_conditions_per_candidate() -> None:
    assert [item.name for item in campaign.CONDITIONS] == [
        "baseline", "pml_low", "pml_high", "padding_low", "padding_high",
        "decay_stricter", "toward_device_0.5um", "away_from_device_0.5um",
    ]
    cases = campaign.build_campaign_cases()
    assert set(cases) == set(campaign.CANDIDATE_CASES)
    assert all(len(records) == 8 for records in cases.values())
    assert all(record.solver.resolution == 18 for records in cases.values() for record in records.values())


def test_port_variants_move_every_port_on_exact_path_anchor() -> None:
    records = campaign.build_campaign_cases()["wp08-directional-coupler-conventional-v2-candidate"]
    baseline = {port.name: port for port in records["baseline"].ports}
    toward = {port.name: port for port in records["toward_device_0.5um"].ports}
    away = {port.name: port for port in records["away_from_device_0.5um"].ports}
    assert toward["in"].position_um == (-11.25, -3.0)
    assert toward["bar"].position_um == (11.625, -3.0)
    assert toward["passive_left"].position_um == (-11.25, 3.0)
    assert away["in"].position_um == (-12.25, -3.0)
    assert away["bar"].position_um == (12.625, -3.0)
    assert baseline["in"].position_um == (-11.75, -3.0)
    for case in records.values():
        campaign.validate_port_anchors(case)


def test_sensitivity_stability_requires_unchanged_classification_and_each_delta() -> None:
    baseline = {"classification": "rejected", "metrics": {"total_transmission": 0.8, "power_balance_residual": 0.1, "mode_purity": 0.9}}
    variant = {"classification": "rejected", "metrics": {"total_transmission": 0.81, "power_balance_residual": 0.11, "mode_purity": 0.91}}
    assert campaign.compare_variant(baseline, variant)["accepted"] is True
    variant["metrics"]["mode_purity"] = 0.93
    assert campaign.compare_variant(baseline, variant)["accepted"] is False


def test_classification_uses_configured_stricter_decay_threshold() -> None:
    metrics = {"total_transmission": 0.8, "power_balance_residual": 0.0, "mode_purity": 0.99, "field_decay_ratio": 0.0005}
    assert campaign.classify(metrics, None, configured_decay_by=0.001) == "accepted_screening_not_qualified"
    assert campaign.classify(metrics, None, configured_decay_by=0.0001) == "rejected"


def test_expected_bundle_corruption_is_terminal(tmp_path, monkeypatch) -> None:
    case = campaign.build_campaign_cases()["wp08-straight-screening"]["baseline"]
    monkeypatch.setattr(campaign, "solver_versions", lambda: {"meep": "test"})
    root = tmp_path / case.case_id / campaign._bundle_fingerprint(case, 18, {"meep": "test"})
    root.mkdir(parents=True)
    (root / "input.json").write_text("{}")
    with __import__("pytest").raises(ValueError, match="corrupt expected"):
        campaign._existing_payload(tmp_path, case)
