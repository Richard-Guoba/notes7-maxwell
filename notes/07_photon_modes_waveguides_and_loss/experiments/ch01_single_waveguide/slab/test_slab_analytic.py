from __future__ import annotations

import json
import math
from pathlib import Path
from unittest import TestCase, mock

import numpy as np

from experiments.common.convergence import ConvergenceError
from experiments.common.photon_sources import slab_gaussian
from experiments.ch01_single_waveguide.slab import slab_analytic
from experiments.ch01_single_waveguide.slab.slab_analytic import (
    enumerate_slab_modes,
    normalized_frequency,
    normalized_profile,
    numerical_slab_modes_1d,
    require_numerical_agreement,
)


SLAB_DIRECTORY = Path(__file__).resolve().parent
PARAMETERS_PATH = SLAB_DIRECTORY / "baseline_parameters.json"


class SlabAnalyticTest(TestCase):
    A_UM = 0.25
    N_CORE = 2.0
    N_CLAD = 1.44
    WAVELENGTH_UM = 1.55
    ROOT_TOLERANCE = 1e-12

    def modes(self, *, a_um: float | None = None):
        return tuple(
            enumerate_slab_modes(
                a_um=self.A_UM if a_um is None else a_um,
                n_core=self.N_CORE,
                n_clad=self.N_CLAD,
                wavelength_um=self.WAVELENGTH_UM,
                root_tolerance=self.ROOT_TOLERANCE,
            )
        )

    def test_baseline_roots_match_literal_targets_and_avoid_poles_duplicates(self):
        # Break caught: a wrong dispersion equation, a pole accepted as a root,
        # or the same physical branch emitted twice.
        v = normalized_frequency(
            self.A_UM, self.N_CORE, self.N_CLAD, self.WAVELENGTH_UM
        )
        self.assertAlmostEqual(v, 1.406570, delta=1e-5)
        modes = self.modes()
        self.assertEqual(
            [(mode.polarization, mode.parity, mode.order) for mode in modes],
            [("TE", "even", 0), ("TM", "even", 0)],
        )
        self.assertEqual(
            len({(mode.polarization, round(mode.u, 11)) for mode in modes}),
            len(modes),
        )
        for mode in modes:
            poles = (
                [math.pi / 2]
                if mode.parity == "even"
                else [0.0, math.pi]
            )
            self.assertGreater(min(abs(mode.u - pole) for pole in poles), 1e-8)
            self.assertGreater(mode.n_eff, self.N_CLAD)
            self.assertLess(mode.n_eff, self.N_CORE)
        te0 = next(mode for mode in modes if mode.polarization == "TE")
        self.assertAlmostEqual(te0.u, 0.887759, delta=1e-5)
        self.assertAlmostEqual(te0.w, 1.091019, delta=1e-5)
        self.assertAlmostEqual(te0.n_eff, 1.797947, delta=1e-5)

    def test_multimode_enumeration_covers_every_continuous_guided_branch(self):
        # Break caught: scanning only the fundamental interval or crossing a
        # tangent/cotangent singularity while bracketing.
        modes = self.modes(a_um=1.0)
        for polarization in ("TE", "TM"):
            family = [mode for mode in modes if mode.polarization == polarization]
            self.assertEqual([mode.order for mode in family], [0, 1, 2, 3])
            self.assertEqual(
                [mode.parity for mode in family], ["even", "odd", "even", "odd"]
            )
            self.assertTrue(
                np.allclose(
                    [mode.cutoff_v for mode in family],
                    [0.0, math.pi / 2, math.pi, 3 * math.pi / 2],
                    atol=1e-12,
                    rtol=0.0,
                )
            )
            self.assertTrue(all(mode.u < self.modes_v(1.0) for mode in family))

    def test_branch_just_above_cutoff_uses_physical_endpoint_not_pole_offset(self):
        # Break caught: subtracting the pole safety offset from u=V and losing
        # the sign change of a root that approaches cutoff from below.
        requested_v = math.pi / 2 + 1e-6
        a_um = (
            requested_v
            * self.WAVELENGTH_UM
            / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
        )
        modes = self.modes(a_um=a_um)
        for polarization in ("TE", "TM"):
            odd = [
                mode
                for mode in modes
                if mode.polarization == polarization and mode.order == 1
            ]
            self.assertEqual(len(odd), 1)
            self.assertEqual(odd[0].parity, "odd")
            self.assertLess(odd[0].u, requested_v)

    def test_higher_order_branch_survives_sub_endpoint_offset_cutoff_delta(self):
        # Break caught: shifting the left endpoint by 10*root_tolerance and
        # silently skipping a real interval whose positive width is smaller.
        cutoff = 3 * math.pi / 2
        requested_v = cutoff + 5e-12
        self.assertGreater(requested_v, cutoff)
        self.assertLess(requested_v - cutoff, 10 * self.ROOT_TOLERANCE)
        a_um = (
            requested_v
            * self.WAVELENGTH_UM
            / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
        )
        modes = self.modes(a_um=a_um)
        for polarization in ("TE", "TM"):
            family = [mode for mode in modes if mode.polarization == polarization]
            self.assertEqual([mode.order for mode in family], [0, 1, 2, 3])
            near_cutoff = family[-1]
            self.assertEqual(near_cutoff.parity, "odd")
            self.assertGreater(near_cutoff.u, cutoff)
            self.assertLessEqual(near_cutoff.u, requested_v)
            self.assertGreater(near_cutoff.w, 0.0)
            interface_factor = (
                1.0
                if polarization == "TE"
                else self.N_CORE**2 / self.N_CLAD**2
            )
            self.assertLess(
                abs(
                    -near_cutoff.u / math.tan(near_cutoff.u)
                    - interface_factor * near_cutoff.w
                ),
                self.ROOT_TOLERANCE,
            )
            self.assertEqual(
                len({round(mode.u, 13) for mode in family}), len(family)
            )

    def test_high_order_cutoff_roots_expose_and_obey_float_residual_contract(self):
        # Break caught: returning a cutoff-adjacent float pair whose residual
        # exceeds root_tolerance without an explicit conditioning/ULP floor.
        for order in (45, 200):
            cutoff = order * math.pi / 2
            requested_v = cutoff + 5e-12
            a_um = (
                requested_v
                * self.WAVELENGTH_UM
                / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
            )
            modes = self.modes(a_um=a_um)
            for polarization in ("TE", "TM"):
                mode = next(
                    mode
                    for mode in modes
                    if mode.polarization == polarization and mode.order == order
                )
                interface_factor = (
                    1.0
                    if polarization == "TE"
                    else self.N_CORE**2 / self.N_CLAD**2
                )
                transverse = (
                    mode.u * math.tan(mode.u)
                    if mode.parity == "even"
                    else -mode.u / math.tan(mode.u)
                )
                observed_residual = abs(transverse - interface_factor * mode.w)
                self.assertGreater(observed_residual, self.ROOT_TOLERANCE)
                self.assertEqual(mode.requested_root_tolerance, self.ROOT_TOLERANCE)
                self.assertAlmostEqual(
                    mode.characteristic_residual, observed_residual, delta=0.0
                )
                self.assertGreater(mode.machine_residual_floor, 0.0)
                self.assertEqual(
                    mode.effective_residual_tolerance,
                    max(self.ROOT_TOLERANCE, mode.machine_residual_floor),
                )
                self.assertLessEqual(
                    mode.characteristic_residual,
                    mode.effective_residual_tolerance,
                )

    def test_one_ulp_above_cutoff_raises_instead_of_dropping_branch(self):
        # Break caught: left=nextafter(cutoff,+inf) equalling right=V and the
        # enumerator silently continuing despite the continuous branch.
        order = 45
        cutoff = order * math.pi / 2

        def half_width_for_v(v: float) -> float:
            return (
                v
                * self.WAVELENGTH_UM
                / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
            )

        at_cutoff = self.modes(a_um=half_width_for_v(cutoff))
        self.assertNotIn(order, [mode.order for mode in at_cutoff])

        represented_v = math.nextafter(cutoff, math.inf)
        a_um = half_width_for_v(represented_v)
        self.assertEqual(self.modes_v(a_um), represented_v)
        with self.assertRaisesRegex(RuntimeError, "binary64 interior") as caught:
            self.modes(a_um=a_um)
        self.assertEqual(type(caught.exception).__name__, "RootRepresentationError")
        message = str(caught.exception)
        for required in (
            "polarization=TE",
            "parity=odd",
            f"order={order}",
            f"cutoff={cutoff!r}",
            f"V={represented_v!r}",
        ):
            self.assertIn(required, message)

    def test_returned_root_validation_rejects_pair_outside_effective_tolerance(self):
        # Break caught: computing residual diagnostics for reporting but never
        # enforcing them before a mode is emitted.
        with self.assertRaisesRegex(RuntimeError, "returned root residual"):
            slab_analytic._validate_returned_root(
                u=0.8,
                w=10.0,
                parity="even",
                interface_factor=1.0,
                requested_root_tolerance=self.ROOT_TOLERANCE,
                polarization="TE",
                order=0,
            )

    def modes_v(self, a_um: float) -> float:
        return normalized_frequency(
            a_um, self.N_CORE, self.N_CLAD, self.WAVELENGTH_UM
        )

    def test_profiles_have_declared_parity_decay_and_interface_conditions(self):
        # Break caught: exporting |field|, using the TE derivative condition
        # for TM, or attaching the wrong evanescent tail.
        a_um = 1.0
        h = 1e-6
        for mode in self.modes(a_um=a_um):
            points = np.array([-0.63 * a_um, 0.63 * a_um])
            values = normalized_profile(mode, points, a_um)
            expected_sign = 1.0 if mode.parity == "even" else -1.0
            self.assertAlmostEqual(values[0], expected_sign * values[1], delta=1e-11)

            boundary = normalized_profile(
                mode, np.array([a_um - h, a_um, a_um + h]), a_um
            )
            self.assertAlmostEqual(boundary[0], boundary[1], delta=2e-5)
            self.assertAlmostEqual(boundary[1], boundary[2], delta=2e-5)
            inside_derivative = (
                normalized_profile(mode, np.array([a_um - h]), a_um)[0]
                - normalized_profile(mode, np.array([a_um - 2 * h]), a_um)[0]
            ) / h
            outside_derivative = (
                normalized_profile(mode, np.array([a_um + 2 * h]), a_um)[0]
                - normalized_profile(mode, np.array([a_um + h]), a_um)[0]
            ) / h
            if mode.polarization == "TE":
                self.assertAlmostEqual(
                    inside_derivative, outside_derivative, delta=3e-4
                )
            else:
                self.assertAlmostEqual(
                    inside_derivative / self.N_CORE**2,
                    outside_derivative / self.N_CLAD**2,
                    delta=3e-4,
                )

            tail_step = a_um / mode.w
            tail = normalized_profile(
                mode,
                np.array([a_um + tail_step, a_um + 2 * tail_step]),
                a_um,
            )
            self.assertAlmostEqual(tail[1] / tail[0], math.exp(-1), delta=1e-11)

    def test_profiles_are_unit_l2_and_orthogonal_in_physical_family_metric(self):
        # Break caught: normalizing only on the core, discarding signed lobes,
        # or using the wrong Sturm-Liouville inner product for TM.
        a_um = 1.0
        modes = self.modes(a_um=a_um)
        smallest_w = min(mode.w for mode in modes)
        extent = a_um * (1.0 + 18.0 / smallest_w)
        x_um = np.linspace(-extent, extent, 120_001)
        profiles = {
            (mode.polarization, mode.order): normalized_profile(mode, x_um, a_um)
            for mode in modes
        }
        for mode in modes:
            norm = np.trapezoid(
                profiles[(mode.polarization, mode.order)] ** 2, x_um
            )
            self.assertAlmostEqual(norm, 1.0, delta=2e-7)
        index = np.where(np.abs(x_um) <= a_um, self.N_CORE, self.N_CLAD)
        for polarization in ("TE", "TM"):
            family = [mode for mode in modes if mode.polarization == polarization]
            for left_index, left in enumerate(family):
                for right in family[left_index + 1 :]:
                    # Put quadrature endpoints exactly at both material
                    # interfaces; otherwise the discontinuous TM weight adds
                    # a first-order trapezoid artifact unrelated to the mode.
                    regions = (
                        (np.linspace(-extent, -a_um, 30_001), self.N_CLAD),
                        (np.linspace(-a_um, a_um, 40_001), self.N_CORE),
                        (np.linspace(a_um, extent, 30_001), self.N_CLAD),
                    )
                    overlap = 0.0
                    for region_x, region_index in regions:
                        weight = (
                            1.0 if polarization == "TE" else 1.0 / region_index**2
                        )
                        overlap += np.trapezoid(
                            normalized_profile(left, region_x, a_um)
                            * normalized_profile(right, region_x, a_um)
                            * weight,
                            region_x,
                        )
                    self.assertAlmostEqual(overlap, 0.0, delta=2e-7)

    def test_baseline_signed_gaussian_projection_matches_literal_target(self):
        # Break caught: overlap of intensities/magnitudes instead of normalized
        # signed amplitudes, or a changed Gaussian-width convention.
        te0 = next(mode for mode in self.modes() if mode.polarization == "TE")
        x_um = np.arange(-4.0, 4.0 + 0.0025 / 2, 0.0025)
        source = slab_gaussian(
            x_um, sigma_um=0.4, offset_um=0.0, phase_rad=0.0
        )
        source /= math.sqrt(float(np.trapezoid(np.abs(source) ** 2, x_um)))
        overlap = np.trapezoid(
            normalized_profile(te0, x_um, self.A_UM).conjugate() * source,
            x_um,
        )
        self.assertAlmostEqual(overlap.real, 0.971998, delta=1e-5)
        self.assertAlmostEqual(overlap.imag, 0.0, delta=1e-12)
        self.assertAlmostEqual(abs(overlap) ** 2, 0.944780, delta=1e-5)


