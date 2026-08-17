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
from experiments.ch01_single_waveguide.triangular import run_1d


NOTES_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = NOTES_ROOT.parents[1]
TRIANGULAR_DIRECTORY = Path(__file__).resolve().parent
PARAMETERS_PATH = TRIANGULAR_DIRECTORY / "baseline_parameters.json"
REAL_ASSET_DIRECTORY = (
    NOTES_ROOT / "assets" / "experiments" / "ch01" / "triangular"
)


class DirectEntryBootstrapTest(TestCase):
    REQUIRED = (
        "1d_geometry.png",
        "1d_mode_components.png",
        "1d_intensity_poynting.png",
        "1d_photon_projection.png",
        "1d_corner_parameter_sweeps.png",
        "1d_convergence.png",
        "1d_results.json",
        "1d_fields.npz",
        "1d_mesh.msh",
    )

    def test_clean_pythonpath_direct_cli_help_and_real_test_profile(self):
        # Break caught: the exact direct file-path command failing at its first
        # project import unless callers manually inject the Notes package root.
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        driver = (TRIANGULAR_DIRECTORY / "run_1d.py").resolve()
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
            prefix="task8-entry-cli-",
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
            self.assertEqual({path.name for path in output.iterdir()}, set(self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)
            persisted = json.loads(
                (output / "1d_results.json").read_text(encoding="utf-8")
            )
            self.assertEqual(persisted["status"], "test")
            self.assertEqual(persisted["inputs"]["parameter_status"], "implemented")

    def test_direct_entry_promotes_deduplicated_root_ahead_of_shadow_package(self):
        # Break caught: caller-supplied shadow packages winning ahead of later
        # lexically equivalent Notes roots during direct script execution.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task8-entry-shadow-",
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
                    str((TRIANGULAR_DIRECTORY / "run_1d.py").resolve()),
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

    def test_package_import_is_noop_and_direct_bootstrap_validates_ancestry(self):
        # Break caught: package imports mutating sys.path, or direct execution
        # trusting an unvalidated driver ancestry/package marker.
        original_path = list(sys.path)
        run_1d._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        unexpected_driver = NOTES_ROOT / "run_1d.py"
        with (
            mock.patch.object(run_1d, "__package__", ""),
            mock.patch.object(run_1d, "__file__", str(unexpected_driver)),
            self.assertRaisesRegex(RuntimeError, "unexpected Notes 7 ancestry"),
        ):
            run_1d._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        with (
            mock.patch.object(run_1d, "__package__", ""),
            mock.patch.object(Path, "is_file", return_value=False),
            self.assertRaisesRegex(RuntimeError, "experiments package is missing"),
        ):
            run_1d._bootstrap_direct_execution_imports()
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
            mock.patch.object(run_1d, "__package__", ""),
            mock.patch.object(sys, "path", equivalent_entries),
        ):
            run_1d._bootstrap_direct_execution_imports()
            self.assertEqual(
                sys.path,
                [str(NOTES_ROOT), relative_unvalidated, unrelated_absolute],
            )


class SpectralExecutionTest(TestCase):
    def test_production_carrier_reuses_accepted_basis_and_only_eight_offsets_rebuild(self):
        # Break caught: treating the exact zero-offset carrier like an ordinary
        # production sample performs a ninth FEM rebuild despite the accepted
        # principal mode and projection already being available.
        calls = []

        def solve_off_carrier(index, relative_offset, token):
            calls.append((index, relative_offset, token))
            return {
                "beta_per_um": complex(10.0 + index),
                "overlap_amplitude": complex(0.1 * index),
                "tracking": {"accepted": True, "overlap": 0.99},
            }

        samples = run_1d._execute_production_spectrum(
            run_1d.PRODUCTION_RELATIVE_FREQUENCIES,
            accepted_beta_per_um=9.5 + 0.0j,
            accepted_overlap_amplitude=0.75 + 0.25j,
            solve_off_carrier=solve_off_carrier,
        )

        self.assertEqual(len(samples), 9)
        self.assertEqual(
            calls,
            [
                (index, float(run_1d.PRODUCTION_RELATIVE_FREQUENCIES[index]), f"spectral-{index}")
                for index in (0, 1, 2, 3, 5, 6, 7, 8)
            ],
        )
        carrier = samples[4]
        self.assertEqual(carrier["solve_token"], "accepted")
        self.assertEqual(carrier["basis_policy"], "accepted_modal_basis_reused")
        self.assertEqual(carrier["beta_per_um"], 9.5 + 0.0j)
        self.assertEqual(carrier["overlap_amplitude"], 0.75 + 0.25j)
        self.assertIsNone(carrier["tracking"])
        self.assertTrue(
            all(
                sample["basis_policy"] == "mesh_and_modes_rebuilt"
                for index, sample in enumerate(samples)
                if index != 4
            )
        )


