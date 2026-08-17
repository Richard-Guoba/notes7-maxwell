from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.constants import speed_of_light
from shapely.geometry import box
from skfem import Functional
from skfem.helpers import cross

from experiments.common.fem_geometry import build_waveguide_mesh, rectangle_core
from experiments.common.fem_modes import solve_modes
from experiments.common.modal_analysis import (
    FEMWELL_FIELD_TO_SI,
    SI_FIELD_TO_FEMWELL,
    classify_mode,
    core_confinement,
    effective_area,
    group_response,
    integrated_longitudinal_poynting,
    localized_basis,
    longitudinal_poynting,
    probability_ledger,
    projected_beta_matrix,
    source_mode_overlap,
    symmetric_transfer,
    track_modes,
    vector_overlap,
)
from experiments.common.paths import NOTES_ROOT
from experiments.common.photon_sources import normalize_forward_power, vector_gaussian
from femwell.maxwell.waveguide import calculate_overlap


def _scaled_mode(mode, scale: complex, *, mode_index: int):
    return replace(
        mode,
        mode_index=mode_index,
        e=np.asarray(mode.e) * scale,
        h=np.asarray(mode.h) * scale,
        power_w=mode.power_w * abs(scale) ** 2,
    )


def _combine_modes(first, first_scale: complex, second, second_scale: complex, *, mode_index: int):
    return replace(
        first,
        mode_index=mode_index,
        e=first_scale * np.asarray(first.e) + second_scale * np.asarray(second.e),
        h=first_scale * np.asarray(first.h) + second_scale * np.asarray(second.h),
        power_w=1.0 + 0.0j,
    )


def _orthonormal_pair(first, second):
    first_norm = calculate_overlap(
        first.basis,
        first.e,
        first.h,
        first.basis,
        first.e,
        first.h,
    )
    plus = _scaled_mode(first, 1 / np.sqrt(first_norm.real), mode_index=0)
    projection = calculate_overlap(
        plus.basis,
        plus.e,
        plus.h,
        second.basis,
        second.e,
        second.h,
    )
    odd_unscaled = _combine_modes(second, 1.0, plus, -projection, mode_index=1)
    odd_norm = calculate_overlap(
        odd_unscaled.basis,
        odd_unscaled.e,
        odd_unscaled.h,
        odd_unscaled.basis,
        odd_unscaled.e,
        odd_unscaled.h,
    )
    minus = _scaled_mode(odd_unscaled, 1 / np.sqrt(odd_norm.real), mode_index=1)
    return plus, minus


class ModalAnalysisRealModeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temporary_directory = tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task4-modal-analysis-",
        )
        cls.addClassCleanup(cls._temporary_directory.cleanup)
        cls.mesh_build = build_waveguide_mesh(
            cores={"core": rectangle_core(1.0, 0.5)},
            domain=box(-2.0, -2.0, 2.0, 2.0),
            indices={"core": 2.0, "cladding": 1.44},
            resolutions_um={"core": 0.20},
            default_resolution_um=0.50,
            output_path=Path(cls._temporary_directory.name) / "modal-analysis-smoke.msh",
            order=1,
        )
        cls.solve = solve_modes(
            cls.mesh_build,
            wavelength_um=1.55,
            num_modes=2,
            n_guess=1.8,
            order=1,
            reference_core="core",
        )
        cls.te_mode, cls.tm_mode = cls.solve.modes
        cls.synthetic_plus, cls.synthetic_minus = _orthonormal_pair(
            cls.te_mode,
            cls.tm_mode,
        )

    def test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units(self):
        mode = self.te_mode
        self_overlap = vector_overlap(mode, mode)
        self.assertAlmostEqual(self_overlap.real, 1.0, places=12)
        self.assertAlmostEqual(self_overlap.imag, 0.0, places=12)

        phase = np.exp(0.37j)
        left_rotated = _scaled_mode(mode, phase, mode_index=mode.mode_index)
        right_rotated = _scaled_mode(mode, phase, mode_index=mode.mode_index)
        np.testing.assert_allclose(
            vector_overlap(left_rotated, mode),
            np.conj(phase) * self_overlap,
            rtol=1e-12,
            atol=1e-12,
        )
        np.testing.assert_allclose(
            vector_overlap(mode, right_rotated),
            phase * self_overlap,
            rtol=1e-12,
            atol=1e-12,
        )

        source = normalize_forward_power(
            vector_gaussian(
                sigma_x_um=0.45,
                sigma_y_um=0.30,
                offset_um=(0.0, 0.0),
                jones=(1.0 + 0.0j, 0.0 + 0.0j),
                phase_rad=0.23,
                background_index=1.44,
                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
            )
        )

        fem_source_scale = SI_FIELD_TO_FEMWELL
        self.assertEqual(fem_source_scale, 1e-6 / np.sqrt(2.0))
        self.assertEqual(FEMWELL_FIELD_TO_SI, np.sqrt(2.0) * 1e6)
        self.assertEqual(fem_source_scale * FEMWELL_FIELD_TO_SI, 1.0)

        @Functional(dtype=complex)
        def independently_assembled_source_power(w):
            electric_source = source.electric_xy(w.x) * fem_source_scale
            magnetic_source = source.magnetic_xy(w.x) * fem_source_scale
            return 0.5 * (
                cross(np.conj(electric_source), magnetic_source)
                + cross(electric_source, np.conj(magnetic_source))
            )

        quadrature_source_power = independently_assembled_source_power.assemble(mode.basis)
        self.assertAlmostEqual(quadrature_source_power.real, 1.0, delta=1e-3)
        self.assertAlmostEqual(quadrature_source_power.imag, 0.0, places=12)

        @Functional(dtype=complex)
        def independently_assembled_source_overlap(w):
            electric_source = source.electric_xy(w.x) * fem_source_scale
            magnetic_source = source.magnetic_xy(w.x) * fem_source_scale
            return 0.5 * (
                cross(np.conj(electric_source), w["magnetic_mode"][0])
                + cross(w["electric_mode"][0], np.conj(magnetic_source))
            )

        expected = independently_assembled_source_overlap.assemble(
            mode.basis,
            electric_mode=mode.basis.interpolate(mode.e),
            magnetic_mode=mode.basis.interpolate(mode.h),
        )
        actual = source_mode_overlap(source, mode)
        self.assertGreater(abs(expected), 0.1)
        np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)
        source_ledger = probability_ledger([actual])
        self.assertLessEqual(source_ledger["guided_probability"], 1.0)
        self.assertGreaterEqual(
            source_ledger["radiation_or_unrepresented_probability"],
            0.0,
        )

        phase_shift = 0.41
        shifted_source = normalize_forward_power(
            vector_gaussian(
                sigma_x_um=0.45,
                sigma_y_um=0.30,
                offset_um=(0.0, 0.0),
                jones=(1.0 + 0.0j, 0.0 + 0.0j),
                phase_rad=0.23 + phase_shift,
                background_index=1.44,
                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
            )
        )
        np.testing.assert_allclose(
            source_mode_overlap(shifted_source, mode),
            np.exp(-1j * phase_shift) * actual,
            rtol=1e-12,
            atol=1e-12,
        )

    def test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign(self):
        te = classify_mode(
            self.te_mode,
            n_clad=1.44,
            n_core=2.0,
            symmetry_axis=None,
        )
        tm = classify_mode(
            self.tm_mode,
            n_clad=1.44,
            n_core=2.0,
            symmetry_axis=None,
        )
        self.assertTrue(te.bound)
        self.assertEqual(te.polarization, "TE")
        self.assertGreater(te.te_fraction, 0.90)
        self.assertIsNone(te.symmetry)
        self.assertTrue(tm.bound)
        self.assertEqual(tm.polarization, "TM")
        self.assertLess(tm.te_fraction, 0.10)
        self.assertIsNone(tm.symmetry)

        geometry_flagged = classify_mode(
            self.te_mode,
            n_clad=1.44,
            n_core=2.0,
            symmetry_axis="x",
        )
        self.assertEqual(geometry_flagged.symmetry, "even")
        self.assertFalse(
            classify_mode(
                replace(self.te_mode, n_eff=1.44 + 0.0j),
                n_clad=1.44,
                n_core=2.0,
                symmetry_axis=None,
            ).bound
        )

        area_um2 = effective_area(self.te_mode)
        confinement = core_confinement(self.te_mode, ["core"])
        self.assertGreater(area_um2, 0.0)
        self.assertLess(area_um2, 16.0)
        self.assertGreater(confinement, 0.0)
        self.assertLessEqual(confinement, 1.0)

        sample_points_um = np.array(
            [[0.0, 0.40, -0.40, 0.0], [0.0, 0.0, 0.0, 0.20]],
            dtype=float,
        )
        (electric_t, electric_basis), _ = self.te_mode.basis.split(self.te_mode.e)
        (magnetic_t, magnetic_basis), _ = self.te_mode.basis.split(self.te_mode.h)
        electric = electric_basis.interpolator(electric_t)(sample_points_um)
        magnetic = magnetic_basis.interpolator(magnetic_t)(sample_points_um)
        expected_poynting = np.real(
            electric[0] * np.conj(magnetic[1])
            - electric[1] * np.conj(magnetic[0])
        )
        actual_poynting = longitudinal_poynting(self.te_mode, sample_points_um)
        np.testing.assert_allclose(actual_poynting, expected_poynting, rtol=1e-12, atol=1e-12)
        self.assertTrue(np.all(actual_poynting > 0.0))

        reverse_h = replace(self.te_mode, h=-np.asarray(self.te_mode.h))
        reversed_poynting = longitudinal_poynting(reverse_h, sample_points_um)
        np.testing.assert_allclose(reversed_poynting, -actual_poynting, rtol=1e-12, atol=1e-12)
        self.assertTrue(np.all(reversed_poynting < 0.0))

        integrated_power = integrated_longitudinal_poynting(self.te_mode)
        self.assertAlmostEqual(integrated_power, self.te_mode.power_w.real, places=12)
        self.assertAlmostEqual(integrated_power, 1.0, places=12)

    def test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity(self):
        plus, minus = self.synthetic_plus, self.synthetic_minus
        current_zero = _combine_modes(plus, 0.90, minus, 0.85, mode_index=10)
        current_one = _combine_modes(plus, 0.81, minus, 0.10, mode_index=11)
        assignments = track_modes(
            [plus, minus],
            [current_zero, current_one],
            minimum_overlap=0.80,
        )
        self.assertEqual(
            [(item.previous_index, item.current_index) for item in assignments],
            [(0, 1), (1, 0)],
        )
        np.testing.assert_allclose(
            [item.overlap for item in assignments],
            [0.81, 0.85],
            rtol=0.0,
            atol=2e-12,
        )
        self.assertTrue(all(item.accepted for item in assignments))
        self.assertTrue(all(item.reason is None for item in assignments))

        ambiguous_current = _scaled_mode(plus, 0.79, mode_index=12)
        ambiguity = track_modes([plus], [ambiguous_current], minimum_overlap=0.80)[0]
        self.assertAlmostEqual(ambiguity.overlap, 0.79, places=12)
        self.assertFalse(ambiguity.accepted)
        self.assertIn("minimum", ambiguity.reason)

    def test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution(self):
        localized = localized_basis([self.synthetic_plus, self.synthetic_minus])
        expected_transform = np.array([[1.0, 1.0], [1.0, -1.0]]) / np.sqrt(2.0)
        np.testing.assert_allclose(localized["transform"], expected_transform, rtol=0.0, atol=2e-12)
        np.testing.assert_allclose(localized["gram"], np.eye(2), rtol=0.0, atol=2e-12)
        self.assertLess(float(localized["gram_deviation"]), 1e-12)

        betas = np.array([10.0, 8.0])
        projected = projected_beta_matrix(localized["gram"], localized["transform"], betas)
        np.testing.assert_allclose(projected, np.array([[9.0, 1.0], [1.0, 9.0]]), atol=2e-12)
        np.testing.assert_allclose(projected, projected.conj().T, atol=2e-12)

        small_nonorthogonal_gram = np.array([[1.0004, 0.0001], [0.0001, 0.9998]])
        numerator = expected_transform.conj().T @ np.diag(betas) @ expected_transform
        nonorthogonal_projection = projected_beta_matrix(
            small_nonorthogonal_gram,
            expected_transform,
            betas,
        )
        np.testing.assert_allclose(
            nonorthogonal_projection,
            np.linalg.solve(small_nonorthogonal_gram, numerator),
            rtol=1e-12,
            atol=1e-12,
        )
        self.assertGreater(np.max(np.abs(nonorthogonal_projection - numerator)), 1e-4)

        with self.assertRaisesRegex(ValueError, "Gram deviation"):
            projected_beta_matrix(
                np.array([[1.002, 0.0], [0.0, 1.0]]),
                expected_transform,
                betas,
            )

        z_um = np.array([0.0, np.pi / 4, np.pi / 2])
        transfer = symmetric_transfer(10.0, 8.0, z_um)
        self.assertAlmostEqual(float(transfer["kappa_per_um"]), 1.0, places=12)
        self.assertEqual(transfer.get("delta"), 0.0)
        self.assertEqual(transfer.get("Omega"), 1.0)
        reversed_order_transfer = symmetric_transfer(8.0, 10.0, z_um)
        self.assertEqual(reversed_order_transfer["kappa_per_um"], -1.0)
        self.assertEqual(reversed_order_transfer.get("delta"), 0.0)
        self.assertEqual(reversed_order_transfer.get("Omega"), 1.0)
        self.assertAlmostEqual(float(transfer["length_50_50_um"]), np.pi / 4, places=12)
        self.assertAlmostEqual(float(transfer["length_transfer_um"]), np.pi / 2, places=12)

        initial_localized = np.array([1.0 + 0.0j, 0.0 + 0.0j])
        initial_global = expected_transform @ initial_localized
        independently_evolved = np.column_stack(
            [
                expected_transform.conj().T
                @ (np.exp(1j * betas * z) * initial_global)
                for z in z_um
            ]
        )
        reduced = np.vstack((transfer["amplitude_a"], transfer["amplitude_b"]))
        np.testing.assert_allclose(reduced, independently_evolved, rtol=1e-12, atol=2e-12)
        np.testing.assert_allclose(transfer["power_a"] + transfer["power_b"], 1.0, atol=2e-12)
        self.assertAlmostEqual(float(transfer["power_a"][1]), 0.5, places=12)
        self.assertAlmostEqual(float(transfer["power_b"][2]), 1.0, places=12)


