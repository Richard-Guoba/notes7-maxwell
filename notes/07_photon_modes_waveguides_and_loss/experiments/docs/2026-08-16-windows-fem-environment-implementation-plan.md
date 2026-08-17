# Notes 7 Windows FEM Environment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and verify an isolated Windows Python/FEM environment beneath Notes 7, with common path and parameter contracts plus planned scaffolds for Experiments 1B, 1C, 1D, and 2A.

**Architecture:** Keep `notes.md` and `notes_experiment.md` at the Notes 7 root. Place the virtual environment, setup tooling, common Python interfaces, experiment inputs, and tests under `experiments/`; place generated experiment artifacts under `assets/experiments/`. Use FEMWELL through its documented SciPy solver path for one environment-only smoke problem, while leaving all 1B--2A physical solves for the subsequent implementation phase.

**Tech Stack:** Windows PowerShell, bundled CPython, `venv`, NumPy, SciPy, Matplotlib, Pillow, Shapely, Gmsh, meshio, scikit-fem, FEMWELL, pytest, and standard-library `unittest`/JSON/path handling.

## Final review corrections

The final review tightened reproducibility without expanding the scientific
scope. Setup now restores a non-empty Windows lock by default, supports an
explicit `-RefreshLock` resolution path, and retains native pip/verifier output
alongside the transcript. Planned-record tests now enforce the authoritative
per-experiment input inventories, protocol output contracts, and empty asset
boundaries. The 1B lossless analytic baseline explicitly records zero material
absorption, and 1B/2A requested outputs now preserve the protocol's distinct
classification, projection, reconstruction, and loss-ledger requirements.
These corrections do not begin physical solving for Experiments 1B--2A.

## Global Constraints

- `notes.md` and `notes_experiment.md` remain directly under `notes/07_photon_modes_waveguides_and_loss/` and are not renamed or rewritten.
- Required implementation, configuration, log, test, data, and figure files stay beneath Notes 7.
- The virtual environment is `experiments/environment/.venv`; no project dependency is installed globally or with `--user`.
- Python code uses `pathlib` and contains no drive-letter-dependent project paths.
- The setup does not enable WSL, modify Windows system settings, or install commercial software.
- Experiment 1A source and accepted outputs remain unchanged.
- 1B, 1C, 1D, and 2A records remain `planned`; no research result is produced during environment preparation.
- The only Maxwell calculation in this plan is a small, explicitly labelled environment smoke test.
- The workspace is not a Git repository. Do not initialize one or include commit commands; end each task with a fresh verification checkpoint instead.

---

## File responsibility map

| File or directory | Responsibility |
|---|---|
| `experiments/README.md` | Human entry point and command map for the experiment workspace |
| `experiments/test_environment_structure.py` | Bootstrap-safe structural checks using only the standard library |
| `experiments/environment/requirements-win.txt` | Direct Windows dependency declarations |
| `experiments/environment/setup_environment.ps1` | Idempotent local venv creation, installation, locking, and verification |
| `experiments/environment/verify_environment.py` | Import, mesh, and FEMWELL smoke verification with JSON reporting |
| `experiments/environment/README.md` | Setup, rerun, logs, and failure-recovery instructions |
| `experiments/common/paths.py` | Canonical Notes 7 paths and containment enforcement |
| `experiments/common/parameter_schema.py` | Validation and loading of experiment parameter records |
| `experiments/common/test_common_structure.py` | Unit tests for paths and parameter contracts |
| Each new experiment `README.md` | Five-stage scaffold tied to the authoritative protocol |
| Each `baseline_parameters.json` | Unit-bearing planned physical/source/numerical input inventory |
| Each asset-folder `README.md` | Declares the folder as generated-output-only and currently empty |

---

### Task 1: Establish the bootstrap-safe directory contract

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/requirements-win.txt`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/slab/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/README.md`

**Interfaces:**
- Consumes: the existing Notes 7 root and Experiment 1A directories.
- Produces: a bootstrap test runnable before third-party dependencies exist, plus documented source/output boundaries.

- [ ] **Step 1: Write the failing structural test**

