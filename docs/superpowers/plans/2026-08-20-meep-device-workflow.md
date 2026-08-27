# Meep Finite-Device Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an independent, reproducible Meep workflow for finite
waveguides and qualify it with a non-research 2D circular-bend case before any
real geometry study begins.

**Architecture:** A new `experiments.maxwell_device` package owns case
validation, geometry generation, Meep execution, metrics, artifacts, and CLI
orchestration. The launcher selects the isolated `maxwell-device` environment
without activation. A straight-waveguide normalization run is mandatory for
each bend run, and convergence reruns the same physical case at declared grid
resolutions.

**Tech Stack:** Python 3.11, PyMeep 1.34, MPICH, Pydantic 2, NumPy,
Matplotlib, pytest, JSON, NPZ.

**Spec:** `docs/waveguide-geometry-research-guideline.md`

## Global Constraints

- Do not modify `experiments.maxwell_solver` or its accepted artifacts.
- Keep the pilot explicitly marked `research_experiment: false`.
- Normalize transmitted and reflected power with a straight-waveguide run.
- Subtract incident Fourier fields before computing reflection.
- Store total transmitted flux and desired-mode transmitted power separately.
- Use a source-case-solver fingerprint for immutable result directories.
- Run production research only after pilot acceptance and convergence.

---

### Task 1: Case Contract and Circular-Bend Geometry

**Files:**

- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/__init__.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/case.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/geometry.py`
- Create: `cases/device/circular_bend_pilot.json`
- Test: `tests/maxwell_device/test_case.py`
- Test: `tests/maxwell_device/test_geometry.py`

**Interfaces:**

- Produces: `load_case(path: Path) -> DeviceCase`.
- Produces: `quarter_annulus_vertices(radius, width, segments) -> ndarray`.
- Produces: `geometry_summary(case: DeviceCase) -> dict[str, object]`.

- [ ] Write tests that reject invalid radii, PML, resolution order, and
  non-qualification pilot metadata.
- [ ] Run the focused tests and confirm they fail because the package is absent.
- [ ] Implement the minimum Pydantic contract and canonical input record.
- [ ] Implement a non-self-intersecting quarter-annulus polygon with tangent
  straight input and output sections.
- [ ] Run the focused tests and confirm they pass.

### Task 2: Metrics and Acceptance Gates

**Files:**

- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/metrics.py`
- Test: `tests/maxwell_device/test_metrics.py`

**Interfaces:**

- Consumes: raw incident, reflected, transmitted, and output-mode powers.
- Produces: `evaluate_power_metrics(...) -> PowerReport`.
- Produces: `evaluate_convergence(levels, limits) -> ConvergenceReport`.

- [ ] Write tests for insertion loss, reflection, radiation, mode purity,
  invalid normalization power, and final-level resolution drift.
- [ ] Run the tests and confirm the missing interfaces fail.
- [ ] Implement finite-number checks, physical-tolerance checks, and explicit
  acceptance decisions.
- [ ] Run the focused tests and confirm they pass.

### Task 3: Meep Backend and Standard Artifacts

**Files:**

- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py`
- Test: `tests/maxwell_device/test_artifacts.py`

**Interfaces:**

- Consumes: `DeviceCase` and one requested resolution.
- Produces: `solve_circular_bend(case, resolution) -> BendResult`.
- Produces: immutable `input.json`, `result.json`, `fields.npz`, field plots,
  `solver.log`, and `manifest.json`.

- [ ] Write artifact tests using a synthetic `BendResult`; no Meep simulation
  is permitted in unit tests.
- [ ] Run the artifact tests and confirm the missing publisher fails.
- [ ] Implement a straight normalization simulation with an eigenmode source,
  reference reflection data, and incident power.
- [ ] Implement the circular-bend simulation with reflected-flux subtraction,
  output flux, output mode decomposition, and a frequency-domain `Ez` field.
- [ ] Implement fingerprinted atomic artifact publication and SHA-256 manifest.
- [ ] Run the focused artifact tests and confirm they pass.

### Task 4: CLI and Environment-Selecting Launcher

**Files:**

- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/cli.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/__main__.py`
- Create: `bin/notes7-device`
- Test: `tests/maxwell_device/test_cli.py`
- Test: `tests/maxwell_device/test_launcher.py`

**Interfaces:**

- Produces: `notes7-device info`.
- Produces: `notes7-device check CASE`.
- Produces: `notes7-device solve CASE [--output ROOT]`.
- Produces: `notes7-device converge CASE [--output ROOT]`.

- [ ] Write CLI and launcher tests that exercise real subprocess boundaries but
  replace only the expensive Meep solve in unit tests.
- [ ] Run the tests and confirm the absent launcher and CLI fail.
- [ ] Implement environment selection, portable repository discovery, JSON
  status output, solving, caching, and convergence orchestration.
- [ ] Run the focused CLI and launcher tests and confirm they pass.

### Task 5: Qualification

**Files:**

- Create: `assets/experiments/meep_validation/` artifacts through the program.

**Interfaces:**

- Consumes: `cases/device/circular_bend_pilot.json`.
- Produces: accepted single-resolution and convergence records.

- [ ] Run `bin/notes7-device info` and verify the selected Python and Meep
  versions come from `.environments/maxwell-device`.
- [ ] Run `bin/notes7-device check cases/device/circular_bend_pilot.json`.
- [ ] Run `bin/notes7-device solve cases/device/circular_bend_pilot.json`.
- [ ] Run `bin/notes7-device converge cases/device/circular_bend_pilot.json`.
- [ ] Confirm power metrics are finite, the desired mode does not exceed total
  transmitted power beyond tolerance, and resolution drift passes the declared
  pilot limit.
- [ ] Record limitations: 2D scalar polarization, ideal lossless materials,
  circular-bend qualification only, and no research claim.
