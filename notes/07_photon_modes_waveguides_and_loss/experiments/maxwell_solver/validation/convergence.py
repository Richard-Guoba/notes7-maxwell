"""Declarative numerical acceptance decisions."""

from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
import math
from typing import Mapping, Any


@dataclass(frozen=True)
class GateDecision:
    name: str
    value: float | None
    operator: str
    limit: float
    passed: bool
    message: str


@dataclass(frozen=True)
class AcceptanceReport:
    accepted: bool
    decisions: tuple[GateDecision, ...]
    metrics: Mapping[str, Any]
    limits: Mapping[str, Any]
    failures: tuple[str, ...]


class AcceptanceError(RuntimeError):
    """Raised when one or more required numerical gates fail."""


_OPERATORS = {
    "lt": lambda value, limit: value < limit,
    "le": lambda value, limit: value <= limit,
    "gt": lambda value, limit: value > limit,
    "ge": lambda value, limit: value >= limit,
    "eq": lambda value, limit: value == limit,
}
_SYMBOLS = {"lt": "<", "le": "<=", "gt": ">", "ge": ">=", "eq": "=="}


_LOCKED_ACCEPTANCE: dict[tuple[str, str], dict[str, dict[str, float | str]]] = {
    ("analytic_mode", "circular_step_index"): {
        "root_residual": {"operator": "lt", "limit": 1e-12},
        "normalization_error": {"operator": "lt", "limit": 1e-6},
        "source_normalization_error": {"operator": "lt", "limit": 1e-6},
        "probability_closure_error": {"operator": "lt", "limit": 1e-12},
        "overlap_amplitude": {"operator": "ge", "limit": 0.9},
    },
    ("analytic_mode", "symmetric_slab"): {
        "root_residual": {"operator": "lt", "limit": 1e-12},
        "normalization_error": {"operator": "lt", "limit": 1e-5},
        "probability_closure_error": {"operator": "lt", "limit": 1e-12},
        "V_target_error": {"operator": "lt", "limit": 1e-5},
        "u_target_error": {"operator": "lt", "limit": 1e-5},
        "w_target_error": {"operator": "lt", "limit": 1e-5},
        "n_eff_target_error": {"operator": "lt", "limit": 1e-5},
        "overlap_amplitude_target_error": {"operator": "lt", "limit": 1e-5},
        "probability_target_error": {"operator": "lt", "limit": 1e-5},
    },
    ("waveguide_mode_2d", "symmetric_slab"): {
        "power_error": {"operator": "lt", "limit": 1e-6},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
        "tracked_overlap": {"operator": "ge", "limit": 0.8},
        "probability_closure_error": {"operator": "lt", "limit": 1e-3},
    },
    ("waveguide_mode_2d", "rectangular_waveguide"): {
        "mesh_neff_drift": {"operator": "lt", "limit": 1e-3},
        "domain_neff_drift": {"operator": "lt", "limit": 1e-3},
        "power_error": {"operator": "lt", "limit": 1e-6},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
        "tracked_overlap": {"operator": "ge", "limit": 0.8},
        "probability_closure_error": {"operator": "lt", "limit": 1e-3},
    },
    ("waveguide_mode_2d", "triangular_waveguide"): {
        "mesh_neff_drift": {"operator": "lt", "limit": 1e-3},
        "domain_neff_drift": {"operator": "lt", "limit": 1e-3},
        "power_error": {"operator": "lt", "limit": 1e-6},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
        "tracked_overlap": {"operator": "ge", "limit": 0.8},
        "probability_closure_error": {"operator": "lt", "limit": 1e-3},
    },
    ("coupled_waveguide_mode_2d", "uniform_rectangular_pair"): {
        "mesh_neff_drift": {"operator": "lt", "limit": 1e-3},
        "domain_neff_drift": {"operator": "lt", "limit": 1e-3},
        "power_error": {"operator": "lt", "limit": 1e-6},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
        "tracked_overlap": {"operator": "ge", "limit": 0.8},
        "probability_closure_error": {"operator": "lt", "limit": 1e-3},
        "localized_gram_deviation": {"operator": "lt", "limit": 1e-3},
        "two_state_basis_residual": {"operator": "lt", "limit": 1e-3},
        "full_global_vs_reduced_discrepancy": {
            "operator": "lt",
            "limit": 1e-3,
        },
    },
    ("cavity_eigenmode_3d", "rectangular_pec_cavity"): {
        "frequency_relative_error": {"operator": "lt", "limit": 0.02},
        "eigenpair_residual": {"operator": "lt", "limit": 1e-8},
    },
}


