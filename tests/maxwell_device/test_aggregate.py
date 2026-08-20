from __future__ import annotations

import csv
import json

from experiments.maxwell_device.aggregate import (
    SummaryRow,
    aggregate_results,
    rank_designs,
    write_summary,
)
from experiments.maxwell_device.study import (
    Constraint,
    FieldRef,
    RankingMetric,
    StudyConfig,
    generate_cases,
)
from experiments.maxwell_device.sweep import run_study
from experiments.maxwell_device.sweep import case_directory


def _mixed_plan():
    return generate_cases(
        StudyConfig(
            study_id="aggregate-study",
            base_case={"geometry": {"radius_um": 3.0}},
            explicit_parameters=tuple(
                {"geometry.radius_um": value} for value in (3.0, 4.0, 5.0, 6.0, -1.0)
            ),
            constraints=(
                Constraint(
                    "positive_radius",
                    FieldRef("geometry.radius_um"),
                    "gt",
                    0.0,
                ),
            ),
        )
    )


def test_aggregation_handles_accepted_rejected_failed_and_missing(tmp_path) -> None:
    plan = _mixed_plan()

    def solve(case, _artifact_dir):
        if case.index == 2:
            raise RuntimeError("failed geometry")
        return {
            "metrics": {
                "accepted": case.index == 0,
                "loss_db": float(case.index + 1),
            }
        }

    run_study(plan, tmp_path, solve, max_cases=3)

    rows = aggregate_results(plan, tmp_path)

    assert [row.status for row in rows] == [
        "accepted",
        "rejected",
        "failed",
        "missing",
        "rejected",
    ]
    assert rows[2].message == "failed geometry"
    assert rows[4].rejection_reasons == ("positive_radius",)


def test_ranking_uses_weighted_normalized_metrics_and_stable_ties() -> None:
    rows = (
        SummaryRow(
            "s",
            "b",
            "screening",
            "accepted",
            metrics={"loss_db": 2.0, "mode_purity": 0.99},
        ),
        SummaryRow(
            "s",
            "a",
            "screening",
            "accepted",
            metrics={"loss_db": 1.0, "mode_purity": 0.95},
        ),
        SummaryRow(
            "s",
            "c",
            "screening",
            "accepted",
            metrics={"loss_db": 3.0, "mode_purity": 0.90},
        ),
        SummaryRow("s", "failed", "screening", "failed"),
    )
    metrics = (
        RankingMetric("loss_db", "minimize", weight=2.0),
        RankingMetric("mode_purity", "maximize", weight=1.0),
    )

    ranked = rank_designs(rows, metrics)

    assert [(row.fingerprint, row.rank) for row in ranked] == [
        ("a", 1),
        ("b", 2),
        ("c", 3),
        ("failed", None),
    ]


def test_summary_csv_and_json_are_byte_stable(tmp_path) -> None:
    rows = (
        SummaryRow(
            "s",
            "abc",
            "screening",
            "accepted",
            parameters={"geometry.radius_um": 3.0},
            metrics={"loss_db": 0.25},
            rank=1,
            score=0.0,
        ),
    )
    csv_path = tmp_path / "summary.csv"
    json_path = tmp_path / "summary.json"

    write_summary(rows, csv_path=csv_path, json_path=json_path)
    first_csv = csv_path.read_bytes()
    first_json = json_path.read_bytes()
    write_summary(rows, csv_path=csv_path, json_path=json_path)

    assert csv_path.read_bytes() == first_csv
    assert json_path.read_bytes() == first_json
    with csv_path.open(newline="") as stream:
        record = next(csv.DictReader(stream))
    assert record["parameter.geometry.radius_um"] == "3.0"
    assert record["metric.loss_db"] == "0.25"
    assert json.loads(first_json)[0]["rank"] == 1


def test_aggregation_distinguishes_started_incomplete_from_missing(tmp_path) -> None:
    plan = _mixed_plan()
    artifact_dir = case_directory(tmp_path, plan.study_id, plan.cases[0])
    artifact_dir.mkdir(parents=True)
    (artifact_dir / "state.json").write_text(json.dumps({
        "fingerprint": plan.cases[0].fingerprint,
        "status": "running",
        "updated_at": 10**20,
    }))

    rows = aggregate_results(plan, tmp_path)

    assert rows[0].status == "incomplete"
    assert rows[1].status == "missing"
