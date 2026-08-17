"""Shared numerical acceptance decisions for the Notes 7 experiments."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


MESH_NEFF_DRIFT_THRESHOLD = 1e-3
DOMAIN_NEFF_DRIFT_THRESHOLD = 1e-3
POWER_ERROR_THRESHOLD = 1e-6
EIGENPAIR_RESIDUAL_THRESHOLD = 1e-8
TRACKED_OVERLAP_THRESHOLD = 0.80
PROBABILITY_CLOSURE_THRESHOLD = 1e-3


class ConvergenceError(RuntimeError):
    """Report every failed scientific acceptance gate."""


@dataclass(frozen=True)
class GateDecision:
    name: str
    value: float
    operator: str
    threshold: float
    passed: bool


def _finite_complex_sequence(
    values: Sequence[complex], label: str, *, minimum_length: int
) -> tuple[complex, ...]:
    result = tuple(complex(value) for value in values)
    if len(result) < minimum_length:
        raise ValueError(f"{label} must contain at least {minimum_length} values")
    if not all(math.isfinite(value.real) and math.isfinite(value.imag) for value in result):
        raise ValueError(f"{label} must contain only finite values")
    return result


def _finite_error_sequence(values: Sequence[float], label: str) -> tuple[float, ...]:
    result = tuple(float(value) for value in values)
    if not result:
        raise ValueError(f"{label} must not be empty")
    if not all(math.isfinite(value) and value >= 0.0 for value in result):
        raise ValueError(f"{label} must contain finite nonnegative values")
    return result


def _finite_overlap_sequence(values: Sequence[float]) -> tuple[float, ...]:
    result = tuple(float(value) for value in values)
    if not result:
        raise ValueError("tracked_overlaps must not be empty")
    if not all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in result):
        raise ValueError("tracked_overlaps must contain finite values in [0, 1]")
    return result


def _strictly_below(value: float, threshold: float) -> bool:
    """Apply the approved literal strict inequality."""
    return value < threshold


def _less_than_decision(name: str, value: float, threshold: float) -> GateDecision:
    return GateDecision(name, float(value), "<", threshold, _strictly_below(value, threshold))


def evaluate_convergence(
    *,
    mesh_neff: Sequence[complex],
    domain_neff: Sequence[complex],
    power_errors: Sequence[float],
    residuals: Sequence[float],
    tracked_overlaps: Sequence[float],
    closure_errors: Sequence[float],
) -> Sequence[GateDecision]:
    """Evaluate the six shared gates without weakening strict thresholds."""
    mesh = _finite_complex_sequence(mesh_neff, "mesh_neff", minimum_length=2)
    domain = _finite_complex_sequence(domain_neff, "domain_neff", minimum_length=2)
    powers = _finite_error_sequence(power_errors, "power_errors")
    eigenpair_residuals = _finite_error_sequence(residuals, "residuals")
    overlaps = _finite_overlap_sequence(tracked_overlaps)
    closures = _finite_error_sequence(closure_errors, "closure_errors")

    mesh_drift = abs(mesh[-1] - mesh[-2])
    domain_drift = abs(domain[-1] - domain[-2])
    minimum_overlap = min(overlaps)
    return (
        _less_than_decision(
            "mesh_neff_drift", mesh_drift, MESH_NEFF_DRIFT_THRESHOLD
        ),
        _less_than_decision(
            "domain_neff_drift", domain_drift, DOMAIN_NEFF_DRIFT_THRESHOLD
        ),
        _less_than_decision("power_error", max(powers), POWER_ERROR_THRESHOLD),
        _less_than_decision(
            "eigenpair_residual", max(eigenpair_residuals), EIGENPAIR_RESIDUAL_THRESHOLD
        ),
        GateDecision(
            "tracked_overlap",
            minimum_overlap,
            ">=",
            TRACKED_OVERLAP_THRESHOLD,
            minimum_overlap >= TRACKED_OVERLAP_THRESHOLD,
        ),
        _less_than_decision(
            "probability_closure_error",
            max(closures),
            PROBABILITY_CLOSURE_THRESHOLD,
        ),
    )


def require_all_gates(decisions: Sequence[GateDecision]) -> None:
    """Raise once with the name and value of every failed decision."""
    failures = tuple(decision for decision in decisions if not decision.passed)
    if failures:
        details = "; ".join(
            f"{decision.name}: {decision.value:.17g} "
            f"{decision.operator} {decision.threshold:.17g}"
            for decision in failures
        )
        raise ConvergenceError(f"Convergence gates failed: {details}")
