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

from experiments.maxwell_device.artifacts import producer_identity, publish_result, result_fingerprint, validate_source_identity
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import solve_device, solver_versions


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4")
CANDIDATE_CASES = {
    "wp08-straight-screening": PROJECT_ROOT / "cases/device/wp08-straight-screening.json",
    "wp08-circular-bend-screening": PROJECT_ROOT / "cases/device/wp08-circular-bend-screening.json",
    "wp08-directional-coupler-conventional-v2-candidate": PROJECT_ROOT / "cases/device/wp08-directional-coupler-conventional-v2-candidate.json",
    "wp08-symmetric-y-candidate": PROJECT_ROOT / "cases/device/wp08-symmetric-y-candidate.json",
    "wp08-mmi-1x2-candidate": PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json",
}
GATES = {"residual": 0.02, "transmission": 1.02, "decay": 0.001, "desired_fraction": 0.95, "imbalance": 0.02, "delta": 0.02}
REQUIRED_BUNDLE_FILES = {"input.json", "result.json", "fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "run-metadata.log"}
WINDOWS_COMPARISON_FILES = (
    Path("experiments/ch01_single_waveguide/slab/run_1b.py"),
    Path("experiments/ch01_single_waveguide/slab/baseline_parameters.json"),
    Path("assets/experiments/ch01/slab/1b_results.json"),
    Path("experiments/ch01_single_waveguide/rectangular/run_1c.py"),
    Path("experiments/ch01_single_waveguide/rectangular/baseline_parameters.json"),
    Path("assets/experiments/ch01/rectangular/1c_results.json"),
    Path("experiments/ch01_single_waveguide/triangular/run_1d.py"),
    Path("experiments/ch01_single_waveguide/triangular/baseline_parameters.json"),
    Path("assets/experiments/ch01/triangular/1d_results.json"),
    Path("experiments/ch02_two_waveguides/uniform_pair/run_2a.py"),
    Path("experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json"),
    Path("assets/experiments/ch02/uniform_pair/2a_results.json"),
)
LOCAL_COMPARISON_FILES = (
    Path("docs/literature/benchmark-data/benchmarks.json"),
    Path("docs/literature/waveguide-benchmark-matrix.md"),
)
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


class BundleValidationError(ValueError):
    """A named immutable-evidence dimension failed strict validation."""

    def __init__(self, dimension: str, message: str):
        self.dimension = dimension
        super().__init__(message)


class CorruptExpectedBundleError(ValueError):
    """The destination already contains the expected fingerprint, but it is corrupt."""


def _r18(case: DeviceCase) -> DeviceCase:
    return case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": 18, "convergence_resolutions": [10, 14, 18]})})


def _case_at_resolution(case: DeviceCase, resolution: int) -> DeviceCase:
    """Return the exact canonical case for one allowed convergence resolution."""
    if resolution not in case.solver.convergence_resolutions:
        raise ValueError(f"resolution {resolution} is not declared by {case.case_id}")
    return case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})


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


def _forward_balance(result: dict[str, object], case_id: str) -> tuple[float | None, dict[str, float]]:
    multi = dict(result.get("multiport_metrics", {}))
    ratios = dict(multi.get("splitting_ratio", {}))
    if case_id in {"wp08-symmetric-y-candidate", "wp08-mmi-1x2-candidate"} and {"upper", "lower"} <= set(ratios):
        forward = {name: float(ratios[name]) for name in ("upper", "lower")}
        return abs(forward["upper"] - forward["lower"]), forward
    if "directional-coupler" in case_id:
        records = [item for item in multi.get("mode_records", []) if item.get("direction") == "away_from_device" and item.get("channel") in {"bar:1", "cross:1"}]
        powers = {str(item["channel"]).split(":")[0]: float(item["amplitude"]["power"]) for item in records}
        if set(powers) == {"bar", "cross"} and sum(powers.values()) > 0:
            total = sum(powers.values())
            forward = {name: powers[name] / total for name in ("bar", "cross")}
            return abs(forward["bar"] - forward["cross"]), forward
    return None, {}


def _imbalance(result: dict[str, object], case_id: str) -> float | None:
    """Compatibility wrapper for the fixed absolute imbalance gate."""
    return _forward_balance(result, case_id)[0]


