# WP-08D Directional-Coupler Qualification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and execute a fail-closed two-round R10 campaign that qualifies one `0.66 um`-wide 50:50 directional coupler through R10/R14/R18 convergence and conditional sensitivity, or publishes an honest source-pinned rejection.

**Architecture:** Add one WP-08D case plus a focused campaign runner that derives all gap/length/transition candidates from one immutable physical parent. Extend the existing Meep path backend only where needed for equivalent two-guide normalization, explicit four-port signed flux, and diagnostic left-port modal records; keep WP-08C right-output purity semantics unchanged. Publish immutable bundles after each stage and independently recompute the final classification in a separate assembler.

**Tech Stack:** Python 3.11 Maxwell-device environment, Pydantic 2, NumPy, Matplotlib, PyMeep/MPB, pytest, JSON/CSV/NPZ evidence bundles.

**Spec:** `docs/superpowers/specs/2026-08-21-wp08d-directional-coupler-qualification-design.md`

## Global Constraints

- Start lineage is exactly `b087b60d25f7b03df32a5f01bf76b634d4147372`; use branch `feature/wp-08d-directional-coupler` and worktree `/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler`.
- Permanent evidence is append-only below `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler`; do not edit any existing WP-08/WP-08B/WP-08C result.
- Use a two-dimensional scalar-`Ez` model, wavelength `1.55 um`, guide width `0.66 um`, core index `2.0`, cladding index `1.44`, and source band 1. The `0.30 um` height is deferred to 3D WP-09 and must not appear as modeled 2D geometry.
- Reuse the WP-08B curvature-continuous quintic S-bend centerline with sampled `Rmin >= 12 um` and `1e-6 um` geometry tolerance.
- Run exactly two R10 screening rounds. Round 2 combines gap, coupling-length, and transition-length refinement and permits at most 25 additional R10 solver invocations, including infrastructure retries.
- Fixed gates are literal and unchanged: `abs(power residual) <= 0.02`, R14-to-R18 forward-transmission drift `<= 0.02`, every declared sensitivity change `<= 0.02`, each right-output and aggregate purity `>= 0.95`, right-output imbalance `<= 0.02`, no overshoot, and complete source-pinned lineage and required modal coverage.
- Require signed physical flux at `active_left`, `passive_left`, `bar_right`, and `cross_right`. Apply purity and modal-coverage qualification only at `bar_right` and `cross_right`; retain left-port modal evidence as non-gating diagnostics.
- Preserve every raw value without clipping. Missing, non-finite, stale, structurally mismatched, or incomplete evidence fails closed.
- Run focused pytest selections only. Do not run unrestricted repository-wide pytest and do not install optional or unrelated dependencies.
- Do not create Y-junction, MMI, unrelated geometry, or 3D cases.

## File map

- `cases/device/wp08d-directional-coupler.json`: one canonical `0.66 um` physical parent and fixed R10/R14/R18-compatible cell.
- `scripts/run_wp08d_directional_coupler.py`: candidate derivation, geometry/reference audits, two screening rounds, deterministic selection, convergence, sensitivity, immutable execution, and CLI stages.
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py`: equivalent separated-two-guide reference plus explicit four-port flux/modal result fields.
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py`: WP-08D runner and assembler inclusion in the solver-source digest.
- `scripts/assemble_wp08d_directional_coupler_report.py`: independent manifest validation and gate recomputation.
- `tests/maxwell_device/test_wp08d_case.py`: geometry, width, material, port, cell, and transition audit tests.
- `tests/maxwell_device/test_wp08d_four_port.py`: reference equivalence, flux ledger, left diagnostic modal, and right qualification tests.
- `tests/maxwell_device/test_wp08d_screening.py`: exact two-round design, cap, ranking, and finalist tests.
- `tests/maxwell_device/test_wp08d_campaign.py`: convergence, sensitivity, lineage, bundle reuse, and stop-condition tests.
- `tests/maxwell_device/test_wp08d_report.py`: independent assembly and honest rejection/qualification tests.
- `docs/wp08d-directional-coupler-qualification-report.md` and `docs/qualification/wp08d/*`: final small tracked report and inventories derived from permanent evidence.

---

