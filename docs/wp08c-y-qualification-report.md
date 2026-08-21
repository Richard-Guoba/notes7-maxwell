# WP-08C symmetric Y-junction qualification

## Outcome

WP-08C is rejected at R10 metric preflight. No diagnostic condition met the
fixed `power residual <= 0.02` gate, so the official R10/R14/R18 convergence
triplet and conditional sensitivity campaign were not run.

The numerical producer was clean commit
`1d5d52d0e8a63505167d618a12f6d5830b14051b`, descended from the required
source commit `a6522c54b7879cecaf20f456395b296fdcfca598`. Bulk evidence is permanent
under `/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification`.

## Purity diagnosis

The invalid values above one came from the legacy ratio: desired forward modal
power divided by signed physical monitor flux. Signed flux contains the
opposing contribution of backward power and is not a valid forward-modal purity
denominator. The ratio is preserved, raw and unclipped, as
`legacy_forward_mode_over_signed_flux_ratio`.

Corrected per-output purity is desired forward modal power divided by the sum of
all forward propagating modal powers in that output's configured search.
Aggregate purity uses the corresponding sums across both outputs. Backward and
evanescent modes are excluded from those denominators and reported separately.
The ledger rejects missing bands, incomplete searches, non-finite operands,
non-positive denominators, and inconsistent modal coverage.

For the source-pinned baseline, both output purities and aggregate purity are
`1.0`. Aggregate forward modal power is `249.9109555830778`, backward modal
power is `0.3990944295557226`, signed output flux is
`249.7291546167672`, modal coverage is `0.999129883478849`, and the labelled
legacy ratio is `1.000727992558937`. Nothing is clipped.

## R10 diagnostics

All transmission and residual values below use signed physical monitor flux.
Imbalance is exactly `abs(F_upper - F_lower) / (F_upper + F_lower)` for positive
outward fluxes.

| Condition | Residual | Transmission | Aggregate purity | Imbalance | Result |
|---|---:|---:|---:|---:|---|
| baseline | 0.0270201 | 0.9713765 | 1.0 | 3.05e-10 | reject |
| monitors toward split 0.5 um | 0.0265657 | 0.9718309 | 1.0 | 3.05e-10 | reject |
| monitors away from split 0.5 um | 0.0273259 | 0.9710706 | 1.0 | 3.05e-10 | reject |
| output leads longer 2 um | 0.0269920 | 0.9714048 | 1.0 | 3.05e-10 | reject |
| PML distance farther 1 um | 0.0269945 | 0.9714023 | 1.0 | 3.05e-10 | reject |
| padding high | 0.0269962 | 0.9714005 | 1.0 | 3.09e-7 | reject |
| branches longer 4 um | 0.0289417 | 0.9679144 | 1.0 | 5.02e-10 | reject |
| total branch separation reduced 1.5 um | 0.0286039 | 0.9712694 | 1.0 | 4.30e-10 | reject |

Moving the monitors changes residual by less than `0.00046`; lead length, PML
distance, and padding are similarly ineffective. Throat/branch and branch/lead
continuity errors are exactly zero, mirror error is zero, output directions are
positive outward x, and flux signs are correct. The residual equals the reported
unmonitored power, identifying physical radiation as the unresolved gate failure.

## Verification and scope

Focused verification: `105 passed in 33.82s`. No unrestricted repository-wide
pytest was run. Manifest assembly verified 56 bundle files and one campaign
summary file. The qualified S-bend was not changed. No MMI, directional-coupler,
or 3D work was started, and no threshold was loosened.

## WP-09 recommendation

No beamsplitter is qualified for WP-09. Record the symmetric Y-junction as
failing WP-08C preflight. Any further Y optimization or alternative topology
must be a separately authorized study; WP-08C itself must not begin it.

