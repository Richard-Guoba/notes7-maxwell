"""Assemble and validate the tracked WP-08 qualification evidence tables.

This is an evidence-only operation: it reads immutable result bundles and does
not invoke Meep or copy bulk field arrays into Git.
"""

from __future__ import annotations

import argparse
import csv
from io import StringIO
import json
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULT_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results/wp08-qualification")
STRAIGHT_ROOT = RESULT_ROOT / "straight-screening-final-modal-accounting"
BEND_ROOT = RESULT_ROOT / "bend-screening-final-captured-logs"
MULTIOUTPUT_ROOT = RESULT_ROOT / "multioutput-screening-fix2"
SENSITIVITY_ROOT = RESULT_ROOT / "sensitivity-campaign-fix4"
SENSITIVITY_EXECUTION_ID = "b480b110cfc76712f142"
MULTIOUTPUT_ASSEMBLY_ID = "46662b4bc68996b8dc9e"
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
    "power_balance_residual", "mode_purity", "field_decay_ratio", "forward_modal_imbalance",
    "forward_split_ratios", "result_path", "manifest_path", "fingerprint",
    "aggregation_execution_id", "producer_execution_id", "deduplicated_existing_bundle",
)
SENSITIVITY_CONCLUSION_FIELDS = (
    "case_id", "classification", "record_count", "rejected_records", "failed_records",
    "lineage_status", "r14_to_r18_transmission_drift", "maximum_deltas", "baseline_metrics",
)
PLOT_FIELDS = ("scope", "case_id", "condition", "resolution", "plot_kind", "path")
EVIDENCE_FIELDS = ("status", "failure_class", "path", "description", "permanent")


def _read_json(path: Path) -> dict[str, Any]:
    _require(path, "machine-readable evidence")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _require(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"missing {label}: {path}")


def _validate_bundle(record: dict[str, Any], case_id: str, resolution: int) -> tuple[Path, dict[str, Any]]:
    raw_path = record.get("result_path", record.get("result"))
    if not raw_path:
        raise ValueError(f"{case_id} R{resolution} has no result path")
    bundle = Path(str(raw_path))
    for name in ("input.json", "result.json", "fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "manifest.json"):
        _require(bundle / name, f"{case_id} R{resolution} bundle artifact")
    result = _read_json(bundle / "result.json")
    if result.get("case_id") != case_id or result.get("resolution") != resolution:
        raise ValueError(f"result identity mismatch: {bundle}")
    summary_metrics = dict(record.get("metrics", {}))
    result_metrics = dict(result.get("metrics", {}))
    for metric in ("total_transmission", "power_balance_residual", "mode_purity"):
        if metric in summary_metrics and summary_metrics[metric] != result_metrics.get(metric):
            raise ValueError(f"{metric} summary/result mismatch: {bundle}")
    return bundle, result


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
    split_ratios: dict[str, float] = {}
    imbalance = None
    phase = None
    forward = dict(record.get("forward_coupler_metrics") or {})
    modal = dict(record.get("modal_output_metrics") or {})
    if forward.get("available"):
        split_ratios = dict(forward["named_forward_selected_mode_split_ratio"])
        imbalance = forward["named_forward_normalized_imbalance"]
        phase = forward["named_forward_bar_minus_cross_phase_rad"]
    elif modal:
        split_ratios = dict(modal.get("splitting_ratio") or {})
        imbalance = modal.get("imbalance")
        phase = modal.get("output_phase_difference_rad")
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


def _evidence_inventory() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    preliminary = (
        "01-straight-reference", "02-circular-bend", "03-euler-bend", "04-sine-s-bend",
        "05-directional-coupler", "06-symmetric-y-junction", "07-cubic-spline-path",
        "08-polygon-defined-path", "09-asymmetric-y-junction", "10-mmi-splitter",
    )
    for name in preliminary:
        rows.append({
            "status": "failed", "failure_class": "infrastructure",
            "path": f"/tmp/maxwell-wp07-results/{name}.solve.json",
            "description": "preliminary sandbox run exited 15 in UCX/MPI before simulation or artifact publication",
            "permanent": False,
        })
    rows.extend(
        [
            {"status": "failed", "failure_class": "infrastructure", "path": str(RESULT_ROOT / "straight-normalization-initial"), "description": "initial invocation omitted launcher PYTHONPATH and failed before Meep", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-attempt-2"), "description": "modal quantities were incorrectly used as physical total transmission/accounting", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-corrected"), "description": "first monitor-flux correction preceded path-termination equivalence repair", "permanent": True},
            {"status": "diagnostic", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-normalization-flux-diagnosis"), "description": "raw monitor/modal mismatch diagnosis", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "straight-screening-port-leads"), "description": "lead-equivalence attempt; exact legacy lineage is absent", "permanent": True},
            {"status": "current", "failure_class": "numerical-gate", "path": str(STRAIGHT_ROOT), "description": "final straight R10/R14/R18 rejected screening", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "bend-screening"), "description": "pre-captured-log bend root", "permanent": True},
            {"status": "current", "failure_class": "geometry-and-numerical-gate", "path": str(BEND_ROOT), "description": "retained bends plus original sine geometry rejection", "permanent": True},
            {"status": "superseded", "failure_class": "geometry-and-backend-regression", "path": str(RESULT_ROOT / "multioutput-screening"), "description": "three-port coupler and largest-arm purity accounting", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "multioutput-screening-fix1"), "description": "conventional coupler root before strict producer/forward-output validation", "permanent": True},
            {"status": "current", "failure_class": "numerical-gate-and-normalization", "path": str(MULTIOUTPUT_ROOT), "description": "strict-provenance multi-output R10/R14/R18 screening", "permanent": True},
            {"status": "superseded", "failure_class": "backend-regression", "path": str(RESULT_ROOT / "sensitivity-campaign"), "description": "original Task 4 root with eight circular solver failures from orthogonal-output return regression", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix1"), "description": "corrected orthogonal outputs; incomplete strict lineage/plot provenance", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix2"), "description": "intermediate strict-lineage assembly", "permanent": True},
            {"status": "superseded", "failure_class": "provenance", "path": str(RESULT_ROOT / "sensitivity-campaign-fix3"), "description": "intermediate immutable assembly before final strict review", "permanent": True},
            {"status": "current", "failure_class": "numerical-gate", "path": str(SENSITIVITY_ROOT), "description": "authoritative fix4 execution b480b110cfc76712f142", "permanent": True},
        ]
    )
    for row in rows:
        _require(Path(row["path"]), "listed evidence path")
    return rows


