# Task 10: Run production calculations, publish accepted artifacts, and update five-stage records

## Authorized scope

- Run production profiles for 1B, 1C, 1D, and 2A serially.
- After each run independently passes every gate and exact inventory/version check, change only that experiment's `baseline_parameters.json` status from `planned` to `implemented` using `apply_patch`.
- After all four runs are accepted, create `experiments/test_accepted_experiments.py`, update the four experiment READMEs, update the matching sections of root `notes_experiment.md`, and narrowly adapt structural tests from planned/README-only state to the exact implemented inventories.
- Write `task-10-report.md` in this SDD directory.

## Protected state and safety

- Root `notes.md` contains a preserved user-owned concurrent change. Its current protected SHA-256 is `55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440`; do not edit it.
- Snapshot with `apply_patch` before editing: all four baseline JSONs, four source READMEs, `notes_experiment.md`, structural tests, and any other existing file modified by Task 10.
- Record pre-production full-file hashes for protected notes, 1A, all four baselines/READMEs, and asset README files. Record exact initial asset inventories; each must be README-only before production.
- Use only each driver's transactional publisher. Do not manually copy partial artifacts into real asset directories. Never relax a threshold or delete prior material to make a run pass.
- If any production run fails a numerical/scientific gate, stop immediately with exact evidence. Do not transition status or edit documentation. The controller will route a TDD fix to the responsible earlier task.
- Do not update `notes_experiment.md` or any README until all four accepted inventories exist and validate.

## Step 1: Freeze pre-production evidence

Run fresh canonical discovery and capture exact output. Hash and inventory all protected/target files. Verify zero work/staging/backup residue. Create pre-edit snapshots using `apply_patch` for planned edits.

## Steps 2–5: Serial production and acceptance

Use the local environment Python and the exact commands from the approved plan:

```powershell
& $python experiments/ch01_single_waveguide/slab/run_1b.py --parameters experiments/ch01_single_waveguide/slab/baseline_parameters.json --output-dir assets/experiments/ch01/slab
& $python experiments/ch01_single_waveguide/rectangular/run_1c.py --parameters experiments/ch01_single_waveguide/rectangular/baseline_parameters.json --output-dir assets/experiments/ch01/rectangular
& $python experiments/ch01_single_waveguide/triangular/run_1d.py --parameters experiments/ch01_single_waveguide/triangular/baseline_parameters.json --output-dir assets/experiments/ch01/triangular
& $python experiments/ch02_two_waveguides/uniform_pair/run_2a.py --parameters experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json --output-dir assets/experiments/ch02/uniform_pair
```

Paths above are relative to the Notes 7 root; use the exact absolute workspace paths in actual commands.

After each command and before status change:

1. Require exit 0 and no terminating warnings/errors.
2. Reopen the exact required inventory through the common validator; reject missing/extra/zero-byte/invalid JSON, complex NPZ, PNG, or MSH files.
3. Require result `status="accepted"`, experiment ID, complete production grids, current scientific hash, pre-acceptance full input-file hash, actual solver/dependency versions, and all common/experiment-specific decisions passed.
4. Independently recompute/check the most important physics values and thresholds from stored arrays/metadata rather than trusting only `passed` flags.
5. Confirm the asset transaction left no work/staging/backup residue and did not alter other experiments.
6. Only then patch that baseline's top-level status to `implemented`; all values, units, selections, solver metadata, and requested outputs remain byte-semantically frozen.

Run in order 1B → 1C → 1D → 2A. A successful earlier experiment remains published if a later one fails, but no docs/notes are updated until all four succeed.

## Step 6: Accepted-artifact tests (RED before docs)

Create `experiments/test_accepted_experiments.py` after the four numerical acceptances. It must:

- reopen every result JSON, NPZ, PNG, and applicable MSH and enforce exact inventories;
- require each parameter record `implemented` and current scientific hash agreement (status excluded), plus recorded pre-acceptance full-file SHA-256 and exact version mappings;
- require all acceptance gates and finite/valid complex encodings;
- independently check 1B analytic targets, 1C/1D mode/power/residual/ledger/convergence, and 2A isolated-to-1C agreement, parity, Gram/FEM-basis/evolution/tracking/closure/detuned-transfer evidence;
- resolve every artifact reference beneath Notes 7 with path/reparse containment checks;
- assert no failed/staging/backup directories;
- require each README and `notes_experiment.md` section to link the accepted results/artifacts and use implemented language.

Run it before documentation edits. Expected authentic RED: numerical/artifact/status assertions pass, documentation/link assertions fail.

## Step 7: Documentation from accepted JSON only

Update the four experiment READMEs and their corresponding `notes_experiment.md` sections only from accepted JSON/NPZ metadata. Preserve broader theory and remove only obsolete “planned/no executable result” claims.

Each experiment section must retain exactly and in order:

```text
### Stage 1 — Present the complete equation and conditions
### Stage 2 — Solve and calculate the allowed modes
### Stage 3 — Define the photon and calculate its amplitudes
### Stage 4 — Generate the required pictures
### Stage 5 — Study parameters and determine function
```

- Stage 1: equations, units, geometry, materials, source, boundary, phase/power/sign conventions.
- Stage 2: accepted modes, beta/n_eff, residual/power, mesh/domain/order convergence, and experiment-specific gates.
- Stage 3: normalized photon or localized input, complex amplitudes, full probability/channel ledger and honest limitations.
- Stage 4: clickable relative links to every required PNG/JSON/NPZ/MSH and reproduction command.
- Stage 5: only executed production sweeps, conclusions supported by stored results, acceptance gates, and an explicit still-planned/non-goal list (including no PML leakage/material loss/interface reflection/2B scattering unless actually solved).

Do not hand-copy unsupported rounded values; generate prose from accepted JSON evidence and verify links.

Narrowly update structural tests so implemented sources and exact accepted asset inventories are now required, while nested/extra artifacts and status regressions remain rejected. Preserve source-directory no-result-artifact guards.

## Step 8: GREEN and evidence

Run accepted-artifact focused tests, all experiment focused suites as appropriate, canonical discovery, and pycompile for changed Python files. Verify protected hashes, exact inventories, implemented statuses, current links, no temp residue, and unchanged 1A/root `notes.md`.

The task report must include command start/end times, exit codes, exact production durations, artifact hashes/sizes, major accepted metrics/gates, pre/post baseline hashes, authentic documentation RED/GREEN, canonical output, snapshots, and any warnings/limitations.

## Required production inventories

- 1B: exact eight files from the approved design (no mesh).
- 1C: exact nine `1c_*` files.
- 1D: exact nine `1d_*` files.
- 2A: exact nine `2a_*` files.
- Preserve the existing asset `README.md` alongside each exact required inventory only if the approved directory contract/test explicitly includes it; otherwise document how the common validator handles the pre-existing README without weakening the exact material-artifact set.
