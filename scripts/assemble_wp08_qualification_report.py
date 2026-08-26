"""Assemble and validate the tracked WP-08 qualification evidence tables.

This is an evidence-only operation: it reads immutable result bundles and does
not invoke Meep or copy bulk field arrays into Git.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from io import StringIO
import json
import math
import os
from pathlib import Path
from typing import Any, Iterable

from experiments.maxwell_device.artifacts import result_fingerprint, validate_source_identity
from experiments.maxwell_device.case import DeviceCase


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULT_ROOT = Path(os.environ.get("WP08_RESULT_ROOT", "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification"))
STRAIGHT_ROOT = RESULT_ROOT / "straight-screening-final-full-cell-v3"
BEND_ROOT = RESULT_ROOT / "bend-screening-final-full-cell-v4"
MULTIOUTPUT_ROOT = RESULT_ROOT / "multioutput-screening-final-full-cell-v3"
SENSITIVITY_ROOT = RESULT_ROOT / "sensitivity-campaign-final-full-cell-v3"
HISTORICAL_SENSITIVITY_ROOT = RESULT_ROOT / "sensitivity-campaign"
PRELIMINARY_FAILURE_ROOT = RESULT_ROOT / "wp07-preliminary-mpi-ucx-failures"
PRELIMINARY_FAILURE_MANIFEST = PRELIMINARY_FAILURE_ROOT / "manifest.json"
SENSITIVITY_EXECUTION_ID = "f20218ab90ca1dd469b0"
SENSITIVITY_MANIFEST_SHA256 = "afc1f1877410ea168ab850b37de51e10a2b82ebb98971057ad10128f5452d4dd"
HISTORICAL_TASK4_EXECUTION_ID = "d0088616201375a72b7d"
MULTIOUTPUT_ASSEMBLY_ID = "2da5425339ea3624b7c0"
DEFAULT_OUTPUT = PROJECT_ROOT / "docs/qualification/wp08"

GRID_FIELDS = (
    "family", "case_id", "resolution", "classification", "accepted", "qualified",
    "total_transmission", "power_balance_residual", "field_decay_ratio", "mode_purity",
    "mode_purity_usable", "minimum_mode_purity_in_artifact", "current_minimum_mode_purity_policy",
    "forward_modal_imbalance", "forward_split_ratios", "forward_phase_difference_rad",
    "reference_geometry_equivalent", "r14_to_r18_transmission_drift", "result_path", "manifest_path",
)
SENSITIVITY_RECORD_FIELDS = (
    "case_id", "condition", "classification", "resolution", "total_transmission",
    "power_balance_residual", "mode_purity", "mode_purity_usable", "field_decay_ratio",
    "accepted", "qualified", "reference_geometry_equivalent", "forward_modal_imbalance",
    "forward_split_ratios", "forward_phase_difference_rad", "result_path", "manifest_path", "fingerprint",
    "aggregation_execution_id", "producer_execution_id", "deduplicated_existing_bundle",
)
SENSITIVITY_CONCLUSION_FIELDS = (
    "case_id", "classification", "record_count", "rejected_records", "failed_records",
    "lineage_status", "r14_to_r18_transmission_drift", "maximum_deltas", "baseline_metrics",
)
PLOT_FIELDS = ("scope", "case_id", "condition", "resolution", "plot_kind", "path")
EVIDENCE_FIELDS = ("status", "failure_class", "path", "description", "permanent")
HISTORICAL_FAILURE_FIELDS = (
    "case_id", "condition", "classification", "error", "captured_solver_log",
    "captured_solver_log_bytes", "captured_solver_log_sha256",
)
PRELIMINARY_FAILURE_FIELDS = (
    "family", "classification", "exit_code", "original_path", "archived_path", "bytes", "sha256",
)


def _read_json(path: Path) -> dict[str, Any]:
    _require(path, "machine-readable evidence")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _require(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"missing {label}: {path}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_manifest(
    root: Path,
    manifest_path: Path,
    *,
    expected_fingerprint: str | None = None,
) -> dict[str, Any]:
    manifest = _read_json(manifest_path)
    if expected_fingerprint is not None and (
        manifest.get("fingerprint") != expected_fingerprint or root.name != expected_fingerprint
    ):
        raise ValueError(f"manifest fingerprint mismatch: {manifest_path}")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"manifest entries missing: {manifest_path}")
    names = [item.get("path") for item in entries if isinstance(item, dict)]
    if len(names) != len(entries) or any(not isinstance(name, str) for name in names) or len(names) != len(set(names)):
        raise ValueError(f"manifest entries malformed or duplicated: {manifest_path}")
    resolved_root = root.resolve()
    for item in entries:
        artifact = (root / str(item["path"])).resolve()
        try:
            artifact.relative_to(resolved_root)
        except ValueError as error:
            raise ValueError(f"manifest path escapes root: {artifact}") from error
        if not artifact.is_file():
            raise ValueError(f"manifest artifact missing: {artifact}")
        if artifact.stat().st_size != item.get("bytes"):
            raise ValueError(f"manifest size mismatch: {artifact}")
        if _sha256(artifact) != item.get("sha256"):
            raise ValueError(f"manifest hash mismatch: {artifact}")
    return manifest


def _validate_bundle(record: dict[str, Any], case_id: str, resolution: int) -> tuple[Path, dict[str, Any]]:
    raw_path = record.get("result_path", record.get("result"))
    if not raw_path:
        raise ValueError(f"{case_id} R{resolution} has no result path")
    bundle = Path(str(raw_path))
    mandatory = {"input.json", "result.json", "fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "run-metadata.log"}
    for name in (*mandatory, "manifest.json"):
        _require(bundle / name, f"{case_id} R{resolution} bundle artifact")
    manifest = _validate_manifest(bundle, bundle / "manifest.json", expected_fingerprint=bundle.name)
    names = {str(item["path"]) for item in manifest["files"]}
    if not mandatory.issubset(names):
        raise ValueError(f"manifest lacks mandatory bundle artifacts: {bundle}")
    result = _read_json(bundle / "result.json")
    input_record = _read_json(bundle / "input.json")
    model_record = dict(input_record)
    model_record.pop("canonical_geometry", None)
    input_case = DeviceCase.model_validate(model_record)
    if input_case.canonical_record() != input_record:
        raise ValueError(f"canonical input mismatch: {bundle}")
    try:
        source_identity = validate_source_identity(result.get("source_identity"))
    except ValueError as error:
        raise ValueError(f"source identity is missing or unverified: {bundle}") from error
    if manifest.get("source_identity") != source_identity:
        raise ValueError(f"source identity is missing or unverified: {bundle}")
    recomputed = result_fingerprint(case=input_case, resolution=resolution,
                                    solver_versions=dict(result.get("solver_versions") or {}),
                                    source_identity=source_identity,
                                    study_id=result.get("study_id"), parent_case=result.get("parent_case"))
    if recomputed != bundle.name:
        raise ValueError(f"recomputed fingerprint mismatch: {bundle}")
    if result.get("case_id") != case_id or result.get("resolution") != resolution:
        raise ValueError(f"result identity mismatch: {bundle}")
    summary_metrics = dict(record.get("metrics", {}))
    result_metrics = dict(result.get("metrics", {}))
    if summary_metrics and summary_metrics != result_metrics:
        raise ValueError(f"summary/result metrics mismatch: {bundle}")
    if "accepted" in record and bool(record["accepted"]) != bool(result_metrics.get("accepted")):
        raise ValueError(f"summary/result accepted mismatch: {bundle}")
    if "fingerprint" in record and record["fingerprint"] != bundle.name:
        raise ValueError(f"summary/result fingerprint mismatch: {bundle}")
    result_execution = dict(result.get("execution") or {})
    manifest_execution = dict(manifest.get("execution") or {})
    if manifest_execution and manifest_execution != result_execution:
        raise ValueError(f"manifest/result execution mismatch: {bundle}")
    if record.get("result_execution") is not None and dict(record["result_execution"]) != result_execution:
        raise ValueError(f"summary/result execution mismatch: {bundle}")
    producer = record.get("producer_execution_id")
    if producer is not None and producer != result_execution.get("execution_id"):
        raise ValueError(f"producer execution mismatch: {bundle}")
    aggregation = record.get("aggregation_execution_id")
    if aggregation is not None and not record.get("deduplicated_existing_bundle", False) and aggregation != producer:
        raise ValueError(f"aggregation/producer execution mismatch: {bundle}")
    path_fields = {
        "producer_solver_log": bundle / "solver.log",
        "producer_solver_log_path": bundle / "solver.log",
        "producer_run_metadata_log": bundle / "run-metadata.log",
        "producer_run_metadata_log_path": bundle / "run-metadata.log",
    }
    for field, expected in path_fields.items():
        if field in record and Path(str(record[field])).resolve() != expected.resolve():
            raise ValueError(f"producer path mismatch for {field}: {bundle}")
    if "producer_execution_history" in record:
        history = Path(str(record["producer_execution_history"]))
        if history.resolve() != Path(str(result_execution.get("execution_history_path"))).resolve():
            raise ValueError(f"producer execution-history mismatch: {bundle}")
        _require(history, "producer execution history")
        history_payload = _read_json(history)
        if history_payload.get("execution_id") != producer:
            raise ValueError(f"producer execution-history ID mismatch: {bundle}")
    return bundle, result


def _phase_delta(first: float, second: float) -> float:
    return math.atan2(math.sin(first - second), math.cos(first - second))


def _derive_forward_metrics(result: dict[str, Any], case_id: str) -> tuple[dict[str, float], float | None, float | None]:
    multi = dict(result.get("multiport_metrics") or {})
    if "directional-coupler" in case_id:
        records = {
            str(item.get("channel", "")).split(":")[0]: item
            for item in multi.get("mode_records", [])
            if item.get("direction") == "away_from_device" and item.get("channel") in {"bar:1", "cross:1"}
        }
        if set(records) != {"bar", "cross"}:
            return {}, None, None
        powers = {name: float(records[name]["amplitude"]["power"]) for name in ("bar", "cross")}
        total = sum(powers.values())
        splits = {name: powers[name] / total for name in ("bar", "cross")}
        phase = _phase_delta(
            float(records["bar"]["amplitude"]["phase_rad"]),
            float(records["cross"]["amplitude"]["phase_rad"]),
        )
        return splits, abs(splits["bar"] - splits["cross"]), phase
    ratios = dict(multi.get("splitting_ratio") or {})
    if {"upper", "lower"} <= set(ratios):
        splits = {name: float(ratios[name]) for name in ("upper", "lower")}
        return splits, float(multi["imbalance"]), multi.get("output_phase_difference_rad")
    return {}, None, None


def _validate_forward_summary(record: dict[str, Any], result: dict[str, Any], case_id: str) -> tuple[dict[str, float], float | None, float | None]:
    splits, imbalance, phase = _derive_forward_metrics(result, case_id)
    forward = dict(record.get("forward_coupler_metrics") or {})
    modal = dict(record.get("modal_output_metrics") or {})
    if forward.get("available"):
        serialized = (
            dict(forward["named_forward_selected_mode_split_ratio"]),
            forward["named_forward_normalized_imbalance"],
            forward["named_forward_bar_minus_cross_phase_rad"],
        )
        if not _forward_metrics_equal(serialized, (splits, imbalance, phase)):
            raise ValueError(f"forward metrics mismatch: {case_id}")
    elif modal and {"upper", "lower"} <= set(modal.get("splitting_ratio") or {}):
        serialized = (
            {name: float(modal["splitting_ratio"][name]) for name in ("upper", "lower")},
            modal.get("imbalance"),
            modal.get("output_phase_difference_rad"),
        )
        if not _forward_metrics_equal(serialized, (splits, imbalance, phase)):
            raise ValueError(f"forward metrics mismatch: {case_id}")
    return splits, imbalance, phase


def _forward_metrics_equal(
    left: tuple[dict[str, float], float | None, float | None],
    right: tuple[dict[str, float], float | None, float | None],
) -> bool:
    left_splits, left_imbalance, left_phase = left
    right_splits, right_imbalance, right_phase = right
    if set(left_splits) != set(right_splits):
        return False
    values = [(left_splits[key], right_splits[key]) for key in left_splits]
    values.extend(((left_imbalance, right_imbalance), (left_phase, right_phase)))
    return all(
        first is second
        or (
            first is not None
            and second is not None
            and math.isclose(float(first), float(second), rel_tol=1e-12, abs_tol=1e-12)
        )
        for first, second in values
    )


def _grid_row(
    family: str,
    case_id: str,
    classification: str,
    record: dict[str, Any],
    *,
    drift: float | None,
) -> dict[str, Any]:
    resolution = int(record["resolution"])
    bundle, result = _validate_bundle(record, case_id, resolution)
    metrics = dict(record.get("metrics") or result.get("metrics") or {})
    input_payload = _read_json(bundle / "input.json")
    acceptance = dict(input_payload.get("acceptance", {}))
    split_ratios, imbalance, phase = _validate_forward_summary(record, result, case_id)
    return {
        "family": family,
        "case_id": case_id,
        "resolution": resolution,
        "classification": classification,
        "accepted": bool(record.get("accepted", metrics.get("accepted", False))),
        "qualified": bool(metrics.get("qualified", False)),
        "total_transmission": metrics.get("total_transmission"),
        "power_balance_residual": metrics.get("power_balance_residual"),
        "field_decay_ratio": metrics.get("field_decay_ratio"),
        "mode_purity": metrics.get("mode_purity"),
        "mode_purity_usable": metrics.get("mode_purity_usable"),
        "minimum_mode_purity_in_artifact": metrics.get("minimum_mode_purity", acceptance.get("minimum_mode_purity")),
        "current_minimum_mode_purity_policy": 0.95,
        "forward_modal_imbalance": imbalance,
        "forward_split_ratios": split_ratios,
        "forward_phase_difference_rad": phase,
        "reference_geometry_equivalent": metrics.get("reference_geometry_equivalent"),
        "r14_to_r18_transmission_drift": drift,
        "result_path": str(bundle),
        "manifest_path": str(bundle / "manifest.json"),
    }


def _maximum_deltas(comparisons: dict[str, dict[str, Any]]) -> dict[str, float]:
    maxima: dict[str, float] = {}
    for comparison in comparisons.values():
        for metric, value in dict(comparison["deltas"]).items():
            maxima[metric] = max(maxima.get(metric, float("-inf")), float(value))
    return dict(sorted(maxima.items()))


def _lineage_status(lineage: dict[str, Any]) -> str:
    statuses = sorted({str(item["status"]) for item in lineage["records"]})
    if len(statuses) != 1:
        raise ValueError(f"mixed lineage status: {statuses}")
    return statuses[0]


def _load_preliminary_failures() -> list[dict[str, Any]]:
    manifest = _read_json(PRELIMINARY_FAILURE_MANIFEST)
    if manifest.get("classification") != "failed_infrastructure" or manifest.get("exit_code") != 15:
        raise ValueError(f"preliminary failure classification mismatch: {PRELIMINARY_FAILURE_MANIFEST}")
    files = manifest.get("files")
    if not isinstance(files, list) or len(files) != 10:
        raise ValueError("preliminary failure archive must contain exactly ten records")
    rows: list[dict[str, Any]] = []
    for item in files:
        archived = Path(str(item["archived_path"]))
        original = str(item["original_path"])
        if archived.parent != PRELIMINARY_FAILURE_ROOT or not original.startswith("/tmp/maxwell-wp07-results/"):
            raise ValueError(f"preliminary failure provenance mismatch: {archived}")
        _require(archived, "archived preliminary failure log")
        if archived.stat().st_size != item.get("bytes") or _sha256(archived) != item.get("sha256"):
            raise ValueError(f"preliminary failure archive hash/size mismatch: {archived}")
        rows.append(
            {
                "family": item["family"],
                "classification": manifest["classification"],
                "exit_code": manifest["exit_code"],
                "original_path": original,
                "archived_path": str(archived),
                "bytes": item["bytes"],
                "sha256": item["sha256"],
            }
        )
    return sorted(rows, key=lambda row: row["family"])


def _load_historical_task4() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary_path = HISTORICAL_SENSITIVITY_ROOT / f"campaign-summary-{HISTORICAL_TASK4_EXECUTION_ID}.json"
    summary = _read_json(summary_path)
    if summary.get("execution", {}).get("execution_id") != HISTORICAL_TASK4_EXECUTION_ID:
        raise ValueError("historical Task 4 execution ID mismatch")
    records = [record for candidate in summary["candidates"] for record in candidate["records"]]
    counts = {
        "rejected": sum(record.get("classification") == "rejected" for record in records),
        "failed": sum(record.get("classification") == "failed" for record in records),
    }
    if len(records) != 40 or counts != {"rejected": 32, "failed": 8}:
        raise ValueError(f"historical Task 4 accounting mismatch: {counts}")
    circular = next(
        candidate for candidate in summary["candidates"]
        if candidate["case_id"] == "wp08-circular-bend-screening"
    )
    failures: list[dict[str, Any]] = []
    for record in circular["records"]:
        if record.get("classification") != "failed":
            continue
        log = Path(str(record["captured_solver_log"]))
        _require(log, "historical Task 4 circular failure log")
        failures.append(
            {
                "case_id": circular["case_id"],
                "condition": record["condition"],
                "classification": record["classification"],
                "error": record.get("error"),
                "captured_solver_log": str(log),
                "captured_solver_log_bytes": log.stat().st_size,
                "captured_solver_log_sha256": _sha256(log),
            }
        )
    if len(failures) != 8:
        raise ValueError(f"historical Task 4 circular failure count mismatch: {len(failures)}")
    return (
        {
            "summary_path": str(summary_path),
            "summary_bytes": summary_path.stat().st_size,
            "summary_sha256": _sha256(summary_path),
            "record_counts": counts,
            "circular_failures": sorted(failures, key=lambda row: row["condition"]),
        },
        records,
    )


def _evidence_inventory(
    preliminary_failures: list[dict[str, Any]],
    historical_task4: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for failure in preliminary_failures:
        rows.append({
            "status": "failed", "failure_class": "infrastructure",
            "path": failure["archived_path"],
            "description": f"durable byte-for-byte archive of {failure['original_path']}; preliminary sandbox run exited 15 in UCX/MPI before simulation or artifact publication",
            "permanent": True,
        })
    rows.extend(
        [
            {"status": "failed", "failure_class": "infrastructure", "path": str(RESULT_ROOT / "straight-normalization-initial"), "description": "initial invocation omitted launcher PYTHONPATH and failed before Meep", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-attempt-2"), "description": "modal quantities were incorrectly used as physical total transmission/accounting", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-corrected"), "description": "first monitor-flux correction preceded path-termination equivalence repair", "permanent": True},
            {"status": "diagnostic", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-flux-diagnosis"), "description": "raw monitor/modal mismatch diagnosis", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-screening-port-leads"), "description": "lead-equivalence attempt; exact legacy lineage is absent", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-screening-final-modal-accounting"), "description": "inner-PML lead termination was not equivalent to full-cell reference", "permanent": True},
            {"status": "current", "failure_class": "screening-only", "path": str(STRAIGHT_ROOT), "description": "full-cell-lead straight R10/R14/R18 accepted screening; not qualified", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "bend-screening"), "description": "pre-captured-log bend root", "permanent": True},
            {"status": "current", "failure_class": "geometry-and-numerical-gate", "path": str(BEND_ROOT), "description": "retained bends plus original sine geometry rejection", "permanent": True},
            {"status": "superseded", "failure_class": "geometry-and-backend-regression", "path": str(RESULT_ROOT / "multioutput-screening"), "description": "three-port coupler and largest-arm purity accounting", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "multioutput-screening-fix1"), "description": "conventional coupler root before strict producer/forward-output validation", "permanent": True},
            {"status": "current", "failure_class": "numerical-gate-and-normalization", "path": str(MULTIOUTPUT_ROOT), "description": "strict-provenance multi-output R10/R14/R18 screening", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "sensitivity-campaign"), "description": "original Task 4 root with eight circular solver failures from orthogonal-output return regression", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix1"), "description": "corrected orthogonal outputs; incomplete strict lineage/plot provenance", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix2"), "description": "intermediate strict-lineage assembly", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix3"), "description": "intermediate immutable assembly before final strict review", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "sensitivity-campaign-fix4"), "description": "40 rejected records produced with inner-PML device leads; lead-equivalence claim false", "permanent": True},
            {"status": "superseded", "failure_class": "producer-bug", "path": str(RESULT_ROOT / "sensitivity-campaign-final-full-cell-source-v2"), "description": "preserved incomplete attempt that exposed cross-condition reuse scan bug", "permanent": True},
            {"status": "current", "failure_class": "screening-and-numerical-gate", "path": str(SENSITIVITY_ROOT), "description": "authoritative v3 execution f20218ab90ca1dd469b0: 8 accepted screening not qualified, 32 rejected", "permanent": True},
        ]
    )
    rows.append(
        {
            "status": "superseded", "failure_class": "backend-regression",
            "path": historical_task4["summary_path"],
            "description": "original Task 4 summary: 32 rejected records and eight circular failed records",
            "permanent": True,
        }
    )
    for failure in historical_task4["circular_failures"]:
        rows.append(
            {
                "status": "failed", "failure_class": "backend-regression",
                "path": failure["captured_solver_log"],
                "description": f"original Task 4 circular {failure['condition']} captured failure log",
                "permanent": True,
            }
        )
    for row in rows:
        _require(Path(row["path"]), "listed evidence path")
    return rows


def _derive_outcome(
    *,
    grid_rows: list[dict[str, Any]],
    rejected_cases: list[dict[str, Any]],
    sensitivity_records: list[dict[str, Any]],
    historical_records: list[dict[str, Any]],
) -> dict[str, int]:
    screening = [row for row in grid_rows if row.get("resolution") is not None]
    return {
        "qualified_cases": sum(bool(row.get("qualified")) for row in screening),
        "accepted_screening_records": sum(bool(row.get("accepted")) for row in screening),
        "rejected_screening_records": sum(not bool(row.get("accepted")) for row in screening),
        "rejected_geometry_or_comparison_cases": len(rejected_cases),
        "authoritative_sensitivity_records": len(sensitivity_records),
        "authoritative_sensitivity_rejected": sum(row.get("classification") == "rejected" for row in sensitivity_records),
        "authoritative_sensitivity_failed": sum(row.get("classification") == "failed" for row in sensitivity_records),
        "historical_task4_rejected": sum(row.get("classification") == "rejected" for row in historical_records),
        "historical_task4_failed": sum(row.get("classification") == "failed" for row in historical_records),
    }


def _sensitivity_row(case_id: str, record: dict[str, Any]) -> dict[str, Any]:
    resolution = int(record["resolution"])
    bundle, result = _validate_bundle(record, case_id, resolution)
    metrics = dict(result["metrics"])
    splits, imbalance, phase = _derive_forward_metrics(result, case_id)
    serialized = (
        {name: float(value) for name, value in dict(record.get("forward_split_ratios") or {}).items()},
        record.get("forward_modal_imbalance"),
        phase,
    )
    if not _forward_metrics_equal(serialized, (splits, imbalance, phase)):
        raise ValueError(f"sensitivity forward metrics mismatch: {case_id}:{record['condition']}")
    classification = str(record["classification"])
    expected_classification = "rejected" if not metrics.get("accepted", False) else "accepted_screening_not_qualified"
    if classification != expected_classification:
        raise ValueError(f"sensitivity classification mismatch: {case_id}:{record['condition']}")
    return {
        "case_id": case_id,
        "condition": record["condition"],
        "classification": classification,
        "resolution": resolution,
        "total_transmission": metrics["total_transmission"],
        "power_balance_residual": metrics["power_balance_residual"],
        "mode_purity": metrics["mode_purity"],
        "mode_purity_usable": metrics["mode_purity_usable"],
        "field_decay_ratio": metrics["field_decay_ratio"],
        "accepted": metrics["accepted"],
        "qualified": metrics["qualified"],
        "reference_geometry_equivalent": metrics["reference_geometry_equivalent"],
        "forward_modal_imbalance": imbalance,
        "forward_split_ratios": splits,
        "forward_phase_difference_rad": phase,
        "result_path": str(bundle),
        "manifest_path": str(bundle / "manifest.json"),
        "fingerprint": record["fingerprint"],
        "aggregation_execution_id": record["aggregation_execution_id"],
        "producer_execution_id": record["producer_execution_id"],
        "deduplicated_existing_bundle": record["deduplicated_existing_bundle"],
    }


def assemble() -> dict[str, Any]:
    straight_summary_path = STRAIGHT_ROOT / "run-summary.json"
    bend_summary_path = BEND_ROOT / "run-summary.json"
    multi_summary_path = MULTIOUTPUT_ROOT / f"run-summary-{MULTIOUTPUT_ASSEMBLY_ID}.json"
    sensitivity_summary_path = SENSITIVITY_ROOT / f"campaign-summary-{SENSITIVITY_EXECUTION_ID}.json"
    straight = _read_json(straight_summary_path)
    bend = _read_json(bend_summary_path)
    multi = _read_json(multi_summary_path)
    sensitivity = _read_json(sensitivity_summary_path)
    historical_task4, historical_records = _load_historical_task4()
    preliminary_failures = _load_preliminary_failures()

    if sensitivity.get("execution", {}).get("execution_id") != SENSITIVITY_EXECUTION_ID:
        raise ValueError("authoritative sensitivity execution ID mismatch")
    if sensitivity.get("output_root") != str(SENSITIVITY_ROOT):
        raise ValueError("authoritative sensitivity output root mismatch")
    campaign_manifest = _validate_manifest(
        SENSITIVITY_ROOT,
        Path(str(sensitivity["campaign_manifest_path"])),
    )
    if _sha256(Path(str(sensitivity["campaign_manifest_path"]))) != SENSITIVITY_MANIFEST_SHA256:
        raise ValueError("authoritative sensitivity campaign manifest digest mismatch")
    if campaign_manifest.get("execution_id") != SENSITIVITY_EXECUTION_ID:
        raise ValueError("authoritative sensitivity campaign manifest execution mismatch")

    grid_rows: list[dict[str, Any]] = []
    straight_records = sorted(straight["records"], key=lambda item: item["resolution"])
    straight_drift = abs(straight_records[-1]["metrics"]["total_transmission"] - straight_records[-2]["metrics"]["total_transmission"])
    for record in straight_records:
        classification = "accepted_screening_not_qualified" if record["metrics"].get("accepted") else "rejected_screening_evidence"
        grid_rows.append(_grid_row("straight", "wp08-straight-screening", classification, record, drift=straight_drift))

    sine_row: dict[str, Any] | None = None
    bend_candidates = {item["case_id"]: item for item in bend["candidates"]}
    sine = bend_candidates["wp08-sine-original-geometry-rejected"]
    sine_row = {name: None for name in GRID_FIELDS}
    sine_row.update(
        family="bend", case_id=sine["case_id"], classification=sine["classification"],
        accepted=False, qualified=False, current_minimum_mode_purity_policy=0.95,
    )
    grid_rows.append(sine_row)
    for case_id in ("wp08-circular-bend-screening", "wp08-euler-bend-screening", "wp08-smooth-s-bend-screening"):
        candidate = bend_candidates[case_id]
        for record in sorted(candidate["records"], key=lambda item: item["resolution"]):
            grid_rows.append(_grid_row("bend", case_id, candidate["classification"], record, drift=candidate["r14_to_r18_drift"]))

    multi_candidates = {item["case_id"]: item for item in multi["candidates"]}
    for case_id in ("wp08-directional-coupler-conventional-v2-candidate", "wp08-symmetric-y-candidate", "wp08-mmi-1x2-candidate"):
        candidate = multi_candidates[case_id]
        for record in sorted(candidate["records"], key=lambda item: item["resolution"]):
            grid_rows.append(_grid_row("multioutput", case_id, candidate["classification"], record, drift=candidate["r14_to_r18_drift"]))

    sensitivity_records: list[dict[str, Any]] = []
    sensitivity_conclusions: list[dict[str, Any]] = []
    for candidate in sensitivity["candidates"]:
        records = candidate["records"]
        if len(records) != 8:
            raise ValueError(f"{candidate['case_id']} does not have eight sensitivity records")
        for record in records:
            if record["classification"] not in {"rejected", "accepted_screening_not_qualified"}:
                raise ValueError(f"authoritative record has unsupported classification: {candidate['case_id']}:{record['condition']}")
            sensitivity_records.append(_sensitivity_row(candidate["case_id"], record))
        baseline = next(record for record in records if record["condition"] == "baseline")
        lineage = candidate["prior_convergence_lineage"]
        sensitivity_conclusions.append(
            {
                "case_id": candidate["case_id"], "classification": candidate["classification"],
                "record_count": len(records), "rejected_records": sum(record["classification"] == "rejected" for record in records),
                "failed_records": sum(record["classification"] == "failed" for record in records),
                "lineage_status": _lineage_status(lineage),
                "r14_to_r18_transmission_drift": lineage["r14_to_r18_drift"],
                "maximum_deltas": _maximum_deltas(candidate["comparisons"]),
                "baseline_metrics": {
                    "total_transmission": baseline["metrics"]["total_transmission"],
                    "power_balance_residual": baseline["metrics"]["power_balance_residual"],
                    "mode_purity": baseline["metrics"]["mode_purity"],
                    "field_decay_ratio": baseline["metrics"]["field_decay_ratio"],
                    "forward_modal_imbalance": baseline.get("forward_modal_imbalance"),
                },
            }
        )

    plots: list[dict[str, Any]] = []
    for row in grid_rows:
        if row["resolution"] is None:
            continue
        for kind, name in (("field_ez_magnitude", "field_ez_magnitude.png"), ("permittivity", "permittivity.png")):
            plots.append({"scope": "grid_screening", "case_id": row["case_id"], "condition": None, "resolution": row["resolution"], "plot_kind": kind, "path": str(Path(row["result_path"]) / name)})
    for source, candidates in (("bend", bend_candidates), ("multioutput", multi_candidates)):
        retained = ("wp08-circular-bend-screening", "wp08-euler-bend-screening", "wp08-smooth-s-bend-screening") if source == "bend" else ("wp08-directional-coupler-conventional-v2-candidate", "wp08-symmetric-y-candidate", "wp08-mmi-1x2-candidate")
        for case_id in retained:
            path = Path(candidates[case_id]["convergence_path"]) / "convergence.png"
            plots.append({"scope": "grid_screening", "case_id": case_id, "condition": None, "resolution": None, "plot_kind": "convergence", "path": str(path)})
    plots.extend(
        [
            {"scope": "grid_screening", "case_id": "bend-family", "condition": None, "resolution": None, "plot_kind": "geometry_audit", "path": str(BEND_ROOT / "geometry-audit.png")},
            {"scope": "grid_screening", "case_id": "multioutput-family", "condition": None, "resolution": None, "plot_kind": "geometry_audit", "path": str(Path(multi["geometry_plot_path"]))},
        ]
    )
    for candidate in sensitivity["candidates"]:
        for audit in candidate["geometry_audits"]:
            plots.append({"scope": "sensitivity_fix4", "case_id": candidate["case_id"], "condition": audit["condition"], "resolution": 18, "plot_kind": "geometry", "path": audit["plot"]})
        for kind in ("metrics", "deltas"):
            path = SENSITIVITY_ROOT / f"sensitivity-{kind}-{candidate['case_id']}-{SENSITIVITY_EXECUTION_ID}.png"
            plots.append({"scope": "sensitivity_fix4", "case_id": candidate["case_id"], "condition": None, "resolution": 18, "plot_kind": f"sensitivity_{kind}", "path": str(path)})
    for row in plots:
        _require(Path(row["path"]), "listed plot")
    if len({row["path"] for row in plots}) != len(plots):
        raise ValueError("plot inventory contains duplicate paths")

    source_artifacts = {
        "straight_summary": str(straight_summary_path), "bend_summary": str(bend_summary_path),
        "multioutput_summary": str(multi_summary_path), "sensitivity_summary": str(sensitivity_summary_path),
        "sensitivity_csv": str(SENSITIVITY_ROOT / f"campaign-summary-{SENSITIVITY_EXECUTION_ID}.csv"),
        "sensitivity_manifest": sensitivity["campaign_manifest_path"],
        "sensitivity_variant_inputs": sensitivity["variant_input_path"],
        "comparison_inputs": sensitivity["comparison_input_path"],
        "comparison_transcript": sensitivity["comparison_transcript_path"],
        "historical_task4_summary": historical_task4["summary_path"],
        "preliminary_failure_manifest": str(PRELIMINARY_FAILURE_MANIFEST),
    }
    for path in source_artifacts.values():
        _require(Path(path), "listed source artifact")
    comparison_payload = _read_json(Path(source_artifacts["comparison_inputs"]))
    if comparison_payload.get("equivalence_matrix", {}).get("numerical_difference") != "null/not_applicable":
        raise ValueError("independent-comparison numerical ruling mismatch")

    independent_comparisons = [
        {"source_scope": "WP-05", "wp08_case": "wp08-circular-bend-screening", "comparison_case": "BEND-01", "mismatch": "4 um circular 2D scalar-Ez case versus 40/50 um partial-Euler, different section, wavelength, materials, dimensionality, polarization, boundaries, ports, and metric", "ruling": "rejected_non_equivalent", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
        {"source_scope": "WP-05", "wp08_case": "wp08-directional-coupler-conventional-v2-candidate", "comparison_case": "DC-01", "mismatch": "single-guide reference and incomplete 4x4 basis versus canonical two-guide modal S parameters; materials and dimensional model also differ", "ruling": "rejected_non_equivalent", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
        {"source_scope": "WP-05", "wp08_case": "wp08-symmetric-y-candidate", "comparison_case": "YJ-01", "mismatch": "ideal 2D smooth branches versus unavailable fabricated 3D spline/throat definition and source convention", "ruling": "rejected_non_equivalent", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
        {"source_scope": "WP-05", "wp08_case": "wp08-mmi-1x2-candidate", "comparison_case": "MMI-01", "mismatch": "8x4 um 1x2 scalar-Ez case versus 11.15x4.9 um 1x4 3D optimized Si/GaN/SiO2 device with different ports", "ruling": "rejected_non_equivalent", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
        {"source_scope": "Windows Notes7", "wp08_case": "all finite-device families", "comparison_case": "Experiments 1B/1C/1D/2A", "mismatch": "eigenmode and coupled-mode objects are not completed finite-device scattering cases", "ruling": "rejected_non_equivalent", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
        {"source_scope": "Windows Notes7", "wp08_case": "finite scattering", "comparison_case": "Experiment 2B", "mismatch": "no completed finite-scattering artifact was found", "ruling": "absent_planned", "numerical_difference": None, "numerical_difference_applicability": "not_applicable"},
    ]

    rejected_cases = [
        {"case_id": "wp08-sine-original-geometry-rejected", "classification": "rejected_geometry_evidence", "reason": sine["reason"]},
        {"case_id": "wp08-directional-coupler-original-geometry-rejected", "classification": multi_candidates["wp08-directional-coupler-original-geometry-rejected"]["classification"], "reason": "non-equivalent isolated-guide normalization and incomplete two-guide port basis"},
        {"case_id": "wp08-symmetric-y-original-geometry-rejected", "classification": multi_candidates["wp08-symmetric-y-original-geometry-rejected"]["classification"], "reason": "illustrative overlapping paths do not declare a fabricated throat"},
        {"case_id": "wp08-mmi-1x2-original-comparison-rejected", "classification": multi_candidates["wp08-mmi-1x2-original-comparison-rejected"]["classification"], "reason": "not physically equivalent to WP-05 MMI-01"},
    ]
    return {
        "schema_version": 1,
        "outcome": _derive_outcome(
            grid_rows=grid_rows,
            rejected_cases=rejected_cases,
            sensitivity_records=sensitivity_records,
            historical_records=historical_records,
        ),
        "fixed_prospective_gates": {
            "absolute_signed_power_balance_residual_maximum": 0.02,
            "total_transmission_maximum": 1.02,
            "r14_to_r18_total_transmission_drift_maximum": 0.02,
            "observed_field_decay_ratio_maximum": 0.001,
            "minimum_mode_purity": 0.95,
            "mode_purity_usable_range": [0.0, 1.0],
            "symmetric_forward_output_imbalance_maximum": 0.02,
            "sensitivity_absolute_metric_delta_maximum": 0.02,
        },
        "no_qualification_rules": [
            "screening acceptance alone is not qualification",
            "stable rejection is not qualification",
            "passing drift is not qualification",
            "balanced outputs are not qualification",
            "a corrected backend is not a qualified physical result",
            "missing or unverified exact lineage cannot pass convergence",
            "non-equivalent WP-05 or Windows cases have numerical_difference null/not_applicable",
        ],
        "authoritative_sensitivity_execution_id": SENSITIVITY_EXECUTION_ID,
        "solver_versions": sensitivity["solver_versions"],
        "source_artifacts": source_artifacts,
        "grid_screening": grid_rows,
        "rejected_geometry_or_comparison_cases": rejected_cases,
        "sensitivity_records": sensitivity_records,
        "sensitivity_conclusions": sensitivity_conclusions,
        "independent_comparisons": independent_comparisons,
        "plot_inventory": plots,
        "historical_task4": historical_task4,
        "preliminary_infrastructure_failures": preliminary_failures,
        "evidence_inventory": _evidence_inventory(preliminary_failures, historical_task4),
    }


def _csv_text(rows: Iterable[dict[str, Any]], fields: tuple[str, ...]) -> str:
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({name: json.dumps(row[name], sort_keys=True, separators=(",", ":")) if isinstance(row.get(name), (dict, list)) else row.get(name) for name in fields})
    return stream.getvalue()


def render_tables(evidence: dict[str, Any]) -> dict[str, str]:
    return {
        "qualification-evidence.json": json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        "grid-screening.csv": _csv_text(evidence["grid_screening"], GRID_FIELDS),
        "sensitivity-records.csv": _csv_text(evidence["sensitivity_records"], SENSITIVITY_RECORD_FIELDS),
        "sensitivity-conclusions.csv": _csv_text(evidence["sensitivity_conclusions"], SENSITIVITY_CONCLUSION_FIELDS),
        "plot-inventory.csv": _csv_text(evidence["plot_inventory"], PLOT_FIELDS),
        "evidence-inventory.csv": _csv_text(evidence["evidence_inventory"], EVIDENCE_FIELDS),
        "historical-task4-failures.csv": _csv_text(evidence["historical_task4"]["circular_failures"], HISTORICAL_FAILURE_FIELDS),
        "preliminary-infrastructure-failures.csv": _csv_text(evidence["preliminary_infrastructure_failures"], PRELIMINARY_FAILURE_FIELDS),
    }


def write_tables(evidence: dict[str, Any], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name, content in render_tables(evidence).items():
        (output / name).write_text(content, encoding="utf-8")


def check_tables(evidence: dict[str, Any], output: Path) -> None:
    for name, content in render_tables(evidence).items():
        path = output / name
        _require(path, "tracked table")
        if path.read_text(encoding="utf-8") != content:
            raise ValueError(f"tracked table differs from machine evidence: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="validate tracked tables without rewriting them")
    args = parser.parse_args()
    evidence = assemble()
    if args.check:
        check_tables(evidence, args.output)
    else:
        write_tables(evidence, args.output)
    print(
        f"qualified={evidence['outcome']['qualified_cases']} grid_rejected={evidence['outcome']['rejected_screening_records']} "
        f"sensitivity_rejected={evidence['outcome']['authoritative_sensitivity_rejected']} "
        f"sensitivity_failed={evidence['outcome']['authoritative_sensitivity_failed']} "
        f"plots={len(evidence['plot_inventory'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
