"""Run the staged, source-pinned WP-08B two-dimensional qualification campaign."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from experiments.maxwell_device.artifacts import (
    producer_identity,
    publish_result,
    result_fingerprint,
    validate_source_identity,
)
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.geometry_paths import _curvature_samples
from experiments.maxwell_device.meep_backend import solve_device, solver_versions
from experiments.maxwell_device.qualification import (
    convergence_parent_record,
    qualification_failures,
    validate_convergence_lineage,
    validate_sensitivity_variant,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08b-requalification"
)
CANDIDATE_CASES = {
    "wp08b-smooth-s-bend": PROJECT_ROOT / "cases/device/wp08b-smooth-s-bend.json",
    "wp08b-symmetric-y": PROJECT_ROOT / "cases/device/wp08b-symmetric-y.json",
    "wp08b-euler-fallback": PROJECT_ROOT / "cases/device/wp08b-euler-fallback.json",
}
RADIUS_TOLERANCE_UM = 1e-6


def _path(case: DeviceCase, name: str) -> Any:
    return next(path for path in case.geometry.paths if path.name == name)


def sampled_curvature_audit(case: DeviceCase) -> dict[str, object]:
    """Audit the S-bend's actual discrete centerline curvature, not its label."""
    path = _path(case, "smooth_s_bend")
    samples = _curvature_samples(_centerline(path).points)
    if not samples:
        raise ValueError("sampled S-bend curvature is unavailable")
    minimum_radius = min(radius for _, radius in samples)
    maximum_curvature = max(1.0 / radius for _, radius in samples)
    declared = float(path.minimum_radius_um)
    line = _centerline(path)
    input_line = _centerline(_path(case, "input_lead"))
    output_line = _centerline(_path(case, "output_lead"))
    continuity_error = max(
        math.dist(input_line.end_point, line.start_point),
        math.dist(line.end_point, output_line.start_point),
    )
    input_tangent_error = math.dist(input_line.end_tangent, line.start_tangent)
    output_tangent_error = math.dist(line.end_tangent, output_line.start_tangent)
    ports_accepted = {
        port.name: (port.role, port.direction, port.mode_band.first, port.mode_band.last)
        for port in case.ports
    } == {
        "in": ("active_input", "toward_device", 1, 1),
        "out": ("forward_output", "away_from_device", 1, 1),
    }
    accepted = (
        minimum_radius + RADIUS_TOLERANCE_UM >= declared
        and continuity_error <= case.geometry.geometric_tolerance_um
        and line.start_tangent == (1.0, 0.0)
        and line.end_tangent == (1.0, 0.0)
        and input_tangent_error <= 1e-12
        and output_tangent_error <= 1e-12
        and case.boundaries.cell_size_um == (30.0, 8.0)
        and ports_accepted
    )
    return {
        "case_id": case.case_id,
        "path_name": path.name,
        "sample_count": path.samples,
        "curvature_sample_count": len(samples),
        "maximum_sampled_curvature_per_um": maximum_curvature,
        "sampled_minimum_radius_um": minimum_radius,
        "declared_minimum_radius_um": declared,
        "radius_tolerance_um": RADIUS_TOLERANCE_UM,
        "lead_curve_continuity_error_um": continuity_error,
        "input_tangent_error": input_tangent_error,
        "output_tangent_error": output_tangent_error,
        "port_roles_directions_modes_accepted": ports_accepted,
        "fixed_cell_accepted": case.boundaries.cell_size_um == (30.0, 8.0),
        "accepted": accepted,
    }


