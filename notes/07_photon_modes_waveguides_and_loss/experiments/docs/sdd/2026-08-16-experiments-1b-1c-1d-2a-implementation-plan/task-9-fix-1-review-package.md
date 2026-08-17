# Task 9 Fix Round 1 independent re-review package

## Authority and amended remediation

- Original brief: `task-9-brief.md`
- Initial review: three Important blockers (fixed-Hadamard detuning, identity gates, missing per-sweep gates)
- Reviewer amendment: direct isolated-target reconstruction `<1e-3` was mathematically impossible because target span capture is only ~`.986` and isolated targets overlap. Approved replacement is symmetric Löwdin localization plus an independently reassembled FEM weak-form basis residual and separately propagated reduced evolution.
- Updated evidence: `task-9-report.md` Fix Round 1 appendix.
- Exact pre-fix files: `snapshots/task-9-fix-1-before/`.

## Exact before/current pairs

- `experiments/ch02_two_waveguides/uniform_pair/run_2a.py`
  - current SHA-256 `D562016380BD0AF2BE04F5059F12B7EFF626519D9B5F447530B1E749EEDEF44A`
- `experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py`
  - current SHA-256 `765590637068D56A35551712766EBE403216137F659F523271598164019FE16E`
- `task-9-report.md`
  - current SHA-256 `7BA19731850880E7880F1A281F0278BE79797DB34053A2C0482FEE02005C974A`

No other file is declared changed in this fix round.

## Claimed closure

1. Measured physical isolated-target overlaps define `P=G^-1 M`, `S=P^H G P`, and an order-independent symmetric Löwdin/polar `C=P S^-1/2`; global-mode permutation and target-column swap are covariant. Exact symmetric cases are guide-swap/parity averaged before localization and recover Hadamard behavior; mismatches are not averaged.
2. Target retained/captured powers and reconstruction fidelities remain diagnostics, not the impossible `<1e-3` gate.
3. The two-state basis residual reassembles the FEM generalized weak form with FEMWELL longitudinal scaling, forms `Y=X C`, projects `K2=(Y^H B Y)^-1 Y^H A Y`, and evaluates the full matrix residual `||A Y-B Y K2||/(||A Y||+||B Y K2||)`.
4. `B_local` is the validated positive matrix square root of `K2`; onsite/delta/signed-kappa/Omega/transfer formulas follow from it.
5. Full global propagation and reprojected local amplitudes are compared with `exp(i B_local z)` reduced propagation. Independent K2 and reduced-B perturbations make the two gates fail.
6. Every rebuilt mesh/domain/order/gap/mismatch/wavelength/frequency point enforces and serializes Gram, FEM-basis, and evolution gates. Three injected gate failures preserve prior bytes/inventory transactionally.
7. Real `+0.04 um` mismatch: widths `.66/.70`, delta `-.01587689030570605`, kappa `+.13359220274611033`, Pmax `.9860723625392792`, full-transfer length `null`, FEM basis residual `1.35054e-14`, evolution discrepancy `1.94589e-4`.
8. Symmetric accepted: basis residual `3.77140e-6`, evolution `1.68272e-4`, target captures `[.9858009341,.9857318599]` diagnostic-only.
9. Focused 16/16, canonical 153/153, pycompile 0; protected/planned/assets unchanged; no temp residue.

## Required re-review

Review read-only. Inspect all exact diffs and enough full context. Focused/temp diagnostics allowed; no edits/canonical suite.

Verify rigorously:

- Löwdin inverse square root, phase/label convention, symmetry averaging, permutation covariance, and non-Hadamard mismatch behavior.
- The FEM residual uses the actual reassembled A/B operators and correctly scaled electric generalized eigenvectors; matrix dimensions/norm denominator/eigenvalue units are sound; it is not reconstructed from already-reduced data.
- The positive square root of K2 is mathematically valid in the correct metric, lossless/Hermitian checks are meaningful, and signed kappa/delta/Omega/length formulas are consistent.
- Full global and reduced paths are genuinely distinct and the perturbations demonstrate both gates can fail.
- Per-point gates cannot be bypassed or discarded; injected failures occur before transactional publication and preserve existing bytes.
- Real mismatch detuning is not a label artifact and isolated guide B truly uses `.70 um`.
- Original parity/tracking/mesh/preflight/artifact/status/preservation behavior is not regressed.

Two original Minors remain deliberately deferred: Gram-aware/raw matrices described as exported but not in JSON/NPZ; peak-transfer length semantics when kappa is exactly zero and detuning nonzero. Do not upgrade without new correctness evidence.

Classify any finding Critical/Important/Minor. `APPROVE` only if all original blockers are closed under the amended remediation and no new Critical/Important issue exists.
