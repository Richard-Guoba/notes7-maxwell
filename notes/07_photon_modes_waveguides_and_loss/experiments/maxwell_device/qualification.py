"""Fail-closed identity and numerical gates for qualification campaigns."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import copy
import hashlib
import json
import math
from typing import Any, Literal

from .case import DeviceCase


SensitivityFactor = Literal["pml", "padding", "port"]


def canonical_json(value: object) -> str:
    """Return the stable JSON representation used by every lineage digest."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _source_record(source_identity: Mapping[str, object]) -> dict[str, object]:
    record = copy.deepcopy(dict(source_identity))
    if record.get("git_clean") is not True:
        raise ValueError("source identity requires a clean producer commit")
    commit = record.get("git_commit")
    digest = record.get("solver_source_digest")
    if not isinstance(commit, str) or len(commit) != 40:
        raise ValueError("source identity requires a full producer commit")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("source identity requires a solver-source digest")
    canonical_json(record)
    return record


def _structural_diff(first: object, second: object, prefix: str = "") -> list[str]:
    if isinstance(first, Mapping) and isinstance(second, Mapping):
        changed: list[str] = []
        for key in sorted(set(first) | set(second), key=str):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in first or key not in second:
                changed.append(path)
            else:
                changed.extend(_structural_diff(first[key], second[key], path))
        return changed
    if isinstance(first, list) and isinstance(second, list):
        changed = []
        for index in range(max(len(first), len(second))):
            path = f"{prefix}[{index}]"
            if index >= len(first) or index >= len(second):
                changed.append(path)
            else:
                changed.extend(_structural_diff(first[index], second[index], path))
        return changed
    return [] if first == second else [prefix]


def convergence_parent_record(case: DeviceCase) -> dict[str, object]:
    """Canonical case with only the active grid resolution removed."""
    record = copy.deepcopy(case.canonical_record())
    del record["solver"]["resolution"]
    return record


def validate_convergence_lineage(
    cases: Sequence[DeviceCase], source_identity: Mapping[str, object]
) -> dict[str, object]:
    """Require exact physical identity while allowing resolution alone to vary."""
    if len(cases) < 2:
        raise ValueError("convergence lineage requires at least two runs")
    source = _source_record(source_identity)
    parent_records = [convergence_parent_record(case) for case in cases]
    reference = parent_records[0]
    for record in parent_records[1:]:
        changed = _structural_diff(reference, record)
        if changed:
            raise ValueError(
                "convergence identity differs outside solver.resolution: "
                + ", ".join(changed)
            )
    resolutions = [case.solver.resolution for case in cases]
    if len(set(resolutions)) != len(resolutions):
        raise ValueError("convergence resolutions must be distinct")
    parent_fingerprint = _digest(
        {"parent_case": reference, "source_identity": source}
    )
    runs = []
    for case in cases:
        runs.append(
            {
                "resolution": case.solver.resolution,
                "run_fingerprint": _digest(
                    {"case": case.canonical_record(), "source_identity": source}
                ),
                "parent_fingerprint": parent_fingerprint,
                "source_identity": canonical_json(source),
            }
        )
    return {
        "case_id": cases[0].case_id,
        "resolutions": resolutions,
        "changed_paths": ["solver.resolution"],
        "parent_fingerprint": parent_fingerprint,
        "parent_record": reference,
        "runs": runs,
    }


def _expected_boundary_cell(
    parent: DeviceCase, variant: DeviceCase, field: Literal["pml_um", "padding_um"]
) -> tuple[float, float]:
    parent_cell = parent.boundaries.cell_size_um
    variant_cell = variant.boundaries.cell_size_um
    if parent_cell is None or variant_cell is None:
        raise ValueError("boundary sensitivity requires explicit parent and variant cells")
    delta = getattr(variant.boundaries, field) - getattr(parent.boundaries, field)
    return parent_cell[0] + 2.0 * delta, parent_cell[1] + 2.0 * delta