def connected_y_audit(case: DeviceCase) -> dict[str, object]:
    """Prove the explicit throat touches both smooth mirrored branch polygons."""
    input_path = _path(case, "input_lead")
    upper_path = _path(case, "upper_branch")
    lower_path = _path(case, "lower_branch")
    throat = next(
        polygon for polygon in case.geometry.polygons if polygon.name == "connected_throat"
    )
    vertices = tuple(throat.vertices)
    throat_x_min = min(point[0] for point in vertices)
    throat_x_max = max(point[0] for point in vertices)
    throat_exit = sorted(point[1] for point in vertices if point[0] == throat_x_max)
    input_overlap = float(input_path.end[0]) - throat_x_min
    upper_start = _centerline(upper_path).start_point
    lower_start = _centerline(lower_path).start_point
    upper_line = _centerline(upper_path)
    lower_line = _centerline(lower_path)
    mirror_error = max(
        math.dist(upper, (lower[0], -lower[1]))
        for upper, lower in zip(upper_line.points, lower_line.points)
    )
    half_width = 0.5 * float(upper_path.width_um)
    branch_edges = sorted(
        (
            lower_start[1] - half_width,
            lower_start[1] + half_width,
            upper_start[1] - half_width,
            upper_start[1] + half_width,
        )
    )
    boundary_error = max(
        abs(branch_edges[0] - throat_exit[0]),
        abs(branch_edges[-1] - throat_exit[-1]),
        abs(branch_edges[1] - branch_edges[2]),
        abs(upper_start[0] - throat_x_max),
        abs(lower_start[0] - throat_x_max),
    )
    layout = build_path_layout(case, validate_ports=True)
    output_normals = {
        port.name: list(port.outward_tangent)
        for port in layout.ports
        if port.name in {"upper", "lower"}
    }
    tolerance = case.geometry.geometric_tolerance_um
    upper_lead = _centerline(_path(case, "upper_lead"))
    lower_lead = _centerline(_path(case, "lower_lead"))
    output_continuity_error = max(
        math.dist(upper_line.end_point, upper_lead.start_point),
        math.dist(lower_line.end_point, lower_lead.start_point),
    )
    output_tangents_accepted = (
        upper_line.end_tangent == upper_lead.start_tangent == (1.0, 0.0)
        and lower_line.end_tangent == lower_lead.start_tangent == (1.0, 0.0)
    )
    ports_accepted = {
        port.name: (port.role, port.direction, port.mode_band.first, port.mode_band.last)
        for port in case.ports
    } == {
        "in": ("active_input", "toward_device", 1, 1),
        "upper": ("forward_output", "away_from_device", 1, 1),
        "lower": ("forward_output", "away_from_device", 1, 1),
    }
    fixed_cell_accepted = case.boundaries.cell_size_um == (44.0, 12.0)
    connected = (
        input_overlap > 0.0
        and boundary_error <= tolerance
        and mirror_error <= tolerance
        and output_normals == {"upper": [1.0, 0.0], "lower": [1.0, 0.0]}
        and output_continuity_error <= tolerance
        and output_tangents_accepted
        and ports_accepted
        and fixed_cell_accepted
    )
    return {
        "case_id": case.case_id,
        "input_throat_overlap_um": input_overlap,
        "throat_exit_x_um": throat_x_max,
        "throat_exit_y_um": throat_exit,
        "branch_start_centers_um": {
            "upper_branch": list(upper_start),
            "lower_branch": list(lower_start),
        },
        "throat_branch_boundary_error_um": boundary_error,
        "maximum_branch_mirror_error_um": mirror_error,
        "output_outward_tangents": output_normals,
        "branch_output_lead_continuity_error_um": output_continuity_error,
        "branch_output_tangents_accepted": output_tangents_accepted,
        "port_roles_directions_modes_accepted": ports_accepted,
        "fixed_cell_accepted": fixed_cell_accepted,
        "geometric_tolerance_um": tolerance,
        "connected": connected,
    }


def euler_audit(case: DeviceCase) -> dict[str, object]:
    """Audit the exact linear-curvature fallback and cell/grid alignment."""
    path = _path(case, "euler")
    line = _centerline(path)
    curvature_samples = _curvature_samples(line.points)
    minimum_sampled_radius = min(radius for _, radius in curvature_samples)
    integrated_angle = path.length_um * (
        path.start_curvature_per_um + path.end_curvature_per_um
    ) / 2.0
    terminal_radius = 1.0 / abs(path.end_curvature_per_um)
    input_line = _centerline(_path(case, "input_lead"))
    output_line = _centerline(_path(case, "output_lead"))
    continuity_error = max(
        math.dist(input_line.end_point, line.start_point),
        math.dist(line.end_point, output_line.start_point),
    )
    input_tangent_error = math.dist(input_line.end_tangent, line.start_tangent)
    output_tangent_error = math.dist(line.end_tangent, output_line.start_tangent)
    ports_accepted = {
        port.name: (port.role, port.direction, port.mode_band.first, port.mode_band.last)
        for port in case.ports
    } == {
        "in": ("active_input", "toward_device", 1, 1),
        "out": ("forward_output", "away_from_device", 1, 1),
    }
    cell = tuple(float(value) for value in case.boundaries.cell_size_um or ())
    products: dict[str, list[int]] = {}
    aligned = True
    for resolution in case.solver.convergence_resolutions:
        raw = [dimension * resolution for dimension in cell]
        aligned = aligned and all(abs(value - round(value)) <= 1e-12 for value in raw)
        products[str(resolution)] = [round(value) for value in raw]
    accepted = (
        abs(path.length_um - 5.0 * math.pi) <= 1e-12
        and abs(path.start_curvature_per_um) <= 1e-15
        and abs(path.end_curvature_per_um - 0.2) <= 1e-15
        and abs(terminal_radius - 5.0) <= 1e-12
        and abs(integrated_angle - 0.5 * math.pi) <= 1e-12
        and minimum_sampled_radius + RADIUS_TOLERANCE_UM >= 5.0
        and aligned
        and cell == (26.5, 21.0)
        and continuity_error <= case.geometry.geometric_tolerance_um
        and input_tangent_error <= 1e-12
        and output_tangent_error <= 1e-12
        and ports_accepted
    )
    return {
        "case_id": case.case_id,
        "length_um": path.length_um,
        "start_curvature_per_um": path.start_curvature_per_um,
        "terminal_curvature_per_um": path.end_curvature_per_um,
        "terminal_radius_um": terminal_radius,
        "integrated_terminal_angle_rad": integrated_angle,
        "sampled_minimum_radius_um": minimum_sampled_radius,
        "sampled_endpoint_um": list(line.end_point),
        "sampled_terminal_tangent": list(line.end_tangent),
        "cell_size_um": list(cell),
        "cell_grid_products": products,
        "cell_aligned_at_all_resolutions": aligned,
        "lead_curve_continuity_error_um": continuity_error,
        "input_tangent_error": input_tangent_error,
        "terminal_output_tangent_error": output_tangent_error,
        "port_roles_directions_modes_accepted": ports_accepted,
        "accepted": accepted,
    }


