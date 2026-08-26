# WP-08D Task 5 basin-selector fix report

## Scope

This repair is limited to Round 1 crossing-basin eligibility.  It adds a
basin-specific audit derived from `coupler_record_audit` that relaxes exactly
the `right-output imbalance exceeds 0.02` exclusion.  The finalist audit,
fixed limits, schedules, ranking, geometry, orchestration, and campaign
results are unchanged.

## RED

At clean head `921574158ead80d1b529c6be77f092611fb2445c`, a new exact R10
Round 1 fixture at `gap=0.4 um`, adjacent lengths `8/10 um`, and opposite
signed split errors had both endpoint audits fail only for imbalance.  The
selector nevertheless returned `None`:

```text
1 failed, 49 deselected in 0.53s
assert None is not None
```

This reproduces the recovery-report defect: `select_crossing_basin` had used
the finalist-only `coupler_record_audit(...)["accepted"]` gate before it
considered a sign-changing bracket.

## GREEN

`basin_record_audit` now retains all finalist-audit evidence and exclusion
reasons except that single imbalance reason. `select_crossing_basin` uses the
basin audit; finalist selection continues to use the unchanged finalist audit.

The regression suite contains:

- the adjacent 8--10 um imbalanced broad bracket, selected with an
  interpolated `9.0 um` crossing; and
- isolated basin rejections for source/scheduled identity, geometry/reference
  equivalence, residual, overshoot, physical flux, right purity/coverage, and
  grid/stage adjacency.

The new test subset was GREEN:

```text
12 passed, 38 deselected in 0.51s
```

## Focused verification

Only the requested focused files were run, with `-p no:cacheprovider` and the
project's `maxwell-device` interpreter:

```text
tests/maxwell_device/test_wp08d_screening.py       50 passed in 548.20s
tests/maxwell_device/test_wp08d_case.py            42 passed in 70.39s
tests/maxwell_device/test_wp08d_four_port.py       29 passed in 18.13s
tests/maxwell_device/test_wp08c_modal_ledger.py    15 passed in 0.07s
```

The four-port file requires native Meep. Its first sandboxed attempt exited
with MPI/UCX local-socket permission error (`Operation not permitted`), so the
same focused file was rerun once with the required unsandboxed permission and
passed. No simulation or repository-wide pytest run was performed.

## Hashes

| Item | Clean-head Git blob | Updated Git blob |
| --- | --- | --- |
| `scripts/run_wp08d_directional_coupler.py` | `994718ddd3e4eb6559cacc63dada3f8fa5ea7c03` | `61fa1ea31b323b35525f33b724a5c9bb11719e38` |
| `tests/maxwell_device/test_wp08d_screening.py` | `c5a1a1e62172387a862491bc031be017ee4eaf56` | `5ff4815cac0063280901cabcff6bb5a7a15811d2` |

Start commit: `921574158ead80d1b529c6be77f092611fb2445c`.