class ConvergencePublicationTest(TestCase):
    @staticmethod
    def _figure_inputs():
        accepted = {
            "values": {"n_core": 2.0, "n_clad": 1.44},
            "cores": {},
            "domain": None,
            "classifications": {},
            "bound_modes": [],
        }
        sampled = {
            "x": np.asarray((0.0, 1.0)),
            "y": np.asarray((0.0, 1.0)),
            "fields": {
                "principal_Ex": np.zeros((2, 2), dtype=complex),
                "principal_Ey": np.zeros((2, 2), dtype=complex),
                "principal_Ez": np.zeros((2, 2), dtype=complex),
                "electric_intensity": np.zeros((2, 2), dtype=float),
                "poynting_z": np.zeros((2, 2), dtype=float),
            },
        }
        projection = {
            "amplitudes": np.asarray([], dtype=complex),
            "ledger": {
                "guided_probability": 0.8,
                "radiation_or_unrepresented_probability": 0.2,
                "numerical_closure_error": 0.0,
            },
        }
        sweeps = {"corner_radius_um": {"points": [{"guided_probability": 0.8}]}}
        convergence = (
            {
                "family": "mesh_scale",
                "points": [
                    {"n_eff": 1.0 + 0.0j},
                    {"n_eff": 1.1 + 0.0j},
                    {"n_eff": 1.15 + 0.0j},
                ],
            },
            {
                "family": "domain_scale",
                "points": [
                    {"n_eff": 1.0 + 0.0j},
                    {"n_eff": 1.2 + 0.0j},
                    {"n_eff": 1.23 + 0.0j},
                ],
            },
            {
                "family": "order",
                "points": [
                    {"n_eff": 1.1 + 0.0j},
                    {"n_eff": 1.1004 + 0.0j},
                ],
            },
        )
        return accepted, sampled, projection, sweeps, convergence

    def test_accepted_order_drift_is_passed_with_units_and_same_threshold(self):
        # Break caught: a caption claiming order evidence while the plot call
        # passes only mesh and domain drift series.
        accepted, sampled, projection, sweeps, convergence = self._figure_inputs()
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task11-1d-convergence-args-"
        ) as directory, mock.patch.object(run_1d, "plot_geometry"), mock.patch.object(
            run_1d, "plot_mode_components"
        ), mock.patch.object(run_1d, "plot_projection"), mock.patch.object(
            run_1d, "plot_sweep"
        ), mock.patch.object(run_1d, "plot_convergence") as plot:
            run_1d._write_figures(
                Path(directory),
                accepted=accepted,
                sampled=sampled,
                projection=projection,
                sweeps=sweeps,
                convergence=convergence,
            )

        levels, metrics, thresholds = plot.call_args.args[:3]
        self.assertEqual(tuple(levels), ("comparison case", "family reference"))
        self.assertEqual(
            tuple(metrics),
            (
                "mesh Δn_eff [1]",
                "domain Δn_eff [1]",
                "order Δn_eff [1]",
            ),
        )
        np.testing.assert_allclose(metrics["mesh Δn_eff [1]"], (0.05, 0.0))
        np.testing.assert_allclose(metrics["domain Δn_eff [1]"], (0.03, 0.0))
        np.testing.assert_allclose(metrics["order Δn_eff [1]"], (0.0004, 0.0))
        self.assertEqual(
            thresholds,
            {
                "mesh Δn_eff [1]": 1e-3,
                "domain Δn_eff [1]": 1e-3,
                "order Δn_eff [1]": 1e-3,
            },
        )

    def test_rendered_convergence_metadata_states_order_units_and_threshold(self):
        # Break caught: the accepted PNG can claim generic order evidence
        # without identifying the plotted dimensionless metric or its gate.
        accepted, sampled, projection, sweeps, convergence = self._figure_inputs()
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task11-1d-convergence-content-"
        ) as directory, mock.patch.object(run_1d, "plot_geometry"), mock.patch.object(
            run_1d, "plot_mode_components"
        ), mock.patch.object(run_1d, "plot_projection"), mock.patch.object(
            run_1d, "plot_sweep"
        ):
            root = Path(directory)
            run_1d._write_figures(
                root,
                accepted=accepted,
                sampled=sampled,
                projection=projection,
                sweeps=sweeps,
                convergence=convergence,
            )
            with Image.open(root / "1d_convergence.png") as image:
                image.load()
                description = image.info["Description"]
                self.assertIn("order n_eff drift (dimensionless)", description)
                self.assertIn("strict threshold 1e-3", description)
                self.assertNotEqual(image.getextrema()[0], (255, 255))


