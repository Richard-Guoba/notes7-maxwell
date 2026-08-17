"""Shared complex modal diagnostics and lossless two-guide algebra."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy.constants import speed_of_light
from scipy.optimize import linear_sum_assignment
from skfem import Functional
from skfem.helpers import cross, dot

from experiments.common.fem_modes import SolvedMode
from experiments.common.photon_sources import VectorGaussianSource


_PROBABILITY_TOLERANCE = 1e-3
_GRAM_TOLERANCE = 1e-3
# FEMWELL's power product omits the time-average factor 1/2 and integrates on
# square-micrometre coordinates.  Applying this factor to both SI E and H
# fields converts their physical time-averaged power into FEMWELL's unit-power
# coefficient convention.  The inverse converts modal coefficients to SI.
SI_FIELD_TO_FEMWELL = 1e-6 / np.sqrt(2.0)
FEMWELL_FIELD_TO_SI = 1.0 / SI_FIELD_TO_FEMWELL


@dataclass(frozen=True)
class ModeClassification:
    bound: bool
    polarization: str
    te_fraction: float
    symmetry: str | None


@dataclass(frozen=True)
class TrackingAssignment:
    previous_index: int
    current_index: int
    overlap: float
    accepted: bool
    reason: str | None


def vector_overlap(left: SolvedMode, right: SolvedMode) -> complex:
    """Return FEMWELL's left-conjugated, symmetrized vector power product."""
    from femwell.maxwell.waveguide import calculate_overlap

    return complex(
        calculate_overlap(
            left.basis,
            left.e,
            left.h,
            right.basis,
            right.e,
            right.h,
        )
    )


def source_mode_overlap(source: VectorGaussianSource, mode: SolvedMode) -> complex:
    """Project an SI-normalized analytic source onto a FEM mode.

    The FEM mesh coordinates are micrometres, while the analytic source uses
    physical time-averaged power with a factor of one half.  Multiplying each
    SI field by ``1e-6 / sqrt(2)`` supplies both the square-micrometre area
    conversion and FEMWELL's no-one-half self-overlap convention.
    """

    @Functional(dtype=complex)
    def overlap(w):
        electric_source = source.electric_xy(w.x) * SI_FIELD_TO_FEMWELL
        magnetic_source = source.magnetic_xy(w.x) * SI_FIELD_TO_FEMWELL
        return 0.5 * (
            cross(np.conj(electric_source), w["magnetic_mode"][0])
            + cross(w["electric_mode"][0], np.conj(magnetic_source))
        )

    return complex(
        overlap.assemble(
            mode.basis,
            electric_mode=mode.basis.interpolate(mode.e),
            magnetic_mode=mode.basis.interpolate(mode.h),
        )
    )


def _te_fraction(mode: SolvedMode) -> float:
    @Functional(dtype=float)
    def x_energy(w):
        return np.abs(w["electric"][0][0]) ** 2

    @Functional(dtype=float)
    def y_energy(w):
        return np.abs(w["electric"][0][1]) ** 2

    electric = mode.basis.interpolate(mode.e)
    x_value = float(x_energy.assemble(mode.basis, electric=electric))
    y_value = float(y_energy.assemble(mode.basis, electric=electric))
    total = x_value + y_value
    if not np.isfinite(total) or total <= 0:
        raise ValueError("mode has no finite transverse electric energy")
    return x_value / total


def _symmetry_label(mode: SolvedMode, symmetry_axis: str) -> str:
    try:
        coordinate_index = {"x": 0, "y": 1}[symmetry_axis]
    except KeyError as error:
        raise ValueError("symmetry_axis must be 'x', 'y', or None") from error

    (electric_t, electric_basis), _ = mode.basis.split(mode.e)
    coordinates = np.asarray(mode.basis.global_coordinates()).reshape(2, -1)
    reflected = coordinates.copy()
    reflected[coordinate_index] *= -1
    interpolator = electric_basis.interpolator(electric_t)
    try:
        field = np.asarray(interpolator(coordinates))
        reflected_field = np.asarray(interpolator(reflected))
    except ValueError as error:
        raise ValueError(
            f"symmetry_axis={symmetry_axis!r} requires a mirror-symmetric mesh domain"
        ) from error
    component_energies = np.sum(np.abs(field) ** 2, axis=1)
    component = int(np.argmax(component_energies))
    denominator = np.linalg.norm(field[component])
    if denominator == 0:
        raise ValueError("mode has zero dominant transverse field")
    even_residual = np.linalg.norm(field[component] - reflected_field[component]) / denominator
    odd_residual = np.linalg.norm(field[component] + reflected_field[component]) / denominator
    return "even" if even_residual <= odd_residual else "odd"


