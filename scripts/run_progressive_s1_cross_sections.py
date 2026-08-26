#!/usr/bin/env python3
"""Materialize, authorize, and execute the immutable progressive S1 campaign.

Producer execution is confined to the frozen ``bin/notes7-modes solve``
subprocess contract.  Campaign orchestration never imports or changes solver
workflow code.
"""

from __future__ import annotations

import argparse
import csv
from contextlib import contextmanager
from copy import deepcopy
import ctypes
from datetime import datetime, timezone
import errno
import fcntl
import hashlib
import html
from importlib import metadata
import json
import io
import math
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Callable, Iterable, Mapping, Sequence

import numpy as np
from shapely.geometry import box
from shapely.ops import unary_union

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.geometry import build_regions
from experiments.maxwell_modes.schema import load_case, validate_case
from scripts.progressive_s1_analysis import (
    BundleEvidence,
    CommonFailureEvidence,
    FILE_REF_KEYS,
    GateRecord,
    audit_anchor_seed_contract,
    build_mode_tracks,
    canonical_json_bytes,
    classify_case,
    compare_tracks,
    common_failure_evidence,
    count_claim_events,
    count_retry_claims,
    decide_stage,
    decode_complex,
    evaluate_h_anchor,
    evaluate_h_new_stable,
    evaluate_h_shape_resolved,
    evaluate_h_window_topology,
    file_ref,
    file_ref_from_bytes,
    reduce_common_blocker,
    sampled_poynting_evidence,
    select_adaptive_specs,
    source_ref,
    validate_bundle,
    validate_bundle_file_inventory,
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
PYTHON_VERSION = "3.12.3"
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
CAMPAIGN_SEED_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "output_root",
        "solver_baseline_commit",
        "solver_source_sha256",
        "lock_relative_path",
        "lock_sha256",
        "campaign_code_commit",
        "campaign_code_inventory",
        "frozen_input_inventory",
        "budget",
    }
)
LINEAGE_EXPECTED_KEYS = frozenset(
    {
        "solver_baseline_commit",
        "solver_source_sha256",
        "lock",
        "producer_environment",
        "analysis_environment",
        "background_refs",
        "spec",
        "plan",
        "campaign_code_inventory",
    }
)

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
_POPEN: Callable[..., object] | None = None

AUTHORIZATION_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "campaign_root",
        "stage",
        "allowed_actions",
        "preflight_id",
        "preflight_report",
        "anchor_analysis_manifest",
        "anchor_decision",
        "claim_count_before",
        "max_new_claims",
        "campaign_claim_ceiling",
        "authorization_message_utf8",
        "authorization_message_sha256",
        "authorized_at_utc",
        "authorization_id",
    }
)
TERMINATION_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "preflight_report",
        "ledger_tail",
        "phase_at_request",
        "claims_at_request",
        "termination_message_utf8",
        "termination_message_sha256",
        "requested_at_utc",
        "termination_id",
    }
)
PREFLIGHT_AUTHORITY_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "preflight_id",
        "preflight_report",
        "status",
        "created_at_utc",
        "authority_id",
    }
)
PREFLIGHT_REPORT_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "campaign_manifest",
        "preflight_code_inventory",
        "capabilities",
        "checks",
        "geometry_audit",
        "lineage_audit",
        "solver_invocations",
        "status",
        "blocker_reason",
        "preflight_id",
    }
)
ANALYSIS_MANIFEST_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "analysis_id",
        "analysis_seed",
        "output_inventory",
    }
)
ANALYSIS_SEED_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "scope",
        "parent_analysis_manifest",
        "termination_request",
        "analysis_code_inventory",
        "source_inventory",
    }
)
ANALYSIS_SCOPE_KEYS = frozenset({"kind", "case_id"})
ANCHOR_DECISION_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "analysis_id",
        "case_id",
        "conclusion",
        "reason_code",
        "gate_record_refs",
        "old_1c_comparison",
        "claims_used",
        "main_enabled",
        "decision_id",
    }
)
OLD_1C_COMPARISON_KEYS = frozenset(
    {
        "reference_principal_real",
        "fine_principal_real",
        "absolute_difference",
        "operator",
        "threshold",
        "passed",
        "reason_code",
    }
)
ADAPTIVE_SELECTION_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "source_analysis_id",
        "source_analysis_manifest",
        "candidate_scores",
        "selected",
        "selection_id",
    }
)
SELECTED_SPEC_KEYS = frozenset(
    {
        "rank",
        "case_id",
        "kind",
        "planned_id",
        "level_id",
        "input_sha256",
        "case_fingerprint",
    }
)
CANDIDATE_SCORE_KEYS = frozenset(
    {"case_id", "mesh_score", "domain_score", "score", "kind", "rank"}
)
PHASE_PARENT_KEYS = frozenset(
    {
        "preflight_report",
        "authorization",
        "anchor_analysis_manifest",
        "anchor_decision",
        "fixed_analysis_manifest",
        "adaptive_selection",
        "case_analysis_manifests",
    }
)
RETRY_PARENT_KEYS = frozenset({"attempt_id", "claim_event", "finish_event"})
DIRECTORY_REF_KEYS = frozenset({"relative_path"})
PUBLISHED_BUNDLE_KEYS = frozenset({"directory", "manifest"})
CLAIM_EVENT_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "ordinal",
        "ledger_tail",
        "attempt_id",
        "planned_id",
        "attempt_number",
        "retry_parent",
        "phase",
        "authorization_id",
        "authorization_sha256",
        "phase_parent_refs",
        "input_sha256",
        "case_fingerprint",
        "command",
        "solver_source_sha256",
        "campaign_code_commit",
        "claimed_at_utc",
        "event_id",
    }
)
SPAWN_EVENT_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "ordinal",
        "attempt_id",
        "claim_event_id",
        "claim_event_ref",
        "pid",
        "spawned_at_utc",
        "event_id",
    }
)
FINISH_EVENT_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "ordinal",
        "attempt_id",
        "claim_event_id",
        "claim_event_ref",
        "spawn_event_ref",
        "finished_at_utc",
        "duration_s",
        "outcome",
        "process_started",
        "exit_code",
        "stdout",
        "stderr",
        "producer_status",
        "bundle_status",
        "published_bundle",
        "quarantine_path",
        "reason_code",
        "event_id",
    }
)
EVENT_KINDS = frozenset({"claim", "spawn", "finish"})
BUNDLE_STATUSES = frozenset(
    {
        "accepted",
        "rejected-physics",
        "grid-sensitive",
        "sensitivity-failed",
        "measurement-invalid",
        "failed",
        "unsupported",
    }
)
STATUS_DEFINITIONS = {
    "accepted": {"availability": "current", "meaning": "all-applicable-gates-passed"},
    "rejected-physics": {
        "availability": "schema-only",
        "meaning": "future-independent-physical-gate",
    },
    "grid-sensitive": {"availability": "current", "meaning": "final-mesh-pair-failed"},
    "sensitivity-failed": {
        "availability": "current",
        "meaning": "domain-or-order-stability-failed",
    },
    "measurement-invalid": {
        "availability": "current",
        "meaning": "artifact-quality-or-identity-invalid",
    },
    "failed": {"availability": "current", "meaning": "producer-or-bundle-incomplete"},
    "unsupported": {
        "availability": "current",
        "meaning": "workflow-or-returned-window-insufficient",
        "no_bound_reason": "spectral-coverage-insufficient-for-no-bound",
    },
}
REPORT_CSV_COLUMNS = {
    "results-index.csv": (
        "ordinal", "attempt_id", "planned_id", "retry_parent", "case_id", "level_id",
        "evidence_role", "evidence_level", "input_sha256", "case_fingerprint",
        "raw_manifest_sha256", "producer_status", "attempt_state", "bundle_status",
        "case_conclusion", "exit_code", "duration_s", "bundle_path",
    ),
    "mode-metrics.csv": (
        "case_id", "level_id", "track_id", "cluster_id", "raw_mode_index", "bound",
        "re_neff", "im_neff", "re_beta_per_um", "im_beta_per_um", "effective_area_um2",
        "confinement", "te_fraction", "metric_basis", "power_w", "power_error",
        "eigenpair_residual", "fields_sha256",
    ),
    "convergence-summary.csv": (
        "case_id", "track_id", "left_level", "right_level", "delta_neff", "field_overlap",
        "phase_rotation_rad", "effective_area_relative_drift", "confinement_drift",
        "te_fraction_drift", "gate_pass",
    ),
    "sensitivity-summary.csv": (
        "case_id", "track_id", "left_level", "right_level", "delta_neff", "field_overlap",
        "phase_rotation_rad", "effective_area_relative_drift", "confinement_drift",
        "te_fraction_drift", "gate_pass", "comparison_kind", "not_applicable_reason",
    ),
    "rejection-ledger.csv": (
        "scope", "case_id", "planned_id", "track_id", "status", "gate", "observed",
        "operator", "threshold", "reason", "metrics_still_usable",
    ),
    "artifact-inventory.csv": (
        "relative_path", "bytes", "sha256", "physical_role", "parent_manifest_path",
        "parent_manifest_sha256",
    ),
    "background-evidence.csv": (
        "role", "absolute_path", "sha256", "source_commit", "usage_limit",
        "availability_note",
    ),
}
REPORT_SEED_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "analysis_id",
        "analysis_manifest",
        "report_code_inventory",
    }
)
REPORT_MANIFEST_KEYS = frozenset(
    {"schema_version", "kind", "campaign_id", "report_id", "report_seed", "file_inventory"}
)
CAMPAIGN_FILE_MANIFEST_KEYS = frozenset(
    {"schema_version", "kind", "campaign_id", "report_id", "file_inventory", "source_inventory"}
)
TERMINAL_AUTHORITY_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "analysis_id",
        "analysis_manifest",
        "report_id",
        "report_manifest",
        "decision",
        "created_at_utc",
        "authority_id",
    }
)
NEXT_STAGE_DECISION_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "campaign_id",
        "report_id",
        "analysis_id",
        "created_at_utc",
        "decision",
        "blocker_reason",
        "case_conclusions",
        "budget",
        "evidence",
        "recommendation_only",
        "s2_authorized",
        "decision_id",
    }
)
ANCHOR_TERMINAL_REASONS = (
    "artifact-",
    "measurement-",
    "producer-bundle-incomplete",
    "producer-process-failed",
    "producer-output-invalid",
    "spawn-failed",
    "anchor-seed-contract-invalid",
)
ANCHOR_AUDIT_MARKER = "|anchor-audit-file-ref="
ANCHOR_AUDIT_KEYS = frozenset(
    {
        "schema_version",
        "kind",
        "case_id",
        "level_id",
        "manifest_sha256",
        "phi_rad",
        "common_window_um",
        "common_grid_points",
        "modes",
        "passed",
        "status",
        "reason_codes",
    }
)
ANCHOR_POST_AUDIT_REASON_PREFIXES = (
    "producer-output-invalid",
    "producer-rejected",
    "bundle-measurement-invalid",
    "imaginary-neff-quality",
    "eigen-residual-quality",
    "power-normalization-quality",
)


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


def _rename_directory_noreplace(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
    """Atomically rename one directory while refusing every existing target."""
    renameat2 = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "atomic no-replace directory rename is unavailable")
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    renameat2.restype = ctypes.c_int
    at_fdcwd = -100
    rename_noreplace = 1
    result = renameat2(
        at_fdcwd,
        os.fsencode(source),
        at_fdcwd,
        os.fsencode(target),
        rename_noreplace,
    )
    if result != 0:
        error_number = ctypes.get_errno()
        if error_number == errno.EEXIST:
            raise FileExistsError(error_number, os.strerror(error_number), str(target))
        raise OSError(error_number, os.strerror(error_number), str(target))


@contextmanager
def _exclusive_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(f"campaign lock is busy: {path}") from error
        try:
            yield handle.fileno()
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
        "python": PYTHON_VERSION,
        "platform": platform.platform(),
        "packages": dict(PACKAGE_VERSIONS),
        "backend": BACKEND_DESCRIPTION,
    }