```python
from pathlib import Path
import unittest


NOTES_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"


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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the bootstrap test and verify it fails**

Run:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

Expected: failures for the missing environment declarations and planned experiment directories; the two root-note assertions pass.

- [ ] **Step 3: Create the directories and direct-dependency declaration**

Create `requirements-win.txt` with exactly:

```text
numpy
scipy
matplotlib
pillow
shapely
gmsh
meshio
scikit-fem
femwell
pytest
```

Create each asset README with its own experiment name and this explicit status statement:

```markdown
# Generated outputs for Experiment 1B

This directory is reserved for generated data and figures. It contains no
implemented Experiment 1B result during environment preparation.
```

Use `1C`, `1D`, and `2A` respectively in the other three files. Create the source directories named in the test without adding solver files.

- [ ] **Step 4: Document the environment boundary**

In `experiments/README.md`, document the four layers: root notes, experiment code/configuration, environment/common tooling, and generated assets. In `environment/README.md`, document the future commands:

```powershell
& '.\setup_environment.ps1'
& '.\.venv\Scripts\python.exe' '.\verify_environment.py'
```

State that `.venv`, the lock file, and logs are local to Notes 7; WSL is not invoked; and 1B--2A remain planned.

- [ ] **Step 5: Run the bootstrap test and verify it passes**

Run the Step 2 command.

Expected: 4 tests pass with no failures or errors.

---

### Task 2: Add canonical path and containment interfaces

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/__init__.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/__init__.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/paths.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/README.md`

**Interfaces:**
- Consumes: the fixed Notes 7 directory layout.
- Produces: `NOTES_ROOT`, `EXPERIMENTS_ROOT`, `ASSETS_ROOT`, `experiment_source_dir(name)`, `experiment_asset_dir(chapter, name)`, and `require_within_notes(path)`.

- [ ] **Step 1: Write failing path tests**

```python
from pathlib import Path
import unittest

from experiments.common.paths import (
    ASSETS_ROOT,
    EXPERIMENTS_ROOT,
    NOTES_ROOT,
    experiment_asset_dir,
    experiment_source_dir,
    require_within_notes,
)


class CommonPathTest(unittest.TestCase):
    def test_roots_are_inside_notes_7(self):
        self.assertEqual(EXPERIMENTS_ROOT, NOTES_ROOT / "experiments")
        self.assertEqual(ASSETS_ROOT, NOTES_ROOT / "assets" / "experiments")

    def test_known_experiment_paths(self):
        self.assertEqual(
            experiment_source_dir("slab"),
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab",
        )
        self.assertEqual(
            experiment_asset_dir("ch02", "uniform_pair"),
            ASSETS_ROOT / "ch02" / "uniform_pair",
        )

    def test_escape_is_rejected(self):
        outside = NOTES_ROOT.parent / "outside-notes-7.txt"
        with self.assertRaises(ValueError):
            require_within_notes(outside)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the test and verify the import fails**

Run from `notes/07_photon_modes_waveguides_and_loss`:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'experiments\common\test_common_structure.py' -v
```

Expected: FAIL because `experiments.common.paths` does not exist.

- [ ] **Step 3: Implement `paths.py`**

```python
from pathlib import Path


NOTES_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
ASSETS_ROOT = NOTES_ROOT / "assets" / "experiments"

_SOURCE_LOCATIONS = {
    "circular": ("ch01_single_waveguide", "circular"),
    "slab": ("ch01_single_waveguide", "slab"),
    "rectangular": ("ch01_single_waveguide", "rectangular"),
    "triangular": ("ch01_single_waveguide", "triangular"),
    "uniform_pair": ("ch02_two_waveguides", "uniform_pair"),
}


def require_within_notes(path: Path) -> Path:
    candidate = path.resolve()
    try:
        candidate.relative_to(NOTES_ROOT.resolve())
    except ValueError as error:
        raise ValueError(f"Path escapes Notes 7: {candidate}") from error
    return candidate


def experiment_source_dir(name: str) -> Path:
    try:
        chapter, directory = _SOURCE_LOCATIONS[name]
    except KeyError as error:
        raise ValueError(f"Unknown experiment directory: {name}") from error
    return require_within_notes(EXPERIMENTS_ROOT / chapter / directory)


def experiment_asset_dir(chapter: str, name: str) -> Path:
    if chapter not in {"ch01", "ch02"}:
        raise ValueError(f"Unknown asset chapter: {chapter}")
    return require_within_notes(ASSETS_ROOT / chapter / name)
```

