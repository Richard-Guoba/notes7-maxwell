# Task 4 review package

Base: approved working tree after Task 3.
Head: current working tree after Task 4.

## File: notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py

```python
from pathlib import Path
import sys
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

    def test_planned_source_and_asset_directories_exist(self):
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

    def test_planned_experiment_records_and_scaffolds_are_complete(self):
        for relative, experiment_id in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self.assertEqual(record["experiment_id"], experiment_id)
            self.assertEqual(record["status"], "planned")

            text = (experiment_dir / "README.md").read_text(encoding="utf-8")
            positions = [text.index(stage) for stage in REQUIRED_STAGES]
            self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/README.md

```markdown
# Experiment 1B — symmetric slab validation

See the [five-stage experiment specification](../../../notes_experiment.md).

Status: planned

## Stage 1 — Present the complete equation and conditions

State the slab equation and dielectric interfaces for the declared baseline.

## Stage 2 — Solve and calculate the allowed modes

Solve the analytic TE/TM characteristic roots and enumerate the allowed modes.

## Stage 3 — Define the photon and calculate its amplitudes

Project the Gaussian source onto the normalized modes.

## Stage 4 — Generate the required pictures

Generate signed mode, source-overlay, and convergence figures.

## Stage 5 — Study parameters and determine function

Plan width, index, wavelength, source, and numerical-control sweeps.

No experiment result is claimed by this scaffold.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/baseline_parameters.json

```json
{
  "experiment_id": "1B",
  "title": "symmetric slab validation",
  "status": "planned",
  "solver": {
    "name": "analytic-and-femwell",
    "version": "not-installed"
  },
  "geometry": {
    "half_width": {"value": 0.25, "unit": "um"}
  },
  "materials": {
    "core_index": {"value": 2.0, "unit": "1"},
    "cladding_index": {"value": 1.44, "unit": "1"},
    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": 1.55, "unit": "um"}
  },
  "source": {
    "polarization": {"value": "TE", "unit": "label"},
    "gaussian_width": {"value": 0.4, "unit": "um"},
    "lateral_offset": {"value": 0.0, "unit": "um"},
    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "domain_half_width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "grid_spacing": {"value": null, "unit": "um", "selection_status": "unselected"},
    "quadrature_order": {"value": null, "unit": "count", "selection_status": "unselected"},
    "root_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
  },
  "requested_outputs": [
    "V",
    "mode_count",
    "beta",
    "effective_index",
    "complex_mode_fields",
    "complex_overlap",
    "guided_probability",
    "convergence_records"
  ]
}


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/README.md

```markdown
# Experiment 1C — rectangular dielectric waveguide

See the [five-stage experiment specification](../../../notes_experiment.md).

Status: planned

## Stage 1 — Present the complete equation and conditions

Define the rectangular material map and its dielectric interfaces.

## Stage 2 — Solve and calculate the allowed modes

Solve full-vector FEM modes for the complete rectangular cross-section.

## Stage 3 — Define the photon and calculate its amplitudes

Calculate two-dimensional vector overlaps for the declared source.

## Stage 4 — Generate the required pictures

Generate all complex field and flux figures with geometry visible.

## Stage 5 — Study parameters and determine function

Plan width, height, wavelength, source, and mesh sweeps.

No experiment result is claimed by this scaffold.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/baseline_parameters.json

```json
{
  "experiment_id": "1C",
  "title": "rectangular dielectric waveguide",
  "status": "planned",
  "solver": {
    "name": "femwell",
    "version": "not-installed"
  },
  "geometry": {
    "width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "height": {"value": null, "unit": "um", "selection_status": "unselected"},
    "aspect_ratio": {"value": null, "unit": "1", "selection_status": "unselected"},
    "corner_radius": {"value": null, "unit": "um", "selection_status": "unselected"},
    "sidewall_angle": {"value": null, "unit": "deg", "selection_status": "unselected"}
  },
  "materials": {
    "core_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "upper_cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "lower_cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "substrate_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "anisotropy_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
  },
  "source": {
    "waist_x": {"value": null, "unit": "um", "selection_status": "unselected"},
    "waist_y": {"value": null, "unit": "um", "selection_status": "unselected"},
    "offset_x": {"value": null, "unit": "um", "selection_status": "unselected"},
    "offset_y": {"value": null, "unit": "um", "selection_status": "unselected"},
    "jones_x": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "jones_y": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
    "mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
    "corner_refinement_size": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
  },
  "requested_outputs": [
    "V",
    "mode_count",
    "beta",
    "effective_index",
    "complex_mode_fields",
    "complex_overlap",
    "guided_probability",
    "convergence_records",
    "group_index",
    "polarization_fraction",
    "effective_area",
    "confinement",
    "longitudinal_poynting_flux"
  ]
}


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/README.md

```markdown
# Experiment 1D — triangular dielectric waveguide