def load_candidates() -> dict[str, DeviceCase]:
    return {case_id: load_case(path) for case_id, path in CANDIDATE_CASES.items()}


def _geometry_audit(case: DeviceCase) -> dict[str, object]:
    if case.case_id == "wp08b-smooth-s-bend":
        return sampled_curvature_audit(case)
    if case.case_id == "wp08b-symmetric-y":
        return connected_y_audit(case)
    if case.case_id == "wp08b-euler-fallback":
        return euler_audit(case)
    raise ValueError(f"unsupported WP-08B case: {case.case_id}")


def _record_failures(
    record: Mapping[str, object], *, case: DeviceCase, drift: float | None = None
) -> tuple[str, ...]:
    metrics = dict(record.get("metrics", {}))
    purities = metrics.get("output_mode_purities")
    usability = metrics.get("output_mode_purity_usable")
    failures = list(qualification_failures(
        metrics,
        per_output_purities=(dict(purities) if isinstance(purities, Mapping) else None),
        per_output_usability=(dict(usability) if isinstance(usability, Mapping) else None),
        imbalance=(
            float(record["imbalance"])
            if record.get("imbalance") is not None
            else None
        ),
        drift=drift,
    ))
    expected_outputs = {
        port.name for port in case.ports if port.role == "forward_output"
    }
    if (
        not isinstance(purities, Mapping)
        or not isinstance(usability, Mapping)
        or set(purities) != expected_outputs
        or set(usability) != expected_outputs
    ):
        failures.append("Y output evidence is missing or does not match configured outputs" if case.case_id == "wp08b-symmetric-y" else "output purity evidence is missing or incomplete")
    if case.case_id == "wp08b-symmetric-y" and record.get("imbalance") is None:
        failures.append("Y output evidence is missing a finite imbalance")
    return tuple(failures)


def run_screening(
    case: DeviceCase,
    source_identity: Mapping[str, object],
    runner: Callable[[DeviceCase], dict[str, object]],
) -> dict[str, object]:
    """Run exactly R10/R14/R18 after identity and geometry preflight."""
    geometry_audit = _geometry_audit(case)
    geometry_accepted = bool(
        geometry_audit.get("accepted", geometry_audit.get("connected", False))
    )
    levels = [
        case.model_copy(
            update={"solver": case.solver.model_copy(update={"resolution": resolution})}
        )
        for resolution in (10, 14, 18)
    ]
    lineage = validate_convergence_lineage(levels, source_identity)
    if not geometry_accepted:
        return {
            "case_id": case.case_id,
            "geometry_audit": geometry_audit,
            "convergence_identity": lineage,
            "records": [],
            "failures": ["geometry preflight failed"],
            "eligible_for_sensitivity": False,
            "classification": "rejected_geometry",
        }
    records = [runner(level) for level in levels]
    if [int(record["resolution"]) for record in records] != [10, 14, 18]:
        raise ValueError("screening runner did not return exact R10/R14/R18 records")
    transmissions = [float(dict(record["metrics"])["total_transmission"]) for record in records]
    drift = abs(transmissions[-1] - transmissions[-2])
    failures: list[str] = []
    for index, record in enumerate(records):
        for failure in _record_failures(record, case=case, drift=drift if index == 2 else None):
            tagged = f"R{record['resolution']}: {failure}"
            if tagged not in failures:
                failures.append(tagged)
        if dict(record["metrics"]).get("accepted") is not True:
            failures.append(f"R{record['resolution']}: backend acceptance is false")
    eligible = not failures
    return {
        "schema_version": 1,
        "case_id": case.case_id,
        "geometry_audit": geometry_audit,
        "convergence_identity": lineage,
        "records": records,
        "r14_to_r18_transmission_drift": drift,
        "failures": failures,
        "eligible_for_sensitivity": eligible,
        "classification": (
            "accepted_convergence_pending_sensitivity"
            if eligible
            else "rejected_screening"
        ),
    }


