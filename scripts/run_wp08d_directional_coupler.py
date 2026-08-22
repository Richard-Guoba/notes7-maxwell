"""Build the canonical WP-08D planar directional-coupler candidates."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from typing import Any, Callable, Mapping, Sequence

from experiments.maxwell_device.artifacts import (
    _fingerprint,
    producer_identity,
    publish_result,
    result_fingerprint,
    validate_source_identity,
)
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline
from experiments.maxwell_device.geometry_paths import _curvature_samples
from experiments.maxwell_device.meep_backend import (
    path_reference_structural_audit,
    solve_device,
    solver_versions,
)
from experiments.maxwell_device.qualification import (
    validate_convergence_lineage,
    validate_sensitivity_variant,
)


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
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler"
)
STUDY_ID = "wp08d-directional-coupler"
SENSITIVITY_METRICS = (
    "forward_transmission",
    "total_outgoing_power",
    "signed_residual",
    "active_reflection",
    "passive_left_return",
    "bar_right_normalized_power",
    "cross_right_normalized_power",
    "bar_right_split_fraction",
    "cross_right_split_fraction",
    "imbalance",
    "bar_right_purity",
    "cross_right_purity",
    "aggregate_purity",
    "bar_right_modal_coverage_fraction",
    "cross_right_modal_coverage_fraction",
)
FOCUSED_TEST_FILES = (
    "tests/maxwell_device/test_wp08d_case.py",
    "tests/maxwell_device/test_wp08d_four_port.py",
    "tests/maxwell_device/test_wp08d_screening.py",
    "tests/maxwell_device/test_wp08d_campaign.py",
    "tests/maxwell_device/test_wp08b_identity.py",
    "tests/maxwell_device/test_wp08b_campaign.py",
    "tests/maxwell_device/test_wp08c_campaign.py",
    "tests/maxwell_device/test_wp08_power_accounting.py",
    "tests/maxwell_device/test_artifacts.py",
)
FOCUSED_TEST_COMMAND = (
    sys.executable,
    "-m",
    "pytest",
    "-p",
    "no:cacheprovider",
    *FOCUSED_TEST_FILES,
    "-q",
)
FOCUSED_TEST_ENVIRONMENT = {
    "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss",
    "PYTHONDONTWRITEBYTECODE": "1",
    "MPLCONFIGDIR": "/tmp/wp08d-preflight-mpl",
}
AUTHORITATIVE_PRIOR_ROOT_LAYOUT = (
    ("original-captured", "captured-solver-output"),
    ("original-executions", "execution-history"),
    ("original-preflight", "preflight"),
    ("original-results", "wp08d-directional-coupler"),
    ("original-round1", "screen-round1"),
    ("original-round2", "screen-round2"),
    ("recovery-v2", "recovery-native-epsilon-v2"),
    ("recovery-v3", "recovery-basin-selector-v3"),
)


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


def coupler_geometry_audit(
    case: DeviceCase, *, allow_sensitivity_cell_change: bool = False
) -> dict[str, object]:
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
    sensitivity_cell_adjustment_accepted = (
        allow_sensitivity_cell_change
        and cell is not None
        and all(math.isfinite(dimension) and dimension > 0.0 for dimension in cell)
    )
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
        fixed_cell_accepted or sensitivity_cell_adjustment_accepted,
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
        "sensitivity_cell_adjustment_accepted": sensitivity_cell_adjustment_accepted,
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


def coupler_record_audit(
    record: Mapping[str, object], *, expected_resolution: int = R10_RESOLUTION
) -> dict[str, object]:
    """Fail closed on every physical, modal, geometry, and lineage gate."""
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
    if record.get("resolution") != expected_resolution:
        failures.append(f"record is not the scheduled R{expected_resolution}")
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
    elif len(normalized_ports) == len(PHYSICAL_PORTS) and incident is not None:
        physical_transmission = normalized_ports["bar_right"] + normalized_ports["cross_right"]
        physical_total = sum(normalized_ports.values())
        physical_residual = 1.0 - physical_total
        if not math.isclose(residual, physical_residual, abs_tol=1e-12):
            failures.append("signed residual does not match raw physical flux")
        if not math.isclose(transmission, physical_transmission, abs_tol=1e-12):
            failures.append("forward transmission does not match raw physical flux")
        normalized_total_outgoing = total_outgoing / incident
        if not math.isclose(normalized_total_outgoing, physical_total, abs_tol=1e-12):
            failures.append("total outgoing power does not match raw physical flux")
        if abs(residual) > 0.02:
            failures.append("absolute signed residual exceeds 0.02")
        if transmission > 1.0 or normalized_total_outgoing > 1.0:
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


def basin_record_audit(
    record: Mapping[str, object], *, expected_resolution: int = R10_RESOLUTION
) -> dict[str, object]:
    """Apply broad-basin eligibility while retaining every non-imbalance gate."""
    audit = coupler_record_audit(record, expected_resolution=expected_resolution)
    failures = [
        reason
        for reason in audit["exclusion_reasons"]
        if reason != "right-output imbalance exceeds 0.02"
    ]
    return {**audit, "accepted": not failures, "exclusion_reasons": failures}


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
        audit = basin_record_audit(record)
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
    *args: object, invocation_cap: int | None = None,
) -> dict[str, object]:
    """Run a bounded schedule with an append-only ledger and infra-only retries."""
    if len(args) == 3:  # Task 3 compatibility: round_name, candidates, runner.
        round_name, candidates, runner = args
        source_identity = None
    elif len(args) == 5:  # Published Task 4 interface: parent, round_name, candidates, source, runner.
        parent, round_name, candidates, source_identity, runner = args
        if not isinstance(parent, DeviceCase):
            raise TypeError("run_round parent must be a DeviceCase")
        validate_source_identity(dict(source_identity) if isinstance(source_identity, Mapping) else {})
    else:
        raise TypeError("run_round expects either 3 legacy arguments or 5 source-pinned arguments")
    if not isinstance(round_name, str) or not isinstance(candidates, Sequence) or not callable(runner):
        raise TypeError("run_round arguments are invalid")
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
            elif source_identity is not None and result.get("source_identity") != source_identity:
                result = {**result, "failure_class": "source_identity_mismatch"}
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


def _frozen_finalist(
    finalist_case: DeviceCase,
    screening: Mapping[str, object],
    source_identity: Mapping[str, object],
) -> tuple[DeviceCase, dict[str, object]] | None:
    """Rebuild and authenticate the sole R10 finalist before any official solve."""
    selection = _mapping(screening.get("finalist_selection"))
    finalist = _mapping(screening.get("finalist"))
    if selection is not None and selection.get("accepted") is not True:
        return None
    if finalist is None:
        return None
    if screening.get("classification") != "screening_candidate_selected":
        return None
    factors = _mapping(finalist.get("factors"))
    geometry = _mapping(finalist.get("geometry_audit"))
    recorded_source = _mapping(finalist.get("source_identity"))
    if factors is None or geometry is None or recorded_source is None:
        return None
    try:
        source = validate_source_identity(dict(source_identity))
        if dict(recorded_source) != source:
            return None
        rebuilt = _r10_case(candidate_case(load_parent(), **{
            name: float(factors[name])
            for name in ("gap_um", "coupling_length_um", "transition_length_um")
        }))
        rebuilt_geometry = coupler_geometry_audit(rebuilt)
        if rebuilt_geometry != dict(geometry):
            return None
        if _r10_case(finalist_case).canonical_record() != rebuilt.canonical_record():
            return None
        expected = screening_fingerprint(rebuilt, factors, source, rebuilt_geometry)
        if finalist.get("fingerprint", finalist.get("run_fingerprint")) != expected:
            return None
        if coupler_record_audit(finalist)["accepted"] is not True:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return rebuilt, dict(finalist)


def _absolute_path(path: str | Path) -> Path:
    """Return an absolute lexical path without resolving away symlinks."""
    return Path(os.path.abspath(os.fspath(path)))


def _require_symlink_free(path: Path, label: str) -> None:
    """Reject links in the target and every existing ancestor/component."""
    absolute = _absolute_path(path)
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            raise ValueError(f"{label} contains a symlink: {component}")


def _canonical_manifest_path(value: object) -> bool:
    """Accept one canonical POSIX relative file name, never an alias or escape."""
    if not isinstance(value, str) or not value or "\\" in value:
        return False
    relative = PurePosixPath(value)
    return (
        not relative.is_absolute()
        and len(relative.parts) == 1
        and relative.parts[0] not in {".", ".."}
        and relative.as_posix() == value
    )


def _execution_id(execution: Mapping[str, object]) -> str:
    """Recompute the repository execution ID from the pre-location identity."""
    identity = {
        key: value
        for key, value in execution.items()
        if key not in {"execution_id", "execution_history_path"}
    }
    return _fingerprint(identity)[:20]


def _validate_execution(
    execution: Mapping[str, object],
    *,
    output: Path,
    stage: str,
    source: Mapping[str, object],
    label: str,
    condition: str | None = None,
    case_id: str | None = None,
    candidate_fingerprint: str | None = None,
    resolution: int | None = None,
) -> tuple[Path, str]:
    """Authenticate one canonical aggregation or per-bundle execution history."""
    source_sha256 = _fingerprint(dict(source))
    if (
        execution.get("stage") != stage
        or execution.get("source_identity") != dict(source)
        or execution.get("source_identity_sha256") != source_sha256
    ):
        raise ValueError(f"{label} execution stage/source identity is invalid")
    expected_optional = {
        "condition": condition,
        "case_id": case_id,
        "candidate_fingerprint": candidate_fingerprint,
        "resolution": resolution,
    }
    for name, expected in expected_optional.items():
        if expected is not None and execution.get(name) != expected:
            raise ValueError(f"{label} execution {name.replace('_', ' ')} is invalid")
    execution_id = execution.get("execution_id")
    if not isinstance(execution_id, str) or execution_id != _execution_id(execution):
        raise ValueError(f"{label} execution ID is invalid")
    history = _absolute_path(output / "execution-history" / f"{execution_id}.json")
    declared_history = execution.get("execution_history_path")
    if not isinstance(declared_history, str) or declared_history != str(history):
        raise ValueError(f"{label} execution history path is invalid")
    _require_symlink_free(history, f"{label} execution history")
    if not history.is_file():
        raise ValueError(f"{label} execution history is missing")
    history_bytes = history.read_bytes()
    if json.loads(history_bytes) != dict(execution):
        raise ValueError(f"{label} execution history mismatch")
    return history, hashlib.sha256(history_bytes).hexdigest()


def _validate_bundle(
    root: Path,
    case: DeviceCase,
    versions: Mapping[str, str],
    source_identity: Mapping[str, object],
    *,
    parent_case: str | None = None,
    candidate_fingerprint: str,
    expected_stage: str,
    expected_condition: str,
    expected_case_id: str,
) -> dict[str, object]:
    """Validate an already-published result bundle without ever repairing it."""
    required = {
        "input.json", "result.json", "fields.npz", "permittivity.png",
        "field_ez_magnitude.png", "solver.log", "run-metadata.log",
    }
    root = _absolute_path(root)
    _require_symlink_free(root, "WP-08D bundle")
    for component in root.rglob("*") if root.is_dir() else ():
        if component.is_symlink():
            raise ValueError(f"WP-08D bundle contains a symlink: {component}")
    if root.parent.name != expected_case_id:
        raise ValueError(f"WP-08D bundle case directory mismatch: {root}")
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file() or not root.is_dir():
        raise ValueError(f"WP-08D bundle is incomplete: {root}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not all((root / name).is_file() for name in required):
        raise ValueError(f"WP-08D bundle lacks required evidence: {root}")
    observed_input = json.loads((root / "input.json").read_text(encoding="utf-8"))
    result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    if case.case_id != expected_case_id or result.get("case_id") != expected_case_id:
        raise ValueError(f"WP-08D bundle result case identity mismatch: {root}")
    if observed_input != case.canonical_record():
        raise ValueError(f"WP-08D bundle canonical input mismatch: {root}")
    source = validate_source_identity(result.get("source_identity"))
    source_sha256 = _fingerprint(source)
    if (
        source != dict(source_identity)
        or manifest.get("source_identity") != source
        or result.get("source_identity_sha256") != source_sha256
        or manifest.get("source_identity_sha256") != source_sha256
    ):
        raise ValueError(f"WP-08D bundle source identity mismatch: {root}")
    if (
        result.get("resolution") != case.solver.resolution
        or manifest.get("resolution") != case.solver.resolution
    ):
        raise ValueError(f"WP-08D bundle resolution mismatch: {root}")
    if result.get("study_id") != STUDY_ID or manifest.get("study_id") != STUDY_ID:
        raise ValueError(f"WP-08D bundle study identity mismatch: {root}")
    if result.get("parent_case") != parent_case or manifest.get("parent_case") != parent_case:
        raise ValueError(f"WP-08D bundle parent identity mismatch: {root}")
    if result.get("solver_versions") != dict(versions):
        raise ValueError(f"WP-08D bundle solver version mismatch: {root}")
    if manifest.get("execution") != result.get("execution"):
        raise ValueError(f"WP-08D bundle manifest execution identity mismatch: {root}")
    expected_identity = {
        "stage": expected_stage,
        "condition": expected_condition,
        "case_id": expected_case_id,
        "candidate_fingerprint": candidate_fingerprint,
        "resolution": case.solver.resolution,
    }
    for name, expected in expected_identity.items():
        if result.get(name) != expected or manifest.get(name) != expected:
            raise ValueError(f"WP-08D bundle {name.replace('_', ' ')} mismatch: {root}")
    fingerprint = result_fingerprint(
        case=case, resolution=case.solver.resolution, solver_versions=versions,
        source_identity=source, study_id=STUDY_ID, parent_case=parent_case,
    )
    if root.name != fingerprint or manifest.get("fingerprint") != fingerprint:
        raise ValueError(f"WP-08D bundle fingerprint mismatch: {root}")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise ValueError(f"WP-08D bundle manifest entries are missing: {root}")
    names: set[str] = set()
    for item in files:
        if not isinstance(item, Mapping):
            raise ValueError(f"WP-08D bundle manifest entry is malformed: {root}")
        relative = item.get("path")
        if not _canonical_manifest_path(relative):
            raise ValueError(f"WP-08D bundle manifest path is invalid: {relative}")
        if str(relative) in names:
            raise ValueError(f"WP-08D bundle manifest path is duplicated: {relative}")
        names.add(str(relative))
        path = root / str(relative)
        _require_symlink_free(path, "WP-08D bundle manifest path")
        if (
            not path.is_file() or path.stat().st_size != item.get("bytes")
            or hashlib.sha256(path.read_bytes()).hexdigest() != item.get("sha256")
        ):
            raise ValueError(f"WP-08D bundle manifest hash mismatch: {path}")
    if not required.issubset(names):
        raise ValueError(f"WP-08D bundle manifest lacks required evidence: {root}")
    actual_names = {
        path.name for path in root.iterdir() if path.is_file() and path != manifest_path
    }
    if names != actual_names:
        raise ValueError(f"WP-08D bundle manifest inventory mismatch: {root}")
    execution = _mapping(result.get("execution"))
    if execution is None:
        raise ValueError(f"WP-08D bundle producer execution history is missing: {root}")
    output = root.parent.parent
    _, history_sha256 = _validate_execution(
        execution,
        output=output,
        stage=expected_stage,
        source=source,
        condition=expected_condition,
        case_id=expected_case_id,
        candidate_fingerprint=candidate_fingerprint,
        resolution=case.solver.resolution,
        label="WP-08D bundle producer",
    )
    if (
        result.get("execution_history_sha256") != history_sha256
        or manifest.get("execution_history_sha256") != history_sha256
    ):
        raise ValueError(f"WP-08D bundle producer execution history hash mismatch: {root}")
    if result.get("ranking", {}).get("candidate_fingerprint") != candidate_fingerprint:
        raise ValueError(f"WP-08D bundle candidate fingerprint mismatch: {root}")
    if result.get("ranking", {}).get("stage") != expected_stage:
        raise ValueError(f"WP-08D bundle stage mismatch: {root}")
    return {
        "case_id": result.get("case_id"), "resolution": result.get("resolution"),
        "stage": expected_stage, "condition": expected_condition,
        "candidate_fingerprint": candidate_fingerprint,
        "metrics": result.get("metrics"), "result_path": str(root),
        "source_identity": source, "producer_execution": dict(execution),
        "result_fingerprint": fingerprint, "bundle_verified": True,
    }


def _load_validated_bundle(
    result_path: str | Path, case: DeviceCase, versions: Mapping[str, str],
    source_identity: Mapping[str, object], *, parent_case: str | None,
    candidate_fingerprint: str, expected_stage: str, expected_condition: str,
    expected_case_id: str,
) -> dict[str, object]:
    """Reopen immutable raw evidence; cached nested audit booleans are never inputs."""
    raw_path = os.fspath(result_path)
    canonical_path = os.path.abspath(raw_path)
    if not isinstance(raw_path, str) or raw_path != canonical_path:
        raise ValueError("WP-08D bundle path is not canonical")
    root = Path(canonical_path)
    _require_symlink_free(root, "WP-08D bundle load path")
    validated = _validate_bundle(root, case, versions, source_identity,
        parent_case=parent_case, candidate_fingerprint=candidate_fingerprint,
        expected_stage=expected_stage, expected_condition=expected_condition,
        expected_case_id=expected_case_id)
    return validated


def _convergence_record(
    raw: Mapping[str, object],
    *,
    case: DeviceCase,
    factors: Mapping[str, object],
    source_identity: Mapping[str, object],
    run_fingerprint: str,
    allow_sensitivity_cell_change: bool = False,
    stage: str = "convergence",
    condition: str | None = None,
) -> dict[str, object]:
    """Bind a runner response to its scheduled official parent rather than its labels."""
    record = dict(raw)
    supplied_source = _mapping(record.get("source_identity"))
    identity_failures = []
    if supplied_source is not None and dict(supplied_source) != dict(source_identity):
        identity_failures.append("runner source identity does not match the frozen producer")
    supplied_resolution = record.get("resolution")
    if supplied_resolution is not None and supplied_resolution != case.solver.resolution:
        identity_failures.append("runner resolution does not match official convergence resolution")
    record.update(
        stage=stage,
        condition=condition or f"{stage}-r{case.solver.resolution}",
        resolution=case.solver.resolution,
        factors=dict(factors),
        geometry_audit=coupler_geometry_audit(
            case, allow_sensitivity_cell_change=allow_sensitivity_cell_change
        ),
        source_identity=dict(source_identity),
        fingerprint=run_fingerprint,
        run_fingerprint=run_fingerprint,
        runner_identity_failures=identity_failures,
        bundle_verified=record.get("bundle_verified", True),
    )
    audit = coupler_record_audit(record, expected_resolution=case.solver.resolution)
    if identity_failures:
        audit["accepted"] = False
        audit["exclusion_reasons"] = [*audit["exclusion_reasons"], *identity_failures]
    if record["bundle_verified"] is not True:
        audit["accepted"] = False
        audit["exclusion_reasons"] = [*audit["exclusion_reasons"], "official bundle manifest is unverified"]
    record["candidate_audit"] = audit
    return record


def run_convergence(
    finalist_case: DeviceCase,
    screening: Mapping[str, object],
    source_identity: Mapping[str, object],
    runner: Callable[[DeviceCase], Mapping[str, object]],
) -> dict[str, object]:
    """Run only the official R10/R14/R18 triplet for one authenticated finalist."""
    frozen = _frozen_finalist(finalist_case, screening, source_identity)
    if frozen is None:
        return {
            "case_id": finalist_case.case_id,
            "classification": "not_run_screen_rejected",
            "records": [],
            "failures": ["screening does not contain one selected authenticated finalist"],
            "eligible_for_sensitivity": False,
        }
    r10, finalist = frozen
    levels = [
        r10.model_copy(update={"solver": r10.solver.model_copy(update={"resolution": resolution})})
        for resolution in (10, 14, 18)
    ]
    lineage = validate_convergence_lineage(levels, source_identity)
    factors = dict(_mapping(finalist.get("factors")) or {})
    records = []
    for level, identity in zip(levels, lineage["runs"]):
        raw = runner(level)
        if not isinstance(raw, Mapping):
            raw = {"metrics": {}}
        records.append(_convergence_record(
            raw,
            case=level,
            factors=factors,
            source_identity=source_identity,
            run_fingerprint=str(identity["run_fingerprint"]),
        ))
    transmissions = [_number(_mapping(record.get("metrics")).get("total_transmission"))
                     if _mapping(record.get("metrics")) is not None else None for record in records]
    drift = None if transmissions[1] is None or transmissions[2] is None else abs(transmissions[2] - transmissions[1])
    failures = []
    for record in records:
        audit = _mapping(record.get("candidate_audit")) or {}
        failures.extend(f"R{record['resolution']}: {reason}" for reason in audit.get("exclusion_reasons", []))
    if (
        drift is None
        or not math.isfinite(drift)
        or drift > 0.02
    ):
        failures.append("R14-to-R18 forward transmission drift exceeds 0.02 or is unavailable")
    failures = list(dict.fromkeys(failures))
    return {
        "case_id": r10.case_id,
        "screening_finalist_fingerprint": finalist["fingerprint"],
        "convergence_identity": lineage,
        "records": records,
        "r14_to_r18_transmission_drift": drift,
        "failures": failures,
        "eligible_for_sensitivity": not failures,
        "classification": "accepted_convergence_pending_sensitivity" if not failures else "rejected_convergence",
    }


def sensitivity_variants(parent: DeviceCase) -> tuple[tuple[str, str, DeviceCase], ...]:
    """Build exactly the six allowed R18 one-factor sensitivity cases."""
    cell = parent.boundaries.cell_size_um
    if parent.solver.resolution != 18 or cell is None:
        raise ValueError("sensitivity requires an R18 parent with an explicit cell")

    def boundary_variant(factor: str, value: float) -> DeviceCase:
        field = "pml_um" if factor == "pml" else "padding_um"
        delta = value - float(getattr(parent.boundaries, field))
        boundaries = parent.boundaries.model_copy(update={
            field: value,
            "cell_size_um": (cell[0] + 2.0 * delta, cell[1] + 2.0 * delta),
        })
        return DeviceCase.model_validate(parent.model_copy(update={"boundaries": boundaries}).model_dump())

    def port_variant(displacement: float) -> DeviceCase:
        offsets = {port.name: displacement for port in parent.ports}
        solver = parent.solver.model_copy(update={"monitor_displacements_um": offsets})
        return DeviceCase.model_validate(parent.model_copy(update={"solver": solver}).model_dump())

    return (
        ("pml_low", "pml", boundary_variant("pml", 0.75)),
        ("pml_high", "pml", boundary_variant("pml", 1.25)),
        ("padding_low", "padding", boundary_variant("padding", 1.25)),
        ("padding_high", "padding", boundary_variant("padding", 1.75)),
        ("ports_toward_0.25um", "port", port_variant(0.25)),
        ("ports_away_0.25um", "port", port_variant(-0.25)),
    )


def _sensitivity_vector(record: Mapping[str, object]) -> dict[str, float]:
    """Extract the complete declared raw sensitivity vector without left-modal gates."""
    metrics = _mapping(record.get("metrics")) or {}
    ports = _mapping(metrics.get("physical_port_fluxes"))
    incident = _number(metrics.get("incident_flux_power"))
    outputs = _mapping(metrics.get("output_mode_purities"))
    ledgers = _mapping(metrics.get("output_modal_ledgers"))
    aggregate = _mapping(metrics.get("aggregate_modal_ledger"))
    def normalized_port(name: str) -> float | None:
        value = _number(ports.get(name)) if ports is not None else None
        return value / incident if value is not None and incident is not None and incident > 0.0 else None

    total_outgoing = _number(metrics.get("total_outgoing_power"))
    required = {
        "forward_transmission": _number(metrics.get("total_transmission")),
        "total_outgoing_power": total_outgoing / incident if total_outgoing is not None and incident is not None and incident > 0.0 else None,
        "signed_residual": _number(metrics.get("power_balance_residual")),
        "active_reflection": normalized_port("active_left"),
        "passive_left_return": normalized_port("passive_left"),
        "bar_right_normalized_power": normalized_port("bar_right"),
        "cross_right_normalized_power": normalized_port("cross_right"),
        "bar_right_purity": _number(outputs.get("bar_right")) if outputs else None,
        "cross_right_purity": _number(outputs.get("cross_right")) if outputs else None,
        "aggregate_purity": _number(aggregate.get("purity")) if aggregate else None,
        "bar_right_modal_coverage_fraction": _number(_mapping(ledgers.get("bar_right")).get("modal_coverage_fraction")) if ledgers and _mapping(ledgers.get("bar_right")) else None,
        "cross_right_modal_coverage_fraction": _number(_mapping(ledgers.get("cross_right")).get("modal_coverage_fraction")) if ledgers and _mapping(ledgers.get("cross_right")) else None,
    }
    bar = required["bar_right_normalized_power"]
    cross = required["cross_right_normalized_power"]
    transmission = required["forward_transmission"]
    required["bar_right_split_fraction"] = bar / transmission if bar is not None and transmission and transmission > 0.0 else None
    required["cross_right_split_fraction"] = cross / transmission if cross is not None and transmission and transmission > 0.0 else None
    required["imbalance"] = abs(bar - cross) / (bar + cross) if bar is not None and cross is not None and bar + cross > 0.0 else None
    unavailable = [name for name, value in required.items() if value is None or not math.isfinite(value)]
    if unavailable:
        raise ValueError("sensitivity vector metrics are unavailable: " + ", ".join(unavailable))
    return {name: float(required[name]) for name in SENSITIVITY_METRICS}


def _sensitivity_deltas(parent: Mapping[str, object], variant: Mapping[str, object]) -> dict[str, float]:
    parent_vector = _sensitivity_vector(parent)
    variant_vector = _sensitivity_vector(variant)
    deltas = {name: abs(variant_vector[name] - parent_vector[name]) for name in SENSITIVITY_METRICS}
    return deltas


def run_sensitivity(
    finalist_case: DeviceCase,
    convergence: Mapping[str, object],
    source_identity: Mapping[str, object],
    runner: Callable[[DeviceCase], Mapping[str, object]],
) -> dict[str, object]:
    """Run six complete OFAT checks only after one verified accepted R18 parent."""
    levels = [
        finalist_case.model_copy(update={"solver": finalist_case.solver.model_copy(update={"resolution": resolution})})
        for resolution in (10, 14, 18)
    ]
    expected_lineage = validate_convergence_lineage(levels, source_identity)
    records = convergence.get("records")
    if convergence.get("convergence_identity") != expected_lineage or not isinstance(records, Sequence) or len(records) != 3:
        return {"case_id": finalist_case.case_id, "classification": "not_run_parent_rejected", "records": [], "parent_failures": ["convergence lineage or official records are not verified"]}
    official = [_mapping(item) for item in records]
    if any(item is None for item in official) or [item.get("resolution") for item in official if item] != [10, 14, 18]:
        return {"case_id": finalist_case.case_id, "classification": "not_run_parent_rejected", "records": [], "parent_failures": ["official convergence grid records are incomplete"]}
    recomputed_failures = []
    for item in official:
        if item is None:
            recomputed_failures.append("official convergence record is missing")
            continue
        raw_audit = coupler_record_audit(item, expected_resolution=int(item["resolution"]))
        if raw_audit.get("accepted") is not True:
            recomputed_failures.extend(str(reason) for reason in raw_audit.get("exclusion_reasons", []))
    baseline = _mapping(records[-1])
    expected_r18 = expected_lineage["runs"][-1]["run_fingerprint"]
    if baseline is None or baseline.get("run_fingerprint") != expected_r18:
        return {"case_id": finalist_case.case_id, "classification": "not_run_parent_rejected", "records": [], "parent_failures": ["R18 parent fingerprint or manifest is unverified"]}
    r14_metrics = _mapping(official[1].get("metrics")) if official[1] else None
    r18_metrics = _mapping(official[2].get("metrics")) if official[2] else None
    r14 = _number(r14_metrics.get("total_transmission")) if r14_metrics else None
    r18 = _number(r18_metrics.get("total_transmission")) if r18_metrics else None
    drift = abs(r18 - r14) if r14 is not None and r18 is not None else None
    if recomputed_failures or drift is None or drift > 0.02:
        reasons = list(dict.fromkeys(recomputed_failures))
        if drift is None or drift > 0.02:
            reasons.append("R14-to-R18 drift is unavailable or rejected")
        return {"case_id": finalist_case.case_id, "classification": "not_run_parent_rejected", "records": [], "parent_failures": reasons}
    factors = _mapping(baseline.get("factors")) or {}
    parent = levels[-1]
    campaign_records = []
    failures: list[str] = []
    for condition, factor, variant in sensitivity_variants(parent):
        lineage = validate_sensitivity_variant(parent, variant, factor, source_identity)
        raw = runner(variant)
        if not isinstance(raw, Mapping):
            raw = {"metrics": {}}
        record = _convergence_record(
            raw,
            case=variant,
            factors=factors,
            source_identity=source_identity,
            run_fingerprint=str(lineage["run_fingerprint"]),
            allow_sensitivity_cell_change=factor in {"pml", "padding"},
            stage="sensitivity",
            condition=condition,
        )
        item_failures = list(_mapping(record["candidate_audit"]).get("exclusion_reasons", []))
        try:
            deltas = _sensitivity_deltas(baseline, record)
            item_failures.extend(
                f"sensitivity delta {name} exceeds 0.02"
                for name, value in deltas.items() if value > 0.02
            )
        except ValueError as error:
            deltas = {}
            item_failures.append(str(error))
        item_failures = list(dict.fromkeys(item_failures))
        failures.extend(f"{condition}: {failure}" for failure in item_failures)
        campaign_records.append({
            "condition": condition,
            "factor": factor,
            "lineage": lineage,
            "result": record,
            "comparison": {"deltas": deltas, "failures": item_failures, "accepted": not item_failures},
        })
    return {
        "case_id": parent.case_id,
        "physical_parent_fingerprint": expected_lineage["parent_fingerprint"],
        "r18_parent_run_fingerprint": expected_r18,
        "records": campaign_records,
        "failures": failures,
        "classification": "qualified" if not failures else "rejected_sensitivity",
    }


def _write_json(path: Path, record: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _read_regular_evidence(path: Path, label: str) -> bytes:
    """Read one explicit evidence file without following any linked component."""
    absolute = _absolute_path(path)
    _require_symlink_free(absolute, label)
    if not absolute.is_file():
        raise ValueError(f"{label} must be an existing regular file: {absolute}")
    evidence = absolute.read_bytes()
    _require_symlink_free(absolute, label)
    if not absolute.is_file():
        raise ValueError(f"{label} ceased to be a regular file: {absolute}")
    return evidence


def _finite_json_record(evidence: bytes, label: str) -> object:
    """Decode strict finite UTF-8 JSON for retained evidence contracts."""
    def reject_constant(value: str) -> object:
        raise ValueError(f"{label} must contain finite JSON, not {value}")

    try:
        record = json.loads(evidence.decode("utf-8"), parse_constant=reject_constant)
    except UnicodeDecodeError as error:
        raise ValueError(f"{label} must be UTF-8 JSON") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"{label} is invalid JSON") from error

    def finite(value: object) -> bool:
        if isinstance(value, float):
            return math.isfinite(value)
        if isinstance(value, Mapping):
            return all(finite(key) and finite(item) for key, item in value.items())
        if isinstance(value, list):
            return all(finite(item) for item in value)
        return True

    if not finite(record):
        raise ValueError(f"{label} must contain finite JSON")
    return record


def _canonical_inventory_relative(value: object) -> bool:
    if not isinstance(value, str) or not value or "\\" in value:
        return False
    relative = PurePosixPath(value)
    return (
        not relative.is_absolute()
        and all(part not in {"", ".", ".."} for part in relative.parts)
        and relative.as_posix() == value
    )


def _authoritative_prior_roots(output: Path) -> list[dict[str, str]]:
    """Derive the one fixed prior-root set from the nearest campaign root."""
    absolute_output = _absolute_path(output)
    for campaign_root in (absolute_output.parent, *absolute_output.parent.parents):
        candidates = [
            (name, campaign_root / relative)
            for name, relative in AUTHORITATIVE_PRIOR_ROOT_LAYOUT
        ]
        if not all(path.is_dir() for _, path in candidates):
            continue
        roots = []
        for name, path in candidates:
            _require_symlink_free(path, f"authoritative prior root {name}")
            roots.append({"name": name, "path": str(path)})
        return roots
    raise ValueError(
        "campaign output does not identify all eight authoritative prior roots"
    )


def _paths_overlap(first: Path, second: Path) -> bool:
    first = _absolute_path(first)
    second = _absolute_path(second)
    return (
        first == second
        or first.is_relative_to(second)
        or second.is_relative_to(first)
    )


def _require_outside_prior_roots(
    path: Path, roots: Sequence[Mapping[str, str]], label: str
) -> None:
    absolute = _absolute_path(path)
    for root in roots:
        prior = _absolute_path(root["path"])
        if _paths_overlap(absolute, prior):
            raise ValueError(f"{label} must be outside prior roots")


def _prior_inventory_files(
    roots: Sequence[Mapping[str, str]],
) -> list[dict[str, object]]:
    files: list[dict[str, object]] = []
    for root in roots:
        name = root["name"]
        path = _absolute_path(root["path"])
        _require_symlink_free(path, f"prior root {name}")
        if not path.is_dir():
            raise ValueError(f"prior root {name} is no longer a directory")
        for candidate in sorted(path.rglob("*")):
            _require_symlink_free(candidate, f"prior root {name} inventory path")
            if not candidate.is_file():
                continue
            relative = candidate.relative_to(path).as_posix()
            if not _canonical_inventory_relative(relative):
                raise ValueError("prior evidence inventory path is invalid")
            contents = candidate.read_bytes()
            files.append(
                {
                    "root": name,
                    "path": relative,
                    "bytes": len(contents),
                    "sha256": hashlib.sha256(contents).hexdigest(),
                }
            )
    if not files:
        raise ValueError("prior evidence inventory files list must not be empty")
    return files


def _prior_evidence_inventory(output: Path) -> dict[str, object]:
    roots = _authoritative_prior_roots(output)
    files = _prior_inventory_files(roots)
    return {
        "schema_version": 1,
        "evidence_kind": "wp08d-prior-evidence-inventory",
        "roots": roots,
        "files": files,
        "aggregate_sha256": _fingerprint({"roots": roots, "files": files}),
    }


def _validate_prior_evidence_inventory(
    evidence: bytes, output: Path
) -> dict[str, object]:
    """Authenticate the declared named roots, exact file set, and aggregate."""
    record = _finite_json_record(evidence, "prior evidence inventory")
    if not isinstance(record, Mapping):
        raise ValueError("prior evidence inventory must be an object")
    if (
        type(record.get("schema_version")) is not int
        or record.get("schema_version") != 1
        or record.get("evidence_kind") != "wp08d-prior-evidence-inventory"
    ):
        raise ValueError("prior evidence inventory schema is invalid")
    raw_roots = record.get("roots")
    if not isinstance(raw_roots, list) or not raw_roots:
        raise ValueError("prior evidence inventory roots are invalid")
    expected_roots = _authoritative_prior_roots(output)
    if record.get("roots") != expected_roots:
        raise ValueError("prior evidence inventory does not name authoritative roots")
    expected = _prior_evidence_inventory(output)
    if record.get("files") != expected["files"]:
        raise ValueError("prior evidence inventory file set or hash is stale")
    if record.get("aggregate_sha256") != expected["aggregate_sha256"]:
        raise ValueError("prior evidence inventory aggregate is invalid")
    if set(record) != {
        "schema_version",
        "evidence_kind",
        "roots",
        "files",
        "aggregate_sha256",
    }:
        raise ValueError("prior evidence inventory contains unsupported fields")
    return dict(record)


def _pytest_outcome(raw_log: bytes) -> dict[str, int]:
    if not raw_log:
        raise ValueError("focused test raw log must be nonempty")
    try:
        text = raw_log.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("focused test raw log must be UTF-8") from error
    if not text.strip():
        raise ValueError("focused test raw log must be nonempty")
    terminal_lines = text.rstrip("\r\n").splitlines()
    terminal = terminal_lines[-1]
    footer = re.fullmatch(
        r"Elapsed run time = (?P<seconds>(?:0|[1-9]\d*)\.\d+) s",
        terminal,
    )
    if footer is not None:
        seconds = float(footer.group("seconds"))
        if not math.isfinite(seconds) or seconds < 0.0 or len(terminal_lines) < 2:
            raise ValueError(
                "focused test raw log lacks a complete terminal pytest summary"
            )
        terminal = terminal_lines[-2]
        if terminal == "":
            if len(terminal_lines) < 3:
                raise ValueError(
                    "focused test raw log lacks a complete terminal pytest summary"
                )
            terminal = terminal_lines[-3]
    component = (
        r"\d+\s+(?:passed|failed|errors?|warnings?|skipped|deselected|xfailed|xpassed)"
    )
    match = re.fullmatch(
        rf"(?P<counts>{component}(?:,\s+{component})*)\s+"
        r"in\s+\d+(?:\.\d+)?s(?:\s+\([^()\r\n]+\))?",
        terminal,
    )
    if match is None:
        raise ValueError("focused test raw log lacks a complete terminal pytest summary")
    labels = {
        "passed": "passed",
        "failed": "failed",
        "error": "error",
        "errors": "error",
        "warning": "warning",
        "warnings": "warning",
    }
    counts = {
        labels[label]: int(count)
        for count, label in re.findall(r"(\d+)\s+([a-z]+)", match.group("counts"))
        if label in labels
    }
    return {
        "passed": counts.get("passed", 0),
        "failed": counts.get("failed", 0),
        "errors": counts.get("error", 0),
        "warnings": counts.get("warning", 0),
    }


def _focused_test_record(
    raw_log: bytes, exit_code: int, source: Mapping[str, object]
) -> dict[str, object]:
    outcome = _pytest_outcome(raw_log)
    if (
        type(exit_code) is not int
        or exit_code != 0
        or outcome["passed"] <= 0
        or outcome["failed"] != 0
        or outcome["errors"] != 0
        or outcome["warnings"] != 0
    ):
        raise ValueError("focused test evidence must record a successful run")
    source_record = dict(source)
    return {
        "schema_version": 2,
        "evidence_kind": "wp08d-focused-test-result",
        "source_identity": source_record,
        "source_identity_sha256": _fingerprint(source_record),
        "argv": list(FOCUSED_TEST_COMMAND),
        "environment": dict(FOCUSED_TEST_ENVIRONMENT),
        "working_directory": str(PROJECT_ROOT),
        "selected_test_files": list(FOCUSED_TEST_FILES),
        "exit_code": exit_code,
        "outcome": outcome,
        "raw_log": _evidence_metadata("focused-tests.raw.log", raw_log),
    }


def _validate_focused_test_evidence(
    record_bytes: bytes,
    raw_log: bytes,
    source: Mapping[str, object],
) -> dict[str, object]:
    record = _finite_json_record(record_bytes, "focused test record")
    if not isinstance(record, Mapping):
        raise ValueError("focused test record must be an object")
    expected_fields = {
        "schema_version",
        "evidence_kind",
        "source_identity",
        "source_identity_sha256",
        "argv",
        "environment",
        "working_directory",
        "selected_test_files",
        "exit_code",
        "outcome",
        "raw_log",
    }
    if set(record) != expected_fields:
        raise ValueError("focused test record fields are invalid")
    if (
        type(record.get("schema_version")) is not int
        or record.get("schema_version") != 2
        or record.get("evidence_kind") != "wp08d-focused-test-result"
    ):
        raise ValueError("focused test record schema is invalid")
    source_record = dict(source)
    if (
        record.get("source_identity") != source_record
        or record.get("source_identity_sha256") != _fingerprint(source_record)
        or source_record.get("git_clean") is not True
    ):
        raise ValueError("focused test source identity does not match clean producer")
    if record.get("selected_test_files") != list(FOCUSED_TEST_FILES):
        raise ValueError("focused test selected test files are invalid")
    if record.get("argv") != list(FOCUSED_TEST_COMMAND):
        raise ValueError("focused test argv is invalid")
    if record.get("environment") != FOCUSED_TEST_ENVIRONMENT:
        raise ValueError("focused test environment is invalid")
    if record.get("working_directory") != str(PROJECT_ROOT):
        raise ValueError("focused test working directory is invalid")
    outcome = _pytest_outcome(raw_log)
    if record.get("outcome") != outcome:
        raise ValueError("focused test outcome is inconsistent with raw log")
    if (
        type(record.get("exit_code")) is not int
        or record.get("exit_code") != 0
        or outcome["passed"] <= 0
        or outcome["failed"] != 0
        or outcome["errors"] != 0
        or outcome["warnings"] != 0
    ):
        raise ValueError("focused test evidence must record a successful run")
    if record.get("raw_log") != _evidence_metadata(
        "focused-tests.raw.log", raw_log
    ):
        raise ValueError("focused test raw log hash or byte count is invalid")
    return dict(record)


def _evidence_metadata(relative: str, evidence: bytes) -> dict[str, object]:
    return {
        "path": relative,
        "bytes": len(evidence),
        "sha256": hashlib.sha256(evidence).hexdigest(),
    }


def _prepare_preflight_evidence(
    evidence_output: Path,
    output: Path,
) -> int:
    """Run the pinned matrix and create one source-bound input package."""
    campaign_output = _absolute_path(output)
    destination = _absolute_path(evidence_output)
    _require_symlink_free(campaign_output, "campaign output")
    _require_symlink_free(destination, "preflight evidence output")
    if destination.exists():
        raise ValueError("preflight evidence output must not already exist")
    inventory = _prior_evidence_inventory(campaign_output)
    roots = inventory["roots"]
    assert isinstance(roots, list)
    _require_outside_prior_roots(campaign_output, roots, "campaign output")
    _require_outside_prior_roots(destination, roots, "preflight evidence output")
    source = producer_identity(require_clean=True)
    destination.mkdir(parents=True)
    raw_path = destination / "focused-tests.raw.log"
    with raw_path.open("xb") as raw_stream:
        completed = subprocess.run(
            FOCUSED_TEST_COMMAND,
            cwd=PROJECT_ROOT,
            env=FOCUSED_TEST_ENVIRONMENT,
            stdout=raw_stream,
            stderr=subprocess.STDOUT,
            check=False,
        )
        raw_stream.flush()
        os.fsync(raw_stream.fileno())
    raw_log = _read_regular_evidence(raw_path, "focused test raw log")
    if producer_identity(require_clean=True) != source:
        raise ValueError("focused test source identity changed during execution")
    focused_record = _focused_test_record(raw_log, completed.returncode, source)
    _write_json(destination / "focused-test-record.json", focused_record)
    _write_json(destination / "prior-evidence-inventory.json", inventory)
    return 0


def _execution(
    output: Path,
    stage: str,
    source_identity: Mapping[str, object],
    *,
    condition: str | None = None,
    case_id: str | None = None,
    candidate_fingerprint: str | None = None,
    resolution: int | None = None,
) -> dict[str, object]:
    identity = {
        "stage": stage, "created_ns": time.time_ns(),
        "interpreter": str(Path(sys.executable).resolve()), "cwd": str(Path.cwd().resolve()),
        "argv": list(sys.argv), "source_identity": dict(source_identity),
        "source_identity_sha256": _fingerprint(dict(source_identity)),
    }
    optional = {
        "condition": condition,
        "case_id": case_id,
        "candidate_fingerprint": candidate_fingerprint,
        "resolution": resolution,
    }
    identity.update({name: value for name, value in optional.items() if value is not None})
    identity["execution_id"] = _fingerprint(identity)[:20]
    history = _absolute_path(output / "execution-history" / f"{identity['execution_id']}.json")
    identity["execution_history_path"] = str(history)
    _write_json(history, identity)
    return identity


def _manifest_tree(root: Path, *, metadata: Mapping[str, object]) -> Path:
    manifest = root / "campaign-manifest.json"
    files = [
        {"path": str(path.relative_to(root)), "bytes": path.stat().st_size,
         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in sorted(root.rglob("*")) if path.is_file() and path != manifest
    ]
    _write_json(manifest, {"schema_version": 1, **dict(metadata), "files": files})
    return manifest


def _publish_stage(
    output: Path, stage: str, source: Mapping[str, object], summary: Mapping[str, object],
    *, predecessor: Mapping[str, object] | None = None,
    retained_files: Mapping[str, bytes] | None = None,
) -> Path:
    execution = _execution(output, stage, source)
    root = output / stage / str(execution["execution_id"])
    record = {
        "schema_version": 1, "stage": stage, "source_identity": dict(source),
        "source_identity_sha256": _fingerprint(dict(source)),
        "execution": execution, "aggregation_execution_id": execution["execution_id"],
        "classification": summary.get("classification"), "summary": dict(summary),
    }
    if predecessor is not None:
        record["predecessor_summary"] = dict(predecessor)
    _write_json(root / "summary.json", record)
    for relative, contents in (retained_files or {}).items():
        if (
            not _canonical_manifest_path(relative)
            or relative in {"summary.json", "campaign-manifest.json"}
            or not isinstance(contents, bytes)
        ):
            raise ValueError("retained stage evidence is invalid")
        (root / relative).write_bytes(contents)
    _manifest_tree(root, metadata={
        "stage": stage,
        "source_identity": dict(source),
        "source_identity_sha256": _fingerprint(dict(source)),
        "execution": execution,
    })
    return root / "summary.json"


_STAGE_PREDECESSOR = {
    "preflight": None,
    "screen-round1": "preflight",
    "screen-round2": "screen-round1",
    "convergence": "screen-round2",
    "sensitivity": "convergence",
}


def _one_stage_summary(output: Path, stage: str) -> Path:
    stage_root = _absolute_path(output / stage)
    _require_symlink_free(stage_root, f"{stage} stage root")
    roots = sorted(stage_root.glob("*/summary.json"))
    if len(roots) != 1:
        raise ValueError(f"{stage} requires exactly one immutable prior summary")
    return roots[0]


def _validate_stage_summary(
    output: Path,
    stage: str,
    source: Mapping[str, object],
    path: Path,
    seen: set[Path],
) -> tuple[dict[str, object], dict[str, object]]:
    path = _absolute_path(path)
    if path in seen:
        raise ValueError(f"{stage} predecessor cycle is invalid")
    seen.add(path)
    expected_path = _absolute_path(output / stage / path.parent.name / "summary.json")
    if path != expected_path:
        raise ValueError(f"{stage} summary path is not canonical")
    _require_symlink_free(path, f"{stage} summary")
    root = path.parent
    manifest = root / "campaign-manifest.json"
    _require_symlink_free(manifest, f"{stage} summary manifest")
    if not manifest.is_file():
        raise ValueError(f"{stage} summary manifest is missing")
    manifest_record = json.loads(manifest.read_text(encoding="utf-8"))
    source_sha256 = _fingerprint(dict(source))
    if (
        manifest_record.get("stage") != stage
        or manifest_record.get("source_identity") != dict(source)
        or manifest_record.get("source_identity_sha256") != source_sha256
    ):
        raise ValueError(f"{stage} summary source identity is stale")
    files = manifest_record.get("files")
    if not isinstance(files, list):
        raise ValueError(f"{stage} summary manifest entries are missing")
    if "summary.json" not in {item.get("path") for item in files if isinstance(item, Mapping)}:
        raise ValueError(f"{stage} summary.json is absent from its immutable manifest")
    for item in files:
        if not isinstance(item, Mapping):
            raise ValueError(f"{stage} summary manifest entry is malformed")
        if not _canonical_manifest_path(item.get("path")):
            raise ValueError(f"{stage} summary manifest path is invalid")
        item_path = root / str(item.get("path"))
        _require_symlink_free(item_path, f"{stage} summary manifest path")
        if not item_path.is_file() or item_path.stat().st_size != item.get("bytes") or hashlib.sha256(item_path.read_bytes()).hexdigest() != item.get("sha256"):
            raise ValueError(f"{stage} summary manifest hash mismatch")
    summary = json.loads(path.read_text(encoding="utf-8"))
    if (
        summary.get("stage") != stage
        or summary.get("source_identity") != dict(source)
        or summary.get("source_identity_sha256") != source_sha256
    ):
        raise ValueError(f"{stage} summary identity mismatch")
    execution = _mapping(summary.get("execution"))
    if execution is None or not execution.get("execution_id"):
        raise ValueError(f"{stage} aggregation execution is missing")
    history, history_sha256 = _validate_execution(
        execution,
        output=output,
        stage=stage,
        source=source,
        label=f"{stage} aggregation",
    )
    if manifest_record.get("execution") != dict(execution) or summary.get("aggregation_execution_id") != execution.get("execution_id"):
        raise ValueError(f"{stage} aggregation execution binding is invalid")
    if root.name != execution.get("execution_id"):
        raise ValueError(f"{stage} aggregation directory does not match execution ID")
    payload = _mapping(summary.get("summary"))
    if payload is None:
        raise ValueError(f"{stage} summary payload is missing")
    metadata = {
        "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "stage": stage, "aggregation_execution_id": execution["execution_id"],
        "history_path": str(history),
        "history_sha256": history_sha256,
    }
    predecessor_stage = _STAGE_PREDECESSOR.get(stage)
    if stage not in _STAGE_PREDECESSOR:
        raise ValueError(f"unknown WP-08D stage: {stage}")
    predecessor_record = _mapping(summary.get("predecessor_summary"))
    if predecessor_stage is None:
        if predecessor_record is not None:
            raise ValueError("preflight predecessor chain must terminate at the root")
    else:
        if predecessor_record is None:
            raise ValueError(f"{stage} predecessor summary is missing")
        predecessor_path = _one_stage_summary(output, predecessor_stage)
        if _absolute_path(str(predecessor_record.get("path"))) in seen:
            raise ValueError(f"{stage} predecessor cycle is invalid")
        _, predecessor_metadata = _validate_stage_summary(
            output, predecessor_stage, source, predecessor_path, seen
        )
        if dict(predecessor_record) != predecessor_metadata:
            raise ValueError(f"{stage} predecessor summary binding is invalid")
    return dict(payload), metadata


def _read_stage_summary(output: Path, stage: str, source: Mapping[str, object]) -> tuple[Path, dict[str, object], dict[str, object]]:
    """Recursively authenticate one immutable stage chain back to preflight."""
    output = _absolute_path(output)
    _require_symlink_free(output, f"{stage} output root")
    path = _one_stage_summary(output, stage)
    payload, metadata = _validate_stage_summary(output, stage, source, path, set())
    return path, payload, metadata


@contextmanager
def _capture_solver_output(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        stdout, stderr = os.dup(1), os.dup(2)
        try:
            sys.stdout.flush(); sys.stderr.flush()
            os.dup2(handle.fileno(), 1); os.dup2(handle.fileno(), 2)
            yield
        finally:
            sys.stdout.flush(); sys.stderr.flush()
            os.dup2(stdout, 1); os.dup2(stderr, 2)
            os.close(stdout); os.close(stderr)


def _bundle_runner(
    *, output: Path, execution: Mapping[str, object], versions: Mapping[str, str],
    source: Mapping[str, object], stage: str, parent_case: str | None = None,
    candidate_fingerprint: str | None = None,
) -> Callable[[str, DeviceCase], Mapping[str, object]]:
    """Solve once or strictly validate the exact immutable result that already exists."""
    def run(condition: str, case: DeviceCase) -> Mapping[str, object]:
        geometry = coupler_geometry_audit(case, allow_sensitivity_cell_change=stage == "sensitivity")
        factors = geometry["factor_record"]
        expected_candidate = candidate_fingerprint
        if expected_candidate is None and stage.startswith("screen"):
            expected_candidate = screening_fingerprint(case, factors, source, geometry)
        if not isinstance(expected_candidate, str) or not expected_candidate:
            raise ValueError("WP-08D bundle candidate fingerprint is required")
        fingerprint = result_fingerprint(case=case, resolution=case.solver.resolution,
            solver_versions=versions, source_identity=source, study_id=STUDY_ID, parent_case=parent_case)
        destination = output / case.case_id / fingerprint
        if not destination.is_dir():
            log = output / "captured-solver-output" / str(execution["execution_id"]) / f"{stage}-{condition}-r{case.solver.resolution}-{fingerprint[:12]}.log"
            with _capture_solver_output(log):
                solved = solve_device(case, case.solver.resolution)
            producer_execution = _execution(
                output,
                stage,
                source,
                condition=condition,
                case_id=case.case_id,
                candidate_fingerprint=expected_candidate,
                resolution=case.solver.resolution,
            )
            destination = publish_result(case=case, result=solved, output_root=output,
                solver_versions=versions, study_id=STUDY_ID, parent_case=parent_case,
                ranking={"candidate_fingerprint": expected_candidate, "stage": stage},
                solver_output_log=log.read_text(encoding="utf-8"),
                execution_metadata=producer_execution, source_identity=source,
                stage=stage, condition=condition,
                candidate_fingerprint=expected_candidate)
        record = _validate_bundle(destination, case, versions, source, parent_case=parent_case,
            candidate_fingerprint=expected_candidate, expected_stage=stage,
            expected_condition=condition, expected_case_id=case.case_id)
        if stage.startswith("screen"):
            record.update(condition=condition, round="round1" if stage == "screen-round1" else "round2",
                factors=factors, geometry_audit=geometry, resolution=case.solver.resolution,
                fingerprint=screening_fingerprint(case, factors, source, geometry))
        return record
    return run


def _run_preflight_stage(
    output: Path,
    focused_test_record: Path,
    focused_test_log: Path,
    prior_evidence_inventory: Path,
) -> int:
    focused_record_evidence = _read_regular_evidence(
        focused_test_record, "focused test record"
    )
    focused_log_evidence = _read_regular_evidence(
        focused_test_log, "focused test log"
    )
    inventory_evidence = _read_regular_evidence(
        prior_evidence_inventory, "prior evidence inventory"
    )
    evidence_paths = {
        "focused-test-record.json": _absolute_path(focused_test_record),
        "focused-tests.raw.log": _absolute_path(focused_test_log),
        "prior-evidence-inventory.json": _absolute_path(prior_evidence_inventory),
    }
    if any(path.name != name for name, path in evidence_paths.items()):
        raise ValueError("preflight evidence inputs must use canonical file names")
    evidence_directories = {path.parent for path in evidence_paths.values()}
    if len(evidence_directories) != 1:
        raise ValueError("preflight evidence inputs must share one input directory")
    evidence_input = evidence_directories.pop()
    authoritative_roots = _authoritative_prior_roots(output)
    _require_outside_prior_roots(output, authoritative_roots, "campaign output")
    _require_outside_prior_roots(
        evidence_input, authoritative_roots, "preflight evidence input directory"
    )
    source = producer_identity(require_clean=True)
    focused_result = _validate_focused_test_evidence(
        focused_record_evidence, focused_log_evidence, source
    )
    inventory_record = _validate_prior_evidence_inventory(inventory_evidence, output)
    parent = load_parent()
    audit = coupler_geometry_audit(parent)
    reference_audit = path_reference_structural_audit(parent)
    geometry_accepted = isinstance(audit, Mapping) and audit.get("accepted") is True
    reference_accepted = (
        isinstance(reference_audit, Mapping)
        and reference_audit.get("accepted") is True
        and reference_audit.get("structural_equivalent") is True
    )
    ready = geometry_accepted and reference_accepted
    focused_record_relative = "focused-test-record.json"
    focused_log_relative = "focused-tests.raw.log"
    inventory_relative = "prior-evidence-inventory.json"
    exclusions = []
    if not geometry_accepted:
        exclusions.append("geometry audit failed")
    if not reference_accepted:
        exclusions.append("reference structural audit failed")
    _publish_stage(output, "preflight", source, {
        "classification": "preflight_ready" if ready else "preflight_rejected",
        "geometry_audit": audit,
        "factor_key": None,
        "reference_audit": reference_audit,
        "focused_test_record": _evidence_metadata(
            focused_record_relative, focused_record_evidence
        ),
        "focused_test_log": _evidence_metadata(
            focused_log_relative, focused_log_evidence
        ),
        "focused_test_outcome": focused_result["outcome"],
        "prior_evidence_inventory": _evidence_metadata(
            inventory_relative, inventory_evidence
        ),
        "prior_evidence_roots": inventory_record["roots"],
        "prior_evidence_aggregate_sha256": inventory_record["aggregate_sha256"],
        "solver_invocation_count": 0,
        "exclusions": exclusions,
    }, retained_files={
        focused_record_relative: focused_record_evidence,
        focused_log_relative: focused_log_evidence,
        inventory_relative: inventory_evidence,
    })
    return 0 if ready else 1


def _stage_execution(output: Path, stage: str, source: Mapping[str, object]) -> tuple[dict[str, object], Mapping[str, str]]:
    return _execution(output, stage, source), solver_versions()


def _run_round1_stage(output: Path) -> int:
    source = producer_identity(require_clean=True)
    preflight_path, preflight, preflight_meta = _read_stage_summary(output, "preflight", source)
    if preflight.get("classification") != "preflight_ready":
        _publish_stage(output, "screen-round1", source, {
            "classification": "not_run_preflight_rejected", "records": [],
            "solver_invocation_count": 0, "exclusions": ["preflight rejected"],
            "parent_preflight_summary": str(preflight_path),
        }, predecessor=preflight_meta)
        return 0
    execution, versions = _stage_execution(output, "screen-round1", source)
    parent = load_parent()
    summary = run_round(parent, "round1", round1_candidates(parent), source,
        _bundle_runner(output=output, execution=execution, versions=versions, source=source, stage="screen-round1"))
    summary.update(parent_preflight_summary=str(preflight_path), parent_preflight_classification=preflight.get("classification"), solver_versions=dict(versions), producer_execution=execution)
    _publish_stage(output, "screen-round1", source, summary, predecessor=preflight_meta)
    return 0


def _run_round2_stage(output: Path) -> int:
    source = producer_identity(require_clean=True)
    round1_path, first, round1_meta = _read_stage_summary(output, "screen-round1", source)
    parent = load_parent()
    basin = select_crossing_basin(tuple(first.get("records", [])))
    if basin is None:
        _publish_stage(output, "screen-round2", source, {"classification": "not_run_no_valid_broad_bracket", "records": [], "finalist": None, "finalist_selection": {"accepted": False}, "parent_round1_summary": str(round1_path), "solver_invocation_count": 0}, predecessor=round1_meta)
        return 0
    execution, versions = _stage_execution(output, "screen-round2", source)
    completed = {tuple(item) for item in first.get("completed_factor_keys", [])}
    second = run_round(parent, "round2", round2_candidates(parent, basin, completed_factor_keys=completed), source,
        _bundle_runner(output=output, execution=execution, versions=versions, source=source, stage="screen-round2"), invocation_cap=25)
    selection = finalist_selection_audit(tuple(second["records"]))
    second.update(classification="screening_candidate_selected" if selection["finalist"] is not None else "not_run_screen_rejected", finalist=selection["finalist"], finalist_selection=selection, crossing_basin=basin, parent_round1_summary=str(round1_path), parent_round1_execution_id=_mapping(first.get("producer_execution", {})).get("execution_id") if _mapping(first.get("producer_execution")) else None, solver_versions=dict(versions), producer_execution=execution)
    _publish_stage(output, "screen-round2", source, second, predecessor=round1_meta)
    return 0


def _run_convergence_stage(output: Path) -> int:
    source = producer_identity(require_clean=True)
    _, screening, screening_meta = _read_stage_summary(output, "screen-round2", source)
    finalist = _mapping(screening.get("finalist"))
    if finalist is None:
        _publish_stage(output, "convergence", source, run_convergence(load_parent(), screening, source, lambda _: {}), predecessor=screening_meta)
        return 0
    factors = _mapping(finalist.get("factors")) or {}
    case = candidate_case(load_parent(), **{name: float(factors[name]) for name in ("gap_um", "coupling_length_um", "transition_length_um")})
    execution, versions = _stage_execution(output, "convergence", source)
    r10_case = _r10_case(case)
    r10_geometry = coupler_geometry_audit(r10_case)
    candidate_fingerprint = screening_fingerprint(
        r10_case, factors, source, r10_geometry
    )
    if finalist.get("fingerprint") != candidate_fingerprint:
        raise ValueError("screen-round2 finalist candidate fingerprint is invalid")
    expected_screen_condition = (
        f"round2-gap-{float(factors['gap_um']):.1f}"
        f"-length-{float(factors['coupling_length_um']):.1f}"
        f"-transition-{float(factors['transition_length_um']):.1f}"
    )
    if finalist.get("condition") != expected_screen_condition:
        raise ValueError("screen-round2 finalist condition is invalid")
    reopened = _load_validated_bundle(
        finalist["result_path"],
        r10_case,
        versions,
        source,
        parent_case=None,
        candidate_fingerprint=candidate_fingerprint,
        expected_stage="screen-round2",
        expected_condition=expected_screen_condition,
        expected_case_id=case.case_id,
    )
    finalist = {**dict(finalist), **reopened}
    screening = {**dict(screening), "finalist": finalist,
        "finalist_selection": {**dict(_mapping(screening.get("finalist_selection")) or {}), "finalist": finalist}}
    parent_fingerprint = validate_convergence_lineage([
        case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
        for resolution in (10, 14, 18)
    ], source)["parent_fingerprint"]
    runner = _bundle_runner(output=output, execution=execution, versions=versions, source=source, stage="convergence", parent_case=parent_fingerprint, candidate_fingerprint=candidate_fingerprint)
    summary = run_convergence(case, screening, source, lambda level: runner(f"convergence-r{level.solver.resolution}", level))
    summary.update(solver_versions=dict(versions), producer_execution=execution)
    _publish_stage(output, "convergence", source, summary, predecessor=screening_meta)
    return 0


def _run_sensitivity_stage(output: Path) -> int:
    source = producer_identity(require_clean=True)
    _, convergence, convergence_meta = _read_stage_summary(output, "convergence", source)
    records = convergence.get("records", [])
    if (
        convergence.get("classification") == "not_run_screen_rejected"
        and isinstance(records, Sequence)
        and not isinstance(records, (str, bytes))
        and len(records) == 0
    ):
        _publish_stage(output, "sensitivity", source, {
            "classification": "not_run_parent_rejected", "records": [],
            "parent_failures": ["convergence has no verified R18 parent"],
        }, predecessor=convergence_meta)
        return 0
    if (
        not isinstance(records, Sequence)
        or isinstance(records, (str, bytes))
        or len(records) != 3
    ):
        raise ValueError("convergence requires exactly three official records")
    official = [_mapping(record) for record in records]
    if any(record is None for record in official) or [
        record.get("resolution") for record in official if record is not None
    ] != [10, 14, 18]:
        raise ValueError("convergence records must be ordered exactly R10/R14/R18")
    factors = _mapping(official[-1].get("factors")) if official[-1] is not None else None
    if factors is None:
        _publish_stage(output, "sensitivity", source, {"classification": "not_run_parent_rejected", "records": [], "parent_failures": ["convergence has no verified R18 parent"]}, predecessor=convergence_meta)
        return 0
    case = candidate_case(load_parent(), **{name: float(factors[name]) for name in ("gap_um", "coupling_length_um", "transition_length_um")})
    execution, versions = _stage_execution(output, "sensitivity", source)
    parent_lineage = validate_convergence_lineage([
        case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
        for resolution in (10, 14, 18)
    ], source)["parent_fingerprint"]
    reopened_records = []
    candidate_fingerprint = str(convergence.get("screening_finalist_fingerprint"))
    for resolution, record in zip((10, 14, 18), official, strict=True):
        assert record is not None
        reopened_records.append({**dict(_mapping(record) or {}), **_load_validated_bundle(
            record.get("result_path"),
            case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})}),
            versions, source, parent_case=parent_lineage,
            candidate_fingerprint=candidate_fingerprint,
            expected_stage="convergence", expected_condition=f"convergence-r{resolution}",
            expected_case_id=case.case_id,
        )})
    convergence = {**dict(convergence), "records": reopened_records}
    parent = str(_mapping(records[-1]).get("run_fingerprint"))
    runner = _bundle_runner(output=output, execution=execution, versions=versions, source=source, stage="sensitivity", parent_case=parent, candidate_fingerprint=candidate_fingerprint)
    sensitivity_conditions = {
        _fingerprint(variant.canonical_record()): condition
        for condition, _, variant in sensitivity_variants(
            case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": 18})})
        )
    }
    summary = run_sensitivity(
        case,
        convergence,
        source,
        lambda variant: runner(
            sensitivity_conditions[_fingerprint(variant.canonical_record())], variant
        ),
    )
    summary.update(solver_versions=dict(versions), producer_execution=execution)
    _publish_stage(output, "sensitivity", source, summary, predecessor=convergence_meta)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Expose fail-closed stage names; later execution stages require prior evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="stage", required=True)
    prepare = subparsers.add_parser("prepare-preflight-evidence")
    prepare.add_argument("--evidence-output", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    for stage in ("preflight", "screen-round1", "screen-round2", "converge", "sensitivity"):
        command = subparsers.add_parser(stage)
        command.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
        if stage == "preflight":
            command.add_argument("--focused-test-record", type=Path, required=True)
            command.add_argument("--focused-test-log", type=Path, required=True)
            command.add_argument(
                "--prior-evidence-inventory", type=Path, required=True
            )
    arguments = parser.parse_args(argv)
    if arguments.stage == "prepare-preflight-evidence":
        return _prepare_preflight_evidence(
            arguments.evidence_output,
            arguments.output,
        )
    output = arguments.output.resolve()
    if arguments.stage == "preflight":
        return _run_preflight_stage(
            output,
            arguments.focused_test_record,
            arguments.focused_test_log,
            arguments.prior_evidence_inventory,
        )
    runners = {"screen-round1": _run_round1_stage,
        "screen-round2": _run_round2_stage, "converge": _run_convergence_stage,
        "sensitivity": _run_sensitivity_stage}
    return runners[arguments.stage](output)


if __name__ == "__main__":
    raise SystemExit(main())