### Task 1: Canonical `0.66 um` coupler and geometry generator

**Files:**
- Create: `cases/device/wp08d-directional-coupler.json`
- Create: `scripts/run_wp08d_directional_coupler.py`
- Create: `tests/maxwell_device/test_wp08d_case.py`
- Reuse: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/geometry.py:158-270`

**Interfaces:**
- Produces: `load_parent() -> DeviceCase`.
- Produces: `candidate_case(parent: DeviceCase, *, gap_um: float, coupling_length_um: float, transition_length_um: float) -> DeviceCase`.
- Produces: `coupler_geometry_audit(case: DeviceCase) -> dict[str, object]`.

- [ ] **Step 1: Write failing parent-identity and width tests**

Create `test_wp08d_case.py` with literal assertions that every path and port is `0.66 um`, no canonical field models `0.30 um` height, materials are epsilon `4.0/2.0736`, wavelength is `1.55`, source polarization is `Ez`, source band is 1, cell is fixed at `60 x 12 um`, convergence grids are `[10, 14, 18]`, and the four roles/names are exact.

```python
def test_parent_preserves_original_planar_cross_section_and_four_ports():
    case = campaign.load_parent()
    assert {path.width_um for path in case.geometry.paths} == {0.66}
    assert {port.width_um for port in case.ports} == {0.66}
    assert "height_um" not in json.dumps(case.canonical_record(), sort_keys=True)
    assert case.materials.core_epsilon == 4.0
    assert case.materials.cladding_epsilon == 2.0736
    assert case.wavelength.center_um == 1.55
    assert case.source.polarization == "Ez"
    assert case.source.mode_band == 1
    assert case.boundaries.cell_size_um == (60.0, 12.0)
    assert [(port.name, port.role) for port in case.ports] == [
        ("active_left", "active_input"),
        ("passive_left", "unexcited_input_return"),
        ("bar_right", "forward_output"),
        ("cross_right", "forward_output"),
    ]
```

- [ ] **Step 2: Run the new case test and verify RED**

Run:
`env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_case.py`

Expected: collection fails because `scripts.run_wp08d_directional_coupler` and the WP-08D case do not exist.

- [ ] **Step 3: Add the minimal physical parent and generator**

Use access centres `y = +/-2.53 um`, coupling centres `y = +/-(0.66 + gap_um)/2`, fixed lead ends `x = +/-27 um`, and a coupling section centred on `x = 0`. Derive transition offset as `(5.06 - (0.66 + gap_um)) / 2`. Use 385 samples for each quintic transition so the longest `16 um` transition is sampled at least as densely as the qualified WP-08B `12 um/257` transition. Keep port planes fixed at `x = +/-25.5 um` and the cell fixed at `60 x 12 um` for every candidate.

```python
def candidate_case(parent, *, gap_um, coupling_length_um, transition_length_um):
    half_coupling = 0.5 * float(coupling_length_um)
    coupled_y = 0.5 * (0.66 + float(gap_um))
    transition_offset = 2.53 - coupled_y
    record = parent.model_dump(mode="json")
    # Rebuild named straight/S-bend endpoints from +/-half_coupling,
    # transition_length_um, +/-2.53, and +/-coupled_y.
    # Preserve ports, cell, source, materials, acceptance, and resolution list.
    return DeviceCase.model_validate(record)
```

- [ ] **Step 4: Write failing factor and audit tests**

Parameterize the 15 Round 1 combinations and boundary values from Round 2. Assert exact edge gap, parallel length, mirrored endpoints/tangents, zero join error, no guide overlap, fixed port/cell coordinates, exact factor record, and sampled `Rmin >= 12 um`. Assert a mutation to width, cell, source, materials, transition family, or radius declaration makes the audit reject.

```python
@pytest.mark.parametrize("gap", [0.2, 0.4, 0.6])
def test_candidate_derives_gap_and_wp08b_transition(gap):
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=gap,
        coupling_length_um=6.0, transition_length_um=12.0,
    )
    audit = campaign.coupler_geometry_audit(case)
    assert audit["guide_width_um"] == 0.66
    assert audit["coupling_gap_um"] == pytest.approx(gap)
    assert audit["parallel_coupling_length_um"] == 6.0
    assert audit["maximum_join_error_um"] <= 1e-6
    assert audit["minimum_sampled_radius_um"] >= 12.0
    assert audit["accepted"] is True
