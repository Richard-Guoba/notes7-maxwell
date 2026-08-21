# Task 4 report — source-pinned bundles, convergence, and sensitivity

## Implementation

- Added immutable result-bundle verification: canonical input, producer source identity, solver version/resolution, result fingerprint, required evidence files and hashes, and producer execution history must all match before reuse.
- Added a frozen-finalist convergence gate. It reconstructs the selected R10 candidate from its serialized factors, authenticates the screening fingerprint and geometry/source evidence, then executes only R10/R14/R18 and rejects all sensitivity work on any grid/audit/drift failure.
- Added exactly six R18 OFAT variants (PML, padding, and simultaneous four-port monitor displacement), exact structural-lineage validation, the declared raw comparison vector, inclusive 0.02 boundaries, and diagnostic-only preservation of left modal evidence.
- Added source-pinned five-argument `run_round` compatibility while retaining the existing three-argument screening contract, plus immutable stage-summary/preflight and argparse stage names with the required default result root.

## Test-first evidence

RED, before the corresponding production code existed:

```text
tests/maxwell_device/test_wp08d_campaign.py: 4 failures
AttributeError: module 'scripts.run_wp08d_directional_coupler' has no attribute 'run_convergence'
AttributeError: module 'scripts.run_wp08d_directional_coupler' has no attribute 'sensitivity_variants'
```

Commands and observed results:

```text
env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py::test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse
1 passed in 4.68s

env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py::test_sensitivity_declares_every_raw_delta_and_rejects_missing_or_nonfinite_values
1 passed in 24.76s

env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py -k 'not sensitivity_declares'
4 passed, 1 deselected in 23.81s

git diff --check
exit 0
```

No simulations, result publishing, or writes below the permanent results root were performed.

## Files

- `scripts/run_wp08d_directional_coupler.py`
- `tests/maxwell_device/test_wp08d_campaign.py`

## Commit

Initial implementation: `81857fc feat: gate WP-08D convergence and sensitivity`.

## Fix round 1

- Replaced the placeholder CLI behavior with fail-closed stage handlers. Each stage reads one hashed immutable predecessor summary, validates source identity, manifest hashes, and aggregation execution history before dispatching its real solver/bundle runner or publishing an explicit not-run record.
- Strengthened result-bundle validation with study ID, parent lineage, solver versions, result identity, execution-history contents, candidate fingerprint, required evidence, canonical input, source identity, and hashes.
- Corrected raw physical total-outgoing handling: raw flux is retained, while gates and sensitivity comparisons use incident-normalized outgoing power. Drift and sensitivity deltas now use literal raw floating comparisons without threshold coercion.
- Sensitivity now recomputes eligibility from the three verified official records and raw R14/R18 transmissions instead of trusting a caller flag.

Focused fix-round commands/results:

```text
... pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_campaign.py::test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse \
  tests/maxwell_device/test_wp08d_campaign.py::test_cli_stage_order_fails_closed_without_a_verified_predecessor \
  tests/maxwell_device/test_wp08d_campaign.py::test_raw_drift_above_fixed_boundary_rejects_without_tolerance_coercion
3 passed in 14.14s

... pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_campaign.py::test_convergence_freezes_the_selected_parent_and_checks_raw_r14_r18_drift \
  tests/maxwell_device/test_wp08d_campaign.py::test_raw_drift_above_fixed_boundary_rejects_without_tolerance_coercion
2 passed in 20.09s

... pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_campaign.py::test_sensitivity_declares_every_raw_delta_and_rejects_missing_or_nonfinite_values
1 passed in 24.67s
```

## Fix round 2

- Stage summaries now require their own `summary.json` hash in the predecessor manifest before they can be consumed. Round 1 records a preflight ancestor and publishes `not_run_preflight_rejected` with zero solver calls when preflight rejects.
- Bundle manifest paths are resolved beneath the bundle, symlink/path escapes are rejected, and result/manifest execution identity plus the canonical `execution-history/<execution_id>.json` location are required.
- Rejected sensitivity comparisons serialize an empty delta object with explicit finite failure text instead of NaN placeholders.

```text
... pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_campaign.py::test_stage_summary_reader_requires_summary_hash_and_aggregation_history \
  tests/maxwell_device/test_wp08d_campaign.py::test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse
2 passed in 3.81s
```

The prescribed compatibility command was started with all requested focused files. The execution harness terminated the noninteractive process at its 30-second tool limit after 20 progress dots, before a final count; this is not recorded as a passing full matrix.

