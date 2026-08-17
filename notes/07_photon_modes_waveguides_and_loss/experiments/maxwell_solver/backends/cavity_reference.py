"""Closed-form resonances of a vacuum rectangular PEC cavity."""

from __future__ import annotations

import math
from numbers import Integral, Real
from typing import Sequence


_SPEED_OF_LIGHT_M_PER_S = 299_792_458.0


def cavity_frequency(
    lengths_m: Sequence[float], mode_indices: Sequence[int]
) -> float:
    """Return the vacuum PEC-cavity resonance for nonnegative mode indices.

    The rectangular-cavity dispersion relation is
    ``f = c / 2 * sqrt((m/Lx)^2 + (n/Ly)^2 + (p/Lz)^2)``.
    """
    if len(lengths_m) != 3 or len(mode_indices) != 3:
        raise ValueError("lengths_m and mode_indices must each contain three values")
    if any(
        isinstance(length, bool)
        or not isinstance(length, Real)
        or not math.isfinite(float(length))
        or float(length) <= 0.0
        for length in lengths_m
    ):
        raise ValueError("cavity lengths must be finite positive real values")
    if any(
        isinstance(index, bool) or not isinstance(index, Integral) or index < 0
        for index in mode_indices
    ):
        raise ValueError("mode indices must be nonnegative integers")
    if not any(mode_indices):
        raise ValueError("at least one mode index must be nonzero")

    squared_wavenumber = sum(
        (int(index) / float(length)) ** 2
        for length, index in zip(lengths_m, mode_indices, strict=True)
    )
    return 0.5 * _SPEED_OF_LIGHT_M_PER_S * math.sqrt(squared_wavenumber)
