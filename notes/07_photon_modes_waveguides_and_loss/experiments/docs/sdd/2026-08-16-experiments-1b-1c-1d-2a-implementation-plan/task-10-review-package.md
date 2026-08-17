# Task 10 independent publication-review package

## Authority and evidence

- Specification: `task-10-brief.md` and approved implementation plan Task 10.
- Fix Round 1 implementation evidence: `task-10-report.md` (21,398 bytes,
  SHA-256 `8BCF2EB9786FF1861865C3434E51C4768B0B8D75911E9809A50F75B78CFBE01C`).
- Qualified original snapshot evidence: `snapshots/task-10-before/manifest.md`
  (SHA-256 `F32BAFC006110F6B3C15106B133429E72697053786ADFC8420802DBB4C165ED3`).
- Exact Fix Round 1 pre-edit evidence:
  `snapshots/task-10-fix-1-before/snapshot-manifest.md` (1,306 bytes,
  SHA-256 `206801AFBAA8F898329F62453F704EDEC4FE8FD8C5C55EC37F60F44A2D4634C0`).
  The live review package itself was snapshot exactly before this refresh.
- Important disclosure: the original pre-edit `test_run_1b.py` and
  `test_run_1c.py` copies were reconstructed exactly from recorded Task 10
  diffs and independently recorded pre-edit hashes, not captured
  contemporaneously. The qualified manifest now says this at its opening; do
  not treat their timing as contemporaneous.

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
- `snapshots/task-10-fix-1-before/` and both live report/manifest files.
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
6. Audit accepted tests for independence and mutation strength: exact artifact
   key/value mappings; every exact 1C/1D/2A sweep and convergence tuple;
   independently recomputed 1C/1D drifts, tracking minima/flags, and closure;
   central-carrier reuse plus exactly eight off-carrier rebuilds; and
   scientifically relevant JSON↔NPZ arrays/complex amplitudes. Re-run or
   inspect rejection of the five embedded corruptions, especially 1C width
   `0.60 -> 0.61`, tracking false/zero, and 1D rebuild count 9. Confirm the
   contract does not merely reassert stored `passed` booleans.
7. Audit all four READMEs and corresponding root `notes_experiment.md`
   sections against accepted JSON/NPZ only. Require exact five headings/order,
   Stage 1 governing equations/units/geometry/material/source/boundary/
   propagation/phase/power/sign conventions, complete Stage 3 complex
   coefficients and ledgers, clickable valid links, executed sweeps only, and
   explicit non-goals. Independently derive the 2A localized-transform sign
   and positive kappa from the accepted transform/coupling; flag unsupported
   claims or stale wording.
8. Audit structural-test transition from planned/README-only to implemented/exact accepted inventory while retaining rejection of nested/extra result artifacts in source or asset trees.
9. Verify root `notes.md`, 1A generator/results, unrelated source, and protected hashes are unchanged; zero work/staging/backup/test-temp residue.
10. Inspect Task 10's production-entry interruption history and ensure no partial/duplicate publication or undocumented threshold/source change entered accepted results.

## Verification scope and verdict

This is the original reviewer's Fix Round 1 re-review. Check each of the four
Important findings and the manifest Minor from the first verdict, then inspect
for regressions across the exact fix package. Review read-only. Focused
artifact/doc/hash diagnostics are encouraged; do not edit and do not rerun
expensive production or canonical discovery. The controller already ran fresh
canonical 173/173 in 314.730 s. Classify Critical/Important/Minor with exact
file/line/artifact evidence and concrete corrections. `APPROVE` only if no
Critical or Important finding remains.
