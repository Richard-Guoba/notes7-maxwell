# Maxwell Research Platform: Parallel Worklist

Date: 2026-08-20

## Objective

Prepare a reusable, open-source assembly line for representative waveguide cross-sections, arbitrary single-waveguide paths, two-waveguide devices, and beamsplitters. Researchers should define physics and parameter ranges in configuration files. They should not need to edit Maxwell backend code for each case.

## Current baseline

- Program root: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver`
- Device launcher: `bin/notes7-device`
- Device environment: `.environments/maxwell-device`
- Current backend: Meep 1.34.0 with MPICH
- Existing supported device: 2D 90-degree circular bend
- Existing commands: `info`, `check`, `solve`, and `converge`
- Existing focused tests: 12 passing
- Pilot status: accepted at resolution 16
- Pilot modal transmission: 0.968048
- Pilot mode purity: 0.993206
- Pilot insertion loss: 0.141030 dB
- Pilot convergence drift between resolutions 14 and 18: 0.000349
- Research qualification flag: false until physical assumptions and an independent benchmark are approved

## Non-negotiable rules

- Keep `bin/notes7-maxwell` and the old solver as frozen benchmarks.
- Use legal open-source software. Meep remains the finite-device backend.
- Do not mix cross-section eigenmode results with finite-device scattering results.
- Do not report a screening result as publication-quality without convergence and independent validation.
- Every result must preserve its exact input, environment versions, fields, metrics, log, and fingerprint.
- Failed cases must be recorded and must not stop a parameter study.
- Do not let parallel Codex windows edit the same working directory.
- Use a separate git worktree for every coding work package, then use one integration window to combine completed packages.
- Only the integration work package may modify central files such as `case.py`, `cli.py`, `meep_backend.py`, `__init__.py`, and `bin/notes7-device`.

## What the researcher must provide

Complete WP-00 before any large sweep. If a value is unknown, select the recommended default rather than delaying implementation.

| Decision | Researcher input | Recommended default |
|---|---|---|
| Physical target | Abstract dielectric study or a real material platform | Reproduce the original Notes7 conditions first |
| Length unit | Unit used by all geometry and wavelength values | micrometre |
| Wavelengths | Central wavelength and optional range | Original Notes7 wavelength |
| Materials | Refractive index, permittivity, or dispersive model | Original Notes7 material definitions |
| Polarization | Ez/TM, Hz/TE, or both | Both during qualification if uncertain |
| Priority | Rank cross-sections, bends, and beamsplitters | Bend first, beamsplitter second, cross-section support shared with old solver |
| Final evidence | 2D trends only or selected 3D verification | 2D screening plus selected 3D verification |
| Deadline | Date for first results and final report | Supply actual dates |
| External data | Original Windows results and unpublished reference values | Provide paths or exported JSON/CSV files |

The researcher is not expected to write code, debug Meep, design the storage format, run repetitive sweeps, or manually build plots.

## Dependency graph

```text
WP-00 research contract
  |
  +--> WP-01 geometry core --------+
  +--> WP-02 sweep core -----------+
  +--> WP-03 multiport metrics ----+--> WP-06 central integration
  +--> WP-04 cross-section modes --+             |
  +--> WP-05 literature matrix ----+             +--> WP-07 template catalogue
                                                  |
                                                  +--> WP-08 qualification campaign
                                                  |
                                                  +--> WP-09 selected 3D verification
                                                  |
                                                  +--> WP-10 final research report
```

WP-01 through WP-05 may run in parallel in separate worktrees. WP-06 must run after their APIs and reports are available. WP-07 and WP-08 may run after WP-06. WP-09 should start only after 2D screening identifies representative designs.

## WP-00: Research contract

Owner: researcher with coordinator assistance

Deliverable: `docs/research-specification.md`

Tasks:

- Record units, coordinate conventions, time-harmonic convention, and polarization.
- Record material models and wavelength range.
- Define the relationship between Meep fields and the original variables `e_m` and `Psi`.
- Define which metrics answer each research question.
- Define parameter ranges and fabrication constraints.
- Rank all planned case families as minimum, useful, or optional.
- Define screening, convergence, and final-verification thresholds.
- Record the location of original Windows results.

Acceptance gate:

- No physical quantity has an undefined unit.
- No case has an undefined input mode or polarization.
- Every planned conclusion is connected to at least one computed metric.

## WP-01: General geometry core

Owner: Codex geometry window

Allowed new files:

- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/geometry_paths.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/geometry_import.py`
- `tests/maxwell_device/test_geometry_paths.py`
- `tests/maxwell_device/test_geometry_import.py`

Do not edit central files during this package.

Tasks:

