from __future__ import annotations

import numpy as np
import pytest


def _convergence():
    from experiments.maxwell_solver.validation import convergence

    return convergence


def _residuals():
    from experiments.maxwell_solver.validation import residuals

    return residuals


def _normalization():
    from experiments.maxwell_solver.validation import normalization

    return normalization


def _regression():
    from experiments.maxwell_solver.validation import regression

    return regression


def test_less_than_limit_is_strict() -> None:
    report = _convergence().evaluate_gates(
        {"power_normalization_error": 1e-6},
        {"power_normalization_error": {"operator": "lt", "limit": 1e-6}},
    )

    assert not report.accepted
    assert report.failures == (
        "power_normalization_error: expected value < 1e-06, observed 1e-06",
    )


def test_overlap_lower_bound_is_inclusive() -> None:
    report = _convergence().evaluate_gates(
        {"tracked_mode_overlap": 0.80},
        {"tracked_mode_overlap": {"operator": "ge", "limit": 0.80}},
    )

    assert report.accepted
    assert report.failures == ()


def test_all_gate_failures_are_reported() -> None:
    report = _convergence().evaluate_gates(
        {"residual": float("nan")},
        {
            "residual": {"operator": "lt", "limit": 1e-8},
            "closure": {"operator": "lt", "limit": 1e-3},
        },
    )

    assert not report.accepted
    assert len(report.decisions) == 2
    assert "finite" in report.failures[0]
    assert "missing" in report.failures[1]


def test_require_accepted_raises_with_every_failure() -> None:
    report = _convergence().evaluate_gates(
        {"value": 2.0},
        {"value": {"operator": "lt", "limit": 1.0}},
    )

    with pytest.raises(_convergence().AcceptanceError, match="observed 2.0"):
        _convergence().require_accepted(report)


def test_generalized_eigenpair_residual_zero() -> None:
    ax = np.array([2.0 + 0.0j, 4.0 + 0.0j])
    bx = np.array([1.0 + 0.0j, 2.0 + 0.0j])

    assert _residuals().generalized_residual(ax, bx, 2.0) == pytest.approx(0.0)


def test_generalized_eigenpair_residual_has_hand_checked_scale() -> None:
    ax = np.array([2.0, 5.0])
    bx = np.array([1.0, 2.0])

    expected = 1.0 / np.sqrt(29.0)
    assert _residuals().generalized_residual(ax, bx, 2.0) == pytest.approx(
        expected
    )


def test_relative_error_requires_nonzero_reference() -> None:
    assert _residuals().relative_error(102.0, 100.0) == pytest.approx(0.02)
    with pytest.raises(ValueError, match="reference must be nonzero"):
        _residuals().relative_error(1.0, 0.0)


def test_deterministic_phase_makes_largest_component_positive_real() -> None:
    vector = np.array([1.0j, -3.0j, 2.0 + 0.0j])

    fixed = _normalization().deterministic_phase(vector)

    assert fixed[1].imag == pytest.approx(0.0, abs=1e-14)
    assert fixed[1].real == pytest.approx(3.0)
    assert np.linalg.norm(fixed) == pytest.approx(np.linalg.norm(vector))


def test_power_normalize_rejects_nonpositive_power() -> None:
    field = np.array([2.0 + 0.0j, 0.0 + 0.0j])
    normalized = _normalization().power_normalize(field, 4.0)
    assert normalized.tolist() == pytest.approx([1.0 + 0.0j, 0.0 + 0.0j])

    with pytest.raises(ValueError, match="power must be positive"):
        _normalization().power_normalize(field, 0.0)


def test_absolute_overlap_is_phase_invariant() -> None:
    reference = np.array([1.0 + 0.0j, 2.0j, -0.5 + 0.0j])
    rotated = reference * np.exp(0.73j)

    assert _regression().absolute_overlap(reference, rotated) == pytest.approx(
        1.0, abs=1e-12
    )