def locked_acceptance_limits(case: Any) -> dict[str, dict[str, float | str]]:
    """Return the immutable minimum policy for a supported physical case family."""
    geometry = getattr(case, "geometry", {})
    key = (getattr(case, "analysis_type", None), geometry.get("kind"))
    try:
        return deepcopy(_LOCKED_ACCEPTANCE[key])
    except KeyError as error:
        raise ValueError(f"no locked acceptance policy for {key}") from error


def _is_at_least_as_strict(
    locked: Mapping[str, Any], declared: Mapping[str, Any]
) -> bool:
    locked_operator = locked.get("operator")
    declared_operator = declared.get("operator")
    locked_limit = float(locked["limit"])
    declared_limit = float(declared["limit"])
    if locked_operator == "lt":
        return (
            declared_operator == "lt" and declared_limit <= locked_limit
        ) or (declared_operator == "le" and declared_limit < locked_limit)
    if locked_operator == "le":
        return declared_operator in {"lt", "le"} and declared_limit <= locked_limit
    if locked_operator == "gt":
        return (
            declared_operator == "gt" and declared_limit >= locked_limit
        ) or (declared_operator == "ge" and declared_limit > locked_limit)
    if locked_operator == "ge":
        return declared_operator in {"gt", "ge"} and declared_limit >= locked_limit
    return declared_operator == "eq" and declared_limit == locked_limit


def merge_locked_limits(
    locked: Mapping[str, Mapping[str, Any]],
    declared: Mapping[str, Mapping[str, Any]],
    *,
    require_declarations: bool,
) -> tuple[dict[str, dict[str, Any]], tuple[str, ...]]:
    """Merge policy without permitting omission or weakening to lower the floor."""
    effective = {name: dict(value) for name, value in locked.items()}
    failures: list[str] = []
    for name, minimum in locked.items():
        candidate = declared.get(name)
        if candidate is None:
            if require_declarations:
                failures.append(f"{name}: missing locked acceptance gate")
            continue
        if not _is_at_least_as_strict(minimum, candidate):
            failures.append(f"{name}: declared acceptance gate is weaker than locked policy")
            continue
        effective[name] = dict(candidate)
    for name, candidate in declared.items():
        if name not in effective:
            effective[name] = dict(candidate)
    return effective, tuple(failures)


def evaluate_gates(
    metrics: Mapping[str, Any],
    limits: Mapping[str, Mapping[str, Any]],
) -> AcceptanceReport:
    """Evaluate every declared gate, including missing and non-finite metrics."""
    decisions: list[GateDecision] = []
    for name, declaration in limits.items():
        operator = declaration.get("operator")
        limit = declaration.get("limit")
        if operator not in _OPERATORS:
            raise ValueError(f"unsupported acceptance operator: {operator}")
        if (
            not isinstance(limit, (int, float))
            or isinstance(limit, bool)
            or not math.isfinite(float(limit))
        ):
            raise ValueError(f"acceptance limit must be finite: {name}")
        limit = float(limit)

        if name not in metrics:
            message = f"{name}: metric is missing"
            decisions.append(
                GateDecision(name, None, operator, limit, False, message)
            )
            continue
        observed = metrics[name]
        if (
            not isinstance(observed, (int, float))
            or isinstance(observed, bool)
            or not math.isfinite(float(observed))
        ):
            message = f"{name}: metric must be finite, observed {observed}"
            decisions.append(
                GateDecision(name, None, operator, limit, False, message)
            )
            continue
        value = float(observed)
        passed = bool(_OPERATORS[operator](value, limit))
        message = (
            f"{name}: passed"
            if passed
            else (
                f"{name}: expected value {_SYMBOLS[operator]} {limit}, "
                f"observed {value}"
            )
        )
        decisions.append(
            GateDecision(name, value, operator, limit, passed, message)
        )

    failures = tuple(
        decision.message for decision in decisions if not decision.passed
    )
    if not decisions:
        failures = ("no acceptance gates were evaluated",)
    return AcceptanceReport(
        accepted=not failures,
        decisions=tuple(decisions),
        metrics=dict(metrics),
        limits=dict(limits),
        failures=failures,
    )


def evaluate_locked_gates(case: Any, metrics: Mapping[str, Any]) -> AcceptanceReport:
    """Evaluate case declarations on top of the immutable physical minimum."""
    locked = locked_acceptance_limits(case)
    declared = getattr(case, "acceptance", {})
    effective, policy_failures = merge_locked_limits(
        locked, declared, require_declarations=True
    )
    numerical = evaluate_gates(metrics, effective)
    failures = policy_failures + numerical.failures
    return AcceptanceReport(
        accepted=not failures,
        decisions=numerical.decisions,
        metrics=numerical.metrics,
        limits=numerical.limits,
        failures=failures,
    )


def require_accepted(report: AcceptanceReport) -> None:
    """Raise one error containing every failed acceptance decision."""
    if not report.accepted:
        raise AcceptanceError("numerical acceptance failed: " + "; ".join(report.failures))
