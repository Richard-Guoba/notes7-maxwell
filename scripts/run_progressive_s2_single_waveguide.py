#!/usr/bin/env python3
"""Run the bounded progressive S2 single-waveguide research campaign."""

from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from typing import Any, Mapping, NamedTuple

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = Path(
    "/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler"
)
SOURCE_PACKAGE = SOURCE_ROOT / "notes/07_photon_modes_waveguides_and_loss"
ENV_PYTHON = Path(
    "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python"
)
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/"
    "progressive-s2-single-waveguide"
)
STABLE_SOURCE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
STUDY_ID = "progressive-s2-single-waveguide"
RESOLUTIONS = (10, 14, 18)
HARD_INVOCATION_LIMIT = 41
FIELD_OVERLAP_REGION = (0.0, 12.0, -1.0, 2.0)
S0_CONVERGENCE_SUMMARY = Path(
    "/home/guoba/projects/summer-research/maxwell-results/master-convergence-2d/summary.json"
)
PHASE_CONVENTION = {
    "grid": (
        "wrapped S-phase drift minus the output-minus-input lead-field gauge "
        "change, with fields compared on fixed physical-coordinate regions"
    ),
    "same_resolution_ofat": (
        "raw same-resolution S-phase difference; a moved output monitor is "
        "translated to the baseline reference plane with beta*Delta-x"
    ),
    "geometry_equivalence": (
        "raw same-resolution S-phase difference after port-label mapping; "
        "complex fields are coordinate-mapped and aligned by one global phase"
    ),
}


class SolveTask(NamedTuple):
    case_id: str
    condition: str
    resolution: int
    record: dict[str, Any]


def _straight(
    name: str,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    samples: int = 17,
    width_um: float | list[float] = 0.66,
) -> dict[str, Any]:
    return {
        "kind": "straight",
        "name": name,
        "start": list(start),
        "end": list(end),
        "width_um": width_um,
        "samples": samples,
        "minimum_radius_um": None,
    }


def _port(name: str, kind: str, position: tuple[float, float], path: str, index: int) -> dict[str, Any]:
    return {
        "name": name,
        "kind": kind,
        "position_um": list(position),
        "tangent": [1.0, 0.0],
        "width_um": 0.66,
        "direction": "toward_device" if kind == "input" else "away_from_device",
        "role": "active_input" if kind == "input" else "forward_output",
        "mode_band": {"first": 1, "last": 4},
        "path_name": path,
        "sample_index": index,
    }


def _base_record(case_id: str, paths: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "case_id": case_id,
        "analysis_type": "waveguide_device_2d",
        "research_experiment": False,
        "dimensional_model": "2d_scalar_ez",
        "geometry": {
            "kind": "path_layout",
            "sampling_density": 257,
            "geometric_tolerance_um": 1e-6,
            "paths": paths,
            "polygons": [],
        },
        "ports": [
            _port("in", "input", (-6.0, 0.0), "input_lead", 4),
            _port("out", "output", (18.0, 1.0 if case_id != "s2-symmetric-taper" else 0.0), "output_lead", 12),
        ],
        "materials": {"core_epsilon": 4.0, "cladding_epsilon": 2.0736},
        "wavelength": {"center_um": 1.55, "fractional_bandwidth": 0.1},
        "source": {"polarization": "Ez", "mode_band": 1, "transverse_span_um": 2.0},
        "boundaries": {"pml_um": 1.0, "padding_um": 1.5, "cell_size_um": None},
        "solver": {
            "backend": "meep",
            "profile": "qualification",
            "resolution": 18,
            "convergence_resolutions": [10, 14, 18],
            "decay_check_time": 4.0,
            "decay_by": 0.001,
            "monitor_displacements_um": {},
        },
        "outputs": {"fields": True, "plots": True},
        "acceptance": {
            "max_resolution_transmission_drift": 0.02,
            "power_tolerance": 0.02,
            "minimum_mode_purity": 0.95,
        },
        "limitations": [
            "S2 finite-device result uses the two-dimensional scalar Ez model.",
            "The driven field is not a full-vector quasi-TE field or Notes7 Psi.",
            "Materials are lossless, isotropic, and nondispersive.",
        ],
    }


def _taper_widths(samples: int = 257) -> list[float]:
    values: list[float] = []
    for index in range(samples):
        position = index / (samples - 1)
        u = 2.0 * position if position <= 0.5 else 2.0 * (1.0 - position)
        q = 10.0 * u**3 - 15.0 * u**4 + 6.0 * u**5
        values.append(0.66 + 0.24 * q)
    return values


def build_baseline_records() -> dict[str, dict[str, Any]]:
    cubic = _base_record(
        "s2-cubic-smoothstep",
        [
            _straight("input_lead", (-8.0, 0.0), (0.0, 0.0)),
            {
                "kind": "polynomial",
                "name": "cubic_smoothstep",
                "x_coefficients": [0.0, 12.0],
                "y_coefficients": [0.0, 0.0, 3.0, -2.0],
                "parameter_start": 0.0,
                "parameter_end": 1.0,
                "width_um": 0.66,
                "samples": 257,
                "minimum_radius_um": None,
            },
            _straight("output_lead", (12.0, 1.0), (20.0, 1.0)),
        ],
    )
    dogleg = _base_record(
        "s2-polygon-dogleg",
        [
            _straight("input_lead", (-8.0, 0.0), (0.0, 0.0)),
            _straight("dogleg_1", (0.0, 0.0), (4.0, 0.0), samples=9),
            _straight("dogleg_2", (4.0, 0.0), (8.0, 1.0), samples=9),
            _straight("dogleg_3", (8.0, 1.0), (12.0, 1.0), samples=9),
            _straight("output_lead", (12.0, 1.0), (20.0, 1.0)),
        ],
    )
    taper = _base_record(
        "s2-symmetric-taper",
        [
            _straight("input_lead", (-8.0, 0.0), (0.0, 0.0)),
            _straight(
                "symmetric_taper",
                (0.0, 0.0),
                (12.0, 0.0),
                samples=257,
                width_um=_taper_widths(),
            ),
            _straight("output_lead", (12.0, 0.0), (20.0, 0.0)),
        ],
    )
    return {record["case_id"]: record for record in (cubic, dogleg, taper)}


