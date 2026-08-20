"""Command-line interface for the independent finite-device workflow."""

from __future__ import annotations

import argparse
from importlib import metadata
import json
from pathlib import Path
import sys
from typing import Sequence

from .aggregate import aggregate_results, rank_designs, write_summary
from .artifacts import publish_convergence, publish_result
from .case import DeviceCase, load_case
from .geometry import geometry_summary
from .metrics import evaluate_convergence
from .study import StudyConfig, generate_cases, generate_convergence_plan
from .sweep import CaseRunner, run_study


PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OUTPUT = PROJECT_ROOT / "assets" / "experiments" / "meep_validation"


def _print_json(record: object) -> None:
    print(json.dumps(record, indent=2, sort_keys=True))


def _environment_package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        records = sorted((Path(sys.prefix) / "conda-meta").glob(f"{name}-*.json"))
        if not records:
            return "unknown"
        return str(json.loads(records[-1].read_text(encoding="utf-8"))["version"])


def _info() -> int:
    _print_json(
        {
            "program": "notes7-device",
            "environment": "maxwell-device",
            "python": str(Path(sys.prefix) / "bin" / "python"),
            "python_version": sys.version.split()[0],
        "meep_version": _environment_package_version("pymeep"),
            "program_root": str(PROJECT_ROOT),
        }
    )
    return 0


def _check(case_path: Path) -> int:
    case = load_case(case_path)
    _print_json(
        {
            "status": "valid",
            "case_id": case.case_id,
            "analysis_type": case.analysis_type,
            "research_experiment": case.research_experiment,
            "backend": case.solver.backend,
            "geometry": geometry_summary(case),
        }
    )
    return 0


def _solve(case_path: Path, output: Path) -> int:
    from .meep_backend import solve_device, solver_versions

    case = load_case(case_path)
    result = solve_device(case, case.solver.resolution)
    destination = publish_result(
        case=case,
        result=result,
        output_root=output,
        solver_versions=solver_versions(),
    )
    _print_json(
        {
            "status": "accepted" if result.metrics["accepted"] else "rejected",
            "case_id": case.case_id,
            "resolution": result.resolution,
            "metrics": dict(result.metrics),
            "result": str(destination),
        }
    )
    return 0 if result.metrics["accepted"] else 1


def _converge(case_path: Path, output: Path) -> int:
    from .meep_backend import solve_device, solver_versions

    case = load_case(case_path)
    versions = solver_versions()
    levels = []
    final_power_accepted = False
    for resolution in case.solver.convergence_resolutions:
        result = solve_device(case, resolution)
        destination = publish_result(
            case=case,
            result=result,
            output_root=output,
            solver_versions=versions,
        )
        levels.append(
            {
                "resolution": resolution,
                "total_transmission": result.metrics["total_transmission"],
                "modal_transmission": result.metrics["modal_transmission"],
                "reflectance": result.metrics["reflectance"],
                "mode_purity": result.metrics["mode_purity"],
                "power_accepted": result.metrics["accepted"],
                "result": str(destination),
            }
        )
        final_power_accepted = bool(result.metrics["accepted"])
    report = evaluate_convergence(
        levels=levels,
        maximum_drift=case.acceptance.max_resolution_transmission_drift,
    )
    destination = publish_convergence(
        case=case,
        levels=levels,
        report=report,
        output_root=output,
        solver_versions=versions,
    )
    accepted = report.accepted and final_power_accepted
    _print_json(
        {
            "status": "accepted" if accepted else "rejected",
            "case_id": case.case_id,
            "levels": levels,
            "convergence": report.to_record(),
            "result": str(destination),
        }
    )
    return 0 if accepted else 1


def _load_study(path: Path) -> StudyConfig:
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("study configuration must be a JSON object")
    return StudyConfig.from_record(record)


def build_study_runner(output_root: Path) -> CaseRunner:
    """Connect WP-02 to the existing device solve through one narrow callback."""
    from .meep_backend import solve_device, solver_versions

    versions = solver_versions()

    def runner(study_case, artifact_dir):
        case = DeviceCase.model_validate(study_case.case)
        result = solve_device(case, case.solver.resolution)
        destination = publish_result(
            case=case,
            result=result,
            output_root=artifact_dir / "artifacts",
            solver_versions=versions,
            study_id=study_case.study_id,
            parent_case=study_case.parent_fingerprint,
        )
        return {
            "accepted": bool(result.metrics.get("accepted", False)),
            "metrics": dict(result.metrics),
            "run_directory": str(destination),
        }

    return runner


