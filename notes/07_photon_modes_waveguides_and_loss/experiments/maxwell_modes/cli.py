"""Command-line interface for cross-section mode cases."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .capabilities import capability_report
from .geometry import build_regions
from .schema import ModeCaseValidationError, load_case


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="notes7-modes", description="Notes7 cross-section FEMWELL workflow")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "solve", "converge"):
        command = commands.add_parser(name)
        command.add_argument("case", type=Path)
        if name != "check":
            command.add_argument("--output", type=Path, required=True)
    commands.add_parser("capabilities")
    return parser


def _print(record: dict, *, stream=sys.stdout) -> None:
    print(json.dumps(record, indent=2, sort_keys=True, allow_nan=False), file=stream)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "capabilities":
        _print(capability_report())
        return 0
    try:
        case = load_case(args.case)
        regions = build_regions(case)
        if args.command == "check":
            _print(
                {
                    "status": "valid",
                    "case_id": case.case_id,
                    "backend": case.solver["backend"],
                    "geometry_kind": case.geometry["kind"],
                    "geometry_regions": list(regions.polygons),
                    "case": case.materialized_record(),
                    "capability_limitations": capability_report()["limitations"],
                }
            )
            return 0
        from .workflow import converge_case, solve_case

        outcome = solve_case(case, args.output) if args.command == "solve" else converge_case(case, args.output)
        _print(outcome)
        return 0 if outcome["status"] == "accepted" else 1
    except (ModeCaseValidationError, ValueError, OSError) as error:
        _print(
            {
                "schema_version": 1,
                "status": "failed",
                "stage": "input-validation",
                "error_type": type(error).__name__,
                "message": str(error),
            },
            stream=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