```

- [ ] **Step 5: Implement the geometry audit and verify GREEN**

Calculate values from built centerlines and canonical paths rather than trusting labels. Include path endpoint/tangent errors, mirrored-path error, sampled curvature/radius, edge gap, uniform lead lengths around every monitor, PML/padding clearance, port outward normals, fixed cell alignment at 10/14/18, and explicit `height_modelled = False`.

Run the Task 1 test file plus `tests/maxwell_device/test_wp08b_candidates.py tests/maxwell_device/test_geometry_paths.py`.

- [ ] **Step 6: Commit Task 1**

```bash
git add cases/device/wp08d-directional-coupler.json scripts/run_wp08d_directional_coupler.py tests/maxwell_device/test_wp08d_case.py
git commit -m "feat: define WP-08D coupler geometry"
```

### Task 2: Equivalent two-guide reference and four-port evidence

**Files:**
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py:403-857`
- Create: `tests/maxwell_device/test_wp08d_four_port.py`
- Modify: `tests/maxwell_device/test_wp08_power_accounting.py`

**Interfaces:**
- Produces: `_path_reference_ports(case: DeviceCase, layout: PathDeviceLayout) -> tuple[Port, ...]` containing the active input and every `unexcited_input_return` access port.
- Produces: `_path_reference_geometry(mp, case, layout, ports) -> list[object]` with one full-cell straight block per separated access guide.
- Adds result metrics `reference_equivalence_audit`, `physical_port_fluxes`, `total_outgoing_power`, `port_modal_ledgers`, and `left_port_modal_diagnostics` while retaining `output_modal_ledgers` for right outputs only.

- [ ] **Step 1: Write failing reference-equivalence tests**

Use the existing fake-Meep test pattern to assert the WP-08D reference contains two `0.66 um` full-cell blocks at `y = +/-2.53`, whereas a one-input/zero-return case still contains one block. Assert reference and device input cross-sections have identical materials, widths, centres, source plane, monitor plane, boundaries, and cell.

```python
def test_wp08d_reference_contains_both_separated_access_guides(fake_mp):
    case = campaign.load_parent()
    layout = build_path_layout(case)
    ports = meep_backend._path_reference_ports(case, layout)
    blocks = meep_backend._path_reference_geometry(fake_mp, case, layout, ports)
    assert [block.center.y for block in blocks] == [-2.53, 2.53]
    assert [block.size.y for block in blocks] == [0.66, 0.66]
```

- [ ] **Step 2: Verify RED against the single-guide reference**

Run `test_wp08d_four_port.py -k reference`; expect missing helper failures and one reference block instead of two.

- [ ] **Step 3: Implement the separated-two-guide reference without changing existing one-guide cases**

Replace `_straight_reference_geometry` calls with the new port-derived helper. Select the active input plus explicitly typed unexcited-return ports, sort by transverse coordinate, reject duplicate/overlapping reference guides, and build full-cell blocks on the input propagation axis. Add a reference flux monitor at each passive access port. Record the structural comparison and `abs(passive_reference_flux) / incident_flux`; require it to be finite and `<= case.acceptance.power_tolerance` (`0.02`) before accepting reference equivalence. Do not infer a second guide for Y-junction or single-bend cases.

- [ ] **Step 4: Write failing four-port signed-flux and modal-scope tests**

Build a fake result with incident flux `100`, active reflection `2`, passive-left return `1`, bar `49`, and cross `48`. Assert exact four-port mapping, total outgoing `100`, residual `0`, forward transmission `0.97`, imbalance `1/97`, and zero overshoot. Add a case with total outgoing `100.1` and assert raw residual `-0.001`, overshoot `0.001`, and rejection without clipping.

Create complete right ledgers and deliberately incomplete left ledgers. Assert backend/right qualification remains usable, `output_modal_ledgers` contains exactly `bar_right/cross_right`, and `port_modal_ledgers` preserves all four records plus left invalidity reasons. Then make `bar_right` coverage incomplete and assert rejection.

