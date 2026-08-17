# WSL Notes 7 Maxwell Solver Design

**Date:** 2026-08-17  
**Status:** Approved for implementation  
**Scope:** Notes 7 project and numerical environments only

## Purpose

Build a Linux-native Python Maxwell solver foundation for Notes 7 that is
simple to operate, numerically defensible, and ready to grow. The user supplies
the physical problem and desired outputs; the project performs meshing,
backend selection, solving, validation, artifact publication, and field
visualization.

The first release must:

1. reproduce the analytic reference solutions for Experiments 1A and 1B;
2. reproduce the accepted Python/FEM results for 1B, 1C, 1D, and 2A;
3. generate clear geometry, mesh, field, phase, intensity, power-flow, and
   convergence diagrams;
4. expose one consistent command and input format;
5. prove genuine three-dimensional capability with a small, analytically
   verifiable Maxwell eigenproblem; and
6. reject or clearly label results that fail numerical acceptance gates.

The project is analogous to COMSOL at the workflow level. It does not rebuild
general-purpose meshing, sparse linear algebra, eigensolvers, or every COMSOL
physics feature.

## Existing reference state

The Windows Notes 7 workspace already contains:

- analytic/reference work for 1A and 1B;
- accepted 1B, 1C, 1D, and 2A drivers, results, field data, figures, and
  convergence records;
- shared FEMWELL/scikit-fem geometry, mode, source, modal-analysis,
  convergence, artifact, and plotting modules; and
- a Windows Python 3.12 environment whose accepted lock includes FEMWELL
  0.1.12, scikit-fem 12.0.2, Gmsh 4.15.2, NumPy 2.5.2, and SciPy 1.18.0.

These accepted artifacts are the cross-platform regression corpus. They are
not overwritten during WSL migration or verification.

## User experience

The normal entry point is:

```bash
notes7-maxwell solve <case.json>
```

Supporting commands are:

```bash
notes7-maxwell check <case.json>
notes7-maxwell converge <case.json>
notes7-maxwell plot <result-directory>
notes7-maxwell verify-environment
notes7-maxwell list-backends
```

The user declares geometry, materials, wavelength or frequency, source or
requested modes, boundary conditions, numerical controls, requested outputs,
and acceptance criteria. The launcher hides environment and backend details.

A run follows this visible workflow:

```text
validate input
    -> construct geometry and material regions
    -> generate or load a mesh
    -> assemble the declared Maxwell problem
    -> solve with the selected backend
    -> normalize and phase-fix fields
    -> calculate physical observables
    -> run numerical acceptance gates
    -> generate data, diagrams, and a report
    -> publish atomically only when accepted
```

## Scope and non-goals

### Included

- analytic circular and slab reference calculations;
- two-dimensional uniform-waveguide eigenmodes;
- two-dimensional coupled-waveguide supermodes;
- complex electric and magnetic fields;
- modal normalization, overlaps, propagation constants, and coupling data;
- reproducible parameter records, convergence studies, and diagrams;
- a minimal three-dimensional PEC cavity eigenmode benchmark; and
- an extension boundary for later driven three-dimensional problems.

### Excluded from the first release

- a graphical geometry editor or general desktop GUI;
- a research-scale three-dimensional directional coupler;
- port excitation and scattering-matrix extraction;
- production PML, radiation-loss, or finite-junction claims;
- optimization, inverse design, or automatic parameter search;
- proprietary PDK integration;
- rebuilding FEM, sparse solvers, PETSc, or SLEPc from first principles; and
- migration of Codex configuration, credentials, plugins, skills, caches, or
  account data.

Unsupported analyses must fail clearly. The solver must not silently replace
a requested physical problem with an easier model.

## Migration and filesystem safety

The Windows Notes 7 directory is a read-only migration source.

1. Wait until the separate 2A task has stopped writing before creating the
   final source snapshot.
2. Do not modify, delete, rename, or publish into the Windows workspace from
   WSL.
3. Do not migrate the Windows `.venv`, `__pycache__`, caches, temporary run
   directories, or installation logs.
4. Preserve source, notes, baseline parameter files, tests, and accepted
   reference artifacts.
5. Create a SHA-256 manifest for all imported source and accepted-reference
   files before work begins.
6. Copy the working project into the native WSL filesystem at
   `$HOME/projects/summer-research/`. Do not run numerical builds or
   simulations from `/mnt/d`.
7. If the imported project has no Git repository, initialize Git only in the
   WSL copy and create a baseline-import commit.

Microsoft recommends native Linux storage for Linux tools because repeated
access through mounted Windows filesystems adds cross-filesystem overhead:
<https://learn.microsoft.com/en-us/windows/wsl/filesystems>.

