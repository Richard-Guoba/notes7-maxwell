# WP-08B Requalification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce source-pinned, fail-closed qualification evidence for one two-dimensional bend and one symmetric Y-junction beamsplitter under the unchanged WP-08 numerical gates.

**Architecture:** Add explicit fixed-cell and monitor-plane controls to the device case contract, plus a reusable qualification-identity module that distinguishes convergence identity from one-factor sensitivity lineage. A new WP-08B orchestrator runs geometry preflight, R10/R14/R18 screening, conditional sensitivity, and immutable reporting for new S-bend, connected-Y, and Euler-fallback cases without modifying prior WP-08 evidence.

**Tech Stack:** Python 3.12, Pydantic 2, NumPy, Matplotlib, PyMeep, pytest, JSON/CSV/NPZ evidence bundles.

**Spec:** `docs/superpowers/specs/2026-08-21-wp08b-requalification-design.md`

## Global Constraints

- Start lineage at `fad2ca4b8ce079fb721eeea3652837ef2768f743`; producer commits must be clean and exact.
- Permanent result root: `/home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`.
- Preserve all WP-08 evidence and never write below the old `wp08-qualification` root.
- Fixed gates: residual `<= 0.02`, transmission `<= 1.02`, R14-to-R18 drift `<= 0.02`, decay `<= 0.001`, purity usable in `[0,1]` and `>= 0.95`, per-output Y purity `>= 0.95`, Y imbalance `<= 0.02`, each sensitivity delta `<= 0.02`.
- Never clip or hide signed residuals, negative flux, transmission overshoot, or outgoing-power overshoot.
- Convergence changes resolution only; sensitivity changes one documented factor and its permitted dependent cell-size fields.
- Do not run sensitivity for a case that fails geometry, source identity, power accounting, decay, purity, imbalance, or convergence.
- Do not modify or advance directional-coupler or MMI cases. Do not run 3D simulations.
- Do not run unrestricted repository-wide pytest.

---

### Task 1: Fixed physical cell and monitor-only displacement contract

**Files:**
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/case.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/geometry.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py`
- Test: `tests/maxwell_device/test_wp08b_case_controls.py`

**Interfaces:**
- Produces: `Boundaries.cell_size_um: tuple[float, float] | None`.
- Produces: `Solver.monitor_displacements_um: dict[str, float]` where positive displacement means toward the device.
- Produces: `monitor_port(port: Port, displacement_um: float) -> Port` in `meep_backend.py`.
- Preserves: path geometry, source position, path-port lead records, materials, and lead dimensions when monitor displacement changes.

- [ ] **Step 1: Write fixed-cell failing tests**

```python
CASE_PATH = PROJECT_ROOT / "cases/device/wp08-smooth-s-bend-screening.json"

def test_explicit_cell_is_used_without_resolution_rounding():
    base = load_case(CASE_PATH)
    case = base.model_copy(update={
        "boundaries": base.boundaries.model_copy(update={"cell_size_um": (30.0, 8.0)})
    })
    layout = build_path_layout(case)
    assert layout.cell_size == (30.0, 8.0)
    assert all(layout.cell_size[axis] >= layout.natural_cell_size[axis] for axis in (0, 1))

