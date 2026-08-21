"""Run the staged, source-pinned WP-08B two-dimensional qualification campaign."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.geometry_paths import _curvature_samples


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
    accepted = minimum_radius + RADIUS_TOLERANCE_UM >= declared
    return {
        "case_id": case.case_id,
        "path_name": path.name,
        "sample_count": path.samples,
        "curvature_sample_count": len(samples),
        "maximum_sampled_curvature_per_um": maximum_curvature,
        "sampled_minimum_radius_um": minimum_radius,
        "declared_minimum_radius_um": declared,
        "radius_tolerance_um": RADIUS_TOLERANCE_UM,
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
    connected = (
        input_overlap > 0.0
        and boundary_error <= tolerance
        and mirror_error <= tolerance
        and output_normals == {"upper": [1.0, 0.0], "lower": [1.0, 0.0]}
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
        "accepted": accepted,
    }


def load_candidates() -> dict[str, DeviceCase]:
    return {case_id: load_case(path) for case_id, path in CANDIDATE_CASES.items()}
