#!/usr/bin/env python3
"""Materialize and preflight the immutable progressive S1 campaign.

Both commands are zero-simulation operations.  In particular, this module only
uses the stable launcher's ``capabilities`` and ``check`` commands and never
imports the solver workflow.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import fcntl
import hashlib
from importlib import metadata
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Iterable, Mapping, Sequence

from shapely.geometry import box
from shapely.ops import unary_union

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.geometry import build_regions
from experiments.maxwell_modes.schema import load_case, validate_case
from scripts.progressive_s1_analysis import (
    canonical_json_bytes,
    file_ref,
    file_ref_from_bytes,
    source_ref,
    validate_file_ref,
    validate_source_ref,
)
from scripts.progressive_s1_contract import (
    ADAPTIVE_LIMIT,
    CASE_IDS,
    HARD_LIMIT,
    LOCK_SHA256,
    MANDATORY_LIMIT,
    PLANNED_CASE_FINGERPRINTS,
    RETRY_LIMIT,
    SOLVER_BASELINE_COMMIT,
    SOLVER_SOURCE_DIGEST,
    SOLVER_SOURCE_FILES,
    adaptive_spec,
    mandatory_plan,
    materialize_case,
    solver_source_identity,
)


IMPLEMENTATION_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = IMPLEMENTATION_ROOT
RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
RUNTIME_FILES = (
    "scripts/progressive_s1_analysis.py",
    "scripts/progressive_s1_contract.py",
    "scripts/run_progressive_s1_cross_sections.py",
)
LOCK_RELATIVE_PATH = "environments/requirements-linux-2d.lock"
SPEC_SHA256 = "a37aea0708c2fe996a133f9bd1b5aa0ef2f74c91c11fcb2e7d8b8e871ae7ccaa"
NOMINAL_AREA_UM2 = 0.198
BACKEND_DESCRIPTION = "FEMWELL full-vector cross-section eigenmode solve"
PACKAGE_VERSIONS = {
    "femwell": "0.1.12",
    "scikit-fem": "12.0.2",
    "gmsh": "4.15.2",
    "meshio": "5.3.5",
    "numpy": "2.5.2",
    "shapely": "2.1.2",
}
ANALYSIS_SCIPY_VERSION = "1.18.0"
GEOMETRY_KINDS = (
    "rectangular",
    "circular",
    "elliptical",
    "polygonal",
    "slot",
    "ridge",
    "multi_region",
)
ADVERTISED_OUTPUTS = (
    "effective_index",
    "propagation_constant",
    "mode_fields",
    "confinement_factor",
    "effective_area",
    "polarization_fraction",
)
NON_CAPABILITY_CLAIMS = ("mesh", "power_error", "eigenpair_residual")

BASE_CASE_FILES = {
    "s1-rectangle-anchor": "rectangle-anchor.json",
    "s1-circle-equal-area": "circle-equal-area.json",
    "s1-ellipse-equal-area-ar2p2": "ellipse-equal-area-ar2p2.json",
    "s1-trapezoid-equal-area": "trapezoid-equal-area.json",
    "s1-slot-g0p10": "slot-g0p10.json",
    "s1-ridge-equal-area": "ridge-equal-area.json",
    "s1-hybrid-disconnected-g0p10": "hybrid-disconnected-g0p10.json",
}

BACKGROUND_PROJECT_FILES = (
    "assets/experiments/wsl_validation/summary.json",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/manifest.json",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/result.json",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/1c_results.json",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/1c_results.json",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/1d_results.json",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/2a_results.json",
)
BACKGROUND_RESULT_FILES = (
    "final-2d-summary/generation-manifest.json",
    "final-2d-summary/results-index.csv",
    "final-2d-summary/convergence-summary.csv",
    "final-2d-summary/literature-comparison.md",
    "final-2d-summary/research-summary-zh.md",
)
EXPECTED_BACKGROUND_HASHES = {
    "assets/experiments/wsl_validation/summary.json": "a23dde558cf60ff0ac4527578016616a2081ff1a7afb9fd9a50003d29ad8c003",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/manifest.json": "02762145f18895b666adb66a4565b9729ca2656d8eb3fce7a178aad0af08aeda",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/result.json": "b0bc6cc1029ffeca08aa5984a215dc6755b79373114598998dae6446d7d00cd2",
    "assets/experiments/wsl_validation/1c_rectangular/cfc9d1f85d156c63f59c8b7188a59b78a675c24526b24eba99f1c55047ca265b/1c_results.json": "7a3b232dcc337a5ca7a027d7fad15bf5b28a6f899c2cd374a1d0469fc817c9f8",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/1c_results.json": "eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/1d_results.json": "f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01",
    "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/2a_results.json": "b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66",
    "final-2d-summary/generation-manifest.json": "26feee524c71a642934240b8ff6971f79cc9c11c66e230d4222d2af7710d7b1d",
    "final-2d-summary/results-index.csv": "fcb25b5c9583934f3b4864ba1f28220fcfd4c083151e6467f5f27bf442f06253",
    "final-2d-summary/convergence-summary.csv": "eccf71dc4fedf0dd32e82205ed86492f0ec593e57101fc6f04197708ab897974",
    "final-2d-summary/literature-comparison.md": "b1af4c2818527c80534c98211f49d7bb2d5d0b56d0c441a999a156d58b840563",
    "final-2d-summary/research-summary-zh.md": "6ce62427bd6ff5204c276077183a5a73c2fcc9a38c32d37dbdb1f53e1bfaabc2",
}

_RUN: Callable[..., object] | None = None


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _compact_utc(value: str) -> str:
    return value.replace("-", "").replace(":", "").replace(".", "")


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.close(descriptor)


def _write_json(path: Path, value: object) -> bytes:
    data = canonical_json_bytes(value)
    _write_bytes(path, data)
    return data


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _fsync_tree(root: Path) -> None:
    directories = [path for path in root.rglob("*") if path.is_dir()]
    for directory in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        _fsync_directory(directory)
    _fsync_directory(root)


@contextmanager
def _exclusive_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _completed(argv: Sequence[str]) -> object:
    runner = _RUN or subprocess.run
    return runner(list(argv), capture_output=True, text=True, check=False)


def _git_head(root: Path) -> str:
    result = _completed(("git", "-C", str(root), "rev-parse", "HEAD"))
    if int(getattr(result, "returncode")) != 0:
        raise RuntimeError(f"cannot read campaign git commit: {getattr(result, 'stderr', '')}")
    commit = str(getattr(result, "stdout")).strip()
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        raise RuntimeError("campaign git commit is not 40 lowercase hexadecimal characters")
    return commit


def _producer_environment() -> dict[str, object]:
    return {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": platform.platform(),
        "packages": dict(PACKAGE_VERSIONS),
        "backend": BACKEND_DESCRIPTION,
    }


def _analysis_environment() -> dict[str, object]:
    return {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": platform.platform(),
        "scipy": ANALYSIS_SCIPY_VERSION,
    }


def _observed_producer_environment() -> dict[str, object]:
    distribution_names = {
        "femwell": "femwell",
        "scikit-fem": "scikit-fem",
        "gmsh": "gmsh",
        "meshio": "meshio",
        "numpy": "numpy",
        "shapely": "shapely",
    }
    packages: dict[str, str | None] = {}
    for key, distribution in distribution_names.items():
        try:
            packages[key] = metadata.version(distribution)
        except metadata.PackageNotFoundError:
            packages[key] = None
    return {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": platform.platform(),
        "packages": packages,
        "backend": BACKEND_DESCRIPTION,
    }


def _observed_analysis_environment() -> dict[str, object]:
    try:
        scipy_version: str | None = metadata.version("scipy")
    except metadata.PackageNotFoundError:
        scipy_version = None
    return {
        "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": platform.platform(),
        "scipy": scipy_version,
    }


def _source_bases() -> dict[str, str]:
    return {
        "implementation-worktree": str(IMPLEMENTATION_ROOT.resolve(strict=True)),
        "project-root": str(PROJECT_ROOT.resolve(strict=True)),
        "results-root": str(RESULTS_ROOT.resolve(strict=True)),
    }


def _runtime_inventory(commit: str) -> list[dict[str, object]]:
    return [
        source_ref("implementation-worktree", IMPLEMENTATION_ROOT, IMPLEMENTATION_ROOT / path, commit)
        for path in RUNTIME_FILES
    ]


def _background_inventory() -> list[dict[str, object]]:
    project = [
        source_ref("project-root", PROJECT_ROOT, PROJECT_ROOT / path, SOLVER_BASELINE_COMMIT)
        for path in BACKGROUND_PROJECT_FILES
    ]
    results = [source_ref("results-root", RESULTS_ROOT, RESULTS_ROOT / path, None) for path in BACKGROUND_RESULT_FILES]
    inventory = project + results
    for record in inventory:
        lookup = Path(str(record["path"])).name
        if record["base_role"] == "project-root":
            lookup = str(record["path"])
        else:
            lookup = str(Path(str(record["path"])).relative_to(RESULTS_ROOT.resolve(strict=True)))
        expected = EXPECTED_BACKGROUND_HASHES[lookup]
        if record["sha256"] != expected:
            raise ValueError(f"frozen background hash mismatch for {lookup}")
    return inventory


def _solver_inventory() -> tuple[list[dict[str, object]], str]:
    identity = solver_source_identity(PROJECT_ROOT)
    aggregate = str(identity["aggregate_sha256"])
    entries = [
        source_ref("project-root", PROJECT_ROOT, PROJECT_ROOT / path, SOLVER_BASELINE_COMMIT)
        for path in sorted(SOLVER_SOURCE_FILES, key=lambda value: value.encode("utf-8"))
    ]
    return entries, aggregate


def _case_records() -> dict[str, dict[str, object]]:
    case_root = PROJECT_ROOT / "cases/research/progressive_s1"
    records: dict[str, dict[str, object]] = {}
    for case_id in CASE_IDS:
        loaded = load_case(case_root / BASE_CASE_FILES[case_id])
        records[case_id] = loaded.materialized_record()
    return records


def _invocation_entry(
    staging: Path,
    relative_path: str,
    planned_id: str,
    case_id: str,
    phase: str,
    level_id: str,
    record: Mapping[str, object],
) -> dict[str, object]:
    case = validate_case(record)
    return {
        "planned_id": planned_id,
        "case_id": case_id,
        "phase": phase,
        "level_id": level_id,
        "input": file_ref(staging, staging / relative_path),
        "case_fingerprint": case_fingerprint(case),
    }


def materialize_campaign(output_root: Path, spec_path: Path, plan_path: Path) -> Path:
    """Atomically publish one fully frozen S1 campaign and return its final root."""
    destination_parent = Path(output_root).resolve()
    destination_parent.mkdir(parents=True, exist_ok=True)
    raw_spec_source = Path(spec_path)
    raw_plan_source = Path(plan_path)
    if raw_spec_source.is_symlink() or raw_plan_source.is_symlink():
        raise ValueError("spec and plan sources must not be symlinks")
    spec_source = raw_spec_source.resolve(strict=True)
    plan_source = raw_plan_source.resolve(strict=True)
    if _sha256(spec_source.read_bytes()) != SPEC_SHA256:
        raise ValueError("approved S1 research spec hash mismatch")

    campaign_commit = _git_head(IMPLEMENTATION_ROOT)
    campaign_code_inventory = _runtime_inventory(campaign_commit)
    producer_environment = _producer_environment()
    analysis_environment = _analysis_environment()
    staging = Path(tempfile.mkdtemp(prefix=".s1-campaign-quarantine-", dir=destination_parent))

    base_records = _case_records()
    frozen_paths: list[str] = []
    base_refs: dict[str, dict[str, object]] = {}
    for case_id in CASE_IDS:
        relative = f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"
        _write_json(staging / relative, base_records[case_id])
        frozen_paths.append(relative)
        base_refs[case_id] = file_ref(staging, staging / relative)

    spec_relative = "frozen-inputs/research-design.md"
    plan_relative = "frozen-inputs/implementation-plan.md"
    _write_bytes(staging / spec_relative, spec_source.read_bytes())
    _write_bytes(staging / plan_relative, plan_source.read_bytes())
    frozen_paths.extend((spec_relative, plan_relative))
    frozen_spec = file_ref(staging, staging / spec_relative)
    frozen_plan = file_ref(staging, staging / plan_relative)

    mandatory_entries: list[dict[str, object]] = []
    for invocation in mandatory_plan(PROJECT_ROOT):
        record = materialize_case(base_records[invocation.case_id], invocation.level)
        relative = f"frozen-inputs/mandatory/{invocation.planned_id}.json"
        _write_json(staging / relative, record)
        frozen_paths.append(relative)
        entry = _invocation_entry(
            staging,
            relative,
            invocation.planned_id,
            invocation.case_id,
            invocation.phase,
            invocation.level.level_id,
            record,
        )
        if entry["case_fingerprint"] != PLANNED_CASE_FINGERPRINTS[invocation.planned_id]:
            raise ValueError(f"frozen fingerprint mismatch for {invocation.planned_id}")
        mandatory_entries.append(entry)

    adaptive_entries: list[dict[str, object]] = []
    for case_id in CASE_IDS:
        for kind in ("mesh", "domain"):
            invocation = adaptive_spec(case_id, kind)
            record = materialize_case(base_records[case_id], invocation.level)
            relative = f"frozen-inputs/adaptive/{invocation.planned_id}.json"
            _write_json(staging / relative, record)
            frozen_paths.append(relative)
            entry = _invocation_entry(
                staging,
                relative,
                invocation.planned_id,
                case_id,
                invocation.phase,
                invocation.level.level_id,
                record,
            )
            entry["adaptive_kind"] = kind
            adaptive_entries.append(entry)

    case_matrix = {
        "schema_version": 1,
        "kind": "progressive-s1-case-matrix",
        "nominal_area_um2": NOMINAL_AREA_UM2,
        "cases": [
            {
                "case_id": case_id,
                "base_input": base_refs[case_id],
                "geometry_kind": base_records[case_id]["geometry"]["kind"],
                "geometry_connectivity": (
                    "disconnected" if case_id in {"s1-slot-g0p10", "s1-hybrid-disconnected-g0p10"} else "connected"
                ),
            }
            for case_id in CASE_IDS
        ],
    }
    _write_json(staging / "case-matrix.json", case_matrix)
    frozen_paths.append("case-matrix.json")
    invocation_plan_record = {
        "schema_version": 1,
        "kind": "progressive-s1-invocation-plan",
        "mandatory": mandatory_entries,
        "adaptive_templates": adaptive_entries,
        "budget": {"mandatory": 30, "adaptive": 2, "retries": 2, "hard_limit": 34},
    }
    _write_json(staging / "invocation-plan.json", invocation_plan_record)
    frozen_paths.append("invocation-plan.json")

    solver_sources, solver_aggregate = _solver_inventory()
    if solver_aggregate != SOLVER_SOURCE_DIGEST:
        raise ValueError("stable solver source aggregate does not match the frozen digest")
    _write_json(
        staging / "solver-source-inventory.json",
        {
            "schema_version": 1,
            "kind": "progressive-s1-solver-source-inventory",
            "algorithm": "sha256-lines",
            "aggregate_sha256": solver_aggregate,
            "sources": solver_sources,
        },
    )
    frozen_paths.append("solver-source-inventory.json")
    background_sources = _background_inventory()
    _write_json(
        staging / "background-source-inventory.json",
        {
            "schema_version": 1,
            "kind": "progressive-s1-background-source-inventory",
            "sources": background_sources,
        },
    )
    frozen_paths.append("background-source-inventory.json")

    frozen_inventory = [
        file_ref(staging, staging / relative)
        for relative in sorted(frozen_paths, key=lambda value: value.encode("utf-8"))
    ]
    budget = {
        "mandatory": MANDATORY_LIMIT,
        "adaptive": ADAPTIVE_LIMIT,
        "retries": RETRY_LIMIT,
        "hard_limit": HARD_LIMIT,
    }
    campaign_seed = {
        "schema_version": 1,
        "kind": "progressive-s1-campaign-seed",
        "output_root": str(destination_parent),
        "solver_baseline_commit": SOLVER_BASELINE_COMMIT,
        "solver_source_sha256": SOLVER_SOURCE_DIGEST,
        "lock_relative_path": LOCK_RELATIVE_PATH,
        "lock_sha256": LOCK_SHA256,
        "campaign_code_commit": campaign_commit,
        "campaign_code_inventory": campaign_code_inventory,
        "frozen_input_inventory": frozen_inventory,
        "budget": budget,
    }
    campaign_id = f"s1c-{_sha256(canonical_json_bytes(campaign_seed))}"
    campaign_root = destination_parent / campaign_id
    lock_expected = source_ref(
        "project-root",
        PROJECT_ROOT,
        PROJECT_ROOT / LOCK_RELATIVE_PATH,
        SOLVER_BASELINE_COMMIT,
    )
    lineage_expected = {
        "solver_baseline_commit": SOLVER_BASELINE_COMMIT,
        "solver_source_sha256": SOLVER_SOURCE_DIGEST,
        "lock": lock_expected,
        "producer_environment": producer_environment,
        "analysis_environment": analysis_environment,
        "background_refs": background_sources,
        "spec": frozen_spec,
        "plan": frozen_plan,
        "campaign_code_inventory": campaign_code_inventory,
    }
    manifest = {
        "schema_version": 1,
        "kind": "progressive-s1-campaign-manifest",
        "campaign_id": campaign_id,
        "campaign_root": str(campaign_root),
        "created_at_utc": _utc_now(),
        "source_bases": _source_bases(),
        "source_commit": SOLVER_BASELINE_COMMIT,
        "campaign_code_commit": campaign_commit,
        "campaign_seed": campaign_seed,
        "frozen_spec": frozen_spec,
        "frozen_plan": frozen_plan,
        "case_matrix": file_ref(staging, staging / "case-matrix.json"),
        "invocation_plan": file_ref(staging, staging / "invocation-plan.json"),
        "lineage_expected": lineage_expected,
        "hypotheses": {
            "H-anchor": "generic rectangle stability and old-1C principal-index gate",
            "H-new-stable": "at least one new cross-section has an accepted returned bound track",
            "H-shape-resolved": "eligible d6-fine shape separation exceeds both empirical envelopes",
            "H-window-topology": "eligible topology-labelled groups differ in returned bound-track count",
        },
        "gates": [
            "artifact",
            "measurement",
            "mesh",
            "domain",
            "order",
            "identity",
            "old-1c",
        ],
        "comparison_pairs": {
            "mesh": ["m1-coarse:m1-medium", "m1-medium:m1-fine"],
            "domain": ["m1-fine:d6-fine"],
            "order": ["m1-fine:o2-fine"],
            "cross_shape_center": "d6-fine",
        },
        "state_vocabulary": ["supported", "refuted", "inconclusive"],
        "budget": budget,
    }
    _write_json(staging / "campaign-manifest.json", manifest)
    (staging / "preflight").mkdir()
    (staging / "ledger").mkdir()
    _write_bytes(staging / "ledger/run.lock", b"")
    _fsync_tree(staging)

    with _exclusive_lock(destination_parent / ".s1-materialize.lock"):
        if campaign_root.exists():
            raise FileExistsError(f"campaign ID already exists: {campaign_root}")
        os.rename(staging, campaign_root)
        _fsync_directory(destination_parent)
    return campaign_root


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _validated_manifest(campaign_root: Path) -> dict[str, object]:
    root = Path(campaign_root).resolve(strict=True)
    manifest_path = root / "campaign-manifest.json"
    if manifest_path.is_symlink():
        raise ValueError("campaign manifest must not be a symlink")
    record = _load_json(manifest_path)
    if not isinstance(record, dict):
        raise ValueError("campaign manifest must be an object")
    seed = record.get("campaign_seed")
    if not isinstance(seed, dict):
        raise ValueError("campaign manifest has no CampaignSeed")
    expected_id = f"s1c-{_sha256(canonical_json_bytes(seed))}"
    if record.get("campaign_id") != expected_id or root.name != expected_id:
        raise ValueError("campaign identity does not match its canonical seed")
    if record.get("campaign_root") != str(root):
        raise ValueError("campaign manifest root does not match the opened campaign")
    return record


def _command_evidence(argv: Sequence[str]) -> dict[str, object]:
    args = [str(part) for part in argv]
    try:
        result = _completed(args)
        exit_code = int(getattr(result, "returncode"))
        stdout = str(getattr(result, "stdout", ""))
        stderr = str(getattr(result, "stderr", ""))
    except Exception as error:
        return {
            "argv": args,
            "exit_code": -1,
            "stdout_utf8": "",
            "stderr_utf8": f"{type(error).__name__}: {error}",
            "parsed": None,
        }
    try:
        parsed: object | None = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        parsed = None
    return {
        "argv": args,
        "exit_code": exit_code,
        "stdout_utf8": stdout,
        "stderr_utf8": stderr,
        "parsed": parsed,
    }


def _capability_blockers(evidence: Mapping[str, object]) -> list[str]:
    blockers: list[str] = []
    if evidence["exit_code"] != 0 or not isinstance(evidence["parsed"], dict):
        return ["capabilities-command-failed"]
    parsed = evidence["parsed"]
    geometries = parsed.get("geometries")
    outputs = parsed.get("outputs")
    if not isinstance(geometries, dict):
        blockers.append("capabilities-geometries-invalid")
    else:
        for kind in GEOMETRY_KINDS:
            entry = geometries.get(kind)
            if not isinstance(entry, dict) or entry.get("supported") is not True:
                blockers.append(f"capabilities-missing-geometry:{kind}")
    if not isinstance(outputs, dict):
        blockers.append("capabilities-outputs-invalid")
    else:
        for output in ADVERTISED_OUTPUTS:
            entry = outputs.get(output)
            if not isinstance(entry, dict) or entry.get("supported") is not True:
                blockers.append(f"capabilities-missing-output:{output}")
        for forbidden in NON_CAPABILITY_CLAIMS:
            if forbidden in outputs:
                blockers.append(f"capabilities-forbidden-claim:{forbidden}")
    return blockers


def _check_blockers(checks: Sequence[Mapping[str, object]]) -> list[str]:
    blockers: list[str] = []
    if len(checks) != len(CASE_IDS):
        return ["check-count-invalid"]
    for case_id, evidence in zip(CASE_IDS, checks, strict=True):
        parsed = evidence["parsed"]
        if (
            evidence["exit_code"] != 0
            or not isinstance(parsed, dict)
            or parsed.get("status") != "valid"
            or parsed.get("case_id") != case_id
        ):
            blockers.append(f"check-failed:{case_id}")
    return blockers


def _quantity(record: Mapping[str, object], name: str) -> float:
    value = record.get(name)
    if not isinstance(value, Mapping) or set(value) != {"value", "unit"} or value.get("unit") != "um":
        raise ValueError(f"solver.{name} must be an exact um quantity")
    number = value["value"]
    if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(float(number)):
        raise ValueError(f"solver.{name} must be finite")
    if float(number) <= 0:
        raise ValueError(f"solver.{name} must be positive")
    return float(number)


def _numeric_audit(record: Mapping[str, object]) -> tuple[float, float]:
    solver = record.get("solver")
    if not isinstance(solver, Mapping):
        raise ValueError("solver must be an object")
    _quantity(solver, "mesh_size")
    _quantity(solver, "cladding_mesh_size")
    width = _quantity(solver, "domain_width")
    height = _quantity(solver, "domain_height")
    for name in ("mode_count", "mesh_order", "field_grid_points"):
        value = solver.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"solver.{name} must be a positive integer")
    guess = solver.get("effective_index_guess")
    if isinstance(guess, bool) or not isinstance(guess, (int, float)) or not math.isfinite(float(guess)):
        raise ValueError("solver.effective_index_guess must be finite")
    return width, height


def _geometry_entry(campaign_root: Path, input_ref: Mapping[str, object]) -> dict[str, object]:
    entry: dict[str, object] = {
        "case_id": "unknown",
        "input": dict(input_ref),
        "status": "failed",
        "blocker_reason": None,
        "nominal_area_um2": NOMINAL_AREA_UM2,
        "realized_area_um2": None,
        "relative_area_error": None,
        "realized_centroid_um": None,
        "bounds_um": None,
        "domain_bounds_um": None,
        "strictly_contained": None,
        "minimum_gap_um": None,
        "geometry_connectivity": None,
    }
    try:
        path = validate_file_ref(campaign_root, input_ref)
        raw = _load_json(path)
        if not isinstance(raw, dict):
            raise ValueError("materialized input must be an object")
        entry["case_id"] = str(raw.get("case_id", "unknown"))
        width, height = _numeric_audit(raw)
        case = load_case(path)
        regions = build_regions(case)
        polygons = tuple(regions.polygons.values())
        realized = unary_union(polygons)
        area = float(realized.area)
        relative_error = abs(area - NOMINAL_AREA_UM2) / NOMINAL_AREA_UM2
        domain_bounds = [-width / 2.0, -height / 2.0, width / 2.0, height / 2.0]
        domain = box(*domain_bounds)
        contained = bool(domain.contains(realized))
        gaps = [
            float(first.distance(second))
            for index, first in enumerate(polygons)
            for second in polygons[index + 1 :]
        ]
        positive_gaps = [gap for gap in gaps if gap > 0.0]
        connectivity = "disconnected" if positive_gaps else "connected"
        entry.update(
            {
                "realized_area_um2": area,
                "relative_area_error": relative_error,
                "realized_centroid_um": [float(realized.centroid.x), float(realized.centroid.y)],
                "bounds_um": [float(value) for value in realized.bounds],
                "domain_bounds_um": domain_bounds,
                "strictly_contained": contained,
                "minimum_gap_um": min(positive_gaps) if positive_gaps else None,
                "geometry_connectivity": connectivity,
            }
        )
        reasons: list[str] = []
        if relative_error > 0.001:
            reasons.append("realized-area-mismatch")
        if not contained:
            reasons.append("geometry-not-strictly-contained")
        if reasons:
            entry["blocker_reason"] = ";".join(reasons)
        else:
            entry["status"] = "passed"
    except Exception as error:
        entry["blocker_reason"] = f"geometry-audit-exception:{type(error).__name__}:{error}"
    return entry


def _audit_gate(name: str, expected: object, observed: object, passed: bool, reason: str | None = None) -> dict[str, object]:
    return {
        "name": name,
        "passed": passed,
        "expected": expected,
        "observed": observed,
        "reason": None if passed else (reason or f"{name}-mismatch"),
    }


def _safe_source_inventory(commit: str) -> tuple[list[dict[str, object]], list[str]]:
    present: list[dict[str, object]] = []
    missing: list[str] = []
    for relative in RUNTIME_FILES:
        try:
            present.append(
                source_ref(
                    "implementation-worktree",
                    IMPLEMENTATION_ROOT,
                    IMPLEMENTATION_ROOT / relative,
                    commit,
                )
            )
        except (OSError, ValueError):
            missing.append(relative)
    return present, missing


def _lineage_audit(campaign_root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    expected = deepcopy(manifest["lineage_expected"])
    bases_record = manifest["source_bases"]
    if not isinstance(bases_record, Mapping):
        raise ValueError("campaign source bases are invalid")
    bases = {key: Path(str(value)) for key, value in bases_record.items()}
    observed_head: str | None = None
    try:
        observed_head = _git_head(IMPLEMENTATION_ROOT)
    except Exception:
        pass
    status_result = _completed(("git", "-C", str(IMPLEMENTATION_ROOT), "status", "--porcelain", "--", *RUNTIME_FILES))
    campaign_clean = int(getattr(status_result, "returncode")) == 0 and str(getattr(status_result, "stdout", "")) == ""
    diff_result = _completed(
        (
            "git",
            "-C",
            str(PROJECT_ROOT),
            "diff",
            "--quiet",
            SOLVER_BASELINE_COMMIT,
            "--",
            *SOLVER_SOURCE_FILES,
        )
    )
    solver_clean = int(getattr(diff_result, "returncode")) == 0
    try:
        solver_digest: str | None = str(solver_source_identity(PROJECT_ROOT)["aggregate_sha256"])
    except Exception:
        solver_digest = None
    try:
        observed_lock: dict[str, object] | None = source_ref(
            "project-root", PROJECT_ROOT, PROJECT_ROOT / LOCK_RELATIVE_PATH, SOLVER_BASELINE_COMMIT
        )
    except Exception:
        observed_lock = None
    observed_producer = _observed_producer_environment()
    observed_analysis = _observed_analysis_environment()
    background_present: list[dict[str, object]] = []
    missing_background: list[str] = []
    expected_background = expected["background_refs"]
    if isinstance(expected_background, list):
        for record in expected_background:
            try:
                validate_source_ref(record, bases)
                background_present.append(deepcopy(record))
            except Exception:
                if isinstance(record, Mapping):
                    missing_background.append(str(record.get("path", "unknown")))
                else:
                    missing_background.append("invalid-source-ref")
    observed_spec: dict[str, object] | None = None
    observed_plan: dict[str, object] | None = None
    try:
        validate_file_ref(campaign_root, expected["spec"])
        observed_spec = file_ref(campaign_root, validate_file_ref(campaign_root, expected["spec"]))
    except Exception:
        pass
    try:
        validate_file_ref(campaign_root, expected["plan"])
        observed_plan = file_ref(campaign_root, validate_file_ref(campaign_root, expected["plan"]))
    except Exception:
        pass
    campaign_inventory, missing_campaign = _safe_source_inventory(observed_head or "0" * 40)
    frozen_expected = manifest["campaign_seed"]["frozen_input_inventory"]
    frozen_observed: list[dict[str, object]] = []
    if isinstance(frozen_expected, list):
        for record in frozen_expected:
            try:
                path = validate_file_ref(campaign_root, record)
                frozen_observed.append(file_ref(campaign_root, path))
            except Exception:
                continue
    observed = {
        "head_commit": observed_head,
        "solver_diff_clean": solver_clean,
        "solver_source_sha256": solver_digest,
        "lock": observed_lock,
        "producer_environment": observed_producer,
        "analysis_environment": observed_analysis,
        "background_refs": background_present,
        "missing_background_paths": sorted(missing_background),
        "spec": observed_spec,
        "plan": observed_plan,
        "campaign_code_inventory": campaign_inventory,
        "missing_campaign_code_paths": sorted(missing_campaign),
    }
    expected_campaign_commit = manifest["campaign_code_commit"]
    expected_python = str(IMPLEMENTATION_ROOT / ".environments/maxwell-2d/bin/python")
    gates = [
        _audit_gate("campaign-head", expected_campaign_commit, observed_head, observed_head == expected_campaign_commit),
        _audit_gate("campaign-code-clean", True, campaign_clean, campaign_clean),
        _audit_gate("solver-diff-clean", True, solver_clean, solver_clean),
        _audit_gate(
            "solver-source-sha256",
            expected["solver_source_sha256"],
            solver_digest,
            solver_digest == expected["solver_source_sha256"],
        ),
        _audit_gate("lock", expected["lock"], observed_lock, observed_lock == expected["lock"]),
        _audit_gate(
            "producer-environment",
            expected["producer_environment"],
            observed_producer,
            observed_producer == expected["producer_environment"],
        ),
        _audit_gate(
            "analysis-environment",
            expected["analysis_environment"],
            observed_analysis,
            observed_analysis == expected["analysis_environment"],
        ),
        _audit_gate(
            "background-refs",
            expected_background,
            background_present,
            not missing_background and background_present == expected_background,
        ),
        _audit_gate("spec", expected["spec"], observed_spec, observed_spec == expected["spec"]),
        _audit_gate("plan", expected["plan"], observed_plan, observed_plan == expected["plan"]),
        _audit_gate(
            "campaign-code-inventory",
            expected["campaign_code_inventory"],
            campaign_inventory,
            not missing_campaign and campaign_inventory == expected["campaign_code_inventory"],
        ),
        _audit_gate(
            "frozen-input-inventory",
            frozen_expected,
            frozen_observed,
            frozen_observed == frozen_expected,
        ),
        _audit_gate("python-executable", expected_python, sys.executable, sys.executable == expected_python),
    ]
    blocker_reasons = [str(gate["reason"]) for gate in gates if not gate["passed"]]
    return {
        "status": "passed" if not blocker_reasons else "failed",
        "blocker_reasons": blocker_reasons,
        "solver_source_inventory": deepcopy(_find_frozen_ref(manifest, "solver-source-inventory.json")),
        "expected": expected,
        "observed": observed,
        "gates": gates,
    }


def _find_frozen_ref(manifest: Mapping[str, object], relative_path: str) -> dict[str, object]:
    inventory = manifest["campaign_seed"]["frozen_input_inventory"]
    if not isinstance(inventory, list):
        raise ValueError("frozen input inventory is invalid")
    for record in inventory:
        if isinstance(record, dict) and record.get("relative_path") == relative_path:
            return record
    raise ValueError(f"missing frozen input ref: {relative_path}")


def _base_check_evidence(
    campaign_root: Path,
    manifest: Mapping[str, object],
    launcher: Path,
    case_id: str,
) -> dict[str, object]:
    relative = f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"
    argv = (str(launcher), "check", str(campaign_root / relative))
    try:
        validate_file_ref(campaign_root, _find_frozen_ref(manifest, relative))
    except Exception as error:
        return {
            "argv": list(argv),
            "exit_code": -1,
            "stdout_utf8": "",
            "stderr_utf8": f"{type(error).__name__}: {error}",
            "parsed": None,
        }
    return _command_evidence(argv)


def _preflight_payload(campaign_root: Path, manifest: Mapping[str, object], created: str) -> dict[str, object]:
    campaign_manifest_ref = file_ref(campaign_root, campaign_root / "campaign-manifest.json")
    preflight_commit = _git_head(IMPLEMENTATION_ROOT)
    preflight_code_inventory = _runtime_inventory(preflight_commit)
    launcher = IMPLEMENTATION_ROOT / "bin/notes7-modes"
    capabilities = _command_evidence((str(launcher), "capabilities"))
    checks = [_base_check_evidence(campaign_root, manifest, launcher, case_id) for case_id in CASE_IDS]
    invocation_plan_path = validate_file_ref(campaign_root, manifest["invocation_plan"])
    invocation_plan_record = _load_json(invocation_plan_path)
    if not isinstance(invocation_plan_record, dict):
        raise ValueError("invocation plan must be an object")
    templates = [
        *invocation_plan_record.get("mandatory", []),
        *invocation_plan_record.get("adaptive_templates", []),
    ]
    geometry_audit = [
        _geometry_entry(campaign_root, entry["input"])
        if isinstance(entry, dict) and isinstance(entry.get("input"), dict)
        else {
            "case_id": "unknown",
            "input": {},
            "status": "failed",
            "blocker_reason": "geometry-audit-invalid-invocation-entry",
            "nominal_area_um2": None,
            "realized_area_um2": None,
            "relative_area_error": None,
            "realized_centroid_um": None,
            "bounds_um": None,
            "domain_bounds_um": None,
            "strictly_contained": None,
            "minimum_gap_um": None,
            "geometry_connectivity": None,
        }
        for entry in templates
    ]
    lineage = _lineage_audit(campaign_root, manifest)
    blockers = _capability_blockers(capabilities)
    blockers.extend(_check_blockers(checks))
    blockers.extend(
        str(entry["blocker_reason"])
        for entry in geometry_audit
        if entry["status"] != "passed"
    )
    blockers.extend(str(reason) for reason in lineage["blocker_reasons"])
    status = "accepted" if not blockers else "blocked"
    return {
        "schema_version": 1,
        "kind": "progressive-s1-preflight-seed",
        "campaign_id": manifest["campaign_id"],
        "created_at_utc": created,
        "campaign_manifest": campaign_manifest_ref,
        "preflight_code_inventory": preflight_code_inventory,
        "capabilities": capabilities,
        "checks": checks,
        "geometry_audit": geometry_audit,
        "lineage_audit": lineage,
        "solver_invocations": 0,
        "status": status,
        "blocker_reason": None if not blockers else ";".join(blockers),
    }


def run_preflight(campaign_root: Path) -> Path:
    """Publish the campaign's one exclusive zero-solve preflight authority."""
    root = Path(campaign_root).resolve(strict=True)
    manifest = _validated_manifest(root)
    authority_root = root / "preflight/authoritative"
    lock_path = root / "ledger/run.lock"
    with _exclusive_lock(lock_path):
        if authority_root.exists():
            raise FileExistsError(f"authoritative preflight already exists: {authority_root}")
        created = _utc_now()
        seed = _preflight_payload(root, manifest, created)
        preflight_hash = _sha256(canonical_json_bytes(seed))
        preflight_id = f"s1p-{_compact_utc(created)}-{preflight_hash}"
        report = {**seed, "preflight_id": preflight_id}
        report_bytes = canonical_json_bytes(report)
        quarantine = Path(tempfile.mkdtemp(prefix=".s1-preflight-quarantine-", dir=root.parent))
        _write_bytes(quarantine / "preflight-report.json", report_bytes)
        report_ref = file_ref_from_bytes("preflight/authoritative/preflight-report.json", report_bytes)
        authority_payload = {
            "schema_version": 1,
            "kind": "progressive-s1-preflight-authority",
            "campaign_id": manifest["campaign_id"],
            "preflight_id": preflight_id,
            "preflight_report": report_ref,
            "status": seed["status"],
            "created_at_utc": created,
        }
        authority = {
            **authority_payload,
            "authority_id": f"s1pa-{_sha256(canonical_json_bytes(authority_payload))}",
        }
        _write_json(quarantine / "preflight-authority.json", authority)
        _fsync_tree(quarantine)
        os.rename(quarantine, authority_root)
        _fsync_directory(authority_root.parent)
    return authority_root


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Immutable progressive S1 zero-solve campaign operations")
    commands = parser.add_subparsers(dest="command", required=True)
    materialize = commands.add_parser("materialize")
    materialize.add_argument("--output-root", type=Path, required=True)
    materialize.add_argument("--spec-path", "--spec", dest="spec_path", type=Path, required=True)
    materialize.add_argument("--plan-path", "--plan", dest="plan_path", type=Path, required=True)
    preflight = commands.add_parser("preflight")
    preflight.add_argument("--campaign-root", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "materialize":
        result = materialize_campaign(args.output_root, args.spec_path, args.plan_path)
    else:
        result = run_preflight(args.campaign_root)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
