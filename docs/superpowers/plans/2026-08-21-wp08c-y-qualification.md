# WP-08C Symmetric Y-Junction Qualification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Qualify one symmetric two-dimensional Y-junction beamsplitter, or publish a source-pinned fail-closed rejection, using mathematically consistent modal purity and unchanged numerical gates.

**Architecture:** A pure modal-ledger module validates configured mode-search results and calculates purity independently from physical signed flux. The Meep adapter records raw forward/backward coefficients and modal coverage, while a WP-08C-only campaign runner performs ordered metric preflight, one-factor residual diagnostics, official convergence, conditional sensitivity, and append-only evidence publication.

**Tech Stack:** Python 3.11 qualification environment, Pydantic device cases, NumPy, Meep 1.34.0/MPB mode decomposition, pytest, JSON/CSV/Matplotlib evidence.

**Spec:** `docs/superpowers/specs/2026-08-21-wp08c-y-qualification-design.md`

## Global Constraints

- Start from exact commit `a6522c54b7879cecaf20f456395b296fdcfca598` with exact source-pinned lineage.
- Power residual `<= 0.02`; R14-to-R18 grid drift `<= 0.02`; every sensitivity change `<= 0.02`.
- Each output purity and aggregate purity `>= 0.95`.
- Imbalance is exactly `abs(F_upper - F_lower) / (F_upper + F_lower) <= 0.02`, using positive outward signed physical monitor fluxes and rejecting a non-finite or non-positive denominator.
- Purity denominators contain all calculated forward propagating modal powers in the configured search, never backward or evanescent power.
- Signed physical monitor flux remains authoritative for transmission, imbalance, and residual.
- Raw values and the labelled legacy flux-normalized ratio are preserved and never clipped.
- The qualified smooth S-bend and all WP-08/WP-08B evidence are immutable.
- Official R10/R14/R18 runs occur only after metric and geometry preflight pass; sensitivity occurs only after convergence passes.
- WP-08C never starts MMI, directional-coupler, or three-dimensional work.
- Permanent evidence is append-only below `/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification`.
- Run focused pytest selections only; unrestricted repository-wide pytest is forbidden.

---

### Task 1: Pure modal-ledger contract

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/modal_ledger.py`
- Create: `tests/maxwell_device/test_wp08c_modal_ledger.py`

**Interfaces:**
- Produces: `evaluate_output_modal_ledger(*, port_name: str, desired_band: int, configured_bands: tuple[int, ...], signed_monitor_flux: float, band_records: tuple[Mapping[str, object], ...]) -> dict[str, object]`.
- Produces: `aggregate_modal_ledgers(ledgers: Mapping[str, Mapping[str, object]]) -> dict[str, object]`.
- Each band record contains `band_index`, `classification`, raw complex amplitudes represented as `{real, imag}`, forward/backward powers, group velocity, wavevector, dominant wavevector, and direction indices.

- [ ] **Step 1: Write failing denominator and raw-preservation tests**

Add literal fixtures with band 1 desired forward power `90`, band 2 forward power `10`, backward powers `4` and `1`, and signed flux `94`. Assert forward total `100`, backward total `5`, modal net `95`, coverage inconsistency because modal net exceeds signed flux, purity `0.9`, legacy ratio `90/94`, and raw records unchanged. Add a consistent signed-flux fixture of `96` and assert coverage `95/96` and usability.

```python
def test_purity_uses_all_forward_propagating_modes_not_signed_flux():
    records = (
        propagating_record(1, forward_power=90.0, backward_power=4.0),
        propagating_record(2, forward_power=10.0, backward_power=1.0),
    )
    ledger = evaluate_output_modal_ledger(
        port_name="upper", desired_band=1, configured_bands=(1, 2),
        signed_monitor_flux=96.0, band_records=records,
    )
    assert ledger["forward_modal_total"] == 100.0
    assert ledger["backward_modal_total"] == 5.0
    assert ledger["modal_net_flux"] == 95.0
    assert ledger["purity"] == 0.9
    assert ledger["modal_coverage_fraction"] == 95.0 / 96.0
    assert ledger["legacy_forward_mode_over_signed_flux_ratio"] == 90.0 / 96.0
