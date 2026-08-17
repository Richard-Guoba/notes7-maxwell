# Task 6 production-entry fix independent review package

## Production blocker

The approved Task 10 direct command invoked `run_1b.py` by file path from workspace root and failed before numerical work at line 26 with `ModuleNotFoundError: No module named 'experiments'`.

## Exact before/current pairs

Compare live files against `snapshots/task-6-production-entry-fix-before/`:

- `experiments/ch01_single_waveguide/slab/run_1b.py`
  - current SHA-256 `1DBCFDC1FD943ABBAB9405C3A8977C6CF41D504B811C0FA18E1A4D03982EE1C0`
- `experiments/ch01_single_waveguide/slab/test_run_1b.py`
  - current SHA-256 `9FE1EE267A072C75EA492F37A1163A200057F26A52B1D5B0E8431BEC4CF1C518`
- `task-6-report.md`
  - current SHA-256 `47229353100D5105CBA59D57C80E85EE45468E8A7C0A8B7C0563CD97874CC666`

No other file is declared changed.

## Claimed behavior

- Bootstrap runs only under direct file execution, before project imports.
- It derives and validates exact Notes 7/experiments/ch01/slab ancestry and the experiments package marker from `Path(__file__).resolve()`, with no cwd or environment-variable trust.
- It mutates only the current process `sys.path`; imported package execution is a no-op; unexpected ancestry rejects before mutation.
- Real subprocess `--help` and temporary `--profile test` succeed from workspace root with child `PYTHONPATH` removed; exact eight-file test inventory validates.
- Focused 22/22; canonical 155/155; pycompile 0; no production publication/status/protected change.

## Required review

Review read-only. Inspect exact diffs and full bootstrap/import ordering. Confirm no path confusion, symlink/reparse escape, cwd dependence, broad parent search, import shadowing beyond the exact Notes root, package-import side effect, or weakening of CLI/profile behavior. Run focused subprocess diagnostics if useful; no canonical suite, no edits. Classify Critical/Important/Minor and `APPROVE` only if the Task 10 blocker is safely closed without regression.
