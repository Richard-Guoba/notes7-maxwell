"""Declarative numerical acceptance decisions."""

from __future__ import annotations

from dataclasses import dataclass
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
    return AcceptanceReport(
        accepted=not failures,
        decisions=tuple(decisions),
        metrics=dict(metrics),
        limits=dict(limits),
        failures=failures,
    )


def require_accepted(report: AcceptanceReport) -> None:
    """Raise one error containing every failed acceptance decision."""
    if not report.accepted:
        raise AcceptanceError("numerical acceptance failed: " + "; ".join(report.failures))

