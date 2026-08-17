from pathlib import Path
from copy import deepcopy
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common.parameter_schema import load_parameter_record


NOTES_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
REQUIRED_STAGES = (
    "Stage 1 — Present the complete equation and conditions",
    "Stage 2 — Solve and calculate the allowed modes",
    "Stage 3 — Define the photon and calculate its amplitudes",
    "Stage 4 — Generate the required pictures",
    "Stage 5 — Study parameters and determine function",
)
CASES = (
    ("ch01_single_waveguide/slab", "1B"),
    ("ch01_single_waveguide/rectangular", "1C"),
    ("ch01_single_waveguide/triangular", "1D"),
    ("ch02_two_waveguides/uniform_pair", "2A"),
)
ASSET_INVENTORIES = {
    "ch01/slab": {
        "1b_allowed_modes.png",
        "1b_convergence.png",
        "1b_fields.npz",
        "1b_geometry.png",
        "1b_parameter_sweeps.png",
        "1b_photon_projection.png",
        "1b_results.json",
        "1b_spatial_amplitude.png",
    },
    "ch01/rectangular": {
        "1c_convergence.png",
        "1c_fields.npz",
        "1c_geometry.png",
        "1c_intensity_poynting.png",
        "1c_mesh.msh",
        "1c_mode_components.png",
        "1c_parameter_sweeps.png",
        "1c_photon_projection.png",
        "1c_results.json",
    },
    "ch01/triangular": {
        "1d_convergence.png",
        "1d_corner_parameter_sweeps.png",
        "1d_fields.npz",
        "1d_geometry.png",
        "1d_intensity_poynting.png",
        "1d_mesh.msh",
        "1d_mode_components.png",
        "1d_photon_projection.png",
        "1d_results.json",
    },
    "ch02/uniform_pair": {
        "2a_convergence.png",
        "2a_fields.npz",
        "2a_gap_wavelength_sweeps.png",
        "2a_geometry.png",
        "2a_global_supermodes.png",
        "2a_localized_basis.png",
        "2a_mesh.msh",
        "2a_results.json",
        "2a_transfer.png",
    },
}
RECORD_CONTRACTS = {
    "1B": {
        "solver": {"name": "analytic-and-scikit-fem", "version": {"scipy": "1.18.0", "scikit-fem": "12.0.2"}},
        "sections": {
            "geometry": {"half_width": "um"},
            "materials": {
                "core_index": "1", "cladding_index": "1",
                "material_dispersion_model": "label", "absorption_imag_epsilon": "1",
            },
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {
                "polarization": "label", "gaussian_width": "um", "lateral_offset": "um",
                "relative_phase": "rad", "spectral_bandwidth": "rad/s",
            },
            "numerical": {
                "domain_half_width": "um", "grid_spacing": "um",
                "quadrature_order": "count", "root_tolerance": "1", "spectral_samples": "count",
            },
        },
        "outputs": {
            "V", "mode_count", "parity", "cutoff", "beta", "effective_index", "group_index",
            "complex_mode_fields", "complex_overlap", "spectral_amplitude", "guided_probability",
            "radiation_residual", "material_absorption", "reconstructed_space_time_amplitude",
            "convergence_records",
        },
    },
    "1C": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"width": "um", "height": "um", "aspect_ratio": "1", "corner_radius": "um", "sidewall_angle": "deg"},
            "materials": {"core_index": "1", "upper_cladding_index": "1", "lower_cladding_index": "1", "substrate_index": "1", "material_dispersion_model": "label", "anisotropy_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"waist_x": "um", "waist_y": "um", "offset_x": "um", "offset_y": "um", "jones_x": "complex-amplitude", "jones_y": "complex-amplitude", "relative_phase": "rad", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "mesh_size": "um", "corner_refinement_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"V", "mode_count", "beta", "effective_index", "complex_mode_fields", "complex_overlap", "guided_probability", "convergence_records", "group_index", "polarization_fraction", "effective_area", "confinement", "longitudinal_poynting_flux"},
    },
    "1D": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"base_width": "um", "height": "um", "apex_angle": "deg", "sidewall_angle": "deg", "orientation_angle": "deg", "corner_radius": "um", "exact_vertices": "coordinate-list"},
            "materials": {"core_index": "1", "cladding_index": "1", "substrate_index": "1", "material_dispersion_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"waist_x": "um", "waist_y": "um", "offset_x": "um", "offset_y": "um", "jones_x": "complex-amplitude", "jones_y": "complex-amplitude", "relative_phase": "rad", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "bulk_mesh_size": "um", "corner_refinement_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"V", "mode_count", "beta", "effective_index", "complex_mode_fields", "complex_overlap", "guided_probability", "convergence_records", "group_index", "polarization_fraction", "effective_area", "confinement", "longitudinal_poynting_flux", "corner_field_convergence", "symmetry_classification"},
    },
    "2A": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"guide_a_experiment": "experiment-id", "guide_b_experiment": "experiment-id", "edge_gap": "um", "lateral_offset": "um", "vertical_offset": "um", "orientation_difference": "deg", "width_mismatch": "um", "height_mismatch": "um"},
            "materials": {"guide_a_material_model": "label", "guide_b_material_model": "label", "index_mismatch": "1", "material_dispersion_model": "label", "anisotropy_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"excited_guide": "label", "guide_a_amplitude": "complex-amplitude", "guide_b_amplitude": "complex-amplitude", "relative_phase": "rad", "polarization": "label", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "core_mesh_size": "um", "gap_mesh_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"isolated_mode_data", "global_supermode_fields", "beta_plus", "beta_minus", "delta_beta", "kappa", "detuning", "maximum_transfer", "length_50_50", "length_transfer", "localized_complex_amplitudes", "convergence_records", "global_mode_classification", "global_propagation_constants", "gram_matrix", "projected_beta_matrix", "onsite_beta_a", "onsite_beta_b", "generalized_rabi_frequency", "isolated_to_onsite_discrepancy", "basis_validity_residual", "localized_basis_transformation", "group_response", "dispersion_bandwidth", "desired_guide_power", "unwanted_guided_power", "leaky_radiative_power", "absorption", "numerical_residual"},
    },
}


