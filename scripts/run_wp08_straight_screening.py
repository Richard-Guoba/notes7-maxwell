"""Run and publish the fixed three-grid WP-08 straight screening campaign."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.maxwell_device.artifacts import producer_identity, publish_result
from experiments.maxwell_device.case import load_case
from experiments.maxwell_device.meep_backend import solve_device, solver_versions


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASE = PROJECT_ROOT / "cases/device/wp08-straight-screening.json"
DEFAULT_OUTPUT = Path("/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/straight-screening-port-leads")


def main() -> int:
    source_identity = producer_identity(require_clean=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=DEFAULT_CASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    case = load_case(arguments.case)
    versions = solver_versions()
    records = []
    for resolution in case.solver.convergence_resolutions:
        run_case = case.model_copy(
            update={"solver": case.solver.model_copy(update={"resolution": resolution})}
        )
        result = solve_device(run_case, resolution)
        destination = publish_result(
            case=run_case,
            result=result,
            output_root=arguments.output,
            solver_versions=versions,
        )
        records.append(
            {
                "resolution": resolution,
                "result": str(destination),
                "accepted": result.metrics["accepted"],
                "metrics": dict(result.metrics),
                "power_checks": dict(result.power_checks),
            }
        )
    summary = {"solver_versions": versions, "source_identity": source_identity, "records": records}
    (arguments.output / "run-summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if all(record["accepted"] for record in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