def _path_endpoints(path: Mapping[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    if path["kind"] == "straight":
        return tuple(path["start"]), tuple(path["end"])
    if path["kind"] == "polynomial":
        start_t = float(path["parameter_start"])
        end_t = float(path["parameter_end"])

        def point(t: float) -> tuple[float, float]:
            x = sum(float(value) * t**index for index, value in enumerate(path["x_coefficients"]))
            y = sum(float(value) * t**index for index, value in enumerate(path["y_coefficients"]))
            return x, y

        return point(start_t), point(end_t)
    raise ValueError(f"unsupported S2 path kind: {path['kind']}")


@contextlib.contextmanager
def _isolated_frozen_device_imports():
    """Import frozen device modules without consuming or polluting a host cache."""
    prefix = "experiments"
    saved_modules = {
        name: module for name, module in sys.modules.items()
        if name == prefix or name.startswith(prefix + ".")
    }
    saved_path = list(sys.path)
    for name in saved_modules:
        sys.modules.pop(name, None)
    sys.path.insert(0, str(SOURCE_PACKAGE))
    try:
        from experiments.maxwell_device.case import DeviceCase
        from experiments.maxwell_device.geometry import build_path_layout

        for module in (sys.modules[DeviceCase.__module__], sys.modules[build_path_layout.__module__]):
            origin = Path(str(module.__file__)).resolve()
            if not origin.is_relative_to(SOURCE_PACKAGE.resolve()):
                raise RuntimeError(f"S2 preflight imported non-frozen module: {origin}")
        yield DeviceCase, build_path_layout
    finally:
        for name in list(sys.modules):
            if name == prefix or name.startswith(prefix + "."):
                sys.modules.pop(name, None)
        sys.modules.update(saved_modules)
        sys.path[:] = saved_path


def _activate_frozen_device_imports() -> None:
    """Fail closed if a long-lived process already cached another producer."""
    for name, module in sys.modules.items():
        if name != "experiments" and not name.startswith("experiments."):
            continue
        origin_value = getattr(module, "__file__", None)
        if origin_value is None:
            raise RuntimeError(f"cannot verify cached module origin for {name}")
        origin = Path(str(origin_value)).resolve()
        if not origin.is_relative_to(SOURCE_PACKAGE.resolve()):
            raise RuntimeError(f"cached non-frozen module blocks S2 solver activation: {origin}")
    if str(SOURCE_PACKAGE) in sys.path:
        sys.path.remove(str(SOURCE_PACKAGE))
    sys.path.insert(0, str(SOURCE_PACKAGE))


def preflight_geometry(records: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    with _isolated_frozen_device_imports() as imports:
        DeviceCase, build_path_layout = imports

        checks: dict[str, dict[str, bool]] = {}
        evidence: dict[str, dict[str, object]] = {}
        for case_id, raw in records.items():
            case = DeviceCase.model_validate(raw)
            layout = build_path_layout(case, validate_ports=True)
            paths = raw["geometry"]["paths"]
            endpoints = [_path_endpoints(path) for path in paths]
            continuous = all(
                math.dist(left[1], right[0]) <= 1e-9
                for left, right in zip(endpoints, endpoints[1:])
            )
            widths = []
            for path in paths:
                value = path["width_um"]
                widths.extend(value if isinstance(value, list) else [value])
            ports = raw["ports"]
            checks[case_id] = {
                "path_continuity": continuous,
                "width_positive": bool(widths) and all(float(value) > 0.0 for value in widths),
                "lead_uniformity": paths[0]["width_um"] == 0.66 and paths[-1]["width_um"] == 0.66,
                "port_samples_valid": all(port.get("path_name") and isinstance(port.get("sample_index"), int) for port in ports),
                "port_directions_valid": ports[0]["direction"] == "toward_device" and ports[1]["direction"] == "away_from_device",
                "source_monitor_distance_valid": abs(float(ports[0]["position_um"][0])) >= 6.0 and abs(float(ports[1]["position_um"][0]) - 12.0) >= 6.0,
                "pml_clearance_valid": float(raw["boundaries"]["pml_um"]) == 1.0 and float(raw["boundaries"]["padding_um"]) == 1.5,
            }
            shift_x, shift_y = map(float, layout.coordinate_shift)
            half_cell_x = float(layout.cell_size[0]) / 2.0
            physical_x_edges = (-half_cell_x - shift_x, half_cell_x - shift_x)
            port_evidence: dict[str, object] = {}
            for index, (raw_port, realized_port) in enumerate(zip(ports, layout.ports, strict=True)):
                physical_position = [
                    float(realized_port.position[0]) - shift_x,
                    float(realized_port.position[1]) - shift_y,
                ]
                active_endpoint_x = 0.0 if index == 0 else 12.0
                port_evidence[str(raw_port["name"])] = {
                    "physical_position_um": physical_position,
                    "realized_tangent": list(map(float, realized_port.tangent)),
                    "outward_normal": [-1.0, 0.0] if index == 0 else [1.0, 0.0],
                    "path_name": raw_port["path_name"],
                    "sample_index": int(raw_port["sample_index"]),
                    "device_distance_um": abs(physical_position[0] - active_endpoint_x),
                    "cell_edge_clearance_um": min(
                        abs(physical_position[0] - physical_x_edges[0]),
                        abs(physical_x_edges[1] - physical_position[0]),
                    ),
                }
            evidence[case_id] = {
                "coordinate_shift": [shift_x, shift_y],
                "cell_size_um": list(map(float, layout.cell_size)),
                "field_size_um": list(map(float, layout.field_size)),
                "ports": port_evidence,
                "minimum_monitor_to_cell_edge_um": min(
                    float(port["cell_edge_clearance_um"])
                    for port in port_evidence.values()
                    if isinstance(port, Mapping)
                ),
                "pml_um": float(raw["boundaries"]["pml_um"]),
                "padding_um": float(raw["boundaries"]["padding_um"]),
            }
    return {
        "passed": all(all(case_checks.values()) for case_checks in checks.values()),
        "solver_invocations": 0,
        "checks": checks,
        "evidence": evidence,
    }


def structural_changes(first: object, second: object, prefix: str = "") -> list[str]:
    if isinstance(first, dict) and isinstance(second, dict):
        changed: list[str] = []
        for key in sorted(set(first) | set(second)):
            child = f"{prefix}.{key}" if prefix else key
            if key not in first or key not in second:
                changed.append(child)
            else:
                changed.extend(structural_changes(first[key], second[key], child))
        return changed
    if isinstance(first, list) and isinstance(second, list):
        if len(first) != len(second):
            return [prefix]
        changed: list[str] = []
        for index, (left, right) in enumerate(zip(first, second, strict=True)):
            changed.extend(structural_changes(left, right, f"{prefix}[{index}]"))
        return changed
    return [] if first == second else [prefix]


def build_initial_tasks(records: Mapping[str, Mapping[str, Any]]) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for case_id in ("s2-cubic-smoothstep", "s2-polygon-dogleg", "s2-symmetric-taper"):
        for resolution in RESOLUTIONS:
            record = copy.deepcopy(dict(records[case_id]))
            record["solver"]["resolution"] = resolution
            tasks.append(SolveTask(case_id, f"R{resolution}", resolution, record))
    return tasks


def _ofat_tasks(case_id: str, baseline: Mapping[str, Any]) -> list[SolveTask]:
    definitions = (
        ("pml-low", ("boundaries", "pml_um"), 0.8),
        ("pml-high", ("boundaries", "pml_um"), 1.2),
        ("padding-low", ("boundaries", "padding_um"), 1.2),
        ("padding-high", ("boundaries", "padding_um"), 1.8),
        ("monitor-minus", ("solver", "monitor_displacements_um"), {"out": -0.5}),
        ("monitor-plus", ("solver", "monitor_displacements_um"), {"out": 0.5}),
        ("decay-strict", ("solver", "decay_by"), 1e-4),
    )
    tasks: list[SolveTask] = []
    for condition, (section, field), value in definitions:
        record = copy.deepcopy(dict(baseline))
        record["solver"]["resolution"] = 18
        record[section][field] = value
        tasks.append(SolveTask(case_id, condition, 18, record))
    return tasks


def _sampling_task(
    case_id: str, baseline: Mapping[str, Any], samples: int
) -> SolveTask:
    record = copy.deepcopy(dict(baseline))
    record["solver"]["resolution"] = 18
    record["geometry"]["sampling_density"] = samples
    active = record["geometry"]["paths"][1]
    active["samples"] = samples
    if case_id == "s2-symmetric-taper":
        active["width_um"] = _taper_widths(samples)
    return SolveTask(case_id, f"sampling-{samples}", 18, record)


def _dogleg_equivalence_task(
    baseline: Mapping[str, Any], condition: str
) -> SolveTask:
    record = copy.deepcopy(dict(baseline))
    record["solver"]["resolution"] = 18
    paths = record["geometry"]["paths"]
    ports = record["ports"]
    if condition == "y-mirror":
        for path in paths:
            path["start"][1] *= -1.0
            path["end"][1] *= -1.0
        for port in ports:
            port["position_um"][1] *= -1.0
            port["tangent"][1] *= -1.0
    elif condition == "x-reversed-reciprocal":
        reversed_paths: list[dict[str, Any]] = []
        names = ("input_lead", "dogleg_1", "dogleg_2", "dogleg_3", "output_lead")
        for name, source in zip(names, reversed(paths), strict=True):
            path = copy.deepcopy(source)
            old_start = source["start"]
            old_end = source["end"]
            path["name"] = name
            path["start"] = [12.0 - old_end[0], old_end[1]]
            path["end"] = [12.0 - old_start[0], old_start[1]]
            reversed_paths.append(path)
        record["geometry"]["paths"] = reversed_paths
        record["ports"] = [
            _port("in", "input", (-6.0, 1.0), "input_lead", 4),
            _port("out", "output", (18.0, 0.0), "output_lead", 12),
        ]
    else:
        raise ValueError(f"unsupported dogleg equivalence condition: {condition}")
    return SolveTask("s2-polygon-dogleg", condition, 18, record)


def build_followup_tasks(
    records: Mapping[str, Mapping[str, Any]], converged_case_ids: set[str]
) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for case_id in ("s2-cubic-smoothstep", "s2-polygon-dogleg", "s2-symmetric-taper"):
        if case_id not in converged_case_ids:
            continue
        tasks.extend(_ofat_tasks(case_id, records[case_id]))
        if case_id in {"s2-cubic-smoothstep", "s2-symmetric-taper"}:
            tasks.extend(
                _sampling_task(case_id, records[case_id], samples)
                for samples in (129, 513)
            )
        else:
            tasks.extend(
                _dogleg_equivalence_task(records[case_id], condition)
                for condition in ("y-mirror", "x-reversed-reciprocal")
            )
    if len(build_initial_tasks(records)) + len(tasks) > 36:
        raise RuntimeError("planned S2 tasks exceed the preregistered 36 solves")
    return tasks


def execute_tasks(
    tasks: list[SolveTask],
    *,
    existing_rows: list[dict[str, Any]],
    solve_task: Any,
    invocation_count: int,
) -> tuple[list[dict[str, Any]], int]:
    """Resume a task list without repeating recorded configurations."""
    indexed = {
        (str(row["case_id"]), str(row["condition"]), int(row["resolution"])): row
        for row in existing_rows
    }
    missing = [
        task for task in tasks
        if (task.case_id, task.condition, task.resolution) not in indexed
    ]
    if invocation_count + len(missing) > HARD_INVOCATION_LIMIT:
        raise RuntimeError("hard invocation limit would be exceeded")
    for task in missing:
        row = solve_task(task)
        indexed[(task.case_id, task.condition, task.resolution)] = row
    ordered = [
        indexed[(task.case_id, task.condition, task.resolution)] for task in tasks
    ]
    return ordered, len(missing)


def _finite(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        converted = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return converted if math.isfinite(converted) else None


def _invocation_claim_path(output: Path, task: SolveTask) -> Path:
    claim_id = hashlib.sha256(
        json.dumps(
            [task.case_id, task.condition, task.resolution, task.record],
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return output / "invocation-claims" / f"{claim_id}.json"


def claim_invocation(output: Path, manifest_path: Path, task: SolveTask) -> int:
    """Durably spend one invocation from the campaign budget before solving."""
    claim_path = _invocation_claim_path(output, task)
    if claim_path.exists():
        raise RuntimeError(f"solver invocation is already claimed: {task.condition}")
    manifest = read_json(manifest_path)
    count = int(manifest.get("solver_invocations", 0))
    if count >= HARD_INVOCATION_LIMIT:
        raise RuntimeError("hard invocation limit has been reached")
    write_json(claim_path, {
        "schema_version": 1,
        "case_id": task.case_id,
        "condition": task.condition,
        "resolution": task.resolution,
        "claimed_unix": time.time(),
        "state": "started",
    })
    count += 1
    manifest["solver_invocations"] = count
    write_json(manifest_path, manifest)
    return count


def complete_invocation_claim(
    output: Path, task: SolveTask, row: Mapping[str, object]
) -> None:
    claim_path = _invocation_claim_path(output, task)
    claim = read_json(claim_path)
    claim["state"] = "completed"
    claim["completed_unix"] = time.time()
    claim["row"] = dict(row)
    write_json(claim_path, claim)


def reconcile_claim_rows(
    output: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Recover completed rows or explicitly close interrupted claimed attempts."""
    indexed = {_row_key(row): dict(row) for row in rows}
    for path in sorted((output / "invocation-claims").glob("*.json")):
        claim = read_json(path)
        key = (
            str(claim["case_id"]), str(claim["condition"]), int(claim["resolution"])
        )
        if key in indexed:
            if claim.get("state") != "completed" or not isinstance(claim.get("row"), Mapping):
                claim["state"] = "completed"
                claim["completed_unix"] = time.time()
                claim["row"] = indexed[key]
                write_json(path, claim)
            continue
        saved_row = claim.get("row")
        if claim.get("state") == "completed" and isinstance(saved_row, Mapping):
            indexed[key] = dict(saved_row)
        else:
            indexed[key] = {
                "case_id": key[0],
                "condition": key[1],
                "resolution": key[2],
                "status": "failed",
                "result_directory": str(path.parent),
                "failure_reasons": "claimed invocation was interrupted before a result was recorded",
            }
    return list(indexed.values())


def _wrapped(value: float) -> float:
    return (value + math.pi) % (2.0 * math.pi) - math.pi


def corrected_phase_difference(
    baseline_phase: float,
    variant_phase: float,
    beta: float,
    monitor_displacement_um: float,
) -> float:
    """Return wrapped phase drift after removing reference-plane propagation."""
    return _wrapped(variant_phase - beta * monitor_displacement_um - baseline_phase)


def grid_phase_difference(
    *,
    lower_s_phase: float,
    upper_s_phase: float,
    input_field_phase_shift: float,
    output_field_phase_shift: float,
) -> float:
    """Remove independent input/output modal gauges from an S-phase drift."""
    raw = _wrapped(upper_s_phase - lower_s_phase)
    gauge_change = _wrapped(output_field_phase_shift - input_field_phase_shift)
    return _wrapped(raw - gauge_change)


def followup_phase_difference(
    *,
    baseline_phase: float,
    variant_phase: float,
    monitor_displacement_um: float,
    variant_beta_rad_per_um: float,
) -> float:
    """Compare same-resolution S phases and translate a moved monitor."""
    return _wrapped(
        variant_phase - baseline_phase
        + variant_beta_rad_per_um * monitor_displacement_um
    )


def physical_field_coordinates(
    x: np.ndarray, y: np.ndarray, coordinate_shift: tuple[float, float]
) -> tuple[np.ndarray, np.ndarray]:
    """Map simulation-centered field coordinates back to physical geometry."""
    return (
        np.asarray(x, dtype=float) - float(coordinate_shift[0]),
        np.asarray(y, dtype=float) - float(coordinate_shift[1]),
    )


def phase_aligned_field_overlap(
    first_x: np.ndarray,
    first_y: np.ndarray,
    first_field: np.ndarray,
    second_x: np.ndarray,
    second_y: np.ndarray,
    second_field: np.ndarray,
    *,
    region: tuple[float, float, float, float] | None = None,
) -> float:
    """Compare complex fields on their common physical grid up to global phase."""
    overlap, _ = _field_comparison(
        first_x, first_y, first_field, second_x, second_y, second_field,
        region=region,
    )
    return overlap


def _field_comparison(
    first_x: np.ndarray,
    first_y: np.ndarray,
    first_field: np.ndarray,
    second_x: np.ndarray,
    second_y: np.ndarray,
    second_field: np.ndarray,
    *,
    region: tuple[float, float, float, float] | None = None,
) -> tuple[float, float]:
    from scipy.interpolate import RegularGridInterpolator

    first_x = np.asarray(first_x, dtype=float)
    first_y = np.asarray(first_y, dtype=float)
    second_x = np.asarray(second_x, dtype=float)
    second_y = np.asarray(second_y, dtype=float)
    first_field = np.asarray(first_field, dtype=np.complex128)
    second_field = np.asarray(second_field, dtype=np.complex128)
    if first_field.shape != (len(first_x), len(first_y)):
        raise ValueError("first field shape does not match its coordinates")
    if second_field.shape != (len(second_x), len(second_y)):
        raise ValueError("second field shape does not match its coordinates")
    x_low, x_high = second_x[0], second_x[-1]
    y_low, y_high = second_y[0], second_y[-1]
    if region is not None:
        x_low, x_high = max(x_low, region[0]), min(x_high, region[1])
        y_low, y_high = max(y_low, region[2]), min(y_high, region[3])
    selected_x = first_x[(first_x >= x_low) & (first_x <= x_high)]
    selected_y = first_y[(first_y >= y_low) & (first_y <= y_high)]
    if len(selected_x) < 2 or len(selected_y) < 2:
        raise ValueError("fields have no two-dimensional common physical region")
    x_mask = np.isin(first_x, selected_x)
    y_mask = np.isin(first_y, selected_y)
    reference = first_field[np.ix_(x_mask, y_mask)]
    grid_x, grid_y = np.meshgrid(selected_x, selected_y, indexing="ij")
    points = np.column_stack((grid_x.ravel(), grid_y.ravel()))
    interpolator = RegularGridInterpolator(
        (second_x, second_y), second_field, bounds_error=True
    )
    candidate = interpolator(points).reshape(reference.shape)
    left = reference.ravel()
    right = candidate.ravel()
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator == 0.0:
        raise ValueError("field overlap is undefined for a zero-norm field")
    product = np.vdot(left, right)
    return float(abs(product) / denominator), float(np.angle(product))


def _modal_ledger_failure_reasons(metrics: Mapping[str, object]) -> list[str]:
    failures: list[str] = []
    ledgers = metrics.get("port_modal_ledgers")
    if not isinstance(ledgers, Mapping) or not ledgers:
        return ["per-port band 1-4 modal ledgers are unavailable"]
    for port_name, ledger in ledgers.items():
        if not isinstance(ledger, Mapping):
            failures.append(f"{port_name}: band 1-4 modal ledger is unavailable")
            continue
        configured = ledger.get("configured_bands")
        records = ledger.get("band_records")
        if configured != [1, 2, 3, 4] or not isinstance(records, list):
            failures.append(f"{port_name}: band 1-4 modal ledger is incomplete")
            continue
        by_band = {
            record.get("band_index"): record
            for record in records if isinstance(record, Mapping)
        }
        if set(by_band) != {1, 2, 3, 4}:
            failures.append(f"{port_name}: band 1-4 modal ledger is incomplete")
            continue
        for band, record in by_band.items():
            if record.get("classification") not in {"propagating", "evanescent"}:
                failures.append(f"{port_name}: band {band} classification is unavailable")
            if record.get("incoming_direction_index") is None or record.get("outgoing_direction_index") is None:
                failures.append(f"{port_name}: band {band} propagation direction is unavailable")
        if ledger.get("search_complete") is not True:
            failures.append(f"{port_name}: band 1-4 modal search is incomplete")
    output = ledgers.get("out")
    if isinstance(output, Mapping):
        records = output.get("band_records")
        total = _finite(output.get("forward_modal_total"))
        band4 = next(
            (record for record in records or [] if isinstance(record, Mapping) and record.get("band_index") == 4),
            None,
        )
        band4_power = _finite(band4.get("forward_power")) if isinstance(band4, Mapping) else None
        if (
            isinstance(band4, Mapping)
            and band4.get("classification") == "propagating"
            and total is not None and total > 0.0
            and band4_power is not None and band4_power / total >= 0.01
        ):
            failures.append("out: propagating band 4 reaches 1% of intended-output forward power")
    return failures


def _level_gate_audit(metrics: Mapping[str, object]) -> dict[str, list[str]]:
    invalid: list[str] = []
    physical: list[str] = []
    residual = _finite(metrics.get("power_balance_residual"))
    purity = _finite(metrics.get("mode_purity"))
    transmission = _finite(metrics.get("total_transmission"))
    overshoot = _finite(metrics.get("power_overshoot"))
    decay = _finite(metrics.get("field_decay_ratio"))
    if residual is None:
        invalid.append("power residual is unavailable")
    elif abs(residual) > 0.02:
        physical.append("power residual exceeds 0.02")
    if purity is None or metrics.get("mode_purity_usable") is not True:
        invalid.append("corrected mode purity is unavailable or unusable")
    elif purity < 0.95:
        physical.append("corrected mode purity is below 0.95")
    if transmission is None or transmission > 1.0 or overshoot is None or overshoot > 0.0:
        invalid.append("raw transmission overshoot or unavailable")
    if decay is None or decay > 0.001:
        invalid.append("field decay exceeds 0.001 or is unavailable")
    if metrics.get("modal_search_complete") is not True:
        invalid.append("band 1-4 modal search is incomplete")
    if metrics.get("modal_coverage_consistent") is not True:
        invalid.append("modal coverage is inconsistent")
    if metrics.get("nonnegative_reflection_accepted") is not True:
        invalid.append("reflected flux direction gate failed")
    if metrics.get("nonnegative_output_fluxes_accepted") is not True:
        invalid.append("output flux direction gate failed")
    invalid.extend(_modal_ledger_failure_reasons(metrics))
    return {"measurement_invalid": invalid, "rejected_physics": physical}


def _level_failure_reasons(metrics: Mapping[str, object]) -> list[str]:
    audit = _level_gate_audit(metrics)
    return audit["measurement_invalid"] + audit["rejected_physics"]


def classify_level(metrics: Mapping[str, object]) -> tuple[str, list[str]]:
    audit = _level_gate_audit(metrics)
    if audit["measurement_invalid"]:
        return "measurement-invalid", audit["measurement_invalid"] + audit["rejected_physics"]
    if audit["rejected_physics"]:
        return "rejected-physics", audit["rejected_physics"]
    return "accepted", []


def refresh_row_classification(
    row: Mapping[str, object], metrics: Mapping[str, object]
) -> dict[str, object]:
    refreshed = dict(row)
    status, reasons = classify_level(metrics)
    refreshed["status"] = status
    refreshed["failure_reasons"] = "; ".join(reasons)
    return refreshed


def _metric(metrics: Mapping[str, object], name: str) -> float | None:
    if name == "phase_rad":
        desired = metrics.get("desired_output_mode")
        return _finite(desired.get("phase_rad")) if isinstance(desired, Mapping) else None
    return _finite(metrics.get(name))


def evaluate_convergence(
    levels: Mapping[int, Mapping[str, object]], *, field_overlap: float,
    comparison_pair: tuple[int, int] = (14, 18),
    corrected_phase_drift: float | None = None,
) -> dict[str, object]:
    """Apply the preregistered per-level and highest-pair S2 gates."""
    required = tuple(dict.fromkeys((*RESOLUTIONS, *comparison_pair)))
    missing = [resolution for resolution in required if resolution not in levels]
    if missing:
        return {
            "status": "failed",
            "converged": False,
            "comparison_pair": list(comparison_pair),
            "failure_reasons": [f"missing resolutions: {missing}"],
        }
    level_audits = {
        resolution: _level_gate_audit(levels[resolution])
        for resolution in required
    }
    invalid_failures = [
        f"R{resolution}: {reason}"
        for resolution in required
        for reason in level_audits[resolution]["measurement_invalid"]
    ]
    physical_failures = [
        f"R{resolution}: {reason}"
        for resolution in required
        for reason in level_audits[resolution]["rejected_physics"]
    ]
    numerical_failures: list[str] = []
    medium = levels[comparison_pair[0]]
    fine = levels[comparison_pair[1]]
    for metric in (
        "total_transmission",
        "reflectance",
        "mode_purity",
        "power_balance_residual",
    ):
        left, right = _metric(medium, metric), _metric(fine, metric)
        label = {
            "total_transmission": "transmission",
            "reflectance": "reflection",
            "mode_purity": "purity",
            "power_balance_residual": "residual",
        }[metric]
        if left is None or right is None or abs(right - left) > 0.02:
            numerical_failures.append(f"{label} drift exceeds 0.02")
    left_loss = _metric(medium, "insertion_loss_db")
    right_loss = _metric(fine, "insertion_loss_db")
    if left_loss is None or right_loss is None or abs(right_loss - left_loss) > 0.05:
        numerical_failures.append("insertion loss drift exceeds 0.05 dB")
    if corrected_phase_drift is None:
        left_phase = _metric(medium, "phase_rad")
        right_phase = _metric(fine, "phase_rad")
        phase_drift = (
            _wrapped(right_phase - left_phase)
            if left_phase is not None and right_phase is not None
            else None
        )
    else:
        phase_drift = corrected_phase_drift
    if phase_drift is None or abs(phase_drift) > 0.05:
        numerical_failures.append("phase drift exceeds 0.05 rad")
    if not math.isfinite(field_overlap) or field_overlap < 0.98:
        numerical_failures.append("phase-aligned field overlap is below 0.98")
    if invalid_failures:
        return {
            "status": "measurement-invalid",
            "converged": False,
            "measurement_valid": False,
            "comparison_pair": list(comparison_pair),
            "corrected_phase_drift_rad": phase_drift,
            "physical_rejection_reasons": physical_failures,
            "failure_reasons": invalid_failures + numerical_failures + physical_failures,
        }
    if numerical_failures:
        return {
            "status": "grid-sensitive",
            "converged": False,
            "measurement_valid": True,
            "comparison_pair": list(comparison_pair),
            "corrected_phase_drift_rad": phase_drift,
            "physical_rejection_reasons": physical_failures,
            "failure_reasons": numerical_failures + physical_failures,
        }
    if physical_failures:
        return {
            "status": "rejected-physics",
            "converged": True,
            "measurement_valid": True,
            "comparison_pair": list(comparison_pair),
            "corrected_phase_drift_rad": phase_drift,
            "physical_rejection_reasons": physical_failures,
            "failure_reasons": physical_failures,
        }
    return {
        "status": "accepted",
        "converged": True,
        "measurement_valid": True,
        "comparison_pair": list(comparison_pair),
        "corrected_phase_drift_rad": phase_drift,
        "physical_rejection_reasons": [],
        "failure_reasons": [],
    }


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_output(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=SOURCE_ROOT, check=True, text=True, capture_output=True
    ).stdout.strip()


def _field_record(bundle: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with np.load(bundle / "fields.npz") as arrays:
        x, y, field = arrays["x"].copy(), arrays["y"].copy(), arrays["ez"].copy()
    result = read_json(bundle / "result.json")
    shift = result.get("geometry", {}).get("coordinate_shift")
    if not isinstance(shift, list) or len(shift) != 2:
        raise RuntimeError(f"bundle lacks a two-dimensional coordinate shift: {bundle}")
    physical_x, physical_y = physical_field_coordinates(
        x, y, (float(shift[0]), float(shift[1]))
    )
    return physical_x, physical_y, field


def _existing_postprocessing_audit() -> dict[str, object]:
    summary = read_json(S0_CONVERGENCE_SUMMARY)
    levels = [
        row for row in summary["levels"]
        if row["case_id"] == "b-sine-l12-o1" and int(row["resolution"]) in {14, 18}
    ]
    by_resolution = {int(row["resolution"]): Path(row["result_directory"]) for row in levels}
    if set(by_resolution) != {14, 18}:
        raise RuntimeError("S0 sine R14/R18 field evidence is unavailable")
    first = _field_record(by_resolution[14])
    second = _field_record(by_resolution[18])
    overlap = phase_aligned_field_overlap(
        *first, *second, region=FIELD_OVERLAP_REGION
    )
    result = read_json(by_resolution[18] / "result.json")
    s_parameters = result.get("s_parameters", {})
    desired = s_parameters.get("out:1,in:1", {}) if isinstance(s_parameters, Mapping) else {}
    phase = _finite(desired.get("phase_rad")) if isinstance(desired, Mapping) else None
    if phase is None:
        raise RuntimeError("S0 bundle lacks the desired complex modal phase")
    return {
        "source_case": "b-sine-l12-o1",
        "source_resolutions": [14, 18],
        "field_overlap_available": True,
        "phase_available": True,
        "observed_phase_aligned_overlap": overlap,
        "source_summary_sha256": _sha256(S0_CONVERGENCE_SUMMARY),
    }


def _preflight(output: Path) -> tuple[dict[str, dict[str, Any]], list[SolveTask], dict[str, object]]:
    if Path(sys.executable).resolve() != ENV_PYTHON.resolve():
        raise RuntimeError(f"campaign must use {ENV_PYTHON}, got {sys.executable}")
    if _git_output("rev-parse", "HEAD") != STABLE_SOURCE_COMMIT:
        raise RuntimeError("stable solver source commit mismatch")
    if _git_output("status", "--porcelain"):
        raise RuntimeError("stable solver source worktree is dirty")
    records = build_baseline_records()
    geometry = preflight_geometry(records)
    if geometry["passed"] is not True:
        raise RuntimeError("S2 geometry preflight failed")
    tasks = build_initial_tasks(records)
    if len(tasks) > HARD_INVOCATION_LIMIT:
        raise RuntimeError("initial task plan exceeds the invocation limit")
    postprocessing = _existing_postprocessing_audit()
    preflight = {
        "passed": True,
        "solver_invocations": 0,
        "geometry": geometry,
        "postprocessing": postprocessing,
        "stable_source_clean": True,
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "environment_python": str(ENV_PYTHON),
        "output_was_absent": not output.exists(),
    }
    return records, tasks, preflight


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--preflight-only", action="store_true")
    return parser


def _result_metrics(result: Mapping[str, object]) -> dict[str, object]:
    metrics = result.get("metrics")
    values = dict(metrics) if isinstance(metrics, Mapping) else {}
    s_parameters = result.get("s_parameters")
    desired = (
        s_parameters.get("out:1,in:1", {})
        if isinstance(s_parameters, Mapping)
        else {}
    )
    values["desired_output_mode"] = {
        "phase_rad": desired.get("phase_rad") if isinstance(desired, Mapping) else None
    }
    return values


def _task_key(task: SolveTask) -> tuple[str, str, int]:
    return task.case_id, task.condition, task.resolution


def _row_key(row: Mapping[str, object]) -> tuple[str, str, int]:
    return str(row["case_id"]), str(row["condition"]), int(row["resolution"])


def _solve_task_factory(output: Path, source_identity: Mapping[str, object], versions: Mapping[str, str]):
    from experiments.maxwell_device.artifacts import publish_result, result_fingerprint
    from experiments.maxwell_device.case import DeviceCase
    from experiments.maxwell_device.meep_backend import solve_device

    def solve(task: SolveTask) -> dict[str, Any]:
        case = DeviceCase.model_validate(task.record)
        fingerprint = result_fingerprint(
            case=case,
            resolution=task.resolution,
            solver_versions=versions,
            source_identity=source_identity,
            study_id=STUDY_ID,
            parent_case=task.case_id,
        )
        capture = io.StringIO()
        started = time.time()
        try:
            with contextlib.redirect_stdout(capture), contextlib.redirect_stderr(capture):
                solved = solve_device(case, task.resolution)
            bundle = publish_result(
                case=case,
                result=solved,
                output_root=output / "bundles" / task.case_id / task.condition,
                solver_versions=versions,
                study_id=STUDY_ID,
                parent_case=task.case_id,
                source_identity=source_identity,
                solver_output_log=capture.getvalue(),
                execution_metadata={
                    "execution_id": f"{STUDY_ID}-{task.case_id}-{task.condition}",
                    "condition": task.condition,
                    "resolution": task.resolution,
                    "started_unix": started,
                },
            )
            if bundle.name != fingerprint:
                raise RuntimeError(
                    f"published fingerprint mismatch: expected {fingerprint}, got {bundle.name}"
                )
            result = read_json(bundle / "result.json")
            metrics = _result_metrics(result)
            status, failures = classify_level(metrics)
            return {
                "case_id": task.case_id,
                "condition": task.condition,
                "resolution": task.resolution,
                "status": status,
                "result_directory": str(bundle),
                "fingerprint": fingerprint,
                "runtime_seconds": result.get("runtime_seconds"),
                "total_transmission": metrics.get("total_transmission"),
                "reflectance": metrics.get("reflectance"),
                "power_balance_residual": metrics.get("power_balance_residual"),
                "power_overshoot": metrics.get("power_overshoot"),
                "mode_purity": metrics.get("mode_purity"),
                "insertion_loss_db": metrics.get("insertion_loss_db"),
                "field_decay_ratio": metrics.get("field_decay_ratio"),
                "phase_rad": _metric(metrics, "phase_rad"),
                "failure_reasons": "; ".join(failures),
            }
        except Exception as error:
            failure = output / "failures" / task.case_id / task.condition
            failure.mkdir(parents=True, exist_ok=True)
            (failure / "solver.log").write_text(
                capture.getvalue() + traceback.format_exc(), encoding="utf-8"
            )
            write_json(failure / "input.json", task.record)
            write_json(failure / "result.json", {
                "schema_version": 1,
                "case_id": task.case_id,
                "condition": task.condition,
                "resolution": task.resolution,
                "status": "failed",
                "error": f"{type(error).__name__}: {error}",
            })
            return {
                "case_id": task.case_id,
                "condition": task.condition,
                "resolution": task.resolution,
                "status": "failed",
                "result_directory": str(failure),
                "fingerprint": fingerprint,
                "runtime_seconds": time.time() - started,
                "failure_reasons": f"{type(error).__name__}: {error}",
            }

    return solve


def _load_metrics(row: Mapping[str, object]) -> dict[str, object]:
    result = read_json(Path(str(row["result_directory"])) / "result.json")
    return _result_metrics(result)


def _row_overlap(first: Mapping[str, object], second: Mapping[str, object]) -> float:
    return phase_aligned_field_overlap(
        *_field_record(Path(str(first["result_directory"]))),
        *_field_record(Path(str(second["result_directory"]))),
        region=FIELD_OVERLAP_REGION,
    )


def _grid_field_audit(
    first: Mapping[str, object], second: Mapping[str, object]
) -> dict[str, float]:
    first_field = _field_record(Path(str(first["result_directory"])))
    second_field = _field_record(Path(str(second["result_directory"])))
    active_overlap, _ = _field_comparison(
        *first_field, *second_field, region=FIELD_OVERLAP_REGION
    )
    input_overlap, input_shift = _field_comparison(
        *first_field, *second_field, region=(-5.0, -1.0, -1.0, 1.0)
    )
    output_overlap, output_shift = _field_comparison(
        *first_field, *second_field, region=(13.0, 17.0, -1.0, 2.0)
    )
    first_phase = _metric(_load_metrics(first), "phase_rad")
    second_phase = _metric(_load_metrics(second), "phase_rad")
    if first_phase is None or second_phase is None:
        raise RuntimeError("desired S-parameter phase is unavailable")
    corrected = grid_phase_difference(
        lower_s_phase=first_phase,
        upper_s_phase=second_phase,
        input_field_phase_shift=input_shift,
        output_field_phase_shift=output_shift,
    )
    return {
        "active_field_overlap": active_overlap,
        "input_field_overlap": input_overlap,
        "output_field_overlap": output_overlap,
        "input_field_phase_shift_rad": input_shift,
        "output_field_phase_shift_rad": output_shift,
        "corrected_phase_drift_rad": corrected,
    }


def _convergence_decisions(rows: list[dict[str, Any]]) -> dict[str, dict[str, object]]:
    decisions: dict[str, dict[str, object]] = {}
    for case_id in build_baseline_records():
        case_rows = {
            int(row["resolution"]): row for row in rows
            if row["case_id"] == case_id and str(row["condition"]).startswith("R")
            and row["status"] != "failed"
        }
        if not all(resolution in case_rows for resolution in RESOLUTIONS):
            decisions[case_id] = {
                "status": "failed", "converged": False,
                "comparison_pair": [14, 18],
                "failure_reasons": ["one or more required solver bundles are missing"],
            }
            continue
        pair = (18, 22) if 22 in case_rows else (14, 18)
        field_audit = _grid_field_audit(case_rows[pair[0]], case_rows[pair[1]])
        overlap = field_audit["active_field_overlap"]
        metrics = {resolution: _load_metrics(row) for resolution, row in case_rows.items()}
        decision = evaluate_convergence(
            metrics,
            field_overlap=overlap,
            comparison_pair=pair,
            corrected_phase_drift=field_audit["corrected_phase_drift_rad"],
        )
        decision["field_overlap"] = overlap
        decision["phase_gauge_audit"] = field_audit
        decisions[case_id] = decision
    return decisions


def _beta_rad_per_um(result: Mapping[str, object]) -> float | None:
    metrics = result.get("metrics")
    ledgers = metrics.get("port_modal_ledgers") if isinstance(metrics, Mapping) else None
    output = ledgers.get("out") if isinstance(ledgers, Mapping) else None
    records = output.get("band_records") if isinstance(output, Mapping) else None
    if not isinstance(records, list):
        return None
    band = next((item for item in records if item.get("band_index") == 1), None)
    vector = band.get("dominant_kpoint") if isinstance(band, Mapping) else None
    if not isinstance(vector, list) or len(vector) < 2:
        return None
    return 2.0 * math.pi * math.hypot(float(vector[0]), float(vector[1]))


def final_case_status(
    convergence_status: str, sensitivity_failures: list[str]
) -> tuple[str, bool]:
    if sensitivity_failures:
        return "sensitivity-failed", False
    if convergence_status == "rejected-physics":
        return "rejected-physics", True
    return "accepted", True


def s2_function_qualified(status: str) -> bool:
    """S2 preregisters numerical gates, but no device-function target."""
    return False


def requires_geometry_field_overlap(condition: str) -> bool:
    """A reverse one-sided drive is not the forward internal field solution."""
    return condition.startswith("sampling-") or condition == "y-mirror"


def _mapped_variant_field(
    condition: str, bundle: Path
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x, y, field = _field_record(bundle)
    if condition == "y-mirror":
        y = -y
        order = np.argsort(y)
        y, field = y[order], field[:, order]
    elif condition == "x-reversed-reciprocal":
        x = 12.0 - x
        order = np.argsort(x)
        x, field = x[order], field[order, :]
    return x, y, field


def _followup_decisions(
    rows: list[dict[str, Any]], convergence: Mapping[str, Mapping[str, object]]
) -> dict[str, dict[str, object]]:
    decisions: dict[str, dict[str, object]] = {}
    for case_id, convergence_record in convergence.items():
        if convergence_record.get("converged") is not True:
            decisions[case_id] = {
                "status": convergence_record["status"],
                "numerically_qualified": False,
                "failure_reasons": list(convergence_record["failure_reasons"]),
                "checks": [],
            }
            continue
        baseline_row = next(
            row for row in rows
            if row["case_id"] == case_id and row["condition"] == "R18"
        )
        baseline_result = read_json(Path(baseline_row["result_directory"]) / "result.json")
        baseline_metrics = _result_metrics(baseline_result)
        baseline_field = _field_record(Path(baseline_row["result_directory"]))
        checks: list[dict[str, object]] = []
        failures: list[str] = []
        for row in rows:
            if row["case_id"] != case_id or row["condition"].startswith("R"):
                continue
            condition = str(row["condition"])
            if row["status"] == "failed":
                checks.append({"condition": condition, "passed": False, "failure_reasons": [row["failure_reasons"]]})
                failures.append(f"{condition}: solver failed")
                continue
            result = read_json(Path(row["result_directory"]) / "result.json")
            metrics = _result_metrics(result)
            gate_audit = _level_gate_audit(metrics)
            reasons = list(gate_audit["measurement_invalid"])
            geometry_check = condition.startswith("sampling-") or condition in {
                "y-mirror", "x-reversed-reciprocal"
            }
            limit = 0.01 if geometry_check else 0.02
            for metric in (
                "total_transmission", "reflectance", "mode_purity",
                "power_balance_residual", "field_decay_ratio",
            ):
                first, second = _metric(baseline_metrics, metric), _metric(metrics, metric)
                if first is None or second is None or abs(second - first) > limit:
                    reasons.append(f"{metric} change exceeds {limit}")
            first_loss = _metric(baseline_metrics, "insertion_loss_db")
            second_loss = _metric(metrics, "insertion_loss_db")
            loss_limit = 0.01 if geometry_check else 0.02
            if first_loss is None or second_loss is None or abs(second_loss - first_loss) > loss_limit:
                reasons.append(f"insertion loss change exceeds {loss_limit} dB")
            first_phase = _metric(baseline_metrics, "phase_rad")
            second_phase = _metric(metrics, "phase_rad")
            displacement = float(row.get("monitor_displacement_um") or 0.0)
            variant_field = _mapped_variant_field(
                condition, Path(str(row["result_directory"]))
            )
            variant_beta = _beta_rad_per_um(result)
            if first_phase is None or second_phase is None or variant_beta is None:
                reasons.append("corrected phase is unavailable")
                phase_drift = None
            else:
                phase_drift = followup_phase_difference(
                    baseline_phase=first_phase,
                    variant_phase=second_phase,
                    monitor_displacement_um=displacement,
                    variant_beta_rad_per_um=variant_beta,
                )
                if abs(phase_drift) > 0.05:
                    reasons.append("corrected phase change exceeds 0.05 rad")
            overlap = None
            time_reversed_overlap = None
            if geometry_check:
                overlap = phase_aligned_field_overlap(
                    *baseline_field, *variant_field, region=FIELD_OVERLAP_REGION
                )
                if condition == "x-reversed-reciprocal":
                    time_reversed_overlap = phase_aligned_field_overlap(
                        *baseline_field,
                        variant_field[0], variant_field[1], np.conj(variant_field[2]),
                        region=FIELD_OVERLAP_REGION,
                    )
                if requires_geometry_field_overlap(condition) and overlap < 0.99:
                    reasons.append("geometry field overlap is below 0.99")
            passed = not reasons
            checks.append({
                "condition": condition,
                "passed": passed,
                "geometry_representation_check": geometry_check,
                "corrected_phase_drift_rad": phase_drift,
                "field_overlap": overlap,
                "time_reversed_field_overlap_diagnostic": time_reversed_overlap,
                "physical_rejection_reasons": gate_audit["rejected_physics"],
                "failure_reasons": reasons,
            })
            if reasons:
                failures.extend(f"{condition}: {reason}" for reason in reasons)
        expected = 9
        if len(checks) != expected:
            failures.append(f"expected {expected} follow-up checks, found {len(checks)}")
        status, numerically_qualified = final_case_status(
            str(convergence_record["status"]), failures
        )
        reported_failures = failures or list(
            convergence_record.get("physical_rejection_reasons", [])
        )
        decisions[case_id] = {
            "status": status,
            "numerically_qualified": numerically_qualified,
            "function_qualified": s2_function_qualified(status),
            "failure_reasons": reported_failures,
            "checks": checks,
        }
    return decisions


def _write_report(
    output: Path,
    rows: list[dict[str, Any]],
    convergence: Mapping[str, Mapping[str, object]],
    final: Mapping[str, Mapping[str, object]],
) -> None:
    import matplotlib.pyplot as plt

    plots = output / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    for axis, case_id in zip(axes, build_baseline_records(), strict=True):
        level_rows = sorted(
            (row for row in rows if row["case_id"] == case_id and row["condition"].startswith("R")),
            key=lambda row: int(row["resolution"]),
        )
        axis.plot(
            [row["resolution"] for row in level_rows],
            [row.get("insertion_loss_db", float("nan")) for row in level_rows],
            marker="o",
        )
        axis.set_title(case_id.replace("s2-", ""))
        axis.set_xlabel("resolution (pixels/um)")
        axis.set_ylabel("insertion loss (dB)")
        axis.grid(alpha=0.3)
    figure.tight_layout()
    figure.savefig(plots / "convergence-insertion-loss.png", dpi=180)
    plt.close(figure)

    lines = [
        "# Progressive S2 Single-Waveguide Results", "",
        "## Scope", "",
        "Three frozen 2D scalar-Ez finite devices were evaluated: a C1 cubic smoothstep S-bend, a sharp polygon dogleg negative control, and a symmetric width taper. The driven field is not a full-vector quasi-TE field and is not Notes7 Psi.", "",
        f"Solver invocations recorded: {len(rows)} (hard limit {HARD_INVOCATION_LIMIT}).", "",
        "Evidence level: grid-converged after any declared rescue, then numerically-qualified only after all applicable OFAT and geometry-equivalence gates.", "",
        "Phase convention: cross-grid phase removes independently measured input/output lead-field gauge changes. Same-resolution OFAT uses the shared modal gauge, with beta*Delta-x only for monitor displacement. Geometry-equivalence cases map port labels and physical coordinates before comparison.", "",
        "## Results", "",
    ]
    for case_id in build_baseline_records():
        decision = convergence[case_id]
        qualification = final[case_id]
        r18 = next((row for row in rows if row["case_id"] == case_id and row["condition"] == "R18"), {})
        lines.extend([
            f"### {case_id}", "",
            f"- Convergence status: `{decision['status']}` using R{decision['comparison_pair'][0]}/R{decision['comparison_pair'][1]}; field overlap `{decision.get('field_overlap')}`.",
            f"- R18 transmission: `{r18.get('total_transmission')}`; reflection: `{r18.get('reflectance')}`; insertion loss: `{r18.get('insertion_loss_db')}` dB; purity: `{r18.get('mode_purity')}`; residual: `{r18.get('power_balance_residual')}`.",
            f"- Final numerical status: `{qualification['status']}`; numerically qualified: `{qualification['numerically_qualified']}`.",
        ])
        if qualification["failure_reasons"]:
            lines.append("- Failed gates: " + "; ".join(map(str, qualification["failure_reasons"])))
        if qualification.get("checks"):
            lines.append("- Follow-ups: " + "; ".join(
                f"{check['condition']}={'pass' if check['passed'] else 'fail'}"
                f" (phase={check.get('corrected_phase_drift_rad')}, overlap={check.get('field_overlap')})"
                for check in qualification["checks"]
            ))
        lines.append("")
    lines.extend([
        "## Interpretation limits", "",
        "High loss or residual in the dogleg is a valid negative-control result when its numerical gates pass. The x-reversed one-sided excitation is gated on mapped reciprocal scattering observables; its mapped full-field overlap is diagnostic only because it is not the forward internal-field boundary-value problem. Unmonitored residual is not independently measured radiation. S2 has no preregistered device-function target, so no case is labeled function-qualified. No 3D, material dispersion, absorption, roughness, or Psi reconstruction was performed.", "",
        "![Convergence insertion loss](plots/convergence-insertion-loss.png)", "",
    ])
    (output / "research-report.md").write_text("\n".join(lines), encoding="utf-8")


def _persist_summary(
    output: Path,
    rows: list[dict[str, Any]],
    convergence: Mapping[str, Mapping[str, object]] | None = None,
    final: Mapping[str, Mapping[str, object]] | None = None,
) -> None:
    write_csv(output / "all-runs.csv", rows)
    write_json(output / "summary.json", {
        "schema_version": 1,
        "campaign_id": STUDY_ID,
        "recorded_invocations": len(rows),
        "accepted_bundles": sum(row["status"] == "accepted" for row in rows),
        "rejected_physics_bundles": sum(row["status"] == "rejected-physics" for row in rows),
        "measurement_invalid_bundles": sum(row["status"] == "measurement-invalid" for row in rows),
        "failed_bundles": sum(row["status"] == "failed" for row in rows),
        "convergence": dict(convergence or {}),
        "final_cases": dict(final or {}),
        "phase_convention": PHASE_CONVENTION,
        "runs": rows,
    })


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    output = args.output.resolve()
    records, tasks, preflight = _preflight(output)
    manifest_path = output / "campaign-manifest.json"
    if output.exists() and not manifest_path.is_file():
        raise RuntimeError(f"output exists without an S2 manifest: {output}")
    if not output.exists():
        output.mkdir(parents=True)
    if manifest_path.is_file():
        manifest = read_json(manifest_path)
        if manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
            raise RuntimeError("existing S2 manifest has different solver lineage")
        manifest["preflight"] = preflight
        manifest["phase_convention"] = PHASE_CONVENTION
        write_json(manifest_path, manifest)
    else:
        manifest = {
            "schema_version": 1,
            "campaign_id": STUDY_ID,
            "status": "preflight_passed",
            "created_unix": time.time(),
            "stable_source_root": str(SOURCE_ROOT),
            "stable_source_commit": STABLE_SOURCE_COMMIT,
            "planned_initial_solves": len(tasks),
            "maximum_planned_solves": 36,
            "hard_invocation_limit": HARD_INVOCATION_LIMIT,
            "solver_invocations": 0,
            "preflight": preflight,
            "phase_convention": PHASE_CONVENTION,
        }
        write_json(manifest_path, manifest)
    for task in tasks:
        write_json(
            output / "inputs" / "baseline" / f"{task.case_id}-R{task.resolution}.json",
            task.record,
        )
    print(json.dumps({
        "status": "preflight_passed",
        "output": str(output),
        "planned_initial_solves": len(tasks),
        "hard_invocation_limit": HARD_INVOCATION_LIMIT,
    }))
    if args.preflight_only:
        return 0

    _activate_frozen_device_imports()
    import meep as mp
    from experiments.maxwell_device.artifacts import producer_identity
    from experiments.maxwell_device.meep_backend import solver_versions

    if mp.count_processors() != 1:
        raise RuntimeError("S2 requires exactly one Meep process")
    source_identity = producer_identity(require_clean=True)
    versions = solver_versions()
    run_solver = _solve_task_factory(output, source_identity, versions)
    previous = read_json(output / "summary.json") if (output / "summary.json").is_file() else {}
    rows = [
        refresh_row_classification(row, _load_metrics(row))
        if row.get("status") != "failed" else dict(row)
        for row in previous.get("runs", [])
    ]
    rows = reconcile_claim_rows(output, rows)
    claim_count = len(list((output / "invocation-claims").glob("*.json")))
    invocation_count = max(
        int(manifest.get("solver_invocations", 0)), len(rows), claim_count
    )
    if invocation_count > HARD_INVOCATION_LIMIT:
        raise RuntimeError("recorded solver invocations exceed the hard limit")
    manifest["solver_invocations"] = invocation_count
    write_json(manifest_path, manifest)

    def solve_task(task: SolveTask) -> dict[str, Any]:
        nonlocal invocation_count
        invocation_count = claim_invocation(output, manifest_path, task)
        row = run_solver(task)
        complete_invocation_claim(output, task, row)
        return row

    initial_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in tasks}]
    initial_rows, added = execute_tasks(
        tasks,
        existing_rows=initial_existing,
        solve_task=solve_task,
        invocation_count=invocation_count,
    )
    invocation_count = int(read_json(manifest_path)["solver_invocations"])
    indexed = {_row_key(row): row for row in rows}
    indexed.update({_row_key(row): row for row in initial_rows})
    rows = list(indexed.values())
    _persist_summary(output, rows)

    convergence = _convergence_decisions(rows)
    rescue_tasks: list[SolveTask] = []
    for case_id, decision in convergence.items():
        if decision["status"] == "grid-sensitive":
            record = copy.deepcopy(records[case_id])
            record["solver"]["resolution"] = 22
            rescue_tasks.append(SolveTask(case_id, "R22", 22, record))
    if rescue_tasks:
        for task in rescue_tasks:
            write_json(output / "inputs" / "rescue" / f"{task.case_id}-R22.json", task.record)
        rescue_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in rescue_tasks}]
        rescue_rows, added = execute_tasks(
            rescue_tasks,
            existing_rows=rescue_existing,
            solve_task=solve_task,
            invocation_count=invocation_count,
        )
        invocation_count = int(read_json(manifest_path)["solver_invocations"])
        indexed.update({_row_key(row): row for row in rescue_rows})
        rows = list(indexed.values())
        convergence = _convergence_decisions(rows)
        _persist_summary(output, rows, convergence)

    converged = {
        case_id for case_id, decision in convergence.items()
        if decision.get("converged") is True
    }
    followups = build_followup_tasks(records, converged)
    for task in followups:
        if task.condition.startswith("monitor-"):
            displacement = task.record["solver"]["monitor_displacements_um"]["out"]
        else:
            displacement = 0.0
        write_json(
            output / "inputs" / "followup" / task.case_id / f"{task.condition}.json",
            task.record,
        )
    followup_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in followups}]
    followup_rows, added = execute_tasks(
        followups,
        existing_rows=followup_existing,
        solve_task=solve_task,
        invocation_count=invocation_count,
    )
    for row in followup_rows:
        task = next(task for task in followups if _task_key(task) == _row_key(row))
        row["monitor_displacement_um"] = (
            task.record["solver"]["monitor_displacements_um"].get("out", 0.0)
        )
    invocation_count = int(read_json(manifest_path)["solver_invocations"])
    indexed.update({_row_key(row): row for row in followup_rows})
    rows = sorted(indexed.values(), key=lambda row: (row["case_id"], row["condition"], row["resolution"]))
    final = _followup_decisions(rows, convergence)
    _persist_summary(output, rows, convergence, final)
    _write_report(output, rows, convergence, final)
    write_csv(output / "convergence-summary.csv", [
        {
            "case_id": case_id,
            "convergence_status": convergence[case_id]["status"],
            "comparison_pair": json.dumps(convergence[case_id]["comparison_pair"]),
            "field_overlap": convergence[case_id].get("field_overlap"),
            "final_status": final[case_id]["status"],
            "numerically_qualified": final[case_id]["numerically_qualified"],
            "failure_reasons": "; ".join(map(str, final[case_id]["failure_reasons"])),
        }
        for case_id in records
    ])
    manifest.update({
        "status": "completed",
        "completed_unix": time.time(),
        "solver_invocations": invocation_count,
        "recorded_runs": len(rows),
        "converged_cases": sorted(converged),
        "numerically_qualified_cases": sorted(
            case_id for case_id, decision in final.items()
            if decision["numerically_qualified"] is True
        ),
    })
    write_json(manifest_path, manifest)
    print(json.dumps({
        "status": "completed",
        "solver_invocations": invocation_count,
        "convergence": convergence,
        "final": final,
        "output": str(output),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
