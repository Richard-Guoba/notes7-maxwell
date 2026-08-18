"""Cross-platform scalar and complex-field comparisons for 2D results."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping

import numpy as np
from scipy.interpolate import RegularGridInterpolator

from ..model import BackendResult
from .convergence import AcceptanceReport, evaluate_gates, merge_locked_limits
from .regression import absolute_overlap


@dataclass(frozen=True)
class ModeComparison:
    """Two phase-invariant comparisons of equal sampled mode fields."""

    absolute_overlap: float
    phase_aligned_relative_error: float
    phase_rotation_rad: float


def _complex_component(value: Any) -> complex:
    if isinstance(value, Mapping) and {"real", "imag"} <= set(value):
        return complex(float(value["real"]), float(value["imag"]))
    return complex(value)


def accepted_result_reference(source: Path | bytes) -> dict[str, Any]:
    """Extract cross-platform physical scalars from an accepted result JSON."""
    if isinstance(source, bytes):
        record = json.loads(source.decode("utf-8"))
    else:
        record = json.loads(Path(source).read_text(encoding="utf-8"))
    metrics: dict[str, float] = {}
    modes = record.get("modes", [])
    if modes:
        principal = modes[0]
        for name in ("n_eff", "beta_per_um"):
            if name in principal:
                metrics[name] = _complex_component(principal[name]).real
        for name in (
            "u",
            "w",
            "core_confinement",
            "effective_area_um2",
        ):
            if name in principal:
                metrics[name] = float(principal[name])
    projections = record.get("projections", [])
    if projections:
        principal_projection = projections[0]
        if "complex_amplitude" in principal_projection:
            metrics["overlap_amplitude"] = abs(
                _complex_component(principal_projection["complex_amplitude"])
            )
        if "probability" in principal_projection:
            metrics["guided_probability"] = float(principal_projection["probability"])
    localized = record.get("source", {}).get("localized_basis")
    if isinstance(localized, Mapping):
        for name in (
            "kappa_per_um",
            "length_50_50_um",
            "length_full_transfer_um",
            "maximum_transferable_power",
        ):
            if name in localized:
                metrics[name] = float(localized[name])
    return {
        "metrics": metrics,
        "artifact_names": sorted(record.get("artifacts", {}).values()),
        "record": record,
    }


def load_complex_npz(source: Path | bytes) -> dict[str, np.ndarray]:
    """Reconstruct every explicit ``*_real``/``*_imag`` array pair."""
    fields: dict[str, np.ndarray] = {}
    archive_source = BytesIO(source) if isinstance(source, bytes) else source
    with np.load(archive_source, allow_pickle=False) as archive:
        for real_name in archive.files:
            if not real_name.endswith("_real"):
                continue
            base = real_name[: -len("_real")]
            imaginary_name = f"{base}_imag"
            if imaginary_name not in archive.files:
                raise ValueError(f"field archive is missing {imaginary_name}")
            fields[base] = np.asarray(archive[real_name], dtype=float) + 1j * np.asarray(
                archive[imaginary_name], dtype=float
            )
    if not fields:
        raise ValueError("field archive contains no complex array pairs")
    return fields


def compare_modes(
    reference: Any,
    observed: Any,
    *,
    phase_rotation_rad: float | None = None,
) -> ModeComparison:
    """Compare equal arrays after removing one arbitrary global complex phase."""
    left = np.asarray(reference, dtype=complex)
    right = np.asarray(observed, dtype=complex)
    if left.shape != right.shape or left.size == 0:
        raise ValueError("mode fields must have one equal non-empty shape")
    if not np.all(np.isfinite(left)) or not np.all(np.isfinite(right)):
        raise ValueError("mode fields must be finite")
    if phase_rotation_rad is None:
        inner = np.vdot(left.reshape(-1), right.reshape(-1))
        if abs(inner) == 0.0:
            phase = 0.0
        else:
            phase = float(np.angle(inner))
    else:
        phase = float(phase_rotation_rad)
    aligned = right * np.exp(-1j * phase)
    reference_norm = float(np.linalg.norm(left.reshape(-1)))
    if reference_norm == 0.0:
        raise ValueError("reference mode must have nonzero norm")
    relative_error = float(
        np.linalg.norm((aligned - left).reshape(-1)) / reference_norm
    )
    return ModeComparison(
        absolute_overlap=absolute_overlap(left, right),
        phase_aligned_relative_error=relative_error,
        phase_rotation_rad=phase,
    )


_VECTOR_COMPONENT = re.compile(r"^(?P<mode>.+)_[EH][xyz]$")


def _field_group(name: str) -> str:
    match = _VECTOR_COMPONENT.fullmatch(name)
    return match.group("mode") if match else name


def _shared_phase(
    names: list[str], reference: Mapping[str, Any], observed: Mapping[str, Any]
) -> float:
    normalized_inner = 0.0j
    for name in names:
        left = np.asarray(reference[name], dtype=complex)
        right = np.asarray(observed[name], dtype=complex)
        if left.shape != right.shape or left.size == 0:
            raise ValueError("mode fields must have one equal non-empty shape")
        if not np.all(np.isfinite(left)) or not np.all(np.isfinite(right)):
            raise ValueError("mode fields must be finite")
        scale = np.linalg.norm(left.reshape(-1)) * np.linalg.norm(right.reshape(-1))
        if scale > 0.0:
            normalized_inner += np.vdot(left.reshape(-1), right.reshape(-1)) / scale
    return 0.0 if abs(normalized_inner) == 0.0 else float(np.angle(normalized_inner))


def resample_rectilinear_field(
    reference_field: Any,
    reference_x: Any,
    reference_y: Any,
    target_x: Any,
    target_y: Any,
) -> np.ndarray:
    """Interpolate a complex field onto a second rectilinear sampling grid."""
    field = np.asarray(reference_field, dtype=complex)
    source_x = np.asarray(reference_x, dtype=float)
    source_y = np.asarray(reference_y, dtype=float)
    destination_x = np.asarray(target_x, dtype=float)
    destination_y = np.asarray(target_y, dtype=float)
    if source_x.ndim != 1 or source_y.ndim != 1:
        raise ValueError("reference coordinates must be one-dimensional")
    if destination_x.ndim != 1 or destination_y.ndim != 1:
        raise ValueError("target coordinates must be one-dimensional")
    if field.shape != (source_y.size, source_x.size):
        raise ValueError("reference field shape must be (len(y), len(x))")
    if min(source_x.size, source_y.size, destination_x.size, destination_y.size) < 2:
        raise ValueError("coordinate arrays must contain at least two samples")
    if not all(
        np.all(np.isfinite(values))
        for values in (field.real, field.imag, source_x, source_y, destination_x, destination_y)
    ):
        raise ValueError("field and coordinate arrays must be finite")
    if not np.all(np.diff(source_x) > 0.0) or not np.all(np.diff(source_y) > 0.0):
        raise ValueError("reference coordinates must be strictly increasing")
    if (
        destination_x.min() < source_x.min()
        or destination_x.max() > source_x.max()
        or destination_y.min() < source_y.min()
        or destination_y.max() > source_y.max()
    ):
        raise ValueError("target coordinates must lie inside the reference grid")

    grid_x, grid_y = np.meshgrid(destination_x, destination_y)
    points = np.column_stack((grid_y.reshape(-1), grid_x.reshape(-1)))
    real = RegularGridInterpolator((source_y, source_x), field.real)(points)
    imaginary = RegularGridInterpolator((source_y, source_x), field.imag)(points)
    return (real + 1j * imaginary).reshape(destination_y.size, destination_x.size)


def _relative_or_absolute_error(observed: float, reference: float) -> float:
    if reference == 0.0:
        return abs(observed)
    return abs(observed - reference) / abs(reference)


def compare_reference(
    linux_result: BackendResult,
    windows_result: Mapping[str, Any],
    fields: Mapping[str, Any],
    *,
    scalar_relative_tolerance: float = 1e-3,
    field_overlap_tolerance: float = 0.80,
    phase_aligned_error_tolerance: float = 1.0,
) -> AcceptanceReport:
    """Evaluate physical invariants without requiring bitwise mesh equality."""
    if scalar_relative_tolerance <= 0.0:
        raise ValueError("scalar_relative_tolerance must be positive")
    if not 0.0 <= field_overlap_tolerance <= 1.0:
        raise ValueError("field_overlap_tolerance must be between zero and one")
    reference_metrics = windows_result.get("metrics", {})
    if not isinstance(reference_metrics, Mapping):
        raise ValueError("windows_result.metrics must be an object")

    metrics: dict[str, float] = {}
    limits: dict[str, dict[str, float | str]] = {}
    for name, reference_value in reference_metrics.items():
        if name == "n_eff":
            metric_name = "n_eff_absolute_error"
            if name not in linux_result.metrics:
                metrics[metric_name] = math.nan
            else:
                metrics[metric_name] = abs(
                    float(linux_result.metrics[name]) - float(reference_value)
                )
            limits[metric_name] = {
                "operator": "lt",
                "limit": scalar_relative_tolerance,
            }
            continue
        if name not in linux_result.metrics:
            metrics[f"{name}_relative_error"] = math.nan
        else:
            metrics[f"{name}_relative_error"] = _relative_or_absolute_error(
                float(linux_result.metrics[name]), float(reference_value)
            )
        limits[f"{name}_relative_error"] = {
            "operator": "le",
            "limit": scalar_relative_tolerance,
        }

    groups: dict[str, list[str]] = {}
    for name in fields:
        groups.setdefault(_field_group(name), []).append(name)
    for group, names in groups.items():
        missing = [name for name in names if name not in linux_result.arrays]
        phase = (
            0.0
            if missing
            else _shared_phase(names, fields, linux_result.arrays)
        )
        metrics[f"{group}_shared_phase_rotation_rad"] = phase
        for name in names:
            metric_name = f"{name}_absolute_overlap"
            error_name = f"{name}_phase_aligned_relative_error"
            if missing:
                metrics[metric_name] = math.nan
                metrics[error_name] = math.nan
            else:
                comparison = compare_modes(
                    fields[name],
                    linux_result.arrays[name],
                    phase_rotation_rad=phase,
                )
                metrics[metric_name] = comparison.absolute_overlap
                metrics[error_name] = comparison.phase_aligned_relative_error
            limits[metric_name] = {
                "operator": "ge",
                "limit": field_overlap_tolerance,
            }
            limits[error_name] = {
                "operator": "le",
                "limit": phase_aligned_error_tolerance,
            }

    linux_inventory = sorted(linux_result.metadata.get("artifact_names", []))
    windows_inventory = sorted(windows_result.get("artifact_names", []))
    metrics["artifact_inventory_match"] = float(
        linux_inventory == windows_inventory
    )
    limits["artifact_inventory_match"] = {"operator": "eq", "limit": 1.0}

    direct_gates = {
        "mesh_neff_drift": {"operator": "lt", "limit": 1e-3},
        "domain_neff_drift": {"operator": "lt", "limit": 1e-3},
        "power_error": {"operator": "lt", "limit": 1e-6},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
        "probability_closure_error": {"operator": "lt", "limit": 1e-3},
        "tracked_overlap": {"operator": "ge", "limit": 0.80},
        "localized_gram_deviation": {"operator": "lt", "limit": 1e-3},
        "two_state_basis_residual": {"operator": "lt", "limit": 1e-3},
        "full_global_vs_reduced_discrepancy": {
            "operator": "lt",
            "limit": 1e-3,
        },
    }
    protected: dict[str, dict[str, float | str]] = {}
    for name, declaration in direct_gates.items():
        if name in linux_result.metrics:
            metrics[name] = float(linux_result.metrics[name])
            protected[name] = declaration
    policy_failures: list[str] = []
    for metadata_name in ("acceptance_limits", "driver_acceptance_limits"):
        declared_limits = linux_result.metadata.get(metadata_name, {})
        if not isinstance(declared_limits, Mapping):
            raise ValueError(f"result metadata {metadata_name} must be an object")
        for name, declaration in declared_limits.items():
            if name in linux_result.metrics:
                metrics[name] = float(linux_result.metrics[name])
            if name in protected:
                merged, failures = merge_locked_limits(
                    {name: protected[name]},
                    {name: declaration},
                    require_declarations=False,
                )
                protected[name] = merged[name]
                policy_failures.extend(
                    f"{metadata_name}.{failure}" for failure in failures
                )
            else:
                limits[name] = dict(declaration)
    limits.update(protected)
    numerical = evaluate_gates(metrics, limits)
    failures = tuple(policy_failures) + numerical.failures
    return AcceptanceReport(
        accepted=not failures,
        decisions=numerical.decisions,
        metrics=numerical.metrics,
        limits=numerical.limits,
        failures=failures,
    )
