#!/usr/bin/env python3
"""Freeze the S5 numerical-qualification candidates and their reuse evidence."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import time
from copy import deepcopy
from typing import Any, Mapping, NamedTuple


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


def claim_invocation(
    output: Path, manifest_path: Path, task: QualificationTask, *, hard_limit: int
) -> int:
    claim_path = _invocation_claim_path(output, task)
    if claim_path.exists():
        raise RuntimeError(f"solver invocation is already claimed: {task.condition}")
    manifest = read_json(manifest_path)
    count = int(manifest.get("solver_invocations", 0))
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


def _claim_row_key(row: Mapping[str, Any]) -> tuple[str, str, str, int]:
    return (
        str(row.get("family_id", "")), str(row["case_id"]),
        str(row["condition"]), int(row["resolution"]),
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
        if condition.startswith("retry-"):
            try:
                retry_count = max(retry_count, int(condition.removeprefix("retry-")))
            except ValueError:
                pass
        if retry_count >= retry_limit:
            continue
        family_id = str(row["family_id"])
        task = _qualification_task(
            family_id, str(row["case_id"]), f"retry-{retry_count + 1}",
            str(row["active_input"]), int(row["resolution"]), "retry solver invocation",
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