def classify_mode(
    mode: SolvedMode,
    *,
    n_clad: float,
    n_core: float,
    symmetry_axis: str | None,
) -> ModeClassification:
    """Classify confinement, dominant transverse polarization, and parity."""
    clad = float(n_clad)
    core = float(n_core)
    if not np.isfinite(clad) or not np.isfinite(core) or not 0 < clad < core:
        raise ValueError("indices must be finite and satisfy 0 < n_clad < n_core")
    fraction = _te_fraction(mode)
    bound = bool(
        clad < float(np.real(mode.n_eff)) < core
        and np.isfinite(mode.power_w.real)
        and mode.power_w.real > 0
    )
    symmetry = None if symmetry_axis is None else _symmetry_label(mode, symmetry_axis)
    return ModeClassification(
        bound=bound,
        polarization="TE" if fraction >= 0.5 else "TM",
        te_fraction=float(fraction),
        symmetry=symmetry,
    )


def track_modes(
    previous: Sequence[SolvedMode],
    current: Sequence[SolvedMode],
    *,
    minimum_overlap: float = 0.80,
) -> Sequence[TrackingAssignment]:
    """Assign modes globally by maximum absolute vector overlap."""
    threshold = float(minimum_overlap)
    if not np.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("minimum_overlap must be finite and between zero and one")
    if not previous or not current:
        return ()

    overlaps = np.empty((len(previous), len(current)), dtype=float)
    for previous_index, previous_mode in enumerate(previous):
        for current_index, current_mode in enumerate(current):
            overlaps[previous_index, current_index] = abs(
                vector_overlap(previous_mode, current_mode)
            )
    if not np.all(np.isfinite(overlaps)):
        raise ValueError("mode-overlap matrix must be finite")

    previous_indices, current_indices = linear_sum_assignment(-overlaps)
    assignments = []
    for previous_index, current_index in zip(previous_indices, current_indices, strict=True):
        overlap = float(overlaps[previous_index, current_index])
        accepted = overlap >= threshold
        assignments.append(
            TrackingAssignment(
                previous_index=int(previous_index),
                current_index=int(current_index),
                overlap=overlap,
                accepted=accepted,
                reason=None
                if accepted
                else f"overlap {overlap:.6f} is below minimum {threshold:.6f}",
            )
        )
    return tuple(assignments)


def probability_ledger(
    amplitudes: Sequence[complex],
    *,
    source_power: float = 1.0,
) -> dict[str, float]:
    """Return an unrenormalized retained-channel probability ledger."""
    total_power = float(source_power)
    if not np.isfinite(total_power) or total_power <= 0:
        raise ValueError("source_power must be finite and positive")
    coefficients = np.asarray(tuple(amplitudes), dtype=complex)
    if not np.all(np.isfinite(coefficients)):
        raise ValueError("amplitudes must be finite")
    guided_power = float(np.sum(np.abs(coefficients) ** 2))
    guided_probability = guided_power / total_power
    radiation_probability = max(0.0, 1.0 - guided_probability)
    closure_error = abs(guided_probability + radiation_probability - 1.0)
    if guided_probability > 1.0 + _PROBABILITY_TOLERANCE:
        raise ValueError(
            "guided probability exceeds one beyond the numerical closure tolerance"
        )
    return {
        "source_power": total_power,
        "guided_power": guided_power,
        "guided_probability": guided_probability,
        "radiation_or_unrepresented_probability": radiation_probability,
        "numerical_closure_error": closure_error,
    }


def localized_basis(global_modes: Sequence[SolvedMode]) -> dict[str, np.ndarray]:
    """Construct the two localized Hadamard columns and their actual Gram matrix."""
    if len(global_modes) != 2:
        raise ValueError("localized_basis requires exactly two global modes")
    transform = np.array(
        [[1.0, 1.0], [1.0, -1.0]],
        dtype=complex,
    ) / np.sqrt(2.0)
    global_gram = np.array(
        [
            [vector_overlap(left, right) for right in global_modes]
            for left in global_modes
        ],
        dtype=complex,
    )
    gram = transform.conj().T @ global_gram @ transform
    deviation = np.linalg.norm(gram - np.eye(2), ord="fro")
    return {
        "transform": transform,
        "global_gram": global_gram,
        "gram": gram,
        "gram_deviation": np.asarray(float(deviation)),
    }


