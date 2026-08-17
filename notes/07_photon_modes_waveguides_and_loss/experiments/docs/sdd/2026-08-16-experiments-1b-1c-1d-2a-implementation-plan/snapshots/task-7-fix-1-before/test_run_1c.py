from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile
from unittest import TestCase, mock

import numpy as np
from PIL import Image

from experiments.common.convergence import ConvergenceError
from experiments.common.experiment_artifacts import validate_artifact_inventory
from experiments.common.fem_modes import solve_modes as real_solve_modes
from experiments.common.modal_analysis import TrackingAssignment
from experiments.ch01_single_waveguide.rectangular import run_1c


NOTES_ROOT = Path(__file__).resolve().parents[3]
RECTANGULAR_DIRECTORY = Path(__file__).resolve().parent
PARAMETERS_PATH = RECTANGULAR_DIRECTORY / "baseline_parameters.json"
REAL_ASSET_DIRECTORY = (
    NOTES_ROOT / "assets" / "experiments" / "ch01" / "rectangular"
)


class Run1CTest(TestCase):
    REQUIRED = (
        "1c_geometry.png",
        "1c_mode_components.png",
        "1c_intensity_poynting.png",
        "1c_photon_projection.png",
        "1c_parameter_sweeps.png",
        "1c_convergence.png",
        "1c_results.json",
        "1c_fields.npz",
        "1c_mesh.msh",
    )

    @classmethod
    def setUpClass(cls):
        cls._temporary_directory = tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task7-1c-",
        )
        cls.addClassCleanup(cls._temporary_directory.cleanup)
        cls.output = Path(cls._temporary_directory.name)
        cls.asset_hashes_before = cls.hashes(
            REAL_ASSET_DIRECTORY,
            [path.name for path in REAL_ASSET_DIRECTORY.iterdir() if path.is_file()],
        )
        real_build = run_1c.build_1c_case
        with mock.patch.object(
            run_1c,
            "build_1c_case",
            wraps=real_build,
        ) as builder, mock.patch.object(
            run_1c,
            "solve_modes",
            wraps=real_solve_modes,
        ) as solver:
            cls.result = run_1c.run(PARAMETERS_PATH, cls.output, profile="test")
            cls.build_calls = tuple(builder.call_args_list)
            cls.solve_call_count = solver.call_count
        cls.asset_hashes_after = cls.hashes(
            REAL_ASSET_DIRECTORY,
            [path.name for path in REAL_ASSET_DIRECTORY.iterdir() if path.is_file()],
        )

    @staticmethod
    def hashes(directory: Path, names):
        return {
            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in names
        }

    def test_real_test_profile_has_named_mesh_bound_quasi_te_mode_and_diagnostics(self):
        # Break caught: replacing the real vector FEM solve with fabricated
        # fields, losing named materials, or omitting a requested diagnostic.
        self.assertEqual(
            {path.name for path in self.output.iterdir()},
            set(self.REQUIRED),
        )
        validate_artifact_inventory(self.output, self.REQUIRED)
        persisted = json.loads(
            (self.output / "1c_results.json").read_text(encoding="utf-8")
        )
        self.assertEqual(persisted, self.result)
        self.assertEqual(persisted["status"], "test")
        self.assertEqual(persisted["inputs"]["parameter_status"], "planned")
        self.assertEqual(persisted["inputs"]["profile"], "test")
        self.assertEqual(persisted["inputs"]["mesh_order"], 1)
        self.assertEqual(persisted["inputs"]["requested_mode_count"], 4)
        self.assertEqual(persisted["inputs"]["accepted_mesh_scale"], 2.0)
        self.assertEqual(persisted["inputs"]["accepted_domain_scale"], 0.8)
        self.assertEqual(
            persisted["inputs"]["units"]["beta_per_um"],
            "rad/um",
        )
        mesh = persisted["inputs"]["mesh"]
        self.assertGreater(mesh["triangle_count"], 0)
        self.assertGreater(mesh["material_cells"]["core"], 0)
        self.assertGreater(mesh["material_cells"]["cladding"], 0)
        self.assertEqual(mesh["artifact"], "1c_mesh.msh")
        self.assertEqual(mesh.get("bulk_mesh_size_um"), 0.12)
        self.assertEqual(mesh.get("core_interface_resolution_um"), 0.06)
        self.assertEqual(mesh.get("cladding_resolution_um"), 0.40)
        xmin, ymin, xmax, ymax = mesh["bounds_um"]
        self.assertEqual(
            persisted["source"]["integration_bounds_um"],
            [xmin, xmax, ymin, ymax],
        )

        self.assertGreaterEqual(len(persisted["modes"]), 1)
        for mode in persisted["modes"]:
            self.assertTrue(mode["classification"]["bound"])
            self.assertEqual(mode["classification"]["polarization"], "TE")
            self.assertGreaterEqual(mode["classification"]["te_fraction"], 0.5)
            self.assertGreater(mode["n_eff"]["real"], 1.44)
            self.assertLess(mode["n_eff"]["real"], 2.0)
            self.assertGreater(mode["power_w"]["real"], 0.0)
            self.assertLess(mode["power_error"], 1e-6)
            self.assertLess(mode["algebraic_residual"], 1e-8)
            phase_reference = mode["phase_reference_integral"]
            self.assertGreater(phase_reference["real"], 0.0)
            self.assertLess(
                abs(phase_reference["imag"]),
                1e-10 * abs(phase_reference["real"]) + 1e-12,
            )
            self.assertTrue(math.isfinite(mode["effective_area_um2"]))
            self.assertGreater(mode["effective_area_um2"], 0.0)
            self.assertTrue(math.isfinite(mode["core_confinement"]))
            self.assertGreaterEqual(mode["core_confinement"], 0.0)
            self.assertLessEqual(mode["core_confinement"], 1.0)
            for value in mode["longitudinal_poynting_w_per_um2"].values():
                self.assertTrue(math.isfinite(value))

        amplitudes = persisted["source"]["complex_modal_amplitudes"]
        self.assertTrue(amplitudes)
        self.assertEqual(set(amplitudes[0]), {"real", "imag"})
        ledger = persisted["source"]["probability_ledger"]
        self.assertAlmostEqual(
            ledger["guided_probability"]
            + ledger["radiation_or_unrepresented_probability"],
            1.0,
            delta=1e-3,
        )
        self.assertLess(ledger["numerical_closure_error"], 1e-3)
        self.assertTrue(all(gate["passed"] for gate in persisted["acceptance"]))

        with np.load(self.output / "1c_fields.npz", allow_pickle=False) as archive:
            self.assertTrue(archive.files)
            bases = {name.rsplit("_", 1)[0] for name in archive.files}
            for base in bases:
                self.assertIn(f"{base}_real", archive.files)
                self.assertIn(f"{base}_imag", archive.files)
            signed_components = np.concatenate(
                [
                    archive[f"principal_{component}_real"].ravel()
                    for component in ("Ex", "Ey", "Ez", "Hx", "Hy", "Hz")
                ]
            )
            self.assertTrue(np.any(signed_components < 0.0))
            self.assertTrue(np.any(signed_components > 0.0))
            self.assertTrue(np.all(np.isfinite(archive["poynting_z_real"])))
        for name in self.REQUIRED:
            if name.endswith(".png"):
                with Image.open(self.output / name) as image:
                    self.assertIn("Experiment 1C", image.info["Description"])

    def test_exact_inherited_grids_and_test_profile_sweep_policies_are_observable(self):
        # Break caught: changing the frozen production grid, reusing stale
        # device modes, or resolving source-only sweeps.
        np.testing.assert_array_equal(
            run_1c.PRODUCTION_RELATIVE_FREQUENCIES,
            np.asarray(
                [
                    -5.00e-4,
                    -3.75e-4,
                    -2.50e-4,
                    -1.25e-4,
                    0.0,
                    1.25e-4,
                    2.50e-4,
                    3.75e-4,
                    5.00e-4,
                ]
            ),
        )
        self.assertEqual(run_1c.PRODUCTION_SWEEPS["width_um"], (0.60, 0.66, 0.72))
        self.assertEqual(run_1c.PRODUCTION_SWEEPS["height_um"], (0.25, 0.30, 0.35))
        self.assertEqual(
            run_1c.PRODUCTION_SWEEPS["wavelength_um"],
            (1.50, 1.55, 1.60),
        )
        self.assertEqual(
            run_1c.PRODUCTION_SWEEPS["source_offset_x_um"],
            (-0.25, 0.0, 0.25),
        )
        self.assertEqual(
            tuple(run_1c.PRODUCTION_POLARIZATIONS),
            ("x", "45-deg", "y"),
        )
        self.assertEqual(
            run_1c.PRODUCTION_POLARIZATIONS["45-deg"],
            (1 / math.sqrt(2), 1 / math.sqrt(2)),
        )

        sweeps = self.result["sweeps"]
        self.assertEqual(
            set(sweeps),
            {
                "width_um",
                "height_um",
                "wavelength_um",
                "source_offset_x_um",
                "source_polarization",
            },
        )
        for name in ("width_um", "height_um", "wavelength_um"):
            sweep = sweeps[name]
            self.assertEqual(sweep["basis_policy"], "mesh_and_modes_rebuilt")
            self.assertEqual(len(sweep["points"]), 2)
            self.assertEqual(len({point["solve_token"] for point in sweep["points"]}), 2)
            self.assertTrue(
                all(point["solve_token"] != "accepted" for point in sweep["points"])
            )
            self.assertTrue(all(point["tracking"]["accepted"] for point in sweep["points"]))
            self.assertTrue(
                all(point["tracking"]["overlap"] >= 0.80 for point in sweep["points"])
            )
        for name in ("source_offset_x_um", "source_polarization"):
            sweep = sweeps[name]
            self.assertEqual(sweep["basis_policy"], "accepted_modal_basis_reused")
            self.assertEqual(len(sweep["points"]), 2)
            self.assertTrue(
                all(point["solve_token"] == "accepted" for point in sweep["points"])
            )

        # One accepted solve, two mesh-convergence solves, two domain solves,
        # and two points in each of three rebuilding sweep families. The
        # carrier and four source-only points reuse the accepted basis.
        self.assertEqual(len(self.build_calls), 11)
        self.assertEqual(self.solve_call_count, 11)

    def test_point_seven_nine_tracking_is_rejected_and_prior_inventory_is_preserved(self):
        # Break caught: trusting an assignment's accepted flag or replacing
        # prior bytes before the overlap gate has passed.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task7-1c-prior-",
        ) as directory:
            output = Path(directory)
            for name in self.REQUIRED:
                shutil.copy2(self.output / name, output / name)
            before = self.hashes(output, self.REQUIRED)
            injected = TrackingAssignment(
                previous_index=0,
                current_index=0,
                overlap=0.79,
                accepted=True,
                reason=None,
            )
            with mock.patch.object(run_1c, "track_modes", return_value=(injected,)):
                with self.assertRaisesRegex(ConvergenceError, "tracked_overlap.*0.79"):
                    run_1c.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(before, self.hashes(output, self.REQUIRED))
            self.assertEqual({path.name for path in output.iterdir()}, set(self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)

    def test_unrepresented_probability_cannot_be_labelled_propagation_loss(self):
        # Break caught: converting an incomplete source-basis ledger into a
        # uniform-guide attenuation claim.
        invalid = json.loads(json.dumps(self.result))
        invalid["source"]["propagation_loss"] = (
            "radiation_or_unrepresented_probability"
        )
        with self.assertRaisesRegex(ValueError, "not propagation loss"):
            run_1c.validate_1c_result_semantics(invalid)
        run_1c.validate_1c_result_semantics(self.result)
        self.assertNotIn("propagation_loss", self.result["source"])
        self.assertIn(
            "not propagation loss",
            self.result["source"]["probability_ledger_interpretation"],
        )

    def test_real_assets_and_frozen_parameter_status_remain_untouched(self):
        # Break caught: a test-profile run publishing into the real assets or
        # advancing the frozen planning record.
        self.assertEqual(self.asset_hashes_before, self.asset_hashes_after)
        self.assertEqual(set(self.asset_hashes_after), {"README.md"})
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(parameters["status"], "planned")


if __name__ == "__main__":
    import unittest

    unittest.main()
