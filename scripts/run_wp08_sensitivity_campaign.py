"""Run the fixed 40-record WP-08 R18 sensitivity campaign.

This script deliberately never upgrades a screening result to qualification.  It
publishes one immutable Meep bundle per exact variant and records failures as
records so that a partial campaign remains auditable.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

from experiments.maxwell_device.artifacts import GENERATOR_VERSION, publish_result
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import solve_device, solver_versions


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix3")
CANDIDATE_CASES = {
    "wp08-straight-screening": PROJECT_ROOT / "cases/device/wp08-straight-screening.json",
    "wp08-circular-bend-screening": PROJECT_ROOT / "cases/device/wp08-circular-bend-screening.json",
    "wp08-directional-coupler-conventional-v2-candidate": PROJECT_ROOT / "cases/device/wp08-directional-coupler-conventional-v2-candidate.json",
    "wp08-symmetric-y-candidate": PROJECT_ROOT / "cases/device/wp08-symmetric-y-candidate.json",
    "wp08-mmi-1x2-candidate": PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json",
}
GATES = {"residual": 0.02, "transmission": 1.02, "decay": 0.001, "desired_fraction": 0.95, "imbalance": 0.02, "delta": 0.02}
REQUIRED_BUNDLE_FILES = {"input.json", "result.json", "fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "run-metadata.log"}
PRIOR_ROOTS = {
    "wp08-straight-screening": "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/straight-screening-port-leads",
    "wp08-circular-bend-screening": "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening-final-captured-logs",
    "wp08-directional-coupler-conventional-v2-candidate": "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2",
    "wp08-symmetric-y-candidate": "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2",
    "wp08-mmi-1x2-candidate": "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2",
}


@dataclass(frozen=True)
class Condition:
    name: str
    kind: str
    value: float | None = None


CONDITIONS = (
    Condition("baseline", "baseline"), Condition("pml_low", "pml", 0.75), Condition("pml_high", "pml", 1.25),
    Condition("padding_low", "padding", 1.25), Condition("padding_high", "padding", 1.75),
    Condition("decay_stricter", "decay", 0.0001), Condition("toward_device_0.5um", "ports", 0.5),
    Condition("away_from_device_0.5um", "ports", -0.5),
)


def _r18(case: DeviceCase) -> DeviceCase:
    return case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": 18, "convergence_resolutions": [10, 14, 18]})})


def _anchor_samples(case: DeviceCase) -> dict[str, int]:
    """Samples that place original and +/-0.5 um planes exactly on straight leads."""
    if case.case_id == "wp08-straight-screening": return {"core": 33}
    if case.case_id == "wp08-circular-bend-screening": return {"input_lead": 17, "output_lead": 17}
    if case.case_id == "wp08-directional-coupler-conventional-v2-candidate": return {"bar_input": 37, "passive_left_access": 37, "bar_output": 41, "cross_output": 41}
    if case.case_id == "wp08-symmetric-y-candidate": return {"input": 25, "upper": 21, "lower": 21}
    if case.case_id == "wp08-mmi-1x2-candidate": return {"input_lead": 17, "upper_lead": 17, "lower_lead": 17}
    raise KeyError(case.case_id)


def _port_variant(case: DeviceCase, displacement: float) -> DeviceCase:
    paths = tuple(path.model_copy(update={"samples": _anchor_samples(case).get(path.name, path.samples)}) for path in case.geometry.paths)
    geometry = case.geometry.model_copy(update={"paths": paths})
    provisional = case.model_copy(update={"geometry": geometry})
    points = {path.name: _centerline(path).points for path in paths}
    changed = []
    for port in provisional.ports:
        sign = 1.0 if port.kind == "input" else -1.0
        target = (port.position_um[0] + sign * displacement * port.tangent[0], port.position_um[1] + sign * displacement * port.tangent[1])
        candidates = [(math.dist(target, point), index) for index, point in enumerate(points[str(port.path_name)])]
        distance, index = min(candidates)
        if distance > provisional.geometry.geometric_tolerance_um:
            raise ValueError(f"{case.case_id}:{port.name} has no exact {displacement} um port anchor")
        changed.append(port.model_copy(update={"position_um": target, "sample_index": index}))
    return provisional.model_copy(update={"ports": tuple(changed)})


def validate_port_anchors(case: DeviceCase) -> None:
    build_path_layout(case, validate_ports=True)


def _variant(case: DeviceCase, condition: Condition) -> DeviceCase:
    result = _r18(case)
    if condition.kind == "pml": result = result.model_copy(update={"boundaries": result.boundaries.model_copy(update={"pml_um": condition.value})})
    elif condition.kind == "padding": result = result.model_copy(update={"boundaries": result.boundaries.model_copy(update={"padding_um": condition.value})})
    elif condition.kind == "decay": result = result.model_copy(update={"solver": result.solver.model_copy(update={"decay_by": condition.value})})
    elif condition.kind == "ports": result = _port_variant(result, float(condition.value))
    validate_port_anchors(result)
    return result


def build_campaign_cases() -> dict[str, dict[str, DeviceCase]]:
    return {case_id: {condition.name: _variant(load_case(path), condition) for condition in CONDITIONS} for case_id, path in CANDIDATE_CASES.items()}


def _imbalance(result: dict[str, object], case_id: str) -> float | None:
    multi = dict(result.get("multiport_metrics", {}))
    ratios = dict(multi.get("splitting_ratio", {}))
    if case_id in {"wp08-symmetric-y-candidate", "wp08-mmi-1x2-candidate"} and {"upper", "lower"} <= set(ratios):
        return abs(float(ratios["upper"]) - float(ratios["lower"]))
    if "directional-coupler" in case_id:
        records = [item for item in multi.get("mode_records", []) if item.get("direction") == "away_from_device" and item.get("channel") in {"bar:1", "cross:1"}]
        powers = {str(item["channel"]).split(":")[0]: float(item["amplitude"]["power"]) for item in records}
        if set(powers) == {"bar", "cross"} and sum(powers.values()) > 0:
            return abs(powers["bar"] - powers["cross"]) / sum(powers.values())
    return None


def classify(metrics: dict[str, object], imbalance: float | None, *, configured_decay_by: float) -> str:
    desired = float(metrics.get("mode_purity", float("nan")))
    checks = [abs(float(metrics.get("power_balance_residual", float("inf")))) <= GATES["residual"], float(metrics.get("total_transmission", float("inf"))) <= GATES["transmission"], float(metrics.get("field_decay_ratio", float("inf"))) <= configured_decay_by, 0.0 <= desired <= 1.0 and desired >= GATES["desired_fraction"]]
    if imbalance is not None: checks.append(imbalance <= GATES["imbalance"])
    return "rejected" if not all(checks) else "accepted_screening_not_qualified"


def compare_variant(baseline: dict[str, object], variant: dict[str, object]) -> dict[str, object]:
    first, second = dict(baseline["metrics"]), dict(variant["metrics"])
    deltas = {name: abs(float(second[name]) - float(first[name])) for name in ("total_transmission", "power_balance_residual", "mode_purity")}
    base_imbalance, variant_imbalance = baseline.get("imbalance"), variant.get("imbalance")
    if base_imbalance is not None and variant_imbalance is not None: deltas["imbalance"] = abs(float(variant_imbalance) - float(base_imbalance))
    return {"classification_unchanged": baseline["classification"] == variant["classification"], "deltas": deltas, "accepted": baseline["classification"] == variant["classification"] and all(value <= GATES["delta"] for value in deltas.values())}


def _execution(output: Path) -> dict[str, object]:
    identity = {"interpreter": str(Path(sys.executable).resolve()), "cwd": str(Path.cwd().resolve()), "argv": sys.argv, "time_ns": time.time_ns()}
    identity["execution_id"] = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
    root = output / "execution-history"; root.mkdir(parents=True, exist_ok=True)
    path = root / f"{identity['execution_id']}.json"; path.write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    identity["execution_history_path"] = str(path)
    return identity


@contextmanager
def _capture(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        out, err = os.dup(1), os.dup(2)
        try:
            sys.stdout.flush(); sys.stderr.flush(); os.dup2(handle.fileno(), 1); os.dup2(handle.fileno(), 2); yield
        finally:
            sys.stdout.flush(); sys.stderr.flush(); os.dup2(out, 1); os.dup2(err, 2); os.close(out); os.close(err)


def _write_plot(output: Path, case_id: str, records: list[dict[str, object]]) -> None:
    names = [item["condition"] for item in records]
    metrics = [("total_transmission", GATES["transmission"]), ("power_balance_residual", None), ("mode_purity", GATES["desired_fraction"]), ("field_decay_ratio", None)]
    figure, axes = plt.subplots(len(metrics), 1, figsize=(9, 8), constrained_layout=True)
    for axis, (metric, gate) in zip(axes, metrics):
        values = [item.get("metrics", {}).get(metric, float("nan")) for item in records]
        axis.plot(names, values, "o-", label=metric)
        if metric == "power_balance_residual": axis.axhline(.02, color="crimson", linestyle="--", label="+0.02"); axis.axhline(-.02, color="crimson", linestyle="--", label="-0.02")
        elif metric == "field_decay_ratio": axis.plot(names, [item.get("configured_decay_by", float("nan")) for item in records], "--", label="configured decay")
        else: axis.axhline(gate, color="crimson", linestyle="--", label="gate")
        axis.tick_params(axis="x", rotation=35); axis.legend(); axis.grid(alpha=.25)
    figure.savefig(output / f"sensitivity-metrics-{case_id}-{records[0]['execution_id']}.png", dpi=180); plt.close(figure)
    deltas = [item.get("comparison", {}).get("deltas", {}) for item in records]
    figure, axis = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    for metric in ("total_transmission", "power_balance_residual", "mode_purity", "imbalance"):
        values = [record.get(metric, float("nan")) for record in deltas]
        if any(math.isfinite(float(value)) for value in values): axis.plot(names, values, "o-", label=f"delta {metric}")
    axis.axhline(GATES["delta"], color="crimson", linestyle="--", label="0.02 delta gate"); axis.tick_params(axis="x", rotation=35); axis.legend(); axis.grid(alpha=.25)
    figure.savefig(output / f"sensitivity-deltas-{case_id}-{records[0]['execution_id']}.png", dpi=180); plt.close(figure)


def _bundle_fingerprint(case: DeviceCase, resolution: int, versions: dict[str, str]) -> str:
    identity = {"generator_version": GENERATOR_VERSION, "input": case.canonical_record(), "resolution": resolution, "solver_versions": dict(versions), "study_id": None, "parent_case": None}
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _validate_bundle(root: Path, case: DeviceCase, resolution: int, versions: dict[str, str], *, strict_execution: bool) -> dict[str, object]:
    input_path, result_path, manifest_path = root / "input.json", root / "result.json", root / "manifest.json"
    if not (input_path.is_file() and result_path.is_file() and manifest_path.is_file()): raise ValueError(f"missing immutable bundle files: {root}")
    if json.loads(input_path.read_text(encoding="utf-8")) != case.canonical_record(): raise ValueError(f"input mismatch: {root}")
    result, manifest = json.loads(result_path.read_text(encoding="utf-8")), json.loads(manifest_path.read_text(encoding="utf-8"))
    if result.get("case_id") != case.case_id or int(result.get("resolution", -1)) != resolution: raise ValueError(f"case/resolution mismatch: {root}")
    if manifest.get("fingerprint") != _bundle_fingerprint(case, resolution, versions): raise ValueError(f"fingerprint/solver identity mismatch: {root}")
    files = manifest.get("files"); names = {item.get("path") for item in files or [] if isinstance(item, dict)}
    if not REQUIRED_BUNDLE_FILES.issubset(names): raise ValueError(f"manifest lacks required entries: {root}")
    for item in files:
        artifact = root / item["path"]
        if not artifact.is_file() or artifact.stat().st_size != item.get("bytes") or hashlib.sha256(artifact.read_bytes()).hexdigest() != item.get("sha256"): raise ValueError(f"manifest hash mismatch: {artifact}")
    execution = dict(result.get("execution") or {}); manifest_execution = dict(manifest.get("execution") or {}); execution_id = execution.get("execution_id")
    metadata = dict(line.split("=", 1) for line in (root / "run-metadata.log").read_text(encoding="utf-8").splitlines() if "=" in line)
    if strict_execution:
        if not execution_id or manifest_execution.get("execution_id") != execution_id or metadata.get("execution_id") != execution_id: raise ValueError(f"execution provenance mismatch: {root}")
        history = root.parents[1] / "execution-history" / f"{execution_id}.json"
        if not history.is_file() or json.loads(history.read_text(encoding="utf-8")).get("execution_id") != execution_id: raise ValueError(f"missing immutable history: {root}")
    return {"path": str(root), "fingerprint": root.name, "result": result, "execution_schema_available": bool(execution_id), "strict_execution_validated": strict_execution}


def _existing_payload(output: Path, case: DeviceCase) -> tuple[Path, dict[str, object]] | None:
    """Reuse only a fully hash/provenance-validated exact producer bundle."""
    expected = output / case.case_id / _bundle_fingerprint(case, 18, solver_versions())
    if expected.exists():
        try:
            validated = _validate_bundle(expected, case, 18, solver_versions(), strict_execution=True)
        except ValueError as error:
            raise ValueError(f"corrupt expected same-fingerprint evidence must not be solved, published, or consumed: {expected}: {error}") from error
        return expected, dict(validated["result"])
    for result_path in sorted((output / case.case_id).glob("*/result.json")):
        root = result_path.parent
        input_path = root / "input.json"
        if input_path.is_file() and json.loads(input_path.read_text(encoding="utf-8")) != case.canonical_record():
            continue
        try:
            validated = _validate_bundle(root, case, 18, solver_versions(), strict_execution=True)
        except ValueError as error:
            raise ValueError(f"corrupt same-variant evidence must not be consumed or overwritten: {root}: {error}") from error
        return root, dict(validated["result"])
    return None


def _geometry_audit(output: Path, execution_id: str, case: DeviceCase, condition: str) -> dict[str, object]:
    from matplotlib.patches import Polygon, Rectangle
    layout = build_path_layout(case, validate_ports=True)
    audit = {"condition": condition, "cell_size_um": list(layout.cell_size), "field_size_um": list(layout.field_size), "coordinate_shift_um": list(layout.coordinate_shift), "ports": [{"name": p.name, "position": list(p.position), "outward": list(p.outward_tangent)} for p in layout.ports]}
    figure, axis = plt.subplots(figsize=(6, 5), constrained_layout=True)
    axis.add_patch(Rectangle((-layout.cell_size[0]/2, -layout.cell_size[1]/2), *layout.cell_size, fill=False, linestyle="--", label="outer/PML"))
    axis.add_patch(Rectangle((-layout.field_size[0]/2, -layout.field_size[1]/2), *layout.field_size, fill=False, linestyle=":", label="inner PML"))
    for polygon in layout.polygon_vertices: axis.add_patch(Polygon(polygon, closed=True, alpha=.25))
    for port in layout.ports: axis.plot(port.position[0], port.position[1], "ro"); axis.text(port.position[0], port.position[1], port.name, fontsize=7)
    axis.set(aspect="equal", title=f"{case.case_id} {condition}", xlabel="x um", ylabel="y um"); axis.legend(); axis.grid(alpha=.2)
    plot = output / f"geometry-{case.case_id}-{condition}-{execution_id}.png"; figure.savefig(plot, dpi=160); plt.close(figure)
    audit["plot"] = str(plot); return audit


def _prior_lineage(case_id: str, case: DeviceCase) -> dict[str, object]:
    root = Path(PRIOR_ROOTS[case_id]); records = []
    for resolution in (10, 14, 18):
        candidates = sorted((root / case_id).glob("*/result.json")) if root.exists() else []
        match = None
        for result_path in candidates:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            input_path = result_path.parent / "input.json"
            if not input_path.is_file() or int(payload.get("resolution", -1)) != resolution: continue
            old = json.loads(input_path.read_text(encoding="utf-8")); expected = case.canonical_record(); old["solver"]["resolution"] = resolution; expected["solver"]["resolution"] = resolution
            if old == expected: match = result_path.parent; break
        if match is None: records.append({"resolution": resolution, "status": "missing_exact_lineage"}); continue
        try:
            result = json.loads((match / "result.json").read_text(encoding="utf-8")); manifest = json.loads((match / "manifest.json").read_text(encoding="utf-8"))
            records.append({"resolution": resolution, "status": "legacy_available", "path": str(match), "fingerprint": manifest.get("fingerprint", match.name), "total_transmission": result.get("metrics", {}).get("total_transmission"), "missing_dimensions": ["execution_history" if not result.get("execution") else None]})
        except Exception as error: records.append({"resolution": resolution, "status": "invalid", "error": repr(error)})
    values = {item["resolution"]: item.get("total_transmission") for item in records if item.get("total_transmission") is not None}
    drift = abs(float(values[18]) - float(values[14])) if 14 in values and 18 in values else None
    return {"source_root": str(root), "records": records, "r14_to_r18_drift": drift, "drift_accepted": drift is not None and drift <= 0.02 and all(item.get("status") == "legacy_available" for item in records)}


def _campaign_manifest(output: Path, execution_id: str) -> Path:
    files = [{"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in sorted(output.rglob("*")) if path.is_file() and path.name != f"campaign-manifest-{execution_id}.json"]
    path = output / f"campaign-manifest-{execution_id}.json"; path.write_text(json.dumps({"execution_id": execution_id, "files": files}, indent=2, sort_keys=True) + "\n", encoding="utf-8"); return path


def _comparison_evidence(output: Path, execution_id: str) -> tuple[Path, Path]:
    mounted = Path("/mnt/d/Desktop/summer research/notes/07_photon_modes_waveguides_and_loss")
    command = ["find", str(mounted), "-type", "f", "-name", "baseline_parameters.json"]
    completed = subprocess.run(command, check=False, text=True, capture_output=True)
    rendered = " ".join(shlex.quote(token) for token in command)
    transcript = output / f"comparison-audit-{execution_id}.txt"
    transcript.write_text(f"execution_id={execution_id}\ncommand={rendered}\nexit_status={completed.returncode}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}\n", encoding="utf-8")
    selected = [PROJECT_ROOT / "docs/literature/benchmark-data/benchmarks.json", PROJECT_ROOT / "docs/literature/waveguide-benchmark-matrix.md"]
    for source in completed.stdout.splitlines(): selected.append(Path(source))
    comparison = output / f"comparison-inputs-{execution_id}.json"
    comparison.write_text(json.dumps({"execution_id": execution_id, "mounted_windows_root": str(mounted), "command": rendered, "exit_status": completed.returncode, "files": [{"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in selected if path.is_file()], "equivalence_matrix": {"numerical_difference": "null/not_applicable"}}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return comparison, transcript


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--case", choices=sorted(CANDIDATE_CASES), help="Run one candidate in a fresh native-solver process.")
    parser.add_argument("--condition", choices=[condition.name for condition in CONDITIONS], help="Run one condition; useful for preserving progress across native process limits.")
    arguments = parser.parse_args()
    output = arguments.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    execution, versions, variants = _execution(output), solver_versions(), build_campaign_cases()
    if arguments.case:
        variants = {arguments.case: variants[arguments.case]}
    (output / f"variant-inputs-{execution['execution_id']}.json").write_text(json.dumps({case_id: {name: value.canonical_record() for name, value in rows.items()} for case_id, rows in variants.items()}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison_path, transcript = _comparison_evidence(output, str(execution["execution_id"]))
    candidates = []
    for case_id, rows in variants.items():
        records = []
        geometry_audits = []
        for condition in CONDITIONS:
            if arguments.condition and condition.name != arguments.condition:
                continue
            case = rows[condition.name]; log = output / "captured-solver-output" / str(execution["execution_id"]) / f"{case_id}-{condition.name}.log"
            item: dict[str, object] = {"condition": condition.name, "execution_id": execution["execution_id"], "input_case_id": case.case_id, "resolution": 18, "configured_decay_by": case.solver.decay_by, "pml_um": case.boundaries.pml_um, "padding_um": case.boundaries.padding_um, "ports": [port.model_dump(mode="json") for port in case.ports]}
            try:
                reusable = _existing_payload(output, case)
                if reusable is None:
                    with _capture(log): result = solve_device(case, 18)
                    destination = publish_result(case=case, result=result, output_root=output, solver_versions=versions, solver_output_log=log.read_text(encoding="utf-8"), execution_metadata=execution)
                    payload = json.loads((destination / "result.json").read_text(encoding="utf-8"))
                else:
                    destination, payload = reusable
                metrics = dict(payload["metrics"]); imbalance = _imbalance(payload, case_id)
                producer = dict(payload.get("execution") or {})
                item.update(result_path=str(destination), fingerprint=destination.name, producer_execution_id=producer.get("execution_id"), producer_solver_log=str(destination / "solver.log"), producer_execution_history=str(destination.parents[1] / "execution-history" / f"{producer.get('execution_id')}.json"), runtime_seconds=payload["runtime_seconds"], metrics=metrics, imbalance=imbalance, classification=classify(metrics, imbalance, configured_decay_by=case.solver.decay_by), deduplicated_existing_bundle=reusable is not None)
            except Exception as error:
                item.update(classification="failed", error=repr(error), captured_solver_log=str(log))
            records.append(item)
            geometry_audits.append(_geometry_audit(output, str(execution["execution_id"]), case, condition.name))
        partial = bool(arguments.condition)
        baseline = next((item for item in records if item["condition"] == "baseline"), None)
        comparisons = {} if partial or baseline is None else {item["condition"]: compare_variant(baseline, item) for item in records if item["condition"] != "baseline" and item["classification"] != "failed" and baseline["classification"] != "failed"}
        for item in records[1:]: item["comparison"] = comparisons.get(item["condition"], {})
        stable = len(comparisons) == 7 and all(item["accepted"] for item in comparisons.values())
        lineage = _prior_lineage(case_id, rows["baseline"])
        candidate_classification = "partial_execution_not_a_sensitivity_conclusion" if partial else ("unevaluated_due_to_failures" if any(item["classification"] == "failed" for item in records) else ("sensitivity-stable rejection" if stable and baseline and baseline["classification"] == "rejected" else "sensitivity-unstable rejection"))
        if candidate_classification == "sensitivity-stable rejection" and not lineage["drift_accepted"]: candidate_classification = "convergence-failing rejection"
        candidates.append({"case_id": case_id, "records": records, "comparisons": comparisons, "classification": candidate_classification, "geometry_audits": geometry_audits, "prior_convergence_lineage": lineage})
        _write_plot(output, case_id, records)
    summary = {"schema_version": 1, "execution": execution, "comparison_input_path": str(comparison_path), "comparison_transcript_path": str(transcript), "output_root": str(output), "solver_versions": versions, "fixed_gates": GATES, "candidates": candidates, "qualification_statement": "No candidate is qualified. A sensitivity-stable rejection remains rejected, and all Windows/WP-05 comparisons must pass physical equivalence before any qualification claim."}
    summary_path = output / f"campaign-summary-{execution['execution_id']}.json"; summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with (output / f"campaign-summary-{execution['execution_id']}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["case_id", "condition", "classification", "total_transmission", "power_balance_residual", "mode_purity", "imbalance", "result_path"]); writer.writeheader()
        for candidate in candidates:
            for item in candidate["records"]:
                metrics = item.get("metrics", {}); writer.writerow({"case_id": candidate["case_id"], "condition": item["condition"], "classification": item["classification"], "total_transmission": metrics.get("total_transmission"), "power_balance_residual": metrics.get("power_balance_residual"), "mode_purity": metrics.get("mode_purity"), "imbalance": item.get("imbalance"), "result_path": item.get("result_path")})
    _campaign_manifest(output, str(execution["execution_id"]))
    return 1 if any(record["classification"] == "failed" for candidate in candidates for record in candidate["records"]) else 0


if __name__ == "__main__": raise SystemExit(main())