def _sensitivity_variants(parent: DeviceCase) -> list[tuple[str, str, DeviceCase]]:
    cell = parent.boundaries.cell_size_um
    if cell is None:
        raise ValueError("WP-08B sensitivity requires an explicit parent cell")

    def boundary_variant(
        factor: str, value: float
    ) -> DeviceCase:
        field = "pml_um" if factor == "pml" else "padding_um"
        baseline = float(getattr(parent.boundaries, field))
        delta = value - baseline
        boundaries = parent.boundaries.model_copy(
            update={field: value, "cell_size_um": (cell[0] + 2 * delta, cell[1] + 2 * delta)}
        )
        return DeviceCase.model_validate(
            parent.model_copy(update={"boundaries": boundaries}).model_dump()
        )

    def port_variant(displacement: float) -> DeviceCase:
        offsets = {port.name: displacement for port in parent.ports}
        solver = parent.solver.model_copy(
            update={"monitor_displacements_um": offsets}
        )
        return DeviceCase.model_validate(
            parent.model_copy(update={"solver": solver}).model_dump()
        )

    return [
        ("pml_low", "pml", boundary_variant("pml", 0.75)),
        ("pml_high", "pml", boundary_variant("pml", 1.25)),
        ("padding_low", "padding", boundary_variant("padding", 1.25)),
        ("padding_high", "padding", boundary_variant("padding", 1.75)),
        ("ports_toward_0.25um", "port", port_variant(0.25)),
        ("ports_away_0.25um", "port", port_variant(-0.25)),
    ]


def _sensitivity_deltas(
    baseline: Mapping[str, object], variant: Mapping[str, object]
) -> dict[str, float]:
    base_metrics = dict(baseline["metrics"])
    variant_metrics = dict(variant["metrics"])
    deltas = {
        name: abs(float(variant_metrics[name]) - float(base_metrics[name]))
        for name in ("total_transmission", "power_balance_residual", "mode_purity")
    }
    base_purities = dict(base_metrics.get("output_mode_purities", {}))
    variant_purities = dict(variant_metrics.get("output_mode_purities", {}))
    for name in sorted(set(base_purities) & set(variant_purities)):
        deltas[f"output_mode_purity.{name}"] = abs(
            float(variant_purities[name]) - float(base_purities[name])
        )
    if baseline.get("imbalance") is not None and variant.get("imbalance") is not None:
        deltas["imbalance"] = abs(
            float(variant["imbalance"]) - float(baseline["imbalance"])
        )
    return deltas


def run_sensitivity(
    case: DeviceCase,
    screening: Mapping[str, object],
    source_identity: Mapping[str, object],
    runner: Callable[[DeviceCase], dict[str, object]],
) -> dict[str, object]:
    """Run six OFAT variants only for a fully accepted R18 parent."""
    if screening.get("eligible_for_sensitivity") is not True:
        return {
            "case_id": case.case_id,
            "classification": "not_run_parent_rejected",
            "records": [],
            "parent_failures": list(screening.get("failures", [])),
        }
    expected_lineage = validate_convergence_lineage(
        [
            case.model_copy(
                update={"solver": case.solver.model_copy(update={"resolution": resolution})}
            )
            for resolution in (10, 14, 18)
        ],
        source_identity,
    )
    if screening.get("convergence_identity") != expected_lineage:
        return {
            "case_id": case.case_id,
            "classification": "not_run_parent_identity_mismatch",
            "records": [],
            "parent_failures": ["screening lineage does not match current case and source"],
        }
    parent = case.model_copy(
        update={"solver": case.solver.model_copy(update={"resolution": 18})}
    )
    baseline = dict(list(screening["records"])[-1])
    records = []
    campaign_failures: list[str] = []
    for condition, factor, variant in _sensitivity_variants(parent):
        lineage = validate_sensitivity_variant(
            parent, variant, factor, source_identity
        )
        result = runner(variant)
        absolute_failures = list(_record_failures(result, case=variant))
        if dict(result.get("metrics", {})).get("accepted") is not True:
            absolute_failures.append("backend acceptance is false")
        deltas = _sensitivity_deltas(baseline, result)
        delta_failures = [
            f"sensitivity delta {name} exceeds 0.02"
            for name, value in deltas.items()
            if value > 0.02
        ]
        failures = [*absolute_failures, *delta_failures]
        campaign_failures.extend(f"{condition}: {failure}" for failure in failures)
        records.append(
            {
                "condition": condition,
                "factor": factor,
                "lineage": lineage,
                "result": result,
                "comparison": {"deltas": deltas, "failures": failures, "accepted": not failures},
            }
        )
    return {
        "schema_version": 1,
        "case_id": case.case_id,
        "physical_parent_fingerprint": screening["convergence_identity"]["parent_fingerprint"],
        "r18_parent_run_fingerprint": screening["convergence_identity"]["runs"][-1]["run_fingerprint"],
        "records": records,
        "failures": campaign_failures,
        "classification": "qualified" if not campaign_failures else "rejected_sensitivity",
    }


