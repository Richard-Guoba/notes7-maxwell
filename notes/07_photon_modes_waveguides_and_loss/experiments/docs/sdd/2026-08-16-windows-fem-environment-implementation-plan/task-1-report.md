# Task 1 report — bootstrap-safe directory contract

## Status

Implemented. The Notes 7 FEM environment boundary is now declared without
installing third-party dependencies or implementing a solver.

## Implementation

- Added the bootstrap structural test at
  `experiments/test_environment_structure.py`.
- Added `experiments/README.md` documenting the four layers: root notes,
  experiment code/configuration, environment/common tooling, and generated
  assets.
- Added `experiments/environment/README.md` with the future Windows setup and
  verification commands, local `.venv`/lock/log boundary, and the no-WSL
  constraint.
- Added `experiments/environment/requirements-win.txt` with the exact direct
  dependency names required by the brief:
  `numpy`, `scipy`, `matplotlib`, `pillow`, `shapely`, `gmsh`, `meshio`,
  `scikit-fem`, `femwell`, and `pytest`.
- Added the planned source directories for the slab, rectangular, triangular,
  and uniform-pair experiments. They contain only `.gitkeep` markers and no
  solver files.
- Added generated-output README boundaries for Experiments 1B, 1C, 1D, and
  2A under `assets/experiments/`.

## TDD checkpoints

### RED

Command:

~~~powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
~~~

Relevant output before implementation:

~~~text
test_authoritative_notes_remain_at_root ... ok
test_direct_dependencies_are_declared ... ERROR
test_environment_declarations_exist ... FAIL
test_planned_source_and_asset_directories_exist ... FAIL
Ran 4 tests in 0.033s
FAILED (failures=2, errors=1)
~~~

The two root-note assertions passed; the expected missing environment file and
planned source/asset paths caused the RED result.

### GREEN

The same command after implementation produced:

~~~text
test_authoritative_notes_remain_at_root ... ok
test_direct_dependencies_are_declared ... ok
test_environment_declarations_exist ... ok
test_planned_source_and_asset_directories_exist ... ok
Ran 4 tests in 0.001s
OK
~~~

## Additional verification

Command:

~~~powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_notes_experiment_structure.py' 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\circular\test_generate_1a_figures.py' -v
~~~

Output: 9 tests ran and all passed (`OK`). The existing root notes and
Experiment 1A behavior remain intact.

## Files changed

- `experiments/test_environment_structure.py`
- `experiments/README.md`
- `experiments/environment/README.md`
- `experiments/environment/requirements-win.txt`
- `experiments/ch01_single_waveguide/slab/.gitkeep`
- `experiments/ch01_single_waveguide/rectangular/.gitkeep`
- `experiments/ch01_single_waveguide/triangular/.gitkeep`
- `experiments/ch02_two_waveguides/uniform_pair/.gitkeep`
- `assets/experiments/ch01/slab/README.md`
- `assets/experiments/ch01/rectangular/README.md`
- `assets/experiments/ch01/triangular/README.md`
- `assets/experiments/ch02/uniform_pair/README.md`
- This report: `experiments/docs/sdd/2026-08-16-windows-fem-environment-implementation-plan/task-1-report.md`

The existing `notes.md`, `notes_experiment.md`, Experiment 1A code, and
Experiment 1A assets were not edited.

## Self-review

- The test is runnable with the bundled Python interpreter before FEM
  dependencies exist.
- The dependency declaration uses the exact required package names and does
  not trigger installation.
- Source and generated-output paths are separate and documented.
- Planned 1B--2A outputs are explicitly marked as unimplemented.
- No WSL command, solver implementation, or generated experiment result was
  added.
- No Git repository was initialized and no commit was created.

## Concerns

- `requirements-win.txt` is intentionally unpinned because the brief requires
  the exact direct-dependency names; a future environment task should resolve
  versions and create the lock file.
- `setup_environment.ps1` and `verify_environment.py` are documented future
  commands but are intentionally not created in Task 1.
