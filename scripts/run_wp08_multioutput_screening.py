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
import time
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from experiments.maxwell_device.artifacts import producer_identity, publish_convergence, publish_result, result_fingerprint
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import path_port_lead_records, solve_device, solver_versions
from experiments.maxwell_device.metrics import evaluate_convergence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2"
)
ORIGINAL_CASES = (
    PROJECT_ROOT / "cases/device/wp08-directional-coupler-original-geometry-rejected.json",
    PROJECT_ROOT / "cases/device/wp08-symmetric-y-original-geometry-rejected.json",
    PROJECT_ROOT / "cases/device/wp08-mmi-1x2-original-comparison-rejected.json",
)
RETAINED_CASES = (
    PROJECT_ROOT / "cases/device/wp08-directional-coupler-conventional-v2-candidate.json",
    PROJECT_ROOT / "cases/device/wp08-symmetric-y-candidate.json",
    PROJECT_ROOT / "cases/device/wp08-mmi-1x2-candidate.json",
)
SUPERSEDED_CASES = (
    PROJECT_ROOT / "cases/device/wp08-directional-coupler-finite-candidate.json",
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


def _start_execution(output: Path, source_identity: dict[str, object] | None = None) -> tuple[dict[str, object], Path]:
    record = _execution_record()
    record["source_identity"] = dict(source_identity or producer_identity())
    identity = json.dumps(record, sort_keys=True, separators=(",", ":"))
    execution_id = hashlib.sha256(f"{time.time_ns()}:{identity}".encode("utf-8")).hexdigest()[:20]
    record["execution_id"] = execution_id
    history = output / "execution-history"
    history.mkdir(parents=True, exist_ok=True)
    path = history / f"{execution_id}.json"
    record["execution_history_path"] = str(path)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record, path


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
    path_names = [path.name for path in case.geometry.paths]
    polygons = [
        {"name": name, "vertices_shifted_um": [list(point) for point in vertices]}
        for name, vertices in zip(
            [*path_names, *(polygon.name for polygon in case.geometry.polygons)],
            layout.polygon_vertices,
        )
    ]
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
                "monitor_span_um": max(case.source.transverse_span_um, port.width),
            }
            for port in layout.ports
        ],
        "added_port_leads": path_port_lead_records(case, layout),
        "canonical_geometry": layout.canonical_geometry,
        "plot_polygons": polygons,
        "path_count": len(case.geometry.paths),
        "polygon_count": len(case.geometry.polygons),
    }, lines


