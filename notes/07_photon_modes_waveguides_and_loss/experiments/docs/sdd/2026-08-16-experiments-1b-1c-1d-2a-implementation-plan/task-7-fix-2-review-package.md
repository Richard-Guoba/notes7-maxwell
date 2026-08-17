# Task 7 Fix Round 2 independent re-review package

## Remaining finding

Fix Round 1's unsupported-input preflight coerced count values with `int(...)`. Fractional, integral-float, and numeric-string values for `mesh_order`, `requested_mode_count`, or `spectral_samples` could therefore reach work or be silently truncated.

## Exact before/current pairs

Compare live files against `snapshots/task-7-fix-2-before/`:

- `experiments/ch01_single_waveguide/rectangular/run_1c.py`
  - current SHA-256 `657C54F3C8C01F73246159E851A6DE3FD1D1811AADF8A5885123FD7132DA87BD`
- `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`
  - current SHA-256 `9A2259397CBD59987D2C593AE26E9E540019FF17C5C6267D0D7FC99E8B5BAB22`
- `task-7-report.md`
  - current SHA-256 `0813D99B64588ED13ACF0AA27654410ED8FD733E1D3423465831ACFFDF1E4669`

No other file is declared changed in Fix Round 2.

## Claimed behavior

- External frozen record values must be exact built-in integers: `mesh_order=1`, `requested_mode_count=6`, `spectral_samples=9`; bool, float (including integral float), string, and changed integer are rejected.
- Input count values are never coerced before validation.
- Test-profile four-mode reduction is an explicit internal solver override and does not mutate or weaken the frozen external record.
- Invalid records create no temporary work, call no builder/solver, and leave output empty.
- RED: 9 tests with 10 failures (bool cases were already rejected by the shared loader); GREEN: 9/9 focused, 119/119 canonical, py_compile 0.

## Required re-review

Read the exact before/current pairs and updated Fix Round 2 report. Review read-only; run focused/temp diagnostics only if helpful. Confirm the remaining Important finding is closed for every type/value boundary, the internal test override is unambiguous, and no new Critical/Important regression was introduced in the all-bound source basis, equal-scale order gate, publication, or preservation behavior. The two earlier Minors remain deferred. Return `APPROVE` only if clean.
