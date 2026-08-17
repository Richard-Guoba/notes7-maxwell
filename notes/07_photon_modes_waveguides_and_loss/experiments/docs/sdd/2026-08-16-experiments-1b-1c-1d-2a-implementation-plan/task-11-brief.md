# Task 11: Final scientific, visual, structural, and preservation verification

## Output and mutation boundary

- Create only `final-verification.md` in this SDD directory, plus the environment verifier's normal new smoke-report/log output.
- Work read-only otherwise. Do not edit any production/test/document/artifact unless a failure is first reproduced by a focused test and routed back through the controller.
- Do not rerun production or change statuses/artifacts.

## Step 1: Fresh complete suite

Run exact unfiltered discovery in a new process with local Python and record start/end time, count, duration, exit code, and full summary. Cached/filtered evidence is invalid.

## Step 2: Fresh environment smoke

Run `experiments/environment/verify_environment.py` with the local Python. Identify the newly written JSON/log. Require `research_experiment=false`, nonempty real mesh, named/material evidence, and bound `1.44 < n_eff < 2.0`; record triangle count, n_eff, output paths, hashes, and exit code. Confirm this is bootstrap smoke, not a research result.

## Step 3: Preservation and boundaries

- Recompute protected SHA-256 for root `notes.md`, 1A generator, and `1a_results.json`; require exact approved hashes.
- Record pre-production and final `notes_experiment.md` hashes and the Task 10 snapshot/diff evidence showing only documentation changes.
- Enumerate with `rg --files` and prove all new sources/tests/reports/meshes/data/images are beneath Notes 7; no work/staging/backup/test-temp residue, reparse escape, or result artifact in source directories.
- Reopen exact 9/10/10/10 asset directory inventories including README and validate all 35 generated artifacts/hashes/sizes.

## Step 4: Accepted scientific decision table

Build a compact table for 1B/1C/1D/2A from accepted JSON/NPZ containing, where applicable:

- mesh/triangle count (or analytic/no mesh for 1B), accepted mesh/domain/order;
- principal/even/odd `n_eff`, power error, FEM residual;
- last-two mesh drift, final domain-enlargement drift, order drift;
- tracking minimum, probability/channel closure;
- 1B analytic cross-check/targets;
- 1D corner status/areas;
- 2A Gram deviation, FEM two-state residual, full-vs-reduced discrepancy, isolated-to-1C differences, signed kappa/delta/Omega, lengths and detuned no-full-transfer evidence.

Independently recompute values where exported arrays permit. Require explicit units/definitions and all thresholds. Explicitly list non-goals: no PML leakage result, no material absorption result, no interface reflection/insertion-loss result, no resolved radiation continuum, and no 2B scattering result.

## Step 5: Visual QA

- Open all 24 PNGs with Pillow; require nonzero sensible dimensions, Experiment metadata/caption, and readable format.
- Use actual image viewing (not metadata only) to inspect at minimum four figures per experiment: geometry, signed/phase-sensitive field, projection or transfer, and convergence. This is at least 16 visual inspections.
- Confirm geometry/material boundaries, axes and units, legends/colorbars, parameter captions/tags, signed or real/imaginary information rather than magnitude only, no clipping/blank panels, and agreement with accepted values.
- Record every inspected filename, dimensions, and concise visual verdict. If any figure is illegible/misleading, stop and report with screenshot/file evidence; do not silently accept it.

## Step 6: Final report

Write `final-verification.md` via apply_patch with exact commands/outputs, smoke evidence, scientific table, visual inventory/verdicts, protection hashes, artifact inventories, links, and remaining limitations. State completion only if every check passes.

Run focused accepted/structure checks after writing the report if the report itself is referenced by no test; do not rerun canonical after no source/test/artifact edit. The controller will perform the mandatory final fresh canonical run after independent review.