```python
assert metrics["physical_port_fluxes"] == {
    "active_left": 2.0,
    "passive_left": 1.0,
    "bar_right": 49.0,
    "cross_right": 48.0,
}
assert set(metrics["output_modal_ledgers"]) == {"bar_right", "cross_right"}
assert set(metrics["port_modal_ledgers"]) == {
    "active_left", "passive_left", "bar_right", "cross_right"
}
assert metrics["left_port_modal_diagnostics"]["active_left"]["purity_usable"] is False
assert metrics["accepted"] is True
```

- [ ] **Step 5: Implement explicit flux serialization and diagnostic left ledgers**

Create active-left search records from `reflected_coefficients` with `outgoing_index=reflected_index`; create passive-left and right records from their existing monitors. Build `port_modal_ledgers` for all four, but pass only right ledgers to `aggregate_modal_ledgers` and acceptance. Keep signed monitor flux authoritative:

```python
physical_port_fluxes = {
    input_port.name: reflected_flux_power,
    **outgoing_left_fluxes,
    **output_fluxes,
}
total_outgoing_power = sum(physical_port_fluxes.values())
returned_power = reflected_flux_power + sum(outgoing_left_fluxes.values())
right_ledgers = {port.name: port_ledgers[port.name] for port in through_output_ports}
aggregate = aggregate_modal_ledgers(right_ledgers, minimum_purity=case.acceptance.minimum_mode_purity)
```

- [ ] **Step 6: Run focused backend regressions and commit**

Run:
`tests/maxwell_device/test_wp08d_four_port.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_wp08c_modal_ledger.py tests/maxwell_device/test_multiport.py tests/maxwell_device/test_wp08c_campaign.py`

Commit:
```bash
git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py tests/maxwell_device/test_wp08d_four_port.py tests/maxwell_device/test_wp08_power_accounting.py
git commit -m "fix: account for directional-coupler four-port power"
```

### Task 3: Exactly two deterministic R10 screening rounds

**Files:**
- Modify: `scripts/run_wp08d_directional_coupler.py`
- Create: `tests/maxwell_device/test_wp08d_screening.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py:28-45`
- Modify: `tests/maxwell_device/test_artifacts.py`

**Interfaces:**
- Produces: `round1_candidates(parent) -> tuple[tuple[str, dict[str, float], DeviceCase], ...]`.
- Produces: `select_crossing_basin(records: Sequence[Mapping[str, object]]) -> dict[str, object] | None`.
- Produces: `round2_candidates(parent, basin) -> tuple[tuple[str, dict[str, float], DeviceCase], ...]`.
- Produces: `coupler_record_audit(record: Mapping[str, object]) -> dict[str, object]`.
- Produces: `select_finalist(records: Sequence[Mapping[str, object]]) -> dict[str, object] | None`.

- [ ] **Step 1: Write failing exact Round 1 tests**

Assert the order is gap-major over gaps `0.2/0.4/0.6` and lengths `2/4/6/8/10`, every transition is `12`, every resolution is 10, there are exactly 15 unique canonical inputs, and all non-factor physical fields match the parent.

```python
def test_round1_is_exact_bounded_cartesian_grid():
    candidates = campaign.round1_candidates(campaign.load_parent())
    assert [factors for _, factors, _ in candidates] == [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.2, 0.4, 0.6)
        for length in (2.0, 4.0, 6.0, 8.0, 10.0)
    ]
    assert len({json.dumps(case.canonical_record(), sort_keys=True) for _, _, case in candidates}) == 15
```

- [ ] **Step 2: Implement Round 1 and verify GREEN**

Use `candidate_case`; reject any generated point whose geometry audit fails before returning the schedule. Add the runner path to `SOLVER_SOURCE_FILES` and test that changing it changes the source digest.

- [ ] **Step 3: Write failing bracket and combined Round 2 tests**

Use literal fake records with signed split errors bracketing zero. Assert basin ranking follows endpoint imbalance, residual, minimum right purity, aggregate purity, transmission, and lexical factors. Assert no valid bracket returns `None` and the campaign records `not_run_no_valid_broad_bracket`.

