from __future__ import annotations

import json

from experiments.maxwell_device import cli

def _study_record(base_case) -> dict[str, object]:
    return {
        "study_id": "resume-demo",
        "base_case": base_case,
        "explicit_parameters": [
            {"solver.resolution": 8},
            {"solver.resolution": 9},
        ],
        "ranking_metrics": [
            {"path": "total_transmission", "goal": "maximize"},
        ],
    }


def test_sweep_resumes_and_report_rows_trace_to_fingerprinted_directories(
    tmp_path, monkeypatch, capsys, path_case_record
) -> None:
    study = tmp_path / "study.json"
    study.write_text(json.dumps(_study_record(path_case_record)), encoding="utf-8")
    output = tmp_path / "runs"
    calls: list[str] = []

    def runner(case, artifact_dir):
        calls.append(case.fingerprint)
        return {
            "accepted": True,
            "metrics": {"total_transmission": float(case.index + 1) / 2},
            "run_directory": str(artifact_dir),
        }

    monkeypatch.setattr(cli, "build_study_runner", lambda *_args, **_kwargs: runner)

    assert cli.main(["sweep", str(study), "--output", str(output), "--max-cases", "1"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["remaining"] == 1
    assert cli.main(["sweep", str(study), "--output", str(output)]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["skipped_completed"] == 1
    assert len(calls) == 2

    assert cli.main(["report", str(study), "--result-root", str(output)]) == 0
    report = json.loads(capsys.readouterr().out)
    rows = json.loads((output / "resume-demo" / "summary.json").read_text())
    assert report["status"] == "reported"
    assert {row["fingerprint"] for row in rows} == set(calls)
    assert all(row["run_directory"].endswith(row["fingerprint"]) for row in rows)
    assert all(row["rank"] is not None for row in rows)


def test_sweep_runs_selected_convergence_stage_after_screening(tmp_path, monkeypatch, capsys, path_case_record) -> None:
    record = _study_record(path_case_record)
    record["explicit_parameters"] = [
        {
            "geometry.paths.0.width_um": 0.8,
            "ports.0.width_um": 0.8,
            "ports.1.width_um": 0.8,
        },
        {
            "geometry.paths.0.width_um": 1.0,
            "ports.0.width_um": 1.0,
            "ports.1.width_um": 1.0,
        },
    ]
    record["stages"] = {
        "resolution_path": "solver.resolution",
        "screening_resolution": 7,
        "convergence_resolutions": [9, 11],
        "convergence_count": 1,
    }
    study = tmp_path / "study.json"
    study.write_text(json.dumps(record), encoding="utf-8")
    output = tmp_path / "runs"
    resolutions: list[int] = []

    def runner(case, _artifact_dir):
        resolutions.append(case.case["solver"]["resolution"])
        return {"accepted": True, "metrics": {"total_transmission": 1.0 - 0.01 * case.index}}

    monkeypatch.setattr(cli, "build_study_runner", lambda *_args, **_kwargs: runner)

    assert cli.main(["sweep", str(study), "--output", str(output)]) == 0
    record = json.loads(capsys.readouterr().out)

    assert record["screening"]["completed"] == 2
    assert record["convergence"]["completed"] == 2
    assert resolutions == [7, 7, 9, 11]