def validate_sensitivity_variant(
    parent: DeviceCase,
    variant: DeviceCase,
    factor: SensitivityFactor,
    source_identity: Mapping[str, object],
) -> dict[str, object]:
    """Validate one documented sensitivity change against an unchanged parent."""
    source = _source_record(source_identity)
    parent_record = parent.canonical_record()
    variant_record = variant.canonical_record()
    changed = _structural_diff(parent_record, variant_record)
    if not changed:
        raise ValueError("sensitivity variant must differ from its parent")
    if factor == "pml":
        allowed = {
            "boundaries.pml_um",
            "boundaries.cell_size_um[0]",
            "boundaries.cell_size_um[1]",
        }
        factor_field = "pml_um"
    elif factor == "padding":
        allowed = {
            "boundaries.padding_um",
            "boundaries.cell_size_um[0]",
            "boundaries.cell_size_um[1]",
        }
        factor_field = "padding_um"
    elif factor == "port":
        allowed = set(changed)
        if not all(path.startswith("solver.monitor_displacements_um.") for path in changed):
            disallowed = [
                path
                for path in changed
                if not path.startswith("solver.monitor_displacements_um.")
            ]
            raise ValueError("port sensitivity changes disallowed fields: " + ", ".join(disallowed))
        factor_field = "monitor_displacements_um"
    else:
        raise ValueError(f"unsupported sensitivity factor: {factor}")
    disallowed = sorted(set(changed) - allowed)
    if disallowed:
        raise ValueError("sensitivity changes disallowed fields: " + ", ".join(disallowed))
    if factor in {"pml", "padding"}:
        required = allowed
        if set(changed) != required:
            raise ValueError(
                f"{factor} sensitivity must change only the factor and both dependent cell dimensions"
            )
        expected = _expected_boundary_cell(
            parent, variant, "pml_um" if factor == "pml" else "padding_um"
        )
        if any(
            abs(observed - wanted) > parent.geometry.geometric_tolerance_um
            for observed, wanted in zip(variant.boundaries.cell_size_um or (), expected)
        ):
            raise ValueError("incorrect dependent cell-size change")
        old_value: object = getattr(parent.boundaries, factor_field)
        new_value: object = getattr(variant.boundaries, factor_field)
    else:
        old_value = parent.solver.monitor_displacements_um
        new_value = variant.solver.monitor_displacements_um
    parent_fingerprint = _digest(
        {"case": parent_record, "source_identity": source}
    )
    run_fingerprint = _digest(
        {"case": variant_record, "source_identity": source}
    )
    return {
        "unchanged_parent_case_id": parent.case_id,
        "parent_fingerprint": parent_fingerprint,
        "run_fingerprint": run_fingerprint,
        "changed_parameter": factor,
        "parent_value": old_value,
        "variant_value": new_value,
        "changed_paths": changed,
        "source_identity": source,
        "source_identity_unchanged": True,
    }


def _number(metrics: Mapping[str, object], name: str) -> float | None:
    try:
        value = float(metrics[name])
    except (KeyError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def qualification_failures(
    metrics: Mapping[str, object],
    *,
    per_output_purities: Mapping[str, float] | None = None,
    per_output_usability: Mapping[str, bool] | None = None,
    imbalance: float | None = None,
    drift: float | None = None,
) -> tuple[str, ...]:
    """Apply the unchanged gates plus the no-overshoot success condition."""
    failures: list[str] = []
    residual = _number(metrics, "power_balance_residual")
    transmission = _number(metrics, "total_transmission")
    decay = _number(metrics, "field_decay_ratio")
    purity = _number(metrics, "mode_purity")
    overshoot = _number(metrics, "power_overshoot")
    if residual is None or abs(residual) > 0.02:
        failures.append("absolute signed power residual exceeds 0.02 or is unavailable")
    if transmission is None or transmission > 1.02:
        failures.append("total transmission exceeds the fixed 1.02 gate or is unavailable")
    if transmission is None or transmission > 1.0 or overshoot is None or overshoot > 0.0:
        failures.append("outgoing power exceeds incident power or overshoot is unavailable")
    if decay is None or decay > 0.001:
        failures.append("field decay exceeds 0.001 or is unavailable")
    if (
        purity is None
        or metrics.get("mode_purity_usable") is not True
        or purity < 0.95
        or purity > 1.0
    ):
        failures.append("aggregate mode purity is unusable or below 0.95")
    if metrics.get("nonnegative_reflection_accepted") is not True:
        failures.append("negative reflected flux exceeds tolerance or is unavailable")
    if metrics.get("nonnegative_output_fluxes_accepted") is not True:
        failures.append("negative output flux exceeds tolerance or is unavailable")
    if per_output_purities is not None:
        usability = per_output_usability or {}
        for name, value in per_output_purities.items():
            numeric = float(value)
            if (
                not math.isfinite(numeric)
                or usability.get(name) is not True
                or numeric < 0.95
                or numeric > 1.0
            ):
                failures.append(f"output {name} mode purity is below 0.95")
    if imbalance is not None and (not math.isfinite(imbalance) or imbalance > 0.02):
        failures.append("symmetric output imbalance exceeds 0.02")
    if drift is not None and (not math.isfinite(drift) or drift > 0.02):
        failures.append("R14-to-R18 transmission drift exceeds 0.02")
    return tuple(failures)