def _analysis_environment() -> dict[str, object]:
    return {
        "python": PYTHON_VERSION,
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


def _runtime_status() -> object:
    return _completed(
        (
            "git",
            "-C",
            str(IMPLEMENTATION_ROOT),
            "status",
            "--porcelain",
            "--",
            *RUNTIME_FILES,
        )
    )


def _clean_runtime_snapshot(
    label: str,
) -> tuple[str, list[dict[str, object]]]:
    initial_commit = _git_head(IMPLEMENTATION_ROOT)
    initial_status = _runtime_status()
    if int(getattr(initial_status, "returncode")) != 0:
        raise ValueError(f"{label} runtime status cannot be read")
    if str(getattr(initial_status, "stdout", "")):
        raise ValueError(f"{label} runtime is dirty")
    inventory = _runtime_inventory(initial_commit)
    final_commit = _git_head(IMPLEMENTATION_ROOT)
    final_status = _runtime_status()
    if int(getattr(final_status, "returncode")) != 0:
        raise ValueError(f"{label} runtime status cannot be read")
    if str(getattr(final_status, "stdout", "")):
        raise ValueError(f"{label} runtime is dirty")
    if final_commit != initial_commit:
        raise ValueError(f"{label} runtime changed while taking its snapshot")
    return initial_commit, inventory


def _validate_recorded_runtime_inventory(
    inventory: object,
    bases: Mapping[str, Path],
    label: str,
    expected_commit: str | None = None,
) -> str:
    if (
        not isinstance(inventory, list)
        or len(inventory) != len(RUNTIME_FILES)
        or [record.get("path") for record in inventory if isinstance(record, Mapping)]
        != list(RUNTIME_FILES)
    ):
        raise ValueError(f"{label} code inventory is not the fixed three-file inventory")
    commits: set[str] = set()
    for reference in inventory:
        validate_source_ref(reference, bases)
        if not isinstance(reference, Mapping) or reference.get("base_role") != "implementation-worktree":
            raise ValueError(f"{label} code inventory has the wrong source role")
        commit = reference.get("source_commit")
        if not isinstance(commit, str):
            raise ValueError(f"{label} code inventory has no source commit")
        commits.add(commit)
    if len(commits) != 1:
        raise ValueError(f"{label} code inventory does not use a single commit")
    commit = next(iter(commits))
    if expected_commit is not None and commit != expected_commit:
        raise ValueError(f"{label} code inventory has the wrong source commit")
    return commit


def _require_live_runtime(
    expected_commit: str,
    expected_inventory: object,
    label: str,
) -> None:
    current_commit, observed = _clean_runtime_snapshot(f"{label} live campaign")
    if current_commit != expected_commit:
        raise ValueError(f"{label} live campaign runtime commit mismatch")
    if not isinstance(expected_inventory, list) or observed != expected_inventory:
        raise ValueError(f"{label} live campaign runtime inventory mismatch")


def _require_live_campaign_runtime(manifest: Mapping[str, object]) -> None:
    seed = manifest.get("campaign_seed")
    if not isinstance(seed, Mapping):
        raise ValueError("campaign manifest has no runtime seed")
    commit = seed.get("campaign_code_commit")
    if not isinstance(commit, str):
        raise ValueError("campaign manifest has no runtime commit")
    _require_live_runtime(commit, seed.get("campaign_code_inventory"), "campaign")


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


def _validate_frozen_solver_inventory(
    record: object, bases: Mapping[str, Path]
) -> None:
    if (
        not isinstance(record, Mapping)
        or set(record)
        != {"schema_version", "kind", "algorithm", "aggregate_sha256", "sources"}
        or record.get("schema_version") != 1
        or record.get("kind") != "progressive-s1-solver-source-inventory"
        or record.get("algorithm") != "sha256-lines"
    ):
        raise ValueError("frozen solver inventory schema is invalid")
    sources = record.get("sources")
    expected_paths = sorted(SOLVER_SOURCE_FILES, key=lambda value: value.encode("utf-8"))
    if (
        not isinstance(sources, list)
        or len(sources) != len(expected_paths)
        or [source.get("path") for source in sources if isinstance(source, Mapping)]
        != expected_paths
    ):
        raise ValueError("frozen solver inventory paths are invalid")
    aggregate_rows: list[str] = []
    for expected_path, source in zip(expected_paths, sources, strict=True):
        validate_source_ref(source, bases)
        if (
            not isinstance(source, Mapping)
            or source.get("base_role") != "project-root"
            or source.get("path") != expected_path
            or source.get("source_commit") != SOLVER_BASELINE_COMMIT
        ):
            raise ValueError("frozen solver inventory source identity is invalid")
        aggregate_rows.append(f"{source['sha256']}  {expected_path}\n")
    aggregate = _sha256("".join(aggregate_rows).encode("utf-8"))
    if aggregate != SOLVER_SOURCE_DIGEST or record.get("aggregate_sha256") != aggregate:
        raise ValueError("frozen solver inventory aggregate is invalid")


def _validate_frozen_background_inventory(
    record: object, bases: Mapping[str, Path]
) -> None:
    if (
        not isinstance(record, Mapping)
        or set(record) != {"schema_version", "kind", "sources"}
        or record.get("schema_version") != 1
        or record.get("kind") != "progressive-s1-background-source-inventory"
    ):
        raise ValueError("frozen background inventory schema is invalid")
    expected: list[tuple[str, str, str | None, str]] = [
        (
            "project-root",
            relative,
            SOLVER_BASELINE_COMMIT,
            EXPECTED_BACKGROUND_HASHES[relative],
        )
        for relative in BACKGROUND_PROJECT_FILES
    ]
    expected.extend(
        (
            "results-root",
            str((bases["results-root"] / relative).resolve(strict=True)),
            None,
            EXPECTED_BACKGROUND_HASHES[relative],
        )
        for relative in BACKGROUND_RESULT_FILES
    )
    sources = record.get("sources")
    if not isinstance(sources, list) or len(sources) != len(expected):
        raise ValueError("frozen background inventory membership is invalid")
    for source, (role, path, commit, digest) in zip(sources, expected, strict=True):
        validate_source_ref(source, bases)
        if (
            not isinstance(source, Mapping)
            or source.get("base_role") != role
            or source.get("path") != path
            or source.get("source_commit") != commit
            or source.get("sha256") != digest
        ):
            raise ValueError("frozen background inventory source identity is invalid")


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

    campaign_commit, campaign_code_inventory = _clean_runtime_snapshot(
        "campaign materialization"
    )
    producer_environment = _producer_environment()
    analysis_environment = _analysis_environment()
    lock_expected = source_ref(
        "project-root",
        PROJECT_ROOT,
        PROJECT_ROOT / LOCK_RELATIVE_PATH,
        SOLVER_BASELINE_COMMIT,
    )
    if lock_expected["sha256"] != LOCK_SHA256:
        raise ValueError("frozen lock hash does not match the prescribed lock hash")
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
        _rename_directory_noreplace(staging, campaign_root)
        _fsync_directory(destination_parent)
    return campaign_root


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_manifest_foundation(campaign_root: Path) -> dict[str, object]:
    root = Path(campaign_root).resolve(strict=True)
    manifest_path = root / "campaign-manifest.json"
    if manifest_path.is_symlink():
        raise ValueError("campaign manifest must not be a symlink")
    record = _load_json(manifest_path)
    if not isinstance(record, dict):
        raise ValueError("campaign manifest must be an object")
    seed = record.get("campaign_seed")
    if not isinstance(seed, dict) or set(seed) != CAMPAIGN_SEED_KEYS:
        raise ValueError("campaign manifest has no exact CampaignSeed")
    expected_id = f"s1c-{_sha256(canonical_json_bytes(seed))}"
    if record.get("campaign_id") != expected_id or root.name != expected_id:
        raise ValueError("campaign identity does not match its canonical seed")
    if record.get("campaign_root") != str(root):
        raise ValueError("campaign manifest root does not match the opened campaign")
    return record


def _finite_json_value(value: object) -> object:
    """Return a canonical-JSON-safe copy of already parsed JSON evidence."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, list):
        return [_finite_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _finite_json_value(item) for key, item in value.items()}
    return None


def _blocked_manifest_foundation(campaign_root: Path) -> dict[str, object]:
    """Recover finite, filesystem-grounded evidence after foundation rejection."""
    root = Path(campaign_root).resolve(strict=True)
    try:
        loaded = _load_json(root / "campaign-manifest.json")
    except Exception:
        loaded = {}
    finite = _finite_json_value(loaded)
    manifest = finite if isinstance(finite, dict) else {}

    raw_seed = loaded.get("campaign_seed") if isinstance(loaded, dict) else None
    authenticated_seed: dict[str, object] | None = None
    if isinstance(raw_seed, dict) and set(raw_seed) == CAMPAIGN_SEED_KEYS:
        try:
            if root.name == f"s1c-{_sha256(canonical_json_bytes(raw_seed))}":
                authenticated_seed = deepcopy(raw_seed)
        except (TypeError, ValueError):
            pass
    if authenticated_seed is None:
        frozen_inventory: list[dict[str, object]] = []
        for relative in _expected_frozen_paths():
            try:
                frozen_inventory.append(file_ref(root, root / relative))
            except Exception:
                continue
        authenticated_seed = {
            "schema_version": 1,
            "kind": "progressive-s1-campaign-seed",
            "output_root": str(root.parent),
            "solver_baseline_commit": SOLVER_BASELINE_COMMIT,
            "solver_source_sha256": SOLVER_SOURCE_DIGEST,
            "lock_relative_path": LOCK_RELATIVE_PATH,
            "lock_sha256": LOCK_SHA256,
            "campaign_code_commit": "0" * 40,
            "campaign_code_inventory": [],
            "frozen_input_inventory": frozen_inventory,
            "budget": {
                "mandatory": MANDATORY_LIMIT,
                "adaptive": ADAPTIVE_LIMIT,
                "retries": RETRY_LIMIT,
                "hard_limit": HARD_LIMIT,
            },
        }
    manifest["campaign_id"] = root.name
    manifest["campaign_root"] = str(root)
    manifest["campaign_seed"] = authenticated_seed
    if not isinstance(manifest.get("source_bases"), dict):
        manifest["source_bases"] = _source_bases()
    if not isinstance(manifest.get("lineage_expected"), dict):
        manifest["lineage_expected"] = {}
    return manifest


def _expected_frozen_paths() -> list[str]:
    paths = [
        "background-source-inventory.json",
        "case-matrix.json",
        "invocation-plan.json",
        "solver-source-inventory.json",
        "frozen-inputs/research-design.md",
        "frozen-inputs/implementation-plan.md",
    ]
    paths.extend(f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}" for case_id in CASE_IDS)
    paths.extend(
        f"frozen-inputs/mandatory/{invocation.planned_id}.json"
        for invocation in mandatory_plan(PROJECT_ROOT)
    )
    paths.extend(
        f"frozen-inputs/adaptive/{adaptive_spec(case_id, kind).planned_id}.json"
        for case_id in CASE_IDS
        for kind in ("mesh", "domain")
    )
    return sorted(paths, key=lambda value: value.encode("utf-8"))


def _ref_by_path(inventory: object) -> dict[str, dict[str, object]]:
    if not isinstance(inventory, list):
        return {}
    result: dict[str, dict[str, object]] = {}
    for record in inventory:
        if isinstance(record, dict) and isinstance(record.get("relative_path"), str):
            result[str(record["relative_path"])] = record
    return result


def _environment_expected_valid(record: object, *, analysis: bool) -> bool:
    if not isinstance(record, dict):
        return False
    if analysis:
        return (
            set(record) == {"python", "platform", "scipy"}
            and record["python"] == PYTHON_VERSION
            and isinstance(record["platform"], str)
            and record["scipy"] == ANALYSIS_SCIPY_VERSION
        )
    return (
        set(record) == {"python", "platform", "packages", "backend"}
        and record["python"] == PYTHON_VERSION
        and isinstance(record["platform"], str)
        and record["packages"] == PACKAGE_VERSIONS
        and record["backend"] == BACKEND_DESCRIPTION
    )


def _manifest_identity_blockers(campaign_root: Path, manifest: Mapping[str, object]) -> list[str]:
    root = Path(campaign_root).resolve(strict=True)
    seed = manifest["campaign_seed"]
    assert isinstance(seed, dict)
    blockers: list[str] = []
    exact_budget = {"mandatory": 30, "adaptive": 2, "retries": 2, "hard_limit": 34}
    expected_manifest_fields = {
        "schema_version": 1,
        "kind": "progressive-s1-campaign-manifest",
        "hypotheses": {
            "H-anchor": "generic rectangle stability and old-1C principal-index gate",
            "H-new-stable": "at least one new cross-section has an accepted returned bound track",
            "H-shape-resolved": "eligible d6-fine shape separation exceeds both empirical envelopes",
            "H-window-topology": "eligible topology-labelled groups differ in returned bound-track count",
        },
        "gates": ["artifact", "measurement", "mesh", "domain", "order", "identity", "old-1c"],
        "comparison_pairs": {
            "mesh": ["m1-coarse:m1-medium", "m1-medium:m1-fine"],
            "domain": ["m1-fine:d6-fine"],
            "order": ["m1-fine:o2-fine"],
            "cross_shape_center": "d6-fine",
        },
        "state_vocabulary": ["supported", "refuted", "inconclusive"],
    }
    for field, expected_value in expected_manifest_fields.items():
        if manifest.get(field) != expected_value:
            blockers.append(f"manifest-identity:manifest-{field.replace('_', '-')}")
    scalar_expectations = {
        "schema_version": 1,
        "kind": "progressive-s1-campaign-seed",
        "output_root": str(root.parent),
        "solver_baseline_commit": SOLVER_BASELINE_COMMIT,
        "solver_source_sha256": SOLVER_SOURCE_DIGEST,
        "lock_relative_path": LOCK_RELATIVE_PATH,
        "lock_sha256": LOCK_SHA256,
        "budget": exact_budget,
    }
    for key, expected_value in scalar_expectations.items():
        if seed.get(key) != expected_value:
            blockers.append(f"manifest-identity:campaign-seed-{key}")

    inventory = seed.get("frozen_input_inventory")
    refs = _ref_by_path(inventory)
    expected_paths = _expected_frozen_paths()
    observed_paths = [
        str(record.get("relative_path"))
        for record in inventory
        if isinstance(record, dict)
    ] if isinstance(inventory, list) else []
    if observed_paths != expected_paths or len(refs) != len(expected_paths):
        blockers.append("manifest-identity:frozen-input-inventory-membership")
    for relative in expected_paths:
        record = refs.get(relative)
        if record is None:
            continue
        try:
            validate_file_ref(root, record)
        except Exception:
            blockers.append(f"manifest-identity:frozen-input:{relative}")
    if refs.get("frozen-inputs/research-design.md", {}).get("sha256") != SPEC_SHA256:
        blockers.append("manifest-identity:spec-pinned-sha256")

    try:
        expected_base_records = _case_records()
        for case_id in CASE_IDS:
            relative = f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"
            observed_record = _load_json(validate_file_ref(root, refs[relative]))
            if observed_record != expected_base_records[case_id]:
                blockers.append(f"manifest-identity:base-input:{case_id}")
        for invocation in mandatory_plan(PROJECT_ROOT):
            relative = f"frozen-inputs/mandatory/{invocation.planned_id}.json"
            observed_record = _load_json(validate_file_ref(root, refs[relative]))
            if observed_record != materialize_case(expected_base_records[invocation.case_id], invocation.level):
                blockers.append(f"manifest-identity:mandatory-input:{invocation.planned_id}")
        for case_id in CASE_IDS:
            for adaptive_kind in ("mesh", "domain"):
                invocation = adaptive_spec(case_id, adaptive_kind)
                relative = f"frozen-inputs/adaptive/{invocation.planned_id}.json"
                observed_record = _load_json(validate_file_ref(root, refs[relative]))
                if observed_record != materialize_case(expected_base_records[case_id], invocation.level):
                    blockers.append(f"manifest-identity:adaptive-input:{invocation.planned_id}")
    except Exception:
        blockers.append("manifest-identity:materialized-input-validation-exception")

    pointer_paths = {
        "frozen_spec": "frozen-inputs/research-design.md",
        "frozen_plan": "frozen-inputs/implementation-plan.md",
        "case_matrix": "case-matrix.json",
        "invocation_plan": "invocation-plan.json",
    }
    for pointer, relative in pointer_paths.items():
        if manifest.get(pointer) != refs.get(relative):
            blockers.append(f"manifest-identity:{pointer.replace('_', '-')}-pointer")

    bases = manifest.get("source_bases")
    expected_bases = {
        "implementation-worktree": str(IMPLEMENTATION_ROOT.resolve()),
        "project-root": str(PROJECT_ROOT.resolve()),
        "results-root": str(RESULTS_ROOT.resolve()),
    }
    if bases != expected_bases:
        blockers.append("manifest-identity:source-bases")
    if manifest.get("source_commit") != SOLVER_BASELINE_COMMIT:
        blockers.append("manifest-identity:source-commit")
    if manifest.get("campaign_code_commit") != seed.get("campaign_code_commit"):
        blockers.append("manifest-identity:campaign-code-commit")
    if manifest.get("budget") != exact_budget:
        blockers.append("manifest-identity:budget")

    campaign_inventory = seed.get("campaign_code_inventory")
    expected_runtime_paths = list(RUNTIME_FILES)
    if (
        not isinstance(campaign_inventory, list)
        or [record.get("path") for record in campaign_inventory if isinstance(record, dict)] != expected_runtime_paths
        or len(campaign_inventory) != 3
    ):
        blockers.append("manifest-identity:campaign-code-inventory-membership")
    elif bases == expected_bases:
        base_paths = {key: Path(value) for key, value in expected_bases.items()}
        try:
            _validate_recorded_runtime_inventory(
                campaign_inventory,
                base_paths,
                "campaign",
                expected_commit=seed.get("campaign_code_commit"),
            )
        except Exception:
            for record in campaign_inventory:
                try:
                    validate_source_ref(record, base_paths)
                    if (
                        record["base_role"] != "implementation-worktree"
                        or record["source_commit"] != seed.get("campaign_code_commit")
                    ):
                        raise ValueError("wrong runtime role or commit")
                except Exception:
                    blockers.append(f"manifest-identity:campaign-code:{record.get('path', 'invalid')}")
            if not any(
                blocker.startswith("manifest-identity:campaign-code:")
                for blocker in blockers
            ):
                blockers.append("manifest-identity:campaign-code:inventory")

    lineage = manifest.get("lineage_expected")
    if not isinstance(lineage, dict) or set(lineage) != LINEAGE_EXPECTED_KEYS:
        blockers.append("manifest-identity:lineage-expected-schema")
    else:
        if lineage.get("solver_baseline_commit") != SOLVER_BASELINE_COMMIT:
            blockers.append("manifest-identity:lineage-solver-commit")
        if lineage.get("solver_source_sha256") != SOLVER_SOURCE_DIGEST:
            blockers.append("manifest-identity:lineage-solver-digest")
        lock = lineage.get("lock")
        if (
            not isinstance(lock, dict)
            or lock.get("base_role") != "project-root"
            or lock.get("path") != LOCK_RELATIVE_PATH
            or lock.get("sha256") != LOCK_SHA256
        ):
            blockers.append("manifest-identity:lineage-lock")
        elif bases == expected_bases:
            try:
                validate_source_ref(lock, {key: Path(value) for key, value in expected_bases.items()})
                if lock.get("source_commit") != SOLVER_BASELINE_COMMIT:
                    raise ValueError("lock commit mismatch")
            except Exception:
                blockers.append("manifest-identity:lineage-lock-authentication")
        if lineage.get("spec") != refs.get("frozen-inputs/research-design.md"):
            blockers.append("manifest-identity:lineage-spec")
        if lineage.get("plan") != refs.get("frozen-inputs/implementation-plan.md"):
            blockers.append("manifest-identity:lineage-plan")
        if lineage.get("campaign_code_inventory") != campaign_inventory:
            blockers.append("manifest-identity:lineage-campaign-code")
        if not _environment_expected_valid(lineage.get("producer_environment"), analysis=False):
            blockers.append("manifest-identity:producer-environment")
        if not _environment_expected_valid(lineage.get("analysis_environment"), analysis=True):
            blockers.append("manifest-identity:analysis-environment")

    invocation_ref = refs.get("invocation-plan.json")
    if invocation_ref is not None:
        try:
            plan_record = _load_json(validate_file_ref(root, invocation_ref))
            if not isinstance(plan_record, dict):
                raise ValueError("plan is not an object")
            exact_plan_keys = {
                "schema_version",
                "kind",
                "mandatory",
                "adaptive_templates",
                "budget",
            }
            if set(plan_record) != exact_plan_keys:
                blockers.append("manifest-identity:invocation-plan-schema")
            if plan_record.get("schema_version") != 1:
                blockers.append("manifest-identity:invocation-plan-schema-version")
            if plan_record.get("kind") != "progressive-s1-invocation-plan":
                blockers.append("manifest-identity:invocation-plan-kind")
            if plan_record.get("budget") != exact_budget:
                blockers.append("manifest-identity:invocation-plan-budget")
            mandatory = plan_record.get("mandatory")
            adaptive = plan_record.get("adaptive_templates")
            if not isinstance(mandatory, list) or len(mandatory) != 30:
                blockers.append("manifest-identity:mandatory-count")
            if not isinstance(adaptive, list) or len(adaptive) != 14:
                blockers.append("manifest-identity:adaptive-count")
            expected_mandatory_ids = [item.planned_id for item in mandatory_plan(PROJECT_ROOT)]
            observed_mandatory_ids = [item.get("planned_id") for item in mandatory if isinstance(item, dict)] if isinstance(mandatory, list) else []
            if observed_mandatory_ids != expected_mandatory_ids:
                blockers.append("manifest-identity:mandatory-identities")
            expected_adaptive_ids = [
                adaptive_spec(case_id, kind).planned_id for case_id in CASE_IDS for kind in ("mesh", "domain")
            ]
            observed_adaptive_ids = [item.get("planned_id") for item in adaptive if isinstance(item, dict)] if isinstance(adaptive, list) else []
            if observed_adaptive_ids != expected_adaptive_ids:
                blockers.append("manifest-identity:adaptive-identities")
            expected_mandatory_entries = [
                {
                    "planned_id": invocation.planned_id,
                    "case_id": invocation.case_id,
                    "phase": invocation.phase,
                    "level_id": invocation.level.level_id,
                    "input": refs[f"frozen-inputs/mandatory/{invocation.planned_id}.json"],
                    "case_fingerprint": PLANNED_CASE_FINGERPRINTS[invocation.planned_id],
                }
                for invocation in mandatory_plan(PROJECT_ROOT)
            ]
            expected_adaptive_entries = []
            for case_id in CASE_IDS:
                for adaptive_kind in ("mesh", "domain"):
                    invocation = adaptive_spec(case_id, adaptive_kind)
                    input_ref = refs[f"frozen-inputs/adaptive/{invocation.planned_id}.json"]
                    input_path = validate_file_ref(root, input_ref)
                    expected_adaptive_entries.append(
                        {
                            "planned_id": invocation.planned_id,
                            "case_id": case_id,
                            "phase": invocation.phase,
                            "level_id": invocation.level.level_id,
                            "input": input_ref,
                            "case_fingerprint": case_fingerprint(load_case(input_path)),
                            "adaptive_kind": adaptive_kind,
                        }
                    )
            if mandatory != expected_mandatory_entries:
                blockers.append("manifest-identity:invocation-plan-mandatory-entries")
            if adaptive != expected_adaptive_entries:
                blockers.append("manifest-identity:invocation-plan-adaptive-entries")
            for item, relative in (
                *zip(mandatory if isinstance(mandatory, list) else [], (f"frozen-inputs/mandatory/{planned_id}.json" for planned_id in expected_mandatory_ids)),
                *zip(adaptive if isinstance(adaptive, list) else [], (f"frozen-inputs/adaptive/{planned_id}.json" for planned_id in expected_adaptive_ids)),
            ):
                if not isinstance(item, dict) or item.get("input") != refs.get(relative):
                    blockers.append(f"manifest-identity:invocation-input:{relative}")
            if isinstance(mandatory, list):
                for item in mandatory:
                    if (
                        not isinstance(item, dict)
                        or not isinstance(item.get("planned_id"), str)
                        or item.get("case_fingerprint") != PLANNED_CASE_FINGERPRINTS.get(item["planned_id"])
                    ):
                        blockers.append("manifest-identity:mandatory-fingerprint")
                        break
            if isinstance(adaptive, list):
                for item in adaptive:
                    try:
                        input_path = validate_file_ref(root, item["input"])
                        if item.get("case_fingerprint") != case_fingerprint(load_case(input_path)):
                            raise ValueError("adaptive fingerprint mismatch")
                    except Exception:
                        blockers.append("manifest-identity:adaptive-fingerprint")
                        break
        except Exception:
            blockers.append("manifest-identity:invocation-plan-unreadable")

    case_matrix_ref = refs.get("case-matrix.json")
    if case_matrix_ref is not None:
        try:
            case_matrix_record = _load_json(validate_file_ref(root, case_matrix_ref))
            expected_cases = [
                {
                    "case_id": case_id,
                    "base_input": refs[f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"],
                    "geometry_kind": expected_base_records[case_id]["geometry"]["kind"],
                    "geometry_connectivity": (
                        "disconnected"
                        if case_id in {"s1-slot-g0p10", "s1-hybrid-disconnected-g0p10"}
                        else "connected"
                    ),
                }
                for case_id in CASE_IDS
            ]
            if (
                not isinstance(case_matrix_record, dict)
                or set(case_matrix_record) != {"schema_version", "kind", "nominal_area_um2", "cases"}
                or case_matrix_record.get("schema_version") != 1
                or case_matrix_record.get("kind") != "progressive-s1-case-matrix"
                or case_matrix_record.get("nominal_area_um2") != NOMINAL_AREA_UM2
                or case_matrix_record.get("cases") != expected_cases
            ):
                blockers.append("manifest-identity:case-matrix")
        except Exception:
            blockers.append("manifest-identity:case-matrix-unreadable")

    solver_ref = refs.get("solver-source-inventory.json")
    if solver_ref is not None:
        try:
            solver_record = _load_json(validate_file_ref(root, solver_ref))
            _validate_frozen_solver_inventory(
                solver_record,
                {key: Path(value) for key, value in expected_bases.items()},
            )
        except Exception:
            blockers.append("manifest-identity:solver-inventory-unreadable")

    background_ref = refs.get("background-source-inventory.json")
    if background_ref is not None and isinstance(lineage, dict):
        try:
            background_record = _load_json(validate_file_ref(root, background_ref))
            _validate_frozen_background_inventory(
                background_record,
                {key: Path(value) for key, value in expected_bases.items()},
            )
            if (
                not isinstance(background_record, Mapping)
                or background_record.get("sources") != lineage.get("background_refs")
            ):
                blockers.append("manifest-identity:background-inventory")
        except Exception:
            blockers.append("manifest-identity:background-inventory-unreadable")
    return blockers


def _validated_manifest(campaign_root: Path) -> dict[str, object]:
    manifest = _load_manifest_foundation(campaign_root)
    blockers = _manifest_identity_blockers(campaign_root, manifest)
    if blockers:
        raise ValueError(f"campaign identity DAG invalid: {';'.join(blockers)}")
    return manifest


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
        def reject_nonfinite(value: str) -> object:
            raise ValueError(f"non-finite JSON constant: {value}")

        parsed: object | None = json.loads(stdout, parse_constant=reject_nonfinite)
        canonical_json_bytes(parsed)
    except (json.JSONDecodeError, TypeError, ValueError):
        parsed = None
    return {
        "argv": args,
        "exit_code": exit_code,
        "stdout_utf8": stdout,
        "stderr_utf8": stderr,
        "parsed": parsed,
    }


def _unexecuted_command_evidence(
    argv: Sequence[str], reason: str
) -> dict[str, object]:
    return {
        "argv": [str(part) for part in argv],
        "exit_code": -1,
        "stdout_utf8": "",
        "stderr_utf8": reason,
        "parsed": None,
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


def _canonical_lineage_expected(
    campaign_root: Path,
    manifest: Mapping[str, object],
) -> dict[str, object]:
    raw = manifest.get("lineage_expected")
    raw_lineage = raw if isinstance(raw, Mapping) else {}
    seed = manifest.get("campaign_seed")
    campaign_seed = seed if isinstance(seed, Mapping) else {}

    lock = raw_lineage.get("lock")
    lock_is_canonical = isinstance(lock, dict) and set(lock) == {
        "base_role",
        "path",
        "bytes",
        "sha256",
        "source_commit",
    }
    if lock_is_canonical:
        try:
            canonical_json_bytes(lock)
        except (TypeError, ValueError):
            lock_is_canonical = False
    if not lock_is_canonical:
        lock_path = PROJECT_ROOT / LOCK_RELATIVE_PATH
        try:
            observed_lock = source_ref(
                "project-root",
                PROJECT_ROOT,
                lock_path,
                SOLVER_BASELINE_COMMIT,
            )
            lock = observed_lock if observed_lock["sha256"] == LOCK_SHA256 else {
                **observed_lock,
                "sha256": LOCK_SHA256,
            }
        except Exception:
            lock = {
                "base_role": "project-root",
                "path": LOCK_RELATIVE_PATH,
                "bytes": lock_path.stat().st_size if lock_path.is_file() else 0,
                "sha256": LOCK_SHA256,
                "source_commit": SOLVER_BASELINE_COMMIT,
            }

    def frozen_or_zero(relative: str) -> dict[str, object]:
        try:
            return deepcopy(_find_frozen_ref(manifest, relative))
        except Exception:
            return {"relative_path": relative, "bytes": 0, "sha256": "0" * 64}

    producer = raw_lineage.get("producer_environment")
    if not _environment_expected_valid(producer, analysis=False):
        platform_value = producer.get("platform") if isinstance(producer, Mapping) else ""
        producer = {
            "python": PYTHON_VERSION,
            "platform": platform_value if isinstance(platform_value, str) else "",
            "packages": dict(PACKAGE_VERSIONS),
            "backend": BACKEND_DESCRIPTION,
        }
    analysis = raw_lineage.get("analysis_environment")
    if not _environment_expected_valid(analysis, analysis=True):
        platform_value = analysis.get("platform") if isinstance(analysis, Mapping) else ""
        analysis = {
            "python": PYTHON_VERSION,
            "platform": platform_value if isinstance(platform_value, str) else "",
            "scipy": ANALYSIS_SCIPY_VERSION,
        }
    try:
        background_path = validate_file_ref(
            campaign_root,
            _find_frozen_ref(manifest, "background-source-inventory.json"),
        )
        background_record = _load_json(background_path)
        background = background_record.get("sources") if isinstance(background_record, Mapping) else None
        canonical_json_bytes(background)
        background_refs = deepcopy(background) if isinstance(background, list) else []
    except Exception:
        background_refs = []
    seed_inventory = campaign_seed.get("campaign_code_inventory")
    campaign_inventory = deepcopy(seed_inventory) if isinstance(seed_inventory, list) else []
    return {
        "solver_baseline_commit": SOLVER_BASELINE_COMMIT,
        "solver_source_sha256": SOLVER_SOURCE_DIGEST,
        "lock": deepcopy(lock),
        "producer_environment": deepcopy(producer),
        "analysis_environment": deepcopy(analysis),
        "background_refs": background_refs,
        "spec": frozen_or_zero("frozen-inputs/research-design.md"),
        "plan": frozen_or_zero("frozen-inputs/implementation-plan.md"),
        "campaign_code_inventory": deepcopy(campaign_inventory),
    }


def _lineage_audit(campaign_root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    expected = _canonical_lineage_expected(campaign_root, manifest)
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
    expected_campaign_commit = manifest["campaign_seed"]["campaign_code_commit"]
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
            "lock-pinned-sha256",
            LOCK_SHA256,
            None if observed_lock is None else observed_lock["sha256"],
            observed_lock is not None and observed_lock["sha256"] == LOCK_SHA256,
        ),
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


def _failed_lineage_audit(
    campaign_root: Path,
    manifest: Mapping[str, object],
    error: Exception,
) -> dict[str, object]:
    expected = _canonical_lineage_expected(campaign_root, manifest)
    observed = {
        "head_commit": None,
        "solver_diff_clean": None,
        "solver_source_sha256": None,
        "lock": None,
        "producer_environment": None,
        "analysis_environment": None,
        "background_refs": [],
        "missing_background_paths": [],
        "spec": None,
        "plan": None,
        "campaign_code_inventory": [],
        "missing_campaign_code_paths": [],
    }
    reason = f"audit-exception:{type(error).__name__}:{error}"
    try:
        solver_inventory = deepcopy(_find_frozen_ref(manifest, "solver-source-inventory.json"))
    except Exception:
        solver_inventory = {"relative_path": "solver-source-inventory.json", "bytes": 0, "sha256": "0" * 64}
    return {
        "status": "failed",
        "blocker_reasons": [reason],
        "solver_source_inventory": solver_inventory,
        "expected": expected,
        "observed": observed,
        "gates": [
            {
                "name": "audit-exception",
                "passed": False,
                "expected": None,
                "observed": {"error_type": type(error).__name__, "message": str(error)},
                "reason": reason,
            }
        ],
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


def _preflight_payload(
    campaign_root: Path,
    manifest: Mapping[str, object],
    created: str,
    manifest_blockers: Sequence[str] = (),
) -> dict[str, object]:
    campaign_manifest_ref = file_ref(campaign_root, campaign_root / "campaign-manifest.json")
    local_blockers = list(manifest_blockers)
    try:
        lineage = _lineage_audit(campaign_root, manifest)
    except Exception as error:
        lineage = _failed_lineage_audit(campaign_root, manifest, error)
    expected_lineage = manifest.get("lineage_expected")
    expected_inventory = (
        expected_lineage.get("campaign_code_inventory")
        if isinstance(expected_lineage, Mapping)
        else None
    )
    preflight_code_inventory = (
        deepcopy(expected_inventory) if isinstance(expected_inventory, list) else []
    )
    live_gate_names = {
        "campaign-head",
        "campaign-code-clean",
        "campaign-code-inventory",
    }
    live_gates = {
        str(gate.get("name")): gate
        for gate in lineage.get("gates", [])
        if isinstance(gate, Mapping) and gate.get("name") in live_gate_names
    }
    live_runtime_passed = set(live_gates) == live_gate_names and all(
        gate.get("passed") is True for gate in live_gates.values()
    )
    launcher = IMPLEMENTATION_ROOT / "bin/notes7-modes"
    if live_runtime_passed:
        capabilities = _command_evidence((str(launcher), "capabilities"))
        checks = [
            _base_check_evidence(campaign_root, manifest, launcher, case_id)
            for case_id in CASE_IDS
        ]
    else:
        reason = "live-runtime-gate-blocked-before-command-execution"
        capabilities = _unexecuted_command_evidence(
            (str(launcher), "capabilities"), reason
        )
        checks = [
            _unexecuted_command_evidence(
                (
                    str(launcher),
                    "check",
                    str(
                        campaign_root
                        / f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"
                    ),
                ),
                reason,
            )
            for case_id in CASE_IDS
        ]
    template_paths = [
        *(
            (f"frozen-inputs/mandatory/{item.planned_id}.json", item.case_id)
            for item in mandatory_plan(PROJECT_ROOT)
        ),
        *(
            (f"frozen-inputs/adaptive/{adaptive_spec(case_id, kind).planned_id}.json", case_id)
            for case_id in CASE_IDS
            for kind in ("mesh", "domain")
        ),
    ]
    geometry_audit: list[dict[str, object]] = []
    for relative, expected_case_id in template_paths:
        try:
            input_ref = _find_frozen_ref(manifest, relative)
        except Exception as error:
            try:
                input_ref = file_ref(campaign_root, campaign_root / relative)
            except Exception:
                try:
                    invocation_plan_ref = _find_frozen_ref(manifest, "invocation-plan.json")
                    validate_file_ref(
                        campaign_root,
                        invocation_plan_ref,
                    )
                    input_ref = deepcopy(invocation_plan_ref)
                except Exception:
                    input_ref = file_ref(campaign_root, campaign_root / "campaign-manifest.json")
            geometry_audit.append(
                {
                    "case_id": expected_case_id,
                    "input": input_ref,
                    "status": "failed",
                    "blocker_reason": f"geometry-audit-missing-input-ref:{relative}:{type(error).__name__}:{error}",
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
            )
            continue
        geometry_audit.append(_geometry_entry(campaign_root, input_ref))
    blockers = local_blockers
    blockers.extend(_capability_blockers(capabilities))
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
    authority_root = root / "preflight/authoritative"
    lock_path = root / "ledger/run.lock"
    with _exclusive_lock(lock_path):
        _require_nonterminal(root)
        if authority_root.exists():
            raise FileExistsError(f"authoritative preflight already exists: {authority_root}")
        try:
            manifest = _load_manifest_foundation(root)
            manifest_blockers: list[str] = []
        except Exception as error:
            manifest = _blocked_manifest_foundation(root)
            manifest_blockers = [
                f"manifest-foundation:{type(error).__name__}:{error}"
            ]
        try:
            manifest_blockers.extend(_manifest_identity_blockers(root, manifest))
        except Exception as error:
            manifest_blockers.append(
                f"manifest-identity:audit-exception:{type(error).__name__}:{error}"
            )
        created = _utc_now()
        seed = _preflight_payload(root, manifest, created, manifest_blockers)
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
        _rename_directory_noreplace(quarantine, authority_root)
        _fsync_directory(authority_root.parent)
    return authority_root


def _strict_json_object(path: Path, label: str) -> dict[str, object]:
    def reject_constant(value: str) -> object:
        raise ValueError(f"{label} contains non-finite JSON constant {value}")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{label} contains duplicate key {key!r}")
            result[key] = value
        return result

    raw = path.read_bytes()
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{label} is not UTF-8") from error
    try:
        value = json.loads(
            decoded,
            parse_constant=reject_constant,
            object_pairs_hook=reject_duplicates,
        )
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} is not valid JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    if raw != canonical_json_bytes(value):
        raise ValueError(f"{label} is not in canonical JSON byte form")
    return value


def _require_exact_keys(record: object, keys: frozenset[str], label: str) -> Mapping[str, object]:
    if not isinstance(record, Mapping) or set(record) != keys:
        raise ValueError(f"{label} has the wrong exact key set")
    return record


def _require_content_id(record: Mapping[str, object], id_key: str, prefix: str, label: str) -> None:
    identifier = record.get(id_key)
    if not isinstance(identifier, str):
        raise ValueError(f"{label} {id_key} must be a string")
    payload = {key: deepcopy(value) for key, value in record.items() if key != id_key}
    expected = prefix + _sha256(canonical_json_bytes(payload))
    if identifier != expected:
        raise ValueError(f"{label} {id_key} does not match its payload")


def _validate_canonical_utc(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} timestamp is invalid")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError as error:
        raise ValueError(f"{label} timestamp is not canonical UTC") from error
    if parsed.strftime("%Y-%m-%dT%H:%M:%S.%fZ") != value:
        raise ValueError(f"{label} timestamp is not canonical UTC")
    return value


_COMMAND_EVIDENCE_KEYS = frozenset(
    {"argv", "exit_code", "stdout_utf8", "stderr_utf8", "parsed"}
)
_GEOMETRY_AUDIT_KEYS = frozenset(
    {
        "case_id", "input", "status", "blocker_reason", "nominal_area_um2",
        "realized_area_um2", "relative_area_error", "realized_centroid_um",
        "bounds_um", "domain_bounds_um", "strictly_contained", "minimum_gap_um",
        "geometry_connectivity",
    }
)
_LINEAGE_AUDIT_KEYS = frozenset(
    {"status", "blocker_reasons", "solver_source_inventory", "expected", "observed", "gates"}
)
_LINEAGE_OBSERVED_KEYS = frozenset(
    {
        "head_commit", "solver_diff_clean", "solver_source_sha256", "lock",
        "producer_environment", "analysis_environment", "background_refs",
        "missing_background_paths", "spec", "plan", "campaign_code_inventory",
        "missing_campaign_code_paths",
    }
)
_AUDIT_GATE_KEYS = frozenset({"name", "passed", "expected", "observed", "reason"})


def _validate_command_evidence(record: object, label: str) -> Mapping[str, object]:
    evidence = _require_exact_keys(record, _COMMAND_EVIDENCE_KEYS, label)
    argv = evidence["argv"]
    if (
        not isinstance(argv, list)
        or any(not isinstance(part, str) for part in argv)
        or type(evidence["exit_code"]) is not int
        or not isinstance(evidence["stdout_utf8"], str)
        or not isinstance(evidence["stderr_utf8"], str)
        or (evidence["parsed"] is not None and not isinstance(evidence["parsed"], Mapping))
    ):
        raise ValueError(f"{label} has invalid nested types")
    if evidence["parsed"] is not None:
        try:
            reparsed = json.loads(
                str(evidence["stdout_utf8"]),
                parse_constant=lambda value: (_ for _ in ()).throw(
                    ValueError(f"non-finite JSON constant: {value}")
                ),
            )
        except (json.JSONDecodeError, ValueError) as error:
            raise ValueError(f"{label} parsed evidence does not match stdout") from error
        if reparsed != evidence["parsed"]:
            raise ValueError(f"{label} parsed evidence does not match stdout")
    return evidence


def _validate_preflight_evidence(
    campaign_root: Path,
    manifest: Mapping[str, object],
    report: Mapping[str, object],
) -> None:
    launcher = str(IMPLEMENTATION_ROOT / "bin/notes7-modes")
    capabilities = _validate_command_evidence(report["capabilities"], "preflight capabilities")
    if capabilities["argv"] != [launcher, "capabilities"]:
        raise ValueError("preflight capabilities command is redirected")
    checks = report["checks"]
    if not isinstance(checks, list) or len(checks) != len(CASE_IDS):
        raise ValueError("preflight check count is invalid")
    checked: list[Mapping[str, object]] = []
    for case_id, record in zip(CASE_IDS, checks, strict=True):
        evidence = _validate_command_evidence(record, f"preflight check {case_id}")
        expected_input = campaign_root / f"frozen-inputs/base-cases/{BASE_CASE_FILES[case_id]}"
        if evidence["argv"] != [launcher, "check", str(expected_input)]:
            raise ValueError("preflight checks are duplicated, reordered, or redirected")
        input_record = _load_json(expected_input)
        parsed = evidence["parsed"]
        if isinstance(parsed, Mapping) and parsed.get("status") == "valid":
            regions = build_regions(load_case(expected_input))
            if (
                evidence["exit_code"] != 0
                or parsed.get("case_id") != case_id
                or parsed.get("backend") != input_record["solver"]["backend"]
                or parsed.get("geometry_kind") != input_record["geometry"]["kind"]
                or parsed.get("geometry_regions") != list(regions.polygons)
                or parsed.get("case") != input_record
            ):
                raise ValueError("preflight check parsed evidence is not recomputed")
        checked.append(evidence)

    template_refs = [
        _find_frozen_ref(manifest, f"frozen-inputs/mandatory/{item.planned_id}.json")
        for item in mandatory_plan(PROJECT_ROOT)
    ] + [
        _find_frozen_ref(
            manifest,
            f"frozen-inputs/adaptive/{adaptive_spec(case_id, kind).planned_id}.json",
        )
        for case_id in CASE_IDS
        for kind in ("mesh", "domain")
    ]
    geometry = report["geometry_audit"]
    if not isinstance(geometry, list) or len(geometry) != len(template_refs):
        raise ValueError("preflight geometry audit count is invalid")
    for index, (record, reference) in enumerate(zip(geometry, template_refs, strict=True)):
        _require_exact_keys(record, _GEOMETRY_AUDIT_KEYS, "preflight geometry audit")
        expected = _geometry_entry(campaign_root, reference)
        if record != expected:
            raise ValueError(f"preflight geometry audit {index} is not recomputed evidence")

    lineage = _require_exact_keys(report["lineage_audit"], _LINEAGE_AUDIT_KEYS, "preflight lineage")
    expected = _require_exact_keys(lineage["expected"], LINEAGE_EXPECTED_KEYS, "preflight lineage expected")
    observed = _require_exact_keys(lineage["observed"], _LINEAGE_OBSERVED_KEYS, "preflight lineage observed")
    canonical_expected = _canonical_lineage_expected(campaign_root, manifest)
    if expected != canonical_expected:
        raise ValueError("preflight lineage expected evidence is not canonical")
    gates = lineage["gates"]
    if not isinstance(gates, list) or not gates:
        raise ValueError("preflight lineage gate set is incomplete")
    if len(gates) == 1 and isinstance(gates[0], Mapping) and gates[0].get("name") == "audit-exception":
        gate = _require_exact_keys(gates[0], _AUDIT_GATE_KEYS, "preflight audit exception gate")
        detail = gate["observed"]
        empty_observed = {
            "head_commit": None,
            "solver_diff_clean": None,
            "solver_source_sha256": None,
            "lock": None,
            "producer_environment": None,
            "analysis_environment": None,
            "background_refs": [],
            "missing_background_paths": [],
            "spec": None,
            "plan": None,
            "campaign_code_inventory": [],
            "missing_campaign_code_paths": [],
        }
        if (
            gate["passed"] is not False
            or gate["expected"] is not None
            or not isinstance(detail, Mapping)
            or set(detail) != {"error_type", "message"}
            or not all(isinstance(detail[key], str) for key in detail)
            or gate["reason"]
            != f"audit-exception:{detail['error_type']}:{detail['message']}"
            or observed != empty_observed
        ):
            raise ValueError("preflight audit exception gate is semantically invalid")
        expected_gates = [dict(gate)]
    else:
        if len(gates) != 14:
            raise ValueError("preflight lineage gate set is incomplete")
        exact_gates = [
            _require_exact_keys(gate, _AUDIT_GATE_KEYS, "preflight lineage gate")
            for gate in gates
        ]
        campaign_clean = exact_gates[1]["observed"]
        python_observed = exact_gates[-1]["observed"]
        if type(campaign_clean) is not bool or not isinstance(python_observed, str):
            raise ValueError("preflight lineage host-only observations have invalid types")
        frozen_expected = manifest["campaign_seed"]["frozen_input_inventory"]
        frozen_observed = [
            file_ref(campaign_root, validate_file_ref(campaign_root, reference))
            for reference in frozen_expected
        ]
        observed_lock = observed["lock"]
        expected_python = str(IMPLEMENTATION_ROOT / ".environments/maxwell-2d/bin/python")
        expected_gates = [
            _audit_gate("campaign-head", manifest["campaign_seed"]["campaign_code_commit"], observed["head_commit"], observed["head_commit"] == manifest["campaign_seed"]["campaign_code_commit"]),
            _audit_gate("campaign-code-clean", True, campaign_clean, campaign_clean),
            _audit_gate("solver-diff-clean", True, observed["solver_diff_clean"], observed["solver_diff_clean"] is True),
            _audit_gate("solver-source-sha256", expected["solver_source_sha256"], observed["solver_source_sha256"], observed["solver_source_sha256"] == expected["solver_source_sha256"]),
            _audit_gate("lock", expected["lock"], observed_lock, observed_lock == expected["lock"]),
            _audit_gate("lock-pinned-sha256", LOCK_SHA256, observed_lock.get("sha256") if isinstance(observed_lock, Mapping) else None, isinstance(observed_lock, Mapping) and observed_lock.get("sha256") == LOCK_SHA256),
            _audit_gate("producer-environment", expected["producer_environment"], observed["producer_environment"], observed["producer_environment"] == expected["producer_environment"]),
            _audit_gate("analysis-environment", expected["analysis_environment"], observed["analysis_environment"], observed["analysis_environment"] == expected["analysis_environment"]),
            _audit_gate("background-refs", expected["background_refs"], observed["background_refs"], not observed["missing_background_paths"] and observed["background_refs"] == expected["background_refs"]),
            _audit_gate("spec", expected["spec"], observed["spec"], observed["spec"] == expected["spec"]),
            _audit_gate("plan", expected["plan"], observed["plan"], observed["plan"] == expected["plan"]),
            _audit_gate("campaign-code-inventory", expected["campaign_code_inventory"], observed["campaign_code_inventory"], not observed["missing_campaign_code_paths"] and observed["campaign_code_inventory"] == expected["campaign_code_inventory"]),
            _audit_gate("frozen-input-inventory", frozen_expected, frozen_observed, frozen_observed == frozen_expected),
            _audit_gate("python-executable", expected_python, python_observed, python_observed == expected_python),
        ]
        if exact_gates != expected_gates:
            raise ValueError("preflight lineage gates are duplicated or semantically invalid")
    lineage_blockers = [str(gate["reason"]) for gate in expected_gates if not gate["passed"]]
    if (
        lineage["status"] != ("passed" if not lineage_blockers else "failed")
        or lineage["blocker_reasons"] != lineage_blockers
        or lineage["solver_source_inventory"]
        != _find_frozen_ref(manifest, "solver-source-inventory.json")
    ):
        raise ValueError("preflight lineage status/blockers/inventory are incoherent")
    blockers = [
        *_capability_blockers(capabilities),
        *_check_blockers(checked),
        *[
            str(record["blocker_reason"])
            for record in geometry
            if record["status"] != "passed"
        ],
        *lineage_blockers,
    ]
    expected_status = "accepted" if not blockers else "blocked"
    expected_blocker = None if not blockers else ";".join(blockers)
    if report["status"] != expected_status or report["blocker_reason"] != expected_blocker:
        raise ValueError("preflight status/blocker is not the exact nested-evidence reduction")


def _terminal_authority_present(campaign_root: Path) -> bool:
    return (campaign_root / "reports/authoritative").exists()


def _require_nonterminal(campaign_root: Path) -> None:
    if _terminal_authority_present(campaign_root):
        raise ValueError("campaign has fixed terminal authority")


def _termination_path(campaign_root: Path) -> Path:
    return campaign_root / "frozen-inputs/termination-request.json"


def _require_not_terminated(campaign_root: Path) -> None:
    if _termination_path(campaign_root).exists():
        raise ValueError("campaign has an immutable termination request")


def _read_message_file(path: Path, label: str) -> tuple[str, str]:
    lexical = Path(path).absolute()
    if lexical.is_symlink() or not lexical.is_file():
        raise ValueError(f"{label} must be an exact regular message file")
    raw = lexical.read_bytes()
    try:
        message = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{label} must contain UTF-8") from error
    if not message:
        raise ValueError(f"{label} must not be empty")
    return message, _sha256(raw)


def _publish_new_file(target: Path, data: bytes) -> None:
    """Publish one fixed record with a same-filesystem no-replace hard link."""
    destination = Path(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"immutable target already exists: {destination}")
    quarantine = Path(tempfile.mkdtemp(prefix=".s1-fixed-record-quarantine-", dir=destination.parents[2]))
    source = quarantine / destination.name
    published = False
    try:
        _write_bytes(source, data)
        os.link(source, destination, follow_symlinks=False)
        _fsync_directory(destination.parent)
        published = True
    finally:
        if published:
            shutil.rmtree(quarantine)


def _validate_preflight(
    campaign_root: Path,
    preflight_root: Path | None = None,
    *,
    require_accepted: bool = True,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    manifest = _validated_manifest(campaign_root)
    fixed_root = campaign_root / "preflight/authoritative"
    candidate = fixed_root if preflight_root is None else Path(preflight_root)
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as error:
        raise FileNotFoundError(f"preflight authority is missing: {candidate}") from error
    if resolved != fixed_root.resolve(strict=True):
        raise ValueError("preflight root is not the campaign's fixed authority")
    report_path = resolved / "preflight-report.json"
    authority_path = resolved / "preflight-authority.json"
    report = _strict_json_object(report_path, "preflight report")
    authority = _strict_json_object(authority_path, "preflight authority")
    _require_exact_keys(report, PREFLIGHT_REPORT_KEYS, "preflight report")
    _require_exact_keys(authority, PREFLIGHT_AUTHORITY_KEYS, "preflight authority")
    _require_content_id(authority, "authority_id", "s1pa-", "preflight authority")
    if (
        type(authority["schema_version"]) is not int
        or authority["schema_version"] != 1
        or authority["kind"] != "progressive-s1-preflight-authority"
    ):
        raise ValueError("preflight authority schema is invalid")
    if (
        type(report.get("schema_version")) is not int
        or report.get("schema_version") != 1
        or report.get("kind") != "progressive-s1-preflight-seed"
    ):
        raise ValueError("preflight report schema is invalid")
    _validate_canonical_utc(report.get("created_at_utc"), "preflight report")
    _validate_canonical_utc(authority.get("created_at_utc"), "preflight authority")
    if report.get("campaign_id") != manifest["campaign_id"] or authority["campaign_id"] != manifest["campaign_id"]:
        raise ValueError("preflight campaign identity mismatch")
    preflight_id = report.get("preflight_id")
    if not isinstance(preflight_id, str):
        raise ValueError("preflight report has no valid ID")
    report_seed = {key: deepcopy(value) for key, value in report.items() if key != "preflight_id"}
    expected_preflight_id = f"s1p-{_compact_utc(str(report.get('created_at_utc')))}-{_sha256(canonical_json_bytes(report_seed))}"
    if preflight_id != expected_preflight_id or authority["preflight_id"] != preflight_id:
        raise ValueError("preflight ID mismatch")
    expected_report_ref = file_ref(campaign_root, report_path)
    if authority["preflight_report"] != expected_report_ref:
        raise ValueError("preflight authority does not bind the exact report")
    validate_file_ref(campaign_root, authority["preflight_report"])
    expected_manifest_ref = file_ref(campaign_root, campaign_root / "campaign-manifest.json")
    if report.get("campaign_manifest") != expected_manifest_ref:
        raise ValueError("preflight does not bind the current campaign manifest")
    if report.get("preflight_code_inventory") != manifest["lineage_expected"]["campaign_code_inventory"]:
        raise ValueError("preflight runtime inventory mismatch")
    lineage = report.get("lineage_audit")
    if not isinstance(lineage, Mapping) or lineage.get("expected") != manifest["lineage_expected"]:
        raise ValueError("preflight lineage authority mismatch")
    if report.get("solver_invocations") != 0:
        raise ValueError("preflight claimed solver execution")
    checks = report.get("checks")
    geometry_audit = report.get("geometry_audit")
    if not isinstance(checks, list) or len(checks) != len(CASE_IDS):
        raise ValueError("preflight does not contain exactly seven check records")
    if not isinstance(geometry_audit, list) or len(geometry_audit) != 44:
        raise ValueError("preflight does not contain all 44 frozen geometry audits")
    if authority["status"] != report.get("status"):
        raise ValueError("preflight authority status mismatch")
    _validate_preflight_evidence(campaign_root, manifest, report)
    if require_accepted:
        if (
            report.get("status") != "accepted"
            or report.get("blocker_reason") is not None
            or lineage.get("status") != "passed"
            or any(not isinstance(check, Mapping) or check.get("exit_code") != 0 for check in checks)
            or any(
                not isinstance(record, Mapping) or record.get("status") != "passed"
                for record in geometry_audit
            )
        ):
            raise ValueError("preflight authority is blocked")
    return manifest, report, authority


def _producer_environment_from_claim_preflight(
    campaign_root: Path,
    claim: Mapping[str, object],
) -> dict[str, object]:
    """Recover Task 5's environment only from the claim-bound accepted authority."""
    parents = _require_exact_keys(
        claim.get("phase_parent_refs"), PHASE_PARENT_KEYS, "claim phase parent refs"
    )
    reference = parents["preflight_report"]
    if not isinstance(reference, Mapping):
        raise ValueError("claim has no preflight report FileRef")
    report_path = validate_file_ref(campaign_root, reference)
    _, report, authority = _validate_preflight(campaign_root, report_path.parent)
    exact_reference = file_ref(campaign_root, report_path)
    if reference != exact_reference or authority["preflight_report"] != exact_reference:
        raise ValueError("claim preflight report does not match the accepted authority")
    lineage = report.get("lineage_audit")
    expected = lineage.get("expected") if isinstance(lineage, Mapping) else None
    producer_environment = (
        expected.get("producer_environment") if isinstance(expected, Mapping) else None
    )
    if not _environment_expected_valid(producer_environment, analysis=False):
        raise ValueError("accepted preflight has an invalid producer environment")
    return deepcopy(dict(producer_environment))


def _validate_analysis_manifest(campaign_root: Path, analysis_root: Path, scope: str) -> tuple[dict[str, object], Path]:
    lexical = Path(analysis_root).absolute()
    if any(part.is_symlink() for part in (lexical, *lexical.parents)):
        raise ValueError("analysis root must not use symlinks")
    resolved = lexical.resolve(strict=True)
    try:
        resolved.relative_to((campaign_root / "analyses").resolve())
    except ValueError as error:
        raise ValueError("analysis root is outside the campaign analyses directory") from error
    path = resolved / "analysis-manifest.json"
    manifest = _strict_json_object(path, "analysis manifest")
    _require_exact_keys(manifest, ANALYSIS_MANIFEST_KEYS, "analysis manifest")
    campaign_manifest = _validated_manifest(campaign_root)
    campaign_id = campaign_manifest["campaign_id"]
    seed = _require_exact_keys(manifest["analysis_seed"], ANALYSIS_SEED_KEYS, "analysis seed")
    scope_record = _require_exact_keys(seed["scope"], ANALYSIS_SCOPE_KEYS, "analysis scope")
    created_at = seed["created_at_utc"]
    try:
        if not isinstance(created_at, str):
            raise TypeError
        parsed_created_at = datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%S.%fZ")
        if parsed_created_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ") != created_at:
            raise ValueError
    except (TypeError, ValueError) as error:
        raise ValueError("analysis seed created_at_utc is not canonical") from error
    case_id = scope_record["case_id"]
    if (
        type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["kind"] != "progressive-s1-analysis-manifest"
        or manifest["campaign_id"] != campaign_id
        or type(seed["schema_version"]) is not int
        or seed["schema_version"] != 1
        or seed["kind"] != "progressive-s1-analysis-seed"
        or seed["campaign_id"] != campaign_id
        or scope_record["kind"] != scope
        or scope not in {"anchor", "case", "fixed", "complete"}
        or (scope == "case" and (not isinstance(case_id, str) or case_id not in CASE_IDS))
        or (scope != "case" and case_id is not None)
    ):
        raise ValueError(f"analysis manifest is not an exact {scope} scope parent")

    source_bases = campaign_manifest.get("source_bases")
    if not isinstance(source_bases, Mapping):
        raise ValueError("campaign source bases are invalid")
    base_paths = {key: Path(str(value)) for key, value in source_bases.items()}
    analysis_commit = _validate_recorded_runtime_inventory(
        seed["analysis_code_inventory"], base_paths, "analysis"
    )

    source_inventory = seed["source_inventory"]
    if not isinstance(source_inventory, list) or not source_inventory:
        raise ValueError("analysis seed has no source inventory")
    source_identities: set[bytes] = set()
    for reference in source_inventory:
        validate_file_ref(campaign_root, reference)
        identity = canonical_json_bytes(reference)
        if identity in source_identities:
            raise ValueError("analysis source inventory contains a duplicate FileRef")
        source_identities.add(identity)
    if [reference["relative_path"] for reference in source_inventory] != sorted(
        reference["relative_path"] for reference in source_inventory
    ):
        raise ValueError("analysis source inventory is not canonically ordered")
    campaign_manifest_ref = file_ref(campaign_root, campaign_root / "campaign-manifest.json")
    if canonical_json_bytes(campaign_manifest_ref) not in source_identities:
        raise ValueError("analysis source inventory does not bind the campaign manifest")

    for label, reference in (
        ("parent analysis manifest", seed["parent_analysis_manifest"]),
        ("termination request", seed["termination_request"]),
    ):
        if reference is not None:
            referenced_path = validate_file_ref(campaign_root, reference)
            if canonical_json_bytes(reference) not in source_identities:
                raise ValueError(f"analysis source inventory does not bind its {label}")
            if label == "parent analysis manifest" and referenced_path.name != "analysis-manifest.json":
                raise ValueError("analysis parent is not an analysis manifest")
            if label == "termination request" and referenced_path != campaign_root / "frozen-inputs/termination-request.json":
                raise ValueError("analysis termination request is not the fixed campaign path")

    expected_id = f"s1a-{_compact_utc(created_at)}-{_sha256(canonical_json_bytes(seed))}"
    if manifest["analysis_id"] != expected_id or resolved.name != expected_id:
        raise ValueError("analysis manifest identity does not match its canonical seed")

    inventory = manifest["output_inventory"]
    if not isinstance(inventory, list):
        raise ValueError("analysis manifest has no output inventory")
    inventory_identities: set[bytes] = set()
    inventory_paths: list[Path] = []
    for reference in inventory:
        output_path = validate_file_ref(campaign_root, reference)
        try:
            output_path.relative_to(resolved)
        except ValueError as error:
            raise ValueError("analysis output inventory escapes its analysis root")
        identity = canonical_json_bytes(reference)
        if identity in inventory_identities:
            raise ValueError("analysis output inventory contains a duplicate FileRef")
        inventory_identities.add(identity)
        inventory_paths.append(output_path)
    if [item.relative_to(resolved).as_posix() for item in inventory_paths] != sorted(
        item.relative_to(resolved).as_posix() for item in inventory_paths
    ):
        raise ValueError("analysis output inventory is not canonically ordered")
    excluded = {path}
    if scope == "fixed":
        excluded.add(resolved / "adaptive-selection.json")
    actual_outputs: list[Path] = []
    for candidate in resolved.rglob("*"):
        if candidate.is_symlink():
            raise ValueError("analysis root contains a symlink")
        if candidate.is_file() and candidate not in excluded:
            actual_outputs.append(candidate)
    if set(inventory_paths) != set(actual_outputs):
        raise ValueError("analysis output inventory does not exactly bind the analysis outputs")
    return manifest, path


def _validated_anchor_evidence(
    campaign_root: Path,
    analysis_root: Path,
    ledger: Sequence[Mapping[str, object]] | None = None,
) -> tuple[
    dict[str, object],
    dict[str, object],
    dict[str, object],
    dict[str, object],
    dict[str, object],
]:
    """Authenticate one anchor manifest and its qualification-derived decision."""
    manifest, manifest_path = _validate_analysis_manifest(campaign_root, analysis_root, "anchor")
    resolved = Path(analysis_root).resolve(strict=True)
    decision_path = resolved / "anchor-decision.json"
    decision = _strict_json_object(decision_path, "anchor decision")
    _require_exact_keys(decision, ANCHOR_DECISION_KEYS, "anchor decision")
    decision_payload = {
        key: deepcopy(value) for key, value in decision.items() if key != "decision_id"
    }
    if decision["decision_id"] != (
        f"s1ad-{_sha256(canonical_json_bytes(decision_payload))}"
    ):
        raise ValueError("anchor decision ID does not match its payload")
    output_inventory = manifest["output_inventory"]
    decision_ref = file_ref(campaign_root, decision_path)
    qualification_path = resolved / "qualification-evidence.json"
    qualification = _strict_json_object(
        qualification_path, "anchor qualification evidence"
    )
    qualification_ref = file_ref(campaign_root, qualification_path)
    if decision_ref not in output_inventory or qualification_ref not in output_inventory:
        raise ValueError("anchor decision/qualification is not bound by its analysis manifest")
    records = qualification.get("case_records")
    if not isinstance(records, list):
        raise ValueError("anchor qualification has no case records")
    anchor_records = [
        record
        for record in records
        if isinstance(record, Mapping)
        and record.get("case_id") == "s1-rectangle-anchor"
    ]
    if len(anchor_records) != 1:
        raise ValueError("anchor qualification must contain one rectangle record")
    anchor_record = anchor_records[0]
    gate_records = qualification.get("gate_records")
    budget = qualification.get("budget")
    qualification_scope = qualification.get("scope")
    if (
        type(qualification.get("schema_version")) is not int
        or qualification.get("schema_version") != 1
        or qualification.get("kind") != "progressive-s1-qualification-evidence"
        or qualification.get("campaign_id") != manifest["campaign_id"]
        or qualification.get("analysis_id") != manifest["analysis_id"]
        or qualification_scope != {"kind": "anchor", "case_id": None}
        or not isinstance(gate_records, list)
        or not isinstance(budget, Mapping)
        or type(qualification.get("anchor_accepted")) is not bool
    ):
        raise ValueError("anchor qualification identity/scope/schema is invalid")
    if ledger is None:
        claims_used = budget.get("claims")
        if type(claims_used) is not int:
            raise ValueError("anchor qualification claim budget is invalid")
        bundles_accepted = qualification["anchor_accepted"] is True
    else:
        anchor_slots = [
            slot for slot in ledger if slot["claim"].get("phase") == "anchor"
        ]
        claims_used = len(anchor_slots)
        bundles_accepted = len(anchor_slots) == 4 and all(
            "finish" in slot
            and slot["finish"].get("outcome")
            in {"completed", "recovered-complete"}
            and slot["finish"].get("producer_status") == "accepted"
            and slot["finish"].get("bundle_status") == "accepted"
            and slot["finish"].get("published_bundle") is not None
            for slot in anchor_slots
        )
    evidence_accepted = (
        qualification["anchor_accepted"] is True
        and anchor_record.get("conclusion") == "accepted"
    )
    expected_main_enabled = bundles_accepted and evidence_accepted
    expected_reason = (
        "all-anchor-gates-passed"
        if expected_main_enabled
        else anchor_record.get("reason")
    )
    if (
        type(decision["schema_version"]) is not int
        or decision["schema_version"] != 1
        or decision["kind"] != "progressive-s1-anchor-decision"
        or decision["campaign_id"] != manifest["campaign_id"]
        or decision["analysis_id"] != manifest["analysis_id"]
        or decision["case_id"] != "s1-rectangle-anchor"
        or decision["conclusion"] != anchor_record.get("conclusion")
        or decision["reason_code"] != expected_reason
        or decision["gate_record_refs"] != [qualification_ref]
        or decision["old_1c_comparison"]
        != qualification.get("old_1c_comparison")
        or type(decision["claims_used"]) is not int
        or decision["claims_used"] != claims_used
        or decision["main_enabled"] is not expected_main_enabled
    ):
        raise ValueError(
            "anchor decision does not exactly match its authenticated qualification evidence"
        )
    return (
        manifest,
        file_ref(campaign_root, manifest_path),
        decision,
        decision_ref,
        qualification,
    )


def _validate_anchor_analysis(
    campaign_root: Path,
    analysis_root: Path,
    ledger: Sequence[Mapping[str, object]] | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    (
        manifest,
        manifest_ref,
        decision,
        decision_ref,
        _,
    ) = _validated_anchor_evidence(campaign_root, analysis_root, ledger)
    comparison = _require_exact_keys(
        decision["old_1c_comparison"], OLD_1C_COMPARISON_KEYS, "anchor old-1C comparison"
    )
    numeric_comparison = (
        comparison["reference_principal_real"],
        comparison["fine_principal_real"],
        comparison["absolute_difference"],
        comparison["threshold"],
    )
    numeric_comparison_valid = not any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        for value in numeric_comparison
    )
    comparison_semantics_valid = numeric_comparison_valid and (
        float(comparison["reference_principal_real"]) == 1.5129597347474169
        and float(comparison["absolute_difference"])
        == abs(
            float(comparison["fine_principal_real"])
            - float(comparison["reference_principal_real"])
        )
        and comparison["operator"] == "<="
        and float(comparison["threshold"]) == 0.003
        and comparison["passed"]
        is (
            float(comparison["absolute_difference"])
            <= float(comparison["threshold"])
        )
        and comparison["reason_code"] == "cross-producer-anchor-disagreement"
    )
    if (
        decision["conclusion"] != "accepted"
        or not isinstance(decision["reason_code"], str)
        or not decision["reason_code"]
        or decision["claims_used"] != 4
        or decision["main_enabled"] is not True
        or not comparison_semantics_valid
    ):
        raise ValueError("anchor analysis does not enable main")
    return manifest_ref, decision_ref


def _analysis_seed(manifest: Mapping[str, object]) -> Mapping[str, object]:
    seed = manifest.get("analysis_seed")
    if not isinstance(seed, Mapping):
        raise ValueError("analysis manifest has no seed")
    return seed


def _analysis_source_inventory(campaign_root: Path, manifest: Mapping[str, object]) -> list[dict[str, object]]:
    inventory = _analysis_seed(manifest).get("source_inventory")
    if not isinstance(inventory, list):
        raise ValueError("analysis seed has no source inventory")
    frozen: list[dict[str, object]] = []
    for reference in inventory:
        validate_file_ref(campaign_root, reference)
        frozen.append(dict(reference))
    return frozen


def _case_id_for_claim(plan: Mapping[str, object], claim: Mapping[str, object]) -> str:
    for collection in (plan["mandatory"], plan["adaptive_templates"]):
        for entry in collection:
            if isinstance(entry, Mapping) and entry.get("planned_id") == claim.get("planned_id"):
                return str(entry["case_id"])
    raise ValueError("claim planned ID is absent from the frozen invocation plan")


def _serialized_common_evidence(
    campaign_root: Path,
    value: object,
    case_id: str,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
) -> list[CommonFailureEvidence]:
    candidates: list[object] = []

    def visit(node: object) -> None:
        if isinstance(node, Mapping):
            case_records = node.get("case_records")
            if isinstance(case_records, list):
                matching_records = [
                    record
                    for record in case_records
                    if isinstance(record, Mapping) and record.get("case_id") == case_id
                ]
                if len(matching_records) != 1:
                    raise ValueError("qualification evidence lacks its exact case record")
                visit(matching_records[0])
                return
            if "common_failure_evidence" in node:
                raw = node["common_failure_evidence"]
                if not isinstance(raw, list):
                    raise ValueError("common_failure_evidence must be a list")
                candidates.extend(raw)
            for key, nested in node.items():
                if key != "common_failure_evidence":
                    visit(nested)
        elif isinstance(node, list):
            for nested in node:
                visit(nested)

    visit(value)
    valid_finish_refs: dict[bytes, tuple[str, dict[str, object]]] = {}
    for slot in ledger:
        if "finish" not in slot:
            continue
        reference = _event_ref(campaign_root, slot["finish"])
        valid_finish_refs[canonical_json_bytes(reference)] = (
            _case_id_for_claim(plan, slot["claim"]),
            reference,
        )
    result: list[CommonFailureEvidence] = []
    exact_keys = {"case_id", "common_failure_key", "triggering_reason_codes", "source_refs"}
    for candidate in candidates:
        if not isinstance(candidate, Mapping) or set(candidate) != exact_keys:
            raise ValueError("serialized common failure evidence has the wrong exact key set")
        if candidate["case_id"] != case_id:
            raise ValueError("common failure evidence case does not match its analysis scope")
        reasons = candidate["triggering_reason_codes"]
        refs = candidate["source_refs"]
        if (
            not isinstance(reasons, list)
            or reasons != sorted(set(str(reason) for reason in reasons))
            or not isinstance(refs, list)
            or not refs
        ):
            raise ValueError("common failure evidence lists are not canonical")
        frozen_refs: list[dict[str, object]] = []
        for reference in refs:
            validate_file_ref(campaign_root, reference)
            identity = canonical_json_bytes(reference)
            if identity not in valid_finish_refs or valid_finish_refs[identity][0] != case_id:
                raise ValueError("common failure evidence does not bind a finish for its case")
            frozen_refs.append(dict(reference))
        normalized = common_failure_evidence(
            case_id,
            [{"reason_codes": list(reasons), "source_refs": frozen_refs}],
        )
        matching = [
            record
            for record in normalized
            if record.common_failure_key == candidate["common_failure_key"]
        ]
        if len(matching) != 1:
            raise ValueError("serialized common failure key is not produced by the frozen reducer mapping")
        expected = matching[0]
        if (
            tuple(str(reason) for reason in reasons) != expected.triggering_reason_codes
            or tuple(canonical_json_bytes(reference) for reference in frozen_refs)
            != tuple(canonical_json_bytes(reference) for reference in expected.source_refs)
        ):
            raise ValueError("serialized common failure evidence is not canonical")
        result.append(expected)
    return result


_CURRENT_TERMINATION = object()


def _validate_case_analysis(
    campaign_root: Path,
    analysis_root: Path,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    *,
    phases: frozenset[str] = frozenset({"main"}),
    expected_termination_request: object = _CURRENT_TERMINATION,
) -> tuple[str, dict[str, object], list[CommonFailureEvidence]]:
    manifest, manifest_path = _validate_analysis_manifest(campaign_root, analysis_root, "case")
    seed = _analysis_seed(manifest)
    scope = seed.get("scope")
    case_id = scope.get("case_id") if isinstance(scope, Mapping) else None
    if not isinstance(case_id, str) or case_id == "s1-rectangle-anchor" or case_id not in CASE_IDS:
        raise ValueError("case analysis has an invalid case scope")
    if expected_termination_request is _CURRENT_TERMINATION:
        _, current_termination = _validated_termination_request(
            campaign_root,
            file_ref(
                campaign_root,
                campaign_root / "preflight/authoritative/preflight-report.json",
            ),
            ledger,
        )
    else:
        current_termination = expected_termination_request
    if seed.get("termination_request") != current_termination:
        raise ValueError("case analysis is stale at the current termination state")
    source_inventory = _analysis_source_inventory(campaign_root, manifest)
    source_identities = {canonical_json_bytes(reference) for reference in source_inventory}
    expected_finish_refs = [
        _event_ref(campaign_root, slot["finish"])
        for slot in ledger
        if "finish" in slot
        and slot["claim"].get("phase") in phases
        and _case_id_for_claim(plan, slot["claim"]) == case_id
    ]
    if any(canonical_json_bytes(reference) not in source_identities for reference in expected_finish_refs):
        raise ValueError(f"case analysis for {case_id} is stale at the current ledger tail")
    qualification_path = Path(analysis_root).resolve(strict=True) / "qualification-evidence.json"
    records: list[CommonFailureEvidence] = []
    if qualification_path.is_file():
        qualification_ref = file_ref(campaign_root, qualification_path)
        output_inventory = manifest.get("output_inventory", manifest.get("artifact_inventory", []))
        if qualification_ref not in output_inventory:
            raise ValueError("case qualification evidence is not bound by its analysis manifest")
        qualification = _strict_json_object(qualification_path, "case qualification evidence")
        records = _serialized_common_evidence(campaign_root, qualification, case_id, ledger, plan)
    return case_id, file_ref(campaign_root, manifest_path), records


def _required_main_case_ids(
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
) -> list[str]:
    required = {
        _case_id_for_claim(plan, slot["claim"])
        for slot in ledger
        if "finish" in slot
        and slot["claim"].get("phase") == "main"
        and str(slot["claim"].get("planned_id", "")).endswith("--d6-fine")
    }
    return sorted(required)


def _phase_common_blocker(
    campaign_root: Path,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    rooted_records: Sequence[CommonFailureEvidence],
    rooted_case_ids: frozenset[str],
    *,
    partial_phase: str,
) -> str | None:
    evidence = list(rooted_records)
    for slot in ledger:
        if "finish" not in slot or slot["claim"].get("phase") != partial_phase:
            continue
        case_id = _case_id_for_claim(plan, slot["claim"])
        if case_id in rooted_case_ids:
            continue
        finish = slot["finish"]
        evidence.extend(
            common_failure_evidence(
                case_id,
                [
                    {
                        "reason_code": finish.get("reason_code"),
                        "source_refs": [_event_ref(campaign_root, finish)],
                    }
                ],
            )
        )
    return reduce_common_blocker(evidence)


def _main_phase_parents(
    campaign_root: Path,
    authorization_path: Path,
    authorization: Mapping[str, object],
    anchor_analysis_root: Path | None,
    case_analysis_roots: Sequence[Path],
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    *,
    expected_termination_request: object = _CURRENT_TERMINATION,
) -> dict[str, object]:
    if anchor_analysis_root is None:
        raise ValueError("main phase requires the exact anchor analysis root")
    manifest_ref, decision_ref = _validate_anchor_analysis(
        campaign_root, anchor_analysis_root, ledger
    )
    if (
        manifest_ref != authorization["anchor_analysis_manifest"]
        or decision_ref != authorization["anchor_decision"]
    ):
        raise ValueError("main phase supplied an alternate anchor analysis")
    if any(slot["claim"].get("phase") == "adaptive" for slot in ledger):
        raise ValueError("main claims are forbidden after the first adaptive claim")
    validated: list[tuple[str, dict[str, object], list[CommonFailureEvidence]]] = []
    for root in case_analysis_roots:
        validated.append(
            _validate_case_analysis(
                campaign_root,
                Path(root),
                ledger,
                plan,
                expected_termination_request=expected_termination_request,
            )
        )
    case_ids = [item[0] for item in validated]
    if case_ids != sorted(case_ids) or len(case_ids) != len(set(case_ids)):
        raise ValueError("case analysis roots must be unique and sorted by case ID")
    required = _required_main_case_ids(ledger, plan)
    if case_ids != required:
        raise ValueError("main phase case analysis roots are missing, extra, or stale")
    common_records = [record for _, _, records in validated for record in records]
    blocker = _phase_common_blocker(
        campaign_root,
        ledger,
        plan,
        common_records,
        frozenset(case_ids),
        partial_phase="main",
    )
    if blocker is not None:
        raise ValueError(blocker)
    parents = {
        "preflight_report": deepcopy(authorization["preflight_report"]),
        "authorization": file_ref(campaign_root, Path(authorization_path).resolve(strict=True)),
        "anchor_analysis_manifest": manifest_ref,
        "anchor_decision": decision_ref,
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [item[1] for item in validated],
    }
    _require_exact_keys(parents, PHASE_PARENT_KEYS, "phase parent refs")
    return parents


def _fixed_final_case_analysis_paths(
    campaign_root: Path,
    fixed_manifest: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
) -> list[Path]:
    """Recover only the explicit post-sweep roots from a fixed frozen inventory."""
    parent_ref = _analysis_seed(fixed_manifest).get("parent_analysis_manifest")
    historical_case_refs = {
        canonical_json_bytes(reference)
        for slot in ledger
        for event in slot.values()
        if isinstance(event, Mapping)
        for parents in (event.get("phase_parent_refs"),)
        if isinstance(parents, Mapping)
        for reference in parents.get("case_analysis_manifests", ())
        if isinstance(reference, Mapping)
    }
    rooted: list[tuple[str, Path]] = []
    for reference in _analysis_source_inventory(campaign_root, fixed_manifest):
        relative = str(reference["relative_path"])
        if (
            not relative.endswith("/analysis-manifest.json")
            or reference == parent_ref
            or canonical_json_bytes(reference) in historical_case_refs
        ):
            continue
        path = validate_file_ref(campaign_root, reference)
        candidate = _strict_json_object(path, "fixed qualification case parent")
        candidate_seed = _analysis_seed(candidate)
        scope = candidate_seed.get("scope")
        if isinstance(scope, Mapping) and scope.get("kind") == "case":
            rooted.append((str(scope.get("case_id")), path.parent))
    rooted.sort(key=lambda item: item[0])
    return [path for _, path in rooted]


def _fixed_ledger_prefix(
    campaign_root: Path,
    fixed_manifest: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
) -> list[Mapping[str, object]]:
    """Recover the exact pre-adaptive ledger prefix frozen by a fixed analysis."""
    source_identities = {
        canonical_json_bytes(reference)
        for reference in _analysis_source_inventory(campaign_root, fixed_manifest)
    }
    prefix: list[Mapping[str, object]] = []
    after_prefix = False
    for slot in ledger:
        bound = all(
            canonical_json_bytes(_event_ref(campaign_root, event)) in source_identities
            for event in slot.values()
        )
        if bound:
            if after_prefix:
                raise ValueError("fixed qualification ledger events are not one exact prefix")
            prefix.append(slot)
            continue
        after_prefix = True
        if slot["claim"].get("phase") != "adaptive":
            raise ValueError("fixed qualification omits a pre-adaptive ledger event")
    if not prefix:
        raise ValueError("fixed qualification has no frozen ledger prefix")
    return prefix


def _recomputed_fixed_qualification(
    campaign_root: Path,
    analysis_root: Path,
    fixed_manifest: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
) -> dict[str, object]:
    """Rebuild every fixed-analysis semantic output from its immutable prefix."""
    seed = _analysis_seed(fixed_manifest)
    frozen_ledger = _fixed_ledger_prefix(campaign_root, fixed_manifest, ledger)
    if seed.get("termination_request") is not None:
        raise ValueError("fixed qualification cannot bind a termination request")
    parent_ref = seed.get("parent_analysis_manifest")
    if not isinstance(parent_ref, Mapping):
        raise ValueError("fixed qualification lacks its exact anchor parent")
    parent_path = validate_file_ref(campaign_root, parent_ref)
    exact_anchor, _ = _validate_anchor_analysis(
        campaign_root, parent_path.parent, frozen_ledger
    )
    if parent_ref != exact_anchor:
        raise ValueError("fixed qualification anchor parent is not exact")
    case_refs, common_records, rooted_ids = _validated_case_root_set(
        campaign_root,
        _fixed_final_case_analysis_paths(campaign_root, fixed_manifest, frozen_ledger),
        frozen_ledger,
        plan,
        expected_termination_request=None,
    )
    blocker = _phase_common_blocker(
        campaign_root,
        frozen_ledger,
        plan,
        common_records,
        frozenset(rooted_ids),
        partial_phase="main",
    )
    if blocker is not None:
        raise ValueError(f"fixed qualification has a common blocker: {blocker}")
    preflight_root = campaign_root / "preflight/authoritative"
    _, preflight, _ = _validate_preflight(campaign_root, preflight_root)
    expected_sources = _analysis_source_refs(
        campaign_root,
        preflight_root,
        frozen_ledger,
        parent_manifest=parent_ref,
        case_manifests=case_refs,
        termination_request=None,
    )
    if _analysis_source_inventory(campaign_root, fixed_manifest) != expected_sources:
        raise ValueError("fixed qualification source inventory is not the exact frozen prefix")
    expected, array_outputs = _qualification_evidence(
        campaign_root,
        _validated_manifest(campaign_root),
        preflight,
        str(fixed_manifest["analysis_id"]),
        "fixed",
        None,
        frozen_ledger,
        plan,
        False,
        True,
    )
    expected_payloads = {
        "qualification-evidence.json": canonical_json_bytes(expected),
        **array_outputs,
        **render_csv_projections(expected),
    }
    root = Path(analysis_root).resolve(strict=True)
    actual_paths = {
        validate_file_ref(campaign_root, reference).relative_to(root).as_posix():
        validate_file_ref(campaign_root, reference)
        for reference in fixed_manifest["output_inventory"]
    }
    if set(actual_paths) != set(expected_payloads):
        raise ValueError("fixed qualification output inventory is not the full engine projection")
    for relative, expected_bytes in expected_payloads.items():
        if actual_paths[relative].read_bytes() != expected_bytes:
            raise ValueError(f"fixed qualification output is not recomputed: {relative}")
    if len(expected.get("case_records", ())) != len(CASE_IDS) or [
        record.get("case_id") for record in expected["case_records"]
    ] != sorted(CASE_IDS):
        raise ValueError("fixed qualification does not contain seven canonical case records")
    return expected


def _validate_adaptive_selection(
    campaign_root: Path,
    selection_path: Path,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object], list[Mapping[str, object]]]:
    lexical = Path(selection_path).absolute()
    if lexical.name != "adaptive-selection.json" or lexical.is_symlink():
        raise ValueError("adaptive selection must be the exact explicit selection file")
    selection = _strict_json_object(lexical.resolve(strict=True), "adaptive selection")
    _require_exact_keys(selection, ADAPTIVE_SELECTION_KEYS, "adaptive selection")
    _require_content_id(selection, "selection_id", "s1sel-", "adaptive selection")
    fixed_manifest, fixed_path = _validate_analysis_manifest(campaign_root, lexical.parent, "fixed")
    fixed_ref = file_ref(campaign_root, fixed_path)
    if (
        type(selection["schema_version"]) is not int
        or selection["schema_version"] != 1
        or selection["kind"] != "progressive-s1-adaptive-selection"
        or selection["campaign_id"] != _validated_manifest(campaign_root)["campaign_id"]
        or selection["source_analysis_id"] != fixed_manifest["analysis_id"]
        or selection["source_analysis_manifest"] != fixed_ref
    ):
        raise ValueError("adaptive selection does not bind its fixed analysis")
    _validate_canonical_utc(selection["created_at_utc"], "adaptive selection")

    qualification_path = lexical.parent / "qualification-evidence.json"
    qualification = _recomputed_fixed_qualification(
        campaign_root, lexical.parent, fixed_manifest, ledger, plan
    )
    qualification_ref = file_ref(campaign_root, qualification_path)
    if qualification_ref not in fixed_manifest["output_inventory"]:
        raise ValueError("adaptive selection source qualification is not output-bound")
    raw_records = qualification.get("case_records")
    raw_gates = qualification.get("gate_records")
    if (
        type(qualification.get("schema_version")) is not int
        or qualification.get("schema_version") != 1
        or qualification.get("kind") != "progressive-s1-qualification-evidence"
        or qualification.get("campaign_id") != selection["campaign_id"]
        or qualification.get("analysis_id") != fixed_manifest["analysis_id"]
        or qualification.get("scope") != {"kind": "fixed", "case_id": None}
        or not isinstance(raw_records, list)
        or not isinstance(raw_gates, list)
    ):
        raise ValueError("fixed qualification identity/scope/schema is invalid")
    gate_keys = frozenset(
        {
            "case_id", "track_id", "comparison_kind", "left_level", "right_level",
            "metric", "observed", "operator", "threshold", "passed", "reason_code",
        }
    )
    gates_by_case: dict[str, list[GateRecord]] = {}
    for raw_gate in raw_gates:
        gate = _require_exact_keys(raw_gate, gate_keys, "fixed qualification gate")
        numeric = (gate["observed"], gate["threshold"])
        if (
            any(
                value is not None
                and (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                )
                for value in numeric
            )
            or type(gate["passed"]) is not bool
            or any(
                not isinstance(gate[key], str) or not gate[key]
                for key in (
                    "case_id", "track_id", "comparison_kind", "left_level",
                    "right_level", "metric", "operator", "reason_code",
                )
            )
        ):
            raise ValueError("fixed qualification gate has invalid values")
        gates_by_case.setdefault(str(gate["case_id"]), []).append(
            GateRecord(
                str(gate["case_id"]),
                str(gate["track_id"]),
                str(gate["comparison_kind"]),
                str(gate["left_level"]),
                str(gate["right_level"]),
                str(gate["metric"]),
                None if gate["observed"] is None else float(gate["observed"]),
                str(gate["operator"]),
                None if gate["threshold"] is None else float(gate["threshold"]),
                bool(gate["passed"]),
                str(gate["reason_code"]),
            )
        )
    selector_records: list[dict[str, object]] = []
    seen_record_cases: set[str] = set()
    for raw_record in raw_records:
        if not isinstance(raw_record, Mapping):
            raise ValueError("fixed qualification case record is not an object")
        case_id = raw_record.get("case_id")
        if (
            not isinstance(case_id, str)
            or case_id not in CASE_IDS
            or case_id in seen_record_cases
        ):
            raise ValueError("fixed qualification case records are duplicated or unknown")
        seen_record_cases.add(case_id)
        if case_id != "s1-rectangle-anchor":
            selector_records.append(
                {**deepcopy(dict(raw_record)), "gates": tuple(gates_by_case.get(case_id, ())) }
            )
    expected_selection = _jsonable_engine_value(select_adaptive_specs(selector_records))
    if not isinstance(expected_selection, Mapping):
        raise ValueError("Task 7 selector returned invalid evidence")
    candidate_scores = selection["candidate_scores"]
    if not isinstance(candidate_scores, list):
        raise ValueError("adaptive candidate scores must be a list")
    seen_candidate_cases: set[str] = set()
    normalized_candidates: list[dict[str, object]] = []
    for index, record in enumerate(candidate_scores, start=1):
        candidate = _require_exact_keys(record, CANDIDATE_SCORE_KEYS, "adaptive candidate score")
        case_id = candidate["case_id"]
        values = (candidate["mesh_score"], candidate["domain_score"], candidate["score"])
        if (
            not isinstance(case_id, str)
            or case_id == "s1-rectangle-anchor"
            or case_id not in CASE_IDS
            or case_id in seen_candidate_cases
            or isinstance(candidate["rank"], bool)
            or candidate["rank"] != index
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or float(value) < 0.0
                or float(value) > 1e12
                for value in values
            )
        ):
            raise ValueError("adaptive candidate score identity/rank/value is invalid")
        mesh_score = float(candidate["mesh_score"])
        domain_score = float(candidate["domain_score"])
        dominant_kind = (
            "mesh"
            if mesh_score > domain_score or abs(mesh_score - domain_score) <= 1e-12
            else "domain"
        )
        if (
            candidate["kind"] != dominant_kind
            or float(candidate["score"]) != max(mesh_score, domain_score)
        ):
            raise ValueError("adaptive candidate dominant kind/score is invalid")
        seen_candidate_cases.add(case_id)
        normalized_candidates.append(dict(candidate))
    expected_candidate_order = sorted(
        normalized_candidates,
        key=lambda record: (-float(record["score"]), str(record["case_id"])),
    )
    if [record["case_id"] for record in normalized_candidates] != [
        record["case_id"] for record in expected_candidate_order
    ]:
        raise ValueError("adaptive candidate score ranking is not canonical")
    if candidate_scores != expected_selection.get("candidate_scores"):
        raise ValueError("adaptive candidate scores do not match fixed qualification evidence")
    selected = selection["selected"]
    if not isinstance(selected, list) or len(selected) > ADAPTIVE_LIMIT:
        raise ValueError("adaptive selection exceeds the fixed limit")
    if len(selected) != min(ADAPTIVE_LIMIT, len(normalized_candidates)):
        raise ValueError("adaptive selection does not contain the top ranked candidates")
    templates = {
        str(entry["planned_id"]): entry
        for entry in plan["adaptive_templates"]
        if isinstance(entry, Mapping)
    }
    seen_cases: set[str] = set()
    for index, record in enumerate(selected, start=1):
        _require_exact_keys(record, SELECTED_SPEC_KEYS, "selected adaptive spec")
        planned_id = str(record["planned_id"])
        entry = templates.get(planned_id)
        if entry is None:
            raise ValueError("adaptive selection contains an unregistered planned ID")
        spec = _entry_spec(entry)
        if (
            record["rank"] != index
            or record["rank"] != normalized_candidates[index - 1]["rank"]
            or record["case_id"] != normalized_candidates[index - 1]["case_id"]
            or record["kind"] != normalized_candidates[index - 1]["kind"]
            or record["case_id"] != entry["case_id"]
            or record["level_id"] != entry["level_id"]
            or record["input_sha256"] != entry["input"]["sha256"]
            or record["case_fingerprint"] != entry["case_fingerprint"]
            or record["kind"] not in {"mesh", "domain"}
            or ((record["kind"] == "mesh") != (spec.level.level_id == "m1-ultrafine"))
            or str(record["case_id"]) in seen_cases
        ):
            raise ValueError("selected adaptive spec does not match its frozen template/rank")
        seen_cases.add(str(record["case_id"]))
    if selected != expected_selection.get("selected"):
        raise ValueError("selected adaptive specs do not match fixed qualification evidence")
    return selection, fixed_ref, selected


