"""Command-line interface for the Notes 7 Maxwell solver."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from .backend_registry import backend_for, list_backends
from .model import CaseValidationError
from .schema import SUPPORTED_ANALYSIS_TYPES, load_case


class CommandNotImplementedError(RuntimeError):
    """Raised while a declared command awaits its backend implementation."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="notes7-maxwell",
        description="Validate, solve, converge, and plot Notes 7 Maxwell cases.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="validate a case without solving")
    check.add_argument("case", type=Path)

    solve = commands.add_parser("solve", help="solve and validate a case")
    solve.add_argument("case", type=Path)
    solve.add_argument("--output", type=Path)
    solve.add_argument("--profile", choices=("test", "production"))

    converge = commands.add_parser(
        "converge", help="run the declared convergence study"
    )
    converge.add_argument("case", type=Path)
    converge.add_argument("--output", type=Path)

    plot = commands.add_parser("plot", help="regenerate plots from a result")
    plot.add_argument("result_directory", type=Path)

    verify = commands.add_parser(
        "verify-environment", help="verify one or both solver environments"
    )
    verify.add_argument(
        "--analysis-type",
        choices=tuple(sorted(SUPPORTED_ANALYSIS_TYPES)),
    )

    listing = commands.add_parser(
        "list-backends", help="show deterministic backend capabilities"
    )
    listing.add_argument("--json", action="store_true", dest="as_json")
    return parser


def _error_record(stage: str, error: BaseException) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "failed",
        "stage": stage,
        "error_type": type(error).__name__,
        "message": str(error),
        "case_id": None,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _emit_error(stage: str, error: BaseException) -> None:
    print(
        json.dumps(
            _error_record(stage, error),
            sort_keys=True,
            allow_nan=False,
        ),
        file=sys.stderr,
    )


def _check(path: Path) -> int:
    case = load_case(path)
    backend = backend_for(case)
    print(
        json.dumps(
            {
                "schema_version": 1,
                "status": "valid",
                "case_id": case.case_id,
                "analysis_type": case.analysis_type,
                "backend": backend.name,
                "environment": backend.environment,
                "case": case.materialized_record(),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


def _list_backends(as_json: bool) -> int:
    backends = list_backends()
    if as_json:
        print(
            json.dumps(
                [backend.as_record() for backend in backends],
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
        )
        return 0
    for backend in backends:
        analyses = ", ".join(backend.analysis_types)
        qualification = "research" if backend.research_capable else "smoke-test"
        print(
            f"{backend.name}\t{backend.environment}\t{qualification}\t{analyses}"
        )
    return 0


def _not_implemented(command: str, case_path: Path | None = None) -> int:
    if case_path is not None:
        load_case(case_path)
    raise CommandNotImplementedError(
        f"{command} is declared but not implemented in this build"
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            return _check(args.case)
        if args.command == "list-backends":
            return _list_backends(args.as_json)
        if args.command in {"solve", "converge"}:
            return _not_implemented(args.command, args.case)
        return _not_implemented(args.command)
    except (CaseValidationError, ValueError, OSError) as error:
        _emit_error("input-validation", error)
        return 2
    except CommandNotImplementedError as error:
        _emit_error("command", error)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

