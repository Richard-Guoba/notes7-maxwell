# Task 4 Review Package

Base: task files absent
Head: current files after Task 4

```diff
diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/modal_analysis.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/modal_analysis.py
+"""Shared complex modal diagnostics and lossless two-guide algebra."""
+
+from __future__ import annotations
+
+from dataclasses import dataclass
+from typing import Sequence
+
+import numpy as np
+from scipy.constants import speed_of_light
+from scipy.optimize import linear_sum_assignment
+from skfem import Functional
+from skfem.helpers import cross, dot
+
+from experiments.common.fem_modes import SolvedMode
+from experiments.common.photon_sources import VectorGaussianSource
+
+
+_PROBABILITY_TOLERANCE = 1e-3
+_GRAM_TOLERANCE = 1e-3
+_SI_FIELD_TO_FEMWELL_UM_MESH = 1e-6 / np.sqrt(2.0)
+
+
+@dataclass(frozen=True)
+class ModeClassification:
+    bound: bool
+    polarization: str
+    te_fraction: float
+    symmetry: str | None
+
+
+@dataclass(frozen=True)
+class TrackingAssignment:
+    previous_index: int
+    current_index: int
+    overlap: float
+    accepted: bool
+    reason: str | None
+
+
+def vector_overlap(left: SolvedMode, right: SolvedMode) -> complex:
+    """Return FEMWELL's left-conjugated, symmetrized vector power product."""
+    from femwell.maxwell.waveguide import calculate_overlap
+
+    return complex(
+        calculate_overlap(
+            left.basis,
+            left.e,
+            left.h,
+            right.basis,
+            right.e,
+            right.h,
+        )
+    )
+
+
+def source_mode_overlap(source: VectorGaussianSource, mode: SolvedMode) -> complex:
+    """Project an SI-normalized analytic source onto a FEM mode.
+
+    The FEM mesh coordinates are micrometres, while the analytic source uses
+    physical time-averaged power with a factor of one half.  Multiplying each
+    SI field by ``1e-6 / sqrt(2)`` supplies both the square-micrometre area
+    conversion and FEMWELL's no-one-half self-overlap convention.
+    """
+
+    @Functional(dtype=complex)
+    def overlap(w):
+        electric_source = source.electric_xy(w.x) * _SI_FIELD_TO_FEMWELL_UM_MESH
+        magnetic_source = source.magnetic_xy(w.x) * _SI_FIELD_TO_FEMWELL_UM_MESH
+        return 0.5 * (
+            cross(np.conj(electric_source), w["magnetic_mode"][0])
+            + cross(w["electric_mode"][0], np.conj(magnetic_source))
+        )
+
+    return complex(
+        overlap.assemble(
+            mode.basis,
+            electric_mode=mode.basis.interpolate(mode.e),
+            magnetic_mode=mode.basis.interpolate(mode.h),
+        )
+    )
+
+
+def _te_fraction(mode: SolvedMode) -> float:
+    @Functional(dtype=float)
+    def x_energy(w):
+        return np.abs(w["electric"][0][0]) ** 2
+
+    @Functional(dtype=float)
+    def y_energy(w):
+        return np.abs(w["electric"][0][1]) ** 2
+
+    electric = mode.basis.interpolate(mode.e)
+    x_value = float(x_energy.assemble(mode.basis, electric=electric))
+    y_value = float(y_energy.assemble(mode.basis, electric=electric))
+    total = x_value + y_value
+    if not np.isfinite(total) or total <= 0:
+        raise ValueError("mode has no finite transverse electric energy")
+    return x_value / total
+
+
+def _symmetry_label(mode: SolvedMode, symmetry_axis: str) -> str:
+    try:
+        coordinate_index = {"x": 0, "y": 1}[symmetry_axis]
+    except KeyError as error:
+        raise ValueError("symmetry_axis must be 'x', 'y', or None") from error
+
+    (electric_t, electric_basis), _ = mode.basis.split(mode.e)
+    coordinates = np.asarray(mode.basis.global_coordinates()).reshape(2, -1)
+    reflected = coordinates.copy()
+    reflected[coordinate_index] *= -1
+    interpolator = electric_basis.interpolator(electric_t)
+    try:
+        field = np.asarray(interpolator(coordinates))
+        reflected_field = np.asarray(interpolator(reflected))
+    except ValueError as error:
+        raise ValueError(
+            f"symmetry_axis={symmetry_axis!r} requires a mirror-symmetric mesh domain"
+        ) from error
+    component_energies = np.sum(np.abs(field) ** 2, axis=1)
+    component = int(np.argmax(component_energies))
+    denominator = np.linalg.norm(field[component])
+    if denominator == 0:
+        raise ValueError("mode has zero dominant transverse field")
+    even_residual = np.linalg.norm(field[component] - reflected_field[component]) / denominator
+    odd_residual = np.linalg.norm(field[component] + reflected_field[component]) / denominator
+    return "even" if even_residual <= odd_residual else "odd"
+
+
+def classify_mode(
+    mode: SolvedMode,
+    *,
+    n_clad: float,
+    n_core: float,
+    symmetry_axis: str | None,
+) -> ModeClassification:
+    """Classify confinement, dominant transverse polarization, and parity."""
+    clad = float(n_clad)
+    core = float(n_core)
+    if not np.isfinite(clad) or not np.isfinite(core) or not 0 < clad < core:
+        raise ValueError("indices must be finite and satisfy 0 < n_clad < n_core")
+    fraction = _te_fraction(mode)
+    bound = bool(
+        clad < float(np.real(mode.n_eff)) < core
+        and np.isfinite(mode.power_w.real)
+        and mode.power_w.real > 0
+    )
+    symmetry = None if symmetry_axis is None else _symmetry_label(mode, symmetry_axis)
+    return ModeClassification(
+        bound=bound,
+        polarization="TE" if fraction >= 0.5 else "TM",
+        te_fraction=float(fraction),
+        symmetry=symmetry,
+    )
+
+
+def track_modes(
+    previous: Sequence[SolvedMode],
+    current: Sequence[SolvedMode],
+    *,
+    minimum_overlap: float = 0.80,
+) -> Sequence[TrackingAssignment]:
+    """Assign modes globally by maximum absolute vector overlap."""
+    threshold = float(minimum_overlap)
+    if not np.isfinite(threshold) or not 0 <= threshold <= 1:
+        raise ValueError("minimum_overlap must be finite and between zero and one")
+    if not previous or not current:
+        return ()
+
+    overlaps = np.empty((len(previous), len(current)), dtype=float)
+    for previous_index, previous_mode in enumerate(previous):
+        for current_index, current_mode in enumerate(current):
+            overlaps[previous_index, current_index] = abs(
+                vector_overlap(previous_mode, current_mode)
+            )
+    if not np.all(np.isfinite(overlaps)):
+        raise ValueError("mode-overlap matrix must be finite")
+
+    previous_indices, current_indices = linear_sum_assignment(-overlaps)
+    assignments = []
+    for previous_index, current_index in zip(previous_indices, current_indices, strict=True):
+        overlap = float(overlaps[previous_index, current_index])
+        accepted = overlap >= threshold
+        assignments.append(
+            TrackingAssignment(
+                previous_index=int(previous_index),
+                current_index=int(current_index),
+                overlap=overlap,
+                accepted=accepted,
+                reason=None
+                if accepted
+                else f"overlap {overlap:.6f} is below minimum {threshold:.6f}",
+            )
+        )
+    return tuple(assignments)
+
+
+def probability_ledger(
+    amplitudes: Sequence[complex],
+    *,
+    source_power: float = 1.0,
+) -> dict[str, float]:
+    """Return an unrenormalized retained-channel probability ledger."""
+    total_power = float(source_power)
+    if not np.isfinite(total_power) or total_power <= 0:
+        raise ValueError("source_power must be finite and positive")
+    coefficients = np.asarray(tuple(amplitudes), dtype=complex)
+    if not np.all(np.isfinite(coefficients)):
+        raise ValueError("amplitudes must be finite")
+    guided_power = float(np.sum(np.abs(coefficients) ** 2))
+    guided_probability = guided_power / total_power
+    radiation_probability = max(0.0, 1.0 - guided_probability)
+    closure_error = abs(guided_probability + radiation_probability - 1.0)
+    if guided_probability > 1.0 + _PROBABILITY_TOLERANCE:
+        raise ValueError(
+            "guided probability exceeds one beyond the numerical closure tolerance"
+        )
+    return {
+        "source_power": total_power,
+        "guided_power": guided_power,
+        "guided_probability": guided_probability,
+        "radiation_or_unrepresented_probability": radiation_probability,
+        "numerical_closure_error": closure_error,
+    }
+
+
+def localized_basis(global_modes: Sequence[SolvedMode]) -> dict[str, np.ndarray]:
+    """Construct the two localized Hadamard columns and their actual Gram matrix."""
+    if len(global_modes) != 2:
+        raise ValueError("localized_basis requires exactly two global modes")
+    transform = np.array(
+        [[1.0, 1.0], [1.0, -1.0]],
+        dtype=complex,
+    ) / np.sqrt(2.0)
+    global_gram = np.array(
+        [
+            [vector_overlap(left, right) for right in global_modes]
+            for left in global_modes
+        ],
+        dtype=complex,
+    )
+    gram = transform.conj().T @ global_gram @ transform
+    deviation = np.linalg.norm(gram - np.eye(2), ord="fro")
+    return {
+        "transform": transform,
+        "global_gram": global_gram,
+        "gram": gram,
+        "gram_deviation": np.asarray(float(deviation)),
+    }
+
+
+def projected_beta_matrix(
+    gram: np.ndarray,
+    transform: np.ndarray,
+    betas: np.ndarray,
+) -> np.ndarray:
+    """Project diagonal global propagation with the localized Gram metric."""
+    gram_value = np.asarray(gram, dtype=complex)
+    transform_value = np.asarray(transform, dtype=complex)
+    beta_value = np.asarray(betas, dtype=complex)
+    if beta_value.ndim != 1:
+        raise ValueError("betas must be one-dimensional")
+    size = beta_value.size
+    if gram_value.shape != (size, size) or transform_value.shape != (size, size):
+        raise ValueError("gram and transform must be square with one row per beta")
+    if not (
+        np.all(np.isfinite(gram_value))
+        and np.all(np.isfinite(transform_value))
+        and np.all(np.isfinite(beta_value))
+    ):
+        raise ValueError("projected beta inputs must be finite")
+    if not np.allclose(gram_value, gram_value.conj().T, rtol=0.0, atol=1e-12):
+        raise ValueError("gram must be Hermitian")
+    gram_deviation = float(np.linalg.norm(gram_value - np.eye(size), ord="fro"))
+    if gram_deviation > _GRAM_TOLERANCE:
+        raise ValueError(
+            f"Gram deviation {gram_deviation:.6g} exceeds {_GRAM_TOLERANCE:.6g}"
+        )
+    numerator = transform_value.conj().T @ np.diag(beta_value) @ transform_value
+    try:
+        return np.linalg.solve(gram_value, numerator)
+    except np.linalg.LinAlgError as error:
+        raise ValueError("gram must be nonsingular") from error
+
+
+def symmetric_transfer(
+    beta_plus: float,
+    beta_minus: float,
+    z_um: np.ndarray,
+) -> dict[str, np.ndarray | float]:
+    """Evolve an initially localized guide-A state under symmetric supermodes."""
+    plus = float(beta_plus)
+    minus = float(beta_minus)
+    z = np.asarray(z_um, dtype=float)
+    if not np.isfinite(plus) or not np.isfinite(minus) or not np.all(np.isfinite(z)):
+        raise ValueError("propagation constants and z_um must be finite")
+    beta_average = 0.5 * (plus + minus)
+    kappa = 0.5 * (plus - minus)
+    common_phase = np.exp(1j * beta_average * z)
+    amplitude_a = common_phase * np.cos(kappa * z)
+    amplitude_b = 1j * common_phase * np.sin(kappa * z)
+    if kappa == 0:
+        length_50_50 = float("inf")
+        length_transfer = float("inf")
+    else:
+        length_50_50 = float(np.pi / (4 * abs(kappa)))
+        length_transfer = float(np.pi / (2 * abs(kappa)))
+    return {
+        "beta_average_per_um": beta_average,
+        "kappa_per_um": kappa,
+        "length_50_50_um": length_50_50,
+        "length_transfer_um": length_transfer,
+        "amplitude_a": amplitude_a,
+        "amplitude_b": amplitude_b,
+        "power_a": np.abs(amplitude_a) ** 2,
+        "power_b": np.abs(amplitude_b) ** 2,
+    }
+
+
+def effective_area(mode: SolvedMode) -> float:
+    """Return transverse-electric effective area in square micrometres."""
+
+    @Functional(dtype=complex)
+    def electric_intensity(w):
+        return dot(np.conj(w["electric"][0]), w["electric"][0])
+
+    @Functional(dtype=complex)
+    def electric_intensity_squared(w):
+        intensity = dot(np.conj(w["electric"][0]), w["electric"][0])
+        return intensity**2
+
+    electric = mode.basis.interpolate(mode.e)
+    integrated = electric_intensity.assemble(mode.basis, electric=electric)
+    integrated_squared = electric_intensity_squared.assemble(
+        mode.basis,
+        electric=electric,
+    )
+    if abs(integrated_squared) == 0:
+        raise ValueError("mode has zero transverse electric fourth moment")
+    area = float(np.real(integrated**2 / integrated_squared))
+    if not np.isfinite(area) or area <= 0:
+        raise ValueError("effective area must be finite and positive")
+    return area
+
+
+def core_confinement(mode: SolvedMode, core_names: Sequence[str]) -> float:
+    """Return the relative electric-energy integral inside named cores."""
+    if not core_names:
+        raise ValueError("core_names must not be empty")
+    element_groups = []
+    for name in core_names:
+        try:
+            element_groups.append(np.asarray(mode.basis.mesh.subdomains[name], dtype=int))
+        except KeyError as error:
+            raise ValueError(f"Unknown core subdomain {name!r}") from error
+    core_elements = np.unique(np.concatenate(element_groups))
+    if core_elements.size == 0:
+        raise ValueError("core subdomains contain no elements")
+
+    @Functional(dtype=complex)
+    def electric_energy(w):
+        return w["epsilon"] * (
+            dot(np.conj(w["electric"][0]), w["electric"][0])
+            + np.conj(w["electric"][1]) * w["electric"][1]
+        )
+
+    total = electric_energy.assemble(
+        mode.basis,
+        electric=mode.basis.interpolate(mode.e),
+        epsilon=mode.epsilon_basis.interpolate(mode.epsilon_r),
+    )
+    core_basis = mode.basis.with_elements(core_elements)
+    core_epsilon_basis = mode.epsilon_basis.with_elements(core_elements)
+    confined = electric_energy.assemble(
+        core_basis,
+        electric=core_basis.interpolate(mode.e),
+        epsilon=core_epsilon_basis.interpolate(mode.epsilon_r),
+    )
+    if abs(total) == 0:
+        raise ValueError("mode has zero total electric energy")
+    fraction = float(np.real(confined / total))
+    if not np.isfinite(fraction) or fraction < -1e-12 or fraction > 1 + 1e-12:
+        raise ValueError("core confinement lies outside physical probability bounds")
+    return min(1.0, max(0.0, fraction))
+
+
+def longitudinal_poynting(
+    mode: SolvedMode,
+    sample_points_um: np.ndarray,
+) -> np.ndarray:
+    """Sample signed, time-averaged longitudinal Poynting density."""
+    points = np.asarray(sample_points_um, dtype=float)
+    if points.ndim == 1:
+        points = points.reshape(2, 1)
+    if points.ndim != 2 or points.shape[0] != 2 or not np.all(np.isfinite(points)):
+        raise ValueError("sample_points_um must have finite shape (2, n)")
+    (electric_t, electric_basis), _ = mode.basis.split(mode.e)
+    (magnetic_t, magnetic_basis), _ = mode.basis.split(mode.h)
+    electric = electric_basis.interpolator(electric_t)(points)
+    magnetic = magnetic_basis.interpolator(magnetic_t)(points)
+    return np.asarray(
+        0.5
+        * np.real(
+            electric[0] * np.conj(magnetic[1])
+            - electric[1] * np.conj(magnetic[0])
+        ),
+        dtype=float,
+    )
+
+
+def group_response(
+    omega_rad_s: np.ndarray,
+    beta_per_um: np.ndarray,
+    carrier_index: int,
+) -> dict[str, float]:
+    """Return first- and second-order propagation response in SI units."""
+    omega = np.asarray(omega_rad_s, dtype=float)
+    beta_input = np.asarray(beta_per_um)
+    if omega.ndim != 1 or beta_input.ndim != 1 or omega.size != beta_input.size:
+        raise ValueError("omega_rad_s and beta_per_um must be equal-length vectors")
+    if omega.size < 3:
+        raise ValueError("at least three spectral samples are required")
+    if not np.all(np.isfinite(omega)) or not np.all(np.isfinite(beta_input)):
+        raise ValueError("spectral samples must be finite")
+    if np.iscomplexobj(beta_input):
+        imaginary_scale = max(1.0, float(np.max(np.abs(beta_input.real))))
+        if np.max(np.abs(beta_input.imag)) > 1e-12 * imaginary_scale:
+            raise ValueError("group_response requires real propagation constants")
+    beta_per_m = np.asarray(beta_input.real, dtype=float) * 1e6
+    if not np.all(np.diff(omega) > 0):
+        raise ValueError("omega_rad_s must be strictly increasing")
+    index = int(carrier_index)
+    if index != carrier_index or not 0 < index < omega.size - 1:
+        raise ValueError("carrier_index must identify an interior sample")
+
+    beta1_samples = np.gradient(beta_per_m, omega, edge_order=2)
+    beta2_samples = np.gradient(beta1_samples, omega, edge_order=2)
+    beta1 = float(beta1_samples[index])
+    beta2 = float(beta2_samples[index])
+    if beta1 == 0:
+        raise ValueError("group derivative must be nonzero")
+    return {
+        "beta1_s_per_m": beta1,
+        "beta2_s2_per_m": beta2,
+        "group_index": float(speed_of_light * beta1),
+        "group_velocity_m_s": float(1.0 / beta1),
+    }
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_modal_analysis.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_modal_analysis.py
+from __future__ import annotations
+
+from dataclasses import replace
+from pathlib import Path
+import tempfile
+import unittest
+
+import numpy as np
+from scipy.constants import speed_of_light
+from shapely.geometry import box
+from skfem import Functional
+from skfem.helpers import cross
+
+from experiments.common.fem_geometry import build_waveguide_mesh, rectangle_core
+from experiments.common.fem_modes import solve_modes
+from experiments.common.modal_analysis import (
+    classify_mode,
+    core_confinement,
+    effective_area,
+    group_response,
+    localized_basis,
+    longitudinal_poynting,
+    probability_ledger,
+    projected_beta_matrix,
+    source_mode_overlap,
+    symmetric_transfer,
+    track_modes,
+    vector_overlap,
+)
+from experiments.common.paths import NOTES_ROOT
+from experiments.common.photon_sources import normalize_forward_power, vector_gaussian
+from femwell.maxwell.waveguide import calculate_overlap
+
+
+def _scaled_mode(mode, scale: complex, *, mode_index: int):
+    return replace(
+        mode,
+        mode_index=mode_index,
+        e=np.asarray(mode.e) * scale,
+        h=np.asarray(mode.h) * scale,
+        power_w=mode.power_w * abs(scale) ** 2,
+    )
+
+
+def _combine_modes(first, first_scale: complex, second, second_scale: complex, *, mode_index: int):
+    return replace(
+        first,
+        mode_index=mode_index,
+        e=first_scale * np.asarray(first.e) + second_scale * np.asarray(second.e),
+        h=first_scale * np.asarray(first.h) + second_scale * np.asarray(second.h),
+        power_w=1.0 + 0.0j,
+    )
+
+
+def _orthonormal_pair(first, second):
+    first_norm = calculate_overlap(
+        first.basis,
+        first.e,
+        first.h,
+        first.basis,
+        first.e,
+        first.h,
+    )
+    plus = _scaled_mode(first, 1 / np.sqrt(first_norm.real), mode_index=0)
+    projection = calculate_overlap(
+        plus.basis,
+        plus.e,
+        plus.h,
+        second.basis,
+        second.e,
+        second.h,
+    )
+    odd_unscaled = _combine_modes(second, 1.0, plus, -projection, mode_index=1)
+    odd_norm = calculate_overlap(
+        odd_unscaled.basis,
+        odd_unscaled.e,
+        odd_unscaled.h,
+        odd_unscaled.basis,
+        odd_unscaled.e,
+        odd_unscaled.h,
+    )
+    minus = _scaled_mode(odd_unscaled, 1 / np.sqrt(odd_norm.real), mode_index=1)
+    return plus, minus
+
+
+class ModalAnalysisRealModeTest(unittest.TestCase):
+    @classmethod
+    def setUpClass(cls):
+        cls._temporary_directory = tempfile.TemporaryDirectory(
+            dir=NOTES_ROOT,
+            prefix="task4-modal-analysis-",
+        )
+        cls.addClassCleanup(cls._temporary_directory.cleanup)
+        cls.mesh_build = build_waveguide_mesh(
+            cores={"core": rectangle_core(1.0, 0.5)},
+            domain=box(-2.0, -2.0, 2.0, 2.0),
+            indices={"core": 2.0, "cladding": 1.44},
+            resolutions_um={"core": 0.20},
+            default_resolution_um=0.50,
+            output_path=Path(cls._temporary_directory.name) / "modal-analysis-smoke.msh",
+            order=1,
+        )
+        cls.solve = solve_modes(
+            cls.mesh_build,
+            wavelength_um=1.55,
+            num_modes=2,
+            n_guess=1.8,
+            order=1,
+            reference_core="core",
+        )
+        cls.te_mode, cls.tm_mode = cls.solve.modes
+        cls.synthetic_plus, cls.synthetic_minus = _orthonormal_pair(
+            cls.te_mode,
+            cls.tm_mode,
+        )
+
+    def test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units(self):
+        mode = self.te_mode
+        self_overlap = vector_overlap(mode, mode)
+        self.assertAlmostEqual(self_overlap.real, 1.0, places=12)
+        self.assertAlmostEqual(self_overlap.imag, 0.0, places=12)
+
+        phase = np.exp(0.37j)
+        left_rotated = _scaled_mode(mode, phase, mode_index=mode.mode_index)
+        right_rotated = _scaled_mode(mode, phase, mode_index=mode.mode_index)
+        np.testing.assert_allclose(
+            vector_overlap(left_rotated, mode),
+            np.conj(phase) * self_overlap,
+            rtol=1e-12,
+            atol=1e-12,
+        )
+        np.testing.assert_allclose(
+            vector_overlap(mode, right_rotated),
+            phase * self_overlap,
+            rtol=1e-12,
+            atol=1e-12,
+        )
+
+        source = normalize_forward_power(
+            vector_gaussian(
+                sigma_x_um=0.45,
+                sigma_y_um=0.30,
+                offset_um=(0.0, 0.0),
+                jones=(1.0 + 0.0j, 0.0 + 0.0j),
+                phase_rad=0.23,
+                background_index=1.44,
+                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
+            )
+        )
+
+        fem_source_scale = 1e-6 / np.sqrt(2.0)
+
+        @Functional(dtype=complex)
+        def independently_assembled_source_power(w):
+            electric_source = source.electric_xy(w.x) * fem_source_scale
+            magnetic_source = source.magnetic_xy(w.x) * fem_source_scale
+            return 0.5 * (
+                cross(np.conj(electric_source), magnetic_source)
+                + cross(electric_source, np.conj(magnetic_source))
+            )
+
+        quadrature_source_power = independently_assembled_source_power.assemble(mode.basis)
+        self.assertAlmostEqual(quadrature_source_power.real, 1.0, delta=1e-3)
+        self.assertAlmostEqual(quadrature_source_power.imag, 0.0, places=12)
+
+        @Functional(dtype=complex)
+        def independently_assembled_source_overlap(w):
+            electric_source = source.electric_xy(w.x) * fem_source_scale
+            magnetic_source = source.magnetic_xy(w.x) * fem_source_scale
+            return 0.5 * (
+                cross(np.conj(electric_source), w["magnetic_mode"][0])
+                + cross(w["electric_mode"][0], np.conj(magnetic_source))
+            )
+
+        expected = independently_assembled_source_overlap.assemble(
+            mode.basis,
+            electric_mode=mode.basis.interpolate(mode.e),
+            magnetic_mode=mode.basis.interpolate(mode.h),
+        )
+        actual = source_mode_overlap(source, mode)
+        self.assertGreater(abs(expected), 0.1)
+        np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)
+        source_ledger = probability_ledger([actual])
+        self.assertLessEqual(source_ledger["guided_probability"], 1.0)
+        self.assertGreaterEqual(
+            source_ledger["radiation_or_unrepresented_probability"],
+            0.0,
+        )
+
+        phase_shift = 0.41
+        shifted_source = normalize_forward_power(
+            vector_gaussian(
+                sigma_x_um=0.45,
+                sigma_y_um=0.30,
+                offset_um=(0.0, 0.0),
+                jones=(1.0 + 0.0j, 0.0 + 0.0j),
+                phase_rad=0.23 + phase_shift,
+                background_index=1.44,
+                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
+            )
+        )
+        np.testing.assert_allclose(
+            source_mode_overlap(shifted_source, mode),
+            np.exp(-1j * phase_shift) * actual,
+            rtol=1e-12,
+            atol=1e-12,
+        )
+
+    def test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign(self):
+        te = classify_mode(
+            self.te_mode,
+            n_clad=1.44,
+            n_core=2.0,
+            symmetry_axis=None,
+        )
+        tm = classify_mode(
+            self.tm_mode,
+            n_clad=1.44,
+            n_core=2.0,
+            symmetry_axis=None,
+        )
+        self.assertTrue(te.bound)
+        self.assertEqual(te.polarization, "TE")
+        self.assertGreater(te.te_fraction, 0.90)
+        self.assertIsNone(te.symmetry)
+        self.assertTrue(tm.bound)
+        self.assertEqual(tm.polarization, "TM")
+        self.assertLess(tm.te_fraction, 0.10)
+        self.assertIsNone(tm.symmetry)
+
+        geometry_flagged = classify_mode(
+            self.te_mode,
+            n_clad=1.44,
+            n_core=2.0,
+            symmetry_axis="x",
+        )
+        self.assertEqual(geometry_flagged.symmetry, "even")
+        self.assertFalse(
+            classify_mode(
+                replace(self.te_mode, n_eff=1.44 + 0.0j),
+                n_clad=1.44,
+                n_core=2.0,
+                symmetry_axis=None,
+            ).bound
+        )
+
+        area_um2 = effective_area(self.te_mode)
+        confinement = core_confinement(self.te_mode, ["core"])
+        self.assertGreater(area_um2, 0.0)
+        self.assertLess(area_um2, 16.0)
+        self.assertGreater(confinement, 0.0)
+        self.assertLessEqual(confinement, 1.0)
+
+        sample_points_um = np.array(
+            [[0.0, 0.40, -0.40, 0.0], [0.0, 0.0, 0.0, 0.20]],
+            dtype=float,
+        )
+        (electric_t, electric_basis), _ = self.te_mode.basis.split(self.te_mode.e)
+        (magnetic_t, magnetic_basis), _ = self.te_mode.basis.split(self.te_mode.h)
+        electric = electric_basis.interpolator(electric_t)(sample_points_um)
+        magnetic = magnetic_basis.interpolator(magnetic_t)(sample_points_um)
+        expected_poynting = 0.5 * np.real(
+            electric[0] * np.conj(magnetic[1])
+            - electric[1] * np.conj(magnetic[0])
+        )
+        actual_poynting = longitudinal_poynting(self.te_mode, sample_points_um)
+        np.testing.assert_allclose(actual_poynting, expected_poynting, rtol=1e-12, atol=1e-12)
+        self.assertTrue(np.all(actual_poynting > 0.0))
+
+        reverse_h = replace(self.te_mode, h=-np.asarray(self.te_mode.h))
+        reversed_poynting = longitudinal_poynting(reverse_h, sample_points_um)
+        np.testing.assert_allclose(reversed_poynting, -actual_poynting, rtol=1e-12, atol=1e-12)
+        self.assertTrue(np.all(reversed_poynting < 0.0))
+
+    def test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity(self):
+        plus, minus = self.synthetic_plus, self.synthetic_minus
+        current_zero = _combine_modes(plus, 0.90, minus, 0.85, mode_index=10)
+        current_one = _combine_modes(plus, 0.80, minus, 0.10, mode_index=11)
+        assignments = track_modes(
+            [plus, minus],
+            [current_zero, current_one],
+            minimum_overlap=0.80,
+        )
+        self.assertEqual(
+            [(item.previous_index, item.current_index) for item in assignments],
+            [(0, 1), (1, 0)],
+        )
+        np.testing.assert_allclose(
+            [item.overlap for item in assignments],
+            [0.80, 0.85],
+            rtol=0.0,
+            atol=2e-12,
+        )
+        self.assertTrue(all(item.accepted for item in assignments))
+        self.assertTrue(all(item.reason is None for item in assignments))
+
+        ambiguous_current = _scaled_mode(plus, 0.79, mode_index=12)
+        ambiguity = track_modes([plus], [ambiguous_current], minimum_overlap=0.80)[0]
+        self.assertAlmostEqual(ambiguity.overlap, 0.79, places=12)
+        self.assertFalse(ambiguity.accepted)
+        self.assertIn("minimum", ambiguity.reason)
+
+    def test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution(self):
+        localized = localized_basis([self.synthetic_plus, self.synthetic_minus])
+        expected_transform = np.array([[1.0, 1.0], [1.0, -1.0]]) / np.sqrt(2.0)
+        np.testing.assert_allclose(localized["transform"], expected_transform, rtol=0.0, atol=2e-12)
+        np.testing.assert_allclose(localized["gram"], np.eye(2), rtol=0.0, atol=2e-12)
+        self.assertLess(float(localized["gram_deviation"]), 1e-12)
+
+        betas = np.array([10.0, 8.0])
+        projected = projected_beta_matrix(localized["gram"], localized["transform"], betas)
+        np.testing.assert_allclose(projected, np.array([[9.0, 1.0], [1.0, 9.0]]), atol=2e-12)
+        np.testing.assert_allclose(projected, projected.conj().T, atol=2e-12)
+
+        small_nonorthogonal_gram = np.array([[1.0004, 0.0001], [0.0001, 0.9998]])
+        numerator = expected_transform.conj().T @ np.diag(betas) @ expected_transform
+        nonorthogonal_projection = projected_beta_matrix(
+            small_nonorthogonal_gram,
+            expected_transform,
+            betas,
+        )
+        np.testing.assert_allclose(
+            nonorthogonal_projection,
+            np.linalg.solve(small_nonorthogonal_gram, numerator),
+            rtol=1e-12,
+            atol=1e-12,
+        )
+        self.assertGreater(np.max(np.abs(nonorthogonal_projection - numerator)), 1e-4)
+
+        with self.assertRaisesRegex(ValueError, "Gram deviation"):
+            projected_beta_matrix(
+                np.array([[1.002, 0.0], [0.0, 1.0]]),
+                expected_transform,
+                betas,
+            )
+
+        z_um = np.array([0.0, np.pi / 4, np.pi / 2])
+        transfer = symmetric_transfer(10.0, 8.0, z_um)
+        self.assertAlmostEqual(float(transfer["kappa_per_um"]), 1.0, places=12)
+        self.assertAlmostEqual(float(transfer["length_50_50_um"]), np.pi / 4, places=12)
+        self.assertAlmostEqual(float(transfer["length_transfer_um"]), np.pi / 2, places=12)
+
+        initial_localized = np.array([1.0 + 0.0j, 0.0 + 0.0j])
+        initial_global = expected_transform @ initial_localized
+        independently_evolved = np.column_stack(
+            [
+                expected_transform.conj().T
+                @ (np.exp(1j * betas * z) * initial_global)
+                for z in z_um
+            ]
+        )
+        reduced = np.vstack((transfer["amplitude_a"], transfer["amplitude_b"]))
+        np.testing.assert_allclose(reduced, independently_evolved, rtol=1e-12, atol=2e-12)
+        np.testing.assert_allclose(transfer["power_a"] + transfer["power_b"], 1.0, atol=2e-12)
+        self.assertAlmostEqual(float(transfer["power_a"][1]), 0.5, places=12)
+        self.assertAlmostEqual(float(transfer["power_b"][2]), 1.0, places=12)
+
+
+class ModalAnalysisAlgebraTest(unittest.TestCase):
+    def test_probability_ledger_closes_without_renormalizing_an_overshoot(self):
+        ledger = probability_ledger([0.6 + 0.2j, 0.0 + 0.3j])
+        self.assertAlmostEqual(ledger["guided_probability"], 0.49, places=12)
+        self.assertAlmostEqual(
+            ledger["radiation_or_unrepresented_probability"],
+            0.51,
+            places=12,
+        )
+        self.assertAlmostEqual(ledger["numerical_closure_error"], 0.0, places=12)
+
+        powered = probability_ledger([1.0 + 0.0j], source_power=2.0)
+        self.assertAlmostEqual(powered["guided_probability"], 0.5, places=12)
+        self.assertAlmostEqual(powered["guided_power"], 1.0, places=12)
+
+        small_overshoot = probability_ledger([np.sqrt(1.0005) + 0.0j])
+        self.assertGreater(small_overshoot["guided_probability"], 1.0)
+        self.assertEqual(small_overshoot["radiation_or_unrepresented_probability"], 0.0)
+        self.assertAlmostEqual(small_overshoot["numerical_closure_error"], 0.0005, places=12)
+        with self.assertRaisesRegex(ValueError, "guided probability"):
+            probability_ledger([np.sqrt(1.002) + 0.0j])
+
+    def test_quadratic_beta_curve_has_exact_group_derivatives_with_unit_conversion(self):
+        carrier_omega = 2.0e15
+        omega = carrier_omega + np.arange(-4, 5, dtype=float) * 1.0e12
+        delta = omega - carrier_omega
+        beta0_per_m = 7.0e6
+        beta1_s_per_m = 6.0e-9
+        beta2_s2_per_m = 4.0e-24
+        beta_per_um = (
+            beta0_per_m
+            + beta1_s_per_m * delta
+            + 0.5 * beta2_s2_per_m * delta**2
+        ) / 1.0e6
+
+        response = group_response(omega, beta_per_um, carrier_index=4)
+        self.assertAlmostEqual(response["beta1_s_per_m"], beta1_s_per_m, delta=1e-20)
+        self.assertAlmostEqual(response["beta2_s2_per_m"], beta2_s2_per_m, delta=1e-32)
+        self.assertAlmostEqual(
+            response["group_index"],
+            speed_of_light * beta1_s_per_m,
+            delta=1e-10,
+        )
+        self.assertAlmostEqual(
+            response["group_velocity_m_s"],
+            1.0 / beta1_s_per_m,
+            delta=1e-5,
+        )
+
+
+if __name__ == "__main__":
+    unittest.main()
+

```