Create empty `experiments/__init__.py` and `common/__init__.py` files. Document
these public names and the no-path-escape rule in `common/README.md`.

- [ ] **Step 4: Run the common path tests**

Run the Step 2 command.

Expected: 3 tests pass.

---

### Task 3: Define the planned-parameter record contract

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/parameter_schema.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py`

**Interfaces:**
- Consumes: JSON-compatible mappings.
- Produces: `ParameterRecordError`, `validate_parameter_record(record) -> dict`, and `load_parameter_record(path: Path) -> dict`.

- [ ] **Step 1: Add failing schema tests**

Append tests that construct this minimal valid record:

```python
VALID_RECORD = {
    "experiment_id": "1B",
    "title": "symmetric slab validation",
    "status": "planned",
    "solver": {"name": "analytic-and-femwell", "version": "not-installed"},
    "geometry": {"half_width": {"value": 0.25, "unit": "um"}},
    "materials": {"core_index": {"value": 2.0, "unit": "1"}},
    "wavelength": {"vacuum_wavelength": {"value": 1.55, "unit": "um"}},
    "source": {"polarization": {"value": "TE", "unit": "label"}},
    "numerical": {
        "mesh_resolution": {
            "value": None,
            "unit": "um",
            "selection_status": "unselected",
        }
    },
    "requested_outputs": ["effective_index", "complex_mode_fields"],
}
```

Assert that the valid record is returned, a missing required section raises `ParameterRecordError`, a quantity without a unit raises, and `None` without `selection_status: unselected` raises.

- [ ] **Step 2: Run the common tests and verify the schema import fails**

Run the Task 2 Step 2 command.

Expected: FAIL because `parameter_schema.py` does not exist.

- [ ] **Step 3: Implement the validator and loader**

```python
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {"planned", "smoke-test", "implemented"}
QUANTITY_SECTIONS = ("geometry", "materials", "wavelength", "source", "numerical")
REQUIRED_KEYS = {
    "experiment_id", "title", "status", "solver",
    *QUANTITY_SECTIONS, "requested_outputs",
}


class ParameterRecordError(ValueError):
    pass


def validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]:
    missing = sorted(REQUIRED_KEYS.difference(record))
    if missing:
        raise ParameterRecordError(f"Missing required keys: {', '.join(missing)}")
    if record["status"] not in ALLOWED_STATUSES:
        raise ParameterRecordError(f"Invalid status: {record['status']}")
    solver = record["solver"]
    if not isinstance(solver, Mapping) or not solver.get("name") or not solver.get("version"):
        raise ParameterRecordError("solver requires non-empty name and version")
    for section_name in QUANTITY_SECTIONS:
        section = record[section_name]
        if not isinstance(section, Mapping) or not section:
            raise ParameterRecordError(f"{section_name} must be a non-empty mapping")
        for quantity_name, quantity in section.items():
            if not isinstance(quantity, Mapping):
                raise ParameterRecordError(f"{section_name}.{quantity_name} must be a mapping")
            if "value" not in quantity or not quantity.get("unit"):
                raise ParameterRecordError(
                    f"{section_name}.{quantity_name} requires value and unit"
                )
            if quantity["value"] is None and quantity.get("selection_status") != "unselected":
                raise ParameterRecordError(
                    f"{section_name}.{quantity_name} null value must be explicitly unselected"
                )
    outputs = record["requested_outputs"]
    if not isinstance(outputs, list) or not outputs or not all(
        isinstance(item, str) and item for item in outputs
    ):
        raise ParameterRecordError("requested_outputs must be a non-empty string list")
    return dict(record)