## Analysis types and backend selection

The first schema recognizes:

| Analysis type | Initial use | Backend |
|---|---|---|
| `analytic_mode` | 1A and analytic 1B | SciPy analytic/root functions |
| `waveguide_mode_2d` | numerical 1B, 1C, and 1D | scikit-fem/FEMWELL |
| `coupled_waveguide_mode_2d` | 2A | scikit-fem/FEMWELL |
| `cavity_eigenmode_3d` | minimal PEC cavity proof | DOLFINx/PETSc/SLEPc |

Backend choice is deterministic from the analysis type and declared model.
The result record names the selected backend and all resolved versions.

## Environment design

Use WSL 2 with a supported Ubuntu LTS distribution. Install project
environments beneath the Linux user's home directory. Do not install project
packages globally or with `--user`.

### Two-dimensional environment

Create a Python 3.12 environment containing:

- NumPy;
- SciPy;
- Matplotlib;
- Pillow;
- Shapely;
- Gmsh;
- meshio;
- scikit-fem;
- FEMWELL 0.1.12; and
- pytest.

The Windows lock is evidence, not a Linux installation file. Resolve and
record a Linux-compatible direct declaration and full lock:

```text
requirements-linux-2d.in
requirements-linux-2d.lock
```

Attempt to match accepted direct versions where Linux-compatible. Record the
Python implementation, package set, BLAS/LAPACK provider, Gmsh version,
operating system, CPU architecture, and command history.

### Three-dimensional environment

Create a separate matched environment containing:

- the stable DOLFINx release;
- complex-valued PETSc and petsc4py;
- complex-valued SLEPc and slepc4py;
- mpi4py and one consistent MPI implementation;
- Gmsh and mesh conversion support;
- NumPy and SciPy;
- PyVista or equivalent VTK-based visualization; and
- pytest.

As of the design date, the official FEniCSx documentation lists DOLFINx
0.11.0.post0 as the latest release: <https://docs.fenicsproject.org/>. Pin the
versions actually installed rather than following a moving `latest` target.

Do not mix incompatible apt and Conda MPI runtimes. Verification must prove
that `PETSc.ScalarType` is complex, SLEPc imports against the same PETSc, and
both serial and two-process MPI runs work. The official DOLFINx project lists
Linux apt, Conda, Docker, and Spack routes and documents real/complex
containers: <https://github.com/FEniCS/dolfinx>. SLEPc documents matched
complex builds at <https://slepc.upv.es/release/documentation/faq.html>.

An official stable DOLFINx container is a documented fallback only if the
native WSL environment cannot be resolved. A fallback requires a failure
record and must still provide reproducible version and invocation records.

### One launcher across two environments

The `notes7-maxwell` launcher dispatches to the appropriate environment. A
normal user does not activate environments or select solver libraries
manually. Cross-environment calls use explicit executables in subprocesses or
a reproducible environment runner; they do not rely on an ambient `PATH`.

## Case schema

Every case is a versioned, machine-readable record. Its top-level structure
contains:

```json
{
  "schema_version": 1,
  "case_id": "1c_rectangular",
  "analysis_type": "waveguide_mode_2d",
  "geometry": {},
  "materials": {},
  "wavelength": {},
  "boundary_conditions": {},
  "source": {},
  "solver": {},
  "outputs": {},
  "acceptance": {}
}
```

Requirements:

- every dimensional value carries an explicit unit;
- internal conversion follows one documented unit convention;
- tensors and complex values use an unambiguous JSON representation;
- boundary conditions are explicit;
- no physical or numerical value exists only in plotting code;
- all defaults are materialized into the accepted result record; and
- input validation completes before meshing or solving.

The published 1A-2A cases carry locked acceptance limits. A user may request
stricter limits. A run with weaker limits is labelled `computed-unaccepted`
and cannot replace an accepted reference.

## Software architecture

Add a thin orchestration package without moving or rewriting the accepted
experiment drivers:

```text
experiments/maxwell_solver/
|-- cli.py
|-- schema.py
|-- model.py
|-- backend_registry.py
|-- backends/
|   |-- analytic.py
|   |-- femwell_2d.py
|   `-- dolfinx_3d.py
|-- validation/
|   |-- residuals.py
|   |-- convergence.py
|   |-- normalization.py
|   `-- regression.py
|-- visualization/
|   |-- fields_2d.py
|   `-- fields_3d.py
`-- artifacts/
    |-- records.py
    `-- publication.py