def classify(metrics: dict[str, object], imbalance: float | None, *, configured_decay_by: float) -> str:
    desired = float(metrics.get("mode_purity", float("nan")))
    checks = [abs(float(metrics.get("power_balance_residual", float("inf")))) <= GATES["residual"], float(metrics.get("total_transmission", float("inf"))) <= GATES["transmission"], float(metrics.get("field_decay_ratio", float("inf"))) <= configured_decay_by, 0.0 <= desired <= 1.0 and desired >= GATES["desired_fraction"]]
    if imbalance is not None: checks.append(imbalance <= GATES["imbalance"])
    return "rejected" if not all(checks) else "accepted_screening_not_qualified"


def compare_variant(baseline: dict[str, object], variant: dict[str, object]) -> dict[str, object]:
    first, second = dict(baseline["metrics"]), dict(variant["metrics"])
    deltas = {name: abs(float(second[name]) - float(first[name])) for name in ("total_transmission", "power_balance_residual", "mode_purity")}
    base_imbalance = baseline.get("forward_modal_imbalance", baseline.get("imbalance"))
    variant_imbalance = variant.get("forward_modal_imbalance", variant.get("imbalance"))
    if base_imbalance is not None and variant_imbalance is not None:
        deltas["forward_modal_imbalance"] = abs(float(variant_imbalance) - float(base_imbalance))
    base_splits = dict(baseline.get("forward_split_ratios") or {})
    variant_splits = dict(variant.get("forward_split_ratios") or {})
    for name in sorted(set(base_splits) & set(variant_splits)):
        deltas[f"forward_split_ratio.{name}"] = abs(float(variant_splits[name]) - float(base_splits[name]))
    return {"classification_unchanged": baseline["classification"] == variant["classification"], "deltas": deltas, "accepted": baseline["classification"] == variant["classification"] and all(value <= GATES["delta"] for value in deltas.values())}


def _execution(output: Path, source_identity: dict[str, object] | None = None) -> dict[str, object]:
    identity = {"interpreter": str(Path(sys.executable).resolve()), "cwd": str(Path.cwd().resolve()), "argv": sys.argv, "time_ns": time.time_ns(), "source_identity": dict(source_identity or producer_identity())}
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


def _absolute_plot_series(records: list[dict[str, object]]) -> dict[str, list[float]]:
    series = {
        "total_transmission": [float(item.get("metrics", {}).get("total_transmission", float("nan"))) for item in records],
        "signed_power_residual": [float(item.get("metrics", {}).get("power_balance_residual", float("nan"))) for item in records],
        "desired_mode_purity": [float(item.get("metrics", {}).get("mode_purity", float("nan"))) for item in records],
        "observed_decay": [float(item.get("metrics", {}).get("field_decay_ratio", float("nan"))) for item in records],
        "configured_decay": [float(item.get("configured_decay_by", float("nan"))) for item in records],
    }
    if any(item.get("forward_modal_imbalance", item.get("imbalance")) is not None for item in records):
        series["forward_modal_imbalance"] = [float(item.get("forward_modal_imbalance", item.get("imbalance", float("nan")))) for item in records]
    split_names = sorted({name for item in records for name in dict(item.get("forward_split_ratios") or {})})
    for name in split_names:
        series[f"forward_split_ratio.{name}"] = [float(dict(item.get("forward_split_ratios") or {}).get(name, float("nan"))) for item in records]
    return series


def _delta_plot_series(records: list[dict[str, object]]) -> dict[str, list[float]]:
    deltas = [dict(item.get("comparison", {}).get("deltas", {})) for item in records]
    names = sorted({name for record in deltas for name in record})
    return {f"delta.{name}": [float(record.get(name, float("nan"))) for record in deltas] for name in names}


def _decorate_purity_axis(
    axis,
    names: list[str],
    purities: list[float],
    usability: list[bool],
) -> None:
    """Show the complete purity contract and call out nonphysical values."""
    axis.axhspan(
        GATES["desired_fraction"],
        1.0,
        color="seagreen",
        alpha=0.16,
        label="accepted purity [0.95, 1.0]",
    )
    axis.axhline(1.0, color="crimson", linestyle="--", label="purity upper cap 1.0")
    unusable = [
        (index, value)
        for index, (value, usable) in enumerate(zip(purities, usability))
        if math.isfinite(value) and (not usable or value < 0.0 or value > 1.0)
    ]
    if unusable:
        axis.scatter(
            [item[0] for item in unusable],
            [item[1] for item in unusable],
            marker="x",
            s=80,
            linewidths=2,
            color="crimson",
            zorder=5,
            label="unusable purity (<0 or >1)",
        )


