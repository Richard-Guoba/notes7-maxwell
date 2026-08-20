"""Command-line interface for the independent finite-device workflow."""

from __future__ import annotations

import argparse
from importlib import metadata
import json
from pathlib import Path
import sys
from typing import Sequence

from .artifacts import publish_convergence, publish_result
from .case import load_case
from .geometry import geometry_summary
from .metrics import evaluate_convergence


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
    from .meep_backend import solve_circular_bend, solver_versions

    case = load_case(case_path)
    result = solve_circular_bend(case, case.solver.resolution)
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
    from .meep_backend import solve_circular_bend, solver_versions

    case = load_case(case_path)
    versions = solver_versions()
    levels = []
    final_power_accepted = False
    for resolution in case.solver.convergence_resolutions:
        result = solve_circular_bend(case, resolution)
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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("info", help="show the selected program profile")
    for command in ("check", "solve", "converge"):
        child = subparsers.add_parser(command)
        child.add_argument("case", type=Path)
        if command != "check":
            child.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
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
    raise AssertionError(f"unhandled command: {arguments.command}")