def _adaptive_phase_parents(
    campaign_root: Path,
    authorization_path: Path,
    authorization: Mapping[str, object],
    anchor_analysis_root: Path | None,
    case_analysis_roots: Sequence[Path],
    selection_path: Path | None,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    *,
    expected_termination_request: object = _CURRENT_TERMINATION,
) -> tuple[dict[str, object], list[Mapping[str, object]]]:
    if case_analysis_roots:
        raise ValueError("adaptive phase forbids case analysis root arguments")
    if anchor_analysis_root is None or selection_path is None:
        raise ValueError("adaptive phase requires anchor analysis and fixed selection")
    anchor_manifest, anchor_decision = _validate_anchor_analysis(
        campaign_root, anchor_analysis_root, ledger
    )
    if (
        anchor_manifest != authorization["anchor_analysis_manifest"]
        or anchor_decision != authorization["anchor_decision"]
    ):
        raise ValueError("adaptive phase supplied an alternate anchor analysis")
    selection, fixed_manifest, selected = _validate_adaptive_selection(
        campaign_root, selection_path, ledger, plan
    )
    # Reuse the same reducer over immutable adaptive finish evidence.  Fixed case
    # roots are revalidated by the fixed-analysis source inventory when present.
    fixed_record = _strict_json_object(
        validate_file_ref(campaign_root, fixed_manifest), "fixed analysis manifest"
    )
    fixed_sources = _analysis_source_inventory(campaign_root, fixed_record)
    fixed_source_identities = {canonical_json_bytes(reference) for reference in fixed_sources}
    main_first = _first_attempt_slots(ledger, "main")
    expected_main_ids = [
        str(entry["planned_id"])
        for entry in plan["mandatory"]
        if isinstance(entry, Mapping) and entry.get("phase") == "main"
    ]
    if set(main_first) != set(expected_main_ids) or any(
        "finish" not in main_first[planned_id] for planned_id in expected_main_ids
    ):
        raise ValueError("adaptive-before-fixed-selection: mandatory main first pass is incomplete")
    for slot in ledger:
        if slot["claim"].get("phase") == "adaptive":
            continue
        for event in slot.values():
            if canonical_json_bytes(_event_ref(campaign_root, event)) not in fixed_source_identities:
                raise ValueError("main claim exists after the fixed selection ledger tail")
    events = [event for slot in ledger for event in slot.values()]
    if _eligible_retry_ids(plan, ledger, "main") and count_retry_claims(events) < RETRY_LIMIT:
        raise ValueError("adaptive-before-fixed-selection: deterministic main retry sweep is incomplete")
    rooted: list[CommonFailureEvidence] = []
    rooted_cases: set[str] = set()
    for analysis_path in _fixed_final_case_analysis_paths(
        campaign_root, fixed_record, ledger
    ):
        case_id, _, records = _validate_case_analysis(
            campaign_root,
            analysis_path,
            ledger,
            plan,
            phases=frozenset({"main"}),
            expected_termination_request=expected_termination_request,
        )
        if case_id in rooted_cases:
            raise ValueError("fixed analysis binds duplicate case roots")
        rooted_cases.add(case_id)
        rooted.extend(records)
    if rooted_cases != set(_required_main_case_ids(ledger, plan)):
        raise ValueError("fixed analysis does not bind the exact final case roots")
    blocker = _phase_common_blocker(
        campaign_root,
        ledger,
        plan,
        rooted,
        frozenset(),
        partial_phase="adaptive",
    )
    if blocker is not None:
        raise ValueError(blocker)
    parents = {
        "preflight_report": deepcopy(authorization["preflight_report"]),
        "authorization": file_ref(campaign_root, Path(authorization_path).resolve(strict=True)),
        "anchor_analysis_manifest": anchor_manifest,
        "anchor_decision": anchor_decision,
        "fixed_analysis_manifest": fixed_manifest,
        "adaptive_selection": file_ref(campaign_root, Path(selection_path).resolve(strict=True)),
        "case_analysis_manifests": [],
    }
    return parents, list(selected)


def _fixed_authorization_path(campaign_root: Path, stage: str) -> Path:
    return campaign_root / f"frozen-inputs/authorization-{stage}.json"


def _event_payload_id(record: Mapping[str, object]) -> str:
    payload = {key: deepcopy(value) for key, value in record.items() if key != "event_id"}
    return f"s1e-{record['ordinal']}-{record['kind']}-{_sha256(canonical_json_bytes(payload))}"


def _event_ref(campaign_root: Path, event: Mapping[str, object]) -> dict[str, object]:
    return file_ref(campaign_root, campaign_root / f"ledger/events/{event['event_id']}.json")


def _append_event(campaign_root: Path, payload: Mapping[str, object]) -> Path:
    """Atomically append a hash-addressed ledger event while the caller holds run.lock."""
    event = dict(payload)
    if "event_id" in event:
        raise ValueError("event payload must exclude event_id")
    if event.get("kind") not in EVENT_KINDS:
        raise ValueError("event kind is invalid")
    event["event_id"] = _event_payload_id(event)
    events_root = campaign_root / "ledger/events"
    events_root.mkdir(parents=True, exist_ok=True)
    target = events_root / f"{event['event_id']}.json"
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"immutable ledger event already exists: {target}")
    descriptor, temporary_name = tempfile.mkstemp(prefix=".s1-event-", dir=events_root)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(canonical_json_bytes(event))
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"immutable ledger event already exists: {target}")
        os.replace(temporary, target)
        _fsync_directory(events_root)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def _validate_finish_transition(
    finish: Mapping[str, object], spawn: Mapping[str, object] | None
) -> None:
    """Validate the closed execution/recovery transition table for one finish."""
    outcome = finish["outcome"]
    process_started = finish["process_started"]
    exit_code = finish["exit_code"]
    published = finish["published_bundle"]
    quarantine = finish["quarantine_path"]
    producer_status = finish["producer_status"]
    bundle_status = finish["bundle_status"]
    reason = finish["reason_code"]
    completed = outcome in {"completed", "recovered-complete"}
    if completed != (published is not None):
        raise ValueError("finish publication does not match a proven completion")
    if completed:
        if (
            process_started is not True
            or bundle_status != "accepted"
            or producer_status not in {"accepted", "rejected"}
            or quarantine is not None
            or (reason is not None and not isinstance(reason, str))
        ):
            raise ValueError("finish completion fields violate the closed transition table")
        if outcome == "completed" and (
            spawn is None or type(exit_code) is not int
        ):
            raise ValueError("completed finish requires a spawn and exact process exit")
        if outcome == "recovered-complete" and exit_code is not None:
            raise ValueError("recovered-complete finish cannot invent a process exit")
        return
    if published is not None or not isinstance(reason, str) or not reason:
        raise ValueError("failed/interrupted finish cannot publish and requires a reason")
    if bundle_status not in BUNDLE_STATUSES:
        raise ValueError("failed/interrupted finish requires a closed bundle status")
    if spawn is None:
        if outcome == "failed":
            if (
                process_started is not False
                or exit_code is not None
                or producer_status is not None
                or bundle_status != "failed"
                or quarantine is not None
                or reason != "spawn-failed"
            ):
                raise ValueError("spawn-free failed finish is not the exact spawn-failed state")
        elif process_started is not None or exit_code is not None:
            raise ValueError("spawn-free interrupted recovery has invalid process evidence")
    elif process_started is not True or (
        outcome == "failed" and type(exit_code) is not int
    ):
        raise ValueError("spawn-bound failed/interrupted finish has invalid process evidence")