def test_too_small_explicit_cell_is_rejected():
    base = load_case(CASE_PATH)
    with pytest.raises(ValueError, match="explicit cell does not contain"):
        build_path_layout(base.model_copy(update={
            "boundaries": base.boundaries.model_copy(update={"cell_size_um": (1.0, 1.0)})
        }))
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_case_controls.py`

Expected: collection or assertion failure because explicit cell and `natural_cell_size` do not exist.

- [ ] **Step 3: Implement explicit fixed cells**

Add the optional positive two-value field to `Boundaries`. Extend `PathDeviceLayout` with `natural_cell_size`. In `build_path_layout`, retain the natural geometry center, reject an explicit dimension smaller than the natural PML-plus-padding extent within `geometric_tolerance_um`, and use the explicit dimensions verbatim for `cell_size` and derived `field_size`.

- [ ] **Step 4: Write monitor-only displacement failing tests**

```python
def test_monitor_displacement_changes_plane_only():
    base = load_case(CASE_PATH)
    moved = base.model_copy(update={
        "solver": base.solver.model_copy(update={"monitor_displacements_um": {"out": 0.5}})
    })
    assert build_path_layout(moved).canonical_geometry == build_path_layout(base).canonical_geometry
    assert path_port_lead_records(moved, build_path_layout(moved)) == path_port_lead_records(base, build_path_layout(base))
    assert monitor_port(build_path_layout(moved).ports[1], 0.5).position == pytest.approx((10.0, 2.0))
    assert build_path_layout(moved).ports[1].position == pytest.approx((10.5, 2.0))

def test_monitor_displacement_rejects_nonuniform_or_unknown_port():
    base = load_case(CASE_PATH)
    with pytest.raises(ValueError, match="unknown monitor port"):
        DeviceCase.model_validate({**base.model_dump(), "solver": {**base.solver.model_dump(), "monitor_displacements_um": {"missing": 0.5}}})
```

- [ ] **Step 5: Run the monitor tests and verify RED**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_case_controls.py`

Expected: failure because the solver field and monitor-plane transform are absent.

- [ ] **Step 6: Implement monitor-only displacement**

Add the finite displacement mapping with a default empty mapping. Cross-validate keys against ports and prove each displaced plane remains on the same declared straight path and inside its endpoints. In `solve_path_device`, keep `_path_source`, reference geometry, path geometry, and lead objects on base ports; create displaced copies only for reference/reflection/output flux monitors and their eigenmode coefficients.

- [ ] **Step 7: Run focused tests and commit**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_case_controls.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_wp06_schema_geometry.py`

Commit: `feat(wp08b): add fixed cell and monitor plane controls`

### Task 2: Exact convergence and one-factor lineage validation

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/qualification.py`
- Create: `tests/maxwell_device/test_wp08b_identity.py`

**Interfaces:**
- Produces: `convergence_parent_record(case: DeviceCase) -> dict[str, object]`.
- Produces: `validate_convergence_lineage(cases: Sequence[DeviceCase]) -> dict[str, object]`.
- Produces: `validate_sensitivity_variant(parent: DeviceCase, variant: DeviceCase, factor: Literal["pml", "padding", "port"]) -> dict[str, object]`.
- Produces: `qualification_failures(metrics, *, per_output_purities=None, imbalance=None, drift=None) -> tuple[str, ...]`.

- [ ] **Step 1: Write convergence identity failing tests**

```python
CASE_PATH = PROJECT_ROOT / "cases/device/wp08-smooth-s-bend-screening.json"

def test_convergence_allows_only_resolution():
    base = load_case(CASE_PATH)
    levels = [base.model_copy(update={"solver": base.solver.model_copy(update={"resolution": r})}) for r in (10, 14, 18)]
    audit = validate_convergence_lineage(levels)
    assert audit["resolutions"] == [10, 14, 18]
    assert audit["changed_paths"] == ["solver.resolution"]
    assert len({item["run_fingerprint"] for item in audit["runs"]}) == 3
    assert len({item["parent_fingerprint"] for item in audit["runs"]}) == 1

def test_convergence_rejects_cell_or_source_change():
    base = load_case(CASE_PATH)
    changed = base.model_copy(update={"source": base.source.model_copy(update={"transverse_span_um": 2.1})})
    with pytest.raises(ValueError, match="source.transverse_span_um"):
        validate_convergence_lineage([base, changed])
```