def load_parameter_record(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        record = json.load(handle)
    if not isinstance(record, Mapping):
        raise ParameterRecordError("parameter file root must be a mapping")
    return validate_parameter_record(record)
```

- [ ] **Step 4: Run the common tests**

Run the Task 2 Step 2 command.

Expected: all path and schema tests pass.

---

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

### Task 5: Implement dependency and FEM smoke verification

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/verify_environment.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/test_verify_environment.py`

**Interfaces:**
- Consumes: installed direct dependencies and `require_within_notes(path)`.
- Produces: `verify_imports()`, `run_mesh_and_mode_smoke(work_dir)`, `write_report(report, path)`, and process exit status 0 only after a successful smoke run.

- [ ] **Step 1: Write bootstrap-safe failing tests**

Keep third-party imports inside verification functions. Test with `unittest.mock` that `verify_imports()` requests every declared import and that `write_report()` writes valid JSON beneath a temporary directory inside `environment/logs/`. Also assert that an import failure raises `RuntimeError` naming the failed module.

- [ ] **Step 2: Run the verifier tests and confirm failure**

Run:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\test_verify_environment.py' -v
```

Expected: FAIL because `verify_environment.py` does not exist.

- [ ] **Step 3: Implement import reporting**

Define this exact import/distribution mapping:

```python
DIRECT_IMPORTS = {
    "numpy": "numpy",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
    "PIL": "Pillow",
    "shapely": "shapely",
    "gmsh": "gmsh",
    "meshio": "meshio",
    "skfem": "scikit-fem",
    "femwell": "femwell",
    "pytest": "pytest",
}
```

`verify_imports()` imports each key with `importlib.import_module`, reads its installed distribution version with `importlib.metadata.version`, and returns a mapping from import name to version. Convert any exception into `RuntimeError(f"Dependency import failed: {name}")` while preserving the cause.

- [ ] **Step 4: Implement the mesh and mode smoke problem**

Inside `run_mesh_and_mode_smoke(work_dir)`, import the FEM packages locally. Construct a `1.0 um` by `0.5 um` rectangular core of index `2.0` inside a `4.0 um` square cladding of index `1.44`, at wavelength `1.55 um`. Use `mesh_from_OrderedDict` with core resolution `0.08 um` and default maximum resolution `0.40 um`; read the mesh through `meshio`/`skfem`; construct `Basis(mesh, ElementTriP0(), intorder=4)`; assign piecewise epsilon; and call:

```python
modes = compute_modes(
    basis0,
    epsilon,
    wavelength=1.55,
    num_modes=1,
    n_guess=1.8,
)
```

Require at least one triangular cell and require `1.44 < real(modes[0].n_eff) < 2.0`. Return a JSON-compatible record with status `smoke-test`, mesh path, triangle count, effective index, and the fixed smoke inputs. The record must state `research_experiment: false`.

- [ ] **Step 5: Implement reporting and the command-line entry point**

Resolve the Notes 7 root relative to the verifier file. Before importing the
common package, add that resolved Notes 7 root to `sys.path` exactly once:

```python
NOTES_ROOT = Path(__file__).resolve().parents[2]
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.common.paths import require_within_notes
```

Create a unique timestamped work directory and report beneath
`environment/logs/`, check both with `require_within_notes`, run import and
smoke verification, and write UTF-8 indented JSON. Print only the report path
and a one-line summary. Return 0 after success and 1 after printing a concise
error to stderr.

- [ ] **Step 6: Run the bootstrap-safe verifier unit tests**

Run the Step 2 command.

Expected: tests for import mapping, error conversion, and JSON reporting pass without requiring the third-party stack to be installed.

---

### Task 6: Create and run the isolated Windows setup

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/setup_environment.ps1`
- Create during setup: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/.venv/`
- Create during setup: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/requirements-win.lock`
- Create during setup: timestamped files under `notes/07_photon_modes_waveguides_and_loss/experiments/environment/logs/`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py`

**Interfaces:**
- Consumes: explicit bundled Python path, `requirements-win.txt`, and `verify_environment.py`.
- Produces: a reusable local venv, exact dependency lock, transcript, and successful verification report.

- [ ] **Step 1: Add a failing setup-contract test**

Read `setup_environment.ps1` as text and assert that it contains `$PSScriptRoot`, `.venv`, `-m venv`, `requirements-win.txt`, `requirements-win.lock`, `verify_environment.py`, and `Start-Transcript`. Assert that it does not contain `--user`, `Remove-Item`, or `wsl`.

- [ ] **Step 2: Run the structural test and verify it fails**

Run the Task 1 Step 2 command.

Expected: FAIL because `setup_environment.ps1` is missing.

- [ ] **Step 3: Implement the PowerShell setup entry point**

Use `$ErrorActionPreference = 'Stop'`. Set the bootstrap interpreter to:

```powershell
$BootstrapPython = 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
```

Resolve all project targets from `$PSScriptRoot`. Before creating the venv, calculate the full Notes 7 root and full venv path and reject the target unless it begins with the Notes 7 root plus a directory separator. Create `logs/` if absent, start a timestamped transcript, and in `try/finally`:

1. verify the bootstrap interpreter exists;
2. create `.venv` with `-m venv` only when its Python executable is absent;
3. run the venv Python as `-m pip install --upgrade pip`;
4. run `-m pip install -r requirements-win.txt`;
5. run `-m pip freeze`, writing UTF-8 output to `requirements-win.lock`;
6. run the venv Python on `verify_environment.py`;
7. throw if any native process returns a nonzero exit code;
8. always stop the transcript in `finally`.

Do not delete or recreate an existing venv automatically.

- [ ] **Step 4: Run the setup-contract test**

Run the Task 1 Step 2 command.

Expected: all structure tests pass.

- [ ] **Step 5: Execute dependency installation**

Run:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\setup_environment.ps1'
```

Expected: the script creates the local venv, installs the direct/transitive packages, writes `requirements-win.lock`, and reports a passing mesh/mode smoke test. If network access is blocked by the sandbox, rerun this exact command with the required network approval; do not change the target or install globally.

- [ ] **Step 6: Inspect the generated evidence**

Confirm the lock contains all ten direct distributions, the latest setup transcript has no terminating error, the latest JSON report has `status: smoke-test`, `research_experiment: false`, a positive triangle count, and `1.44 < effective_index < 2.0`.

---

### Task 7: Run the complete preparation gate

**Files:**
- Verify: `notes/07_photon_modes_waveguides_and_loss/notes.md`
- Verify: `notes/07_photon_modes_waveguides_and_loss/notes_experiment.md`
- Verify: `notes/07_photon_modes_waveguides_and_loss/experiments/`
- Verify: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/`

**Interfaces:**
- Consumes: every deliverable from Tasks 1--6.
- Produces: fresh evidence that the Windows FEM environment and project scaffolds satisfy the approved design without claiming physical experiment results.

- [ ] **Step 1: Run all environment and common tests with the venv**

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments' -p 'test_*.py' -v
```

Expected: zero failures and zero errors.

- [ ] **Step 2: Re-run the existing 1A tests unchanged**

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\circular' -p 'test_*.py' -v
```

Expected: all existing 1A tests pass without modifying `generate_1a_figures.py` or accepted assets.

- [ ] **Step 3: Re-run the environment verifier**

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\verify_environment.py'
```

Expected: exit code 0 and a new JSON report beneath Notes 7.

- [ ] **Step 4: Audit scope and containment**

Use a read-only PowerShell audit to confirm:

- both root Markdown files exist at the approved paths;
- the four new baseline records validate and remain `planned`;
- the four experiment READMEs contain the five stages in order;
- the lock and at least one setup transcript and verification report exist;
- all paths referenced by the new preparation files resolve beneath Notes 7;
- no 1B, 1C, 1D, or 2A file uses `implemented` status;
- no file in the existing 1A source or asset directories was modified by this plan.

- [ ] **Step 5: Report exact verification evidence**

Report the number of passing tests, installed Python version, FEMWELL/Gmsh/SciPy versions, smoke mesh triangle count, smoke effective index, lock-file path, verification-report path, and the explicit statement that 1B--2A physical solving has not begun.
