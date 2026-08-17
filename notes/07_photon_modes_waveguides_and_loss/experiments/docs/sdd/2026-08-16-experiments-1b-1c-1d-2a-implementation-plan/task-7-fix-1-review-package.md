# Task 7 Fix Round 1 independent re-review package

## Authority

- Original specification: `task-7-brief.md`
- Initial review: mailbox verdict summarized in this package below
- Updated implementation evidence: `task-7-report.md`, section `Fix Round 1`
- Pre-fix snapshots: `snapshots/task-7-fix-1-before/`

## Initial Important findings to verify closed

1. Source probability used only quasi-TE modes, omitting a real bound quasi-TM channel and making the y-polarized `guided_probability` misleading.
2. The production order gate compared order-2 medium/nominal with order-1 fine/nominal, mixing order and mesh errors.
3. Unsupported non-baseline physics/geometry inputs could reach a rectangular, real-index solve silently.

## Files and exact comparison sources

Compare each live file with its same-named pre-fix snapshot:

- `experiments/ch01_single_waveguide/rectangular/run_1c.py`
  - before: `snapshots/task-7-fix-1-before/run_1c.py`
  - current SHA-256: `9B94DDDD6FB29333CED935FC58C260F77E72DD23584C70687E5830232F279010`
- `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`
  - before: `snapshots/task-7-fix-1-before/test_run_1c.py`
  - current SHA-256: `CE1E3BDC8533C43A2D134C099350736C3226F63437E9A8230221528B929E44A7`
- `task-7-report.md`
  - before: `snapshots/task-7-fix-1-before/task-7-report.md`
  - current SHA-256: `7307A93433D169DCF15382588A15E9766287A51657A69294387A5AEC831DE021`

No other Task 7 implementation file was declared changed in this fix round.

## Claimed RED/GREEN evidence to audit

- RED: 8 focused tests with 9 failures and 1 error: y polarization exposed only `TE`; eight unsupported mutations reached the builder; equal-scale order helper was absent.
- GREEN: 8/8 focused real-FEM tests; 118/118 canonical; `py_compile` exit 0.
- Real y-source probabilities: quasi-TM `0.8158209919650152`, total retained bound `0.8158216727156121`.
- Production order helper serializes order-1 and order-2 medium/nominal points and rejects a `.75` versus `1.0` scale mismatch.
- Ten unsupported-input mutations reject before meshing/solving/output.

## Re-review requirements

Read all three before/current pairs in full or inspect exact no-index diffs plus enough surrounding code to verify behavior. You may run focused diagnostics/tests in temporary Notes 7 directories, but do not run the whole canonical suite and do not edit anything.

Confirm that:

1. `selected_modes`/principal quasi-TE tracking is distinct from the complete positive-power bound-mode source basis, every bound mode is phase-fixed/normalized compatibly, ledgers and serialized names now mean total retained guided probability, and y-polarized coupling really counts TM.
2. The production order comparison uses equal mesh scale and domain scale on both sides and the serialized evidence cannot misstate that comparison.
3. Unsupported changed model inputs are rejected deterministically before any builder/solver/output call, covering the complete frozen 1C schema wherever the implementation cannot honor a change.
4. Existing tracking, exact inventory, transactional preservation, status, and no-publication guarantees were not broken.

The two initial Minor findings remain deliberately deferred: projection-quality diagnostics are not separately recorded/gated; requested bulk mesh size is not independently enforced and its metadata name may imply realization. Do not upgrade these without new evidence of a correctness/specification failure.

Classify any new finding Critical/Important/Minor. State `APPROVE` only if all three original Important findings are closed and no new Critical/Important regression exists.