def assemble() -> dict[str, Any]:
    straight_summary_path = STRAIGHT_ROOT / "run-summary.json"
    bend_summary_path = BEND_ROOT / "run-summary.json"
    multi_summary_path = MULTIOUTPUT_ROOT / f"run-summary-{MULTIOUTPUT_ASSEMBLY_ID}.json"
    sensitivity_summary_path = SENSITIVITY_ROOT / f"campaign-summary-{SENSITIVITY_EXECUTION_ID}.json"
    straight = _read_json(straight_summary_path)
    bend = _read_json(bend_summary_path)
    multi = _read_json(multi_summary_path)
    sensitivity = _read_json(sensitivity_summary_path)

    if sensitivity.get("execution", {}).get("execution_id") != SENSITIVITY_EXECUTION_ID:
        raise ValueError("authoritative sensitivity execution ID mismatch")
    if sensitivity.get("output_root") != str(SENSITIVITY_ROOT):
        raise ValueError("authoritative sensitivity output root mismatch")

    grid_rows: list[dict[str, Any]] = []
    straight_records = sorted(straight["records"], key=lambda item: item["resolution"])
    straight_drift = abs(straight_records[-1]["metrics"]["total_transmission"] - straight_records[-2]["metrics"]["total_transmission"])
    for record in straight_records:
        grid_rows.append(_grid_row("straight", "wp08-straight-screening", "rejected_screening_evidence", record, drift=straight_drift))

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
            if record["classification"] != "rejected":
                raise ValueError(f"authoritative record is not rejected: {candidate['case_id']}:{record['condition']}")
            bundle, result = _validate_bundle(record, candidate["case_id"], 18)
            if bundle.name != record["fingerprint"]:
                raise ValueError(f"fingerprint directory mismatch: {bundle}")
            metrics = record["metrics"]
            sensitivity_records.append(
                {
                    "case_id": candidate["case_id"], "condition": record["condition"],
                    "classification": record["classification"], "resolution": 18,
                    "total_transmission": metrics["total_transmission"],
                    "power_balance_residual": metrics["power_balance_residual"],
                    "mode_purity": metrics["mode_purity"], "field_decay_ratio": metrics["field_decay_ratio"],
                    "forward_modal_imbalance": record.get("forward_modal_imbalance"),
                    "forward_split_ratios": dict(record.get("forward_split_ratios") or {}),
                    "result_path": str(bundle), "manifest_path": str(bundle / "manifest.json"),
                    "fingerprint": record["fingerprint"],
                    "aggregation_execution_id": record["aggregation_execution_id"],
                    "producer_execution_id": record["producer_execution_id"],
                    "deduplicated_existing_bundle": record["deduplicated_existing_bundle"],
                }
            )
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
        "outcome": {
            "qualified_cases": 0, "accepted_screening_records": 0,
            "rejected_screening_records": sum(row["resolution"] is not None and not row["accepted"] for row in grid_rows),
            "rejected_geometry_or_comparison_cases": len(rejected_cases),
            "authoritative_sensitivity_records": len(sensitivity_records),
            "authoritative_sensitivity_rejected": sum(row["classification"] == "rejected" for row in sensitivity_records),
            "authoritative_sensitivity_failed": sum(row["classification"] == "failed" for row in sensitivity_records),
        },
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
        "evidence_inventory": _evidence_inventory(),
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
        f"qualified=0 grid_rejected={evidence['outcome']['rejected_screening_records']} "
        f"sensitivity_rejected={evidence['outcome']['authoritative_sensitivity_rejected']} "
        f"sensitivity_failed={evidence['outcome']['authoritative_sensitivity_failed']} "
        f"plots={len(evidence['plot_inventory'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
