# Task 10 independent publication-review package

## Authority and evidence

- Specification: `task-10-brief.md` and approved implementation plan Task 10.
- Implementation evidence: `task-10-report.md` (SHA-256 `A5F21C05FA4101A6B272024D31022CAB728C4C959A280F0DE0CD7332D9F83E50`).
- Pre-edit evidence: `snapshots/task-10-before/manifest.md` (SHA-256 `E70DC2945FF14CB4DAECF62B1A963632703D58157519F4377C78FC726FE93EBE`) and its snapshot files.
- Important disclosure: the pre-edit `test_run_1b.py` and `test_run_1c.py` copies were reconstructed exactly from recorded Task 10 diffs and independently recorded pre-edit hashes, not captured contemporaneously. Review whether the hash/diff evidence supports that reconstruction; do not treat timing as contemporaneous.

## Complete live scope to inspect

- Four implemented parameter records and four five-stage source READMEs:
  - `experiments/ch01_single_waveguide/slab/`
  - `experiments/ch01_single_waveguide/rectangular/`
  - `experiments/ch01_single_waveguide/triangular/`
  - `experiments/ch02_two_waveguides/uniform_pair/`
- Root `notes_experiment.md`; protected root `notes.md` must be unchanged.
- `experiments/test_accepted_experiments.py`
- `experiments/test_environment_structure.py`
- `experiments/common/test_baseline_parameters.py`
- Task-10 accepted-state compatibility changes in `test_run_1b.py` and `test_run_1c.py`.
- All material artifacts beneath:
  - `assets/experiments/ch01/slab/` (README + 8 required artifacts)
  - `assets/experiments/ch01/rectangular/` (README + 9)
  - `assets/experiments/ch01/triangular/` (README + 9)
  - `assets/experiments/ch02/uniform_pair/` (README + 9)

Use the report's exact artifact hashes/sizes, production commands/durations, accepted metrics, pre/post hashes, and RED/GREEN transcripts as the manifest. Recompute sampled/all hashes as needed.

## Required review questions

1. Reopen all 35 generated artifacts with real validators. Verify exact inventories, no extras/zero bytes, accepted result schema/status, finite complex NPZ encoding, PNG metadata, named MSH materials/interfaces, and every artifact reference contained beneath Notes 7 without reparse escape.
2. Verify each production result scientific hash matches the current implemented record with only top-level status excluded, while its recorded full input hash is the pre-acceptance planned-file hash. Confirm solver/dependency versions against the environment lock.
3. Independently audit all gate decisions and enough stored arrays/metrics to ensure flags are not trusted blindly: 1B analytic targets; 1C/1D power/residual/tracking/ledger/convergence; 1D corner limitation; 2A isolated-to-1C, parity, tracking, localized Gram/FEM-basis/evolution, per-point gates, channel closure, detuned no-full-transfer behavior.
4. Audit production sampling grids and policies exactly, including fine/nominal accepted arrays, domain enlargement, equal-scale order checks, zero-carrier reuse, and all sweep families.
5. Audit status transitions: only top-level status changed in each baseline; all scientific values/units/types/solver/output inventories remain frozen. Verify documented reproduction works for implemented lifecycle without weakening immutable contracts.
6. Audit accepted tests for independence and mutation strength, especially recomputed 2A tracking/channel closure, version corruption, hashes/paths, and documentation stage values. Confirm they do not merely reassert stored `passed` booleans.
7. Audit all four READMEs and corresponding root `notes_experiment.md` sections against accepted JSON only. Require exact five headings/order, equations/conventions, computed numbers, photon/channel ledger, clickable valid artifact links, executed sweeps only, and explicit non-goals/planned work. Flag unsupported claims or stale planned language.
8. Audit structural-test transition from planned/README-only to implemented/exact accepted inventory while retaining rejection of nested/extra result artifacts in source or asset trees.
9. Verify root `notes.md`, 1A generator/results, unrelated source, and protected hashes are unchanged; zero work/staging/backup/test-temp residue.
10. Inspect Task 10's production-entry interruption history and ensure no partial/duplicate publication or undocumented threshold/source change entered accepted results.

## Verification scope and verdict

Review read-only. Focused artifact/doc/hash diagnostics are encouraged; do not edit and do not rerun expensive production. You may run accepted/structure tests, but do not run canonical discovery (controller will do it fresh). Classify Critical/Important/Minor with exact file/line/artifact evidence and concrete corrections. `APPROVE` only if no Critical/Important finding remains.
