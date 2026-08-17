"""Analytic, finite-window-normalized Gaussian photon source primitives."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.constants import physical_constants
from scipy.special import erf


Z0 = physical_constants["characteristic impedance of vacuum"][0]


def slab_gaussian(
    x_um: np.ndarray,
    *,
    sigma_um: float,
    offset_um: float,
    phase_rad: float,
) -> np.ndarray:
    """Return a scalar Gaussian amplitude with an explicit global phase."""
    sigma = float(sigma_um)
    if not np.isfinite(sigma) or sigma <= 0:
        raise ValueError("sigma_um must be finite and positive")
    if not np.isfinite(offset_um) or not np.isfinite(phase_rad):
        raise ValueError("offset_um and phase_rad must be finite")
    x = np.asarray(x_um, dtype=float)
    return np.exp(-0.5 * ((x - offset_um) / sigma) ** 2 + 1j * phase_rad)


def _finite_gaussian_intensity_integral(sigma_um: float, offset_um: float, lower: float, upper: float) -> float:
    return float(
        np.sqrt(np.pi) * sigma_um / 2
        * (erf((upper - offset_um) / sigma_um) - erf((lower - offset_um) / sigma_um))
    )


def _forward_power(source: "VectorGaussianSource") -> complex:
    """Evaluate finite-window forward power from source parameters, not metadata."""
    xmin, xmax, ymin, ymax = source.integration_bounds_um
    x_integral = _finite_gaussian_intensity_integral(
        source.sigma_x_um, source.offset_um[0], xmin, xmax
    )
    y_integral = _finite_gaussian_intensity_integral(
        source.sigma_y_um, source.offset_um[1], ymin, ymax
    )
    jones_norm = sum(abs(value) ** 2 for value in source.jones)
    return complex(
        source.background_index
        / (2 * Z0)
        * jones_norm
        * abs(source.electric_scale) ** 2
        * x_integral
        * y_integral
        * 1e-12
    )


@dataclass(frozen=True)
class VectorGaussianSource:
    sigma_x_um: float
    sigma_y_um: float
    offset_um: tuple[float, float]
    jones: tuple[complex, complex]
    phase_rad: float
    background_index: float
    integration_bounds_um: tuple[float, float, float, float]
    electric_scale: complex
    power_w: complex

    def electric_xy(self, coords_um: np.ndarray) -> np.ndarray:
        coords = np.asarray(coords_um, dtype=float)
        if coords.ndim < 1 or coords.shape[0] != 2:
            raise ValueError("coords_um must have shape (2, ...)")
        envelope = np.exp(
            -0.5 * ((coords[0] - self.offset_um[0]) / self.sigma_x_um) ** 2
            -0.5 * ((coords[1] - self.offset_um[1]) / self.sigma_y_um) ** 2
            + 1j * self.phase_rad
        )
        return self.electric_scale * np.asarray(self.jones, dtype=complex).reshape((2,) + (1,) * envelope.ndim) * envelope

    def magnetic_xy(self, coords_um: np.ndarray) -> np.ndarray:
        electric = self.electric_xy(coords_um)
        factor = self.background_index / Z0
        return np.stack((-factor * electric[1], factor * electric[0]))


def vector_gaussian(
    *,
    sigma_x_um: float,
    sigma_y_um: float,
    offset_um: tuple[float, float],
    jones: tuple[complex, complex],
    phase_rad: float,
    background_index: float,
    integration_bounds_um: tuple[float, float, float, float],
) -> VectorGaussianSource:
    """Create a unit-electric-scale Gaussian source with analytic finite-window power."""
    sigma_x = float(sigma_x_um)
    sigma_y = float(sigma_y_um)
    index = float(background_index)
    if not np.isfinite(sigma_x) or sigma_x <= 0 or not np.isfinite(sigma_y) or sigma_y <= 0:
        raise ValueError("Gaussian widths must be finite and positive")
    if not np.isfinite(index) or index <= 0:
        raise ValueError("background_index must be finite and positive")
    if len(offset_um) != 2 or not all(np.isfinite(value) for value in offset_um):
        raise ValueError("offset_um must contain two finite values")
    if len(jones) != 2:
        raise ValueError("jones must contain exactly two components")
    jones_value = tuple(complex(value) for value in jones)
    jones_norm = sum(abs(value) ** 2 for value in jones_value)
    if not np.isfinite(jones_norm) or jones_norm == 0:
        raise ValueError("jones must have nonzero finite norm")
    if not np.isfinite(phase_rad):
        raise ValueError("phase_rad must be finite")
    if len(integration_bounds_um) != 4 or not all(np.isfinite(value) for value in integration_bounds_um):
        raise ValueError("integration_bounds_um must contain four finite values")
    xmin, xmax, ymin, ymax = (float(value) for value in integration_bounds_um)
    if not xmin < xmax or not ymin < ymax:
        raise ValueError("integration bounds must have positive area")
    source = VectorGaussianSource(
        sigma_x_um=sigma_x,
        sigma_y_um=sigma_y,
        offset_um=(float(offset_um[0]), float(offset_um[1])),
        jones=jones_value,
        phase_rad=float(phase_rad),
        background_index=index,
        integration_bounds_um=(xmin, xmax, ymin, ymax),
        electric_scale=1.0 + 0.0j,
        power_w=0.0j,
    )
    return replace(source, power_w=_forward_power(source))


def normalize_forward_power(source: VectorGaussianSource, tolerance: float = 1e-12) -> VectorGaussianSource:
    """Rescale a source so its analytic forward power is one watt."""
    if not isinstance(source, VectorGaussianSource):
        raise TypeError("source must be a VectorGaussianSource")
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be finite and positive")
    power = _forward_power(source)
    if abs(power.imag) > tolerance or power.real <= 0:
        raise ValueError("source must have positive real forward power")
    scale = 1 / np.sqrt(power.real)
    normalized = replace(source, electric_scale=source.electric_scale * scale)
    normalized_power = _forward_power(normalized)
    if abs(normalized_power - 1.0) > tolerance:
        raise RuntimeError("analytic source normalization failed")
    return replace(normalized, power_w=normalized_power)