```

- [ ] **Step 2: Run the new tests and verify RED**

Run:
`env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08c_modal_ledger.py`

Expected: collection fails because `experiments.maxwell_device.modal_ledger` does not exist.

- [ ] **Step 3: Implement the smallest pure evaluator**

Implement contiguous-band validation, exact record-key/cardinality checks, propagating-only forward/backward sums, desired-band lookup, raw legacy ratio, modal net flux, represented fraction, unrepresented flux, and separate `search_complete`, `coverage_consistent`, `purity_usable`, and `purity_accepted` fields. Preserve invalid raw ratios and return explicit reasons; do not clamp.

```python
forward_total = sum(record["forward_power"] for record in propagating)
backward_total = sum(record["backward_power"] for record in propagating)
desired_forward = desired["forward_power"]
purity = desired_forward / forward_total if forward_total != 0.0 else None
modal_net_flux = forward_total - backward_total
coverage = modal_net_flux / signed_monitor_flux if signed_monitor_flux != 0.0 else None
legacy = desired_forward / signed_monitor_flux if signed_monitor_flux != 0.0 else None
```

- [ ] **Step 4: Add failing invalidity/completeness tests**

Use parameterized literal fixtures for a missing configured band, duplicate band, unclassified band, evanescent desired band, zero denominator, NaN amplitude/power, negative power, non-positive signed flux, non-finite coverage, and purity above one. Assert every case is unusable and names its exact reason. Assert explicitly classified evanescent bands remain in `band_records` but contribute zero to the denominator.

- [ ] **Step 5: Implement fail-closed validation and aggregate calculation**

`aggregate_modal_ledgers` must sum desired forward and total forward power across all ports, require every per-port search and coverage record usable, calculate the aggregate ratio from the summed raw powers, retain aggregate legacy desired-over-signed-flux, and reject missing or inconsistent port search semantics.

```python
desired = sum(float(ledger["desired_forward_modal_power"]) for ledger in ledgers.values())
forward = sum(float(ledger["forward_modal_total"]) for ledger in ledgers.values())
signed_flux = sum(float(ledger["signed_monitor_flux"]) for ledger in ledgers.values())
aggregate_purity = desired / forward if forward != 0.0 else None
legacy_ratio = desired / signed_flux if signed_flux != 0.0 else None
```

- [ ] **Step 6: Verify GREEN and commit**

Run the focused test file, then commit:
`git add notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/modal_ledger.py tests/maxwell_device/test_wp08c_modal_ledger.py && git commit -m "feat: define fail-closed modal purity ledger"`

### Task 2: Meep coefficient extraction and physical-flux separation

**Files:**
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/meep_backend.py:506`
- Modify: `tests/maxwell_device/test_wp08_power_accounting.py`

**Interfaces:**
- Consumes: Task 1 ledger evaluators.
- Produces: result metrics `output_modal_ledgers`, `aggregate_modal_ledger`, `output_mode_purities`, `output_mode_purity_usable`, `output_mode_purity_accepted`, `modal_search_complete`, and labelled legacy diagnostics.

- [ ] **Step 1: Extend the fake Meep coefficient result and write failing integration tests**

Return full `alpha`, `vgrp`, `kpoints`, `kdom`, and `cscale` fixtures. Configure an output search of bands `1..2`, with forward powers `45` and `5`, backward powers `1` and `0`, signed flux `50`, and desired band 1. Assert per-output purity `0.9`, not `45/50`; assert backward total `1`, modal net `49`, coverage `49/50`, and legacy ratio `45/50`.

```python
alpha = np.zeros((2, 1, 2), dtype=complex)
alpha[0, 0, :] = (np.sqrt(45.0), 1.0)
alpha[1, 0, :] = (np.sqrt(5.0), 0.0)
coefficients = SimpleNamespace(
    alpha=alpha, vgrp=np.array([0.4, 0.3]),
    kpoints=[SimpleNamespace(x=0.2, y=0.0, z=0.0), SimpleNamespace(x=0.1, y=0.0, z=0.0)],
    kdom=[SimpleNamespace(x=0.2, y=0.0, z=0.0), SimpleNamespace(x=0.1, y=0.0, z=0.0)],
    cscale=np.ones(2),
)
```

- [ ] **Step 2: Verify RED against the current signed-flux denominator**

Run only the new named tests from `test_wp08_power_accounting.py`; expected failure is missing modal-ledger fields and the old per-output denominator.

- [ ] **Step 3: Extract every configured band with explicit direction metadata**

For each output, map Meep's forward/backward coefficient-array indices from monitor orientation, serialize raw complex amplitudes and powers, align flattened `vgrp` plus `kpoints`/`kdom` to configured band indices, classify each search result, and call the Task 1 evaluator. Keep `output_fluxes` unchanged for physical accounting.