class LifecycleStatusContractTest(TestCase):
    def test_exact_planned_and_implemented_records_share_the_scientific_contract(self):
        # Break caught: freezing the lifecycle status inside the scientific
        # record makes the accepted implemented reproduction fail before FEM.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for status in ("planned", "implemented"):
            with self.subTest(status=status):
                record = json.loads(json.dumps(baseline))
                record["status"] = status
                run_1d._validate_frozen_external_record(record)

    def test_other_statuses_and_nonstatus_drift_reject_before_any_work(self):
        # Break caught: broad status relaxation, missing/type-coerced status,
        # or status normalization accidentally excluding a scientific field.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        variants = []
        for status in ("test", "accepted", "smoke-test", "", 1):
            record = json.loads(json.dumps(baseline))
            record["status"] = status
            variants.append((f"status {status!r}", record))
        missing = json.loads(json.dumps(baseline))
        del missing["status"]
        variants.append(("missing status", missing))
        scientific_drift = json.loads(json.dumps(baseline))
        scientific_drift["materials"]["core_index"]["value"] = 2.1
        variants.append(("non-status core-index drift", scientific_drift))

        for label, parameters in variants:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task8-1d-status-contract-",
            ) as directory:
                root = Path(directory)
                parameter_path = root / "parameters.json"
                parameter_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_1d.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ), mock.patch.object(
                    run_1d,
                    "build_1d_case",
                    side_effect=AssertionError("case building was reached"),
                ), mock.patch.object(
                    run_1d,
                    "solve_modes",
                    side_effect=AssertionError("solver was reached"),
                ):
                    with self.assertRaises(ValueError):
                        run_1d.run(parameter_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])


class FrozenContractIsolationTest(TestCase):
    def test_canonical_path_alias_cannot_redefine_the_approved_external_contract(self):
        # Break caught: deriving the expected record by rereading the runtime
        # canonical file makes a direct mutation tautologically equal to its
        # own "expected" value, so unsupported physics reaches temporary work.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        mutations = (
            ("title", lambda record: record.__setitem__("title", "mutated title")),
            ("status", lambda record: record.__setitem__("status", "smoke-test")),
            ("solver", lambda record: record["solver"].__setitem__("name", "comsol")),
            (
                "core index",
                lambda record: record["materials"]["core_index"].__setitem__("value", 2.1),
            ),
            (
                "bulk size",
                lambda record: record["numerical"]["bulk_mesh_size"].__setitem__("value", 0.16),
            ),
            (
                "wavelength",
                lambda record: record["wavelength"]["vacuum_wavelength"].__setitem__("value", 1.56),
            ),
            (
                "source",
                lambda record: record["source"]["jones_y"].__setitem__("value", "0.1+0j"),
            ),
        )
        original_read_text = Path.read_text

        for label, mutate in mutations:
            parameters = json.loads(json.dumps(baseline))
            mutate(parameters)
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task8-1d-canonical-alias-",
            ) as directory:
                root = Path(directory)
                parameter_path = root / "baseline_parameters.json"
                parameter_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()

                def runtime_canonical_read(path, *args, **kwargs):
                    if path.resolve() == PARAMETERS_PATH.resolve():
                        return json.dumps(parameters)
                    return original_read_text(path, *args, **kwargs)

                with mock.patch.object(
                    Path,
                    "read_text",
                    new=runtime_canonical_read,
                ), mock.patch.object(
                    run_1d.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ), mock.patch.object(
                    run_1d,
                    "build_1d_case",
                    side_effect=AssertionError("case building was reached"),
                ), mock.patch.object(
                    run_1d,
                    "solve_modes",
                    side_effect=AssertionError("solver was reached"),
                ):
                    with self.assertRaises(ValueError):
                        run_1d.run(parameter_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])


