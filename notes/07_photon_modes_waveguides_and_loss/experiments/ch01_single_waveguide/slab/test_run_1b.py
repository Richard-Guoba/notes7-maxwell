from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, mock

import numpy as np
from PIL import Image

from experiments.common.convergence import ConvergenceError
from experiments.common.experiment_artifacts import (
    validate_artifact_inventory,
    write_results_json,
)
from experiments.ch01_single_waveguide.slab import run_1b


NOTES_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = NOTES_ROOT.parents[1]
SLAB_DIRECTORY = Path(__file__).resolve().parent
PARAMETERS_PATH = SLAB_DIRECTORY / "baseline_parameters.json"
REAL_ASSET_DIRECTORY = NOTES_ROOT / "assets" / "experiments" / "ch01" / "slab"


class Run1BTest(TestCase):
    REQUIRED = (
        "1b_geometry.png",
        "1b_allowed_modes.png",
        "1b_photon_projection.png",
        "1b_spatial_amplitude.png",
        "1b_parameter_sweeps.png",
        "1b_convergence.png",
        "1b_results.json",
        "1b_fields.npz",
    )

    def temporary_output(self):
        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task6-1b-")

    @staticmethod
    def hashes(directory: Path, names):
        return {
            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in names
        }

    def test_driver_file_path_cli_bootstraps_notes_package_root(self):
        # Break caught: the approved direct file-path command failing at its
        # first project import unless the caller manually supplies PYTHONPATH.
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        driver = SLAB_DIRECTORY / "run_1b.py"
        help_result = subprocess.run(
            [sys.executable, str(driver), "--help"],
            cwd=WORKSPACE_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("--profile", help_result.stdout)

        with self.temporary_output() as directory:
            output = Path(directory)
            result = subprocess.run(
                [
                    sys.executable,
                    str(driver),
                    "--parameters",
                    str(PARAMETERS_PATH),
                    "--output-dir",
                    str(output),
                    "--profile",
                    "test",
                ],
                cwd=WORKSPACE_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            validate_artifact_inventory(output, self.REQUIRED)
            persisted = json.loads(
                (output / "1b_results.json").read_text(encoding="utf-8")
            )
            self.assertEqual(persisted["status"], "test")

    def test_entry_bootstrap_is_import_noop_and_rejects_unexpected_ancestry(self):
        original_path = list(sys.path)
        run_1b._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        unexpected_driver = NOTES_ROOT / "run_1b.py"
        with (
            mock.patch.object(run_1b, "__package__", ""),
            mock.patch.object(run_1b, "__file__", str(unexpected_driver)),
            self.assertRaisesRegex(RuntimeError, "unexpected Notes 7 ancestry"),
        ):
            run_1b._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        relative_unvalidated = "relative-shadow-root"
        unrelated_absolute = str(NOTES_ROOT.parent)
        equivalent_entries = [
            relative_unvalidated,
            str(NOTES_ROOT) + os.sep + ".",
            unrelated_absolute,
            str(NOTES_ROOT),
            str(NOTES_ROOT).upper(),
        ]
        with (
            mock.patch.object(run_1b, "__package__", ""),
            mock.patch.object(sys, "path", equivalent_entries),
        ):
            run_1b._bootstrap_direct_execution_imports()
            self.assertEqual(
                sys.path,
                [str(NOTES_ROOT), relative_unvalidated, unrelated_absolute],
            )

    def test_direct_entry_promotes_validated_root_ahead_of_shadow_package(self):
        # Break caught: leaving the validated Notes root later in sys.path when
        # a caller-supplied shadow `experiments` package appears first.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task6-entry-shadow-"
        ) as shadow_directory:
            shadow_root = Path(shadow_directory)
            shadow_package = shadow_root / "experiments"
            shadow_package.mkdir()
            (shadow_package / "__init__.py").write_text(
                'raise RuntimeError("shadow experiments package imported")\n',
                encoding="utf-8",
            )
            environment = os.environ.copy()
            environment["PYTHONPATH"] = os.pathsep.join(
                (
                    str(shadow_root),
                    str(NOTES_ROOT) + os.sep + ".",
                    str(NOTES_ROOT),
                )
            )
            result = subprocess.run(
                [sys.executable, str(SLAB_DIRECTORY / "run_1b.py"), "--help"],
                cwd=WORKSPACE_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--profile", result.stdout)
            self.assertNotIn("shadow experiments package imported", result.stderr)

    def test_test_profile_writes_exact_valid_inventory_and_all_scientific_gates(self):
        # Break caught: missing/malformed artifacts, mesh leakage into the 1D
        # workflow, untested analytic targets, or missing sweep families.
        with self.temporary_output() as directory:
            output = Path(directory)
            result = run_1b.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(set(path.name for path in output.iterdir()), set(self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)
            self.assertEqual(result["status"], "test")
            persisted = json.loads((output / "1b_results.json").read_text(encoding="utf-8"))
            self.assertEqual(persisted, result)
            self.assertEqual(persisted["inputs"]["parameter_status"], "implemented")
            self.assertAlmostEqual(
                persisted["inputs"]["normalized_frequency_V"], 1.406570, delta=1e-5
            )
            ledger = persisted["source"]["probability_ledger"]
            self.assertAlmostEqual(
                ledger["guided_probability"] + ledger["radiation_or_unrepresented_probability"],
                1.0,
                delta=1e-12,
            )
            spectral = persisted["source"]["spectral_response"]
            self.assertIn("source_spectral_amplitude", spectral)
            self.assertIn("modal_spectral_amplitude", spectral)
            self.assertNotIn("fundamental_te_spectral_amplitude", spectral)
            self.assertTrue(
                {
                    "requested_root_tolerance",
                    "characteristic_residual",
                    "machine_residual_floor",
                    "effective_residual_tolerance",
                }.issubset(persisted["modes"][0])
            )
            self.assertTrue(all(gate["passed"] for gate in persisted["acceptance"]))
            analytic_names = {
                "V_target",
                "te0_u_target",
                "te0_w_target",
                "te0_neff_target",
                "te0_overlap_amplitude_target",
                "te0_probability_target",
                "te_interface_continuity",
                "tm_interface_continuity",
                "normalization",
                "orthogonality",
                "analytic_numeric_neff",
                "parity",
                "exponential_decay",
                "root_tolerance_neff_drift",
                "projection_grid_drift",
                "quadrature_projection_drift",
            }
            self.assertTrue(
                analytic_names.issubset({gate["name"] for gate in persisted["acceptance"]})
            )
            self.assertLess(
                persisted["convergence"][0]["analytic_numeric_neff_discrepancy"],
                1e-3,
            )
            self.assertEqual(
                set(persisted["sweeps"]),
                {
                    "half_width_um",
                    "core_index",
                    "cladding_index",
                    "wavelength_um",
                    "source_width_um",
                    "source_offset_um",
                },
            )
            for name, sweep in persisted["sweeps"].items():
                self.assertEqual(len(sweep["values"]), 2, name)
                expected_policy = (
                    "accepted_basis_reused"
                    if name.startswith("source_")
                    else "modes_reenumerated_at_every_point"
                )
                self.assertEqual(sweep["basis_policy"], expected_policy)
                if not name.startswith("source_"):
                    for point in sweep["points"]:
                        self.assertIn("V", point)
                        self.assertIn("modes", point)
                        self.assertIn("complex_projections", point)
                        self.assertTrue(
                            {"u", "w", "parity", "cutoff_v", "beta_per_um", "n_eff"}
                            .issubset(point["modes"][0])
                        )
            self.assertFalse(any(path.suffix == ".msh" for path in output.iterdir()))

            with np.load(output / "1b_fields.npz", allow_pickle=False) as archive:
                self.assertTrue(archive.files)
                bases = {name.rsplit("_", 1)[0] for name in archive.files}
                for base in bases:
                    self.assertIn(f"{base}_real", archive.files)
                    self.assertIn(f"{base}_imag", archive.files)
                self.assertTrue(np.any(archive["te0_profile_gradient_real"] < 0))
                self.assertTrue(np.any(archive["te0_profile_gradient_real"] > 0))
                self.assertEqual(
                    archive["source_amplitude_real"].shape,
                    archive["source_amplitude_imag"].shape,
                )
                self.assertEqual(archive["space_time_amplitude_real"].ndim, 2)
                self.assertEqual(
                    archive["space_time_amplitude_real"].shape,
                    archive["space_time_amplitude_imag"].shape,
                )
                self.assertIn("time_ps_real", archive.files)
            for name in self.REQUIRED:
                if name.endswith(".png"):
                    with Image.open(output / name) as image:
                        self.assertIn("Experiment 1B", image.info["Description"])

    def test_device_sweeps_reenumerate_and_source_sweeps_reuse_baseline_basis(self):
        # Break caught: reusing stale device modes or needlessly resolving the
        # eigenproblem for source-only changes.
        real_enumerate = run_1b.enumerate_slab_modes
        with self.temporary_output() as directory, mock.patch.object(
            run_1b, "enumerate_slab_modes", wraps=real_enumerate
        ) as enumerator:
            run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
        # One baseline enumeration, one multimode orthogonality validation,
        # one alternate root-tolerance solve, plus
        # two points for each of four device/frequency sweep families; source
        # and grid/quadrature sweeps add no calls.
        self.assertEqual(enumerator.call_count, 11)

    def test_profile_discontinuity_is_rejected_by_named_interface_gate(self):
        # Break caught: publishing characteristic-equation residuals under an
        # interface-continuity label without sampling the exported profile.
        real_profile = run_1b.normalized_profile

        def discontinuous_profile(mode, x_um, a_um):
            values = real_profile(mode, x_um, a_um).copy()
            if np.asarray(x_um).size <= 5:
                values[np.asarray(x_um) > a_um] *= 1.05
            return values

        with self.temporary_output() as directory, mock.patch.object(
            run_1b, "normalized_profile", side_effect=discontinuous_profile
        ):
            with self.assertRaisesRegex(ConvergenceError, "te_interface_continuity"):
                run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_non_te_source_is_explicitly_rejected_before_publication(self):
        # Break caught: reporting TM input while silently projecting the TE
        # family and applying frozen TE regression targets.
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        parameters["source"]["polarization"]["value"] = "TM"
        with tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task6-params-") as parameter_dir:
            changed_path = Path(parameter_dir) / "parameters.json"
            changed_path.write_text(json.dumps(parameters), encoding="utf-8")
            with self.temporary_output() as directory:
                with self.assertRaisesRegex(ValueError, "only supports the frozen TE"):
                    run_1b.run(changed_path, Path(directory), profile="test")
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_production_spectral_envelope_uses_frozen_sigma_omega_convention(self):
        # Break caught: treating sigma_omega/omega0=1e-3 as a full width and
        # substituting half of it into a different Gaussian exponent.
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        values = run_1b._baseline_values(parameters)
        modes = tuple(
            run_1b.enumerate_slab_modes(
                a_um=values["a_um"],
                n_core=values["n_core"],
                n_clad=values["n_clad"],
                wavelength_um=values["wavelength_um"],
                root_tolerance=values["root_tolerance"],
            )
        )
        x_um = run_1b._coordinate_grid(values["domain_um"], 0.01)
        spectral, arrays = run_1b._spectral_response(
            modes, x_um, values, profile="production", sample_count=9
        )
        source = np.asarray(spectral["source_spectral_amplitude"], dtype=complex)
        relative_amplitude = abs(source[-1] / source[len(source) // 2])
        self.assertAlmostEqual(relative_amplitude, 0.9394130628, delta=1e-10)
        overlaps = np.asarray(spectral["overlap_amplitude_c_m"], dtype=complex)
        modal = np.asarray(spectral["modal_spectral_amplitude"], dtype=complex)
        np.testing.assert_allclose(modal, overlaps * source, rtol=0.0, atol=1e-15)
        np.testing.assert_allclose(
            arrays["modal_spectral_amplitude"], modal, rtol=0.0, atol=0.0
        )

    def test_failed_gate_publishes_nothing_and_preserves_prior_temporary_set(self):
        # Break caught: replacing any prior accepted/test bytes before every
        # scientific gate has passed.
        with self.temporary_output() as directory:
            output = Path(directory)
            run_1b.run(PARAMETERS_PATH, output, profile="test")
            prior_record = json.loads(
                (output / "1b_results.json").read_text(encoding="utf-8")
            )
            prior_record["status"] = "accepted"
            write_results_json(prior_record, output / "1b_results.json")
            before = self.hashes(output, self.REQUIRED)
            shifted = dict(run_1b.ANALYTIC_TARGETS)
            shifted["n_eff"] += 0.01
            with mock.patch.object(run_1b, "ANALYTIC_TARGETS", shifted):
                with self.assertRaisesRegex(ConvergenceError, "te0_neff_target"):
                    run_1b.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(before, self.hashes(output, self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)
            self.assertEqual(
                json.loads((output / "1b_results.json").read_text(encoding="utf-8"))[
                    "status"
                ],
                "accepted",
            )
            self.assertFalse(
                any(
                    path.name.startswith((".staging-", ".backup-"))
                    for path in output.iterdir()
                )
            )

        with self.temporary_output() as empty_directory:
            output = Path(empty_directory)
            shifted = dict(run_1b.ANALYTIC_TARGETS)
            shifted["n_eff"] += 0.01
            with mock.patch.object(run_1b, "ANALYTIC_TARGETS", shifted):
                with self.assertRaises(ConvergenceError):
                    run_1b.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(list(output.iterdir()), [])

    def test_real_asset_directory_and_frozen_parameter_status_are_untouched(self):
        # Break caught: a test-profile run mutating production assets or
        # changing the accepted production inventory or implemented baseline.
        before = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in REAL_ASSET_DIRECTORY.iterdir()
            if path.is_file()
        }
        with self.temporary_output() as directory:
            run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
        after = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in REAL_ASSET_DIRECTORY.iterdir()
            if path.is_file()
        }
        self.assertEqual(before, after)
        self.assertEqual(set(after), {"README.md", *self.REQUIRED})
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(parameters["status"], "implemented")


if __name__ == "__main__":
    import unittest

    unittest.main()