def _sweep(
    study_path: Path,
    output: Path,
    *,
    max_cases: int | None,
    retry_failed: bool,
    stale_after_seconds: float,
) -> int:
    config = _load_study(study_path)
    plan = generate_cases(config)
    runner = build_study_runner(output)
    report = run_study(
        plan,
        output,
        runner,
        max_cases=max_cases,
        retry_failed=retry_failed,
        stale_after_seconds=stale_after_seconds,
    )
    convergence_report = None
    if config.stages is not None and report.remaining == 0:
        ranked = rank_designs(aggregate_results(plan, output), config.ranking_metrics)
        by_fingerprint = {case.fingerprint: case for case in plan.cases}
        selected = [
            by_fingerprint[row.fingerprint]
            for row in ranked
            if row.rank is not None and row.fingerprint in by_fingerprint
        ]
        convergence_plan = generate_convergence_plan(config, selected)
        remaining_budget = None
        if max_cases is not None:
            remaining_budget = max(0, max_cases - report.completed - report.failed)
        convergence_report = run_study(
            convergence_plan,
            output,
            runner,
            max_cases=remaining_budget,
            retry_failed=retry_failed,
            stale_after_seconds=stale_after_seconds,
        )
    total_failed = report.failed + (convergence_report.failed if convergence_report else 0)
    total_remaining = report.remaining + (convergence_report.remaining if convergence_report else 0)
    _print_json(
        {
            "status": "failed" if total_failed else ("incomplete" if total_remaining else "completed"),
            "study_id": config.study_id,
            "completed": report.completed,
            "failed": report.failed,
            "skipped_completed": report.skipped_completed,
            "skipped_failed": report.skipped_failed,
            "remaining": report.remaining,
            "screening": {
                "completed": report.completed,
                "failed": report.failed,
                "skipped_completed": report.skipped_completed,
                "skipped_failed": report.skipped_failed,
                "remaining": report.remaining,
            },
            "convergence": (
                {
                    "completed": convergence_report.completed,
                    "failed": convergence_report.failed,
                    "skipped_completed": convergence_report.skipped_completed,
                    "skipped_failed": convergence_report.skipped_failed,
                    "remaining": convergence_report.remaining,
                }
                if convergence_report else None
            ),
            "result_root": str(Path(output) / config.study_id),
        }
    )
    return 1 if total_failed else 0


def _report(study_path: Path, result_root: Path) -> int:
    config = _load_study(study_path)
    plan = generate_cases(config)
    rows = list(aggregate_results(plan, result_root))
    if config.stages is not None:
        ranked_screening = rank_designs(rows, config.ranking_metrics)
        by_fingerprint = {case.fingerprint: case for case in plan.cases}
        selected = [
            by_fingerprint[row.fingerprint]
            for row in ranked_screening
            if row.rank is not None and row.fingerprint in by_fingerprint
        ]
        convergence_plan = generate_convergence_plan(config, selected)
        rows.extend(aggregate_results(convergence_plan, result_root))
    rows = rank_designs(rows, config.ranking_metrics)
    destination = Path(result_root) / config.study_id
    csv_path = destination / "summary.csv"
    json_path = destination / "summary.json"
    write_summary(rows, csv_path=csv_path, json_path=json_path)
    _print_json(
        {
            "status": "reported",
            "study_id": config.study_id,
            "rows": len(rows),
            "ranked": sum(row.rank is not None for row in rows),
            "csv": str(csv_path),
            "json": str(json_path),
        }
    )
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("info", help="show the selected program profile")
    for command in ("check", "solve", "converge"):
        child = subparsers.add_parser(command)
        child.add_argument("case", type=Path)
        if command != "check":
            child.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    sweep = subparsers.add_parser("sweep")
    sweep.add_argument("study", type=Path)
    sweep.add_argument("--output", type=Path, default=DEFAULT_OUTPUT / "studies")
    sweep.add_argument("--max-cases", type=int)
    sweep.add_argument("--retry-failed", action="store_true")
    sweep.add_argument("--stale-after-seconds", type=float, default=3600.0)
    report = subparsers.add_parser("report")
    report.add_argument("study", type=Path)
    report.add_argument("--result-root", type=Path, default=DEFAULT_OUTPUT / "studies")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command == "info":
        return _info()
    if arguments.command == "check":
        return _check(arguments.case)
    if arguments.command == "solve":
        return _solve(arguments.case, arguments.output)
    if arguments.command == "converge":
        return _converge(arguments.case, arguments.output)
    if arguments.command == "sweep":
        return _sweep(
            arguments.study,
            arguments.output,
            max_cases=arguments.max_cases,
            retry_failed=arguments.retry_failed,
            stale_after_seconds=arguments.stale_after_seconds,
        )
    if arguments.command == "report":
        return _report(arguments.study, arguments.result_root)
    raise AssertionError(f"unhandled command: {arguments.command}")


def entrypoint(argv: Sequence[str] | None = None) -> int:
    """Return a machine-readable final failure record for command errors."""
    try:
        return main(argv)
    except Exception as error:
        _print_json(
            {
                "status": "failed",
                "error_type": type(error).__name__,
                "message": str(error),
            }
        )
        return 1
