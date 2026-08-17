from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import tempfile
from unittest import TestCase, mock

import numpy as np
from PIL import Image

from experiments.common.convergence import ConvergenceError
from experiments.common.experiment_artifacts import validate_artifact_inventory
from experiments.common.fem_modes import solve_modes as real_solve_modes
from experiments.common.modal_analysis import FEMWELL_FIELD_TO_SI, TrackingAssignment
from experiments.ch01_single_waveguide.rectangular import run_1c


NOTES_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = NOTES_ROOT.parents[1]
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

    def test_driver_file_path_cli_bootstraps_notes_package_root(self):
        # Break caught: the exact absolute-file CLI failing at its first
        # project import when launched from the workspace without PYTHONPATH.
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        driver = (RECTANGULAR_DIRECTORY / "run_1c.py").resolve()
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

        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task7-entry-cli-",
        ) as directory:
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
            self.assertEqual(
                {path.name for path in output.iterdir()},
                set(self.REQUIRED),
            )
            validate_artifact_inventory(output, self.REQUIRED)
            persisted = json.loads(
                (output / "1c_results.json").read_text(encoding="utf-8")
            )
            self.assertEqual(persisted["status"], "test")
            self.assertEqual(persisted["inputs"]["parameter_status"], "implemented")

    def test_entry_bootstrap_is_import_noop_and_validates_notes_ancestry(self):
        original_path = list(sys.path)
        run_1c._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        unexpected_driver = NOTES_ROOT / "run_1c.py"
        with (
            mock.patch.object(run_1c, "__package__", ""),
            mock.patch.object(run_1c, "__file__", str(unexpected_driver)),
            self.assertRaisesRegex(RuntimeError, "unexpected Notes 7 ancestry"),
        ):
            run_1c._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        with (
            mock.patch.object(run_1c, "__package__", ""),
            mock.patch.object(Path, "is_file", return_value=False),
            self.assertRaisesRegex(RuntimeError, "experiments package is missing"),
        ):
            run_1c._bootstrap_direct_execution_imports()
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
            mock.patch.object(run_1c, "__package__", ""),
            mock.patch.object(sys, "path", equivalent_entries),
        ):
            run_1c._bootstrap_direct_execution_imports()
            self.assertEqual(
                sys.path,
                [str(NOTES_ROOT), relative_unvalidated, unrelated_absolute],
            )

    def test_direct_entry_promotes_validated_root_ahead_of_shadow_package(self):
        # Break caught: a shadow `experiments` package winning before later
        # canonical and lexically equivalent validated Notes roots.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task7-entry-shadow-",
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
                [
                    sys.executable,
                    str((RECTANGULAR_DIRECTORY / "run_1c.py").resolve()),
                    "--help",
                ],
                cwd=WORKSPACE_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--profile", result.stdout)
            self.assertNotIn("shadow experiments package imported", result.stderr)

    def test_real_test_profile_has_named_mesh_bound_modes_and_diagnostics(self):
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
        self.assertEqual(persisted["inputs"]["parameter_status"], "implemented")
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
            self.assertIn(mode["classification"]["polarization"], {"TE", "TM"})
            if mode["classification"]["polarization"] == "TE":
                self.assertGreaterEqual(mode["classification"]["te_fraction"], 0.5)
            else:
                self.assertLess(mode["classification"]["te_fraction"], 0.5)
            self.assertIn(mode["role"], {"principal_quasi_te", "retained_bound_mode"})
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

        amplitudes = persisted["source"]["complex_bound_mode_amplitudes"]
        self.assertTrue(amplitudes)
        self.assertEqual(set(amplitudes[0]), {"real", "imag"})
        ledger = persisted["source"]["retained_bound_mode_probability_ledger"]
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

    def test_sampled_modal_fields_are_converted_exactly_to_si_before_derivation(self):
        # Break caught: publishing unit-power FEMWELL coefficients beside the
        # analytic SI source and then deriving a falsely labelled intensity.
        class ConstantInterpolator:
            def __init__(self, values):
                self.values = np.asarray(values, dtype=complex)

            def interpolator(self, _coefficients):
                def sample(points):
                    return np.repeat(
                        self.values[..., np.newaxis],
                        points.shape[1],
                        axis=-1,
                    )

                return sample

        class SplitBasis:
            def split(self, field):
                if field == "electric":
                    return (
                        (None, ConstantInterpolator([1 + 2j, 3 + 4j])),
                        (None, ConstantInterpolator(5 + 6j)),
                    )
                if field == "magnetic":
                    return (
                        (None, ConstantInterpolator([7 + 8j, 9 + 10j])),
                        (None, ConstantInterpolator(11 + 12j)),
                    )
                raise AssertionError(f"unexpected field {field!r}")

        case = {
            "mesh_build": SimpleNamespace(bounds_um=(-1.0, -1.0, 1.0, 1.0)),
        }
        mode = SimpleNamespace(basis=SplitBasis(), e="electric", h="magnetic")
        with mock.patch.object(
            run_1c,
            "longitudinal_poynting",
            return_value=np.full(4, 0.25),
        ):
            sampled = run_1c._sample_fields(case, mode, points_per_axis=2)

        fields = sampled["fields"]
        raw_values = {
            "principal_Ex": 1 + 2j,
            "principal_Ey": 3 + 4j,
            "principal_Ez": 5 + 6j,
            "principal_Hx": 7 + 8j,
            "principal_Hy": 9 + 10j,
            "principal_Hz": 11 + 12j,
        }
        for name, raw_value in raw_values.items():
            np.testing.assert_allclose(
                fields[name],
                raw_value * FEMWELL_FIELD_TO_SI,
                rtol=0.0,
                atol=0.0,
            )
        np.testing.assert_allclose(
            fields["electric_intensity"],
            sum(
                np.abs(fields[name]) ** 2
                for name in ("principal_Ex", "principal_Ey", "principal_Ez")
            ),
        )
        np.testing.assert_allclose(fields["poynting_z"], 0.25)

    def test_real_modal_npz_and_metadata_use_one_explicit_si_field_system(self):
        # Break caught: live evidence had max|source_Ex|=3.51e7 V/m beside
        # max|principal_Ex|=24.1 in raw FEMWELL coefficient units.
        units = self.result["inputs"]["units"]
        self.assertEqual(units["electric_field"], "V/m")
        self.assertEqual(units["magnetic_field"], "A/m")
        self.assertEqual(units["electric_intensity"], "(V/m)^2")
        self.assertEqual(units["longitudinal_poynting"], "W/um^2")
        with np.load(self.output / "1c_fields.npz", allow_pickle=False) as archive:
            electric = [
                archive[f"principal_{component}_real"]
                + 1j * archive[f"principal_{component}_imag"]
                for component in ("Ex", "Ey", "Ez")
            ]
            magnetic = [
                archive[f"principal_{component}_real"]
                + 1j * archive[f"principal_{component}_imag"]
                for component in ("Hx", "Hy", "Hz")
            ]
            source_ex = archive["source_Ex_real"] + 1j * archive["source_Ex_imag"]
            intensity = (
                archive["electric_intensity_real"]
                + 1j * archive["electric_intensity_imag"]
            )
        modal_e_max = max(float(np.max(np.abs(component))) for component in electric)
        modal_h_max = max(float(np.max(np.abs(component))) for component in magnetic)
        source_e_max = float(np.max(np.abs(source_ex)))
        self.assertGreater(modal_e_max, 1e6)
        self.assertGreater(modal_h_max, 1e3)
        self.assertGreater(modal_e_max / source_e_max, 0.1)
        self.assertLess(modal_e_max / source_e_max, 10.0)
        np.testing.assert_allclose(
            intensity,
            sum(np.abs(component) ** 2 for component in electric),
            rtol=2e-15,
            atol=0.0,
        )

    def test_plot_arguments_include_all_field_units_and_accepted_order_drift(self):
        # Break caught: the accepted legend advertised vector-order evidence
        # while passing only mesh/domain curves, and field colorbars had no
        # physical unit labels.
        shape = (2, 2)
        fields = {
            name: np.full(shape, 1 + 1j)
            for name in (
                "principal_Ex",
                "principal_Ey",
                "principal_Ez",
                "principal_Hx",
                "principal_Hy",
                "principal_Hz",
            )
        }
        fields["electric_intensity"] = np.full(shape, 6.0)
        fields["poynting_z"] = np.full(shape, 0.25)
        accepted = {
            "values": {"n_core": 2.0, "n_clad": 1.44},
            "cores": {},
            "domain": object(),
            "bound_modes": [],
            "classifications": {},
        }
        sampled = {
            "x": np.asarray([-1.0, 1.0]),
            "y": np.asarray([-1.0, 1.0]),
            "fields": fields,
        }
        projection = {
            "amplitudes": np.asarray([], dtype=complex),
            "ledger": {
                "guided_probability": 0.0,
                "radiation_or_unrepresented_probability": 1.0,
                "numerical_closure_error": 0.0,
            },
        }
        sweeps = {
            "width_um": {
                "points": [{"guided_probability": 0.25}],
            },
        }
        convergence = [
            {
                "family": "mesh_scale",
                "points": [
                    {"n_eff": 1.5120},
                    {"n_eff": 1.5128},
                    {"n_eff": 1.5129},
                ],
            },
            {
                "family": "domain_scale",
                "points": [
                    {"n_eff": 1.5125},
                    {"n_eff": 1.51285},
                    {"n_eff": 1.5129},
                ],
            },
            {
                "family": "order",
                "points": [
                    {"n_eff": 1.5127, "order": 1},
                    {"n_eff": 1.5129, "order": 2},
                ],
            },
        ]
        with (
            mock.patch.object(run_1c, "plot_geometry"),
            mock.patch.object(run_1c, "plot_mode_components") as component_plot,
            mock.patch.object(run_1c, "plot_projection"),
            mock.patch.object(run_1c, "plot_sweep"),
            mock.patch.object(run_1c, "plot_convergence") as convergence_plot,
        ):
            run_1c._write_figures(
                Path("unused"),
                accepted=accepted,
                sampled=sampled,
                projection=projection,
                sweeps=sweeps,
                convergence=convergence,
            )

        component_arguments = component_plot.call_args_list
        self.assertEqual(len(component_arguments), 2)
        self.assertEqual(
            set(component_arguments[0].args[1]),
            {
                "Ex [V/m]",
                "Ey [V/m]",
                "Ez [V/m]",
                "Hx [A/m]",
                "Hy [A/m]",
                "Hz [A/m]",
            },
        )
        self.assertEqual(
            set(component_arguments[1].args[1]),
            {"|E|^2 [(V/m)^2]", "S_z [W/um^2]"},
        )
        self.assertIn("V/m", component_arguments[0].args[4])
        self.assertIn("A/m", component_arguments[0].args[4])
        self.assertIn("(V/m)^2", component_arguments[1].args[4])
        self.assertIn("W/um^2", component_arguments[1].args[4])

        convergence_arguments = convergence_plot.call_args.args
        metrics = convergence_arguments[1]
        thresholds = convergence_arguments[2]
        order_name = (
            "order 1-to-2 delta n_eff at medium/nominal (dimensionless)"
        )
        self.assertIn(order_name, metrics)
        np.testing.assert_allclose(metrics[order_name], np.full(3, 0.0002))
        self.assertEqual(
            thresholds[order_name],
            run_1c.MESH_NEFF_DRIFT_THRESHOLD,
        )
        self.assertIn("dimensionless", convergence_arguments[4])
        self.assertIn("order", convergence_arguments[4])

    def test_written_figure_metadata_names_field_and_convergence_units(self):
        expected = {
            "1c_mode_components.png": ("V/m", "A/m"),
            "1c_intensity_poynting.png": ("(V/m)^2", "W/um^2"),
            "1c_convergence.png": ("dimensionless", "order"),
        }
        for name, fragments in expected.items():
            with self.subTest(name=name), Image.open(self.output / name) as image:
                description = image.info["Description"]
                for fragment in fragments:
                    self.assertIn(fragment, description)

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
            self.result["source"][
                "retained_bound_mode_probability_ledger_interpretation"
            ],
        )

    def test_y_polarized_source_counts_the_real_bound_quasi_tm_contribution(self):
        # Break caught: projecting only onto quasi-TE modes and reporting the
        # omitted bound quasi-TM channel as radiation/unrepresented power.
        modes = self.result["modes"]
        polarizations = [mode["classification"]["polarization"] for mode in modes]
        self.assertIn("TE", polarizations)
        self.assertIn("TM", polarizations)
        self.assertEqual(
            sum(mode["role"] == "principal_quasi_te" for mode in modes),
            1,
        )

        sweep = self.result["sweeps"]["source_polarization"]
        self.assertIn("y", sweep["values"])
        y_point = next(point for point in sweep["points"] if point["value"] == "y")
        amplitudes = y_point["complex_bound_mode_amplitudes"]
        self.assertEqual(len(amplitudes), len(modes))
        probabilities = [
            amplitude["real"] ** 2 + amplitude["imag"] ** 2
            for amplitude in amplitudes
        ]
        tm_probability = sum(
            probability
            for probability, polarization in zip(
                probabilities,
                polarizations,
                strict=True,
            )
            if polarization == "TM"
        )
        self.assertGreater(tm_probability, 0.5)
        ledger = y_point["retained_bound_mode_probability_ledger"]
        self.assertAlmostEqual(
            ledger["guided_probability"],
            sum(probabilities),
            delta=1e-12,
        )
        self.assertGreaterEqual(ledger["guided_probability"], tm_probability)

    def test_order_spot_check_uses_matching_medium_nominal_order_one_reference(self):
        # Break caught: comparing order-2 medium/nominal against the accepted
        # fine-mesh order-1 result instead of the computed medium/nominal one.
        medium_order_one = {
            "mesh_scale": 1.0,
            "domain_scale": 1.0,
            "order": 1,
            "mesh_build": SimpleNamespace(triangle_count=700),
        }
        medium_order_two = {
            "mesh_scale": 1.0,
            "domain_scale": 1.0,
            "order": 2,
            "mesh_build": SimpleNamespace(triangle_count=700),
        }
        mode_one = SimpleNamespace(
            n_eff=1.5127 + 0.0j,
            power_error=1e-15,
            algebraic_residual=1e-14,
        )
        mode_two = SimpleNamespace(
            n_eff=1.5129 + 0.0j,
            power_error=2e-15,
            algebraic_residual=2e-14,
        )
        points, decision = run_1c._order_sensitivity(
            medium_order_one,
            mode_one,
            medium_order_two,
            mode_two,
        )
        self.assertEqual([point["mesh_scale"] for point in points], [1.0, 1.0])
        self.assertEqual([point["domain_scale"] for point in points], [1.0, 1.0])
        self.assertEqual([point["order"] for point in points], [1, 2])
        self.assertEqual(
            [point["solve_token"] for point in points],
            ["order-1-medium-nominal", "order-2-medium-nominal"],
        )
        self.assertAlmostEqual(decision.value, 0.0002, places=12)

        accepted_fine = dict(medium_order_one, mesh_scale=0.75)
        with self.assertRaisesRegex(ValueError, "matching mesh and domain scales"):
            run_1c._order_sensitivity(
                accepted_fine,
                mode_one,
                medium_order_two,
                mode_two,
            )

    def test_unsupported_changed_physics_is_rejected_before_case_building(self):
        # Break caught: silently applying the rectangular isotropic lossless
        # solver after a caller changes a frozen model input it cannot express.
        mutations = (
            ("nonzero absorption", "materials", "absorption_imag_epsilon", 0.01, "zero absorption"),
            ("dispersion model", "materials", "material_dispersion_model", "sellmeier", "nondispersive"),
            ("anisotropy model", "materials", "anisotropy_model", "uniaxial", "isotropic"),
            ("sloped sidewall", "geometry", "sidewall_angle", 89.0, "sidewall_angle.*90"),
            ("stale aspect ratio", "geometry", "aspect_ratio", 2.0, "aspect_ratio.*width / height"),
            ("layered upper cladding", "materials", "upper_cladding_index", 1.45, "uniform cladding"),
            ("nonzero PML", "numerical", "pml_thickness", 0.1, "zero PML"),
            ("ignored mesh order", "numerical", "mesh_order", 2, "mesh_order.*1"),
            ("ignored eigensolver tolerance", "numerical", "eigensolver_tolerance", 1e-7, "eigensolver_tolerance.*1e-8"),
            ("ignored spectral samples", "numerical", "spectral_samples", 7, "spectral_samples.*9"),
        )
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for label, section, name, value, message in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task7-fix1-invalid-",
            ) as directory:
                root = Path(directory)
                parameters = json.loads(json.dumps(baseline))
                parameters[section][name]["value"] = value
                changed_path = root / "parameters.json"
                changed_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_1c,
                    "build_1c_case",
                    side_effect=AssertionError("case building was reached"),
                ):
                    with self.assertRaisesRegex(ValueError, message):
                        run_1c.run(changed_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])

    def test_count_inputs_require_exact_frozen_integers_before_any_work(self):
        # Break caught: int(...) coercion truncates fractional counts and
        # accepts integral floats, booleans, or numeric strings as frozen
        # integer controls before the driver applies its internal test policy.
        mutations = (
            ("fractional mesh order", "mesh_order", 1.5, "mesh_order.*exact integer 1"),
            ("integral-float mesh order", "mesh_order", 1.0, "mesh_order.*exact integer 1"),
            ("boolean mesh order", "mesh_order", True, "mesh_order must be finite"),
            ("string mesh order", "mesh_order", "1", "mesh_order.*exact integer 1"),
            ("fractional spectral samples", "spectral_samples", 9.5, "spectral_samples.*exact integer 9"),
            ("integral-float spectral samples", "spectral_samples", 9.0, "spectral_samples.*exact integer 9"),
            ("boolean spectral samples", "spectral_samples", True, "spectral_samples must be finite"),
            ("string spectral samples", "spectral_samples", "9", "spectral_samples.*exact integer 9"),
            ("fractional mode count", "requested_mode_count", 6.5, "requested_mode_count.*exact integer 6"),
            ("integral-float mode count", "requested_mode_count", 6.0, "requested_mode_count.*exact integer 6"),
            ("boolean mode count", "requested_mode_count", True, "requested_mode_count must be finite"),
            ("string mode count", "requested_mode_count", "6", "requested_mode_count.*exact integer 6"),
            ("changed integer mode count", "requested_mode_count", 7, "requested_mode_count.*exact integer 6"),
        )
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for label, name, value, message in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task7-1c-count-",
            ) as directory:
                root = Path(directory)
                parameters = json.loads(json.dumps(baseline))
                parameters["numerical"][name]["value"] = value
                changed_path = root / "parameters.json"
                changed_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_1c,
                    "build_1c_case",
                    side_effect=AssertionError("case building was reached"),
                ), mock.patch.object(
                    run_1c,
                    "solve_modes",
                    side_effect=AssertionError("solver was reached"),
                ), mock.patch.object(
                    run_1c.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ):
                    with self.assertRaisesRegex(
                        ValueError,
                        message,
                    ):
                        run_1c.run(changed_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])

    def test_real_assets_and_frozen_parameter_status_remain_untouched(self):
        # Break caught: a test-profile run publishing into the real assets or
        # changing the accepted production inventory or implemented record.
        self.assertEqual(self.asset_hashes_before, self.asset_hashes_after)
        self.assertEqual(set(self.asset_hashes_after), {"README.md", *self.REQUIRED})
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(parameters["status"], "implemented")


if __name__ == "__main__":
    import unittest

    unittest.main()
