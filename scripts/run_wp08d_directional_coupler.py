"""Build the canonical WP-08D planar directional-coupler candidates."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from experiments.maxwell_device.artifacts import _fingerprint, validate_source_identity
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
R10_RESOLUTION = 10
RIGHT_OUTPUT_PORTS = ("bar_right", "cross_right")
PHYSICAL_PORTS = ("active_left", "passive_left", *RIGHT_OUTPUT_PORTS)
WP08D_RUNNER_SOURCE = "scripts/run_wp08d_directional_coupler.py"
ROUND1_GAPS = (0.2, 0.4, 0.6)
ROUND1_LENGTHS = (2.0, 4.0, 6.0, 8.0, 10.0)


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


def _factor_key(factors: Mapping[str, object]) -> tuple[float, float, float]:
    """Return the stable physical identity for a screened candidate."""
    return (
        float(factors["gap_um"]),
        float(factors["coupling_length_um"]),
        float(factors["transition_length_um"]),
    )


def _r10_case(case: DeviceCase) -> DeviceCase:
    return case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": R10_RESOLUTION})})


def _screening_candidate(
    parent: DeviceCase, factors: dict[str, float], condition: str
) -> tuple[str, dict[str, float], DeviceCase]:
    case = _r10_case(candidate_case(parent, **factors))
    audit = coupler_geometry_audit(case)
    if audit["accepted"] is not True or audit["factor_record"] != factors:
        raise ValueError(f"generated WP-08D screening candidate failed geometry audit: {factors}")
    return condition, factors, case


def round1_candidates(parent: DeviceCase) -> tuple[tuple[str, dict[str, float], DeviceCase], ...]:
    """Build the sole gap-major broad R10 grid, rejecting invalid geometry early."""
    candidates = []
    for gap in ROUND1_GAPS:
        for length in ROUND1_LENGTHS:
            factors = {
                "gap_um": gap,
                "coupling_length_um": length,
                "transition_length_um": 12.0,
            }
            candidates.append(_screening_candidate(parent, factors, f"round1-gap-{gap:.1f}-length-{length:.1f}"))
    return tuple(candidates)


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def _mapping(value: object) -> Mapping[str, object] | None:
    return value if isinstance(value, Mapping) else None


def coupler_record_audit(record: Mapping[str, object]) -> dict[str, object]:
    """Fail closed on every R10 physical, modal, geometry, and lineage gate."""
    failures: list[str] = []
    metrics = _mapping(record.get("metrics"))
    factors = _mapping(record.get("factors"))
    source = _mapping(record.get("source_identity"))
    geometry = _mapping(record.get("geometry_audit"))
    if metrics is None:
        failures.append("metrics are missing")
        metrics = {}
    if factors is None:
        failures.append("screening factors are missing")
        factors = {}
    factor_values = {name: _number(factors.get(name)) for name in (
        "gap_um", "coupling_length_um", "transition_length_um"
    )}
    if any(value is None or value <= 0.0 for value in factor_values.values()):
        failures.append("screening factors are non-finite or non-positive")
    if record.get("resolution") != R10_RESOLUTION:
        failures.append("screening record is not R10")
    fingerprint = record.get("fingerprint", record.get("run_fingerprint"))
    if not isinstance(fingerprint, str) or not fingerprint:
        failures.append("screening fingerprint is missing")
    if geometry is None or geometry.get("accepted") is not True:
        failures.append("geometry audit is not accepted")
    scheduled_identity = _mapping(record.get("scheduled_identity_audit"))
    if scheduled_identity is not None and scheduled_identity.get("accepted") is not True:
        failures.extend(
            f"scheduled identity: {reason}"
            for reason in scheduled_identity.get("exclusion_reasons", ["is not accepted"])
        )
    try:
        if source is None:
            raise ValueError("source identity is missing")
        verified_source = validate_source_identity(dict(source))
        source_files = _mapping(verified_source.get("solver_source_files"))
        if source_files is None or WP08D_RUNNER_SOURCE not in source_files:
            raise ValueError("WP-08D runner is absent from source identity")
    except ValueError as error:
        failures.append(str(error))

    if metrics.get("accepted") is not True:
        failures.append("backend physical acceptance is false")
    if metrics.get("field_decay_accepted") is not True:
        failures.append("terminal field decay is not accepted")
    reference = _mapping(metrics.get("reference_equivalence_audit"))
    if reference is None or reference.get("accepted") is not True:
        failures.append("reference equivalence audit is not accepted")

    incident = _number(metrics.get("incident_flux_power"))
    ports = _mapping(metrics.get("physical_port_fluxes"))
    normalized_ports: dict[str, float] = {}
    if incident is None or incident <= 0.0:
        failures.append("raw incident flux is missing, non-finite, or non-positive")
    if ports is None or set(ports) != set(PHYSICAL_PORTS):
        failures.append("exactly four physical port fluxes are required")
    elif incident is not None and incident > 0.0:
        for name in PHYSICAL_PORTS:
            value = _number(ports.get(name))
            if value is None:
                failures.append(f"physical port {name} is non-finite")
            else:
                normalized_ports[name] = value / incident
        if len(normalized_ports) == len(PHYSICAL_PORTS) and any(value < 0.0 for value in normalized_ports.values()):
            failures.append("physical port flux is negative")

    physical_transmission = None
    physical_total = None
    physical_residual = None
    residual = _number(metrics.get("power_balance_residual"))
    transmission = _number(metrics.get("total_transmission"))
    total_outgoing = _number(metrics.get("total_outgoing_power"))
    if residual is None or transmission is None or total_outgoing is None:
        failures.append("raw physical power operands are missing or non-finite")
    elif len(normalized_ports) == len(PHYSICAL_PORTS):
        physical_transmission = normalized_ports["bar_right"] + normalized_ports["cross_right"]
        physical_total = sum(normalized_ports.values())
        physical_residual = 1.0 - physical_total
        if not math.isclose(residual, physical_residual, abs_tol=1e-12):
            failures.append("signed residual does not match raw physical flux")
        if not math.isclose(transmission, physical_transmission, abs_tol=1e-12):
            failures.append("forward transmission does not match raw physical flux")
        if not math.isclose(total_outgoing, physical_total, abs_tol=1e-12):
            failures.append("total outgoing power does not match raw physical flux")
        if abs(residual) > 0.02:
            failures.append("absolute signed residual exceeds 0.02")
        if transmission > 1.0 or total_outgoing > 1.0:
            failures.append("positive physical power overshoot")
    if _number(metrics.get("power_overshoot")) is None or _number(metrics.get("power_overshoot")) > 0.0:
        failures.append("reported raw power overshoot is positive or unavailable")
    if record.get("failure_class") == "contradictory_failure_classification":
        failures.append("failure classification contradicts the physical result")
    if record.get("failure_class") == "physical":
        failures.append("physical failure classification is terminal")

    purities = _mapping(metrics.get("output_mode_purities"))
    usable = _mapping(metrics.get("output_mode_purity_usable"))
    ledgers = _mapping(metrics.get("output_modal_ledgers"))
    right_purities: dict[str, float] = {}
    for name in RIGHT_OUTPUT_PORTS:
        purity = _number(purities.get(name) if purities else None)
        ledger = _mapping(ledgers.get(name) if ledgers else None)
        if purity is None or not 0.0 <= purity <= 1.0 or purity < 0.95:
            failures.append(f"right output {name} purity is unusable or below 0.95")
        else:
            right_purities[name] = purity
        if usable is None or usable.get(name) is not True:
            failures.append(f"right output {name} purity usability is false")
        if ledger is None or ledger.get("search_complete") is not True:
            failures.append(f"right output {name} modal search is incomplete")
        if ledger is None or ledger.get("coverage_consistent") is not True:
            failures.append(f"right output {name} modal coverage is inconsistent")
    aggregate = _mapping(metrics.get("aggregate_modal_ledger"))
    aggregate_purity = _number(aggregate.get("purity") if aggregate else None)
    if (
        aggregate_purity is None or not 0.0 <= aggregate_purity <= 1.0
        or aggregate_purity < 0.95 or aggregate is None or aggregate.get("purity_usable") is not True
    ):
        failures.append("aggregate right-output purity is unusable or below 0.95")
    if aggregate is None or aggregate.get("search_complete") is not True:
        failures.append("aggregate right-output modal search is incomplete")
    if aggregate is None or aggregate.get("coverage_consistent") is not True:
        failures.append("aggregate right-output modal coverage is inconsistent")

    imbalance = None
    if len(normalized_ports) == len(PHYSICAL_PORTS):
        bar = normalized_ports["bar_right"]
        cross = normalized_ports["cross_right"]
        denominator = bar + cross
        if bar <= 0.0 or cross <= 0.0 or denominator <= 0.0:
            failures.append("right physical output flux is not positive")
        else:
            imbalance = abs(bar - cross) / denominator
            if imbalance > 0.02:
                failures.append("right-output imbalance exceeds 0.02")

    score_operands = {
        "imbalance": imbalance,
        "absolute_signed_residual": abs(residual) if residual is not None else None,
        "minimum_right_purity": min(right_purities.values()) if len(right_purities) == 2 else None,
        "aggregate_purity": aggregate_purity,
        "forward_transmission": transmission,
        "transition_length_um": factor_values["transition_length_um"],
        "coupling_length_um": factor_values["coupling_length_um"],
        "gap_um": factor_values["gap_um"],
    }
    if any(value is None for value in score_operands.values()):
        failures.append("finalist score operands are incomplete")
    return {
        "accepted": not failures,
        "exclusion_reasons": failures,
        "factors": dict(factors),
        "physical_port_fluxes": dict(ports) if ports is not None else None,
        "normalized_physical_port_fluxes": normalized_ports,
        "signed_split_error": (
            normalized_ports["bar_right"] - normalized_ports["cross_right"]
            if len(normalized_ports) == len(PHYSICAL_PORTS) else None
        ),
        "signed_residual": residual,
        "physical_signed_residual": physical_residual,
        "left_port_modal_diagnostics": metrics.get("left_port_modal_diagnostics"),
        "score_operands": score_operands,
    }


def screening_fingerprint(
    case: DeviceCase,
    factors: Mapping[str, object],
    source_identity: Mapping[str, object],
    geometry_audit: Mapping[str, object],
) -> str:
    """Fingerprint the canonical scheduled R10 candidate, not runner-provided labels."""
    source = validate_source_identity(dict(source_identity))
    return _fingerprint({
        "stage": "wp08d-r10-screening",
        "case": case.canonical_record(),
        "resolution": case.solver.resolution,
        "factors": {name: float(factors[name]) for name in (
            "gap_um", "coupling_length_um", "transition_length_um"
        )},
        "source_identity": source,
        "geometry_audit": dict(geometry_audit),
    })


def _scheduled_identity_audit(
    result: Mapping[str, object],
    *,
    condition: str,
    round_name: str,
    factors: Mapping[str, float],
    case: DeviceCase,
    geometry_audit: Mapping[str, object],
) -> dict[str, object]:
    """Reject stale runner labels before they can enter screened evidence."""
    failures: list[str] = []
    supplied_factors = _mapping(result.get("factors"))
    if supplied_factors is not None and dict(supplied_factors) != dict(factors):
        failures.append("runner factors do not match the scheduled factors")
    if result.get("resolution") is not None and result.get("resolution") != case.solver.resolution:
        failures.append("runner resolution does not match scheduled R10")
    supplied_geometry = _mapping(result.get("geometry_audit"))
    if supplied_geometry is None:
        failures.append("runner geometry audit is missing")
    elif dict(supplied_geometry) != dict(geometry_audit):
        failures.append("runner geometry audit does not match scheduled geometry")
    if result.get("condition") is not None and result.get("condition") != condition:
        failures.append("runner condition does not match scheduled condition")
    if result.get("round") is not None and result.get("round") != round_name:
        failures.append("runner round does not match scheduled round")
    source = _mapping(result.get("source_identity"))
    try:
        if source is None:
            raise ValueError("source identity is missing")
        expected = screening_fingerprint(case, factors, source, geometry_audit)
        actual = result.get("fingerprint", result.get("run_fingerprint"))
        if actual != expected:
            failures.append("runner fingerprint does not match canonical scheduled identity")
    except ValueError as error:
        failures.append(str(error))
        expected = None
    return {
        "accepted": not failures,
        "exclusion_reasons": failures,
        "expected_fingerprint": expected,
        "provided_fingerprint": result.get("fingerprint", result.get("run_fingerprint")),
        "scheduled_factors": dict(factors),
        "scheduled_resolution": case.solver.resolution,
        "scheduled_geometry_audit": dict(geometry_audit),
    }


def _basin_score(first: Mapping[str, object], second: Mapping[str, object]) -> tuple[float, ...]:
    first_score = _mapping(first["audit"]).get("score_operands")  # type: ignore[index,union-attr]
    second_score = _mapping(second["audit"]).get("score_operands")  # type: ignore[index,union-attr]
    first_operands = _mapping(first_score) or {}
    second_operands = _mapping(second_score) or {}
    return (
        max(float(first_operands["imbalance"]), float(second_operands["imbalance"])),
        max(float(first_operands["absolute_signed_residual"]), float(second_operands["absolute_signed_residual"])),
        -min(float(first_operands["minimum_right_purity"]), float(second_operands["minimum_right_purity"])),
        -min(float(first_operands["aggregate_purity"]), float(second_operands["aggregate_purity"])),
        -min(float(first_operands["forward_transmission"]), float(second_operands["forward_transmission"])),
        float(first_operands["gap_um"]),
        min(float(first_operands["coupling_length_um"]), float(second_operands["coupling_length_um"])),
    )


def select_crossing_basin(records: Sequence[Mapping[str, object]]) -> dict[str, object] | None:
    """Choose one valid sign-changing broad-screen bracket with deterministic ties."""
    audited = []
    for record in records:
        audit = coupler_record_audit(record)
        if audit["accepted"] is True:
            audited.append({"record": record, "audit": audit})
    by_gap: dict[float, list[dict[str, object]]] = {}
    for item in audited:
        item_record = _mapping(item["record"])
        factors = _mapping(_mapping(item["audit"])["factors"])  # type: ignore[index,union-attr]
        if (
            item_record is not None
            and item_record.get("round") == "round1"
            and factors is not None
            and float(factors["gap_um"]) in ROUND1_GAPS
            and float(factors["coupling_length_um"]) in ROUND1_LENGTHS
            and float(factors["transition_length_um"]) == 12.0
        ):
            by_gap.setdefault(float(factors["gap_um"]), []).append(item)
    basins = []
    for gap, items in by_gap.items():
        items.sort(key=lambda item: float(_mapping(_mapping(item["audit"])["factors"])["coupling_length_um"]))  # type: ignore[index,union-attr]
        for left, right in zip(items, items[1:]):
            left_audit = _mapping(left["audit"])
            right_audit = _mapping(right["audit"])
            left_error = float(left_audit["signed_split_error"])
            right_error = float(right_audit["signed_split_error"])
            if left_error * right_error >= 0.0:
                continue
            left_factors = dict(_mapping(left_audit["factors"]) or {})
            right_factors = dict(_mapping(right_audit["factors"]) or {})
            left_length = float(left_factors["coupling_length_um"])
            right_length = float(right_factors["coupling_length_um"])
            if ROUND1_LENGTHS.index(right_length) != ROUND1_LENGTHS.index(left_length) + 1:
                continue
            crossing = left_length + (right_length - left_length) * (-left_error) / (right_error - left_error)
            basins.append({
                "factors": {"gap_um": gap, "coupling_length_um": left_length},
                "left_factors": left_factors,
                "right_factors": right_factors,
                "left_record": left["record"],
                "right_record": right["record"],
                "interpolated_crossing_length_um": crossing,
                "ranking_score": _basin_score(left, right),
            })
    return min(basins, key=lambda basin: basin["ranking_score"]) if basins else None


def round2_candidates(
    parent: DeviceCase,
    basin: Mapping[str, object],
    *,
    completed_factor_keys: set[tuple[float, float, float]] | None = None,
) -> tuple[tuple[str, dict[str, float], DeviceCase], ...]:
    """Build the one local 3-factor R10 design, never a further screening round."""
    basin_factors = _mapping(basin.get("factors"))
    crossing = _number(basin.get("interpolated_crossing_length_um"))
    if basin_factors is None or crossing is None:
        raise ValueError("Round 2 requires a selected finite crossing basin")
    basin_gap = _number(basin_factors.get("gap_um"))
    if basin_gap is None:
        raise ValueError("Round 2 basin gap is missing")
    gaps = tuple(
        round(value, 12)
        for value in (basin_gap - 0.1, basin_gap, basin_gap + 0.1)
        if 0.2 <= value <= 0.6
    )
    centre_length = round(round(crossing * 2.0) / 2.0, 12)
    lengths = (centre_length - 0.5, centre_length, centre_length + 0.5)
    complete = completed_factor_keys or set()
    candidates: list[tuple[str, dict[str, float], DeviceCase]] = []
    seen: set[tuple[float, float, float]] = set()

    def append(gap: float, length: float, transition: float) -> None:
        factors = {"gap_um": gap, "coupling_length_um": length, "transition_length_um": transition}
        key = _factor_key(factors)
        if key in complete or key in seen:
            return
        seen.add(key)
        candidates.append(_screening_candidate(parent, factors, f"round2-gap-{gap:.1f}-length-{length:.1f}-transition-{transition:.1f}"))

    for gap in gaps:
        for length in lengths:
            append(gap, length, 12.0)
    for transition in (14.0, 16.0):
        append(basin_gap, centre_length, transition)
        append(gaps[0], centre_length, transition)
        append(gaps[-1], centre_length, transition)
        append(basin_gap, lengths[0], transition)
        append(basin_gap, lengths[-1], transition)
    if len(candidates) > 19:
        raise AssertionError("Round 2 generated more than its prescribed 19 points")
    return tuple(candidates)


def run_round(
    round_name: str,
    candidates: Sequence[tuple[str, dict[str, float], DeviceCase]],
    runner: Callable[[str, DeviceCase], Mapping[str, object]],
    *,
    invocation_cap: int | None = None,
) -> dict[str, object]:
    """Run a bounded schedule with an append-only ledger and infra-only retries."""
    ledger: list[dict[str, object]] = []
    records: list[dict[str, object]] = []
    completed: set[tuple[float, float, float]] = set()
    stopped = False
    for condition, factors, case in candidates:
        key = _factor_key(factors)
        if key in completed:
            continue
        while True:
            if invocation_cap is not None and len(ledger) >= invocation_cap:
                stopped = True
                break
            entry = {
                "condition": condition,
                "factor_key": list(key),
                "invocation": len(ledger) + 1,
                "failure_class": "pending",
                "physical_result_present": False,
            }
            ledger.append(entry)
            result = runner(condition, case)
            if not isinstance(result, Mapping):
                result = {"failure_class": "invalid_runner_result"}
            failure_class = result.get("failure_class")
            physical_result_present = bool(
                result.get("physical_result") is True or isinstance(result.get("metrics"), Mapping)
            )
            entry["physical_result_present"] = physical_result_present
            if failure_class == "infrastructure" and physical_result_present:
                failure_class = "contradictory_failure_classification"
            elif failure_class == "physical" and not physical_result_present:
                failure_class = "contradictory_failure_classification"
            entry["failure_class"] = failure_class
            if failure_class == "infrastructure" and not physical_result_present:
                continue
            completed.add(key)
            record = dict(result)
            record["failure_class"] = failure_class
            geometry_audit = coupler_geometry_audit(case)
            record["condition"] = condition
            record["round"] = round_name
            record["factors"] = dict(factors)
            record["resolution"] = case.solver.resolution
            record["geometry_audit"] = geometry_audit
            record["scheduled_identity_audit"] = _scheduled_identity_audit(
                result,
                condition=condition,
                round_name=round_name,
                factors=factors,
                case=case,
                geometry_audit=geometry_audit,
            )
            record["candidate_audit"] = coupler_record_audit(record)
            records.append(record)
            break
        if stopped:
            break
    classification = "completed"
    if stopped:
        classification = "stopped_round2_invocation_cap" if round_name == "round2" else "stopped_invocation_cap"
    unresolved = [
        list(_factor_key(factors))
        for _, factors, _ in candidates
        if _factor_key(factors) not in completed
    ]
    return {
        "round": round_name,
        "classification": classification,
        "records": records,
        "invocation_ledger": ledger,
        "solver_invocation_count": len(ledger),
        "completed_factor_keys": [list(key) for key in sorted(completed)],
        "candidate_audits": [record["candidate_audit"] for record in records],
        "unresolved_factor_keys": unresolved,
    }


def run_screening(
    parent: DeviceCase,
    runner: Callable[[str, DeviceCase], Mapping[str, object]],
) -> dict[str, object]:
    """Execute no more than the prescribed broad and one combined R10 round."""
    first = run_round("round1", round1_candidates(parent), runner)
    first_records = tuple(first["records"])
    basin = select_crossing_basin(first_records)
    if basin is None:
        return {
            "classification": "not_run_no_valid_broad_bracket",
            "round1": first,
            "round2": {
                "round": "round2",
                "classification": "not_run_no_valid_broad_bracket",
                "records": [],
                "invocation_ledger": [],
                "solver_invocation_count": 0,
            },
            "crossing_basin": None,
            "finalist": None,
            "solver_invocation_count": first["solver_invocation_count"],
        }
    completed = {tuple(key) for key in first["completed_factor_keys"]}
    second = run_round(
        "round2",
        round2_candidates(parent, basin, completed_factor_keys=completed),
        runner,
        invocation_cap=25,
    )
    incomplete_round2 = (
        second["classification"] == "stopped_round2_invocation_cap"
        and bool(second["unresolved_factor_keys"])
    )
    selection = (
        {
            "accepted": False,
            "classification": "incomplete_round2_invocation_cap",
            "finalist": None,
            "candidate_audits": second["candidate_audits"],
            "unresolved_factor_keys": second["unresolved_factor_keys"],
        }
        if incomplete_round2 else finalist_selection_audit(second["records"])
    )
    finalist = selection["finalist"]
    return {
        "classification": (
            "not_run_screen_incomplete_round2" if incomplete_round2
            else "screening_candidate_selected" if finalist is not None
            else "not_run_screen_rejected"
        ),
        "round1": first,
        "round2": second,
        "crossing_basin": basin,
        "finalist": finalist,
        "finalist_selection": selection,
        "solver_invocation_count": first["solver_invocation_count"] + second["solver_invocation_count"],
    }


def finalist_selection_audit(records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Serialize every candidate audit and reject identity or rank ambiguity."""
    passing: list[tuple[Mapping[str, object], Mapping[str, object]]] = []
    candidate_audits = []
    for record in records:
        audit = coupler_record_audit(record)
        candidate_audits.append({
            "fingerprint": record.get("fingerprint", record.get("run_fingerprint")),
            "factors": record.get("factors"),
            "audit": audit,
        })
        if audit["accepted"] is True:
            passing.append((record, audit))
    fingerprints = [record.get("fingerprint", record.get("run_fingerprint")) for record, _ in passing]
    duplicate_fingerprints = {value for value in fingerprints if fingerprints.count(value) > 1}
    if duplicate_fingerprints:
        return {
            "accepted": False,
            "classification": "ambiguous_finalist_identity",
            "finalist": None,
            "candidate_audits": candidate_audits,
            "duplicate_fingerprints": sorted(str(value) for value in duplicate_fingerprints),
            "tie_break_order": ["imbalance", "absolute_signed_residual", "minimum_right_purity_desc", "aggregate_purity_desc", "forward_transmission_desc", "transition_length", "coupling_length", "gap_desc"],
        }
    if not passing:
        return {
            "accepted": False,
            "classification": "not_run_screen_rejected",
            "finalist": None,
            "candidate_audits": candidate_audits,
            "tie_break_order": ["imbalance", "absolute_signed_residual", "minimum_right_purity_desc", "aggregate_purity_desc", "forward_transmission_desc", "transition_length", "coupling_length", "gap_desc"],
        }

    def order(item: tuple[Mapping[str, object], Mapping[str, object]]) -> tuple[float, ...]:
        score = _mapping(item[1]["score_operands"]) or {}
        return (
            float(score["imbalance"]),
            float(score["absolute_signed_residual"]),
            -float(score["minimum_right_purity"]),
            -float(score["aggregate_purity"]),
            -float(score["forward_transmission"]),
            float(score["transition_length_um"]),
            float(score["coupling_length_um"]),
            -float(score["gap_um"]),
        )

    ordered = sorted(passing, key=order)
    tie_break_evidence = [
        {
            "fingerprint": record.get("fingerprint", record.get("run_fingerprint")),
            "score": list(order((record, audit))),
        }
        for record, audit in ordered
    ]
    if len(ordered) > 1 and order(ordered[0]) == order(ordered[1]):
        return {
            "accepted": False,
            "classification": "ambiguous_finalist_rank",
            "finalist": None,
            "candidate_audits": candidate_audits,
            "tie_break_evidence": tie_break_evidence,
            "tie_break_order": ["imbalance", "absolute_signed_residual", "minimum_right_purity_desc", "aggregate_purity_desc", "forward_transmission_desc", "transition_length", "coupling_length", "gap_desc"],
        }
    finalist = ordered[0][0]
    return {
        "accepted": True,
        "classification": "screening_candidate_selected",
        "finalist": finalist if isinstance(finalist, dict) else dict(finalist),
        "candidate_audits": candidate_audits,
        "tie_break_evidence": tie_break_evidence,
        "tie_break_order": ["imbalance", "absolute_signed_residual", "minimum_right_purity_desc", "aggregate_purity_desc", "forward_transmission_desc", "transition_length", "coupling_length", "gap_desc"],
    }


def select_finalist(records: Sequence[Mapping[str, object]]) -> dict[str, object] | None:
    """Return exactly one unambiguous highest-ranked passing R10 record."""
    selection = finalist_selection_audit(records)
    finalist = selection["finalist"]
    return finalist if isinstance(finalist, dict) else None