- [ ] **Step 2: Verify convergence tests fail**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_identity.py`

- [ ] **Step 3: Implement canonical structural diff and convergence lineage**

Use canonical JSON with sorted keys and SHA-256 fingerprints. Remove only `solver.resolution` for the parent record. Return every exact changed JSON path and fail unless the set is exactly `{solver.resolution}`.

- [ ] **Step 4: Write one-factor sensitivity failing tests**

```python
@pytest.mark.parametrize("factor,changes", [
    ("pml", {"pml_um": 1.25, "cell_size_um": (30.5, 8.5)}),
    ("padding", {"padding_um": 1.75, "cell_size_um": (30.5, 8.5)}),
])
def test_boundary_sensitivity_allows_factor_and_dependent_cell(factor, changes):
    base = load_case(CASE_PATH)
    variant = base.model_copy(update={"boundaries": base.boundaries.model_copy(update=changes)})
    audit = validate_sensitivity_variant(base, variant, factor)
    assert audit["parent_fingerprint"] != audit["run_fingerprint"]
    assert audit["changed_parameter"] == factor

def test_port_sensitivity_changes_only_monitor_plane():
    base = load_case(CASE_PATH)
    variant = base.model_copy(update={"solver": base.solver.model_copy(update={"monitor_displacements_um": {"in": 0.5, "out": 0.5}})})
    audit = validate_sensitivity_variant(base, variant, "port")
    assert audit["changed_paths"] == ["solver.monitor_displacements_um"]
```

- [ ] **Step 5: Verify sensitivity tests fail, then implement allowlists**

Allow only `boundaries.pml_um` plus `boundaries.cell_size_um` for PML, only `boundaries.padding_um` plus `boundaries.cell_size_um` for padding, and only `solver.monitor_displacements_um` for port. Record parent/run fingerprints, old/new values, unchanged source digest, and the exact diff. Reject empty, mixed, or extra changes.

- [ ] **Step 6: Add fail-closed gate tests and implementation**

Test literal passing metrics and one failure per fixed gate, including superunit transmission, signed residual, unusable aggregate purity, either Y output below `0.95`, imbalance, and drift. Implement `qualification_failures` without clipping inputs.

- [ ] **Step 7: Run focused tests and commit**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_identity.py tests/maxwell_device/test_wp08_power_accounting.py`

Commit: `feat(wp08b): enforce source-pinned campaign lineage`

### Task 3: Per-output Y purity accounting

**Files:**
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py`
- Modify: `tests/maxwell_device/test_wp08_power_accounting.py`

**Interfaces:**
- Produces result metrics `output_mode_purities`, `output_mode_purity_usable`, and `output_mode_purity_accepted`, keyed by forward output port.
- Changes multi-output `metrics.accepted` to require every forward output purity to pass independently.

- [ ] **Step 1: Write a failing two-output regression test**

Use the existing fake-Meep path solve fixture with output fluxes `50/50` and selected mode powers `49/40`. Assert aggregate purity `0.89` is reported, upper purity is `0.98`, lower purity is `0.80`, and acceptance fails specifically because the lower output misses `0.95`.

- [ ] **Step 2: Run and verify RED**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08_power_accounting.py -k per_output`

- [ ] **Step 3: Implement per-output accounting without clipping**

For each forward output, divide that port's selected desired-mode power by its signed outward monitor flux. Mark nonfinite, negative, zero-denominator, or values outside `[0,1]` unusable. Require all forward outputs to be usable and `>= case.acceptance.minimum_mode_purity`; serialize raw flux, selected power, purity, usability, and acceptance.

