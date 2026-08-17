"""Physical-invariant comparisons for cross-platform regression."""

from __future__ import annotations

from typing import Any

import numpy as np

from .residuals import relative_error


def absolute_overlap(
    left: Any,
    right: Any,
    weights: Any | None = None,
) -> float:
    """Return normalized overlap magnitude, invariant to global complex phase."""
    left_array = np.asarray(left, dtype=complex).reshape(-1)
    right_array = np.asarray(right, dtype=complex).reshape(-1)
    if left_array.shape != right_array.shape or left_array.size == 0:
        raise ValueError("overlap vectors must have one equal non-empty shape")
    if weights is None:
        weights_array = np.ones(left_array.shape, dtype=float)
    else:
        weights_array = np.asarray(weights, dtype=float).reshape(-1)
        if weights_array.shape != left_array.shape:
            raise ValueError("overlap weights must match vector shape")
        if np.any(weights_array < 0.0) or not np.all(np.isfinite(weights_array)):
            raise ValueError("overlap weights must be finite and nonnegative")

    inner = np.vdot(left_array, weights_array * right_array)
    left_norm = float(np.sqrt(np.vdot(left_array, weights_array * left_array).real))
    right_norm = float(
        np.sqrt(np.vdot(right_array, weights_array * right_array).real)
    )
    if left_norm <= 0.0 or right_norm <= 0.0:
        raise ValueError("overlap vectors must have nonzero weighted norm")
    overlap = float(abs(inner) / (left_norm * right_norm))
    return min(overlap, 1.0)


def metric_relative_errors(
    observed: dict[str, float],
    reference: dict[str, float],
) -> dict[str, float]:
    """Compare matching scalar metrics without bytewise assumptions."""
    missing = sorted(set(reference) - set(observed))
    if missing:
        raise ValueError(f"observed metrics are missing: {missing}")
    return {
        name: relative_error(observed[name], reference_value)
        for name, reference_value in reference.items()
    }

