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

`e4a6c57` — `feat: add bounded WP-08D R10 screening`

## Concerns

The required geometry audit runs against every generated candidate. This makes
the focused tests intentionally slower (roughly 3 minutes for Task 3) but
preserves the requirement that invalid geometry is rejected before scheduling
any solver call.

## Reviewer-fix addendum (round 1/5)

### RED → GREEN evidence

New isolated RED tests first demonstrated the absent ambiguity-selection
interface and then exercised the reviewer findings: no Round 1 finalist
fallback, the invocation-25 boundary, infrastructure-with-physical-result,
exact-grid adjacency, scheduled identity mismatch, and ambiguous finalist
identity/rank. During the first combined focused run, two test failures exposed
an uninitialized fail-closed audit local for a bare physical-failure record and
the need to propagate a contradictory failure classification into the record
audit. Both regressions were fixed; their focused rerun was GREEN:

```text
2 passed in 98.20s (0:01:38)
```

### Changes verified

- Round 2 alone supplies a finalist; all rejected Round 2 candidates produce
  `not_run_screen_rejected`, never a Round 1 fallback.
- The invocation ledger is created before every runner call, caps Round 2 at
  25 calls including retries, retries only infrastructure failures without a
  physical result, and rejects contradictory classifications.
- Broad basins require explicit Round 1 stage records at exact grid points and
  immediately neighboring grid lengths.
- Runner-provided scheduled labels are overwritten; the returned fingerprint,
  canonical R10 case, factors, source identity, and complete geometry audit are
  independently checked.
- Every executed candidate includes a serialized audit. Finalist selection
  serializes candidate audits, score operands, and tie-break evidence and
  rejects duplicate identities or equal final ranks.

### Focused verification

The prescribed focused selection was rerun after the reviewer fixes:

```text
115 passed in 466.19s (0:07:46)
```

No repository-wide pytest invocation or numerical simulation was run for this
fix round.

## Reviewer-fix addendum (round 3/5, tests only)

### RED → GREEN evidence

The prior residual fixture was non-isolating: changing only the reported
residual forced a negative passive-left flux, so rejection could not be
attributed solely to the residual gate. The replacement constructs consistent
raw fluxes, transmission, and total outgoing power, and asserts exactly the
residual exclusion reason.

The initial independent identity matrix was RED because its test helper built
the canonical candidate at its parent R18 resolution rather than scheduled
R10:

```text
8 failed, 1 passed in 31.19s
```

The helper was corrected to create the valid R10 scheduled baseline. The
corrected residual test plus eight independent identity/missing-field cases
then passed:

```text
9 passed in 35.87s
```

### Tests strengthened

- The residual threshold mutation now keeps all four raw port fluxes
  nonnegative and internally consistent; every other gate passes.
- The former combined scheduled-identity mutation is now eight parametrized,
  independent cases. Each begins with a valid canonical R10 runner record and
  separately rejects changed factors/canonical input, resolution, source
  identity, geometry audit, fingerprint, and each required missing source,
  geometry, or fingerprint field.
- This round changed tests and the required report only; no production files
  or solver behavior changed.

### Focused verification

The prescribed focused selection was rerun:

```text
129 passed in 587.82s (0:09:47)
```

No repository-wide pytest invocation or numerical simulation was run for this
tests-only round.

## Reviewer-fix addendum (round 2/5)

### RED → GREEN evidence

New isolated tests first ran RED with three failures:

```text
3 failed in 0.93s
```

They proved that a `physical` failure label was not terminal, finalist
selection trusted an embedded passing audit instead of raw evidence, and the
basin loop used the stale final `record` variable rather than each item. The
new exception-propagation, capped-incomplete-round, raw-audit, mixed-order
stage-filter, independent-gate, and independent-ranking tests were then added
before the implementation changes.

Focused GREEN checks after the changes were:

```text
15 passed in 0.49s
2 passed in 112.91s (0:01:52)
```

### Changes verified

- Unexpected runner exceptions now propagate; only explicit
  `failure_class == "infrastructure"` with no physical result retries.
- A `physical` failure class rejects the record even if every numeric metric
  would otherwise pass.
- Each basin item is stage-filtered from its own record, and only exact Round 1
  grid records can form an immediately neighboring bracket.
- Finalist selection always recomputes `coupler_record_audit` from each raw
  record; embedded `candidate_audit` data is retained as evidence but is not
  trusted for selection.
- Reaching the Round 2 cap with unresolved scheduled factors produces
  `not_run_screen_incomplete_round2`; an early passing record is not selected.
- Gate fixtures preserve physically consistent raw values before their one
  mutation, including an explicit negative passive-left test. Ranking tests
  independently cover every score dimension, with transmission compared only
  after equal imbalance and residual.

### Focused verification

The prescribed focused selection was rerun after these round-2 fixes:

```text
122 passed in 574.03s (0:09:34)
```

No repository-wide pytest invocation or numerical simulation was run for this
fix round.
