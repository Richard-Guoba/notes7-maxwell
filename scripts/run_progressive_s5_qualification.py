#!/usr/bin/env python3
"""Freeze the S5 numerical-qualification candidates and their reuse evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import sys
import time
from copy import deepcopy
from typing import Any, Callable, Mapping, NamedTuple


RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
S2_ROOT = RESULTS_ROOT / "progressive-s2-single-waveguide"
S3_ROOT = RESULTS_ROOT / "progressive-s3-two-waveguide"
S4_ROOT = RESULTS_ROOT / "progressive-s4-parameter-laws"
S2_SUMMARY = S2_ROOT / "summary.json"
S2_MANIFEST = S2_ROOT / "campaign-manifest.json"
S3_SUMMARY = S3_ROOT / "summary.json"
S3_MANIFEST = S3_ROOT / "campaign-manifest.json"
S3_SCREENING = S3_ROOT / "screening-s-matrices.json"
S4_SUMMARY = S4_ROOT / "summary.json"
S4_MANIFEST = S4_ROOT / "campaign-manifest.json"
S4_SELECTION = S4_ROOT / "stage-entry-selection.json"
DEFAULT_OUTPUT = RESULTS_ROOT / "progressive-s5-qualification"

STUDY_ID = "progressive-s5-qualification"
HARD_INVOCATION_LIMIT = 24
MAXIMUM_THIRD_GRID_CHECKS = 2
MAXIMUM_IDENTICAL_RETRIES = 2
STABLE_SOURCE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
EXPECTED_INTERPRETER = "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python"
PORT_ORDER = ["a_in", "b_in", "a_out", "b_out"]
S2_OFAT_CONDITIONS = (
    "pml-low", "pml-high", "padding-low", "padding-high", "monitor-minus",
    "monitor-plus", "decay-strict", "sampling-129", "sampling-513",
)
S3_OFAT_CONDITIONS = (
    "pml-low", "pml-high", "padding-low", "padding-high", "monitor-near",
    "monitor-far", "decay-strict", "sampling-193", "sampling-769",
)
GRID_LIMITS = {
    "total_transmission": 0.02,
    "reflectance": 0.02,
    "mode_purity": 0.02,
    "power_balance_residual": 0.02,
    "insertion_loss_db": 0.05,
    "corrected_phase_rad": 0.05,
    "split_fraction": 0.02,
    "normalized_imbalance": 0.02,
}
PHYSICAL_LIMITS = {
    "power_balance_residual_max": 0.02,
    "mode_purity_min": 0.95,
    "field_decay_ratio_max": 0.001,
    "maximum_singular_value": 1.02,
    "power_reciprocity_difference": 0.02,
    "complex_reciprocity_difference": 0.02,
}
PREREGISTERED_GATE_THRESHOLDS = {
    "power_balance_residual_max": 0.02,
    "desired_mode_purity_min": 0.95,
    "no_raw_power_overshoot_max": 0.0,
    "field_decay_ratio_max": 0.001,
    "non_phase_grid_drift_max": 0.02,
    "insertion_loss_grid_drift_max_db": 0.05,
    "insertion_loss_ofat_change_max_db": 0.02,
    "corrected_phase_drift_max_rad": 0.05,
    "cross_grid_field_overlap_min": 0.98,
    "geometry_non_phase_change_max": 0.01,
    "geometry_insertion_loss_change_max_db": 0.01,
    "geometry_corrected_phase_change_max_rad": 0.05,
    "sampling_non_phase_change_max": 0.01,
    "sampling_insertion_loss_change_max_db": 0.01,
    "sampling_field_overlap_min": 0.99,
    "maximum_singular_value_max": 1.02,
    "power_reciprocity_difference_max": 0.02,
    "complex_reciprocity_difference_max": 0.02,
}
REPORTING_SCOPE = {
    "taper": "intended-input qualification plus R22 mapped reverse diagnostic",
    "coupler_intended_input": "a_in numerical qualification with complete OFAT evidence",
    "matrix": "physical-port band-1 common-gauge S matrix",
    "matrix_exclusion": "not all-column numerical qualification",
    "operator_exclusion": "not full scattering-operator unitarity",
    "omitted_family": "s3-1x2",
}
REQUIRED_PREREGISTRATION_FIELDS = (
    "initial_tasks",
    "adaptive_task_policy",
    "physical_port_order",
    "gate_thresholds",
    "reporting_scope",
    "environment_identity",
    "analysis_source_identity",
)


class QualificationTask(NamedTuple):
    family_id: str
    case_id: str
    condition: str
    active_input: str
    resolution: int
    record: dict[str, Any]
    purpose: str


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def _input_record_sha256(record: Mapping[str, Any]) -> str:
    return _canonical_sha256(record)


def _task_record_sha256(task: QualificationTask) -> str:
    return _canonical_sha256({
        "family_id": task.family_id,
        "case_id": task.case_id,
        "condition": task.condition,
        "active_input": task.active_input,
        "resolution": task.resolution,
        "purpose": task.purpose,
        "record": task.record,
    })


def _current_environment_identity() -> dict[str, Any]:
    return {
        "interpreter": EXPECTED_INTERPRETER,
        "implementation": sys.implementation.name,
        "python_version": ".".join(str(value) for value in sys.version_info[:3]),
    }


def _current_analysis_source_identity() -> dict[str, Any]:
    source = Path(__file__).resolve()
    return {
        "path": "scripts/run_progressive_s5_qualification.py",
        "sha256": sha256_file(source),
    }


def _finite_number(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _wrapped_phase_difference(left: float, right: float) -> float:
    return (right - left + math.pi) % (2.0 * math.pi) - math.pi


def _s_parameters(row: Mapping[str, Any]) -> Mapping[str, Any]:
    parameters = row.get("physical_port_band1_s_parameters", row.get("s_parameters", {}))
    return parameters if isinstance(parameters, Mapping) else {}


def _s_parameter(
    row: Mapping[str, Any], *, output: str, source: str
) -> complex | None:
    value = _s_parameters(row).get(f"{output}:1,{source}:1")
    if not isinstance(value, Mapping):
        return None
    real, imaginary = _finite_number(value.get("real")), _finite_number(value.get("imag"))
    if real is None or imaginary is None:
        return None
    return complex(real, imaginary)


def _measurement_and_physical_reasons(row: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Fail closed unless the normalized row retains S3's measurement evidence."""
    measurement: list[str] = []
    physical: list[str] = []
    if row.get("measurement_valid") is not True:
        measurement.append("row is not measurement-valid")
    for name in (
        "total_transmission",
        "reflectance",
        "power_balance_residual",
        "power_overshoot",
        "mode_purity",
        "insertion_loss_db",
        "field_decay_ratio",
    ):
        if _finite_number(row.get(name)) is None:
            measurement.append(f"{name} is non-finite or missing")
    if _finite_number(row.get("power_overshoot")) not in (None, 0.0):
        measurement.append("raw transmission overshoot is present")
    decay = _finite_number(row.get("field_decay_ratio"))
    if decay is not None and decay > PHYSICAL_LIMITS["field_decay_ratio_max"]:
        measurement.append("field decay ratio exceeds 0.001")
    for name, reason in (
        ("mode_purity_usable", "corrected mode purity is unusable"),
        ("nonnegative_reflection_accepted", "reflection sign audit failed"),
        ("nonnegative_output_fluxes_accepted", "output flux sign audit failed"),
        ("modal_search_complete", "modal search is incomplete"),
        ("modal_coverage_consistent", "modal coverage is inconsistent"),
    ):
        if row.get(name) is not True:
            measurement.append(reason)
    expected_ports = row.get("expected_physical_ports")
    if (
        not isinstance(expected_ports, (list, tuple, set))
        or isinstance(expected_ports, (str, bytes))
        or not expected_ports
        or any(not isinstance(port, str) or not port for port in expected_ports)
        or len(set(expected_ports)) != len(expected_ports)
    ):
        measurement.append("expected physical-port set is missing or malformed")
        expected_port_set: set[str] = set()
    else:
        expected_port_set = set(expected_ports)
    ledgers = row.get("port_modal_ledgers")
    if not isinstance(ledgers, Mapping):
        measurement.append("port band 1-4 ledgers are missing")
    elif expected_port_set and set(ledgers) != expected_port_set:
        measurement.append("port modal ledgers do not exactly cover expected physical ports")
    elif expected_port_set:
        for name in sorted(expected_port_set):
            ledger = ledgers.get(name)
            if not isinstance(ledger, Mapping):
                measurement.append(f"{name}: malformed modal ledger")
                continue
            configured_bands = ledger.get("configured_bands")
            configured_valid = False
            if isinstance(configured_bands, (list, tuple, set)) and not isinstance(configured_bands, (str, bytes)):
                try:
                    configured_valid = (
                        len(configured_bands) == 4
                        and all(isinstance(band, int) and not isinstance(band, bool) for band in configured_bands)
                        and set(configured_bands) == {1, 2, 3, 4}
                    )
                except TypeError:
                    configured_valid = False
            if not configured_valid:
                measurement.append(f"{name}: configured band ledger is incomplete")
            records = ledger.get("band_records")
            by_band: dict[int, Mapping[str, Any]] = {}
            if isinstance(records, list):
                for record in records:
                    band = record.get("band_index") if isinstance(record, Mapping) else None
                    if (
                        not isinstance(band, int)
                        or isinstance(band, bool)
                        or band not in {1, 2, 3, 4}
                        or band in by_band
                        or not isinstance(record, Mapping)
                    ):
                        by_band = {}
                        break
                    by_band[band] = record
            if set(by_band) != {1, 2, 3, 4}:
                measurement.append(f"{name}: band 1-4 ledger is incomplete")
                continue
            if ledger.get("search_complete") is not True:
                measurement.append(f"{name}: modal search is incomplete")
            if ledger.get("coverage_consistent") is not True:
                measurement.append(f"{name}: modal coverage is inconsistent")
            for record in by_band.values():
                incoming = record.get("incoming_direction_index")
                outgoing = record.get("outgoing_direction_index")
                direction_valid = (
                    isinstance(incoming, int)
                    and not isinstance(incoming, bool)
                    and isinstance(outgoing, int)
                    and not isinstance(outgoing, bool)
                    and incoming >= 0
                    and outgoing >= 0
                    and incoming != outgoing
                )
                if record.get("classification") not in {"propagating", "evanescent"} or not direction_valid:
                    measurement.append(f"{name}: propagation-direction audit failed")
                    break
                power = _finite_number(record.get("forward_power"))
                if power is None or power < 0.0:
                    measurement.append(f"{name}: modal forward power is invalid")
                    break
    residual = _finite_number(row.get("power_balance_residual"))
    purity = _finite_number(row.get("mode_purity"))
    if residual is not None and residual > PHYSICAL_LIMITS["power_balance_residual_max"]:
        physical.append("power residual exceeds 0.02")
    if purity is not None and purity < PHYSICAL_LIMITS["mode_purity_min"]:
        physical.append("corrected desired-mode purity is below 0.95")
    return measurement, physical


def _grid_metric_reasons(
    low: Mapping[str, Any], high: Mapping[str, Any], *, splitter_metrics: bool
) -> tuple[list[str], list[str], float]:
    """Compare every frozen grid observable without bypassing missing evidence."""
    measurement: list[str] = []
    convergence: list[str] = []
    metric_labels = {
        "total_transmission": "transmission",
        "reflectance": "reflectance",
        "mode_purity": "mode purity",
        "power_balance_residual": "power balance residual",
        "insertion_loss_db": "insertion loss",
    }
    for name, label in metric_labels.items():
        low_value, high_value = _finite_number(low.get(name)), _finite_number(high.get(name))
        if low_value is None or high_value is None:
            measurement.append(f"{name} is non-finite or missing")
        elif abs(high_value - low_value) > GRID_LIMITS[name]:
            convergence.append(f"{label} drift exceeds {GRID_LIMITS[name]}")
    low_phase = _finite_number(low.get("corrected_phase_rad"))
    high_phase = _finite_number(high.get("corrected_phase_rad"))
    phase_drift = math.inf
    if low_phase is None or high_phase is None:
        measurement.append("corrected_phase_rad is non-finite or missing")
    else:
        phase_drift = abs(_wrapped_phase_difference(low_phase, high_phase))
        if phase_drift > GRID_LIMITS["corrected_phase_rad"]:
            convergence.append("corrected phase drift exceeds 0.05 rad")
    if splitter_metrics:
        low_splits = low.get("split_fractions")
        high_splits = high.get("split_fractions")
        if not isinstance(low_splits, Mapping) or not isinstance(high_splits, Mapping):
            measurement.append("split_fractions is missing")
        elif set(low_splits) != set(high_splits):
            convergence.append("split fraction channels differ")
        else:
            for channel in sorted(low_splits):
                left, right = _finite_number(low_splits[channel]), _finite_number(high_splits[channel])
                if left is None or right is None:
                    measurement.append(f"split fraction {channel} is non-finite or missing")
                elif abs(right - left) > GRID_LIMITS["split_fraction"]:
                    convergence.append("split fraction drift exceeds 0.02")
                    break
        low_imbalance = _finite_number(low.get("normalized_imbalance"))
        high_imbalance = _finite_number(high.get("normalized_imbalance"))
        if low_imbalance is None or high_imbalance is None:
            measurement.append("normalized_imbalance is non-finite or missing")
        elif abs(high_imbalance - low_imbalance) > GRID_LIMITS["normalized_imbalance"]:
            convergence.append("normalized imbalance drift exceeds 0.02")
    return measurement, convergence, phase_drift


