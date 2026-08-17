# Task 9 independent-review package

## Authority and scope

- Specification: `task-9-brief.md`
- Evidence: `task-9-report.md`
- Review complete 2A implementation/tests plus narrow package/scaffold additions. No shared scientific module is declared changed.

## Complete live files

1. `experiments/ch02_two_waveguides/uniform_pair/run_2a.py`
   - 76,127 bytes; 1,845 lines; SHA-256 `32D12108585321E72FEE799E8607E8E009F906C7231B8363D42891B71404739D`
2. `experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py`
   - 20,905 bytes; 417 lines; SHA-256 `68445B3A728341D2D4D6D13F0A973625874C32307204EE44FCDB50AA763535D5`
3. `experiments/ch02_two_waveguides/uniform_pair/__init__.py`
   - 57 bytes; SHA-256 `FC7C22B7908D70760DF116BBD663949E3DE06A0FB78F0E05208A80E498BEBDFF`
4. `experiments/ch02_two_waveguides/__init__.py`
   - 48 bytes; SHA-256 `5B766315ADEF87C75E5BB57A4C0EAFE47D340184EE958F73029670AA035DE0ED`
5. `experiments/test_environment_structure.py`
   - 16,856 bytes; 323 lines; SHA-256 `1863E65F47F6CA96C7E279AF99BD55CD37ACD15EBB4D6DBC5646AA0A0990BA69`

The first four are complete additions. No reliable pre-Task-9 base copy exists for the scaffold test; inspect its full live form and accept only the exact uniform-pair allowlist addition.

## Claimed evidence

- Focused real-FEM 13/13; canonical 150/150; pycompile 0.
- Independent isolated-guide `n_eff` mismatch `2.22e-16`.
- Real pair mesh 1122 triangles, named core_a/core_b/cladding, measured edge gap `.30 um`.
- Physical full-vector mirror parity `+0.999249` even and `-0.999424` odd, selected independently of eigenvalue order.
- Gram deviation `2.3147e-4`, basis residual `1.7788e-16`, full-global/reduced discrepancy `3.7124e-14`, tracking minimum `.996172`, closure exact.
- Signed `kappa=-.138699/um`, `delta=0`, `Omega=.138699/um`, `L_50_50=5.66261 um`, full transfer `11.3252 um`.
- Exact nine temporary artifacts reopen; `.79` injected failure preserves prior hashes; asset README-only; baseline planned.

## High-risk scientific review

1. Audit isolated-guide reproduction: exact 1C geometry/material/source conventions, genuinely independent solves, compatible domains/normalization, and meaningful `n_eff` agreement.
2. Audit parity selector in full: reflection coordinates, polar-vector E transform, axial-vector H transform, component signs, interpolation domain, normalization, ambiguity threshold, phase independence, and no eigenvalue-order fallback. Confirm labels `plus/minus` versus `even/odd` and signed beta/kappa conventions are internally consistent.
3. Audit `G`, `C`, localized fields, `C^H G C`, `B_local=C^H diag(beta) C`, shared Gram-aware diagnostic, onsite betas, signed kappa, delta, Omega, basis residual, isolated-to-onsite discrepancy, and units. Confirm the chosen algebra is physically consistent when measured global modes are not exactly orthogonal and the Gram gate is nonzero.
4. Audit full-global versus reduced evolution: ensure compared quantities are defined in the same inner product/basis and discrepancy is not made vacuous by deriving both paths from the same matrix expression. Verify exact synthetic symmetric/detuned checkpoints are independent of the real fixture.
5. Audit 50:50/peak/full-transfer formulas and existence conditions for detuned cases, maximum transferable power, initial localized amplitudes, phase sweep normalization, desired/unwanted/leaky/absorption/residual closure, and absence of loss/scattering/2B overclaims.
6. Audit normalized cross-mesh tracking of both branches, projection retained-power gates, parity checks for symmetric cases, every rebuild/reuse policy, exact production grids, equal-scale order gate, accepted-scale/domain policy, and zero-carrier reuse.
7. Audit immutable external contract/pre-work validation, distinct bulk/gap/cladding mesh controls and observed statistics, real SI field/Poynting conventions, exact JSON/NPZ/MSH/PNG artifacts, transactionality, status, preservation, and no real publication.

## Required verdict

Review read-only. Run focused/temp diagnostics if useful; do not edit or run canonical discovery. Classify every finding Critical/Important/Minor with file/line evidence and required correction. Critical/Important/spec gaps block acceptance. State `APPROVE` only if none remain.
