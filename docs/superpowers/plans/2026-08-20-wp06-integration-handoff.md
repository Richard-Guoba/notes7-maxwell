# WP-06 Maxwell Platform Integration Handoff

Date: 2026-08-20

Status: ready to start

## Objective

Combine the five completed preparation packages into one backward-compatible Maxwell research platform. Integrate arbitrary path geometry, resumable parameter studies, multiport scattering metrics, the separate modal workflow, and the literature benchmark matrix without weakening existing circular-bend behavior or confusing eigenmodes, reconstructed `Psi`, and driven Meep fields.

## Approved input commits

Cherry-pick these commits into one isolated WP-06 integration worktree in this order:

1. WP-01 geometry core: `3260c4b44761bb961bc3715bde0df5e22b9b51b0`
2. WP-02 study/sweep core: `2e051e36ed39aadc982b9ebaa33044743663737b`
3. WP-03 multiport core: `fa67bbe8bfba7086437dab8f7527b11bb170f255`
4. WP-04 modal workflow: `8a0cab492ba814d889c94883042aee658f8311ec`
5. WP-05 literature matrix: `243d59e1c75e0d25b75ac1574f707219d53845cb`

Do not amend, squash, or rewrite these source commits. Create a separate integration commit after completing WP-06.

## Input-package acceptance

| Package | Status | Evidence |
|---|---|---|
| WP-01 | accepted | 45 focused and 57 device tests passed |
| WP-02 | accepted | 13 tests plus mypy, flake8, and scope checks passed |
| WP-03 | accepted | 18 focused tests passed |
| WP-04 | accepted with declared capability limits | 29 tests; Experiment 1C reproduction and convergence accepted |
| WP-05 | accepted | 3 documentation checks and final review passed |

## Required reading

- `docs/research-specification.md`
- `docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md`
- `docs/superpowers/plans/2026-08-20-one-week-maxwell-checkpoint.md`
- WP-01 through WP-05 public APIs and tests

## Integration rules

- Preserve `bin/notes7-maxwell` and its old solver unchanged.
- Preserve `bin/notes7-device info`, `check`, `solve`, and `converge` behavior for the existing circular-bend case.
- Preserve `bin/notes7-modes` as a separate cross-section workflow.
- Do not combine all solver dependencies into one environment.
- Use `maxwell-device` for device integration tests and Meep runs.
- Use `maxwell-2d` for `maxwell_modes` tests and reproduction.
- Do not run unrestricted repository-wide pytest as an integration gate.
- Do not install DOLFINx/Basix into either 2D environment.
- Add tests before changing integration behavior.
- If a cherry-pick conflict appears, resolve only after comparing both public contracts; never discard a package silently.

## Physics-labeling safeguards

- `e_m` and `h_m` are declared cross-section Maxwell eigenmode profiles.
- `Psi` is a source-weighted and normalized reconstruction, not a generic field array.
- A driven Meep field is a classical finite-device scattering field and must not be named `Psi` without an explicit reconstruction layer.
- The WP-04 workflow supports isotropic, real, nondispersive scalar refractive-index inputs with a finite Dirichlet cladding boundary.
- Do not describe WP-04 as supporting arbitrary anisotropic, dispersive, absorbing, leaky, PML-normalized, or unrestricted full-vector problems.
- Do not claim that a 2D `Ez` or `Hz` device field is automatically identical to the Notes7 full-vector quasi-TE mode.
- Preserve complex amplitudes and phases through multiport analysis; do not infer them from powers.
- Radiation inferred by power balance must be labelled unmonitored power unless absorption and every other channel are independently known.

## Integration tasks

### 1. Import and API audit

- Cherry-pick all approved commits.
- Run each package's focused tests in its assigned environment before central edits.
- Record public APIs and identify adapters rather than rewriting package internals.
- Confirm source commits changed only their approved paths.

### 2. Device case schema

- Extend the device case schema with a discriminated geometry definition.
- Preserve the existing circular-bend JSON schema or add a deterministic compatibility migration.
- Add path-based geometry for straight, circular, sine/S-bend, Euler, polynomial, spline, arbitrary polygon, GDS polygon, and multiple independent paths where WP-01 supports them.
- Add typed input/output port records using WP-03 contracts.
- Validate port location, tangent, width, direction, mode band, and relationship to the geometry before importing Meep.
- Include canonical geometry, ports, and dimensional-model labels in fingerprints.

### 3. Geometry-to-Meep adapter

- Convert WP-01 polygons into deterministic Meep prisms or equivalent geometry objects.
- Preserve polygon orientation and material assignment.
- Reject self-intersection and pathological offsets before simulation.
- Keep path sampling density and geometric tolerance in the canonical case record.
- Support more than one waveguide path without merging unrelated cores accidentally.
- Add geometry-only integration tests that do not import Meep.

### 4. Multiport Meep adapter

- Map device-relative port directions to Meep monitor normals and eigenmode directions explicitly.
- Record incident, reflected, forward, backward, propagating, and evanescent status.
- Normalize complex mode amplitudes and signed flux consistently.
- Preserve mandatory straight/reference normalization for incident power and reflection subtraction.
- Pass WP-03 `ModeAmplitudeFlux` records into `compute_s_parameters()` and `analyze_multiport()`.
- Support one input with one or more outputs.
- Build a complete S-matrix by repeated single-input excitations rather than pretending one run supplies every column.
- Record power-conservation and reciprocity checks separately.
- Treat unexplained power-balance residual as a failed or unqualified result.