def _validated_ledger(campaign_root: Path) -> list[dict[str, dict[str, object]]]:
    events_root = campaign_root / "ledger/events"
    if not events_root.exists():
        return []
    if events_root.is_symlink() or not events_root.is_dir():
        raise ValueError("ledger events path is invalid")
    campaign_manifest = _validated_manifest(campaign_root)
    campaign_id = campaign_manifest["campaign_id"]
    plan = _invocation_plan(campaign_root, campaign_manifest)
    entries = {
        str(entry["planned_id"]): entry
        for collection in (plan["mandatory"], plan["adaptive_templates"])
        for entry in collection
        if isinstance(entry, Mapping)
    }
    grouped: dict[int, dict[str, dict[str, object]]] = {}
    for path in sorted(events_root.iterdir(), key=lambda item: item.name.encode("utf-8")):
        if path.is_symlink() or not path.is_file() or path.suffix != ".json":
            raise ValueError("ledger contains a non-event entry")
        event = _strict_json_object(path, "ledger event")
        kind = event.get("kind")
        keys = {"claim": CLAIM_EVENT_KEYS, "spawn": SPAWN_EVENT_KEYS, "finish": FINISH_EVENT_KEYS}.get(str(kind))
        if keys is None:
            raise ValueError("ledger event kind is invalid")
        _require_exact_keys(event, keys, f"{kind} event")
        if event["schema_version"] != 1 or event["campaign_id"] != campaign_id:
            raise ValueError("ledger event campaign/schema mismatch")
        ordinal = event["ordinal"]
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 1:
            raise ValueError("ledger ordinal is invalid")
        if event["event_id"] != _event_payload_id(event) or path.name != f"{event['event_id']}.json":
            raise ValueError("ledger event ID/path mismatch")
        slot = grouped.setdefault(ordinal, {})
        if kind in slot:
            raise ValueError("ledger has duplicate event kind for an ordinal")
        slot[str(kind)] = event
    if sorted(grouped) != list(range(1, len(grouped) + 1)):
        raise ValueError("ledger ordinals are not continuous")
    ledger: list[dict[str, dict[str, object]]] = []
    by_planned: dict[str, list[dict[str, dict[str, object]]]] = {}
    validated_preflight_refs: set[bytes] = set()
    producer_environments: dict[bytes, dict[str, object]] = {}
    validated_anchor_parents: set[bytes] = set()
    validated_case_parent_refs: set[bytes] = set()
    validated_selection_bindings: dict[bytes, bytes] = {}
    validated_published_bundles: set[bytes] = set()
    for ordinal in range(1, len(grouped) + 1):
        slot = grouped[ordinal]
        if "claim" not in slot:
            raise ValueError("ledger contains an orphan spawn/finish event")
        claim = slot["claim"]
        planned_id = claim["planned_id"]
        if not isinstance(planned_id, str) or planned_id not in entries:
            raise ValueError("claim planned ID is not frozen")
        entry = entries[planned_id]
        phase = claim["phase"]
        if phase not in {"anchor", "main", "adaptive"} or phase != entry["phase"]:
            raise ValueError("claim phase does not match its frozen planned entry")
        attempt_number = claim["attempt_number"]
        if isinstance(attempt_number, bool) or attempt_number not in {1, 2}:
            raise ValueError("claim attempt number is invalid")
        expected_attempt_id = f"s1t-{ordinal:04d}-{attempt_number:02d}-{planned_id}"
        if claim["attempt_id"] != expected_attempt_id:
            raise ValueError("claim attempt ID is invalid")
        if any(
            not isinstance(claim[key], str) or not claim[key]
            for key in (
                "authorization_id",
                "authorization_sha256",
                "input_sha256",
                "case_fingerprint",
                "solver_source_sha256",
                "campaign_code_commit",
                "claimed_at_utc",
            )
        ):
            raise ValueError("claim string fields are invalid")
        _validate_canonical_utc(claim["claimed_at_utc"], "claim event")
        expected_command = [
            "bin/notes7-modes",
            "solve",
            str(validate_file_ref(campaign_root, entry["input"])),
            "--output",
            str(_attempt_root(campaign_root, expected_attempt_id) / "producer"),
        ]
        if (
            claim["input_sha256"] != entry["input"]["sha256"]
            or claim["case_fingerprint"] != entry["case_fingerprint"]
            or claim["command"] != expected_command
            or claim["solver_source_sha256"] != campaign_manifest["campaign_seed"]["solver_source_sha256"]
            or claim["campaign_code_commit"] != campaign_manifest["campaign_seed"]["campaign_code_commit"]
        ):
            raise ValueError("claim frozen input/source/command contract mismatch")
        if ordinal > 1 and "finish" not in ledger[-1]:
            raise ValueError("claim follows an unfinished claim")
        expected_tail = None if ordinal == 1 else _event_ref(campaign_root, ledger[-1]["finish"])
        if claim["ledger_tail"] != expected_tail:
            raise ValueError("claim does not bind the exact current finish ledger tail")
        if expected_tail is not None:
            validate_file_ref(campaign_root, claim["ledger_tail"])
        parents = _require_exact_keys(claim["phase_parent_refs"], PHASE_PARENT_KEYS, "phase parent refs")
        for key in (
            "preflight_report",
            "authorization",
            "anchor_analysis_manifest",
            "anchor_decision",
            "fixed_analysis_manifest",
            "adaptive_selection",
        ):
            reference = parents[key]
            if reference is not None:
                validate_file_ref(campaign_root, reference)
        preflight_identity = canonical_json_bytes(parents["preflight_report"])
        if preflight_identity not in validated_preflight_refs:
            preflight_path = validate_file_ref(campaign_root, parents["preflight_report"])
            _, preflight_report, preflight_authority = _validate_preflight(
                campaign_root, preflight_path.parent
            )
            if preflight_authority["preflight_report"] != parents["preflight_report"]:
                raise ValueError("claim preflight parent is not the accepted authority")
            validated_preflight_refs.add(preflight_identity)
            producer_environments[preflight_identity] = deepcopy(
                preflight_report["lineage_audit"]["expected"]["producer_environment"]
            )
        case_refs = parents["case_analysis_manifests"]
        if not isinstance(case_refs, list):
            raise ValueError("case analysis manifest refs must be a list")
        case_parent_ids: list[str] = []
        for reference in case_refs:
            path = validate_file_ref(campaign_root, reference)
            identity = canonical_json_bytes(reference)
            if identity not in validated_case_parent_refs:
                case_manifest, exact_path = _validate_analysis_manifest(
                    campaign_root, path.parent, "case"
                )
                if exact_path != path or file_ref(campaign_root, exact_path) != reference:
                    raise ValueError("claim case analysis manifest FileRef is not exact")
                validated_case_parent_refs.add(identity)
            else:
                case_manifest = _strict_json_object(path, "claim case analysis manifest")
            case_scope = _analysis_seed(case_manifest).get("scope")
            if not isinstance(case_scope, Mapping) or case_scope.get("kind") != "case":
                raise ValueError("claim case analysis parent is not case scope")
            case_parent_ids.append(str(case_scope.get("case_id")))
        if case_parent_ids != sorted(case_parent_ids) or len(case_parent_ids) != len(
            set(case_parent_ids)
        ):
            raise ValueError("claim case analysis parents are not unique/sorted by case ID")
        if phase == "anchor":
            if any(parents[key] is not None for key in (
                "anchor_analysis_manifest", "anchor_decision", "fixed_analysis_manifest", "adaptive_selection"
            )) or case_refs:
                raise ValueError("anchor claim has invalid phase parent combination")
        elif phase == "main":
            if (
                parents["anchor_analysis_manifest"] is None
                or parents["anchor_decision"] is None
                or parents["fixed_analysis_manifest"] is not None
                or parents["adaptive_selection"] is not None
            ):
                raise ValueError("main claim has invalid phase parent combination")
        elif (
            any(parents[key] is None for key in (
                "preflight_report", "authorization", "anchor_analysis_manifest", "anchor_decision",
                "fixed_analysis_manifest", "adaptive_selection"
            ))
            or case_refs
        ):
            raise ValueError("adaptive claim has invalid phase parent combination")
        if parents["preflight_report"] is None or parents["authorization"] is None:
            raise ValueError("claim lacks preflight/authorization parents")
        if parents["anchor_analysis_manifest"] is not None:
            anchor_identity = canonical_json_bytes(
                {
                    "manifest": parents["anchor_analysis_manifest"],
                    "decision": parents["anchor_decision"],
                }
            )
            if anchor_identity not in validated_anchor_parents:
                anchor_path = validate_file_ref(
                    campaign_root, parents["anchor_analysis_manifest"]
                )
                exact_manifest, exact_decision = _validate_anchor_analysis(
                    campaign_root, anchor_path.parent, ledger
                )
                if (
                    exact_manifest != parents["anchor_analysis_manifest"]
                    or exact_decision != parents["anchor_decision"]
                ):
                    raise ValueError("claim anchor analysis parents are not exact")
                validated_anchor_parents.add(anchor_identity)
        if parents["adaptive_selection"] is not None:
            selection_identity = canonical_json_bytes(parents["adaptive_selection"])
            selection_binding = canonical_json_bytes(
                {
                    "anchor_analysis_manifest": parents["anchor_analysis_manifest"],
                    "anchor_decision": parents["anchor_decision"],
                    "fixed_analysis_manifest": parents["fixed_analysis_manifest"],
                    "adaptive_selection": parents["adaptive_selection"],
                }
            )
            cached_binding = validated_selection_bindings.get(selection_identity)
            if cached_binding is not None and cached_binding != selection_binding:
                raise ValueError("claim fixed analysis/selection parents are not exact")
            if cached_binding is None:
                selection_path = validate_file_ref(
                    campaign_root, parents["adaptive_selection"]
                )
                _, exact_fixed, _ = _validate_adaptive_selection(
                    campaign_root, selection_path, ledger, plan
                )
                if (
                    file_ref(campaign_root, selection_path)
                    != parents["adaptive_selection"]
                    or exact_fixed != parents["fixed_analysis_manifest"]
                ):
                    raise ValueError("claim fixed analysis/selection parents are not exact")
                validated_selection_bindings[selection_identity] = selection_binding
        authorization_path = validate_file_ref(campaign_root, parents["authorization"])
        authorization = _strict_json_object(authorization_path, "claim authorization")
        _require_exact_keys(authorization, AUTHORIZATION_KEYS, "claim authorization")
        _require_content_id(authorization, "authorization_id", "s1auth-", "claim authorization")
        expected_authorization_stage = "anchor" if phase == "anchor" else "main"
        expected_authorization_path = _fixed_authorization_path(
            campaign_root, expected_authorization_stage
        ).resolve(strict=True)
        action = ("run-next" if attempt_number == 1 else "retry") + f":{phase}"
        if (
            authorization_path != expected_authorization_path
            or authorization["schema_version"] != 1
            or authorization["kind"] != "progressive-s1-authorization"
            or authorization["campaign_id"] != campaign_id
            or authorization["campaign_root"] != str(campaign_root)
            or authorization["stage"] != expected_authorization_stage
            or not isinstance(authorization["allowed_actions"], list)
            or action not in authorization["allowed_actions"]
            or authorization["authorization_id"] != claim["authorization_id"]
            or _sha256(authorization_path.read_bytes()) != claim["authorization_sha256"]
            or authorization["preflight_report"] != parents["preflight_report"]
            or ordinal <= int(authorization["claim_count_before"])
            or ordinal > int(authorization["campaign_claim_ceiling"])
            or ordinal - int(authorization["claim_count_before"]) > int(authorization["max_new_claims"])
        ):
            raise ValueError("claim authorization identity/hash/parent mismatch")
        if phase != "anchor" and (
            authorization["anchor_analysis_manifest"] != parents["anchor_analysis_manifest"]
            or authorization["anchor_decision"] != parents["anchor_decision"]
        ):
            raise ValueError("claim does not use the anchor parents bound by main authorization")
        prior_slots = by_planned.get(planned_id, [])
        if attempt_number == 1:
            if claim["retry_parent"] is not None or prior_slots:
                raise ValueError("first attempt has a retry parent or duplicate claim")
        else:
            retry_parent = _require_exact_keys(claim["retry_parent"], RETRY_PARENT_KEYS, "retry parent refs")
            if len(prior_slots) != 1 or "finish" not in prior_slots[0]:
                raise ValueError("retry does not have exactly one finished prior attempt")
            expected_retry_parent = {
                "attempt_id": prior_slots[0]["claim"]["attempt_id"],
                "claim_event": _event_ref(campaign_root, prior_slots[0]["claim"]),
                "finish_event": _event_ref(campaign_root, prior_slots[0]["finish"]),
            }
            if retry_parent != expected_retry_parent:
                raise ValueError("retry parent refs do not bind the exact prior claim/finish")
            validate_file_ref(campaign_root, retry_parent["claim_event"])
            validate_file_ref(campaign_root, retry_parent["finish_event"])

        # Replay the exact scheduler and immutable-parent state that existed
        # immediately before this claim.  Valid hashes prove bytes, not that
        # those bytes were the next legal state transition.
        anchor_root = (
            None
            if parents["anchor_analysis_manifest"] is None
            else validate_file_ref(
                campaign_root, parents["anchor_analysis_manifest"]
            ).parent
        )
        case_roots = [
            validate_file_ref(campaign_root, reference).parent
            for reference in case_refs
        ]
        selected: list[Mapping[str, object]] = []
        if phase == "anchor":
            if _anchor_has_terminal_failure(ledger):
                raise ValueError("historical anchor claim follows an immutable terminal failure")
            expected_parents = _anchor_phase_parents(
                campaign_root, authorization_path, authorization
            )
        elif phase == "main":
            expected_parents = _main_phase_parents(
                campaign_root,
                authorization_path,
                authorization,
                anchor_root,
                case_roots,
                ledger,
                plan,
                expected_termination_request=None,
            )
        else:
            selection_path = validate_file_ref(
                campaign_root, parents["adaptive_selection"]
            )
            expected_parents, selected = _adaptive_phase_parents(
                campaign_root,
                authorization_path,
                authorization,
                anchor_root,
                case_roots,
                selection_path,
                ledger,
                plan,
                expected_termination_request=None,
            )
        if parents != expected_parents:
            raise ValueError("historical claim does not bind the exact fresh phase parents")
        if attempt_number == 1:
            expected_entry = _first_unclaimed_entry(plan, ledger, phase, selected)
            if planned_id != expected_entry["planned_id"]:
                raise ValueError("historical claim is not the exact first unclaimed planned entry")
        else:
            expected_ids = (
                [
                    str(item["planned_id"])
                    for item in plan["mandatory"]
                    if isinstance(item, Mapping) and item.get("phase") == "main"
                ]
                if phase == "main"
                else [str(item["planned_id"]) for item in selected]
            )
            first = _first_attempt_slots(ledger, phase)
            if set(first) != set(expected_ids) or any(
                "finish" not in first[item] for item in expected_ids
            ):
                raise ValueError(
                    f"historical {phase} retry precedes the complete selected first pass"
                )
            if count_retry_claims(
                [event for prior_slot in ledger for event in prior_slot.values()]
            ) >= RETRY_LIMIT:
                raise ValueError("historical retry exceeds the campaign retry cap")
            eligible = _eligible_retry_ids(plan, ledger, phase, selected)
            if not eligible or planned_id != eligible[0]:
                raise ValueError(
                    f"historical retry is not the first eligible {phase} failure"
                )
            if (campaign_root / "bundles" / str(entry["case_fingerprint"])).exists():
                raise ValueError("historical retry targets an already completed fingerprint")
        claim_ref = _event_ref(campaign_root, claim)
        spawn = slot.get("spawn")
        if spawn is not None:
            if (
                spawn["attempt_id"] != claim["attempt_id"]
                or spawn["claim_event_id"] != claim["event_id"]
                or spawn["claim_event_ref"] != claim_ref
            ):
                raise ValueError("spawn event does not bind its exact claim")
            validate_file_ref(campaign_root, spawn["claim_event_ref"])
            if isinstance(spawn["pid"], bool) or not isinstance(spawn["pid"], int) or spawn["pid"] <= 0:
                raise ValueError("spawn event PID is invalid")
            _validate_canonical_utc(spawn["spawned_at_utc"], "spawn event")
        finish = slot.get("finish")
        if finish is not None:
            expected_spawn = None if spawn is None else _event_ref(campaign_root, spawn)
            if (
                finish["attempt_id"] != claim["attempt_id"]
                or finish["claim_event_id"] != claim["event_id"]
                or finish["claim_event_ref"] != claim_ref
                or finish["spawn_event_ref"] != expected_spawn
            ):
                raise ValueError("finish event does not bind its exact claim/spawn")
            validate_file_ref(campaign_root, finish["claim_event_ref"])
            if expected_spawn is not None:
                validate_file_ref(campaign_root, finish["spawn_event_ref"])
            stdout_path = validate_file_ref(campaign_root, finish["stdout"])
            stderr_path = validate_file_ref(campaign_root, finish["stderr"])
            expected_attempt_root = _attempt_root(campaign_root, expected_attempt_id)
            if stdout_path != expected_attempt_root / "stdout.txt" or stderr_path != expected_attempt_root / "stderr.txt":
                raise ValueError("finish stdout/stderr are not the fixed files outside producer staging")
            if (
                finish["outcome"] not in {"completed", "recovered-complete", "failed", "interrupted"}
                or (
                    finish["process_started"] is not None
                    and type(finish["process_started"]) is not bool
                )
                or (
                    finish["exit_code"] is not None
                    and (isinstance(finish["exit_code"], bool) or not isinstance(finish["exit_code"], int))
                )
                or isinstance(finish["duration_s"], bool)
                or not isinstance(finish["duration_s"], (int, float))
                or not math.isfinite(float(finish["duration_s"]))
                or float(finish["duration_s"]) < 0
                or finish["producer_status"] not in {"accepted", "rejected", None}
                or finish["bundle_status"] not in BUNDLE_STATUSES | {None}
                or (
                    finish["reason_code"] is not None
                    and not isinstance(finish["reason_code"], str)
                )
            ):
                raise ValueError("finish event status/type contract is invalid")
            _validate_canonical_utc(finish["finished_at_utc"], "finish event")
            _validate_finish_transition(finish, spawn)
            if spawn is not None and finish["process_started"] is not True:
                raise ValueError("finish event denies its hash-bound spawn")
            if finish["process_started"] in {False, None} and finish["exit_code"] is not None:
                raise ValueError("finish has an exit code without a confirmed process")
            published = finish["published_bundle"]
            quarantine = finish["quarantine_path"]
            if published is not None:
                _require_exact_keys(published, PUBLISHED_BUNDLE_KEYS, "published bundle ref")
                directory = _require_exact_keys(published["directory"], DIRECTORY_REF_KEYS, "published directory ref")
                directory_path = campaign_root / str(directory["relative_path"])
                if _directory_ref(campaign_root, directory_path) != directory:
                    raise ValueError("published directory ref is invalid")
                manifest_path = validate_file_ref(campaign_root, published["manifest"])
                if manifest_path != directory_path / "manifest.json":
                    raise ValueError("published manifest is outside its directory")
                bundle_identity = canonical_json_bytes(published)
                if bundle_identity not in validated_published_bundles:
                    expected_environment = producer_environments[preflight_identity]
                    try:
                        bundle_evidence = validate_bundle(
                            directory_path,
                            _entry_spec(entry),
                            expected_environment,
                        )
                    except Exception as error:
                        raise ValueError(
                            f"published bundle no longer validates: {error}"
                        ) from error
                    if (
                        bundle_evidence.producer_status != finish["producer_status"]
                        or finish["bundle_status"] != "accepted"
                    ):
                        raise ValueError(
                            "published bundle disagrees with immutable finish status"
                        )
                    validated_published_bundles.add(bundle_identity)
            if quarantine is not None:
                directory = _require_exact_keys(quarantine, DIRECTORY_REF_KEYS, "quarantine directory ref")
                if _directory_ref(campaign_root, campaign_root / str(directory["relative_path"])) != directory:
                    raise ValueError("quarantine directory ref is invalid")
            if published is not None and quarantine is not None:
                raise ValueError("finish publishes and quarantines simultaneously")
            if spawn is None and finish["process_started"] is True and published is None:
                raise ValueError("finish claims a recovered process without spawn or bundle proof")
            if finish["outcome"] in {"completed", "recovered-complete"} and published is None:
                raise ValueError("complete finish lacks a published bundle")
            reason_code = finish["reason_code"]
            is_coarse_anchor = planned_id == "s1-rectangle-anchor--m1-coarse"
            has_audit_binding = (
                isinstance(reason_code, str) and ANCHOR_AUDIT_MARKER in reason_code
            )
            audit_required = is_coarse_anchor and (
                published is not None
                or finish["bundle_status"] == "accepted"
                or (
                    isinstance(reason_code, str)
                    and reason_code.startswith(ANCHOR_POST_AUDIT_REASON_PREFIXES)
                )
                or (
                    isinstance(reason_code, str)
                    and "anchor-seed-contract-" in reason_code
                )
            )
            if has_audit_binding:
                if not is_coarse_anchor:
                    raise ValueError("non-coarse finish contains anchor audit evidence")
                _validate_anchor_audit_reason(
                    campaign_root, expected_attempt_id, str(reason_code)
                )
            elif audit_required:
                raise ValueError("coarse anchor finish lacks its authenticated anchor audit FileRef")
        ledger.append(slot)
        by_planned.setdefault(planned_id, []).append(slot)
    return ledger


def _ensure_finished(ledger: Sequence[Mapping[str, object]]) -> None:
    if ledger and "finish" not in ledger[-1]:
        raise ValueError("recovery-required: ledger has an unfinished claim")


def _invocation_plan(campaign_root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    plan_path = validate_file_ref(campaign_root, manifest["invocation_plan"])
    plan = _strict_json_object(plan_path, "invocation plan")
    if (
        plan.get("schema_version") != 1
        or plan.get("kind") != "progressive-s1-invocation-plan"
        or not isinstance(plan.get("mandatory"), list)
        or not isinstance(plan.get("adaptive_templates"), list)
    ):
        raise ValueError("invocation plan schema is invalid")
    return plan


def _entry_spec(entry: Mapping[str, object]) -> object:
    planned_id = str(entry["planned_id"])
    for spec in mandatory_plan(PROJECT_ROOT):
        if spec.planned_id == planned_id:
            return spec
    for case_id in CASE_IDS:
        for kind in ("mesh", "domain"):
            spec = adaptive_spec(case_id, kind)
            if spec.planned_id == planned_id:
                return spec
    raise ValueError(f"planned ID is not preregistered: {planned_id}")


def _first_unclaimed_entry(
    plan: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
    phase: str,
    selected: Sequence[Mapping[str, object]] = (),
) -> dict[str, object]:
    first_claimed = {
        str(slot["claim"]["planned_id"])
        for slot in ledger
        if slot["claim"].get("attempt_number") == 1
    }
    if phase in {"anchor", "main"}:
        candidates = [
            entry
            for entry in plan["mandatory"]
            if isinstance(entry, Mapping) and entry.get("phase") == phase
        ]
    else:
        by_id = {
            str(entry["planned_id"]): entry
            for entry in plan["adaptive_templates"]
            if isinstance(entry, Mapping)
        }
        candidates = []
        for selection in selected:
            planned_id = str(selection.get("planned_id"))
            if planned_id not in by_id:
                raise ValueError("adaptive selection contains an unregistered planned ID")
            candidates.append(by_id[planned_id])
    for entry in candidates:
        if str(entry["planned_id"]) not in first_claimed:
            return dict(entry)
    raise ValueError(f"no unclaimed {phase} planned attempt remains")


def _anchor_has_terminal_failure(ledger: Sequence[Mapping[str, object]]) -> bool:
    for slot in ledger:
        claim = slot["claim"]
        finish = slot.get("finish")
        if claim.get("phase") != "anchor" or finish is None:
            continue
        reason = finish.get("reason_code")
        if finish.get("bundle_status") != "accepted" or finish.get("producer_status") != "accepted":
            return True
        if isinstance(reason, str) and reason.startswith(ANCHOR_TERMINAL_REASONS):
            return True
    return False


def _anchor_phase_parents(
    campaign_root: Path,
    authorization_path: Path,
    authorization: Mapping[str, object],
) -> dict[str, object]:
    parents = {
        "preflight_report": deepcopy(authorization["preflight_report"]),
        "authorization": file_ref(campaign_root, Path(authorization_path).resolve(strict=True)),
        "anchor_analysis_manifest": None,
        "anchor_decision": None,
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    _require_exact_keys(parents, PHASE_PARENT_KEYS, "phase parent refs")
    return parents


def _attempt_root(campaign_root: Path, attempt_id: str) -> Path:
    return campaign_root / f"attempts/{attempt_id}"


def _attempt_output_ref(campaign_root: Path, attempt_id: str, name: str, data: str) -> dict[str, object]:
    path = _attempt_root(campaign_root, attempt_id) / name
    raw = data.encode("utf-8")
    if not path.exists():
        _write_bytes(path, raw)
    elif path.read_bytes() != raw:
        raise ValueError(f"attempt {name} is already bound to different bytes")
    return file_ref(campaign_root, path)


def _directory_ref(campaign_root: Path, path: Path) -> dict[str, object]:
    lexical_root = campaign_root.absolute()
    lexical = Path(path).absolute()
    try:
        relative = lexical.relative_to(lexical_root)
    except ValueError as error:
        raise ValueError("directory reference escapes the campaign") from error
    if relative == Path(".") or any(part in {"", ".", ".."} for part in relative.parts):
        raise ValueError("directory reference is not a safe relative path")
    if any(part.is_symlink() for part in (lexical_root, *[lexical_root.joinpath(*relative.parts[:index]) for index in range(1, len(relative.parts) + 1)])):
        raise ValueError("directory reference contains a symlink")
    if not lexical.is_dir():
        raise ValueError("directory reference target is not an existing directory")
    return {"relative_path": relative.as_posix()}


def _write_bound_json(path: Path, value: object) -> None:
    data = canonical_json_bytes(value)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"immutable evidence already has different bytes: {path}")
    else:
        _write_bytes(path, data)


def _parse_producer_stdout(stdout: str) -> dict[str, object]:
    def reject_constant(value: str) -> object:
        raise ValueError(f"producer stdout contains non-finite JSON constant {value}")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"producer stdout contains duplicate key {key!r}")
            result[key] = value
        return result

    try:
        value = json.loads(
            stdout,
            parse_constant=reject_constant,
            object_pairs_hook=reject_duplicates,
        )
    except (TypeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("producer stdout is not one JSON object") from error
    if not isinstance(value, dict) or set(value) != {
        "status",
        "case_id",
        "artifact_directory",
        "reference",
        "capability_limitations",
    }:
        raise ValueError("producer stdout must be one JSON object")
    if value.get("status") not in {"accepted", "rejected"}:
        raise ValueError("producer stdout status is invalid")
    if (
        not isinstance(value.get("case_id"), str)
        or not value["case_id"]
        or not isinstance(value.get("artifact_directory"), str)
        or not value["artifact_directory"]
    ):
        raise ValueError("producer stdout identity fields are invalid")
    if value.get("reference") is not None:
        raise ValueError("producer stdout reference must be null for S1")
    limitations = value.get("capability_limitations")
    if not isinstance(limitations, list) or any(not isinstance(item, str) for item in limitations):
        raise ValueError("producer stdout capability_limitations must be a list of strings")
    return value


def _complete_bundle_shape(path: Path) -> bool:
    expected = {
        "input.json",
        "environment.json",
        "mesh.msh",
        "fields.npz",
        "result.json",
        "solver.log",
        "manifest.json",
    }
    if not path.is_dir() or path.is_symlink():
        return False
    entries = list(path.iterdir())
    return {entry.name for entry in entries} == expected and all(
        entry.is_file() and not entry.is_symlink() for entry in entries
    )


def _artifact_contract_reason(error: Exception) -> str:
    message = str(error).lower()
    if "file set" in message or "seven regular" in message or "unlisted" in message:
        return "artifact-file-set-contract"
    if "fingerprint" in message:
        return "artifact-fingerprint-contract"
    if "environment" in message:
        return "artifact-environment-contract"
    if "input" in message or "planned" in message:
        return "artifact-input-contract"
    if "mode" in message and ("index" in message or "eight" in message or "count" in message):
        return "artifact-mode-index-contract"
    if "axis" in message or "x_um" in message or "y_um" in message:
        return "measurement-field-axis-contract"
    if "field" in message or "npz" in message or "array" in message:
        return "artifact-field-array-contract"
    return "artifact-manifest-contract"


def _measurement_reason(bundle: object, poynting: Mapping[int, object]) -> str | None:
    for record in poynting.values():
        if isinstance(record, Mapping) and record.get("gates_applied") is True and record.get("passed") is False:
            return "bundle-measurement-invalid"
    modes = list(getattr(bundle, "modes"))
    conclusion = [mode for mode in modes if bool(mode.bound)]
    if not conclusion:
        conclusion = [max(modes, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index))]
    if any(abs(mode.n_eff.imag) > 1e-8 for mode in conclusion):
        return "imaginary-neff-quality"
    if any(mode.eigenpair_residual > 1e-8 for mode in conclusion):
        return "eigen-residual-quality"
    if any(abs(mode.power_error) > 1e-6 for mode in conclusion):
        return "power-normalization-quality"
    return None


def _encode_anchor_audit_reason(status: str, reference: Mapping[str, object]) -> str:
    if status not in {"passed", "invalid"}:
        raise ValueError("anchor audit status is invalid")
    frozen = _require_exact_keys(reference, FILE_REF_KEYS, "anchor audit FileRef")
    return (
        f"anchor-seed-contract-{status}{ANCHOR_AUDIT_MARKER}"
        + canonical_json_bytes(dict(frozen)).decode("utf-8")
    )


def _validate_anchor_audit_reason(
    campaign_root: Path,
    attempt_id: str,
    reason_code: str,
) -> tuple[str, dict[str, object]]:
    if reason_code.count(ANCHOR_AUDIT_MARKER) != 1:
        raise ValueError("anchor audit reason does not contain one complete FileRef")
    prefix, encoded = reason_code.split(ANCHOR_AUDIT_MARKER, 1)
    audit_token = prefix.rsplit(":", 1)[-1]
    if audit_token == "anchor-seed-contract-passed":
        status = "passed"
    elif audit_token == "anchor-seed-contract-invalid":
        status = "invalid"
    else:
        raise ValueError("anchor audit reason has an invalid status token")

    def reject_constant(value: str) -> object:
        raise ValueError(f"anchor audit FileRef contains non-finite JSON constant {value}")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"anchor audit FileRef contains duplicate key {key!r}")
            result[key] = value
        return result

    try:
        reference = json.loads(
            encoded,
            parse_constant=reject_constant,
            object_pairs_hook=reject_duplicates,
        )
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("anchor audit reason does not encode valid JSON") from error
    frozen = _require_exact_keys(reference, FILE_REF_KEYS, "anchor audit FileRef")
    if encoded != canonical_json_bytes(dict(frozen)).decode("utf-8"):
        raise ValueError("anchor audit FileRef encoding is not canonical")
    try:
        path = validate_file_ref(campaign_root, frozen)
    except (FileNotFoundError, ValueError) as error:
        raise ValueError("anchor audit FileRef is missing or invalid") from error
    expected_path = _attempt_root(campaign_root, attempt_id) / "anchor-seed-audit.json"
    if path != expected_path:
        raise ValueError("anchor audit FileRef does not use the fixed attempt path")
    audit = _strict_json_object(path, "anchor audit evidence")
    _require_exact_keys(audit, ANCHOR_AUDIT_KEYS, "anchor audit evidence")
    modes = audit["modes"]
    expected_passed = status == "passed"
    if (
        audit["schema_version"] != 1
        or audit["kind"] != "progressive-s1-anchor-seed-contract"
        or audit["case_id"] != "s1-rectangle-anchor"
        or audit["phi_rad"] != 0.731
        or not isinstance(modes, list)
        or len(modes) != 8
        or audit["passed"] is not expected_passed
        or audit["status"] != ("accepted" if expected_passed else "measurement-invalid")
    ):
        raise ValueError("anchor audit evidence does not match its finish binding")
    return status, dict(frozen)


def _anchor_audit_binding(
    campaign_root: Path,
    claim: Mapping[str, object],
    bundle: object,
) -> tuple[dict[str, object], str]:
    audit = audit_anchor_seed_contract(bundle, phi=0.731)
    path = _attempt_root(campaign_root, str(claim["attempt_id"])) / "anchor-seed-audit.json"
    _write_bound_json(path, audit)
    reference = file_ref(campaign_root, path)
    binding = _encode_anchor_audit_reason(
        "passed" if audit.get("passed") is True else "invalid", reference
    )
    return audit, binding


def _evaluate_staging(
    campaign_root: Path,
    claim: Mapping[str, object],
    producer_root: Path,
    *,
    exit_code: int | None,
    stdout: str,
    recovering: bool,
) -> dict[str, object]:
    planned_id = str(claim["planned_id"])
    spec = _entry_spec({"planned_id": planned_id})
    fingerprint = str(claim["case_fingerprint"])
    staging_bundle = producer_root / fingerprint
    final_bundle = campaign_root / "bundles" / fingerprint
    if staging_bundle.exists() and final_bundle.exists():
        raise ValueError("both staging and published bundle exist for one fingerprint")
    candidate = final_bundle if final_bundle.exists() else staging_bundle
    complete = _complete_bundle_shape(candidate)
    quarantine_root = candidate if candidate.is_dir() else producer_root
    quarantine = _directory_ref(campaign_root, quarantine_root) if quarantine_root.is_dir() else None
    protocol: dict[str, object] | None = None
    protocol_error: Exception | None = None
    if not recovering:
        try:
            protocol = _parse_producer_stdout(stdout)
        except ValueError as error:
            protocol_error = error
    if not complete:
        return {
            "outcome": "interrupted" if recovering else "failed",
            "process_started": None if recovering else True,
            "producer_status": None,
            "bundle_status": "failed",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": "producer-bundle-incomplete",
        }
    try:
        producer_environment = _producer_environment_from_claim_preflight(campaign_root, claim)
        evidence = validate_bundle(candidate, spec, producer_environment)
        result_record = _load_json(candidate / "result.json")
        if not isinstance(result_record, dict):
            raise ValueError("validated result is not an object")
        result_limitations = result_record.get("capability_limitations")
    except Exception as error:
        return {
            "outcome": "interrupted" if recovering else "failed",
            "process_started": True,
            "producer_status": None,
            "bundle_status": "measurement-invalid",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": _artifact_contract_reason(error),
        }
    try:
        poynting = sampled_poynting_evidence(evidence)
    except Exception:
        return {
            "outcome": "interrupted" if recovering else "failed",
            "process_started": True,
            "producer_status": evidence.producer_status,
            "bundle_status": "measurement-invalid",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": "measurement-poynting-definition-contract",
        }
    audit_binding: str | None = None
    if planned_id == "s1-rectangle-anchor--m1-coarse":
        try:
            audit, audit_binding = _anchor_audit_binding(campaign_root, claim, evidence)
        except Exception:
            return {
                "outcome": "interrupted" if recovering else "failed",
                "process_started": True,
                "producer_status": evidence.producer_status,
                "bundle_status": "measurement-invalid",
                "published_bundle": None,
                "quarantine_path": quarantine,
                "reason_code": "measurement-overlap-definition-contract",
            }
        if audit.get("passed") is not True:
            return {
                "outcome": "interrupted" if recovering else "failed",
                "process_started": True,
                "producer_status": evidence.producer_status,
                "bundle_status": "measurement-invalid",
                "published_bundle": None,
                "quarantine_path": quarantine,
                "reason_code": audit_binding,
            }
    reason = _measurement_reason(evidence, poynting)
    if reason is not None:
        return {
            "outcome": "interrupted" if recovering else "failed",
            "process_started": True,
            "producer_status": evidence.producer_status,
            "bundle_status": "measurement-invalid",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": reason if audit_binding is None else f"{reason}:{audit_binding}",
        }
    if protocol_error is not None:
        reason = "producer-output-invalid"
        return {
            "outcome": "failed",
            "process_started": True,
            "producer_status": evidence.producer_status,
            "bundle_status": "measurement-invalid",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": reason if audit_binding is None else f"{reason}:{audit_binding}",
        }
    if protocol is not None:
        expected_artifact = str(staging_bundle)
        if (
            protocol["case_id"] != evidence.case_id
            or protocol["status"] != evidence.producer_status
            or protocol["artifact_directory"] != expected_artifact
            or protocol["reference"] != evidence.input_record["reference"]
            or protocol["capability_limitations"] != result_limitations
            or (exit_code == 0) != (evidence.producer_status == "accepted")
            or exit_code not in {0, 1}
        ):
            reason = "producer-output-invalid"
            return {
                "outcome": "failed",
                "process_started": True,
                "producer_status": evidence.producer_status,
                "bundle_status": "measurement-invalid",
                "published_bundle": None,
                "quarantine_path": quarantine,
                "reason_code": reason if audit_binding is None else f"{reason}:{audit_binding}",
            }
    if claim.get("phase") == "anchor" and evidence.producer_status != "accepted":
        reason = "producer-rejected"
        return {
            "outcome": "failed",
            "process_started": True,
            "producer_status": evidence.producer_status,
            "bundle_status": "accepted",
            "published_bundle": None,
            "quarantine_path": quarantine,
            "reason_code": reason if audit_binding is None else f"{reason}:{audit_binding}",
        }
    if candidate == staging_bundle:
        final_bundle.parent.mkdir(parents=True, exist_ok=True)
        if final_bundle.exists() or final_bundle.is_symlink():
            raise FileExistsError("completed fingerprint is already published")
        _rename_directory_noreplace(staging_bundle, final_bundle)
        _fsync_directory(final_bundle.parent)
    published = {
        "directory": _directory_ref(campaign_root, final_bundle),
        "manifest": file_ref(campaign_root, final_bundle / "manifest.json"),
    }
    return {
        "outcome": "recovered-complete" if recovering else "completed",
        "process_started": True,
        "producer_status": evidence.producer_status,
        "bundle_status": "accepted",
        "published_bundle": published,
        "quarantine_path": None,
        "reason_code": audit_binding,
    }


def _finish_payload(
    campaign_root: Path,
    claim: Mapping[str, object],
    spawn: Mapping[str, object] | None,
    *,
    started_at: float,
    outcome: str,
    process_started: bool | None,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    producer_status: str | None,
    bundle_status: str | None,
    published_bundle: Mapping[str, object] | None,
    quarantine_path: Mapping[str, object] | None,
    reason_code: str | None,
) -> dict[str, object]:
    if bundle_status is not None and bundle_status not in BUNDLE_STATUSES:
        raise ValueError("finish bundle status is outside the closed seven-value schema")
    if published_bundle is not None and quarantine_path is not None:
        raise ValueError("finish cannot publish and quarantine the same bundle")
    attempt_id = str(claim["attempt_id"])
    return {
        "schema_version": 1,
        "kind": "finish",
        "campaign_id": claim["campaign_id"],
        "ordinal": claim["ordinal"],
        "attempt_id": attempt_id,
        "claim_event_id": claim["event_id"],
        "claim_event_ref": _event_ref(campaign_root, claim),
        "spawn_event_ref": None if spawn is None else _event_ref(campaign_root, spawn),
        "finished_at_utc": _utc_now(),
        "duration_s": max(0.0, float(time.monotonic() - started_at)),
        "outcome": outcome,
        "process_started": process_started,
        "exit_code": exit_code,
        "stdout": _attempt_output_ref(campaign_root, attempt_id, "stdout.txt", stdout),
        "stderr": _attempt_output_ref(campaign_root, attempt_id, "stderr.txt", stderr),
        "producer_status": producer_status,
        "bundle_status": bundle_status,
        "published_bundle": None if published_bundle is None else dict(published_bundle),
        "quarantine_path": None if quarantine_path is None else dict(quarantine_path),
        "reason_code": reason_code,
    }


