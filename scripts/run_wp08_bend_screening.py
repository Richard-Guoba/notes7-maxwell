"""Run the fixed WP-08 bend convergence screens and publish reproducible evidence."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
import json
import math
import os
from pathlib import Path
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from experiments.maxwell_device.artifacts import producer_identity, publish_convergence, publish_result
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import path_port_lead_records, solve_device, solver_versions
from experiments.maxwell_device.metrics import evaluate_convergence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening"
)
ORIGINAL_CASES = (
    PROJECT_ROOT / "cases/device/wp08-circular-bend-screening.json",
    PROJECT_ROOT / "cases/device/wp08-euler-bend-screening.json",
    PROJECT_ROOT / "cases/device/wp08-sine-original-geometry-rejected.json",
)
RETAINED_CASES = (
    PROJECT_ROOT / "cases/device/wp08-circular-bend-screening.json",
    PROJECT_ROOT / "cases/device/wp08-euler-bend-screening.json",
    PROJECT_ROOT / "cases/device/wp08-smooth-s-bend-screening.json",
)


def _execution_record() -> dict[str, object]:
    """Record the exact Python invocation and environment needed to reproduce a run."""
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
    """Capture Python, native Meep, and MPI stdout/stderr for one solve."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        saved_stdout = os.dup(1)
        saved_stderr = os.dup(2)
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


def _minimum_radius(path: Any) -> float:
    if path.kind == "circular":
        return float(path.radius_um)
    if path.kind == "euler":
        maximum = max(abs(path.start_curvature_per_um), abs(path.end_curvature_per_um))
        return math.inf if maximum == 0.0 else 1.0 / maximum
    if path.kind == "sine":
        curvature = abs(path.amplitude_um) * (2.0 * math.pi * path.cycles / path.length_um) ** 2
        return math.inf if curvature == 0.0 else 1.0 / curvature
    if path.kind == "s_bend":
        return math.inf if path.offset_um == 0.0 else path.length_um**2 / (6.0 * abs(path.offset_um))
    return math.inf


def _audit_case(case: DeviceCase) -> tuple[dict[str, object], list[tuple[str, Any]]]:
    """Record exact path joins, endpoint tangents, radius, and inner-PML distances."""
    layout = build_path_layout(case, validate_ports=True)
    lines = [(path.name, _centerline(path)) for path in case.geometry.paths]
    joins = []
    tolerance = case.geometry.geometric_tolerance_um
    for (left_name, left), (right_name, right) in zip(lines, lines[1:]):
        distance = math.dist(left.end_point, right.start_point)
        dot = sum(a * b for a, b in zip(left.end_tangent, right.start_tangent))
        joins.append(
            {
                "from": left_name,
                "to": right_name,
                "position_error_um": distance,
                "tangent_dot": dot,
                "tangent_angle_deg": math.degrees(math.acos(max(-1.0, min(1.0, dot)))),
                "continuous": distance <= tolerance and dot >= 1.0 - tolerance,
            }
        )
    path_records = []
    for path, (_, line) in zip(case.geometry.paths, lines):
        radius = _minimum_radius(path)
        path_records.append(
            {
                "name": path.name,
                "kind": path.kind,
                "start_um": list(line.start_point),
                "end_um": list(line.end_point),
                "start_tangent": list(line.start_tangent),
                "end_tangent": list(line.end_tangent),
                "samples": path.samples,
                "minimum_radius_um": radius if math.isfinite(radius) else None,
                "declared_minimum_radius_um": path.minimum_radius_um,
            }
        )
    ports = []
    for port in layout.ports:
        normal = port.outward_tangent
        if abs(normal[0]) == 1.0:
            edge = normal[0] * 0.5 * layout.field_size[0]
            distance = abs(edge - port.position[0])
        else:
            edge = normal[1] * 0.5 * layout.field_size[1]
            distance = abs(edge - port.position[1])
        ports.append(
            {
                "name": port.name,
                "position_shifted_um": list(port.position),
                "outward_tangent": list(normal),
                "distance_to_inner_pml_um": distance,
            }
        )
    return (
        {
            "case_id": case.case_id,
            "cell_size_um": list(layout.cell_size),
            "field_size_um": list(layout.field_size),
            "coordinate_shift_um": list(layout.coordinate_shift),
            "paths": path_records,
            "joins": joins,
            "ports": ports,
            "added_port_leads": path_port_lead_records(case, layout),
            "geometry_accepted": all(join["continuous"] for join in joins),
        },
        lines,
    )


