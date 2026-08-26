"""Run the staged, source-pinned WP-08C symmetric-Y qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from experiments.maxwell_device.artifacts import (
    producer_identity,
    publish_result,
    result_fingerprint,
    validate_source_identity,
)
from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout
from experiments.maxwell_device.meep_backend import solve_device, solver_versions
from experiments.maxwell_device.qualification import (
    _structural_diff,
    qualification_failures,
    validate_convergence_lineage,
    validate_sensitivity_variant,
)
try:
    from scripts.run_wp08b_requalification import (
        _capture_solver_output,
        _execution,
        _manifest_tree,
        _sensitivity_variants,
        _write_json,
    )
except ModuleNotFoundError as error:
    if error.name != "scripts":
        raise
    from run_wp08b_requalification import (  # type: ignore[no-redef]
        _capture_solver_output,
        _execution,
        _manifest_tree,
        _sensitivity_variants,
        _write_json,
    )


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_CASE = PROJECT_ROOT / "cases/device/wp08c-symmetric-y.json"
DEFAULT_OUTPUT = Path(
    "/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification"
)
STUDY_ID = "wp08c-y-qualification"


def load_candidate() -> DeviceCase:
    return load_case(CANDIDATE_CASE)


def _case_from_record(record: dict[str, object]) -> DeviceCase:
    return DeviceCase.model_validate(record)


def diagnostic_variants(
    parent: DeviceCase,
) -> tuple[tuple[str, str, DeviceCase], ...]:
    """Return ordered R10 one-factor probes; no probe changes a fixed gate."""
    baseline = parent.model_copy(
        update={"solver": parent.solver.model_copy(update={"resolution": 10})}
    )

    def monitor_variant(displacement: float) -> DeviceCase:
        solver = baseline.solver.model_copy(
            update={
                "monitor_displacements_um": {
                    "upper": displacement,
                    "lower": displacement,
                }
            }
        )
        return baseline.model_copy(update={"solver": solver})

    lead_record = baseline.model_dump(mode="json")
    for path in lead_record["geometry"]["paths"]:
        if path["name"] in {"upper_lead", "lower_lead"}:
            path["end"][0] += 2.0
            path["samples"] += 4
    lead_record["boundaries"]["cell_size_um"][0] += 4.0
    longer_leads = _case_from_record(lead_record)

    pml_record = baseline.model_dump(mode="json")
    pml_record["boundaries"]["cell_size_um"][0] += 2.0
    farther_pml = _case_from_record(pml_record)

    padding_record = baseline.model_dump(mode="json")
    padding_delta = 1.75 - float(baseline.boundaries.padding_um)
    padding_record["boundaries"]["padding_um"] = 1.75
    padding_record["boundaries"]["cell_size_um"] = [
        dimension + 2.0 * padding_delta
        for dimension in padding_record["boundaries"]["cell_size_um"]
    ]
    padding_high = _case_from_record(padding_record)

    branch_record = baseline.model_dump(mode="json")
    for path in branch_record["geometry"]["paths"]:
        if path["name"] in {"upper_branch", "lower_branch"}:
            path["length_um"] += 4.0
        elif path["name"] in {"upper_lead", "lower_lead"}:
            path["start"][0] += 4.0
            path["end"][0] += 4.0
    for port in branch_record["ports"]:
        if port["name"] in {"upper", "lower"}:
            port["position_um"][0] += 4.0
    branch_record["boundaries"]["cell_size_um"][0] += 8.0
    longer_branches = _case_from_record(branch_record)

    separation_record = baseline.model_dump(mode="json")
    for path in separation_record["geometry"]["paths"]:
        if path["name"] == "upper_branch":
            path["offset_um"] = 2.0
        elif path["name"] == "lower_branch":
            path["offset_um"] = -2.0
        elif path["name"] == "upper_lead":
            path["start"][1] = path["end"][1] = 2.25
        elif path["name"] == "lower_lead":
            path["start"][1] = path["end"][1] = -2.25
    for port in separation_record["ports"]:
        if port["name"] == "upper":
            port["position_um"][1] = 2.25
        elif port["name"] == "lower":
            port["position_um"][1] = -2.25
    reduced_separation = _case_from_record(separation_record)

    return (
        ("baseline", "baseline", baseline),
        ("monitors_toward_split_0.5um", "monitor_distance", monitor_variant(0.5)),
        ("monitors_away_from_split_0.5um", "monitor_distance", monitor_variant(-0.5)),
        ("output_leads_longer_2um", "output_lead_length", longer_leads),
        ("pml_distance_farther_1um", "pml_distance", farther_pml),
        ("padding_high", "padding", padding_high),
        ("branches_longer_4um", "branch_adiabaticity", longer_branches),
        (
            "branch_separation_reduced_1.5um",
            "branch_separation",
            reduced_separation,
        ),
    )


def validate_diagnostic_variant(
    parent: DeviceCase,
    variant: DeviceCase,
    factor: str,
) -> dict[str, object]:
    """Fail closed unless the R10 probe contains exactly its allowed diff."""
    changed = _structural_diff(parent.canonical_record(), variant.canonical_record())
    allowed_by_factor = {
        "baseline": {"solver.resolution"},
        "monitor_distance": {
            "solver.resolution",
            "solver.monitor_displacements_um.upper",
            "solver.monitor_displacements_um.lower",
        },
        "output_lead_length": {
            "solver.resolution",
            "geometry.paths[3].end[0]",
            "geometry.paths[3].samples",
            "geometry.paths[4].end[0]",
            "geometry.paths[4].samples",
            "boundaries.cell_size_um[0]",
        },
        "pml_distance": {
            "solver.resolution",
            "boundaries.cell_size_um[0]",
        },
        "padding": {
            "solver.resolution",
            "boundaries.padding_um",
            "boundaries.cell_size_um[0]",
            "boundaries.cell_size_um[1]",
        },
        "branch_adiabaticity": {
            "solver.resolution",
            "geometry.paths[1].length_um",
            "geometry.paths[2].length_um",
            "geometry.paths[3].start[0]",
            "geometry.paths[3].end[0]",
            "geometry.paths[4].start[0]",
            "geometry.paths[4].end[0]",
            "ports[1].position_um[0]",
            "ports[2].position_um[0]",
            "boundaries.cell_size_um[0]",
        },
        "branch_separation": {
            "solver.resolution",
            "geometry.paths[1].offset_um",
            "geometry.paths[2].offset_um",
            "geometry.paths[3].start[1]",
            "geometry.paths[3].end[1]",
            "geometry.paths[4].start[1]",
            "geometry.paths[4].end[1]",
            "ports[1].position_um[1]",
            "ports[2].position_um[1]",
        },
    }
    if factor not in allowed_by_factor:
        raise ValueError(f"unsupported diagnostic factor: {factor}")
    allowed = allowed_by_factor[factor]
    dependent_prefixes_by_factor = {
        "output_lead_length": (
            "canonical_geometry.paths[2].",
            "canonical_geometry.paths[4].",
        ),
        "branch_adiabaticity": (
            "canonical_geometry.paths[1].",
            "canonical_geometry.paths[2].",
            "canonical_geometry.paths[3].",
            "canonical_geometry.paths[4].",
            "canonical_geometry.ports[1].",
            "canonical_geometry.ports[2].",
        ),
        "branch_separation": (
            "canonical_geometry.paths[1].",
            "canonical_geometry.paths[2].",
            "canonical_geometry.paths[3].",
            "canonical_geometry.paths[4].",
            "canonical_geometry.ports[1].",
            "canonical_geometry.ports[2].",
        ),
    }
    dependent_prefixes = dependent_prefixes_by_factor.get(factor, ())
    disallowed = sorted(
        path
        for path in set(changed) - allowed
        if not path.startswith(dependent_prefixes)
    )
    missing = sorted(allowed - set(changed))
    if disallowed or missing:
        details = [
            *(f"unexpected:{path}" for path in disallowed),
            *(f"missing:{path}" for path in missing),
        ]
        raise ValueError(
            "diagnostic changes disallowed fields: " + ", ".join(details)
        )
    return {
        "condition_factor": factor,
        "changed_paths": changed,
        "allowed_paths": sorted(allowed),
        "allowed_dependent_prefixes": list(dependent_prefixes),
        "accepted": True,
    }


def _path(case: DeviceCase, name: str) -> Any:
    return next(path for path in case.geometry.paths if path.name == name)


def y_geometry_monitor_audit(case: DeviceCase) -> dict[str, object]:
    """Derive connectivity and monitor/PML clearances from canonical geometry."""
    upper_branch = _centerline(_path(case, "upper_branch"))
    lower_branch = _centerline(_path(case, "lower_branch"))
    upper_lead = _centerline(_path(case, "upper_lead"))
    lower_lead = _centerline(_path(case, "lower_lead"))
    throat = next(
        polygon for polygon in case.geometry.polygons if polygon.name == "connected_throat"
    )
    throat_vertices = tuple(throat.vertices)
    throat_exit_x = max(point[0] for point in throat_vertices)
    throat_exit_y = sorted(point[1] for point in throat_vertices if point[0] == throat_exit_x)
    branch_half_width = float(_path(case, "upper_branch").width_um) / 2.0
    branch_edges = sorted(
        (
            lower_branch.start_point[1] - branch_half_width,
            lower_branch.start_point[1] + branch_half_width,
            upper_branch.start_point[1] - branch_half_width,
            upper_branch.start_point[1] + branch_half_width,
        )
    )
    boundary_error = max(
        abs(branch_edges[0] - throat_exit_y[0]),
        abs(branch_edges[-1] - throat_exit_y[-1]),
        abs(branch_edges[1] - branch_edges[2]),
        abs(upper_branch.start_point[0] - throat_exit_x),
        abs(lower_branch.start_point[0] - throat_exit_x),
    )
    mirror_error = max(
        math.dist(upper, (lower[0], -lower[1]))
        for upper, lower in zip(upper_branch.points, lower_branch.points)
    )
    continuity_error = max(
        math.dist(upper_branch.end_point, upper_lead.start_point),
        math.dist(lower_branch.end_point, lower_lead.start_point),
    )
    layout = build_path_layout(case, validate_ports=True)
    ports = {port.name: port for port in layout.ports}
    case_ports = {port.name: port for port in case.ports}
    output_ports = {name: case_ports[name] for name in ("upper", "lower")}
    leads = {"upper": upper_lead, "lower": lower_lead}
    split_x = upper_branch.start_point[0]
    cell = case.boundaries.cell_size_um
    if cell is None:
        raise ValueError("WP-08C requires an explicit physical cell")
    pml_inner_x = cell[0] / 2.0 - case.boundaries.pml_um
    monitor_distance = {
        name: port.position_um[0] - split_x for name, port in output_ports.items()
    }
    before_monitor = {
        name: port.position_um[0] - leads[name].start_point[0]
        for name, port in output_ports.items()
    }
    after_monitor = {
        name: leads[name].end_point[0] - port.position_um[0]
        for name, port in output_ports.items()
    }
    monitor_to_pml = {
        name: pml_inner_x - port.position_um[0] for name, port in output_ports.items()
    }
    lead_to_pml = {
        name: pml_inner_x - leads[name].end_point[0] for name in output_ports
    }
    outward_tangents = {
        name: list(ports[name].outward_tangent) for name in output_ports
    }
    mode_searches = {
        name: list(range(port.mode_band.first, port.mode_band.last + 1))
        for name, port in output_ports.items()
    }
    ports_accepted = {
        port.name: (port.role, port.direction, port.mode_band.first, port.mode_band.last)
        for port in case.ports
    } == {
        "in": ("active_input", "toward_device", 1, 1),
        "upper": ("forward_output", "away_from_device", 1, 1),
        "lower": ("forward_output", "away_from_device", 1, 1),
    }
    tolerance = case.geometry.geometric_tolerance_um
    accepted = bool(
        boundary_error <= tolerance
        and mirror_error <= tolerance
        and continuity_error <= tolerance
        and outward_tangents == {"upper": [1.0, 0.0], "lower": [1.0, 0.0]}
        and mode_searches == {"upper": [1], "lower": [1]}
        and ports_accepted
        and cell == (44.0, 12.0)
        and all(value > 0.0 for value in before_monitor.values())
        and all(value > 0.0 for value in monitor_to_pml.values())
    )
    return {
        "case_id": case.case_id,
        "output_monitor_distance_from_split_um": monitor_distance,
        "uniform_lead_before_monitor_um": before_monitor,
        "uniform_lead_after_monitor_um": after_monitor,
        "monitor_to_pml_inner_distance_um": monitor_to_pml,
        "lead_end_to_pml_inner_distance_um": lead_to_pml,
        "pml_um": case.boundaries.pml_um,
        "padding_um": case.boundaries.padding_um,
        "cell_size_um": list(cell),
        "throat_branch_boundary_error_um": boundary_error,
        "maximum_branch_mirror_error_um": mirror_error,
        "branch_output_lead_continuity_error_um": continuity_error,
        "output_outward_tangents": outward_tangents,
        "output_mode_search_bands": mode_searches,
        "port_roles_directions_modes_accepted": ports_accepted,
        "geometric_tolerance_um": tolerance,
        "accepted": accepted,
    }


def normalized_output_imbalance(
    output_fluxes: Mapping[str, object],
) -> dict[str, object]:
    """Apply the exact WP-08C imbalance formula to physical outward flux."""
    reasons: list[str] = []
    if set(output_fluxes) != {"upper", "lower"}:
        reasons.append("output flux evidence must contain exactly upper and lower")
    try:
        upper = float(output_fluxes["upper"])
        lower = float(output_fluxes["lower"])
    except (KeyError, TypeError, ValueError):
        upper = lower = float("nan")
    if not math.isfinite(upper) or not math.isfinite(lower):
        reasons.append("output fluxes must be finite")
    elif upper <= 0.0 or lower <= 0.0:
        reasons.append("output fluxes must be positive")
    numerator = abs(upper - lower)
    denominator = upper + lower
    if not math.isfinite(denominator):
        reasons.append("imbalance denominator must be finite")
    elif denominator <= 0.0:
        reasons.append("imbalance denominator must be positive")
    imbalance = numerator / denominator if math.isfinite(denominator) and denominator > 0.0 else None
    usable = not reasons and imbalance is not None and math.isfinite(imbalance)
    return {
        "upper_outward_signed_flux": upper,
        "lower_outward_signed_flux": lower,
        "numerator": numerator,
        "denominator": denominator,
        "imbalance": imbalance,
        "usable": usable,
        "accepted": bool(usable and imbalance is not None and imbalance <= 0.02),
        "invalidity_reasons": reasons,
    }


def metric_preflight(record: Mapping[str, object]) -> dict[str, object]:
    metrics = dict(record.get("metrics", {}))
    reasons: list[str] = []
    output_ledgers = metrics.get("output_modal_ledgers")
    aggregate = metrics.get("aggregate_modal_ledger")
    if not isinstance(output_ledgers, Mapping) or set(output_ledgers) != {"upper", "lower"}:
        reasons.append("output modal ledgers must contain exactly upper and lower")
        output_ledgers = {}
    for name in ("upper", "lower"):
        ledger = output_ledgers.get(name) if isinstance(output_ledgers, Mapping) else None
        if not isinstance(ledger, Mapping):
            reasons.append(f"{name} modal ledger is missing")
            continue
        for field in ("search_complete", "coverage_consistent", "purity_usable"):
            if ledger.get(field) is not True:
                reasons.append(f"{name} modal ledger {field} is false")
        if "legacy_forward_mode_over_signed_flux_ratio" not in ledger:
            reasons.append(f"{name} legacy flux-normalized diagnostic is missing")
        try:
            purity = float(ledger["purity"])
        except (KeyError, TypeError, ValueError):
            purity = float("nan")
        if not math.isfinite(purity) or not 0.95 <= purity <= 1.0:
            reasons.append(f"{name} corrected purity fails fixed 0.95 gate")
    if not isinstance(aggregate, Mapping):
        reasons.append("aggregate modal ledger is missing")
        aggregate = {}
    for field in ("search_complete", "coverage_consistent", "purity_usable"):
        if aggregate.get(field) is not True:
            reasons.append(f"aggregate modal ledger {field} is false")
    if "legacy_forward_mode_over_signed_flux_ratio" not in aggregate:
        reasons.append("aggregate legacy flux-normalized diagnostic is missing")
    try:
        aggregate_purity = float(aggregate["purity"])
    except (KeyError, TypeError, ValueError):
        aggregate_purity = float("nan")
    if not math.isfinite(aggregate_purity) or not 0.95 <= aggregate_purity <= 1.0:
        reasons.append("aggregate corrected purity fails fixed 0.95 gate")
    imbalance = normalized_output_imbalance(
        metrics.get("output_fluxes", {})
        if isinstance(metrics.get("output_fluxes"), Mapping)
        else {}
    )
    if imbalance["usable"] is not True:
        reasons.extend(str(reason) for reason in imbalance["invalidity_reasons"])
    elif imbalance["accepted"] is not True:
        reasons.append("imbalance exceeds fixed 0.02 gate")
    for field in ("power_balance_residual", "total_transmission"):
        try:
            value = float(metrics[field])
        except (KeyError, TypeError, ValueError):
            value = float("nan")
        if not math.isfinite(value):
            reasons.append(f"physical metric {field} is not finite")
    try:
        residual = float(metrics["power_balance_residual"])
    except (KeyError, TypeError, ValueError):
        residual = float("nan")
    if math.isfinite(residual) and residual > 0.02:
        reasons.append("power residual exceeds fixed 0.02 gate")
    if metrics.get("accepted") is not True:
        reasons.append("backend acceptance is false")
    return {
        "accepted": not reasons,
        "failures": reasons,
        "imbalance": imbalance,
        "output_modal_ledgers": output_ledgers,
        "aggregate_modal_ledger": aggregate,
    }


def build_preflight(
    case: DeviceCase,
    source_identity: Mapping[str, object],
    diagnostic_record: Mapping[str, object],
) -> dict[str, object]:
    source = validate_source_identity(dict(source_identity))
    levels = [
        case.model_copy(
            update={"solver": case.solver.model_copy(update={"resolution": resolution})}
        )
        for resolution in (10, 14, 18)
    ]
    lineage = validate_convergence_lineage(levels, source)
    geometry = y_geometry_monitor_audit(case)
    metrics = metric_preflight(diagnostic_record)
    failures = []
    if geometry["accepted"] is not True:
        failures.append("geometry preflight failed")
    if metrics["accepted"] is not True:
        failures.extend(str(reason) for reason in metrics["failures"])
    if diagnostic_record.get("case_id") != case.case_id:
        failures.append("diagnostic record case does not match preflight case")
    return {
        "case_id": case.case_id,
        "source_identity": source,
        "physical_parent_fingerprint": lineage["parent_fingerprint"],
        "geometry_audit": geometry,
        "metric_audit": metrics,
        "failures": failures,
        "accepted": not failures,
    }


def run_diagnostics(
    case: DeviceCase,
    source_identity: Mapping[str, object],
    runner: Callable[[str, DeviceCase], dict[str, object]],
) -> dict[str, object]:
    """Run ordered R10 one-factor probes and preflight the baseline record."""
    source = validate_source_identity(dict(source_identity))
    records = []
    for condition, factor, variant in diagnostic_variants(case):
        lineage = validate_diagnostic_variant(case, variant, factor)
        result = runner(condition, variant)
        if int(result.get("resolution", -1)) != 10:
            raise ValueError(f"diagnostic {condition} did not return an R10 record")
        records.append(
            {
                "condition": condition,
                "factor": factor,
                "lineage": lineage,
                "geometry_audit": y_geometry_monitor_audit(variant),
                "result": result,
            }
        )
    baseline = records[0]["result"]
    return {
        "case_id": case.case_id,
        "source_identity": source,
        "records": records,
        "preflight": build_preflight(case, source, baseline),
    }


def _record_failures(
    record: Mapping[str, object], *, drift: float | None = None
) -> tuple[str, ...]:
    metrics = dict(record.get("metrics", {}))
    output_ledgers = metrics.get("output_modal_ledgers")
    aggregate = metrics.get("aggregate_modal_ledger")
    failures: list[str] = []
    imbalance = normalized_output_imbalance(
        metrics.get("output_fluxes", {})
        if isinstance(metrics.get("output_fluxes"), Mapping)
        else {}
    )
    purities = (
        {name: float(dict(ledger)["purity"]) for name, ledger in output_ledgers.items()}
        if isinstance(output_ledgers, Mapping)
        else None
    )
    usability = (
        {name: dict(ledger).get("purity_usable") is True for name, ledger in output_ledgers.items()}
        if isinstance(output_ledgers, Mapping)
        else None
    )
    failures.extend(
        qualification_failures(
            metrics,
            per_output_purities=purities,
            per_output_usability=usability,
            imbalance=(float(imbalance["imbalance"]) if imbalance["usable"] else None),
            drift=drift,
        )
    )
    if not isinstance(output_ledgers, Mapping) or set(output_ledgers) != {"upper", "lower"}:
        failures.append("output modal ledger evidence is missing or incomplete")
    else:
        for name, ledger_value in output_ledgers.items():
            ledger = dict(ledger_value)
            if ledger.get("search_complete") is not True:
                failures.append(f"output {name} mode search is incomplete")
            if ledger.get("coverage_consistent") is not True:
                failures.append(f"output {name} modal coverage is inconsistent")
            if ledger.get("purity_accepted") is not True:
                failures.append(f"output {name} corrected purity is not accepted")
    if not isinstance(aggregate, Mapping):
        failures.append("aggregate modal ledger evidence is missing")
    else:
        try:
            aggregate_purity = float(aggregate["purity"])
        except (KeyError, TypeError, ValueError):
            aggregate_purity = float("nan")
        if aggregate.get("search_complete") is not True:
            failures.append("aggregate mode search is incomplete")
        if aggregate.get("coverage_consistent") is not True:
            failures.append("aggregate modal coverage is inconsistent")
        if (
            not math.isfinite(aggregate_purity)
            or aggregate_purity < 0.95
            or aggregate_purity > 1.0
            or aggregate.get("purity_usable") is not True
            or aggregate.get("purity_accepted") is not True
        ):
            failures.append("aggregate corrected purity is not accepted")
    if imbalance["usable"] is not True:
        failures.append("symmetric output imbalance is unusable")
    elif imbalance["accepted"] is not True:
        failures.append("symmetric output imbalance exceeds 0.02")
    if metrics.get("accepted") is not True:
        failures.append("backend acceptance is false")
    return tuple(dict.fromkeys(failures))


def run_convergence(
    case: DeviceCase,
    source_identity: Mapping[str, object],
    preflight: Mapping[str, object],
    runner: Callable[[DeviceCase], dict[str, object]],
) -> dict[str, object]:
    """Run exactly R10/R14/R18 only for the accepted exact-parent preflight."""
    if preflight.get("accepted") is not True:
        return {
            "case_id": case.case_id,
            "classification": "not_run_preflight_rejected",
            "records": [],
            "failures": list(preflight.get("failures", [])),
            "eligible_for_sensitivity": False,
        }
    levels = [
        case.model_copy(
            update={"solver": case.solver.model_copy(update={"resolution": resolution})}
        )
        for resolution in (10, 14, 18)
    ]
    lineage = validate_convergence_lineage(levels, source_identity)
    if preflight.get("physical_parent_fingerprint") != lineage["parent_fingerprint"]:
        return {
            "case_id": case.case_id,
            "classification": "not_run_preflight_identity_mismatch",
            "records": [],
            "failures": ["preflight physical parent does not match convergence parent"],
            "eligible_for_sensitivity": False,
        }
    records = [runner(level) for level in levels]
    if [int(record["resolution"]) for record in records] != [10, 14, 18]:
        raise ValueError("convergence runner did not return exact R10/R14/R18 records")
    transmissions = [float(dict(record["metrics"])["total_transmission"]) for record in records]
    drift = abs(transmissions[-1] - transmissions[-2])
    failures: list[str] = []
    for index, record in enumerate(records):
        for failure in _record_failures(record, drift=drift if index == 2 else None):
            failures.append(f"R{record['resolution']}: {failure}")
    return {
        "case_id": case.case_id,
        "preflight": dict(preflight),
        "convergence_identity": lineage,
        "records": records,
        "r14_to_r18_transmission_drift": drift,
        "failures": failures,
        "eligible_for_sensitivity": not failures,
        "classification": (
            "accepted_convergence_pending_sensitivity"
            if not failures
            else "rejected_convergence"
        ),
    }


def run_sensitivity(
    case: DeviceCase,
    convergence: Mapping[str, object],
    source_identity: Mapping[str, object],
    runner: Callable[[DeviceCase], dict[str, object]],
) -> dict[str, object]:
    """Run the inherited six OFAT variants only after accepted convergence."""
    if convergence.get("eligible_for_sensitivity") is not True:
        return {
            "case_id": case.case_id,
            "classification": "not_run_parent_rejected",
            "records": [],
            "parent_failures": list(convergence.get("failures", [])),
        }
    parent = case.model_copy(
        update={"solver": case.solver.model_copy(update={"resolution": 18})}
    )
    baseline = dict(list(convergence["records"])[-1])
    records = []
    failures: list[str] = []
    for condition, factor, variant in _sensitivity_variants(parent):
        lineage = validate_sensitivity_variant(parent, variant, factor, source_identity)
        result = runner(variant)
        absolute = list(_record_failures(result))
        base_metrics = dict(baseline["metrics"])
        result_metrics = dict(result["metrics"])
        deltas = {
            name: abs(float(result_metrics[name]) - float(base_metrics[name]))
            for name in ("total_transmission", "power_balance_residual", "mode_purity")
        }
        for name in ("upper", "lower"):
            base_ledger = dict(base_metrics["output_modal_ledgers"][name])
            result_ledger = dict(result_metrics["output_modal_ledgers"][name])
            deltas[f"output_purity.{name}"] = abs(
                float(result_ledger["purity"]) - float(base_ledger["purity"])
            )
            deltas[f"modal_coverage.{name}"] = abs(
                float(result_ledger["modal_coverage_fraction"])
                - float(base_ledger["modal_coverage_fraction"])
            )
        base_imbalance = normalized_output_imbalance(base_metrics["output_fluxes"])
        result_imbalance = normalized_output_imbalance(result_metrics["output_fluxes"])
        deltas["imbalance"] = abs(
            float(result_imbalance["imbalance"]) - float(base_imbalance["imbalance"])
        )
        delta_failures = [
            f"sensitivity delta {name} exceeds 0.02"
            for name, value in deltas.items()
            if value > 0.02
        ]
        item_failures = [*absolute, *delta_failures]
        failures.extend(f"{condition}: {failure}" for failure in item_failures)
        records.append(
            {
                "condition": condition,
                "factor": factor,
                "lineage": lineage,
                "result": result,
                "comparison": {
                    "deltas": deltas,
                    "failures": item_failures,
                    "accepted": not item_failures,
                },
            }
        )
    return {
        "case_id": case.case_id,
        "records": records,
        "failures": failures,
        "classification": "qualified" if not failures else "rejected_sensitivity",
    }


def _validate_bundle(
    root: Path,
    case: DeviceCase,
    versions: Mapping[str, str],
    source_identity: Mapping[str, object],
) -> dict[str, object]:
    """Validate one immutable WP-08C result bundle and return its ledger record."""
    manifest_path = root / "manifest.json"
    result_path = root / "result.json"
    input_path = root / "input.json"
    if not all(path.is_file() for path in (manifest_path, result_path, input_path)):
        raise ValueError(f"WP-08C result bundle is incomplete: {root}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    result = json.loads(result_path.read_text(encoding="utf-8"))
    observed_input = json.loads(input_path.read_text(encoding="utf-8"))
    if observed_input != case.canonical_record():
        raise ValueError(f"WP-08C bundle canonical input mismatch: {root}")
    source = validate_source_identity(result.get("source_identity"))
    if source != dict(source_identity) or manifest.get("source_identity") != source:
        raise ValueError(f"WP-08C bundle source identity mismatch: {root}")
    fingerprint = result_fingerprint(
        case=case,
        resolution=case.solver.resolution,
        solver_versions=versions,
        source_identity=source,
        study_id=STUDY_ID,
        parent_case=None,
    )
    if root.name != fingerprint or manifest.get("fingerprint") != fingerprint:
        raise ValueError(f"WP-08C bundle fingerprint mismatch: {root}")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise ValueError(f"WP-08C bundle manifest entries are missing: {root}")
    for item in files:
        path = root / str(item.get("path"))
        if (
            not path.is_file()
            or path.stat().st_size != item.get("bytes")
            or hashlib.sha256(path.read_bytes()).hexdigest() != item.get("sha256")
        ):
            raise ValueError(f"WP-08C bundle manifest hash mismatch: {path}")
    return {
        "case_id": result["case_id"],
        "resolution": result["resolution"],
        "metrics": result["metrics"],
        "power_checks": result.get("power_checks", {}),
        "multiport_metrics": result.get("multiport_metrics", {}),
        "incident_power": result["incident_power"],
        "reflected_power": result["reflected_power"],
        "total_transmitted_power": result["total_transmitted_power"],
        "desired_mode_power": result["desired_mode_power"],
        "result_path": str(root),
        "field_plot_path": str(root / "field_ez_magnitude.png"),
        "permittivity_plot_path": str(root / "permittivity.png"),
        "solver_log_path": str(root / "solver.log"),
        "producer_execution": result.get("execution", {}),
        "source_identity": source,
    }


def _bundle_runner(
    *,
    output: Path,
    execution: Mapping[str, object],
    versions: Mapping[str, str],
    source_identity: Mapping[str, object],
) -> Callable[[str, DeviceCase], dict[str, object]]:
    def run(condition: str, case: DeviceCase) -> dict[str, object]:
        fingerprint = result_fingerprint(
            case=case,
            resolution=case.solver.resolution,
            solver_versions=versions,
            source_identity=source_identity,
            study_id=STUDY_ID,
            parent_case=None,
        )
        destination = output / case.case_id / fingerprint
        if not destination.is_dir():
            log_path = (
                output
                / "captured-solver-output"
                / str(execution["execution_id"])
                / f"{condition}-r{case.solver.resolution}-{fingerprint[:12]}.log"
            )
            with _capture_solver_output(log_path):
                result = solve_device(case, case.solver.resolution)
            destination = publish_result(
                case=case,
                result=result,
                output_root=output,
                solver_versions=versions,
                study_id=STUDY_ID,
                solver_output_log=log_path.read_text(encoding="utf-8"),
                execution_metadata=execution,
                source_identity=source_identity,
            )
        return _validate_bundle(destination, case, versions, source_identity)

    return run


def _run_diagnostics_stage(output: Path) -> int:
    source = producer_identity(require_clean=True)
    execution = _execution(output, "diagnostics", source)
    versions = solver_versions()
    case = load_candidate()
    runner = _bundle_runner(
        output=output,
        execution=execution,
        versions=versions,
        source_identity=source,
    )
    summary = run_diagnostics(case, source, runner)
    summary.update(execution=execution, solver_versions=versions)
    root = output / "diagnostics" / case.case_id / str(execution["execution_id"])
    _write_json(root / "summary.json", summary)
    _manifest_tree(root, metadata={"execution": execution, "source_identity": source})
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="stage", required=True)
    diagnose = subparsers.add_parser("diagnose")
    diagnose.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args(argv)
    output = arguments.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    return _run_diagnostics_stage(output)


if __name__ == "__main__":
    raise SystemExit(main())
