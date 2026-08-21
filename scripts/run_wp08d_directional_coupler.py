"""Build the canonical WP-08D planar directional-coupler candidates."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline
from experiments.maxwell_device.geometry_paths import _curvature_samples


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PARENT_CASE = PROJECT_ROOT / "cases/device/wp08d-directional-coupler.json"


def load_parent() -> DeviceCase:
    """Load the immutable physical parent for every WP-08D candidate."""
    return load_case(PARENT_CASE)


ACCESS_CENTER_UM = 2.53
GUIDE_WIDTH_UM = 0.66
LEAD_END_UM = 27.0
PORT_PLANE_UM = 25.5
TRANSITION_SAMPLES = 385
MINIMUM_RADIUS_UM = 12.0
FIXED_CELL_UM = (60.0, 12.0)
GEOMETRY_TOLERANCE_UM = 1e-6


def _quarter_um_samples(length_um: float) -> int:
    """Keep every fixed port plane on a sampled uniform lead."""
    samples = int(round(4.0 * length_um)) + 1
    if samples < 2 or not math.isclose((samples - 1) / 4.0, length_um, abs_tol=1e-9):
        raise ValueError("coupler factors must place lead ends on a 0.25 um grid")
    return samples


def _straight(
    name: str, start: tuple[float, float], end: tuple[float, float], samples: int
) -> dict[str, object]:
    return {
        "kind": "straight",
        "name": name,
        "start": list(start),
        "end": list(end),
        "width_um": GUIDE_WIDTH_UM,
        "samples": samples,
    }


def _transition(
    name: str, start: tuple[float, float], length_um: float, offset_um: float
) -> dict[str, object]:
    return {
        "kind": "s_bend",
        "name": name,
        "start": list(start),
        "length_um": length_um,
        "offset_um": offset_um,
        "width_um": GUIDE_WIDTH_UM,
        "samples": TRANSITION_SAMPLES,
        "minimum_radius_um": MINIMUM_RADIUS_UM,
    }


def candidate_case(
    parent: DeviceCase,
    *,
    gap_um: float,
    coupling_length_um: float,
    transition_length_um: float,
) -> DeviceCase:
    """Rebuild the four-port coupler from its three physical factors."""
    gap = float(gap_um)
    coupling_length = float(coupling_length_um)
    transition_length = float(transition_length_um)
    if not all(math.isfinite(value) and value > 0.0 for value in (gap, coupling_length, transition_length)):
        raise ValueError("coupler factors must be finite and positive")

    half_coupling = 0.5 * coupling_length
    coupled_y = 0.5 * (GUIDE_WIDTH_UM + gap)
    transition_offset = ACCESS_CENTER_UM - coupled_y
    left_transition_start = -half_coupling - transition_length
    right_transition_end = half_coupling + transition_length
    left_lead_length = LEAD_END_UM + left_transition_start
    right_lead_length = LEAD_END_UM - right_transition_end
    left_samples = _quarter_um_samples(left_lead_length)
    right_samples = _quarter_um_samples(right_lead_length)
    port_steps_from_outer_end = int(round(4.0 * (LEAD_END_UM - PORT_PLANE_UM)))
    if port_steps_from_outer_end <= 0:
        raise AssertionError("port plane must be inside the fixed outer lead")

    record = parent.model_dump(mode="json")
    record["geometry"]["paths"] = [
        _straight(
            "active_left_lead",
            (-LEAD_END_UM, -ACCESS_CENTER_UM),
            (left_transition_start, -ACCESS_CENTER_UM),
            left_samples,
        ),
        _transition(
            "active_approach",
            (left_transition_start, -ACCESS_CENTER_UM),
            transition_length,
            transition_offset,
        ),
        _straight(
            "bar_coupling",
            (-half_coupling, -coupled_y),
            (half_coupling, -coupled_y),
            int(round(2.0 * coupling_length)) + 1,
        ),
        _transition(
            "active_departure",
            (half_coupling, -coupled_y),
            transition_length,
            -transition_offset,
        ),
        _straight(
            "bar_right_lead",
            (right_transition_end, -ACCESS_CENTER_UM),
            (LEAD_END_UM, -ACCESS_CENTER_UM),
            right_samples,
        ),
        _straight(
            "passive_left_lead",
            (left_transition_start, ACCESS_CENTER_UM),
            (-LEAD_END_UM, ACCESS_CENTER_UM),
            left_samples,
        ),
        _transition(
            "passive_approach",
            (left_transition_start, ACCESS_CENTER_UM),
            transition_length,
            -transition_offset,
        ),
        _straight(
            "cross_coupling",
            (-half_coupling, coupled_y),
            (half_coupling, coupled_y),
            int(round(2.0 * coupling_length)) + 1,
        ),
        _transition(
            "passive_departure",
            (half_coupling, coupled_y),
            transition_length,
            transition_offset,
        ),
        _straight(
            "cross_right_lead",
            (right_transition_end, ACCESS_CENTER_UM),
            (LEAD_END_UM, ACCESS_CENTER_UM),
            right_samples,
        ),
    ]
    record["ports"][0]["sample_index"] = port_steps_from_outer_end
    record["ports"][1]["sample_index"] = left_samples - 1 - port_steps_from_outer_end
    record["ports"][2]["sample_index"] = right_samples - 1 - port_steps_from_outer_end
    record["ports"][3]["sample_index"] = right_samples - 1 - port_steps_from_outer_end
    return DeviceCase.model_validate(record)


def _path(case: DeviceCase, name: str) -> Any:
    return next(path for path in case.geometry.paths if path.name == name)


def _maximum_pairwise_error(
    first: tuple[tuple[float, float], ...], second: tuple[tuple[float, float], ...]
) -> float:
    if len(first) != len(second):
        return math.inf
    return max((math.dist(left, right) for left, right in zip(first, second)), default=0.0)


def coupler_geometry_audit(case: DeviceCase) -> dict[str, object]:
    """Audit the built centerlines and fixed WP-08D controls without labels."""
    expected_names = (
        "active_left_lead", "active_approach", "bar_coupling", "active_departure",
        "bar_right_lead", "passive_left_lead", "passive_approach", "cross_coupling",
        "passive_departure", "cross_right_lead",
    )
    by_name = {path.name: path for path in case.geometry.paths}
    paths_present = tuple(by_name) == expected_names
    if not all(name in by_name for name in expected_names):
        return {"case_id": case.case_id, "accepted": False, "missing_paths": sorted(set(expected_names) - set(by_name))}

    lines = {name: _centerline(by_name[name]) for name in expected_names}
    bar = lines["bar_coupling"]
    cross = lines["cross_coupling"]
    guide_widths = {float(path.width_um) for path in case.geometry.paths if isinstance(path.width_um, (int, float))}
    guide_width = next(iter(guide_widths)) if len(guide_widths) == 1 else None
    parallel_length = math.dist(bar.start_point, bar.end_point)
    coupling_gap = abs(cross.start_point[1] - bar.start_point[1]) - float(guide_width or 0.0)
    coupling_paths_are_straight = (
        by_name["bar_coupling"].kind == "straight"
        and by_name["cross_coupling"].kind == "straight"
    )
    coupling_paths_are_horizontal = all(
        math.isclose(point[1], bar.start_point[1], abs_tol=GEOMETRY_TOLERANCE_UM)
        for point in bar.points
    ) and all(
        math.isclose(point[1], cross.start_point[1], abs_tol=GEOMETRY_TOLERANCE_UM)
        for point in cross.points
    )
    coupling_sampled_edge_gaps = tuple(
        abs(upper[1] - lower[1]) - float(guide_width or 0.0)
        for lower, upper in zip(bar.points, cross.points)
    )
    coupling_sampled_separation_accepted = (
        len(bar.points) == len(cross.points)
        and bool(coupling_sampled_edge_gaps)
        and all(
            math.isclose(gap, coupling_gap, abs_tol=GEOMETRY_TOLERANCE_UM)
            for gap in coupling_sampled_edge_gaps
        )
    )
    transition_lengths = [float(by_name[name].length_um) for name in (
        "active_approach", "active_departure", "passive_approach", "passive_departure"
    ) if hasattr(by_name[name], "length_um")]
    transition_length = transition_lengths[0] if len(set(transition_lengths)) == 1 else math.nan

    joins = (
        ("active_left_lead", "end", "active_approach", "start"),
        ("active_approach", "end", "bar_coupling", "start"),
        ("bar_coupling", "end", "active_departure", "start"),
        ("active_departure", "end", "bar_right_lead", "start"),
        ("passive_left_lead", "start", "passive_approach", "start"),
        ("passive_approach", "end", "cross_coupling", "start"),
        ("cross_coupling", "end", "passive_departure", "start"),
        ("passive_departure", "end", "cross_right_lead", "start"),
    )
    join_errors = []
    tangent_errors = []
    for left_name, left_end, right_name, right_end in joins:
        left = lines[left_name]
        right = lines[right_name]
        left_point = left.end_point if left_end == "end" else left.start_point
        right_point = right.end_point if right_end == "end" else right.start_point
        left_tangent = left.end_tangent if left_end == "end" else left.start_tangent
        right_tangent = right.end_tangent if right_end == "end" else right.start_tangent
        join_errors.append(math.dist(left_point, right_point))
        tangent_errors.append(abs(1.0 - abs(sum(a * b for a, b in zip(left_tangent, right_tangent)))))

    mirror_pairs = (
        ("active_left_lead", "passive_left_lead", True),
        ("active_approach", "passive_approach", False),
        ("bar_coupling", "cross_coupling", False),
        ("active_departure", "passive_departure", False),
        ("bar_right_lead", "cross_right_lead", False),
    )
    mirror_errors = []
    edge_separations = []
    for lower_name, upper_name, reverse_upper in mirror_pairs:
        lower_points = lines[lower_name].points
        upper_points = lines[upper_name].points
        if reverse_upper:
            upper_points = tuple(reversed(upper_points))
        mirrored_upper = tuple((x, -y) for x, y in upper_points)
        mirror_errors.append(_maximum_pairwise_error(lower_points, mirrored_upper))
        if len(lower_points) == len(upper_points):
            edge_separations.extend(
                math.dist(lower, upper) - float(guide_width or 0.0)
                for lower, upper in zip(lower_points, upper_points)
            )

    curvature_radii = [
        radius
        for name in ("active_approach", "active_departure", "passive_approach", "passive_departure")
        for _, radius in _curvature_samples(lines[name].points)
    ]
    minimum_radius = min(curvature_radii) if curvature_radii else 0.0
    transition_paths = tuple(by_name[name] for name in (
        "active_approach", "active_departure", "passive_approach", "passive_departure"
    ))
    transition_family_accepted = all(path.kind == "s_bend" for path in transition_paths)
    declared_radius_accepted = all(path.minimum_radius_um == MINIMUM_RADIUS_UM for path in transition_paths)
    transition_samples_accepted = all(path.samples == TRANSITION_SAMPLES for path in transition_paths)

    port_positions = {port.name: list(port.position_um) for port in case.ports}
    port_widths = {port.name: port.width_um for port in case.ports}
    expected_port_positions = {
        "active_left": [-PORT_PLANE_UM, -ACCESS_CENTER_UM],
        "passive_left": [-PORT_PLANE_UM, ACCESS_CENTER_UM],
        "bar_right": [PORT_PLANE_UM, -ACCESS_CENTER_UM],
        "cross_right": [PORT_PLANE_UM, ACCESS_CENTER_UM],
    }
    expected_port_contract = (
        ("active_left", "active_input", "toward_device", (1.0, 0.0)),
        ("passive_left", "unexcited_input_return", "away_from_device", (-1.0, 0.0)),
        ("bar_right", "forward_output", "away_from_device", (1.0, 0.0)),
        ("cross_right", "forward_output", "away_from_device", (1.0, 0.0)),
    )
    port_contract_accepted = [
        (port.name, port.role, port.direction, port.tangent) for port in case.ports
    ] == list(expected_port_contract)
    port_widths_accepted = (
        set(port_widths) == set(expected_port_positions)
        and all(width == GUIDE_WIDTH_UM for width in port_widths.values())
    )
    outward_tangents = {
        port.name: list((-port.tangent[0], -port.tangent[1]) if port.direction == "toward_device" else port.tangent)
        for port in case.ports
    }

    port_lead_distances = {}
    for port in case.ports:
        line = lines[str(port.path_name)]
        outer = min(math.dist(port.position_um, line.start_point), math.dist(port.position_um, line.end_point))
        inner = max(math.dist(port.position_um, line.start_point), math.dist(port.position_um, line.end_point))
        port_lead_distances[port.name] = {"outer_end_um": outer, "transition_um": inner}
    minimum_monitor_clearance = min(
        distance for values in port_lead_distances.values() for distance in values.values()
    )

    all_points = [point for line in lines.values() for point in line.points]
    x_extent = max(abs(point[0]) for point in all_points) + 0.5 * float(guide_width or 0.0)
    y_extent = max(abs(point[1]) for point in all_points) + 0.5 * float(guide_width or 0.0)
    cell = case.boundaries.cell_size_um
    pml_clearance = (
        0.5 * cell[0] - case.boundaries.pml_um - x_extent,
        0.5 * cell[1] - case.boundaries.pml_um - y_extent,
    ) if cell is not None else (-math.inf, -math.inf)
    cell_grid_products = {
        str(resolution): [int(round(dimension * resolution)) for dimension in cell]
        for resolution in case.solver.convergence_resolutions
    } if cell is not None else {}
    cell_aligned = cell is not None and all(
        math.isclose(dimension * resolution, round(dimension * resolution), abs_tol=1e-12)
        for dimension in cell for resolution in case.solver.convergence_resolutions
    )
    height_modelled = "height_um" in json.dumps(case.canonical_record(), sort_keys=True)
    fixed_cell_accepted = cell == FIXED_CELL_UM
    fixed_materials_accepted = (
        case.materials.core_epsilon == 4.0 and case.materials.cladding_epsilon == 2.0736
    )
    fixed_wavelength_accepted = case.wavelength.center_um == 1.55
    fixed_source_accepted = case.source.polarization == "Ez" and case.source.mode_band == 1
    fixed_convergence_resolutions_accepted = case.solver.convergence_resolutions == [10, 14, 18]
    expected_offset = ACCESS_CENTER_UM - 0.5 * (GUIDE_WIDTH_UM + coupling_gap)
    offsets = (
        getattr(by_name["active_approach"], "offset_um", math.nan),
        getattr(by_name["active_departure"], "offset_um", math.nan),
        getattr(by_name["passive_approach"], "offset_um", math.nan),
        getattr(by_name["passive_departure"], "offset_um", math.nan),
    )
    offsets_accepted = all(
        math.isclose(actual, expected, abs_tol=GEOMETRY_TOLERANCE_UM)
        for actual, expected in zip(
            offsets,
            (expected_offset, -expected_offset, -expected_offset, expected_offset),
        )
    )
    factor_record = {
        "gap_um": round(coupling_gap, 12),
        "coupling_length_um": round(parallel_length, 12),
        "transition_length_um": round(transition_length, 12),
    }
    accepted = all((
        paths_present,
        guide_widths == {GUIDE_WIDTH_UM},
        coupling_paths_are_straight,
        coupling_paths_are_horizontal,
        coupling_sampled_separation_accepted,
        transition_family_accepted,
        declared_radius_accepted,
        transition_samples_accepted,
        all(math.isfinite(value) and value > 0.0 for value in factor_record.values()),
        offsets_accepted,
        max(join_errors, default=math.inf) <= GEOMETRY_TOLERANCE_UM,
        max(tangent_errors, default=math.inf) <= 1e-12,
        max(mirror_errors, default=math.inf) <= GEOMETRY_TOLERANCE_UM,
        min(edge_separations, default=-math.inf) > GEOMETRY_TOLERANCE_UM,
        minimum_radius + GEOMETRY_TOLERANCE_UM >= MINIMUM_RADIUS_UM,
        port_positions == expected_port_positions,
        port_contract_accepted,
        port_widths_accepted,
        minimum_monitor_clearance >= 1.5,
        min(pml_clearance) >= case.boundaries.padding_um,
        fixed_cell_accepted,
        cell_aligned,
        fixed_materials_accepted,
        fixed_wavelength_accepted,
        fixed_source_accepted,
        fixed_convergence_resolutions_accepted,
        not height_modelled,
    ))
    return {
        "case_id": case.case_id,
        "guide_width_um": guide_width,
        "coupling_gap_um": coupling_gap,
        "parallel_coupling_length_um": parallel_length,
        "coupling_paths_are_straight": coupling_paths_are_straight,
        "coupling_paths_are_horizontal": coupling_paths_are_horizontal,
        "coupling_sampled_edge_gaps_um": list(coupling_sampled_edge_gaps),
        "coupling_sampled_separation_accepted": coupling_sampled_separation_accepted,
        "transition_length_um": transition_length,
        "factor_record": factor_record,
        "maximum_join_error_um": max(join_errors, default=math.inf),
        "maximum_join_tangent_error": max(tangent_errors, default=math.inf),
        "maximum_mirrored_path_error_um": max(mirror_errors, default=math.inf),
        "minimum_edge_separation_um": min(edge_separations, default=-math.inf),
        "guides_do_not_overlap": min(edge_separations, default=-math.inf) > GEOMETRY_TOLERANCE_UM,
        "minimum_sampled_radius_um": minimum_radius,
        "transition_family_accepted": transition_family_accepted,
        "declared_radius_accepted": declared_radius_accepted,
        "transition_samples_accepted": transition_samples_accepted,
        "port_positions_um": port_positions,
        "port_widths_um": port_widths,
        "port_outward_tangents": outward_tangents,
        "port_lead_distances_um": port_lead_distances,
        "minimum_monitor_clearance_um": minimum_monitor_clearance,
        "pml_inner_clearance_um": list(pml_clearance),
        "cell_grid_products": cell_grid_products,
        "cell_aligned_at_all_resolutions": cell_aligned,
        "fixed_cell_accepted": fixed_cell_accepted,
        "fixed_wavelength_accepted": fixed_wavelength_accepted,
        "fixed_convergence_resolutions_accepted": fixed_convergence_resolutions_accepted,
        "height_modelled": height_modelled,
        "accepted": accepted,
    }