For an interpolated crossing at length `5.2` and basin gap `0.4`, assert local gaps `(0.3, 0.4, 0.5)`, local lengths `(4.5, 5.0, 5.5)`, all nine combinations at transition 12, and centre-plus-four-axis points at each of 14 and 16. Assert at most 19 generated points, Round 1 duplicates removed, and `solver_invocation_count <= 25` including a fake infrastructure retry.

- [ ] **Step 4: Implement the one final combined design and hard cap**

Use a stable factor key `(gap_um, coupling_length_um, transition_length_um)`. Schedule the 12-um 3x3 plane, then axial five-point designs at 14 and 16. Maintain an append-only invocation ledger; increment before each solver call, stop before invocation 26, and allow retry only when `failure_class == "infrastructure"` and no physical result exists.

```python
if invocation_count >= 25:
    return {"classification": "stopped_round2_invocation_cap", "invocations": invocation_count}
invocation_count += 1
result = runner(condition, case)
if result.get("failure_class") != "infrastructure":
    completed_factor_keys.add(factor_key)
```

- [ ] **Step 5: Write failing gate and finalist-order tests**

Parameterize residual `0.0200001`, each right purity `0.949999`, aggregate purity `0.949999`, imbalance `0.0200001`, positive overshoot, missing physical port, incomplete right search, inconsistent right coverage, dirty lineage, and non-finite raw values. Each mutation must exclude the record. Incomplete left modal diagnostics must remain reported but must not exclude an otherwise passing record.

Assert the finalist ordering is exactly imbalance, absolute residual, minimum right purity (descending), aggregate purity (descending), transmission (descending), transition length, coupling length, and gap (descending).

- [ ] **Step 6: Implement record audit and deterministic selection**

Compute imbalance only from positive `bar_right/cross_right` signed flux. Require exactly four physical port flux keys, no overshoot, literal fixed gates, right-only purity/coverage, accepted geometry/reference audit, and verified source identity. Serialize all score operands and exclusion reasons; never select a nonpassing record.

- [ ] **Step 7: Run focused tests and commit**

Run Task 1–3 tests plus `test_wp08b_identity.py`, `test_wp08c_modal_ledger.py`, and `test_artifacts.py`.

Commit as `feat: add bounded WP-08D R10 screening`.

### Task 4: Source-pinned bundles, convergence, and conditional sensitivity

