# Task 4 report: five-stage experiment scaffolds and planned baselines

## Implementation

Created four planned baseline records and their five-stage README scaffolds for
Experiments 1B, 1C, 1D, and 2A. The 1B record contains only the baseline
values recorded in `notes_experiment.md`; all unselected physical and numerical
controls are explicit null values with `selection_status: "unselected"`. The
1C, 1D, and 2A records do not infer physical values. All records declare an
uninstalled solver and requested outputs only, with no numerical result field.

`test_environment_structure.py` now loads each record through
`load_parameter_record`, checks its planned experiment ID/status, and verifies
that each README contains the five required stage headings in order.

## RED evidence

After adding the scaffold test and before creating the records/readmes, the
Task 1 structural command was run from the shared workspace root:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

The new test failed as intended with `FileNotFoundError` for
`ch01_single_waveguide/slab/baseline_parameters.json`; the other four existing
structural checks passed.

## GREEN evidence

The same focused command passed 5/5 tests after implementation. A fresh full
bootstrap/common discovery run from the Notes 7 root passed 19/19 tests with
no failures or errors:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s 'experiments' -p 'test_*.py' -v
```

## Files changed

- Modified `notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/README.md`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/baseline_parameters.json`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/README.md`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/baseline_parameters.json`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/README.md`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/baseline_parameters.json`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/README.md`.
- Created `notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json`.
- Created this report.

## Self-review

Checked every record against the supplied section/key/unit inventory and output
lists. The README titles, link targets, planned status, exact ordered stage
headings, responsibility statements, and required no-result statement are
present. `notes.md`, `notes_experiment.md`, and Experiment 1A were not
modified; no dependency was installed and no experiment was solved.

## Concerns

No known concerns.

## Fix Round 1: outer-workspace discovery bootstrap

Updated `experiments/common/test_common_structure.py` to retain its existing
`experiments.common` imports when Notes 7 is the import root and fall back to
`common` when outer-workspace discovery loads the test as
`common.test_common_structure`. No production path API or planned physical
record changed.

The mandated command was re-run from `D:\Desktop\summer research`:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments' -p 'test_*.py' -v
```

It passed 19/19 tests with no failures or errors.