```

Initial FEMWELL adapters call the existing 1B-2A implementations. Common
model and result records contain ordinary arrays and serializable metadata;
backend-specific DOLFINx or FEMWELL objects do not leak across the interface.

Each unit has one responsibility:

- schema/model: validated problem descriptions;
- backend registry: deterministic capability and environment selection;
- backends: geometry-to-solution execution;
- validation: physics and numerical acceptance decisions;
- visualization: plots and portable visualization exports; and
- artifacts: safe serialization, manifests, and atomic publication.

## Reuse and efficiency

Efficiency follows physical dependencies:

- analytic solutions are preferred when applicable;
- two-dimensional models are preferred for structures uniform along the
  propagation direction;
- source-only changes may reuse accepted modes at unchanged geometry,
  materials, frequency, boundaries, and numerical settings;
- geometry, materials, frequency, boundary, mesh, or solver changes trigger
  the affected rebuild and solve;
- cache keys are cryptographic fingerprints of all physical and numerical
  inputs plus backend versions;
- sparse, shift-targeted eigensolvers are used;
- MPI is used only where it provides value; and
- the accepted first 3D benchmark uses at most 250,000 degrees of freedom and
  at most two MPI processes for its required comparison run.

The setup reports available CPU and memory before choosing defaults. It does
not edit Windows `.wslconfig`, WSL memory, swap, or other system settings
without separate authorization.

## Visualization requirements

### Two-dimensional outputs

Every applicable result produces:

- geometry and material boundaries;
- mesh and refinement regions;
- signed real and imaginary electric-field components;
- signed magnetic-field components;
- electric intensity `|E|^2`;
- field phase;
- longitudinal Poynting flux;
- individual mode profiles;
- source-to-mode projections; and
- convergence plots.

Plots retain signed and phase-sensitive information. Magnitude-only plots are
supplementary, not replacements for complex fields.

### Three-dimensional outputs

The minimal 3D result produces:

- geometry and tetrahedral mesh views;
- orthogonal x, y, and z field slices;
- electric-field magnitude;
- selected signed field components;
- phase;
- down-sampled vector arrows;
- at least one field isosurface;
- a mesh-convergence plot; and
- VTK, XDMF, or ADIOS data suitable for interactive inspection.

Nedelec edge fields are interpolated into an appropriate discontinuous space
for artifact-free visualization. They are not plotted as if they were
ordinary nodal vectors. DOLFINx demonstrates this conversion at
<https://docs.fenicsproject.org/dolfinx/v0.9.0/python/demos/demo_interpolation-io.html>.

## Cross-platform 1A-2A validation

The accepted Windows JSON/NPZ/mesh records are reference data. Linux results
are compared by physical invariants, not bitwise mesh, array, or PNG equality.

Checks include:

- analytic roots and effective indices for 1A and 1B;
- guided-mode index and propagation-constant bounds;
- power normalization and deterministic phase conventions;
- algebraic eigenpair residuals;
- confinement and effective area;
- complex source overlaps and probability closure;
- mesh, domain, and element-order sensitivity;
- 2A even/odd global-mode identification;
- localized-basis Gram and reconstruction checks;
- coupling coefficient and transfer lengths; and
- the complete artifact inventory.

Initial acceptance limits retain the existing Notes 7 gates:

- power-normalization error below `1e-6`;
- generalized-eigenpair residual below `1e-8`;
- accepted effective-index difference from the reference below `1e-3`;
- probability or channel closure error below `1e-3`;
- tracked-mode absolute overlap at least `0.80`;
- 1B analytic dimensionless targets within `1e-5`; and
- applicable 2A localized-basis validation quantities below `1e-3`.

Cross-platform tolerances may change only with numerical evidence and an
explicit review. They are not weakened merely to make a run pass.

## Minimal three-dimensional benchmark

Use a non-cubic vacuum rectangular cavity with perfect electric conductor
walls and analytically known resonant frequencies. Select a non-degenerate
target such as a suitable TE101 mode.

The benchmark includes:

- parametric three-dimensional geometry;
- a Gmsh tetrahedral mesh;
- first-kind Nedelec `H(curl)` elements;
- the complex curl-curl generalized Maxwell eigenproblem;
- the PEC tangential-electric-field boundary;
- a shift-targeted SLEPc eigensolve;
- analytic cavity-frequency evaluation;
- coarse, medium, and fine mesh levels;
- an algebraic eigenpair residual;
- serial and two-process MPI execution; and
- the required 3D diagrams and field exports.

Acceptance requires:

- fine-mesh frequency error below 2 percent;
- fine-mesh error lower than coarse-mesh error;
- algebraic residual below `1e-8`;
- relative serial/two-process eigenfrequency difference below `1e-8`;
- finite field values and nonzero physical mode energy; and
- readable diagrams and portable field exports.

An accepted result retains `status: smoke-test` and
`research_experiment: false`. It is not a Notes 7 research result and does
not claim working ports, PML, radiation loss, or finite-device scattering.
DOLFINx provides an official Maxwell/SLEPc eigenmode example at
<https://docs.fenicsproject.org/dolfinx/v0.10.0.post0/python/demos/demo_half_loaded_waveguide.html>.

## Artifacts and publication

Each run is written first to a temporary directory and contains, as
applicable:

```text
input.json
result.json
validation.json
environment.json
manifest.json
solver.log
mesh.msh
fields.npz or portable 3D field data
geometry.png
mesh.png
electric_field.png
magnetic_field.png
intensity.png
phase.png
poynting_vector.png
convergence.png
```

WSL regression and smoke-test runs publish beneath
`assets/experiments/wsl_validation/{case_id}/{case_fingerprint}/`. They do not
publish into the canonical Windows-reference directories.

Accepted publication is atomic. A failed run cannot replace an accepted run.
Result status is one of:

```text
planned
smoke-test
computed-unaccepted
implemented
accepted
failed
```

Complex arrays store explicit real and imaginary components where the file
format does not preserve complex values natively. Every artifact is named in
the manifest with its hash, format, physical meaning, units, and generating
case fingerprint.

## Failure handling

The system rejects invalid dimensions, missing units, nonphysical material
values, malformed geometry, absent material regions, undefined boundaries,
incompatible analysis requests, empty meshes, missing modes, failed
normalization, nonconvergence, and unclosed ledgers.

Failures:

- return a nonzero process status;
- preserve a structured error record and solver log;
- identify the failed stage and acceptance gate;
- retain prior accepted artifacts; and
- never promote a result based only on a visually plausible plot.

## Testing strategy

Tests cover:

- schema, unit, and complex-value validation;
- deterministic backend selection;
- analytic 1A and 1B regression values;
- Linux execution of numerical 1B-2A;
- geometry and material tags;
- mesh validity and containment;
- mode phase, power normalization, and overlap;
- residual and convergence decisions, including deliberate failures;
- cache reuse and invalidation;
- complex serialization and manifests;
- atomic publication and failed-publication preservation;
- required 2D and 3D diagrams;
- the 3D cavity analytic comparison; and
- serial and two-process MPI execution.

Windows environment tests remain Windows-specific. New WSL tests are added
instead of weakening Windows assertions. Scientific tests shared by both
platforms remain platform-neutral.

## Delivery sequence

1. **Stable import:** create the read-only source snapshot, hashes, Linux
   working copy, and baseline Git commit.
2. **Environments:** create, lock, and smoke-test the isolated 2D and 3D
   environments.
3. **Common launcher:** implement schema validation, backend registry,
   explicit dispatch, run records, and help output.
4. **Reference adapters:** expose analytic 1A/1B and accepted 1B-2A drivers
   through the common interface.
5. **Cross-platform regression:** reproduce physical invariants and diagrams
   without overwriting accepted Windows data.
6. **Minimal 3D proof:** implement and converge the PEC cavity benchmark in
   serial and MPI.
7. **Documentation and final verification:** publish environment records,
   usage instructions, regression evidence, limitations, and the next
   capability recommendation.

## Deliverables

- migration and SHA-256 source manifest;
- Linux baseline Git commit in the WSL copy;
- `requirements-linux-2d.in` and locked 2D dependency record;
- locked DOLFINx/PETSc/SLEPc/MPI environment record;
- idempotent WSL bootstrap and verification entry points;
- environment audit report;
- `notes7-maxwell` launcher and documented case schema;
- 1A-2A cross-platform regression report;
- minimal 3D cavity report;
- required 2D and 3D field diagrams and portable field data;
- convergence and acceptance evidence;
- complete automated test results;
- concise WSL usage guide; and
- explicit limitations and recommended next capability.

## Completion criteria

The foundation is complete only when:

1. the project runs from the native WSL filesystem;
2. both environments reproduce from their locked records;
3. one launcher checks, solves, converges, and plots supported cases;
4. analytic 1A and 1B validation passes;
5. numerical 1B, 1C, 1D, and 2A regression passes;
6. the 3D cavity passes analytic, residual, convergence, field-export, and
   MPI checks;
7. all required diagrams are generated;
8. a failed gate cannot publish an accepted result;
9. the Windows workspace and accepted references remain unchanged; and
10. documentation explains how to add a later analysis type or backend
    without changing existing case semantics.

## Planned next capability

After this foundation is accepted, the next design should be a finite,
frequency-domain, driven Maxwell problem with explicit ports, PML, power
ledger, and scattering-matrix validation. It should begin with a small
analytically or independently verifiable case before attempting the Notes 7
three-dimensional directional coupler.
