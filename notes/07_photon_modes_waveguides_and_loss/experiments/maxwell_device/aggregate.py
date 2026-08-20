"""Aggregate and rank solver-neutral parameter-study artifacts."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field, replace
import json
import math
from pathlib import Path
from typing import Literal, Mapping, Sequence

from .study import JSONValue, RankingMetric, StudyPlan
from .sweep import CaseState, case_directory, detect_case_state


SummaryStatus = Literal["accepted", "rejected", "failed", "incomplete", "missing"]


DEFAULT_RANKING_METRICS = (
    RankingMetric("loss_db", "minimize"),
    RankingMetric("footprint_um2", "minimize"),
    RankingMetric("mode_purity", "maximize"),
    RankingMetric("imbalance", "minimize"),
    RankingMetric("robustness", "maximize"),
)


@dataclass(frozen=True)
class SummaryRow:
    study_id: str
    fingerprint: str
    stage: str
    status: SummaryStatus
    parameters: Mapping[str, JSONValue] = field(default_factory=dict)
    metrics: Mapping[str, JSONValue] = field(default_factory=dict)
    rejection_reasons: tuple[str, ...] = ()
    message: str | None = None
    rank: int | None = None
    score: float | None = None
    run_directory: str | None = None

    def to_record(self) -> dict[str, JSONValue]:
        return {
            "study_id": self.study_id,
            "fingerprint": self.fingerprint,
            "stage": self.stage,
            "status": self.status,
            "parameters": dict(self.parameters),
            "metrics": dict(self.metrics),
            "rejection_reasons": list(self.rejection_reasons),
            "message": self.message,
            "rank": self.rank,
            "score": self.score,
            "run_directory": self.run_directory,
        }


def _load_mapping(path: Path) -> dict[str, JSONValue] | None:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return record if isinstance(record, dict) else None


def aggregate_results(plan: StudyPlan, output_root: Path) -> tuple[SummaryRow, ...]:
    """Build one deterministic row for every planned or filtered combination."""

    rows: list[SummaryRow] = []
    for case in plan.cases:
        state = detect_case_state(case, output_root)
        artifact_dir = case_directory(output_root, plan.study_id, case)
        if state is CaseState.COMPLETED:
            result = _load_mapping(artifact_dir / "result.json") or {}
            raw_metrics = result.get("metrics", {})
            metrics = dict(raw_metrics) if isinstance(raw_metrics, dict) else {}
            accepted_value = result.get("accepted", metrics.get("accepted", True))
            accepted = accepted_value if isinstance(accepted_value, bool) else False
            rows.append(
                SummaryRow(
                    study_id=plan.study_id,
                    fingerprint=case.fingerprint,
                    stage=case.stage,
                    status="accepted" if accepted else "rejected",
                    parameters=dict(case.parameters),
                    metrics=metrics,
                    rejection_reasons=() if accepted else ("acceptance_criteria",),
                    run_directory=str(artifact_dir),
                )
            )
        elif state is CaseState.FAILED:
            failure = _load_mapping(artifact_dir / "failure.json") or {}
            message = failure.get("message")
            rows.append(
                SummaryRow(
                    study_id=plan.study_id,
                    fingerprint=case.fingerprint,
                    stage=case.stage,
                    status="failed",
                    parameters=dict(case.parameters),
                    message=message if isinstance(message, str) else "unknown failure",
                    run_directory=str(artifact_dir),
                )
            )
        else:
            status: SummaryStatus = "incomplete" if artifact_dir.is_dir() else "missing"
            rows.append(
                SummaryRow(
                    study_id=plan.study_id,
                    fingerprint=case.fingerprint,
                    stage=case.stage,
                    status=status,
                    parameters=dict(case.parameters),
                    message=state.value,
                    run_directory=str(artifact_dir),
                )
            )

    rows.extend(
        SummaryRow(
            study_id=plan.study_id,
            fingerprint=rejected.fingerprint,
            stage="screening",
            status="rejected",
            parameters=dict(rejected.parameters),
            rejection_reasons=rejected.reasons,
            run_directory=str(Path(output_root) / plan.study_id / "screening" / rejected.fingerprint),
        )
        for rejected in plan.rejected
    )
    return tuple(rows)


def _numeric_metric(row: SummaryRow, path: str) -> float | None:
    value = row.metrics.get(path.removeprefix("metrics."))
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    return numeric if math.isfinite(numeric) else None


def rank_designs(
    rows: Sequence[SummaryRow],
    metrics: Sequence[RankingMetric] = DEFAULT_RANKING_METRICS,
) -> tuple[SummaryRow, ...]:
    """Rank accepted designs using a weighted normalized cost."""

    if not metrics:
        raise ValueError("at least one ranking metric is required")
    eligible = [
        row
        for row in rows
        if row.status == "accepted"
        and all(_numeric_metric(row, metric.path) is not None for metric in metrics)
    ]
    ranges: dict[str, tuple[float, float]] = {}
    for metric in metrics:
        values = [_numeric_metric(row, metric.path) for row in eligible]
        numeric_values = [value for value in values if value is not None]
        if numeric_values:
            ranges[metric.path] = (min(numeric_values), max(numeric_values))

    scored: list[SummaryRow] = []
    total_weight = sum(metric.weight for metric in metrics)
    for row in eligible:
        weighted_cost = 0.0
        for metric in metrics:
            value = _numeric_metric(row, metric.path)
            assert value is not None
            minimum, maximum = ranges[metric.path]
            if maximum == minimum:
                normalized = 0.0
            elif metric.goal == "minimize":
                normalized = (value - minimum) / (maximum - minimum)
            else:
                normalized = (maximum - value) / (maximum - minimum)
            weighted_cost += metric.weight * normalized
        scored.append(replace(row, score=weighted_cost / total_weight))

    scored.sort(key=lambda row: (row.score, row.fingerprint))
    ranked = [replace(row, rank=index) for index, row in enumerate(scored, start=1)]
    eligible_fingerprints = {row.fingerprint for row in eligible}
    ranked.extend(row for row in rows if row.fingerprint not in eligible_fingerprints)
    return tuple(ranked)


def _csv_value(value: JSONValue) -> str | int | float:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return value
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def write_summary(
    rows: Sequence[SummaryRow],
    *,
    csv_path: Path,
    json_path: Path,
) -> None:
    """Write deterministic flat CSV and structured JSON summary tables."""

    parameter_columns = sorted({key for row in rows for key in row.parameters})
    metric_columns = sorted({key for row in rows for key in row.metrics})
    fieldnames = [
        "study_id",
        "fingerprint",
        "stage",
        "status",
        "rank",
        "score",
        "rejection_reasons",
        "message",
        "run_directory",
        *(f"parameter.{key}" for key in parameter_columns),
        *(f"metric.{key}" for key in metric_columns),
    ]
    csv_path = Path(csv_path)
    json_path = Path(json_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            record: dict[str, object] = {
                "study_id": row.study_id,
                "fingerprint": row.fingerprint,
                "stage": row.stage,
                "status": row.status,
                "rank": "" if row.rank is None else row.rank,
                "score": "" if row.score is None else row.score,
                "rejection_reasons": ";".join(row.rejection_reasons),
                "message": row.message or "",
                "run_directory": row.run_directory or "",
            }
            record.update(
                (f"parameter.{key}", _csv_value(value))
                for key, value in row.parameters.items()
            )
            record.update(
                (f"metric.{key}", _csv_value(value))
                for key, value in row.metrics.items()
            )
            writer.writerow(record)
    json_path.write_text(
        json.dumps(
            [row.to_record() for row in rows],
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
