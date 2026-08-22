"""Independently assemble fail-closed WP-08D qualification evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
from typing import Iterable, Mapping, Sequence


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
SENSITIVITY_DESIGN = {
    ("pml_um", 1.0, 0.75),
    ("pml_um", 1.0, 1.25),
    ("padding_um", 1.5, 1.25),
    ("padding_um", 1.5, 1.75),
    ("monitor_displacement_um", 0.0, 0.25),
    ("monitor_displacement_um", 0.0, -0.25),
}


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
    summary = _read_json(directory / "summary.json", f"{stage} summary")
    if manifest.get("stage") != stage or summary.get("stage") != stage:
        raise ValueError(f"stage identity mismatch: {stage}")
    return directory, summary, verified


def _same_source(record: Mapping[str, object], source: Mapping[str, object], label: str) -> None:
    if record.get("source_identity") != source or record.get("source_identity_sha256") not in (None, _canonical_sha256(source)):
        raise ValueError(f"{label} source identity mismatch")


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be finite")
    return float(value)


def _close(first: float, second: float, *, tolerance: float = 1e-9) -> bool:
    return math.isclose(first, second, rel_tol=tolerance, abs_tol=tolerance)


def _reference_audit(raw: object, *, physical: bool) -> dict[str, object]:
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
    if not isinstance(bands, list) or not bands or bands != list(range(int(bands[0]), int(bands[-1]) + 1)) or not isinstance(records, list):
        raise ValueError(f"right modal coverage is incomplete: {port}")
    by_band = {item.get("band_index"): item for item in records if isinstance(item, dict)}
    if set(by_band) != set(bands) or desired_band not in by_band or by_band[desired_band].get("classification") != "propagating":
        raise ValueError(f"right modal coverage is incomplete: {port}")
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
    for field, expected in (
        ("forward_modal_total", forward),
        ("backward_modal_total", backward),
        ("desired_forward_modal_power", desired),
        ("signed_monitor_flux", signed_flux),
        ("modal_net_flux", modal_net),
        ("modal_coverage_fraction", coverage),
        ("unrepresented_signed_monitor_flux", signed_flux - modal_net),
        ("purity", purity),
    ):
        if not _close(_finite(raw.get(field), f"{port} {field}"), expected):
            raise ValueError(f"right modal coverage is inconsistent: {port} {field}")
    return {"purity": purity, "coverage_fraction": coverage, "forward_modal_power": forward, "backward_modal_power": backward, "desired_forward_modal_power": desired}


def _metric_audit(metrics: object) -> dict[str, object]:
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
    _reference_audit(metrics.get("reference_equivalence_audit"), physical=True)
    decay = _finite(metrics.get("field_decay_ratio"), "field decay ratio")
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
    result = _read_json(directory / "result.json", "raw result")
    _same_source(result, source, "raw result")
    if manifest.get("source_identity") is not None:
        _same_source(manifest, source, "raw manifest")
    if result.get("case_id") != CASE_ID or record.get("result_fingerprint") != directory.name:
        raise ValueError("raw result identity mismatch")
    for field in ("resolution", "stage", "condition", "candidate_fingerprint"):
        if result.get(field) is not None and result.get(field) != record.get(field):
            raise ValueError(f"raw result {field} mismatch")
    audit = _metric_audit(result.get("metrics"))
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


def _preflight(result_root: Path, directory: Path, wrapper: Mapping[str, object], source: Mapping[str, object]) -> dict[str, object]:
    summary = wrapper.get("summary")
    if not isinstance(summary, dict) or summary.get("classification") != "preflight_ready" or summary.get("solver_invocation_count") != 0:
        raise ValueError("complete zero-call preflight is required")
    required = ("focused-tests.raw.log", "focused-test-record.json", "prior-evidence-inventory.json")
    for name in required:
        if not (directory / name).is_file():
            raise ValueError(f"complete preflight artifact is missing: {name}")
    focused = _read_json(directory / "focused-test-record.json", "focused test record")
    if focused.get("exit_code") != 0 or focused.get("source_identity") != source:
        raise ValueError("focused test evidence is not source-pinned and passing")
    outcome = focused.get("outcome")
    if not isinstance(outcome, dict) or outcome.get("passed", 0) <= 0 or any(outcome.get(key) != 0 for key in ("failed", "errors", "warnings")):
        raise ValueError("focused test evidence is not cleanly passing")
    geometry = summary.get("geometry_audit")
    if not isinstance(geometry, dict) or _finite(geometry.get("guide_width_um"), "preflight guide width") != 0.66 or geometry.get("height_modelled") is not False or _finite(geometry.get("minimum_sampled_radius_um"), "preflight radius") < 12.0 or abs(_finite(geometry.get("maximum_join_error_um"), "preflight join error")) > 1e-6:
        raise ValueError("geometry preflight audit is incomplete or invalid")
    _reference_audit(summary.get("reference_audit"), physical=False)
    inventory = _read_json(directory / "prior-evidence-inventory.json", "prior evidence inventory")
    roots = inventory.get("roots")
    files = inventory.get("files")
    if not isinstance(roots, list) or not roots or not isinstance(files, list):
        raise ValueError("prior evidence inventory is incomplete")
    expected_aggregate = _canonical_sha256({"roots": roots, "files": files})
    if inventory.get("aggregate_sha256") != expected_aggregate:
        raise ValueError("prior evidence inventory aggregate is invalid")
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("prior evidence inventory entry is invalid")
        root = next((entry for entry in roots if isinstance(entry, dict) and entry.get("name") == item.get("root")), None)
        if root is None:
            raise ValueError("prior evidence inventory root is missing")
        target = Path(str(root.get("path"))) / str(item.get("path"))
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"prior evidence inventory target is missing: {target}")
        data = target.read_bytes()
        if item.get("bytes") != len(data) or item.get("sha256") != hashlib.sha256(data).hexdigest():
            raise ValueError(f"prior evidence inventory hash mismatch: {target}")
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
    if not isinstance(link, dict) or link.get("stage") != predecessor_stage:
        raise ValueError("predecessor summary lineage is missing")
    expected_path = predecessor_directory / "summary.json"
    if link.get("path") != str(expected_path):
        raise ValueError("predecessor summary path mismatch")
    expected_hash = hashlib.sha256(expected_path.read_bytes()).hexdigest()
    if link.get("sha256") != expected_hash:
        raise ValueError("predecessor summary hash mismatch")
    history_value = link.get("history_path")
    history_hash = link.get("history_sha256")
    if history_value is not None or history_hash is not None:
        history = Path(str(history_value))
        if not history.is_file() or history.is_symlink() or hashlib.sha256(history.read_bytes()).hexdigest() != history_hash:
            raise ValueError("predecessor execution-history hash mismatch")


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
    for name, (_, wrapper) in stages.items():
        _same_source(wrapper, source, f"{name} summary")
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
    if not isinstance(round2_records, list) or {_factor_key(record) for record in round2_records if isinstance(record, dict)} != _round2_design(round2) or len(round2_records) > 19:
        raise ValueError("records do not match the approved Round 2 design")
    invocations = round2.get("solver_invocation_count")
    if not isinstance(invocations, int) or invocations > 25:
        raise ValueError("Round 2 exceeds 25 additional R10 solver invocations")
    if round2.get("round") != "round2" or round2.get("unresolved_factor_keys") not in (None, []):
        raise ValueError("Round 2 schedule is incomplete")
    if isinstance(round2.get("finalists"), list) and len(round2["finalists"]) != 1:
        raise ValueError("exactly one finalist is required")
    finalist = round2.get("finalist")
    selection = round2.get("finalist_selection")
    if not isinstance(finalist, dict) or (isinstance(selection, dict) and selection.get("finalist") != finalist):
        raise ValueError("exactly one finalist is required")

    result_inventory: list[dict[str, object]] = []
    verified_bundle_files: list[dict[str, object]] = []
    passing_screen_records = []
    for stage_name, records in (("screen-round1", round1_records), ("screen-round2", round2_records)):
        for record in records:
            if not isinstance(record, dict) or record.get("stage") != stage_name or record.get("resolution") != 10:
                raise ValueError("screening stage/resolution identity is invalid")
            _, audit, verified = _bundle_record(result_root, record, source)
            verified_bundle_files.extend(verified)
            factors = _factor_key(record)
            if not audit["failures"]:
                passing_screen_records.append((record, audit, factors))
            result_inventory.append(_inventory_row(stage_name, record, audit))
    if not passing_screen_records:
        raise ValueError("screening summary names a finalist but no raw record passes")
    independently_selected = min(passing_screen_records, key=lambda item: _record_score(item[1], item[2]))[0]
    if finalist.get("candidate_fingerprint") != independently_selected.get("candidate_fingerprint") or _factor_key(finalist) != _factor_key(independently_selected):
        raise ValueError("finalist does not match independently recomputed ordering")
    finalist_fingerprint = finalist.get("candidate_fingerprint")
    if not isinstance(finalist_fingerprint, str):
        raise ValueError("finalist fingerprint is missing")

    convergence_summary = stages["convergence"][1].get("summary")
    if not isinstance(convergence_summary, dict) or convergence_summary.get("screening_finalist_fingerprint") != finalist_fingerprint:
        raise ValueError("convergence parent does not match the screening finalist")
    convergence_records = convergence_summary.get("records")
    if not isinstance(convergence_records, list) or sorted(record.get("resolution") for record in convergence_records if isinstance(record, dict)) != list(OFFICIAL_RESOLUTIONS) or len(convergence_records) != 3:
        raise ValueError("official convergence requires the exact R10/R14/R18 grids")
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

    sensitivity_summary = stages["sensitivity"][1].get("summary")
    if not isinstance(sensitivity_summary, dict) or not isinstance(sensitivity_summary.get("records"), list):
        raise ValueError("sensitivity summary is missing")
    sensitivity_records = sensitivity_summary["records"]
    sensitivity_audits = []
    sensitivity_failures = []
    if not convergence_passed:
        if sensitivity_records or sensitivity_summary.get("classification") != "not_run_parent_rejected":
            raise ValueError("sensitivity requires accepted convergence")
        parent_failures = sensitivity_summary.get("parent_failures")
        if not isinstance(parent_failures, list) or not parent_failures:
            raise ValueError("valid early rejection must name why sensitivity was not run")
    else:
        if len(sensitivity_records) != 6:
            raise ValueError("accepted convergence requires exact six sensitivity variants")
        declared = set()
        parent_vector = _sensitivity_vector(convergence_audits[18])
        for record in sensitivity_records:
            if not isinstance(record, dict) or record.get("candidate_fingerprint") != finalist_fingerprint or record.get("parent_candidate_fingerprint") not in (None, finalist_fingerprint) or record.get("resolution") != 18:
                raise ValueError("sensitivity parent identity mismatch")
            declared.add((record.get("factor"), record.get("parent_value"), record.get("variant_value")))
            _, audit, verified = _bundle_record(result_root, record, source)
            verified_bundle_files.extend(verified)
            deltas = {name: abs(value - parent_vector[name]) for name, value in _sensitivity_vector(audit).items()}
            if any(value > POWER_TOLERANCE for value in deltas.values()):
                raise ValueError("sensitivity change exceeds 0.02")
            sensitivity_failures.extend(str(failure) for failure in audit["failures"])
            sensitivity_audits.append({"condition": record.get("condition"), "factor": record.get("factor"), "parent_value": record.get("parent_value"), "variant_value": record.get("variant_value"), "deltas": deltas, "raw_metrics": audit})
            result_inventory.append(_inventory_row("sensitivity", record, audit))
        if declared != SENSITIVITY_DESIGN:
            raise ValueError("sensitivity records do not match exact six sensitivity variants")

    qualified = convergence_passed and not sensitivity_failures
    classification = "qualified" if qualified else ("rejected_sensitivity" if convergence_passed else "rejected_convergence")
    rejection_reasons = [] if qualified else (sensitivity_failures if convergence_passed else convergence_failures)
    left_complete = all(
        isinstance(_read_json(Path(str(record["result_path"])) / "result.json", "raw result").get("metrics", {}).get("left_port_modal_diagnostics"), dict)
        and all(not dict(value).get("invalidity_reasons") for value in _read_json(Path(str(record["result_path"])) / "result.json", "raw result")["metrics"]["left_port_modal_diagnostics"].values())
        for record in convergence_records
    )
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
    lines.extend(("", f"Raw R14-to-R18 forward-transmission drift: `{convergence['r14_to_r18_forward_transmission_drift']}` (limit `0.02`). Values exactly equal to a limit pass; no value above is rounded or clipped before classification.", "", "## Sensitivity", "", f"Classification: `{report['sensitivity']['classification']}`; physical calls/records: `{report['sensitivity']['solver_invocation_count']}`. The zero-call skip is valid because convergence failed first; no sensitivity delta is claimed or selected.", "", "## Source, environment, and exact commands", "", f"Producer commit: `{report['producer_source_identity']['git_commit']}` (clean, descended from `{report['requested_ancestor']}`).", f"Solver-source digest: `{report['producer_source_identity']['solver_source_digest']}`.", f"Solver versions: `{json.dumps(report['solver_versions'], sort_keys=True)}`.", f"Focused-test environment: `{json.dumps(report['preflight']['focused_test_environment'], sort_keys=True)}`.", f"Focused-test argv: `{json.dumps(report['preflight']['focused_test_argv'])}`.", "", "Stage producer argv:"))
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