def _write_geometry_plot(output: Path, plotted: dict[str, list[tuple[str, Any]]]) -> None:
    from matplotlib.patches import Rectangle

    figure, axes = plt.subplots(1, len(plotted), figsize=(5.2 * len(plotted), 4.5), squeeze=False)
    for axis, (case_id, lines) in zip(axes[0], plotted.items()):
        case_path = next(path for path in (*ORIGINAL_CASES, *RETAINED_CASES) if path.stem == case_id)
        case = load_case(case_path)
        layout = build_path_layout(case)
        shift_x, shift_y = layout.coordinate_shift
        for name, line in lines:
            shifted = [(x + shift_x, y + shift_y) for x, y in line.points]
            axis.plot(*zip(*shifted), marker=".", markersize=2, label=name)
        for lead in path_port_lead_records(case, layout):
            center, size = lead["center"], lead["size"]
            axis.add_patch(Rectangle((center[0]-size[0]/2, center[1]-size[1]/2), size[0], size[1], alpha=.18, color="tab:green"))
        axis.set(title=case_id, xlabel="x (um)", ylabel="y (um)", aspect="equal")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=7)
    figure.tight_layout()
    figure.savefig(output / "geometry-audit.png", dpi=180)
    plt.close(figure)


def _write_summary_csv(output: Path, candidates: list[dict[str, object]]) -> None:
    rows: list[dict[str, object]] = []
    for candidate in candidates:
        for record in candidate.get("records", []):
            metrics = record["metrics"]
            rows.append(
                {
                    "case_id": candidate["case_id"],
                    "classification": candidate["classification"],
                    "resolution": record["resolution"],
                    "total_transmission": metrics.get("total_transmission"),
                    "r14_to_r18_drift": candidate.get("r14_to_r18_drift"),
                    "field_decay_ratio": metrics.get("field_decay_ratio"),
                    "mode_purity": metrics.get("mode_purity"),
                    "mode_purity_usable": metrics.get("mode_purity_usable"),
                    "signed_power_balance_residual": metrics.get("power_balance_residual"),
                    "positive_missing_power": metrics.get("unmonitored_power"),
                    "power_overshoot": metrics.get("power_overshoot"),
                    "backward_output_modal_powers": json.dumps(metrics.get("incoming_output_mode_powers", {}), sort_keys=True),
                    "monitor_fluxes": json.dumps(metrics.get("output_fluxes", {}), sort_keys=True),
                    "accepted_at_grid": metrics.get("accepted"),
                    "result_path": record["result_path"],
                }
            )
    if not rows:
        return
    with (output / "screening-summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    source_identity = producer_identity(require_clean=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    output = arguments.output
    output.mkdir(parents=True, exist_ok=True)
    execution = _execution_record()
    execution["source_identity"] = source_identity
    (output / "execution.json").write_text(
        json.dumps(execution, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    versions = solver_versions()
    audits: list[dict[str, object]] = []
    plotted: dict[str, list[tuple[str, Any]]] = {}
    by_case: dict[str, dict[str, object]] = {}
    for path in (*ORIGINAL_CASES, RETAINED_CASES[-1]):
        case = load_case(path)
        audit, lines = _audit_case(case)
        audits.append(audit)
        plotted[case.case_id] = lines
        by_case[case.case_id] = audit
    (output / "geometry-audit.json").write_text(json.dumps(audits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_geometry_plot(output, plotted)

    candidates: list[dict[str, object]] = [
        {
            "case_id": "wp08-sine-original-geometry-rejected",
            "classification": "rejected_geometry_evidence",
            "reason": "original sine endpoints are not tangent-continuous with horizontal leads",
            "geometry_audit": by_case["wp08-sine-original-geometry-rejected"],
            "records": [],
        }
    ]
    failed = False
    for path in RETAINED_CASES:
        case = load_case(path)
        audit = by_case[case.case_id]
        candidate: dict[str, object] = {
            "case_id": case.case_id,
            "geometry_audit": audit,
            "records": [],
        }
        if not audit["geometry_accepted"]:
            candidate.update(classification="rejected_geometry_evidence", reason="path-to-lead continuity audit failed")
            candidates.append(candidate)
            failed = True
            continue
        try:
            levels = []
            for resolution in case.solver.convergence_resolutions:
                run_case = case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
                captured_log = output / "captured-solver-output" / f"{case.case_id}-r{resolution}.log"
                with _capture_solver_output(captured_log):
                    result = solve_device(run_case, resolution)
                destination = publish_result(
                    case=run_case,
                    result=result,
                    output_root=output,
                    solver_versions=versions,
                    solver_output_log=captured_log.read_text(encoding="utf-8"),
                )
                metrics = dict(result.metrics)
                record = {
                    "resolution": resolution,
                    "result_path": str(destination),
                    "captured_solver_log": str(captured_log),
                    "metrics": metrics,
                    "power_checks": dict(result.power_checks),
                    "incident_power": result.incident_power,
                    "reflected_power": result.reflected_power,
                    "total_transmitted_power": result.total_transmitted_power,
                    "desired_mode_power": result.desired_mode_power,
                }
                candidate["records"].append(record)
                levels.append({"resolution": resolution, "total_transmission": float(metrics["total_transmission"])})
            convergence = evaluate_convergence(levels=levels, maximum_drift=case.acceptance.max_resolution_transmission_drift)
            convergence_path = publish_convergence(case=case, levels=levels, report=convergence, output_root=output, solver_versions=versions)
            all_grid_gates = all(bool(record["metrics"]["accepted"]) for record in candidate["records"])
            candidate.update(
                convergence=convergence.to_record(),
                convergence_path=str(convergence_path),
                r14_to_r18_drift=convergence.final_drift,
                classification=("accepted_screening_evidence_not_qualified" if all_grid_gates and convergence.accepted else "rejected_screening_evidence"),
                reason="all fixed gates passed; screening only" if all_grid_gates and convergence.accepted else "one or more fixed power, transmission, decay, purity, or drift gates failed",
            )
        except Exception as error:  # preserve failures in the machine-readable campaign record
            candidate.update(classification="failed_screening_evidence", error=repr(error))
            failed = True
        candidates.append(candidate)
    summary = {
        "schema_version": 1,
        "execution": execution,
        "output_root": str(output),
        "solver_versions": versions,
        "fixed_gates": {"absolute_power_balance_residual": 0.02, "transmission_maximum": 1.02, "r14_to_r18_transmission_drift": 0.02, "field_decay_ratio": 0.001, "minimum_mode_purity": 0.95, "mode_purity_range": [0.0, 1.0]},
        "candidates": candidates,
        "qualification_statement": "Every outcome is screening evidence only; no bend is qualified because the straight reference is rejected and PML/padding/port and independent physical-equivalence studies remain incomplete.",
    }
    (output / "run-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_summary_csv(output, candidates)
    return 1 if failed or any(candidate["classification"] != "accepted_screening_evidence_not_qualified" for candidate in candidates if candidate["case_id"] != "wp08-sine-original-geometry-rejected") else 0


if __name__ == "__main__":
    raise SystemExit(main())
