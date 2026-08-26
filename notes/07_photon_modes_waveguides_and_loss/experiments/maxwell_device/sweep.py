"""Resumable, solver-neutral execution of deterministic study cases."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Callable, Mapping

from .study import JSONValue, StudyCase, StudyPlan, canonical_json


class CaseState(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    INCOMPLETE = "incomplete"
    STALE = "stale"


CaseRunner = Callable[[StudyCase, Path], Mapping[str, JSONValue]]


@dataclass(frozen=True)
class SweepReport:
    completed: int
    failed: int
    skipped_completed: int
    skipped_failed: int
    remaining: int
    states: Mapping[str, CaseState]


def case_directory(output_root: Path, study_id: str, case: StudyCase) -> Path:
    """Return the stable artifact directory for a planned case."""

    return Path(output_root) / study_id / case.stage / case.fingerprint


def _read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _matches_fingerprint(record: object, fingerprint: str) -> bool:
    return isinstance(record, dict) and record.get("fingerprint") == fingerprint


def detect_case_state(
    case: StudyCase,
    output_root: Path,
    *,
    stale_after_seconds: float = 3600.0,
    now: float | None = None,
) -> CaseState:
    """Classify the on-disk state without invoking a solver."""

    if stale_after_seconds < 0:
        raise ValueError("stale_after_seconds cannot be negative")
    artifact_dir = case_directory(output_root, case.study_id, case)
    if not artifact_dir.is_dir():
        return CaseState.INCOMPLETE
    result = _read_json(artifact_dir / "result.json")
    if _matches_fingerprint(result, case.fingerprint):
        return CaseState.COMPLETED
    failure = _read_json(artifact_dir / "failure.json")
    if _matches_fingerprint(failure, case.fingerprint):
        return CaseState.FAILED
    state = _read_json(artifact_dir / "state.json")
    if not _matches_fingerprint(state, case.fingerprint):
        return CaseState.INCOMPLETE
    assert isinstance(state, dict)
    if state.get("status") != "running":
        return CaseState.INCOMPLETE
    updated_at = state.get("updated_at")
    if not isinstance(updated_at, (int, float)) or isinstance(updated_at, bool):
        return CaseState.INCOMPLETE
    current_time = time.time() if now is None else now
    if current_time - float(updated_at) > stale_after_seconds:
        return CaseState.STALE
    return CaseState.INCOMPLETE


def _atomic_write(path: Path, record: object) -> None:
    encoded = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _state_record(case: StudyCase, status: str, timestamp: float) -> dict[str, JSONValue]:
    return {
        "schema_version": 1,
        "fingerprint": case.fingerprint,
        "status": status,
        "updated_at": timestamp,
    }


def run_study(
    plan: StudyPlan,
    output_root: Path,
    runner: CaseRunner,
    *,
    max_cases: int | None = None,
    retry_failed: bool = False,
    stale_after_seconds: float = 3600.0,
    clock: Callable[[], float] = time.time,
) -> SweepReport:
    """Run pending cases, recording each outcome before continuing."""

    if max_cases is not None and max_cases < 0:
        raise ValueError("max_cases cannot be negative")
    completed = failed = skipped_completed = skipped_failed = executed = 0
    states: dict[str, CaseState] = {}

    for case in plan.cases:
        state = detect_case_state(
            case,
            output_root,
            stale_after_seconds=stale_after_seconds,
            now=clock(),
        )
        if state is CaseState.COMPLETED:
            skipped_completed += 1
            states[case.fingerprint] = state
            continue
        if state is CaseState.FAILED and not retry_failed:
            skipped_failed += 1
            states[case.fingerprint] = state
            continue
        if max_cases is not None and executed >= max_cases:
            states[case.fingerprint] = state
            continue

        artifact_dir = case_directory(output_root, plan.study_id, case)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        started_at = clock()
        _atomic_write(
            artifact_dir / "case.json",
            {
                "schema_version": 1,
                "study_id": plan.study_id,
                "stage": case.stage,
                "fingerprint": case.fingerprint,
                "parent_fingerprint": case.parent_fingerprint,
                "parameters": dict(case.parameters),
                "case": dict(case.case),
            },
        )
        _atomic_write(artifact_dir / "state.json", _state_record(case, "running", started_at))
        executed += 1
        try:
            payload = dict(runner(case, artifact_dir))
            canonical_json(payload)
            finished_at = clock()
            _atomic_write(
                artifact_dir / "result.json",
                {
                    **payload,
                    "schema_version": 1,
                    "study_id": plan.study_id,
                    "stage": case.stage,
                    "fingerprint": case.fingerprint,
                    "parent_fingerprint": case.parent_fingerprint,
                    "parameters": dict(case.parameters),
                },
            )
            _atomic_write(
                artifact_dir / "state.json",
                _state_record(case, "completed", finished_at),
            )
            failure_path = artifact_dir / "failure.json"
            if failure_path.is_file():
                failure_path.unlink()
            completed += 1
            states[case.fingerprint] = CaseState.COMPLETED
        except Exception as error:
            finished_at = clock()
            _atomic_write(
                artifact_dir / "failure.json",
                {
                    "schema_version": 1,
                    "study_id": plan.study_id,
                    "stage": case.stage,
                    "fingerprint": case.fingerprint,
                    "parent_fingerprint": case.parent_fingerprint,
                    "parameters": dict(case.parameters),
                    "error_type": type(error).__name__,
                    "message": str(error),
                },
            )
            _atomic_write(
                artifact_dir / "state.json",
                _state_record(case, "failed", finished_at),
            )
            failed += 1
            states[case.fingerprint] = CaseState.FAILED

    remaining = sum(
        state in (CaseState.INCOMPLETE, CaseState.STALE) for state in states.values()
    )
    return SweepReport(
        completed=completed,
        failed=failed,
        skipped_completed=skipped_completed,
        skipped_failed=skipped_failed,
        remaining=remaining,
        states=states,
    )
