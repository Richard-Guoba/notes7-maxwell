# Notes 7 Windows FEM environment design

**Date:** 2026-08-16  
**Status:** Approved design; implementation not yet started

## Purpose

Prepare a reproducible Windows-first Python environment and an orderly file
structure for implementing Experiments 1B, 1C, 1D, and 2A. The environment
must support analytic root calculations, unstructured finite-element meshes,
full-vector two-dimensional waveguide eigenmodes, modal overlaps, controlled
parameter sweeps, numerical verification, and report-quality figures.

This preparation phase does not calculate or claim research results for
Experiments 1B, 1C, 1D, or 2A. It proves only that the required software stack
and project boundaries work. Experiment 2B and all finite three-dimensional
device calculations are outside this phase.

## Authoritative document locations

The two principal Markdown documents remain at the root of Notes 7 and are
not moved or renamed:

- `notes.md` contains the conceptual theory notes.
- `notes_experiment.md` contains the authoritative five-stage experimental
  protocol and report.

Implementation code, configuration, environment records, and tests live
under `experiments/`. Generated numerical data and figures live under
`assets/experiments/`.

## Selected approach

Use a Windows-first, WSL-ready Python implementation.

- Install all Python dependencies into an isolated virtual environment below
  Notes 7. Do not modify the global Python installation.
- Use SciPy for analytic equations and the default sparse eigensolver path.
- Use Gmsh and meshio for geometry-aware unstructured meshes.
- Use scikit-fem and FEMWELL for full-vector two-dimensional waveguide mode
  calculations.
- Use NumPy data structures and JSON/NPZ exports for reproducible numerical
  records.
- Use Matplotlib and Pillow for report figures consistent with Experiment 1A.
- Write paths with `pathlib` and avoid Windows-only path assumptions in Python
  so the same source can later run under WSL or Linux.

WSL is not required for the initial 1B--2A work. It becomes a separate future
environment only if Windows installation fails or later work requires
PETSc/SLEPc, Meep, MPI, HPC execution, or a Linux-only dependency. The setup
must not switch to WSL automatically.

## Directory design

```text
notes/07_photon_modes_waveguides_and_loss/
|-- notes.md
|-- notes_experiment.md
|-- experiments/
|   |-- README.md
|   |-- environment/
|   |   |-- .venv/
|   |   |-- requirements-win.txt
|   |   |-- requirements-win.lock
|   |   |-- setup_environment.ps1
|   |   |-- verify_environment.py
|   |   `-- logs/
|   |-- common/
|   |   |-- README.md
|   |   |-- paths.py
|   |   |-- parameter_schema.py
|   |   `-- test_common_structure.py
|   |-- ch01_single_waveguide/
|   |   |-- circular/
|   |   |-- slab/
|   |   |-- rectangular/
|   |   `-- triangular/
|   |-- ch02_two_waveguides/
|   |   `-- uniform_pair/
|   `-- docs/
|       `-- 2026-08-16-windows-fem-environment-design.md
`-- assets/
    `-- experiments/
        |-- ch01/
        |   |-- circular/
        |   |-- slab/
        |   |-- rectangular/
        |   `-- triangular/
        `-- ch02/
            `-- uniform_pair/
