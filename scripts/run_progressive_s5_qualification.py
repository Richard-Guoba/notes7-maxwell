#!/usr/bin/env python3
"""Freeze the S5 numerical-qualification candidates and their reuse evidence."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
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


class QualificationTask(NamedTuple):
    family_id: str
    case_id: str
    condition: str
    active_input: str
    resolution: int
    record: dict[str, Any]
    purpose: str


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
) -> dict[str, Any]:
    """Emit deliberately narrow S5 numerical-qualification labels."""
    taper_passed = taper_ofat_passed and taper_reverse_passed
    if not taper_ofat_passed:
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
    return {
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
    return {
        "schema_version": 1,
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
    }


def verify_reuse_ledger(selection: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    for entry in selection["reuse_ledger"]:
        path = Path(str(entry["path"]))
        if not path.is_file():
            errors.append(f"missing reuse evidence: {path}")
            continue
        if sha256_file(path) != entry["sha256"]:
            errors.append(f"reuse evidence hash changed: {path}")
        if "expected_fingerprint" in entry:
            if read_json(path).get("fingerprint") != entry["expected_fingerprint"]:
                errors.append(f"bundle fingerprint changed: {path}")
        if "bundle_members" in entry:
            members = entry["bundle_members"]
            if _bundle_members_sha256(members) != entry["bundle_members_sha256"]:
                errors.append(f"frozen bundle member digest changed: {path}")
            for member in members:
                member_path = path.parent / member["path"]
                if not member_path.is_file() or sha256_file(member_path) != member["sha256"]:
                    errors.append(f"bundle member hash changed: {member_path}")
    s2_manifest = read_json(S2_MANIFEST)
    s3_manifest = read_json(S3_MANIFEST)
    if s2_manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
        errors.append("S2 stable source commit differs")
    if s3_manifest.get("stable_source_commit") != STABLE_SOURCE_COMMIT:
        errors.append("S3 stable source commit differs")
    screening = read_json(S3_SCREENING)["s3-varying-gap-coupler"]
    columns = ["b_in", "a_out", "b_out"]
    if screening.get("port_order") != PORT_ORDER:
        errors.append("S3 screening port order differs")
    return {
        "passed": not errors,
        "errors": errors,
        "stable_source_commit": STABLE_SOURCE_COMMIT,
        "s2_taper_grid_resolutions": [18, 22],
        "s3_intended_grid_resolutions": [14, 18, 22],
        "s3_screening_columns": columns,
    }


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
    port_index = {port: index for index, port in enumerate(PORT_ORDER)}
    complementary_columns = {"b_in", "a_out", "b_out"}
    ranked = sorted(
        (
            (port, float(decision["reciprocity_score"]))
            for port, decision in column_decisions.items()
            if port in complementary_columns and decision.get("converged") is True
        ),
        key=lambda item: (-item[1], port_index.get(item[0], len(PORT_ORDER)), item[0]),
    )
    limit = min(
        int(selection["maximum_third_grid_checks"]), MAXIMUM_THIRD_GRID_CHECKS
    )
    return [
        _qualification_task(
            "s3-2x2", s3_case, f"third-grid-{port}", port, 14,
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
        or claim.get("schema_version") != 1
        or claim.get("state") not in {"started", "completed"}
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
    return identity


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
    write_json(claim_path, {
        "schema_version": 1,
        "family_id": task.family_id,
        "case_id": task.case_id,
        "condition": task.condition,
        "active_input": task.active_input,
        "resolution": task.resolution,
        "claimed_unix": time.time(),
        "state": "started",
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
    claim.update({"state": "completed", "completed_unix": time.time(), "row": normalized_row})
    write_json(claim_path, claim)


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
    for path in sorted(claim_root.glob("*.json")):
        claim = read_json(path)
        key = _claim_row_key(claim)
        if key in indexed:
            continue
        saved = claim.get("row")
        if claim.get("state") == "completed" and isinstance(saved, Mapping):
            indexed[key] = dict(saved)
            continue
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
    return list(indexed.values())


def _retry_condition(active_input: str, attempt: int) -> str:
    return f"retry-{active_input}-{attempt}"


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
    selection: Mapping[str, Any],
) -> list[dict[str, Any]]:
    s2 = _stage_module("run_progressive_s2_single_waveguide.py")
    s3 = _stage_module("run_progressive_s3_two_waveguide.py")
    s2_case = str(selection["candidates"]["s2-single-waveguide"]["case_id"])
    s3_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    s2_summary = read_json(S2_SUMMARY)
    s3_summary = read_json(S3_SUMMARY)
    rows: list[dict[str, Any]] = []

    forward_record = deepcopy(s2.build_baseline_records()[s2_case])
    forward_record["solver"]["resolution"] = 22
    forward_task = QualificationTask(
        "s2-single-waveguide", s2_case, "R22", "in", 22,
        forward_record, "reused forward qualification",
    )
    rows.append(_with_bundle_evidence(
        forward_task, _row(s2_summary, s2_case, "R22", 22)
    ))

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


def _analyze_campaign(
    output: Path,
    manifest_path: Path,
    selection: Mapping[str, Any],
    solve_task: Callable[[QualificationTask], dict[str, Any]],
) -> dict[str, Any]:
    """Reconcile, adaptively schedule, and apply the frozen S5 decisions."""
    _execute_eligible_retries(output, manifest_path, selection, solve_task)
    campaign_rows = reconcile_claim_rows(output, _campaign_rows(output))
    latest = _latest_rows(campaign_rows)
    reused = _upstream_qualification_rows(selection)
    s3_rows = [
        row for row in reused + latest if row.get("family_id") == "s3-2x2"
    ]
    pair_rows: dict[int, list[dict[str, Any]]] = {18: [], 22: []}
    column_decisions: dict[str, dict[str, Any]] = {}
    for port in PORT_ORDER:
        low = next(
            row for row in s3_rows
            if row.get("active_input") == port and int(row.get("resolution", -1)) == 18
        )
        high = next(
            row for row in s3_rows
            if row.get("active_input") == port and int(row.get("resolution", -1)) == 22
        )
        low, high, decision = _apply_s3_pair_evidence(low, high)
        pair_rows[18].append(low)
        pair_rows[22].append(high)
        column_decisions[port] = decision

    raw_matrices: dict[int, dict[str, Any]] = {}
    for resolution in (18, 22):
        try:
            raw_matrices[resolution] = assemble_grid_s_matrix(
                pair_rows[resolution], resolution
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
    initial_columns_passed = (
        matrices_passed
        and all(
            decision.get("status") == "accepted"
            and decision.get("converged") is True
            for decision in column_decisions.values()
        )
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
        latest = _latest_rows(campaign_rows)
        for task in third_tasks:
            third = next(
                row for row in latest
                if row.get("family_id") == "s3-2x2"
                and row.get("active_input") == task.active_input
                and int(row.get("resolution", -1)) == 14
            )
            r18 = next(
                row for row in pair_rows[18]
                if row.get("active_input") == task.active_input
            )
            _low, _high, third_decision = _apply_s3_pair_evidence(third, r18)
            column_decisions[task.active_input]["third_grid_decision"] = third_decision

    taper_forward = next(
        row for row in reused if row.get("family_id") == "s2-single-waveguide"
    )
    taper_reverse = next(
        row for row in latest
        if row.get("family_id") == "s2-single-waveguide"
        and row.get("active_input") == "out"
        and int(row.get("resolution", -1)) == 22
    )
    if taper_reverse.get("status") != "failed":
        s2 = _stage_module("run_progressive_s2_single_waveguide.py")
        try:
            taper_reverse["internal_field_overlap"] = s2._row_overlap(
                taper_forward, taper_reverse
            )
        except (OSError, TypeError, ValueError):
            taper_reverse["internal_field_overlap"] = None
    reverse_decision = evaluate_reverse_taper(taper_forward, taper_reverse)
    third_grids_passed = all(
        decision.get("third_grid_decision", {}).get("status", "accepted")
        == "accepted"
        for decision in column_decisions.values()
    )
    taper_case = str(selection["candidates"]["s2-single-waveguide"]["case_id"])
    coupler_case = str(selection["candidates"]["s3-2x2"]["case_id"])
    candidate_decisions = evaluate_qualification(
        taper_ofat_passed=_ofat_passed(read_json(S2_SUMMARY), taper_case),
        taper_reverse_passed=reverse_decision.get("passed") is True,
        coupler_ofat_passed=_ofat_passed(read_json(S3_SUMMARY), coupler_case),
        coupler_columns_converged=initial_columns_passed and third_grids_passed,
        matrix_diagnostics_passed=matrices_passed,
    )
    candidate_decisions["s2-single-waveguide"]["reverse_decision"] = reverse_decision
    matrix_records = {
        resolution: _serializable_matrix_record(record)
        for resolution, record in raw_matrices.items()
    }
    state = {
        "rows": reused + campaign_rows,
        "column_decisions": column_decisions,
        "matrix_records": matrix_records,
        "candidate_decisions": candidate_decisions,
    }
    write_json(Path(output) / "qualification-analysis.json", state)
    return state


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
    stage_statuses: dict[str, dict[str, Any]] = {}
    summaries = {"S2": read_json(S2_SUMMARY), "S3": read_json(S3_SUMMARY)}
    for stage, manifest_path, summary_path, campaign_id in stage_contracts:
        manifest = read_json(manifest_path)
        summary = read_json(summary_path)
        stage_statuses[stage] = {
            "manifest_status": manifest.get("status"),
            "manifest_campaign_id": manifest.get("campaign_id"),
            "summary_campaign_id": summary.get("campaign_id"),
        }
        if manifest.get("status") != "completed":
            errors.append(f"{stage} campaign manifest is not completed")
        if manifest.get("campaign_id") != campaign_id:
            errors.append(f"{stage} campaign manifest identity differs")
        if summary.get("campaign_id") != campaign_id:
            errors.append(f"{stage} summary identity differs")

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
            errors.append(
                f"{stage} reused result row is missing: "
                f"{entry.get('case_id')} {entry.get('condition')} R{entry.get('resolution')}"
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
            errors.append(
                f"{stage} reused result has disallowed status {status!r}: "
                f"{entry['condition']} R{entry['resolution']}"
            )
    return {
        "passed": not errors,
        "errors": errors,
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

    s2_task = next(task for task in tasks if task.family_id == "s2-single-waveguide")
    if s2_task.record["geometry"] != frozen_s2["geometry"]:
        errors.append("reverse taper geometry differs from the frozen S2 device")
    s3_tasks = [task for task in tasks if task.family_id == "s3-2x2"]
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
    selection = build_qualification_selection()
    tasks = build_initial_tasks(selection)
    if len(tasks) != 4 or int(selection["planned_initial_solves"]) != len(tasks):
        raise RuntimeError("S5 initial solve schedule differs from the frozen four-task plan")
    evidence = verify_reuse_ledger(selection)
    statuses = _upstream_status_audit(selection)
    task_records = _task_record_audit(tasks)
    if evidence.get("passed") is not True:
        raise RuntimeError("S5 reuse evidence audit failed: " + "; ".join(evidence["errors"]))
    if statuses.get("passed") is not True:
        raise RuntimeError("S5 upstream status audit failed: " + "; ".join(statuses["errors"]))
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
            "task_record_audit": task_records,
        },
    })
    write_json(output / "campaign-manifest.json", manifest)
    return manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--preflight-only", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    output = args.output.resolve()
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
    execute_tasks(
        output, manifest_path, build_initial_tasks(selection), solve_task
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
