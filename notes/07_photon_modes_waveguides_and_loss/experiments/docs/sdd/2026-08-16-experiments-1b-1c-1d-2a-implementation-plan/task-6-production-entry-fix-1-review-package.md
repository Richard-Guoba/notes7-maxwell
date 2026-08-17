# Task 6 production-entry Fix Round 1 re-review package

## Finding

Validated Notes root was not promoted when an equivalent occurrence already existed later in `sys.path`; an earlier shadow `experiments` package could win.

## Exact pairs

Compare live files against `snapshots/task-6-production-entry-fix-1-before/`:

- `experiments/ch01_single_waveguide/slab/run_1b.py` — SHA-256 `1449DD4867FA96DDB7372989C6DEA010B7FC63F29D8DA9E7053A67036935EC1F`
- `experiments/ch01_single_waveguide/slab/test_run_1b.py` — SHA-256 `FB36225541E17B802B5F3FBE1E01EE8D4E653645E54AABD5CC9DE3B73DD7EF20`
- `task-6-report.md` — SHA-256 `0706CD4E3DC002347B098B1BB01C0F92B380B9086CE347B125F907345B490639`

## Claimed fix

- Shadow-first subprocess RED with Notes-root dot/canonical duplicates reproduced the shadow import.
- Bootstrap lexically `normpath`/`normcase` compares only absolute entries, removes only equivalents of the already validated Notes root, promotes its canonical string to index 0, and preserves relative/unrelated order without resolving/following caller entries.
- Package import remains no-op.
- Targeted 3/3, focused 23/23, canonical 156/156, pycompile 0; no publication/status/protected change.

Review read-only. Verify exact diff, Windows path equivalence handling, empty/relative entries, unrelated absolute order, duplicates, shadow-first behavior, and no new import/path side effects. The shallow-path `IndexError` and missing dedicated package-marker reparse test remain deferred Minors. Return `APPROVE` only if the Important precedence defect is closed with no new Critical/Important issue.