class Run1DTest(TestCase):
    REQUIRED = (
        "1d_geometry.png",
        "1d_mode_components.png",
        "1d_intensity_poynting.png",
        "1d_photon_projection.png",
        "1d_corner_parameter_sweeps.png",
        "1d_convergence.png",
        "1d_results.json",
        "1d_fields.npz",
        "1d_mesh.msh",
    )

    @classmethod
    def setUpClass(cls):
        cls._temporary_directory = tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task8-1d-",
        )
        cls.addClassCleanup(cls._temporary_directory.cleanup)
        cls.output = Path(cls._temporary_directory.name)
        cls.asset_hashes_before = cls.hashes(
            REAL_ASSET_DIRECTORY,
            [path.name for path in REAL_ASSET_DIRECTORY.iterdir() if path.is_file()],
        )
        real_build = run_1d.build_1d_case
        with mock.patch.object(
            run_1d,
            "build_1d_case",
            wraps=real_build,
        ) as builder, mock.patch.object(
            run_1d,
            "solve_modes",
            wraps=real_solve_modes,
        ) as solver:
            cls.result = run_1d.run(PARAMETERS_PATH, cls.output, profile="test")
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

    def test_real_triangle_profile_preserves_geometry_and_vector_fem_contract(self):
        # Break caught: replacing the triangle by an area-equivalent proxy,
        # fabricating fields, or omitting any accepted material artifact.
        self.assertEqual(
            {path.name for path in self.output.iterdir()},
            set(self.REQUIRED),
        )
        validate_artifact_inventory(self.output, self.REQUIRED)
        persisted = json.loads(
            (self.output / "1d_results.json").read_text(encoding="utf-8")
        )
        self.assertEqual(persisted, self.result)
        self.assertEqual(persisted["experiment_id"], "1D")
        self.assertEqual(persisted["status"], "test")
        self.assertEqual(persisted["inputs"]["parameter_status"], "implemented")
        self.assertEqual(persisted["inputs"]["profile"], "test")
        self.assertEqual(persisted["inputs"]["requested_mode_count"], 4)
        self.assertEqual(persisted["inputs"]["accepted_mesh_scale"], 2.0)
        self.assertEqual(persisted["inputs"]["accepted_domain_scale"], 0.8)

        geometry = persisted["inputs"]["geometry"]
        self.assertEqual(
            geometry["exact_sharp_vertices_um"],
            [[-0.4, -0.25], [0.4, -0.25], [0.0, 0.25]],
        )
        self.assertEqual(geometry["base_width_um"], 0.8)
        self.assertEqual(geometry["height_um"], 0.5)
        self.assertEqual(geometry["apex_angle_deg"], 77.3196)
        self.assertEqual(geometry["sidewall_base_angle_deg"], 51.3402)
        self.assertEqual(geometry["orientation_deg"], 0.0)
        self.assertEqual(geometry["nominal_corner_radius_um"], 0.0)
        self.assertAlmostEqual(geometry["sharp_area_um2"], 0.200, places=12)
        self.assertAlmostEqual(geometry["rectangle_1c_area_um2"], 0.198, places=12)
        self.assertAlmostEqual(
            geometry["relative_area_difference_percent"],
            100.0 * (0.200 - 0.198) / 0.198,
            places=12,
        )
        self.assertIn("near-area", geometry["comparison_scope"])
        self.assertIn("not", geometry["fabrication_scope"].lower())
        self.assertIn("cornerstone", geometry["fabrication_scope"].lower())

        mesh = persisted["inputs"]["mesh"]
        self.assertGreater(mesh["triangle_count"], 0)
        self.assertGreater(mesh["material_cells"]["core"], 0)
        self.assertGreater(mesh["material_cells"]["cladding"], 0)
        self.assertEqual(mesh["artifact"], "1d_mesh.msh")
        self.assertEqual(mesh["bulk_core_resolution_um"], 0.16)
        self.assertEqual(mesh["core_interface_resolution_um"], 0.05)
        self.assertEqual(mesh["cladding_resolution_um"], 0.40)
        self.assertEqual(
            set(mesh["observed_mesh_size_statistics"]),
            {"core_bulk", "core_interface", "cladding"},
        )
        for name, requested in (
            ("core_bulk", 0.16),
            ("core_interface", 0.05),
            ("cladding", 0.40),
        ):
            statistic = mesh["observed_mesh_size_statistics"][name]
            self.assertEqual(statistic["requested_um"], requested)
            self.assertGreater(statistic["sample_count"], 0)
            self.assertGreater(statistic["minimum_um"], 0.0)
            self.assertGreaterEqual(statistic["maximum_um"], statistic["median_um"])
        self.assertLessEqual(
            mesh["observed_mesh_size_statistics"]["core_interface"]["maximum_um"],
            0.055,
        )
        self.assertEqual(persisted["inputs"]["units"]["electric_field"], "V/m")
        self.assertEqual(persisted["inputs"]["units"]["magnetic_field"], "A/m")
        self.assertEqual(
            persisted["inputs"]["units"]["electric_intensity"],
            "(V/m)^2",
        )
        xmin, ymin, xmax, ymax = mesh["bounds_um"]
        self.assertEqual(
            persisted["source"]["integration_bounds_um"],
            [xmin, xmax, ymin, ymax],
        )

        self.assertGreaterEqual(len(persisted["modes"]), 1)
        self.assertEqual(
            sum(mode["role"] == "principal_quasi_te" for mode in persisted["modes"]),
            1,
        )
        for mode in persisted["modes"]:
            self.assertTrue(mode["classification"]["bound"])
            self.assertIn(mode["classification"]["polarization"], {"TE", "TM"})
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
            self.assertTrue(math.isfinite(mode["classification"]["te_fraction"]))
            self.assertGreater(mode["effective_area_um2"], 0.0)
            self.assertGreaterEqual(mode["core_confinement"], 0.0)
            self.assertLessEqual(mode["core_confinement"], 1.0)
            for value in mode["longitudinal_poynting_w_per_um2"].values():
                self.assertTrue(math.isfinite(value))
            self.assertAlmostEqual(
                mode["integrated_longitudinal_power_w"],
                mode["power_w"]["real"],
                delta=1e-12,
            )

        amplitudes = persisted["source"]["complex_bound_mode_amplitudes"]
        self.assertEqual(len(amplitudes), len(persisted["modes"]))
        self.assertTrue(all(set(amplitude) == {"real", "imag"} for amplitude in amplitudes))
        ledger = persisted["source"]["retained_bound_mode_probability_ledger"]
        self.assertAlmostEqual(
            ledger["guided_probability"]
            + ledger["radiation_or_unrepresented_probability"],
            1.0,
            delta=1e-3,
        )
        self.assertLess(ledger["numerical_closure_error"], 1e-3)
        self.assertTrue(all(gate["passed"] for gate in persisted["acceptance"]))

        with np.load(self.output / "1d_fields.npz", allow_pickle=False) as archive:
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
            self.assertGreater(np.max(np.abs(archive["principal_Ex_real"])), 1e6)
            self.assertGreater(np.max(np.abs(archive["principal_Hy_real"])), 1e3)
            self.assertEqual(FEMWELL_FIELD_TO_SI, np.sqrt(2.0) * 1e6)
            self.assertTrue(np.all(np.isfinite(archive["poynting_z_real"])))
            for source_component in ("source_Ex", "source_Ey", "source_Hx", "source_Hy"):
                self.assertIn(f"{source_component}_real", archive.files)
                self.assertIn(f"{source_component}_imag", archive.files)
        for name in self.REQUIRED:
            if name.endswith(".png"):
                with Image.open(self.output / name) as image:
                    self.assertIn("Experiment 1D", image.info["Description"])

    def test_corner_cases_are_remeshed_and_report_mesh_dependent_fields_honestly(self):
        # Break caught: reusing the sharp mesh, preserving sharp area after
        # rounding, or claiming pointwise corner-field convergence from maxima.
        corner = self.result["sweeps"]["corner_radius_um"]
        cases = corner["cases"]
        self.assertEqual(
            [case["corner_radius_um"] for case in cases],
            [0.0, 0.02, 0.05],
        )
        self.assertEqual(len({case["solve_token"] for case in cases}), 3)
        areas = [case["realized_area_um2"] for case in cases]
        self.assertAlmostEqual(areas[0], 0.200, places=12)
        self.assertEqual(len({round(area, 12) for area in areas}), 3)
        self.assertTrue(all(case["valid_polygon"] for case in cases))
        for case in cases:
            self.assertGreater(case["triangle_count"], 0)
            self.assertGreater(case["material_cells"]["core"], 0)
            self.assertGreater(case["material_cells"]["cladding"], 0)
            self.assertEqual(case["core_interface_resolution_um"], 0.05)
            self.assertTrue(math.isfinite(case["corner_abs_e_max_v_per_m"]))
            self.assertGreater(case["corner_abs_e_max_v_per_m"], 1e6)
            self.assertTrue(math.isfinite(case["signed_corner_ex_v_per_m"]))
            self.assertTrue(math.isfinite(case["signed_corner_poynting_w_per_um2"]))
            self.assertGreaterEqual(case["tracking"]["overlap"], 0.80)
            quality = case["projection_quality"]
            self.assertGreaterEqual(quality["reference_retained_power"], 0.80)
            self.assertGreaterEqual(quality["assigned_retained_power"], 0.80)
            self.assertAlmostEqual(quality["normalized_reference_power"], 1.0, places=12)
            self.assertAlmostEqual(quality["normalized_assigned_power"], 1.0, places=12)
            self.assertTrue(quality["passed"])
        self.assertEqual(corner["pointwise_convergence_status"], "not_claimed")
        self.assertIn("mesh-dependent", corner["limitation"])
        self.assertNotIn("converged", corner["pointwise_convergence_status"])

    def test_exact_grids_and_rebuild_reuse_policies_are_observable(self):
        # Break caught: changing a frozen grid, reusing device/corner modes,
        # or rebuilding the accepted basis for a source-only offset sweep.
        np.testing.assert_array_equal(
            run_1d.PRODUCTION_RELATIVE_FREQUENCIES,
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
        self.assertEqual(run_1d.PRODUCTION_SWEEPS["base_width_um"], (0.70, 0.80, 0.90))
        self.assertEqual(run_1d.PRODUCTION_SWEEPS["height_um"], (0.40, 0.50, 0.60))
        self.assertEqual(run_1d.PRODUCTION_SWEEPS["orientation_deg"], (-10.0, 0.0, 10.0))
        self.assertEqual(run_1d.PRODUCTION_SWEEPS["source_offset_x_um"], (-0.25, 0.0, 0.25))
        self.assertEqual(run_1d.PRODUCTION_SWEEPS["corner_radius_um"], (0.0, 0.02, 0.05))
        self.assertEqual(run_1d.PRODUCTION_MESH_SCALES, (1.50, 1.00, 0.75))
        self.assertEqual(run_1d.PRODUCTION_DOMAIN_SCALES, (0.80, 1.00, 1.25))

        sweeps = self.result["sweeps"]
        self.assertEqual(
            set(sweeps),
            {
                "base_width_um",
                "height_um",
                "orientation_deg",
                "source_offset_x_um",
                "corner_radius_um",
            },
        )
        for name in ("base_width_um", "height_um", "orientation_deg"):
            sweep = sweeps[name]
            self.assertEqual(sweep["basis_policy"], "mesh_and_modes_rebuilt")
            self.assertEqual(len(sweep["points"]), 2)
            self.assertEqual(len({point["solve_token"] for point in sweep["points"]}), 2)
            self.assertTrue(all(point["solve_token"] != "accepted" for point in sweep["points"]))
            self.assertTrue(all(point["tracking"]["overlap"] >= 0.80 for point in sweep["points"]))
        corner_sweep = sweeps["corner_radius_um"]
        self.assertEqual(corner_sweep["basis_policy"], "mesh_and_modes_rebuilt")
        self.assertEqual(corner_sweep["values"], [0.0, 0.02, 0.05])
        self.assertEqual(len(corner_sweep["points"]), 3)
        offset_sweep = sweeps["source_offset_x_um"]
        self.assertEqual(offset_sweep["basis_policy"], "accepted_modal_basis_reused")
        self.assertEqual(len(offset_sweep["points"]), 2)
        self.assertTrue(all(point["solve_token"] == "accepted" for point in offset_sweep["points"]))

        # accepted 1 + mesh 2 + domain 2 + rebuilt base/height/orientation 6
        # + independently remeshed corner cases 3. Source/carrier reuse accepted.
        self.assertEqual(len(self.build_calls), 14)
        self.assertEqual(self.solve_call_count, 14)
        spectral = self.result["source"]["spectral_response"]
        self.assertEqual(spectral["rebuilt_case_count"], 0)
        self.assertEqual(spectral["solve_tokens"], ["accepted"])
        self.assertEqual(
            spectral["basis_policies"],
            ["accepted_modal_basis_reused"],
        )

    def test_orthogonal_bound_channel_is_retained_when_present(self):
        # Break caught: projecting only onto quasi-TE modes and relabelling an
        # omitted bound orthogonal-polarization contribution as radiation.
        polarizations = [
            mode["classification"]["polarization"] for mode in self.result["modes"]
        ]
        self.assertIn("TE", polarizations)
        amplitudes = self.result["source"]["complex_bound_mode_amplitudes"]
        self.assertEqual(len(amplitudes), len(polarizations))
        if "TM" in polarizations:
            tm_probabilities = [
                amplitude["real"] ** 2 + amplitude["imag"] ** 2
                for amplitude, polarization in zip(amplitudes, polarizations, strict=True)
                if polarization == "TM"
            ]
            self.assertTrue(tm_probabilities)
            self.assertTrue(all(math.isfinite(value) for value in tm_probabilities))

    def test_point_seven_nine_tracking_is_rejected_and_prior_inventory_preserved(self):
        # Break caught: trusting stale metadata instead of the numerical full-
        # vector overlap, or replacing accepted bytes before gates pass.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task8-1d-prior-",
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
            with mock.patch.object(run_1d, "track_modes", return_value=(injected,)):
                with self.assertRaisesRegex(ConvergenceError, "tracked_overlap.*0.79"):
                    run_1d.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(before, self.hashes(output, self.REQUIRED))
            self.assertEqual({path.name for path in output.iterdir()}, set(self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)

    def test_point_seven_nine_projection_retained_power_is_rejected_before_publication(self):
        # Break caught: normalizing an almost-empty common-basis projection can
        # manufacture a large overlap even though the interpolation retained
        # too little physical vector power to support a tracking claim.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task8-1d-projection-quality-",
        ) as directory:
            output = Path(directory)
            with mock.patch.object(
                run_1d,
                "_common_basis_self_power",
                return_value=0.79,
            ):
                with self.assertRaisesRegex(
                    ConvergenceError,
                    "projection_retained_power.*0.79",
                ):
                    run_1d.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(list(output.iterdir()), [])

    def test_order_spot_check_requires_equal_medium_nominal_scales(self):
        # Break caught: comparing order 2 medium/nominal to fine order 1.
        order_one = {
            "mesh_scale": 1.0,
            "domain_scale": 1.0,
            "order": 1,
            "mesh_build": SimpleNamespace(triangle_count=800),
        }
        order_two = {
            "mesh_scale": 1.0,
            "domain_scale": 1.0,
            "order": 2,
            "mesh_build": SimpleNamespace(triangle_count=800),
        }
        mode_one = SimpleNamespace(
            n_eff=1.50 + 0.0j,
            power_error=1e-15,
            algebraic_residual=1e-14,
        )
        mode_two = SimpleNamespace(
            n_eff=1.5002 + 0.0j,
            power_error=2e-15,
            algebraic_residual=2e-14,
        )
        points, decision = run_1d._order_sensitivity(
            order_one, mode_one, order_two, mode_two
        )
        self.assertEqual([point["mesh_scale"] for point in points], [1.0, 1.0])
        self.assertEqual([point["domain_scale"] for point in points], [1.0, 1.0])
        self.assertEqual([point["order"] for point in points], [1, 2])
        self.assertAlmostEqual(decision.value, 0.0002, places=12)
        with self.assertRaisesRegex(ValueError, "matching mesh and domain scales"):
            run_1d._order_sensitivity(
                dict(order_one, mesh_scale=0.75),
                mode_one,
                order_two,
                mode_two,
            )

    def test_unsupported_inputs_and_nonexact_counts_fail_before_temporary_work(self):
        # Break caught: silently ignoring a changed frozen model or coercing
        # floats/strings/bools into count-valued solver controls.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        mutations = (
            ("apex", "geometry", "apex_angle", 76.0, "apex_angle.*77.3196"),
            ("sidewall", "geometry", "sidewall_angle", 50.0, "sidewall_angle.*51.3402"),
            ("vertices", "geometry", "exact_vertices", [[-0.5, -0.25], [0.5, -0.25], [0.0, 0.25]], "exact_vertices"),
            ("dispersion", "materials", "material_dispersion_model", "sellmeier", "nondispersive"),
            ("absorption", "materials", "absorption_imag_epsilon", 0.01, "zero absorption"),
            ("layered", "materials", "substrate_index", 1.45, "uniform cladding"),
            ("PML", "numerical", "pml_thickness", 0.1, "zero PML"),
            ("tolerance", "numerical", "eigensolver_tolerance", 1e-7, "1e-8"),
            ("float order", "numerical", "mesh_order", 1.0, "mesh_order.*exact integer 1"),
            ("string modes", "numerical", "requested_mode_count", "6", "requested_mode_count.*exact integer 6"),
            ("fractional samples", "numerical", "spectral_samples", 9.5, "spectral_samples.*exact integer 9"),
        )
        for label, section, name, value, message in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task8-1d-invalid-",
            ) as directory:
                root = Path(directory)
                parameters = json.loads(json.dumps(baseline))
                parameters[section][name]["value"] = value
                changed_path = root / "parameters.json"
                changed_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_1d.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ), mock.patch.object(
                    run_1d,
                    "build_1d_case",
                    side_effect=AssertionError("case building was reached"),
                ):
                    with self.assertRaisesRegex(ValueError, message):
                        run_1d.run(changed_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])

    def test_complete_frozen_external_contract_is_rejected_before_any_work(self):
        # Break caught: a modified solver/status/unit or a finite but unsupported
        # scientific baseline reaches temporary work because only a subset of
        # the frozen record was preflighted by the experiment driver.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        mutations = []

        def changed(label, mutate):
            record = json.loads(json.dumps(baseline))
            mutate(record)
            mutations.append((label, record))

        changed("solver name", lambda record: record["solver"].__setitem__("name", "comsol"))
        changed(
            "solver version",
            lambda record: record["solver"]["version"].__setitem__("femwell", "9.9.9"),
        )
        changed("status", lambda record: record.__setitem__("status", "smoke-test"))
        changed("title", lambda record: record.__setitem__("title", "changed triangle"))
        changed(
            "selection status",
            lambda record: record["source"]["waist_x"].__setitem__("selection_status", "selected"),
        )
        changed(
            "zero bandwidth",
            lambda record: record["source"]["spectral_bandwidth"].__setitem__("value", 0.0),
        )
        changed(
            "zero Jones vector",
            lambda record: (
                record["source"]["jones_x"].__setitem__("value", "0+0j"),
                record["source"]["jones_y"].__setitem__("value", "0+0j"),
            ),
        )

        exact_value_mutations = (
            ("base width", "geometry", "base_width", 0.81),
            ("height", "geometry", "height", 0.51),
            ("orientation", "geometry", "orientation_angle", 1.0),
            ("corner radius", "geometry", "corner_radius", 0.01),
            ("core index", "materials", "core_index", 2.01),
            ("cladding index", "materials", "cladding_index", 1.45),
            ("wavelength", "wavelength", "vacuum_wavelength", 1.56),
            ("waist x", "source", "waist_x", 0.46),
            ("waist y", "source", "waist_y", 0.31),
            ("source offset x", "source", "offset_x", 0.01),
            ("source offset y", "source", "offset_y", 0.01),
            ("Jones x", "source", "jones_x", "0.9+0j"),
            ("relative phase", "source", "relative_phase", 0.1),
            ("bandwidth", "source", "spectral_bandwidth", 1.0e12),
            ("bulk mesh", "numerical", "bulk_mesh_size", 0.16),
            ("corner mesh", "numerical", "corner_refinement_size", 0.03),
            ("cladding mesh", "numerical", "cladding_mesh_size", 0.21),
            ("domain width", "numerical", "domain_width", 4.1),
            ("domain height", "numerical", "domain_height", 4.1),
            ("search center", "numerical", "eigenvalue_search_center", 1.71),
        )
        for label, section, name, value in exact_value_mutations:
            changed(
                label,
                lambda record, section=section, name=name, value=value: record[section][name].__setitem__("value", value),
            )

        for section, quantities in baseline.items():
            if not isinstance(quantities, dict):
                continue
            for name, quantity in quantities.items():
                if not isinstance(quantity, dict) or "unit" not in quantity:
                    continue
                changed(
                    f"unit {section}.{name}",
                    lambda record, section=section, name=name: record[section][name].__setitem__("unit", "wrong-unit"),
                )

        for label, parameters in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task8-1d-frozen-contract-",
            ) as directory:
                root = Path(directory)
                changed_path = root / "parameters.json"
                changed_path.write_text(json.dumps(parameters), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_1d.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ), mock.patch.object(
                    run_1d,
                    "build_1d_case",
                    side_effect=AssertionError("case building was reached"),
                ), mock.patch.object(
                    run_1d,
                    "solve_modes",
                    side_effect=AssertionError("solver was reached"),
                ):
                    with self.assertRaises(ValueError):
                        run_1d.run(changed_path, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])

    def test_build_api_order_requires_an_exact_integer_before_meshing(self):
        # Break caught: Python equality lets True and 1.0 pass membership in
        # {1, 2}, changing the direct driver API's finite-element order type.
        record = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for invalid_order in (True, 1.0, False, 2.0):
            with self.subTest(order=invalid_order), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT,
                prefix="task8-1d-order-type-",
            ) as directory, mock.patch.object(
                run_1d,
                "build_waveguide_mesh",
                side_effect=AssertionError("meshing was reached"),
            ):
                with self.assertRaisesRegex(ValueError, "order.*exact integer"):
                    run_1d.build_1d_case(
                        record,
                        corner_radius_um=0.0,
                        mesh_scale=2.0,
                        domain_scale=0.8,
                        order=invalid_order,
                        candidate_mode_count=4,
                        work_dir=Path(directory),
                    )

    def test_unrepresented_probability_is_not_propagation_loss(self):
        # Break caught: turning incomplete retained-basis probability into a
        # uniform-guide propagation-loss claim.
        for invalid_value in ("radiation_or_unrepresented_probability", 0.1):
            with self.subTest(invalid_value=invalid_value):
                invalid = json.loads(json.dumps(self.result))
                invalid["source"]["propagation_loss"] = invalid_value
                with self.assertRaisesRegex(ValueError, "not propagation loss"):
                    run_1d.validate_1d_result_semantics(invalid)
        run_1d.validate_1d_result_semantics(self.result)
        self.assertNotIn("propagation_loss", self.result["source"])
        self.assertIn(
            "not propagation loss",
            self.result["source"][
                "retained_bound_mode_probability_ledger_interpretation"
            ],
        )

    def test_real_assets_and_frozen_parameter_status_remain_untouched(self):
        # Break caught: publishing test output or changing the accepted record.
        self.assertEqual(self.asset_hashes_before, self.asset_hashes_after)
        self.assertEqual(set(self.asset_hashes_after), {"README.md", *self.REQUIRED})
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(parameters["status"], "implemented")


if __name__ == "__main__":
    import unittest

    unittest.main()