### 5. Study and sweep integration

- Add `sweep` and `report` commands to `bin/notes7-device`.
- Parse WP-02 `StudyConfig` records.
- Connect generated cases to the existing `check`, `solve`, and `converge` functions through a narrow runner callback.
- Preserve stable case fingerprints and artifact identity.
- Skip completed runs, preserve failed runs, honor `retry_failed`, and recover stale interrupted runs according to configuration.
- Support a low-resolution screening stage and a convergence stage for selected cases.
- Aggregate accepted, rejected, failed, incomplete, and missing results without silently dropping them.
- Write deterministic CSV and JSON summaries.
- Rank only designs with all required metrics and mark incomplete designs unranked.

### 6. Artifact integration

- Add study ID, parent case, geometry family, dimensional model, polarization, ports, source excitation, S-parameters, multiport metrics, power checks, and ranking data to manifests.
- Preserve existing `input.json`, `result.json`, fields, permittivity, plots, log, and manifest outputs.
- Ensure different studies and parameters never overwrite one another.
- Make every report row traceable to a fingerprinted run directory.

### 7. Modal workflow boundary

- Keep the WP-04 `maxwell_modes` package and `bin/notes7-modes` independent of Meep.
- Confirm its `check`, `solve`, `converge`, and `capabilities` commands remain functional in `maxwell-2d`.
- Surface capability limitations in every modal result and capability report.
- Do not invent missing full-vector `E/H`, polarization, or `Psi` outputs.
- Use the frozen Notes7 result as the reference for Experiment 1C reproduction.
- Treat enhancement beyond WP-04's delivered capabilities as a later task unless required to prevent a false claim.

### 8. Literature boundary

- Preserve WP-05 citations, reproducibility classifications, missing-data flags, and benchmark JSON.
- Do not upgrade incomplete literature cases to reproducible.
- Let future qualification reports link to benchmark records without copying unsupported values into case templates.

### 9. CLI behavior

Required device commands after integration:

```text
notes7-device info
notes7-device check CASE
notes7-device solve CASE
notes7-device converge CASE
notes7-device sweep STUDY
notes7-device report STUDY_OR_RESULT_ROOT
```

Required modal commands after integration:

```text
notes7-modes capabilities
notes7-modes check CASE
notes7-modes solve CASE
notes7-modes converge CASE
```

Each command must return a nonzero exit status for invalid input or failed execution and emit a machine-readable final record.

## Test requirements

### Device environment

Use:

`/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python`

Run:

- all WP-01 focused tests;
- all WP-02 focused tests;
- all WP-03 focused tests;
- existing `tests/maxwell_device` tests;
- new WP-06 schema, adapter, artifact, CLI, sweep, resume, and report tests.

### Modal environment

Use the activation-free `maxwell-2d` command documented in `environments/README.md`.

Run:

- all `tests/maxwell_modes` tests;
- Experiment 1C reproduction;
- Experiment 1C convergence.

### Real Meep qualification

Run outside the restricted sandbox where UCX/MPICH local IPC is permitted:

- existing circular-bend pilot solve;
- existing circular-bend convergence;
- one path-based one-output demonstration;
- one minimal two-output demonstration;
- one interrupted/resumed small sweep.

Do not run the unrestricted repository suite. Report unrelated optional-backend collection limitations separately.

## Acceptance gates

WP-06 is accepted only when:

- all source-package focused tests still pass;
- new integration tests pass;
- existing circular-bend metrics remain within the declared regression tolerance;
- old circular-bend case files remain usable;
- arbitrary path geometry reaches Meep through the new adapter;
- multiport output records preserve complex amplitude, power, phase, and direction;
- a minimal two-output device passes its declared power-balance threshold;
- a stopped sweep resumes without duplicate runs or overwritten artifacts;
- generated reports trace every row to a fingerprint;
- modal and device workflows remain separate and accurately labelled;
- no unsupported full-vector, `Psi`, absorption, radiation, or qualification claim is introduced;
- the integration worktree is clean and the final integration commit is reported.

## Required final handoff

```text
Final status:
Integration worktree:
Branch:
Integration commit hash:
Cherry-picked source commits:
Changed central files:
Device focused tests:
Modal focused tests:
Real Meep regression results:
Two-output demonstration metrics:
Sweep/resume evidence:
Review result:
Known limitations:
Deferred work:
```

## Copy-paste prompt for the WP-06 Codex window

```text
Execute WP-06 using docs/superpowers/plans/2026-08-20-wp06-integration-handoff.md in the repository /home/guoba/projects/summer-research/.worktrees/maxwell-solver. First create one isolated integration worktree. Cherry-pick the five approved commits in the exact documented order. Use test-driven development for central integration. Preserve the old solver, existing circular-bend behavior, separate environments, artifact fingerprints, and the physics-labeling safeguards. Do not run unrestricted repository-wide pytest. Complete every WP-06 acceptance gate, perform the documented environment-specific tests and real Meep regressions, create a new integration commit without amending source commits, and return the required final handoff. If an input API is incompatible or a physics quantity cannot be mapped honestly, stop that integration path and report the exact conflict rather than inventing a silent conversion.
```