See the [five-stage experiment specification](../../../notes_experiment.md).

Status: planned

## Stage 1 — Present the complete equation and conditions

Record exact triangle vertices and the corner representation.

## Stage 2 — Solve and calculate the allowed modes

Solve full-vector FEM modes with local corner refinement.

## Stage 3 — Define the photon and calculate its amplitudes

Calculate vector overlap for the declared source and retained modes.

## Stage 4 — Generate the required pictures

Generate corner-field and convergence figures with geometry visible.

## Stage 5 — Study parameters and determine function

Plan base, height, angle, orientation, and rounding sweeps.

No experiment result is claimed by this scaffold.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/baseline_parameters.json

```json
{
  "experiment_id": "1D",
  "title": "triangular dielectric waveguide",
  "status": "planned",
  "solver": {
    "name": "femwell",
    "version": "not-installed"
  },
  "geometry": {
    "base_width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "height": {"value": null, "unit": "um", "selection_status": "unselected"},
    "apex_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
    "sidewall_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
    "orientation_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
    "corner_radius": {"value": null, "unit": "um", "selection_status": "unselected"},
    "exact_vertices": {"value": null, "unit": "coordinate-list", "selection_status": "unselected"}
  },
  "materials": {
    "core_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "substrate_index": {"value": null, "unit": "1", "selection_status": "unselected"},
    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
  },
  "source": {
    "waist_x": {"value": null, "unit": "um", "selection_status": "unselected"},
    "waist_y": {"value": null, "unit": "um", "selection_status": "unselected"},
    "offset_x": {"value": null, "unit": "um", "selection_status": "unselected"},
    "offset_y": {"value": null, "unit": "um", "selection_status": "unselected"},
    "jones_x": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "jones_y": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
    "bulk_mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
    "corner_refinement_size": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
  },
  "requested_outputs": [
    "V",
    "mode_count",
    "beta",
    "effective_index",
    "complex_mode_fields",
    "complex_overlap",
    "guided_probability",
    "convergence_records",
    "group_index",
    "polarization_fraction",
    "effective_area",
    "confinement",
    "longitudinal_poynting_flux",
    "corner_field_convergence",
    "symmetry_classification"
  ]
}


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/README.md

```markdown
# Experiment 2A — uniform pair of straight waveguides

See the [five-stage experiment specification](../../../notes_experiment.md).

Status: planned

## Stage 1 — Present the complete equation and conditions

Define the complete two-guide cross-section and its material interfaces.

## Stage 2 — Solve and calculate the allowed modes

Solve isolated modes and the global supermodes of the pair.

## Stage 3 — Define the photon and calculate its amplitudes

Calculate localized-basis photon amplitudes from the retained supermodes.

## Stage 4 — Generate the required pictures

Generate beating and transfer figures with the relevant fields.

## Stage 5 — Study parameters and determine function

Plan gap, mismatch, wavelength, source, and mesh sweeps.

No experiment result is claimed by this scaffold.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json

```json
{
  "experiment_id": "2A",
  "title": "uniform pair of straight waveguides",
  "status": "planned",
  "solver": {
    "name": "femwell",
    "version": "not-installed"
  },
  "geometry": {
    "guide_a_experiment": {"value": null, "unit": "experiment-id", "selection_status": "unselected"},
    "guide_b_experiment": {"value": null, "unit": "experiment-id", "selection_status": "unselected"},
    "edge_gap": {"value": null, "unit": "um", "selection_status": "unselected"},
    "lateral_offset": {"value": null, "unit": "um", "selection_status": "unselected"},
    "vertical_offset": {"value": null, "unit": "um", "selection_status": "unselected"},
    "orientation_difference": {"value": null, "unit": "deg", "selection_status": "unselected"},
    "width_mismatch": {"value": null, "unit": "um", "selection_status": "unselected"},
    "height_mismatch": {"value": null, "unit": "um", "selection_status": "unselected"}
  },
  "materials": {
    "guide_a_material_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "guide_b_material_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "index_mismatch": {"value": null, "unit": "1", "selection_status": "unselected"},
    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "anisotropy_model": {"value": null, "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
  },
  "source": {
    "excited_guide": {"value": null, "unit": "label", "selection_status": "unselected"},
    "guide_a_amplitude": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "guide_b_amplitude": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
    "polarization": {"value": null, "unit": "label", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
    "gap_mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
  },
  "requested_outputs": [
    "isolated_mode_data",
    "global_supermode_fields",
    "beta_plus",
    "beta_minus",
    "delta_beta",
    "kappa",
    "detuning",
    "maximum_transfer",
    "length_50_50",
    "length_transfer",
    "localized_complex_amplitudes",
    "convergence_records"
  ]
}


```