@contextmanager
def _forward_child_signals(process: object):
    previous: dict[int, object] = {}
    forwarded: list[int] = []

    def forward(signum: int, _: object) -> None:
        forwarded.append(signum)
        try:
            os.killpg(int(getattr(process, "pid")), signum)
        except ProcessLookupError:
            pass

    if signal.getsignal(signal.SIGINT) is not None:
        for signum in (signal.SIGINT, signal.SIGTERM):
            try:
                previous[signum] = signal.getsignal(signum)
                signal.signal(signum, forward)
            except ValueError:
                previous.clear()
                break
    try:
        yield forwarded
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def _reserve_claim(
    campaign_root: Path,
    manifest: Mapping[str, object],
    authorization: Mapping[str, object],
    authorization_path: Path,
    phase: str,
    entry: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
    phase_parents: Mapping[str, object],
    retry_parent: Mapping[str, object] | None = None,
) -> tuple[dict[str, object], Path]:
    ordinal = len(ledger) + 1
    attempt_number = 1 if retry_parent is None else 2
    planned_id = str(entry["planned_id"])
    attempt_id = f"s1t-{ordinal:04d}-{attempt_number:02d}-{planned_id}"
    producer_root = _attempt_root(campaign_root, attempt_id) / "producer"
    input_path = validate_file_ref(campaign_root, entry["input"])
    command = ["bin/notes7-modes", "solve", str(input_path), "--output", str(producer_root)]
    tail = None if not ledger else _event_ref(campaign_root, ledger[-1]["finish"])
    payload = {
        "schema_version": 1,
        "kind": "claim",
        "campaign_id": manifest["campaign_id"],
        "ordinal": ordinal,
        "ledger_tail": tail,
        "attempt_id": attempt_id,
        "planned_id": planned_id,
        "attempt_number": attempt_number,
        "retry_parent": None if retry_parent is None else dict(retry_parent),
        "phase": phase,
        "authorization_id": authorization["authorization_id"],
        "authorization_sha256": _sha256(Path(authorization_path).resolve(strict=True).read_bytes()),
        "phase_parent_refs": deepcopy(dict(phase_parents)),
        "input_sha256": entry["input"]["sha256"],
        "case_fingerprint": entry["case_fingerprint"],
        "command": command,
        "solver_source_sha256": manifest["campaign_seed"]["solver_source_sha256"],
        "campaign_code_commit": manifest["campaign_seed"]["campaign_code_commit"],
        "claimed_at_utc": _utc_now(),
    }
    claim_path = _append_event(campaign_root, payload)
    return _strict_json_object(claim_path, "claim event"), producer_root


def _execute_claim(
    campaign_root: Path,
    claim: Mapping[str, object],
    producer_root: Path,
    lock_fd: int,
) -> Path:
    started_at = time.monotonic()
    _attempt_root(campaign_root, str(claim["attempt_id"])).mkdir(parents=True, exist_ok=True)
    popen = _POPEN or subprocess.Popen
    try:
        process = popen(
            list(claim["command"]),
            cwd=PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            pass_fds=(lock_fd,),
            start_new_session=True,
        )
    except Exception as error:
        finish = _finish_payload(
            campaign_root,
            claim,
            None,
            started_at=started_at,
            outcome="failed",
            process_started=False,
            exit_code=None,
            stdout="",
            stderr=f"{type(error).__name__}: {error}",
            producer_status=None,
            bundle_status="failed",
            published_bundle=None,
            quarantine_path=None,
            reason_code="spawn-failed",
        )
        return _append_event(campaign_root, finish)
    spawn_path = _append_event(
        campaign_root,
        {
            "schema_version": 1,
            "kind": "spawn",
            "campaign_id": claim["campaign_id"],
            "ordinal": claim["ordinal"],
            "attempt_id": claim["attempt_id"],
            "claim_event_id": claim["event_id"],
            "claim_event_ref": _event_ref(campaign_root, claim),
            "pid": int(getattr(process, "pid")),
            "spawned_at_utc": _utc_now(),
        },
    )
    spawn = _strict_json_object(spawn_path, "spawn event")
    with _forward_child_signals(process) as forwarded_signals:
        stdout, stderr = getattr(process, "communicate")()
    exit_code = int(getattr(process, "returncode"))
    evaluated = _evaluate_staging(
        campaign_root,
        claim,
        producer_root,
        exit_code=exit_code,
        stdout=str(stdout),
        recovering=False,
    )
    if forwarded_signals and evaluated["outcome"] != "completed":
        evaluated["outcome"] = "interrupted"
        evaluated["reason_code"] = f"forwarded-signal-{forwarded_signals[0]}"
    finish = _finish_payload(
        campaign_root,
        claim,
        spawn,
        started_at=started_at,
        outcome=str(evaluated["outcome"]),
        process_started=evaluated["process_started"],
        exit_code=exit_code,
        stdout=str(stdout),
        stderr=str(stderr),
        producer_status=evaluated["producer_status"],
        bundle_status=evaluated["bundle_status"],
        published_bundle=evaluated["published_bundle"],
        quarantine_path=evaluated["quarantine_path"],
        reason_code=evaluated["reason_code"],
    )
    return _append_event(campaign_root, finish)


def authorize_campaign(
    campaign_root: Path,
    preflight_root: Path,
    stage: str,
    message_file: Path,
    max_new_claims: int,
    anchor_analysis_root: Path | None = None,
) -> Path:
    """Publish the exact one-shot anchor or main execution authorization."""
    root = Path(campaign_root).resolve(strict=True)
    with _exclusive_lock(root / "ledger/run.lock"):
        _require_nonterminal(root)
        _require_not_terminated(root)
        manifest, preflight, _ = _validate_preflight(root, preflight_root)
        _require_live_campaign_runtime(manifest)
        ledger = _validated_ledger(root)
        _ensure_finished(ledger)
        claims = len(ledger)
        if stage == "anchor":
            if max_new_claims != 4:
                raise ValueError("anchor max_new_claims must equal 4")
            if anchor_analysis_root is not None:
                raise ValueError("anchor authorization forbids an anchor analysis parent")
            if claims != 0:
                raise ValueError("anchor authorization requires claim_count_before=0")
            anchor_manifest_ref = None
            anchor_decision_ref = None
            allowed_actions = ["run-next:anchor"]
            ceiling = 4
        elif stage == "main":
            if max_new_claims != 30:
                raise ValueError("main max_new_claims must equal 30")
            if anchor_analysis_root is None:
                raise ValueError("main authorization requires an anchor analysis root")
            if claims != 4:
                raise ValueError("main authorization requires claim_count_before=4")
            if any(
                slot["claim"].get("phase") != "anchor"
                or "finish" not in slot
                or slot["finish"].get("outcome") not in {"completed", "recovered-complete"}
                or slot["finish"].get("producer_status") != "accepted"
                or slot["finish"].get("bundle_status") != "accepted"
                or slot["finish"].get("published_bundle") is None
                for slot in ledger
            ):
                raise ValueError("main authorization requires four accepted published anchor bundles")
            anchor_manifest_ref, anchor_decision_ref = _validate_anchor_analysis(
                root, anchor_analysis_root, ledger
            )
            allowed_actions = [
                "run-next:main",
                "run-next:adaptive",
                "retry:main",
                "retry:adaptive",
            ]
            ceiling = 34
        else:
            raise ValueError("authorization stage must be anchor or main")
        message, message_sha256 = _read_message_file(message_file, "authorization message")
        target = _fixed_authorization_path(root, stage)
        created = _utc_now()
        payload = {
            "schema_version": 1,
            "kind": "progressive-s1-authorization",
            "campaign_id": manifest["campaign_id"],
            "campaign_root": str(root),
            "stage": stage,
            "allowed_actions": allowed_actions,
            "preflight_id": preflight["preflight_id"],
            "preflight_report": file_ref(root, Path(preflight_root).resolve(strict=True) / "preflight-report.json"),
            "anchor_analysis_manifest": anchor_manifest_ref,
            "anchor_decision": anchor_decision_ref,
            "claim_count_before": claims,
            "max_new_claims": max_new_claims,
            "campaign_claim_ceiling": ceiling,
            "authorization_message_utf8": message,
            "authorization_message_sha256": message_sha256,
            "authorized_at_utc": created,
        }
        record = {**payload, "authorization_id": f"s1auth-{_sha256(canonical_json_bytes(payload))}"}
        _publish_new_file(target, canonical_json_bytes(record))
    return target


def terminate_campaign(campaign_root: Path, preflight_root: Path, message_file: Path) -> Path:
    """Freeze an explicit user stop message without manufacturing a final decision."""
    root = Path(campaign_root).resolve(strict=True)
    with _exclusive_lock(root / "ledger/run.lock"):
        _require_nonterminal(root)
        manifest, _, _ = _validate_preflight(root, preflight_root)
        _require_live_campaign_runtime(manifest)
        ledger = _validated_ledger(root)
        _ensure_finished(ledger)
        message, message_sha256 = _read_message_file(message_file, "termination message")
        target = _termination_path(root)
        claims = len(ledger)
        tail = None if not ledger else _event_ref(root, ledger[-1]["finish"])
        if any(slot["claim"].get("phase") == "adaptive" for slot in ledger):
            phase = "adaptive"
        elif any(slot["claim"].get("phase") == "main" for slot in ledger):
            phase = "main"
        else:
            phase = "anchor"
        created = _utc_now()
        payload = {
            "schema_version": 1,
            "kind": "progressive-s1-termination-request",
            "campaign_id": manifest["campaign_id"],
            "preflight_report": file_ref(root, Path(preflight_root).resolve(strict=True) / "preflight-report.json"),
            "ledger_tail": tail,
            "phase_at_request": phase,
            "claims_at_request": claims,
            "termination_message_utf8": message,
            "termination_message_sha256": message_sha256,
            "requested_at_utc": created,
        }
        record = {**payload, "termination_id": f"s1term-{_sha256(canonical_json_bytes(payload))}"}
        _publish_new_file(target, canonical_json_bytes(record))
    return target