## Fix round 3

- Added a pre-arithmetic operand validator for the sensitivity vector. Partial physical-port data now produces a finite `ValueError` rejection rather than a `TypeError` or a NaN payload.
- Re-ran the prescribed focused compatibility matrix in a persistent PTY session (rather than the noninteractive 30-second limit):

```text
173 passed in 677.53s (0:11:17)
```

## Fix round 4

- The CLI stage chain now stores and validates predecessor aggregation metadata (canonical summary and history paths/hashes, stage, and aggregation execution ID), and stage readers bind the summary execution to its manifest/history.
- Convergence reopens the Round 2 finalist bundle; sensitivity reopens all three convergence bundles before use. Sensitivity recomputes raw audits and drift, ignoring forged cached eligibility/audit booleans.
- Bundle validation now supports explicit stage binding and bundle publication records the stage in immutable ranking metadata.

```text
Targeted: 3 passed in 12.95s; 2 passed in 16.31s
Full prescribed 9-file suite: 174 passed in 684.46s (0:11:24)
```

## Fix round 5

- Result publication now persists stage, condition, case, candidate, resolution,
  source hash, execution, and an independent execution-history hash as
  first-class bundle metadata. WP-08D validation requires the exact expected
  identity across result, manifest, canonical history, and recomputed execution
  ID; both new and reused bundles pass through the same validator.
- The Round 2 finalist is reopened against its recomputed candidate, case, stage,
  and scheduled condition. Convergence bundles are reopened only as the exact
  ordered R10/R14/R18 set with frozen parent/candidate/case identities, and an
  extra record is rejected before any `zip` or sensitivity dispatch.
- Stage-summary consumption now recursively authenticates every predecessor back
  to the preflight root. Each edge binds the canonical summary path/hash, stage,
  aggregation ID, canonical history path/hash, source hash, execution ID, and
  aggregation directory name; cycles and symlinked paths fail closed.
- Bundle roots, ancestors, inventory components, manifest paths, and execution
  histories are required to be canonical and symlink-free. The generic artifact
  API remains backward compatible when campaign identity arguments are omitted.

Test-first RED evidence, before the production schema and validators were
extended:

```text
Campaign tamper selection: 16 failed, 2 passed, 11 deselected in 50.88s
Artifact first-class identity test: 1 failed in 0.36s

Representative failures:
TypeError: _validate_bundle() got an unexpected keyword argument 'expected_condition'
Failed: DID NOT RAISE ValueError (predecessor path/hash/stage/ID/history/cycle)
TypeError: publish_result() got an unexpected keyword argument 'stage'
```

GREEN and final verification evidence:

```text
Focused schema/lineage/artifact selection: 14 passed in 23.28s
Campaign plus artifact compatibility files: 34 passed in 125.39s (0:02:05)

Late review RED: 2 failed in 2.94s
- symlink/../ loader alias did not raise
- authenticated empty convergence raised the exact-three error

Late review GREEN (including extra-record guard): 3 passed in 1.92s
First post-review prescribed 9-file suite: 195 passed in 741.65s (0:12:21)
Canonical `/./` path-spelling RED: 1 failed in 2.92s
Final focused review regressions: 5 passed in 24.64s
Final current-code commit-gate 9-file suite: 195 passed in 738.29s (0:12:18)
git diff --check: exit 0
```

The full command covered `test_wp08d_case.py`, `test_wp08d_four_port.py`,
`test_wp08d_screening.py`, `test_wp08d_campaign.py`, `test_wp08b_identity.py`,
`test_wp08b_campaign.py`, `test_wp08c_campaign.py`,
`test_wp08_power_accounting.py`, and `test_artifacts.py`. No simulations,
permanent-result writes, or repository-wide pytest run were performed.

## Exceptional fix round 6

- Stage-summary validation now rejects a symlinked
  `campaign-manifest.json` before checking file type, reading JSON, hashing
  content, or assembling stage metadata.
- The change is limited to one pre-read symlink check and one regression test.

```text
RED: test_stage_summary_rejects_symlinked_campaign_manifest
1 failed in 0.90s (DID NOT RAISE ValueError)

GREEN: tests/maxwell_device/test_wp08d_campaign.py -k 'stage_summary or recursive_predecessor'
9 passed, 22 deselected in 0.51s
```

No simulations or permanent-result writes were performed.

## Concerns

- Earlier fix-round timeout concerns are superseded by the completed final
  post-review nine-file matrix above. Per task scope, no repository-wide pytest
  run was performed.