def _symmetric_y_audit(case: DeviceCase) -> dict[str, object]:
    layout = build_path_layout(case, validate_ports=True)
    by_name = {path.name: _centerline(path) for path in case.geometry.paths}
    specifications = {path.name: path for path in case.geometry.paths}
    pairs = tuple(
        (name, name.replace("upper", "lower", 1))
        for name in by_name
        if "upper" in name and name.replace("upper", "lower", 1) in by_name
    )
    errors: dict[str, float] = {}
    endpoint_tangent_angles: dict[str, dict[str, float]] = {}
    curvature_pairs: dict[str, dict[str, float | None]] = {}
    for upper, lower in pairs:
        upper_points = by_name[upper].points
        lower_points = by_name[lower].points
        if len(upper_points) != len(lower_points):
            errors[f"{upper}:{lower}"] = math.inf
            continue
        errors[f"{upper}:{lower}"] = max(
            math.dist(first, (second[0], -second[1]))
            for first, second in zip(upper_points, lower_points)
        )
        upper_line, lower_line = by_name[upper], by_name[lower]
        start_dot = sum(a * b for a, b in zip(upper_line.start_tangent, (lower_line.start_tangent[0], -lower_line.start_tangent[1])))
        end_dot = sum(a * b for a, b in zip(upper_line.end_tangent, (lower_line.end_tangent[0], -lower_line.end_tangent[1])))
        endpoint_tangent_angles[f"{upper}:{lower}"] = {
            "start_deg": math.degrees(math.acos(max(-1.0, min(1.0, start_dot)))),
            "end_deg": math.degrees(math.acos(max(-1.0, min(1.0, end_dot)))),
        }
        curvature_pairs[f"{upper}:{lower}"] = {
            "upper_minimum_radius_um": specifications[upper].minimum_radius_um,
            "lower_minimum_radius_um": specifications[lower].minimum_radius_um,
        }
    ports = {port.name: port for port in case.ports}
    upper, lower = ports.get("upper"), ports.get("lower")
    port_mirror_error = math.inf
    tangent_mirror_error = math.inf
    if upper is not None and lower is not None:
        port_mirror_error = math.dist(upper.position_um, (lower.position_um[0], -lower.position_um[1]))
        tangent_mirror_error = math.dist(upper.tangent, (lower.tangent[0], -lower.tangent[1]))
    input_port = next(port for port in layout.ports if port.kind.value == "input")
    source_position = (input_port.position[0] - 0.5, input_port.position[1])
    output_ports = [port for port in layout.ports if port.name in {"upper", "lower"}]
    monitor_equivalence_error = math.inf
    inner_pml_distance_error = math.inf
    if len(output_ports) == 2:
        first, second = output_ports
        monitor_equivalence_error = math.dist(first.position, (second.position[0], -second.position[1]))
        inner_pml_distance_error = abs(_port_distance_to_inner_pml(layout, first) - _port_distance_to_inner_pml(layout, second))
    branch_joins: dict[str, dict[str, float | None]] = {}
    for upper, lower in pairs:
        for name in (upper, lower):
            line = by_name[name]
            incoming = [candidate for candidate, candidate_line in by_name.items() if candidate != name and math.dist(candidate_line.end_point, line.start_point) <= case.geometry.geometric_tolerance_um]
            outgoing = [candidate for candidate, candidate_line in by_name.items() if candidate != name and math.dist(candidate_line.start_point, line.end_point) <= case.geometry.geometric_tolerance_um]
            branch_joins[name] = {
                "start_match_error_um": min((math.dist(by_name[item].end_point, line.start_point) for item in incoming), default=None),
                "end_match_error_um": min((math.dist(by_name[item].start_point, line.end_point) for item in outgoing), default=None),
            }
    maximum_error = max((*errors.values(), port_mirror_error, tangent_mirror_error, monitor_equivalence_error, inner_pml_distance_error, abs(source_position[1])), default=math.inf)
    return {
        "case_id": case.case_id,
        "branch_mirror_errors_um": errors,
        "transition_pairs": [list(pair) for pair in pairs if "transition" in pair[0]],
        "branch_pairs": [list(pair) for pair in pairs],
        "endpoint_tangent_mirror_angles_deg": endpoint_tangent_angles,
        "curvature_pairs": curvature_pairs,
        "branch_joins": branch_joins,
        "source_position_shifted_um": list(source_position),
        "source_on_center_error_um": abs(source_position[1]),
        "port_mirror_error_um": port_mirror_error,
        "tangent_mirror_error": tangent_mirror_error,
        "monitor_equivalence_error_um": monitor_equivalence_error,
        "inner_pml_distance_equivalence_error_um": inner_pml_distance_error,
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


def _forward_coupler_metrics(multiport_metrics: dict[str, object]) -> dict[str, object]:
    """Forward bar/cross selected-mode metrics, explicitly excluding passive_left."""
    selected: dict[str, dict[str, float]] = {}
    for record in multiport_metrics.get("mode_records", []):
        if record.get("direction") != "away_from_device" or record.get("channel") not in {"bar:1", "cross:1"}:
            continue
        selected[str(record["channel"]).split(":", 1)[0]] = dict(record.get("amplitude", {}))
    if set(selected) != {"bar", "cross"}:
        return {"available": False, "reason": "bar:1 and cross:1 forward mode records are required"}
    bar_power, cross_power = float(selected["bar"]["power"]), float(selected["cross"]["power"])
    total = bar_power + cross_power
    if total <= 0.0:
        return {"available": False, "reason": "bar/cross forward selected-mode power is zero"}
    phase = float(selected["bar"]["phase_rad"]) - float(selected["cross"]["phase_rad"])
    phase = (phase + math.pi) % (2.0 * math.pi) - math.pi
    return {
        "available": True,
        "named_forward_selected_mode_powers": {"bar": bar_power, "cross": cross_power},
        "named_forward_selected_mode_split_ratio": {"bar": bar_power / total, "cross": cross_power / total},
        "named_forward_normalized_imbalance": abs(bar_power - cross_power) / total,
        "named_forward_bar_minus_cross_phase_rad": phase,
        "excludes_port": "passive_left",
    }


def _result_fingerprint(case: DeviceCase, resolution: int, versions: dict[str, str], source_identity: dict[str, object] | None = None) -> str:
    return result_fingerprint(case=case, resolution=resolution, solver_versions=versions,
                              source_identity=source_identity or producer_identity(), study_id=None, parent_case=None)


def _existing_result(output: Path, case: DeviceCase, resolution: int, versions: dict[str, str]) -> dict[str, object] | None:
    """Reuse only complete, exact, manifest-verified evidence bundles."""
    expected_files = {
        "input.json", "result.json", "fields.npz", "permittivity.png",
        "field_ez_magnitude.png", "solver.log", "run-metadata.log",
    }
    for path in sorted((output / case.case_id).glob("*/result.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if int(record.get("resolution", -1)) != resolution:
            continue
        root = path.parent
        manifest_path, input_path = root / "manifest.json", root / "input.json"
        if not manifest_path.is_file():
            raise ValueError(f"manifest is missing for reusable evidence: {root}")
        if not input_path.is_file():
            raise ValueError(f"input is missing for reusable evidence: {root}")
        if json.loads(input_path.read_text(encoding="utf-8")) != case.canonical_record():
            raise ValueError(f"input does not match requested case: {root}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source = record.get("source_identity")
        if not isinstance(source, dict) or source.get("git_clean") is not True:
            raise ValueError(f"source identity is missing or unverified: {root}")
        if manifest.get("source_identity") != source or manifest.get("fingerprint") != _result_fingerprint(case, resolution, versions, source):
            raise ValueError(f"fingerprint does not match requested case and solver: {root}")
        files = manifest.get("files")
        if not isinstance(files, list):
            raise ValueError(f"manifest files are missing: {root}")
        names = [item.get("path") for item in files if isinstance(item, dict)]
        if len(names) != len(files) or len(set(names)) != len(names) or not expected_files.issubset(set(names)):
            raise ValueError(f"manifest lacks expected entries: {root}")
        for item in files:
            artifact = root / item["path"]
            if not artifact.is_file() or artifact.stat().st_size != item.get("bytes") or hashlib.sha256(artifact.read_bytes()).hexdigest() != item.get("sha256"):
                raise ValueError(f"manifest hash mismatch: {artifact}")
        result_execution = dict(record.get("execution", {}))
        manifest_execution = dict(manifest.get("execution", {}))
        execution_id = result_execution.get("execution_id")
        if record.get("case_id") != case.case_id or not execution_id:
            raise ValueError(f"result lacks matching execution provenance: {root}")
        if manifest_execution.get("execution_id") != execution_id:
            raise ValueError(f"execution ID mismatch between result and manifest: {root}")
        metadata = dict(
            line.split("=", 1)
            for line in (root / "run-metadata.log").read_text(encoding="utf-8").splitlines()
            if "=" in line
        )
        if metadata.get("execution_id") != execution_id:
            raise ValueError(f"execution ID mismatch between result and run metadata: {root}")
        history_path = output / "execution-history" / f"{execution_id}.json"
        if not history_path.is_file():
            raise ValueError(f"execution history is missing: {history_path}")
        history_execution = json.loads(history_path.read_text(encoding="utf-8"))
        if history_execution.get("execution_id") != execution_id:
            raise ValueError(f"execution ID mismatch with immutable history: {history_path}")
        record["result_path"] = str(root)
        record["producer_execution"] = result_execution
        record["producer_execution_history_path"] = str(history_path)
        record["producer_solver_log_path"] = str(root / "solver.log")
        record["producer_run_metadata_log_path"] = str(root / "run-metadata.log")
        return record
    return None


def _write_geometry_plot(output: Path, execution_id: str, plotted: dict[str, dict[str, object]]) -> Path:
    from matplotlib.patches import Polygon, Rectangle

    figure, axes = plt.subplots(1, len(plotted), figsize=(5.0 * len(plotted), 4.5), squeeze=False)
    for axis, (case_id, audit) in zip(axes[0], plotted.items()):
        cell_x, cell_y = audit["cell_size_um"]
        field_x, field_y = audit["field_size_um"]
        axis.add_patch(Rectangle((-0.5 * cell_x, -0.5 * cell_y), cell_x, cell_y, fill=False, linestyle="--", color="black", linewidth=0.8, label="outer PML edge"))
        axis.add_patch(Rectangle((-0.5 * field_x, -0.5 * field_y), field_x, field_y, fill=False, linestyle=":", color="black", linewidth=0.9, label="inner PML edge"))
        for item in audit["plot_polygons"]:
            axis.add_patch(Polygon(item["vertices_shifted_um"], closed=True, alpha=0.28, linewidth=0.7, label=item["name"]))
        for lead in audit["added_port_leads"]:
            center, size = lead["center"], lead["size"]
            axis.add_patch(Rectangle((center[0] - size[0] / 2, center[1] - size[1] / 2), size[0], size[1], alpha=0.18, color="tab:green"))
        for port in audit["ports"]:
            x, y = port["position_shifted_um"]
            nx, ny = port["outward_tangent"]
            span = port["monitor_span_um"]
            dx, dy = -ny * 0.5 * span, nx * 0.5 * span
            axis.plot((x - dx, x + dx), (y - dy, y + dy), color="red", linewidth=1.2)
            axis.arrow(x, y, 0.35 * nx, 0.35 * ny, width=0.015, color="red", length_includes_head=True)
            axis.text(x, y, port["name"], fontsize=6, color="darkred")
        axis.set(title=case_id, xlabel="x (um)", ylabel="y (um)", aspect="equal")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=5, loc="best")
    figure.tight_layout()
    path = output / f"geometry-audit-{execution_id}.png"
    figure.savefig(path, dpi=180)
    plt.close(figure)
    return path


def _write_summary_csv(output: Path, execution_id: str, candidates: list[dict[str, object]]) -> Path | None:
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
                "all_output_modal_split_ratio": json.dumps(record.get("modal_output_metrics", {}).get("splitting_ratio", {}), sort_keys=True),
                "all_output_modal_imbalance": record.get("modal_output_metrics", {}).get("imbalance"),
                "all_output_modal_phase_difference_rad": record.get("modal_output_metrics", {}).get("output_phase_difference_rad"),
                "forward_bar_cross_selected_mode_split_ratio": json.dumps(record.get("forward_coupler_metrics", {}).get("named_forward_selected_mode_split_ratio", {}), sort_keys=True),
                "forward_bar_cross_normalized_imbalance": record.get("forward_coupler_metrics", {}).get("named_forward_normalized_imbalance"),
                "forward_bar_minus_cross_phase_rad": record.get("forward_coupler_metrics", {}).get("named_forward_bar_minus_cross_phase_rad"),
                "active_input_reflected_flux_power": metrics.get("active_input_reflected_flux_power"),
                "outgoing_left_fluxes": json.dumps(metrics.get("outgoing_left_fluxes", {}), sort_keys=True),
                "result_path": record["result_path"],
            })
    if rows:
        path = output / f"screening-summary-{execution_id}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return path
    return None


def _write_campaign_manifest(output: Path, execution_id: str) -> Path:
    files = []
    for path in sorted(output.rglob("*")):
        if path.is_file() and path.name != f"campaign-manifest-{execution_id}.json":
            files.append({"path": str(path.relative_to(output)), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest = output / f"campaign-manifest-{execution_id}.json"
    manifest.write_text(json.dumps({"schema_version": 1, "execution_id": execution_id, "files": files}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    source_identity = producer_identity(require_clean=True)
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
    execution, execution_path = _start_execution(output, source_identity)
    versions = solver_versions()
    audits, plotted, audit_by_case = [], {}, {}
    for path in (*ORIGINAL_CASES, *SUPERSEDED_CASES, *RETAINED_CASES):
        case = load_case(path)
        audit, lines = _geometry_audit(case)
        if "symmetric-y" in case.case_id:
            audit["symmetric_y"] = _symmetric_y_audit(case)
        audits.append(audit)
        plotted[case.case_id] = audit
        audit_by_case[case.case_id] = audit
    geometry_audit_path = output / f"geometry-audit-{execution['execution_id']}.json"
    geometry_audit_path.write_text(json.dumps(audits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    geometry_plot_path = _write_geometry_plot(output, str(execution["execution_id"]), plotted)
    candidates: list[dict[str, object]] = []
    for path in ORIGINAL_CASES:
        case = load_case(path)
        classification = "rejected_comparison_evidence" if "mmi" in case.case_id else "rejected_geometry_evidence"
        candidates.append({"case_id": case.case_id, "classification": classification, "reason": case.limitations[0], "geometry_audit": audit_by_case[case.case_id], "records": []})
    for path in SUPERSEDED_CASES:
        case = load_case(path)
        candidates.append({"case_id": case.case_id, "classification": "superseded_geometry_evidence", "reason": "superseded by conventional v2 because the passive guide lacked a left access port", "geometry_audit": audit_by_case[case.case_id], "records": []})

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
                captured_log = output / "captured-solver-output" / str(execution["execution_id"]) / f"{case.case_id}-r{resolution}.log"
                existing = _existing_result(output, run_case, resolution, versions) if arguments.reuse_existing else None
                if existing is None:
                    with _capture_solver_output(captured_log):
                        result = solve_device(run_case, resolution)
                    destination = publish_result(case=run_case, result=result, output_root=output, solver_versions=versions, solver_output_log=captured_log.read_text(encoding="utf-8"), execution_metadata=execution)
                    existing = _existing_result(output, run_case, resolution, versions)
                    if existing is None:
                        raise RuntimeError(f"published result cannot be revalidated: {destination}")
                metrics = dict(existing["metrics"])
                multiport_metrics = dict(existing.get("multiport_metrics", {}))
                result_path = str(existing["result_path"])
                incident_power, reflected_power = existing["incident_power"], existing["reflected_power"]
                total_transmitted_power, desired_mode_power = existing["total_transmitted_power"], existing["desired_mode_power"]
                power_checks, s_parameters = dict(existing.get("power_checks", {})), dict(existing.get("s_parameters", {}))
                result_execution = dict(existing["producer_execution"])
                symmetry = _symmetry_metrics(multiport_metrics) if "symmetric-y" in case.case_id else {}
                modal_output_metrics = {
                    "splitting_ratio": multiport_metrics.get("splitting_ratio", {}),
                    "imbalance": multiport_metrics.get("imbalance"),
                    "output_phase_difference_rad": multiport_metrics.get("output_phase_difference_rad"),
                }
                candidate["records"].append({
                    "resolution": resolution, "result_path": result_path, "captured_solver_log": existing["producer_solver_log_path"],
                    "incident_power": incident_power, "reflected_power": reflected_power,
                    "total_transmitted_power": total_transmitted_power, "desired_mode_power": desired_mode_power,
                    "metrics": metrics, "power_checks": power_checks,
                    "s_parameters": s_parameters, "modal_output_metrics": modal_output_metrics,
                    "result_execution": result_execution,
                    "producer_execution_history_path": existing["producer_execution_history_path"],
                    "producer_solver_log_path": existing["producer_solver_log_path"],
                    "producer_run_metadata_log_path": existing["producer_run_metadata_log_path"],
                    "deduplicated_existing_bundle": result_execution.get("execution_id") != execution.get("execution_id"),
                    "solver_attempt_log_path": str(captured_log) if captured_log.is_file() else None,
                    "forward_coupler_metrics": _forward_coupler_metrics(multiport_metrics) if "directional-coupler" in case.case_id else {},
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
    summary = {"schema_version": 2, "execution": execution, "execution_record_path": str(execution_path), "output_root": str(output), "solver_versions": versions, "fixed_gates": FIXED_GATES, "geometry_audit_path": str(geometry_audit_path), "geometry_plot_path": str(geometry_plot_path), "candidates": candidates, "qualification_statement": "Every WP-08 Task 3 outcome is screening evidence only. No case is qualified: Task 4 sensitivity, physically equivalent independent comparison, and the rejected straight baseline remain open."}
    summary_path = output / f"run-summary-{execution['execution_id']}.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    csv_path = _write_summary_csv(output, str(execution["execution_id"]), candidates)
    campaign_manifest_path = _write_campaign_manifest(output, str(execution["execution_id"]))
    return 1 if failed or any(item["classification"] != "converged_candidate_not_qualified" for item in candidates if item["case_id"] in {load_case(path).case_id for path in retained_cases}) else 0


if __name__ == "__main__":
    raise SystemExit(main())