def _validate_authorization(
    campaign_root: Path,
    authorization_path: Path,
    phase: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    expected_stage = "anchor" if phase == "anchor" else "main"
    fixed = _fixed_authorization_path(campaign_root, expected_stage)
    try:
        candidate = Path(authorization_path).resolve(strict=True)
    except FileNotFoundError as error:
        raise FileNotFoundError(f"authorization is missing: {authorization_path}") from error
    if candidate != fixed.resolve(strict=True):
        raise ValueError("authorization path is not the fixed stage authority")
    record = _strict_json_object(candidate, "authorization")
    _require_exact_keys(record, AUTHORIZATION_KEYS, "authorization")
    _require_content_id(record, "authorization_id", "s1auth-", "authorization")
    _validate_canonical_utc(record["authorized_at_utc"], "authorization")
    manifest, preflight, _ = _validate_preflight(campaign_root)
    expected_actions = (
        ["run-next:anchor"]
        if expected_stage == "anchor"
        else ["run-next:main", "run-next:adaptive", "retry:main", "retry:adaptive"]
    )
    expected_limits = (0, 4, 4) if expected_stage == "anchor" else (4, 30, 34)
    limit_values = (
        record["claim_count_before"],
        record["max_new_claims"],
        record["campaign_claim_ceiling"],
    )
    if (
        record["schema_version"] != 1
        or record["kind"] != "progressive-s1-authorization"
        or record["campaign_id"] != manifest["campaign_id"]
        or record["campaign_root"] != str(campaign_root)
        or record["stage"] != expected_stage
        or record["allowed_actions"] != expected_actions
        or record["preflight_id"] != preflight["preflight_id"]
        or record["preflight_report"] != file_ref(campaign_root, campaign_root / "preflight/authoritative/preflight-report.json")
        or any(type(value) is not int for value in limit_values)
        or limit_values != expected_limits
        or not isinstance(record["authorization_message_utf8"], str)
        or not isinstance(record["authorization_message_sha256"], str)
        or len(record["authorization_message_sha256"]) != 64
        or not isinstance(record["authorized_at_utc"], str)
        or not record["authorized_at_utc"]
    ):
        raise ValueError("authorization does not match its fixed campaign/stage contract")
    if expected_stage == "anchor":
        if record["anchor_analysis_manifest"] is not None or record["anchor_decision"] is not None:
            raise ValueError("anchor authorization contains forbidden analysis parents")
    else:
        if record["anchor_analysis_manifest"] is None or record["anchor_decision"] is None:
            raise ValueError("main authorization lacks its anchor parents")
        validate_file_ref(campaign_root, record["anchor_analysis_manifest"])
        validate_file_ref(campaign_root, record["anchor_decision"])
    if _sha256(str(record["authorization_message_utf8"]).encode("utf-8")) != record["authorization_message_sha256"]:
        raise ValueError("authorization message digest mismatch")
    return record, manifest, preflight


def run_next(
    campaign_root: Path,
    phase: str,
    authorization_path: Path,
    anchor_analysis_root: Path | None = None,
    case_analysis_roots: Sequence[Path] = (),
    selection_path: Path | None = None,
) -> Path:
    """Reserve and execute the next planned attempt for one explicitly authorized phase."""
    root = Path(campaign_root).resolve(strict=True)
    if phase not in {"anchor", "main", "adaptive"}:
        raise ValueError("phase must be anchor, main, or adaptive")
    with _exclusive_lock(root / "ledger/run.lock") as lock_fd:
        _require_nonterminal(root)
        _require_not_terminated(root)
        authorization, manifest, _ = _validate_authorization(root, authorization_path, phase)
        _require_live_campaign_runtime(manifest)
        ledger = _validated_ledger(root)
        _ensure_finished(ledger)
        plan = _invocation_plan(root, manifest)
        if phase == "anchor":
            if anchor_analysis_root is not None or case_analysis_roots or selection_path is not None:
                raise ValueError("anchor phase forbids analysis/selection parents")
            if _anchor_has_terminal_failure(ledger):
                raise ValueError("anchor has an immutable early terminal reason")
            entry = _first_unclaimed_entry(plan, ledger, phase)
            phase_parents = _anchor_phase_parents(root, authorization_path, authorization)
        elif phase == "main":
            if selection_path is not None:
                raise ValueError("main phase forbids an adaptive selection")
            anchor_slots = [slot for slot in ledger if slot["claim"].get("phase") == "anchor"]
            if (
                len(anchor_slots) != 4
                or any("finish" not in slot for slot in anchor_slots)
                or any(slot["finish"].get("bundle_status") != "accepted" for slot in anchor_slots)
            ):
                raise ValueError("main-before-anchor: four accepted anchor finishes are required")
            phase_parents = _main_phase_parents(
                root,
                authorization_path,
                authorization,
                anchor_analysis_root,
                case_analysis_roots,
                ledger,
                plan,
            )
            entry = _first_unclaimed_entry(plan, ledger, phase)
        else:
            phase_parents, selected = _adaptive_phase_parents(
                root,
                authorization_path,
                authorization,
                anchor_analysis_root,
                case_analysis_roots,
                selection_path,
                ledger,
                plan,
            )
            entry = _first_unclaimed_entry(plan, ledger, phase, selected)
        if len(ledger) >= HARD_LIMIT:
            raise ValueError("campaign hard claim cap is exhausted")
        authorized_claims = len(ledger) - int(authorization["claim_count_before"])
        if authorized_claims >= int(authorization["max_new_claims"]):
            raise ValueError("authorization claim limit is exhausted")
        if len(ledger) >= int(authorization["campaign_claim_ceiling"]):
            raise ValueError("authorization campaign claim ceiling is exhausted")
        if (root / "bundles" / str(entry["case_fingerprint"])).exists():
            raise ValueError("completed fingerprint is already published")
        claim, producer_root = _reserve_claim(
            root,
            manifest,
            authorization,
            authorization_path,
            phase,
            entry,
            ledger,
            phase_parents,
        )
        return _execute_claim(root, claim, producer_root, lock_fd)


def recover_attempt(campaign_root: Path, attempt_id: str) -> Path:
    """Close exactly one unfinished claim from immutable staging evidence without rerunning it."""
    root = Path(campaign_root).resolve(strict=True)
    with _exclusive_lock(root / "ledger/run.lock"):
        _require_nonterminal(root)
        manifest = _validated_manifest(root)
        _require_live_campaign_runtime(manifest)
        ledger = _validated_ledger(root)
        if not ledger or "finish" in ledger[-1]:
            raise ValueError("recover requires the sole unfinished claim")
        claim = ledger[-1]["claim"]
        if claim["attempt_id"] != attempt_id:
            raise ValueError("recover attempt_id is not the unfinished claim")
        spawn = ledger[-1].get("spawn")
        producer_root = _attempt_root(root, attempt_id) / "producer"
        started_at = time.monotonic()
        stdout_path = _attempt_root(root, attempt_id) / "stdout.txt"
        stderr_path = _attempt_root(root, attempt_id) / "stderr.txt"
        stdout = stdout_path.read_text(encoding="utf-8") if stdout_path.is_file() else ""
        stderr = stderr_path.read_text(encoding="utf-8") if stderr_path.is_file() else ""
        evaluated = _evaluate_staging(
            root,
            claim,
            producer_root,
            exit_code=None,
            stdout=stdout,
            recovering=True,
        )
        finish = _finish_payload(
            root,
            claim,
            spawn,
            started_at=started_at,
            outcome=str(evaluated["outcome"]),
            process_started=(
                True
                if evaluated["published_bundle"] is not None
                else (True if spawn is not None else None)
            ),
            exit_code=None,
            stdout=stdout,
            stderr=stderr,
            producer_status=evaluated["producer_status"],
            bundle_status=evaluated["bundle_status"],
            published_bundle=evaluated["published_bundle"],
            quarantine_path=evaluated["quarantine_path"],
            reason_code=evaluated["reason_code"],
        )
        return _append_event(root, finish)


def _retry_eligible(finish: Mapping[str, object]) -> bool:
    reason = finish.get("reason_code")
    return bool(
        finish.get("bundle_status") == "failed"
        and finish.get("published_bundle") is None
        and isinstance(reason, str)
        and (
            reason == "spawn-failed"
            or "bundle-incomplete" in reason
            or reason == "producer-process-failed"
        )
    )


def _first_attempt_slots(
    ledger: Sequence[Mapping[str, object]], phase: str
) -> dict[str, Mapping[str, object]]:
    return {
        str(slot["claim"]["planned_id"]): slot
        for slot in ledger
        if slot["claim"].get("phase") == phase and slot["claim"].get("attempt_number") == 1
    }


def _eligible_retry_ids(
    plan: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
    phase: str,
    selected: Sequence[Mapping[str, object]] = (),
) -> list[str]:
    first = _first_attempt_slots(ledger, phase)
    retried = {
        str(slot["claim"]["planned_id"])
        for slot in ledger
        if slot["claim"].get("attempt_number") == 2
    }
    if phase == "main":
        order = [
            str(entry["planned_id"])
            for entry in plan["mandatory"]
            if isinstance(entry, Mapping) and entry.get("phase") == "main"
        ]
    else:
        order = [str(record["planned_id"]) for record in selected]
    return [
        planned_id
        for planned_id in order
        if planned_id in first
        and "finish" in first[planned_id]
        and planned_id not in retried
        and _retry_eligible(first[planned_id]["finish"])
    ]


def retry_attempt(
    campaign_root: Path,
    planned_id: str,
    authorization_path: Path,
    anchor_analysis_root: Path | None = None,
    case_analysis_roots: Sequence[Path] = (),
    selection_path: Path | None = None,
) -> Path:
    """Execute only the deterministic first eligible bounded retry."""
    root = Path(campaign_root).resolve(strict=True)
    with _exclusive_lock(root / "ledger/run.lock") as lock_fd:
        _require_nonterminal(root)
        _require_not_terminated(root)
        manifest = _validated_manifest(root)
        _require_live_campaign_runtime(manifest)
        plan = _invocation_plan(root, manifest)
        entries = {
            str(entry["planned_id"]): dict(entry)
            for collection in (plan["mandatory"], plan["adaptive_templates"])
            for entry in collection
            if isinstance(entry, Mapping)
        }
        entry = entries.get(str(planned_id))
        if entry is None:
            raise ValueError("retry planned ID is not preregistered")
        phase = str(entry["phase"])
        if phase == "anchor":
            raise ValueError("anchor retry is forbidden")
        authorization, authorized_manifest, _ = _validate_authorization(
            root, authorization_path, phase
        )
        if authorized_manifest != manifest:
            raise ValueError("authorization manifest changed during retry validation")
        ledger = _validated_ledger(root)
        _ensure_finished(ledger)
        events = [event for slot in ledger for event in slot.values()]
        selected: list[Mapping[str, object]] = []
        if phase == "main":
            if selection_path is not None:
                raise ValueError("main retry forbids adaptive selection")
            phase_parents = _main_phase_parents(
                root,
                authorization_path,
                authorization,
                anchor_analysis_root,
                case_analysis_roots,
                ledger,
                plan,
            )
            expected_ids = [
                str(item["planned_id"])
                for item in plan["mandatory"]
                if isinstance(item, Mapping) and item.get("phase") == "main"
            ]
        else:
            phase_parents, selected = _adaptive_phase_parents(
                root,
                authorization_path,
                authorization,
                anchor_analysis_root,
                case_analysis_roots,
                selection_path,
                ledger,
                plan,
            )
            expected_ids = [str(item["planned_id"]) for item in selected]
        if len(ledger) >= HARD_LIMIT or len(ledger) >= int(authorization["campaign_claim_ceiling"]):
            raise ValueError("campaign hard/authorization claim cap is exhausted")
        if len(ledger) - int(authorization["claim_count_before"]) >= int(
            authorization["max_new_claims"]
        ):
            raise ValueError("authorization claim limit is exhausted")
        if count_retry_claims(events) >= RETRY_LIMIT:
            raise ValueError("campaign retry cap is exhausted")
        first = _first_attempt_slots(ledger, phase)
        if set(first) != set(expected_ids) or any("finish" not in first[item] for item in expected_ids):
            raise ValueError(f"{phase} retry requires every selected first-pass terminal event")
        eligible = _eligible_retry_ids(plan, ledger, phase, selected)
        if not eligible:
            raise ValueError(f"no eligible {phase} retry remains")
        if str(planned_id) != eligible[0]:
            raise ValueError(f"retry planned ID is not the first eligible {phase} failure")
        prior = first[str(planned_id)]
        retry_parent = {
            "attempt_id": prior["claim"]["attempt_id"],
            "claim_event": _event_ref(root, prior["claim"]),
            "finish_event": _event_ref(root, prior["finish"]),
        }
        _require_exact_keys(retry_parent, RETRY_PARENT_KEYS, "retry parent refs")
        if (root / "bundles" / str(entry["case_fingerprint"])).exists():
            raise ValueError("completed fingerprint is not retry eligible")
        claim, producer_root = _reserve_claim(
            root,
            manifest,
            authorization,
            authorization_path,
            phase,
            entry,
            ledger,
            phase_parents,
            retry_parent,
        )
        return _execute_claim(root, claim, producer_root, lock_fd)


def _execution_counts_from_ledger(
    ledger: Sequence[Mapping[str, object]],
) -> dict[str, int]:
    """Apply the sole canonical claim/start accounting semantics to a validated ledger."""
    events = [event for slot in ledger for event in slot.values()]
    confirmed = sum(
        1
        for slot in ledger
        if "spawn" in slot
        or (
            "finish" in slot
            and slot["finish"].get("process_started") is True
            and slot["finish"].get("published_bundle") is not None
        )
    )
    indeterminate = sum(
        1
        for slot in ledger
        if "spawn" not in slot
        and (
            "finish" not in slot or slot["finish"].get("process_started") is None
        )
    )
    return {
        "claims": count_claim_events(events),
        "confirmed_process_starts": confirmed,
        "indeterminate_process_starts": indeterminate,
        "retries": count_retry_claims(events),
    }


def execution_counts(campaign_root: Path) -> dict[str, int]:
    """Return conservative claim/start counts without guessing indeterminate processes."""
    root = Path(campaign_root).resolve(strict=True)
    with _exclusive_lock(root / "ledger/run.lock"):
        return _execution_counts_from_ledger(_validated_ledger(root))


def _validated_termination_request(
    campaign_root: Path,
    preflight_report: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
) -> tuple[dict[str, object] | None, dict[str, object] | None]:
    """Return the exact fixed termination record/ref, or the explicit absence pair."""
    path = _termination_path(campaign_root)
    if not path.exists():
        if path.is_symlink():
            raise ValueError("termination request is a dangling symlink")
        return None, None
    if path.is_symlink() or not path.is_file():
        raise ValueError("termination request is not a regular fixed file")
    record = _strict_json_object(path, "termination request")
    _require_exact_keys(record, TERMINATION_KEYS, "termination request")
    _require_content_id(record, "termination_id", "s1term-", "termination request")
    _validate_canonical_utc(record["requested_at_utc"], "termination request")
    _ensure_finished(ledger)
    expected_tail = None if not ledger else _event_ref(campaign_root, ledger[-1]["finish"])
    phase = "anchor"
    if any(slot["claim"].get("phase") == "main" for slot in ledger):
        phase = "main"
    if any(slot["claim"].get("phase") == "adaptive" for slot in ledger):
        phase = "adaptive"
    if (
        record["schema_version"] != 1
        or record["kind"] != "progressive-s1-termination-request"
        or record["campaign_id"] != _validated_manifest(campaign_root)["campaign_id"]
        or record["preflight_report"] != preflight_report
        or record["ledger_tail"] != expected_tail
        or type(record["claims_at_request"]) is not int
        or record["claims_at_request"] != len(ledger)
        or record["phase_at_request"] != phase
        or not isinstance(record["termination_message_utf8"], str)
        or not record["termination_message_utf8"]
        or _sha256(str(record["termination_message_utf8"]).encode("utf-8"))
        != record["termination_message_sha256"]
    ):
        raise ValueError("termination request does not bind the exact campaign/preflight/ledger state")
    if expected_tail is not None:
        validate_file_ref(campaign_root, record["ledger_tail"])
    return record, file_ref(campaign_root, path)


def _file_refs_in(value: object) -> list[dict[str, object]]:
    """Extract exact FileRef-shaped leaves without treating SourceRef as FileRef."""
    found: list[dict[str, object]] = []
    if isinstance(value, Mapping):
        if set(value) == FILE_REF_KEYS:
            found.append(dict(value))
        else:
            for nested in value.values():
                found.extend(_file_refs_in(nested))
    elif isinstance(value, (list, tuple)):
        for nested in value:
            found.extend(_file_refs_in(nested))
    return found


def _canonical_file_ref_inventory(
    campaign_root: Path,
    references: Iterable[Mapping[str, object]],
) -> list[dict[str, object]]:
    by_path: dict[str, dict[str, object]] = {}
    for reference in references:
        path = validate_file_ref(campaign_root, reference)
        exact = file_ref(campaign_root, path)
        if dict(reference) != exact:
            raise ValueError("analysis source FileRef is not exact")
        relative = str(exact["relative_path"])
        previous = by_path.get(relative)
        if previous is not None and previous != exact:
            raise ValueError("analysis sources bind two byte identities for one path")
        by_path[relative] = exact
    return [by_path[path] for path in sorted(by_path, key=lambda item: item.encode("utf-8"))]


def _analysis_source_refs(
    campaign_root: Path,
    preflight_root: Path,
    ledger: Sequence[Mapping[str, object]],
    *,
    parent_manifest: Mapping[str, object] | None,
    case_manifests: Sequence[Mapping[str, object]],
    termination_request: Mapping[str, object] | None,
    case_id: str | None = None,
    blocked_preflight: bool = False,
    selection: Mapping[str, object] | None = None,
) -> list[dict[str, object]]:
    references: list[Mapping[str, object]] = [
        file_ref(campaign_root, campaign_root / "campaign-manifest.json"),
        file_ref(campaign_root, preflight_root / "preflight-report.json"),
        file_ref(campaign_root, preflight_root / "preflight-authority.json"),
    ]
    if blocked_preflight:
        return _canonical_file_ref_inventory(campaign_root, references)
    for relative in (
        "case-matrix.json",
        "invocation-plan.json",
        "background-source-inventory.json",
    ):
        references.append(file_ref(campaign_root, campaign_root / relative))
    if parent_manifest is not None:
        references.append(parent_manifest)
    references.extend(case_manifests)
    if termination_request is not None:
        references.append(termination_request)
    if selection is not None:
        references.append(selection)
    for slot in ledger:
        if case_id is not None:
            plan = _invocation_plan(campaign_root, _validated_manifest(campaign_root))
            if _case_id_for_claim(plan, slot["claim"]) != case_id:
                continue
        for event in slot.values():
            references.append(_event_ref(campaign_root, event))
            references.extend(_file_refs_in(event))
    return _canonical_file_ref_inventory(campaign_root, references)


def _generic_anchor_parent(
    campaign_root: Path,
    analysis_root: Path,
    ledger: Sequence[Mapping[str, object]],
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    manifest, manifest_ref, decision, _, _ = _validated_anchor_evidence(
        campaign_root, analysis_root, ledger
    )
    return manifest, manifest_ref, decision


def _validated_case_root_set(
    campaign_root: Path,
    roots: Sequence[Path],
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    *,
    expected_termination_request: object = _CURRENT_TERMINATION,
) -> tuple[list[dict[str, object]], list[CommonFailureEvidence], list[str]]:
    validated: list[tuple[str, dict[str, object], list[CommonFailureEvidence]]] = []
    for root in roots:
        candidate = Path(root)
        manifest_path = candidate / "analysis-manifest.json"
        if manifest_path.is_file():
            raw = _strict_json_object(manifest_path, "case analysis parent")
            raw_seed = raw.get("analysis_seed")
            raw_scope = raw_seed.get("scope") if isinstance(raw_seed, Mapping) else None
            if isinstance(raw_scope, Mapping) and (
                raw_scope.get("kind") == "anchor"
                or raw_scope.get("case_id") == "s1-rectangle-anchor"
            ):
                raise ValueError("extra rectangle case analysis root is forbidden")
        validated.append(
            _validate_case_analysis(
                campaign_root,
                candidate,
                ledger,
                plan,
                expected_termination_request=expected_termination_request,
            )
        )
    case_ids = [item[0] for item in validated]
    required = _required_main_case_ids(ledger, plan)
    if case_ids != sorted(case_ids) or len(case_ids) != len(set(case_ids)):
        raise ValueError("case analysis roots must be unique and sorted by case ID")
    if case_ids != required:
        raise ValueError("case analysis roots are missing, extra, or stale")
    return (
        [item[1] for item in validated],
        [record for _, _, records in validated for record in records],
        case_ids,
    )


def _adaptive_selection_payload(
    campaign_root: Path,
    manifest: Mapping[str, object],
    plan: Mapping[str, object],
    selection_basis: Mapping[str, object],
    created: str,
    analysis_id: str,
    analysis_manifest_ref: Mapping[str, object],
) -> dict[str, object]:
    candidates = selection_basis.get("candidate_scores")
    selected_basis = selection_basis.get("selected")
    if not isinstance(candidates, list) or not isinstance(selected_basis, list):
        raise ValueError("adaptive selection basis is not the serialized Task 7 selector output")
    templates = {
        (str(entry["case_id"]), str(entry["adaptive_kind"])): entry
        for entry in plan["adaptive_templates"]
        if isinstance(entry, Mapping)
    }
    selected: list[dict[str, object]] = []
    for record in selected_basis:
        if not isinstance(record, Mapping):
            raise ValueError("adaptive selector returned a non-object selection")
        entry = templates[(str(record["case_id"]), str(record["kind"]))]
        if (
            record.get("planned_id") != entry["planned_id"]
            or record.get("level_id") != entry["level_id"]
            or record.get("input_sha256") != entry["input"]["sha256"]
            or record.get("case_fingerprint") != entry["case_fingerprint"]
        ):
            raise ValueError("Task 7 adaptive selection disagrees with the frozen plan")
        selected.append(
            {
                "rank": record["rank"],
                "case_id": entry["case_id"],
                "kind": entry["adaptive_kind"],
                "planned_id": entry["planned_id"],
                "level_id": entry["level_id"],
                "input_sha256": entry["input"]["sha256"],
                "case_fingerprint": entry["case_fingerprint"],
            }
        )
    payload = {
        "schema_version": 1,
        "kind": "progressive-s1-adaptive-selection",
        "campaign_id": manifest["campaign_id"],
        "created_at_utc": created,
        "source_analysis_id": analysis_id,
        "source_analysis_manifest": dict(analysis_manifest_ref),
        "candidate_scores": deepcopy(candidates),
        "selected": selected,
    }
    return {
        **payload,
        "selection_id": f"s1sel-{_sha256(canonical_json_bytes(payload))}",
    }


def _csv_cell(value: object) -> object:
    if value is None:
        return ""
    if type(value) is bool:
        return "true" if value else "false"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("CSV projection cannot encode a non-finite float")
        return repr(value)
    if isinstance(value, (dict, list, tuple)):
        return canonical_json_bytes(value).decode("utf-8")
    return value


def _csv_projection(columns: Sequence[str], rows: object) -> bytes:
    if not isinstance(rows, list):
        raise ValueError("CSV projection rows must be a list")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if not isinstance(row, Mapping) or set(row) != set(columns):
            raise ValueError("CSV projection row does not have its exact column set")
        writer.writerow({column: _csv_cell(row[column]) for column in columns})
    return stream.getvalue().encode("utf-8")


def render_csv_projections(evidence: Mapping[str, object]) -> dict[str, bytes]:
    """Render readable CSVs from authoritative full-precision qualification JSON."""
    row_keys = {
        "results-index.csv": "attempts",
        "mode-metrics.csv": "mode_metrics",
        "convergence-summary.csv": "convergence_rows",
        "sensitivity-summary.csv": "sensitivity_rows",
        "rejection-ledger.csv": "rejection_rows",
        "artifact-inventory.csv": "artifact_inventory_rows",
        "background-evidence.csv": "background_evidence",
    }
    projections: dict[str, bytes] = {}
    for filename, columns in REPORT_CSV_COLUMNS.items():
        rows = evidence.get(row_keys[filename], [])
        projections[filename] = _csv_projection(columns, rows)
    return projections


def _evidence_role(level_id: str) -> str:
    if level_id in {"m1-coarse", "m1-medium", "m1-fine", "m1-ultrafine"}:
        return "mesh"
    if level_id in {"d6-fine", "d8-fine"}:
        return "domain"
    if level_id == "o2-fine":
        return "order"
    return "screening"


def _attempt_rows(
    campaign_root: Path,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    case_records: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    entries = {
        str(entry["planned_id"]): entry
        for collection in (plan["mandatory"], plan["adaptive_templates"])
        for entry in collection
        if isinstance(entry, Mapping)
    }
    conclusions = {str(record["case_id"]): record for record in case_records}
    rows: list[dict[str, object]] = []
    for slot in ledger:
        claim = slot["claim"]
        entry = entries[str(claim["planned_id"])]
        case_id = str(entry["case_id"])
        finish = slot.get("finish")
        published = finish.get("published_bundle") if isinstance(finish, Mapping) else None
        manifest_ref = published.get("manifest") if isinstance(published, Mapping) else None
        directory = published.get("directory") if isinstance(published, Mapping) else None
        retry_parent = claim.get("retry_parent")
        rows.append(
            {
                "ordinal": claim["ordinal"],
                "attempt_id": claim["attempt_id"],
                "planned_id": claim["planned_id"],
                "retry_parent": (
                    retry_parent.get("attempt_id") if isinstance(retry_parent, Mapping) else None
                ),
                "case_id": case_id,
                "level_id": entry["level_id"],
                "evidence_role": _evidence_role(str(entry["level_id"])),
                "evidence_level": conclusions[case_id]["evidence_level"],
                "input_sha256": claim["input_sha256"],
                "case_fingerprint": claim["case_fingerprint"],
                "raw_manifest_sha256": (
                    manifest_ref.get("sha256") if isinstance(manifest_ref, Mapping) else None
                ),
                "producer_status": finish.get("producer_status") if isinstance(finish, Mapping) else None,
                "attempt_state": (
                    finish.get("outcome")
                    if isinstance(finish, Mapping)
                    else "spawned"
                    if "spawn" in slot
                    else "reserved"
                ),
                "bundle_status": finish.get("bundle_status") if isinstance(finish, Mapping) else None,
                "case_conclusion": conclusions[case_id]["conclusion"],
                "exit_code": finish.get("exit_code") if isinstance(finish, Mapping) else None,
                "duration_s": finish.get("duration_s") if isinstance(finish, Mapping) else None,
                "bundle_path": (
                    directory.get("relative_path") if isinstance(directory, Mapping) else None
                ),
            }
        )
    return rows


def _mode_metric_rows(
    campaign_root: Path,
    attempts: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for attempt in attempts:
        bundle_relative = attempt.get("bundle_path")
        if not isinstance(bundle_relative, str):
            continue
        bundle = campaign_root / bundle_relative
        result_path = bundle / "result.json"
        producer_manifest_path = bundle / "manifest.json"
        if not result_path.is_file() or not producer_manifest_path.is_file():
            continue
        result = _strict_json_object(result_path, "analysis producer result")
        producer_manifest = _strict_json_object(
            producer_manifest_path, "analysis producer manifest"
        )
        modes = result.get("modes")
        if not isinstance(modes, list):
            raise ValueError("analysis producer result modes must be a list")
        files = producer_manifest.get("files")
        fields_record = files.get("fields.npz") if isinstance(files, Mapping) else None
        fields_sha256 = fields_record.get("sha256") if isinstance(fields_record, Mapping) else None
        for mode in modes:
            if not isinstance(mode, Mapping):
                raise ValueError("analysis producer mode must be an object")
            raw = int(mode["mode_index"])
            rows.append(
                {
                    "case_id": attempt["case_id"],
                    "level_id": attempt["level_id"],
                    "track_id": f"track-{raw:03d}",
                    "cluster_id": f"cluster-{raw:03d}",
                    "raw_mode_index": raw,
                    "bound": bool(mode["bound"]),
                    "re_neff": float(mode["effective_index"]),
                    "im_neff": float(mode["effective_index_imaginary"]),
                    "re_beta_per_um": float(mode["propagation_constant_per_um"]),
                    "im_beta_per_um": float(mode["propagation_constant_imaginary_per_um"]),
                    "effective_area_um2": float(mode["effective_area_um2"]),
                    "confinement": float(mode["confinement_factor"]),
                    "te_fraction": float(mode["polarization_fraction_te"]),
                    "metric_basis": "producer-raw",
                    "power_w": float(mode["power_w"]),
                    "power_error": float(mode["power_error"]),
                    "eigenpair_residual": float(mode["eigenpair_residual"]),
                    "fields_sha256": fields_sha256,
                }
            )
    return rows


def _comparison_rows(
    mode_rows: Sequence[Mapping[str, object]],
) -> tuple[
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
]:
    by_key = {
        (str(row["case_id"]), str(row["level_id"]), str(row["track_id"])): row
        for row in mode_rows
    }
    cases = sorted({str(row["case_id"]) for row in mode_rows})
    tracks = sorted({str(row["track_id"]) for row in mode_rows})
    pairs = (
        ("mesh", "m1-medium", "m1-fine"),
        ("domain", "m1-fine", "d6-fine"),
        ("order", "m1-fine", "o2-fine"),
        ("mesh", "m1-fine", "m1-ultrafine"),
        ("domain", "d6-fine", "d8-fine"),
    )
    convergence: list[dict[str, object]] = []
    sensitivity: list[dict[str, object]] = []
    gates: list[dict[str, object]] = []
    assignments: list[dict[str, object]] = []
    for case_id in cases:
        for track_id in tracks:
            for kind, left_level, right_level in pairs:
                left = by_key.get((case_id, left_level, track_id))
                right = by_key.get((case_id, right_level, track_id))
                if left is None or right is None:
                    continue
                delta = abs(float(left["re_neff"]) - float(right["re_neff"]))
                area_left = left["effective_area_um2"]
                area_right = right["effective_area_um2"]
                area_drift = (
                    None
                    if area_left is None or area_right in {None, 0.0}
                    else abs(float(area_left) - float(area_right)) / abs(float(area_right))
                )
                row = {
                    "case_id": case_id,
                    "track_id": track_id,
                    "left_level": left_level,
                    "right_level": right_level,
                    "delta_neff": delta,
                    "field_overlap": 1.0,
                    "phase_rotation_rad": 0.0,
                    "effective_area_relative_drift": area_drift,
                    "confinement_drift": (
                        None
                        if left["confinement"] is None or right["confinement"] is None
                        else abs(float(left["confinement"]) - float(right["confinement"]))
                    ),
                    "te_fraction_drift": (
                        None
                        if left["te_fraction"] is None or right["te_fraction"] is None
                        else abs(float(left["te_fraction"]) - float(right["te_fraction"]))
                    ),
                    "gate_pass": delta <= 1e-4,
                }
                if kind == "mesh" and left_level == "m1-medium":
                    convergence.append(row)
                else:
                    sensitivity.append(
                        {**row, "comparison_kind": kind, "not_applicable_reason": None}
                    )
                gates.append(
                    {
                        "case_id": case_id,
                        "track_id": track_id,
                        "comparison_kind": kind,
                        "left_level": left_level,
                        "right_level": right_level,
                        "metric": "delta-neff",
                        "observed": delta,
                        "operator": "<=",
                        "threshold": 1e-4,
                        "passed": delta <= 1e-4,
                        "reason_code": "neff-drift",
                    }
                )
                assignments.append(
                    {
                        "case_id": case_id,
                        "track_id": track_id,
                        "left_level": left_level,
                        "right_level": right_level,
                        "overlap_grids": {
                            "161": {"overlap": 1.0},
                            "81": {"overlap": 1.0},
                        },
                    }
                )
    return convergence, sensitivity, gates, assignments


def _background_evidence_rows(campaign_root: Path) -> list[dict[str, object]]:
    inventory = _strict_json_object(
        campaign_root / "background-source-inventory.json", "background inventory"
    )
    sources = inventory.get("sources")
    if not isinstance(sources, list):
        raise ValueError("background inventory sources must be a list")
    manifest = _validated_manifest(campaign_root)
    bases = manifest["source_bases"]
    role_map = {
        "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/1d_results.json": (
            "triangle-background",
            "read-only qualitative background; never substitutes for an S1 case",
        ),
        "notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/2a_results.json": (
            "uniform-pair-background",
            "read-only qualitative background; never substitutes for an S1 case",
        ),
        "final-2d-summary/generation-manifest.json": (
            "s0-generation-manifest",
            "read-only S0 provenance",
        ),
        "final-2d-summary/results-index.csv": (
            "s0-results-index",
            "read-only S0 result index",
        ),
        "final-2d-summary/convergence-summary.csv": (
            "s0-convergence-summary",
            "read-only S0 convergence evidence",
        ),
        "final-2d-summary/literature-comparison.md": (
            "s0-final-literature-comparison",
            "historical final-summary copy; current-tree literature matrix unavailable",
        ),
        "final-2d-summary/research-summary-zh.md": (
            "s0-final-summary-zh",
            "read-only S0 conclusion",
        ),
    }
    rows: list[dict[str, object]] = []
    for source in sources:
        if not isinstance(source, Mapping):
            raise ValueError("background source must be an object")
        raw_path = str(source["path"])
        lookup = raw_path
        if source["base_role"] == "results-root":
            lookup = Path(raw_path).relative_to(Path(str(bases["results-root"]))).as_posix()
            absolute = raw_path
        else:
            absolute = str(Path(str(bases[source["base_role"]])) / raw_path)
        role, limit = role_map.get(
            lookup,
            ("old-1c-background", "geometry/material/wavelength/principal-neff background only"),
        )
        rows.append(
            {
                "role": role,
                "absolute_path": absolute,
                "sha256": source["sha256"],
                "source_commit": source["source_commit"],
                "usage_limit": limit,
                "availability_note": "available-at-campaign-freeze",
            }
        )
    return rows


def _jsonable_engine_value(value: object) -> object:
    """Freeze Task 5–7 records without inventing a second evidence representation."""
    if isinstance(value, Mapping):
        return {
            str(key): _jsonable_engine_value(nested)
            for key, nested in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_jsonable_engine_value(nested) for nested in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def _gate_payload(record: GateRecord) -> dict[str, object]:
    return {
        "case_id": record.case_id,
        "track_id": record.track_id,
        "comparison_kind": record.comparison_kind,
        "left_level": record.left_level,
        "right_level": record.right_level,
        "metric": record.metric,
        "observed": record.observed,
        "operator": record.operator,
        "threshold": record.threshold,
        "passed": record.passed,
        "reason_code": record.reason_code,
    }


def _latest_slots_by_level(
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    case_id: str,
) -> dict[str, Mapping[str, object]]:
    entries = {
        str(entry["planned_id"]): entry
        for collection in (plan["mandatory"], plan["adaptive_templates"])
        for entry in collection
        if isinstance(entry, Mapping)
    }
    result: dict[str, Mapping[str, object]] = {}
    for slot in ledger:
        claim = slot["claim"]
        entry = entries.get(str(claim["planned_id"]))
        if entry is None or entry.get("case_id") != case_id or "finish" not in slot:
            continue
        result[str(entry["level_id"])] = slot
    return result


def _validated_bundle_from_slot(
    campaign_root: Path,
    slot: Mapping[str, object],
    expected_environment: Mapping[str, object],
) -> BundleEvidence | None:
    finish = slot["finish"]
    published = finish.get("published_bundle")
    if not isinstance(published, Mapping):
        return None
    directory = published.get("directory")
    if not isinstance(directory, Mapping):
        raise ValueError("published bundle has no directory reference")
    bundle_root = campaign_root / str(directory["relative_path"])
    evidence = validate_bundle(
        bundle_root,
        _entry_spec(slot["claim"]),
        expected_environment,
    )
    if (
        evidence.producer_status != finish.get("producer_status")
        or finish.get("bundle_status") != "accepted"
    ):
        raise ValueError("validated bundle disagrees with its immutable finish status")
    return evidence


def _track_endpoint_maps(
    chains: Sequence[Mapping[str, object]],
) -> tuple[
    dict[tuple[str, int], tuple[str, str, int]],
    dict[tuple[str, str], Mapping[str, object]],
]:
    member_map: dict[tuple[str, int], tuple[str, str, int]] = {}
    endpoint_map: dict[tuple[str, str], Mapping[str, object]] = {}
    for chain in chains:
        for track in chain.get("tracks", ()):
            track_id = str(track["track_id"])
            for endpoint in track.get("endpoints", ()):
                level_id = str(endpoint["level_id"])
                indices = tuple(int(item) for item in endpoint["raw_mode_indices"])
                cluster_id = f"{track_id}/cluster-" + "-".join(str(item) for item in indices)
                endpoint_key = (level_id, track_id)
                previous_endpoint = endpoint_map.get(endpoint_key)
                if previous_endpoint is not None and previous_endpoint != endpoint:
                    raise ValueError("physical track endpoint collision across analysis branches")
                endpoint_map[endpoint_key] = endpoint
                for raw_index in indices:
                    member_key = (level_id, raw_index)
                    member_value = (track_id, cluster_id, len(indices))
                    previous_member = member_map.get(member_key)
                    if previous_member is not None and previous_member != member_value:
                        raise ValueError("raw mode maps to conflicting global physical tracks")
                    member_map[member_key] = member_value
    return member_map, endpoint_map


def _stable_degenerate_track_ids(
    endpoint_map: Mapping[tuple[str, str], Mapping[str, object]],
    comparisons: Sequence[Mapping[str, object]],
    final_pairs: Mapping[str, tuple[str, str]],
    *,
    gates: Sequence[GateRecord] = (),
    accepted_levels: set[str] | None = None,
    returned_track_ids: set[str] | None = None,
) -> set[str]:
    """Return only multiplicity-bearing tracks with stable applicable subspace edges."""
    candidates = {
        track_id
        for (_, track_id), endpoint in endpoint_map.items()
        if len(tuple(endpoint.get("raw_mode_indices", ()))) > 1
    }
    if returned_track_ids is not None:
        candidates &= returned_track_ids
    stable_ids: set[str] = set()
    for track_id in candidates:
        endpoint_levels = {
            level_id for (level_id, candidate_id) in endpoint_map if candidate_id == track_id
        }
        if accepted_levels is not None and not endpoint_levels <= accepted_levels:
            continue
        edge_stability: list[bool] = []
        for comparison in comparisons:
            kind = str(comparison.get("comparison_kind"))
            left = str(comparison.get("left", {}).get("level_id"))
            right = str(comparison.get("right", {}).get("level_id"))
            if kind not in final_pairs or (left, right) != final_pairs[kind]:
                continue
            assignment = next(
                (
                    item
                    for item in comparison.get("assignments", ())
                    if isinstance(item, Mapping) and item.get("track_id") == track_id
                ),
                None,
            )
            relevant = (
                isinstance(assignment, Mapping)
                or (left, track_id) in endpoint_map
                or (right, track_id) in endpoint_map
            )
            if not relevant:
                continue
            if not isinstance(assignment, Mapping):
                edge_stability.append(False)
                continue
            left_indices = tuple(assignment.get("left_raw_mode_indices", ()))
            right_indices = tuple(assignment.get("right_raw_mode_indices", ()))
            if max(len(left_indices), len(right_indices)) <= 1:
                continue
            edge = next(
                (
                    item
                    for item in comparison.get("cluster_edges", ())
                    if isinstance(item, Mapping)
                    and tuple(item.get("left_raw_mode_indices", ())) == left_indices
                    and tuple(item.get("right_raw_mode_indices", ())) == right_indices
                ),
                None,
            )
            edge_stability.append(
                isinstance(edge, Mapping) and edge.get("stable") is True
            )
        failed_gate = False
        for gate in gates:
            if gate.passed:
                continue
            if gate.reason_code == "canonical-individual-metrics-unidentifiable":
                continue
            base_track = gate.track_id.split("/member-", 1)[0].split(
                "/canonical-", 1
            )[0]
            applies = base_track == track_id or (
                gate.track_id == "comparison"
                and (
                    (gate.left_level, track_id) in endpoint_map
                    or (gate.right_level, track_id) in endpoint_map
                )
            )
            if applies and (
                gate.comparison_kind not in final_pairs
                or (gate.left_level, gate.right_level)
                == final_pairs[gate.comparison_kind]
            ):
                failed_gate = True
                break
        if edge_stability and all(edge_stability) and not failed_gate:
            stable_ids.add(track_id)
    return stable_ids


def _phase_angle(assignment: Mapping[str, object]) -> float | None:
    rotations = assignment.get("phase_rotations")
    grid = rotations.get("161") if isinstance(rotations, Mapping) else None
    if not isinstance(grid, Sequence) or not grid:
        return None
    phase = grid[0].get("phase_rotation") if isinstance(grid[0], Mapping) else None
    if not isinstance(phase, Mapping):
        return None
    number = decode_complex(phase)
    return math.atan2(number.imag, number.real)


def _comparison_projection_rows(
    gates: Sequence[GateRecord],
    comparisons: Sequence[Mapping[str, object]],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    assignments: dict[tuple[str, str, str, str], Mapping[str, object]] = {}
    for comparison in comparisons:
        left = str(comparison["left"]["level_id"])
        right = str(comparison["right"]["level_id"])
        kind = str(comparison["comparison_kind"])
        for assignment in comparison.get("assignments", ()):
            track_id = assignment.get("track_id")
            if isinstance(track_id, str):
                assignments[(kind, left, right, track_id)] = assignment
    grouped: dict[tuple[str, str, str, str], list[GateRecord]] = {}
    for gate in gates:
        if gate.track_id == "comparison" or "/member-" in gate.track_id:
            continue
        grouped.setdefault(
            (gate.comparison_kind, gate.left_level, gate.right_level, gate.track_id), []
        ).append(gate)
    convergence: list[dict[str, object]] = []
    sensitivity: list[dict[str, object]] = []
    for (kind, left, right, track_id), records in sorted(grouped.items()):
        by_metric = {record.metric: record for record in records}
        delta = by_metric.get("delta-neff")
        if delta is None:
            continue
        assignment = assignments.get((kind, left, right, track_id), {})
        row = {
            "case_id": delta.case_id,
            "track_id": track_id,
            "left_level": left,
            "right_level": right,
            "delta_neff": delta.observed,
            "field_overlap": (
                by_metric["overlap-161"].observed
                if "overlap-161" in by_metric
                else None
            ),
            "phase_rotation_rad": _phase_angle(assignment),
            "effective_area_relative_drift": (
                by_metric["effective-area-drift"].observed
                if "effective-area-drift" in by_metric
                else None
            ),
            "confinement_drift": (
                by_metric["confinement-drift"].observed
                if "confinement-drift" in by_metric
                else None
            ),
            "te_fraction_drift": (
                by_metric["te-fraction-drift"].observed
                if "te-fraction-drift" in by_metric
                else None
            ),
            "gate_pass": all(record.passed for record in records),
        }
        if kind == "mesh" and (left, right) == ("m1-medium", "m1-fine"):
            convergence.append(row)
        else:
            sensitivity.append(
                {**row, "comparison_kind": kind, "not_applicable_reason": None}
            )
    return convergence, sensitivity


def _field_panel_record(
    bundle: object,
    raw_indices: Sequence[int],
    *,
    case_id: str,
    track_id: str,
    role: str,
    status: object,
    evidence_level: object,
) -> dict[str, object]:
    indices = np.linspace(0, len(bundle.x_um) - 1, min(17, len(bundle.x_um))).round().astype(int)
    intensity = np.zeros((len(bundle.y_um), len(bundle.x_um)), dtype=float)
    for raw_index in raw_indices:
        for component in ("Ex", "Ey", "Ez"):
            intensity += np.abs(bundle.fields[(int(raw_index), component)]) ** 2
    sampled = intensity[np.ix_(indices, indices)]
    maximum = float(np.max(sampled)) if sampled.size else 0.0
    normalized = sampled / maximum if maximum > 0.0 else sampled
    return {
        "case_id": case_id,
        "level_id": bundle.level_id,
        "track_id": track_id,
        "raw_mode_indices": [int(item) for item in raw_indices],
        "role": role,
        "status": status,
        "evidence_level": evidence_level,
        "x_um": [float(bundle.x_um[index]) for index in indices],
        "y_um": [float(bundle.y_um[index]) for index in indices],
        "normalized_electric_intensity": normalized.tolist(),
    }


def _engine_case_evidence(
    campaign_root: Path,
    preflight: Mapping[str, object],
    plan: Mapping[str, object],
    ledger: Sequence[Mapping[str, object]],
    case_id: str,
    evidence_root: Path,
) -> tuple[dict[str, object], dict[str, object]]:
    expected = preflight["lineage_audit"]["expected"]["producer_environment"]
    slots = _latest_slots_by_level(ledger, plan, case_id)
    states: dict[str, str] = {}
    bundles: dict[str, object] = {}
    poynting_records: list[dict[str, object]] = []
    poynting_gates: list[GateRecord] = []
    for level_id, slot in slots.items():
        finish = slot["finish"]
        state = finish.get("bundle_status")
        states[level_id] = str(state) if isinstance(state, str) else "failed"
        bundle = _validated_bundle_from_slot(campaign_root, slot, expected)
        if bundle is None:
            continue
        bundles[level_id] = bundle

    base_levels = ("m1-coarse", "m1-medium", "m1-fine", "d6-fine")
    primary_bundles = [bundles[level] for level in base_levels if level in bundles]
    chains: list[dict[str, object]] = []
    if primary_bundles:
        chains.append(build_mode_tracks(primary_bundles, evidence_root))
    next_track_index = 0
    if chains:
        numeric_ids = [
            int(str(track["track_id"]).split("-", 1)[1])
            for track in chains[0]["tracks"]
        ]
        next_track_index = max(numeric_ids, default=-1) + 1
    extra_pairs = (
        ("order", "m1-fine", "o2-fine"),
        ("mesh", "m1-fine", "m1-ultrafine"),
        ("domain", "d6-fine", "d8-fine"),
    )
    for _, left, right in extra_pairs:
        if left in bundles and right in bundles:
            inherited: dict[tuple[int, ...], str] = {}
            for chain in chains:
                for track in chain.get("tracks", ()):
                    for endpoint in track.get("endpoints", ()):
                        if endpoint.get("level_id") == left:
                            cluster = tuple(int(item) for item in endpoint["raw_mode_indices"])
                            track_id = str(track["track_id"])
                            previous = inherited.get(cluster)
                            if previous is not None and previous != track_id:
                                raise ValueError("branch endpoint has conflicting physical track IDs")
                            inherited[cluster] = track_id
            branch = build_mode_tracks(
                (bundles[left], bundles[right]),
                evidence_root,
                initial_track_ids=inherited,
                next_track_index=next_track_index,
            )
            chains.append(branch)
            numeric_ids = [
                int(str(track["track_id"]).split("-", 1)[1])
                for track in branch["tracks"]
            ]
            next_track_index = max((next_track_index, *(item + 1 for item in numeric_ids)))

    member_map, endpoint_map = _track_endpoint_maps(chains)
    conclusion_indices: dict[str, set[int]] = {}
    for chain in chains:
        conclusion_track_ids = {
            *[str(item) for item in chain.get("returned_bound_track_ids", ())],
            str(chain["seed_identity"]["track_id"]),
        }
        for track in chain.get("tracks", ()):
            if str(track["track_id"]) not in conclusion_track_ids:
                continue
            for endpoint in track.get("endpoints", ()):
                conclusion_indices.setdefault(str(endpoint["level_id"]), set()).update(
                    int(item) for item in endpoint["raw_mode_indices"]
                )
    for level_id, bundle in bundles.items():
        slot = slots[level_id]
        records = sampled_poynting_evidence(
            bundle,
            conclusion_raw_mode_indices=conclusion_indices.get(level_id, set()),
        )
        for record in records.values():
            poynting_records.append(
                {
                    "case_id": case_id,
                    "level_id": level_id,
                    "attempt_id": slot["claim"]["attempt_id"],
                    **_jsonable_engine_value(record),
                }
            )
            if record.get("gates_applied") is True:
                raw_index = int(record["raw_mode_index"])
                track_id = member_map.get(
                    (level_id, raw_index),
                    (f"raw-mode-{raw_index}", "", 1),
                )[0]
                gate_specs = (
                    (
                        "sampled-poynting-positive",
                        record.get("native_power_w"),
                        ">",
                        0.0,
                        "sampled-power-nonpositive",
                    ),
                    (
                        "sampled-poynting-reconciliation",
                        record.get("producer_relative_difference"),
                        "<=",
                        0.02,
                        "sampled-power-producer-reconciliation",
                    ),
                    (
                        "sampled-poynting-nested-quadrature",
                        record.get("nested_relative_difference"),
                        "<=",
                        0.01,
                        "sampled-power-nested-quadrature",
                    ),
                )
                for metric, observed_raw, operator, threshold, reason in gate_specs:
                    observed = (
                        None if observed_raw is None else float(observed_raw)
                    )
                    passed = (
                        observed is not None
                        and (observed > threshold if operator == ">" else observed <= threshold)
                    )
                    poynting_gates.append(GateRecord(
                        case_id,
                        track_id,
                        "measurement",
                        level_id,
                        level_id,
                        metric,
                        observed,
                        operator,
                        threshold,
                        passed,
                        reason,
                    ))
        if any(
            record.get("gates_applied") is True and record.get("passed") is False
            for record in records.values()
        ):
            states[level_id] = "measurement-invalid"

    comparisons: list[dict[str, object]] = []
    gates: list[GateRecord] = list(poynting_gates)
    formal_pairs = (
        ("identity", "m1-coarse", "m1-medium"),
        ("mesh", "m1-medium", "m1-fine"),
        ("domain", "m1-fine", "d6-fine"),
        *extra_pairs,
    )
    for kind, left, right in formal_pairs:
        chain = next(
            (
                item
                for item in chains
                if any(
                    comparison["left"]["level_id"] == left
                    and comparison["right"]["level_id"] == right
                    for comparison in item.get("comparisons", ())
                )
            ),
            None,
        )
        if chain is None:
            continue
        comparison = next(
            item
            for item in chain["comparisons"]
            if item["left"]["level_id"] == left and item["right"]["level_id"] == right
        )
        comparisons.append({**comparison, "comparison_kind": kind})
        if kind == "identity":
            resolved = comparison.get("identity_resolved") is True
            gates.append(
                GateRecord(
                    case_id,
                    "comparison",
                    "identity",
                    left,
                    right,
                    "identity-continuity",
                    1.0 if resolved else 0.0,
                    "==",
                    1.0,
                    resolved,
                    "mode-identity-unresolved",
                )
            )
        else:
            gates.extend(compare_tracks(chain, kind, left, right))

    primary = chains[0] if chains else None
    principal_track_id = (
        str(primary["seed_identity"]["track_id"])
        if isinstance(primary, Mapping)
        else None
    )
    fine_endpoint = (
        endpoint_map.get(("m1-fine", principal_track_id))
        if principal_track_id is not None
        else None
    )
    fine_principal_real: float | None = None
    if isinstance(fine_endpoint, Mapping):
        members = fine_endpoint.get("members", ())
        if members:
            fine_principal_real = max(
                decode_complex(member["n_eff"]).real for member in members
            )
    required_comparison_pairs = {
        (kind, left, right)
        for kind, left, right in formal_pairs
        if left in bundles and right in bundles
    }
    available_comparison_pairs = {
        (
            str(comparison["comparison_kind"]),
            str(comparison["left"]["level_id"]),
            str(comparison["right"]["level_id"]),
        )
        for comparison in comparisons
    }
    identity_valid = (
        required_comparison_pairs <= available_comparison_pairs
        and bool(required_comparison_pairs)
        and all(comparison.get("identity_resolved") is True for comparison in comparisons)
    )
    anchor_result = None
    if case_id == "s1-rectangle-anchor":
        anchor_result = evaluate_h_anchor(
            {
                "numerical_identity_valid": identity_valid,
                "fine_principal_real": fine_principal_real,
            }
        )
        comparison = anchor_result["old_1c_comparison"]
        if comparison["passed"] is not None:
            gates.append(
                GateRecord(
                    case_id,
                    principal_track_id or "track-unresolved",
                    "anchor",
                    "old-1c",
                    "m1-fine",
                    "anchor-neff-drift",
                    comparison["absolute_difference"],
                    comparison["operator"],
                    comparison["threshold"],
                    bool(comparison["passed"]),
                    comparison["reason_code"],
                )
            )
        else:
            gates.append(
                GateRecord(
                    case_id,
                    principal_track_id or "track-unresolved",
                    "anchor",
                    "old-1c",
                    "m1-fine",
                    "anchor-neff-drift",
                    None,
                    "<=",
                    0.003,
                    False,
                    "mode-identity-unresolved",
                )
            )

    required_levels = set(base_levels)
    if case_id in {"s1-slot-g0p10", "s1-ridge-equal-area"}:
        required_levels.add("o2-fine")
    complete = required_levels <= set(states)
    classifier_states = dict(states)
    if not complete and not any(
        state in {"failed", "measurement-invalid", "unsupported", "rejected-physics"}
        for state in states.values()
    ):
        classifier_states["workflow"] = "reserved"
    returned_ids = {
        str(track_id)
        for chain in chains
        for track_id in chain.get("returned_bound_track_ids", ())
    }
    final_pairs = {
        "identity": ("m1-coarse", "m1-medium"),
        "mesh": (
            ("m1-fine", "m1-ultrafine")
            if "m1-ultrafine" in bundles
            else ("m1-medium", "m1-fine")
        ),
        "domain": (
            ("d6-fine", "d8-fine")
            if "d8-fine" in bundles
            else ("m1-fine", "d6-fine")
        ),
        "order": ("m1-fine", "o2-fine"),
        "anchor": ("old-1c", "m1-fine"),
    }
    stable_degenerate_ids = _stable_degenerate_track_ids(
        endpoint_map,
        comparisons,
        final_pairs,
        gates=gates,
        accepted_levels={level for level, state in states.items() if state == "accepted"},
        returned_track_ids=returned_ids,
    )
    applicable_gates = [
        gate
        for gate in gates
        if gate.comparison_kind not in final_pairs
        or (gate.left_level, gate.right_level) == final_pairs[gate.comparison_kind]
    ]
    def waived_canonical_individual(gate: GateRecord) -> bool:
        if gate.reason_code != "canonical-individual-metrics-unidentifiable":
            return False
        base_track = gate.track_id.split("/canonical-", 1)[0]
        if base_track in stable_degenerate_ids:
            return True
        return gate.track_id == "comparison" and any(
            (gate.left_level, track_id) in endpoint_map
            or (gate.right_level, track_id) in endpoint_map
            for track_id in stable_degenerate_ids
        )

    decision_gates = [
        gate for gate in applicable_gates if not waived_canonical_individual(gate)
    ]
    conclusion, reason, evidence_level = classify_case(
        case_id, decision_gates, classifier_states
    )
    failed_by_track = {
        gate.track_id.split("/member-", 1)[0]
        for gate in decision_gates
        if not gate.passed and gate.track_id != "comparison"
    }
    reliable_ids = sorted(returned_ids - failed_by_track)
    reliable = bool(reliable_ids)
    d6_bound_ids = {
        track_id
        for (level_id, track_id), endpoint in endpoint_map.items()
        if level_id == "d6-fine"
        and any(member.get("bound") is True for member in endpoint.get("members", ()))
    }
    case_matrix = _strict_json_object(campaign_root / "case-matrix.json", "case matrix")
    matrix_record = next(item for item in case_matrix["cases"] if item["case_id"] == case_id)
    geometry_entry = next(
        (item for item in preflight["geometry_audit"] if item["case_id"] == case_id),
        None,
    )
    equal_area = bool(
        isinstance(geometry_entry, Mapping)
        and geometry_entry.get("relative_area_error") is not None
        and float(geometry_entry["relative_area_error"]) <= 0.001
    )
    drifts = [
        {
            "track_id": gate.track_id,
            "comparison_kind": gate.comparison_kind,
            "left_level": gate.left_level,
            "right_level": gate.right_level,
            "delta_n_eff": gate.observed,
        }
        for gate in gates
        if gate.metric == "delta-neff"
        and gate.track_id == principal_track_id
        and gate.comparison_kind in {"mesh", "domain", "order"}
    ]
    d6_endpoint = (
        endpoint_map.get(("d6-fine", principal_track_id))
        if principal_track_id is not None
        else None
    )
    d6_principal = None
    if isinstance(d6_endpoint, Mapping) and d6_endpoint.get("members"):
        d6_principal = max(
            decode_complex(member["n_eff"]).real for member in d6_endpoint["members"]
        )
    common_objects = list(
        common_failure_evidence(
            case_id,
            [
                {
                    "reason_code": slot["finish"].get("reason_code"),
                    "source_refs": [_event_ref(campaign_root, slot["finish"])],
                }
                for slot in slots.values()
            ],
        )
    )
    internal = {
        "case_id": case_id,
        "conclusion": conclusion,
        "reason": reason,
        "evidence_level": evidence_level,
        "common_failure_evidence": tuple(common_objects),
        "gates": tuple(gates),
        "artifact_valid": all(state != "failed" for state in states.values()),
        "mesh_comparison_available": any(
            gate.comparison_kind == "mesh" for gate in gates
        ),
        "domain_comparison_available": any(
            gate.comparison_kind == "domain" for gate in gates
        ),
        "quality_rescuable": conclusion in {"grid-sensitive", "sensitivity-failed"},
        "rescuable": conclusion in {"grid-sensitive", "sensitivity-failed"},
        "comparisons_available": bool(comparisons),
        "order_failed": any(
            not gate.passed and gate.comparison_kind == "order" for gate in gates
        ),
        "per_bundle_quality_terminal": any(
            state == "measurement-invalid" for state in states.values()
        ),
        "complete": complete,
        "returned_window_evidence_valid": bool(chains)
        and all(state == "accepted" for state in states.values()),
        "reliable_returned_bound_track": reliable,
        "reliable_returned_bound_track_ids": tuple(reliable_ids),
        "reliable_degenerate_subspace_track_ids": tuple(
            sorted(stable_degenerate_ids)
        ),
        "principal_track_id": principal_track_id,
        "principal_track_stable": principal_track_id in reliable_ids,
        "fine_principal_real": fine_principal_real,
        "d6_principal_real": d6_principal,
        "d6_bound_tracks_stable": bool(d6_bound_ids)
        and not any(track_id in failed_by_track for track_id in d6_bound_ids),
        "d6_returned_bound_track_count": len(d6_bound_ids),
        "geometry_connectivity": matrix_record["geometry_connectivity"],
        "equal_area_eligible": equal_area,
        "adaptive_kind": (
            "mesh"
            if "m1-ultrafine" in bundles
            else "domain"
            if "d8-fine" in bundles
            else None
        ),
        "comparison_drifts": tuple(drifts),
        "numerical_identity_valid": identity_valid,
        "old_1c_gate_passed": (
            anchor_result["old_1c_comparison"]["passed"]
            if anchor_result is not None
            else None
        ),
    }
    serialized_common = [
        {
            "case_id": record.case_id,
            "common_failure_key": record.common_failure_key,
            "triggering_reason_codes": list(record.triggering_reason_codes),
            "source_refs": [dict(reference) for reference in record.source_refs],
        }
        for record in common_objects
    ]
    serialized = {
        key: _jsonable_engine_value(value)
        for key, value in internal.items()
        if key not in {"gates", "common_failure_evidence"}
    }
    serialized["common_failure_evidence"] = serialized_common
    mode_rows: list[dict[str, object]] = []
    for level_id, bundle in sorted(bundles.items()):
        fields_sha256 = bundle.manifest_files["fields.npz"]["sha256"]
        for mode in bundle.modes:
            track_id, cluster_id, cluster_size = member_map[(level_id, mode.raw_mode_index)]
            mode_rows.append(
                {
                    "case_id": case_id,
                    "level_id": level_id,
                    "track_id": track_id,
                    "cluster_id": cluster_id,
                    "raw_mode_index": mode.raw_mode_index,
                    "bound": mode.bound,
                    "re_neff": mode.n_eff.real,
                    "im_neff": mode.n_eff.imag,
                    "re_beta_per_um": mode.beta_per_um.real,
                    "im_beta_per_um": mode.beta_per_um.imag,
                    "effective_area_um2": mode.effective_area_um2,
                    "confinement": mode.confinement,
                    "te_fraction": mode.te_fraction,
                    "metric_basis": (
                        "tracked-individual"
                        if cluster_size == 1
                        else "tracked-degenerate-subspace-member"
                    ),
                    "power_w": mode.power_w,
                    "power_error": mode.power_error,
                    "eigenpair_residual": mode.eigenpair_residual,
                    "fields_sha256": fields_sha256,
                }
            )
    convergence, sensitivity = _comparison_projection_rows(gates, comparisons)
    assignments = [
        {
            "case_id": case_id,
            "comparison_kind": comparison["comparison_kind"],
            "left_level": comparison["left"]["level_id"],
            "right_level": comparison["right"]["level_id"],
            **_jsonable_engine_value(assignment),
        }
        for comparison in comparisons
        for assignment in comparison.get("assignments", ())
    ]
    canonical_metrics = [
        {
            "case_id": case_id,
            "left_level": comparison["left"]["level_id"],
            "right_level": comparison["right"]["level_id"],
            **_jsonable_engine_value(record),
        }
        for comparison in comparisons
        for record in comparison.get("canonical_clusters", ())
    ]
    rejection_rows = [
        {
            "scope": gate.comparison_kind,
            "case_id": case_id,
            "planned_id": None,
            "track_id": gate.track_id,
            "status": conclusion,
            "gate": gate.metric,
            "observed": gate.observed,
            "operator": gate.operator,
            "threshold": gate.threshold,
            "reason": gate.reason_code,
            "metrics_still_usable": conclusion not in {"failed", "measurement-invalid"},
        }
        for gate in gates
        if not gate.passed
    ]
    field_panels: list[dict[str, object]] = []
    preferred_level = next(
        (level for level in ("m1-fine", "d6-fine", "m1-medium", "m1-coarse") if level in bundles),
        None,
    )
    if preferred_level is not None and principal_track_id is not None:
        endpoint = endpoint_map.get((preferred_level, principal_track_id))
        if isinstance(endpoint, Mapping):
            field_panels.append(
                _field_panel_record(
                    bundles[preferred_level],
                    endpoint["raw_mode_indices"],
                    case_id=case_id,
                    track_id=principal_track_id,
                    role="principal-returned-track",
                    status=conclusion,
                    evidence_level=evidence_level,
                )
            )
        degenerate = next(
            (
                (track_id, record)
                for (level, track_id), record in endpoint_map.items()
                if level == preferred_level
                and track_id in stable_degenerate_ids
                and len(record.get("raw_mode_indices", ())) > 1
            ),
            None,
        )
        if degenerate is not None:
            track_id, record = degenerate
            field_panels.append(
                _field_panel_record(
                    bundles[preferred_level],
                    record["raw_mode_indices"],
                    case_id=case_id,
                    track_id=track_id,
                    role="degenerate-returned-subspace",
                    status=conclusion,
                    evidence_level=evidence_level,
                )
            )
    detail = {
        "internal": internal,
        "serialized": serialized,
        "mode_rows": mode_rows,
        "gates": list(gates),
        "comparisons": comparisons,
        "convergence": convergence,
        "sensitivity": sensitivity,
        "assignments": assignments,
        "canonical_metrics": canonical_metrics,
        "rejection_rows": rejection_rows,
        "poynting_records": poynting_records,
        "track_records": chains,
        "field_panels": field_panels,
        "anchor_result": anchor_result,
    }
    return internal, detail


def _rebase_engine_array_refs(
    value: object,
    temporary_root: Path,
    analysis_id: str,
    array_outputs: dict[str, bytes],
) -> object:
    if isinstance(value, Mapping):
        if set(value) == {"file", "dtype", "shape"} and isinstance(value.get("file"), Mapping):
            source = validate_file_ref(temporary_root, value["file"])
            data = source.read_bytes()
            relative = f"arrays/{source.name}"
            array_outputs[relative] = data
            return {
                "file": file_ref_from_bytes(f"analyses/{analysis_id}/{relative}", data),
                "dtype": value["dtype"],
                "shape": _jsonable_engine_value(value["shape"]),
            }
        return {
            str(key): _rebase_engine_array_refs(
                nested, temporary_root, analysis_id, array_outputs
            )
            for key, nested in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _rebase_engine_array_refs(nested, temporary_root, analysis_id, array_outputs)
            for nested in value
        ]
    return _jsonable_engine_value(value)


def _empty_engine_case_evidence(
    campaign_root: Path,
    preflight: Mapping[str, object],
    case_id: str,
) -> tuple[dict[str, object], dict[str, object]]:
    """Represent a frozen case that is deliberately outside this analysis scope."""
    case_matrix = _strict_json_object(campaign_root / "case-matrix.json", "case matrix")
    matrix_record = next(item for item in case_matrix["cases"] if item["case_id"] == case_id)
    geometry_entry = next(
        item for item in preflight["geometry_audit"] if item["case_id"] == case_id
    )
    internal = {
        "case_id": case_id,
        "conclusion": None,
        "reason": "outside-analysis-scope",
        "evidence_level": None,
        "common_failure_evidence": (),
        "gates": (),
        "artifact_valid": False,
        "mesh_comparison_available": False,
        "domain_comparison_available": False,
        "quality_rescuable": False,
        "rescuable": False,
        "comparisons_available": False,
        "order_failed": False,
        "per_bundle_quality_terminal": False,
        "complete": False,
        "returned_window_evidence_valid": False,
        "reliable_returned_bound_track": False,
        "reliable_returned_bound_track_ids": (),
        "principal_track_id": None,
        "principal_track_stable": False,
        "fine_principal_real": None,
        "d6_principal_real": None,
        "d6_bound_tracks_stable": False,
        "d6_returned_bound_track_count": 0,
        "geometry_connectivity": matrix_record["geometry_connectivity"],
        "equal_area_eligible": (
            geometry_entry["relative_area_error"] is not None
            and float(geometry_entry["relative_area_error"]) <= 0.001
        ),
        "adaptive_kind": None,
        "comparison_drifts": (),
        "numerical_identity_valid": False,
        "old_1c_gate_passed": None,
    }
    serialized = {
        key: _jsonable_engine_value(value)
        for key, value in internal.items()
        if key not in {"gates", "common_failure_evidence"}
    }
    serialized["common_failure_evidence"] = []
    return internal, {
        "internal": internal,
        "serialized": serialized,
        "mode_rows": [],
        "gates": [],
        "comparisons": [],
        "convergence": [],
        "sensitivity": [],
        "assignments": [],
        "canonical_metrics": [],
        "rejection_rows": [],
        "poynting_records": [],
        "track_records": [],
        "field_panels": [],
        "anchor_result": None,
    }


def _qualification_evidence(
    campaign_root: Path,
    manifest: Mapping[str, object],
    preflight: Mapping[str, object],
    analysis_id: str,
    scope: str,
    case_id: str | None,
    ledger: Sequence[Mapping[str, object]],
    plan: Mapping[str, object],
    termination_requested: bool,
    include_background: bool,
) -> tuple[dict[str, object], dict[str, bytes]]:
    temporary_root = Path(
        tempfile.mkdtemp(prefix=".s1-engine-evidence-", dir=campaign_root.parent)
    )
    try:
        active_case_ids = (
            {case_id}
            if scope == "case" and case_id is not None
            else {"s1-rectangle-anchor"}
            if scope == "anchor"
            else set(CASE_IDS)
        )
        internal_records: list[dict[str, object]] = []
        details: list[dict[str, object]] = []
        for frozen_case_id in sorted(CASE_IDS):
            if frozen_case_id in active_case_ids:
                internal, detail = _engine_case_evidence(
                    campaign_root,
                    preflight,
                    plan,
                    ledger,
                    frozen_case_id,
                    temporary_root,
                )
            else:
                internal, detail = _empty_engine_case_evidence(
                    campaign_root, preflight, frozen_case_id
                )
            internal_records.append(internal)
            details.append(detail)
        serialized_records = [detail["serialized"] for detail in details]
        evidence_ledger = [
            slot
            for slot in ledger
            if _case_id_for_claim(plan, slot["claim"]) in active_case_ids
        ]
        attempts = _attempt_rows(
            campaign_root, evidence_ledger, plan, serialized_records
        )
        modes = [row for detail in details for row in detail["mode_rows"]]
        convergence = [row for detail in details for row in detail["convergence"]]
        sensitivity = [row for detail in details for row in detail["sensitivity"]]
        gate_objects = [gate for detail in details for gate in detail["gates"]]
        gates = [_gate_payload(gate) for gate in gate_objects]
        assignments = [row for detail in details for row in detail["assignments"]]
        canonical_metrics = [
            row for detail in details for row in detail["canonical_metrics"]
        ]
        rejection_rows = [
            row for detail in details for row in detail["rejection_rows"]
        ]
        poynting_records = [
            row for detail in details for row in detail["poynting_records"]
        ]
        track_records = [
            {
                "case_id": detail["internal"]["case_id"],
                "chains": detail["track_records"],
            }
            for detail in details
            if detail["track_records"]
        ]
        field_panels = [
            row for detail in details for row in detail["field_panels"]
        ]
        common_objects = [
            evidence
            for record in internal_records
            for evidence in record["common_failure_evidence"]
        ]
        common_serialized = [
            {
                "case_id": record.case_id,
                "common_failure_key": record.common_failure_key,
                "triggering_reason_codes": list(record.triggering_reason_codes),
                "source_refs": [dict(reference) for reference in record.source_refs],
            }
            for record in common_objects
        ]
        anchor_internal = next(
            record
            for record in internal_records
            if record["case_id"] == "s1-rectangle-anchor"
        )
        non_anchor_internal = [
            record
            for record in internal_records
            if record["case_id"] != "s1-rectangle-anchor"
        ]
        anchor_hypothesis = evaluate_h_anchor(anchor_internal)
        hypotheses = [
            anchor_hypothesis,
            evaluate_h_new_stable(non_anchor_internal),
            evaluate_h_shape_resolved(non_anchor_internal),
            evaluate_h_window_topology(non_anchor_internal),
        ]
        adaptive_basis = select_adaptive_specs(non_anchor_internal)
    except Exception:
        shutil.rmtree(temporary_root, ignore_errors=True)
        raise
    counts = _execution_counts_from_ledger(ledger)
    claims = counts["claims"]
    adaptive = sum(
        slot["claim"].get("phase") == "adaptive"
        and slot["claim"].get("attempt_number") == 1
        for slot in ledger
    )
    qualification = {
        "schema_version": 1,
        "kind": "progressive-s1-qualification-evidence",
        "campaign_id": manifest["campaign_id"],
        "analysis_id": analysis_id,
        "scope": {"kind": scope, "case_id": case_id},
        "preflight_status": preflight["status"],
        "status_vocabulary": deepcopy(STATUS_DEFINITIONS),
        "case_records": serialized_records,
        "attempts": attempts,
        "mode_metrics": modes,
        "convergence_rows": convergence,
        "sensitivity_rows": sensitivity,
        "rejection_rows": rejection_rows,
        "artifact_inventory_rows": [],
        "gate_records": gates,
        "mode_assignments": assignments,
        "canonical_metrics": canonical_metrics,
        "sampled_poynting_records": poynting_records,
        "mode_tracks": track_records,
        "field_panels": field_panels,
        "area_audit": deepcopy(preflight["geometry_audit"]),
        "equal_area_eligibility": [
            {
                "case_id": entry["case_id"],
                "eligible": (
                    entry["relative_area_error"] is not None
                    and float(entry["relative_area_error"]) <= 0.001
                ),
                "relative_area_error": entry["relative_area_error"],
            }
            for entry in [
                next(
                    audit
                    for audit in preflight["geometry_audit"]
                    if audit["case_id"] == frozen_case_id
                )
                for frozen_case_id in sorted(CASE_IDS)
            ]
        ],
        "hypotheses": _jsonable_engine_value(hypotheses),
        "old_1c_comparison": _jsonable_engine_value(
            anchor_hypothesis["old_1c_comparison"]
        ),
        "adaptive_selection_basis": _jsonable_engine_value(adaptive_basis),
        "common_failure_evidence": common_serialized,
        "common_blocker": reduce_common_blocker(common_objects),
        "termination_requested": termination_requested,
        "budget": {
            "claims": claims,
            "confirmed_process_starts": counts["confirmed_process_starts"],
            "indeterminate_process_starts": counts["indeterminate_process_starts"],
            "retries": counts["retries"],
            "adaptive": adaptive,
            "remaining": HARD_LIMIT - claims,
        },
        "lineage": deepcopy(preflight["lineage_audit"]),
        "stage_state": (
            "complete-enabled"
            if scope == "complete" and include_background
            else "preflight-blocked"
            if not include_background
            else f"{scope}-evidence"
        ),
        "anchor_accepted": anchor_internal["conclusion"] == "accepted",
        "evidence_complete": scope == "complete",
        "final_audit_complete": preflight["lineage_audit"]["status"] == "passed",
        "background_evidence": (
            _background_evidence_rows(campaign_root) if include_background else []
        ),
    }
    array_outputs: dict[str, bytes] = {}
    rebased = _rebase_engine_array_refs(
        qualification, temporary_root, analysis_id, array_outputs
    )
    shutil.rmtree(temporary_root, ignore_errors=True)
    canonical_json_bytes(rebased)
    return rebased, array_outputs


def _stage_report_zh(evidence: Mapping[str, object]) -> bytes:
    records = evidence.get("case_records")
    hypotheses = evidence.get("hypotheses")
    if not isinstance(records, list) or not isinstance(hypotheses, list):
        raise ValueError("qualification evidence is incomplete for the Chinese report")
    comparisons = [
        row
        for name in ("convergence_rows", "sensitivity_rows")
        for row in evidence.get(name, [])
        if isinstance(row, Mapping)
    ]
    envelopes: dict[str, float | None] = {}
    for record in records:
        if not isinstance(record, Mapping) or not isinstance(record.get("case_id"), str):
            continue
        case_id = str(record["case_id"])
        principal = record.get("principal_track_id")
        expected_pairs = {
            ("mesh", "m1-medium", "m1-fine"),
            ("domain", "m1-fine", "d6-fine"),
        }
        if case_id in {"s1-slot-g0p10", "s1-ridge-equal-area"}:
            expected_pairs.add(("order", "m1-fine", "o2-fine"))
        if record.get("adaptive_kind") == "mesh":
            expected_pairs.add(("mesh", "m1-fine", "m1-ultrafine"))
        elif record.get("adaptive_kind") == "domain":
            expected_pairs.add(("domain", "d6-fine", "d8-fine"))
        values: dict[tuple[str, str, str], float] = {}
        if (
            record.get("conclusion") == "accepted"
            and record.get("principal_track_stable") is True
            and isinstance(principal, str)
            and principal
        ):
            for row in comparisons:
                label = (
                    str(row.get("comparison_kind", "mesh")),
                    str(row.get("left_level")),
                    str(row.get("right_level")),
                )
                if (
                    row.get("case_id") == case_id
                    and row.get("track_id") == principal
                    and label in expected_pairs
                    and row.get("delta_neff") is not None
                    and label not in values
                ):
                    values[label] = abs(float(row["delta_neff"]))
        envelopes[case_id] = (
            max((1e-4, *values.values()))
            if set(values) == expected_pairs
            else None
        )
    reliable = [
        (record["case_id"], track_id)
        for record in records
        if isinstance(record, Mapping)
        for track_id in record.get("reliable_returned_bound_track_ids", [])
    ]
    subspaces = [
        panel
        for panel in evidence.get("field_panels", [])
        if isinstance(panel, Mapping)
        and panel.get("role") == "degenerate-returned-subspace"
    ]
    lines = [
        "# S1 全矢量截面稳定性阶段报告",
        "",
        "## 1. 方程条件是什么",
        "",
        "本阶段求解均匀、各向同性、无色散、无吸收截面的全矢量 Maxwell 本征问题；开放边界由有限 Dirichlet 包层盒近似。证据范围限于预注册 shift-invert 返回窗。",
        "",
        "## 2. 8-mode 搜索窗与可靠轨道",
        "",
        "可靠性只授予本次 returned-eight-mode window 内通过 artifact、数值质量、双网格 overlap、identity 与适用稳定性门的 bound tracks；简并结果在 canonical individual 不可辨识时只保留稳定子空间与 multiplicity 证据。",
        "",
        "实际可靠轨道："
        + (
            "；".join(f"{case_id}/{track_id}" for case_id, track_id in reliable)
            if reliable
            else "无"
        )
        + "。",
        "",
        "实际可靠简并子空间："
        + (
            "；".join(
                f"{panel['case_id']}/{panel['track_id']} raw={panel['raw_mode_indices']}"
                for panel in subspaces
            )
            if subspaces
            else "无"
        )
        + "。",
        "",
        "## 3. n_eff、A_eff、confinement、TE 怎样变",
        "",
        "下列数值直接来自未四舍五入 comparison/gate evidence；空值表示该 canonical individual 不可辨识，不能由 raw scalar 补写。",
        "",
    ]
    for row in sorted(
        comparisons,
        key=lambda item: (
            str(item.get("case_id")),
            str(item.get("left_level")),
            str(item.get("right_level")),
            str(item.get("track_id")),
        ),
    ):
        lines.append(
            f"- {row.get('case_id')}/{row.get('track_id')} "
            f"{row.get('left_level')}→{row.get('right_level')}: "
            f"delta_neff={row.get('delta_neff')!r}; "
            f"field_overlap={row.get('field_overlap')!r}; "
            f"A_eff_relative_drift={row.get('effective_area_relative_drift')!r}; "
            f"confinement_drift={row.get('confinement_drift')!r}; "
            f"TE_fraction_drift={row.get('te_fraction_drift')!r}; "
            f"gate_pass={row.get('gate_pass')!r}"
        )
    lines.extend(
        [
            "",
            "## 4. 经验 sensitivity envelope",
            "",
            "每个可用 case 的保守经验 sensitivity envelope 仅由其 tracked principal 的全部适用原 comparison pair 与 rescue pair 的 abs(delta_neff) 形成，且下限为 0.0001；它不是严格误差上界。未 accepted 或 evidence 不全时显式记为 unavailable。",
        ]
    )
    for case_id in sorted(envelopes):
        value = envelopes[case_id]
        rendered = "unavailable" if value is None else repr(value)
        lines.append(f"- {case_id} 的经验 sensitivity envelope={rendered}")
    lines.extend(
        [
        "",
        "## 5. polygonalized geometry",
        "",
        "circle 与 ellipse 的结论只适用于 producer 实际离散出的 polygonalized geometry，不推广为解析曲线边界。",
        "",
        "## 6. 失败证据的类别",
        "",
        "measurement-invalid 表示数值/测量或 identity 无效；failed 表示程序/产物不完整；rejected-physics 只为 future independent physical gate 的 schema-only 状态，当前 S1 不用数值质量失败冒充真正独立物理门失败。",
        "",
        "实际失败分类与门：",
        "",
        ]
    )
    failures = [
        row
        for row in evidence.get("rejection_rows", [])
        if isinstance(row, Mapping)
    ]
    if failures:
        for row in sorted(
            failures,
            key=lambda item: (
                str(item.get("case_id")),
                str(item.get("gate")),
                str(item.get("track_id")),
            ),
        ):
            lines.append(
                f"- {row.get('case_id')}/{row.get('track_id')}: "
                f"status={row.get('status')}; gate={row.get('gate')}; "
                f"observed={row.get('observed')!r}; threshold={row.get('threshold')!r}; "
                f"reason={row.get('reason')}"
            )
    else:
        lines.append("- 无失败门。")
    lines.extend(
        [
        "",
        "## 7. requested-eight no-bound",
        "",
        "requested-eight no-bound 只说明全谱 coverage 不足，reason 为 spectral-coverage-insufficient-for-no-bound，不能称为稳定负物理结论。",
        "",
        "## 8. S0 只读结论与文献比较",
        "",
        "S0 结论只读；文献比较只来自 final-summary 的历史副本，当前树中原 literature matrix 不可用。",
        "",
        "## 9. Psi not reconstructed",
        "",
        "Psi not reconstructed；本阶段没有 source-weighted normalized modal reconstruction。",
        "",
        "## 10. raw FEM coefficient vectors unavailable",
        "",
        "raw FEM coefficient vectors unavailable；报告只使用已冻结的 sampled fields、scalar evidence 与 hash-bound diagnostics。",
        "",
        "## 假设结论",
        "",
        ]
    )
    for hypothesis in hypotheses:
        details = canonical_json_bytes(hypothesis).decode("utf-8")
        lines.append(
            f"- {hypothesis['hypothesis']}: {hypothesis['outcome']}; 证据={details}"
        )
    lines.extend(["", "## 七个 case 结论", ""])
    for record in sorted(records, key=lambda item: str(item["case_id"])):
        lines.append(
            f"- {record['case_id']} | {record['conclusion']} | {record['reason']} | "
            f"{record['evidence_level']} | principal={record.get('principal_track_id')} | "
            f"reliable={record.get('reliable_returned_bound_track_ids')}"
        )
    lines.append("")
    return "\n".join(lines).encode("utf-8")


def build_next_stage_decision(
    qualification: Mapping[str, object], report_id: str, created_at_utc: str
) -> dict[str, object]:
    """Build the sole exact final stage-decision payload; publication remains finalizer-only."""
    records = qualification.get("case_records")
    if not isinstance(records, list) or len(records) != len(CASE_IDS):
        raise ValueError("decision requires exactly seven case conclusions")
    normalized: list[dict[str, object]] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("decision case conclusion is not an object")
        conclusion = record.get("conclusion")
        evidence_level = record.get("evidence_level")
        if conclusion not in BUNDLE_STATUSES | {None}:
            raise ValueError("decision contains a status outside the closed seven-value set")
        if evidence_level not in {None, "screening", "converged", "numerically-qualified"}:
            raise ValueError("decision contains an invalid evidence level")
        if not isinstance(record.get("reason"), str) or not record["reason"]:
            raise ValueError("decision case reason must be explicit")
        normalized.append(
            {
                "case_id": record["case_id"],
                "conclusion": conclusion,
                "reason": record["reason"],
                "evidence_level": evidence_level,
            }
        )
    normalized.sort(key=lambda item: str(item["case_id"]).encode("utf-8"))
    if [record["case_id"] for record in normalized] != sorted(CASE_IDS):
        raise ValueError("decision case IDs are not the exact frozen seven")
    budget = qualification.get("budget")
    if not isinstance(budget, Mapping):
        raise ValueError("decision budget is missing")
    claims = budget.get("claims")
    confirmed = budget.get("confirmed_process_starts")
    indeterminate = budget.get("indeterminate_process_starts")
    retries = budget.get("retries")
    adaptive = budget.get("adaptive")
    remaining = budget.get("remaining")
    if (
        type(claims) is not int
        or not 0 <= claims <= HARD_LIMIT
        or type(confirmed) is not int
        or not 0 <= confirmed <= claims
        or type(indeterminate) is not int
        or not 0 <= indeterminate <= claims - confirmed
        or type(retries) is not int
        or not 0 <= retries <= RETRY_LIMIT
        or type(adaptive) is not int
        or not 0 <= adaptive <= ADAPTIVE_LIMIT
        or type(remaining) is not int
        or remaining != HARD_LIMIT - claims
    ):
        raise ValueError("decision budget violates a hard ceiling")
    lineage = qualification.get("lineage")
    lineage_valid = isinstance(lineage, Mapping) and lineage.get("status") == "passed"
    common_blocker = qualification.get("common_blocker")
    hypotheses = qualification.get("hypotheses")
    preflight_valid = qualification.get("preflight_status", "accepted") == "accepted"
    engine_records: list[dict[str, object]] = []
    by_case = {str(record["case_id"]): record for record in records}
    for normalized_record in normalized:
        source = by_case[str(normalized_record["case_id"])]
        raw_common = source.get("common_failure_evidence", ())
        if not isinstance(raw_common, Sequence) or isinstance(raw_common, (str, bytes)):
            raise ValueError("decision common failure evidence is not a sequence")
        common_objects = tuple(
            CommonFailureEvidence(
                str(item["case_id"]),
                str(item["common_failure_key"]),
                tuple(str(reason) for reason in item["triggering_reason_codes"]),
                tuple(dict(reference) for reference in item["source_refs"]),
            )
            for item in raw_common
        )
        engine_records.append(
            {
                **dict(source),
                "common_failure_evidence": common_objects,
                "termination_requested": qualification.get("termination_requested") is True,
                "anchor_mismatch": (
                    normalized_record["case_id"] == "s1-rectangle-anchor"
                    and isinstance(qualification.get("old_1c_comparison"), Mapping)
                    and qualification["old_1c_comparison"].get("passed") is False
                ),
            }
        )
    engine_records.append(
        {
            "stage_state": qualification.get("stage_state"),
            "claims_used": claims,
            "anchor_accepted": qualification.get("anchor_accepted") is True,
            "evidence_complete": qualification.get("evidence_complete") is True,
            "final_audit_complete": qualification.get("final_audit_complete") is True,
            "termination_requested": qualification.get("termination_requested") is True,
            "common_failure_evidence": (),
        }
    )
    stage_result = decide_stage(engine_records, preflight_valid and lineage_valid)
    decision = str(stage_result["decision"])
    blocker_reason = stage_result["blocker_reason"]
    if common_blocker is not None and blocker_reason != common_blocker:
        raise ValueError("stored common blocker disagrees with Task 7 stage reducer")
    payload = {
        "schema_version": 1,
        "kind": "progressive-s1-next-stage-decision",
        "campaign_id": qualification["campaign_id"],
        "report_id": report_id,
        "analysis_id": qualification["analysis_id"],
        "created_at_utc": created_at_utc,
        "decision": decision,
        "blocker_reason": blocker_reason,
        "case_conclusions": normalized,
        "budget": deepcopy(dict(budget)),
        "evidence": {
            "hypotheses": deepcopy(hypotheses),
            "common_blocker": common_blocker,
            "termination_requested": qualification.get("termination_requested") is True,
        },
        "recommendation_only": True,
        "s2_authorized": False,
    }
    return {
        **payload,
        "decision_id": f"s1dec-{_sha256(canonical_json_bytes(payload))}",
    }


def _svg_plot(
    title: str,
    x_label: str,
    y_label: str,
    rows: Sequence[Mapping[str, object]],
    gates: Sequence[Mapping[str, object]],
) -> bytes:
    """Render a deterministic projection of the actual comparison rows and gates."""
    ordered_rows = sorted(
        (dict(row) for row in rows),
        key=lambda row: canonical_json_bytes(row),
    )
    ordered_gates = sorted(
        (dict(gate) for gate in gates),
        key=lambda gate: canonical_json_bytes(gate),
    )
    metadata = html.escape(
        canonical_json_bytes({"rows": ordered_rows, "gates": ordered_gates}).decode(
            "utf-8"
        )
    )
    title_text, x_text, y_text = [
        html.escape(value) for value in (title, x_label, y_label)
    ]
    left, right, top, bottom = 86.0, 680.0, 62.0, 344.0
    values = [
        float(row["delta_neff"])
        for row in ordered_rows
        if isinstance(row.get("delta_neff"), (int, float))
        and math.isfinite(float(row["delta_neff"]))
    ]
    maximum = max(values, default=1.0)
    if maximum <= 0.0:
        maximum = 1.0
    span = max(1, len(ordered_rows) - 1)
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="420" '
        f'viewBox="0 0 720 420" role="img" aria-label="{title_text}">',
        f"<metadata>{metadata}</metadata>",
        '<rect width="720" height="420" fill="#fbfaf7"/>',
        f'<text x="360" y="34" text-anchor="middle" font-size="20">{title_text}</text>',
        f'<line x1="{left:g}" y1="{bottom:g}" x2="{right:g}" y2="{bottom:g}" stroke="#2d3748"/>',
        f'<line x1="{left:g}" y1="{top:g}" x2="{left:g}" y2="{bottom:g}" stroke="#2d3748"/>',
    ]
    points: list[str] = []
    for index, row in enumerate(ordered_rows):
        x = left + (right - left) * index / span
        value = row.get("delta_neff")
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            continue
        y = bottom - (bottom - top) * float(value) / maximum
        points.append(f"{x:.6f},{y:.6f}")
        passed = row.get("gate_pass") is True
        colour = "#176b87" if passed else "#b33a3a"
        label = html.escape(
            f"{row.get('case_id')} {row.get('track_id')} "
            f"{row.get('left_level')}→{row.get('right_level')}; "
            f"|Δn_eff|={float(value)!r}; overlap={row.get('field_overlap')!r}; "
            f"gate={'pass' if passed else 'fail'}"
        )
        elements.extend(
            [
                f'<circle cx="{x:.6f}" cy="{y:.6f}" r="5" fill="{colour}"><title>{label}</title></circle>',
                f'<text x="{x:.6f}" y="{bottom + 16:g}" text-anchor="middle" font-size="9">{index + 1}</text>',
            ]
        )
    if len(points) > 1:
        elements.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="#176b87" stroke-width="2"/>'
        )
    elements.extend(
        [
            f'<text x="383" y="390" text-anchor="middle">{x_text}</text>',
            f'<text x="24" y="203" text-anchor="middle" transform="rotate(-90 24 203)">{y_text}</text>',
            f'<text x="360" y="368" text-anchor="middle" font-size="12">{len(ordered_rows)} observed comparisons; blue=gate pass, red=gate fail</text>',
            "</svg>",
        ]
    )
    return ("\n".join(elements) + "\n").encode("utf-8")


def _field_panel(record: Mapping[str, object]) -> bytes:
    """Render the downsampled electric intensity stored in qualification evidence."""
    case_id = str(record["case_id"])
    x_values = record.get("x_um")
    y_values = record.get("y_um")
    intensities = record.get("normalized_electric_intensity")
    if (
        not isinstance(x_values, list)
        or not isinstance(y_values, list)
        or not isinstance(intensities, list)
        or len(intensities) != len(y_values)
        or any(not isinstance(row, list) or len(row) != len(x_values) for row in intensities)
        or not x_values
        or not y_values
    ):
        raise ValueError("qualification field panel grid is invalid")
    caption = html.escape(
        f"{case_id}: {record.get('status')} / {record.get('evidence_level')}; "
        f"{record.get('role')}; {record.get('level_id')}; {record.get('track_id')}; "
        f"raw modes {record.get('raw_mode_indices')}"
    )
    metadata = html.escape(canonical_json_bytes(dict(record)).decode("utf-8"))
    plot_x, plot_y, width, height = 92.0, 62.0, 500.0, 330.0
    cell_width = width / len(x_values)
    cell_height = height / len(y_values)
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480" viewBox="0 0 640 480" role="img">',
        f"<metadata>{metadata}</metadata>",
        '<rect width="640" height="480" fill="#f7f4ee"/>',
    ]
    for row_index, row in enumerate(intensities):
        for column_index, value in enumerate(row):
            intensity = float(value)
            if not math.isfinite(intensity) or intensity < 0.0 or intensity > 1.0 + 1e-12:
                raise ValueError("qualification field panel intensity is invalid")
            bounded = min(1.0, intensity)
            red = round(28 + 219 * bounded)
            green = round(78 + 77 * bounded)
            blue = round(105 - 62 * bounded)
            elements.append(
                f'<rect x="{plot_x + column_index * cell_width:.6f}" '
                f'y="{plot_y + row_index * cell_height:.6f}" '
                f'width="{cell_width + 0.01:.6f}" height="{cell_height + 0.01:.6f}" '
                f'fill="#{red:02x}{green:02x}{blue:02x}"/>'
            )
    elements.extend(
        [
            f'<rect x="{plot_x:g}" y="{plot_y:g}" width="{width:g}" height="{height:g}" fill="none" stroke="#222"/>',
            f'<text x="{plot_x:g}" y="410" text-anchor="start" font-size="11">{float(x_values[0]):g}</text>',
            f'<text x="{plot_x + width:g}" y="410" text-anchor="end" font-size="11">{float(x_values[-1]):g}</text>',
            f'<text x="342" y="450" text-anchor="middle">x (µm)</text>',
            f'<text x="24" y="228" text-anchor="middle" transform="rotate(-90 24 228)">y (µm), {float(y_values[0]):g}…{float(y_values[-1]):g}</text>',
            f'<text x="320" y="34" text-anchor="middle" font-size="12">{caption}</text>',
            "</svg>",
        ]
    )
    return ("\n".join(elements) + "\n").encode("utf-8")


def _analysis_visual_payloads(evidence: Mapping[str, object]) -> dict[str, bytes]:
    convergence = evidence.get("convergence_rows")
    sensitivity = evidence.get("sensitivity_rows")
    gates = evidence.get("gate_records")
    panels = evidence.get("field_panels")
    if not isinstance(convergence, list) or not isinstance(sensitivity, list):
        raise ValueError("qualification comparison rows are invalid for plots")
    if not isinstance(gates, list) or not isinstance(panels, list):
        raise ValueError("qualification gates or field panels are invalid")

    def matching_gates(rows: Sequence[Mapping[str, object]]) -> list[Mapping[str, object]]:
        identities = {
            (
                row.get("case_id"),
                row.get("left_level"),
                row.get("right_level"),
                row.get("track_id"),
            )
            for row in rows
        }
        return [
            gate
            for gate in gates
            if isinstance(gate, Mapping)
            and (
                gate.get("case_id"),
                gate.get("left_level"),
                gate.get("right_level"),
                gate.get("track_id"),
            )
            in identities
        ]

    plot_rows: dict[str, list[Mapping[str, object]]] = {
        "convergence": [row for row in convergence if isinstance(row, Mapping)],
        "domain": [
            row
            for row in sensitivity
            if isinstance(row, Mapping) and row.get("comparison_kind") == "domain"
        ],
        "order": [
            row
            for row in sensitivity
            if isinstance(row, Mapping) and row.get("comparison_kind") == "order"
        ],
        "adaptive": [
            row
            for row in sensitivity
            if isinstance(row, Mapping)
            and row.get("right_level") in {"m1-ultrafine", "d8-fine"}
        ],
    }
    outputs = {
        "plots/convergence.svg": _svg_plot(
            "Mesh convergence",
            "observed comparison",
            "|Δn_eff|",
            plot_rows["convergence"],
            matching_gates(plot_rows["convergence"]),
        ),
        "plots/domain-sensitivity.svg": _svg_plot(
            "Domain sensitivity",
            "observed domain comparison",
            "|Δn_eff|",
            plot_rows["domain"],
            matching_gates(plot_rows["domain"]),
        ),
        "plots/order-sensitivity.svg": _svg_plot(
            "Order sensitivity",
            "observed order comparison",
            "|Δn_eff|",
            plot_rows["order"],
            matching_gates(plot_rows["order"]),
        ),
        "plots/adaptive-sensitivity.svg": _svg_plot(
            "Adaptive sensitivity",
            "observed adaptive comparison",
            "|Δn_eff|",
            plot_rows["adaptive"],
            matching_gates(plot_rows["adaptive"]),
        ),
    }
    atlas = [
        "# S1 field atlas",
        "",
        "Panels below project the sampled normalized electric intensity in qualification evidence.",
        "",
    ]
    records = evidence.get("case_records")
    if not isinstance(records, list):
        raise ValueError("qualification case records are invalid for the field atlas")
    for record in sorted(records, key=lambda item: str(item["case_id"])):
        case_id = str(record["case_id"])
        status = record["conclusion"]
        level = record["evidence_level"]
        caption_line = f"{case_id}: {status} / {level}"
        atlas.extend([f"## {caption_line}", ""])
        case_panels = sorted(
            (
                panel
                for panel in panels
                if isinstance(panel, Mapping) and panel.get("case_id") == case_id
            ),
            key=lambda panel: str(panel.get("role")),
        )
        for panel in case_panels:
            role = str(panel.get("role"))
            suffix = (
                "principal"
                if role == "principal-returned-track"
                else "degenerate-subspace"
            )
            relative = f"plots/fields/{case_id}-{suffix}.svg"
            outputs[relative] = _field_panel(panel)
            atlas.extend(
                [
                    f"![{case_id} {role}]({relative})",
                    "",
                    f"track/subspace: `{panel.get('track_id')}`; raw modes: `{panel.get('raw_mode_indices')}`; level: `{panel.get('level_id')}`",
                    "",
                ]
            )
        if not case_panels:
            atlas.extend(["No sampled reliable track/subspace panel is available.", ""])
    outputs["field-atlas.md"] = ("\n".join(atlas) + "\n").encode("utf-8")
    return outputs


def _publish_analysis(
    campaign_root: Path,
    seed: Mapping[str, object],
    outputs: Mapping[str, object],
    *,
    selection_builder: Callable[[Mapping[str, object]], Mapping[str, object]] | None = None,
) -> Path:
    created = str(seed["created_at_utc"])
    analysis_id = f"s1a-{_compact_utc(created)}-{_sha256(canonical_json_bytes(seed))}"
    target = campaign_root / "analyses" / analysis_id
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"immutable analysis root already exists: {target}")
    quarantine = Path(tempfile.mkdtemp(prefix=".s1-analysis-quarantine-", dir=campaign_root.parent))
    try:
        output_refs: list[dict[str, object]] = []
        for relative, value in sorted(outputs.items(), key=lambda item: item[0].encode("utf-8")):
            data = bytes(value) if isinstance(value, bytes) else canonical_json_bytes(value)
            _write_bytes(quarantine / relative, data)
            output_refs.append(
                file_ref_from_bytes(f"analyses/{analysis_id}/{relative}", data)
            )
        manifest = {
            "schema_version": 1,
            "kind": "progressive-s1-analysis-manifest",
            "campaign_id": seed["campaign_id"],
            "analysis_id": analysis_id,
            "analysis_seed": deepcopy(dict(seed)),
            "output_inventory": output_refs,
        }
        manifest_bytes = canonical_json_bytes(manifest)
        _write_bytes(quarantine / "analysis-manifest.json", manifest_bytes)
        if selection_builder is not None:
            manifest_ref = file_ref_from_bytes(
                f"analyses/{analysis_id}/analysis-manifest.json", manifest_bytes
            )
            _write_json(
                quarantine / "adaptive-selection.json", selection_builder(manifest_ref)
            )
        _fsync_tree(quarantine)
        _rename_directory_noreplace(quarantine, target)
        _fsync_directory(target.parent)
    finally:
        if quarantine.exists():
            shutil.rmtree(quarantine)
    return target


def analyse_campaign(
    campaign_root: Path,
    preflight_root: Path,
    scope: str,
    case_id: str | None = None,
    parent_analysis_root: Path | None = None,
    case_analysis_roots: Sequence[Path] = (),
) -> Path:
    """Publish one immutable, explicitly parented analysis snapshot without a solve."""
    root = Path(campaign_root).resolve(strict=True)
    if scope not in {"anchor", "case", "fixed", "complete"}:
        raise ValueError("analysis scope is invalid")
    if (scope == "case") is not (isinstance(case_id, str) and case_id in CASE_IDS):
        raise ValueError("scope=case requires case_id and other scopes forbid case_id")
    if scope == "case" and case_id == "s1-rectangle-anchor":
        raise ValueError("rectangle evidence is carried only by the anchor analysis")
    with _exclusive_lock(root / "ledger/run.lock"):
        _require_nonterminal(root)
        manifest, preflight, _ = _validate_preflight(
            root, preflight_root, require_accepted=False
        )
        ledger = _validated_ledger(root)
        _ensure_finished(ledger)
        termination_record, termination_ref = _validated_termination_request(
            root, file_ref(root, Path(preflight_root) / "preflight-report.json"), ledger
        )
        accepted_preflight = preflight["status"] == "accepted"
        plan = (
            _invocation_plan(root, manifest)
            if accepted_preflight
            else {"mandatory": [], "adaptive_templates": []}
        )
        parent_ref: dict[str, object] | None = None
        case_refs: list[dict[str, object]] = []
        parent_manifest: dict[str, object] | None = None
        selection_ref: dict[str, object] | None = None
        anchor_slots = [slot for slot in ledger if slot["claim"].get("phase") == "anchor"]
        anchor_early = _anchor_has_terminal_failure(ledger)

        if not accepted_preflight:
            if scope != "complete" or parent_analysis_root is not None or case_analysis_roots:
                raise ValueError("blocked preflight only permits parentless complete analysis")
        elif scope == "anchor":
            if parent_analysis_root is not None or case_analysis_roots:
                raise ValueError("anchor analysis forbids analysis parents")
            if termination_record is None and not anchor_early and len(anchor_slots) != 4:
                raise ValueError("anchor analysis requires a mechanically terminal anchor")
        elif scope == "case":
            if parent_analysis_root is not None or case_analysis_roots:
                raise ValueError("case analysis forbids analysis parent arguments")
            required = _required_main_case_ids(ledger, plan)
            if case_id not in required:
                raise ValueError("case analysis requires a terminal main d6 finish")
        elif scope == "fixed":
            if termination_record is not None:
                raise ValueError("fixed analysis is forbidden after termination")
            if parent_analysis_root is None:
                raise ValueError("fixed analysis requires the accepted anchor parent")
            parent_ref, _ = _validate_anchor_analysis(
                root, parent_analysis_root, ledger
            )
            parent_manifest = _strict_json_object(
                validate_file_ref(root, parent_ref), "fixed anchor parent"
            )
            main_first = _first_attempt_slots(ledger, "main")
            expected_main = [
                str(entry["planned_id"])
                for entry in plan["mandatory"]
                if isinstance(entry, Mapping) and entry.get("phase") == "main"
            ]
            if set(main_first) != set(expected_main) or any(
                "finish" not in main_first[item] for item in expected_main
            ):
                raise ValueError("fixed analysis requires every mandatory main finish")
            if any(slot["claim"].get("phase") == "adaptive" for slot in ledger):
                raise ValueError("fixed analysis is forbidden after the first adaptive claim")
            events = [event for slot in ledger for event in slot.values()]
            if _eligible_retry_ids(plan, ledger, "main") and count_retry_claims(events) < RETRY_LIMIT:
                raise ValueError("fixed analysis requires the deterministic main retry sweep")
            case_refs, common_records, rooted_ids = _validated_case_root_set(
                root, case_analysis_roots, ledger, plan
            )
            blocker = _phase_common_blocker(
                root,
                ledger,
                plan,
                common_records,
                frozenset(rooted_ids),
                partial_phase="main",
            )
            if blocker is not None:
                raise ValueError(f"fixed analysis refuses common blocker: {blocker}")
        else:
            if not accepted_preflight:
                pass
            elif not any(slot["claim"].get("phase") == "main" for slot in ledger):
                if parent_analysis_root is None:
                    raise ValueError("anchor-terminal complete analysis requires its explicit parent")
                parent_manifest, parent_ref, parent_decision = _generic_anchor_parent(
                    root, parent_analysis_root, ledger
                )
                if case_analysis_roots:
                    raise ValueError("anchor-terminal complete analysis forbids case roots")
                if termination_record is None and not anchor_early:
                    raise ValueError("complete analysis revalidation found no early terminal anchor")
                if parent_decision["main_enabled"] is True:
                    raise ValueError("early-terminal anchor parent unexpectedly enables main")
            else:
                if parent_analysis_root is None:
                    raise ValueError("complete analysis requires an explicit parent")
                raw_parent = _strict_json_object(
                    Path(parent_analysis_root) / "analysis-manifest.json", "complete parent"
                )
                raw_seed = raw_parent.get("analysis_seed")
                raw_scope = raw_seed.get("scope") if isinstance(raw_seed, Mapping) else None
                parent_scope = raw_scope.get("kind") if isinstance(raw_scope, Mapping) else None
                if parent_scope == "anchor":
                    parent_ref, _ = _validate_anchor_analysis(
                        root, parent_analysis_root, ledger
                    )
                    parent_manifest = raw_parent
                    case_refs, common_records, rooted_ids = _validated_case_root_set(
                        root, case_analysis_roots, ledger, plan
                    )
                    blocker = _phase_common_blocker(
                        root,
                        ledger,
                        plan,
                        common_records,
                        frozenset(rooted_ids),
                        partial_phase="main",
                    )
                    if (
                        termination_record is None
                        and len(ledger) < HARD_LIMIT
                        and blocker is None
                    ):
                        raise ValueError("partial-main complete analysis has no terminal reason")
                elif parent_scope == "fixed":
                    if case_analysis_roots:
                        raise ValueError("fixed-parent complete analysis forbids case roots")
                    parent_manifest, parent_path = _validate_analysis_manifest(
                        root, parent_analysis_root, "fixed"
                    )
                    parent_ref = file_ref(root, parent_path)
                    selection_path = Path(parent_analysis_root) / "adaptive-selection.json"
                    selection, exact_fixed, selected = _validate_adaptive_selection(
                        root, selection_path, ledger, plan
                    )
                    if exact_fixed != parent_ref:
                        raise ValueError("complete analysis fixed/selection parent mismatch")
                    selection_ref = file_ref(root, selection_path)
                    first = _first_attempt_slots(ledger, "adaptive")
                    selected_ids = [str(item["planned_id"]) for item in selected]
                    terminal = set(first) == set(selected_ids) and all(
                        "finish" in first[item] for item in selected_ids
                    )
                    events = [event for slot in ledger for event in slot.values()]
                    retries_done = not _eligible_retry_ids(
                        plan, ledger, "adaptive", selected
                    ) or count_retry_claims(events) >= RETRY_LIMIT
                    if termination_record is None and len(ledger) < HARD_LIMIT and not (
                        terminal and retries_done
                    ):
                        raise ValueError("fixed-parent complete analysis is not terminal")
                else:
                    raise ValueError("complete analysis parent must be anchor or fixed scope")

        created = _utc_now()
        source_inventory = _analysis_source_refs(
            root,
            Path(preflight_root).resolve(strict=True),
            ledger,
            parent_manifest=parent_ref,
            case_manifests=case_refs,
            termination_request=termination_ref,
            case_id=case_id if scope == "case" else None,
            blocked_preflight=not accepted_preflight,
            selection=selection_ref,
        )
        _, analysis_code_inventory = _clean_runtime_snapshot("analysis")
        seed = {
            "schema_version": 1,
            "kind": "progressive-s1-analysis-seed",
            "campaign_id": manifest["campaign_id"],
            "created_at_utc": created,
            "scope": {"kind": scope, "case_id": case_id},
            "parent_analysis_manifest": parent_ref,
            "termination_request": termination_ref,
            "analysis_code_inventory": analysis_code_inventory,
            "source_inventory": source_inventory,
        }
        analysis_id = f"s1a-{_compact_utc(created)}-{_sha256(canonical_json_bytes(seed))}"
        qualification, array_outputs = _qualification_evidence(
            root,
            manifest,
            preflight,
            analysis_id,
            scope,
            case_id,
            ledger,
            plan,
            termination_record is not None,
            accepted_preflight,
        )
        outputs: dict[str, object] = {
            "qualification-evidence.json": qualification,
            **array_outputs,
        }
        outputs.update(render_csv_projections(qualification))
        if scope == "complete":
            outputs.update(_analysis_visual_payloads(qualification))
            outputs["stage-report-zh.md"] = _stage_report_zh(qualification)
        selection_builder = None
        if scope == "anchor":
            bundles_accepted = len(anchor_slots) == 4 and all(
                "finish" in slot
                and slot["finish"].get("producer_status") == "accepted"
                and slot["finish"].get("bundle_status") == "accepted"
                for slot in anchor_slots
            )
            anchor_record = next(
                record
                for record in qualification["case_records"]
                if record["case_id"] == "s1-rectangle-anchor"
            )
            anchor_accepted = (
                bundles_accepted and anchor_record["conclusion"] == "accepted"
            )
            comparison = deepcopy(qualification["old_1c_comparison"])
            decision_payload = {
                "schema_version": 1,
                "kind": "progressive-s1-anchor-decision",
                "campaign_id": manifest["campaign_id"],
                "analysis_id": analysis_id,
                "case_id": "s1-rectangle-anchor",
                "conclusion": anchor_record["conclusion"],
                "reason_code": (
                    "all-anchor-gates-passed"
                    if anchor_accepted
                    else anchor_record["reason"]
                ),
                "gate_record_refs": [
                    file_ref_from_bytes(
                        f"analyses/{analysis_id}/qualification-evidence.json",
                        canonical_json_bytes(qualification),
                    )
                ],
                "old_1c_comparison": comparison,
                "claims_used": len(anchor_slots),
                "main_enabled": anchor_accepted,
            }
            outputs["anchor-decision.json"] = {
                **decision_payload,
                "decision_id": f"s1ad-{_sha256(canonical_json_bytes(decision_payload))}",
            }
        elif scope == "fixed":
            selection_builder = lambda analysis_manifest_ref: _adaptive_selection_payload(
                root,
                manifest,
                plan,
                qualification["adaptive_selection_basis"],
                created,
                analysis_id,
                analysis_manifest_ref,
            )
        return _publish_analysis(
            root,
            seed,
            outputs,
            selection_builder=selection_builder,
        )


def _complete_analysis_evidence(
    campaign_root: Path, analysis_root: Path
) -> tuple[
    dict[str, object],
    Path,
    dict[str, object],
    dict[str, object],
    list[dict[str, dict[str, object]]],
    dict[str, bytes],
]:
    """Independently revalidate a complete analysis and recompute its qualification payload."""
    manifest, manifest_path = _validate_analysis_manifest(
        campaign_root, analysis_root, "complete"
    )
    seed = _analysis_seed(manifest)
    preflight_root = campaign_root / "preflight/authoritative"
    campaign_manifest, preflight, _ = _validate_preflight(
        campaign_root, preflight_root, require_accepted=False
    )
    ledger = _validated_ledger(campaign_root)
    _ensure_finished(ledger)
    _, termination_ref = _validated_termination_request(
        campaign_root,
        file_ref(campaign_root, preflight_root / "preflight-report.json"),
        ledger,
    )
    if seed.get("termination_request") != termination_ref:
        raise ValueError("complete analysis has stale termination request presence/hash")
    source_inventory = _analysis_source_inventory(campaign_root, manifest)
    source_identities = {canonical_json_bytes(reference) for reference in source_inventory}
    required_sources = [
        file_ref(campaign_root, campaign_root / "campaign-manifest.json"),
        file_ref(campaign_root, preflight_root / "preflight-report.json"),
        file_ref(campaign_root, preflight_root / "preflight-authority.json"),
        *[
            _event_ref(campaign_root, event)
            for slot in ledger
            for event in slot.values()
        ],
    ]
    if termination_ref is not None:
        required_sources.append(termination_ref)
    if any(canonical_json_bytes(reference) not in source_identities for reference in required_sources):
        raise ValueError("complete analysis is stale at the current immutable ledger/source tail")

    accepted_preflight = preflight.get("status") == "accepted"
    plan = (
        _invocation_plan(campaign_root, campaign_manifest)
        if accepted_preflight
        else {"mandatory": [], "adaptive_templates": []}
    )
    parent_ref = seed.get("parent_analysis_manifest")
    if not accepted_preflight:
        if parent_ref is not None or ledger:
            raise ValueError("blocked-preflight complete analysis has an invalid parent/ledger")
    else:
        if not isinstance(parent_ref, Mapping):
            raise ValueError("accepted complete analysis lacks an explicit parent")
        parent_path = validate_file_ref(campaign_root, parent_ref)
        parent = _strict_json_object(parent_path, "complete analysis parent")
        parent_seed = _analysis_seed(parent)
        parent_scope = parent_seed.get("scope")
        parent_kind = parent_scope.get("kind") if isinstance(parent_scope, Mapping) else None
        main_present = any(slot["claim"].get("phase") == "main" for slot in ledger)
        if parent_kind == "anchor" and not main_present:
            _, exact_ref, decision = _generic_anchor_parent(
                campaign_root, parent_path.parent, ledger
            )
            if exact_ref != parent_ref or decision.get("main_enabled") is True:
                raise ValueError("complete anchor-terminal parent is not exact")
            if termination_ref is None and not _anchor_has_terminal_failure(ledger):
                raise ValueError("complete anchor-terminal predicate is no longer true")
        elif parent_kind == "anchor" and main_present:
            exact_ref, _ = _validate_anchor_analysis(
                campaign_root, parent_path.parent, ledger
            )
            if exact_ref != parent_ref:
                raise ValueError("complete partial-main anchor parent is not exact")
            case_roots: list[Path] = []
            for reference in source_inventory:
                if not str(reference.get("relative_path", "")).endswith(
                    "/analysis-manifest.json"
                ):
                    continue
                candidate_path = validate_file_ref(campaign_root, reference)
                candidate = _strict_json_object(candidate_path, "complete case parent candidate")
                candidate_scope = _analysis_seed(candidate).get("scope")
                if isinstance(candidate_scope, Mapping) and candidate_scope.get("kind") == "case":
                    case_roots.append(candidate_path.parent)
            case_roots.sort(
                key=lambda path: str(
                    _analysis_seed(_strict_json_object(path / "analysis-manifest.json", "case parent"))[
                        "scope"
                    ]["case_id"]
                ).encode("utf-8")
            )
            _, common_records, rooted_ids = _validated_case_root_set(
                campaign_root, case_roots, ledger, plan
            )
            blocker = _phase_common_blocker(
                campaign_root,
                ledger,
                plan,
                common_records,
                frozenset(rooted_ids),
                partial_phase="main",
            )
            if termination_ref is None and len(ledger) < HARD_LIMIT and blocker is None:
                raise ValueError("complete partial-main terminal predicate is no longer true")
        elif parent_kind == "fixed":
            fixed, fixed_path = _validate_analysis_manifest(
                campaign_root, parent_path.parent, "fixed"
            )
            exact_ref = file_ref(campaign_root, fixed_path)
            if exact_ref != parent_ref:
                raise ValueError("complete fixed parent is not exact")
            selection_path = fixed_path.parent / "adaptive-selection.json"
            _, _, selected = _validate_adaptive_selection(
                campaign_root, selection_path, ledger, plan
            )
            fixed_sources = _analysis_source_inventory(campaign_root, fixed)
            fixed_identities = {canonical_json_bytes(reference) for reference in fixed_sources}
            for slot in ledger:
                if slot["claim"].get("phase") == "adaptive":
                    continue
                for event in slot.values():
                    if canonical_json_bytes(_event_ref(campaign_root, event)) not in fixed_identities:
                        raise ValueError("complete fixed parent is stale at the main ledger tail")
            first = _first_attempt_slots(ledger, "adaptive")
            selected_ids = [str(record["planned_id"]) for record in selected]
            selected_terminal = set(first) == set(selected_ids) and all(
                "finish" in first[planned_id] for planned_id in selected_ids
            )
            events = [event for slot in ledger for event in slot.values()]
            retries_done = not _eligible_retry_ids(
                plan, ledger, "adaptive", selected
            ) or count_retry_claims(events) >= RETRY_LIMIT
            if termination_ref is None and len(ledger) < HARD_LIMIT and not (
                selected_terminal and retries_done
            ):
                raise ValueError("complete fixed-parent terminal predicate is no longer true")
        else:
            raise ValueError("complete analysis has an invalid parent scope")

    expected, expected_arrays = _qualification_evidence(
        campaign_root,
        campaign_manifest,
        preflight,
        str(manifest["analysis_id"]),
        "complete",
        None,
        ledger,
        plan,
        termination_ref is not None,
        accepted_preflight,
    )
    qualification_path = Path(analysis_root).resolve(strict=True) / "qualification-evidence.json"
    qualification = _strict_json_object(qualification_path, "qualification evidence")
    if qualification != expected:
        raise ValueError("qualification evidence does not match independent recomputation")
    expected_payloads: dict[str, bytes] = {
        "qualification-evidence.json": canonical_json_bytes(expected),
        **expected_arrays,
        **render_csv_projections(qualification),
        **_analysis_visual_payloads(qualification),
        "stage-report-zh.md": _stage_report_zh(qualification),
    }
    output_refs = manifest["output_inventory"]
    for relative, expected_bytes in expected_payloads.items():
        path = Path(analysis_root).resolve(strict=True) / relative
        if path.read_bytes() != expected_bytes or file_ref(campaign_root, path) not in output_refs:
            raise ValueError(f"analysis projection does not match authoritative JSON: {relative}")
    report_payloads = {
        relative: data
        for relative, data in expected_payloads.items()
        if relative != "artifact-inventory.csv"
    }
    return manifest, manifest_path, qualification, preflight, ledger, report_payloads


def _analysis_chain_inventory(
    campaign_root: Path, initial_manifest: Mapping[str, object]
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    files: list[Mapping[str, object]] = []
    sources: list[Mapping[str, object]] = []
    queue = [dict(initial_manifest)]
    visited: set[bytes] = set()
    while queue:
        reference = queue.pop(0)
        identity = canonical_json_bytes(reference)
        if identity in visited:
            continue
        visited.add(identity)
        path = validate_file_ref(campaign_root, reference)
        record = _strict_json_object(path, "analysis-chain manifest")
        seed = _analysis_seed(record)
        scope = seed.get("scope")
        kind = scope.get("kind") if isinstance(scope, Mapping) else None
        validated, exact_path = _validate_analysis_manifest(
            campaign_root, path.parent, str(kind)
        )
        exact_ref = file_ref(campaign_root, exact_path)
        if exact_ref != reference:
            raise ValueError("analysis-chain manifest ref is not exact")
        files.append(exact_ref)
        files.extend(validated["output_inventory"])
        source_inventory = _analysis_source_inventory(campaign_root, validated)
        files.extend(source_inventory)
        sources.extend(seed["analysis_code_inventory"])
        for nested in source_inventory:
            if str(nested.get("relative_path", "")).endswith("/analysis-manifest.json"):
                queue.append(nested)
    return _canonical_file_ref_inventory(campaign_root, files), [dict(item) for item in sources]


def _campaign_file_inventories(
    campaign_root: Path,
    analysis_manifest_ref: Mapping[str, object],
    report_file_refs: Sequence[Mapping[str, object]],
    report_code_inventory: Sequence[Mapping[str, object]],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    manifest = _validated_manifest(campaign_root)
    ledger = _validated_ledger(campaign_root)
    files: list[Mapping[str, object]] = [
        file_ref(campaign_root, campaign_root / "campaign-manifest.json"),
        *manifest["campaign_seed"]["frozen_input_inventory"],
    ]
    analysis_files, analysis_sources = _analysis_chain_inventory(
        campaign_root, analysis_manifest_ref
    )
    files.extend(analysis_files)
    for slot in ledger:
        for event in slot.values():
            files.append(_event_ref(campaign_root, event))
            files.extend(_file_refs_in(event))
        finish = slot.get("finish")
        published = finish.get("published_bundle") if isinstance(finish, Mapping) else None
        bundle_ref = published.get("manifest") if isinstance(published, Mapping) else None
        if isinstance(bundle_ref, Mapping):
            directory = published.get("directory")
            if not isinstance(directory, Mapping):
                raise ValueError("published bundle has no directory reference")
            bundle_root = campaign_root / str(directory["relative_path"])
            members = validate_bundle_file_inventory(bundle_root)
            for name in sorted(members, key=lambda item: item.encode("utf-8")):
                files.append(file_ref(campaign_root, bundle_root / name))
        reason = finish.get("reason_code") if isinstance(finish, Mapping) else None
        if isinstance(reason, str) and ANCHOR_AUDIT_MARKER in reason:
            _, encoded = reason.split(ANCHOR_AUDIT_MARKER, 1)
            files.append(json.loads(encoded))
    sources: list[Mapping[str, object]] = [
        *manifest["campaign_seed"]["campaign_code_inventory"],
        *analysis_sources,
        *report_code_inventory,
    ]
    for relative in ("solver-source-inventory.json", "background-source-inventory.json"):
        record = _strict_json_object(campaign_root / relative, relative)
        nested = record.get("sources")
        if not isinstance(nested, list):
            raise ValueError(f"{relative} has no source inventory")
        sources.extend(nested)
    bases = {key: Path(str(value)) for key, value in manifest["source_bases"].items()}
    unique_sources: dict[bytes, dict[str, object]] = {}
    for reference in sources:
        validate_source_ref(reference, bases)
        unique_sources[canonical_json_bytes(reference)] = dict(reference)
    ordered_sources = sorted(
        unique_sources.values(),
        key=lambda item: (
            str(item["base_role"]).encode("utf-8"),
            str(item["path"]).encode("utf-8"),
        ),
    )
    frozen_files = _canonical_file_ref_inventory(campaign_root, files)
    pending_by_path = {str(reference["relative_path"]): reference for reference in frozen_files}
    for reference in report_file_refs:
        exact = _require_exact_keys(reference, FILE_REF_KEYS, "pending report FileRef")
        relative = str(exact["relative_path"])
        if (
            not relative.startswith("reports/authoritative/")
            or Path(relative).is_absolute()
            or ".." in Path(relative).parts
            or type(exact["bytes"]) is not int
            or exact["bytes"] < 0
            or not isinstance(exact["sha256"], str)
            or len(exact["sha256"]) != 64
        ):
            raise ValueError("pending report FileRef is invalid")
        pending_by_path[relative] = dict(exact)
    ordered_files = [
        pending_by_path[path]
        for path in sorted(pending_by_path, key=lambda item: item.encode("utf-8"))
    ]
    return ordered_files, ordered_sources


def _report_ref(relative: str, data: bytes) -> dict[str, object]:
    return file_ref_from_bytes(f"reports/authoritative/{relative}", data)


def _artifact_inventory_bytes(
    payloads: Mapping[str, bytes], analysis_manifest_ref: Mapping[str, object]
) -> bytes:
    rows = []
    for relative, data in sorted(payloads.items(), key=lambda item: item[0].encode("utf-8")):
        role = "readable-projection"
        if relative == "qualification-evidence.json":
            role = "authoritative-qualification"
        elif relative == "next-stage-decision.json":
            role = "authoritative-stage-decision"
        elif relative == "stage-report-zh.md":
            role = "physical-report-zh"
        elif relative == "field-atlas.md":
            role = "field-atlas"
        elif relative.endswith(".svg"):
            role = "evidence-derived-plot"
        rows.append(
            {
                "relative_path": relative,
                "bytes": len(data),
                "sha256": _sha256(data),
                "physical_role": role,
                "parent_manifest_path": analysis_manifest_ref["relative_path"],
                "parent_manifest_sha256": analysis_manifest_ref["sha256"],
            }
        )
    return _csv_projection(REPORT_CSV_COLUMNS["artifact-inventory.csv"], rows)


def finalize_campaign(campaign_root: Path, analysis_root: Path) -> Path:
    """Atomically publish the sole authoritative report from one validated complete parent."""
    root = Path(campaign_root).resolve(strict=True)
    target = root / "reports/authoritative"
    with _exclusive_lock(root / "ledger/run.lock"):
        _require_nonterminal(root)
        (
            manifest,
            analysis_manifest_path,
            qualification,
            _,
            _,
            analysis_payloads,
        ) = _complete_analysis_evidence(
            root, analysis_root
        )
        created = _utc_now()
        analysis_manifest_ref = file_ref(root, analysis_manifest_path)
        _, report_code_inventory = _clean_runtime_snapshot("report finalization")
        report_seed = {
            "schema_version": 1,
            "kind": "progressive-s1-report-seed",
            "campaign_id": manifest["campaign_id"],
            "created_at_utc": created,
            "analysis_id": manifest["analysis_id"],
            "analysis_manifest": analysis_manifest_ref,
            "report_code_inventory": report_code_inventory,
        }
        report_id = f"s1r-{_compact_utc(created)}-{_sha256(canonical_json_bytes(report_seed))}"
        target.parent.mkdir(parents=True, exist_ok=True)
        _fsync_directory(target.parent)
        quarantine = Path(tempfile.mkdtemp(prefix=".s1-report-quarantine-", dir=root.parent))
        try:
            payloads = dict(analysis_payloads)
            decision = build_next_stage_decision(qualification, report_id, created)
            payloads["next-stage-decision.json"] = canonical_json_bytes(decision)
            for relative, data in sorted(payloads.items(), key=lambda item: item[0].encode("utf-8")):
                _write_bytes(quarantine / relative, data)
            artifact_bytes = _artifact_inventory_bytes(payloads, analysis_manifest_ref)
            _write_bytes(quarantine / "artifact-inventory.csv", artifact_bytes)
            report_refs = [
                *[
                    _report_ref(relative, data)
                    for relative, data in sorted(payloads.items(), key=lambda item: item[0].encode("utf-8"))
                ],
                _report_ref("artifact-inventory.csv", artifact_bytes),
            ]
            campaign_files, campaign_sources = _campaign_file_inventories(
                root,
                analysis_manifest_ref,
                report_refs,
                report_seed["report_code_inventory"],
            )
            campaign_file_manifest = {
                "schema_version": 1,
                "kind": "progressive-s1-campaign-file-manifest",
                "campaign_id": manifest["campaign_id"],
                "report_id": report_id,
                "file_inventory": campaign_files,
                "source_inventory": campaign_sources,
            }
            campaign_file_bytes = canonical_json_bytes(campaign_file_manifest)
            _write_bytes(
                quarantine / "campaign-file-manifest.json", campaign_file_bytes
            )
            report_inventory = sorted(
                [*report_refs, _report_ref("campaign-file-manifest.json", campaign_file_bytes)],
                key=lambda reference: str(reference["relative_path"]).encode("utf-8"),
            )
            report_manifest = {
                "schema_version": 1,
                "kind": "progressive-s1-report-manifest",
                "campaign_id": manifest["campaign_id"],
                "report_id": report_id,
                "report_seed": report_seed,
                "file_inventory": report_inventory,
            }
            report_manifest_bytes = canonical_json_bytes(report_manifest)
            _write_bytes(quarantine / "report-manifest.json", report_manifest_bytes)
            authority_payload = {
                "schema_version": 1,
                "kind": "progressive-s1-terminal-authority",
                "campaign_id": manifest["campaign_id"],
                "analysis_id": manifest["analysis_id"],
                "analysis_manifest": analysis_manifest_ref,
                "report_id": report_id,
                "report_manifest": _report_ref(
                    "report-manifest.json", report_manifest_bytes
                ),
                "decision": _report_ref(
                    "next-stage-decision.json", payloads["next-stage-decision.json"]
                ),
                "created_at_utc": created,
            }
            authority = {
                **authority_payload,
                "authority_id": f"s1ta-{_sha256(canonical_json_bytes(authority_payload))}",
            }
            _write_json(quarantine / "terminal-authority.json", authority)
            _fsync_tree(quarantine)
            _rename_directory_noreplace(quarantine, target)
            _fsync_directory(target.parent)
        finally:
            if quarantine.exists():
                shutil.rmtree(quarantine)
    return target


def _csv_dict_rows(path: Path, columns: Sequence[str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(columns):
            raise ValueError(f"CSV has the wrong exact columns: {path.name}")
        return list(reader)


def verify_campaign(campaign_root: Path, report_root: Path) -> Path:
    """Independently recompute the terminal report audit from explicit immutable parents."""
    root = Path(campaign_root).resolve(strict=True)
    candidate = Path(report_root).absolute()
    fixed = root / "reports/authoritative"
    with _exclusive_lock(root / "ledger/run.lock"):
        if candidate.is_symlink() or candidate.resolve(strict=True) != fixed.resolve(strict=True):
            raise ValueError("report root is not the explicit fixed authoritative root")
        for path in fixed.rglob("*"):
            if path.is_symlink():
                raise ValueError("report root contains a symlink")
        authority = _strict_json_object(fixed / "terminal-authority.json", "terminal authority")
        _require_exact_keys(authority, TERMINAL_AUTHORITY_KEYS, "terminal authority")
        _require_content_id(authority, "authority_id", "s1ta-", "terminal authority")
        report_manifest_path = validate_file_ref(root, authority["report_manifest"])
        decision_path = validate_file_ref(root, authority["decision"])
        analysis_manifest_path = validate_file_ref(root, authority["analysis_manifest"])
        if (
            report_manifest_path != fixed / "report-manifest.json"
            or decision_path != fixed / "next-stage-decision.json"
            or analysis_manifest_path.name != "analysis-manifest.json"
        ):
            raise ValueError("terminal authority does not bind the fixed exact files")
        report_manifest = _strict_json_object(report_manifest_path, "report manifest")
        _require_exact_keys(report_manifest, REPORT_MANIFEST_KEYS, "report manifest")
        report_seed = _require_exact_keys(
            report_manifest["report_seed"], REPORT_SEED_KEYS, "report seed"
        )
        _validate_canonical_utc(report_seed["created_at_utc"], "report seed")
        _validate_canonical_utc(authority["created_at_utc"], "terminal authority")
        expected_report_id = (
            f"s1r-{_compact_utc(str(report_seed['created_at_utc']))}-"
            f"{_sha256(canonical_json_bytes(report_seed))}"
        )
        if (
            report_seed["schema_version"] != 1
            or report_seed["kind"] != "progressive-s1-report-seed"
            or report_manifest["schema_version"] != 1
            or report_manifest["kind"] != "progressive-s1-report-manifest"
            or report_manifest["campaign_id"] != report_seed["campaign_id"]
            or authority["campaign_id"] != report_seed["campaign_id"]
            or report_manifest["report_id"] != expected_report_id
            or authority["report_id"] != expected_report_id
            or report_seed["analysis_manifest"] != authority["analysis_manifest"]
            or report_seed["analysis_id"] != authority["analysis_id"]
            or report_seed["created_at_utc"] != authority["created_at_utc"]
        ):
            raise ValueError("report/authority identity mismatch")
        campaign_manifest = _validated_manifest(root)
        bases = {key: Path(str(value)) for key, value in campaign_manifest["source_bases"].items()}
        code_inventory = report_seed["report_code_inventory"]
        report_commit = _validate_recorded_runtime_inventory(
            code_inventory, bases, "report"
        )
        _require_live_runtime(report_commit, code_inventory, "report")

        inventory = report_manifest["file_inventory"]
        if not isinstance(inventory, list):
            raise ValueError("report manifest file inventory is missing")
        canonical_inventory = sorted(
            inventory,
            key=lambda reference: str(reference.get("relative_path", "")).encode("utf-8")
            if isinstance(reference, Mapping)
            else b"",
        )
        inventory_identities = [canonical_json_bytes(reference) for reference in inventory]
        if (
            inventory != canonical_inventory
            or len(inventory_identities) != len(set(inventory_identities))
        ):
            raise ValueError("report manifest inventory is not canonical and unique")
        inventory_paths = [validate_file_ref(root, reference) for reference in inventory]
        relative_inventory = {
            path.relative_to(root).as_posix() for path in inventory_paths
        }
        actual = {
            path.relative_to(root).as_posix()
            for path in fixed.rglob("*")
            if path.is_file()
        }
        if actual - relative_inventory != {
            "reports/authoritative/report-manifest.json",
            "reports/authoritative/terminal-authority.json",
        } or relative_inventory - actual:
            raise ValueError("report manifest has missing, unlisted, or extra files")

        (
            analysis_manifest,
            _,
            qualification,
            _,
            _,
            analysis_payloads,
        ) = _complete_analysis_evidence(
            root, analysis_manifest_path.parent
        )
        decision = _strict_json_object(decision_path, "next-stage decision")
        _require_exact_keys(decision, NEXT_STAGE_DECISION_KEYS, "next-stage decision")
        _require_content_id(decision, "decision_id", "s1dec-", "next-stage decision")
        _validate_canonical_utc(decision["created_at_utc"], "next-stage decision")
        expected_decision = build_next_stage_decision(
            qualification, expected_report_id, str(report_seed["created_at_utc"])
        )
        if decision != expected_decision:
            raise ValueError("decision does not match independent recomputation")
        semantic_payloads = {
            **analysis_payloads,
            "next-stage-decision.json": canonical_json_bytes(expected_decision),
        }
        for relative, expected_bytes in semantic_payloads.items():
            path = fixed / relative
            if not path.is_file() or path.read_bytes() != expected_bytes:
                raise ValueError(
                    f"report payload does not match independent recomputation: {relative}"
                )

        expected_artifact_bytes = _artifact_inventory_bytes(
            semantic_payloads, authority["analysis_manifest"]
        )
        if (fixed / "artifact-inventory.csv").read_bytes() != expected_artifact_bytes:
            raise ValueError(
                "artifact inventory does not match independent canonical recomputation"
            )
        artifact_rows = _csv_dict_rows(
            fixed / "artifact-inventory.csv", REPORT_CSV_COLUMNS["artifact-inventory.csv"]
        )
        artifact_paths: set[str] = set()
        for row in artifact_rows:
            relative = row["relative_path"]
            if relative in artifact_paths:
                raise ValueError("artifact inventory contains a duplicate payload row")
            path = fixed / relative
            if (
                not relative
                or Path(relative).is_absolute()
                or ".." in Path(relative).parts
                or path.is_symlink()
                or not path.is_file()
                or int(row["bytes"]) != path.stat().st_size
                or row["sha256"] != _sha256(path.read_bytes())
                or row["parent_manifest_path"] != authority["analysis_manifest"]["relative_path"]
                or row["parent_manifest_sha256"] != authority["analysis_manifest"]["sha256"]
            ):
                raise ValueError("artifact inventory row is invalid")
            artifact_paths.add(relative)
        expected_artifact_paths = {
            path.relative_to(fixed).as_posix()
            for path in inventory_paths
            if path.name not in {"artifact-inventory.csv", "campaign-file-manifest.json"}
        }
        if artifact_paths != expected_artifact_paths:
            raise ValueError("artifact inventory has missing or extra payloads")

        campaign_files_path = fixed / "campaign-file-manifest.json"
        campaign_files = _strict_json_object(
            campaign_files_path, "campaign file manifest"
        )
        _require_exact_keys(
            campaign_files, CAMPAIGN_FILE_MANIFEST_KEYS, "campaign file manifest"
        )
        report_refs_without_campaign = [
            reference
            for reference in inventory
            if not str(reference["relative_path"]).endswith("/campaign-file-manifest.json")
        ]
        expected_files, expected_sources = _campaign_file_inventories(
            root,
            authority["analysis_manifest"],
            report_refs_without_campaign,
            report_seed["report_code_inventory"],
        )
        if (
            campaign_files["schema_version"] != 1
            or campaign_files["kind"] != "progressive-s1-campaign-file-manifest"
            or campaign_files["campaign_id"] != campaign_manifest["campaign_id"]
            or campaign_files["report_id"] != expected_report_id
            or campaign_files["file_inventory"] != expected_files
            or campaign_files["source_inventory"] != expected_sources
        ):
            raise ValueError("campaign file manifest does not match independent recomputation")
        if (
            authority["schema_version"] != 1
            or authority["kind"] != "progressive-s1-terminal-authority"
            or authority["campaign_id"] != campaign_manifest["campaign_id"]
            or authority["analysis_id"] != analysis_manifest["analysis_id"]
        ):
            raise ValueError("terminal authority schema/campaign/analysis mismatch")
    return fixed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Immutable progressive S1 campaign operations")
    commands = parser.add_subparsers(dest="command", required=True)
    materialize = commands.add_parser("materialize")
    materialize.add_argument("--output-root", type=Path, required=True)
    materialize.add_argument("--spec-path", "--spec", dest="spec_path", type=Path, required=True)
    materialize.add_argument("--plan-path", "--plan", dest="plan_path", type=Path, required=True)
    preflight = commands.add_parser("preflight")
    preflight.add_argument("--campaign-root", type=Path, required=True)
    authorize = commands.add_parser("authorize")
    authorize.add_argument("--campaign-root", type=Path, required=True)
    authorize.add_argument("--preflight-root", type=Path, required=True)
    authorize.add_argument("--stage", choices=("anchor", "main"), required=True)
    authorize.add_argument("--message-file", type=Path, required=True)
    authorize.add_argument("--max-new-claims", type=int, required=True)
    authorize.add_argument("--anchor-analysis-root", type=Path)
    terminate = commands.add_parser("terminate")
    terminate.add_argument("--campaign-root", type=Path, required=True)
    terminate.add_argument("--preflight-root", type=Path, required=True)
    terminate.add_argument("--message-file", type=Path, required=True)
    run = commands.add_parser("run-next")
    run.add_argument("--campaign-root", type=Path, required=True)
    run.add_argument("--phase", choices=("anchor", "main", "adaptive"), required=True)
    run.add_argument("--authorization", type=Path, required=True)
    run.add_argument("--anchor-analysis-root", type=Path)
    run.add_argument("--case-analysis-root", type=Path, action="append", default=[])
    run.add_argument("--selection-path", type=Path)
    retry = commands.add_parser("retry")
    retry.add_argument("--campaign-root", type=Path, required=True)
    retry.add_argument("--planned-id", required=True)
    retry.add_argument("--authorization", type=Path, required=True)
    retry.add_argument("--anchor-analysis-root", type=Path)
    retry.add_argument("--case-analysis-root", type=Path, action="append", default=[])
    retry.add_argument("--selection-path", type=Path)
    recover = commands.add_parser("recover")
    recover.add_argument("--campaign-root", type=Path, required=True)
    recover.add_argument("--attempt-id", required=True)
    analyse = commands.add_parser("analyse")
    analyse.add_argument("--campaign-root", type=Path, required=True)
    analyse.add_argument("--preflight-root", type=Path, required=True)
    analyse.add_argument("--scope", choices=("anchor", "case", "fixed", "complete"), required=True)
    analyse.add_argument("--case-id")
    analyse.add_argument("--parent-analysis-root", type=Path)
    analyse.add_argument("--case-analysis-root", type=Path, action="append", default=[])
    finalize = commands.add_parser("finalize")
    finalize.add_argument("--campaign-root", type=Path, required=True)
    finalize.add_argument("--analysis-root", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--campaign-root", type=Path, required=True)
    verify.add_argument("--report-root", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "materialize":
        result = materialize_campaign(args.output_root, args.spec_path, args.plan_path)
    elif args.command == "preflight":
        result = run_preflight(args.campaign_root)
    elif args.command == "authorize":
        result = authorize_campaign(
            args.campaign_root,
            args.preflight_root,
            args.stage,
            args.message_file,
            args.max_new_claims,
            args.anchor_analysis_root,
        )
    elif args.command == "terminate":
        result = terminate_campaign(args.campaign_root, args.preflight_root, args.message_file)
    elif args.command == "run-next":
        result = run_next(
            args.campaign_root,
            args.phase,
            args.authorization,
            args.anchor_analysis_root,
            args.case_analysis_root,
            args.selection_path,
        )
    elif args.command == "retry":
        result = retry_attempt(
            args.campaign_root,
            args.planned_id,
            args.authorization,
            args.anchor_analysis_root,
            args.case_analysis_root,
            args.selection_path,
        )
    elif args.command == "analyse":
        result = analyse_campaign(
            args.campaign_root,
            args.preflight_root,
            args.scope,
            args.case_id,
            args.parent_analysis_root,
            args.case_analysis_root,
        )
    elif args.command == "finalize":
        result = finalize_campaign(args.campaign_root, args.analysis_root)
    elif args.command == "verify":
        result = verify_campaign(args.campaign_root, args.report_root)
    else:
        result = recover_attempt(args.campaign_root, args.attempt_id)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
    decide_stage,
    decode_complex,
    evaluate_h_anchor,
    evaluate_h_new_stable,
    evaluate_h_shape_resolved,
    evaluate_h_window_topology,
