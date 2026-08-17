from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
from scipy.sparse.linalg import ArpackError
from shapely.geometry import box
from skfem import Functional

from experiments.common.fem_geometry import build_waveguide_mesh, rectangle_core
from experiments.common.fem_modes import (
    ModeSolveError,
    assemble_mode_operators,
    generalized_eigenpair_residual,
    solve_modes,
)
from experiments.common.paths import NOTES_ROOT
from femwell.maxwell.waveguide import calculate_overlap


def _transverse_reference_integrals(mode, reference_core: str) -> tuple[complex, complex]:
    core_elements = mode.basis.mesh.subdomains[reference_core]
    core_basis = mode.basis.with_elements(core_elements)
    electric = core_basis.interpolate(mode.e)
    integrals = []
    for component in range(2):

        @Functional(dtype=complex)
        def component_integral(w):
            return w["electric"][0][component]

        integrals.append(component_integral.assemble(core_basis, electric=electric))
    return tuple(integrals)


class FemModeSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temporary_directory = tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task3-modes-",
        )
        cls.addClassCleanup(cls._temporary_directory.cleanup)
        mesh_path = Path(cls._temporary_directory.name) / "smoke.msh"
        cls.mesh_build = build_waveguide_mesh(
            cores={"core": rectangle_core(1.0, 0.5)},
            domain=box(-2.0, -2.0, 2.0, 2.0),
            indices={"core": 2.0, "cladding": 1.44},
            resolutions_um={"core": 0.20},
            default_resolution_um=0.50,
            output_path=mesh_path,
            order=1,
        )
        cls.first_solve = solve_modes(
            cls.mesh_build,
            wavelength_um=1.55,
            num_modes=1,
            n_guess=1.8,
            order=1,
            reference_core="core",
        )
        cls.repeat_solve = solve_modes(
            cls.mesh_build,
            wavelength_um=1.55,
            num_modes=1,
            n_guess=1.8,
            order=1,
            reference_core="core",
        )

    def test_real_smoke_mode_is_power_normalized_and_phase_deterministic(self):
        self.assertGreaterEqual(len(self.first_solve.modes), 1)
        mode = self.first_solve.modes[0]
        repeat_mode = self.repeat_solve.modes[0]

        self.assertGreater(mode.n_eff.real, 1.44)
        self.assertLess(mode.n_eff.real, 2.0)
        self.assertTrue(np.iscomplexobj(mode.e))
        self.assertTrue(np.iscomplexobj(mode.h))
        self.assertGreater(mode.power_w.real, 0.0)
        self.assertLess(mode.power_error, 1e-6)
        self.assertAlmostEqual(abs(mode.phase_rotation), 1.0, places=12)
        self.assertEqual(self.first_solve.solver_name, "femwell")
        self.assertEqual(self.first_solve.solver_version, "0.1.12")

        for solved_mode in (mode, repeat_mode):
            reference_integrals = _transverse_reference_integrals(solved_mode, "core")
            dominant = reference_integrals[int(np.argmax(np.abs(reference_integrals)))]
            self.assertGreater(dominant.real, 0.0)
            self.assertLess(abs(dominant.imag), 1e-10 * abs(dominant) + 1e-12)

        repeat_overlap = calculate_overlap(
            mode.basis,
            mode.e,
            mode.h,
            repeat_mode.basis,
            repeat_mode.e,
            repeat_mode.h,
        )
        self.assertGreater(abs(repeat_overlap), 0.999)
        self.assertGreater(repeat_overlap.real, 0.999)
        self.assertLess(abs(repeat_overlap.imag), 1e-6)

    def test_algebraic_residual_detects_a_transverse_coefficient_perturbation(self):
        mode = self.first_solve.modes[0]
        assembly = assemble_mode_operators(
            mode.epsilon_basis,
            mode.epsilon_r,
            1.55,
            order=1,
        )
        eigenvalue = mode.beta_per_um**2
        scaled_vector = mode.e.copy()
        transverse_indices, longitudinal_indices = assembly.basis.split_indices()
        scaled_vector[longitudinal_indices] *= 1j * np.sqrt(
            eigenvalue / assembly.k0_per_um**4
        )

        residual = generalized_eigenpair_residual(
            assembly.A,
            assembly.B,
            scaled_vector,
            eigenvalue,
        )
        self.assertLess(residual, 1e-8)
        self.assertAlmostEqual(residual, mode.algebraic_residual, delta=1e-12)

        perturbed = scaled_vector.copy()
        deterministic_index = transverse_indices[
            int(np.argmax(np.abs(scaled_vector[transverse_indices])))
        ]
        perturbed[deterministic_index] *= 1.0 + 1e-3
        perturbed_residual = generalized_eigenpair_residual(
            assembly.A,
            assembly.B,
            perturbed,
            eigenvalue,
        )
        self.assertGreater(perturbed_residual, 1e-7)
        self.assertGreater(perturbed_residual / residual, 100.0)

    def test_only_eigensolver_errors_are_wrapped_with_solve_context(self):
        eigensolver_error = ArpackError(-1)
        with mock.patch(
            "femwell.maxwell.waveguide.compute_modes",
            side_effect=eigensolver_error,
        ):
            with self.assertRaisesRegex(
                ModeSolveError,
                r"wavelength_um=1\.55.*num_modes=1.*n_guess=1\.8.*order=1",
            ) as raised:
                solve_modes(
                    self.mesh_build,
                    wavelength_um=1.55,
                    num_modes=1,
                    n_guess=1.8,
                    order=1,
                    reference_core="core",
                )
        self.assertIs(raised.exception.__cause__, eigensolver_error)

        with mock.patch(
            "femwell.maxwell.waveguide.compute_modes",
            side_effect=ValueError("not an eigensolver failure"),
        ):
            with self.assertRaisesRegex(ValueError, "not an eigensolver failure"):
                solve_modes(
                    self.mesh_build,
                    wavelength_um=1.55,
                    num_modes=1,
                    n_guess=1.8,
                    order=1,
                    reference_core="core",
                )


if __name__ == "__main__":
    unittest.main()
