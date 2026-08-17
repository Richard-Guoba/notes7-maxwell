"""Backend-neutral residual and relative-error calculations."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def generalized_residual(
    ax: Any,
    bx: Any,
    eigenvalue: complex,
) -> float:
    """Return a scale-independent generalized eigenpair residual."""
    ax_array = np.asarray(ax)
    bx_array = np.asarray(bx)
    if ax_array.shape != bx_array.shape:
        raise ValueError("Ax and Bx must have identical shapes")
    if ax_array.size == 0:
        raise ValueError("residual vectors must be non-empty")
    numerator = float(np.linalg.norm(ax_array - eigenvalue * bx_array))
    denominator = max(
        float(np.linalg.norm(ax_array)),
        abs(eigenvalue) * float(np.linalg.norm(bx_array)),
        float(np.finfo(float).eps),
    )
    result = numerator / denominator
    if not math.isfinite(result):
        raise ValueError("generalized residual must be finite")
    return result


def relative_error(value: float, reference: float) -> float:
    """Return absolute relative error against a finite nonzero reference."""
    if not math.isfinite(float(value)) or not math.isfinite(float(reference)):
        raise ValueError("value and reference must be finite")
    if reference == 0.0:
        raise ValueError("reference must be nonzero")
    return abs(float(value) - float(reference)) / abs(float(reference))