def projected_beta_matrix(
    gram: np.ndarray,
    transform: np.ndarray,
    betas: np.ndarray,
) -> np.ndarray:
    """Project diagonal global propagation with the localized Gram metric."""
    gram_value = np.asarray(gram, dtype=complex)
    transform_value = np.asarray(transform, dtype=complex)
    beta_value = np.asarray(betas, dtype=complex)
    if beta_value.ndim != 1:
        raise ValueError("betas must be one-dimensional")
    size = beta_value.size
    if gram_value.shape != (size, size) or transform_value.shape != (size, size):
        raise ValueError("gram and transform must be square with one row per beta")
    if not (
        np.all(np.isfinite(gram_value))
        and np.all(np.isfinite(transform_value))
        and np.all(np.isfinite(beta_value))
    ):
        raise ValueError("projected beta inputs must be finite")
    if not np.allclose(gram_value, gram_value.conj().T, rtol=0.0, atol=1e-12):
        raise ValueError("gram must be Hermitian")
    gram_deviation = float(np.linalg.norm(gram_value - np.eye(size), ord="fro"))
    if gram_deviation > _GRAM_TOLERANCE:
        raise ValueError(
            f"Gram deviation {gram_deviation:.6g} exceeds {_GRAM_TOLERANCE:.6g}"
        )
    numerator = transform_value.conj().T @ np.diag(beta_value) @ transform_value
    try:
        return np.linalg.solve(gram_value, numerator)
    except np.linalg.LinAlgError as error:
        raise ValueError("gram must be nonsingular") from error


def symmetric_transfer(
    beta_plus: float,
    beta_minus: float,
    z_um: np.ndarray,
) -> dict[str, np.ndarray | float]:
    """Evolve an initially localized guide-A state under symmetric supermodes."""
    plus = float(beta_plus)
    minus = float(beta_minus)
    z = np.asarray(z_um, dtype=float)
    if not np.isfinite(plus) or not np.isfinite(minus) or not np.all(np.isfinite(z)):
        raise ValueError("propagation constants and z_um must be finite")
    beta_average = 0.5 * (plus + minus)
    kappa = 0.5 * (plus - minus)
    common_phase = np.exp(1j * beta_average * z)
    amplitude_a = common_phase * np.cos(kappa * z)
    amplitude_b = 1j * common_phase * np.sin(kappa * z)
    if kappa == 0:
        length_50_50 = float("inf")
        length_transfer = float("inf")
    else:
        length_50_50 = float(np.pi / (4 * abs(kappa)))
        length_transfer = float(np.pi / (2 * abs(kappa)))
    return {
        "beta_average_per_um": beta_average,
        "kappa_per_um": kappa,
        "delta": 0.0,
        "Omega": abs(kappa),
        "length_50_50_um": length_50_50,
        "length_transfer_um": length_transfer,
        "amplitude_a": amplitude_a,
        "amplitude_b": amplitude_b,
        "power_a": np.abs(amplitude_a) ** 2,
        "power_b": np.abs(amplitude_b) ** 2,
    }


def effective_area(mode: SolvedMode) -> float:
    """Return transverse-electric effective area in square micrometres."""

    @Functional(dtype=complex)
    def electric_intensity(w):
        return dot(np.conj(w["electric"][0]), w["electric"][0])

    @Functional(dtype=complex)
    def electric_intensity_squared(w):
        intensity = dot(np.conj(w["electric"][0]), w["electric"][0])
        return intensity**2

    electric = mode.basis.interpolate(mode.e)
    integrated = electric_intensity.assemble(mode.basis, electric=electric)
    integrated_squared = electric_intensity_squared.assemble(
        mode.basis,
        electric=electric,
    )
    if abs(integrated_squared) == 0:
        raise ValueError("mode has zero transverse electric fourth moment")
    area = float(np.real(integrated**2 / integrated_squared))
    if not np.isfinite(area) or area <= 0:
        raise ValueError("effective area must be finite and positive")
    return area


