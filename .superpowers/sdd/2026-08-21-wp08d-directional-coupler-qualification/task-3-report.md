# Task 3 — bounded WP-08D R10 screening report

## Scope delivered

- Added the exact gap-major 15-point R10 broad screen and one deterministic
  combined local R10 refinement design.
- Added append-only invocation accounting with a 25-call Round 2 cap,
  infrastructure-only retries, and no retry of physical failures.
- Added fail-closed physical, right-output modal, geometry/reference, source
  identity, raw-value, and finalist tie-break audits.
- Pinned the WP-08D campaign runner in the solver source identity digest.

## RED → GREEN evidence

The initial focused test run was RED with 17 failures, all caused by the five
Task 3 interfaces and source-identity coverage being absent. A subsequent
additional RED test failed with `AttributeError` for the absent
`run_screening` stop-condition path. The production implementation was written
only after those failures.

The final focused Task 3 test file was GREEN:

```text
18 passed in 170.93s (0:02:50)
```

## Focused verification

Only the prescribed focused selection was run, using the existing
`maxwell-device` virtual environment and project import paths:

```text
109 passed in 245.92s (0:04:05)
```

The command selected:

```text
tests/maxwell_device/test_wp08d_case.py
tests/maxwell_device/test_wp08d_four_port.py
tests/maxwell_device/test_wp08d_screening.py
tests/maxwell_device/test_wp08b_identity.py
tests/maxwell_device/test_wp08c_modal_ledger.py
tests/maxwell_device/test_artifacts.py
```

No repository-wide pytest invocation or numerical simulation was run.

## Files

- `scripts/run_wp08d_directional_coupler.py`
- `tests/maxwell_device/test_wp08d_screening.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py`
- `tests/maxwell_device/test_artifacts.py`

## Commit

`feat: add bounded WP-08D R10 screening` (commit hash recorded after commit)

## Concerns

The required geometry audit runs against every generated candidate. This makes
the focused tests intentionally slower (roughly 3 minutes for Task 3) but
preserves the requirement that invalid geometry is rejected before scheduling
any solver call.