def _write_plot(output: Path, case_id: str, records: list[dict[str, object]]) -> list[Path]:
    names = [item["condition"] for item in records]
    execution_id = str(records[0].get("aggregation_execution_id", records[0].get("execution_id")))
    series = _absolute_plot_series(records)
    groups = [
        ("total_transmission",),
        ("signed_power_residual",),
        ("desired_mode_purity",),
        ("observed_decay", "configured_decay"),
    ]
    if "forward_modal_imbalance" in series:
        groups.append(("forward_modal_imbalance",))
    split_names = tuple(name for name in series if name.startswith("forward_split_ratio."))
    if split_names:
        groups.append(split_names)
    figure, axes = plt.subplots(len(groups), 1, figsize=(9, 2.2 * len(groups)), constrained_layout=True, squeeze=False)
    for axis, group in zip(axes[:, 0], groups):
        for name in group:
            linestyle = "--" if name == "configured_decay" else "o-"
            axis.plot(names, series[name], linestyle, label=name)
        if group == ("total_transmission",):
            axis.axhline(GATES["transmission"], color="crimson", linestyle="--", label="T <= 1.02")
        elif group == ("signed_power_residual",):
            axis.axhline(GATES["residual"], color="crimson", linestyle="--", label="+0.02")
            axis.axhline(-GATES["residual"], color="crimson", linestyle="--", label="-0.02")
        elif group == ("desired_mode_purity",):
            purities = series["desired_mode_purity"]
            usability = [
                bool(item.get("metrics", {}).get("mode_purity_usable", 0.0 <= value <= 1.0))
                for item, value in zip(records, purities)
            ]
            _decorate_purity_axis(axis, names, purities, usability)
        elif group == ("forward_modal_imbalance",):
            axis.axhline(GATES["imbalance"], color="crimson", linestyle="--", label="imbalance <= 0.02")
        axis.tick_params(axis="x", rotation=35)
        axis.legend()
        axis.grid(alpha=.25)
    absolute_path = output / f"sensitivity-metrics-{case_id}-{execution_id}.png"
    figure.savefig(absolute_path, dpi=180)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    for name, values in _delta_plot_series(records).items():
        if any(math.isfinite(value) for value in values):
            axis.plot(names, values, "o-", label=name)
    axis.axhline(GATES["delta"], color="crimson", linestyle="--", label="0.02 delta gate")
    axis.tick_params(axis="x", rotation=35)
    axis.legend()
    axis.grid(alpha=.25)
    delta_path = output / f"sensitivity-deltas-{case_id}-{execution_id}.png"
    figure.savefig(delta_path, dpi=180)
    plt.close(figure)
    return [absolute_path, delta_path]


def _bundle_fingerprint(case: DeviceCase, resolution: int, versions: dict[str, str], source_identity: dict[str, object] | None = None) -> str:
    return result_fingerprint(case=case, resolution=resolution, solver_versions=versions,
                              source_identity=source_identity or producer_identity(), study_id=None, parent_case=None)