def core_confinement(mode: SolvedMode, core_names: Sequence[str]) -> float:
    """Return the relative electric-energy integral inside named cores."""
    if not core_names:
        raise ValueError("core_names must not be empty")
    element_groups = []
    for name in core_names:
        try:
            element_groups.append(np.asarray(mode.basis.mesh.subdomains[name], dtype=int))
        except KeyError as error:
            raise ValueError(f"Unknown core subdomain {name!r}") from error
    core_elements = np.unique(np.concatenate(element_groups))
    if core_elements.size == 0:
        raise ValueError("core subdomains contain no elements")

    @Functional(dtype=complex)
    def electric_energy(w):
        return w["epsilon"] * (
            dot(np.conj(w["electric"][0]), w["electric"][0])
            + np.conj(w["electric"][1]) * w["electric"][1]
        )

    total = electric_energy.assemble(
        mode.basis,
        electric=mode.basis.interpolate(mode.e),
        epsilon=mode.epsilon_basis.interpolate(mode.epsilon_r),
    )
    core_basis = mode.basis.with_elements(core_elements)
    core_epsilon_basis = mode.epsilon_basis.with_elements(core_elements)
    confined = electric_energy.assemble(
        core_basis,
        electric=core_basis.interpolate(mode.e),
        epsilon=core_epsilon_basis.interpolate(mode.epsilon_r),
    )
    if abs(total) == 0:
        raise ValueError("mode has zero total electric energy")
    fraction = float(np.real(confined / total))
    if not np.isfinite(fraction) or fraction < -1e-12 or fraction > 1 + 1e-12:
        raise ValueError("core confinement lies outside physical probability bounds")
    return min(1.0, max(0.0, fraction))


def longitudinal_poynting(
    mode: SolvedMode,
    sample_points_um: np.ndarray,
) -> np.ndarray:
    """Sample signed, time-averaged longitudinal Poynting density."""
    points = np.asarray(sample_points_um, dtype=float)
    if points.ndim == 1:
        points = points.reshape(2, 1)
    if points.ndim != 2 or points.shape[0] != 2 or not np.all(np.isfinite(points)):
        raise ValueError("sample_points_um must have finite shape (2, n)")
    (electric_t, electric_basis), _ = mode.basis.split(mode.e)
    (magnetic_t, magnetic_basis), _ = mode.basis.split(mode.h)
    electric = electric_basis.interpolator(electric_t)(points)
    magnetic = magnetic_basis.interpolator(magnetic_t)(points)
    return np.asarray(
        np.real(
            electric[0] * np.conj(magnetic[1])
            - electric[1] * np.conj(magnetic[0])
        ),
        dtype=float,
    )


def integrated_longitudinal_poynting(mode: SolvedMode) -> float:
    """Integrate signed longitudinal power in FEMWELL's unit-power convention."""

    @Functional(dtype=float)
    def power(w):
        electric = w["electric"][0]
        magnetic = w["magnetic"][0]
        return np.real(
            electric[0] * np.conj(magnetic[1])
            - electric[1] * np.conj(magnetic[0])
        )

    value = float(
        power.assemble(
            mode.basis,
            electric=mode.basis.interpolate(mode.e),
            magnetic=mode.basis.interpolate(mode.h),
        )
    )
    if not np.isfinite(value):
        raise ValueError("integrated longitudinal power must be finite")
    return value


def group_response(
    omega_rad_s: np.ndarray,
    beta_per_um: np.ndarray,
    carrier_index: int,
) -> dict[str, float]:
    """Return first- and second-order propagation response in SI units."""
    omega = np.asarray(omega_rad_s, dtype=float)
    beta_input = np.asarray(beta_per_um)
    if omega.ndim != 1 or beta_input.ndim != 1 or omega.size != beta_input.size:
        raise ValueError("omega_rad_s and beta_per_um must be equal-length vectors")
    if omega.size < 3:
        raise ValueError("at least three spectral samples are required")
    if not np.all(np.isfinite(omega)) or not np.all(np.isfinite(beta_input)):
        raise ValueError("spectral samples must be finite")
    if np.iscomplexobj(beta_input):
        imaginary_scale = max(1.0, float(np.max(np.abs(beta_input.real))))
        if np.max(np.abs(beta_input.imag)) > 1e-12 * imaginary_scale:
            raise ValueError("group_response requires real propagation constants")
    beta_per_m = np.asarray(beta_input.real, dtype=float) * 1e6
    if not np.all(np.diff(omega) > 0):
        raise ValueError("omega_rad_s must be strictly increasing")
    index = int(carrier_index)
    if index != carrier_index or not 0 < index < omega.size - 1:
        raise ValueError("carrier_index must identify an interior sample")

    beta1_samples = np.gradient(beta_per_m, omega, edge_order=2)
    beta2_samples = np.gradient(beta1_samples, omega, edge_order=2)
    beta1 = float(beta1_samples[index])
    beta2 = float(beta2_samples[index])
    if beta1 == 0:
        raise ValueError("group derivative must be nonzero")
    return {
        "beta1_s_per_m": beta1,
        "beta2_s2_per_m": beta2,
        "group_index": float(speed_of_light * beta1),
        "group_velocity_m_s": float(1.0 / beta1),
    }