class ModalAnalysisAlgebraTest(unittest.TestCase):
    def test_probability_ledger_closes_without_renormalizing_an_overshoot(self):
        ledger = probability_ledger([0.6 + 0.2j, 0.0 + 0.3j])
        self.assertAlmostEqual(ledger["guided_probability"], 0.49, places=12)
        self.assertAlmostEqual(
            ledger["radiation_or_unrepresented_probability"],
            0.51,
            places=12,
        )
        self.assertAlmostEqual(ledger["numerical_closure_error"], 0.0, places=12)

        powered = probability_ledger([1.0 + 0.0j], source_power=2.0)
        self.assertAlmostEqual(powered["guided_probability"], 0.5, places=12)
        self.assertAlmostEqual(powered["guided_power"], 1.0, places=12)

        small_overshoot = probability_ledger([np.sqrt(1.0005) + 0.0j])
        self.assertGreater(small_overshoot["guided_probability"], 1.0)
        self.assertEqual(small_overshoot["radiation_or_unrepresented_probability"], 0.0)
        self.assertAlmostEqual(small_overshoot["numerical_closure_error"], 0.0005, places=12)
        with self.assertRaisesRegex(ValueError, "guided probability"):
            probability_ledger([np.sqrt(1.002) + 0.0j])

    def test_quadratic_beta_curve_has_exact_group_derivatives_with_unit_conversion(self):
        carrier_omega = 2.0e15
        omega = carrier_omega + np.arange(-4, 5, dtype=float) * 1.0e12
        delta = omega - carrier_omega
        beta0_per_m = 7.0e6
        beta1_s_per_m = 6.0e-9
        beta2_s2_per_m = 4.0e-24
        beta_per_um = (
            beta0_per_m
            + beta1_s_per_m * delta
            + 0.5 * beta2_s2_per_m * delta**2
        ) / 1.0e6

        response = group_response(omega, beta_per_um, carrier_index=4)
        self.assertAlmostEqual(response["beta1_s_per_m"], beta1_s_per_m, delta=1e-20)
        self.assertAlmostEqual(response["beta2_s2_per_m"], beta2_s2_per_m, delta=1e-32)
        self.assertAlmostEqual(
            response["group_index"],
            speed_of_light * beta1_s_per_m,
            delta=1e-10,
        )
        self.assertAlmostEqual(
            response["group_velocity_m_s"],
            1.0 / beta1_s_per_m,
            delta=1e-5,
        )


if __name__ == "__main__":
    unittest.main()