**Files:**
- Modify: `scripts/run_wp08d_directional_coupler.py`
- Create: `tests/maxwell_device/test_wp08d_campaign.py`
- Reuse: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/qualification.py:63-203`
- Reuse: `scripts/run_wp08b_requalification.py:374-503,512-676`

**Interfaces:**
- Produces: `run_round(parent, round_name, candidates, source_identity, runner, *, invocation_cap=None) -> dict[str, object]`.
- Produces: `run_convergence(finalist_case, screening, source_identity, runner) -> dict[str, object]`.
- Produces: `sensitivity_variants(parent) -> tuple[tuple[str, str, DeviceCase], ...]`.
- Produces: `run_sensitivity(finalist_case, convergence, source_identity, runner) -> dict[str, object]`.
- Produces CLI stages `preflight`, `screen-round1`, `screen-round2`, `converge`, and `sensitivity`.

- [ ] **Step 1: Write failing immutable-bundle and stage-order tests**

Create temporary complete bundles following existing manifest fixtures. Assert reuse requires exact canonical input, source identity, solver version, file bytes/hashes, producer execution history, and result fingerprint. Assert corrupt or stale bundles stop rather than overwrite. Assert Round 2 reads one verified Round 1 summary and convergence reads one verified finalist record.

- [ ] **Step 2: Implement reusable bundle validation and stage summaries**

Adapt `_capture_solver_output`, `_execution`, `_manifest_tree`, and strict bundle validation from WP-08B/WP-08C. Store stage summaries below distinct permanent subdirectories and include source identity, factor key, geometry/reference audit, result path, producer versus aggregation execution IDs, invocation count, exclusions, and classification.

- [ ] **Step 3: Write failing convergence-gate tests**

With fake runners prove zero official calls without a selected passing finalist; otherwise calls are exactly resolutions `[10, 14, 18]`. Assert canonical parents differ only at `solver.resolution`, every grid passes absolute gates, raw R14/R18 transmission drift is checked at `0.02`, and any one failure makes sensitivity ineligible.

```python
summary = campaign.run_convergence(case, screening, SOURCE_IDENTITY, runner)
assert calls == [10, 14, 18]
assert summary["r14_to_r18_transmission_drift"] == pytest.approx(0.02)
assert summary["eligible_for_sensitivity"] is True
```

- [ ] **Step 4: Implement convergence against one frozen physical parent**

Rebuild the selected case from serialized factors, verify its fingerprint matches screening, generate only R10/R14/R18, call `validate_convergence_lineage`, and apply `coupler_record_audit` to each record. Do not substitute the earlier screening R10 bundle for official convergence unless its canonical input, source identity, stage identity, and complete manifest exactly match the official run contract.

- [ ] **Step 5: Write failing OFAT and sensitivity-vector tests**

Assert exactly six variants: PML `0.75/1.25`, padding `1.25/1.75`, and all four monitors `+0.25/-0.25` on their uniform leads. Assert exact structural diffs and unchanged geometry/source/materials. Compare forward transmission, total outgoing, residual, active reflection, passive return, each right normalized power and split fraction, imbalance, each right purity, aggregate purity, and two right coverage fractions. A delta exactly `0.02` passes; `0.0200001`, missing, or non-finite fails. Left modal diagnostic changes must be retained but excluded from the delta vector.

- [ ] **Step 6: Implement conditional sensitivity and CLI**

Require accepted convergence, verified manifests, exact R18 parent run fingerprint, and passing drift before creating variants. Publish `not_run_parent_rejected` without calls otherwise. Add argparse subcommands with default output exactly `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler`.

- [ ] **Step 7: Run focused tests and commit**

Run all WP-08D tests plus `test_wp08b_identity.py test_wp08b_campaign.py test_wp08c_campaign.py test_wp08_power_accounting.py test_artifacts.py`.

Commit as `feat: gate WP-08D convergence and sensitivity`.

### Task 5: Execute the two R10 screening rounds

**Files:**
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/preflight/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round1/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round2/**`

**Interfaces:**
- Consumes the committed Task 4 CLI and produces verified immutable Round 1/2 summaries plus either one finalist identity or a screening rejection.

- [ ] **Step 1: Verify the clean producer and prepare complete preflight evidence**

Run `git status --short` and require no output. Choose a new, absent package
directory and a durable raw-log path outside every prior root:

```bash
WP08D_RESULTS=/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler
WP08D_PREFLIGHT_INPUTS="$WP08D_RESULTS/recovery-complete-preflight-v4-inputs"
WP08D_RAW_TEST_LOG="$WP08D_RESULTS/recovery-complete-preflight-v4-focused-tests.raw.log"
WP08D_V4_OUTPUT="$WP08D_RESULTS/recovery-complete-preflight-v4"
test ! -e "$WP08D_PREFLIGHT_INPUTS"
test ! -e "$WP08D_RAW_TEST_LOG"
test ! -e "$WP08D_V4_OUTPUT"
```

Run the exact pinned nine-file matrix below. Keep `pipefail` enabled so
`tee` cannot hide pytest failure, capture pytest's own exit code from
`PIPESTATUS[0]`, and stop without preparing or publishing evidence unless it
is zero:

```bash
set -o pipefail
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_case.py \
  tests/maxwell_device/test_wp08d_four_port.py \
  tests/maxwell_device/test_wp08d_screening.py \
  tests/maxwell_device/test_wp08d_campaign.py \
  tests/maxwell_device/test_wp08b_identity.py \
  tests/maxwell_device/test_wp08b_campaign.py \
  tests/maxwell_device/test_wp08c_campaign.py \
  tests/maxwell_device/test_wp08_power_accounting.py \
  tests/maxwell_device/test_artifacts.py \
  -q 2>&1 | tee "$WP08D_RAW_TEST_LOG"
WP08D_TEST_EXIT=${PIPESTATUS[0]}
if [ "$WP08D_TEST_EXIT" -ne 0 ]; then
  echo "WP-08D focused tests failed with exit code $WP08D_TEST_EXIT" >&2
  return "$WP08D_TEST_EXIT" 2>/dev/null || exit "$WP08D_TEST_EXIT"
fi
```

