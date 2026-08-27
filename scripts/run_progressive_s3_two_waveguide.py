#!/usr/bin/env python3
"""Run the frozen progressive S3 two-waveguide research campaign."""

from __future__ import annotations

import argparse
import contextlib
from contextlib import contextmanager
from copy import deepcopy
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


STUDY_ID = "progressive-s3-two-waveguide"
HARD_INVOCATION_LIMIT = 60
BASELINE_SAMPLES = 385
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = Path(
    "/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler"
)
SOURCE_PACKAGE = SOURCE_ROOT / "notes/07_photon_modes_waveguides_and_loss"
PROJECT_PACKAGE = PROJECT_ROOT / "notes/07_photon_modes_waveguides_and_loss"
MODE_ENV_PYTHON = Path(
    "/home/guoba/projects/summer-research/.environments/maxwell-2d/bin/python"
)
STABLE_SOURCE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
ENV_PYTHON = Path(
    "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python"
)
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/progressive-s3-two-waveguide"
)


class SolveTask(NamedTuple):
    case_id: str
    condition: str
    resolution: int
    record: dict[str, Any]


def _straight(
    name: str,
    start: tuple[float, float],
    end: tuple[float, float],
    width_um: float,
    *,
    samples: int = 17,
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


def _quintic(
    name: str,
    *,
    x_start: float,
    length: float,
    y_start: float,
    y_end: float,
    width_um: float,
    samples: int = BASELINE_SAMPLES,
) -> dict[str, Any]:
    delta = y_end - y_start
    return {
        "kind": "polynomial",
        "name": name,
        "x_coefficients": [x_start, length],
        "y_coefficients": [y_start, 0.0, 0.0, 10.0 * delta, -15.0 * delta, 6.0 * delta],
        "parameter_start": 0.0,
        "parameter_end": 1.0,
        "width_um": width_um,
        "samples": samples,
        "minimum_radius_um": None,
    }


def _port(
    name: str,
    *,
    kind: str,
    position: tuple[float, float],
    tangent: tuple[float, float],
    width_um: float,
    path_name: str,
    sample_index: int,
    role: str,
) -> dict[str, Any]:
    return {
        "name": name,
        "kind": kind,
        "position_um": list(position),
        "tangent": list(tangent),
        "width_um": width_um,
        "direction": "toward_device" if kind == "input" else "away_from_device",
        "role": role,
        "mode_band": {"first": 1, "last": 4},
        "path_name": path_name,
        "sample_index": sample_index,
    }


def _connector(name: str, *, x: float, y: float, width_um: float) -> dict[str, Any]:
    half = 0.5 * width_um
    return {
        "kind": "polygon",
        "name": name,
        "vertices": [[x - 0.05, y - half], [x + 0.05, y - half], [x + 0.05, y + half], [x - 0.05, y + half]],
    }


def _base_record(
    case_id: str,
    paths: list[dict[str, Any]],
    ports: list[dict[str, Any]],
    *,
    polygons: list[dict[str, Any]] | None = None,
    resolutions: tuple[int, int, int],
) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "case_id": case_id,
        "analysis_type": "waveguide_device_2d",
        "research_experiment": False,
        "dimensional_model": "2d_scalar_ez",
        "geometry": {
            "kind": "path_layout",
            "sampling_density": BASELINE_SAMPLES,
            "geometric_tolerance_um": 1e-6,
            "paths": paths,
            "polygons": polygons or [],
        },
        "ports": ports,
        "materials": {"core_epsilon": 4.0, "cladding_epsilon": 2.0736},
        "wavelength": {"center_um": 1.55, "fractional_bandwidth": 0.1},
        "source": {"polarization": "Ez", "mode_band": 1, "transverse_span_um": 2.0},
        "boundaries": {"pml_um": 1.0, "padding_um": 1.5, "cell_size_um": None},
        "solver": {
            "backend": "meep",
            "profile": "qualification",
            "resolution": resolutions[-1],
            "convergence_resolutions": list(resolutions),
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
            "S3 finite-device results use the two-dimensional scalar Ez model.",
            "The driven field is not a full-vector quasi-TE field or Notes7 Psi.",
            "Materials are lossless, isotropic, and nondispersive.",
        ],
    }


def _coupler_ports(*, right_x: float, width_b: float) -> list[dict[str, Any]]:
    return [
        _port("a_in", kind="input", position=(-6.0, -2.53), tangent=(1.0, 0.0), width_um=0.66, path_name="a_input_lead", sample_index=4, role="active_input"),
        _port("b_in", kind="output", position=(-6.0, 2.53), tangent=(-1.0, 0.0), width_um=width_b, path_name="b_input_lead", sample_index=12, role="unexcited_input_return"),
        _port("a_out", kind="output", position=(right_x, -2.53), tangent=(1.0, 0.0), width_um=0.66, path_name="a_output_lead", sample_index=12, role="forward_output"),
        _port("b_out", kind="output", position=(right_x, 2.53), tangent=(1.0, 0.0), width_um=width_b, path_name="b_output_lead", sample_index=12, role="forward_output"),
    ]


def _asymmetric_dc() -> dict[str, Any]:
    paths = [
        _straight("a_input_lead", (-8.0, -2.53), (0.0, -2.53), 0.66),
        _straight("b_input_lead", (0.0, 2.53), (-8.0, 2.53), 0.60),
        _quintic("a_approach", x_start=0.0, length=12.0, y_start=-2.53, y_end=-0.515, width_um=0.66),
        _quintic("b_approach", x_start=0.0, length=12.0, y_start=2.53, y_end=0.515, width_um=0.60),
        _straight("a_coupling", (12.0, -0.515), (18.0, -0.515), 0.66, samples=BASELINE_SAMPLES),
        _straight("b_coupling", (12.0, 0.515), (18.0, 0.515), 0.60, samples=BASELINE_SAMPLES),
        _quintic("a_departure", x_start=18.0, length=12.0, y_start=-0.515, y_end=-2.53, width_um=0.66),
        _quintic("b_departure", x_start=18.0, length=12.0, y_start=0.515, y_end=2.53, width_um=0.60),
        _straight("a_output_lead", (30.0, -2.53), (38.0, -2.53), 0.66),
        _straight("b_output_lead", (30.0, 2.53), (38.0, 2.53), 0.60),
    ]
    connectors = [
        _connector("a_join_12", x=12.0, y=-0.515, width_um=0.66),
        _connector("a_join_18", x=18.0, y=-0.515, width_um=0.66),
        _connector("b_join_12", x=12.0, y=0.515, width_um=0.60),
        _connector("b_join_18", x=18.0, y=0.515, width_um=0.60),
    ]
    return _base_record("s3-asymmetric-dc", paths, _coupler_ports(right_x=36.0, width_b=0.60), polygons=connectors, resolutions=(14, 18, 22))


def _varying_gap_coupler() -> dict[str, Any]:
    paths = [
        _straight("a_input_lead", (-8.0, -2.53), (0.0, -2.53), 0.66),
        _straight("b_input_lead", (0.0, 2.53), (-8.0, 2.53), 0.66),
        _quintic("a_approach", x_start=0.0, length=12.0, y_start=-2.53, y_end=-0.53, width_um=0.66),
        _quintic("b_approach", x_start=0.0, length=12.0, y_start=2.53, y_end=0.53, width_um=0.66),
        _quintic("a_departure", x_start=12.0, length=12.0, y_start=-0.53, y_end=-2.53, width_um=0.66),
        _quintic("b_departure", x_start=12.0, length=12.0, y_start=0.53, y_end=2.53, width_um=0.66),
        _straight("a_output_lead", (24.0, -2.53), (32.0, -2.53), 0.66),
        _straight("b_output_lead", (24.0, 2.53), (32.0, 2.53), 0.66),
    ]
    connectors = [
        _connector("a_join_12", x=12.0, y=-0.53, width_um=0.66),
        _connector("b_join_12", x=12.0, y=0.53, width_um=0.66),
    ]
    return _base_record("s3-varying-gap-coupler", paths, _coupler_ports(right_x=30.0, width_b=0.66), polygons=connectors, resolutions=(14, 18, 22))


def _asymmetric_y() -> dict[str, Any]:
    paths = [
        _straight("input_lead", (-8.0, 0.0), (0.0, 0.0), 0.66),
        _quintic("upper_branch", x_start=0.0, length=14.0, y_start=0.0, y_end=1.30, width_um=0.66),
        _quintic("lower_branch", x_start=0.0, length=14.0, y_start=0.0, y_end=-0.78, width_um=0.66),
        _straight("upper_output_lead", (14.0, 1.30), (22.0, 1.30), 0.66),
        _straight("lower_output_lead", (14.0, -0.78), (22.0, -0.78), 0.66),
    ]
    ports = [
        _port("in", kind="input", position=(-6.0, 0.0), tangent=(1.0, 0.0), width_um=0.66, path_name="input_lead", sample_index=4, role="active_input"),
        _port("upper", kind="output", position=(20.0, 1.30), tangent=(1.0, 0.0), width_um=0.66, path_name="upper_output_lead", sample_index=12, role="forward_output"),
        _port("lower", kind="output", position=(20.0, -0.78), tangent=(1.0, 0.0), width_um=0.66, path_name="lower_output_lead", sample_index=12, role="forward_output"),
    ]
    polygons = [{
        "kind": "polygon",
        "name": "connected_throat",
        "vertices": [[-0.5, -0.33], [0.5, -0.33], [0.5, 0.33], [-0.5, 0.33]],
    }]
    return _base_record("s3-asymmetric-y", paths, ports, polygons=polygons, resolutions=(10, 14, 18))