- [ ] **Step 4: Run focused backend tests and commit**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_wp08_multioutput_screening.py`

Commit: `fix(wp08b): gate purity at every splitter output`

### Task 4: WP-08B candidate geometries and audits

**Files:**
- Create: `cases/device/wp08b-smooth-s-bend.json`
- Create: `cases/device/wp08b-symmetric-y.json`
- Create: `cases/device/wp08b-euler-fallback.json`
- Create: `scripts/run_wp08b_requalification.py`
- Create: `tests/maxwell_device/test_wp08b_candidates.py`

**Interfaces:**
- Produces: `sampled_curvature_audit(case: DeviceCase) -> dict[str, object]`.
- Produces: `connected_y_audit(case: DeviceCase) -> dict[str, object]`.
- Produces: `euler_audit(case: DeviceCase) -> dict[str, object]`.

- [ ] **Step 1: Write failing candidate geometry tests**

Assert the S-bend has length `12`, offset `2`, explicit cell `(30, 8)`, sampled `Rmin + 1e-6 >= 12`, horizontal ports, and an audit tolerance of `1e-6 um`. Assert the Y has a trapezoidal throat overlapping the input by `0.5 um`, throat exit `[-1,1]`, mirrored branch starts at `(-2, +/-0.5)`, mirrored outputs, explicit cell `(38,12)`, and both output tangents `(1,0)`. Assert the Euler has length `5*pi`, terminal curvature `0.2`, terminal radius `5`, integrated terminal angle `pi/2`, 1001 centerline samples, and explicit aligned cell `(26.5,21.0)` whose dimensions times 10, 14, and 18 are integers.

- [ ] **Step 2: Run and verify RED**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_candidates.py`

- [ ] **Step 3: Add the three cases**

The Y uses input path `(-16,0)->(-3.5,0)`, throat polygon `[(-4,-0.5),(-2,-1),(-2,1),(-4,0.5)]`, upper/lower cubic branches beginning at `(-2,+/-0.5)` with length `10`, offsets `+/-2.5`, and uniform output leads ending at `x=16`. The Euler uses the 1001-sample endpoint `(12.250538942203132, 6.88415858904976)` and a vertical output lead. All cases retain the fixed acceptance values.

- [ ] **Step 4: Implement geometry audits**

Use the existing discrete circumcircle estimator for sampled S-bend radius. Serialize every curvature sample maximum, minimum radius, tolerance, and pass/fail. For the Y, serialize overlap lengths, throat/branch boundary matches, mirror errors, port directions, and connectivity. For Euler, serialize declared and sampled curvature endpoints, integrated angle, terminal radius, cell alignment products, and pass/fail.

- [ ] **Step 5: Run case checks and focused tests**

Run: `bin/notes7-device check cases/device/wp08b-smooth-s-bend.json`

Run: `bin/notes7-device check cases/device/wp08b-symmetric-y.json`

Run: `bin/notes7-device check cases/device/wp08b-euler-fallback.json`

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_candidates.py tests/maxwell_device/test_geometry_paths.py tests/maxwell_device/test_wp06_meep_geometry_adapter.py`

- [ ] **Step 6: Commit**

Commit: `feat(wp08b): define requalification candidates`

### Task 5: Staged immutable campaign and conditional sensitivity

**Files:**
- Modify: `scripts/run_wp08b_requalification.py`
- Create: `tests/maxwell_device/test_wp08b_campaign.py`

**Interfaces:**
- CLI: `run_wp08b_requalification.py {preflight,screen,sensitivity,assemble}` with `--case`, `--output`, and `--reuse-existing`.
- Produces per-case `parent-case.json`, `geometry-audit.json`, `convergence-identity.json`, `screening-summary.json`, conditional `sensitivity-lineage.json`, CSV tables, plots, execution history, and hashed campaign manifests.

- [ ] **Step 1: Write staged-stop failing tests**

Use a fake runner returning literal metrics. Assert `screen` calls R10, R14, R18 with equal parent fingerprints and distinct run fingerprints. Assert `sensitivity` makes zero solve calls when geometry, source, residual, transmission, decay, aggregate purity, either Y output purity, imbalance, or drift fails. Assert Euler is scheduled when S-bend is rejected and may remain deferred when S-bend qualifies.

- [ ] **Step 2: Run and verify RED**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_campaign.py`

- [ ] **Step 3: Implement preflight and screen**

