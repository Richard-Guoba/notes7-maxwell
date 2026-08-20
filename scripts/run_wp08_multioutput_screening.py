"""Run WP-08 directional-coupler, symmetric-Y, and 1x2-MMI screening evidence."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from experiments.maxwell_device.artifacts import publish_convergence, publish_result
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import solve_device, solver_versions
from experiments.maxwell_device.metrics import evaluate_convergence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening"
)
ORIGINAL_CASES = (
    PROJECT_ROOT / "cases/device/wp08-directional-coupler-original-geometry-rejected.json",
    PROJECT_ROOT / "cases/device/wp08-symmetric-y-original-geometry-rejected.json",
    PROJECT_ROOT / "cases/device/wp08-mmi-1x2-original-comparison-rejected.json",
)
RETAINED_CASES = (
    PROJECT_ROOT / "cases/device/wp08-directional-coupler-finite-candidate.json",
    PROJECT_ROOT / "cases/device/wp08-symmetric-y-candidate.json",
    PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json",
)
FIXED_GATES = {
    "absolute_signed_power_residual": 0.02,
    "transmission_maximum": 1.02,
    "r14_to_r18_transmission_drift": 0.02,
    "observed_decay": 0.001,
    "minimum_desired_mode_fraction": 0.95,
    "desired_mode_fraction_range": [0.0, 1.0],
    "symmetric_output_imbalance": 0.02,
}


def _execution_record() -> dict[str, object]:
    interpreter = str(Path(sys.executable).resolve())
    script = str(Path(__file__).resolve())
    return {
        "interpreter": interpreter,
        "cwd": str(Path.cwd().resolve()),
        "argv": list(sys.argv),
        "command_argv": [interpreter, script, *sys.argv[1:]],
        "environment": {
            "MPLCONFIGDIR": os.environ.get("MPLCONFIGDIR"),
            "PYTHONPATH": os.environ.get("PYTHONPATH"),
        },
    }


@contextmanager
def _capture_solver_output(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        saved_stdout, saved_stderr = os.dup(1), os.dup(2)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(handle.fileno(), 1)
            os.dup2(handle.fileno(), 2)
            yield
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(saved_stdout, 1)
            os.dup2(saved_stderr, 2)
            os.close(saved_stdout)
            os.close(saved_stderr)


def _port_distance_to_inner_pml(layout: Any, port: Any) -> float:
    normal = port.outward_tangent
    axis = 0 if abs(normal[0]) == 1.0 else 1
    edge = normal[axis] * 0.5 * layout.field_size[axis]
    return abs(edge - port.position[axis])


def _geometry_audit(case: DeviceCase) -> tuple[dict[str, object], list[tuple[str, Any]]]:
    layout = build_path_layout(case, validate_ports=True)
    lines = [(path.name, _centerline(path)) for path in case.geometry.paths]
    return {
        "case_id": case.case_id,
        "cell_size_um": list(layout.cell_size),
        "field_size_um": list(layout.field_size),
        "coordinate_shift_um": list(layout.coordinate_shift),
        "ports": [
            {
                "name": port.name,
                "kind": port.kind.value,
                "position_shifted_um": list(port.position),
                "outward_tangent": list(port.outward_tangent),
                "distance_to_inner_pml_um": _port_distance_to_inner_pml(layout, port),
            }
            for port in layout.ports
        ],
        "canonical_geometry": layout.canonical_geometry,
        "path_count": len(case.geometry.paths),
        "polygon_count": len(case.geometry.polygons),
    }, lines


def _symmetric_y_audit(case: DeviceCase) -> dict[str, object]:
    by_name = {path.name: _centerline(path) for path in case.geometry.paths}
    pairs = (("upper_branch", "lower_branch"), ("upper", "lower"))
    errors: dict[str, float] = {}
    for upper, lower in pairs:
        if upper not in by_name or lower not in by_name:
            continue
        upper_points = by_name[upper].points
        lower_points = by_name[lower].points
        if len(upper_points) != len(lower_points):
            errors[f"{upper}:{lower}"] = math.inf
            continue
        errors[f"{upper}:{lower}"] = max(
            math.dist(first, (second[0], -second[1]))
            for first, second in zip(upper_points, lower_points)
        )
    ports = {port.name: port for port in case.ports}
    upper, lower = ports.get("upper"), ports.get("lower")
    port_mirror_error = math.inf
    tangent_mirror_error = math.inf
    if upper is not None and lower is not None:
        port_mirror_error = math.dist(upper.position_um, (lower.position_um[0], -lower.position_um[1]))
        tangent_mirror_error = math.dist(upper.tangent, (lower.tangent[0], -lower.tangent[1]))
    maximum_error = max((*errors.values(), port_mirror_error, tangent_mirror_error), default=math.inf)
    return {
        "case_id": case.case_id,
        "branch_mirror_errors_um": errors,
        "port_mirror_error_um": port_mirror_error,
        "tangent_mirror_error": tangent_mirror_error,
        "maximum_mirror_error": maximum_error,
        "symmetry_geometry_accepted": maximum_error <= case.geometry.geometric_tolerance_um,
        "output_imbalance_tolerance": FIXED_GATES["symmetric_output_imbalance"],
    }


def _symmetry_metrics(multiport_metrics: dict[str, object]) -> dict[str, object]:
    multiport = dict(multiport_metrics)
    outputs = dict(multiport.get("splitting_ratio", {}))
    upper, lower = float(outputs.get("upper", 0.0)), float(outputs.get("lower", 0.0))
    imbalance = abs(upper - lower)
    return {
        "output_splitting_ratio": outputs,
        "absolute_normalized_output_imbalance": imbalance,
        "output_imbalance_accepted": imbalance <= FIXED_GATES["symmetric_output_imbalance"],
        "output_phase_difference_rad": multiport.get("output_phase_difference_rad"),
        "per_output_phase_differences_rad": multiport.get("phase_differences_rad", {}),
    }


def _existing_result(output: Path, case_id: str, resolution: int) -> dict[str, object] | None:
    """Reuse a manifest-backed completed grid without rerunning the solver."""
    for path in sorted((output / case_id).glob("*/result.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if int(record.get("resolution", -1)) == resolution:
            record["result_path"] = str(path.parent)
            return record
    return None


def _write_geometry_plot(output: Path, plotted: dict[str, list[tuple[str, Any]]]) -> None:
    figure, axes = plt.subplots(1, len(plotted), figsize=(5.0 * len(plotted), 4.5), squeeze=False)
    for axis, (case_id, lines) in zip(axes[0], plotted.items()):
        for name, line in lines:
            axis.plot(*zip(*line.points), linewidth=1.4, label=name)
        axis.set(title=case_id, xlabel="x (um)", ylabel="y (um)", aspect="equal")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=6)
    figure.tight_layout()
    figure.savefig(output / "geometry-audit.png", dpi=180)
    plt.close(figure)


def _write_summary_csv(output: Path, candidates: list[dict[str, object]]) -> None:
    rows: list[dict[str, object]] = []
    for candidate in candidates:
        for record in candidate.get("records", []):
            metrics = record["metrics"]
            rows.append({
                "case_id": candidate["case_id"], "classification": candidate["classification"],
                "resolution": record["resolution"], "total_transmission": metrics.get("total_transmission"),
                "r14_to_r18_drift": candidate.get("r14_to_r18_drift"),
                "field_decay_ratio": metrics.get("field_decay_ratio"), "mode_purity": metrics.get("mode_purity"),
                "mode_purity_usable": metrics.get("mode_purity_usable"),
                "signed_power_balance_residual": metrics.get("power_balance_residual"),
                "monitor_fluxes": json.dumps(metrics.get("output_fluxes", {}), sort_keys=True),
                "selected_output_modal_powers": json.dumps(metrics.get("selected_output_mode_powers", {}), sort_keys=True),
                "backward_output_modal_powers": json.dumps(metrics.get("incoming_output_mode_powers", {}), sort_keys=True),
                "s_parameters": json.dumps(record.get("s_parameters", {}), sort_keys=True),
                "split_ratio": json.dumps(record.get("split_ratio", {}), sort_keys=True),
                "imbalance": record.get("symmetry", {}).get("absolute_normalized_output_imbalance"),
                "phase_difference_rad": record.get("symmetry", {}).get("output_phase_difference_rad"),
                "result_path": record["result_path"],
            })
    if rows:
        with (output / "screening-summary.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def _write_campaign_manifest(output: Path) -> None:
    files = []
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != "campaign-manifest.json":
            files.append({"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (output / "campaign-manifest.json").write_text(json.dumps({"schema_version": 1, "files": files}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--case",
        action="append",
        choices=[path.stem for path in RETAINED_CASES],
        help="Run only the named retained candidate (repeatable); all original rejections remain audited.",
    )
    parser.add_argument(
        "--reuse-existing",
        action="store_true",
        help="Reuse only manifest-backed existing result bundles for selected grids; do not invoke Meep.",
    )
    arguments = parser.parse_args()
    output = arguments.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    execution = _execution_record()
    (output / "execution.json").write_text(json.dumps(execution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    versions = solver_versions()
    audits, plotted, audit_by_case = [], {}, {}
    for path in (*ORIGINAL_CASES, *RETAINED_CASES):
        case = load_case(path)
        audit, lines = _geometry_audit(case)
        if "symmetric-y" in case.case_id:
            audit["symmetric_y"] = _symmetric_y_audit(case)
        audits.append(audit)
        plotted[case.case_id] = lines
        audit_by_case[case.case_id] = audit
    (output / "geometry-audit.json").write_text(json.dumps(audits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_geometry_plot(output, plotted)
    candidates: list[dict[str, object]] = []
    for path in ORIGINAL_CASES:
        case = load_case(path)
        classification = "rejected_comparison_evidence" if "mmi" in case.case_id else "rejected_geometry_evidence"
        candidates.append({"case_id": case.case_id, "classification": classification, "reason": case.limitations[0], "geometry_audit": audit_by_case[case.case_id], "records": []})

    failed = False
    retained_cases = tuple(
        path for path in RETAINED_CASES
        if not arguments.case or path.stem in set(arguments.case)
    )
    for path in retained_cases:
        case = load_case(path)
        candidate: dict[str, object] = {"case_id": case.case_id, "geometry_audit": audit_by_case[case.case_id], "records": []}
        try:
            levels = []
            for resolution in case.solver.convergence_resolutions:
                run_case = case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
                captured_log = output / "captured-solver-output" / f"{case.case_id}-r{resolution}.log"
                existing = _existing_result(output, case.case_id, resolution) if arguments.reuse_existing else None
                if existing is None:
                    with _capture_solver_output(captured_log):
                        result = solve_device(run_case, resolution)
                    destination = publish_result(case=run_case, result=result, output_root=output, solver_versions=versions, solver_output_log=captured_log.read_text(encoding="utf-8"))
                    metrics = dict(result.metrics)
                    multiport_metrics = dict(result.multiport_metrics)
                    result_path = str(destination)
                    incident_power, reflected_power = result.incident_power, result.reflected_power
                    total_transmitted_power, desired_mode_power = result.total_transmitted_power, result.desired_mode_power
                    power_checks, s_parameters = dict(result.power_checks), dict(result.s_parameters)
                else:
                    metrics = dict(existing["metrics"])
                    multiport_metrics = dict(existing.get("multiport_metrics", {}))
                    result_path = str(existing["result_path"])
                    incident_power, reflected_power = existing["incident_power"], existing["reflected_power"]
                    total_transmitted_power, desired_mode_power = existing["total_transmitted_power"], existing["desired_mode_power"]
                    power_checks, s_parameters = dict(existing.get("power_checks", {})), dict(existing.get("s_parameters", {}))
                symmetry = _symmetry_metrics(multiport_metrics) if "symmetric-y" in case.case_id else {}
                candidate["records"].append({
                    "resolution": resolution, "result_path": result_path, "captured_solver_log": str(captured_log),
                    "incident_power": incident_power, "reflected_power": reflected_power,
                    "total_transmitted_power": total_transmitted_power, "desired_mode_power": desired_mode_power,
                    "metrics": metrics, "power_checks": power_checks,
                    "s_parameters": s_parameters, "split_ratio": multiport_metrics.get("splitting_ratio", {}),
                    "symmetry": symmetry,
                })
                levels.append({"resolution": resolution, "total_transmission": float(metrics["total_transmission"])})
            convergence = evaluate_convergence(levels=levels, maximum_drift=case.acceptance.max_resolution_transmission_drift)
            convergence_path = publish_convergence(case=case, levels=levels, report=convergence, output_root=output, solver_versions=versions)
            grids_ok = all(bool(record["metrics"]["accepted"]) for record in candidate["records"])
            symmetry_ok = all(bool(record["symmetry"].get("output_imbalance_accepted", True)) for record in candidate["records"])
            candidate.update(convergence=convergence.to_record(), convergence_path=str(convergence_path), r14_to_r18_drift=convergence.final_drift)
            if grids_ok and symmetry_ok and convergence.accepted:
                candidate.update(classification="converged_candidate_not_qualified", reason="fixed numerical screening gates passed; Task 4 sensitivity and independent-equivalence gates remain")
            else:
                candidate.update(classification="rejected_screening_evidence", reason="one or more fixed residual, transmission, drift, decay, purity, or symmetry gates failed")
        except Exception as error:
            candidate.update(classification="failed_screening_evidence", error=repr(error))
            failed = True
        candidates.append(candidate)
    summary = {"schema_version": 1, "execution": execution, "output_root": str(output), "solver_versions": versions, "fixed_gates": FIXED_GATES, "candidates": candidates, "qualification_statement": "Every WP-08 Task 3 outcome is screening evidence only. No case is qualified: Task 4 sensitivity, physically equivalent independent comparison, and the rejected straight baseline remain open."}
    (output / "run-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_summary_csv(output, candidates)
    _write_campaign_manifest(output)
    return 1 if failed or any(item["classification"] != "converged_candidate_not_qualified" for item in candidates if item["case_id"] in {load_case(path).case_id for path in retained_cases}) else 0


if __name__ == "__main__":
    raise SystemExit(main())