```

The existing Experiment 1A code and assets in `circular/` are preserved.
Environment setup may add missing parent directories, but it must not rewrite
the 1A solver or its accepted outputs.

## Environment boundary

The virtual environment directory is
`experiments/environment/.venv/`. All setup and verification commands use its
explicit Python executable; they do not depend on `python` being available on
the system `PATH`.

`requirements-win.txt` declares the direct dependencies required by the
project. After a successful installation, `requirements-win.lock` records the
complete installed version set. The environment directory also contains the
PowerShell setup entry point, a Python verification program, and persistent
installation or verification logs.

The initial direct dependency set comprises:

- NumPy;
- SciPy;
- Matplotlib;
- Pillow;
- Shapely;
- Gmsh;
- meshio;
- scikit-fem;
- FEMWELL;
- pytest.

Version constraints must be chosen from combinations that install together
successfully on the current Windows Python runtime. The lock file records the
resolved versions rather than guessing them before installation.

## Common project interfaces

The `common/` package establishes boundaries used by the later experiment
implementations without solving a physical experiment during setup.

### Paths

`paths.py` resolves the Notes 7 root, experiment source directories, and asset
output directories relative to its own file location. It rejects output paths
that escape the Notes 7 root.

### Parameter records

`parameter_schema.py` defines the common structure of machine-readable
parameter files:

- experiment identifier and model status;
- geometry parameters and units;
- material parameters and units;
- wavelength or frequency parameters and units;
- photon/source parameters and units;
- numerical domain, mesh, boundary, eigensolver, and tolerance parameters;
- requested outputs;
- solver name and version;
- explicit `planned`, `smoke-test`, or `implemented` status.

No numerical value may exist only inside a plotting routine or GUI. Each
experiment-specific baseline file must satisfy the shared schema before its
solver is run.

### Experiment folders

The preparation phase creates folders for:

- `slab/` for Experiment 1B;
- `rectangular/` for Experiment 1C;
- `triangular/` for Experiment 1D;
- `uniform_pair/` for Experiment 2A.

Each folder initially contains a README describing its role in the five-stage
protocol, a baseline parameter record with units and `planned` status, and a
test that checks structure and parameter completeness. Solver and figure code
is added only in the subsequent experiment implementation phase.

## Future experiment data flow

The prepared interfaces support this later data flow:

```text
versioned parameter JSON
        |
        v
geometry and material regions
        |
        v
Gmsh mesh (.msh)
        |
        v
FEMWELL/scikit-fem eigenproblem
        |
        v
complex modes and metadata (.npz + .json)
        |
        +--> validation and convergence records
        +--> photon/source overlap calculation
        +--> controlled parameter sweeps
        `--> report figures (.png)
```

Every device-parameter change rebuilds the geometry/material operator and
resolves the modes. Source-only changes reuse accepted modes at the same
frequency. Numerical-parameter changes repeat an unchanged physical case as a
convergence test. These rules reproduce the protocol in
`notes_experiment.md`.

## Verification design

Environment preparation is accepted only after all of the following pass:

1. The virtual environment Python imports every direct dependency.
2. Gmsh creates a small triangular test mesh and meshio/scikit-fem read it.
3. FEMWELL completes a small documented eigenmode smoke problem that is
   explicitly labelled `smoke-test` and is not reported as an experiment.
4. The existing Experiment 1A unit tests still pass.
5. Common structure tests confirm that both root Markdown documents remain in
   place and all new experiment directories and parameter records exist.
6. Every created project or result path resolves beneath Notes 7.
7. The lock file and setup/verification logs record the exact environment and
   commands used.

The smoke problem tests software integration only. It does not establish the
mesh, boundary, mode count, or physical validity required for Experiments
1B--2A.

## Failure handling

- Setup stops on the first failed command and returns a nonzero status.
- Installation and verification output is retained in `environment/logs/`.
- Failed or partial runs do not create `implemented` experiment status.
- The setup does not install packages globally, modify Windows system
  settings, enable WSL, or download commercial software.
- If a dependency cannot be installed, the failure is reported before any
  physical solver implementation begins. A revised environment design is
  then required; WSL is not used silently.

## Non-goals

This environment phase does not:

- solve or sweep the 1B, 1C, 1D, or 2A physical baselines;
- produce report figures for those experiments;
- change the accepted 1A equations, code, data, or figures;
- implement Experiment 2B;
- perform a finite three-dimensional Maxwell solve;
- install COMSOL, Ansys Lumerical, Tidy3D, Meep, PETSc, SLEPc, or MPI;
- claim agreement with commercial software before an independent comparison
  has been performed.

## Acceptance criteria

The preparation task is complete when:

- `notes.md` and `notes_experiment.md` remain at the Notes 7 root;
- the approved directory structure exists beneath Notes 7;
- the isolated Windows virtual environment is installed;
- dependency imports, mesh generation/readback, and FEMWELL smoke solving
  pass;
- existing 1A tests pass unchanged;
- common structure and containment tests pass;
- direct and locked dependency records plus readable logs exist;
- 1B, 1C, 1D, and 2A folders contain planned, unit-bearing baseline records
  and five-stage README scaffolds without fabricated results;
- no required implementation or output file has been placed outside Notes 7.

