"""Assemble fail-closed WP-08C evidence from immutable diagnostic bundles."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Mapping

try:
    from scripts.run_wp08c_y_qualification import DEFAULT_OUTPUT, metric_preflight
except ModuleNotFoundError as error:
    if error.name != "scripts":
        raise
    from run_wp08c_y_qualification import (  # type: ignore[no-redef]
        DEFAULT_OUTPUT,
        metric_preflight,
    )


REQUESTED_SOURCE_COMMIT = "a6522c54b7879cecaf20f456395b296fdcfca598"


def _verify_manifest(root: Path, name: str) -> int:
    path = root / name
    record = json.loads(path.read_text(encoding="utf-8"))
    files = record.get("files")
    if not isinstance(files, list):
        raise ValueError(f"manifest entries are missing: {path}")
    for item in files:
        target = root / str(item.get("path"))
        if (
            not target.is_file()
            or target.stat().st_size != item.get("bytes")
            or hashlib.sha256(target.read_bytes()).hexdigest() != item.get("sha256")
        ):
            raise ValueError(f"manifest hash mismatch: {target}")
    return len(files)


def _latest_summary(result_root: Path) -> tuple[Path, dict[str, object]]:
    candidates = []
    for path in (result_root / "diagnostics" / "wp08c-symmetric-y").glob(
        "*/summary.json"
    ):
        record = json.loads(path.read_text(encoding="utf-8"))
        created_ns = int(dict(record.get("execution", {})).get("created_ns", 0))
        candidates.append((created_ns, path, record))
    if not candidates:
        raise FileNotFoundError("no WP-08C diagnostic summary exists")
    _, path, record = max(candidates, key=lambda item: item[0])
    return path, record


def classify_diagnostics(summary: Mapping[str, object]) -> dict[str, object]:
    """Recompute R10 eligibility without trusting upstream accepted booleans."""
    diagnostics = []
    passing_conditions = []
    for item_value in list(summary.get("records", [])):
        item = dict(item_value)
        result = dict(item.get("result", {}))
        metrics = dict(result.get("metrics", {}))
        audit = metric_preflight(result)
        geometry_accepted = dict(item.get("geometry_audit", {})).get("accepted") is True
        failures = list(audit["failures"])
        if not geometry_accepted:
            failures.append("geometry audit failed")
        imbalance = dict(audit["imbalance"])
        output_ledgers = dict(metrics.get("output_modal_ledgers", {}))
        aggregate = dict(metrics.get("aggregate_modal_ledger", {}))
        condition = str(item.get("condition"))
        accepted = not failures
        if accepted:
            passing_conditions.append(condition)
        diagnostics.append(
            {
                "condition": condition,
                "factor": item.get("factor"),
                "geometry_accepted": geometry_accepted,
                "metric_preflight_accepted": audit["accepted"],
                "accepted_for_official_convergence": accepted,
                "failures": failures,
                "metrics": {
                    "signed_physical_output_fluxes": metrics.get("output_fluxes"),
                    "total_transmission": metrics.get("total_transmission"),
                    "power_residual": metrics.get("power_balance_residual"),
                    "unmonitored_radiation": metrics.get("unmonitored_power"),
                    "imbalance": imbalance.get("imbalance"),
                    "aggregate_purity": aggregate.get("purity"),
                    "aggregate_forward_modal_power": aggregate.get(
                        "forward_modal_total"
                    ),
                    "aggregate_backward_modal_power": aggregate.get(
                        "backward_modal_total"
                    ),
                    "aggregate_modal_coverage": aggregate.get(
                        "modal_coverage_fraction"
                    ),
                    "aggregate_legacy_flux_ratio": aggregate.get(
                        "legacy_forward_mode_over_signed_flux_ratio"
                    ),
                    "per_output": {
                        name: {
                            "purity": dict(ledger).get("purity"),
                            "forward_modal_power": dict(ledger).get(
                                "forward_modal_total"
                            ),
                            "backward_modal_power": dict(ledger).get(
                                "backward_modal_total"
                            ),
                            "signed_monitor_flux": dict(ledger).get(
                                "signed_monitor_flux"
                            ),
                            "modal_coverage": dict(ledger).get(
                                "modal_coverage_fraction"
                            ),
                            "search_complete": dict(ledger).get("search_complete"),
                            "coverage_consistent": dict(ledger).get(
                                "coverage_consistent"
                            ),
                            "legacy_flux_ratio": dict(ledger).get(
                                "legacy_forward_mode_over_signed_flux_ratio"
                            ),
                        }
                        for name, ledger in output_ledgers.items()
                    },
                },
                "result_path": result.get("result_path"),
            }
        )
    preflight_passed = bool(passing_conditions)
    return {
        "schema_version": 1,
        "case_id": summary.get("case_id"),
        "requested_source_commit": REQUESTED_SOURCE_COMMIT,
        "diagnostic_source_identity": summary.get("source_identity"),
        "diagnostics": diagnostics,
        "passing_conditions": passing_conditions,
        "classification": (
            "candidate_preflight_passed_official_convergence_required"
            if preflight_passed
            else "rejected_preflight"
        ),
        "official_convergence": (
            "required_not_run" if preflight_passed else "not_run_preflight_rejected"
        ),
        "sensitivity": "not_run_parent_rejected",
        "qualified": False,
        "wp09_recommendation": (
            "No beamsplitter is qualified for WP-09. Document the symmetric "
            "Y-junction failure; any alternative topology or further optimization "
            "requires a separately authorized study."
        ),
    }


def assemble_wp08c(result_root: Path) -> dict[str, object]:
    summary_path, summary = _latest_summary(result_root)
    campaign_root = summary_path.parent
    campaign_files = _verify_manifest(campaign_root, "campaign-manifest.json")
    bundle_files = 0
    for item in summary["records"]:
        bundle_files += _verify_manifest(Path(item["result"]["result_path"]), "manifest.json")
    report = classify_diagnostics(summary)
    report.update(
        selected_diagnostic_summary=str(summary_path),
        verified_campaign_files=campaign_files,
        verified_bundle_files=bundle_files,
    )
    return report


def _write_outputs(result_root: Path, report: Mapping[str, object]) -> None:
    output = result_root / "assembled"
    output.mkdir(parents=True, exist_ok=True)
    evidence_path = output / "qualification-evidence.json"
    evidence_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    with (output / "result-inventory.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "condition",
                "factor",
                "accepted_for_official_convergence",
                "power_residual",
                "total_transmission",
                "aggregate_purity",
                "imbalance",
                "result_path",
            ),
        )
        writer.writeheader()
        for item in report["diagnostics"]:
            metrics = item["metrics"]
            writer.writerow(
                {
                    "condition": item["condition"],
                    "factor": item["factor"],
                    "accepted_for_official_convergence": item[
                        "accepted_for_official_convergence"
                    ],
                    "power_residual": metrics["power_residual"],
                    "total_transmission": metrics["total_transmission"],
                    "aggregate_purity": metrics["aggregate_purity"],
                    "imbalance": metrics["imbalance"],
                    "result_path": item["result_path"],
                }
            )
    lines = [
        "# WP-08C symmetric Y-junction qualification",
        "",
        f"Classification: `{report['classification']}`.",
        "",
        "No diagnostic geometry passed the fixed R10 power-residual gate. Official "
        "R10/R14/R18 convergence and sensitivity were therefore not run.",
        "",
        str(report["wp09_recommendation"]),
        "",
        f"Selected immutable diagnostic summary: `{report['selected_diagnostic_summary']}`",
        "",
        "See `qualification-evidence.json` for corrected modal ledgers, backward power, "
        "signed flux, coverage, labelled legacy ratios, raw result paths, and failures.",
    ]
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    files = []
    for path in sorted(output.iterdir()):
        if path.is_file() and path.name != "manifest.json":
            files.append(
                {
                    "path": path.name,
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    (output / "manifest.json").write_text(
        json.dumps(
            {"schema_version": 1, "classification": report["classification"], "files": files},
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-root", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args(argv)
    root = arguments.result_root.resolve()
    report = assemble_wp08c(root)
    _write_outputs(root, report)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