def required_bend_cases(s_bend_outcome: Mapping[str, object]) -> list[str]:
    """Make Euler mandatory whenever the preferred S-bend cannot advance."""
    return [] if s_bend_outcome.get("eligible_for_sensitivity") is True else [
        "wp08b-euler-fallback"
    ]


def _write_json(path: Path, record: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _execution(
    output: Path, stage: str, source_identity: Mapping[str, object]
) -> dict[str, object]:
    created_ns = time.time_ns()
    identity = {
        "stage": stage,
        "created_ns": created_ns,
        "interpreter": str(Path(sys.executable).resolve()),
        "cwd": str(Path.cwd().resolve()),
        "argv": list(sys.argv),
        "source_identity": dict(source_identity),
    }
    execution_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode("utf-8")
    ).hexdigest()[:20]
    identity["execution_id"] = execution_id
    path = output / "execution-history" / f"{execution_id}.json"
    identity["execution_history_path"] = str(path)
    _write_json(path, identity)
    return identity


@contextmanager
def _capture_solver_output(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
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


def _manifest_tree(root: Path, *, metadata: Mapping[str, object]) -> Path:
    files = []
    manifest_path = root / "campaign-manifest.json"
    for path in sorted(root.rglob("*")):
        if path.is_file() and path != manifest_path:
            files.append(
                {
                    "path": str(path.relative_to(root)),
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    _write_json(
        manifest_path,
        {"schema_version": 1, **dict(metadata), "files": files},
    )
    return manifest_path


def _verify_hashed_manifest(root: Path, manifest_name: str) -> int:
    """Verify every file named by one immutable result/campaign manifest."""
    manifest_path = root / manifest_name
    if not manifest_path.is_file():
        raise ValueError(f"manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files")
    if not isinstance(files, list):
        raise ValueError(f"manifest entries are missing: {manifest_path}")
    for item in files:
        path = root / str(item.get("path"))
        if (
            not path.is_file()
            or path.stat().st_size != item.get("bytes")
            or hashlib.sha256(path.read_bytes()).hexdigest() != item.get("sha256")
        ):
            raise ValueError(f"manifest hash mismatch: {path}")
    return len(files)


def _validate_bundle(
    root: Path,
    case: DeviceCase,
    versions: Mapping[str, str],
    source_identity: Mapping[str, object],
) -> dict[str, object]:
    required = {
        "input.json",
        "result.json",
        "fields.npz",
        "permittivity.png",
        "field_ez_magnitude.png",
        "solver.log",
        "run-metadata.log",
    }
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"bundle manifest is missing: {root}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    observed_input = json.loads((root / "input.json").read_text(encoding="utf-8"))
    if observed_input != case.canonical_record():
        raise ValueError(f"bundle canonical input mismatch: {root}")
    source = validate_source_identity(result.get("source_identity"))
    if source != dict(source_identity) or manifest.get("source_identity") != source:
        raise ValueError(f"bundle source identity mismatch: {root}")
    expected_fingerprint = result_fingerprint(
        case=case,
        resolution=case.solver.resolution,
        solver_versions=versions,
        source_identity=source,
        study_id="wp08b-requalification",
        parent_case=result.get("parent_case"),
    )
    if root.name != expected_fingerprint or manifest.get("fingerprint") != expected_fingerprint:
        raise ValueError(f"bundle fingerprint mismatch: {root}")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise ValueError(f"bundle manifest entries are missing: {root}")
    names = {item.get("path") for item in files if isinstance(item, dict)}
    if not required.issubset(names):
        raise ValueError(f"bundle manifest lacks required evidence: {root}")
    for item in files:
        path = root / str(item["path"])
        if (
            not path.is_file()
            or path.stat().st_size != item.get("bytes")
            or hashlib.sha256(path.read_bytes()).hexdigest() != item.get("sha256")
        ):
            raise ValueError(f"bundle manifest hash mismatch: {path}")
    execution = dict(result.get("execution", {}))
    execution_id = execution.get("execution_id")
    history = root.parents[1] / "execution-history" / f"{execution_id}.json"
    # Result roots are nested under output/case/fingerprint, so use the recorded
    # absolute history path when publication and campaign layouts differ.
    recorded_history = Path(str(execution.get("execution_history_path", history)))
    if not execution_id or not recorded_history.is_file():
        raise ValueError(f"bundle producer execution history is missing: {root}")
    return {
        "case_id": result["case_id"],
        "resolution": result["resolution"],
        "metrics": result["metrics"],
        "power_checks": result.get("power_checks", {}),
        "multiport_metrics": result.get("multiport_metrics", {}),
        "incident_power": result["incident_power"],
        "reflected_power": result["reflected_power"],
        "total_transmitted_power": result["total_transmitted_power"],
        "desired_mode_power": result["desired_mode_power"],
        "result_path": str(root),
        "field_plot_path": str(root / "field_ez_magnitude.png"),
        "permittivity_plot_path": str(root / "permittivity.png"),
        "solver_log_path": str(root / "solver.log"),
        "producer_execution": execution,
        "source_identity": source,
    }


def _imbalance_from_record(record: Mapping[str, object]) -> float | None:
    metrics = dict(record.get("metrics", {}))
    powers = dict(metrics.get("selected_mode_powers_by_output", {}))
    if {"upper", "lower"} <= set(powers):
        upper, lower = float(powers["upper"]), float(powers["lower"])
        total = upper + lower
        return abs(upper - lower) / total if total > 0.0 else math.inf
    return None


def _bundle_runner(
    *,
    output: Path,
    execution: Mapping[str, object],
    versions: Mapping[str, str],
    source_identity: Mapping[str, object],
    parent_case: str | None = None,
) -> Callable[[DeviceCase], dict[str, object]]:
    def run(case: DeviceCase) -> dict[str, object]:
        fingerprint = result_fingerprint(
            case=case,
            resolution=case.solver.resolution,
            solver_versions=versions,
            source_identity=source_identity,
            study_id="wp08b-requalification",
            parent_case=parent_case,
        )
        destination = output / case.case_id / fingerprint
        if not destination.is_dir():
            log_path = (
                output
                / "captured-solver-output"
                / str(execution["execution_id"])
                / f"{case.case_id}-r{case.solver.resolution}-{fingerprint[:12]}.log"
            )
            with _capture_solver_output(log_path):
                result = solve_device(case, case.solver.resolution)
            destination = publish_result(
                case=case,
                result=result,
                output_root=output,
                solver_versions=versions,
                study_id="wp08b-requalification",
                parent_case=parent_case,
                solver_output_log=log_path.read_text(encoding="utf-8"),
                execution_metadata=execution,
                source_identity=source_identity,
            )
        record = _validate_bundle(destination, case, versions, source_identity)
        imbalance = _imbalance_from_record(record)
        if imbalance is not None:
            record["imbalance"] = imbalance
        return record

    return run


def _plot_geometry(case: DeviceCase, audit: Mapping[str, object], path: Path) -> None:
    from matplotlib.patches import Polygon, Rectangle

    layout = build_path_layout(case)
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    axis.add_patch(
        Rectangle(
            (-layout.cell_size[0] / 2, -layout.cell_size[1] / 2),
            *layout.cell_size,
            fill=False,
            linestyle="--",
            label="fixed cell",
        )
    )
    for polygon in layout.polygon_vertices:
        axis.add_patch(Polygon(polygon, closed=True, alpha=0.3))
    for port in layout.ports:
        axis.arrow(
            port.position[0],
            port.position[1],
            0.5 * port.outward_tangent[0],
            0.5 * port.outward_tangent[1],
            width=0.02,
            color="crimson",
        )
        axis.text(*port.position, port.name, fontsize=8)
    axis.set(
        title=f"{case.case_id} geometry audit: {'pass' if audit.get('accepted', audit.get('connected')) else 'fail'}",
        xlabel="x (um)",
        ylabel="y (um)",
        aspect="equal",
    )
    axis.grid(alpha=0.2)
    axis.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def _plot_convergence(summary: Mapping[str, object], path: Path) -> None:
    records = list(summary["records"])
    resolutions = [int(record["resolution"]) for record in records]
    transmissions = [float(dict(record["metrics"])["total_transmission"]) for record in records]
    figure, axis = plt.subplots(figsize=(6.5, 4.5), constrained_layout=True)
    axis.plot(resolutions, transmissions, "o-", label="total transmission")
    axis.axhline(1.0, color="black", linestyle=":", label="incident power")
    axis.fill_between(
        [14, 18],
        [transmissions[-1] - 0.02] * 2,
        [transmissions[-1] + 0.02] * 2,
        alpha=0.15,
        color="seagreen",
        label="2% drift band about R18",
    )
    axis.set(xlabel="resolution (pixels/um)", ylabel="transmission", title=str(summary["case_id"]))
    axis.grid(alpha=0.25)
    axis.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def _plot_sensitivity(summary: Mapping[str, object], path: Path) -> None:
    records = list(summary["records"])
    names = [str(record["condition"]) for record in records]
    series = {
        key: [float(dict(record["comparison"])["deltas"].get(key, math.nan)) for record in records]
        for key in ("total_transmission", "power_balance_residual", "mode_purity")
    }
    figure, axis = plt.subplots(figsize=(9, 4.8), constrained_layout=True)
    for name, values in series.items():
        axis.plot(names, values, "o-", label=name)
    axis.axhline(0.02, color="crimson", linestyle="--", label="fixed 2% delta gate")
    axis.set(ylabel="absolute change from R18 parent", title=str(summary["case_id"]))
    axis.tick_params(axis="x", rotation=25)
    axis.grid(alpha=0.25)
    axis.legend()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def _latest_summary(output: Path, stage: str, case_id: str) -> tuple[Path, dict[str, object]]:
    candidates = []
    for path in (output / stage / case_id).glob("*/summary.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        candidates.append((int(dict(record["execution"])["created_ns"]), path, record))
    if not candidates:
        raise FileNotFoundError(f"no {stage} summary exists for {case_id}")
    _, path, record = max(candidates, key=lambda item: item[0])
    return path, record


def _sensitivity_matches_screening(
    screen_path: Path,
    screening: Mapping[str, object],
    sensitivity_path: Path,
    sensitivity: Mapping[str, object],
) -> bool:
    """Accept sensitivity only when it names the exact selected screen."""
    del sensitivity_path
    screen_execution = dict(screening.get("execution", {}))
    return (
        sensitivity.get("classification") == "qualified"
        and sensitivity.get("parent_screening_summary") == str(screen_path)
        and sensitivity.get("parent_screening_execution_id")
        == screen_execution.get("execution_id")
        and sensitivity.get("parent_screening_source_identity")
        == screening.get("source_identity")
    )


def _run_preflight(output: Path) -> int:
    source = producer_identity(require_clean=True)
    execution = _execution(output, "preflight", source)
    root = output / "preflight" / str(execution["execution_id"])
    records = []
    for case in load_candidates().values():
        audit = _geometry_audit(case)
        levels = [
            case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": value})})
            for value in (10, 14, 18)
        ]
        lineage = validate_convergence_lineage(levels, source)
        plot_path = root / f"{case.case_id}-geometry.png"
        _plot_geometry(case, audit, plot_path)
        records.append(
            {
                "case_id": case.case_id,
                "geometry_audit": audit,
                "convergence_identity": lineage,
                "geometry_plot_path": str(plot_path),
            }
        )
    summary = {"schema_version": 1, "execution": execution, "source_identity": source, "cases": records}
    _write_json(root / "summary.json", summary)
    _manifest_tree(root, metadata={"execution": execution, "source_identity": source})
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def _run_screen(output: Path, case_id: str) -> int:
    source = producer_identity(require_clean=True)
    execution = _execution(output, "screen", source)
    versions = solver_versions()
    case = load_case(CANDIDATE_CASES[case_id])
    runner = _bundle_runner(
        output=output,
        execution=execution,
        versions=versions,
        source_identity=source,
    )
    summary = run_screening(case, source, runner)
    summary.update(execution=execution, source_identity=source, solver_versions=versions)
    if case_id == "wp08b-smooth-s-bend":
        summary["required_fallback_cases"] = required_bend_cases(summary)
    root = output / "screening" / case_id / str(execution["execution_id"])
    geometry_plot = root / "geometry-audit.png"
    convergence_plot = root / "convergence.png"
    _plot_geometry(case, dict(summary["geometry_audit"]), geometry_plot)
    _plot_convergence(summary, convergence_plot)
    summary["geometry_plot_path"] = str(geometry_plot)
    summary["convergence_plot_path"] = str(convergence_plot)
    _write_json(root / "summary.json", summary)
    _manifest_tree(root, metadata={"execution": execution, "source_identity": source})
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def _run_sensitivity(output: Path, case_id: str) -> int:
    source = producer_identity(require_clean=True)
    execution = _execution(output, "sensitivity", source)
    versions = solver_versions()
    case = load_case(CANDIDATE_CASES[case_id])
    screen_path, screening = _latest_summary(output, "screening", case_id)
    if screening.get("source_identity") != source:
        raise ValueError("latest screening source identity does not match current producer")
    if dict(screening.get("convergence_identity", {})).get("parent_record") != convergence_parent_record(case):
        raise ValueError("latest screening physical parent does not match current case")
    parent_fingerprint = str(dict(screening["convergence_identity"])["parent_fingerprint"])
    runner = _bundle_runner(
        output=output,
        execution=execution,
        versions=versions,
        source_identity=source,
        parent_case=parent_fingerprint,
    )
    summary = run_sensitivity(case, screening, source, runner)
    summary.update(
        execution=execution,
        source_identity=source,
        solver_versions=versions,
        parent_screening_summary=str(screen_path),
        parent_screening_execution_id=dict(screening["execution"])["execution_id"],
        parent_screening_source_identity=screening["source_identity"],
    )
    root = output / "sensitivity" / case_id / str(execution["execution_id"])
    if summary["records"]:
        plot_path = root / "sensitivity-deltas.png"
        _plot_sensitivity(summary, plot_path)
        summary["sensitivity_plot_path"] = str(plot_path)
    _write_json(root / "summary.json", summary)
    _manifest_tree(root, metadata={"execution": execution, "source_identity": source})
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def _run_assemble(output: Path) -> int:
    source = producer_identity(require_clean=True)
    execution = _execution(output, "assemble", source)
    cases = []
    verified_roots = 0
    verified_files = 0
    for case_id in CANDIDATE_CASES:
        try:
            screen_path, screening = _latest_summary(output, "screening", case_id)
        except FileNotFoundError:
            cases.append({"case_id": case_id, "classification": "not_run"})
            continue
        verified_files += _verify_hashed_manifest(screen_path.parent, "campaign-manifest.json")
        verified_roots += 1
        for record in screening.get("records", []):
            verified_files += _verify_hashed_manifest(Path(str(record["result_path"])), "manifest.json")
            verified_roots += 1
        try:
            sensitivity_path, sensitivity = _latest_summary(output, "sensitivity", case_id)
        except FileNotFoundError:
            sensitivity_path, sensitivity = None, None
        sensitivity_matches = (
            sensitivity_path is not None
            and sensitivity is not None
            and _sensitivity_matches_screening(
                screen_path, screening, sensitivity_path, sensitivity
            )
        )
        if sensitivity_matches:
            verified_files += _verify_hashed_manifest(sensitivity_path.parent, "campaign-manifest.json")
            verified_roots += 1
            for record in sensitivity.get("records", []):
                result = dict(record["result"])
                verified_files += _verify_hashed_manifest(Path(str(result["result_path"])), "manifest.json")
                verified_roots += 1
        classification = (
            "qualified"
            if sensitivity_matches
            else str(screening["classification"])
        )
        cases.append(
            {
                "case_id": case_id,
                "classification": classification,
                "screening_summary": str(screen_path),
                "sensitivity_summary": str(sensitivity_path) if sensitivity_matches else None,
                "screening_failures": screening.get("failures", []),
                "sensitivity_failures": sensitivity.get("failures", []) if sensitivity_matches else [],
                "field_plots": [record.get("field_plot_path") for record in screening.get("records", [])],
                "convergence_plot": screening.get("convergence_plot_path"),
                "sensitivity_plot": sensitivity.get("sensitivity_plot_path") if sensitivity_matches else None,
                "source_identity": screening["source_identity"],
            }
        )
    qualified_bends = [
        item["case_id"]
        for item in cases
        if item["classification"] == "qualified" and item["case_id"] != "wp08b-symmetric-y"
    ]
    qualified_splitters = [
        item["case_id"]
        for item in cases
        if item["classification"] == "qualified" and item["case_id"] == "wp08b-symmetric-y"
    ]
    summary = {
        "schema_version": 1,
        "execution": execution,
        "source_identity": source,
        "output_root": str(output),
        "cases": cases,
        "qualified_bends": qualified_bends,
        "qualified_splitters": qualified_splitters,
        "success": bool(qualified_bends and qualified_splitters),
        "manifest_verification": {
            "roots_checked": verified_roots,
            "files_checked": verified_files,
            "failures": 0,
        },
        "wp09_candidates": {
            "bend": qualified_bends[0] if qualified_bends else None,
            "beamsplitter": qualified_splitters[0] if qualified_splitters else None,
        },
    }
    root = output / "assembled" / str(execution["execution_id"])
    _write_json(root / "qualification-evidence.json", summary)
    _manifest_tree(root, metadata={"execution": execution, "source_identity": source})
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="stage", required=True)
    preflight = subparsers.add_parser("preflight")
    preflight.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    for name in ("screen", "sensitivity"):
        command = subparsers.add_parser(name)
        command.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
        command.add_argument("--case", required=True, choices=sorted(CANDIDATE_CASES))
    assemble = subparsers.add_parser("assemble")
    assemble.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args(argv)
    output = arguments.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if arguments.stage == "preflight":
        return _run_preflight(output)
    if arguments.stage == "screen":
        return _run_screen(output, arguments.case)
    if arguments.stage == "sensitivity":
        return _run_sensitivity(output, arguments.case)
    return _run_assemble(output)


if __name__ == "__main__":
    raise SystemExit(main())
