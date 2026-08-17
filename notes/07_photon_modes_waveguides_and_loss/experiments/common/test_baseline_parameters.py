from copy import deepcopy
from pathlib import Path
import math
import unittest

try:
    from experiments.common.parameter_schema import (
        ParameterRecordError,
        load_parameter_record,
        validate_accepted_baseline_physics,
        validate_parameter_record,
    )
except ModuleNotFoundError as error:
    if error.name != "experiments":
        raise
    from common.parameter_schema import (
        ParameterRecordError,
        load_parameter_record,
        validate_accepted_baseline_physics,
        validate_parameter_record,
    )


EXPERIMENTS_ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATHS = {
    "1B": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab" / "baseline_parameters.json",
    "1C": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "rectangular" / "baseline_parameters.json",
    "1D": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "triangular" / "baseline_parameters.json",
    "2A": EXPERIMENTS_ROOT / "ch02_two_waveguides" / "uniform_pair" / "baseline_parameters.json",
}
SOLVERS = {
    "1B": {"name": "analytic-and-scikit-fem", "version": {"scipy": "1.18.0", "scikit-fem": "12.0.2"}},
    "1C": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
    "1D": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
    "2A": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
}


FROZEN_VALUES = {
    "1B": {
        "geometry": {"half_width": 0.25},
        "materials": {"core_index": 2.0, "cladding_index": 1.44},
        "wavelength": {"vacuum_wavelength": 1.55},
        "source": {"gaussian_width": 0.40, "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
        "numerical": {"domain_half_width": 4.0, "grid_spacing": 0.0025, "quadrature_order": 8, "root_tolerance": 1e-12, "spectral_samples": 9},
    },
    "1C": {
        "geometry": {"width": 0.66, "height": 0.30, "corner_radius": 0.0, "sidewall_angle": 90.0},
        "materials": {"core_index": 2.0, "upper_cladding_index": 1.44, "lower_cladding_index": 1.44, "substrate_index": 1.44},
        "wavelength": {"vacuum_wavelength": 1.55},
        "source": {"waist_x": 0.45, "waist_y": 0.30, "jones_x": "1+0j", "jones_y": "0+0j", "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
        "numerical": {"mesh_order": 1, "mesh_size": 0.06, "corner_refinement_size": 0.03, "cladding_mesh_size": 0.20, "domain_width": 4.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 6, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
    },
    "1D": {
        "geometry": {"base_width": 0.80, "height": 0.50, "apex_angle": 77.3196, "sidewall_angle": 51.3402, "orientation_angle": 0.0, "corner_radius": 0.0, "exact_vertices": [[-0.4, -0.25], [0.4, -0.25], [0.0, 0.25]]},
        "materials": {"core_index": 2.0, "cladding_index": 1.44, "substrate_index": 1.44},
        "wavelength": {"vacuum_wavelength": 1.55},
        "source": {"waist_x": 0.45, "waist_y": 0.30, "jones_x": "1+0j", "jones_y": "0+0j", "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
        "numerical": {"mesh_order": 1, "bulk_mesh_size": 0.08, "corner_refinement_size": 0.025, "cladding_mesh_size": 0.20, "domain_width": 4.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 6, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
    },
    "2A": {
        "geometry": {"guide_a_experiment": "1C", "guide_b_experiment": "1C", "edge_gap": 0.30, "lateral_offset": 0.0, "vertical_offset": 0.0, "orientation_difference": 0.0, "width_mismatch": 0.0, "height_mismatch": 0.0},
        "materials": {"guide_a_material_model": "SiN/SiO2", "guide_b_material_model": "SiN/SiO2", "index_mismatch": 0.0},
        "wavelength": {"vacuum_wavelength": 1.55},
        "source": {"excited_guide": "A", "guide_a_amplitude": "1+0j", "guide_b_amplitude": "0+0j", "relative_phase": 0.0, "polarization": "quasi-TE", "spectral_bandwidth": 1.215259e12},
        "numerical": {"mesh_order": 1, "core_mesh_size": 0.06, "gap_mesh_size": 0.03, "cladding_mesh_size": 0.20, "domain_width": 5.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 8, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
    },
}


class BaselineParameterTest(unittest.TestCase):
    def test_all_baselines_freeze_the_approved_input_values(self):
        for experiment_id, expected_sections in FROZEN_VALUES.items():
            with self.subTest(experiment_id=experiment_id):
                record = load_parameter_record(BASELINE_PATHS[experiment_id])
                self.assertEqual(record["status"], "implemented")
                self.assertEqual(record["solver"], SOLVERS[experiment_id])
                for section_name, expected_quantities in expected_sections.items():
                    for quantity_name, expected_value in expected_quantities.items():
                        self.assertEqual(
                            record[section_name][quantity_name]["value"],
                            expected_value,
                            (experiment_id, section_name, quantity_name),
                        )

    def test_frozen_baselines_have_no_unselected_values(self):
        for experiment_id, path in BASELINE_PATHS.items():
            with self.subTest(experiment_id=experiment_id):
                record = load_parameter_record(path)
                for section_name in ("geometry", "materials", "wavelength", "source", "numerical"):
                    for quantity_name, quantity in record[section_name].items():
                        self.assertIsNotNone(quantity["value"], (experiment_id, section_name, quantity_name))

    def test_invalid_physical_or_solver_inputs_are_rejected(self):
        baseline = load_parameter_record(BASELINE_PATHS["1C"])
        cases = (
            ("non-finite number", "geometry", "width", math.nan),
            ("malformed Jones value", "source", "jones_x", "not-a-complex-amplitude"),
            ("negative width", "geometry", "width", -0.66),
            ("zero domain width", "numerical", "domain_width", 0.0),
            ("negative domain width", "numerical", "domain_width", -4.0),
            ("zero domain height", "numerical", "domain_height", 0.0),
            ("negative domain height", "numerical", "domain_height", -4.0),
            ("inverted indices", "materials", "core_index", 1.44),
            ("nonzero PML", "numerical", "pml_thickness", 0.01, validate_accepted_baseline_physics),
            ("unsupported mesh order", "numerical", "mesh_order", 3, validate_accepted_baseline_physics),
        )
        for case in cases:
            label, section_name, quantity_name, invalid_value, *validator = case
            with self.subTest(label=label):
                record = deepcopy(baseline)
                record[section_name][quantity_name]["value"] = invalid_value
                with self.assertRaises(ParameterRecordError):
                    (validator[0] if validator else validate_parameter_record)(record)

    def test_implemented_record_cannot_leave_a_baseline_quantity_unselected(self):
        record = deepcopy(load_parameter_record(BASELINE_PATHS["1B"]))
        record["status"] = "implemented"
        record["numerical"]["grid_spacing"]["value"] = None
        record["numerical"]["grid_spacing"]["selection_status"] = "unselected"

        with self.assertRaises(ParameterRecordError):
            validate_parameter_record(record)


if __name__ == "__main__":
    unittest.main()