Use the runner's preparation subcommand to source-bind the exact raw log and
generate the canonical aggregate inventory for every prior evidence root.
Each `--prior-root` is a unique canonical `NAME=PATH`; do not include the
new input package or v4 output:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py prepare-preflight-evidence \
  --evidence-output "$WP08D_PREFLIGHT_INPUTS" \
  --raw-test-log "$WP08D_RAW_TEST_LOG" \
  --test-exit-code "$WP08D_TEST_EXIT" \
  --prior-root original-preflight="$WP08D_RESULTS/preflight" \
  --prior-root original-round1="$WP08D_RESULTS/screen-round1" \
  --prior-root original-round2="$WP08D_RESULTS/screen-round2" \
  --prior-root original-results="$WP08D_RESULTS/wp08d-directional-coupler" \
  --prior-root original-executions="$WP08D_RESULTS/execution-history" \
  --prior-root original-captured="$WP08D_RESULTS/captured-solver-output" \
  --prior-root recovery-v2="$WP08D_RESULTS/recovery-native-epsilon-v2" \
  --prior-root recovery-v3="$WP08D_RESULTS/recovery-basin-selector-v3"
```

The subcommand must create exactly `focused-tests.raw.log`,
`focused-test-record.json`, and `prior-evidence-inventory.json`. Then run
preflight with all three explicit inputs:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py preflight \
  --output "$WP08D_V4_OUTPUT" \
  --focused-test-record "$WP08D_PREFLIGHT_INPUTS/focused-test-record.json" \
  --focused-test-log "$WP08D_PREFLIGHT_INPUTS/focused-tests.raw.log" \
  --prior-evidence-inventory "$WP08D_PREFLIGHT_INPUTS/prior-evidence-inventory.json"
```

Stop if source identity is dirty or mismatched, the exact selected files or
command differ, pytest exit/outcome is not clean, raw-log bytes/hash/outcome do
not agree, any prior root/file/aggregate is stale, either geometry/reference
audit fails, or the preflight manifest does not cover all three evidence
artifacts.

- [ ] **Step 2: Run Round 1 only**

Use the same explicit environment and a `/tmp/wp08d-round1-mpl` cache with subcommand `screen-round1`. Require exactly 15 completed or explicitly failed factor records and a verified campaign manifest. Do not start Round 2 until the Round 1 summary is closed and hashed.

- [ ] **Step 3: Recompute the Round 1 basin decision**

Independently inspect every raw four-port flux, right ledger, audit, and exclusion. If no valid sign-changing bracket exists, write the Round 2 `not_run_no_valid_broad_bracket` record and skip directly to Task 7.

- [ ] **Step 4: Run the one combined final round**

If a basin exists, run `screen-round2` with `/tmp/wp08d-round2-mpl`. Confirm the summary names exactly one Round 1 parent basin, contains no factor outside the combined design, deduplicates Round 1, and reports `solver_invocation_count <= 25`. Infrastructure retries count toward the cap.

- [ ] **Step 5: Freeze one finalist or the screening rejection**

Recompute ordering from raw values. Require exactly one passing finalist fingerprint or none. Do not edit the case or broaden the search after seeing Round 2.

### Task 6: Execute official convergence and conditional sensitivity

