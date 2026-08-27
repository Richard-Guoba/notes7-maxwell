#!/usr/bin/env python3
"""Run the bounded progressive S4 single-parameter-law campaign."""

from __future__ import annotations

import argparse
from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping, NamedTuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
S1_DECISION = RESULTS_ROOT / (
    "progressive-s1-cross-sections/"
    "s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f/"
    "reports/authoritative/next-stage-decision.json"
)
S2_SUMMARY = RESULTS_ROOT / "progressive-s2-single-waveguide/summary.json"
S3_SUMMARY = RESULTS_ROOT / "progressive-s3-two-waveguide/summary.json"
S0_SUMMARY = RESULTS_ROOT / "master-convergence-2d/summary.json"
DEFAULT_OUTPUT = RESULTS_ROOT / "progressive-s4-parameter-laws"
STUDY_ID = "progressive-s4-parameter-laws"

REPORTING_FLOORS = {
    "total_transmission": 0.02,
    "reflectance": 0.02,
    "power_balance_residual": 0.02,
    "mode_purity": 0.02,
    "insertion_loss_db": 0.05,
    "corrected_phase_rad": 0.05,
    "split_fraction_first": 0.02,
    "split_fraction_second": 0.02,
    "normalized_imbalance": 0.02,
}


class SolveTask(NamedTuple):
    family_id: str
    case_id: str
    condition: str
    resolution: int
    parameter_factor: float
    parameter_value_um: float
    record: dict[str, Any]


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def write_csv(path: Path, rows: list[Mapping[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row}) or [
        "family_id",
        "parameter_factor",
        "parameter_value_um",
        "status",
    ]
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def _task_key(task: SolveTask) -> tuple[str, str, int]:
    return task.case_id, task.condition, task.resolution


def _row_key(row: Mapping[str, Any]) -> tuple[str, str, int]:
    return str(row["case_id"]), str(row["condition"]), int(row["resolution"])


def _claim_path(output: Path, task: SolveTask) -> Path:
    digest = hashlib.sha256(
        json.dumps(
            [task.family_id, task.case_id, task.condition, task.resolution, task.record],
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return output / "invocation-claims" / f"{digest}.json"


def claim_invocation(
    output: Path,
    manifest_path: Path,
    task: SolveTask,
    *,
    hard_limit: int,
) -> int:
    path = _claim_path(output, task)
    if path.exists():
        raise RuntimeError(f"solver invocation is already claimed: {_task_key(task)}")
    manifest = read_json(manifest_path)
    count = int(manifest.get("solver_invocations", 0))
    if count >= hard_limit:
        raise RuntimeError("hard invocation limit has been reached")
    write_json(
        path,
        {
            "schema_version": 1,
            "family_id": task.family_id,
            "case_id": task.case_id,
            "condition": task.condition,
            "resolution": task.resolution,
            "parameter_factor": task.parameter_factor,
            "parameter_value_um": task.parameter_value_um,
            "claimed_unix": time.time(),
            "state": "started",
        },
    )
    manifest["solver_invocations"] = count + 1
    write_json(manifest_path, manifest)
    return count + 1


def complete_invocation_claim(
    output: Path, task: SolveTask, row: Mapping[str, Any]
) -> None:
    path = _claim_path(output, task)
    claim = read_json(path)
    claim.update(
        {"state": "completed", "completed_unix": time.time(), "row": dict(row)}
    )
    write_json(path, claim)


def reconcile_claim_rows(
    output: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    indexed = {_row_key(row): dict(row) for row in rows}
    for path in sorted((output / "invocation-claims").glob("*.json")):
        claim = read_json(path)
        key = (
            str(claim["case_id"]),
            str(claim["condition"]),
            int(claim["resolution"]),
        )
        if key in indexed:
            continue
        saved = claim.get("row")
        if claim.get("state") == "completed" and isinstance(saved, Mapping):
            indexed[key] = dict(saved)
        else:
            indexed[key] = {
                "family_id": claim["family_id"],
                "case_id": key[0],
                "condition": key[1],
                "resolution": key[2],
                "parameter_factor": claim["parameter_factor"],
                "parameter_value_um": claim["parameter_value_um"],
                "status": "failed",
                "failure_reasons": (
                    "claimed invocation was interrupted before a result was recorded"
                ),
            }
    return sorted(indexed.values(), key=_row_key)


def _wrapped(value: float) -> float:
    return (value + math.pi) % (2.0 * math.pi) - math.pi


def _s_phase(result: Mapping[str, Any], output: str, source: str) -> float:
    return float(result["s_parameters"][f"{output}:1,{source}:1"]["phase_rad"])


def _base_metrics(result: Mapping[str, Any]) -> dict[str, float]:
    metrics = result["metrics"]
    return {
        "total_transmission": float(metrics["total_transmission"]),
        "reflectance": float(metrics["reflectance"]),
        "power_balance_residual": float(metrics["power_balance_residual"]),
        "mode_purity": float(metrics["mode_purity"]),
        "insertion_loss_db": float(metrics["insertion_loss_db"]),
    }


def _q_ledger(
    candidate: Mapping[str, float],
    anchor: Mapping[str, float],
    uncertainty: Mapping[str, float],
) -> dict[str, dict[str, float]]:
    ledger: dict[str, dict[str, float]] = {}
    for metric in candidate:
        if metric not in anchor or metric not in REPORTING_FLOORS:
            continue
        difference = (
            abs(_wrapped(float(candidate[metric]) - float(anchor[metric])))
            if metric == "corrected_phase_rad"
            else abs(float(candidate[metric]) - float(anchor[metric]))
        )
        denominator = max(
            abs(float(uncertainty.get(metric, 0.0))), REPORTING_FLOORS[metric]
        )
        ledger[metric] = {
            "absolute_difference": difference,
            "numerical_uncertainty": abs(float(uncertainty.get(metric, 0.0))),
            "reporting_floor": REPORTING_FLOORS[metric],
            "denominator": denominator,
            "q": difference / denominator,
        }
    return ledger


def _s2_candidates(summary: Mapping[str, Any], s0: Mapping[str, Any]) -> list[dict[str, Any]]:
    runs = summary["runs"]
    convergence = summary["convergence"]
    finals = summary["final_cases"]
    anchor_ids = {
        "s2-cubic-smoothstep": "b-sine-l12-o1",
        "s2-polygon-dogleg": "b-sine-l12-o1",
        "s2-symmetric-taper": "ref-straight-001",
    }
    output: list[dict[str, Any]] = []
    for case_id, anchor_id in anchor_ids.items():
        if finals[case_id]["numerically_qualified"] is not True:
            continue
        rows = {
            int(row["resolution"]): row
            for row in runs
            if row["case_id"] == case_id and row["condition"] in {"R18", "R22"}
        }
        low, high = rows[18], rows[22]
        high_result = read_json(Path(high["result_directory"]) / "result.json")
        candidate = _base_metrics(high_result)
        candidate["corrected_phase_rad"] = _s_phase(high_result, "out", "in")
        low_result = read_json(Path(low["result_directory"]) / "result.json")
        low_metrics = _base_metrics(low_result)
        uncertainty = {
            name: abs(candidate[name] - low_metrics[name]) for name in low_metrics
        }
        uncertainty["corrected_phase_rad"] = abs(
            float(convergence[case_id]["corrected_phase_drift_rad"])
        )
        anchor_row = next(
            row
            for row in s0["levels"]
            if row["case_id"] == anchor_id and int(row["resolution"]) == 18
        )
        anchor_result = read_json(Path(anchor_row["result_directory"]) / "result.json")
        anchor = _base_metrics(anchor_result)
        anchor["corrected_phase_rad"] = _s_phase(anchor_result, "out", "in")
        ledger = _q_ledger(candidate, anchor, uncertainty)
        output.append(
            {
                "case_id": case_id,
                "anchor_case_id": anchor_id,
                "eligible": True,
                "geometry_representation_stable": all(
                    check["passed"]
                    for check in finals[case_id]["checks"]
                    if str(check["condition"]).startswith("sampling-")
                ),
                "q_score": max(item["q"] for item in ledger.values()),
                "q_ledger": ledger,
            }
        )
    return output


def _s3_anchor_metrics(s0: Mapping[str, Any]) -> dict[str, float]:
    anchor_row = next(
        row
        for row in s0["levels"]
        if row["case_id"] == "c-dc-g0p5-m1p3" and int(row["resolution"]) == 18
    )
    result = read_json(Path(anchor_row["result_directory"]) / "result.json")
    values = _base_metrics(result)
    selected = result["metrics"]["selected_mode_powers_by_output"]
    total = float(selected["bar_right"]) + float(selected["cross_right"])
    values.update(
        {
            "split_fraction_first": float(selected["bar_right"]) / total,
            "split_fraction_second": float(selected["cross_right"]) / total,
            "normalized_imbalance": float(result["metrics"]["forward_output_imbalance"]),
            "corrected_phase_rad": _wrapped(
                _s_phase(result, "cross_right", "active_left")
                - _s_phase(result, "bar_right", "active_left")
            ),
        }
    )
    return values


def _s3_row_metrics(row: Mapping[str, Any]) -> dict[str, float]:
    values = {
        key: float(row[key])
        for key in (
            "total_transmission",
            "reflectance",
            "power_balance_residual",
            "mode_purity",
            "insertion_loss_db",
        )
    }
    splits = json.loads(row["splitting_fractions"])
    values.update(
        {
            "split_fraction_first": float(splits["a_out"]),
            "split_fraction_second": float(splits["b_out"]),
            "normalized_imbalance": float(row["normalized_imbalance"]),
            "corrected_phase_rad": float(row["output_phase_difference_rad"]),
        }
    )
    return values


def _s3_candidates(summary: Mapping[str, Any], s0: Mapping[str, Any]) -> list[dict[str, Any]]:
    runs = summary["runs"]
    convergence = summary["convergence"]
    finals = summary["final_cases"]
    anchor = _s3_anchor_metrics(s0)
    output: list[dict[str, Any]] = []
    for case_id in ("s3-asymmetric-dc", "s3-varying-gap-coupler"):
        if finals[case_id]["numerically_qualified"] is not True:
            continue
        rows = {
            int(row["resolution"]): row
            for row in runs
            if row["case_id"] == case_id
            and row["condition"] == "grid"
            and int(row["resolution"]) in {18, 22}
        }
        low, high = _s3_row_metrics(rows[18]), _s3_row_metrics(rows[22])
        uncertainty = {name: abs(high[name] - low[name]) for name in high}
        uncertainty["corrected_phase_rad"] = abs(
            float(convergence[case_id]["corrected_phase_drift_rad"])
        )
        ledger = _q_ledger(high, anchor, uncertainty)
        output.append(
            {
                "case_id": case_id,
                "anchor_case_id": "c-dc-g0p5-m1p3",
                "eligible": True,
                "geometry_representation_stable": all(
                    check["passed"]
                    for check in finals[case_id]["checks"]
                    if str(check["condition"]).startswith("sampling-")
                ),
                "q_score": max(item["q"] for item in ledger.values()),
                "q_ledger": ledger,
            }
        )
    return output


def build_stage_entry_selection() -> dict[str, Any]:
    s1, s2, s3, s0 = map(
        read_json, (S1_DECISION, S2_SUMMARY, S3_SUMMARY, S0_SUMMARY)
    )
    s2_candidates = _s2_candidates(s2, s0)
    s3_candidates = _s3_candidates(s3, s0)
    selected_s2 = sorted(s2_candidates, key=lambda item: (-item["q_score"], item["case_id"]))[0]
    selected_s3 = sorted(s3_candidates, key=lambda item: (-item["q_score"], item["case_id"]))[0]
    return {
        "schema_version": 1,
        "stage": "S4",
        "selection_rule": "maximum Q, then lower numerical uncertainty, then case ID",
        "reporting_floors": REPORTING_FLOORS,
        "upstream_s1_decision": s1["decision"],
        "omitted_families": {
            "s1-cross-section": "no eligible object",
            "s3-1x2": "no eligible object",
        },
        "selected_families": {
            "s2-single-waveguide": selected_s2,
            "s3-2x2": selected_s3,
        },
        "candidate_ledgers": {
            "s2-single-waveguide": s2_candidates,
            "s3-2x2": s3_candidates,
        },
    }


def hard_invocation_limit(selection: Mapping[str, Any]) -> int:
    family_count = len(selection["selected_families"])
    return family_count * 13 + 2


def _module_from_path(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import campaign helper: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _factor_key(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _case_token(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".").replace(".", "p")


def _taper_record(baseline: Mapping[str, Any], peak_width_um: float) -> dict[str, Any]:
    record = deepcopy(baseline)
    record["case_id"] = f"s4-taper-peak-w{_case_token(peak_width_um)}"
    path = next(
        item for item in record["geometry"]["paths"]
        if item["name"] == "symmetric_taper"
    )
    baseline_widths = [float(value) for value in path["width_um"]]
    path["width_um"] = [
        0.66 + (peak_width_um - 0.66) * ((value - 0.66) / 0.24)
        for value in baseline_widths
    ]
    return record


def _quintic_y(y_start: float, y_end: float) -> list[float]:
    delta = y_end - y_start
    return [y_start, 0.0, 0.0, 10.0 * delta, -15.0 * delta, 6.0 * delta]


def _varying_gap_record(
    baseline: Mapping[str, Any], minimum_gap_um: float
) -> dict[str, Any]:
    record = deepcopy(baseline)
    record["case_id"] = f"s4-varying-gap-g{_case_token(minimum_gap_um)}"
    half_center_separation = 0.33 + 0.5 * minimum_gap_um
    endpoints = {
        "a_approach": (-2.53, -half_center_separation),
        "b_approach": (2.53, half_center_separation),
        "a_departure": (-half_center_separation, -2.53),
        "b_departure": (half_center_separation, 2.53),
    }
    for path in record["geometry"]["paths"]:
        if path["name"] in endpoints:
            path["y_coefficients"] = _quintic_y(*endpoints[path["name"]])
    for polygon in record["geometry"]["polygons"]:
        sign = -1.0 if polygon["name"].startswith("a_") else 1.0
        center_y = sign * half_center_separation
        half_width = 0.33
        x_center = sum(float(vertex[0]) for vertex in polygon["vertices"]) / len(
            polygon["vertices"]
        )
        polygon["vertices"] = [
            [x_center - 0.05, center_y - half_width],
            [x_center + 0.05, center_y - half_width],
            [x_center + 0.05, center_y + half_width],
            [x_center - 0.05, center_y + half_width],
        ]
    return record


def build_parameter_families(
    selection: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    selected = selection["selected_families"]
    if selected["s2-single-waveguide"]["case_id"] != "s2-symmetric-taper":
        raise RuntimeError("the implemented S4 S2 axis requires the selected taper family")
    if selected["s3-2x2"]["case_id"] != "s3-varying-gap-coupler":
        raise RuntimeError("the implemented S4 S3 axis requires the selected varying-gap family")
    s2 = _module_from_path(
        "s4_source_s2", PROJECT_ROOT / "scripts/run_progressive_s2_single_waveguide.py"
    )
    s3 = _module_from_path(
        "s4_source_s3", PROJECT_ROOT / "scripts/run_progressive_s3_two_waveguide.py"
    )
    taper_baseline = s2.build_baseline_records()["s2-symmetric-taper"]
    varying_baseline = s3.build_device_records()["s3-varying-gap-coupler"]
    factors = (0.75, 0.875, 1.0, 1.125, 1.25)
    taper_values = [round(0.9 * factor, 6) for factor in factors]
    gap_values = [round(0.4 * factor, 6) for factor in factors]
    return {
        "s2-single-waveguide": {
            "source_case_id": "s2-symmetric-taper",
            "parameter_name": "peak_width_um",
            "central_value_um": 0.9,
            "parameter_factors": list(factors),
            "parameter_values_um": taper_values,
            "formal_resolutions": [10, 14, 18],
            "fine_resolution": 22,
            "records_by_factor": {
                _factor_key(factor): _taper_record(taper_baseline, value)
                for factor, value in zip(factors, taper_values)
            },
        },
        "s3-2x2": {
            "source_case_id": "s3-varying-gap-coupler",
            "parameter_name": "minimum_gap_um",
            "central_value_um": 0.4,
            "parameter_factors": list(factors),
            "parameter_values_um": gap_values,
            "formal_resolutions": [14, 18, 22],
            "fine_resolution": 26,
            "records_by_factor": {
                _factor_key(factor): _varying_gap_record(varying_baseline, value)
                for factor, value in zip(factors, gap_values)
            },
        },
    }


def build_initial_tasks(
    families: Mapping[str, Mapping[str, Any]]
) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for family_id, family in families.items():
        for factor, value in zip(
            family["parameter_factors"], family["parameter_values_um"]
        ):
            if factor == 1.0:
                continue
            record = family["records_by_factor"][_factor_key(float(factor))]
            for resolution in family["formal_resolutions"]:
                task_record = deepcopy(record)
                task_record["solver"]["resolution"] = int(resolution)
                tasks.append(
                    SolveTask(
                        family_id=family_id,
                        case_id=str(record["case_id"]),
                        condition=f"factor-{_factor_key(float(factor))}",
                        resolution=int(resolution),
                        parameter_factor=float(factor),
                        parameter_value_um=float(value),
                        record=task_record,
                    )
                )
    if len(tasks) != 24:
        raise RuntimeError("two-family S4 initial plan must contain exactly 24 solves")
    return tasks


def build_central_reuse_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in read_json(S2_SUMMARY)["runs"]:
        if row["case_id"] != "s2-symmetric-taper" or row["condition"] not in {
            "R10",
            "R14",
            "R18",
            "R22",
        }:
            continue
        reused = dict(row)
        reused.update(
            {
                "family_id": "s2-single-waveguide",
                "condition": "central-reuse",
                "parameter_factor": 1.0,
                "parameter_value_um": 0.9,
                "reused": True,
            }
        )
        rows.append(reused)
    for row in read_json(S3_SUMMARY)["runs"]:
        if (
            row["case_id"] != "s3-varying-gap-coupler"
            or row["condition"] != "grid"
            or int(row["resolution"]) not in {14, 18, 22}
        ):
            continue
        reused = dict(row)
        reused.update(
            {
                "family_id": "s3-2x2",
                "condition": "central-reuse",
                "parameter_factor": 1.0,
                "parameter_value_um": 0.4,
                "reused": True,
            }
        )
        rows.append(reused)
    return sorted(rows, key=lambda row: (row["family_id"], int(row["resolution"])))


def build_fine_tasks(
    families: Mapping[str, Mapping[str, Any]],
    point_decisions: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for family_id, decisions in point_decisions.items():
        candidates = [
            (float(factor), decision)
            for factor, decision in decisions.items()
            if decision.get("converged") is not True and float(factor) != 1.0
        ]
        if not candidates:
            continue
        factor, _ = min(
            candidates,
            key=lambda item: (
                float(item[1].get("normalized_exceedance", math.inf)),
                abs(item[0] - 1.0),
                item[0],
            ),
        )
        family = families[family_id]
        index = list(family["parameter_factors"]).index(factor)
        value = float(family["parameter_values_um"][index])
        record = deepcopy(family["records_by_factor"][_factor_key(factor)])
        resolution = int(family["fine_resolution"])
        record["solver"]["resolution"] = resolution
        tasks.append(
            SolveTask(
                family_id=family_id,
                case_id=str(record["case_id"]),
                condition=f"fine-factor-{_factor_key(factor)}",
                resolution=resolution,
                parameter_factor=factor,
                parameter_value_um=value,
                record=record,
            )
        )
    if len(tasks) > len(families):
        raise RuntimeError("S4 fine plan exceeds one level per family")
    return sorted(tasks, key=lambda task: task.family_id)


def _channel_signature(metrics: Mapping[str, Any]) -> str:
    ledgers = metrics.get("port_modal_ledgers", {})
    signatures: list[str] = []
    if isinstance(ledgers, Mapping):
        for port_name in sorted(ledgers):
            ledger = ledgers[port_name]
            records = ledger.get("band_records", []) if isinstance(ledger, Mapping) else []
            propagating = sorted(
                int(record["band_index"])
                for record in records
                if record.get("classification") == "propagating"
            )
            signatures.append(f"{port_name}:{','.join(map(str, propagating))}")
    return "|".join(signatures) or "unavailable"


def _standard_metrics(
    family_id: str, metrics: Mapping[str, Any], helper: Any
) -> dict[str, float]:
    values = {
        key: float(metrics[key])
        for key in (
            "total_transmission",
            "reflectance",
            "power_balance_residual",
            "mode_purity",
            "insertion_loss_db",
        )
    }
    if family_id == "s2-single-waveguide":
        phase = helper._metric(metrics, "phase_rad")
        if phase is not None:
            values["corrected_phase_rad"] = float(phase)
        return values
    multi = metrics.get("multiport_metrics", {})
    splits = multi.get("splitting_fractions", {}) if isinstance(multi, Mapping) else {}
    values.update(
        {
            "split_fraction_first": float(splits["a_out"]),
            "split_fraction_second": float(splits["b_out"]),
            "normalized_imbalance": float(multi["normalized_imbalance"]),
            "corrected_phase_rad": float(multi["output_phase_difference_rad"]),
        }
    )
    return values


def evaluate_campaign_points(
    rows: list[dict[str, Any]],
    families: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, dict[str, Any]]]:
    s2 = _module_from_path(
        "s4_eval_s2", PROJECT_ROOT / "scripts/run_progressive_s2_single_waveguide.py"
    )
    s3 = _module_from_path(
        "s4_eval_s3", PROJECT_ROOT / "scripts/run_progressive_s3_two_waveguide.py"
    )
    decisions: dict[str, dict[str, dict[str, Any]]] = {
        family_id: {} for family_id in families
    }
    for family_id, family in families.items():
        factors = sorted(
            {
                float(row["parameter_factor"])
                for row in rows
                if row.get("family_id") == family_id
            }
        )
        for factor in factors:
            factor_rows = sorted(
                (
                    row
                    for row in rows
                    if row.get("family_id") == family_id
                    and float(row["parameter_factor"]) == factor
                    and row.get("status") != "failed"
                ),
                key=lambda row: int(row["resolution"]),
            )
            by_resolution = {
                int(row["resolution"]): row for row in factor_rows
            }
            required = set(int(value) for value in family["formal_resolutions"])
            missing = sorted(required - set(by_resolution))
            if missing:
                decisions[family_id][_factor_key(factor)] = {
                    "status": "failed",
                    "converged": False,
                    "comparison_pair": sorted(by_resolution)[-2:],
                    "failure_reasons": [f"missing formal resolutions: {missing}"],
                    "normalized_exceedance": math.inf,
                    "metrics_by_resolution": {},
                    "channel_signature": "unavailable",
                }
                continue
            resolutions = sorted(by_resolution)
            pair = (resolutions[-2], resolutions[-1])
            if family_id == "s2-single-waveguide":
                audit = s2._grid_field_audit(
                    by_resolution[pair[0]], by_resolution[pair[1]]
                )
                metrics = {
                    resolution: s2._load_metrics(row)
                    for resolution, row in by_resolution.items()
                }
                decision = s2.evaluate_convergence(
                    metrics,
                    field_overlap=audit["active_field_overlap"],
                    comparison_pair=pair,
                    corrected_phase_drift=audit["corrected_phase_drift_rad"],
                )
            else:
                audit = s3._grid_field_audit(
                    "s3-varying-gap-coupler",
                    by_resolution[pair[0]],
                    by_resolution[pair[1]],
                )
                metrics = {
                    resolution: s3._load_metrics(row)
                    for resolution, row in by_resolution.items()
                }
                decision = s3.evaluate_device_convergence(
                    metrics,
                    field_overlap=audit["active_field_overlap"],
                    comparison_pair=pair,
                    corrected_phase_drift=audit["corrected_phase_drift_rad"],
                )
            decision = dict(decision)
            decision["field_overlap"] = audit["active_field_overlap"]
            decision["phase_gauge_audit"] = audit
            decision["metrics_by_resolution"] = {
                resolution: _standard_metrics(family_id, metric, s2 if family_id.startswith("s2") else s3)
                for resolution, metric in metrics.items()
            }
            decision["channel_signature"] = _channel_signature(metrics[pair[-1]])
            decision["normalized_exceedance"] = (
                0.0
                if decision.get("converged") is True
                else 1.0 + len(decision.get("failure_reasons", []))
            )
            decisions[family_id][_factor_key(factor)] = decision
    return decisions


def _point_summary_rows(
    decisions: Mapping[str, Mapping[str, Mapping[str, Any]]]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for family_id, family in decisions.items():
        for factor, decision in family.items():
            metrics = decision.get("metrics_by_resolution", {})
            highest = metrics[max(metrics)] if metrics else {}
            row = {
                "family_id": family_id,
                "parameter_factor": factor,
                "status": decision.get("status"),
                "converged": decision.get("converged"),
                "comparison_pair": json.dumps(decision.get("comparison_pair", [])),
                "field_overlap": decision.get("field_overlap"),
                "failure_reasons": "; ".join(
                    map(str, decision.get("failure_reasons", []))
                ),
            }
            row.update(highest)
            rows.append(row)
    return rows


def write_campaign_artifacts(
    output: Path,
    *,
    selection: Mapping[str, Any],
    rows: list[dict[str, Any]],
    point_decisions: Mapping[str, Mapping[str, Mapping[str, Any]]],
    laws: Mapping[str, Any],
    invocation_count: int,
) -> None:
    output = Path(output)
    write_json(output / "parameter-laws.json", laws)
    write_json(
        output / "summary.json",
        {
            "schema_version": 1,
            "campaign_id": STUDY_ID,
            "solver_invocations": invocation_count,
            "hard_invocation_limit": hard_invocation_limit(selection),
            "selected_families": selection["selected_families"],
            "omitted_families": selection["omitted_families"],
            "point_decisions": point_decisions,
            "laws": laws,
            "runs": rows,
        },
    )
    write_csv(output / "all-runs.csv", rows)
    write_csv(output / "parameter-points.csv", _point_summary_rows(point_decisions))
    lines = [
        "# Progressive S4 Parameter-Law Results",
        "",
        "## Frozen entry selection",
        "",
    ]
    for family_id, record in selection["selected_families"].items():
        lines.append(
            f"- {family_id}: `{record['case_id']}`; Q=`{record['q_score']}`; "
            f"anchor=`{record['anchor_case_id']}`."
        )
    for family_id, reason in selection["omitted_families"].items():
        lines.append(f"- {family_id}: omitted (`{reason}`).")
    lines.extend(["", "## Parameter-law decisions", ""])
    for family_id, law in laws.items():
        lines.append(f"### {family_id}")
        lines.append("")
        lines.append(f"- Segmented: `{law.get('segmented')}`.")
        for metric, record in law.get("metrics", {}).items():
            lines.append(f"- {metric}: `{record.get('status')}`; evidence `{record}`.")
        lines.append("")
    lines.extend(
        [
            "## Scope limits",
            "",
            "No extrapolation beyond the five preregistered parameter factors is allowed. "
            "These are 2D scalar Ez, lossless, isotropic, nondispersive device results; "
            "unmonitored residual is not independently identified radiation or absorption.",
            "",
            f"Solver invocations: {invocation_count}/{hard_invocation_limit(selection)}.",
            "",
        ]
    )
    (output / "research-report.md").write_text("\n".join(lines), encoding="utf-8")


def _monotonic_direction(values: list[float]) -> int:
    differences = [right - left for left, right in zip(values, values[1:])]
    if differences and all(value >= 0.0 for value in differences) and any(
        value > 0.0 for value in differences
    ):
        return 1
    if differences and all(value <= 0.0 for value in differences) and any(
        value < 0.0 for value in differences
    ):
        return -1
    return 0


def evaluate_parameter_law(
    points: list[Mapping[str, Any]], reporting_floors: Mapping[str, float]
) -> dict[str, Any]:
    ordered = sorted(points, key=lambda point: float(point["factor"]))
    segments: list[list[float]] = []
    signatures: list[str] = []
    for point in ordered:
        signature = str(point["channel_signature"])
        factor = float(point["factor"])
        if not signatures or signature != signatures[-1]:
            signatures.append(signature)
            segments.append([factor])
        else:
            segments[-1].append(factor)
    metric_records: dict[str, dict[str, Any]] = {}
    for metric, floor in reporting_floors.items():
        grids = sorted(
            set.intersection(
                *(
                    set(int(value) for value in point["metrics_by_resolution"])
                    for point in ordered
                )
            )
        )
        if len(grids) < 2:
            metric_records[metric] = {
                "status": "unavailable",
                "failure_reason": "fewer than two common numerical levels",
            }
            continue
        high_pair = grids[-2:]
        try:
            high_values = [
                float(point["metrics_by_resolution"][grids[-1]][metric])
                for point in ordered
            ]
            uncertainties = [
                abs(
                    float(point["metrics_by_resolution"][high_pair[1]][metric])
                    - float(point["metrics_by_resolution"][high_pair[0]][metric])
                )
                for point in ordered
            ]
            values_by_grid = {
                grid: [
                    float(point["metrics_by_resolution"][grid][metric])
                    for point in ordered
                ]
                for grid in grids
            }
        except (KeyError, TypeError, ValueError):
            metric_records[metric] = {
                "status": "unavailable",
                "failure_reason": "metric is incomplete or non-numeric",
            }
            continue
        threshold = max(3.0 * max(uncertainties), float(floor))
        endpoint_change = high_values[-1] - high_values[0]
        adjacent_changes = [
            right - left for left, right in zip(high_values, high_values[1:])
        ]
        resolved = max(
            [abs(endpoint_change), *(abs(value) for value in adjacent_changes)]
        ) > threshold
        directions = [_monotonic_direction(values) for values in values_by_grid.values()]
        grid_consistent = bool(directions) and directions[0] != 0 and all(
            direction == directions[0] for direction in directions
        )
        if not resolved:
            status = "unresolved-within-tested-range"
        elif grid_consistent:
            status = (
                "resolved-monotonic-increasing"
                if directions[0] > 0
                else "resolved-monotonic-decreasing"
            )
        else:
            status = "resolved-nonmonotonic-no-law"
        metric_records[metric] = {
            "status": status,
            "highest_pair": high_pair,
            "endpoint_change": endpoint_change,
            "adjacent_changes": adjacent_changes,
            "numerical_uncertainty_by_factor": {
                str(point["factor"]): uncertainty
                for point, uncertainty in zip(ordered, uncertainties)
            },
            "resolution_threshold": threshold,
            "grid_trend_directions": {
                str(grid): direction
                for grid, direction in zip(grids, directions)
            },
        }
    return {
        "segmented": len(segments) > 1,
        "segments": segments,
        "segment_signatures": signatures,
        "metrics": metric_records,
        "extrapolation_allowed": False,
    }


def preflight_campaign(
    selection: Mapping[str, Any],
    families: Mapping[str, Mapping[str, Any]],
    tasks: list[SolveTask],
) -> dict[str, Any]:
    s3 = _module_from_path(
        "s4_preflight_s3", PROJECT_ROOT / "scripts/run_progressive_s3_two_waveguide.py"
    )
    stable = s3._stable_source_audit()
    if stable["passed"] is not True:
        raise RuntimeError("frozen finite-device source lineage is unavailable")
    geometry_checks: list[dict[str, Any]] = []
    with s3._isolated_frozen_device_imports() as (DeviceCase, build_path_layout):
        for family_id, family in families.items():
            for factor in family["parameter_factors"]:
                record = family["records_by_factor"][_factor_key(float(factor))]
                case = DeviceCase.model_validate(record)
                layout = build_path_layout(case, validate_ports=True)
                geometry_checks.append(
                    {
                        "family_id": family_id,
                        "factor": float(factor),
                        "schema_valid": True,
                        "polygon_count": len(layout.polygon_vertices),
                        "port_count": len(layout.ports),
                        "ports_valid": len(layout.ports) in {2, 4},
                    }
                )
    central_reuse = {
        "s2-single-waveguide": sorted(
            int(row["resolution"])
            for row in read_json(S2_SUMMARY)["runs"]
            if row["case_id"] == "s2-symmetric-taper"
            and row["condition"] in {"R10", "R14", "R18"}
        ),
        "s3-2x2": sorted(
            int(row["resolution"])
            for row in read_json(S3_SUMMARY)["runs"]
            if row["case_id"] == "s3-varying-gap-coupler"
            and row["condition"] == "grid"
            and int(row["resolution"]) in {14, 18, 22}
        ),
    }
    passed = (
        len(tasks) == 24
        and hard_invocation_limit(selection) == 28
        and all(check["ports_valid"] for check in geometry_checks)
        and central_reuse["s2-single-waveguide"] == [10, 14, 18]
        and central_reuse["s3-2x2"] == [14, 18, 22]
    )
    return {
        "passed": passed,
        "solver_invocations": 0,
        "stable_source": stable,
        "geometry_checks": geometry_checks,
        "central_reuse_resolutions": central_reuse,
        "omitted_families": dict(selection["omitted_families"]),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--preflight-only", action="store_true")
    return parser


def _execute_tasks(
    tasks: list[SolveTask],
    *,
    rows: list[dict[str, Any]],
    solve_task: Any,
) -> list[dict[str, Any]]:
    indexed = {_row_key(row): dict(row) for row in rows}
    for task in tasks:
        if _task_key(task) not in indexed:
            indexed[_task_key(task)] = solve_task(task)
    return sorted(indexed.values(), key=_row_key)


def _retry_tasks(
    planned: list[SolveTask], rows: list[dict[str, Any]], *, maximum: int = 2
) -> list[SolveTask]:
    failed = {
        _row_key(row)
        for row in rows
        if row.get("status") == "failed" and not str(row["condition"]).startswith("retry-")
    }
    retries: list[SolveTask] = []
    for index, task in enumerate(
        (task for task in planned if _task_key(task) in failed), start=1
    ):
        if len(retries) >= maximum:
            break
        retries.append(
            SolveTask(
                family_id=task.family_id,
                case_id=task.case_id,
                condition=f"retry-{index}-{task.condition}",
                resolution=task.resolution,
                parameter_factor=task.parameter_factor,
                parameter_value_um=task.parameter_value_um,
                record=deepcopy(task.record),
            )
        )
    return retries


def _laws_from_decisions(
    decisions: Mapping[str, Mapping[str, Mapping[str, Any]]]
) -> dict[str, Any]:
    laws: dict[str, Any] = {}
    family_metrics = {
        "s2-single-waveguide": {
            key: REPORTING_FLOORS[key]
            for key in (
                "total_transmission",
                "reflectance",
                "power_balance_residual",
                "mode_purity",
                "insertion_loss_db",
                "corrected_phase_rad",
            )
        },
        "s3-2x2": {
            key: REPORTING_FLOORS[key]
            for key in (
                "total_transmission",
                "reflectance",
                "power_balance_residual",
                "mode_purity",
                "insertion_loss_db",
                "corrected_phase_rad",
                "split_fraction_first",
                "split_fraction_second",
                "normalized_imbalance",
            )
        },
    }
    for family_id, points in decisions.items():
        ordered = sorted(points.items(), key=lambda item: float(item[0]))
        unavailable = [
            factor for factor, decision in ordered
            if decision.get("converged") is not True
        ]
        if unavailable or len(ordered) != 5:
            laws[family_id] = {
                "status": "incomplete-grid-evidence",
                "unavailable_factors": unavailable,
                "segmented": False,
                "segments": [],
                "metrics": {
                    metric: {
                        "status": "unavailable",
                        "failure_reason": "not all five preregistered points converged",
                    }
                    for metric in family_metrics[family_id]
                },
                "extrapolation_allowed": False,
            }
            continue
        law_points = [
            {
                "factor": float(factor),
                "channel_signature": decision["channel_signature"],
                "metrics_by_resolution": decision["metrics_by_resolution"],
            }
            for factor, decision in ordered
        ]
        law = evaluate_parameter_law(law_points, family_metrics[family_id])
        law["status"] = "evaluated"
        laws[family_id] = law
    return laws


def _write_plots(
    output: Path,
    decisions: Mapping[str, Mapping[str, Mapping[str, Any]]],
    rows: list[dict[str, Any]],
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plot_dir = output / "plots"
    plot_dir.mkdir(parents=True, exist_ok=True)
    for family_id, points in decisions.items():
        ordered = sorted(points.items(), key=lambda item: float(item[0]))
        metrics = sorted(
            {
                metric
                for _, decision in ordered
                for values in decision.get("metrics_by_resolution", {}).values()
                for metric in values
            }
        )
        for metric in metrics:
            x_values: list[float] = []
            y_values: list[float] = []
            errors: list[float] = []
            for factor, decision in ordered:
                values = decision.get("metrics_by_resolution", {})
                common = [
                    (int(resolution), record)
                    for resolution, record in values.items()
                    if metric in record
                ]
                if len(common) < 2:
                    continue
                common.sort()
                x_values.append(float(factor))
                y_values.append(float(common[-1][1][metric]))
                errors.append(
                    abs(float(common[-1][1][metric]) - float(common[-2][1][metric]))
                )
            if not x_values:
                continue
            figure, axis = plt.subplots(figsize=(6.4, 4.2))
            axis.errorbar(x_values, y_values, yerr=errors, marker="o", capsize=3)
            axis.set_xlabel("parameter factor")
            axis.set_ylabel(metric)
            axis.set_title(f"{family_id}: {metric}")
            axis.grid(True, alpha=0.25)
            figure.tight_layout()
            figure.savefig(plot_dir / f"{family_id}-{metric}.png", dpi=160)
            plt.close(figure)

        image_rows: list[dict[str, Any]] = []
        for factor in (0.75, 1.0, 1.25):
            candidates = [
                row for row in rows
                if row.get("family_id") == family_id
                and float(row.get("parameter_factor", -1.0)) == factor
                and row.get("status") != "failed"
                and row.get("result_directory")
            ]
            if candidates:
                image_rows.append(max(candidates, key=lambda row: int(row["resolution"])))
        if len(image_rows) == 3:
            figure, axes = plt.subplots(1, 3, figsize=(12.0, 3.6))
            for axis, row in zip(axes, image_rows):
                image_path = Path(row["result_directory"]) / "field_ez_magnitude.png"
                axis.imshow(plt.imread(image_path))
                axis.set_title(f"factor {row['parameter_factor']}")
                axis.axis("off")
            figure.tight_layout()
            figure.savefig(plot_dir / f"{family_id}-low-center-high.png", dpi=160)
            plt.close(figure)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    output = args.output.resolve()
    selection = build_stage_entry_selection()
    families = build_parameter_families(selection)
    tasks = build_initial_tasks(families)
    preflight = preflight_campaign(selection, families, tasks)
    if preflight["passed"] is not True:
        raise RuntimeError("S4 preflight failed")
    manifest_path = output / "campaign-manifest.json"
    selection_path = output / "stage-entry-selection.json"
    if output.exists() and not manifest_path.is_file():
        raise RuntimeError(f"output exists without an S4 campaign manifest: {output}")
    output.mkdir(parents=True, exist_ok=True)
    if selection_path.is_file() and read_json(selection_path) != selection:
        raise RuntimeError("existing immutable S4 stage-entry selection differs")
    write_json(selection_path, selection)
    manifest = (
        read_json(manifest_path)
        if manifest_path.is_file()
        else {
            "schema_version": 1,
            "campaign_id": STUDY_ID,
            "created_unix": time.time(),
            "solver_invocations": 0,
        }
    )
    manifest.update(
        {
            "status": "preflight_passed",
            "planned_initial_solves": len(tasks),
            "hard_invocation_limit": hard_invocation_limit(selection),
            "preflight": preflight,
        }
    )
    write_json(manifest_path, manifest)
    for task in tasks:
        write_json(
            output
            / "inputs"
            / "initial"
            / f"{task.family_id}-{task.condition}-R{task.resolution}.json",
            task.record,
        )
    print(
        json.dumps(
            {
                "status": "preflight_passed",
                "output": str(output),
                "selected_cases": {
                    family: record["case_id"]
                    for family, record in selection["selected_families"].items()
                },
                "planned_initial_solves": len(tasks),
                "hard_invocation_limit": hard_invocation_limit(selection),
            }
        )
    )
    if args.preflight_only:
        return 0

    s3 = _module_from_path(
        "s4_solver_s3", PROJECT_ROOT / "scripts/run_progressive_s3_two_waveguide.py"
    )
    s3._activate_frozen_device_imports()
    import meep as mp
    from experiments.maxwell_device.artifacts import producer_identity
    from experiments.maxwell_device.meep_backend import solver_versions

    if mp.count_processors() != 1:
        raise RuntimeError("S4 requires exactly one Meep process")
    raw_solver = s3._solve_task_factory(
        output, producer_identity(require_clean=True), solver_versions()
    )
    previous = read_json(output / "summary.json") if (output / "summary.json").is_file() else {}
    rows = reconcile_claim_rows(output, [dict(row) for row in previous.get("runs", [])])
    invocation_count = max(
        int(manifest.get("solver_invocations", 0)),
        len(list((output / "invocation-claims").glob("*.json"))),
    )
    limit = hard_invocation_limit(selection)
    if invocation_count > limit:
        raise RuntimeError("recorded solver invocations exceed the S4 hard limit")

    def solve_task(task: SolveTask) -> dict[str, Any]:
        nonlocal invocation_count
        invocation_count = claim_invocation(
            output, manifest_path, task, hard_limit=limit
        )
        row = raw_solver(task)
        row.update(
            {
                "family_id": task.family_id,
                "parameter_factor": task.parameter_factor,
                "parameter_value_um": task.parameter_value_um,
                "reused": False,
            }
        )
        complete_invocation_claim(output, task, row)
        return row

    rows = _execute_tasks(tasks, rows=rows, solve_task=solve_task)
    retries = _retry_tasks(tasks, rows)
    for task in retries:
        write_json(
            output / "inputs" / "retries" / f"{task.condition}-R{task.resolution}.json",
            task.record,
        )
    rows = _execute_tasks(retries, rows=rows, solve_task=solve_task)
    combined = rows + [
        row for row in build_central_reuse_rows() if _row_key(row) not in {_row_key(item) for item in rows}
    ]
    point_decisions = evaluate_campaign_points(combined, families)
    fine_tasks = build_fine_tasks(families, point_decisions)
    for task in fine_tasks:
        write_json(
            output / "inputs" / "fine" / f"{task.family_id}-{task.condition}-R{task.resolution}.json",
            task.record,
        )
    rows = _execute_tasks(fine_tasks, rows=rows, solve_task=solve_task)
    fine_retries = _retry_tasks(fine_tasks, rows, maximum=max(0, 2 - len(retries)))
    for task in fine_retries:
        write_json(
            output / "inputs" / "retries" / f"{task.condition}-R{task.resolution}.json",
            task.record,
        )
    rows = _execute_tasks(fine_retries, rows=rows, solve_task=solve_task)
    combined = rows + [
        row for row in build_central_reuse_rows() if _row_key(row) not in {_row_key(item) for item in rows}
    ]
    combined = sorted(combined, key=lambda row: (
        str(row.get("family_id")), float(row.get("parameter_factor", 0.0)), int(row["resolution"]), str(row["condition"])
    ))
    point_decisions = evaluate_campaign_points(combined, families)
    laws = _laws_from_decisions(point_decisions)
    write_campaign_artifacts(
        output,
        selection=selection,
        rows=combined,
        point_decisions=point_decisions,
        laws=laws,
        invocation_count=invocation_count,
    )
    _write_plots(output, point_decisions, combined)
    manifest = read_json(manifest_path)
    manifest.update(
        {
            "status": "completed",
            "completed_unix": time.time(),
            "solver_invocations": invocation_count,
            "recorded_solver_runs": len([row for row in combined if not row.get("reused")]),
            "reused_central_rows": len([row for row in combined if row.get("reused")]),
            "fine_tasks": [
                {
                    "family_id": task.family_id,
                    "parameter_factor": task.parameter_factor,
                    "resolution": task.resolution,
                }
                for task in fine_tasks
            ],
            "law_statuses": {
                family_id: law.get("status") for family_id, law in laws.items()
            },
        }
    )
    write_json(manifest_path, manifest)
    print(
        json.dumps(
            {
                "status": "completed",
                "solver_invocations": invocation_count,
                "point_decisions": point_decisions,
                "laws": laws,
                "output": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
