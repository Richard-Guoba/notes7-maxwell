#!/usr/bin/env python3
"""Freeze the S5 numerical-qualification candidates and their reuse evidence."""

from __future__ import annotations

import hashlib
import importlib.util
import json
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


class QualificationTask(NamedTuple):
    family_id: str
    case_id: str
    condition: str
    active_input: str
    resolution: int
    record: dict[str, Any]
    purpose: str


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