class EnvironmentStructureTest(unittest.TestCase):
    def test_authoritative_notes_remain_at_root(self):
        self.assertTrue((NOTES_ROOT / "notes.md").is_file())
        self.assertTrue((NOTES_ROOT / "notes_experiment.md").is_file())

    def test_environment_declarations_exist(self):
        for relative in (
            "README.md",
            "environment/README.md",
            "environment/requirements-win.txt",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_file(), relative)

    def test_direct_dependencies_are_declared(self):
        text = (EXPERIMENTS_ROOT / "environment/requirements-win.txt").read_text(
            encoding="utf-8"
        ).lower()
        for name in (
            "numpy", "scipy", "matplotlib", "pillow", "shapely",
            "gmsh", "meshio", "scikit-fem", "femwell", "pytest",
        ):
            self.assertIn(name, text)

    def test_setup_script_bootstraps_only_a_safe_local_environment(self):
        """Reject setup code that can bypass the local-environment safeguards."""
        text = (EXPERIMENTS_ROOT / "environment/setup_environment.ps1").read_text(
            encoding="utf-8"
        )
        for required in (
            "$PSScriptRoot",
            ".venv",
            "-m venv",
            "requirements-win.txt",
            "requirements-win.lock",
            "verify_environment.py",
            "Start-Transcript",
            "$ErrorActionPreference = 'Stop'",
            "Assert-NotReparsePoint",
            "$NotesPrefix",
            "StartsWith",
            "try {",
            "finally {",
            "Stop-Transcript",
            "[guid]::NewGuid()",
            "[switch]$RefreshLock",
            "setup-output-",
            "Tee-Object",
            "Select-RequirementsFile",
        ):
            self.assertIn(required, text)
        self.assertIn(
            "$BootstrapPython = 'C:\\Users\\29440\\.cache\\codex-runtimes"
            "\\codex-primary-runtime\\dependencies\\python\\python.exe'",
            text,
        )
        self.assertGreaterEqual(text.count("& $VenvPython -m pip"), 3)
        self.assertNotIn("& $BootstrapPython -m pip", text)
        self.assertGreaterEqual(text.count("$LASTEXITCODE"), 1)
        self.assertNotIn("Start-Transcript -LiteralPath $TranscriptPath -Force", text)
        for forbidden in ("--user", "Remove-Item", "wsl"):
            self.assertNotIn(forbidden, text)

    def _assert_record_contract(self, record, experiment_id):
        contract = RECORD_CONTRACTS[experiment_id]
        self.assertEqual(
            set(record),
            {"experiment_id", "title", "status", "solver", "geometry", "materials", "wavelength", "source", "numerical", "requested_outputs"},
        )
        self.assertEqual(record["experiment_id"], experiment_id)
        self.assertEqual(record["status"], "implemented")
        self.assertEqual(record["solver"], contract["solver"])
        for section_name, expected_inventory in contract["sections"].items():
            section = record[section_name]
            self.assertEqual(
                {name: quantity["unit"] for name, quantity in section.items()},
                expected_inventory,
                (experiment_id, section_name),
            )
        self.assertEqual(set(record["requested_outputs"]), contract["outputs"])
        self.assertEqual(len(record["requested_outputs"]), len(contract["outputs"]))
        if experiment_id == "1B":
            self.assertEqual(record["materials"]["absorption_imag_epsilon"], {"value": 0.0, "unit": "1"})

    def test_implemented_source_and_asset_directories_exist(self):
        for relative in (
            "ch01_single_waveguide/slab",
            "ch01_single_waveguide/rectangular",
            "ch01_single_waveguide/triangular",
            "ch02_two_waveguides/uniform_pair",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_dir(), relative)
        for relative in (
            "ch01/slab/README.md",
            "ch01/rectangular/README.md",
            "ch01/triangular/README.md",
            "ch02/uniform_pair/README.md",
        ):
            self.assertTrue(
                (NOTES_ROOT / "assets" / "experiments" / relative).is_file(),
                relative,
            )

    def test_implemented_experiment_records_and_sources_are_complete(self):
        for relative, experiment_id in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self._assert_record_contract(record, experiment_id)

            text = (experiment_dir / "README.md").read_text(encoding="utf-8")
            positions = [text.index(stage) for stage in REQUIRED_STAGES]
            self.assertEqual(positions, sorted(positions))

    def _assert_source_inventory(self, experiment_dir):
        allowed_paths = {".gitkeep", "README.md", "baseline_parameters.json"}
        if experiment_dir.resolve() == (EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab").resolve():
            allowed_paths.update(
                {
                    "__init__.py",
                    "slab_analytic.py",
                    "run_1b.py",
                    "test_slab_analytic.py",
                    "test_run_1b.py",
                }
            )
        if experiment_dir.resolve() == (EXPERIMENTS_ROOT / "ch01_single_waveguide" / "rectangular").resolve():
            allowed_paths.update(
                {
                    "__init__.py",
                    "run_1c.py",
                    "test_run_1c.py",
                }
            )
        if experiment_dir.resolve() == (EXPERIMENTS_ROOT / "ch01_single_waveguide" / "triangular").resolve():
            allowed_paths.update(
                {
                    "__init__.py",
                    "run_1d.py",
                    "test_run_1d.py",
                }
            )
        if experiment_dir.resolve() == (EXPERIMENTS_ROOT / "ch02_two_waveguides" / "uniform_pair").resolve():
            allowed_paths.update(
                {
                    "__init__.py",
                    "run_2a.py",
                    "test_run_2a.py",
                }
            )
        descendants = [
            path
            for path in experiment_dir.rglob("*")
            if "__pycache__" not in path.relative_to(experiment_dir).parts
        ]
        relative_paths = {
            path.relative_to(experiment_dir).as_posix() for path in descendants
        }
        descendant_directories = {
            path.relative_to(experiment_dir).as_posix()
            for path in descendants
            if path.is_dir()
        }
        self.assertFalse(descendant_directories, (experiment_dir, descendant_directories))
        self.assertTrue(relative_paths.issubset(allowed_paths), (experiment_dir, relative_paths))
        return relative_paths

    def test_implemented_directories_contain_only_declared_sources(self):
        """Keep accepted result artifacts out of the source directories."""
        for relative, _ in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            files = self._assert_source_inventory(experiment_dir)
            self.assertTrue(files, relative)
            self.assertFalse(
                any("result" in name.lower() for name in files), (relative, files)
            )
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self.assertEqual(record["status"], "implemented", relative)

    def test_source_inventory_rejects_nested_result_artifacts(self):
        """Reject a nested results tree before it can evade the source guard."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            experiment_dir = Path(temporary_directory)
            results_dir = experiment_dir / "results"
            results_dir.mkdir()
            (results_dir / "artifact.json").write_text("{}\n", encoding="utf-8")

            with self.assertRaises(AssertionError):
                self._assert_source_inventory(experiment_dir)

    def _assert_asset_inventory(self, asset_dir, material_files):
        descendants = list(asset_dir.rglob("*"))
        relative_paths = {
            path.relative_to(asset_dir).as_posix() for path in descendants
        }
        self.assertEqual(
            relative_paths,
            {"README.md", *material_files},
            (asset_dir, relative_paths),
        )

    def test_implemented_asset_directories_have_exact_accepted_inventories(self):
        for relative, material_files in ASSET_INVENTORIES.items():
            self._assert_asset_inventory(
                NOTES_ROOT / "assets" / "experiments" / relative,
                material_files,
            )

    def test_record_contract_rejects_missing_required_output(self):
        record = load_parameter_record(
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab" / "baseline_parameters.json"
        )
        record = deepcopy(record)
        record["requested_outputs"].remove("beta")

        with self.assertRaises(AssertionError):
            self._assert_record_contract(record, "1B")

    def test_record_contract_rejects_missing_required_field(self):
        record = load_parameter_record(
            EXPERIMENTS_ROOT / "ch02_two_waveguides" / "uniform_pair" / "baseline_parameters.json"
        )
        record = deepcopy(record)
        del record["numerical"]["gap_mesh_size"]

        with self.assertRaises(AssertionError):
            self._assert_record_contract(record, "2A")

    def test_record_contract_rejects_status_regression(self):
        record = load_parameter_record(
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab" / "baseline_parameters.json"
        )
        record = deepcopy(record)
        record["status"] = "planned"

        with self.assertRaises(AssertionError):
            self._assert_record_contract(record, "1B")

    def test_implemented_asset_inventory_rejects_nested_result_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            asset_dir = Path(temporary_directory)
            nested = asset_dir / "results"
            nested.mkdir()
            (nested / "artifact.json").write_text("{}\n", encoding="utf-8")
            (asset_dir / "README.md").write_text("placeholder\n", encoding="utf-8")

            with self.assertRaises(AssertionError):
                self._assert_asset_inventory(asset_dir, set())

    def test_implemented_asset_inventory_rejects_extra_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            asset_dir = Path(temporary_directory)
            (asset_dir / "README.md").write_text("placeholder\n", encoding="utf-8")
            (asset_dir / "unexpected.txt").write_text("extra\n", encoding="utf-8")

            with self.assertRaises(AssertionError):
                self._assert_asset_inventory(asset_dir, set())


if __name__ == "__main__":
    unittest.main()
