# Task 8 Fix Round 2 independent re-review package

## Remaining Important finding

Fix Round 1 reread the runtime canonical baseline file to derive its expected frozen contract. If that file itself was modified, submitted and expected records changed together, making external validation circular.

## Exact before/current pairs

Compare each live file against `snapshots/task-8-fix-2-before/`:

- `experiments/ch01_single_waveguide/triangular/run_1d.py`
  - current SHA-256 `7A3540E55F846358BBFC832E53FD3D2C5D9A4961899FEB14EE8DC949AA0095EB`
- `experiments/ch01_single_waveguide/triangular/test_run_1d.py`
  - current SHA-256 `A98CB2F2AE2D1B7107484A66E1E27C812E9D2B9A2BB552C97F0660E658F7C3D8`
- `task-8-report.md`
  - current SHA-256 `B02CE64910A660688BB021E190E4FC0C5EFB3C7710579D21843A1EE7B3A2890F`

No other file is declared changed in this round.

## Claimed closure

- A complete immutable in-code `planned` contract is independent of all runtime filesystem content.
- External validation occurs at `run()` entry before temp work and covers the full record; internally constructed supported sweep parameters do not pass through the frozen external-contract check.
- Regression aliases the canonical read to the same submitted mutated record and proves mutations to title, status, solver, core index, bulk size, wavelength, and source are still rejected pre-work.
- RED: seven mutations reached temp; GREEN: alias 1/1, full real 1D 14/14, shared+1B+1C compatibility 40/40, canonical 137/137, pycompile 0.
- All prior four closed fixes remain intact; protected/planned/assets unchanged.

## Required re-review

Review read-only. Inspect exact before/current pairs plus the updated report. Verify the immutable mapping is genuinely complete and cannot alias mutable runtime objects; unit/value/complex representation comparisons are robust; validation precedes all work; supported internal sweeps remain possible; no hidden runtime-baseline fallback remains; all previously closed findings remain closed. Focused/temp diagnostics only, no edits or canonical suite.

Four Minors remain deferred: semantic status/loss-key scan, artifact-level physical-tag assertion, eight unlabeled tracking entries versus nine aligned carrier entries, and requested mesh-size terminology versus non-hard realized maxima.

Return `APPROVE` only if the remaining Important finding is fully closed and no new Critical/Important issue exists.