Require `producer_identity(require_clean=True)`. Validate geometry and convergence identity before any solve. Reuse only complete manifest-hashed bundles with matching canonical input, source identity, solver digest, fingerprint, producer execution history, and logs. Run exactly R10/R14/R18, preserve raw signed power fields, compute drift, and write immutable execution-scoped summaries.

- [ ] **Step 4: Implement conditional OFAT sensitivity**

Generate baseline plus `pml_low/high`, `padding_low/high`, and `ports_toward/away_0.5um` from the accepted R18 parent. Boundary changes adjust each explicit cell dimension by twice the scalar PML/padding delta. Port variants set monitor displacements for all monitored ports without altering the base ports or source. Validate every variant against the factor allowlist before solving and report its unchanged parent.

- [ ] **Step 5: Implement evidence plots and assembly**

Create geometry/port plots, field-path inventories, convergence plots with the 2% band, sensitivity absolute/delta plots, and CSV/JSON qualification tables. Manifests hash every file. The final classification requires all screening, convergence, sensitivity, lineage, and device-specific gates.

- [ ] **Step 6: Run focused orchestration tests and commit**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_campaign.py tests/maxwell_device/test_wp08b_identity.py tests/maxwell_device/test_wp08b_candidates.py`

Commit: `feat(wp08b): add staged requalification campaign`

### Task 6: Execute permanent S-bend, Y-junction, and Euler fallback campaigns

**Files:**
- Permanent artifacts only below `/home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`
- Modify after evidence exists: `docs/wp08b-requalification-report.md`
- Create after evidence exists: `docs/qualification/wp08b/qualification-evidence.json`
- Create after evidence exists: `docs/qualification/wp08b/result-inventory.csv`
- Create after evidence exists: `docs/qualification/wp08b/plot-inventory.csv`

**Interfaces:**
- Consumes the clean committed producer source from Tasks 1-5.
- Produces exact qualified/rejected cases and WP-09 recommendations.

- [ ] **Step 1: Verify clean producer and preflight all candidates**

Run: `git status --short` and require no output.

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python scripts/run_wp08b_requalification.py preflight --output /home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`

- [ ] **Step 2: Run S-bend convergence**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python scripts/run_wp08b_requalification.py screen --case wp08b-smooth-s-bend --output /home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`

If and only if all gates pass, run its sensitivity subcommand. Otherwise record the rejection and proceed to the required Euler fallback.

- [ ] **Step 3: Run symmetric Y convergence**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python scripts/run_wp08b_requalification.py screen --case wp08b-symmetric-y --output /home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`

If and only if all geometry, lineage, power, aggregate purity, per-output purity, imbalance, and convergence gates pass, run its sensitivity subcommand.

- [ ] **Step 4: Run required Euler fallback when necessary**

If S-bend is rejected, run Euler R10/R14/R18 and, only if it passes screening, its sensitivity. If S-bend qualifies, record Euler as lower-priority deferred evidence unless already executed.

- [ ] **Step 5: Assemble and verify permanent evidence**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python scripts/run_wp08b_requalification.py assemble --output /home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`

Validate every manifest hash, ensure no result has transmission/outgoing power above incident without an explicit overshoot field and rejection, ensure every sensitivity record names its parent and single change, and ensure no rejected case has sensitivity records.

- [ ] **Step 6: Publish tracked report and inventories**

Write the exact numerical outcomes, qualified/rejected classifications, permanent result/field/plot paths, source identities, commands, limitations, and WP-09 candidate recommendation. Never recommend an unqualified case.

- [ ] **Step 7: Run final focused verification and commit**

Run: `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q tests/maxwell_device/test_wp08b_case_controls.py tests/maxwell_device/test_wp08b_identity.py tests/maxwell_device/test_wp08b_candidates.py tests/maxwell_device/test_wp08b_campaign.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_wp08_bend_screening_campaign.py tests/maxwell_device/test_wp08_multioutput_screening.py tests/maxwell_device/test_wp08_sensitivity_campaign.py`

Run: `git diff --check`

Commit: `docs(wp08b): publish requalification evidence`