def evaluate_s_column(low: Mapping[str, Any], high: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the frozen two-grid and physical gates to one S-matrix column."""
    low_measurement, low_physical = _measurement_and_physical_reasons(low)
    high_measurement, high_physical = _measurement_and_physical_reasons(high)
    grid_measurement, convergence_reasons, phase_drift = _grid_metric_reasons(
        low, high, splitter_metrics=True
    )
    measurement_reasons = low_measurement + high_measurement + grid_measurement
    physical_rejection_reasons = low_physical + high_physical
    signatures = (low.get("channel_signature"), high.get("channel_signature"))
    if not all(isinstance(signature, str) and signature for signature in signatures):
        measurement_reasons.append("channel signature is missing")
    elif signatures[0] != signatures[1]:
        convergence_reasons.append("channel signatures differ")
    overlaps = [_finite_number(row.get("field_overlap")) for row in (low, high)]
    field_overlap = min((value for value in overlaps if value is not None), default=math.nan)
    if any(value is None for value in overlaps):
        measurement_reasons.append("phase-aligned field overlap is missing")
    elif field_overlap < 0.98:
        convergence_reasons.append("field overlap below 0.98")

    if measurement_reasons:
        status = "measurement-invalid"
    elif convergence_reasons:
        status = "grid-sensitive"
    elif physical_rejection_reasons:
        status = "rejected-physics"
    else:
        status = "accepted"
    return {
        "status": status,
        "converged": not measurement_reasons and not convergence_reasons,
        "measurement_valid": not measurement_reasons,
        "corrected_phase_drift_rad": phase_drift,
        "field_overlap": field_overlap,
        "failure_reasons": measurement_reasons + convergence_reasons,
        "physical_rejection_reasons": physical_rejection_reasons,
    }


def assemble_grid_s_matrix(
    rows: list[Mapping[str, Any]], resolution: int
) -> dict[str, Any]:
    """Assemble one physical-port, band-1 S matrix in the S3 shared gauge."""
    columns: dict[str, dict[str, Mapping[str, Any]]] = {}
    for row in rows:
        if int(row.get("resolution", -1)) != resolution:
            continue
        source = str(row.get("active_input", ""))
        if source not in PORT_ORDER:
            continue
        if source in columns:
            raise ValueError(f"multiple S-matrix columns for {source} at R{resolution}")
        columns[source] = {"s_parameters": _s_parameters(row)}
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    matrix = s3.assemble_screening_s_matrix(PORT_ORDER, columns)
    diagnostics = s3.screening_s_diagnostics(matrix)
    return {
        "resolution": resolution,
        "port_order": list(PORT_ORDER),
        "matrix": matrix,
        "diagnostics": diagnostics,
        "scope": "physical-port band-1 common-gauge S matrix",
    }


def reciprocity_contributions(matrix_record: Mapping[str, Any]) -> dict[str, float]:
    """Return each complementary column's worst reciprocal-pair error."""
    port_order = [str(port) for port in matrix_record["port_order"]]
    matrix = matrix_record["matrix"]
    contributions: dict[str, float] = {}
    for source in ("b_in", "a_out", "b_out"):
        if source not in port_order:
            continue
        source_index = port_order.index(source)
        score = 0.0
        for output_index, _output in enumerate(port_order):
            if output_index == source_index:
                continue
            forward, reverse = matrix[output_index, source_index], matrix[source_index, output_index]
            power_error = abs(abs(forward) ** 2 - abs(reverse) ** 2)
            complex_error = abs(forward - reverse)
            score = max(score, float(power_error), float(complex_error))
        contributions[source] = score
    return contributions


def evaluate_reverse_taper(
    forward: Mapping[str, Any], reverse: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare the taper's mapped-port forward and reverse propagation observables."""
    measurement_reasons, forward_physical = _measurement_and_physical_reasons(forward)
    reverse_measurement, reverse_physical = _measurement_and_physical_reasons(reverse)
    measurement_reasons.extend(reverse_measurement)
    physical_rejection_reasons = forward_physical + reverse_physical
    grid_measurement, failure_reasons, _phase_drift = _grid_metric_reasons(
        forward, reverse, splitter_metrics=False
    )
    measurement_reasons.extend(grid_measurement)
    forward_input = forward.get("active_input")
    reverse_input = reverse.get("active_input")
    if forward.get("resolution") != 22 or reverse.get("resolution") != 22:
        measurement_reasons.append("reverse taper comparison requires exact R22 rows")
    if forward_input != "in" or reverse_input != "out":
        measurement_reasons.append("reverse taper rows must map in to out at the reciprocal ports")
    forward_amplitude = _s_parameter(forward, output="out", source="in")
    reverse_amplitude = _s_parameter(reverse, output="in", source="out")
    reciprocal_error = math.inf
    if forward_amplitude is None or reverse_amplitude is None:
        measurement_reasons.append("mapped-port reciprocal propagation coefficient is missing")
    else:
        reciprocal_error = abs(forward_amplitude - reverse_amplitude)
        power_reciprocity_difference = abs(
            abs(forward_amplitude) ** 2 - abs(reverse_amplitude) ** 2
        )
        if power_reciprocity_difference > PHYSICAL_LIMITS["power_reciprocity_difference"]:
            failure_reasons.append("mapped-port power reciprocity difference exceeds 0.02")
        if reciprocal_error > PHYSICAL_LIMITS["complex_reciprocity_difference"]:
            failure_reasons.append("mapped-port reciprocal propagation difference exceeds 0.02")
    diagnostic_overlap = _finite_number(reverse.get("internal_field_overlap", forward.get("internal_field_overlap")))
    if measurement_reasons:
        status = "measurement-invalid"
    elif failure_reasons:
        status = "grid-sensitive"
    elif physical_rejection_reasons:
        status = "rejected-physics"
    else:
        status = "accepted"
    return {
        "status": status,
        "passed": not measurement_reasons and not failure_reasons and not physical_rejection_reasons,
        "port_mapping": {"in": "out", "out": "in"},
        "reciprocal_propagation_error": reciprocal_error,
        "power_reciprocity_difference": (
            abs(abs(forward_amplitude) ** 2 - abs(reverse_amplitude) ** 2)
            if forward_amplitude is not None and reverse_amplitude is not None
            else math.inf
        ),
        "internal_field_overlap": diagnostic_overlap,
        "failure_reasons": measurement_reasons + failure_reasons,
        "physical_rejection_reasons": physical_rejection_reasons,
        "scope": "R22 mapped-port reciprocal single-waveguide propagation",
    }


def evaluate_qualification(
    *,
    taper_ofat_passed: bool,
    taper_reverse_passed: bool,
    coupler_ofat_passed: bool,
    coupler_columns_converged: bool,
    matrix_diagnostics_passed: bool,
    taper_reverse_status: str | None = None,
    candidate_terminal_statuses: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Emit deliberately narrow S5 numerical-qualification labels."""
    taper_passed = (
        taper_ofat_passed
        and taper_reverse_passed
        and taper_reverse_status != "measurement-invalid"
    )
    if taper_reverse_status == "measurement-invalid":
        taper_status = "measurement-invalid"
    elif not taper_ofat_passed:
        taper_status = "ofat-failed"
    elif not taper_reverse_passed:
        taper_status = "reverse-reciprocity-failed"
    else:
        taper_status = "numerically-qualified"
    intended_status = "numerically-qualified" if coupler_ofat_passed else "ofat-failed"
    if not coupler_ofat_passed:
        matrix_status = "ofat-failed"
    elif coupler_columns_converged and matrix_diagnostics_passed:
        matrix_status = "converged-physical-port-band-1-s-matrix"
    else:
        matrix_status = "not-qualified-physical-port-band-1-s-matrix"
    decisions = {
        "s2-single-waveguide": {
            "status": taper_status,
            "function_qualified": taper_passed,
            "numerically_qualified": taper_passed,
            "scope": "mapped-port forward/reverse single-channel transmission",
        },
        "s3-2x2": {
            "status": intended_status,
            "intended_input_status": intended_status,
            "matrix_status": matrix_status,
            "function_qualified": False,
            "all_column_numerically_qualified": False,
            "full_scattering_operator_unitary": False,
            "scope": "intended-input and physical-port band-1 numerical qualification only",
        },
    }
    terminal = candidate_terminal_statuses or {}
    taper_terminal = terminal.get("s2-single-waveguide")
    if taper_terminal in {"blocked-upstream-evidence", "failed"}:
        decisions["s2-single-waveguide"].update({
            "status": taper_terminal,
            "function_qualified": False,
            "numerically_qualified": False,
        })
    coupler_terminal = terminal.get("s3-2x2")
    if coupler_terminal == "blocked-upstream-evidence":
        decisions["s3-2x2"].update({
            "status": coupler_terminal,
            "intended_input_status": coupler_terminal,
            "matrix_status": coupler_terminal,
        })
    elif coupler_terminal == "failed":
        decisions["s3-2x2"].update({
            "status": "failed",
            "matrix_status": "failed",
        })
    return decisions


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _write_csv(path: Path, fieldnames: list[str], rows: list[Mapping[str, Any]]) -> None:
    """Atomically publish a UTF-8 CSV with an explicit, stable schema."""
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="raise")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in fieldnames})
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    os.replace(temporary, destination)


def _write_markdown(path: Path, content: str) -> None:
    """Atomically publish the terminal report rather than exposing a partial file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, destination)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _declared_bundle_members(manifest: Mapping[str, Any]) -> list[dict[str, str]]:
    return [
        {"path": str(item["path"]), "sha256": str(item["sha256"])}
        for item in sorted(manifest["files"], key=lambda item: str(item["path"]))
    ]


def _bundle_members_sha256(members: list[Mapping[str, str]]) -> str:
    return hashlib.sha256(
        json.dumps(members, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _row(summary: Mapping[str, Any], case_id: str, condition: str, resolution: int) -> Mapping[str, Any]:
    return next(
        row for row in summary["runs"]
        if row["case_id"] == case_id
        and row["condition"] == condition
        and int(row["resolution"]) == resolution
    )


def _file_entry(stage: str, role: str, path: Path) -> dict[str, Any]:
    return {
        "stage": stage,
        "role": role,
        "case_id": None,
        "condition": None,
        "resolution": None,
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
    }


def _bundle_entry(stage: str, role: str, row: Mapping[str, Any]) -> dict[str, Any]:
    path = Path(str(row["result_directory"])) / "manifest.json"
    manifest = read_json(path)
    members = _declared_bundle_members(manifest)
    return {
        "stage": stage,
        "role": role,
        "case_id": str(row["case_id"]),
        "condition": str(row["condition"]),
        "resolution": int(row["resolution"]),
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "expected_fingerprint": manifest["fingerprint"],
        "bundle_members": members,
        "bundle_members_sha256": _bundle_members_sha256(members),
    }


def validate_stage_entry_selection(stage_selection: Mapping[str, Any]) -> None:
    for family, expected_case_id in (
        ("s2-single-waveguide", "s2-symmetric-taper"),
        ("s3-2x2", "s3-varying-gap-coupler"),
    ):
        candidate = stage_selection["selected_families"][family]
        if candidate.get("case_id") != expected_case_id:
            raise RuntimeError(f"S4 {family} case ID differs from the frozen central candidate")
        for field in ("eligible", "geometry_representation_stable"):
            if candidate.get(field) is not True:
                raise RuntimeError(f"S4 {family} must have {field}=True")


def build_qualification_selection() -> dict[str, Any]:
    s2_summary = read_json(S2_SUMMARY)
    s3_summary = read_json(S3_SUMMARY)
    s3_screening = read_json(S3_SCREENING)
    s4_selection = read_json(S4_SELECTION)
    validate_stage_entry_selection(s4_selection)
    taper = s4_selection["selected_families"]["s2-single-waveguide"]
    coupler = s4_selection["selected_families"]["s3-2x2"]
    screening = s3_screening[coupler["case_id"]]
    if screening["port_order"] != PORT_ORDER:
        raise RuntimeError("S3 screening port order differs from the frozen S5 order")

    ledger = [
        _file_entry("S2", "summary", S2_SUMMARY),
        _file_entry("S2", "campaign-manifest", S2_MANIFEST),
        _file_entry("S3", "summary", S3_SUMMARY),
        _file_entry("S3", "campaign-manifest", S3_MANIFEST),
        _file_entry("S3", "screening-s-matrices", S3_SCREENING),
        _file_entry("S4", "summary", S4_SUMMARY),
        _file_entry("S4", "campaign-manifest", S4_MANIFEST),
        _file_entry("S4", "stage-entry-selection", S4_SELECTION),
    ]
    ledger.extend(
        _bundle_entry("S2", "taper-grid", _row(s2_summary, taper["case_id"], f"R{resolution}", resolution))
        for resolution in (18, 22)
    )
    ledger.extend(
        _bundle_entry("S3", "intended-grid", _row(s3_summary, coupler["case_id"], "grid", resolution))
        for resolution in (14, 18, 22)
    )
    ledger.extend(
        _bundle_entry("S3", "screening-column", _row(s3_summary, coupler["case_id"], condition, 22))
        for condition in ("source-b_in", "source-reflected-a_out", "source-reflected-b_out")
    )
    ledger.extend(
        _bundle_entry("S2", "ofat", _row(s2_summary, taper["case_id"], condition, 18))
        for condition in S2_OFAT_CONDITIONS
    )
    ledger.extend(
        _bundle_entry("S3", "ofat", _row(s3_summary, coupler["case_id"], condition, 22))
        for condition in S3_OFAT_CONDITIONS
    )
    selection: dict[str, Any] = {
        "schema_version": 2,
        "study_id": STUDY_ID,
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "candidates": {
            "s2-single-waveguide": {
                "case_id": taper["case_id"],
                "intended_input": "in",
                "function_target": "stable-single-channel-transmission",
            },
            "s3-2x2": {
                "case_id": coupler["case_id"],
                "intended_input": "a_in",
                "function_target": None,
            },
        },
        "omitted_families": {"s3-1x2": "no eligible object"},
        "planned_initial_solves": 4,
        "maximum_third_grid_checks": MAXIMUM_THIRD_GRID_CHECKS,
        "maximum_identical_retries": MAXIMUM_IDENTICAL_RETRIES,
        "hard_invocation_limit": HARD_INVOCATION_LIMIT,
        "reuse_ledger": ledger,
        "physical_port_order": list(PORT_ORDER),
        "gate_thresholds": dict(PREREGISTERED_GATE_THRESHOLDS),
        "reporting_scope": dict(REPORTING_SCOPE),
        "environment_identity": _current_environment_identity(),
        "analysis_source_identity": _current_analysis_source_identity(),
        "adaptive_task_policy": {
            "eligible_active_inputs": ["b_in", "a_out", "b_out"],
            "maximum_tasks": MAXIMUM_THIRD_GRID_CHECKS,
            "ranking_metric": "maximum per-column power/common-gauge complex reciprocity contribution",
            "ranking_order": "descending",
            "resolution": 14,
            "schedule_only_after_all_R18_R22_columns_accept": True,
            "tie_break_port_order": list(PORT_ORDER),
        },
    }
    tasks = [
        _qualification_task(
            "s2-single-waveguide", str(taper["case_id"]),
            "reverse-out", "out", 22, "reverse-direction qualification",
        ),
        *[
            _qualification_task(
                "s3-2x2", str(coupler["case_id"]), condition,
                active_input, 18, "reciprocity qualification",
            )
            for condition, active_input in (
                ("source-b_in", "b_in"),
                ("source-reflected-a_out", "a_out"),
                ("source-reflected-b_out", "b_out"),
            )
        ],
    ]
    selection["initial_tasks"] = [
        {
            "family_id": task.family_id,
            "case_id": task.case_id,
            "condition": task.condition,
            "active_input": task.active_input,
            "resolution": task.resolution,
            "purpose": task.purpose,
            "record": task.record,
            "input_record_sha256": _input_record_sha256(task.record),
            "canonical_task_sha256": _task_record_sha256(task),
        }
        for task in tasks
    ]
    return selection


def validate_qualification_selection(
    selection: Mapping[str, Any], *, allow_legacy: bool = False,
) -> dict[str, Any]:
    """Validate a complete preregistration or explicitly audit the frozen legacy form."""
    if not isinstance(selection, Mapping):
        raise RuntimeError("qualification preregistration is malformed")
    expected = build_qualification_selection()
    absent = [field for field in REQUIRED_PREREGISTRATION_FIELDS if field not in selection]
    if absent:
        if not allow_legacy or selection.get("schema_version") != 1:
            raise RuntimeError(
                "qualification preregistration is incomplete: " + ", ".join(absent)
            )
        legacy_keys = (
            set(expected) - set(REQUIRED_PREREGISTRATION_FIELDS) - {"schema_version"}
        )
        for key in sorted(legacy_keys):
            if selection.get(key) != expected.get(key):
                raise RuntimeError(
                    f"legacy qualification preregistration field differs: {key}"
                )
        return {
            "passed": True,
            "status": "legacy-incomplete",
            "legacy_fields_absent": absent,
            "selection_schema_version": 1,
        }
    if selection.get("schema_version") != 2:
        raise RuntimeError("qualification preregistration schema version differs")
    for key in REQUIRED_PREREGISTRATION_FIELDS:
        if selection.get(key) != expected.get(key):
            raise RuntimeError(f"qualification preregistration drift: {key}")
    for key in (
        "study_id", "stable_source_commit", "candidates", "omitted_families",
        "planned_initial_solves", "maximum_third_grid_checks",
        "maximum_identical_retries", "hard_invocation_limit", "reuse_ledger",
    ):
        if selection.get(key) != expected.get(key):
            raise RuntimeError(f"qualification preregistration drift: {key}")
    return {
        "passed": True,
        "status": "complete",
        "legacy_fields_absent": [],
        "selection_schema_version": 2,
    }


def verify_reuse_ledger(selection: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    errors_by_candidate: dict[str, list[str]] = {
        "s2-single-waveguide": [], "s3-2x2": [],
    }
    global_errors: list[str] = []

    def record_error(message: str, stage: str | None = None) -> None:
        errors.append(message)
        targets = (
            ("s2-single-waveguide",) if stage == "S2"
            else ("s3-2x2",) if stage == "S3"
            else tuple(errors_by_candidate) if stage == "S4"
            else ()
        )
        if targets:
            for candidate in targets:
                errors_by_candidate[candidate].append(message)
        else:
            global_errors.append(message)

    for entry in selection["reuse_ledger"]:
        stage = str(entry.get("stage", ""))
        path = Path(str(entry["path"]))
        if not path.is_file():
            record_error(f"missing reuse evidence: {path}", stage)
            continue
        if sha256_file(path) != entry["sha256"]:
            record_error(f"reuse evidence hash changed: {path}", stage)
        if "expected_fingerprint" in entry:
            try:
                fingerprint = read_json(path).get("fingerprint")
            except (OSError, ValueError, json.JSONDecodeError):
                fingerprint = None
            if fingerprint != entry["expected_fingerprint"]:
                record_error(f"bundle fingerprint changed: {path}", stage)
        if "bundle_members" in entry:
            members = entry["bundle_members"]
            if _bundle_members_sha256(members) != entry["bundle_members_sha256"]:
                record_error(f"frozen bundle member digest changed: {path}", stage)
            for member in members:
                member_path = path.parent / member["path"]
                if not member_path.is_file() or sha256_file(member_path) != member["sha256"]:
                    record_error(f"bundle member hash changed: {member_path}", stage)
    try:
        s2_manifest = read_json(S2_MANIFEST)
    except (OSError, ValueError, json.JSONDecodeError):
        s2_manifest = {}
        record_error("S2 campaign manifest is unavailable or malformed", "S2")
    try:
        s3_manifest = read_json(S3_MANIFEST)
    except (OSError, ValueError, json.JSONDecodeError):
        s3_manifest = {}
        record_error("S3 campaign manifest is unavailable or malformed", "S3")
    if s2_manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
        record_error("S2 stable source commit differs", "S2")
    if s3_manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
        record_error("S3 stable source commit differs", "S3")
    try:
        screening = read_json(S3_SCREENING)["s3-varying-gap-coupler"]
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        screening = {}
        record_error("S3 screening matrix evidence is unavailable or malformed", "S3")
    columns = ["b_in", "a_out", "b_out"]
    if screening.get("port_order") != PORT_ORDER:
        record_error("S3 screening port order differs", "S3")
    return {
        "passed": not errors,
        "errors": errors,
        "errors_by_candidate": errors_by_candidate,
        "global_errors": global_errors,
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "s2_taper_grid_resolutions": [18, 22],
        "s3_intended_grid_resolutions": [14, 18, 22],
        "s3_screening_columns": columns,
    }


def _candidate_evidence_statuses(
    *audits: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    statuses: dict[str, dict[str, Any]] = {
        candidate: {"status": "eligible", "failure_reasons": []}
        for candidate in ("s2-single-waveguide", "s3-2x2")
    }
    for audit in audits:
        global_errors = audit.get("global_errors", [])
        if isinstance(global_errors, list):
            for candidate in statuses:
                statuses[candidate]["failure_reasons"].extend(map(str, global_errors))
        by_candidate = audit.get("errors_by_candidate", {})
        if isinstance(by_candidate, Mapping):
            for candidate in statuses:
                failures = by_candidate.get(candidate, [])
                if isinstance(failures, list):
                    statuses[candidate]["failure_reasons"].extend(map(str, failures))
    for record in statuses.values():
        record["failure_reasons"] = list(dict.fromkeys(record["failure_reasons"]))
        if record["failure_reasons"]:
            record["status"] = "blocked-upstream-evidence"
    return statuses


def _eligible_tasks(
    tasks: list[QualificationTask],
    candidate_statuses: Mapping[str, Mapping[str, Any]],
) -> list[QualificationTask]:
    return [
        task for task in tasks
        if candidate_statuses.get(task.family_id, {}).get("status") == "eligible"
    ]


def freeze_selection(path: Path, selection: Mapping[str, Any]) -> None:
    normalized = json.loads(json.dumps(selection, sort_keys=True, allow_nan=False))
    if path.exists():
        if read_json(path) != normalized:
            raise RuntimeError("qualification selection is immutable")
        return
    write_json(path, normalized)


def _stage_module(script_name: str) -> Any:
    path = Path(__file__).with_name(script_name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load stage record builder: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _s2_reverse_record(case_id: str, resolution: int) -> dict[str, Any]:
    s2 = _stage_module("run_progressive_s2_single_waveguide.py")
    record = deepcopy(s2.build_baseline_records()[case_id])
    record["solver"]["resolution"] = resolution
    for port in record["ports"]:
        active = port["name"] == "out"
        port["kind"] = "input" if active else "output"
        port["direction"] = "toward_device" if active else "away_from_device"
        port["role"] = "active_input" if active else "forward_output"
    record["case_id"] = f"{case_id}--source-out"
    return record


def _s3_source_record(case_id: str, active_input: str, resolution: int) -> dict[str, Any]:
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    record = s3._source_column_record(
        s3.build_device_records()[case_id], active_input
    )
    record["solver"]["resolution"] = resolution
    return record


def _qualification_task(
    family_id: str,
    case_id: str,
    condition: str,
    active_input: str,
    resolution: int,
    purpose: str,
) -> QualificationTask:
    if family_id == "s2-single-waveguide":
        record = _s2_reverse_record(case_id, resolution)
    elif family_id == "s3-2x2":
        record = _s3_source_record(case_id, active_input, resolution)
    else:
        raise ValueError(f"unsupported qualification family: {family_id}")
    return QualificationTask(
        family_id, case_id, condition, active_input, resolution, record, purpose
    )


def build_initial_tasks(selection: Mapping[str, Any]) -> list[QualificationTask]:
    frozen = selection.get("initial_tasks")
    if isinstance(frozen, list):
        tasks: list[QualificationTask] = []
        if len(frozen) != 4:
            raise RuntimeError("qualification preregistration initial task count differs")
        for entry in frozen:
            if not isinstance(entry, Mapping) or not isinstance(entry.get("record"), Mapping):
                raise RuntimeError("qualification preregistration initial task is malformed")
            task = QualificationTask(
                str(entry.get("family_id", "")), str(entry.get("case_id", "")),
                str(entry.get("condition", "")), str(entry.get("active_input", "")),
                int(entry.get("resolution", -1)), deepcopy(dict(entry["record"])),
                str(entry.get("purpose", "")),
            )
            if (
                entry.get("input_record_sha256") != _input_record_sha256(task.record)
                or entry.get("canonical_task_sha256") != _task_record_sha256(task)
            ):
                raise RuntimeError("qualification preregistration initial task hash differs")
            tasks.append(task)
        return tasks
    s2_case = str(selection["candidates"]["s2-single-waveguide"]["case_id"])
    s3_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    return [
        _qualification_task(
            "s2-single-waveguide", s2_case, "reverse-out", "out", 22,
            "reverse-direction qualification",
        ),
        *[
            _qualification_task(
                "s3-2x2", s3_case,
                f"source-reflected-{port}" if port in {"a_out", "b_out"} else f"source-{port}",
                port, 18,
                "reciprocity qualification",
            )
            for port in ("b_in", "a_out", "b_out")
        ],
    ]


def rank_third_grid_tasks(
    column_decisions: Mapping[str, Mapping[str, Any]], selection: Mapping[str, Any]
) -> list[QualificationTask]:
    s3_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    policy = selection.get("adaptive_task_policy")
    if isinstance(policy, Mapping):
        frozen_order = [str(port) for port in policy.get("tie_break_port_order", [])]
        eligible = [str(port) for port in policy.get("eligible_active_inputs", [])]
        resolution = int(policy.get("resolution", -1))
        frozen_limit = int(policy.get("maximum_tasks", -1))
        if (
            frozen_order != PORT_ORDER or eligible != ["b_in", "a_out", "b_out"]
            or resolution != 14 or frozen_limit != MAXIMUM_THIRD_GRID_CHECKS
        ):
            raise RuntimeError("qualification preregistration adaptive policy differs")
    else:
        frozen_order = list(PORT_ORDER)
        eligible = ["b_in", "a_out", "b_out"]
        resolution = 14
        frozen_limit = MAXIMUM_THIRD_GRID_CHECKS
    port_index = {port: index for index, port in enumerate(frozen_order)}
    complementary_columns = set(eligible)
    ranked = sorted(
        (
            (port, float(decision["reciprocity_score"]))
            for port, decision in column_decisions.items()
            if port in complementary_columns and decision.get("converged") is True
        ),
        key=lambda item: (-item[1], port_index.get(item[0], len(PORT_ORDER)), item[0]),
    )
    limit = min(
        int(selection["maximum_third_grid_checks"]), frozen_limit,
        MAXIMUM_THIRD_GRID_CHECKS,
    )
    return [
        _qualification_task(
            "s3-2x2", s3_case, f"third-grid-{port}", port, resolution,
            "third-grid reciprocity check",
        )
        for port, _score in ranked[:limit]
    ]


def _invocation_claim_path(output: Path, task: QualificationTask) -> Path:
    digest = hashlib.sha256(
        json.dumps(
            [
                task.family_id, task.case_id, task.condition, task.active_input,
                task.resolution, task.record,
            ],
            sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return Path(output) / "invocation-claims" / f"{digest}.json"


def _validated_claim_identity(
    path: Path, claim: Mapping[str, Any]
) -> tuple[str, str, str, str, int]:
    if (
        len(path.stem) != 64
        or any(character not in "0123456789abcdef" for character in path.stem)
        or claim.get("schema_version") not in {1, 2}
        or claim.get("state") not in {"started", "completed", "superseded"}
        or _finite_number(claim.get("claimed_unix")) is None
    ):
        raise RuntimeError(f"malformed invocation claim: {path}")
    values = [
        claim.get("family_id"), claim.get("case_id"), claim.get("condition"),
        claim.get("active_input"),
    ]
    if any(not isinstance(value, str) or not value for value in values):
        raise RuntimeError(f"malformed invocation claim identity: {path}")
    resolution = claim.get("resolution")
    if not isinstance(resolution, int) or isinstance(resolution, bool) or resolution <= 0:
        raise RuntimeError(f"malformed invocation claim resolution: {path}")
    identity = (
        str(values[0]), str(values[1]), str(values[2]), str(values[3]),
        resolution,
    )
    if claim.get("state") == "completed":
        row = claim.get("row")
        if not isinstance(row, Mapping) or _claim_row_key(row) != identity:
            raise RuntimeError(f"completed invocation claim row identity differs: {path}")
    if claim.get("schema_version") == 2:
        for field in (
            "selection_sha256", "canonical_task_sha256",
            "input_record_sha256", "input_file_sha256",
        ):
            value = claim.get(field)
            if (
                not isinstance(value, str) or len(value) != 64
                or any(character not in "0123456789abcdef" for character in value)
            ):
                raise RuntimeError(f"S5 invocation claim lacks {field}: {path}")
        if not isinstance(claim.get("input_file"), str) or not claim.get("input_file"):
            raise RuntimeError(f"S5 invocation claim lacks input_file: {path}")
    return identity


def _claim_input_file(output: Path, task: QualificationTask) -> Path:
    root = Path(output) / "inputs"
    candidates = [
        path for path in sorted(root.rglob("*.json"))
        if path.is_file() and read_json(path) == task.record
    ] if root.is_dir() else []
    if not candidates:
        raise RuntimeError(
            f"frozen input file is missing for {task.condition} {task.active_input} R{task.resolution}"
        )
    return candidates[0]


def reconcile_invocation_count(
    output: Path, manifest_path: Path, hard_limit: int
) -> int:
    """Make the durable claim ledger authoritative before any scheduling."""
    identities: set[tuple[str, str, str, str, int]] = set()
    claim_root = Path(output) / "invocation-claims"
    claim_paths = sorted(claim_root.glob("*.json")) if claim_root.is_dir() else []
    for path in claim_paths:
        claim = read_json(path)
        if not isinstance(claim, Mapping):
            raise RuntimeError(f"malformed invocation claim: {path}")
        identity = _validated_claim_identity(path, claim)
        if identity in identities:
            raise RuntimeError(f"duplicate invocation claim identity: {identity}")
        identities.add(identity)

    manifest = read_json(manifest_path)
    recorded = manifest.get("solver_invocations", 0)
    if not isinstance(recorded, int) or isinstance(recorded, bool) or recorded < 0:
        raise RuntimeError("campaign manifest has an invalid invocation count")
    durable_count = len(claim_paths)
    if recorded > durable_count:
        raise RuntimeError(
            "campaign manifest invocation count exceeds the durable claim count"
        )
    if recorded < durable_count:
        manifest["solver_invocations"] = durable_count
        write_json(manifest_path, manifest)
    if durable_count > hard_limit:
        raise RuntimeError("durable invocation claims exceed the hard limit")
    return durable_count


def claim_invocation(
    output: Path, manifest_path: Path, task: QualificationTask, *, hard_limit: int
) -> int:
    count = reconcile_invocation_count(output, manifest_path, hard_limit)
    claim_path = _invocation_claim_path(output, task)
    if claim_path.exists():
        raise RuntimeError(f"solver invocation is already claimed: {task.condition}")
    manifest = read_json(manifest_path)
    if count >= hard_limit:
        raise RuntimeError("hard invocation limit has been reached")
    identity = _task_key(task)
    _claim_attempt(identity)
    claimed_unix = time.time()
    topology: list[tuple[str, Mapping[str, Any], tuple[str, str, str, str, int]]] = []
    claim_root = Path(output) / "invocation-claims"
    for path in sorted(claim_root.glob("*.json")):
        existing = read_json(path)
        if not isinstance(existing, Mapping):
            raise RuntimeError(f"malformed invocation claim: {path}")
        existing_identity = _validated_claim_identity(path, existing)
        try:
            _claim_attempt(existing_identity)
        except RuntimeError:
            if _claim_logical_task(existing_identity) == _claim_logical_task(identity):
                raise
            continue
        topology.append((path.name, existing, existing_identity))
    topology.append((claim_path.name, {"claimed_unix": claimed_unix}, identity))
    _validate_retry_topology(topology)
    selection_path = Path(output) / "qualification-selection.json"
    provenance: dict[str, Any] = {}
    schema_version = 1
    if selection_path.is_file():
        selection = read_json(selection_path)
        selection_audit = validate_qualification_selection(selection, allow_legacy=True)
        if selection_audit["status"] == "complete":
            input_path = _claim_input_file(Path(output), task)
            schema_version = 2
            provenance = {
                "selection_sha256": _selection_sha256(selection),
                "canonical_task_sha256": _task_record_sha256(task),
                "input_record_sha256": _input_record_sha256(task.record),
                "input_file": str(input_path.relative_to(Path(output))),
                "input_file_sha256": sha256_file(input_path),
            }
    write_json(claim_path, {
        "schema_version": schema_version,
        "family_id": task.family_id,
        "case_id": task.case_id,
        "condition": task.condition,
        "active_input": task.active_input,
        "resolution": task.resolution,
        "claimed_unix": claimed_unix,
        "state": "started",
        **provenance,
    })
    count += 1
    manifest["solver_invocations"] = count
    write_json(manifest_path, manifest)
    return count


def complete_invocation_claim(
    output: Path, task: QualificationTask, row: Mapping[str, Any]
) -> None:
    claim_path = _invocation_claim_path(output, task)
    claim = read_json(claim_path)
    normalized_row = json.loads(json.dumps(dict(row), sort_keys=True, allow_nan=False))
    logical_key = (
        task.family_id, task.case_id, task.active_input, task.resolution,
    )
    retry_attempt = _strict_retry_attempt(task.condition, task.active_input)
    claim_root = claim_path.parent
    interrupted: dict[int, tuple[Path, dict[str, Any]]] = {}
    for path in sorted(claim_root.glob("*.json")):
        if path == claim_path:
            continue
        prior = read_json(path)
        if not isinstance(prior, Mapping):
            raise RuntimeError(f"malformed invocation claim: {path}")
        if (
            prior.get("state") == "started"
            and (str(prior.get("family_id")), str(prior.get("case_id")),
                 str(prior.get("active_input")), int(prior.get("resolution", -1)))
            == logical_key
        ):
            prior_identity = _validated_claim_identity(path, prior)
            interrupted[_claim_attempt(prior_identity)] = (path, dict(prior))
    result_provenance: dict[str, Any] = {}
    if claim.get("schema_version") == 2:
        if (
            normalized_row.get("status") != "failed"
            and isinstance(normalized_row.get("result_directory"), str)
        ):
            result_provenance = _completed_result_provenance(task, normalized_row)
        else:
            result_provenance = {
                "normalized_row_sha256": _canonical_sha256(normalized_row),
            }
    claim.update({
        "state": "completed", "completed_unix": time.time(),
        "row": normalized_row, **result_provenance,
    })
    write_json(claim_path, claim)
    if retry_attempt is None or not interrupted:
        return
    interrupted_attempts = sorted(interrupted)
    if (
        interrupted_attempts[-1] != retry_attempt - 1
        or interrupted_attempts
        != list(range(interrupted_attempts[0], retry_attempt))
    ):
        return
    links = {
        attempt: interrupted[attempt + 1][0].name
        if attempt + 1 in interrupted else claim_path.name
        for attempt in interrupted_attempts
    }
    for attempt, (path, prior) in interrupted.items():
        prior.update({"state": "superseded", "superseded_by": links[attempt]})
        write_json(path, prior)


def _claim_row_key(row: Mapping[str, Any]) -> tuple[str, str, str, str, int]:
    return (
        str(row.get("family_id", "")), str(row["case_id"]),
        str(row["condition"]), str(row.get("active_input", "")),
        int(row["resolution"]),
    )


def reconcile_claim_rows(output: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    indexed = {_claim_row_key(row): dict(row) for row in rows}
    claim_root = Path(output) / "invocation-claims"
    if not claim_root.is_dir():
        return list(indexed.values())
    claim_keys: set[tuple[str, str, str, str, int]] = set()
    for path in sorted(claim_root.glob("*.json")):
        claim = read_json(path)
        key = _claim_row_key(claim)
        claim_keys.add(key)
        if claim.get("state") == "superseded":
            indexed.pop(key, None)
            continue
        saved = claim.get("row")
        if claim.get("state") == "completed" and isinstance(saved, Mapping):
            if _claim_row_key(saved) != key:
                raise RuntimeError("completed durable claim row identity differs from its claim")
            if key in indexed and json.dumps(
                indexed[key], sort_keys=True, separators=(",", ":"), allow_nan=False
            ) != json.dumps(dict(saved), sort_keys=True, separators=(",", ":"), allow_nan=False):
                raise RuntimeError("cached S5 row differs from completed durable claim")
            indexed[key] = dict(saved)
            continue
        if key in indexed:
            raise RuntimeError("cached S5 row lacks a completed durable claim")
        indexed[key] = {
            "family_id": str(claim["family_id"]),
            "case_id": str(claim["case_id"]),
            "condition": str(claim["condition"]),
            "active_input": str(claim["active_input"]),
            "resolution": int(claim["resolution"]),
            "status": "failed",
            "failure_class": "solver-invocation-failure",
            "failure_reasons": "claimed invocation was interrupted before a result was recorded",
            "result_directory": str(path.parent),
        }
    unclaimed = set(indexed) - claim_keys
    if unclaimed:
        raise RuntimeError("cached S5 row lacks a durable invocation claim")
    return list(indexed.values())


def _publication_claim_rows(output: Path) -> list[dict[str, Any]]:
    """Return completed claim rows; only explicitly superseded starts may be absent."""
    root = Path(output) / "invocation-claims"
    if not root.is_dir():
        raise RuntimeError("publication requires durable invocation claims")
    claims: dict[str, tuple[Mapping[str, Any], tuple[str, str, str, str, int]]] = {}
    identities: set[tuple[str, str, str, str, int]] = set()
    topology: list[tuple[str, Mapping[str, Any], tuple[str, str, str, str, int]]] = []
    for path in sorted(root.glob("*.json")):
        claim = read_json(path)
        if not isinstance(claim, Mapping):
            raise RuntimeError(f"malformed invocation claim: {path}")
        identity = _validated_claim_identity(path, claim)
        _claim_attempt(identity)
        if identity in identities:
            raise RuntimeError(f"duplicate invocation claim identity: {identity}")
        identities.add(identity)
        topology.append((path.name, claim, identity))
        claims[path.name] = (claim, identity)
    _validate_retry_topology(topology)
    by_task_attempt: dict[
        tuple[str, str, str, int],
        dict[int, tuple[str, Mapping[str, Any], tuple[str, str, str, str, int]]],
    ] = {}
    for name, claim, identity in topology:
        by_task_attempt.setdefault(_claim_logical_task(identity), {})[
            _claim_attempt(identity)
        ] = (name, claim, identity)
    for attempts in by_task_attempt.values():
        for attempt, (name, claim, _identity) in sorted(attempts.items()):
            if claim.get("state") != "started":
                continue
            successor = attempts.get(attempt + 1)
            if successor is None or successor[1].get("state") != "completed":
                continue
            successor_name = successor[0]
            repaired = dict(claim)
            repaired.update({"state": "superseded", "superseded_by": successor_name})
            write_json(root / name, repaired)
            claims[name] = (repaired, claims[name][1])
            attempts[attempt] = (name, repaired, claims[name][1])
    unresolved = [
        name for name, (claim, _identity) in claims.items()
        if claim.get("state") not in {"completed", "superseded"}
    ]
    if unresolved:
        raise RuntimeError("publication has unresolved active durable claim: " + ", ".join(unresolved))
    for name, (claim, identity) in claims.items():
        if claim.get("state") != "superseded":
            continue
        current_name, current_claim, current_identity = name, claim, identity
        visited: set[str] = set()
        while current_claim.get("state") == "superseded":
            if current_name in visited:
                raise RuntimeError("supersession chain contains a cycle: " + name)
            visited.add(current_name)
            retry_name = current_claim.get("superseded_by")
            retry = claims.get(retry_name) if isinstance(retry_name, str) else None
            if retry is None:
                raise RuntimeError(
                    "superseded claim does not reference a completed retry chain: " + current_name
                )
            retry_claim, retry_identity = retry
            if (current_identity[0], current_identity[1], current_identity[3], current_identity[4]) != (
                retry_identity[0], retry_identity[1], retry_identity[3], retry_identity[4]
            ):
                raise RuntimeError(
                    "superseded claim retry identity differs from the original claim: " + current_name
                )
            if _claim_attempt(retry_identity) != _claim_attempt(current_identity) + 1:
                raise RuntimeError(
                    "superseded claim does not reference a correctly named later retry: " + current_name
                )
            source_time = _finite_number(current_claim.get("claimed_unix"))
            retry_time = _finite_number(retry_claim.get("claimed_unix"))
            if source_time is None or retry_time is None or retry_time <= source_time:
                raise RuntimeError(
                    "superseded claim retry was not claimed later than the original claim: " + current_name
                )
            current_name, current_claim, current_identity = retry_name, retry_claim, retry_identity
        if current_claim.get("state") != "completed":
            raise RuntimeError(
                "supersession chain has no completed terminal retry: " + name
            )
    return reconcile_claim_rows(Path(output), _campaign_rows(Path(output)))


def _retry_condition(active_input: str, attempt: int) -> str:
    return f"retry-{active_input}-{attempt}"


def _strict_retry_attempt(condition: str, active_input: str) -> int | None:
    """Return a positive attempt only for the exact durable retry condition form."""
    prefix = f"retry-{active_input}-"
    suffix = condition.removeprefix(prefix) if condition.startswith(prefix) else ""
    if not suffix or not suffix.isascii() or not suffix.isdigit():
        return None
    attempt = int(suffix)
    return attempt if attempt > 0 and condition == _retry_condition(active_input, attempt) else None


def _canonical_original_condition(
    family_id: str, active_input: str, resolution: int,
) -> str | None:
    if family_id == "s2-single-waveguide" and active_input == "out" and resolution == 22:
        return "reverse-out"
    if family_id != "s3-2x2":
        return None
    if resolution == 18:
        if active_input == "b_in":
            return "source-b_in"
        if active_input in {"a_out", "b_out"}:
            return f"source-reflected-{active_input}"
    if resolution == 14 and active_input in {"b_in", "a_out", "b_out"}:
        return f"third-grid-{active_input}"
    return None


def _claim_attempt(identity: tuple[str, str, str, str, int]) -> int:
    family_id, case_id, condition, active_input, resolution = identity
    expected_case_id = {
        "s2-single-waveguide": "s2-symmetric-taper",
        "s3-2x2": "s3-varying-gap-coupler",
    }.get(family_id)
    if case_id != expected_case_id:
        raise RuntimeError(
            "noncanonical claim case: "
            f"{family_id} requires {expected_case_id}, received {case_id}"
        )
    retry_attempt = _strict_retry_attempt(condition, active_input)
    if retry_attempt is not None:
        if retry_attempt > MAXIMUM_IDENTICAL_RETRIES:
            raise RuntimeError(
                f"retry attempt {retry_attempt} exceeds the maximum "
                f"of {MAXIMUM_IDENTICAL_RETRIES}"
            )
        return retry_attempt
    if condition == _canonical_original_condition(family_id, active_input, resolution):
        return 0
    raise RuntimeError(
        "noncanonical original claim condition: "
        f"{family_id} {condition} for {active_input} R{resolution}"
    )


def _claim_logical_task(
    identity: tuple[str, str, str, str, int],
) -> tuple[str, str, str, int]:
    return identity[0], identity[1], identity[3], identity[4]


def _validate_retry_topology(
    claims: list[tuple[str, Mapping[str, Any], tuple[str, str, str, str, int]]],
) -> None:
    """Require a bounded, ordered retry sequence for every durable claim state."""
    by_task: dict[tuple[str, str, str, int], dict[int, tuple[str, Mapping[str, Any]]]] = {}
    retries = 0
    for name, claim, identity in claims:
        attempt = _claim_attempt(identity)
        task = _claim_logical_task(identity)
        attempts = by_task.setdefault(task, {})
        if attempt in attempts:
            raise RuntimeError(f"duplicate retry attempt for logical task: {task} attempt {attempt}")
        attempts[attempt] = (name, claim)
        retries += int(attempt > 0)
    if retries > MAXIMUM_IDENTICAL_RETRIES:
        raise RuntimeError(
            f"retry claims exceed the global maximum of {MAXIMUM_IDENTICAL_RETRIES}"
        )
    for task, attempts in by_task.items():
        for attempt, (name, claim) in attempts.items():
            if attempt == 0:
                continue
            predecessor = attempts.get(attempt - 1)
            if predecessor is None:
                raise RuntimeError(
                    "retry claim has no immediate predecessor: "
                    f"{task} retry attempt {attempt}"
                )
            predecessor_time = _finite_number(predecessor[1].get("claimed_unix"))
            claim_time = _finite_number(claim.get("claimed_unix"))
            if predecessor_time is None or claim_time is None or claim_time <= predecessor_time:
                raise RuntimeError(
                    "retry claim was not claimed after its immediate predecessor: " + name
                )


def _retry_condition_attempt(
    condition: str, active_input: str, fallback: int = 0
) -> int:
    prefix = f"retry-{active_input}-"
    suffix = condition.removeprefix(prefix) if condition.startswith(prefix) else ""
    if suffix:
        try:
            return max(fallback, int(suffix))
        except ValueError:
            return fallback
    if condition.startswith("retry-"):
        try:
            return max(fallback, int(condition.removeprefix("retry-")))
        except ValueError:
            return fallback
    return fallback


def build_retry_tasks(
    rows: list[Mapping[str, Any]], selection: Mapping[str, Any]
) -> list[QualificationTask]:
    candidates: list[tuple[tuple[Any, ...], QualificationTask]] = []
    retry_limit = min(
        int(selection["maximum_identical_retries"]), MAXIMUM_IDENTICAL_RETRIES
    )
    port_index = {port: index for index, port in enumerate(PORT_ORDER)}
    for row in rows:
        if row.get("failure_class") != "solver-invocation-failure":
            continue
        condition = str(row["condition"])
        retry_count = int(row.get("retry_count", 0))
        active_input = str(row["active_input"])
        retry_count = _retry_condition_attempt(
            condition, active_input, retry_count
        )
        if retry_count >= retry_limit:
            continue
        family_id = str(row["family_id"])
        task = _qualification_task(
            family_id, str(row["case_id"]),
            _retry_condition(active_input, retry_count + 1),
            active_input, int(row["resolution"]), "retry solver invocation",
        )
        candidates.append((
            (
                task.family_id, task.case_id, task.resolution,
                port_index.get(task.active_input, len(PORT_ORDER)),
                task.active_input, task.condition,
            ),
            task,
        ))
    return [task for _key, task in sorted(candidates)[:MAXIMUM_IDENTICAL_RETRIES]]


def _task_key(task: QualificationTask) -> tuple[str, str, str, str, int]:
    return (
        task.family_id, task.case_id, task.condition, task.active_input,
        task.resolution,
    )


def _normalize_task_row(
    task: QualificationTask, row: Mapping[str, Any]
) -> dict[str, Any]:
    """Attach frozen task identity without trusting solver-observed port keys."""
    normalized = dict(row)
    normalized.update({
        "family_id": task.family_id,
        "case_id": task.case_id,
        "condition": task.condition,
        "active_input": task.active_input,
        "resolution": task.resolution,
        "purpose": task.purpose,
        "expected_physical_ports": [
            str(port["name"]) for port in task.record["ports"]
        ],
    })
    status = str(normalized.get("status", "failed"))
    normalized["status"] = status
    if status == "failed":
        normalized["failure_class"] = "solver-invocation-failure"
    elif status in {
        "measurement-invalid", "grid-sensitive", "rejected-physics",
        "blocked-upstream-evidence",
    }:
        normalized.setdefault("failure_class", status)
    condition = task.condition
    retry_count = _retry_condition_attempt(
        condition, task.active_input
    )
    normalized["retry_count"] = retry_count
    return json.loads(json.dumps(normalized, sort_keys=True, allow_nan=False))


def _campaign_rows(output: Path) -> list[dict[str, Any]]:
    path = Path(output) / "summary.json"
    if not path.is_file():
        return []
    summary = read_json(path)
    if summary.get("campaign_id") != STUDY_ID:
        raise RuntimeError("existing summary is not an S5 campaign summary")
    runs = summary.get("runs")
    if not isinstance(runs, list) or any(not isinstance(row, Mapping) for row in runs):
        raise RuntimeError("existing S5 summary has malformed runs")
    return [dict(row) for row in runs]


def _persist_campaign_rows(output: Path, rows: list[Mapping[str, Any]]) -> None:
    ordered = sorted(
        (dict(row) for row in rows),
        key=lambda row: _claim_row_key(row),
    )
    write_json(Path(output) / "summary.json", {
        "schema_version": 1,
        "campaign_id": STUDY_ID,
        "runs": ordered,
    })


def execute_tasks(
    output: Path,
    manifest_path: Path,
    tasks: list[QualificationTask],
    solve_task: Callable[[QualificationTask], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Durably execute each missing frozen task exactly once and resume safely."""
    output = Path(output)
    manifest_path = Path(manifest_path)
    manifest = read_json(manifest_path)
    hard_limit = min(
        int(manifest.get("hard_invocation_limit", HARD_INVOCATION_LIMIT)),
        HARD_INVOCATION_LIMIT,
    )
    invocation_count = reconcile_invocation_count(
        output, manifest_path, hard_limit
    )
    rows = reconcile_claim_rows(output, _campaign_rows(output))
    indexed = {_claim_row_key(row): dict(row) for row in rows}
    missing = [task for task in tasks if _task_key(task) not in indexed]
    if invocation_count + len(missing) > hard_limit:
        raise RuntimeError("hard invocation limit would be exceeded")
    if rows:
        _persist_campaign_rows(output, list(indexed.values()))
    for task in missing:
        claim_invocation(output, manifest_path, task, hard_limit=hard_limit)
        raw_row = solve_task(task)
        if not isinstance(raw_row, Mapping):
            raise TypeError("qualification solve adapter must return a result row")
        row = _normalize_task_row(task, raw_row)
        complete_invocation_claim(output, task, row)
        indexed[_task_key(task)] = row
        _persist_campaign_rows(output, list(indexed.values()))
    return [indexed[_task_key(task)] for task in tasks]


def _s_parameter_phase(
    parameters: Mapping[str, Any], key: str
) -> float | None:
    value = parameters.get(key)
    if not isinstance(value, Mapping):
        return None
    phase = _finite_number(value.get("phase_rad"))
    if phase is not None:
        return phase
    real = _finite_number(value.get("real"))
    imaginary = _finite_number(value.get("imag"))
    if real is None or imaginary is None:
        return None
    return math.atan2(imaginary, real)


def _channel_signature(
    expected_ports: list[str], ledgers: object
) -> str:
    source = ledgers if isinstance(ledgers, Mapping) else {}
    signature: dict[str, Any] = {}
    for port in expected_ports:
        ledger = source.get(port) if isinstance(source, Mapping) else None
        records = ledger.get("band_records") if isinstance(ledger, Mapping) else None
        signature[port] = {
            "configured_bands": (
                ledger.get("configured_bands") if isinstance(ledger, Mapping) else None
            ),
            "bands": [
                {
                    "band_index": record.get("band_index"),
                    "classification": record.get("classification"),
                    "incoming_direction_index": record.get("incoming_direction_index"),
                    "outgoing_direction_index": record.get("outgoing_direction_index"),
                }
                for record in records
                if isinstance(record, Mapping)
            ] if isinstance(records, list) else None,
        }
    return hashlib.sha256(
        json.dumps(signature, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _with_bundle_evidence(
    task: QualificationTask, row: Mapping[str, Any]
) -> dict[str, Any]:
    """Normalize one adapter/upstream row from its immutable published bundle."""
    normalized = _normalize_task_row(task, row)
    bundle_value = normalized.get("result_directory")
    if normalized.get("status") == "failed" or not isinstance(bundle_value, str):
        return normalized
    result_path = Path(bundle_value) / "result.json"
    if not result_path.is_file():
        normalized["status"] = "measurement-invalid"
        normalized["failure_class"] = "measurement-invalid"
        normalized["failure_reasons"] = "published result.json is missing"
        return normalized
    result = read_json(result_path)
    metrics = result.get("metrics")
    metrics = metrics if isinstance(metrics, Mapping) else {}
    multi = result.get("multiport_metrics")
    multi = multi if isinstance(multi, Mapping) else {}
    parameters = result.get("s_parameters")
    parameters = parameters if isinstance(parameters, Mapping) else {}
    expected_ports = [str(port["name"]) for port in task.record["ports"]]
    for field in (
        "total_transmission", "reflectance", "power_balance_residual",
        "power_overshoot", "mode_purity", "insertion_loss_db",
        "field_decay_ratio", "mode_purity_usable",
        "nonnegative_reflection_accepted",
        "nonnegative_output_fluxes_accepted", "modal_search_complete",
        "modal_coverage_consistent", "port_modal_ledgers",
    ):
        normalized[field] = metrics.get(field)
    splits = multi.get("splitting_ratio", multi.get("splitting_fractions"))
    normalized["split_fractions"] = (
        dict(splits) if isinstance(splits, Mapping) else None
    )
    normalized["normalized_imbalance"] = multi.get(
        "imbalance", multi.get("normalized_imbalance")
    )
    normalized["physical_port_band1_s_parameters"] = dict(parameters)
    normalized["s_parameters"] = dict(parameters)
    normalized["expected_physical_ports"] = expected_ports
    normalized["channel_signature"] = _channel_signature(
        expected_ports, metrics.get("port_modal_ledgers")
    )
    normalized["measurement_valid"] = normalized.get("status") in {
        "accepted", "rejected-physics",
    }
    if task.family_id == "s2-single-waveguide":
        other = next(port for port in expected_ports if port != task.active_input)
        normalized["corrected_phase_rad"] = _s_parameter_phase(
            parameters, f"{other}:1,{task.active_input}:1"
        )
    else:
        normalized["corrected_phase_rad"] = multi.get(
            "output_phase_difference_rad"
        )
    return json.loads(json.dumps(normalized, sort_keys=True, allow_nan=False))


def _canonical_task_from_claim(
    selection: Mapping[str, Any],
    identity: tuple[str, str, str, str, int],
) -> QualificationTask:
    family_id, case_id, condition, active_input, resolution = identity
    attempt = _claim_attempt(identity)
    if attempt == 0:
        for task in build_initial_tasks(selection):
            if _task_key(task) == identity:
                return task
        if condition.startswith("third-grid-"):
            return _qualification_task(
                family_id, case_id, condition, active_input, resolution,
                "third-grid reciprocity check",
            )
    if attempt > 0:
        return _qualification_task(
            family_id, case_id, condition, active_input, resolution,
            "retry solver invocation",
        )
    raise RuntimeError(f"claim identity is not a frozen S5 task: {identity}")


def _audit_declared_result_bundle(bundle: Path) -> dict[str, Any]:
    manifest_path = Path(bundle) / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError(f"completed S5 result bundle lacks manifest.json: {bundle}")
    manifest = read_json(manifest_path)
    files = manifest.get("files") if isinstance(manifest, Mapping) else None
    if not isinstance(files, list) or not files:
        raise RuntimeError(f"completed S5 result manifest has no declared members: {manifest_path}")
    members: list[dict[str, Any]] = []
    names: set[str] = set()
    for item in files:
        if not isinstance(item, Mapping):
            raise RuntimeError(f"malformed declared bundle member: {manifest_path}")
        raw_name = item.get("path")
        expected_hash = item.get("sha256")
        relative = Path(str(raw_name))
        if (
            not isinstance(raw_name, str) or not raw_name
            or relative.is_absolute() or ".." in relative.parts
            or raw_name in names
            or not isinstance(expected_hash, str) or len(expected_hash) != 64
        ):
            raise RuntimeError(f"unsafe or malformed declared bundle member: {manifest_path}")
        names.add(raw_name)
        path = Path(bundle) / relative
        if not path.is_file():
            raise RuntimeError(f"declared S5 bundle member is missing: {path}")
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            raise RuntimeError(f"declared S5 bundle member hash differs: {path}")
        declared_bytes = item.get("bytes")
        if isinstance(declared_bytes, int) and not isinstance(declared_bytes, bool):
            if path.stat().st_size != declared_bytes:
                raise RuntimeError(f"declared S5 bundle member byte count differs: {path}")
        members.append({
            "path": raw_name,
            "sha256": actual_hash,
            "bytes": path.stat().st_size,
        })
    if not {"input.json", "result.json"} <= names:
        raise RuntimeError(f"completed S5 bundle lacks declared input/result members: {bundle}")
    return {
        "manifest": dict(manifest),
        "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_file(manifest_path),
        "members": members,
        "members_sha256": _canonical_sha256(members),
    }


def _raw_row_from_result_bundle(
    task: QualificationTask, bundle: Path, result: Mapping[str, Any],
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    fingerprint = str(manifest.get("fingerprint", ""))
    if task.family_id == "s2-single-waveguide":
        s2 = _stage_module("run_progressive_s2_single_waveguide.py")
        metrics = s2._result_metrics(result)
        status, failures = s2.classify_level(metrics)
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
            "phase_rad": s2._metric(metrics, "phase_rad"),
            "failure_reasons": "; ".join(failures),
        }
    if task.family_id == "s3-2x2":
        s3 = _stage_module("run_progressive_s3_two_waveguide.py")
        metrics = s3.result_metrics(result)
        measurement, physical = s3._level_audit(metrics)
        status = (
            "measurement-invalid" if measurement
            else "rejected-physics" if physical else "accepted"
        )
        multi = metrics.get("multiport_metrics", {})
        active = next(
            str(port["name"]) for port in task.record["ports"]
            if port["role"] == "active_input"
        )
        displacements = set(task.record["solver"]["monitor_displacements_um"].values())
        displacement = next(iter(displacements)) if len(displacements) == 1 else 0.0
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
            "splitting_fractions": json.dumps(
                multi.get("splitting_fractions", {}), sort_keys=True,
            ),
            "normalized_imbalance": multi.get("normalized_imbalance"),
            "output_phase_difference_rad": multi.get("output_phase_difference_rad"),
            "monitor_displacement_um": displacement,
            "failure_reasons": "; ".join(measurement + physical),
        }
    raise RuntimeError(f"unsupported S5 claim family: {task.family_id}")


def _completed_result_provenance(
    task: QualificationTask, row: Mapping[str, Any],
) -> dict[str, Any]:
    bundle_value = row.get("result_directory")
    if not isinstance(bundle_value, str) or not bundle_value:
        raise RuntimeError("completed non-failed S5 claim lacks a result directory")
    bundle = Path(bundle_value).resolve()
    audit = _audit_declared_result_bundle(bundle)
    manifest = audit["manifest"]
    execution = manifest.get("execution") if isinstance(manifest, Mapping) else None
    if (
        manifest.get("parent_case") != task.case_id
        or manifest.get("case_id") != task.record.get("case_id")
        or manifest.get("resolution") != task.resolution
        or not isinstance(execution, Mapping)
        or execution.get("condition") != task.condition
        or execution.get("resolution") != task.resolution
        or manifest.get("fingerprint") != bundle.name
        or row.get("fingerprint") != bundle.name
    ):
        raise RuntimeError("completed S5 result manifest identity differs from its claim")
    result = read_json(bundle / "result.json")
    expected = _with_bundle_evidence(
        task, _raw_row_from_result_bundle(task, bundle, result, manifest)
    )
    normalized = json.loads(json.dumps(dict(row), sort_keys=True, allow_nan=False))
    if _canonical_json(expected) != _canonical_json(normalized):
        raise RuntimeError("completed S5 claim differs from reconstructed normalized row")
    return {
        "result_manifest": audit["manifest_path"],
        "result_manifest_sha256": audit["manifest_sha256"],
        "bundle_fingerprint": str(manifest["fingerprint"]),
        "bundle_members": audit["members"],
        "bundle_members_sha256": audit["members_sha256"],
        "normalized_row_sha256": _canonical_sha256(normalized),
        "reconstructed_row_sha256": _canonical_sha256(expected),
    }


def audit_terminal_evidence(
    output: Path, selection: Mapping[str, Any],
) -> dict[str, Any]:
    """Fail closed on every durable claim and publishable result-bundle byte."""
    output = Path(output).resolve()
    selection_audit = validate_qualification_selection(selection, allow_legacy=True)
    selection_path = output / "qualification-selection.json"
    if selection_path.is_file():
        if read_json(selection_path) != selection:
            raise RuntimeError("terminal selection bytes do not match the supplied selection")
        selection_file_hash = sha256_file(selection_path)
    else:
        selection_file_hash = None
    root = output / "invocation-claims"
    paths = sorted(root.glob("*.json")) if root.is_dir() else []
    if not paths:
        raise RuntimeError("terminal evidence requires durable invocation claims")
    claims: list[dict[str, Any]] = []
    for path in paths:
        claim = read_json(path)
        if not isinstance(claim, Mapping):
            raise RuntimeError(f"malformed invocation claim: {path}")
        identity = _validated_claim_identity(path, claim)
        task = _canonical_task_from_claim(selection, identity)
        expected_name = _invocation_claim_path(output, task).name
        if path.name != expected_name:
            raise RuntimeError(f"invocation claim filename differs from canonical task identity: {path}")
        if claim.get("state") == "started":
            raise RuntimeError(f"terminal evidence has an unresolved invocation claim: {path}")
        missing_fields = [
            field for field in (
                "selection_sha256", "canonical_task_sha256", "input_record_sha256",
                "input_file", "input_file_sha256", "result_manifest_sha256",
                "bundle_members_sha256", "normalized_row_sha256",
            )
            if field not in claim
        ]
        if claim.get("schema_version") == 2:
            if claim.get("selection_sha256") != _selection_sha256(selection):
                raise RuntimeError(f"S5 claim selection hash differs: {path}")
            if claim.get("canonical_task_sha256") != _task_record_sha256(task):
                raise RuntimeError(f"S5 claim canonical task hash differs: {path}")
            if claim.get("input_record_sha256") != _input_record_sha256(task.record):
                raise RuntimeError(f"S5 claim input-record hash differs: {path}")
            input_file = output / str(claim["input_file"])
            if not input_file.is_file() or sha256_file(input_file) != claim.get("input_file_sha256"):
                raise RuntimeError(f"S5 claim frozen input-file hash differs: {path}")
        row = claim.get("row")
        if claim.get("state") == "completed" and isinstance(row, Mapping):
            if row.get("status") == "failed":
                result_provenance = {
                    "normalized_row_sha256": _canonical_sha256(row),
                    "reconstructed_row_sha256": None,
                    "result_manifest_sha256": None,
                    "bundle_members": [],
                    "bundle_members_sha256": None,
                }
                row_matches = True
                members_verified = False
            else:
                result_provenance = _completed_result_provenance(task, row)
                row_matches = True
                members_verified = True
                if claim.get("schema_version") == 2:
                    for field in (
                        "result_manifest_sha256", "bundle_members_sha256",
                        "normalized_row_sha256",
                    ):
                        if claim.get(field) != result_provenance.get(field):
                            raise RuntimeError(f"S5 claim {field} differs: {path}")
        elif claim.get("state") == "superseded":
            result_provenance = {
                "normalized_row_sha256": None,
                "reconstructed_row_sha256": None,
                "result_manifest_sha256": None,
                "bundle_members": [],
                "bundle_members_sha256": None,
            }
            row_matches = True
            members_verified = False
        else:
            raise RuntimeError(f"terminal completed claim has no normalized row: {path}")
        claims.append({
            "path": str(path),
            "sha256": sha256_file(path),
            "identity": {
                "family_id": identity[0], "case_id": identity[1],
                "condition": identity[2], "active_input": identity[3],
                "resolution": identity[4],
            },
            "state": claim["state"],
            "claim_filename_matches": True,
            "canonical_task_sha256": _task_record_sha256(task),
            "input_record_sha256": _input_record_sha256(task.record),
            "legacy_claim_fields_absent": missing_fields,
            "row_reconstruction_matches": row_matches,
            "bundle_members_verified": members_verified,
            **result_provenance,
        })
    return {
        "schema_version": 1,
        "passed": True,
        "selection": {
            **selection_audit,
            "path": str(selection_path),
            "sha256": selection_file_hash,
            "canonical_sha256": _selection_sha256(selection),
            "immutable_bytes_preserved": True,
        },
        "claims": claims,
    }


def _solver_adapter(
    output: Path,
) -> Callable[[QualificationTask], dict[str, Any]]:
    """Reuse the frozen S2/S3 solve and publication adapters for S5 tasks."""
    s2 = _stage_module("run_progressive_s2_single_waveguide.py")
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    s3._activate_frozen_device_imports()
    import meep as mp
    from experiments.maxwell_device.artifacts import producer_identity
    from experiments.maxwell_device.meep_backend import solver_versions

    if mp.count_processors() != 1:
        raise RuntimeError("S5 requires exactly one Meep process")
    source_identity = producer_identity(require_clean=True)
    versions = solver_versions()
    solve_s2 = s2._solve_task_factory(output, source_identity, versions)
    solve_s3 = s3._solve_task_factory(output, source_identity, versions)

    def solve(task: QualificationTask) -> dict[str, Any]:
        if task.family_id == "s2-single-waveguide":
            stage_task = s2.SolveTask(
                task.case_id, task.condition, task.resolution, task.record
            )
            row = solve_s2(stage_task)
        elif task.family_id == "s3-2x2":
            stage_task = s3.SolveTask(
                task.case_id, task.condition, task.resolution, task.record
            )
            row = solve_s3(stage_task)
        else:
            raise ValueError(f"unsupported qualification family: {task.family_id}")
        return _with_bundle_evidence(task, row)

    return solve


def _retry_attempt(row: Mapping[str, Any]) -> int:
    condition = str(row.get("condition", ""))
    return _retry_condition_attempt(
        condition, str(row.get("active_input", "")),
        int(row.get("retry_count", 0)),
    )


def _latest_rows(rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    indexed: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    for source in rows:
        row = dict(source)
        key = (
            str(row.get("family_id", "")), str(row.get("case_id", "")),
            str(row.get("active_input", "")), int(row.get("resolution", -1)),
        )
        existing = indexed.get(key)
        if existing is None or _retry_attempt(row) > _retry_attempt(existing):
            indexed[key] = row
    return list(indexed.values())


def _retry_claim_count(output: Path) -> int:
    claim_root = Path(output) / "invocation-claims"
    if not claim_root.is_dir():
        return 0
    return sum(
        str(read_json(path).get("condition", "")).startswith("retry-")
        for path in claim_root.glob("*.json")
    )


def _execute_eligible_retries(
    output: Path,
    manifest_path: Path,
    selection: Mapping[str, Any],
    solve_task: Callable[[QualificationTask], dict[str, Any]],
) -> None:
    """Spend at most the frozen campaign-wide allowance on identical retries."""
    remaining = MAXIMUM_IDENTICAL_RETRIES - _retry_claim_count(output)
    while remaining > 0:
        latest = _latest_rows(
            reconcile_claim_rows(output, _campaign_rows(output))
        )
        retry_tasks = build_retry_tasks(latest, selection)[:remaining]
        if not retry_tasks:
            return
        for task in retry_tasks:
            write_json(
                Path(output) / "inputs" / "retries" /
                f"{task.active_input}-{task.condition}-R{task.resolution}.json",
                task.record,
            )
        execute_tasks(output, manifest_path, retry_tasks, solve_task)
        remaining -= len(retry_tasks)


def _upstream_qualification_rows(
    selection: Mapping[str, Any], *, families: set[str] | None = None,
) -> list[dict[str, Any]]:
    requested = families or {"s2-single-waveguide", "s3-2x2"}
    s2_case = str(selection["candidates"]["s2-single-waveguide"]["case_id"])
    s3_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    rows: list[dict[str, Any]] = []

    if "s2-single-waveguide" in requested:
        s2 = _stage_module("run_progressive_s2_single_waveguide.py")
        s2_summary = read_json(S2_SUMMARY)
        forward_record = deepcopy(s2.build_baseline_records()[s2_case])
        forward_record["solver"]["resolution"] = 22
        forward_task = QualificationTask(
            "s2-single-waveguide", s2_case, "R22", "in", 22,
            forward_record, "reused forward qualification",
        )
        rows.append(_with_bundle_evidence(
            forward_task, _row(s2_summary, s2_case, "R22", 22)
        ))
        for condition in ("R18", *S2_OFAT_CONDITIONS):
            record = deepcopy(s2.build_baseline_records()[s2_case])
            record["solver"]["resolution"] = 18
            task = QualificationTask(
                "s2-single-waveguide", s2_case, condition, "in", 18, record,
                "reused taper OFAT evidence" if condition != "R18" else "reused taper grid baseline",
            )
            rows.append(_with_bundle_evidence(
                task, _row(s2_summary, s2_case, condition, 18)
            ))

    if "s3-2x2" in requested:
        s3 = _stage_module("run_progressive_s3_two_waveguide.py")
        s3_summary = read_json(S3_SUMMARY)
        baseline = deepcopy(s3.build_device_records()[s3_case])
        for resolution in (18, 22):
            record = deepcopy(baseline)
            record["solver"]["resolution"] = resolution
            task = QualificationTask(
                "s3-2x2", s3_case, "grid", "a_in", resolution, record,
                "reused intended-input grid",
            )
            rows.append(_with_bundle_evidence(
                task, _row(s3_summary, s3_case, "grid", resolution)
            ))
        for port in ("b_in", "a_out", "b_out"):
            condition = (
                f"source-reflected-{port}" if port in {"a_out", "b_out"}
                else f"source-{port}"
            )
            task = _qualification_task(
                "s3-2x2", s3_case, condition, port, 22,
                "reused complementary R22 column",
            )
            rows.append(_with_bundle_evidence(
                task, _row(s3_summary, s3_case, condition, 22)
            ))
        for condition in S3_OFAT_CONDITIONS:
            record = deepcopy(baseline)
            record["solver"]["resolution"] = 22
            task = QualificationTask(
                "s3-2x2", s3_case, condition, "a_in", 22, record,
                "reused coupler OFAT evidence",
            )
            rows.append(_with_bundle_evidence(
                task, _row(s3_summary, s3_case, condition, 22)
            ))
    return rows


def _apply_s3_pair_evidence(
    low: Mapping[str, Any], high: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    left, right = dict(low), dict(high)
    if left.get("status") == "failed" or right.get("status") == "failed":
        return left, right, {
            "status": "measurement-invalid", "converged": False,
            "measurement_valid": False,
            "failure_reasons": ["one or more solver rows failed"],
            "physical_rejection_reasons": [],
        }
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    audit = s3._grid_field_audit(
        "s3-varying-gap-coupler", left, right
    )
    overlap = float(audit["active_field_overlap"])
    left["field_overlap"] = overlap
    right["field_overlap"] = overlap
    left["corrected_phase_rad"] = 0.0
    right["corrected_phase_rad"] = float(audit["corrected_phase_drift_rad"])
    decision = evaluate_s_column(left, right)
    decision["phase_gauge_audit"] = audit
    return left, right, decision


def _serializable_matrix_record(record: Mapping[str, Any]) -> dict[str, Any]:
    matrix = record["matrix"]
    return {
        "resolution": int(record["resolution"]),
        "port_order": list(record["port_order"]),
        "matrix_real": [[float(value.real) for value in row] for row in matrix],
        "matrix_imag": [[float(value.imag) for value in row] for row in matrix],
        "matrix_magnitude": [[float(abs(value)) for value in row] for row in matrix],
        "matrix_phase_rad": [[float(math.atan2(value.imag, value.real)) for value in row] for row in matrix],
        "diagnostics": dict(record["diagnostics"]),
        "scope": record["scope"],
    }


def _ofat_passed(summary: Mapping[str, Any], case_id: str) -> bool:
    decision = summary.get("final_cases", {}).get(case_id, {})
    checks = decision.get("checks") if isinstance(decision, Mapping) else None
    return (
        isinstance(checks, list)
        and bool(checks)
        and all(isinstance(check, Mapping) and check.get("passed") is True for check in checks)
        and decision.get("numerically_qualified") is True
    )


def _ofat_authoritative_checks(*_unused: object) -> dict[tuple[str, str], Mapping[str, Any]]:
    """Use the upstream final OFAT audit as the authority for pass/fail labels."""
    result: dict[tuple[str, str], Mapping[str, Any]] = {}
    for family, case_id, summary_path in (
        ("s2-single-waveguide", "s2-symmetric-taper", S2_SUMMARY),
        ("s3-2x2", "s3-varying-gap-coupler", S3_SUMMARY),
    ):
        checks = read_json(summary_path).get("final_cases", {}).get(case_id, {}).get("checks", [])
        if isinstance(checks, list):
            for check in checks:
                if isinstance(check, Mapping) and isinstance(check.get("condition"), str):
                    result[(family, str(check["condition"]))] = check
    return result


def _coupler_split_fraction_channels() -> tuple[str, ...]:
    """Read the required outgoing coupler channels from its frozen port record."""
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    record = s3._source_column_record(
        s3.build_device_records()["s3-varying-gap-coupler"], "a_in"
    )
    channels = tuple(
        str(port["name"]) for port in record["ports"]
        if port.get("kind") == "output"
    )
    if not channels:
        raise RuntimeError("frozen coupler physical-port contract has no output channels")
    return channels


def _taper_reverse_decision_with_overlap(
    forward: Mapping[str, Any], reverse: Mapping[str, Any],
) -> dict[str, Any]:
    """Apply the same non-gating field-overlap diagnostic in analysis and publication."""
    reverse_row = dict(reverse)
    if reverse_row.get("status") != "failed":
        s2 = _stage_module("run_progressive_s2_single_waveguide.py")
        try:
            reverse_row["internal_field_overlap"] = s2._row_overlap(forward, reverse_row)
        except (OSError, TypeError, ValueError):
            reverse_row["internal_field_overlap"] = None
    return evaluate_reverse_taper(forward, reverse_row)


def _analyze_campaign(
    output: Path,
    manifest_path: Path,
    selection: Mapping[str, Any],
    solve_task: Callable[[QualificationTask], dict[str, Any]],
) -> dict[str, Any]:
    """Reconcile, adaptively schedule, and apply the frozen S5 decisions."""
    _execute_eligible_retries(output, manifest_path, selection, solve_task)
    campaign_rows = reconcile_claim_rows(output, _campaign_rows(output))
    manifest = read_json(manifest_path)
    evidence_statuses = manifest.get("preflight", {}).get(
        "candidate_evidence_statuses", {}
    )
    terminal = {
        candidate: str(record.get("status"))
        for candidate, record in evidence_statuses.items()
        if isinstance(record, Mapping)
        and record.get("status") == "blocked-upstream-evidence"
    } if isinstance(evidence_statuses, Mapping) else {}
    eligible_families = {
        candidate for candidate in ("s2-single-waveguide", "s3-2x2")
        if terminal.get(candidate) != "blocked-upstream-evidence"
    }
    reused = _upstream_qualification_rows(selection, families=eligible_families)
    state = _recomputed_qualification_state(
        selection, reused, campaign_rows,
        candidate_terminal_statuses=terminal,
    )
    column_decisions = state["column_decisions"]
    matrices = state["matrix_records"]
    initial_columns_passed = (
        terminal.get("s3-2x2") != "blocked-upstream-evidence"
        and set(matrices) == {18, 22}
        and all(
            decision.get("status") == "accepted"
            and decision.get("converged") is True
            for decision in column_decisions.values()
        )
        and len(column_decisions) == len(PORT_ORDER)
    )
    third_tasks = (
        rank_third_grid_tasks(column_decisions, selection)
        if initial_columns_passed else []
    )
    for task in third_tasks:
        write_json(
            Path(output) / "inputs" / "third-grid" /
            f"{task.active_input}-R{task.resolution}.json",
            task.record,
        )
    if third_tasks:
        execute_tasks(output, manifest_path, third_tasks, solve_task)
        _execute_eligible_retries(output, manifest_path, selection, solve_task)
        campaign_rows = reconcile_claim_rows(output, _campaign_rows(output))
        state = _recomputed_qualification_state(
            selection, reused, campaign_rows,
            candidate_terminal_statuses=terminal,
        )
    write_json(Path(output) / "qualification-analysis.json", state)
    return state


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _recomputed_qualification_state(
    selection: Mapping[str, Any], reused: list[dict[str, Any]],
    campaign_rows: list[dict[str, Any]],
    candidate_terminal_statuses: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Derive publication conclusions afresh from verified normalized rows only."""
    latest = _latest_rows(campaign_rows)
    terminal = dict(candidate_terminal_statuses or {})
    taper_latest = [
        row for row in latest if row.get("family_id") == "s2-single-waveguide"
        and row.get("active_input") == "out"
    ]
    coupler_latest = [
        row for row in latest if row.get("family_id") == "s3-2x2"
        and row.get("active_input") in {"b_in", "a_out", "b_out"}
    ]
    if terminal.get("s2-single-waveguide") != "blocked-upstream-evidence" and any(
        row.get("status") == "failed" for row in taper_latest
    ):
        terminal["s2-single-waveguide"] = "failed"
    if terminal.get("s3-2x2") != "blocked-upstream-evidence" and any(
        row.get("status") == "failed" for row in coupler_latest
    ):
        terminal["s3-2x2"] = "failed"

    pair_rows: dict[int, list[dict[str, Any]]] = {18: [], 22: []}
    column_decisions: dict[str, dict[str, Any]] = {}
    raw_matrices: dict[int, dict[str, Any]] = {}
    if terminal.get("s3-2x2") not in {"blocked-upstream-evidence", "failed"}:
        s3_rows = [
            row for row in reused + latest if row.get("family_id") == "s3-2x2"
        ]
        for port in PORT_ORDER:
            low = next((
                row for row in s3_rows if row.get("active_input") == port
                and int(row.get("resolution", -1)) == 18
            ), None)
            high = next((
                row for row in s3_rows if row.get("active_input") == port
                and int(row.get("resolution", -1)) == 22
            ), None)
            if low is None or high is None:
                column_decisions[port] = {
                    "status": "failed", "converged": False,
                    "measurement_valid": False,
                    "failure_reasons": ["required R18/R22 column evidence is absent"],
                }
                terminal["s3-2x2"] = "failed"
                continue
            low, high, decision = _apply_s3_pair_evidence(low, high)
            pair_rows[18].append(low)
            pair_rows[22].append(high)
            column_decisions[port] = decision
        if terminal.get("s3-2x2") != "failed":
            for resolution in (18, 22):
                try:
                    raw_matrices[resolution] = assemble_grid_s_matrix(
                        pair_rows[resolution], resolution,
                    )
                except (KeyError, TypeError, ValueError) as error:
                    for decision in column_decisions.values():
                        decision.setdefault("failure_reasons", []).append(
                            f"R{resolution} matrix assembly failed: {error}"
                        )
                        decision["converged"] = False
                        if decision.get("status") == "accepted":
                            decision["status"] = "measurement-invalid"
            if 22 in raw_matrices:
                for port, score in reciprocity_contributions(raw_matrices[22]).items():
                    column_decisions[port]["reciprocity_score"] = score
    matrices_passed = (
        set(raw_matrices) == {18, 22}
        and all(record["diagnostics"].get("passed") is True for record in raw_matrices.values())
    )
    columns_passed = matrices_passed and all(
        decision.get("status") == "accepted" and decision.get("converged") is True
        for decision in column_decisions.values()
    )
    for port in ("b_in", "a_out", "b_out"):
        third = next((
            row for row in latest
            if row.get("family_id") == "s3-2x2" and row.get("active_input") == port
            and int(row.get("resolution", -1)) == 14
        ), None)
        if third is not None and pair_rows[18]:
            r18 = next(
                row for row in pair_rows[18] if row.get("active_input") == port
            )
            _low, _high, third_decision = _apply_s3_pair_evidence(third, r18)
            column_decisions[port]["third_grid_decision"] = third_decision
    reverse_decision: dict[str, Any] | None = None
    if terminal.get("s2-single-waveguide") not in {"blocked-upstream-evidence", "failed"}:
        taper_forward = next((
            row for row in reused if row.get("family_id") == "s2-single-waveguide"
            and row.get("active_input") == "in" and row.get("condition") == "R22"
        ), None)
        taper_reverse = next((
            row for row in latest if row.get("family_id") == "s2-single-waveguide"
            and row.get("active_input") == "out"
            and int(row.get("resolution", -1)) == 22
        ), None)
        if taper_forward is None or taper_reverse is None:
            terminal["s2-single-waveguide"] = "failed"
        else:
            reverse_decision = _taper_reverse_decision_with_overlap(
                taper_forward, taper_reverse,
            )
    if terminal.get("s2-single-waveguide") == "failed" and reverse_decision is None:
        reverse_decision = {
            "status": "failed", "passed": False,
            "failure_reasons": ["reverse solver invocation failed after permitted retries"],
            "scope": "R22 mapped-port reciprocal single-waveguide propagation",
        }
    third_grids_passed = all(
        decision.get("third_grid_decision", {}).get("status", "accepted") == "accepted"
        for decision in column_decisions.values()
    )
    taper_case = str(selection["candidates"]["s2-single-waveguide"]["case_id"])
    coupler_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    taper_ofat = False
    coupler_ofat = False
    if terminal.get("s2-single-waveguide") != "blocked-upstream-evidence":
        taper_ofat = _ofat_passed(read_json(S2_SUMMARY), taper_case)
    if terminal.get("s3-2x2") != "blocked-upstream-evidence":
        coupler_ofat = _ofat_passed(read_json(S3_SUMMARY), coupler_case)
    candidate_decisions = evaluate_qualification(
        taper_ofat_passed=taper_ofat,
        taper_reverse_passed=(
            reverse_decision.get("passed") is True
            if isinstance(reverse_decision, Mapping) else False
        ),
        coupler_ofat_passed=coupler_ofat,
        coupler_columns_converged=columns_passed and third_grids_passed,
        matrix_diagnostics_passed=matrices_passed,
        taper_reverse_status=(
            str(reverse_decision.get("status", ""))
            if isinstance(reverse_decision, Mapping) else None
        ),
        candidate_terminal_statuses=terminal,
    )
    if reverse_decision is not None:
        candidate_decisions["s2-single-waveguide"]["reverse_decision"] = reverse_decision
    return {
        "rows": reused + campaign_rows,
        "column_decisions": column_decisions,
        "matrix_records": {
            resolution: _serializable_matrix_record(record)
            for resolution, record in raw_matrices.items()
        },
        "candidate_decisions": candidate_decisions,
    }


def _verified_publication_state(
    output: Path, selection: Mapping[str, Any], rows: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Bind publication to frozen reuse rows and completed durable S5 claims."""
    claim_root = Path(output) / "invocation-claims"
    if not claim_root.is_dir():
        raise RuntimeError("publication requires durable invocation claims")
    campaign_rows = _publication_claim_rows(Path(output))
    evidence_provenance = audit_terminal_evidence(Path(output), selection)
    reuse_audit = verify_reuse_ledger(selection)
    status_audit = _upstream_status_audit(selection)
    candidate_evidence = _candidate_evidence_statuses(reuse_audit, status_audit)
    eligible_families = {
        candidate for candidate, record in candidate_evidence.items()
        if record.get("status") == "eligible"
    }
    if not eligible_families:
        raise RuntimeError("S5 upstream evidence corruption blocks every publication path")
    reused = _upstream_qualification_rows(selection, families=eligible_families)
    expected = reused + campaign_rows
    supplied = [dict(row) for row in rows]
    expected_by_key = {_claim_row_key(row): row for row in expected}
    supplied_by_key = {_claim_row_key(row): row for row in supplied}
    if set(supplied_by_key) != set(expected_by_key):
        raise RuntimeError("supplied publication rows differ from verified frozen/claim rows")
    for key, expected_row in expected_by_key.items():
        if _canonical_json(supplied_by_key[key]) != _canonical_json(expected_row):
            raise RuntimeError("supplied publication row differs from verified frozen/claim row")
    terminal = {
        candidate: "blocked-upstream-evidence"
        for candidate, record in candidate_evidence.items()
        if record.get("status") == "blocked-upstream-evidence"
    }
    state = _recomputed_qualification_state(
        selection, reused, campaign_rows,
        candidate_terminal_statuses=terminal,
    )
    state["evidence_provenance"] = evidence_provenance
    return state


def _finite_matrix(values: object, *, size: int = 4) -> bool:
    return (
        isinstance(values, list)
        and len(values) == size
        and all(
            isinstance(row, list)
            and len(row) == size
            and all(_finite_number(value) is not None for value in row)
            for row in values
        )
    )


def _matrix_unavailable_reason(record: object) -> str | None:
    if not isinstance(record, Mapping):
        return "matrix record is unavailable"
    if record.get("port_order") != PORT_ORDER:
        return "matrix port order is missing or differs from the frozen physical-port order"
    for name in ("matrix_real", "matrix_imag", "matrix_magnitude", "matrix_phase_rad"):
        if not _finite_matrix(record.get(name)):
            return f"{name} is missing or not a finite 4 by 4 stored matrix"
    diagnostics = record.get("diagnostics")
    if not isinstance(diagnostics, Mapping):
        return "matrix diagnostics are missing or malformed"
    for name in (
        "maximum_singular_value", "maximum_power_reciprocity_difference",
        "maximum_complex_reciprocity_difference",
    ):
        if _finite_number(diagnostics.get(name)) is None:
            return f"matrix diagnostics lack finite {name}"
    return None


def _row_source_references(rows: list[Mapping[str, Any]]) -> tuple[list[str], list[str]]:
    """Return only explicit bundle paths/fingerprints retained on normalized rows."""
    paths: set[str] = set()
    fingerprints: set[str] = set()
    for row in rows:
        result_directory = row.get("result_directory")
        if isinstance(result_directory, str) and result_directory:
            paths.add(str(Path(result_directory) / "manifest.json"))
        for name in ("bundle_fingerprint", "fingerprint"):
            value = row.get(name)
            if isinstance(value, str) and value:
                fingerprints.add(value)
    return sorted(paths), sorted(fingerprints)


def _plot_entry(
    output: Path,
    path: Path,
    *,
    semantic_description: str,
    units: str,
    rows: list[Mapping[str, Any]],
) -> dict[str, Any]:
    bundle_paths, fingerprints = _row_source_references(rows)
    return {
        "path": str(path.relative_to(output)),
        "output_root": str(output.resolve()),
        "sha256": sha256_file(path),
        "semantic_description": semantic_description,
        "units": units,
        "source_bundle_paths": bundle_paths,
        "source_fingerprints": fingerprints,
    }


def _unavailable_plot(
    name: str, *, semantic_description: str, units: str, reason: str,
    rows: list[Mapping[str, Any]],
) -> dict[str, Any]:
    bundle_paths, fingerprints = _row_source_references(rows)
    return {
        "path": f"plots/{name}",
        "semantic_description": semantic_description,
        "units": units,
        "source_bundle_paths": bundle_paths,
        "source_fingerprints": fingerprints,
        "unavailable_reason": reason,
    }


def _save_figure_atomic(figure: Any, path: Path) -> None:
    """Never expose a partially encoded PNG to the inventory verifier."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.stem + ".tmp" + path.suffix)
    try:
        figure.savefig(temporary, dpi=160, bbox_inches="tight")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _validated_stored_field(row: Mapping[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Load a field only when its source bundle declares and still hashes it."""
    result_directory = row.get("result_directory")
    if not isinstance(result_directory, str) or not result_directory:
        return None, "normalized row has no stored result bundle"
    bundle = Path(result_directory)
    manifest_path = bundle / "manifest.json"
    field_path = bundle / "fields.npz"
    if not manifest_path.is_file() or not field_path.is_file():
        return None, "stored field bundle or fields.npz is missing"
    try:
        manifest = read_json(manifest_path)
        declared = {
            str(item["path"]): str(item["sha256"])
            for item in manifest["files"]
            if isinstance(item, Mapping)
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        return None, f"stored field manifest is invalid: {type(error).__name__}"
    expected_hash = declared.get("fields.npz")
    if expected_hash is None or sha256_file(field_path) != expected_hash:
        return None, "stored fields.npz is not hash-verified by its bundle manifest"
    try:
        import numpy as np

        with np.load(field_path, allow_pickle=False) as archive:
            required = {"x", "y", "ez"}
            if not required <= set(archive.files):
                return None, "stored fields.npz lacks explicit x, y, or ez arrays"
            x = archive["x"]
            y = archive["y"]
            ez = archive["ez"]
        if (
            x.ndim != 1 or y.ndim != 1 or ez.shape != (len(x), len(y))
            or not np.isfinite(x).all() or not np.isfinite(y).all()
            or not np.isfinite(np.abs(ez)).all()
        ):
            return None, "stored field arrays have an unsupported or non-finite shape"
        return {"x": x, "y": y, "magnitude": np.abs(ez)}, None
    except (OSError, ValueError, KeyError) as error:
        return None, f"stored fields.npz cannot be read safely: {type(error).__name__}"


def _render_candidate_field_comparison(
    output: Path, rows: list[Mapping[str, Any]], plt: Any,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    selected: list[tuple[str, Mapping[str, Any], dict[str, Any]]] = []
    for family, active_input, resolution in (
        ("s2-single-waveguide", "in", 22),
        ("s3-2x2", "a_in", 22),
    ):
        row = next((
            candidate for candidate in rows
            if candidate.get("family_id") == family
            and candidate.get("active_input") == active_input
            and int(candidate.get("resolution", -1)) == resolution
            and candidate.get("status") in {"accepted", "rejected-physics"}
        ), None)
        if row is None:
            return None, _unavailable_plot(
                "candidate-field-comparison.png",
                semantic_description="Stored |Ez| comparison for the two frozen candidates",
                units="electric-field amplitude (solver units)",
                reason=f"no verified {family} {active_input} R{resolution} row is available",
                rows=rows,
            )
        field, reason = _validated_stored_field(row)
        if field is None:
            return None, _unavailable_plot(
                "candidate-field-comparison.png",
                semantic_description="Stored |Ez| comparison for the two frozen candidates",
                units="electric-field amplitude (solver units)",
                reason=reason or "stored candidate field is unavailable",
                rows=rows,
            )
        selected.append((family, row, field))
    figure, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    for axis, (family, row, field) in zip(axes, selected):
        image = axis.pcolormesh(field["x"], field["y"], field["magnitude"].T, shading="auto")
        figure.colorbar(image, ax=axis, label="|Ez| (solver units)")
        axis.set_title(f"{family}: {row['active_input']} R{row['resolution']}")
        axis.set_xlabel("x (µm)")
        axis.set_ylabel("y (µm)")
    path = output / "plots" / "candidate-field-comparison.png"
    _save_figure_atomic(figure, path)
    plt.close(figure)
    return _plot_entry(
        output, path,
        semantic_description="Hash-verified stored |Ez| field comparison for the two frozen candidates",
        units="electric-field amplitude (solver units); axes in µm",
        rows=rows,
    ), None


def _ofat_change_rows(rows: list[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], str | None]:
    metrics_by_family = {
        "s2-single-waveguide": (
            "total_transmission", "reflectance", "mode_purity",
            "power_balance_residual", "field_decay_ratio", "insertion_loss_db",
        ),
        "s3-2x2": (
            "total_transmission", "reflectance", "mode_purity",
            "power_balance_residual", "field_decay_ratio", "insertion_loss_db",
            "normalized_imbalance",
        ),
    }
    authoritative_checks = _ofat_authoritative_checks()
    result: list[dict[str, Any]] = []

    def unavailable(
        family: str, condition: str, metric: str, resolution: int, reason: str,
    ) -> None:
        result.append({
            "family": family, "condition": condition, "metric": metric,
            "resolution": resolution, "baseline_resolution": resolution,
            "change": None, "available": False, "unavailable_reason": reason,
        })

    def fractions(row: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
        if not isinstance(row, Mapping):
            return None
        value = row.get("split_fractions", row.get("splitting_fractions"))
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return None
        return value if isinstance(value, Mapping) else None

    for family, case_id, baseline_condition, resolution, conditions in (
        ("s2-single-waveguide", "s2-symmetric-taper", "R18", 18, S2_OFAT_CONDITIONS),
        ("s3-2x2", "s3-varying-gap-coupler", "grid", 22, S3_OFAT_CONDITIONS),
    ):
        family_rows = [
            row for row in rows
            if row.get("family_id") == family and row.get("case_id") == case_id
        ]
        baseline = next((
            row for row in family_rows
            if row.get("condition") == baseline_condition
            and int(row.get("resolution", -1)) == resolution
            and row.get("status") in {"accepted", "rejected-physics"}
        ), None)
        for condition in conditions:
            row = next((
                candidate for candidate in family_rows
                if candidate.get("condition") == condition
                and int(candidate.get("resolution", -1)) == resolution
                and candidate.get("status") in {"accepted", "rejected-physics"}
            ), None)
            for metric in metrics_by_family[family]:
                baseline_value = _finite_number(baseline.get(metric)) if baseline else None
                observed = _finite_number(row.get(metric)) if row else None
                if baseline_value is None or observed is None:
                    unavailable(
                        family, condition, metric, resolution,
                        f"required {metric} is missing or non-finite in the verified OFAT evidence",
                    )
                    continue
                result.append({
                    "family": family, "condition": condition, "metric": metric,
                    "resolution": resolution, "baseline_resolution": resolution,
                    "change": observed - baseline_value, "available": True,
                })
            phase_audit = authoritative_checks.get((family, condition))
            phase = _finite_number(phase_audit.get("corrected_phase_drift_rad")) if isinstance(phase_audit, Mapping) else None
            if phase is None:
                unavailable(
                    family, condition, "corrected_phase_drift_rad", resolution,
                    "authoritative corrected_phase_drift_rad is missing or non-finite",
                )
            else:
                result.append({
                    "family": family, "condition": condition,
                    "metric": "corrected_phase_drift_rad", "resolution": resolution,
                    "baseline_resolution": resolution, "change": phase,
                    "available": True, "source": "authoritative upstream OFAT audit",
                })
            if family != "s3-2x2":
                continue
            left_splits, right_splits = fractions(baseline), fractions(row)
            channels = _coupler_split_fraction_channels()
            if left_splits is None or right_splits is None:
                for channel in channels:
                    unavailable(
                        family, condition, f"split_fraction:{channel}", resolution,
                        f"required coupler split fraction {channel} is missing or malformed",
                    )
                continue
            for channel in channels:
                left, right = _finite_number(left_splits.get(channel)), _finite_number(right_splits.get(channel))
                if left is None or right is None:
                    unavailable(
                        family, condition, f"split_fraction:{channel}", resolution,
                        f"required coupler split fraction {channel} is missing or non-finite",
                    )
                else:
                    result.append({
                        "family": family, "condition": condition, "metric": f"split_fraction:{channel}",
                        "resolution": resolution, "baseline_resolution": resolution,
                        "change": right - left, "available": True,
                    })
    return result, None


def _ofat_metric_threshold(metric: str, condition: str) -> tuple[float, str] | None:
    sampling = condition.startswith("sampling-")
    if metric == "insertion_loss_db":
        return (0.01 if sampling else 0.02), "dB"
    if metric == "corrected_phase_drift_rad":
        return 0.05, "rad"
    if (
        metric in {
            "field_decay_ratio", "total_transmission", "reflectance",
            "mode_purity", "power_balance_residual", "normalized_imbalance",
            "split_fraction",
        }
        or metric.startswith("split_fraction:")
    ):
        return (0.01 if sampling else 0.02), "dimensionless"
    return None


def _ofat_plot_groups(
    changes: list[Mapping[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Group OFAT evidence into comparable threshold-normalized small multiples."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for source in changes:
        family = str(source.get("family", ""))
        condition = str(source.get("condition", ""))
        metric = str(source.get("metric", ""))
        change = _finite_number(source.get("change"))
        threshold = _ofat_metric_threshold(metric, condition)
        if not family or change is None or threshold is None:
            continue
        limit, units = threshold
        groups.setdefault((family, metric), []).append({
            **dict(source),
            "absolute_change": abs(change),
            "threshold": limit,
            "native_units": units,
            "threshold_utilization": abs(change) / limit,
        })
    return {key: value for key, value in sorted(groups.items())}


def _write_qualification_plots(
    output: Path, *, rows: list[Mapping[str, Any]],
    column_decisions: Mapping[str, Mapping[str, Any]],
    matrix_records: Mapping[int, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Render only from supplied normalized evidence, recording honest absences."""
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    output = Path(output).resolve()
    plots: list[dict[str, Any]] = []
    unavailable: list[dict[str, Any]] = []
    utilization = _gate_utilization_rows(_gate_rows(rows, {}, column_decisions, matrix_records))
    if utilization:
            labels = [item["label"] for item in utilization]
            values = [item["utilization"] for item in utilization]
            figure, axis = plt.subplots(figsize=(max(8, len(labels) * 0.45), 4), constrained_layout=True)
            axis.bar(range(len(labels)), values, color=["#2a9d8f" if value <= 1 else "#e76f51" for value in values])
            axis.axhline(1.0, color="black", linewidth=1)
            axis.set_xticks(range(len(labels)), labels, rotation=90, fontsize=7)
            axis.set_ylabel("observed / upper limit; lower limit / observed")
            axis.set_title("S5 numeric gate utilization (≤1 passes; lower limits inverted)")
            path = output / "plots" / "gate-utilization.png"
            _save_figure_atomic(figure, path)
            plt.close(figure)
            plots.append(_plot_entry(
                output, path,
                semantic_description="Numeric threshold-utilization ratios for physical, convergence, OFAT, passivity, and reciprocity gates",
                units="dimensionless utilization ratio (<=1 passes; lower limits inverted)", rows=rows,
            ))
    else:
        unavailable.append(_unavailable_plot(
            "gate-utilization.png", semantic_description="Numeric physical, convergence, OFAT, passivity, and reciprocity gate utilization",
            units="dimensionless threshold utilization", reason="no finite numeric gate observations are available", rows=rows,
        ))

    ofat_rows, ofat_reason = _ofat_change_rows(rows)
    ofat_groups = _ofat_plot_groups(ofat_rows)
    if ofat_reason is None and ofat_groups:
        column_count = 3
        row_count = math.ceil(len(ofat_groups) / column_count)
        figure, axes = plt.subplots(
            row_count, column_count,
            figsize=(15, max(5, 3.15 * row_count)),
            constrained_layout=True, squeeze=False,
        )
        for axis, ((family, metric), items) in zip(axes.flat, ofat_groups.items()):
            values = [float(item["threshold_utilization"]) for item in items]
            labels = [str(item["condition"]) for item in items]
            axis.bar(
                range(len(items)), values,
                color=["#2a9d8f" if value <= 1.0 else "#e76f51" for value in values],
            )
            axis.axhline(1.0, color="black", linewidth=0.9, linestyle="--")
            axis.set_xticks(range(len(items)), labels, rotation=45, ha="right", fontsize=7)
            axis.set_ylabel("|change| / gate", fontsize=8)
            short_family = "taper" if family == "s2-single-waveguide" else "coupler"
            axis.set_title(f"{short_family}: {metric}", fontsize=9)
            axis.grid(axis="y", alpha=0.2)
        for axis in list(axes.flat)[len(ofat_groups):]:
            axis.set_visible(False)
        figure.suptitle(
            "S5 OFAT changes by family and metric (threshold utilization; ≤1 passes)",
            fontsize=13,
        )
        path = output / "plots" / "ofat-metric-changes.png"
        _save_figure_atomic(figure, path)
        plt.close(figure)
        plots.append(_plot_entry(
            output, path,
            semantic_description="Threshold-normalized OFAT metric changes faceted into readable family/metric small multiples",
            units="dimensionless absolute-change/gate-threshold utilization (<=1 passes); native metric identity in each facet",
            rows=rows,
        ))
    else:
        unavailable.append(_unavailable_plot(
            "ofat-metric-changes.png", semantic_description="OFAT metric changes from central evidence",
            units="dimensionless threshold utilization",
            reason=ofat_reason or "no finite threshold-normalizable OFAT metric changes are available",
            rows=rows,
        ))

    field_plot, field_unavailable = _render_candidate_field_comparison(output, rows, plt)
    if field_plot is not None:
        plots.append(field_plot)
    if field_unavailable is not None:
        unavailable.append(field_unavailable)

    valid_matrices: dict[int, Mapping[str, Any]] = {}
    for resolution in (18, 22):
        record = matrix_records.get(resolution)
        reason = _matrix_unavailable_reason(record)
        if reason is not None:
            unavailable.extend([
                _unavailable_plot(
                    f"s-matrix-R{resolution}-magnitude.png",
                    semantic_description=f"R{resolution} physical-port band-1 S-matrix magnitude",
                    units="complex-amplitude magnitude", reason=reason, rows=rows,
                ),
                _unavailable_plot(
                    f"s-matrix-R{resolution}-phase.png",
                    semantic_description=f"R{resolution} physical-port band-1 S-matrix phase",
                    units="rad", reason=reason, rows=rows,
                ),
            ])
            continue
        valid_matrices[resolution] = record
        for field, suffix, title, units, cmap in (
            ("matrix_magnitude", "magnitude", "magnitude", "complex-amplitude magnitude", "viridis"),
            ("matrix_phase_rad", "phase", "phase", "rad", "twilight"),
        ):
            figure, axis = plt.subplots(figsize=(5, 4), constrained_layout=True)
            image = axis.imshow(record[field], cmap=cmap, aspect="equal")
            figure.colorbar(image, ax=axis, label=units)
            axis.set_xticks(range(4), PORT_ORDER, rotation=45, ha="right")
            axis.set_yticks(range(4), PORT_ORDER)
            axis.set_xlabel("active input (source column)")
            axis.set_ylabel("physical output (row)")
            axis.set_title(f"R{resolution} physical-port band-1 S {title}")
            path = output / "plots" / f"s-matrix-R{resolution}-{suffix}.png"
            _save_figure_atomic(figure, path)
            plt.close(figure)
            plots.append(_plot_entry(
                output, path,
                semantic_description=f"R{resolution} physical-port band-1 common-gauge S-matrix {title}",
                units=units, rows=rows,
            ))

    if valid_matrices:
        resolutions = sorted(valid_matrices)
        singular_values = [
            _finite_number(valid_matrices[resolution].get("diagnostics", {}).get("maximum_singular_value"))
            for resolution in resolutions
        ]
        if all(value is not None for value in singular_values):
            figure, axis = plt.subplots(figsize=(6, 4), constrained_layout=True)
            axis.bar([f"R{resolution}" for resolution in resolutions], singular_values, color="#6a4c93")
            axis.axhline(PHYSICAL_LIMITS["maximum_singular_value"], color="black", linestyle="--", label="gate 1.02")
            axis.set_ylabel("maximum singular value (dimensionless)")
            axis.set_title("Passivity diagnostic by stored S-matrix grid")
            axis.legend()
            path = output / "plots" / "passivity-diagnostics.png"
            _save_figure_atomic(figure, path)
            plt.close(figure)
            plots.append(_plot_entry(
                output, path, semantic_description="Maximum singular-value passivity diagnostic",
                units="dimensionless", rows=rows,
            ))
        else:
            unavailable.append(_unavailable_plot(
                "passivity-diagnostics.png", semantic_description="Maximum singular-value passivity diagnostic",
                units="dimensionless", reason="stored matrix diagnostics lack finite maximum singular values", rows=rows,
            ))
        diagnostic_keys = (
            ("maximum_power_reciprocity_difference", "power reciprocity"),
            ("maximum_complex_reciprocity_difference", "complex reciprocity"),
        )
        reciprocal_values = [
            [
                _finite_number(valid_matrices[resolution].get("diagnostics", {}).get(key))
                for resolution in resolutions
            ]
            for key, _label in diagnostic_keys
        ]
        if all(value is not None for values in reciprocal_values for value in values):
            figure, axis = plt.subplots(figsize=(7, 4), constrained_layout=True)
            locations = list(range(len(resolutions)))
            width = 0.35
            for index, (values, (_key, label)) in enumerate(zip(reciprocal_values, diagnostic_keys)):
                axis.bar([location + (index - 0.5) * width for location in locations], values, width, label=label)
            axis.axhline(PHYSICAL_LIMITS["power_reciprocity_difference"], color="black", linestyle="--", label="power gate 0.02")
            axis.axhline(PHYSICAL_LIMITS["complex_reciprocity_difference"], color="black", linestyle=":", label="complex gate 0.02")
            axis.set_xticks(locations, [f"R{resolution}" for resolution in resolutions])
            axis.set_ylabel("maximum reciprocity difference (dimensionless)")
            axis.set_title("Reciprocity diagnostics by stored S-matrix grid")
            axis.legend()
            path = output / "plots" / "reciprocity-diagnostics.png"
            _save_figure_atomic(figure, path)
            plt.close(figure)
            plots.append(_plot_entry(
                output, path, semantic_description="Power and common-gauge complex reciprocity diagnostics",
                units="dimensionless", rows=rows,
            ))
        else:
            unavailable.append(_unavailable_plot(
                "reciprocity-diagnostics.png", semantic_description="Power and common-gauge complex reciprocity diagnostics",
                units="dimensionless", reason="stored matrix diagnostics lack finite reciprocity differences", rows=rows,
            ))
    else:
        unavailable.extend([
            _unavailable_plot(
                "passivity-diagnostics.png", semantic_description="Maximum singular-value passivity diagnostic",
                units="dimensionless", reason="no finite stored S matrix is available", rows=rows,
            ),
            _unavailable_plot(
                "reciprocity-diagnostics.png", semantic_description="Power and common-gauge complex reciprocity diagnostics",
                units="dimensionless", reason="no finite stored S matrix is available", rows=rows,
            ),
        ])
    return plots, unavailable


def write_qualification_plots(
    output: Path, *, rows: list[Mapping[str, Any]],
    column_decisions: Mapping[str, Mapping[str, Any]],
    matrix_records: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Render hashable S5 plots and return only concrete, verifiable PNG records."""
    plots, _unavailable = _write_qualification_plots(
        output, rows=rows, column_decisions=column_decisions,
        matrix_records=matrix_records,
    )
    return plots


def _gate_utilization_rows(gates: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize numeric gate observations so plots expose margin, not booleans."""
    result: list[dict[str, Any]] = []
    for gate in gates:
        observed = _finite_number(gate.get("observed_value_or_change"))
        threshold = str(gate.get("threshold", ""))
        parts = threshold.split()
        if observed is None or len(parts) != 2 or parts[0] not in {"<=", ">="}:
            continue
        limit = _finite_number(parts[1])
        if limit is None or limit <= 0:
            continue
        direction = "upper" if parts[0] == "<=" else "lower"
        utilization = observed / limit if direction == "upper" else limit / observed if observed > 0 else math.inf
        result.append({
            "label": f"{gate.get('condition_or_column', '')}: {gate.get('gate_metric', '')}",
            "utilization": utilization,
            "direction": direction,
        })
    return result


def _gate_rows(
    rows: list[Mapping[str, Any]],
    candidate_decisions: Mapping[str, Mapping[str, Any]],
    column_decisions: Mapping[str, Mapping[str, Any]],
    matrix_records: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    gates: list[dict[str, Any]] = []
    def add(
        candidate: str, condition: str, metric: str, value: object,
        threshold: str, units: str, source: str,
        scope: str = "intended-input",
    ) -> None:
        number = _finite_number(value)
        if number is None:
            passed = None
        elif threshold.startswith("<= "):
            passed = number <= float(threshold.split()[1])
        elif threshold.startswith(">= "):
            passed = number >= float(threshold.split()[1])
        else:
            passed = None
        gates.append({
            "candidate": candidate, "condition_or_column": condition,
            "gate_metric": metric, "observed_value_or_change": str(value),
            "threshold": threshold, "units": units, "source_reference": source,
            "scope": scope,
            "status": "passed" if passed is True else "failed" if passed is False else "unavailable",
        })
    def add_status(
        candidate: str, condition: str, metric: str, observed: object,
        threshold: str, units: str, source: str, passed: bool | None,
        scope: str = "intended-input",
    ) -> None:
        gates.append({
            "candidate": candidate, "condition_or_column": condition,
            "gate_metric": metric,
            "observed_value_or_change": str(observed),
            "threshold": threshold, "units": units,
            "source_reference": source, "scope": scope,
            "status": "passed" if passed is True else "failed" if passed is False else "unavailable",
        })
    def row_scope(row: Mapping[str, Any]) -> str:
        family = str(row.get("family_id", ""))
        condition = str(row.get("condition", ""))
        active_input = str(row.get("active_input", ""))
        if condition in {*S2_OFAT_CONDITIONS, *S3_OFAT_CONDITIONS}:
            return "OFAT"
        if family == "s2-single-waveguide" and active_input == "out":
            return "reverse/diagnostic"
        if family == "s3-2x2" and active_input != "a_in":
            return "matrix-column"
        return "intended-input"

    def all_true(values: list[object]) -> bool | None:
        return all(value is True for value in values) if all(
            isinstance(value, bool) for value in values
        ) else None
    def modal_coverage(row: Mapping[str, Any]) -> bool | None:
        expected = row.get("expected_physical_ports")
        ledgers = row.get("port_modal_ledgers")
        if (
            not isinstance(expected, (list, tuple))
            or not expected
            or not isinstance(ledgers, Mapping)
        ):
            return None
        values = [
            ledgers.get(port, {}).get("coverage_consistent")
            if isinstance(ledgers.get(port), Mapping) else None
            for port in expected
        ]
        return all_true(values)
    for port in PORT_ORDER:
        decision = column_decisions.get(port)
        if not isinstance(decision, Mapping):
            continue
        measurement_valid = decision.get("measurement_valid")
        add_status(
            "s3-2x2", port, "measurement validity", measurement_valid,
            "== true", "boolean", f"column_decisions.{port}.measurement_valid",
            measurement_valid if isinstance(measurement_valid, bool) else None,
            "matrix-column",
        )
        for field, threshold, units in (
            ("corrected_phase_drift_rad", "<= 0.05", "rad"),
            ("field_overlap", ">= 0.98", "dimensionless"),
            ("reciprocity_score", "<= 0.02", "dimensionless"),
        ):
            value = decision.get(field)
            if value is None:
                continue
            add(
                "s3-2x2", port, field, value, threshold, units,
                f"column_decisions.{port}", "matrix-column",
            )
        low = next((
            row for row in rows if row.get("family_id") == "s3-2x2"
            and row.get("active_input") == port and int(row.get("resolution", -1)) == 18
        ), None)
        high = next((
            row for row in rows if row.get("family_id") == "s3-2x2"
            and row.get("active_input") == port and int(row.get("resolution", -1)) == 22
            and (port != "a_in" or row.get("condition") == "grid")
        ), None)
        if isinstance(low, Mapping) and isinstance(high, Mapping):
            low_coverage, high_coverage = modal_coverage(low), modal_coverage(high)
            for resolution, coverage in ((18, low_coverage), (22, high_coverage)):
                add_status(
                    "s3-2x2", port, f"R{resolution} modal coverage", coverage,
                    "== true for every frozen physical-port ledger", "boolean",
                    f"verified R{resolution} normalized row port_modal_ledgers",
                    coverage,
                    "matrix-column",
                )
            signatures = (low.get("channel_signature"), high.get("channel_signature"))
            identity_valid = (
                signatures[0] == signatures[1]
                if all(isinstance(value, str) and value for value in signatures)
                else None
            )
            add_status(
                "s3-2x2", port, "R18/R22 channel identity",
                "matching" if identity_valid is True else "different" if identity_valid is False else "unavailable",
                "identical nonempty R18/R22 channel signatures", "sha256 identity",
                "verified R18/R22 normalized row channel_signature", identity_valid,
                "matrix-column",
            )
            purity_usable = all_true([
                low.get("mode_purity_usable"), high.get("mode_purity_usable"),
            ])
            add_status(
                "s3-2x2", port, "corrected mode-purity usability", purity_usable,
                "== true at R18 and R22", "boolean",
                "verified R18/R22 normalized rows mode_purity_usable", purity_usable,
                "matrix-column",
            )
            nonnegative_flux = all_true([
                low.get("nonnegative_reflection_accepted"),
                low.get("nonnegative_output_fluxes_accepted"),
                high.get("nonnegative_reflection_accepted"),
                high.get("nonnegative_output_fluxes_accepted"),
            ])
            add_status(
                "s3-2x2", port, "nonnegative flux", nonnegative_flux,
                "reflection and output-flux audits true at R18 and R22", "boolean",
                "verified R18/R22 normalized row flux-sign audits", nonnegative_flux,
                "matrix-column",
            )
            for field, threshold in GRID_LIMITS.items():
                if field == "split_fraction":
                    left, right = low.get("split_fractions"), high.get("split_fractions")
                    if isinstance(left, Mapping) and isinstance(right, Mapping):
                        for channel in sorted(set(left) & set(right)):
                            a, b = _finite_number(left[channel]), _finite_number(right[channel])
                            if a is not None and b is not None:
                                add(
                                    "s3-2x2", port,
                                    f"split fraction {channel} grid change", abs(b - a),
                                    f"<= {threshold}", "dimensionless",
                                    "verified R18/R22 rows", "matrix-column",
                                )
                    continue
                a, b = _finite_number(low.get(field)), _finite_number(high.get(field))
                if a is not None and b is not None:
                    difference = abs(_wrapped_phase_difference(a, b)) if field == "corrected_phase_rad" else abs(b - a)
                    units = (
                        "rad" if field == "corrected_phase_rad"
                        else "dB" if field == "insertion_loss_db"
                        else "dimensionless"
                    )
                    add(
                        "s3-2x2", port, f"{field} grid change", difference,
                        f"<= {threshold}", units, "verified R18/R22 rows",
                        "matrix-column",
                    )
    for row in rows:
        family = str(row.get("family_id", ""))
        condition = f"{row.get('condition', '')}:R{row.get('resolution', '')}"
        scope = row_scope(row)
        for field, threshold, units in (
            ("power_balance_residual", "<= 0.02", "dimensionless"),
            ("mode_purity", ">= 0.95", "dimensionless"),
            ("field_decay_ratio", "<= 0.001", "dimensionless"),
        ):
            if field in row:
                add(
                    family, condition, field, row[field], threshold, units,
                    "normalized_row", scope,
                )
        if "power_overshoot" in row:
            add(
                family, condition, "no raw power overshoot",
                row["power_overshoot"], "<= 0.0", "dimensionless",
                "normalized_row", scope,
            )
    taper_forward = next((
        row for row in rows if row.get("family_id") == "s2-single-waveguide"
        and row.get("active_input") == "in" and row.get("condition") == "R22"
    ), None)
    taper_reverse = next((
        row for row in rows if row.get("family_id") == "s2-single-waveguide"
        and row.get("active_input") == "out" and int(row.get("resolution", -1)) == 22
    ), None)
    if isinstance(taper_forward, Mapping) and isinstance(taper_reverse, Mapping):
        reverse_from_rows = evaluate_reverse_taper(taper_forward, taper_reverse)
        reverse_status = reverse_from_rows.get("status")
        reverse_valid = (
            reverse_status != "measurement-invalid"
            if reverse_status in {
                "accepted", "grid-sensitive", "rejected-physics",
                "measurement-invalid",
            }
            else None
        )
        add_status(
            "s2-single-waveguide", "reverse R22", "measurement validity",
            reverse_status, "valid measurement evidence", "status",
            "verified reverse rows", reverse_valid, "reverse/diagnostic",
        )
        reverse_coverage = modal_coverage(taper_reverse)
        add_status(
            "s2-single-waveguide", "reverse R22", "R22 modal coverage",
            reverse_coverage, "== true for every frozen physical-port ledger", "boolean",
            "verified reverse R22 normalized row port_modal_ledgers", reverse_coverage,
            "reverse/diagnostic",
        )
        reverse_purity_usable = taper_reverse.get("mode_purity_usable")
        add_status(
            "s2-single-waveguide", "reverse R22", "corrected mode-purity usability",
            reverse_purity_usable, "== true", "boolean",
            "verified reverse R22 normalized row mode_purity_usable",
            reverse_purity_usable if isinstance(reverse_purity_usable, bool) else None,
            "reverse/diagnostic",
        )
        reverse_nonnegative_flux = all_true([
            taper_reverse.get("nonnegative_reflection_accepted"),
            taper_reverse.get("nonnegative_output_fluxes_accepted"),
        ])
        add_status(
            "s2-single-waveguide", "reverse R22", "nonnegative flux",
            reverse_nonnegative_flux, "reflection and output-flux audits true", "boolean",
            "verified reverse R22 normalized row flux-sign audits", reverse_nonnegative_flux,
            "reverse/diagnostic",
        )
        for field, threshold in (("power_reciprocity_difference", "<= 0.02"), ("reciprocal_propagation_error", "<= 0.02")):
            if field in reverse_from_rows:
                add(
                    "s2-single-waveguide", "reverse R22", field,
                    reverse_from_rows[field], threshold, "dimensionless",
                    "verified reverse rows", "reverse/diagnostic",
                )
    ofat_changes, _reason = _ofat_change_rows(rows)
    for change in ofat_changes:
        sampling = str(change["condition"]).startswith("sampling-")
        metric = str(change["metric"])
        if metric == "insertion_loss_db":
            threshold, units = (0.01 if sampling else 0.02), "dB"
        elif metric == "corrected_phase_drift_rad":
            threshold, units = 0.05, "rad"
        elif metric in {"field_decay_ratio", "total_transmission", "reflectance", "mode_purity", "power_balance_residual", "normalized_imbalance", "split_fraction"} or metric.startswith("split_fraction:"):
            threshold, units = (0.01 if sampling else 0.02), "dimensionless"
        else:
            continue
        unavailable_reason = change.get("unavailable_reason")
        value = _finite_number(change.get("change"))
        metric_label = f"OFAT {metric}" if metric == "corrected_phase_drift_rad" else f"OFAT {metric} change"
        source = str(change.get("source", "verified OFAT normalized rows"))
        if unavailable_reason:
            source = f"{source}; {unavailable_reason}"
        add(
            change["family"], f"{change['condition']}:R{change['resolution']}", metric_label,
            abs(value) if value is not None else "unavailable", f"<= {threshold}",
            units, source, "OFAT",
        )
    authoritative_checks = _ofat_authoritative_checks()
    for family, conditions in (
        ("s2-single-waveguide", S2_OFAT_CONDITIONS),
        ("s3-2x2", S3_OFAT_CONDITIONS),
    ):
        for condition in conditions:
            if not condition.startswith("sampling-"):
                continue
            check = authoritative_checks.get((family, condition))
            overlap = _finite_number(check.get("field_overlap")) if isinstance(check, Mapping) else None
            add(
                family, condition, "sampling field overlap",
                overlap if overlap is not None else "unavailable", ">= 0.99", "dimensionless",
                "upstream OFAT audit" if overlap is not None else "upstream OFAT audit; required field_overlap is missing or non-finite",
                "OFAT",
            )
    for resolution in (18, 22):
        record = matrix_records.get(resolution)
        if not isinstance(record, Mapping):
            continue
        diagnostics = record.get("diagnostics", {})
        if not isinstance(diagnostics, Mapping):
            continue
        for field, threshold in (
            ("maximum_singular_value", PHYSICAL_LIMITS["maximum_singular_value"]),
            ("maximum_power_reciprocity_difference", PHYSICAL_LIMITS["power_reciprocity_difference"]),
            ("maximum_complex_reciprocity_difference", PHYSICAL_LIMITS["complex_reciprocity_difference"]),
        ):
            value = _finite_number(diagnostics.get(field))
            if value is None:
                continue
            add(
                "s3-2x2", f"R{resolution}", field, value,
                f"<= {threshold}", "dimensionless",
                f"recomputed S matrix R{resolution}", "reverse/diagnostic",
            )
    for gate in gates:
        condition = str(gate["condition_or_column"]).split(":", 1)[0]
        check = authoritative_checks.get((str(gate["candidate"]), condition))
        if isinstance(check, Mapping) and check.get("passed") is not True:
            gate["status"] = "failed"
            gate["source_reference"] = str(gate["source_reference"]) + "; upstream OFAT audit failed"
    return gates


def _matrix_column_rows(
    matrix_records: Mapping[int, Mapping[str, Any]],
    column_decisions: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for resolution in (18, 22):
        record = matrix_records.get(resolution)
        if _matrix_unavailable_reason(record) is not None:
            continue
        assert isinstance(record, Mapping)
        for column, active_input in enumerate(PORT_ORDER):
            decision = column_decisions.get(active_input, {})
            output = {
                "active_input": active_input,
                "resolution": str(resolution),
                "status": str(decision.get("status", "unavailable")),
                "converged": str(decision.get("converged", "")),
                "reciprocity_score": str(decision.get("reciprocity_score", "")),
                "corrected_phase_drift_rad": str(decision.get("corrected_phase_drift_rad", "")),
                "field_overlap": str(decision.get("field_overlap", "")),
                "failure_reasons": json.dumps(decision.get("failure_reasons", []), sort_keys=True),
                "evidence_resolutions": "R18,R22",
            }
            for row, physical_output in enumerate(PORT_ORDER):
                output[f"{physical_output}_real"] = str(record["matrix_real"][row][column])
                output[f"{physical_output}_imag"] = str(record["matrix_imag"][row][column])
            rows.append(output)
    return rows


def _candidate_label(candidate: str, decision: Mapping[str, Any]) -> str:
    explicit = decision.get("label")
    if isinstance(explicit, str) and explicit:
        return explicit
    if candidate == "s2-single-waveguide" and decision.get("function_qualified") is True:
        return "function-qualified stable single-channel transmission"
    if candidate == "s3-2x2" and decision.get("intended_input_status") == "numerically-qualified":
        return "numerically-qualified intended-input response"
    return str(decision.get("status", "not-qualified"))


def _research_report(
    selection: Mapping[str, Any], candidate_decisions: Mapping[str, Mapping[str, Any]],
    matrix_records: Mapping[int, Mapping[str, Any]], invocation_count: int,
    plot_count: int, unavailable_plots: list[Mapping[str, Any]],
    preregistration: Mapping[str, Any] | None = None,
) -> str:
    labels = {
        candidate: _candidate_label(candidate, decision)
        for candidate, decision in candidate_decisions.items()
    }
    lines = [
        "# S5 numerical-qualification research report",
        "",
        "## Scope",
        "",
        "This report is limited to the frozen central taper and 2×2 coupler, normalized stored evidence, and physical-port band-1 common-gauge matrices. It does not optimize geometry or infer a coupler target.",
        "",
        "## Qualification statements",
        "",
    ]
    for candidate in ("s2-single-waveguide", "s3-2x2"):
        if candidate in labels:
            lines.append(f"- `{candidate}`: {labels[candidate]}.")
    coupler = candidate_decisions.get("s3-2x2", {})
    if isinstance(coupler, Mapping):
        lines.append(
            "- `s3-2x2` physical-port band-1 matrix status: "
            + str(coupler.get("matrix_status", "not-qualified-physical-port-band-1-s-matrix"))
            + "."
        )
    lines.extend([
        "- The coupler result is not an all-column numerically-qualified S matrix.",
        "- The reported physical-port band-1 matrix is not full scattering-operator unitarity.",
        "",
        "## Evidence and limits",
        "",
        f"- Durable S5 solver invocations: {invocation_count} (hard limit {HARD_INVOCATION_LIMIT}).",
        f"- Frozen omitted families: {json.dumps(selection.get('omitted_families', {}), sort_keys=True)}.",
        f"- Stored R18/R22 matrix records: {', '.join(f'R{resolution}' for resolution in sorted(matrix_records)) or 'none'}.",
        f"- Concrete plot files: {plot_count}; unavailable plot requests: {len(unavailable_plots)}.",
        "- Unavailable plots are explicitly recorded in `plot-inventory.json`; no placeholder image is used.",
        "",
        "## Upstream provenance",
        "",
        f"- Frozen source commit: `{selection.get('stable_source_commit', 'unavailable')}`.",
        f"- Reuse-ledger entries: {len(selection.get('reuse_ledger', []))} hash-pinned files or bundles.",
        "- Terminal claim and result-bundle hashes are published in `qualification-provenance.json`.",
        "",
    ])
    preregistration = preregistration or {}
    if preregistration.get("status") == "legacy-incomplete":
        absent = ", ".join(map(str, preregistration.get("legacy_fields_absent", [])))
        lines.extend([
            "## Preregistration compatibility disclosure",
            "",
            "This executed campaign used the immutable legacy-incomplete S5 preregistration record. The original `qualification-selection.json` bytes and hash were preserved during offline republication.",
            f"- Fields absent from that historical record: {absent}.",
            "- Those omissions are disclosed, not reconstructed retroactively; the available frozen task filenames, input records, claim identities, result manifests, and declared bundle-member hashes were audited fail closed.",
            "",
        ])
    return "\n".join(lines)


def write_campaign_artifacts(
    output: Path, *, selection: Mapping[str, Any], rows: list[Mapping[str, Any]],
    column_decisions: Mapping[str, Mapping[str, Any]],
    matrix_records: Mapping[int, Mapping[str, Any]],
    candidate_decisions: Mapping[str, Mapping[str, Any]], invocation_count: int,
) -> list[dict[str, Any]]:
    """Atomically publish S5 evidence tables/report plus hash-verifiable plots."""
    output = Path(output).resolve()
    evidence_audit = verify_reuse_ledger(selection)
    if evidence_audit.get("passed") is not True:
        candidate_evidence = _candidate_evidence_statuses(evidence_audit)
        blocked = {
            candidate for candidate, record in candidate_evidence.items()
            if record.get("status") == "blocked-upstream-evidence"
        }
        disclosed = {
            candidate for candidate, decision in candidate_decisions.items()
            if isinstance(decision, Mapping)
            and decision.get("status") == "blocked-upstream-evidence"
        }
        if not blocked or blocked != disclosed or len(blocked) == len(candidate_evidence):
            raise RuntimeError(
                "S5 reuse evidence audit failed: "
                + "; ".join(str(error) for error in evidence_audit.get("errors", []))
            )
    preregistration = validate_qualification_selection(selection, allow_legacy=True)
    verified = _verified_publication_state(output, selection, rows)
    comparisons = (
        ("rows", rows, verified["rows"]),
        ("column decisions", column_decisions, verified["column_decisions"]),
        ("matrix records", matrix_records, verified["matrix_records"]),
        ("candidate decisions", candidate_decisions, verified["candidate_decisions"]),
    )
    for label, supplied, recomputed in comparisons:
        if _canonical_json(supplied) != _canonical_json(recomputed):
            raise RuntimeError(f"supplied {label} differ from verified recomputation")
    rows = [dict(row) for row in verified["rows"]]
    column_decisions = verified["column_decisions"]
    matrix_records = verified["matrix_records"]
    candidate_decisions = verified["candidate_decisions"]
    evidence_provenance = verified.get("evidence_provenance")
    if not isinstance(evidence_provenance, Mapping):
        evidence_provenance = {
            "schema_version": 1,
            "passed": False,
            "selection": preregistration,
            "claims": [],
            "unavailable_reason": "publication state was supplied by a test double",
        }
    output.mkdir(parents=True, exist_ok=True)
    concrete_plots, unavailable_plots = _write_qualification_plots(
        output, rows=rows, column_decisions=column_decisions,
        matrix_records=matrix_records,
    )
    ledger = list(selection.get("reuse_ledger", []))
    write_json(output / "qualification-provenance.json", evidence_provenance)
    gate_rows = _gate_rows(
        rows, candidate_decisions, column_decisions, matrix_records,
    )
    gate_status_counts = {
        status: sum(row.get("status") == status for row in gate_rows)
        for status in ("passed", "failed", "unavailable")
    }
    summary = {
        "schema_version": 1,
        "study_id": selection.get("study_id", STUDY_ID),
        "candidate_decisions": candidate_decisions,
        "candidate_labels": {
            candidate: _candidate_label(candidate, decision)
            for candidate, decision in candidate_decisions.items()
        },
        "scope_disclosures": {
            candidate: {
                name: value for name, value in decision.items()
                if name in {"function_qualified", "all_column_numerically_qualified", "full_scattering_operator_unitary"}
            }
            for candidate, decision in candidate_decisions.items()
        },
        "omitted_families": selection.get("omitted_families", {}),
        "gates": {"grid_limits": GRID_LIMITS, "physical_limits": PHYSICAL_LIMITS},
        "gate_status_counts": gate_status_counts,
        "preregistration": dict(evidence_provenance.get("selection", preregistration)),
        "terminal_evidence": {
            "passed": evidence_provenance.get("passed") is True,
            "path": "qualification-provenance.json",
            "sha256": sha256_file(output / "qualification-provenance.json"),
        },
        "matrix_scopes": {
            f"R{resolution}": record.get("scope", "unavailable")
            for resolution, record in sorted(matrix_records.items())
            if isinstance(record, Mapping)
        },
        "task_counts": {
            "solver_invocations": invocation_count,
            "normalized_rows": len(rows),
            "column_decisions": len(column_decisions),
            "matrix_records": len(matrix_records),
        },
        "upstream_hashes": [
            {key: entry.get(key) for key in ("stage", "role", "path", "sha256", "expected_fingerprint")}
            for entry in ledger if isinstance(entry, Mapping)
        ],
    }
    write_json(output / "qualification-summary.json", summary)
    _write_csv(
        output / "qualification-gates.csv",
        ["candidate", "condition_or_column", "gate_metric", "observed_value_or_change", "threshold", "units", "scope", "source_reference", "status"],
        gate_rows,
    )
    coefficient_fields = [
        field for port in PORT_ORDER for field in (f"{port}_real", f"{port}_imag")
    ]
    _write_csv(
        output / "s-matrix-columns.csv",
        ["active_input", "resolution", "status", "converged", "reciprocity_score", "corrected_phase_drift_rad", "field_overlap", "failure_reasons", "evidence_resolutions", *coefficient_fields],
        _matrix_column_rows(matrix_records, column_decisions),
    )
    for resolution in (18, 22):
        record = matrix_records.get(resolution)
        reason = _matrix_unavailable_reason(record)
        if reason is None:
            matrix_output = dict(record)  # type: ignore[arg-type]
            matrix_output.setdefault("scope", "physical-port band-1 common-gauge S matrix")
        else:
            matrix_output = {
                "resolution": resolution,
                "port_order": list(PORT_ORDER),
                "scope": "physical-port band-1 common-gauge S matrix",
                "status": "unavailable",
                "unavailable_reason": reason,
            }
        write_json(output / f"s-matrices-R{resolution}.json", matrix_output)
    for entry in [*concrete_plots, *unavailable_plots]:
        entry["source_reuse_ledger"] = [
            {key: item.get(key) for key in ("path", "sha256", "expected_fingerprint")}
            for item in ledger if isinstance(item, Mapping)
        ]
    write_json(output / "plot-inventory.json", {
        "schema_version": 1,
        "plots": concrete_plots,
        "unavailable": unavailable_plots,
    })
    _write_markdown(
        output / "research-report.md",
        _research_report(
            selection, candidate_decisions, matrix_records, invocation_count,
            len(concrete_plots), unavailable_plots,
            evidence_provenance.get("selection", preregistration),
        ),
    )
    return concrete_plots


def verify_plot_inventory(inventory: list[Mapping[str, Any]]) -> None:
    """Fail terminal finalization if any published PNG is missing or has changed."""
    for entry in inventory:
        if entry.get("unavailable_reason"):
            continue
        raw_path = entry.get("path")
        expected_hash = entry.get("sha256")
        if not isinstance(raw_path, str) or not isinstance(expected_hash, str):
            raise RuntimeError("plot inventory entry lacks path or SHA-256")
        path = Path(raw_path)
        if not path.is_absolute():
            root = entry.get("output_root")
            if not isinstance(root, str) or not root:
                raise RuntimeError("relative plot inventory path lacks output_root")
            path = Path(root) / path
        if not path.is_file():
            raise RuntimeError(f"plot inventory file is missing: {path}")
        if sha256_file(path) != expected_hash:
            raise RuntimeError(f"plot inventory hash mismatch: {path}")


def _selection_sha256(selection: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            selection, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()


def _require_resumable_output(output: Path) -> dict[str, Any] | None:
    """Reject every existing path except this exact frozen S5 campaign root."""
    if not output.exists():
        return None
    manifest_path = output / "campaign-manifest.json"
    selection_path = output / "qualification-selection.json"
    if not output.is_dir() or not manifest_path.is_file() or not selection_path.is_file():
        raise RuntimeError(f"output exists without an exact resumable S5 campaign: {output}")
    manifest = read_json(manifest_path)
    if (
        manifest.get("campaign_id") != STUDY_ID
        or manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT
        or int(manifest.get("hard_invocation_limit", -1)) != HARD_INVOCATION_LIMIT
    ):
        raise RuntimeError(f"output is not the exact resumable S5 campaign: {output}")
    return dict(manifest)


def _upstream_status_audit(selection: Mapping[str, Any]) -> dict[str, Any]:
    """Fail closed on incomplete campaigns or unusable frozen result rows."""
    stage_contracts = (
        ("S2", S2_MANIFEST, S2_SUMMARY, "progressive-s2-single-waveguide"),
        ("S3", S3_MANIFEST, S3_SUMMARY, "progressive-s3-two-waveguide"),
        ("S4", S4_MANIFEST, S4_SUMMARY, "progressive-s4-parameter-laws"),
    )
    errors: list[str] = []
    errors_by_candidate: dict[str, list[str]] = {
        "s2-single-waveguide": [], "s3-2x2": [],
    }

    def record_error(message: str, stage: str) -> None:
        errors.append(message)
        targets = (
            ("s2-single-waveguide",) if stage == "S2"
            else ("s3-2x2",) if stage == "S3"
            else tuple(errors_by_candidate)
        )
        for candidate in targets:
            errors_by_candidate[candidate].append(message)
    stage_statuses: dict[str, dict[str, Any]] = {}
    summaries: dict[str, Mapping[str, Any]] = {}
    for stage, manifest_path, summary_path, campaign_id in stage_contracts:
        try:
            manifest = read_json(manifest_path)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            record_error(
                f"{stage} campaign manifest is unavailable or malformed: {type(error).__name__}",
                stage,
            )
            manifest = {}
        try:
            summary = read_json(summary_path)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            record_error(
                f"{stage} summary is unavailable or malformed: {type(error).__name__}",
                stage,
            )
            summary = {}
        if stage in {"S2", "S3"} and isinstance(summary, Mapping):
            summaries[stage] = summary
        stage_statuses[stage] = {
            "manifest_status": manifest.get("status"),
            "manifest_campaign_id": manifest.get("campaign_id"),
            "summary_campaign_id": summary.get("campaign_id"),
        }
        if manifest.get("status") != "completed":
            record_error(f"{stage} campaign manifest is not completed", stage)
        if manifest.get("campaign_id") != campaign_id:
            record_error(f"{stage} campaign manifest identity differs", stage)
        if summary.get("campaign_id") != campaign_id:
            record_error(f"{stage} summary identity differs", stage)

    reused_statuses: list[dict[str, Any]] = []
    for entry in selection["reuse_ledger"]:
        stage = str(entry["stage"])
        if stage not in summaries or entry.get("case_id") is None:
            continue
        try:
            row = _row(
                summaries[stage], str(entry["case_id"]),
                str(entry["condition"]), int(entry["resolution"]),
            )
        except (KeyError, StopIteration, TypeError, ValueError):
            record_error(
                f"{stage} reused result row is missing: "
                f"{entry.get('case_id')} {entry.get('condition')} R{entry.get('resolution')}",
                stage,
            )
            continue
        status = str(row.get("status", ""))
        reused_statuses.append({
            "stage": stage,
            "role": entry["role"],
            "case_id": entry["case_id"],
            "condition": entry["condition"],
            "resolution": entry["resolution"],
            "status": status,
        })
        if status not in {"accepted", "rejected-physics"}:
            record_error(
                f"{stage} reused result has disallowed status {status!r}: "
                f"{entry['condition']} R{entry['resolution']}", stage,
            )
    return {
        "passed": not errors,
        "errors": errors,
        "errors_by_candidate": errors_by_candidate,
        "global_errors": [],
        "stages": stage_statuses,
        "reused_result_statuses": reused_statuses,
    }


def _task_record_audit(tasks: list[QualificationTask]) -> dict[str, Any]:
    """Validate frozen geometry identity and the physical port directions."""
    s2 = _stage_module("run_progressive_s2_single_waveguide.py")
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    stable = s3._stable_source_audit()
    errors: list[str] = []
    if Path(sys.executable).resolve() != Path(s3.ENV_PYTHON).resolve():
        errors.append(f"campaign must use {s3.ENV_PYTHON}, got {sys.executable}")
    if stable.get("passed") is not True:
        errors.append("stable finite-device solver source lineage is not clean and frozen")

    frozen_s2 = s2.build_baseline_records()["s2-symmetric-taper"]
    frozen_s3 = s3.build_device_records()["s3-varying-gap-coupler"]
    task_checks: list[dict[str, Any]] = []
    with s3._isolated_frozen_device_imports() as (DeviceCase, _build_path_layout):
        for task in tasks:
            try:
                DeviceCase.model_validate(task.record)
                schema_valid = True
            except Exception as error:
                schema_valid = False
                errors.append(f"{task.condition}: frozen device schema invalid: {error}")
            canonical = _qualification_task(
                task.family_id, task.case_id, task.condition,
                task.active_input, task.resolution, task.purpose,
            ).record
            expected_ports = [
                str(port["name"]) for port in canonical["ports"]
            ]
            observed_ports = [str(port["name"]) for port in task.record["ports"]]
            active_ports = [
                port for port in task.record["ports"]
                if port.get("role") == "active_input" and port.get("kind") == "input"
            ]
            directions_valid = (
                len(active_ports) == 1
                and active_ports[0].get("name") == task.active_input
                and active_ports[0].get("direction") == "toward_device"
                and all(
                    port.get("direction") == "away_from_device"
                    for port in task.record["ports"]
                    if port.get("name") != task.active_input
                )
            )
            ports_valid = observed_ports == expected_ports
            canonical_ports_valid = task.record["ports"] == canonical["ports"]
            canonical_geometry_valid = (
                task.record["geometry"] == canonical["geometry"]
            )
            if not ports_valid:
                errors.append(f"{task.condition}: physical port identity differs from frozen device")
            if not canonical_ports_valid:
                errors.append(
                    f"{task.condition}: canonical physical-port/reference-plane record differs"
                )
            if not canonical_geometry_valid:
                errors.append(
                    f"{task.condition}: canonical reflected physical geometry differs"
                )
            if not directions_valid:
                errors.append(f"{task.condition}: physical port directions are invalid")
            task_checks.append({
                "family_id": task.family_id,
                "condition": task.condition,
                "expected_physical_ports": expected_ports,
                "schema_valid": schema_valid,
                "ports_valid": ports_valid,
                "canonical_ports_valid": canonical_ports_valid,
                "canonical_geometry_valid": canonical_geometry_valid,
                "directions_valid": directions_valid,
            })

    s2_task = next(
        (task for task in tasks if task.family_id == "s2-single-waveguide"), None
    )
    if s2_task is not None and s2_task.record["geometry"] != frozen_s2["geometry"]:
        errors.append("reverse taper geometry differs from the frozen S2 device")
    s3_tasks = [task for task in tasks if task.family_id == "s3-2x2"]
    if s3_tasks:
        try:
            s3_geometry = s3.preflight_s_matrix_columns(
                {"s3-varying-gap-coupler": frozen_s3}, s3_tasks
            )
        except Exception as error:
            s3_geometry = {
                "passed": False,
                "solver_invocations": 0,
                "error": f"{type(error).__name__}: {error}",
            }
        if s3_geometry.get("passed") is not True:
            errors.append("S3 qualification source geometry or port preflight failed")
    else:
        s3_geometry = {
            "passed": True, "solver_invocations": 0,
            "skipped": "candidate blocked-upstream-evidence",
        }
    return {
        "passed": not errors,
        "errors": errors,
        "stable_source": stable,
        "tasks": task_checks,
        "s3_source_columns": s3_geometry,
    }


def _initial_input_records(
    tasks: list[QualificationTask],
) -> dict[str, dict[str, Any]]:
    return {
        f"{index:02d}-{task.family_id}-{task.condition}-R{task.resolution}.json":
        json.loads(json.dumps(task.record, sort_keys=True, allow_nan=False))
        for index, task in enumerate(tasks, start=1)
    }


def _materialize_initial_inputs(
    output: Path, tasks: list[QualificationTask], *, resumable: bool
) -> None:
    initial_root = Path(output) / "inputs" / "initial"
    expected = _initial_input_records(tasks)
    if resumable:
        actual_names = {
            path.name for path in initial_root.glob("*.json")
        } if initial_root.is_dir() else set()
        if actual_names != set(expected):
            raise RuntimeError(
                "resumable S5 initial input filename set is not exact"
            )
        for name, record in expected.items():
            path = initial_root / name
            if not path.is_file() or read_json(path) != record:
                raise RuntimeError(
                    f"resumable S5 initial input is immutable: {name}"
                )
    else:
        for name, record in expected.items():
            write_json(initial_root / name, record)

    actual_names = {
        path.name for path in initial_root.glob("*.json")
    } if initial_root.is_dir() else set()
    if actual_names != set(expected) or any(
        not (initial_root / name).is_file()
        or read_json(initial_root / name) != record
        for name, record in expected.items()
    ):
        raise RuntimeError("S5 initial input materialization is incomplete")


def preflight_campaign(output: Path) -> dict[str, Any]:
    """Freeze an audited four-task campaign without spending a solver claim."""
    output = Path(output).resolve()
    existing = _require_resumable_output(output)
    if existing is not None:
        reconcile_invocation_count(
            output, output / "campaign-manifest.json", HARD_INVOCATION_LIMIT
        )
        existing = dict(read_json(output / "campaign-manifest.json"))
    if existing is not None:
        selection = read_json(output / "qualification-selection.json")
        try:
            preregistration = validate_qualification_selection(
                selection, allow_legacy=True,
            )
        except RuntimeError as error:
            raise RuntimeError(f"qualification selection is immutable: {error}") from error
    else:
        selection = build_qualification_selection()
        preregistration = validate_qualification_selection(selection)
    tasks = build_initial_tasks(selection)
    if len(tasks) != 4 or int(selection["planned_initial_solves"]) != len(tasks):
        raise RuntimeError("S5 initial solve schedule differs from the frozen four-task plan")
    evidence = verify_reuse_ledger(selection)
    statuses = _upstream_status_audit(selection)
    candidate_evidence = _candidate_evidence_statuses(evidence, statuses)
    eligible_tasks = _eligible_tasks(tasks, candidate_evidence)
    if not eligible_tasks:
        failures = [
            reason for value in candidate_evidence.values()
            for reason in value.get("failure_reasons", [])
        ]
        raise RuntimeError(
            "S5 upstream evidence corruption blocks every candidate: "
            + "; ".join(dict.fromkeys(failures))
        )
    task_records = _task_record_audit(eligible_tasks)
    if task_records.get("passed") is not True:
        raise RuntimeError("S5 task-record preflight failed: " + "; ".join(task_records["errors"]))

    selection_path = output / "qualification-selection.json"
    freeze_selection(selection_path, selection)
    selection_hash = _selection_sha256(selection)
    _materialize_initial_inputs(output, tasks, resumable=existing is not None)

    manifest = existing or {
        "schema_version": 1,
        "campaign_id": STUDY_ID,
        "created_unix": time.time(),
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "solver_invocations": 0,
    }
    if manifest.get("selection_sha256") not in (None, selection_hash):
        raise RuntimeError("qualification selection is immutable")
    invocation_count = int(manifest.get("solver_invocations", 0))
    if invocation_count < 0 or invocation_count > HARD_INVOCATION_LIMIT:
        raise RuntimeError("recorded solver invocations exceed the hard limit")
    manifest.update({
        "status": (
            "preflight_passed"
            if invocation_count == 0
            else str(manifest.get("status", "running"))
        ),
        "solver_invocations": invocation_count,
        "planned_initial_solves": len(tasks),
        "maximum_third_grid_checks": MAXIMUM_THIRD_GRID_CHECKS,
        "maximum_identical_retries": MAXIMUM_IDENTICAL_RETRIES,
        "hard_invocation_limit": HARD_INVOCATION_LIMIT,
        "selection_sha256": selection_hash,
        "preflight": {
            "passed": True,
            "solver_invocations": 0,
            "evidence_audit": evidence,
            "upstream_status_audit": statuses,
            "candidate_evidence_statuses": candidate_evidence,
            "preregistration_audit": preregistration,
            "task_record_audit": task_records,
        },
    })
    write_json(output / "campaign-manifest.json", manifest)
    return manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--republish-only", action="store_true")
    return parser


def republish_campaign(output: Path) -> dict[str, Any]:
    """Rebuild derived terminal artifacts from verified claims without a solver adapter."""
    output = Path(output).resolve()
    manifest = _require_resumable_output(output)
    if manifest is None or manifest.get("status") != "completed":
        raise RuntimeError("offline republication requires a completed S5 campaign")
    selection = read_json(output / "qualification-selection.json")
    validate_qualification_selection(selection, allow_legacy=True)
    campaign_rows = _publication_claim_rows(output)
    invocation_count = len(list((output / "invocation-claims").glob("*.json")))
    if (
        int(manifest.get("solver_invocations", -1)) != invocation_count
        or int(manifest.get("recorded_runs", -1)) != len(campaign_rows)
    ):
        raise RuntimeError("completed manifest and durable claim ledger counts differ")
    reused = _upstream_qualification_rows(selection)
    state = _recomputed_qualification_state(selection, reused, campaign_rows)
    write_json(output / "qualification-analysis.json", state)
    inventory = write_campaign_artifacts(
        output, selection=selection, rows=state["rows"],
        column_decisions=state["column_decisions"],
        matrix_records=state["matrix_records"],
        candidate_decisions=state["candidate_decisions"],
        invocation_count=invocation_count,
    )
    verify_plot_inventory(inventory)
    return {
        "status": "completed",
        "solver_invocations": invocation_count,
        "output": str(output),
        "candidate_decisions": state["candidate_decisions"],
    }


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    output = args.output.resolve()
    if args.preflight_only and args.republish_only:
        raise RuntimeError("--preflight-only and --republish-only are mutually exclusive")
    if args.republish_only:
        result = republish_campaign(output)
        print(json.dumps(result, sort_keys=True))
        return 0
    manifest = preflight_campaign(output)
    if args.preflight_only:
        if (output / "invocation-claims").exists():
            raise RuntimeError("preflight-only mode cannot contain invocation claims")
        print(json.dumps({
            "status": manifest["status"],
            "solver_invocations": manifest["solver_invocations"],
            "planned_initial_solves": manifest["planned_initial_solves"],
            "hard_invocation_limit": manifest["hard_invocation_limit"],
            "output": str(output),
        }, sort_keys=True))
        return 0

    publisher = globals().get("write_campaign_artifacts")
    inventory_verifier = globals().get("verify_plot_inventory")
    if not callable(publisher) or not callable(inventory_verifier):
        raise RuntimeError("S5 campaign publication interfaces are unavailable")
    selection = read_json(output / "qualification-selection.json")
    manifest_path = output / "campaign-manifest.json"
    manifest["status"] = "running"
    manifest["started_unix"] = manifest.get("started_unix", time.time())
    write_json(manifest_path, manifest)
    solve_task = _solver_adapter(output)
    candidate_evidence = manifest.get("preflight", {}).get(
        "candidate_evidence_statuses", {}
    )
    initial_tasks = build_initial_tasks(selection)
    if isinstance(candidate_evidence, Mapping):
        initial_tasks = _eligible_tasks(initial_tasks, candidate_evidence)
    execute_tasks(
        output, manifest_path, initial_tasks, solve_task
    )
    analysis = _analyze_campaign(
        output, manifest_path, selection, solve_task
    )
    invocation_count = reconcile_invocation_count(
        output, manifest_path, HARD_INVOCATION_LIMIT
    )
    inventory = publisher(
        output,
        selection=selection,
        rows=analysis["rows"],
        column_decisions=analysis["column_decisions"],
        matrix_records=analysis["matrix_records"],
        candidate_decisions=analysis["candidate_decisions"],
        invocation_count=invocation_count,
    )
    inventory_verifier(inventory)
    manifest = read_json(manifest_path)
    manifest.update({
        "status": "completed",
        "completed_unix": time.time(),
        "solver_invocations": invocation_count,
        "recorded_runs": len(_campaign_rows(output)),
    })
    write_json(manifest_path, manifest)
    print(json.dumps({
        "status": "completed",
        "solver_invocations": invocation_count,
        "output": str(output),
        "candidate_decisions": analysis["candidate_decisions"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