def build_device_records() -> dict[str, dict[str, Any]]:
    return {
        "s3-asymmetric-dc": _asymmetric_dc(),
        "s3-varying-gap-coupler": _varying_gap_coupler(),
        "s3-asymmetric-y": _asymmetric_y(),
    }


def structural_changes(first: object, second: object, prefix: str = "") -> list[str]:
    if isinstance(first, Mapping) and isinstance(second, Mapping):
        changes: list[str] = []
        for key in sorted(set(first) | set(second)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in first or key not in second:
                changes.append(path)
            else:
                changes.extend(structural_changes(first[key], second[key], path))
        return changes
    if isinstance(first, (list, tuple)) and isinstance(second, (list, tuple)):
        if len(first) != len(second):
            return [prefix]
        changes = []
        for index, (left, right) in enumerate(zip(first, second)):
            changes.extend(structural_changes(left, right, f"{prefix}[{index}]"))
        return changes
    return [] if first == second else [prefix]


def build_initial_device_tasks(
    records: Mapping[str, Mapping[str, Any]],
) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for case_id in ("s3-asymmetric-dc", "s3-varying-gap-coupler", "s3-asymmetric-y"):
        baseline = records[case_id]
        for resolution in baseline["solver"]["convergence_resolutions"]:
            record = deepcopy(baseline)
            record["solver"]["resolution"] = resolution
            tasks.append(SolveTask(case_id, "grid", resolution, record))
    return tasks


def maximum_solver_invocations(*, mode_block_supported: bool) -> int:
    return (9 if mode_block_supported else 0) + 9 + 21 + 6 + 8 + (5 if mode_block_supported else 3) + 2


def build_device_followup_tasks(
    records: Mapping[str, Mapping[str, Any]],
    decisions: Mapping[str, Mapping[str, object]],
) -> list[SolveTask]:
    tasks: list[SolveTask] = []
    for case_id in ("s3-asymmetric-dc", "s3-varying-gap-coupler", "s3-asymmetric-y"):
        decision = decisions.get(case_id, {})
        if not decision.get("converged", False) or decision.get("status") not in {"accepted", "rejected-physics"}:
            continue
        pair = decision.get("comparison_pair", [])
        resolution = int(pair[-1]) if isinstance(pair, (list, tuple)) and pair else int(records[case_id]["solver"]["resolution"])
        baseline = records[case_id]
        output_names = [port["name"] for port in baseline["ports"] if port["role"] == "forward_output"]
        definitions = (
            ("pml-low", ("boundaries", "pml_um"), 0.8),
            ("pml-high", ("boundaries", "pml_um"), 1.2),
            ("padding-low", ("boundaries", "padding_um"), 1.2),
            ("padding-high", ("boundaries", "padding_um"), 1.8),
            ("monitor-near", ("solver", "monitor_displacements_um"), {name: 0.5 for name in output_names}),
            ("monitor-far", ("solver", "monitor_displacements_um"), {name: -0.5 for name in output_names}),
            ("decay-strict", ("solver", "decay_by"), 1e-4),
        )
        for condition, (section, field), value in definitions:
            record = deepcopy(baseline)
            record["solver"]["resolution"] = resolution
            record[section][field] = value
            tasks.append(SolveTask(case_id, condition, resolution, record))
        for samples in (193, 769):
            record = deepcopy(baseline)
            record["solver"]["resolution"] = resolution
            record["geometry"]["sampling_density"] = samples
            for path in record["geometry"]["paths"]:
                if "lead" not in path["name"]:
                    path["samples"] = samples
            tasks.append(SolveTask(case_id, f"sampling-{samples}", resolution, record))
    if len(tasks) > 27:
        raise RuntimeError("planned S3 device follow-ups exceed 27 solves")
    return tasks


def _source_column_record(
    baseline: Mapping[str, Any], active_name: str
) -> dict[str, Any]:
    record = deepcopy(baseline)
    longitudinally_reflected = (
        str(baseline["case_id"]) in {"s3-asymmetric-dc", "s3-varying-gap-coupler"}
        and next(
            port for port in baseline["ports"] if port["name"] == active_name
        )["position_um"][0]
        > max(port["position_um"][0] for port in baseline["ports"]) / 2.0
    )
    if longitudinally_reflected:
        port_x = [float(port["position_um"][0]) for port in record["ports"]]
        mirror_x = 0.5 * (min(port_x) + max(port_x))
        for path in record["geometry"]["paths"]:
            if path["kind"] == "straight":
                path["start"][0] = 2.0 * mirror_x - float(path["start"][0])
                path["end"][0] = 2.0 * mirror_x - float(path["end"][0])
            else:
                coefficients = [float(value) for value in path["x_coefficients"]]
                path["x_coefficients"] = [
                    2.0 * mirror_x - coefficients[0],
                    *[-value for value in coefficients[1:]],
                ]
        for polygon in record["geometry"]["polygons"]:
            for vertex in polygon["vertices"]:
                vertex[0] = 2.0 * mirror_x - float(vertex[0])
        for port in record["ports"]:
            port["position_um"][0] = 2.0 * mirror_x - float(port["position_um"][0])
            port["tangent"][0] = -float(port["tangent"][0])
    record["case_id"] = f"{baseline['case_id']}--source-{active_name}"
    paths = {path["name"]: path for path in record["geometry"]["paths"]}
    ports = {port["name"]: port for port in record["ports"]}
    active_x = ports[active_name]["position_um"][0]
    for name, port in ports.items():
        is_active = name == active_name
        side_is_left = port["position_um"][0] < 0.0
        port["kind"] = "input" if is_active else "output"
        port["direction"] = "toward_device" if is_active else "away_from_device"
        if is_active:
            port["role"] = "active_input"
        elif port["position_um"][0] == active_x:
            port["role"] = "unexcited_input_return"
        else:
            port["role"] = "forward_output"
        desired_tangent_x = (
            1.0
            if (is_active and side_is_left) or (not is_active and not side_is_left)
            else -1.0
        )
        if float(port["tangent"][0]) != desired_tangent_x:
            path = paths[port["path_name"]]
            if path["kind"] != "straight":
                raise ValueError(f"physical port {name} is not on a reversible straight lead")
            path["start"], path["end"] = path["end"], path["start"]
            port["sample_index"] = int(path["samples"]) - 1 - int(port["sample_index"])
        port["tangent"] = [desired_tangent_x, 0.0]
    return record


def build_s_matrix_tasks(
    records: Mapping[str, Mapping[str, Any]],
    stable_case_ids: set[str],
    resolutions: Mapping[str, int] | None = None,
) -> tuple[list[SolveTask], dict[str, Any]]:
    tasks: list[SolveTask] = []
    columns: dict[str, list[str]] = {}
    for case_id in ("s3-asymmetric-dc", "s3-varying-gap-coupler", "s3-asymmetric-y"):
        if case_id not in stable_case_ids:
            continue
        baseline = records[case_id]
        port_names = [port["name"] for port in baseline["ports"]]
        baseline_active = next(port["name"] for port in baseline["ports"] if port["role"] == "active_input")
        columns[case_id] = port_names
        resolution = int((resolutions or {}).get(case_id, baseline["solver"]["resolution"]))
        for active_name in port_names:
            if active_name == baseline_active:
                continue
            record = _source_column_record(baseline, active_name)
            record["solver"]["resolution"] = resolution
            reflected = (
                case_id in {"s3-asymmetric-dc", "s3-varying-gap-coupler"}
                and next(
                    port for port in baseline["ports"] if port["name"] == active_name
                )["position_um"][0]
                > max(port["position_um"][0] for port in baseline["ports"]) / 2.0
            )
            condition = (
                f"source-reflected-{active_name}" if reflected else f"source-{active_name}"
            )
            tasks.append(SolveTask(case_id, condition, resolution, record))
    if len(tasks) > 8:
        raise RuntimeError("planned S3 screening S-matrix additions exceed eight solves")
    return tasks, {
        "phase_gauge": "exp(-i omega t) with each coefficient referenced at its declared physical port plane",
        "columns": columns,
        "qualification_scope": "single-grid physical-port band-1 screening matrix",
    }


def preflight_s_matrix_columns(
    records: Mapping[str, Mapping[str, Any]],
    tasks: list[SolveTask],
) -> dict[str, Any]:
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    checks: list[dict[str, Any]] = []
    with _isolated_frozen_device_imports() as (DeviceCase, build_path_layout):
        baseline_unions = {}
        for case_id, record in records.items():
            layout = build_path_layout(DeviceCase.model_validate(record), validate_ports=True)
            baseline_unions[case_id] = unary_union([Polygon(vertices) for vertices in layout.polygon_vertices])
        for task in tasks:
            case = DeviceCase.model_validate(task.record)
            layout = build_path_layout(case, validate_ports=True)
            realized = unary_union([Polygon(vertices) for vertices in layout.polygon_vertices])
            geometry_difference = realized.symmetric_difference(baseline_unions[task.case_id]).area
            ports = {port.name: port for port in layout.ports}
            normals_valid = all(
                list(port.outward_tangent)
                == ([-1.0, 0.0] if port.position[0] < 0.0 else [1.0, 0.0])
                for port in ports.values()
            )
            checks.append(
                {
                    "case_id": task.case_id,
                    "condition": task.condition,
                    "schema_valid": True,
                    "physical_geometry_unchanged": geometry_difference <= 1e-12,
                    "outward_normals_valid": normals_valid,
                    "one_active_input": sum(port["kind"] == "input" for port in task.record["ports"]) == 1,
                }
            )
    return {
        "passed": all(
            item["schema_valid"]
            and item["physical_geometry_unchanged"]
            and item["outward_normals_valid"]
            and item["one_active_input"]
            for item in checks
        ),
        "solver_invocations": 0,
        "columns": checks,
    }


def assemble_screening_s_matrix(
    port_names: list[str],
    columns: Mapping[str, Mapping[str, object]],
) -> np.ndarray:
    if set(columns) != set(port_names):
        raise ValueError("screening S matrix requires exactly one column per physical port")
    matrix = np.empty((len(port_names), len(port_names)), dtype=complex)
    for column_index, source in enumerate(port_names):
        parameters = columns[source].get("s_parameters")
        if not isinstance(parameters, Mapping):
            raise ValueError(f"source {source} has no S-parameter record")
        for row_index, output in enumerate(port_names):
            key = f"{output}:1,{source}:1"
            value = parameters.get(key)
            if not isinstance(value, Mapping) or "real" not in value or "imag" not in value:
                raise ValueError(f"missing physical-port band-1 coefficient {key}")
            matrix[row_index, column_index] = complex(float(value["real"]), float(value["imag"]))
    if not np.all(np.isfinite(matrix)):
        raise ValueError("screening S matrix contains non-finite coefficients")
    return matrix


def screening_s_diagnostics(matrix: np.ndarray) -> dict[str, object]:
    values = np.asarray(matrix, dtype=complex)
    if values.ndim != 2 or values.shape[0] != values.shape[1] or not values.size:
        raise ValueError("screening S matrix must be non-empty and square")
    if not np.all(np.isfinite(values)):
        raise ValueError("screening S matrix contains non-finite coefficients")
    singular_max = float(np.linalg.svd(values, compute_uv=False)[0])
    power_difference = 0.0
    complex_difference = 0.0
    for row in range(values.shape[0]):
        for column in range(row + 1, values.shape[1]):
            power_difference = max(
                power_difference,
                abs(abs(values[row, column]) ** 2 - abs(values[column, row]) ** 2),
            )
            complex_difference = max(
                complex_difference,
                abs(values[row, column] - values[column, row]),
            )
    return {
        "passed": (
            not _exceeds(singular_max, 1.02)
            and not _exceeds(power_difference, 0.02)
            and not _exceeds(complex_difference, 0.02)
        ),
        "maximum_singular_value": singular_max,
        "maximum_power_reciprocity_difference": power_difference,
        "maximum_complex_reciprocity_difference": complex_difference,
        "common_port_phase_gauge": "one shared global phase; absolute reciprocity differences are invariant",
        "scope": "physical-port band-1 single-grid screening submatrix",
    }


def result_metrics(result: Mapping[str, object]) -> dict[str, object]:
    source_metrics = result.get("metrics")
    values = dict(source_metrics) if isinstance(source_metrics, Mapping) else {}
    source_multi = result.get("multiport_metrics")
    source_multi = source_multi if isinstance(source_multi, Mapping) else {}
    splitting = source_multi.get("splitting_ratio", source_multi.get("splitting_fractions", {}))
    output_phase = source_multi.get("output_phase_difference_rad")
    parameters = result.get("s_parameters")
    parameters = parameters if isinstance(parameters, Mapping) else {}
    if output_phase is None:
        ports = result.get("ports")
        ports = ports if isinstance(ports, list) else []
        active = next(
            (str(port["name"]) for port in ports if isinstance(port, Mapping) and port.get("role") == "active_input"),
            None,
        )
        outputs = [
            str(port["name"])
            for port in ports
            if isinstance(port, Mapping) and port.get("role") == "forward_output"
        ]
        if active is not None and len(outputs) == 2:
            records = [parameters.get(f"{name}:1,{active}:1") for name in outputs]
            if all(isinstance(item, Mapping) and "real" in item and "imag" in item for item in records):
                amplitudes = [complex(float(item["real"]), float(item["imag"])) for item in records]
                output_phase = _wrapped(float(np.angle(amplitudes[1])) - float(np.angle(amplitudes[0])))
    values["multiport_metrics"] = {
        "splitting_fractions": dict(splitting) if isinstance(splitting, Mapping) else {},
        "normalized_imbalance": source_multi.get("imbalance", source_multi.get("normalized_imbalance")),
        "output_phase_difference_rad": output_phase,
    }
    values["physical_port_band1_s_parameters"] = (
        dict(parameters) if isinstance(parameters, Mapping) else {}
    )
    return values


def _bundle_field(bundle: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with np.load(Path(bundle) / "fields.npz") as arrays:
        x = np.asarray(arrays["x"], dtype=float)
        y = np.asarray(arrays["y"], dtype=float)
        field = np.asarray(arrays["ez"], dtype=complex)
    result = read_json(Path(bundle) / "result.json")
    shift = result.get("geometry", {}).get("coordinate_shift")
    if not isinstance(shift, list) or len(shift) != 2:
        raise ValueError(f"bundle lacks a two-dimensional coordinate shift: {bundle}")
    return x - float(shift[0]), y - float(shift[1]), field


def _field_comparison(
    first: tuple[np.ndarray, np.ndarray, np.ndarray],
    second: tuple[np.ndarray, np.ndarray, np.ndarray],
    *,
    region: tuple[float, float, float, float],
) -> tuple[float, float]:
    from scipy.interpolate import RegularGridInterpolator

    first_x, first_y, first_field = first
    second_x, second_y, second_field = second
    x_low = max(float(first_x[0]), float(second_x[0]), region[0])
    x_high = min(float(first_x[-1]), float(second_x[-1]), region[1])
    y_low = max(float(first_y[0]), float(second_y[0]), region[2])
    y_high = min(float(first_y[-1]), float(second_y[-1]), region[3])
    selected_x = first_x[(first_x >= x_low) & (first_x <= x_high)]
    selected_y = first_y[(first_y >= y_low) & (first_y <= y_high)]
    if len(selected_x) < 2 or len(selected_y) < 2:
        raise ValueError("fields have no two-dimensional common physical region")
    x_mask = (first_x >= x_low) & (first_x <= x_high)
    y_mask = (first_y >= y_low) & (first_y <= y_high)
    reference = first_field[np.ix_(x_mask, y_mask)]
    grid_x, grid_y = np.meshgrid(selected_x, selected_y, indexing="ij")
    candidate = RegularGridInterpolator(
        (second_x, second_y), second_field, bounds_error=True
    )(np.column_stack((grid_x.ravel(), grid_y.ravel()))).reshape(reference.shape)
    left, right = reference.ravel(), candidate.ravel()
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator == 0.0:
        raise ValueError("field overlap is undefined for a zero-norm field")
    product = np.vdot(left, right)
    return float(abs(product) / denominator), float(np.angle(product))


def phase_aligned_bundle_overlap(
    first_bundle: Path,
    second_bundle: Path,
    *,
    region: tuple[float, float, float, float],
) -> float:
    overlap, _ = _field_comparison(
        _bundle_field(first_bundle), _bundle_field(second_bundle), region=region
    )
    return overlap


def corrected_relative_output_phase_drift(
    *,
    lower_relative_phase: float,
    upper_relative_phase: float,
    first_output_field_phase_shift: float,
    second_output_field_phase_shift: float,
) -> float:
    raw = _wrapped(upper_relative_phase - lower_relative_phase)
    gauge_change = _wrapped(
        second_output_field_phase_shift - first_output_field_phase_shift
    )
    return _wrapped(raw - gauge_change)


def final_device_status(
    convergence_status: str, sensitivity_failures: list[str]
) -> tuple[str, bool]:
    if sensitivity_failures:
        return "sensitivity-failed", False
    if convergence_status == "rejected-physics":
        return "rejected-physics", True
    return "accepted", True


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _task_key(task: SolveTask) -> tuple[str, str, int]:
    return task.case_id, task.condition, task.resolution


def _row_key(row: Mapping[str, object]) -> tuple[str, str, int]:
    return str(row["case_id"]), str(row["condition"]), int(row["resolution"])


def _invocation_claim_path(output: Path, task: SolveTask) -> Path:
    digest = hashlib.sha256(
        json.dumps(
            [task.case_id, task.condition, task.resolution, task.record],
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return output / "invocation-claims" / f"{digest}.json"


def claim_invocation(output: Path, manifest_path: Path, task: SolveTask) -> int:
    claim_path = _invocation_claim_path(output, task)
    if claim_path.exists():
        raise RuntimeError(f"solver invocation is already claimed: {task.condition}")
    manifest = read_json(manifest_path)
    count = int(manifest.get("solver_invocations", 0))
    if count >= HARD_INVOCATION_LIMIT:
        raise RuntimeError("hard invocation limit has been reached")
    write_json(
        claim_path,
        {
            "schema_version": 1,
            "case_id": task.case_id,
            "condition": task.condition,
            "resolution": task.resolution,
            "claimed_unix": time.time(),
            "state": "started",
        },
    )
    count += 1
    manifest["solver_invocations"] = count
    write_json(manifest_path, manifest)
    return count


def complete_invocation_claim(
    output: Path, task: SolveTask, row: Mapping[str, object]
) -> None:
    claim_path = _invocation_claim_path(output, task)
    claim = read_json(claim_path)
    claim.update({"state": "completed", "completed_unix": time.time(), "row": dict(row)})
    write_json(claim_path, claim)


def execute_tasks(
    tasks: list[SolveTask],
    *,
    existing_rows: list[dict[str, Any]],
    solve_task: Any,
    invocation_count: int,
) -> tuple[list[dict[str, Any]], int]:
    indexed = {_row_key(row): row for row in existing_rows}
    missing = [task for task in tasks if _task_key(task) not in indexed]
    if invocation_count + len(missing) > HARD_INVOCATION_LIMIT:
        raise RuntimeError("hard invocation limit would be exceeded")
    for task in missing:
        indexed[_task_key(task)] = solve_task(task)
    return [indexed[_task_key(task)] for task in tasks], len(missing)


def reconcile_claim_rows(
    output: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    indexed = {_row_key(row): dict(row) for row in rows}
    claim_root = output / "invocation-claims"
    if not claim_root.is_dir():
        return list(indexed.values())
    for path in sorted(claim_root.glob("*.json")):
        claim = read_json(path)
        key = (str(claim["case_id"]), str(claim["condition"]), int(claim["resolution"]))
        saved = claim.get("row")
        if key in indexed:
            continue
        if claim.get("state") == "completed" and isinstance(saved, Mapping):
            indexed[key] = dict(saved)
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


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def _activate_frozen_device_imports() -> None:
    for name in tuple(sys.modules):
        if name == "experiments" or name.startswith("experiments."):
            sys.modules.pop(name, None)
    source_text = str(SOURCE_PACKAGE)
    sys.path[:] = [entry for entry in sys.path if entry != source_text]
    sys.path.insert(0, source_text)


def _solve_task_factory(
    output: Path,
    source_identity: Mapping[str, object],
    versions: Mapping[str, str],
):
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
                    "execution_id": f"{STUDY_ID}-{task.case_id}-{task.condition}-R{task.resolution}",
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
            metrics = result_metrics(result)
            measurement, physical = _level_audit(metrics)
            status = (
                "measurement-invalid"
                if measurement
                else "rejected-physics"
                if physical
                else "accepted"
            )
            multi = metrics.get("multiport_metrics", {})
            active = next(
                port["name"] for port in task.record["ports"] if port["role"] == "active_input"
            )
            displacement_values = set(task.record["solver"]["monitor_displacements_um"].values())
            displacement = next(iter(displacement_values)) if len(displacement_values) == 1 else 0.0
            return {
                "case_id": task.case_id,
                "record_case_id": task.record["case_id"],
                "condition": task.condition,
                "resolution": task.resolution,
                "active_input": active,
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
                "splitting_fractions": json.dumps(multi.get("splitting_fractions", {}), sort_keys=True),
                "normalized_imbalance": multi.get("normalized_imbalance"),
                "output_phase_difference_rad": multi.get("output_phase_difference_rad"),
                "monitor_displacement_um": displacement,
                "failure_reasons": "; ".join(measurement + physical),
            }
        except Exception as error:
            failure = output / "failures" / task.case_id / f"{task.condition}-R{task.resolution}"
            failure.mkdir(parents=True, exist_ok=True)
            (failure / "solver.log").write_text(
                capture.getvalue() + traceback.format_exc(), encoding="utf-8"
            )
            write_json(failure / "input.json", task.record)
            write_json(
                failure / "result.json",
                {
                    "schema_version": 1,
                    "case_id": task.case_id,
                    "condition": task.condition,
                    "resolution": task.resolution,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                },
            )
            return {
                "case_id": task.case_id,
                "record_case_id": task.record["case_id"],
                "condition": task.condition,
                "resolution": task.resolution,
                "active_input": next(
                    port["name"] for port in task.record["ports"] if port["role"] == "active_input"
                ),
                "status": "failed",
                "result_directory": str(failure),
                "fingerprint": fingerprint,
                "runtime_seconds": time.time() - started,
                "failure_reasons": f"{type(error).__name__}: {error}",
            }

    return solve


def _load_metrics(row: Mapping[str, object]) -> dict[str, object]:
    return result_metrics(read_json(Path(str(row["result_directory"])) / "result.json"))


def _field_regions(case_id: str) -> tuple[tuple[float, float, float, float], tuple[tuple[float, float, float, float], tuple[float, float, float, float]]]:
    if case_id == "s3-asymmetric-dc":
        return (0.0, 30.0, -3.1, 3.1), ((31.0, 35.0, -3.2, -1.8), (31.0, 35.0, 1.8, 3.2))
    if case_id == "s3-varying-gap-coupler":
        return (0.0, 24.0, -3.1, 3.1), ((25.0, 29.0, -3.2, -1.8), (25.0, 29.0, 1.8, 3.2))
    return (0.0, 14.0, -1.3, 1.8), ((15.0, 19.0, 0.8, 1.8), (15.0, 19.0, -1.3, -0.3))


def _grid_field_audit(
    case_id: str,
    first_row: Mapping[str, object],
    second_row: Mapping[str, object],
) -> dict[str, float]:
    active_region, output_regions = _field_regions(case_id)
    first_bundle = Path(str(first_row["result_directory"]))
    second_bundle = Path(str(second_row["result_directory"]))
    first_field, second_field = _bundle_field(first_bundle), _bundle_field(second_bundle)
    active_overlap, _ = _field_comparison(first_field, second_field, region=active_region)
    output_a_overlap, output_a_shift = _field_comparison(
        first_field, second_field, region=output_regions[0]
    )
    output_b_overlap, output_b_shift = _field_comparison(
        first_field, second_field, region=output_regions[1]
    )
    first_multi = _load_metrics(first_row)["multiport_metrics"]
    second_multi = _load_metrics(second_row)["multiport_metrics"]
    first_phase = _number(first_multi.get("output_phase_difference_rad"))
    second_phase = _number(second_multi.get("output_phase_difference_rad"))
    if first_phase is None or second_phase is None:
        raise RuntimeError("desired band-1 relative output phase is unavailable")
    corrected = corrected_relative_output_phase_drift(
        lower_relative_phase=first_phase,
        upper_relative_phase=second_phase,
        first_output_field_phase_shift=output_a_shift,
        second_output_field_phase_shift=output_b_shift,
    )
    return {
        "active_field_overlap": active_overlap,
        "first_output_field_overlap": output_a_overlap,
        "second_output_field_overlap": output_b_overlap,
        "first_output_field_phase_shift_rad": output_a_shift,
        "second_output_field_phase_shift_rad": output_b_shift,
        "corrected_phase_drift_rad": abs(corrected),
    }


def _convergence_decisions(
    rows: list[dict[str, Any]], records: Mapping[str, Mapping[str, Any]]
) -> dict[str, dict[str, object]]:
    decisions: dict[str, dict[str, object]] = {}
    for case_id in records:
        level_rows = sorted(
            (
                row
                for row in rows
                if row["case_id"] == case_id
                and row["condition"] in {"grid", "grid-rescue"}
            ),
            key=lambda row: int(row["resolution"]),
        )
        complete = [row for row in level_rows if row.get("status") != "failed"]
        if len(complete) < 2:
            decisions[case_id] = {
                "status": "measurement-invalid",
                "converged": False,
                "measurement_valid": False,
                "comparison_pair": [int(row["resolution"]) for row in complete[-2:]],
                "failure_reasons": ["fewer than two complete grid levels are available"],
                "physical_rejection_reasons": [],
            }
            continue
        first, second = complete[-2], complete[-1]
        audit = _grid_field_audit(case_id, first, second)
        levels = {int(row["resolution"]): _load_metrics(row) for row in complete}
        decision = evaluate_device_convergence(
            levels,
            field_overlap=audit["active_field_overlap"],
            comparison_pair=(int(first["resolution"]), int(second["resolution"])),
            corrected_phase_drift=audit["corrected_phase_drift_rad"],
        )
        decision["phase_gauge_audit"] = audit
        decisions[case_id] = decision
    return decisions


def _port_beta(result: Mapping[str, object], port_name: str) -> float | None:
    metrics = result.get("metrics")
    ledgers = metrics.get("port_modal_ledgers") if isinstance(metrics, Mapping) else None
    ledger = ledgers.get(port_name) if isinstance(ledgers, Mapping) else None
    records = ledger.get("band_records") if isinstance(ledger, Mapping) else None
    if not isinstance(records, list):
        return None
    band = next((item for item in records if item.get("band_index") == 1), None)
    vector = band.get("dominant_kpoint") if isinstance(band, Mapping) else None
    if not isinstance(vector, list) or len(vector) < 2:
        return None
    return 2.0 * math.pi * math.hypot(float(vector[0]), float(vector[1]))


def _followup_decisions(
    rows: list[dict[str, Any]],
    convergence: Mapping[str, Mapping[str, object]],
    records: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, object]]:
    decisions: dict[str, dict[str, object]] = {}
    for case_id, convergence_record in convergence.items():
        if convergence_record.get("converged") is not True:
            decisions[case_id] = {
                "status": convergence_record["status"],
                "numerically_qualified": False,
                "failure_reasons": list(convergence_record.get("failure_reasons", [])),
                "checks": [],
            }
            continue
        baseline_resolution = int(convergence_record["comparison_pair"][-1])
        baseline_row = next(
            row
            for row in rows
            if row["case_id"] == case_id
            and row["condition"] in {"grid", "grid-rescue"}
            and int(row["resolution"]) == baseline_resolution
        )
        baseline_result = read_json(Path(str(baseline_row["result_directory"])) / "result.json")
        baseline_metrics = result_metrics(baseline_result)
        baseline_field = _bundle_field(Path(str(baseline_row["result_directory"])))
        _, output_regions = _field_regions(case_id)
        forward_names = [
            port["name"] for port in records[case_id]["ports"] if port["role"] == "forward_output"
        ]
        checks: list[dict[str, object]] = []
        failures: list[str] = []
        followup_rows = [
            row
            for row in rows
            if row["case_id"] == case_id
            and row["condition"]
            in {
                "pml-low", "pml-high", "padding-low", "padding-high",
                "monitor-near", "monitor-far", "decay-strict",
                "sampling-193", "sampling-769",
            }
        ]
        for row in followup_rows:
            condition = str(row["condition"])
            reasons: list[str] = []
            if row.get("status") == "failed":
                reasons.append(str(row.get("failure_reasons", "solver failed")))
                checks.append({"condition": condition, "passed": False, "failure_reasons": reasons})
                failures.extend(f"{condition}: {reason}" for reason in reasons)
                continue
            result = read_json(Path(str(row["result_directory"])) / "result.json")
            metrics = result_metrics(result)
            measurement, physical = _level_audit(metrics)
            reasons.extend(measurement)
            geometry_check = condition.startswith("sampling-")
            limit = 0.01 if geometry_check else 0.02
            for metric in (
                "total_transmission", "reflectance", "mode_purity", "power_balance_residual"
            ):
                first, second = _number(baseline_metrics.get(metric)), _number(metrics.get(metric))
                if first is None or second is None or _exceeds(abs(second - first), limit):
                    reasons.append(f"{metric} change exceeds {limit}")
            first_loss = _number(baseline_metrics.get("insertion_loss_db"))
            second_loss = _number(metrics.get("insertion_loss_db"))
            loss_limit = 0.01 if geometry_check else 0.02
            if first_loss is None or second_loss is None or _exceeds(abs(second_loss - first_loss), loss_limit):
                reasons.append(f"insertion loss change exceeds {loss_limit} dB")
            first_multi = baseline_metrics["multiport_metrics"]
            second_multi = metrics["multiport_metrics"]
            first_splits = first_multi.get("splitting_fractions", {})
            second_splits = second_multi.get("splitting_fractions", {})
            if set(first_splits) != set(second_splits) or any(
                _exceeds(abs(float(second_splits[name]) - float(first_splits[name])), limit)
                for name in first_splits
            ):
                reasons.append(f"split fraction change exceeds {limit}")
            first_imbalance = _number(first_multi.get("normalized_imbalance"))
            second_imbalance = _number(second_multi.get("normalized_imbalance"))
            if first_imbalance is None or second_imbalance is None or _exceeds(abs(second_imbalance - first_imbalance), limit):
                reasons.append(f"imbalance change exceeds {limit}")
            first_phase = _number(first_multi.get("output_phase_difference_rad"))
            second_phase = _number(second_multi.get("output_phase_difference_rad"))
            displacement = float(row.get("monitor_displacement_um") or 0.0)
            betas = [_port_beta(result, name) for name in forward_names]
            if first_phase is None or second_phase is None or len(betas) != 2 or any(beta is None for beta in betas):
                phase_drift = None
                reasons.append("corrected relative output phase is unavailable")
            else:
                phase_drift = abs(
                    _wrapped(
                        second_phase
                        - first_phase
                        + (float(betas[1]) - float(betas[0])) * displacement
                    )
                )
                if _exceeds(phase_drift, 0.05):
                    reasons.append("corrected relative output phase change exceeds 0.05 rad")
            overlap = None
            if geometry_check:
                variant_field = _bundle_field(Path(str(row["result_directory"])))
                overlap, _ = _field_comparison(
                    baseline_field, variant_field, region=_field_regions(case_id)[0]
                )
                if overlap < 0.99:
                    reasons.append("geometry field overlap is below 0.99")
            passed = not reasons
            checks.append(
                {
                    "condition": condition,
                    "passed": passed,
                    "corrected_phase_drift_rad": phase_drift,
                    "field_overlap": overlap,
                    "physical_rejection_reasons": physical,
                    "failure_reasons": reasons,
                }
            )
            failures.extend(f"{condition}: {reason}" for reason in reasons)
        if len(checks) != 9:
            failures.append(f"expected 9 follow-up checks, found {len(checks)}")
        status, qualified = final_device_status(str(convergence_record["status"]), failures)
        decisions[case_id] = {
            "status": status,
            "numerically_qualified": qualified,
            "function_qualified": False,
            "failure_reasons": failures or list(convergence_record.get("physical_rejection_reasons", [])),
            "checks": checks,
        }
    return decisions


def _stable_source_audit() -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=SOURCE_ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=SOURCE_ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    return {
        "passed": commit == STABLE_SOURCE_COMMIT and not dirty,
        "commit": commit,
        "clean": not dirty,
        "source_root": str(SOURCE_ROOT),
    }


def _existing_postprocessing_audit() -> dict[str, object]:
    script = PROJECT_ROOT / "scripts/run_progressive_s2_single_waveguide.py"
    spec = __import__("importlib.util").util.spec_from_file_location("s2_postprocessing", script)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load the completed S2 campaign helper")
    module = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(module)
    audit = module._existing_postprocessing_audit()
    return {
        **audit,
        "passed": bool(audit.get("field_overlap_available")) and bool(audit.get("phase_available")),
        "source_stage": "S2 completed campaign postprocessing contract",
    }


def _campaign_preflight(output: Path) -> tuple[dict[str, dict[str, Any]], list[SolveTask], dict[str, Any], dict[str, Any]]:
    if Path(sys.executable).resolve() != ENV_PYTHON.resolve():
        raise RuntimeError(f"campaign must use {ENV_PYTHON}, got {sys.executable}")
    stable = _stable_source_audit()
    if not stable["passed"]:
        raise RuntimeError("stable finite-device solver source lineage is not clean and frozen")
    records = build_device_records()
    device_geometry = preflight_device_geometry(records)
    if not device_geometry["passed"]:
        raise RuntimeError("S3 finite-device geometry preflight failed")
    mode_block = preflight_mode_block()
    grid_tasks = build_initial_device_tasks(records)
    s_tasks, s_manifest = build_s_matrix_tasks(records, set(records))
    s_audit = preflight_s_matrix_columns(records, s_tasks)
    if not s_audit["passed"]:
        raise RuntimeError("S3 source-column preflight failed")
    postprocessing = _existing_postprocessing_audit()
    if not postprocessing["passed"]:
        raise RuntimeError("S3 postprocessing preflight failed")
    preflight = {
        "passed": True,
        "solver_invocations": 0,
        "output_was_absent": not output.exists(),
        "stable_source": stable,
        "mode_block": mode_block,
        "device_geometry": device_geometry,
        "s_matrix_columns": s_audit,
        "postprocessing": postprocessing,
        "environment_python": str(ENV_PYTHON),
    }
    return records, grid_tasks, preflight, s_manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--preflight-only", action="store_true")
    return parser


def _persist_summary(
    output: Path,
    rows: list[dict[str, Any]],
    *,
    convergence: Mapping[str, Mapping[str, object]] | None = None,
    final: Mapping[str, Mapping[str, object]] | None = None,
    screening_matrices: Mapping[str, Mapping[str, object]] | None = None,
) -> None:
    write_csv(output / "all-runs.csv", rows)
    write_json(
        output / "summary.json",
        {
            "schema_version": 1,
            "campaign_id": STUDY_ID,
            "recorded_invocations": len(rows),
            "accepted_bundles": sum(row.get("status") == "accepted" for row in rows),
            "rejected_physics_bundles": sum(row.get("status") == "rejected-physics" for row in rows),
            "measurement_invalid_bundles": sum(row.get("status") == "measurement-invalid" for row in rows),
            "failed_bundles": sum(row.get("status") == "failed" for row in rows),
            "convergence": dict(convergence or {}),
            "final_cases": dict(final or {}),
            "screening_s_matrices": dict(screening_matrices or {}),
            "runs": rows,
        },
    )


def _screening_matrix_records(
    rows: list[dict[str, Any]],
    records: Mapping[str, Mapping[str, Any]],
    stable_case_ids: set[str],
    convergence: Mapping[str, Mapping[str, object]],
) -> dict[str, dict[str, object]]:
    assembled: dict[str, dict[str, object]] = {}
    for case_id in stable_case_ids:
        port_names = [port["name"] for port in records[case_id]["ports"]]
        baseline_active = next(
            port["name"] for port in records[case_id]["ports"] if port["role"] == "active_input"
        )
        resolution = int(convergence[case_id]["comparison_pair"][-1])
        baseline_row = next(
            row
            for row in rows
            if row["case_id"] == case_id
            and row["condition"] in {"grid", "grid-rescue"}
            and int(row["resolution"]) == resolution
        )
        column_rows = {baseline_active: baseline_row}
        for row in rows:
            if row["case_id"] == case_id and str(row["condition"]).startswith("source-"):
                column_rows[str(row["active_input"])] = row
        if set(column_rows) != set(port_names) or any(row.get("status") == "failed" for row in column_rows.values()):
            assembled[case_id] = {
                "status": "incomplete",
                "resolution": resolution,
                "available_columns": sorted(column_rows),
                "required_columns": port_names,
            }
            continue
        column_results = {
            source: read_json(Path(str(row["result_directory"])) / "result.json")
            for source, row in column_rows.items()
        }
        matrix = assemble_screening_s_matrix(port_names, column_results)
        diagnostics = screening_s_diagnostics(matrix)
        assembled[case_id] = {
            "status": "diagnostic-passed" if diagnostics["passed"] else "diagnostic-failed",
            "resolution": resolution,
            "port_order": port_names,
            "matrix_real": matrix.real.tolist(),
            "matrix_imag": matrix.imag.tolist(),
            "matrix_magnitude": np.abs(matrix).tolist(),
            "matrix_phase_rad": np.angle(matrix).tolist(),
            "diagnostics": diagnostics,
            "evidence_scope": "single-grid physical-port band-1 screening submatrix",
        }
    return assembled


def _write_report(
    output: Path,
    rows: list[dict[str, Any]],
    records: Mapping[str, Mapping[str, Any]],
    convergence: Mapping[str, Mapping[str, object]],
    final: Mapping[str, Mapping[str, object]],
    matrices: Mapping[str, Mapping[str, object]],
    mode_preflight: Mapping[str, object],
) -> None:
    import matplotlib.pyplot as plt

    plots = output / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    for axis, case_id in zip(axes, records, strict=True):
        level_rows = sorted(
            (
                row for row in rows
                if row["case_id"] == case_id and row["condition"] in {"grid", "grid-rescue"}
            ),
            key=lambda row: int(row["resolution"]),
        )
        axis.plot(
            [row["resolution"] for row in level_rows],
            [row.get("insertion_loss_db", float("nan")) for row in level_rows],
            marker="o",
        )
        axis.set_title(case_id.replace("s3-", ""))
        axis.set_xlabel("resolution (pixels/um)")
        axis.set_ylabel("insertion loss (dB)")
        axis.grid(alpha=0.3)
    figure.tight_layout()
    figure.savefig(plots / "convergence-insertion-loss.png", dpi=180)
    plt.close(figure)

    for case_id, matrix_record in matrices.items():
        if "matrix_magnitude" not in matrix_record:
            continue
        magnitude = np.asarray(matrix_record["matrix_magnitude"], dtype=float)
        phase = np.asarray(matrix_record["matrix_phase_rad"], dtype=float)
        labels = list(matrix_record["port_order"])
        figure, axes = plt.subplots(1, 2, figsize=(10.5, 4.4))
        for axis, values, title, cmap in (
            (axes[0], magnitude, "|S|", "viridis"),
            (axes[1], phase, "phase(S) [rad]", "twilight"),
        ):
            image = axis.imshow(values, cmap=cmap, aspect="equal")
            axis.set_xticks(range(len(labels)), labels, rotation=35, ha="right")
            axis.set_yticks(range(len(labels)), labels)
            axis.set_xlabel("active input")
            axis.set_ylabel("outgoing port")
            axis.set_title(title)
            figure.colorbar(image, ax=axis, shrink=0.82)
        figure.suptitle(case_id)
        figure.tight_layout()
        figure.savefig(plots / f"{case_id}-screening-s-matrix.png", dpi=180)
        plt.close(figure)

    lines = [
        "# Progressive S3 Two-Waveguide Results",
        "",
        "## Scope",
        "",
        "S3 evaluates width detuning, geometric asymmetry, and a longitudinally varying gap. The finite-device fields are 2D scalar Ez driven scattering fields, not full-vector quasi-TE fields and not Notes7 Psi.",
        "",
        f"Solver invocations recorded: {len(rows)} (hard limit {HARD_INVOCATION_LIMIT}).",
        "",
        "## Full-vector mode block",
        "",
        f"S3A status: `{mode_preflight['stage_status']}` with zero solver invocations. The 0.60 um isolated guide is rejected by the frozen 1C parameter consistency gate, while the required -0.06 um 2A width mismatch is rejected by the common schema. No solver or schema was modified.",
        "",
        "## Finite-device convergence and qualification",
        "",
    ]
    for case_id in records:
        decision = convergence[case_id]
        qualification = final[case_id]
        resolution = decision.get("comparison_pair", [None])[-1]
        baseline = next(
            (
                row for row in rows
                if row["case_id"] == case_id
                and row["condition"] in {"grid", "grid-rescue"}
                and row["resolution"] == resolution
            ),
            {},
        )
        lines.extend(
            [
                f"### {case_id}",
                "",
                f"- Convergence: `{decision['status']}` on R{decision.get('comparison_pair', [None, None])[0]}/R{decision.get('comparison_pair', [None, None])[-1]}; active-field overlap `{decision.get('field_overlap', decision.get('phase_gauge_audit', {}).get('active_field_overlap'))}`.",
                f"- Highest accepted grid: transmission `{baseline.get('total_transmission')}`, reflection `{baseline.get('reflectance')}`, insertion loss `{baseline.get('insertion_loss_db')}` dB, purity `{baseline.get('mode_purity')}`, residual `{baseline.get('power_balance_residual')}`.",
                f"- Output split `{baseline.get('splitting_fractions')}`, normalized imbalance `{baseline.get('normalized_imbalance')}`, relative band-1 phase `{baseline.get('output_phase_difference_rad')}` rad.",
                f"- Final numerical status: `{qualification['status']}`; numerically qualified: `{qualification['numerically_qualified']}`.",
            ]
        )
        if qualification.get("failure_reasons"):
            lines.append("- Failed or negative-physics gates: " + "; ".join(map(str, qualification["failure_reasons"])))
        matrix = matrices.get(case_id)
        if matrix:
            lines.append(f"- Screening S matrix: `{matrix['status']}`; diagnostics `{matrix.get('diagnostics')}`.")
        lines.append("")
    lines.extend(
        [
            "## Interpretation limits",
            "",
            "The screening matrices contain only physical-port band-1 channels at one grid. They are not full band-1–4 Maxwell scattering operators and do not extend numerical qualification to every added source column. Unmonitored residual is not independently identified radiation or absorption. No 3D, dispersion, absorption, roughness, or Psi reconstruction was performed.",
            "",
            "![Convergence insertion loss](plots/convergence-insertion-loss.png)",
            "",
        ]
    )
    (output / "research-report.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    output = args.output.resolve()
    records, grid_tasks, preflight, s_manifest = _campaign_preflight(output)
    manifest_path = output / "campaign-manifest.json"
    if output.exists() and not manifest_path.is_file():
        raise RuntimeError(f"output exists without an S3 campaign manifest: {output}")
    output.mkdir(parents=True, exist_ok=True)
    manifest = read_json(manifest_path) if manifest_path.is_file() else {
        "schema_version": 1,
        "campaign_id": STUDY_ID,
        "created_unix": __import__("time").time(),
        "stable_source_root": str(SOURCE_ROOT),
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "solver_invocations": 0,
    }
    if manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
        raise RuntimeError("existing S3 campaign has different frozen solver lineage")
    mode_supported = preflight["mode_block"]["stage_status"] == "accepted"
    manifest.update(
        {
            "status": "preflight_passed",
            "planned_initial_device_solves": len(grid_tasks),
            "maximum_planned_solves_after_mode_preflight": maximum_solver_invocations(mode_block_supported=mode_supported),
            "hard_invocation_limit": HARD_INVOCATION_LIMIT,
            "preflight": preflight,
        }
    )
    write_json(manifest_path, manifest)
    for task in grid_tasks:
        write_json(output / "inputs" / "grid" / f"{task.case_id}-R{task.resolution}.json", task.record)
    write_json(output / "inputs" / "s-matrix-assembly-manifest.json", s_manifest)
    print(
        json.dumps(
            {
                "status": "preflight_passed",
                "output": str(output),
                "mode_block_status": preflight["mode_block"]["stage_status"],
                "planned_initial_device_solves": len(grid_tasks),
                "hard_invocation_limit": HARD_INVOCATION_LIMIT,
            }
        )
    )
    if args.preflight_only:
        return 0

    _activate_frozen_device_imports()
    import meep as mp
    from experiments.maxwell_device.artifacts import producer_identity
    from experiments.maxwell_device.meep_backend import solver_versions

    if mp.count_processors() != 1:
        raise RuntimeError("S3 requires exactly one Meep process")
    source_identity = producer_identity(require_clean=True)
    versions = solver_versions()
    run_solver = _solve_task_factory(output, source_identity, versions)
    previous = read_json(output / "summary.json") if (output / "summary.json").is_file() else {}
    rows = reconcile_claim_rows(output, [dict(row) for row in previous.get("runs", [])])
    claim_count = len(list((output / "invocation-claims").glob("*.json")))
    invocation_count = max(int(manifest.get("solver_invocations", 0)), len(rows), claim_count)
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

    indexed = {_row_key(row): row for row in rows}
    grid_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in grid_tasks}]
    grid_rows, _ = execute_tasks(
        grid_tasks,
        existing_rows=grid_existing,
        solve_task=solve_task,
        invocation_count=invocation_count,
    )
    indexed.update({_row_key(row): row for row in grid_rows})
    rows = list(indexed.values())
    _persist_summary(output, rows)

    convergence = _convergence_decisions(rows, records)
    rescue_tasks: list[SolveTask] = []
    for case_id, decision in convergence.items():
        if decision["status"] != "grid-sensitive":
            continue
        resolution = 22 if case_id == "s3-asymmetric-y" else 26
        if resolution in {int(row["resolution"]) for row in rows if row["case_id"] == case_id}:
            continue
        record = deepcopy(records[case_id])
        record["solver"]["resolution"] = resolution
        rescue_tasks.append(SolveTask(case_id, "grid-rescue", resolution, record))
    for task in rescue_tasks:
        write_json(output / "inputs" / "rescue" / f"{task.case_id}-R{task.resolution}.json", task.record)
    if rescue_tasks:
        rescue_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in rescue_tasks}]
        rescue_rows, _ = execute_tasks(
            rescue_tasks,
            existing_rows=rescue_existing,
            solve_task=solve_task,
            invocation_count=invocation_count,
        )
        indexed.update({_row_key(row): row for row in rescue_rows})
        rows = list(indexed.values())
        convergence = _convergence_decisions(rows, records)
        _persist_summary(output, rows, convergence=convergence)

    followups = build_device_followup_tasks(records, convergence)
    for task in followups:
        write_json(output / "inputs" / "followup" / task.case_id / f"{task.condition}.json", task.record)
    followup_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in followups}]
    followup_rows, _ = execute_tasks(
        followups,
        existing_rows=followup_existing,
        solve_task=solve_task,
        invocation_count=invocation_count,
    )
    indexed.update({_row_key(row): row for row in followup_rows})
    rows = list(indexed.values())
    final = _followup_decisions(rows, convergence, records)
    _persist_summary(output, rows, convergence=convergence, final=final)

    stable_case_ids = {
        case_id
        for case_id, decision in final.items()
        if decision.get("numerically_qualified") is True
    }
    accepted_resolutions = {
        case_id: int(convergence[case_id]["comparison_pair"][-1])
        for case_id in stable_case_ids
    }
    matrix_tasks, matrix_manifest = build_s_matrix_tasks(
        records, stable_case_ids, accepted_resolutions
    )
    write_json(output / "inputs" / "s-matrix-assembly-manifest.json", matrix_manifest)
    for task in matrix_tasks:
        write_json(output / "inputs" / "s-matrix-columns" / task.case_id / f"{task.condition}.json", task.record)
    matrix_existing = [row for row in rows if _row_key(row) in {_task_key(task) for task in matrix_tasks}]
    matrix_rows, _ = execute_tasks(
        matrix_tasks,
        existing_rows=matrix_existing,
        solve_task=solve_task,
        invocation_count=invocation_count,
    )
    indexed.update({_row_key(row): row for row in matrix_rows})
    rows = sorted(
        indexed.values(),
        key=lambda row: (str(row["case_id"]), str(row["condition"]), int(row["resolution"])),
    )
    matrices = _screening_matrix_records(rows, records, stable_case_ids, convergence)
    write_json(output / "screening-s-matrices.json", matrices)
    _persist_summary(
        output,
        rows,
        convergence=convergence,
        final=final,
        screening_matrices=matrices,
    )
    _write_report(
        output,
        rows,
        records,
        convergence,
        final,
        matrices,
        preflight["mode_block"],
    )
    write_csv(
        output / "convergence-summary.csv",
        [
            {
                "case_id": case_id,
                "convergence_status": convergence[case_id]["status"],
                "comparison_pair": json.dumps(convergence[case_id].get("comparison_pair", [])),
                "field_overlap": convergence[case_id].get("field_overlap", convergence[case_id].get("phase_gauge_audit", {}).get("active_field_overlap")),
                "corrected_phase_drift_rad": convergence[case_id].get("corrected_phase_drift_rad", convergence[case_id].get("phase_gauge_audit", {}).get("corrected_phase_drift_rad")),
                "final_status": final[case_id]["status"],
                "numerically_qualified": final[case_id]["numerically_qualified"],
                "screening_s_status": matrices.get(case_id, {}).get("status", "not-run"),
                "failure_reasons": "; ".join(map(str, final[case_id].get("failure_reasons", []))),
            }
            for case_id in records
        ],
    )
    invocation_count = int(read_json(manifest_path)["solver_invocations"])
    manifest.update(
        {
            "status": "completed",
            "completed_unix": time.time(),
            "solver_invocations": invocation_count,
            "recorded_runs": len(rows),
            "mode_block_status": preflight["mode_block"]["stage_status"],
            "converged_cases": sorted(
                case_id for case_id, decision in convergence.items() if decision.get("converged") is True
            ),
            "numerically_qualified_cases": sorted(stable_case_ids),
            "screening_s_matrix_cases": sorted(matrices),
        }
    )
    write_json(manifest_path, manifest)
    print(
        json.dumps(
            {
                "status": "completed",
                "solver_invocations": invocation_count,
                "convergence": convergence,
                "final": final,
                "screening_s_matrices": matrices,
                "output": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0


def _number(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _wrapped(value: float) -> float:
    return (value + math.pi) % (2.0 * math.pi) - math.pi


def _exceeds(value: float, limit: float) -> bool:
    return value > limit + 1e-12


def _ledger_failures(metrics: Mapping[str, object]) -> list[str]:
    failures: list[str] = []
    ledgers = metrics.get("port_modal_ledgers")
    if not isinstance(ledgers, Mapping) or not ledgers:
        return ["port band 1-4 ledgers are missing"]
    for name, ledger in ledgers.items():
        if not isinstance(ledger, Mapping):
            failures.append(f"{name}: malformed modal ledger")
            continue
        records = ledger.get("band_records")
        if not isinstance(records, list) or {
            item.get("band_index")
            for item in records
            if isinstance(item, Mapping)
        } != {1, 2, 3, 4}:
            failures.append(f"{name}: band 1-4 ledger is incomplete")
        if not ledger.get("search_complete", False):
            failures.append(f"{name}: modal search is incomplete")
    return failures


def _level_audit(metrics: Mapping[str, object]) -> tuple[list[str], list[str]]:
    measurement = _ledger_failures(metrics)
    physical: list[str] = []
    for name in (
        "total_transmission",
        "reflectance",
        "power_balance_residual",
        "power_overshoot",
        "mode_purity",
        "insertion_loss_db",
        "field_decay_ratio",
    ):
        if _number(metrics.get(name)) is None:
            measurement.append(f"{name} is non-finite or missing")
    if _number(metrics.get("power_overshoot")) not in (None, 0.0):
        measurement.append("raw transmission overshoot is present")
    decay = _number(metrics.get("field_decay_ratio"))
    if decay is not None and decay > 0.001:
        measurement.append("field decay ratio exceeds 0.001")
    if not metrics.get("mode_purity_usable", False):
        measurement.append("corrected mode purity is unusable")
    if not metrics.get("nonnegative_reflection_accepted", False):
        measurement.append("reflection sign audit failed")
    if not metrics.get("nonnegative_output_fluxes_accepted", False):
        measurement.append("output flux sign audit failed")
    residual = _number(metrics.get("power_balance_residual"))
    if residual is not None and residual > 0.02:
        physical.append("power residual exceeds 0.02")
    purity = _number(metrics.get("mode_purity"))
    if purity is not None and purity < 0.95:
        physical.append("corrected desired-mode purity is below 0.95")
    return measurement, physical


def evaluate_device_convergence(
    levels: Mapping[int, Mapping[str, object]],
    *,
    field_overlap: float,
    comparison_pair: tuple[int, int] | None = None,
    corrected_phase_drift: float | None = None,
) -> dict[str, object]:
    resolutions = sorted(levels)
    pair = comparison_pair or (resolutions[-2], resolutions[-1])
    low, high = (levels[pair[0]], levels[pair[1]])
    measurement_reasons: list[str] = []
    physical_reasons: list[str] = []
    for resolution in resolutions:
        measurement, physical = _level_audit(levels[resolution])
        measurement_reasons.extend(f"R{resolution}: {reason}" for reason in measurement)
        physical_reasons.extend(f"R{resolution}: {reason}" for reason in physical)

    convergence_reasons: list[str] = []
    metric_names = (
        ("total_transmission", "transmission", 0.02),
        ("reflectance", "reflection", 0.02),
        ("mode_purity", "purity", 0.02),
        ("power_balance_residual", "residual", 0.02),
        ("insertion_loss_db", "insertion loss", 0.05),
    )
    for key, label, limit in metric_names:
        left, right = _number(low.get(key)), _number(high.get(key))
        if left is not None and right is not None and _exceeds(abs(right - left), limit):
            convergence_reasons.append(f"{label} drift exceeds {limit}")

    low_multi = low.get("multiport_metrics", {})
    high_multi = high.get("multiport_metrics", {})
    low_splits = low_multi.get("splitting_fractions", {}) if isinstance(low_multi, Mapping) else {}
    high_splits = high_multi.get("splitting_fractions", {}) if isinstance(high_multi, Mapping) else {}
    if set(low_splits) != set(high_splits) or any(
        _exceeds(abs(float(high_splits[name]) - float(low_splits[name])), 0.02)
        for name in low_splits
    ):
        convergence_reasons.append("split fraction drift exceeds 0.02")
    low_imbalance = _number(low_multi.get("normalized_imbalance")) if isinstance(low_multi, Mapping) else None
    high_imbalance = _number(high_multi.get("normalized_imbalance")) if isinstance(high_multi, Mapping) else None
    if low_imbalance is not None and high_imbalance is not None and _exceeds(abs(high_imbalance - low_imbalance), 0.02):
        convergence_reasons.append("imbalance drift exceeds 0.02")
    if corrected_phase_drift is None:
        low_phase = _number(low_multi.get("output_phase_difference_rad")) if isinstance(low_multi, Mapping) else None
        high_phase = _number(high_multi.get("output_phase_difference_rad")) if isinstance(high_multi, Mapping) else None
        corrected_phase_drift = (
            abs(_wrapped(high_phase - low_phase))
            if low_phase is not None and high_phase is not None
            else math.inf
        )
    if _exceeds(corrected_phase_drift, 0.05):
        convergence_reasons.append("corrected phase drift exceeds 0.05 rad")
    if not math.isfinite(field_overlap) or field_overlap < 0.98:
        convergence_reasons.append("phase-aligned field overlap is below 0.98")

    converged = not measurement_reasons and not convergence_reasons
    if measurement_reasons:
        status = "measurement-invalid"
    elif convergence_reasons:
        status = "grid-sensitive"
    elif physical_reasons:
        status = "rejected-physics"
    else:
        status = "accepted"
    return {
        "status": status,
        "converged": converged,
        "measurement_valid": not measurement_reasons,
        "comparison_pair": list(pair),
        "corrected_phase_drift_rad": corrected_phase_drift,
        "field_overlap": field_overlap,
        "failure_reasons": measurement_reasons + convergence_reasons,
        "physical_rejection_reasons": physical_reasons,
    }


@contextmanager
def _isolated_frozen_device_imports():
    prefix = "experiments"
    saved = {
        name: module
        for name, module in tuple(sys.modules.items())
        if name == prefix or name.startswith(f"{prefix}.")
    }
    for name in saved:
        sys.modules.pop(name, None)
    source_text = str(SOURCE_PACKAGE)
    sys.path.insert(0, source_text)
    try:
        from experiments.maxwell_device.case import DeviceCase
        from experiments.maxwell_device.geometry import build_path_layout

        yield DeviceCase, build_path_layout
    finally:
        for name in tuple(sys.modules):
            if name == prefix or name.startswith(f"{prefix}."):
                sys.modules.pop(name, None)
        sys.path.remove(source_text)
        sys.modules.update(saved)


def _ends(path: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    if path["kind"] == "straight":
        return tuple(path["start"]), tuple(path["end"])
    x = path["x_coefficients"]
    y = path["y_coefficients"]
    return (float(x[0]), float(y[0])), (float(sum(x)), float(sum(y)))


def _touches(first: dict[str, Any], second: dict[str, Any], tolerance: float = 1e-9) -> bool:
    return any(
        abs(a[0] - b[0]) <= tolerance and abs(a[1] - b[1]) <= tolerance
        for a in _ends(first)
        for b in _ends(second)
    )


def preflight_device_geometry(
    records: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    from shapely.geometry import Polygon

    checks: dict[str, dict[str, bool]] = {}
    evidence: dict[str, dict[str, Any]] = {}
    with _isolated_frozen_device_imports() as (DeviceCase, build_path_layout):
        for case_id, record in records.items():
            case = DeviceCase.model_validate(record)
            layout = build_path_layout(case, validate_ports=True)
            paths = {path["name"]: path for path in record["geometry"]["paths"]}
            path_order = [path["name"] for path in layout.canonical_geometry["paths"]]
            polygons = {
                name: Polygon(layout.polygon_vertices[index])
                for index, name in enumerate(path_order)
            }
            polygon_order = [item["name"] for item in layout.canonical_geometry["polygons"]]
            connector_polygons = {
                name: Polygon(layout.polygon_vertices[len(path_order) + index])
                for index, name in enumerate(polygon_order)
            }

            if case_id == "s3-asymmetric-dc":
                chains = (
                    ("a_input_lead", "a_approach", "a_coupling", "a_departure", "a_output_lead"),
                    ("b_input_lead", "b_approach", "b_coupling", "b_departure", "b_output_lead"),
                )
                overlap_pairs = (
                    ("a_join_12", "a_approach", "a_coupling"),
                    ("a_join_18", "a_coupling", "a_departure"),
                    ("b_join_12", "b_approach", "b_coupling"),
                    ("b_join_18", "b_coupling", "b_departure"),
                )
            elif case_id == "s3-varying-gap-coupler":
                chains = (
                    ("a_input_lead", "a_approach", "a_departure", "a_output_lead"),
                    ("b_input_lead", "b_approach", "b_departure", "b_output_lead"),
                )
                overlap_pairs = (
                    ("a_join_12", "a_approach", "a_departure"),
                    ("b_join_12", "b_approach", "b_departure"),
                )
            else:
                chains = (
                    ("input_lead", "upper_branch", "upper_output_lead"),
                    ("input_lead", "lower_branch", "lower_output_lead"),
                )
                overlap_pairs = ()

            continuity = all(
                _touches(paths[left], paths[right])
                for chain in chains
                for left, right in zip(chain, chain[1:])
            )
            overlap = all(
                connector_polygons[connector].intersection(polygons[left]).area > 0.0
                and connector_polygons[connector].intersection(polygons[right]).area > 0.0
                for connector, left, right in overlap_pairs
            )
            by_port = {port["name"]: port for port in record["ports"]}
            shifted = {port.name: port for port in layout.ports}
            uniform = all(paths[port["path_name"]]["kind"] == "straight" for port in record["ports"])
            normals = {
                name: list(shifted[name].outward_tangent)
                for name in by_port
            }
            outward = all(
                normal == ([-1.0, 0.0] if by_port[name]["position_um"][0] < 0.0 else [1.0, 0.0])
                for name, normal in normals.items()
            )
            reference_distance = all(
                min(
                    abs(port["position_um"][0] - endpoint[0])
                    for endpoint in _ends(paths[port["path_name"]])
                ) >= 2.0 - 1e-9
                for port in record["ports"]
            )
            x_half = layout.cell_size[0] / 2.0
            y_half = layout.cell_size[1] / 2.0
            clearance = min(
                min(x_half - abs(port.position[0]), y_half - abs(port.position[1]))
                for port in layout.ports
            )
            pml_clearance = clearance > case.boundaries.pml_um

            common = {
                "schema_valid": True,
                "path_continuity": continuity,
                "uniform_monitor_neighbourhood": uniform,
                "outward_normals_valid": outward,
                "reference_plane_distance_valid": reference_distance,
                "pml_clearance_valid": pml_clearance,
            }
            item_evidence: dict[str, Any] = {
                "ports": {name: {"outward_normal": normal} for name, normal in normals.items()},
                "minimum_monitor_to_cell_edge_um": clearance,
            }
            if case_id == "s3-asymmetric-y":
                throat = connector_polygons["connected_throat"]
                areas = {
                    name: throat.intersection(polygons[name]).area
                    for name in ("input_lead", "upper_branch", "lower_branch")
                }
                common["connected_throat"] = all(area > 0.0 for area in areas.values())
                item_evidence["throat_overlap_area_um2"] = areas
            else:
                common["access_coupling_overlap"] = overlap
                if case_id == "s3-asymmetric-dc":
                    item_evidence["minimum_edge_gap_um"] = 1.03 - 0.5 * (0.66 + 0.60)
            checks[case_id] = common
            evidence[case_id] = item_evidence

    return {
        "passed": all(all(item.values()) for item in checks.values()),
        "solver_invocations": 0,
        "checks": checks,
        "evidence": evidence,
    }


@contextmanager
def _isolated_project_solver_imports():
    prefix = "experiments"
    saved = {
        name: module
        for name, module in tuple(sys.modules.items())
        if name == prefix or name.startswith(f"{prefix}.")
    }
    for name in saved:
        sys.modules.pop(name, None)
    package_text = str(PROJECT_PACKAGE)
    sys.path.insert(0, package_text)
    try:
        from experiments.maxwell_solver.backends import femwell_2d
        from experiments.maxwell_solver.schema import validate_case

        yield femwell_2d, validate_case
    finally:
        for name in tuple(sys.modules):
            if name == prefix or name.startswith(f"{prefix}."):
                sys.modules.pop(name, None)
        sys.path.remove(package_text)
        sys.modules.update(saved)


def _preflight_mode_block_here() -> dict[str, Any]:
    cases = {
        "isolated-guide-b-0p60": (
            PROJECT_ROOT / "cases/1c_rectangular.json",
            ("geometry", "width", 0.60),
            "frozen 1C driver rejects a parameter record that differs from its approved baseline",
        ),
        "unequal-pair-0p66-0p60-gap-0p40": (
            PROJECT_ROOT / "cases/2a_uniform_pair.json",
            (("geometry", "width_mismatch", -0.06), ("geometry", "edge_gap", 0.40)),
            "the common Maxwell schema rejects the required negative width mismatch before the frozen 2A driver",
        ),
    }
    objects: dict[str, dict[str, Any]] = {}
    with _isolated_project_solver_imports() as (femwell_2d, validate_case):
        for object_id, (path, changes, reason) in cases.items():
            record = json.loads(path.read_text(encoding="utf-8"))
            updates = changes if isinstance(changes[0], tuple) else (changes,)
            for section, name, value in updates:
                record[section][name]["value"] = value
            try:
                case = validate_case(deepcopy(record))
            except ValueError:
                objects[object_id] = {
                    "adapter_overlay_accepted": False,
                    "driver_record_accepted": False,
                    "status": "unsupported",
                    "reason": reason,
                }
                continue
            materialized = femwell_2d.materialize_parameters(case)
            driver = femwell_2d.driver_for_case(case.case_id)
            accepted = True
            try:
                if case.case_id == "1c_rectangular":
                    driver._baseline_values(materialized)
                else:
                    driver._validate_frozen_external_record(materialized)
            except ValueError:
                accepted = False
            objects[object_id] = {
                "adapter_overlay_accepted": True,
                "driver_record_accepted": accepted,
                "status": "accepted" if accepted else "unsupported",
                "reason": "" if accepted else reason,
            }
    return {
        "solver_invocations": 0,
        "stage_status": (
            "accepted" if all(item["driver_record_accepted"] for item in objects.values()) else "unsupported"
        ),
        "invocation_count_semantics": "one maxwell solve command is one solver invocation",
        "objects": objects,
    }


def preflight_mode_block() -> dict[str, Any]:
    code = (
        "import importlib.util,json;"
        f"s=importlib.util.spec_from_file_location('s3',{str(Path(__file__).resolve())!r});"
        "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
        "print(json.dumps(m._preflight_mode_block_here(),allow_nan=False))"
    )
    environment = dict(os.environ)
    environment.setdefault("MPLCONFIGDIR", "/tmp/maxwell-s3-matplotlib")
    completed = subprocess.run(
        [str(MODE_ENV_PYTHON), "-c", code],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
