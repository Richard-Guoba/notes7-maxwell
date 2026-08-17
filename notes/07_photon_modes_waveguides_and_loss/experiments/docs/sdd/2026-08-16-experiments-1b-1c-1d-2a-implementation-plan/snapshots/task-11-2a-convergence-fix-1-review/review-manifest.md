# Task 11 Experiment 2A convergence fix-round review package

This package supersedes the first `task-11-2a-convergence-review` package for
the independent-review findings only. It is read-only review evidence for the
truthful full/reduced metric label and the order-gate definition correction.

Review the four `.diff` files against the byte-exact
`task-11-2a-convergence-fix-1-before` snapshots, `task-11-brief.md`, the live
accepted JSON/NPZ/PNG, and the original Task 11 package.

## Findings that must be resolved

1. The stored `full_global_vs_reduced_discrepancy` is
   `max_z ||a_full-a_reduced||_2`, not a channel-power difference. The plotted
   label must be `full/reduced max ||Δa||_2 [1]`; code, tests, README, report,
   and final accepted PNG must agree.
2. `_order_sensitivity` gates the maximum even/odd order drift. The plotted
   order value must use that same maximum and an odd-larger regression must
   prevent future understatement.
3. Solver, FEM operators, algebra, gates, thresholds, coupling, and baseline
   must remain unchanged. Only 2A may be reproduced.

## Fix-round before/live hashes

```text
file             fix-round before                                                  live
run_2a.py        1FBBA6F49DDA9E73B53531CE6A76FBEE1150FF0D8377C9E00C035C52EEFCBF0F  F02ADCF2A53AA60B146AD9309DD6A1C32664E36ADB850A344AE2F08AC0E159E6
test_run_2a.py   31D2F91E726C685F9AAFCE27169A930C18BD57072812081AF479B1B00FA947BD  FE68BEDF91C3C78B54F48D1B0F371BE197D9678CF349E0651B809C876B89F065
task-9-report    E94F43CB3AB27F42F41FB2B408C3944422A8B76435F3AE0D6B79511AC6063216  D822B1330FEFEF0A0DBBDA07887469EE3C1F96D5417A3D4887CE4D050A996459
asset README     CD5CFFC502EB5BBCF8D3D1874129CB6EB68A540290AC75EC5D5E6ADD5CA398F3  75493C8B52149E2E6A3F8F9D5C1675508E84A9B015551B8BAB09D92ADC78E9ED
baseline         553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF  553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

The four fix-round before snapshots are byte-identical to the listed hashes.

## Diff-file hashes

```text
asset-README.diff   1,521  EF2E49EB6F45DE4C25A130557D0603BE2CA81B3B76B7B07F65DF0D2BB616E252
run_2a.diff         4,910  CFFD96213668D2D60FD87847FBAD0F3E6532216514741C0944706F08976D9699
task-9-report.diff 14,283  EBE9F287CB8C781AD2BBE3E85876BB6A792A90F6079DEBC33BE95919EBEB7A43
test_run_2a.diff    6,888  F4F5E8147FA9BB9587F62EFBE279378D7F6694C771607D1F0D41F64795F77761
```

## Strict fix-round TDD

```text
truthful amplitude-label RED       1 failure / 1 test / 0.015s
truthful label GREEN                3/3 / 0.214s
odd-larger order-gate RED           actual 4e-4, required 8e-4 / 0.045s
max(even,odd) order GREEN           3/3 / 0.242s
```

The production diff changes only convergence-series assembly: the label and
the order drift definition. No numerical solver/algebra code changed.

## Exact final production reproduction

```text
start       2026-08-17T12:11:28.0689158+01:00
end         2026-08-17T12:34:11.6586551+01:00
duration    1363.590s
exit        0
```

The transaction produced exactly nine generated artifacts plus README, zero
subdirectories, `status=accepted`, parameter status `implemented`, and no
temporary/work/staging/backup residue.

```text
2a_convergence.png              110,926  A2293C876C4D0A23AF414E498C6D1198E2768C5DE521A2231DE5FC5C360FEB19
2a_fields.npz                 2,573,678  5BE52B222F62DB9302BB52DF9F43155D6761438C65D1FE8C25927F2B901D4774
2a_gap_wavelength_sweeps.png     64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                  31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png        195,612  B927350592054AEFD43C48902227C00FD2835598BDA67E84535E8A06C14B431B
2a_localized_basis.png          197,613  1028A94181CD98818384F4940ABD98849E14641D526B10F43E14433D4C5CC328
2a_mesh.msh                     274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                 132,159  B29865A25FC90C1440C2EC96C34C5F09F8D0CEE53588D3053BB5CE2705B29F66
2a_transfer.png                  53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                            625  75493C8B52149E2E6A3F8F9D5C1675508E84A9B015551B8BAB09D92ADC78E9ED
```

## Final accepted diagnostics

```text
mesh even Δn_eff                         2.6464809956738833e-4
domain even Δn_eff                       1.9784150529789102e-4
order even Δn_eff                        5.884361415675610e-4
order odd Δn_eff                         2.3897640043157864e-4
plotted/accepted order max               5.884361415675610e-4
global Gram ||G-I||_F                    1.0829476288325589e-6
FEM two-state residual                   1.7206090227547293e-8
stored max ||Δa||_2                      7.857992953018227e-7
independent NPZ max ||Δa||_2             7.857992953018227e-7
independent max channel-power difference 1.5315203569787883e-6
strict gate                              1e-3
```

The last two discrepancies are intentionally distinct. Only the amplitude
state-vector norm is stored, gated, and plotted.

## Visual and final verification

The final `2059 x 688` RGBA convergence PNG was actually viewed after
promotion. Its unclipped legend visibly contains
`full/reduced max ||Δa||_2 [1]`; it also contains mesh, domain,
max-defined order, global Gram, FEM two-state, and all `1e-3` threshold
entries. The title, axes, and legend are readable and nonblank.

```text
complete focused 2A                    23/23 / 228.236s
shared plotting + artifact publication 23/23 / 1.844s
py_compile                              exit 0
```

The reviewer's extra accepted/structure/baseline run had 18 passes and three
controller-routed transition failures for 1C/1D/2A at hardcoded historical
planned-baseline hashes. `experiments/test_accepted_experiments.py` is
explicitly prohibited from Task 11 experiment agents and canonical discovery
is deferred until the controller freezes all three corrected publications.
This package does not conceal or alter that known transition state.

Protected hashes remain unchanged for root notes, 1A, `notes_experiment.md`,
shared plotting source/tests, `final-verification.md`, and `progress.md`.
During the coordinated transition, the controller updated the prohibited
shared accepted test from `A88CD4C0...CD5` to `934B8E96...DDB` and the Task 10
report from `8BCF2EB9...01C` to `9E7CE4ED...115`; this Task 9 agent did not
edit either file. No 1B/1C/1D file was edited by this task.

## Reviewer decision requested

Re-review the live PNG/JSON/NPZ, both corrected definitions, strict TDD,
production transaction, exact inventory, protected scope, and residue. Return
`APPROVED` only with no Critical or Important finding; list any remaining
Minor separately.