class IndependentSlabCheckTest(TestCase):
    def parameters(self):
        return json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))

    def test_scikit_fem_fundamental_is_independent_and_agrees_with_analytic(self):
        # Break caught: implementing the numerical check by calling the
        # analytic enumerator, or assembling the generalized eigenproblem with
        # the wrong sign/index units.
        parameters = self.parameters()
        with mock.patch(
            "experiments.ch01_single_waveguide.slab.slab_analytic.enumerate_slab_modes",
            side_effect=AssertionError("analytic enumeration must stay independent"),
        ):
            numerical = tuple(numerical_slab_modes_1d(parameters))
        self.assertTrue(numerical)
        fundamental = max(numerical, key=lambda mode: mode["n_eff"])
        self.assertLess(abs(fundamental["n_eff"] - 1.797947), 1e-3)
        self.assertLess(fundamental["residual"], 1e-8)

    def test_shifted_analytic_target_is_rejected_by_independent_check(self):
        # Break caught: a cross-check that records discrepancies but never
        # enforces the frozen convergence tolerance.
        numerical = tuple(numerical_slab_modes_1d(self.parameters()))
        with self.assertRaisesRegex(ConvergenceError, "analytic_numeric_neff"):
            require_numerical_agreement(
                1.797947 + 0.002,
                numerical,
                tolerance=1e-3,
            )

    def test_scikit_fem_repeat_has_deterministic_eigenpair_diagnostics(self):
        # Break caught: SciPy choosing a different implicit random start and
        # changing serialized scientific values between identical runs.
        first = tuple(numerical_slab_modes_1d(self.parameters()))
        second = tuple(numerical_slab_modes_1d(self.parameters()))
        self.assertEqual(first, second)


if __name__ == "__main__":
    import unittest

    unittest.main()