**Files:**
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/convergence/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/sensitivity/**`

**Interfaces:**
- Consumes the frozen finalist and produces convergence plus optional sensitivity summaries.

- [ ] **Step 1: Enforce the finalist gate**

If Task 5 has no finalist, publish `not_run_screen_rejected` for convergence and `not_run_parent_rejected` for sensitivity, then proceed to Task 7 without a solver call.

- [ ] **Step 2: Run exactly R10/R14/R18**

From a clean committed producer, run subcommand `converge` with a `/tmp/wp08d-convergence-mpl` cache. Validate resolution-only canonical diffs, every raw result/field/log/manifest, all four signed fluxes, right purities/coverage, no overshoot, and R14-to-R18 drift.

- [ ] **Step 3: Stop honestly on convergence rejection**

If any grid or drift fails, preserve all raw bundles, publish `not_run_parent_rejected` sensitivity, and proceed to Task 7. Do not replace the finalist or return to screening.

- [ ] **Step 4: Run six sensitivity variants only after convergence passes**

Run subcommand `sensitivity` with `/tmp/wp08d-sensitivity-mpl`. Validate each OFAT structural diff before solving, each absolute gate after solving, and every declared delta against raw R18 values.

- [ ] **Step 5: Freeze permanent numerical evidence**

Validate every selected manifest/hash and preserve any failed or superseded run under its original immutable source identity. Do not modify numerical bundles in place.

### Task 7: Independent report assembly and final tracked evidence

**Files:**
- Create: `scripts/assemble_wp08d_directional_coupler_report.py`
- Create: `tests/maxwell_device/test_wp08d_report.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py`
- Modify: `tests/maxwell_device/test_artifacts.py`
- Create: `docs/wp08d-directional-coupler-qualification-report.md`
- Create: `docs/qualification/wp08d/qualification-evidence.json`
- Create: `docs/qualification/wp08d/result-inventory.csv`
- Create: `docs/qualification/wp08d/plot-inventory.csv`

**Interfaces:**
- Produces: `assemble_wp08d(result_root: Path) -> dict[str, object]`.

- [ ] **Step 1: Write failing assembly tests**

Build temporary manifests and assert rejection for wrong requested ancestor, dirty source, digest mismatch, missing Round 1 point, more than two screening rounds, Round 2 invocation count above 25, unapproved factor, multiple finalists, missing physical port flux, right purity/coverage failure, overshoot, missing official grid, drift failure, sensitivity without accepted convergence, missing required sensitivity after accepted convergence, any delta above `0.02`, or hash mismatch. Assert incomplete left modal diagnostics remain visible but do not alone reject qualification.

```python
def test_assembler_rejects_round2_above_invocation_cap(tmp_path):
    root = evidence_fixture(tmp_path, round2_invocations=26)
    with pytest.raises(ValueError, match="25 additional R10"):
        assemble_wp08d(root)

def test_assembler_does_not_gate_left_modal_diagnostics(tmp_path):
    root = evidence_fixture(tmp_path, left_modal_complete=False)
    report = assemble_wp08d(root)
    assert report["qualified"] is True
    assert report["left_port_modal_diagnostics_complete"] is False
```

- [ ] **Step 2: Implement independent fail-closed assembly**

Select stage summaries by exact source identity and parent fingerprints, verify every file hash/byte count, and recompute every gate from raw evidence rather than trusting upstream booleans. Qualification requires one selected candidate, three passing grids, passing drift, six passing sensitivities, fixed gates, and complete right-output lineage/coverage. A valid early rejection must name why later stages were not run.

- [ ] **Step 3: Add the assembler to source identity and verify digest coverage**

Append `scripts/assemble_wp08d_directional_coupler_report.py` to `SOLVER_SOURCE_FILES`. Extend `test_artifacts.py` to assert both WP-08D scripts are pinned.

- [ ] **Step 4: Generate permanent assembled evidence and tracked report**

Run the assembler against the permanent root. Copy only the small normalized evidence JSON, result/plot inventories, and Markdown report into `docs/qualification/wp08d` and `docs/`. Include exact commands, environment/solver versions, clean producer commit, source digest, selected factors, every raw gate value, stage classifications, permanent paths, and either the qualified recommendation or honest rejection.

- [ ] **Step 5: Run final focused verification**

Run all five WP-08D test files plus every touched regression file, using the pinned environment, explicit `PYTHONPATH`, `PYTHONDONTWRITEBYTECODE=1`, and `-p no:cacheprovider`. Then run `git diff --check`, validate every permanent selected manifest/hash, confirm the worktree is clean after committing, and confirm no existing worktree or WP-08/WP-08B/WP-08C evidence path changed. Never run repository-wide pytest.

- [ ] **Step 6: Commit the final tracked report**

```bash
git add scripts/assemble_wp08d_directional_coupler_report.py \
  tests/maxwell_device/test_wp08d_report.py \
  notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py \
  tests/maxwell_device/test_artifacts.py \
  docs/wp08d-directional-coupler-qualification-report.md \
  docs/qualification/wp08d
git commit -m "docs: publish WP-08D directional-coupler evidence"
```
