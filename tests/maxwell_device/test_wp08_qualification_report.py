from __future__ import annotations

from pathlib import Path

from scripts import assemble_wp08_qualification_report as report


def test_assembly_matches_authoritative_machine_evidence() -> None:
    evidence = report.assemble()

    assert evidence["outcome"] == {
        "qualified_cases": 0,
        "accepted_screening_records": 0,
        "rejected_screening_records": 21,
        "rejected_geometry_or_comparison_cases": 4,
        "authoritative_sensitivity_records": 40,
        "authoritative_sensitivity_rejected": 40,
        "authoritative_sensitivity_failed": 0,
    }
    assert len(evidence["grid_screening"]) == 22
    assert len(evidence["sensitivity_records"]) == 40
    assert {row["classification"] for row in evidence["sensitivity_records"]} == {"rejected"}

    conclusions = {row["case_id"]: row for row in evidence["sensitivity_conclusions"]}
    coupler = conclusions["wp08-directional-coupler-conventional-v2-candidate"]
    assert coupler["classification"] == "convergence-failing rejection"
    assert coupler["r14_to_r18_transmission_drift"] == 0.02751784928279155
    assert coupler["lineage_status"] == "validated_exact_lineage"
    assert conclusions["wp08-straight-screening"]["lineage_status"] == "missing_exact_lineage"
    assert conclusions["wp08-circular-bend-screening"]["lineage_status"] == "unverified_exact_lineage"
    assert conclusions["wp08-straight-screening"]["maximum_deltas"]["total_transmission"] == 0.03008551739186527

    comparisons = evidence["independent_comparisons"]
    assert len(comparisons) == 6
    assert {row["ruling"] for row in comparisons} == {"rejected_non_equivalent", "absent_planned"}
    assert all(row["numerical_difference"] is None for row in comparisons)
    assert all(row["numerical_difference_applicability"] == "not_applicable" for row in comparisons)

    plots = evidence["plot_inventory"]
    assert len(plots) == 100
    assert len({row["path"] for row in plots}) == 100
    assert all(Path(row["path"]).is_file() for row in plots)


def test_table_writer_is_deterministic(tmp_path: Path) -> None:
    evidence = report.assemble()
    first = tmp_path / "first"
    second = tmp_path / "second"
    report.write_tables(evidence, first)
    report.write_tables(evidence, second)

    names = {
        "qualification-evidence.json",
        "grid-screening.csv",
        "sensitivity-records.csv",
        "sensitivity-conclusions.csv",
        "plot-inventory.csv",
        "evidence-inventory.csv",
    }
    assert {path.name for path in first.iterdir()} == names
    assert {path.name for path in second.iterdir()} == names
    assert {path.name: path.read_bytes() for path in first.iterdir()} == {
        path.name: path.read_bytes() for path in second.iterdir()
    }
