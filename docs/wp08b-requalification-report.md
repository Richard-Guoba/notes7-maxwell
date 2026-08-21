# WP-08B Requalification Report

WP-08B produced one qualified single-waveguide bend but no qualified beamsplitter. The smooth S-bend is the only WP-09 recommendation. The symmetric Y-junction and Euler fallback remain rejected, and neither rejected case advanced to sensitivity.

## Fixed gates and lineage

All qualification decisions retain the documented fail-closed limits: absolute signed power residual `<= 0.02`, R14-to-R18 transmission drift `<= 0.02`, every sensitivity change `<= 0.02`, field-decay ratio `<= 0.001`, usable aggregate and per-output purity in `[0,1]` and `>= 0.95`, Y imbalance `<= 0.02`, and no outgoing power above incident power. Raw overshoot and superunit modal ratios are preserved; no value was clipped.

Convergence records change only `solver.resolution` across R10/R14/R18. PML and padding sensitivity records change their named factor plus the dependent total cell dimensions. Port sensitivity moves only the flux/eigenmode plane by `+/-0.25 um` on the same uniform lead. Every sensitivity record names the unchanged R18 parent and carries a distinct run fingerprint.

## Qualified case: smooth S-bend

The candidate is the required `L=12 um`, offset `2 um` bend. Its curvature-continuous quintic centerline has sampled `Rmin=12.8094634056 um`, above the declared `12 um` gate with the documented `1e-6 um` tolerance. The physical cell is fixed at `30 x 8 um`.

| Resolution | Transmission | Signed residual | Output purity | Decay ratio | Overshoot |
|---:|---:|---:|---:|---:|---:|
| 10 | 0.992450075 | 0.007470474 | 0.969840330 | 0.000791727 | 0 |
| 14 | 0.995645372 | 0.004246749 | 0.970514269 | 0.000661956 | 0 |
| 18 | 0.996830361 | 0.003160687 | 0.975113517 | 0.000566553 | 0 |

R14-to-R18 transmission drift is `0.001184989`. All six OFAT variants pass. The largest observed sensitivity delta is `0.001679904` in transmission for the monitor plane moved away by `0.25 um`; the largest residual change is `0.001665388`, and the largest purity change is `0.000986409`. Every sensitivity run reports zero overshoot.

The qualified numerical lineage is clean commit `6d058a7ca0b7a720c2f096f74488a970bb9a0240`, solver-source digest `31e3deed0e4c131a2fbe2847dab2972b584d6fcb1975eed28439e00334ec0a4f`, physical-parent fingerprint `53515f70d6789215bb62d65d828fb0174e9b79bca7bc69dd26f1c516b8883917`, and R18-parent run fingerprint `589a10fa89ab96dfd42498dbb1f81cd5f4f06939293ae53f5f0249522075aa2e`.

## Rejected case: symmetric Y-junction

The final candidate has a real connected `1 um` throat, two adjacent `0.5 um` single-mode arms, mirrored 16 um curvature-continuous branches, unchanged materials/source, and a fixed `44 x 12 um` cell. Connectivity error and mirror error are both zero; output directions are both `+x`.

| Resolution | Transmission | Signed residual | Lower purity | Upper purity | Imbalance | Overshoot |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.971376511 | 0.027020075 | 1.000727993 | 1.000727993 | 3.05e-10 | 0 |
| 14 | 0.984062648 | 0.015214758 | 0.999979625 | 0.999979625 | 4.83e-10 | 0 |
| 18 | 0.989135842 | 0.010458977 | 0.999786035 | 0.999786035 | 1.31e-9 | 0 |

R10 fails the fixed residual gate and its raw per-output modal ratios are slightly above one, so purity is unusable by design. The values are reported without clipping. R14/R18 pass residual and purity, and drift is `0.005073193`, but qualification is fail-closed across every grid. No sensitivity was run. Earlier connected-throat variants are preserved under the same permanent result root.

The final Y screen is pinned to clean commit `6d058a7ca0b7a720c2f096f74488a970bb9a0240`, solver-source digest `31e3deed0e4c131a2fbe2847dab2972b584d6fcb1975eed28439e00334ec0a4f`, physical-parent fingerprint `695be70b9b0010db0d6569be45f622d060b790dba8cae735e4de7c417841083d`.

## Rejected case: Euler fallback

The implemented linear-curvature Euler has length `5*pi = 15.7079632679 um`, curvature `0 -> 0.2 /um`, terminal radius `5 um`, sampled `Rmin=5.0050070593 um`, terminal angle `pi/2`, and fixed grid-aligned `26.5 x 21 um` cell. R10/R14/R18 residuals and drift pass, with no overshoot, but purities are `0.882554269`, `0.910165796`, and `0.881150086`; therefore it is rejected before sensitivity.

## Permanent evidence and WP-09 recommendation

The assembled evidence is `/home/guoba/projects/summer-research/maxwell-results/wp08b-requalification/assembled/b979551f2b5ab6fc085a/qualification-evidence.json`. The assembler verified 19 selected upstream roots and 116 files with zero failures before classification. Exact result and plot paths are listed in `docs/qualification/wp08b/result-inventory.csv` and `docs/qualification/wp08b/plot-inventory.csv`.

Recommend `wp08b-smooth-s-bend` for WP-09. Do not recommend a beamsplitter from WP-08B. The overall campaign success flag is false because no symmetric Y-junction met every fixed gate.