def _validate_bundle(
    root: Path,
    case: DeviceCase,
    resolution: int,
    versions: dict[str, str] | None = None,
) -> dict[str, object]:
    """Apply the one strict trust boundary used by reuse and prior lineage."""
    root = Path(root)
    input_path, result_path, manifest_path = root / "input.json", root / "result.json", root / "manifest.json"
    if not all(path.is_file() for path in (input_path, result_path, manifest_path)):
        raise BundleValidationError("bundle_files", f"missing immutable bundle files: {root}")
    try:
        input_record = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BundleValidationError("canonical_input", f"unreadable canonical input: {input_path}") from error
    exact_case = _case_at_resolution(case, resolution)
    if input_record != exact_case.canonical_record():
        raise BundleValidationError("canonical_input", f"input mismatch: {root}")
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BundleValidationError("bundle_files", f"unreadable result or manifest: {root}") from error

    result_versions = result.get("solver_versions")
    result_source = result.get("source_identity")
    expected_versions = dict(versions) if versions is not None else dict(result_versions or {})
    try:
        result_source = validate_source_identity(result_source)
    except ValueError as error:
        raise BundleValidationError("source_identity", f"source identity missing or unverified: {root}") from error
    if (
        result.get("case_id") != exact_case.case_id
        or int(result.get("resolution", -1)) != resolution
        or not isinstance(result_versions, dict)
        or dict(result_versions) != expected_versions
    ):
        raise BundleValidationError("result_identity", f"case/resolution/solver identity mismatch: {root}")
    expected_fingerprint = _bundle_fingerprint(exact_case, resolution, expected_versions, result_source)
    if manifest.get("fingerprint") != expected_fingerprint or root.name != expected_fingerprint:
        raise BundleValidationError("fingerprint", f"recomputed fingerprint mismatch: {root}")

    files = manifest.get("files")
    if not isinstance(files, list) or not all(isinstance(item, dict) and isinstance(item.get("path"), str) for item in files):
        raise BundleValidationError("manifest_entries", f"manifest files are malformed: {root}")
    names = [str(item["path"]) for item in files]
    if len(names) != len(set(names)) or not REQUIRED_BUNDLE_FILES.issubset(names):
        raise BundleValidationError("manifest_entries", f"manifest lacks unique required entries: {root}")
    for log_name in ("solver.log", "run-metadata.log"):
        if not (root / log_name).is_file():
            raise BundleValidationError("producer_logs", f"producer log is missing: {root / log_name}")
    for item in files:
        name = str(item["path"])
        artifact = root / name
        if artifact.parent != root or not artifact.is_file():
            dimension = "producer_logs" if name in {"solver.log", "run-metadata.log"} else "manifest_entries"
            raise BundleValidationError(dimension, f"manifest artifact is missing or unsafe: {artifact}")
        if artifact.stat().st_size != item.get("bytes"):
            raise BundleValidationError("manifest_size", f"manifest size mismatch: {artifact}")
        if hashlib.sha256(artifact.read_bytes()).hexdigest() != item.get("sha256"):
            raise BundleValidationError("manifest_hash", f"manifest hash mismatch: {artifact}")

    result_execution = dict(result.get("execution") or {})
    manifest_execution = dict(manifest.get("execution") or {})
    if manifest.get("source_identity") != result_source:
        raise BundleValidationError("source_identity", f"manifest/result source identity mismatch: {root}")
    execution_id = result_execution.get("execution_id")
    metadata = dict(
        line.split("=", 1)
        for line in (root / "run-metadata.log").read_text(encoding="utf-8").splitlines()
        if "=" in line
    )
    if (
        not execution_id
        or result_execution != manifest_execution
        or manifest_execution.get("execution_id") != execution_id
        or metadata.get("execution_id") != execution_id
        or metadata.get("case_id") != exact_case.case_id
        or metadata.get("resolution") != str(resolution)
        or metadata.get("fingerprint") != expected_fingerprint
    ):
        raise BundleValidationError("producer_provenance", f"producer provenance mismatch: {root}")

    history_path = root.parents[1] / "execution-history" / f"{execution_id}.json"
    declared_history = result_execution.get("execution_history_path")
    if declared_history is not None and Path(str(declared_history)).resolve() != history_path.resolve():
        raise BundleValidationError("execution_history", f"producer history path mismatch: {root}")
    if not history_path.is_file():
        raise BundleValidationError("execution_history", f"missing immutable history: {history_path}")
    try:
        history_execution = json.loads(history_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BundleValidationError("execution_history", f"unreadable immutable history: {history_path}") from error
    execution_without_path = {key: value for key, value in result_execution.items() if key != "execution_history_path"}
    if history_execution not in (result_execution, execution_without_path):
        raise BundleValidationError("execution_history", f"immutable history does not match producer metadata: {history_path}")
    return {
        "path": str(root),
        "fingerprint": expected_fingerprint,
        "result": result,
        "producer_execution_id": str(execution_id),
        "producer_execution_history": str(history_path),
        "producer_solver_log": str(root / "solver.log"),
        "producer_run_metadata_log": str(root / "run-metadata.log"),
        "strict_execution_validated": True,
    }


def _existing_payload(
    output: Path,
    case: DeviceCase,
    versions: dict[str, str] | None = None,
) -> tuple[Path, dict[str, object]] | None:
    """Reuse only the fully validated bundle at the exact expected fingerprint."""
    expected_versions = dict(versions) if versions is not None else solver_versions()
    candidates = sorted((output / case.case_id).glob("*")) if (output / case.case_id).is_dir() else []
    for expected in candidates:
        try:
            validated = _validate_bundle(expected, case, 18, expected_versions)
        except BundleValidationError as error:
            raise CorruptExpectedBundleError(
                f"corrupt expected same-fingerprint evidence must not be solved, published, reloaded, or consumed: {expected}: {error}"
            ) from error
        return expected, validated
    return None


def _read_result_payload(destination: Path) -> dict[str, object]:
    return json.loads((destination / "result.json").read_text(encoding="utf-8"))


def _record_header(case: DeviceCase, condition: str, execution_id: str) -> dict[str, object]:
    return {
        "condition": condition,
        "aggregation_execution_id": execution_id,
        "input_case_id": case.case_id,
        "resolution": 18,
        "configured_decay_by": case.solver.decay_by,
        "pml_um": case.boundaries.pml_um,
        "padding_um": case.boundaries.padding_um,
        "ports": [port.model_dump(mode="json") for port in case.ports],
    }


def _run_record(
    *,
    output: Path,
    case_id: str,
    case: DeviceCase,
    condition: str,
    execution: dict[str, object],
    versions: dict[str, str],
) -> dict[str, object]:
    """Solve or strictly reuse one record while preserving producer identity."""
    aggregation_id = str(execution["execution_id"])
    item = _record_header(case, condition, aggregation_id)
    log = output / "captured-solver-output" / aggregation_id / f"{case_id}-{condition}.log"
    reusable = _existing_payload(output, case, versions)
    if reusable is None:
        with _capture(log):
            result = solve_device(case, 18)
        destination = publish_result(
            case=case,
            result=result,
            output_root=output,
            solver_versions=versions,
            solver_output_log=log.read_text(encoding="utf-8"),
            execution_metadata=execution,
        )
        validated = _validate_bundle(destination, case, 18, versions)
        payload = _read_result_payload(destination)
    else:
        destination, validated = reusable
        payload = dict(validated["result"])
    metrics = dict(payload["metrics"])
    imbalance, split_ratios = _forward_balance(payload, case_id)
    item.update(
        result_path=str(destination),
        fingerprint=destination.name,
        producer_execution_id=validated["producer_execution_id"],
        producer_solver_log=validated["producer_solver_log"],
        producer_run_metadata_log=validated["producer_run_metadata_log"],
        producer_execution_history=validated["producer_execution_history"],
        runtime_seconds=payload["runtime_seconds"],
        metrics=metrics,
        forward_modal_imbalance=imbalance,
        forward_split_ratios=split_ratios,
        imbalance=imbalance,
        classification=classify(metrics, imbalance, configured_decay_by=case.solver.decay_by),
        deduplicated_existing_bundle=reusable is not None,
    )
    return item


def _is_partial_execution(*, case_selected: bool, condition_selected: bool) -> bool:
    return case_selected or condition_selected


def _candidate_classification(
    records: list[dict[str, object]],
    *,
    comparisons: dict[str, dict[str, object]],
    lineage: dict[str, object],
    partial: bool,
) -> str:
    if partial:
        return "partial_execution_not_a_sensitivity_conclusion"
    if any(item["classification"] == "failed" for item in records):
        return "unevaluated_due_to_failures"
    baseline = next((item for item in records if item["condition"] == "baseline"), None)
    stable = len(comparisons) == 7 and all(bool(item["accepted"]) for item in comparisons.values())
    classification = "sensitivity-stable rejection" if stable and baseline and baseline["classification"] == "rejected" else "sensitivity-unstable rejection"
    if classification == "sensitivity-stable rejection" and not lineage["drift_accepted"]:
        return "convergence-failing rejection"
    return classification


def _campaign_exit_code(candidates: list[dict[str, object]]) -> int:
    return 1 if any(record["classification"] == "failed" for candidate in candidates for record in candidate["records"]) else 0


def _geometry_audit(output: Path, execution_id: str, case: DeviceCase, condition: str) -> dict[str, object]:
    from matplotlib.patches import Polygon, Rectangle
    layout = build_path_layout(case, validate_ports=True)
    from experiments.maxwell_device.meep_backend import path_port_lead_records
    leads = path_port_lead_records(case, layout)
    audit = {"condition": condition, "cell_size_um": list(layout.cell_size), "field_size_um": list(layout.field_size), "coordinate_shift_um": list(layout.coordinate_shift), "ports": [{"name": p.name, "position": list(p.position), "outward": list(p.outward_tangent)} for p in layout.ports], "added_port_leads": leads}
    figure, axis = plt.subplots(figsize=(6, 5), constrained_layout=True)
    axis.add_patch(Rectangle((-layout.cell_size[0]/2, -layout.cell_size[1]/2), *layout.cell_size, fill=False, linestyle="--", label="outer/PML"))
    axis.add_patch(Rectangle((-layout.field_size[0]/2, -layout.field_size[1]/2), *layout.field_size, fill=False, linestyle=":", label="inner PML"))
    for polygon in layout.polygon_vertices: axis.add_patch(Polygon(polygon, closed=True, alpha=.25))
    for lead in leads:
        center, size = lead["center"], lead["size"]
        axis.add_patch(Rectangle((center[0]-size[0]/2, center[1]-size[1]/2), size[0], size[1], alpha=.18, color="tab:green"))
    for port in layout.ports: axis.plot(port.position[0], port.position[1], "ro"); axis.text(port.position[0], port.position[1], port.name, fontsize=7)
    axis.set(aspect="equal", title=f"{case.case_id} {condition}", xlabel="x um", ylabel="y um"); axis.legend(); axis.grid(alpha=.2)
    plot = output / f"geometry-{case.case_id}-{condition}-{execution_id}.png"; figure.savefig(plot, dpi=160); plt.close(figure)
    audit["plot"] = str(plot); return audit


def _prior_lineage(case_id: str, case: DeviceCase) -> dict[str, object]:
    root = Path(PRIOR_ROOTS[case_id])
    records = []
    for resolution in (10, 14, 18):
        candidates = sorted((root / case_id).glob("*/result.json")) if root.exists() else []
        exact_case = _case_at_resolution(case, resolution)
        exact_candidates: list[Path] = []
        for result_path in candidates:
            input_path = result_path.parent / "input.json"
            if not input_path.is_file():
                continue
            try:
                if json.loads(input_path.read_text(encoding="utf-8")) == exact_case.canonical_record():
                    exact_candidates.append(result_path.parent)
            except (OSError, json.JSONDecodeError):
                continue
        if not exact_candidates:
            records.append({"resolution": resolution, "status": "missing_exact_lineage", "missing_dimensions": ["canonical_input"]})
            continue
        failures: list[tuple[Path, BundleValidationError]] = []
        for candidate in exact_candidates:
            try:
                validated = _validate_bundle(candidate, case, resolution)
            except BundleValidationError as error:
                failures.append((candidate, error))
                continue
            result = dict(validated["result"])
            records.append(
                {
                    "resolution": resolution,
                    "status": "validated_exact_lineage",
                    "path": str(candidate),
                    "fingerprint": validated["fingerprint"],
                    "total_transmission": result.get("metrics", {}).get("total_transmission"),
                    "producer_execution_id": validated["producer_execution_id"],
                    "producer_execution_history": validated["producer_execution_history"],
                    "producer_solver_log": validated["producer_solver_log"],
                    "producer_run_metadata_log": validated["producer_run_metadata_log"],
                    "missing_dimensions": [],
                }
            )
            break
        else:
            missing_dimensions = sorted({error.dimension for _, error in failures})
            records.append(
                {
                    "resolution": resolution,
                    "status": "unverified_exact_lineage",
                    "path": str(failures[0][0]),
                    "fingerprint": failures[0][0].name,
                    "missing_dimensions": missing_dimensions,
                    "errors": [str(error) for _, error in failures],
                }
            )
    values = {item["resolution"]: item.get("total_transmission") for item in records if item.get("total_transmission") is not None}
    drift = abs(float(values[18]) - float(values[14])) if 14 in values and 18 in values else None
    return {
        "source_root": str(root),
        "records": records,
        "r14_to_r18_drift": drift,
        "drift_accepted": drift is not None and drift <= 0.02 and all(item.get("status") == "validated_exact_lineage" for item in records),
    }


def _campaign_manifest(output: Path, execution_id: str, source_identity: dict[str, object] | None = None) -> Path:
    files = [{"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in sorted(output.rglob("*")) if path.is_file() and path.name != f"campaign-manifest-{execution_id}.json"]
    source = dict(source_identity or producer_identity())
    path = output / f"campaign-manifest-{execution_id}.json"; path.write_text(json.dumps({"schema_version": 2, "execution_id": execution_id, "source_identity": source, "files": files}, indent=2, sort_keys=True) + "\n", encoding="utf-8"); return path


def _comparison_evidence(
    output: Path,
    execution_id: str,
    *,
    mounted: Path = Path("/mnt/d/Desktop/summer research/notes/07_photon_modes_waveguides_and_loss"),
    project_root: Path = PROJECT_ROOT,
) -> tuple[Path, Path]:
    expected_mounted = [mounted / relative for relative in WINDOWS_COMPARISON_FILES]
    search_roots = sorted({str(path.parent) for path in expected_mounted})
    find_command = [
        "find", *search_roots, "-maxdepth", "1", "-type", "f", "(",
        "-name", "run_*.py", "-o", "-name", "baseline_parameters.json", "-o",
        "-name", "*_results.json", "-o", "-iname", "*manifest*", ")", "-print",
    ]
    find_run = subprocess.run(find_command, check=False, text=True, capture_output=True)
    found = sorted(Path(line) for line in find_run.stdout.splitlines() if line.strip())
    missing = [str(path) for path in expected_mounted if path not in found]
    if find_run.returncode != 0 or missing:
        raise RuntimeError(f"comparison find failed or omitted required evidence: exit={find_run.returncode}, missing={missing}, stderr={find_run.stderr!r}")
    local = [project_root / relative for relative in LOCAL_COMPARISON_FILES]
    missing_local = [str(path) for path in local if not path.is_file()]
    if missing_local:
        raise RuntimeError(f"local comparison evidence is missing: {missing_local}")
    selected = sorted(set(found + local))
    sha_command = ["sha256sum", *(str(path) for path in selected)]
    sha_run = subprocess.run(sha_command, check=False, text=True, capture_output=True)
    if sha_run.returncode != 0:
        raise RuntimeError(f"comparison sha256sum failed: exit={sha_run.returncode}, stderr={sha_run.stderr!r}")

    commands = [
        {"tool": "find", "command": shlex.join(find_command), "stdout": find_run.stdout, "stderr": find_run.stderr, "exit_code": find_run.returncode},
        {"tool": "sha256sum", "command": shlex.join(sha_command), "stdout": sha_run.stdout, "stderr": sha_run.stderr, "exit_code": sha_run.returncode},
    ]
    transcript = output / f"comparison-audit-{execution_id}.txt"
    transcript_lines = [f"execution_id={execution_id}"]
    for record in commands:
        transcript_lines.extend(
            (
                f"tool={record['tool']}",
                f"command={record['command']}",
                f"exit_code={record['exit_code']}",
                "stdout:",
                str(record["stdout"]).rstrip("\n"),
                "stderr:",
                str(record["stderr"]).rstrip("\n"),
            )
        )
    transcript.write_text("\n".join(transcript_lines) + "\n", encoding="utf-8")

    def role(path: Path) -> str:
        if path.name.startswith("run_"):
            return "mounted_source"
        if path.name == "baseline_parameters.json":
            return "mounted_baseline"
        if path.name.endswith("_results.json"):
            return "mounted_result"
        if "manifest" in path.name.lower():
            return "mounted_manifest"
        return "wp05_source"

    comparison = output / f"comparison-inputs-{execution_id}.json"
    comparison.write_text(
        json.dumps(
            {
                "execution_id": execution_id,
                "mounted_windows_root": str(mounted),
                "commands": commands,
                "files": [
                    {
                        "path": str(path),
                        "role": role(path),
                        "bytes": path.stat().st_size,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    }
                    for path in selected
                ],
                "mounted_manifest_files_found": [str(path) for path in found if "manifest" in path.name.lower()],
                "equivalence_matrix": {"numerical_difference": "null/not_applicable"},
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return comparison, transcript


def main() -> int:
    source_identity = producer_identity(require_clean=True)
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--case", choices=sorted(CANDIDATE_CASES), help="Run one candidate in a fresh native-solver process.")
    parser.add_argument("--condition", choices=[condition.name for condition in CONDITIONS], help="Run one condition; useful for preserving progress across native process limits.")
    arguments = parser.parse_args()
    output = arguments.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    execution, versions, variants = _execution(output, source_identity), solver_versions(), build_campaign_cases()
    if arguments.case:
        variants = {arguments.case: variants[arguments.case]}
    execution_id = str(execution["execution_id"])
    partial = _is_partial_execution(case_selected=bool(arguments.case), condition_selected=bool(arguments.condition))
    variant_path = output / f"variant-inputs-{execution_id}.json"
    variant_path.write_text(json.dumps({case_id: {name: value.canonical_record() for name, value in rows.items()} for case_id, rows in variants.items()}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison_path, transcript = _comparison_evidence(output, execution_id)
    candidates = []
    for case_id, rows in variants.items():
        records = []
        geometry_audits = []
        for condition in CONDITIONS:
            if arguments.condition and condition.name != arguments.condition:
                continue
            case = rows[condition.name]
            log = output / "captured-solver-output" / execution_id / f"{case_id}-{condition.name}.log"
            try:
                item = _run_record(
                    output=output,
                    case_id=case_id,
                    case=case,
                    condition=condition.name,
                    execution=execution,
                    versions=versions,
                )
            except CorruptExpectedBundleError:
                raise
            except Exception as error:
                item = _record_header(case, condition.name, execution_id)
                item.update(classification="failed", error=repr(error), captured_solver_log=str(log))
            records.append(item)
            geometry_audits.append(_geometry_audit(output, execution_id, case, condition.name))
        baseline = next((item for item in records if item["condition"] == "baseline"), None)
        comparisons = {} if partial or baseline is None else {item["condition"]: compare_variant(baseline, item) for item in records if item["condition"] != "baseline" and item["classification"] != "failed" and baseline["classification"] != "failed"}
        for item in records:
            if item["condition"] != "baseline":
                item["comparison"] = comparisons.get(item["condition"], {})
        lineage = _prior_lineage(case_id, rows["baseline"])
        candidate_classification = _candidate_classification(records, comparisons=comparisons, lineage=lineage, partial=partial)
        candidates.append({"case_id": case_id, "records": records, "comparisons": comparisons, "classification": candidate_classification, "geometry_audits": geometry_audits, "prior_convergence_lineage": lineage})
        _write_plot(output, case_id, records)
    manifest_path = output / f"campaign-manifest-{execution_id}.json"
    summary = {
        "schema_version": 1,
        "execution": execution,
        "execution_scope": {
            "case": arguments.case,
            "condition": arguments.condition,
            "partial": partial,
            "semantic_status": "partial_execution_not_a_sensitivity_conclusion" if partial else "complete_5x8_campaign",
        },
        "variant_input_path": str(variant_path),
        "comparison_input_path": str(comparison_path),
        "comparison_transcript_path": str(transcript),
        "campaign_manifest_path": str(manifest_path),
        "output_root": str(output),
        "solver_versions": versions,
        "source_identity": source_identity,
        "fixed_gates": GATES,
        "candidates": candidates,
        "qualification_statement": "No candidate is qualified. A sensitivity-stable rejection remains rejected, and all Windows/WP-05 comparisons must pass physical equivalence before any qualification claim.",
    }
    summary_path = output / f"campaign-summary-{execution_id}.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    csv_path = output / f"campaign-summary-{execution_id}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["case_id", "condition", "classification", "total_transmission", "power_balance_residual", "mode_purity", "forward_modal_imbalance", "forward_split_ratios", "result_path"]); writer.writeheader()
        for candidate in candidates:
            for item in candidate["records"]:
                metrics = item.get("metrics", {})
                writer.writerow({"case_id": candidate["case_id"], "condition": item["condition"], "classification": item["classification"], "total_transmission": metrics.get("total_transmission"), "power_balance_residual": metrics.get("power_balance_residual"), "mode_purity": metrics.get("mode_purity"), "forward_modal_imbalance": item.get("forward_modal_imbalance"), "forward_split_ratios": json.dumps(item.get("forward_split_ratios", {}), sort_keys=True), "result_path": item.get("result_path")})
    _campaign_manifest(output, execution_id, source_identity)
    return _campaign_exit_code(candidates)


if __name__ == "__main__": raise SystemExit(main())