- Define a backend-independent centerline protocol returning ordered `(x, y)` samples.
- Implement straight, circular, sine, S-bend, Euler, polynomial, and cubic-spline centerlines.
- Convert centerlines plus width into non-self-intersecting waveguide polygons.
- Support constant and variable width.
- Support multiple independent paths in one layout.
- Add arbitrary polygon input.
- Add GDS polygon import using the installed `gdstk` dependency.
- Validate minimum radius, path continuity, polygon orientation, and self-intersection.
- Keep all geometry functions free of Meep imports.
- Add deterministic unit tests for endpoints, tangent directions, width, bounds, and invalid geometry.

Acceptance gate:

- All geometry tests pass without importing Meep.
- Every curve has documented endpoints and port tangents.
- Invalid or self-intersecting geometry fails before simulation.
- Equivalent inputs produce byte-stable canonical geometry records.

Copy-paste prompt:

```text
Work on WP-01 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md. Create an isolated git worktree before editing. Touch only the files allowed by WP-01. Build the backend-independent geometry core using test-driven development. Do not modify case.py, cli.py, meep_backend.py, __init__.py, or bin/notes7-device. Report the worktree, changed files, public API, test evidence, and integration instructions.
```

## WP-02: Sweep, resume, and aggregation core

Owner: Codex sweep window

Allowed new files:

- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/study.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/sweep.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/aggregate.py`
- `tests/maxwell_device/test_study.py`
- `tests/maxwell_device/test_sweep.py`
- `tests/maxwell_device/test_aggregate.py`

Do not edit central files during this package.

Tasks:

- Define a typed study configuration with base case, parameter axes, constraints, and ranking metrics.
- Generate Cartesian sweeps and explicit parameter lists deterministically.
- Provide stable fingerprints before launching a solver.
- Detect completed, failed, incomplete, and stale cases.
- Resume without rerunning completed fingerprints.
- Record failures without stopping remaining cases.
- Support a low-resolution screening stage and a convergence stage for selected cases.
- Aggregate result JSON files into CSV and JSON summary tables.
- Rank designs by loss, footprint, mode purity, imbalance, and robustness.
- Keep the core independent of Meep so it can be tested quickly.

Acceptance gate:

- A synthetic study can stop halfway and resume without duplicate execution.
- Invalid combinations are filtered with recorded reasons.
- Aggregation handles accepted, rejected, failed, and missing results.
- Output ordering and fingerprints are deterministic.

Copy-paste prompt:

```text
Work on WP-02 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md. Create an isolated git worktree before editing. Touch only the files allowed by WP-02. Implement the backend-independent study, sweep, resume, and aggregation core using test-driven development. Do not modify central CLI or backend files. Report the public API, test evidence, and exact integration calls needed by WP-06.
```

## WP-03: Multiport metrics and monitor contract

Owner: Codex multiport window

Allowed new files:

- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/ports.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/multiport.py`
- `tests/maxwell_device/test_ports.py`
- `tests/maxwell_device/test_multiport.py`

Do not edit central files during this package.

Tasks:

- Define typed input and output ports with position, tangent, width, mode band, and direction.
- Define a solver-neutral mode-amplitude and flux record.
- Compute complex S-parameters from incident and outgoing modal amplitudes.
- Compute reflection, total transmission, modal transmission, splitting ratio, imbalance, excess loss, radiation, and output phase difference.
- Support one input with one, two, or more outputs.
- Define power-conservation and reciprocity checks.
- Handle zero power, evanescent modes, backward modes, and numerical noise explicitly.
- Document the Meep monitor and eigenmode-coefficient data needed by the future integration layer.

Acceptance gate:

- Synthetic lossless 50:50, asymmetric, reflective, and lossy devices produce expected metrics.
- Metric definitions and sign conventions are documented.
- Power-balance failures identify the missing or inconsistent term.

Copy-paste prompt:

```text
Work on WP-03 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md. Create an isolated git worktree before editing. Touch only the files allowed by WP-03. Implement typed port definitions, multiport mode records, S-parameters, beamsplitter metrics, and synthetic tests. Keep the package independent of Meep and do not modify central files. Report the public API and the exact Meep data required by WP-06.
```

## WP-04: Cross-section eigenmode workflow

Owner: Codex modes window

Allowed new files:

- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/`
- `bin/notes7-modes`
- `cases/modes/`
- `tests/maxwell_modes/`
- `docs/maxwell-modes-workflow.md`

Do not edit the existing `maxwell_device` central files during this package.

Tasks:

- Wrap the existing Notes7/FEMWELL capability behind a stable cross-section case schema.
- Support rectangular, circular, elliptical, polygonal, slot, ridge, and multi-region sections where the backend permits.
- Emit effective index, propagation constant, mode fields, confinement factor, effective area, and polarization fraction.
- Preserve the original `e_m` and `Psi` terminology with an explicit mapping to computed fields.
- Add a backend capability report so unsupported shapes fail clearly.
- Store outputs using the same artifact principles as the device workflow.
- Reproduce at least one existing Notes7 case without changing the old solver.

Acceptance gate:

- `check`, `solve`, and `converge` are available through `bin/notes7-modes`.
- One original Notes7 result is reproduced within a documented tolerance.
- Unsupported geometries fail during validation rather than deep inside the backend.

Copy-paste prompt:

```text
Work on WP-04 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md. Create an isolated git worktree before editing. Build a separate maxwell_modes package and launcher without modifying the frozen old solver or maxwell_device central files. Use the existing Notes7/FEMWELL backend where appropriate, preserve e_m and Psi mappings, and use test-driven development. Report reproduced values, tolerances, test evidence, and limitations.
```

## WP-05: Literature and benchmark matrix

Owner: Codex literature window

Allowed new files:

- `docs/literature/waveguide-benchmark-matrix.md`
- `docs/literature/sources.bib`
- `docs/literature/benchmark-data/`

Do not modify code during this package.

Tasks:

- Find primary literature or official benchmark examples for representative cross-sections, circular or Euler bends, directional couplers, Y-junctions, and MMI or adiabatic splitters.
- Prefer papers with sufficient geometry, material, wavelength, polarization, and numerical details for reproduction.
- Record DOI or stable source URL, geometry, materials, wavelength, metric, reference value, and known ambiguity.
- Separate directly reported values from values inferred from plots.
- Identify one minimum benchmark per major family.
- Do not use copied proprietary software or unverifiable secondary summaries.

Acceptance gate:

- Every selected benchmark is reproducible from disclosed parameters or is explicitly marked incomplete.
- Every numerical reference value has a primary-source citation.
- At least one practical benchmark exists for each major family.

Copy-paste prompt:

```text
Work on WP-05 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md. Create an isolated worktree. Search primary literature and official solver examples for reproducible cross-section, bend, directional-coupler, Y-junction, and MMI or adiabatic-splitter benchmarks. Touch only the WP-05 documentation files. Record exact parameters, metrics, values, citations, ambiguities, and reproduction priority. Do not modify code.
```

## WP-06: Central integration

Owner: one Codex integration window only

Dependencies: WP-01, WP-02, WP-03, and WP-04 complete

Central files may be modified only here.

Tasks:

- Integrate geometry discriminated unions into the device case schema.
- Integrate typed ports into geometry layouts.
- Translate geometry polygons into Meep objects.
- Add multiport Meep monitors and mode decomposition.
- Add `sweep` and `report` CLI commands.
- Preserve existing circular-bend case compatibility.
- Preserve mandatory straight normalization for reflection and transmission.
- Extend artifact manifests for study IDs, parent cases, ports, S-parameters, and ranking.
- Add integration tests for check, solve, converge, sweep, resume, and report.
- Update environment and workflow documentation only where required.

Acceptance gate:

- Existing 12 focused tests still pass.
- New focused tests pass.
- The existing circular-bend pilot reproduces its previous metrics within tolerance.
- A two-output synthetic or minimal Meep device closes its power balance.
- A stopped study resumes without overwriting or duplication.

Copy-paste prompt:

```text
Work on WP-06 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md after WP-01 through WP-04 are complete. Use one isolated integration worktree. Integrate their public APIs into case.py, geometry.py, meep_backend.py, artifacts.py, cli.py, __init__.py, and bin/notes7-device. Preserve circular-bend compatibility and use test-driven development. Run the focused suite and pilot regression. Report behavior changes, metrics, tests, and unresolved scientific assumptions.
```

## WP-07: Representative template catalogue

Owner: Codex templates window

Dependencies: WP-06 complete

Deliverables:

- `cases/device/templates/`
- `studies/templates/`
- `docs/case-catalogue.md`

Required minimum templates:

- Straight reference waveguide
- Circular bend
- Euler bend
- Sine S-bend
- Cubic-spline arbitrary path
- GDS or polygon-defined path
- Directional coupler
- Symmetric Y-junction
- Asymmetric Y-junction
- One MMI or adiabatic splitter

Tasks:

- Give every parameter a unit and documented physical meaning.
- Include safe screening ranges and constraint rules.
- Include a low-cost demonstration study for every family.
- Include expected ports, metrics, and acceptance checks.
- Mark templates as demonstration, benchmark, or research candidate.

Acceptance gate:

- Every template passes `check`.
- Every family has at least one low-cost demonstration solve.
- No demonstration template claims research validity.

Copy-paste prompt:

```text
Work on WP-07 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md after WP-06. Create the representative device and study templates without changing backend code. Run check for every template and one low-cost demonstration solve per family. Record exact commands, result locations, metrics, and unsupported cases.
```

## WP-08: Qualification campaign

Owner: Codex qualification window

Dependencies: WP-05, WP-06, and WP-07 complete

Tasks:

- Reproduce the selected straight-waveguide benchmark.
- Reproduce one bend benchmark.
- Reproduce one directional-coupler benchmark.
- Reproduce one beamsplitter benchmark.
- For each benchmark, vary resolution, PML thickness, padding, decay threshold, and port location.
- Record numerical uncertainty separately from disagreement with literature.
- Compare with original Windows Notes7 results where physically equivalent.
- Reject comparisons where equations, dimensions, polarization, or boundary conditions are not equivalent.
- Produce a qualification report with accepted scope and known limitations.

Acceptance gate:

- Power balance is within the research specification tolerance.
- Two finest meshes satisfy convergence limits.
- PML, padding, and port-position changes satisfy sensitivity limits.
- Literature differences are within declared tolerance or explained.
- The report clearly states which geometries and metrics are qualified.

Copy-paste prompt:

```text
Work on WP-08 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md after WP-05 through WP-07. Run the four-family qualification campaign. Do not change numerical thresholds after seeing results without recording the reason. Compare only physically equivalent cases. Produce the qualification report, machine-readable tables, plots, exact commands, and result paths. Distinguish numerical uncertainty from model disagreement.
```

## WP-09: Selected 3D verification

Owner: Codex 3D window

Dependencies: WP-08 identifies representative designs

Tasks:

- Select only the strongest or scientifically critical designs.
- Define vertical geometry, substrate, cladding, and 3D input eigenmode.
- Run coarse feasibility first.
- Perform convergence and domain checks on final selected cases.
- Compare 2D and 3D effective index, transmission, loss, splitting ratio, and field distribution.
- State which 2D trends survive and which do not.

Acceptance gate:

- Each 3D case has a physically documented vertical stack.
- The source excites the intended 3D mode.
- The report separates dimensional-model error from discretization error.

Copy-paste prompt:

```text
Work on WP-09 in docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md only after WP-08 selects representative designs. Prepare and run selected 3D Meep verification cases, not the full catalogue. Document the vertical stack and mode, perform convergence checks, compare 2D and 3D metrics, and report which conclusions remain valid.
```

## WP-10: Final research report

Owner: Codex reporting window with researcher approval

Dependencies: WP-08 complete; WP-09 complete if 3D evidence is required

Tasks:

- Aggregate accepted results only.
- Present field maps, modal quantities, parameter effects, sensitivity, and uncertainty.
- Compare representative geometries using consistent axes and definitions.
- Identify dimensionless or normalized relationships where supported by data.
- Separate observations, fitted relationships, physical interpretations, and unsupported hypotheses.
- Include literature comparison and exact reproducibility references.
- Include rejected cases and explain why they are not used for conclusions.

Acceptance gate:

- Every reported number links to a fingerprinted result.
- Every scientific claim identifies supporting cases and uncertainty.
- No screening-only or rejected result appears as final evidence.

## Coordinator checklist

- [ ] Obtain the WP-00 researcher decisions.
- [ ] Create separate worktrees for WP-01 through WP-05.
- [ ] Collect APIs, tests, limitations, and commit identifiers from each window.
- [ ] Run WP-06 in one integration worktree.
- [ ] Confirm circular-bend regression before adding templates.
- [ ] Run WP-07 template demonstrations.
- [ ] Review WP-05 benchmark suitability before expensive qualification.
- [ ] Run WP-08 and approve the qualified scope.
- [ ] Select only necessary cases for WP-09.
- [ ] Run the maximum-plan parameter studies using qualified templates.
- [ ] Produce WP-10 from accepted, traceable results.

## Minimum path if time becomes critical

Complete WP-00, WP-01, WP-02, WP-03, WP-06, and a reduced WP-07 containing circular bend, Euler bend, directional coupler, and symmetric Y-junction. Qualify one bend and one beamsplitter in WP-08. Perform 3D verification only for the final best bend and best splitter.

## Full preparation completion definition

Preparation is complete when:

- Every maximum-plan family has a configuration template.
- Researchers can create cases without editing Python.
- Arbitrary paths and multiple waveguides are supported.
- Cross-section and device outputs are clearly separated.
- Multiport power and phase metrics are available.
- Sweeps resume safely and never overwrite fingerprints.
- Reports are generated from machine-readable artifacts.
- One benchmark per major family has passed qualification.
- Selected designs have a documented 3D verification route.