```python
for offset, band_index in enumerate(port.mode_band.indices):
    forward_amplitude = _mode_amplitude(coefficients, offset, outgoing_index)
    backward_amplitude = _mode_amplitude(coefficients, offset, incoming_index)
    band_records.append(_serialize_propagating_band(
        band_index=band_index,
        forward_amplitude=forward_amplitude,
        backward_amplitude=backward_amplitude,
        group_velocity=coefficients.vgrp[offset],
        kpoint=coefficients.kpoints[offset],
        dominant_kpoint=coefficients.kdom[offset],
        outgoing_index=outgoing_index,
        incoming_index=incoming_index,
    ))
```

- [ ] **Step 4: Write and pass direction/sign and incomplete-search tests**

Cover both positive- and negative-axis outward monitor mappings. Mutate coefficient cardinality and metadata cardinality independently and assert purity becomes unusable without altering raw signed flux, total transmission, or residual. Assert backward power never enters the denominator.

- [ ] **Step 5: Preserve compatibility fields without preserving old semantics**

Set existing `mode_purity` and `output_mode_purities` from the corrected modal ledgers. Add `legacy_forward_mode_over_signed_flux_ratio` only as a diagnostic. Keep `evaluate_path_power_accounting` authoritative for signed physical transmission/residual, but pass corrected aggregate purity acceptance into final backend acceptance.

- [ ] **Step 6: Run focused regression files and commit**

Run:
`tests/maxwell_device/test_wp08c_modal_ledger.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_metrics.py tests/maxwell_device/test_multiport.py`

Commit as `fix: separate modal purity from signed monitor flux`.

### Task 3: WP-08C case, geometry audit, and campaign gates

**Files:**
- Create: `cases/device/wp08c-symmetric-y.json`
- Create: `scripts/run_wp08c_y_qualification.py`
- Create: `tests/maxwell_device/test_wp08c_case.py`
- Create: `tests/maxwell_device/test_wp08c_campaign.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py:28`
- Modify: `tests/maxwell_device/test_artifacts.py`

**Interfaces:**
- Produces: `y_geometry_monitor_audit(case: DeviceCase) -> dict[str, object]`.
- Produces: `normalized_output_imbalance(output_fluxes: Mapping[str, float]) -> dict[str, object]`.
- Produces: `metric_preflight(record: Mapping[str, object]) -> dict[str, object]`.
- Produces: `run_convergence(case: DeviceCase, source_identity: Mapping[str, object], runner: Callable[[DeviceCase], dict[str, object]]) -> dict[str, object]`.
- Produces: `run_sensitivity(case: DeviceCase, convergence: Mapping[str, object], source_identity: Mapping[str, object], runner: Callable[[DeviceCase], dict[str, object]]) -> dict[str, object]`.

- [ ] **Step 1: Copy the physical WP-08B Y case under a WP-08C identity and write failing audits**

Initially preserve the `44 x 12 um` cell and existing connected geometry. Tests must derive and assert split-to-monitor distance, uniform lead before/after monitor, monitor/lead-to-PML distances, throat overlap, branch/lead continuity, mirror error, outward tangents, source separation, configured search bands, and fixed cell dimensions from the actual case rather than duplicated labels.

```python
def test_y_audit_derives_monitor_and_boundary_clearances():
    audit = campaign.y_geometry_monitor_audit(campaign.load_candidate())
    assert audit["output_monitor_distance_from_split_um"] == {"upper": 21.5, "lower": 21.5}
    assert audit["uniform_lead_before_monitor_um"] == {"upper": 5.5, "lower": 5.5}
    assert audit["uniform_lead_after_monitor_um"] == {"upper": 2.5, "lower": 2.5}
    assert audit["branch_output_lead_continuity_error_um"] == 0.0
    assert audit["maximum_branch_mirror_error_um"] == 0.0
```

- [ ] **Step 2: Verify RED for missing WP-08C runner and audit fields**

Run the two WP-08C test files only. Expected failure is the missing runner/module and case.

- [ ] **Step 3: Implement geometry/monitor audit and exact imbalance evaluator**

The imbalance evaluator reads only `upper` and `lower` positive outward signed fluxes and returns raw numerator, denominator, ratio, usability, acceptance, and reasons. It rejects missing, non-finite, non-positive, or extra/misnamed output evidence.

