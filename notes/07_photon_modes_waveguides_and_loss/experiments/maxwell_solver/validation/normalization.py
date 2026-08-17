"""Power normalization and deterministic complex phase conventions."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def normalization_error(value: complex, target: complex = 1.0) -> float:
    """Return absolute error from a requested normalization target."""
    error = float(abs(value - target))
    if not math.isfinite(error):
        raise ValueError("normalization error must be finite")
    return error


def deterministic_phase(
    vector: Any, reference_index: int | None = None
) -> np.ndarray:
    """Rotate a vector so a deterministic reference component is positive real."""
    array = np.asarray(vector, dtype=complex)
    if array.size == 0:
        raise ValueError("phase reference vector must be non-empty")
    flat = array.reshape(-1)
    if reference_index is None:
        reference_index = int(np.argmax(np.abs(flat)))
    if reference_index < 0 or reference_index >= flat.size:
        raise ValueError("phase reference index is out of range")
    reference = flat[reference_index]
    if not np.isfinite(reference.real) or not np.isfinite(reference.imag):
        raise ValueError("phase reference must be finite")
    if abs(reference) == 0.0:
        raise ValueError("phase reference must be nonzero")
    rotated = array * np.exp(-1j * np.angle(reference))
    return rotated


def power_normalize(field: Any, power: float) -> np.ndarray:
    """Scale a field so its declared positive power becomes one."""
    power = float(power)
    if not math.isfinite(power) or power <= 0.0:
        raise ValueError("power must be positive and finite")
    array = np.asarray(field, dtype=complex)
    if array.size == 0 or not np.all(np.isfinite(array)):
        raise ValueError("field must be non-empty and finite")
    return array / math.sqrt(power)

