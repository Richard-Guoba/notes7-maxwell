### Task 4: Create five-stage experiment scaffolds and planned baselines

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/baseline_parameters.json`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/baseline_parameters.json`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/baseline_parameters.json`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py`

**Interfaces:**
- Consumes: `load_parameter_record(path)` and the five-stage headings from `notes_experiment.md`.
- Produces: four valid `planned` parameter records and four ordered five-stage README scaffolds.

- [ ] **Step 1: Add failing scaffold tests**

For each pair below, load and validate the JSON, assert the expected ID, assert `status == "planned"`, and assert the README contains these headings in order:

```python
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
```

Use `positions = [text.index(stage) for stage in REQUIRED_STAGES]` and assert `positions == sorted(positions)`.

- [ ] **Step 2: Run the structural test and verify it fails**

Run the Task 1 Step 2 command from the workspace root.

Expected: FAIL because the README and JSON files do not exist.

- [ ] **Step 3: Create the four README scaffolds**

Each README begins with its exact experiment title, links to `../../../notes_experiment.md` for Chapter 1 or `../../../notes_experiment.md` for Chapter 2 from its directory, declares `Status: planned`, and contains the five exact stage headings from Step 1. Under each heading, state the experiment-specific responsibility:

- 1B: slab equation/interfaces; analytic TE/TM roots; Gaussian projection; signed mode/source/convergence figures; width/index/wavelength/source/numerical sweeps.
- 1C: rectangular material map; full-vector FEM modes; two-dimensional vector overlap; all complex field/flux figures; width/height/wavelength/source/mesh sweeps.
- 1D: exact triangle vertices and corner representation; full-vector FEM modes with local corner refinement; vector overlap; corner and convergence figures; base/height/angle/orientation/rounding sweeps.
- 2A: complete two-guide cross-section; isolated and global supermodes; localized-basis photon amplitudes; beating/transfer figures; gap/mismatch/wavelength/source/mesh sweeps.

End every README with: `No experiment result is claimed by this scaffold.`

- [ ] **Step 4: Create valid planned JSON records**

Use known values from `notes_experiment.md` for 1B: half-width `0.25 um`, core index `2.00`, cladding index `1.44`, wavelength `1.55 um`, TE polarization, Gaussian width `0.40 um`, and zero offset. For unselected numerical controls, store `value: null`, the physical unit, and `selection_status: "unselected"`.

Use these exact key inventories and units. Every entry not assigned a known 1B
value has `"value": null` and `"selection_status": "unselected"`.

| Record | Section | Exact keys and units |
|---|---|---|
| 1B | `geometry` | `half_width: um` |
| 1B | `materials` | `core_index: 1`, `cladding_index: 1`, `material_dispersion_model: label`, `absorption_imag_epsilon: 1` |
| 1B | `wavelength` | `vacuum_wavelength: um` |
| 1B | `source` | `polarization: label`, `gaussian_width: um`, `lateral_offset: um`, `relative_phase: rad`, `spectral_bandwidth: rad/s` |
| 1B | `numerical` | `domain_half_width: um`, `grid_spacing: um`, `quadrature_order: count`, `root_tolerance: 1`, `spectral_samples: count` |
| 1C | `geometry` | `width: um`, `height: um`, `aspect_ratio: 1`, `corner_radius: um`, `sidewall_angle: deg` |
| 1C | `materials` | `core_index: 1`, `upper_cladding_index: 1`, `lower_cladding_index: 1`, `substrate_index: 1`, `material_dispersion_model: label`, `anisotropy_model: label`, `absorption_imag_epsilon: 1` |
| 1C | `wavelength` | `vacuum_wavelength: um` |
| 1C | `source` | `waist_x: um`, `waist_y: um`, `offset_x: um`, `offset_y: um`, `jones_x: complex-amplitude`, `jones_y: complex-amplitude`, `relative_phase: rad`, `spectral_bandwidth: rad/s` |
| 1C | `numerical` | `mesh_order: count`, `mesh_size: um`, `corner_refinement_size: um`, `domain_width: um`, `domain_height: um`, `pml_thickness: um`, `eigenvalue_search_center: 1`, `requested_mode_count: count`, `eigensolver_tolerance: 1`, `spectral_samples: count` |
| 1D | `geometry` | `base_width: um`, `height: um`, `apex_angle: deg`, `sidewall_angle: deg`, `orientation_angle: deg`, `corner_radius: um`, `exact_vertices: coordinate-list` |
| 1D | `materials` | `core_index: 1`, `cladding_index: 1`, `substrate_index: 1`, `material_dispersion_model: label`, `absorption_imag_epsilon: 1` |
| 1D | `wavelength` | `vacuum_wavelength: um` |
| 1D | `source` | `waist_x: um`, `waist_y: um`, `offset_x: um`, `offset_y: um`, `jones_x: complex-amplitude`, `jones_y: complex-amplitude`, `relative_phase: rad`, `spectral_bandwidth: rad/s` |
| 1D | `numerical` | `mesh_order: count`, `bulk_mesh_size: um`, `corner_refinement_size: um`, `domain_width: um`, `domain_height: um`, `pml_thickness: um`, `eigenvalue_search_center: 1`, `requested_mode_count: count`, `eigensolver_tolerance: 1`, `spectral_samples: count` |
| 2A | `geometry` | `guide_a_experiment: experiment-id`, `guide_b_experiment: experiment-id`, `edge_gap: um`, `lateral_offset: um`, `vertical_offset: um`, `orientation_difference: deg`, `width_mismatch: um`, `height_mismatch: um` |
| 2A | `materials` | `guide_a_material_model: label`, `guide_b_material_model: label`, `index_mismatch: 1`, `material_dispersion_model: label`, `anisotropy_model: label`, `absorption_imag_epsilon: 1` |
| 2A | `wavelength` | `vacuum_wavelength: um` |
| 2A | `source` | `excited_guide: label`, `guide_a_amplitude: complex-amplitude`, `guide_b_amplitude: complex-amplitude`, `relative_phase: rad`, `polarization: label`, `spectral_bandwidth: rad/s` |
| 2A | `numerical` | `mesh_order: count`, `gap_mesh_size: um`, `domain_width: um`, `domain_height: um`, `pml_thickness: um`, `eigenvalue_search_center: 1`, `requested_mode_count: count`, `eigensolver_tolerance: 1`, `spectral_samples: count` |

Use requested outputs `V`, `mode_count`, `beta`, `effective_index`,
`complex_mode_fields`, `complex_overlap`, `guided_probability`, and
`convergence_records` for 1B. For 1C add `group_index`,
`polarization_fraction`, `effective_area`, `confinement`, and
`longitudinal_poynting_flux`. For 1D use the 1C output list plus
`corner_field_convergence` and `symmetry_classification`. For 2A use
`isolated_mode_data`, `global_supermode_fields`, `beta_plus`, `beta_minus`,
`delta_beta`, `kappa`, `detuning`, `maximum_transfer`, `length_50_50`,
`length_transfer`, `localized_complex_amplitudes`, and
`convergence_records`.

Every record uses solver `{ "name": "analytic-and-femwell" or "femwell", "version": "not-installed" }` and contains no numerical result field.

- [ ] **Step 5: Run all bootstrap/common tests**

Run:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments' -p 'test_*.py' -v
```

Expected: all environment-structure and common-interface tests pass.

---