```python
upper = float(output_fluxes["upper"])
lower = float(output_fluxes["lower"])
numerator = abs(upper - lower)
denominator = upper + lower
imbalance = numerator / denominator if denominator > 0.0 else None
usable = all(math.isfinite(value) and value > 0.0 for value in (upper, lower, denominator))
accepted = usable and imbalance is not None and imbalance <= 0.02
```

- [ ] **Step 4: Add campaign-order tests**

Use fake runners to prove: failed geometry or metric preflight makes zero solve calls; official convergence calls exactly R10/R14/R18; any R10/R14/R18 absolute gate failure prevents sensitivity; only a passing R18 parent with passing drift can create sensitivity variants; all thresholds remain literal `0.02`/`0.95` values from the case/spec.

- [ ] **Step 5: Add WP-08C runner to the solver-source digest**

Extend `SOLVER_SOURCE_FILES` so any change to `scripts/run_wp08c_y_qualification.py` changes the producer digest. Test the digest mutation with a temporary project tree.

- [ ] **Step 6: Run focused tests and commit**

Run Task 1–3 files plus `test_wp08b_identity.py` and `test_wp08b_campaign.py`; commit as `feat: add source-pinned WP-08C campaign gates`.

### Task 4: R10 residual diagnostic preflight

**Files:**
- Modify: `scripts/run_wp08c_y_qualification.py`
- Modify: `tests/maxwell_device/test_wp08c_campaign.py`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification/diagnostics/**`

**Interfaces:**
- Produces: immutable one-factor diagnostic records with `hypothesis`, `factor`, `parent_fingerprint`, `structural_diff`, audit, raw result, and classification.
- Produces: `diagnostic_variants(parent: DeviceCase) -> tuple[tuple[str, str, DeviceCase], ...]` where tuple items are `(condition, factor, variant)`.

- [ ] **Step 1: Write failing diagnostic-matrix tests**

Assert deterministic variants cover monitor distance, output lead length, PML distance, padding, and throat/branch continuity in that order; each variant changes exactly one named factor plus documented dependent cell/lead coordinates. Assert no variant changes gates, source, materials, symmetry, qualified S-bend files, or unrelated devices.

- [ ] **Step 2: Implement diagnostic variant generation and structural-diff validation**

Use one-factor variants only. Reject a variant before solving if its canonical diff contains any unapproved field.

```python
variants = (
    ("monitor_toward_split", "monitor_distance", displaced_monitors(parent, +0.5)),
    ("monitor_away_from_split", "monitor_distance", displaced_monitors(parent, -0.5)),
    ("output_lead_longer", "output_lead_length", extended_output_leads(parent, 2.0)),
    ("pml_farther", "pml_distance", expanded_cell(parent, 1.0)),
    ("padding_high", "padding", changed_padding(parent, 1.75)),
    ("throat_overlap_longer", "throat_continuity", extended_throat(parent, 0.5)),
)
```

- [ ] **Step 3: Verify metric and geometry preflight locally**

Run all Task 1–4 focused tests. Generate a preflight JSON without invoking Meep and confirm source identity, audit completeness, configured search, and metric fixtures pass.

- [ ] **Step 4: Run source-pinned diagnostic solves**

Use the clean committed producer and write to the permanent root. Each diagnostic command uses the shared qualification Python, explicit `PYTHONPATH`, `PYTHONDONTWRITEBYTECODE=1`, and a `/tmp/wp08c-*` Matplotlib cache. Capture stdout/stderr and exit status. These records are labelled diagnostic, never convergence.

- [ ] **Step 5: Select or reject one supported physical hypothesis**

Compare residual, unmonitored flux, modal coverage, field radiation, and purity operands one factor at a time. If no diagnostic materially supports a geometry change, retain the original geometry. If one does, update only that factor in `wp08c-symmetric-y.json`, first add a failing case/audit regression for the selected physical requirement, then make it pass. Record the rejected hypotheses and raw paths.

- [ ] **Step 6: Commit the frozen candidate**

Run WP-08C case/campaign tests and commit the runner plus selected case as `feat: freeze diagnosed WP-08C Y candidate`.

### Task 5: Official R10/R14/R18 convergence

**Files:**
- Modify only if a gate defect is exposed test-first: `scripts/run_wp08c_y_qualification.py`, its tests, or modal-ledger/backend code and focused tests.
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification/convergence/**`

- [ ] **Step 1: Run fresh focused preflight and require a clean producer**

Verify `git status --short` is empty, source identity points to the current commit, all Task 1–4 focused tests pass, and preflight reports accepted. Stop if any check fails.

- [ ] **Step 2: Run exactly R10, R14, and R18**

Publish raw inputs/results/fields/plots/logs/manifests for each resolution. Validate canonical equality after removing only `solver.resolution`.

- [ ] **Step 3: Evaluate every fixed convergence gate**

For each grid, record signed residual, transmission, aggregate and each output purity, mode-search completeness, modal coverage, backward power, legacy diagnostic, imbalance, decay, overshoot, source identity, and backend acceptance. Compute literal R14-to-R18 transmission drift. Any failure classifies the candidate rejected and skips Task 6.

- [ ] **Step 4: Validate manifests and commit any test-first defect correction**

Never edit evidence in place. If code correction is required, add a failing regression, commit the fix, rerun the entire official triplet under the new clean source identity, and preserve the superseded attempt.

### Task 6: Conditional sensitivity

**Files:**
- Evidence only unless a test-first defect is found: `/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification/sensitivity/**`

- [ ] **Step 1: Enforce the convergence parent gate**

Require the selected convergence summary to be accepted, its manifests valid, R18 to match the current exact parent, and drift `<= 0.02`. Otherwise publish `not_run_parent_rejected` and stop.

- [ ] **Step 2: Run allowed OFAT variants**

Run PML low/high, padding low/high, and monitor planes toward/away on the same uniform leads. Validate each exact structural diff before solving.

- [ ] **Step 3: Apply absolute and delta gates**

Every variant must pass the absolute gates. Compare transmission, residual, aggregate purity, both output purities, imbalance, modal coverage, and named split ratios with the accepted R18 parent; reject any absolute delta above `0.02`.

- [ ] **Step 4: Validate and freeze sensitivity evidence**

Hash every selected file and preserve any failed or superseded attempt without mutation.

### Task 7: Permanent report, tests, and final commit

**Files:**
- Create: `scripts/assemble_wp08c_y_report.py`
- Create: `tests/maxwell_device/test_wp08c_report.py`
- Create: `docs/wp08c-y-qualification-report.md`
- Create: `docs/qualification/wp08c/qualification-evidence.json`
- Create: `docs/qualification/wp08c/result-inventory.csv`
- Create: `docs/qualification/wp08c/plot-inventory.csv`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py` to digest the assembler.

**Interfaces:**
- Produces: `assemble_wp08c(result_root: Path) -> dict[str, object]`.

- [ ] **Step 1: Write failing report-assembly tests**

Use temporary manifests to assert stale lineage, hash mismatch, missing modal ledger, invalid purity, absent grid, missing sensitivity after accepted convergence, or unlabelled legacy ratio all fail closed. Assert no-sensitivity is valid only when convergence is rejected.

```python
def test_assembler_rejects_accepted_convergence_without_sensitivity(tmp_path):
    root = evidence_fixture(tmp_path, convergence="accepted", sensitivity=None)
    with pytest.raises(ValueError, match="accepted convergence requires sensitivity"):
        assemble_wp08c(root)
```

- [ ] **Step 2: Implement independent evidence assembly**

Select immutable roots by exact producer/source identities, validate all hashes, recompute gates from raw values, and write machine-readable classification plus CSV inventories. Do not trust upstream `qualified` booleans without recomputation.

```python
qualified = (
    convergence["classification"] == "accepted_convergence_pending_sensitivity"
    and sensitivity["classification"] == "qualified"
    and not recomputed_failures
)
return {"qualified": qualified, "failures": recomputed_failures, "selected_roots": selected_roots}
```

- [ ] **Step 3: Generate the permanent assembled evidence and report**

Report exact tests, commits, commands, environment versions, metrics, failures/passes, result paths, and WP-09 recommendation. Recommend the Y only for a qualified sensitivity result; otherwise recommend no beamsplitter and, at most, a separately authorized follow-on study.

- [ ] **Step 4: Run final focused verification**

Run all touched WP-08C files plus touched WP-08/WP-08B regression files, never repository-wide pytest. Run `git diff --check`, validate the permanent manifests/hashes, and confirm no S-bend, MMI, directional-coupler, or 3D file changed.

- [ ] **Step 5: Commit final tracked evidence**

Commit only code, tests, small reports, and inventories; bulk solver artifacts remain under the permanent result root. Use `git commit -m "docs: publish WP-08C Y qualification evidence"` and report the final commit hash.
