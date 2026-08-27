#!/usr/bin/env python3
"""Freeze the S5 numerical-qualification candidates and their reuse evidence."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping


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
