"""Independently assemble fail-closed WP-08D qualification evidence."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
from typing import Iterable, Mapping, Sequence

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULT_ROOT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/"
    "wp08d-directional-coupler/recovery-lineage-v6"
)
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "qualification" / "wp08d"
DEFAULT_REPORT = PROJECT_ROOT / "docs" / "wp08d-directional-coupler-qualification-report.md"
REQUESTED_ANCESTOR = "b087b60d25f7b03df32a5f01bf76b634d4147372"
CASE_ID = "wp08d-directional-coupler"
RIGHT_PORTS = ("bar_right", "cross_right")
PHYSICAL_PORTS = ("active_left", "passive_left", *RIGHT_PORTS)
POWER_TOLERANCE = 0.02
PURITY_MINIMUM = 0.95
DECAY_MAXIMUM = 0.001
OFFICIAL_RESOLUTIONS = (10, 14, 18)
PRODUCER_CWD = "/tmp/wp08d-v6-producer"
PRODUCER_INTERPRETER = (
    "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python3.11"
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
FOCUSED_PYTHON = "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python"
FOCUSED_ENVIRONMENT = {
    "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss",
    "PYTHONDONTWRITEBYTECODE": "1",
    "MPLCONFIGDIR": "/tmp/wp08d-preflight-mpl",
}
PRIOR_ROOT_LAYOUT = (
    ("original-captured", "captured-solver-output"),
    ("original-executions", "execution-history"),
    ("original-preflight", "preflight"),
    ("original-results", CASE_ID),
    ("original-round1", "screen-round1"),
    ("original-round2", "screen-round2"),
    ("recovery-v2", "recovery-native-epsilon-v2"),
    ("recovery-v3", "recovery-basin-selector-v3"),
)


def _canonical_sha256(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _read_json(path: Path, label: str) -> dict[str, object]:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"{label} is missing or not a regular file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"{label} is not finite valid JSON: {path}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object: {path}")
    return value


def _regular_directory(path: Path, label: str) -> Path:
    if not path.is_dir() or path.is_symlink():
        raise ValueError(f"{label} is missing or not a regular directory: {path}")
    return path


def _verify_manifest(directory: Path, filename: str) -> tuple[dict[str, object], list[dict[str, object]]]:
    manifest = _read_json(directory / filename, filename)
    raw_files = manifest.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        raise ValueError(f"manifest entries are missing: {directory / filename}")
    verified: list[dict[str, object]] = []
    seen: set[str] = set()
    for raw in raw_files:
        if not isinstance(raw, dict):
            raise ValueError(f"manifest entry is invalid: {directory / filename}")
        relative = raw.get("path")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or ".." in Path(relative).parts or relative in seen:
            raise ValueError(f"manifest path is invalid: {directory / filename}")
        seen.add(relative)
        target = directory / relative
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"manifest hash mismatch: {target}")
        data = target.read_bytes()
        if raw.get("bytes") != len(data) or raw.get("sha256") != hashlib.sha256(data).hexdigest():
            raise ValueError(f"manifest hash mismatch: {target}")
        verified.append({"path": str(target), "bytes": len(data), "sha256": raw["sha256"]})
    actual = {path.name for path in directory.iterdir() if path.is_file() and path.name != filename}
    if actual != seen:
        raise ValueError(f"manifest inventory mismatch: {directory}")
    return manifest, verified


def _validate_source_identity(source: object) -> dict[str, object]:
    if not isinstance(source, dict):
        raise ValueError("source identity is missing")
    if source.get("git_clean") is not True:
        raise ValueError("clean source identity is required")
    commit = source.get("git_commit")
    files = source.get("solver_source_files")
    if not isinstance(commit, str) or len(commit) != 40 or not isinstance(files, dict) or not files:
        raise ValueError("source identity is incomplete")
    ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", REQUESTED_ANCESTOR, commit],
        cwd=PROJECT_ROOT,
        capture_output=True,
    )
    if ancestry.returncode != 0:
        raise ValueError("producer does not descend from the requested ancestor")
    if source.get("solver_source_digest") != _canonical_sha256(files):
        raise ValueError("solver source digest mismatch")
    artifacts_path = (
        "notes/07_photon_modes_waveguides_and_loss/experiments/"
        "maxwell_device/artifacts.py"
    )
    shown_artifacts = subprocess.run(
        ["git", "show", f"{commit}:{artifacts_path}"],
        cwd=PROJECT_ROOT,
        capture_output=True,
    )
    if shown_artifacts.returncode != 0:
        raise ValueError("producer source file set cannot be authenticated")
    try:
        tree = ast.parse(shown_artifacts.stdout.decode("utf-8"))
        assignment = next(
            node
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "SOLVER_SOURCE_FILES"
                for target in node.targets
            )
        )
        expected_files = tuple(ast.literal_eval(assignment.value))
    except (UnicodeError, SyntaxError, StopIteration, ValueError) as error:
        raise ValueError("producer source file set cannot be authenticated") from error
    if set(files) != set(expected_files) or len(files) != len(expected_files):
        raise ValueError("producer source file set mismatch")
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str) or len(expected) != 64:
            raise ValueError("solver source file inventory is invalid")
        shown = subprocess.run(
            ["git", "show", f"{commit}:{relative}"],
            cwd=PROJECT_ROOT,
            capture_output=True,
        )
        if shown.returncode != 0 or hashlib.sha256(shown.stdout).hexdigest() != expected:
            raise ValueError(f"solver source file hash mismatch: {relative}")
    return dict(source)


def _one_stage(result_root: Path, stage: str) -> tuple[Path, dict[str, object], list[dict[str, object]]]:
    stage_root = _regular_directory(result_root / stage, f"{stage} stage")
    candidates = [path for path in stage_root.iterdir() if path.is_dir() and not path.is_symlink()]
    if len(candidates) != 1:
        raise ValueError(f"exactly one {stage} summary is required")
    directory = candidates[0]
    manifest, verified = _verify_manifest(directory, "campaign-manifest.json")
    if manifest.get("schema_version") != 1 or type(manifest.get("schema_version")) is not int:
        raise ValueError(f"{stage} campaign manifest schema is invalid")
    summary = _read_json(directory / "summary.json", f"{stage} summary")
    if manifest.get("stage") != stage or summary.get("stage") != stage:
        raise ValueError(f"stage identity mismatch: {stage}")
    return directory, summary, verified


def _same_source(record: Mapping[str, object], source: Mapping[str, object], label: str) -> None:
    if record.get("source_identity") != source or record.get("source_identity_sha256") != _canonical_sha256(source):
        raise ValueError(f"{label} source identity mismatch")


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be finite")
    return float(value)


def _close(first: float, second: float, *, tolerance: float = 1e-9) -> bool:
    return math.isclose(first, second, rel_tol=tolerance, abs_tol=tolerance)


def _reference_audit(
    raw: object, *, physical: bool, case: Mapping[str, object] | None = None
) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise ValueError("reference equivalence audit is missing")
    pairs = (
        ("reference_port_names", "device_access_port_names"),
        ("reference_cross_sections", "device_input_cross_sections"),
        ("reference_material_context", "device_material_context"),
        ("reference_source_plane_um", "device_source_plane_um"),
        ("reference_monitor_planes_um", "device_monitor_planes_um"),
        ("reference_boundaries", "device_boundaries"),
        ("reference_cell_size_um", "device_cell_size_um"),
    )
    for first, second in pairs:
        if raw.get(first) != raw.get(second):
            raise ValueError(f"reference equivalence mismatch: {first}")
    if raw.get("reference_port_names") != ["active_left", "passive_left"]:
        raise ValueError("reference equivalence lacks the exact two access guides")
    boundaries = case.get("boundaries") if isinstance(case, Mapping) else {
        "pml_um": 1.0, "padding_um": 1.5, "cell_size_um": [60.0, 12.0]
    }
    materials = case.get("materials") if isinstance(case, Mapping) else {
        "core_epsilon": 4.0, "cladding_epsilon": 2.0736
    }
    ports = case.get("ports") if isinstance(case, Mapping) else [
        {"name": "active_left", "position_um": [-25.5, -2.53]},
        {"name": "passive_left", "position_um": [-25.5, 2.53]},
    ]
    solver = case.get("solver") if isinstance(case, Mapping) else {}
    if not all(isinstance(value, Mapping) for value in (boundaries, materials, solver)) or not isinstance(ports, list):
        raise ValueError("reference equivalence canonical case is incomplete")
    port_map = {
        port.get("name"): port for port in ports
        if isinstance(port, Mapping) and port.get("name") in {"active_left", "passive_left"}
    }
    offsets = solver.get("monitor_displacements_um", {})
    if set(port_map) != {"active_left", "passive_left"} or not isinstance(offsets, Mapping):
        raise ValueError("reference equivalence canonical ports are incomplete")
    expected_monitors = {}
    for name in ("active_left", "passive_left"):
        position = port_map[name].get("position_um")
        if not isinstance(position, list) or len(position) != 2:
            raise ValueError("reference equivalence canonical ports are incomplete")
        expected_monitors[name] = [
            _finite(position[0], "reference monitor x")
            + _finite(offsets.get(name, 0.0), "reference monitor displacement"),
            _finite(position[1], "reference monitor y"),
        ]
    expected_cross_sections = [
        {
            "port_name": name,
            "width_um": 0.66,
            "transverse_center_um": expected_monitors[name][1],
            "core_epsilon": _finite(materials.get("core_epsilon"), "reference core epsilon"),
            "geometry_type": "Block",
        }
        for name in ("active_left", "passive_left")
    ]
    expected_materials = {
        "core_epsilon": _finite(materials.get("core_epsilon"), "reference core epsilon"),
        "cladding_epsilon": _finite(materials.get("cladding_epsilon"), "reference cladding epsilon"),
    }
    expected_boundaries = {
        "pml_um": _finite(boundaries.get("pml_um"), "reference PML"),
        "padding_um": _finite(boundaries.get("padding_um"), "reference padding"),
    }
    expected_cell = boundaries.get("cell_size_um")
    expected_values = {
        "reference_cross_sections": expected_cross_sections,
        "device_input_cross_sections": expected_cross_sections,
        "reference_material_context": expected_materials,
        "device_material_context": expected_materials,
        "reference_source_plane_um": [-26.0, -2.53],
        "device_source_plane_um": [-26.0, -2.53],
        "reference_monitor_planes_um": expected_monitors,
        "device_monitor_planes_um": expected_monitors,
        "reference_boundaries": expected_boundaries,
        "device_boundaries": expected_boundaries,
        "reference_cell_size_um": expected_cell,
        "device_cell_size_um": expected_cell,
    }
    if any(raw.get(name) != expected for name, expected in expected_values.items()):
        raise ValueError("reference equivalence does not match the canonical case")
    ratios = raw.get("passive_reference_excitation_ratios")
    if physical:
        if not isinstance(ratios, dict) or set(ratios) != {"passive_left"}:
            raise ValueError("passive reference excitation evidence is missing")
        ratio = _finite(ratios["passive_left"], "passive reference excitation ratio")
        if ratio < 0.0 or ratio > POWER_TOLERANCE:
            raise ValueError("passive reference excitation exceeds 0.02")
    return {"structural_equivalent": True, "passive_reference_excitation_ratios": ratios}


def _modal_audit(raw: object, port: str, signed_flux: float) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise ValueError(f"right modal coverage is missing: {port}")
    bands = raw.get("configured_bands")
    records = raw.get("band_records")
    desired_band = raw.get("desired_band")
    if (
        raw.get("port_name") != port
        or
        not isinstance(bands, list)
        or not bands
        or any(isinstance(band, bool) or not isinstance(band, int) or band <= 0 for band in bands)
        or bands[0] != 1
        or bands != list(range(1, bands[-1] + 1))
        or not isinstance(records, list)
        or len(records) != len(bands)
        or desired_band != 1
    ):
        raise ValueError(f"right modal coverage is incomplete: {port}")
    by_band = {item.get("band_index"): item for item in records if isinstance(item, dict)}
    if len(by_band) != len(records) or set(by_band) != set(bands) or desired_band not in by_band or by_band[desired_band].get("classification") != "propagating":
        raise ValueError(f"right modal coverage is incomplete: {port}")
    allowed = {"propagating", "evanescent"}
    record_fields = {
        "band_index", "classification", "forward_amplitude",
        "backward_amplitude", "forward_power", "backward_power",
        "group_velocity", "kpoint", "dominant_kpoint",
        "outgoing_direction_index", "incoming_direction_index",
    }
    for item in records:
        if set(item) != record_fields or item.get("classification") not in allowed:
            raise ValueError(f"right modal coverage classification is invalid: {port}")
        if (
            item.get("incoming_direction_index") != 1
            or item.get("outgoing_direction_index") != 0
        ):
            raise ValueError(f"right modal coverage direction semantics are invalid: {port}")
        if item.get("classification") == "evanescent":
            if any(
                item.get(name) is not None
                for name in (
                    "forward_amplitude", "backward_amplitude", "forward_power",
                    "backward_power", "group_velocity", "kpoint",
                    "dominant_kpoint",
                )
            ):
                raise ValueError(f"right modal coverage evanescent operands are invalid: {port}")
            continue
        for amplitude_name in ("forward_amplitude", "backward_amplitude"):
            amplitude = item.get(amplitude_name)
            if not isinstance(amplitude, dict) or set(amplitude) != {"real", "imag"}:
                raise ValueError(f"right modal coverage amplitude is invalid: {port}")
            _finite(amplitude["real"], f"{port} {amplitude_name} real")
            _finite(amplitude["imag"], f"{port} {amplitude_name} imag")
        try:
            if _finite(item.get("group_velocity"), f"{port} group velocity") <= 0.0:
                raise ValueError
        except ValueError as error:
            raise ValueError(f"right modal coverage group velocity is invalid: {port}") from error
        for vector_name in ("kpoint", "dominant_kpoint"):
            vector = item.get(vector_name)
            if not isinstance(vector, list) or len(vector) != 3:
                raise ValueError(f"right modal coverage wavevector is invalid: {port}")
            for value in vector:
                _finite(value, f"{port} {vector_name}")
        for direction_name in ("incoming_direction_index", "outgoing_direction_index"):
            direction = item.get(direction_name)
            if isinstance(direction, bool) or not isinstance(direction, int) or direction < 0:
                raise ValueError(f"right modal coverage direction index is invalid: {port}")
        if (
            _finite(item.get("forward_power"), f"{port} forward modal power") < 0.0
            or _finite(item.get("backward_power"), f"{port} backward modal power") < 0.0
        ):
            raise ValueError(f"right modal coverage operands are invalid: {port}")
        for amplitude_name, power_name in (
            ("forward_amplitude", "forward_power"),
            ("backward_amplitude", "backward_power"),
        ):
            amplitude = item[amplitude_name]
            amplitude_power = float(amplitude["real"]) ** 2 + float(amplitude["imag"]) ** 2
            if not _close(amplitude_power, float(item[power_name]), tolerance=1e-8):
                raise ValueError(f"right modal coverage amplitude/power is inconsistent: {port}")
    classifications = {str(band): by_band[band]["classification"] for band in bands}
    propagating_bands = [band for band in bands if classifications[str(band)] == "propagating"]
    evanescent_bands = [band for band in bands if classifications[str(band)] == "evanescent"]
    if (
        raw.get("band_classifications") != classifications
        or raw.get("propagating_bands") != propagating_bands
        or raw.get("evanescent_bands") != evanescent_bands
    ):
        raise ValueError(f"right modal coverage classification ledger is inconsistent: {port}")
    propagating = [item for item in records if item.get("classification") == "propagating"]
    forward = sum(_finite(item.get("forward_power"), f"{port} forward modal power") for item in propagating)
    backward = sum(_finite(item.get("backward_power"), f"{port} backward modal power") for item in propagating)
    desired = _finite(by_band[desired_band].get("forward_power"), f"{port} desired modal power")
    if forward <= 0.0 or backward < 0.0 or desired < 0.0:
        raise ValueError(f"right modal coverage operands are invalid: {port}")
    modal_net = forward - backward
    if signed_flux <= 0.0 or modal_net < -1e-9 or modal_net > signed_flux + 1e-9:
        raise ValueError(f"right modal coverage is inconsistent: {port}")
    purity = desired / forward
    coverage = modal_net / signed_flux
    if not (0.0 <= purity <= 1.0) or not (0.0 <= coverage <= 1.0):
        raise ValueError(f"right modal coverage operands are invalid: {port}")
    for field, expected in (
        ("forward_modal_total", forward),
        ("backward_modal_total", backward),
        ("desired_forward_modal_power", desired),
        ("signed_monitor_flux", signed_flux),
        ("modal_net_flux", modal_net),
        ("modal_coverage_fraction", coverage),
        ("unrepresented_signed_monitor_flux", signed_flux - modal_net),
        ("purity", purity),
        ("legacy_forward_mode_over_signed_flux_ratio", desired / signed_flux),
        ("minimum_purity", PURITY_MINIMUM),
    ):
        if not _close(_finite(raw.get(field), f"{port} {field}"), expected):
            raise ValueError(f"right modal coverage is inconsistent: {port} {field}")
    if (
        raw.get("invalidity_reasons") != []
        or raw.get("purity_usable") is not True
        or raw.get("purity_accepted") is not (purity >= PURITY_MINIMUM)
        or raw.get("search_complete") is not True
        or raw.get("coverage_consistent") is not True
    ):
        raise ValueError(f"right modal coverage validity fields are inconsistent: {port}")
    return {"purity": purity, "coverage_fraction": coverage, "forward_modal_power": forward, "backward_modal_power": backward, "desired_forward_modal_power": desired}


def _metric_audit(metrics: object, case: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(metrics, dict):
        raise ValueError("raw result metrics are missing")
    incident = _finite(metrics.get("incident_flux_power"), "incident flux")
    if incident <= 0.0:
        raise ValueError("incident flux must be positive")
    raw_fluxes = metrics.get("physical_port_fluxes")
    if not isinstance(raw_fluxes, dict) or set(raw_fluxes) != set(PHYSICAL_PORTS):
        raise ValueError("exactly four signed physical ports are required")
    fluxes = {name: _finite(raw_fluxes[name], f"{name} physical flux") for name in PHYSICAL_PORTS}
    if any(value < 0.0 for value in fluxes.values()):
        raise ValueError("outgoing physical flux cannot be negative")
    total_outgoing = sum(fluxes.values()) / incident
    forward = (fluxes["bar_right"] + fluxes["cross_right"]) / incident
    residual = 1.0 - total_outgoing
    imbalance = abs(fluxes["bar_right"] - fluxes["cross_right"]) / (fluxes["bar_right"] + fluxes["cross_right"])
    overshoot = max(0.0, total_outgoing - 1.0, forward - 1.0)
    ledgers = metrics.get("output_modal_ledgers")
    if not isinstance(ledgers, dict) or set(ledgers) != set(RIGHT_PORTS):
        raise ValueError("right modal coverage requires exactly bar_right and cross_right")
    modal = {name: _modal_audit(ledgers[name], name, fluxes[name]) for name in RIGHT_PORTS}
    aggregate_forward = sum(item["forward_modal_power"] for item in modal.values())
    aggregate_desired = sum(item["desired_forward_modal_power"] for item in modal.values())
    aggregate_purity = aggregate_desired / aggregate_forward
    _reference_audit(
        metrics.get("reference_equivalence_audit"), physical=True, case=case
    )
    decay = _finite(metrics.get("field_decay_ratio"), "field decay ratio")
    if decay < 0.0:
        raise ValueError("field decay ratio must be nonnegative")
    failures = []
    if abs(residual) > POWER_TOLERANCE:
        failures.append("power residual exceeds 0.02")
    if overshoot > 0.0:
        failures.append("outgoing power overshoot")
    if imbalance > POWER_TOLERANCE:
        failures.append("right-output imbalance exceeds 0.02")
    if any(item["purity"] < PURITY_MINIMUM for item in modal.values()) or aggregate_purity < PURITY_MINIMUM:
        failures.append("right-output purity below 0.95")
    if decay > DECAY_MAXIMUM:
        failures.append("terminal field decay exceeds 0.001")
    return {
        "incident_flux_power": incident,
        "physical_port_fluxes": fluxes,
        "normalized_physical_port_fluxes": {name: value / incident for name, value in fluxes.items()},
        "total_outgoing_power": total_outgoing,
        "forward_transmission": forward,
        "signed_residual": residual,
        "imbalance": imbalance,
        "overshoot": overshoot,
        "right_modal": modal,
        "aggregate_purity": aggregate_purity,
        "field_decay_ratio": decay,
        "failures": failures,
    }


def _case_factors(case: Mapping[str, object]) -> dict[str, float]:
    geometry = case.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("kind") != "path_layout":
        raise ValueError("canonical case geometry is invalid")
    paths = geometry.get("paths")
    if not isinstance(paths, list):
        raise ValueError("canonical case geometry is invalid")
    by_name = {
        item.get("name"): item for item in paths
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    required = {
        "active_left_lead", "active_approach", "bar_coupling",
        "active_departure", "bar_right_lead", "passive_left_lead",
        "passive_approach", "cross_coupling", "passive_departure",
        "cross_right_lead",
    }
    if set(by_name) != required:
        raise ValueError("canonical case geometry path inventory is invalid")
    bar = by_name["bar_coupling"]
    cross = by_name["cross_coupling"]
    bar_start = bar.get("start")
    bar_end = bar.get("end")
    cross_start = cross.get("start")
    cross_end = cross.get("end")
    if not all(isinstance(value, list) and len(value) == 2 for value in (bar_start, bar_end, cross_start, cross_end)):
        raise ValueError("canonical case coupling geometry is invalid")
    length = _finite(bar_end[0], "coupling end") - _finite(bar_start[0], "coupling start")
    cross_length = _finite(cross_end[0], "cross coupling end") - _finite(cross_start[0], "cross coupling start")
    if not _close(length, cross_length) or length <= 0.0:
        raise ValueError("canonical case coupling geometry is invalid")
    widths = {_finite(item.get("width_um"), "guide width") for item in by_name.values()}
    if widths != {0.66}:
        raise ValueError("canonical case guide width is invalid")
    gap = _finite(cross_start[1], "cross center") - _finite(bar_start[1], "bar center") - 0.66
    transition_lengths = {
        _finite(by_name[name].get("length_um"), "transition length")
        for name in ("active_approach", "active_departure", "passive_approach", "passive_departure")
    }
    if len(transition_lengths) != 1:
        raise ValueError("canonical case transition geometry is invalid")
    transition = next(iter(transition_lengths))
    if gap <= 0.0 or transition <= 0.0:
        raise ValueError("canonical case factors are invalid")
    return {"gap_um": gap, "coupling_length_um": length, "transition_length_um": transition}


def _expected_high_level_geometry(factors: Mapping[str, float]) -> dict[str, object]:
    gap = float(factors["gap_um"])
    length = float(factors["coupling_length_um"])
    transition = float(factors["transition_length_um"])
    half = length / 2.0
    coupled_y = (0.66 + gap) / 2.0
    offset = 2.53 - coupled_y
    left = -half - transition
    right = half + transition
    lead_samples = int(round(4.0 * (27.0 + left))) + 1
    coupling_samples = int(round(2.0 * length)) + 1

    def straight(name: str, start: list[float], end: list[float], samples: int) -> dict[str, object]:
        return {
            "kind": "straight", "name": name, "start": start, "end": end,
            "width_um": 0.66, "samples": samples, "minimum_radius_um": None,
        }

    def bend(name: str, start: list[float], displacement: float) -> dict[str, object]:
        return {
            "kind": "s_bend", "name": name, "start": start,
            "length_um": transition, "offset_um": displacement,
            "angle_rad": 0.0, "width_um": 0.66, "samples": 385,
            "minimum_radius_um": 12.0,
        }

    return {
        "kind": "path_layout",
        "paths": [
            straight("active_left_lead", [-27.0, -2.53], [left, -2.53], lead_samples),
            bend("active_approach", [left, -2.53], offset),
            straight("bar_coupling", [-half, -coupled_y], [half, -coupled_y], coupling_samples),
            bend("active_departure", [half, -coupled_y], -offset),
            straight("bar_right_lead", [right, -2.53], [27.0, -2.53], lead_samples),
            straight("passive_left_lead", [left, 2.53], [-27.0, 2.53], lead_samples),
            bend("passive_approach", [left, 2.53], -offset),
            straight("cross_coupling", [-half, coupled_y], [half, coupled_y], coupling_samples),
            bend("passive_departure", [half, coupled_y], offset),
            straight("cross_right_lead", [right, 2.53], [27.0, 2.53], lead_samples),
        ],
        "polygons": [],
        "geometric_tolerance_um": 1e-6,
        "sampling_density": 385,
    }


def _unit_vector(x: float, y: float) -> tuple[float, float]:
    magnitude = math.hypot(x, y)
    if magnitude <= 0.0:
        raise ValueError("canonical geometry contains a zero-length segment")
    return x / magnitude, y / magnitude


def _canonical_path_record(path: Mapping[str, object]) -> dict[str, object]:
    samples = path.get("samples")
    start = path.get("start")
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 2 or not isinstance(start, list) or len(start) != 2:
        raise ValueError("canonical high-level path samples are invalid")
    start_x, start_y = (_finite(value, "canonical path start") for value in start)
    points: list[list[float]] = []
    if path.get("kind") == "straight":
        end = path.get("end")
        if not isinstance(end, list) or len(end) != 2:
            raise ValueError("canonical straight path end is invalid")
        end_x, end_y = (_finite(value, "canonical path end") for value in end)
        tangent = _unit_vector(end_x - start_x, end_y - start_y)
        for index in range(samples):
            fraction = index / (samples - 1)
            points.append([
                start_x + fraction * (end_x - start_x),
                start_y + fraction * (end_y - start_y),
            ])
    elif path.get("kind") == "s_bend":
        length = _finite(path.get("length_um"), "canonical bend length")
        offset = _finite(path.get("offset_um"), "canonical bend offset")
        angle = _finite(path.get("angle_rad"), "canonical bend angle")
        cosine, sine = math.cos(angle), math.sin(angle)
        for index in range(samples):
            fraction = index / (samples - 1)
            smooth = 10.0 * fraction**3 - 15.0 * fraction**4 + 6.0 * fraction**5
            local_x, local_y = length * fraction, offset * smooth
            points.append([
                start_x + local_x * cosine - local_y * sine,
                start_y + local_x * sine + local_y * cosine,
            ])
        tangent = (cosine, sine)
    else:
        raise ValueError("canonical high-level path kind is invalid")
    directions = [
        _unit_vector(right[0] - left[0], right[1] - left[1])
        for left, right in zip(points, points[1:])
    ]
    half_width = _finite(path.get("width_um"), "canonical path width") / 2.0
    left_offsets: list[list[float]] = []
    right_offsets: list[list[float]] = []
    for index, point in enumerate(points):
        if index in (0, len(points) - 1):
            direction = tangent
            normal = (-direction[1], direction[0])
            scale = half_width
        else:
            before, after = directions[index - 1], directions[index]
            before_normal = (-before[1], before[0])
            after_normal = (-after[1], after[0])
            normal = _unit_vector(
                before_normal[0] + after_normal[0],
                before_normal[1] + after_normal[1],
            )
            projection = normal[0] * before_normal[0] + normal[1] * before_normal[1]
            if projection <= 0.0:
                raise ValueError("canonical path polygon offset is invalid")
            scale = half_width / projection
        dx, dy = normal[0] * scale, normal[1] * scale
        left_offsets.append([point[0] + dx, point[1] + dy])
        right_offsets.append([point[0] - dx, point[1] - dy])
    polygon = [*right_offsets, *reversed(left_offsets)]
    area = 0.5 * sum(
        first[0] * second[1] - second[0] * first[1]
        for first, second in zip(polygon, polygon[1:] + polygon[:1])
    )
    if area < 0.0:
        polygon.reverse()
    first_index = min(range(len(polygon)), key=lambda index: tuple(polygon[index]))
    polygon = polygon[first_index:] + polygon[:first_index]
    return {
        "name": path["name"],
        "centerline": {
            "points": points,
            "start_tangent": list(tangent),
            "end_tangent": list(tangent),
        },
        "widths": [float(path["width_um"])] * samples,
        "polygon": polygon,
    }


def _numeric_structure_matches(actual: object, expected: object) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and set(actual) == set(expected) and all(
            _numeric_structure_matches(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            _numeric_structure_matches(left, right) for left, right in zip(actual, expected)
        )
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and _close(float(actual), float(expected))
    return actual == expected


def _expected_canonical_geometry(geometry: Mapping[str, object]) -> dict[str, object]:
    paths = geometry.get("paths")
    if not isinstance(paths, list):
        raise ValueError("canonical high-level paths are invalid")
    canonical_paths = sorted(
        (_canonical_path_record(path) for path in paths if isinstance(path, Mapping)),
        key=lambda path: str(path["name"]),
    )
    if len(canonical_paths) != len(paths):
        raise ValueError("canonical high-level paths are invalid")
    return {"schema_version": 1, "paths": canonical_paths, "polygons": []}


def _canonical_case_audit(case: object, record: Mapping[str, object]) -> dict[str, float]:
    if not isinstance(case, dict) or case.get("case_id") != CASE_ID:
        raise ValueError("canonical case input is invalid")
    fixed = {
        "schema_version": 2,
        "analysis_type": "waveguide_device_2d",
        "dimensional_model": "2d_scalar_ez",
        "research_experiment": False,
    }
    if any(case.get(name) != expected for name, expected in fixed.items()):
        raise ValueError("canonical case input is invalid")
    solver = case.get("solver")
    boundaries = case.get("boundaries")
    source = case.get("source")
    materials = case.get("materials")
    ports = case.get("ports")
    expected_limitations = [
        "Two-dimensional scalar Ez directional-coupler model; the 0.30 um physical height is deferred to a three-dimensional follow-on and is not modelled here.",
        "The canonical parent retains four physical ports so later qualification can account separately for active reflection, passive-left return, and both forward outputs.",
        "This is a geometry and screening parent, not a completed research qualification.",
    ]
    if (
        not isinstance(solver, dict)
        or solver.get("backend") != "meep"
        or solver.get("profile") != "qualification"
        or solver.get("resolution") != record.get("resolution")
        or solver.get("convergence_resolutions") != [10, 14, 18]
        or solver.get("decay_by") != DECAY_MAXIMUM
        or solver.get("decay_check_time") != 4.0
        or not isinstance(boundaries, dict)
        or (record.get("stage") != "sensitivity" and boundaries.get("cell_size_um") != [60.0, 12.0])
        or (record.get("stage") != "sensitivity" and boundaries.get("pml_um") != 1.0)
        or (record.get("stage") != "sensitivity" and boundaries.get("padding_um") != 1.5)
        or not isinstance(source, dict)
        or source != {"mode_band": 1, "polarization": "Ez", "transverse_span_um": 2.0}
        or not isinstance(materials, dict)
        or materials.get("core_epsilon") != 4.0
        or materials.get("cladding_epsilon") != 2.0736
        or case.get("wavelength") != {"center_um": 1.55, "fractional_bandwidth": 0.1}
        or case.get("acceptance") != {
            "max_resolution_transmission_drift": 0.02,
            "minimum_mode_purity": 0.95,
            "power_tolerance": 0.02,
        }
        or case.get("outputs") != {"fields": True, "plots": True}
        or case.get("limitations") != expected_limitations
    ):
        raise ValueError("canonical case input/fixed solver factors are invalid")
    expected_ports = {
        "active_left": ("input", "toward_device", [-25.5, -2.53], [1.0, 0.0], "active_left_lead", "active_input"),
        "passive_left": ("output", "away_from_device", [-25.5, 2.53], [-1.0, 0.0], "passive_left_lead", "unexcited_input_return"),
        "bar_right": ("output", "away_from_device", [25.5, -2.53], [1.0, 0.0], "bar_right_lead", "forward_output"),
        "cross_right": ("output", "away_from_device", [25.5, 2.53], [1.0, 0.0], "cross_right_lead", "forward_output"),
    }
    if not isinstance(ports, list) or len(ports) != 4:
        raise ValueError("canonical case four-port monitor geometry is invalid")
    port_map = {item.get("name"): item for item in ports if isinstance(item, dict)}
    if set(port_map) != set(expected_ports):
        raise ValueError("canonical case four-port monitor geometry is invalid")
    path_map = {item.get("name"): item for item in case.get("geometry", {}).get("paths", [])}
    for name, (kind, direction, position, tangent, path_name, role) in expected_ports.items():
        port = port_map[name]
        path = path_map.get(path_name)
        if not isinstance(path, dict):
            raise ValueError("canonical case four-port monitor geometry is invalid")
        start = path.get("start")
        end = path.get("end")
        samples = path.get("samples")
        if not isinstance(start, list) or not isinstance(end, list) or isinstance(samples, bool) or not isinstance(samples, int):
            raise ValueError("canonical case four-port monitor geometry is invalid")
        fraction = (position[0] - start[0]) / (end[0] - start[0])
        expected_sample_index = round(fraction * (samples - 1))
        if (
            port.get("kind") != kind
            or port.get("direction") != direction
            or port.get("position_um") != position
            or port.get("tangent") != tangent
            or port.get("width_um") != 0.66
            or port.get("mode_band") != {"first": 1, "last": 1}
            or port.get("path_name") != path_name
            or port.get("role") != role
            or port.get("sample_index") != expected_sample_index
        ):
            raise ValueError("canonical case four-port monitor geometry is invalid")
    factors = _case_factors(case)
    geometry = case.get("geometry")
    expected_geometry = _expected_high_level_geometry(factors)
    if (
        not isinstance(geometry, dict)
        or not _numeric_structure_matches(geometry, expected_geometry)
        or not _numeric_structure_matches(
            case.get("canonical_geometry"),
            _expected_canonical_geometry(expected_geometry),
        )
    ):
        raise ValueError("canonical case complete geometry is invalid")
    declared = record.get("factors")
    if not isinstance(declared, dict) or set(declared) != set(factors) or any(
        not _close(_finite(declared[name], f"declared {name}"), factors[name])
        for name in factors
    ):
        raise ValueError("canonical case factors do not match campaign record")
    gap = factors["gap_um"]
    length = factors["coupling_length_um"]
    transition = factors["transition_length_um"]
    half = length / 2.0
    coupled_y = (0.66 + gap) / 2.0
    left = -half - transition
    right = half + transition
    expected_path_facts = {
        "active_left_lead": ("straight", [-27.0, -2.53], [left, -2.53], None, None),
        "active_approach": ("s_bend", [left, -2.53], None, transition, 2.53 - coupled_y),
        "bar_coupling": ("straight", [-half, -coupled_y], [half, -coupled_y], None, None),
        "active_departure": ("s_bend", [half, -coupled_y], None, transition, -(2.53 - coupled_y)),
        "bar_right_lead": ("straight", [right, -2.53], [27.0, -2.53], None, None),
        "passive_left_lead": ("straight", [left, 2.53], [-27.0, 2.53], None, None),
        "passive_approach": ("s_bend", [left, 2.53], None, transition, -(2.53 - coupled_y)),
        "cross_coupling": ("straight", [-half, coupled_y], [half, coupled_y], None, None),
        "passive_departure": ("s_bend", [half, coupled_y], None, transition, 2.53 - coupled_y),
        "cross_right_lead": ("straight", [right, 2.53], [27.0, 2.53], None, None),
    }
    by_name = {item["name"]: item for item in case["geometry"]["paths"]}
    for name, (kind, start, end, path_length, offset) in expected_path_facts.items():
        item = by_name[name]
        if item.get("kind") != kind or item.get("start") != start:
            raise ValueError("canonical case geometry facts are invalid")
        if end is not None and item.get("end") != end:
            raise ValueError("canonical case geometry facts are invalid")
        if path_length is not None and item.get("length_um") != path_length:
            raise ValueError("canonical case geometry facts are invalid")
        if offset is not None and not _close(_finite(item.get("offset_um"), "path offset"), offset):
            raise ValueError("canonical case geometry facts are invalid")
    pml = _finite(boundaries.get("pml_um"), "canonical PML")
    cell = boundaries.get("cell_size_um")
    if not isinstance(cell, list) or len(cell) != 2:
        raise ValueError("canonical case boundary geometry is invalid")
    half_cell = [_finite(value, "canonical cell") / 2.0 for value in cell]
    for port in port_map.values():
        position = port["position_um"]
        if half_cell[0] - pml - abs(float(position[0])) < 1.5 - 1e-9:
            raise ValueError("canonical monitor/PML clearance is invalid")
    return factors


def _validate_raw_files(
    directory: Path,
    fingerprint: str,
    result: Mapping[str, object],
    case: Mapping[str, object],
    execution_id: str,
) -> dict[str, object]:
    try:
        with np.load(directory / "fields.npz", allow_pickle=False) as fields:
            if set(fields.files) != {"x", "y", "epsilon", "ez"}:
                raise ValueError("field archive inventory is invalid")
            x, y, epsilon, ez = (np.asarray(fields[name]) for name in ("x", "y", "epsilon", "ez"))
            if (
                x.ndim != 1 or y.ndim != 1
                or x.size == 0 or y.size == 0
                or epsilon.shape != (x.size, y.size)
                or ez.shape != epsilon.shape
                or not all(np.isfinite(value).all() for value in (x, y, epsilon, ez))
            ):
                raise ValueError("field archive shapes or finite values are invalid")
            boundaries = case.get("boundaries")
            resolution = result.get("resolution")
            if not isinstance(boundaries, dict) or isinstance(resolution, bool) or not isinstance(resolution, int):
                raise ValueError("field archive grid identity is invalid")
            cell = boundaries.get("cell_size_um")
            pml = _finite(boundaries.get("pml_um"), "field archive PML")
            if not isinstance(cell, list) or len(cell) != 2:
                raise ValueError("field archive grid identity is invalid")
            spans = [_finite(value, "field archive cell") - 2.0 * pml for value in cell]
            expected_sizes = [int(round(span * resolution)) + 2 for span in spans]
            if (
                [x.size, y.size] != expected_sizes
                or not _close(float(x[0]), -spans[0] / 2.0)
                or not _close(float(x[-1]), spans[0] / 2.0)
                or not _close(float(y[0]), -spans[1] / 2.0)
                or not _close(float(y[-1]), spans[1] / 2.0)
                or np.any(np.diff(x) <= 0.0)
                or np.any(np.diff(y) <= 0.0)
                or not np.allclose(np.diff(x), spans[0] / (x.size - 1), rtol=1e-9, atol=1e-12)
                or not np.allclose(np.diff(y), spans[1] / (y.size - 1), rtol=1e-9, atol=1e-12)
            ):
                raise ValueError("field archive grid does not match canonical cell/resolution")
            materials = case.get("materials")
            if not isinstance(materials, dict):
                raise ValueError("field archive material identity is invalid")
            cladding = _finite(materials.get("cladding_epsilon"), "field cladding epsilon")
            core = _finite(materials.get("core_epsilon"), "field core epsilon")
            epsilon_tolerance = 1e-9
            if (
                core <= cladding
                or np.any(epsilon < cladding - epsilon_tolerance)
                or np.any(epsilon > core + epsilon_tolerance)
                or not np.any(np.isclose(epsilon, cladding, rtol=0.0, atol=epsilon_tolerance))
                or not np.any(np.isclose(epsilon, core, rtol=0.0, atol=epsilon_tolerance))
                or float(np.ptp(epsilon)) <= epsilon_tolerance
                or not np.any(np.abs(ez) > 0.0)
            ):
                raise ValueError("field archive has no physically meaningful epsilon/Ez evidence")
    except (OSError, ValueError, EOFError) as error:
        if isinstance(error, ValueError) and "field archive" in str(error):
            raise
        raise ValueError("field archive is invalid") from error
    for name in ("permittivity.png", "field_ez_magnitude.png"):
        try:
            with Image.open(directory / name) as image:
                image.verify()
            with Image.open(directory / name) as image:
                if image.format != "PNG" or image.width <= 0 or image.height <= 0:
                    raise ValueError
        except (OSError, ValueError, SyntaxError):
            raise ValueError(f"PNG artifact is invalid: {name}")
    try:
        solver_log = (directory / "solver.log").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValueError("solver completion log is invalid") from error
    completion_pattern = re.compile(
        r"(?m)^run 0 finished at t = ([0-9]+(?:\.[0-9]+)?) \(([0-9]+) timesteps\)$"
    )
    completions = list(completion_pattern.finditer(solver_log))
    resolution = result.get("resolution")
    raw_cell = case.get("boundaries", {}).get("cell_size_um") if isinstance(case.get("boundaries"), dict) else None
    expected_cell_line = None if not isinstance(raw_cell, list) or len(raw_cell) != 2 else (
        f"Computational cell is {float(raw_cell[0]):g} x {float(raw_cell[1]):g} x 0 "
        f"with resolution {resolution}"
    )
    if (
        len(completions) != 2
        or any(float(match.group(1)) < 0.0 or int(match.group(2)) <= 0 for match in completions)
        or expected_cell_line is None
        or solver_log.splitlines().count(expected_cell_line) != 2
    ):
        raise ValueError("solver completion log is invalid")
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"
    benign_suffix = re.compile(
        rf"(?:\n(?:"
        rf"MPB solved for frequency_\d+\({number},{number},{number}\) = {number} after \d+ iters"
        rf"|Dominant planewave for band \d+: \({number},{number},{number}\)"
        rf"))*\n?"
    )
    if benign_suffix.fullmatch(solver_log[completions[-1].end():]) is None:
        raise ValueError("solver completion log has non-canonical trailing content")
    metadata_lines = (directory / "run-metadata.log").read_text(encoding="utf-8").splitlines()
    if len(metadata_lines) != 6 or any("=" not in line for line in metadata_lines):
        raise ValueError("run metadata is invalid")
    metadata = dict(line.split("=", 1) for line in metadata_lines)
    if (
        metadata.get("case_id") != CASE_ID
        or metadata.get("research_experiment") != "false"
        or metadata.get("resolution") != str(result.get("resolution"))
        or metadata.get("fingerprint") != fingerprint
        or metadata.get("execution_id") != execution_id
    ):
        raise ValueError("run metadata identity is invalid")
    metadata_runtime = _finite(float(metadata.get("runtime_seconds", "nan")), "runtime_seconds")
    result_runtime = _finite(result.get("runtime_seconds"), "raw result runtime")
    if metadata_runtime < 0.0 or result_runtime < 0.0 or not _close(metadata_runtime, result_runtime):
        raise ValueError("runtime metadata is invalid")
    return {"solver_completed": True, "fields_finite": True, "plots_valid": True}


def _execution_id(execution: Mapping[str, object]) -> str:
    return _canonical_sha256({
        key: value for key, value in execution.items()
        if key not in {"execution_id", "execution_history_path"}
    })[:20]


def _execution_argv(result_root: Path, stage: str) -> list[str]:
    command_stage = "converge" if stage == "convergence" else stage
    argv = [
        "scripts/run_wp08d_directional_coupler.py",
        command_stage,
        "--output",
        str(result_root),
    ]
    if stage == "preflight":
        inputs = result_root.parent / f"{result_root.name}-inputs"
        argv.extend([
            "--focused-test-record", str(inputs / "focused-test-record.json"),
            "--focused-test-log", str(inputs / "focused-tests.raw.log"),
            "--prior-evidence-inventory", str(inputs / "prior-evidence-inventory.json"),
        ])
    return argv


def _execution_audit(
    execution: object,
    result_root: Path,
    source: Mapping[str, object],
    stage: str,
    *,
    condition: object = None,
    candidate_fingerprint: object = None,
    resolution: object = None,
) -> tuple[str, str]:
    if not isinstance(execution, dict):
        raise ValueError("producer execution identity is missing")
    if (
        execution.get("stage") != stage
        or execution.get("source_identity") != dict(source)
        or execution.get("source_identity_sha256") != _canonical_sha256(source)
    ):
        raise ValueError("producer execution stage/source identity is invalid")
    expected_optional = {
        "condition": condition,
        "candidate_fingerprint": candidate_fingerprint,
        "resolution": resolution,
    }
    for name, expected in expected_optional.items():
        if expected is not None and execution.get(name) != expected:
            raise ValueError(f"producer execution {name} is invalid")
    if condition is not None and execution.get("case_id") != CASE_ID:
        raise ValueError("producer execution case identity is invalid")
    if execution.get("argv") != _execution_argv(result_root, stage):
        raise ValueError("producer execution argv is invalid")
    if (
        isinstance(execution.get("created_ns"), bool)
        or not isinstance(execution.get("created_ns"), int)
        or execution["created_ns"] < 0
        or execution.get("cwd") != PRODUCER_CWD
        or execution.get("interpreter") != PRODUCER_INTERPRETER
    ):
        raise ValueError("producer execution operands are invalid")
    execution_id = execution.get("execution_id")
    if not isinstance(execution_id, str) or execution_id != _execution_id(execution):
        raise ValueError("producer execution ID is invalid")
    history = result_root / "execution-history" / f"{execution_id}.json"
    if execution.get("execution_history_path") != str(history):
        raise ValueError("producer execution history path is invalid")
    history_record = _read_json(history, "producer execution history")
    if history_record != execution:
        raise ValueError("producer execution history identity mismatch")
    history_sha256 = hashlib.sha256(history.read_bytes()).hexdigest()
    return execution_id, history_sha256


def _bundle_record(result_root: Path, record: object, source: Mapping[str, object]) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
    if not isinstance(record, dict):
        raise ValueError("campaign record is invalid")
    path_value = record.get("result_path")
    if not isinstance(path_value, str):
        raise ValueError("campaign result path is missing")
    directory = _regular_directory(Path(path_value), "raw result bundle")
    try:
        directory.resolve().relative_to(result_root.resolve())
    except ValueError as error:
        raise ValueError("raw result path escapes the authoritative result root") from error
    manifest, verified = _verify_manifest(directory, "manifest.json")
    if manifest.get("schema_version") != 3 or type(manifest.get("schema_version")) is not int:
        raise ValueError("raw manifest schema is invalid")
    required_artifacts = {
        "input.json",
        "result.json",
        "fields.npz",
        "permittivity.png",
        "field_ez_magnitude.png",
        "solver.log",
        "run-metadata.log",
    }
    if {Path(str(item["path"])).name for item in verified} != required_artifacts:
        raise ValueError(f"complete raw artifact bundle is required: {directory}")
    input_record = _read_json(directory / "input.json", "canonical case input")
    result = _read_json(directory / "result.json", "raw result")
    versions = result.get("solver_versions")
    if (
        isinstance(result.get("resolution"), bool)
        or not isinstance(result.get("resolution"), int)
        or not isinstance(versions, dict)
        or not versions
        or any(not isinstance(key, str) or not isinstance(value, str) or not value for key, value in versions.items())
    ):
        raise ValueError("raw result solver execution operands are invalid")
    if _finite(result.get("runtime_seconds"), "raw result runtime") < 0.0:
        raise ValueError("raw result runtime must be nonnegative")
    _same_source(result, source, "raw result")
    _same_source(manifest, source, "raw manifest")
    if result.get("case_id") != CASE_ID or record.get("result_fingerprint") != directory.name:
        raise ValueError("raw result identity mismatch")
    for field in ("resolution", "stage", "condition", "candidate_fingerprint"):
        if field not in result or result.get(field) != record.get(field):
            raise ValueError(f"raw result {field} mismatch")
    _canonical_case_audit(input_record, record)
    result_geometry = result.get("geometry")
    if (
        not isinstance(result_geometry, dict)
        or result_geometry.get("canonical_geometry") != input_record.get("canonical_geometry")
    ):
        raise ValueError("raw result geometry does not match canonical case geometry")
    if str(record.get("stage")).startswith("screen-"):
        geometry_audit = record.get("geometry_audit")
        if (
            not isinstance(geometry_audit, dict)
            or geometry_audit.get("case_id") != CASE_ID
            or geometry_audit.get("factor_record") != record.get("factors")
            or not _close(_finite(geometry_audit.get("guide_width_um"), "geometry guide width"), 0.66)
            or geometry_audit.get("height_modelled") is not False
            or _finite(geometry_audit.get("minimum_sampled_radius_um"), "geometry minimum radius") < 12.0
            or abs(_finite(geometry_audit.get("maximum_join_error_um"), "geometry join error")) > 1e-6
        ):
            raise ValueError("screening geometry audit does not match canonical case")
        expected_candidate = _canonical_sha256({
            "stage": "wp08d-r10-screening",
            "case": input_record,
            "resolution": record.get("resolution"),
            "factors": dict(record["factors"]),
            "source_identity": dict(source),
            "geometry_audit": geometry_audit,
        })
        if (
            record.get("candidate_fingerprint") != expected_candidate
            or record.get("fingerprint") != expected_candidate
            or result.get("candidate_fingerprint") != expected_candidate
        ):
            raise ValueError("screening candidate fingerprint mismatch")
    expected_fingerprint = _canonical_sha256({
        "generator_version": 2,
        "input": input_record,
        "resolution": result.get("resolution"),
        "solver_versions": result.get("solver_versions"),
        "source_identity": dict(source),
        "study_id": result.get("study_id"),
        "parent_case": result.get("parent_case"),
    })
    if (
        directory.name != expected_fingerprint
        or manifest.get("fingerprint") != expected_fingerprint
        or manifest.get("case_id") != CASE_ID
        or manifest.get("resolution") != result.get("resolution")
        or manifest.get("stage") != result.get("stage")
        or manifest.get("condition") != result.get("condition")
        or manifest.get("candidate_fingerprint") != result.get("candidate_fingerprint")
        or manifest.get("study_id") != result.get("study_id")
        or manifest.get("parent_case") != result.get("parent_case")
    ):
        raise ValueError("result fingerprint or manifest/result identity mismatch")
    execution_id, history_sha256 = _execution_audit(
        result.get("execution"),
        result_root,
        source,
        str(record.get("stage")),
        condition=record.get("condition"),
        candidate_fingerprint=record.get("candidate_fingerprint"),
        resolution=record.get("resolution"),
    )
    if (
        result.get("execution_history_sha256") != history_sha256
        or manifest.get("execution") != result.get("execution")
        or manifest.get("execution_history_sha256") != history_sha256
        or record.get("producer_execution") != result.get("execution")
    ):
        raise ValueError("manifest/result/execution identities are inconsistent")
    raw_gates = _validate_raw_files(
        directory, expected_fingerprint, result, input_record, execution_id
    )
    raw_gates["execution_id"] = execution_id
    audit = _metric_audit(result.get("metrics"), input_record)
    audit["raw_artifact_gates"] = raw_gates
    return result, audit, verified


def _round1_design() -> set[tuple[float, float, float]]:
    return {(gap, length, 12.0) for gap in (0.2, 0.4, 0.6) for length in (2.0, 4.0, 6.0, 8.0, 10.0)}


def _factor_key(record: Mapping[str, object]) -> tuple[float, float, float]:
    factors = record.get("factors")
    if not isinstance(factors, dict):
        raise ValueError("candidate factors are missing")
    return (_finite(factors.get("gap_um"), "gap"), _finite(factors.get("coupling_length_um"), "coupling length"), _finite(factors.get("transition_length_um"), "transition length"))


def _round2_design(summary: Mapping[str, object]) -> set[tuple[float, float, float]]:
    basin = summary.get("crossing_basin")
    if not isinstance(basin, dict) or not isinstance(basin.get("factors"), dict):
        raise ValueError("Round 2 crossing basin is missing")
    gap = _finite(basin["factors"].get("gap_um"), "basin gap")
    crossing = _finite(basin.get("interpolated_crossing_length_um"), "interpolated crossing")
    centre = math.floor(crossing * 2.0 + 0.5) / 2.0
    gaps = sorted({value for value in (gap - 0.1, gap, gap + 0.1) if 0.2 <= value <= 0.6})
    lengths = (centre - 0.5, centre, centre + 0.5)
    design = {(round(value, 10), length, 12.0) for value in gaps for length in lengths}
    axial = ((gap, centre), (gaps[0], centre), (gaps[-1], centre), (gap, lengths[0]), (gap, lengths[-1]))
    for transition in (14.0, 16.0):
        design.update((round(value, 10), length, transition) for value, length in axial)
    return design


def _invocation_ledger_audit(
    summary: Mapping[str, object],
    records: Sequence[Mapping[str, object]],
    design: set[tuple[float, float, float]],
    label: str,
    *,
    cap: int | None = None,
) -> int:
    count = summary.get("solver_invocation_count")
    ledger = summary.get("invocation_ledger")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError(f"{label} invocation ledger is invalid")
    if cap is not None and count > cap:
        raise ValueError(f"{label} exceeds 25 additional R10 solver invocations")
    if not isinstance(ledger, list) or len(ledger) != count:
        raise ValueError(f"{label} invocation ledger is invalid")
    record_by_key: dict[tuple[float, float, float], Mapping[str, object]] = {}
    for record in records:
        key = _factor_key(record)
        if key in record_by_key:
            raise ValueError(f"{label} invocation ledger has duplicate physical records")
        record_by_key[key] = record
    completed: set[tuple[float, float, float]] = set()
    pending_retry: tuple[float, float, float] | None = None
    for index, entry in enumerate(ledger, 1):
        if not isinstance(entry, dict) or set(entry) != {
            "condition", "factor_key", "invocation", "failure_class",
            "physical_result_present",
        }:
            raise ValueError(f"{label} invocation ledger entry is invalid")
        key_value = entry.get("factor_key")
        if not isinstance(key_value, list) or len(key_value) != 3:
            raise ValueError(f"{label} invocation ledger factor key is invalid")
        key = tuple(_finite(value, f"{label} factor key") for value in key_value)
        physical = entry.get("physical_result_present")
        failure = entry.get("failure_class")
        if (
            entry.get("invocation") != index
            or key not in design
            or key in completed
            or (pending_retry is not None and key != pending_retry)
            or type(physical) is not bool
            or failure not in {None, "physical", "infrastructure"}
        ):
            raise ValueError(f"{label} invocation ledger semantics are invalid")
        if failure == "infrastructure":
            if physical:
                raise ValueError(f"{label} invocation ledger retry semantics are invalid")
            pending_retry = key
            continue
        if not physical:
            raise ValueError(f"{label} invocation ledger physical result is missing")
        record = record_by_key.get(key)
        if (
            record is None
            or entry.get("condition") != record.get("condition")
            or record.get("failure_class") != failure
        ):
            raise ValueError(f"{label} invocation ledger does not bind its physical record")
        completed.add(key)
        pending_retry = None
    declared_completed = summary.get("completed_factor_keys")
    declared_unresolved = summary.get("unresolved_factor_keys")
    if (
        pending_retry is not None
        or declared_completed != [list(key) for key in sorted(completed)]
        or declared_unresolved != [list(key) for key in sorted(design - completed)]
        or set(record_by_key) != completed
    ):
        raise ValueError(f"{label} invocation ledger completion accounting is invalid")
    return count


def _crossing_basin(
    records: Sequence[tuple[Mapping[str, object], Mapping[str, object], tuple[float, float, float]]]
) -> dict[str, object] | None:
    by_gap: dict[float, list[tuple[Mapping[str, object], Mapping[str, object], tuple[float, float, float]]]] = {}
    for record, audit, factors in records:
        non_imbalance = [failure for failure in audit["failures"] if failure != "right-output imbalance exceeds 0.02"]
        if not non_imbalance:
            by_gap.setdefault(factors[0], []).append((record, audit, factors))
    basins: list[dict[str, object]] = []
    for gap, items in by_gap.items():
        items.sort(key=lambda item: item[2][1])
        for left, right in zip(items, items[1:]):
            if right[2][1] - left[2][1] != 2.0:
                continue
            left_flux = left[1]["normalized_physical_port_fluxes"]
            right_flux = right[1]["normalized_physical_port_fluxes"]
            assert isinstance(left_flux, dict) and isinstance(right_flux, dict)
            left_error = float(left_flux["bar_right"]) - float(left_flux["cross_right"])
            right_error = float(right_flux["bar_right"]) - float(right_flux["cross_right"])
            if left_error * right_error >= 0.0:
                continue
            crossing = left[2][1] + (right[2][1] - left[2][1]) * (-left_error) / (right_error - left_error)
            left_modal = left[1]["right_modal"]
            right_modal = right[1]["right_modal"]
            assert isinstance(left_modal, dict) and isinstance(right_modal, dict)
            score = (
                max(float(left[1]["imbalance"]), float(right[1]["imbalance"])),
                max(abs(float(left[1]["signed_residual"])), abs(float(right[1]["signed_residual"]))),
                -min(*(float(left_modal[name]["purity"]) for name in RIGHT_PORTS), *(float(right_modal[name]["purity"]) for name in RIGHT_PORTS)),
                -min(float(left[1]["aggregate_purity"]), float(right[1]["aggregate_purity"])),
                -min(float(left[1]["forward_transmission"]), float(right[1]["forward_transmission"])),
                gap,
                left[2][1],
            )
            basins.append({
                "factors": {"gap_um": gap, "coupling_length_um": left[2][1]},
                "left_factors": dict(left[0]["factors"]),
                "right_factors": dict(right[0]["factors"]),
                "interpolated_crossing_length_um": crossing,
                "ranking_score": list(score),
            })
    return min(basins, key=lambda basin: tuple(basin["ranking_score"])) if basins else None


def _validate_claimed_basin(claimed: object, computed: dict[str, object] | None) -> None:
    if computed is None:
        if claimed is not None:
            raise ValueError("Round 1 crossing basin is not supported by raw records")
        return
    if not isinstance(claimed, dict):
        raise ValueError("Round 1 crossing basin is missing")
    for name in ("factors", "left_factors", "right_factors"):
        if claimed.get(name) != computed[name]:
            raise ValueError("Round 1 crossing basin does not match raw records")
    claimed_score = claimed.get("ranking_score")
    computed_score = computed["ranking_score"]
    if (
        not isinstance(claimed_score, list)
        or not isinstance(computed_score, list)
        or len(claimed_score) != len(computed_score)
        or any(
            not _close(_finite(first, "claimed basin score"), float(second))
            for first, second in zip(claimed_score, computed_score)
        )
    ):
        raise ValueError("Round 1 crossing basin ranking does not match raw records")
    if not _close(
        _finite(claimed.get("interpolated_crossing_length_um"), "claimed crossing"),
        float(computed["interpolated_crossing_length_um"]),
    ):
        raise ValueError("Round 1 crossing basin interpolation does not match raw records")


def _structural_diff(first: object, second: object, prefix: str = "") -> list[str]:
    if isinstance(first, dict) and isinstance(second, dict):
        changed = []
        for key in sorted(set(first) | set(second)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in first or key not in second:
                changed.append(path)
            else:
                changed.extend(_structural_diff(first[key], second[key], path))
        return changed
    if isinstance(first, list) and isinstance(second, list):
        changed = []
        if len(first) != len(second):
            return [prefix]
        for index, (left, right) in enumerate(zip(first, second)):
            changed.extend(_structural_diff(left, right, f"{prefix}[{index}]"))
        return changed
    return [] if first == second else [prefix]


def _convergence_lineage_audit(
    result_root: Path,
    records: Sequence[Mapping[str, object]],
    source: Mapping[str, object],
    claimed: object,
    selected_input: Mapping[str, object],
) -> dict[str, object]:
    cases = [_read_json(Path(str(record["result_path"])) / "input.json", "convergence input") for record in records]
    parent_records = []
    for case in cases:
        parent = json.loads(json.dumps(case))
        solver = parent.get("solver")
        if not isinstance(solver, dict) or "resolution" not in solver:
            raise ValueError("convergence input resolution is missing")
        del solver["resolution"]
        parent_records.append(parent)
    reference = parent_records[0]
    if any(_structural_diff(reference, parent) for parent in parent_records[1:]):
        raise ValueError("convergence inputs differ outside solver.resolution")
    selected_parent = json.loads(json.dumps(selected_input))
    selected_solver = selected_parent.get("solver")
    if not isinstance(selected_solver, dict) or "resolution" not in selected_solver:
        raise ValueError("selected R2 canonical parent resolution is missing")
    del selected_solver["resolution"]
    if _structural_diff(reference, selected_parent):
        raise ValueError("convergence canonical parent differs from selected R2 input")
    resolutions = [record.get("resolution") for record in records]
    parent_fingerprint = _canonical_sha256({"parent_case": reference, "source_identity": dict(source)})
    runs = []
    for resolution, case, record in zip(resolutions, cases, records):
        run_fingerprint = _canonical_sha256({"case": case, "source_identity": dict(source)})
        result = _read_json(Path(str(record["result_path"])) / "result.json", "convergence result")
        if record.get("run_fingerprint") != run_fingerprint or result.get("parent_case") != parent_fingerprint:
            raise ValueError("convergence run fingerprint or R18 ancestry is invalid")
        runs.append({
            "resolution": resolution,
            "run_fingerprint": run_fingerprint,
            "parent_fingerprint": parent_fingerprint,
            "source_identity": json.dumps(source, sort_keys=True, separators=(",", ":")),
        })
    computed = {
        "case_id": CASE_ID,
        "resolutions": resolutions,
        "changed_paths": ["solver.resolution"],
        "parent_fingerprint": parent_fingerprint,
        "parent_record": reference,
        "runs": runs,
    }
    if claimed != computed:
        raise ValueError("convergence identity does not match exact resolution-only raw lineage")
    return computed


SENSITIVITY_CONDITIONS = {
    "pml_low": ("pml", {"boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.pml_um"}),
    "pml_high": ("pml", {"boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.pml_um"}),
    "padding_low": ("padding", {"boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.padding_um"}),
    "padding_high": ("padding", {"boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.padding_um"}),
    "ports_toward_0.25um": ("port", {f"solver.monitor_displacements_um.{name}" for name in PHYSICAL_PORTS}),
    "ports_away_0.25um": ("port", {f"solver.monitor_displacements_um.{name}" for name in PHYSICAL_PORTS}),
}


def _sensitivity_lineage_audit(
    outer: Mapping[str, object],
    parent_input: Mapping[str, object],
    source: Mapping[str, object],
    finalist_fingerprint: str,
) -> Mapping[str, object]:
    if set(outer) != {"condition", "factor", "lineage", "result", "comparison"}:
        raise ValueError("sensitivity record schema is invalid")
    condition = outer.get("condition")
    expected = SENSITIVITY_CONDITIONS.get(str(condition))
    lineage = outer.get("lineage")
    record = outer.get("result")
    comparison = outer.get("comparison")
    if expected is None or not isinstance(lineage, dict) or not isinstance(record, dict) or not isinstance(comparison, dict):
        raise ValueError("sensitivity lineage is missing")
    factor, allowed_paths = expected
    if outer.get("factor") != factor or lineage.get("changed_parameter") != factor:
        raise ValueError("sensitivity declared factor is invalid")
    if (
        record.get("stage") != "sensitivity"
        or record.get("condition") != condition
        or record.get("candidate_fingerprint") != finalist_fingerprint
        or record.get("resolution") != 18
    ):
        raise ValueError("sensitivity result identity is invalid")
    variant_input = _read_json(Path(str(record.get("result_path"))) / "input.json", "sensitivity variant input")
    changed_paths = _structural_diff(parent_input, variant_input)
    if set(changed_paths) != allowed_paths or lineage.get("changed_paths") != changed_paths:
        raise ValueError("sensitivity variant is not the exact declared OFAT change")
    parent_fingerprint = _canonical_sha256({"case": parent_input, "source_identity": dict(source)})
    run_fingerprint = _canonical_sha256({"case": variant_input, "source_identity": dict(source)})
    raw_result = _read_json(Path(str(record["result_path"])) / "result.json", "sensitivity result")
    if (
        lineage.get("unchanged_parent_case_id") != CASE_ID
        or lineage.get("parent_fingerprint") != parent_fingerprint
        or lineage.get("run_fingerprint") != run_fingerprint
        or lineage.get("source_identity") != dict(source)
        or record.get("run_fingerprint") != run_fingerprint
        or raw_result.get("parent_case") != parent_fingerprint
    ):
        raise ValueError("sensitivity run fingerprint or R18 parent ancestry is invalid")
    parent_boundaries = parent_input.get("boundaries")
    variant_boundaries = variant_input.get("boundaries")
    parent_solver = parent_input.get("solver")
    variant_solver = variant_input.get("solver")
    if not all(isinstance(value, dict) for value in (parent_boundaries, variant_boundaries, parent_solver, variant_solver)):
        raise ValueError("sensitivity canonical inputs are invalid")
    if factor in {"pml", "padding"}:
        field = "pml_um" if factor == "pml" else "padding_um"
        old = _finite(parent_boundaries[field], "sensitivity parent value")
        new = _finite(variant_boundaries[field], "sensitivity variant value")
        delta = new - old
        exact_values = {
            "pml_low": (1.0, 0.75),
            "pml_high": (1.0, 1.25),
            "padding_low": (1.5, 1.25),
            "padding_high": (1.5, 1.75),
        }
        exact_old, exact_new = exact_values[str(condition)]
        expected_cell = [
            _finite(value, "parent cell") + 2.0 * delta
            for value in parent_boundaries["cell_size_um"]
        ]
        if (
            lineage.get("parent_value") != old
            or lineage.get("variant_value") != new
            or not _close(old, exact_old)
            or not _close(new, exact_new)
            or any(not _close(_finite(actual, "variant cell"), wanted) for actual, wanted in zip(variant_boundaries["cell_size_um"], expected_cell))
        ):
            raise ValueError("sensitivity boundary variant dependent cell change is invalid")
    else:
        offsets = variant_solver.get("monitor_displacements_um")
        expected_value = 0.25 if condition == "ports_toward_0.25um" else -0.25
        if (
            parent_solver.get("monitor_displacements_um") != {}
            or not isinstance(offsets, dict)
            or set(offsets) != set(PHYSICAL_PORTS)
            or any(not _close(_finite(value, "monitor displacement"), expected_value) for value in offsets.values())
            or lineage.get("parent_value") != {}
            or lineage.get("variant_value") != offsets
        ):
            raise ValueError("sensitivity port variant is invalid")
    return record


def _preflight(result_root: Path, directory: Path, wrapper: Mapping[str, object], source: Mapping[str, object]) -> dict[str, object]:
    summary = wrapper.get("summary")
    if not isinstance(summary, dict) or summary.get("classification") != "preflight_ready" or summary.get("solver_invocation_count") != 0:
        raise ValueError("complete zero-call preflight is required")
    required = ("focused-tests.raw.log", "focused-test-record.json", "prior-evidence-inventory.json")
    for name in required:
        if not (directory / name).is_file():
            raise ValueError(f"complete preflight artifact is missing: {name}")
    focused_path = directory / "focused-test-record.json"
    raw_log_path = directory / "focused-tests.raw.log"
    focused = _read_json(focused_path, "focused test record")
    raw_log = raw_log_path.read_bytes()
    expected_fields = {
        "schema_version", "evidence_kind", "source_identity",
        "source_identity_sha256", "argv", "environment", "working_directory",
        "selected_test_files", "exit_code", "outcome", "raw_log",
    }
    counts = {"passed": 0, "failed": 0, "errors": 0, "warnings": 0}
    try:
        raw_text = raw_log.decode("utf-8")
    except UnicodeError as error:
        raise ValueError("focused test raw log is not UTF-8") from error
    summary_pattern = re.compile(
        r"(?m)^(?P<summary>(?:\d+\s+(?:passed|failed|errors?|warnings?)"
        r"(?:,\s*)?)+\s+in\s+[0-9]+(?:\.[0-9]+)?s(?:\s+\([0-9:]+\))?)$"
    )
    summaries = list(summary_pattern.finditer(raw_text))
    if len(summaries) != 1:
        raise ValueError("focused test raw log must contain exactly one terminal pytest summary")
    suffix = raw_text[summaries[0].end():]
    if not re.fullmatch(
        r"\n(?:\nElapsed run time = [0-9]+(?:\.[0-9]+)? s\n)?",
        suffix,
    ):
        raise ValueError("focused test raw log has non-canonical trailing content")
    for number, label in re.findall(
        r"(\d+)\s+(passed|failed|errors?|warnings?)", summaries[0].group("summary")
    ):
        key = "errors" if label.startswith("error") else "warnings" if label.startswith("warning") else label
        counts[key] += int(number)
    expected_argv = [
        FOCUSED_PYTHON, "-m", "pytest", "-p", "no:cacheprovider",
        *FOCUSED_TEST_FILES, "-q",
    ]
    expected_raw_meta = {
        "path": "focused-tests.raw.log",
        "bytes": len(raw_log),
        "sha256": hashlib.sha256(raw_log).hexdigest(),
    }
    if (
        set(focused) != expected_fields
        or focused.get("schema_version") != 2
        or type(focused.get("schema_version")) is not int
        or focused.get("evidence_kind") != "wp08d-focused-test-result"
        or focused.get("source_identity") != source
        or focused.get("source_identity_sha256") != _canonical_sha256(source)
        or focused.get("argv") != expected_argv
        or focused.get("environment") != FOCUSED_ENVIRONMENT
        or focused.get("working_directory") != "/tmp/wp08d-v6-producer"
        or focused.get("selected_test_files") != list(FOCUSED_TEST_FILES)
        or focused.get("exit_code") != 0
        or type(focused.get("exit_code")) is not int
        or focused.get("outcome") != counts
        or focused.get("raw_log") != expected_raw_meta
        or counts["passed"] <= 0
        or any(counts[key] != 0 for key in ("failed", "errors", "warnings"))
    ):
        raise ValueError("focused test evidence is not exact, source-pinned, and passing")
    outcome = counts
    geometry = summary.get("geometry_audit")
    if not isinstance(geometry, dict) or _finite(geometry.get("guide_width_um"), "preflight guide width") != 0.66 or geometry.get("height_modelled") is not False or _finite(geometry.get("minimum_sampled_radius_um"), "preflight radius") < 12.0 or abs(_finite(geometry.get("maximum_join_error_um"), "preflight join error")) > 1e-6:
        raise ValueError("geometry preflight audit is incomplete or invalid")
    _reference_audit(summary.get("reference_audit"), physical=False)
    inventory = _read_json(directory / "prior-evidence-inventory.json", "prior evidence inventory")
    roots = inventory.get("roots")
    files = inventory.get("files")
    campaign_root = next((
        parent for parent in (result_root.parent, *result_root.parent.parents)
        if all((parent / relative).is_dir() for _, relative in PRIOR_ROOT_LAYOUT)
    ), None)
    if campaign_root is None:
        raise ValueError("prior evidence inventory cannot resolve exact eight roots")
    expected_roots = [
        {"name": name, "path": str(campaign_root / relative)}
        for name, relative in PRIOR_ROOT_LAYOUT
    ]
    if (
        set(inventory) != {"schema_version", "evidence_kind", "roots", "files", "aggregate_sha256"}
        or inventory.get("schema_version") != 1
        or type(inventory.get("schema_version")) is not int
        or inventory.get("evidence_kind") != "wp08d-prior-evidence-inventory"
        or roots != expected_roots
        or not isinstance(files, list)
    ):
        raise ValueError("prior evidence inventory is incomplete")
    expected_files = []
    for root in expected_roots:
        base = Path(root["path"])
        for target in sorted(base.rglob("*")):
            if target.is_symlink():
                raise ValueError("prior evidence inventory cannot include symbolic links")
            if target.is_file():
                data = target.read_bytes()
                expected_files.append({
                    "root": root["name"],
                    "path": target.relative_to(base).as_posix(),
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                })
    if files != expected_files or not files:
        raise ValueError("prior evidence inventory file set or hash is stale")
    expected_aggregate = _canonical_sha256({"roots": roots, "files": files})
    if inventory.get("aggregate_sha256") != expected_aggregate:
        raise ValueError("prior evidence inventory aggregate is invalid")
    for field, filename in (
        ("focused_test_log", "focused-tests.raw.log"),
        ("focused_test_record", "focused-test-record.json"),
        ("prior_evidence_inventory", "prior-evidence-inventory.json"),
    ):
        data = (directory / filename).read_bytes()
        expected = {"path": filename, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if summary.get(field) != expected:
            raise ValueError(f"preflight retained evidence metadata mismatch: {filename}")
    return {
        "classification": "preflight_ready",
        "focused_test_outcome": outcome,
        "focused_test_argv": focused.get("argv"),
        "focused_test_environment": focused.get("environment"),
        "prior_evidence_roots": roots,
        "prior_evidence_aggregate_sha256": expected_aggregate,
    }


def _record_score(audit: Mapping[str, object], factors: tuple[float, float, float]) -> tuple[float, ...]:
    modal = audit["right_modal"]
    assert isinstance(modal, dict)
    return (
        float(audit["imbalance"]),
        abs(float(audit["signed_residual"])),
        -min(float(modal[name]["purity"]) for name in RIGHT_PORTS),
        -float(audit["aggregate_purity"]),
        -float(audit["forward_transmission"]),
        factors[2],
        factors[1],
        -factors[0],
    )


def _candidate_audit_matches(
    claimed: object,
    record: Mapping[str, object],
    audit: Mapping[str, object],
    raw_result: Mapping[str, object],
) -> bool:
    if not isinstance(claimed, dict):
        return False
    fluxes = audit["physical_port_fluxes"]
    normalized = audit["normalized_physical_port_fluxes"]
    modal = audit["right_modal"]
    factors = record.get("factors")
    raw_failures = list(audit["failures"])
    failures = []
    non_split_failures = [failure for failure in raw_failures if failure != "right-output imbalance exceeds 0.02"]
    if non_split_failures:
        failures.append("backend physical acceptance is false")
    failure_names = {
        "power residual exceeds 0.02": "absolute signed residual exceeds 0.02",
        "outgoing power overshoot": "outgoing power overshoot",
        "right-output purity below 0.95": "right-output purity below 0.95",
        "terminal field decay exceeds 0.001": "terminal field decay exceeds 0.001",
        "right-output imbalance exceeds 0.02": "right-output imbalance exceeds 0.02",
    }
    failures.extend(failure_names[failure] for failure in raw_failures)
    if record.get("failure_class") == "physical":
        failures.append("physical solver failure")
    expected_score = {
        "imbalance": audit["imbalance"],
        "absolute_signed_residual": abs(float(audit["signed_residual"])),
        "minimum_right_purity": min(float(modal[name]["purity"]) for name in RIGHT_PORTS),
        "aggregate_purity": audit["aggregate_purity"],
        "forward_transmission": audit["forward_transmission"],
        "transition_length_um": factors["transition_length_um"],
        "coupling_length_um": factors["coupling_length_um"],
        "gap_um": factors["gap_um"],
    }
    metrics = raw_result.get("metrics")
    if not isinstance(metrics, dict):
        return False
    exact = (
        claimed.get("accepted") is (not failures)
        and claimed.get("exclusion_reasons") == failures
        and claimed.get("factors") == factors
        and claimed.get("physical_port_fluxes") == fluxes
        and claimed.get("left_port_modal_diagnostics") == metrics.get("left_port_modal_diagnostics")
    )
    if not exact:
        return False
    for field, expected in (
        ("normalized_physical_port_fluxes", normalized),
        ("signed_residual", audit["signed_residual"]),
        ("physical_signed_residual", audit["signed_residual"]),
        ("signed_split_error", float(normalized["bar_right"]) - float(normalized["cross_right"])),
        ("score_operands", expected_score),
    ):
        actual = claimed.get(field)
        if isinstance(expected, dict):
            if not isinstance(actual, dict) or set(actual) != set(expected) or any(
                not _close(_finite(actual[name], f"candidate audit {name}"), float(value))
                for name, value in expected.items()
            ):
                return False
        elif not _close(_finite(actual, f"candidate audit {field}"), float(expected)):
            return False
    return True


def _attempt_inventory(result_root: Path) -> list[dict[str, object]]:
    parent = result_root.parent
    reasons = {
        "recovery-native-epsilon-v2": "superseded: basin selector blocked valid crossing refinement",
        "recovery-basin-selector-v3": "superseded: incomplete preflight lineage",
        "recovery-complete-preflight-v4-inputs": "superseded: focused-test footer parser blocked preflight",
        "recovery-complete-preflight-v5-inputs": "superseded support package for invalid v5 lineage",
        "recovery-complete-preflight-v5": "superseded/non-authoritative: convergence execution lineage is invalid",
        "recovery-lineage-v6-inputs": "authoritative v6 supporting preflight inputs; not a result root",
        "recovery-lineage-v6": "authoritative final decision root",
    }
    original = {"captured-solver-output", "execution-history", "preflight", "screen-round1", "screen-round2", CASE_ID}
    inventory = []
    for path in sorted(parent.iterdir()):
        if not path.is_dir():
            continue
        if path.name in original:
            status = "superseded/non-authoritative"
            reason = "original blocked attempt: native-Meep isotropic material audit failure"
        else:
            reason = reasons.get(path.name, "superseded/non-authoritative preserved attempt")
            status = "authoritative" if path.name == result_root.name else ("supporting-input" if path.name == "recovery-lineage-v6-inputs" else "superseded/non-authoritative")
        inventory.append({"name": path.name, "path": str(path), "status": status, "reason": reason, "selected": path.resolve() == result_root.resolve()})
    return inventory


def _verify_predecessor(
    wrapper: Mapping[str, object],
    predecessor_directory: Path,
    predecessor_stage: str,
) -> None:
    link = wrapper.get("predecessor_summary")
    if (
        not isinstance(link, dict)
        or set(link) != {
            "stage", "path", "sha256", "aggregation_execution_id",
            "history_path", "history_sha256",
        }
        or link.get("stage") != predecessor_stage
    ):
        raise ValueError("predecessor summary lineage is missing")
    expected_path = predecessor_directory / "summary.json"
    if link.get("path") != str(expected_path):
        raise ValueError("predecessor summary path mismatch")
    expected_hash = hashlib.sha256(expected_path.read_bytes()).hexdigest()
    if link.get("sha256") != expected_hash:
        raise ValueError("predecessor summary hash mismatch")
    predecessor = _read_json(expected_path, "predecessor summary")
    execution = predecessor.get("execution")
    if not isinstance(execution, dict):
        raise ValueError("predecessor aggregation execution identity is missing")
    predecessor_id = execution.get("execution_id")
    history = Path(str(execution.get("execution_history_path")))
    if (
        link.get("aggregation_execution_id") != predecessor_id
        or link.get("history_path") != str(history)
        or not history.is_file()
        or history.is_symlink()
        or link.get("history_sha256") != hashlib.sha256(history.read_bytes()).hexdigest()
    ):
        raise ValueError("predecessor execution-history hash mismatch")


def _no_orphan_campaign_artifacts(
    result_root: Path,
    stages: Mapping[str, tuple[Path, Mapping[str, object]]],
    result_inventory: Sequence[Mapping[str, object]],
) -> None:
    expected_bundles = {Path(str(item["result_path"])).resolve() for item in result_inventory}
    bundle_root = _regular_directory(result_root / CASE_ID, "raw bundle root")
    bundle_entries = list(bundle_root.iterdir())
    if any(not path.is_dir() or path.is_symlink() for path in bundle_entries):
        raise ValueError("campaign contains unexpected raw bundle entries")
    actual_bundles = {path.resolve() for path in bundle_entries}
    if actual_bundles != expected_bundles:
        raise ValueError("campaign contains orphan or missing raw result bundles")
    execution_ids = {
        str(wrapper["execution"]["execution_id"])
        for _, wrapper in stages.values()
    }
    for stage, (_, wrapper) in stages.items():
        if stage == "preflight":
            continue
        summary = wrapper.get("summary")
        producer = summary.get("producer_execution") if isinstance(summary, dict) else None
        if not isinstance(producer, dict):
            raise ValueError(f"{stage} producer command execution identity is missing")
        execution_ids.add(str(producer.get("execution_id")))
    for path in expected_bundles:
        raw = _read_json(path / "result.json", "raw result")
        execution = raw.get("execution")
        if not isinstance(execution, dict):
            raise ValueError("raw execution identity is missing")
        execution_ids.add(str(execution.get("execution_id")))
    history_root = _regular_directory(result_root / "execution-history", "execution history")
    history_entries = list(history_root.iterdir())
    if any(
        not path.is_file() or path.is_symlink() or path.suffix != ".json"
        for path in history_entries
    ):
        raise ValueError("campaign contains unexpected execution-history entries")
    actual_histories = {path.stem for path in history_entries}
    if actual_histories != execution_ids:
        raise ValueError("campaign contains orphan or missing execution histories")


def assemble_wp08d(result_root: Path) -> dict[str, object]:
    """Validate raw evidence and independently recompute the final decision."""
    result_root = _regular_directory(Path(result_root), "authoritative WP-08D result root")
    screen_directories = [path for path in result_root.iterdir() if path.is_dir() and path.name.startswith("screen-round")]
    if {path.name for path in screen_directories} != {"screen-round1", "screen-round2"}:
        raise ValueError("exactly two screening rounds are required")
    stages = {}
    verified_stage_files: list[dict[str, object]] = []
    for name in ("preflight", "screen-round1", "screen-round2", "convergence", "sensitivity"):
        directory, wrapper, verified = _one_stage(result_root, name)
        stages[name] = (directory, wrapper)
        verified_stage_files.extend(verified)
    source = _validate_source_identity(stages["preflight"][1].get("source_identity"))
    for name, (directory, wrapper) in stages.items():
        _same_source(wrapper, source, f"{name} summary")
        execution_id, history_sha256 = _execution_audit(
            wrapper.get("execution"), result_root, source, name
        )
        manifest = _read_json(directory / "campaign-manifest.json", "campaign manifest")
        _same_source(manifest, source, f"{name} campaign manifest")
        if (
            directory.name != execution_id
            or wrapper.get("aggregation_execution_id") != execution_id
            or (
                "execution_history_sha256" in wrapper
                and wrapper.get("execution_history_sha256") != history_sha256
            )
            or manifest.get("execution") != wrapper.get("execution")
            or manifest.get("aggregation_execution_id") not in (None, execution_id)
            or (
                "execution_history_sha256" in manifest
                and manifest.get("execution_history_sha256") != history_sha256
            )
        ):
            raise ValueError(f"{name} manifest/result/execution identities are inconsistent")
        if name != "preflight":
            summary = wrapper.get("summary")
            producer = summary.get("producer_execution") if isinstance(summary, dict) else None
            producer_id, _ = _execution_audit(producer, result_root, source, name)
            if producer_id == execution_id:
                raise ValueError(f"{name} producer and aggregation execution identities are not distinct")
    predecessor_chain = (
        ("screen-round1", "preflight"),
        ("screen-round2", "screen-round1"),
        ("convergence", "screen-round2"),
        ("sensitivity", "convergence"),
    )
    for stage, predecessor in predecessor_chain:
        _verify_predecessor(stages[stage][1], stages[predecessor][0], predecessor)
    preflight = _preflight(result_root, stages["preflight"][0], stages["preflight"][1], source)

    round1 = stages["screen-round1"][1].get("summary")
    round2 = stages["screen-round2"][1].get("summary")
    if not isinstance(round1, dict) or not isinstance(round2, dict):
        raise ValueError("screening summaries are missing")
    round1_records = round1.get("records")
    round2_records = round2.get("records")
    if not isinstance(round1_records, list) or {_factor_key(record) for record in round1_records if isinstance(record, dict)} != _round1_design() or len(round1_records) != 15:
        raise ValueError("exact 15-point Round 1 is required")
    if round1.get("round") != "round1" or round1.get("solver_invocation_count") != 15 or round1.get("unresolved_factor_keys") not in (None, []):
        raise ValueError("Round 1 schedule or invocation ledger is invalid")
    _invocation_ledger_audit(round1, round1_records, _round1_design(), "Round 1")
    result_inventory: list[dict[str, object]] = []
    verified_bundle_files: list[dict[str, object]] = []
    round1_audited = []
    recomputed_round1_candidate_audits = []
    solver_versions: dict[str, object] = {}
    for record in round1_records:
        if not isinstance(record, dict) or record.get("stage") != "screen-round1" or record.get("resolution") != 10:
            raise ValueError("screening stage/resolution identity is invalid")
        raw_result, audit, verified = _bundle_record(result_root, record, source)
        if isinstance(raw_result.get("solver_versions"), dict):
            solver_versions = dict(raw_result["solver_versions"])
        verified_bundle_files.extend(verified)
        factors = _factor_key(record)
        if not _candidate_audit_matches(
            record.get("candidate_audit"), record, audit, raw_result
        ):
            raise ValueError("Round 1 candidate audit does not match raw evidence")
        recomputed_round1_candidate_audits.append(record["candidate_audit"])
        round1_audited.append((record, audit, factors))
        result_inventory.append(_inventory_row("screen-round1", record, audit))
    if round1.get("candidate_audits") != recomputed_round1_candidate_audits:
        raise ValueError("Round 1 candidate audit summary does not match raw evidence")
    recomputed_basin = _crossing_basin(round1_audited)

    early_screening = round2.get("classification") == "not_run_no_valid_broad_bracket"
    if early_screening:
        if (
            round2_records != []
            or round2.get("round") not in (None, "round2")
            or round2.get("solver_invocation_count") != 0
            or type(round2.get("solver_invocation_count")) is not int
            or round2.get("invocation_ledger", []) != []
            or round2.get("completed_factor_keys", []) != []
            or round2.get("unresolved_factor_keys", []) != []
            or round2.get("crossing_basin") is not None
            or round2.get("finalist") is not None
            or not isinstance(round2.get("finalist_selection"), dict)
            or round2["finalist_selection"].get("accepted") is not False
            or recomputed_basin is not None
        ):
            raise ValueError("honest zero-call screening rejection does not match raw Round 1 records")
        convergence_summary = stages["convergence"][1].get("summary")
        sensitivity_summary = stages["sensitivity"][1].get("summary")
        if (
            not isinstance(convergence_summary, dict)
            or convergence_summary.get("classification") != "not_run_screen_rejected"
            or convergence_summary.get("records") != []
            or convergence_summary.get("solver_invocation_count", 0) != 0
            or not isinstance(convergence_summary.get("failures"), list)
            or not convergence_summary["failures"]
            or not isinstance(sensitivity_summary, dict)
            or sensitivity_summary.get("classification") != "not_run_parent_rejected"
            or sensitivity_summary.get("records") != []
            or sensitivity_summary.get("solver_invocation_count", 0) != 0
            or not isinstance(sensitivity_summary.get("parent_failures"), list)
            or not sensitivity_summary["parent_failures"]
        ):
            raise ValueError("screening rejection convergence/sensitivity zero-call history is invalid")
        _no_orphan_campaign_artifacts(result_root, stages, result_inventory)
        attempts = _attempt_inventory(result_root)
        return {
            "schema_version": 1,
            "case_id": CASE_ID,
            "authoritative_result_root": str(result_root),
            "requested_ancestor": REQUESTED_ANCESTOR,
            "producer_source_identity": source,
            "solver_versions": solver_versions,
            "stage_commands": {name: dict(wrapper.get("execution", {})).get("argv") for name, (_, wrapper) in stages.items()},
            "classification": "rejected_screening",
            "qualified": False,
            "rejection_reasons": ["Round 1 has no valid sign-changing crossing basin"],
            "selected_factors": None,
            "selected_candidate_fingerprint": None,
            "preflight": preflight,
            "screening": {"classification": "not_run_no_valid_broad_bracket", "round_count": 2, "round1_solver_invocations": 15, "round2_solver_invocations": 0, "round1_record_count": 15, "round2_record_count": 0},
            "convergence": {"classification": "not_run_screen_rejected", "solver_invocation_count": 0, "records": {}, "r14_to_r18_forward_transmission_drift": None},
            "sensitivity": {"classification": "not_run_parent_rejected", "solver_invocation_count": 0, "records": [], "parent_failures": sensitivity_summary["parent_failures"]},
            "left_port_modal_diagnostics_complete": False,
            "verified_stage_file_count": len(verified_stage_files),
            "verified_bundle_file_count": len(verified_bundle_files),
            "verified_raw_bundle_count": len(result_inventory),
            "result_inventory": result_inventory,
            "plot_inventory": _plot_inventory(result_inventory),
            "attempt_inventory": attempts,
            "wp09_recommendation": "Do not advance a WP-08D directional coupler to WP-09; retain this fixed-gate rejection and authorize a new study before changing geometry or gates.",
        }

    if not isinstance(round2_records, list) or {_factor_key(record) for record in round2_records if isinstance(record, dict)} != _round2_design(round2) or len(round2_records) > 19:
        raise ValueError("records do not match the approved Round 2 design")
    invocations = _invocation_ledger_audit(
        round2, round2_records, _round2_design(round2), "Round 2", cap=25
    )
    if round2.get("round") != "round2" or round2.get("unresolved_factor_keys") not in (None, []):
        raise ValueError("Round 2 schedule is incomplete")
    if isinstance(round2.get("finalists"), list) and len(round2["finalists"]) != 1:
        raise ValueError("exactly one finalist is required")
    finalist = round2.get("finalist")
    selection = round2.get("finalist_selection")
    if finalist is not None and not isinstance(finalist, dict):
        raise ValueError("exactly one finalist is required")

    passing_round2_records = []
    recomputed_candidate_audits = []
    all_round2_records = []
    for record in round2_records:
        if not isinstance(record, dict) or record.get("stage") != "screen-round2" or record.get("resolution") != 10:
            raise ValueError("screening stage/resolution identity is invalid")
        raw_result, audit, verified = _bundle_record(result_root, record, source)
        verified_bundle_files.extend(verified)
        factors = _factor_key(record)
        if not _candidate_audit_matches(
            record.get("candidate_audit"), record, audit, raw_result
        ):
            raise ValueError("Round 2 candidate audit does not match raw evidence")
        recomputed_candidate_audits.append(record["candidate_audit"])
        all_round2_records.append((record, audit, factors))
        if not audit["failures"] and record.get("failure_class") is None:
            passing_round2_records.append((record, audit, factors))
        result_inventory.append(_inventory_row("screen-round2", record, audit))
    _validate_claimed_basin(round2.get("crossing_basin"), recomputed_basin)
    if recomputed_basin is None:
        raise ValueError("screening summary names a finalist without a valid Round 1 crossing basin")
    if not passing_round2_records:
        expected_selection_audits = [
            {
                "fingerprint": record["candidate_fingerprint"],
                "factors": record["factors"],
                "audit": record["candidate_audit"],
            }
            for record, _, _ in all_round2_records
        ]
        if (
            finalist is not None
            or round2.get("classification") != "rejected_no_passing_candidate"
            or not isinstance(selection, dict)
            or selection.get("accepted") is not False
            or selection.get("classification") != "rejected_no_passing_candidate"
            or selection.get("finalist") is not None
            or selection.get("candidate_audits") != expected_selection_audits
            or selection.get("tie_break_evidence") != []
            or round2.get("candidate_audits") != recomputed_candidate_audits
        ):
            raise ValueError("screening summary names a finalist but no raw record passes")
        convergence_summary = stages["convergence"][1].get("summary")
        sensitivity_summary = stages["sensitivity"][1].get("summary")
        screening_reason = "completed Round 2 has no passing candidate"
        if (
            not isinstance(convergence_summary, dict)
            or convergence_summary.get("classification") != "not_run_screen_rejected"
            or convergence_summary.get("records") != []
            or convergence_summary.get("solver_invocation_count", 0) != 0
            or convergence_summary.get("failures") != [screening_reason]
            or not isinstance(sensitivity_summary, dict)
            or sensitivity_summary.get("classification") != "not_run_parent_rejected"
            or sensitivity_summary.get("records") != []
            or sensitivity_summary.get("solver_invocation_count", 0) != 0
            or sensitivity_summary.get("parent_failures") != [screening_reason]
        ):
            raise ValueError("completed Round 2 rejection zero-call descendants are invalid")
        _no_orphan_campaign_artifacts(result_root, stages, result_inventory)
        return {
            "schema_version": 1, "case_id": CASE_ID,
            "authoritative_result_root": str(result_root),
            "requested_ancestor": REQUESTED_ANCESTOR,
            "producer_source_identity": source, "solver_versions": solver_versions,
            "stage_commands": {name: dict(wrapper.get("execution", {})).get("argv") for name, (_, wrapper) in stages.items()},
            "classification": "rejected_screening", "qualified": False,
            "rejection_reasons": [screening_reason],
            "selected_factors": None, "selected_candidate_fingerprint": None,
            "preflight": preflight,
            "screening": {"classification": "rejected_no_passing_candidate", "round_count": 2, "round1_solver_invocations": 15, "round2_solver_invocations": invocations, "round1_record_count": 15, "round2_record_count": len(round2_records)},
            "convergence": {"classification": "not_run_screen_rejected", "solver_invocation_count": 0, "records": {}, "r14_to_r18_forward_transmission_drift": None},
            "sensitivity": {"classification": "not_run_parent_rejected", "solver_invocation_count": 0, "records": [], "parent_failures": [screening_reason]},
            "left_port_modal_diagnostics_complete": False,
            "verified_stage_file_count": len(verified_stage_files),
            "verified_bundle_file_count": len(verified_bundle_files),
            "verified_raw_bundle_count": len(result_inventory),
            "result_inventory": result_inventory,
            "plot_inventory": _plot_inventory(result_inventory),
            "attempt_inventory": _attempt_inventory(result_root),
            "wp09_recommendation": "Do not advance a WP-08D directional coupler to WP-09; retain this fixed-gate rejection and authorize a new study before changing geometry or gates.",
        }
    independently_selected = min(passing_round2_records, key=lambda item: _record_score(item[1], item[2]))[0]
    if finalist.get("candidate_fingerprint") != independently_selected.get("candidate_fingerprint") or _factor_key(finalist) != _factor_key(independently_selected):
        raise ValueError("finalist does not match independently recomputed ordering")
    finalist_fingerprint = finalist.get("candidate_fingerprint")
    if not isinstance(finalist_fingerprint, str):
        raise ValueError("finalist fingerprint is missing")
    tie_order = [
        "imbalance", "absolute_signed_residual", "minimum_right_purity_desc",
        "aggregate_purity_desc", "forward_transmission_desc", "transition_length",
        "coupling_length", "gap_desc",
    ]
    ordered = sorted(passing_round2_records, key=lambda item: _record_score(item[1], item[2]))
    expected_ties = [
        {
            "fingerprint": item[0]["candidate_fingerprint"],
            "score": list(_record_score(item[1], item[2])),
        }
        for item in ordered
    ]
    expected_selection_audits = [
        {
            "fingerprint": record["candidate_fingerprint"],
            "factors": record["factors"],
            "audit": record["candidate_audit"],
        }
        for record, audit, factors in all_round2_records
    ]
    claimed_ties = selection.get("tie_break_evidence") if isinstance(selection, dict) else None
    ties_match = (
        isinstance(claimed_ties, list)
        and len(claimed_ties) == len(expected_ties)
        and all(
            isinstance(claimed, dict)
            and claimed.get("fingerprint") == expected["fingerprint"]
            and isinstance(claimed.get("score"), list)
            and len(claimed["score"]) == len(expected["score"])
            and all(
                _close(_finite(left, "tie-break score"), float(right))
                for left, right in zip(claimed["score"], expected["score"])
            )
            for claimed, expected in zip(claimed_ties, expected_ties)
        )
    )
    if (
        round2.get("candidate_audits") != recomputed_candidate_audits
        or round2.get("classification") != "screening_candidate_selected"
        or not isinstance(selection, dict)
        or selection.get("accepted") is not True
        or selection.get("classification") != "screening_candidate_selected"
        or selection.get("finalist") != finalist
        or selection.get("tie_break_order") != tie_order
        or not ties_match
        or selection.get("candidate_audits") != expected_selection_audits
    ):
        raise ValueError("Round 2 finalist selection does not match recomputed candidate audits")
    selected_input = _read_json(
        Path(str(independently_selected["result_path"])) / "input.json",
        "selected R2 canonical input",
    )

    convergence_summary = stages["convergence"][1].get("summary")
    if not isinstance(convergence_summary, dict) or convergence_summary.get("screening_finalist_fingerprint") != finalist_fingerprint:
        raise ValueError("convergence parent does not match the screening finalist")
    convergence_records = convergence_summary.get("records")
    if not isinstance(convergence_records, list) or sorted(record.get("resolution") for record in convergence_records if isinstance(record, dict)) != list(OFFICIAL_RESOLUTIONS) or len(convergence_records) != 3:
        raise ValueError("official convergence requires the exact R10/R14/R18 grids")
    if [record.get("resolution") for record in convergence_records if isinstance(record, dict)] != list(OFFICIAL_RESOLUTIONS):
        raise ValueError("official convergence records must be ordered R10/R14/R18")
    _convergence_lineage_audit(
        result_root,
        convergence_records,
        source,
        convergence_summary.get("convergence_identity"),
        selected_input,
    )
    convergence_audits = {}
    solver_versions: dict[str, object] = {}
    for record in convergence_records:
        if not isinstance(record, dict) or record.get("candidate_fingerprint") != finalist_fingerprint or _factor_key(record) != _factor_key(finalist):
            raise ValueError("convergence record parent identity mismatch")
        raw_result, audit, verified = _bundle_record(result_root, record, source)
        if isinstance(raw_result.get("solver_versions"), dict):
            if solver_versions and solver_versions != raw_result["solver_versions"]:
                raise ValueError("solver versions differ across official convergence")
            solver_versions = dict(raw_result["solver_versions"])
        verified_bundle_files.extend(verified)
        convergence_audits[int(record["resolution"])] = audit
        result_inventory.append(_inventory_row("convergence", record, audit))
    drift = abs(float(convergence_audits[18]["forward_transmission"]) - float(convergence_audits[14]["forward_transmission"]))
    convergence_failures = []
    for resolution in OFFICIAL_RESOLUTIONS:
        convergence_failures.extend(f"R{resolution}: {failure}" for failure in convergence_audits[resolution]["failures"])
    if drift > POWER_TOLERANCE:
        convergence_failures.append("R14-to-R18 forward-transmission drift exceeds 0.02")
    convergence_passed = not convergence_failures
    expected_convergence_classification = "accepted" if convergence_passed else "rejected_convergence"
    declared_classification = convergence_summary.get("classification")
    if convergence_passed and declared_classification not in {"accepted", "completed"}:
        raise ValueError("convergence classification does not match recomputed gates")
    if not convergence_passed and declared_classification != expected_convergence_classification:
        raise ValueError("convergence classification does not match recomputed gates")
    if (
        convergence_summary.get("failures") != convergence_failures
        or convergence_summary.get("eligible_for_sensitivity", convergence_passed) is not convergence_passed
        or not _close(
            _finite(
                convergence_summary.get("r14_to_r18_transmission_drift"),
                "declared convergence drift",
            ),
            drift,
        )
    ):
        raise ValueError("convergence summary does not match recomputed raw gates")

    sensitivity_summary = stages["sensitivity"][1].get("summary")
    if not isinstance(sensitivity_summary, dict) or not isinstance(sensitivity_summary.get("records"), list):
        raise ValueError("sensitivity summary is missing")
    sensitivity_records = sensitivity_summary["records"]
    sensitivity_audits = []
    sensitivity_failures = []
    if not convergence_passed:
        if (
            sensitivity_records
            or sensitivity_summary.get("classification") != "not_run_parent_rejected"
            or (
                "solver_invocation_count" in sensitivity_summary
                and sensitivity_summary.get("solver_invocation_count") != 0
            )
        ):
            raise ValueError("sensitivity requires accepted convergence")
        parent_failures = sensitivity_summary.get("parent_failures")
        expected_parent_failures = []
        for failure in convergence_failures:
            normalized_failure = re.sub(r"^R(?:10|14|18): ", "", failure)
            if normalized_failure not in expected_parent_failures:
                expected_parent_failures.append(normalized_failure)
        if parent_failures != expected_parent_failures:
            raise ValueError("sensitivity parent failures do not exactly match recomputed convergence")
    else:
        if len(sensitivity_records) != 6:
            raise ValueError("accepted convergence requires exact six sensitivity variants")
        parent_input = _read_json(
            Path(str(convergence_records[-1]["result_path"])) / "input.json",
            "R18 sensitivity parent input",
        )
        expected_parent_fingerprint = _canonical_sha256({"case": parent_input, "source_identity": dict(source)})
        convergence_identity = convergence_summary.get("convergence_identity")
        if not isinstance(convergence_identity, dict) or not isinstance(convergence_identity.get("runs"), list):
            raise ValueError("sensitivity R18 convergence ancestry is missing")
        expected_r18_run = convergence_identity["runs"][-1].get("run_fingerprint")
        if (
            sensitivity_summary.get("physical_parent_fingerprint") != expected_parent_fingerprint
            or sensitivity_summary.get("r18_parent_run_fingerprint") != expected_r18_run
        ):
            raise ValueError("sensitivity summary does not bind the exact R18 parent")
        declared = set()
        parent_vector = _sensitivity_vector(convergence_audits[18])
        for outer in sensitivity_records:
            if not isinstance(outer, dict):
                raise ValueError("sensitivity record is invalid")
            record = _sensitivity_lineage_audit(
                outer, parent_input, source, finalist_fingerprint
            )
            declared.add(str(outer.get("condition")))
            _, audit, verified = _bundle_record(result_root, record, source)
            verified_bundle_files.extend(verified)
            deltas = {name: abs(value - parent_vector[name]) for name, value in _sensitivity_vector(audit).items()}
            condition = str(record.get("condition"))
            comparison = outer.get("comparison")
            declared_deltas = comparison.get("deltas") if isinstance(comparison, dict) else None
            if (
                not isinstance(declared_deltas, dict)
                or set(declared_deltas) != set(deltas)
                or any(
                    not _close(_finite(declared_deltas[name], f"declared sensitivity delta {name}"), value)
                    for name, value in deltas.items()
                )
            ):
                raise ValueError("sensitivity comparison deltas do not match raw values")
            item_failures = [
                f"sensitivity delta {name} exceeds 0.02"
                for name, value in deltas.items()
                if value > POWER_TOLERANCE
            ]
            item_failures.extend(str(failure) for failure in audit["failures"])
            if (
                not isinstance(comparison, dict)
                or comparison.get("failures") != item_failures
                or comparison.get("accepted") is not (not item_failures)
            ):
                raise ValueError("sensitivity comparison decision does not match raw values")
            sensitivity_failures.extend(
                f"{condition}: {failure}" for failure in item_failures
            )
            lineage = outer["lineage"]
            assert isinstance(lineage, dict)
            sensitivity_audits.append({"condition": condition, "factor": outer.get("factor"), "parent_value": lineage.get("parent_value"), "variant_value": lineage.get("variant_value"), "deltas": deltas, "raw_metrics": audit})
            result_inventory.append(_inventory_row("sensitivity", record, audit))
        if declared != set(SENSITIVITY_CONDITIONS):
            raise ValueError("sensitivity records do not match exact six sensitivity variants")
        expected_sensitivity_classification = (
            "qualified" if not sensitivity_failures else "rejected_sensitivity"
        )
        if (
            sensitivity_summary.get("classification") != expected_sensitivity_classification
            or sensitivity_summary.get("solver_invocation_count") != 6
            or sensitivity_summary.get("failures") != sensitivity_failures
            or sensitivity_summary.get("parent_failures") != []
        ):
            raise ValueError("sensitivity summary does not match recomputed variants")

    qualified = convergence_passed and not sensitivity_failures
    classification = "qualified" if qualified else ("rejected_sensitivity" if convergence_passed else "rejected_convergence")
    rejection_reasons = [] if qualified else (sensitivity_failures if convergence_passed else convergence_failures)
    left_complete = all(
        isinstance(_read_json(Path(str(record["result_path"])) / "result.json", "raw result").get("metrics", {}).get("left_port_modal_diagnostics"), dict)
        and all(not dict(value).get("invalidity_reasons") for value in _read_json(Path(str(record["result_path"])) / "result.json", "raw result")["metrics"]["left_port_modal_diagnostics"].values())
        for record in convergence_records
    )
    _no_orphan_campaign_artifacts(result_root, stages, result_inventory)
    attempts = _attempt_inventory(result_root)
    return {
        "schema_version": 1,
        "case_id": CASE_ID,
        "authoritative_result_root": str(result_root),
        "requested_ancestor": REQUESTED_ANCESTOR,
        "producer_source_identity": source,
        "solver_versions": solver_versions,
        "stage_commands": {
            name: dict(wrapper.get("execution", {})).get("argv")
            for name, (_, wrapper) in stages.items()
        },
        "classification": classification,
        "qualified": qualified,
        "rejection_reasons": rejection_reasons,
        "selected_factors": dict(finalist["factors"]),
        "selected_candidate_fingerprint": finalist_fingerprint,
        "preflight": preflight,
        "screening": {"classification": "screening_candidate_selected", "round_count": 2, "round1_solver_invocations": 15, "round2_solver_invocations": invocations, "round1_record_count": len(round1_records), "round2_record_count": len(round2_records)},
        "convergence": {"classification": "accepted" if convergence_passed else "rejected_convergence", "records": {f"R{resolution}": convergence_audits[resolution] for resolution in OFFICIAL_RESOLUTIONS}, "r14_to_r18_forward_transmission_drift": drift},
        "sensitivity": {"classification": "accepted" if qualified else ("rejected_sensitivity" if convergence_passed else "not_run_parent_rejected"), "solver_invocation_count": len(sensitivity_records), "records": sensitivity_audits, "parent_failures": sensitivity_summary.get("parent_failures", [])},
        "left_port_modal_diagnostics_complete": left_complete,
        "verified_stage_file_count": len(verified_stage_files),
        "verified_bundle_file_count": len(verified_bundle_files),
        "verified_raw_bundle_count": len(result_inventory),
        "result_inventory": result_inventory,
        "plot_inventory": _plot_inventory(result_inventory),
        "attempt_inventory": attempts,
        "wp09_recommendation": ("Advance this qualified coupler to separately scoped WP-09 3D validation." if qualified else "Do not advance a WP-08D directional coupler to WP-09; retain this fixed-gate rejection and authorize a new study before changing geometry or gates."),
    }


def _sensitivity_vector(audit: Mapping[str, object]) -> dict[str, float]:
    normalized = audit["normalized_physical_port_fluxes"]
    modal = audit["right_modal"]
    assert isinstance(normalized, dict) and isinstance(modal, dict)
    right_total = float(normalized["bar_right"]) + float(normalized["cross_right"])
    return {
        "forward_transmission": float(audit["forward_transmission"]),
        "total_outgoing_power": float(audit["total_outgoing_power"]),
        "signed_residual": float(audit["signed_residual"]),
        "active_reflection": float(normalized["active_left"]),
        "passive_left_return": float(normalized["passive_left"]),
        "bar_right_normalized_power": float(normalized["bar_right"]),
        "cross_right_normalized_power": float(normalized["cross_right"]),
        "bar_right_split_fraction": float(normalized["bar_right"]) / right_total,
        "cross_right_split_fraction": float(normalized["cross_right"]) / right_total,
        "imbalance": float(audit["imbalance"]),
        "bar_right_purity": float(modal["bar_right"]["purity"]),
        "cross_right_purity": float(modal["cross_right"]["purity"]),
        "aggregate_purity": float(audit["aggregate_purity"]),
        "bar_right_modal_coverage_fraction": float(modal["bar_right"]["coverage_fraction"]),
        "cross_right_modal_coverage_fraction": float(modal["cross_right"]["coverage_fraction"]),
    }


def _inventory_row(stage: str, record: Mapping[str, object], audit: Mapping[str, object]) -> dict[str, object]:
    return {"stage": stage, "condition": record.get("condition"), "resolution": record.get("resolution"), "factors": record.get("factors"), "candidate_fingerprint": record.get("candidate_fingerprint"), "result_fingerprint": record.get("result_fingerprint"), "result_path": record.get("result_path"), "forward_transmission": audit["forward_transmission"], "total_outgoing_power": audit["total_outgoing_power"], "signed_residual": audit["signed_residual"], "imbalance": audit["imbalance"], "bar_right_purity": audit["right_modal"]["bar_right"]["purity"], "cross_right_purity": audit["right_modal"]["cross_right"]["purity"], "aggregate_purity": audit["aggregate_purity"], "gate_failures": audit["failures"]}


def _plot_inventory(rows: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    inventory = []
    for row in rows:
        root = Path(str(row["result_path"]))
        for name in ("field_ez_magnitude.png", "permittivity.png"):
            path = root / name
            if path.is_file() and not path.is_symlink():
                inventory.append({"stage": row["stage"], "condition": row["condition"], "kind": name.removesuffix(".png"), "path": str(path), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return inventory


def _write_csv(path: Path, rows: Iterable[Mapping[str, object]], fields: Sequence[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            normalized = {key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value for key, value in row.items()}
            writer.writerow(normalized)


def write_outputs(report: Mapping[str, object], output: Path, markdown_path: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "qualification-evidence.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    result_fields = ("stage", "condition", "resolution", "factors", "candidate_fingerprint", "result_fingerprint", "forward_transmission", "total_outgoing_power", "signed_residual", "imbalance", "bar_right_purity", "cross_right_purity", "aggregate_purity", "gate_failures", "result_path")
    plot_fields = ("stage", "condition", "kind", "bytes", "sha256", "path")
    _write_csv(output / "result-inventory.csv", report["result_inventory"], result_fields)
    _write_csv(output / "plot-inventory.csv", report["plot_inventory"], plot_fields)
    convergence = report["convergence"]
    lines = [
        "# WP-08D directional-coupler qualification",
        "",
        f"Final classification: `{report['classification']}`. Qualified: `{str(report['qualified']).lower()}`.",
        "",
        f"The only authoritative decision root is `{report['authoritative_result_root']}`. All sibling attempts listed below are preserved but non-authoritative and were never selected.",
        "",
        "## Decision",
        "",
    ]
    if report["qualified"]:
        lines.append("Every fixed screen, convergence, drift, and six-variant sensitivity gate passed on raw unrounded values.")
    else:
        lines.extend(("The candidate is rejected. The independently recomputed reasons are:", "", *(f"- {reason}" for reason in report["rejection_reasons"])))
    lines.extend(("", "## Selected candidate", "", f"Fingerprint: `{report['selected_candidate_fingerprint']}`. Factors: `{json.dumps(report['selected_factors'], sort_keys=True)}`.", "", "## Official convergence (raw values)", "", "| Grid | Incident | Active-left | Passive-left | Bar-right | Cross-right | Forward T | Total outgoing | Signed residual | Imbalance | Overshoot | Bar purity | Cross purity | Aggregate purity | Bar coverage | Cross coverage | Field decay |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"))
    for label, item in convergence["records"].items():
        flux = item["physical_port_fluxes"]
        modal = item["right_modal"]
        lines.append(f"| {label} | {item['incident_flux_power']} | {flux['active_left']} | {flux['passive_left']} | {flux['bar_right']} | {flux['cross_right']} | {item['forward_transmission']} | {item['total_outgoing_power']} | {item['signed_residual']} | {item['imbalance']} | {item['overshoot']} | {modal['bar_right']['purity']} | {modal['cross_right']['purity']} | {item['aggregate_purity']} | {modal['bar_right']['coverage_fraction']} | {modal['cross_right']['coverage_fraction']} | {item['field_decay_ratio']} |")
    sensitivity = report["sensitivity"]
    sensitivity_text = (
        "The zero-call skip is valid because an earlier parent gate failed; no sensitivity delta is claimed or selected."
        if sensitivity["classification"] == "not_run_parent_rejected"
        else "All six declared OFAT records were recomputed from raw values."
        if sensitivity["classification"] == "accepted"
        else "The six declared OFAT records ran, and at least one independently recomputed raw delta or physical gate failed."
    )
    lines.extend(("", f"Raw R14-to-R18 forward-transmission drift: `{convergence['r14_to_r18_forward_transmission_drift']}` (limit `0.02`). Values exactly equal to a limit pass; no value above is rounded or clipped before classification.", "", "## Sensitivity", "", f"Classification: `{sensitivity['classification']}`; physical calls/records: `{sensitivity['solver_invocation_count']}`. {sensitivity_text}", "", "## Source, environment, and exact commands", "", f"Producer commit: `{report['producer_source_identity']['git_commit']}` (clean, descended from `{report['requested_ancestor']}`).", f"Solver-source digest: `{report['producer_source_identity']['solver_source_digest']}`.", f"Solver versions: `{json.dumps(report['solver_versions'], sort_keys=True)}`.", f"Focused-test environment: `{json.dumps(report['preflight']['focused_test_environment'], sort_keys=True)}`.", f"Focused-test argv: `{json.dumps(report['preflight']['focused_test_argv'])}`.", "", "Stage producer argv:"))
    for stage, command in report["stage_commands"].items():
        lines.append(f"- `{stage}`: `{json.dumps(command)}`")
    lines.extend(("", f"Verified `{report['verified_stage_file_count']}` stage files, `{report['verified_bundle_file_count']}` raw bundle files, and `{report['verified_raw_bundle_count']}` raw bundles. Every declared source file was also hashed from producer commit history.", "", "## Permanent evidence lineage", "", "| Path | Status | Reason |", "|---|---|---|"))
    for attempt in report["attempt_inventory"]:
        lines.append(f"| `{attempt['path']}` | {attempt['status']} | {attempt['reason']} |")
    lines.extend(("", "Exact selected result and plot paths are in `docs/qualification/wp08d/result-inventory.csv` and `docs/qualification/wp08d/plot-inventory.csv`. The machine-readable decision is `docs/qualification/wp08d/qualification-evidence.json`.", "", "## Recommendation", "", str(report["wp09_recommendation"]), ""))
    markdown_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_root", nargs="?", type=Path, default=DEFAULT_RESULT_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    arguments = parser.parse_args(argv)
    report = assemble_wp08d(arguments.result_root)
    write_outputs(report, arguments.output, arguments.report)
    print(json.dumps({"classification": report["classification"], "qualified": report["qualified"], "rejection_reasons": report["rejection_reasons"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
