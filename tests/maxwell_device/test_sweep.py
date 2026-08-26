from __future__ import annotations

import json

from experiments.maxwell_device.study import StudyConfig, generate_cases
from experiments.maxwell_device.sweep import (
    CaseState,
    case_directory,
    detect_case_state,
    run_study,
)


def _plan():
    return generate_cases(
        StudyConfig(
            study_id="resume-study",
            base_case={"geometry": {"radius_um": 3.0}},
            explicit_parameters=(
                {"geometry.radius_um": 3.0},
                {"geometry.radius_um": 4.0},
                {"geometry.radius_um": 5.0},
            ),
        )
    )


def test_interrupted_study_resumes_without_duplicate_execution(tmp_path) -> None:
    plan = _plan()
    calls: list[str] = []

    def solve(case, _artifact_dir):
        calls.append(case.fingerprint)
        return {"metrics": {"loss_db": case.case["geometry"]["radius_um"]}}

    first = run_study(plan, tmp_path, solve, max_cases=2)
    second = run_study(plan, tmp_path, solve)

    assert first.completed == 2
    assert second.completed == 1
    assert second.skipped_completed == 2
    assert calls == [case.fingerprint for case in plan.cases]
    assert all(
        detect_case_state(case, tmp_path) is CaseState.COMPLETED
        for case in plan.cases
    )


def test_failure_is_recorded_and_does_not_stop_remaining_cases(tmp_path) -> None:
    plan = _plan()
    calls: list[str] = []

    def solve(case, _artifact_dir):
        calls.append(case.fingerprint)
        if case.index == 1:
            raise RuntimeError("synthetic solver failure")
        return {"metrics": {"accepted": True}}

    report = run_study(plan, tmp_path, solve)

    assert report.completed == 2
    assert report.failed == 1
    assert calls == [case.fingerprint for case in plan.cases]
    failed_dir = case_directory(tmp_path, plan.study_id, plan.cases[1])
    failure = json.loads((failed_dir / "failure.json").read_text())
    assert failure["error_type"] == "RuntimeError"
    assert failure["message"] == "synthetic solver failure"
    assert detect_case_state(plan.cases[1], tmp_path) is CaseState.FAILED


def test_case_state_distinguishes_incomplete_and_stale_runs(tmp_path) -> None:
    plan = _plan()
    case = plan.cases[0]
    assert detect_case_state(case, tmp_path, now=100.0) is CaseState.INCOMPLETE

    artifact_dir = case_directory(tmp_path, plan.study_id, case)
    artifact_dir.mkdir(parents=True)
    (artifact_dir / "state.json").write_text(
        json.dumps(
            {
                "fingerprint": case.fingerprint,
                "status": "running",
                "updated_at": 10.0,
            }
        )
    )

    assert (
        detect_case_state(case, tmp_path, stale_after_seconds=60.0, now=100.0)
        is CaseState.STALE
    )


def test_runner_payload_cannot_replace_artifact_identity(tmp_path) -> None:
    plan = _plan()

    run_study(
        plan,
        tmp_path,
        lambda _case, _artifact_dir: {
            "fingerprint": "wrong",
            "study_id": "wrong",
            "metrics": {"accepted": True},
        },
        max_cases=1,
    )

    result_path = case_directory(tmp_path, plan.study_id, plan.cases[0]) / "result.json"
    result = json.loads(result_path.read_text())
    assert result["fingerprint"] == plan.cases[0].fingerprint
    assert result["study_id"] == plan.study_id
