# Task 11 Fix Round 1 controller integration review package

This is the exact snapshot-to-live package for the original Task 11 reviewer's
Fix Round 1 re-review. Review read-only. Do not run production. The controller
will run full canonical discovery only after this package is approved.

## Routed findings

1. 1C mixed analytic-source SI E with raw FEM modal E/H while claiming SI.
2. 1C/1D/2A convergence publications omitted required order and/or localized
   series. The final 2A review correction additionally requires
   `order=max(even, odd)` and `full/reduced max ||Δa||_2 [1]` rather than a
   false power-difference label.
3. The Task 10 status header/table required explicit historical/superseded
   qualification.

Owner evidence is in `task-7-report.md`,
`task-11-1d-convergence-review/review-manifest.md`, and the final superseding
`task-11-2a-convergence-fix-1-review/review-manifest.md`. The final 2A fix was
independently approved with no scoped Critical, Important, or Minor finding.

## Exact pre-edit and live boundaries

The apply-patch snapshot manifest is
`../task-11-fix-1-before/manifest.md`, 1,028 bytes, SHA-256
`5963A2872F4525D92013F2BD6BD51E1FAB09B82AE2C381BF8D40EE3FB06813FD`.
Every before snapshot is byte-identical to its recorded live source. Progress
was snapshotted only after owner reviews and controller tests passed, directly
before its Task 11 state was appended.

| File | Before SHA-256 | Live SHA-256 |
| --- | --- | --- |
| `experiments/test_accepted_experiments.py` | `A88CD4C0E786668EA419028089E8A549F16016F34469C767B027A67023600CD5` | `6DA6FE1B550A6BA04A15DDA8C6A69979E6399F49E60D70F0CCFEAD98E18E7DB0` |
| `final-verification.md` | `30E04CFC871C893F686B60BABA5E88AE9B490B56415CD1B6B7EF04A2A51527E2` | `A3747125988A8682D50925D93C051CCB84DC57830FD4BB9B001B44CA25B62F0A` |
| `task-10-report.md` | `8BCF2EB9786FF1861865C3434E51C4768B0B8D75911E9809A50F75B78CFBE01C` | `9E7CE4ED9D5102A38A678602666307F9DF16414D2C01C734B4D587DA77B38115` |
| `progress.md` | `19DDDB315A1FF3C7D54C4D99666C97755753600297FECE3DA2D2B5A1A40D3021` | `E8394035D64F90C557872523729D54CC5259E8FF64FFC2145EFD856DF9937F19` |

Exact diff files:

```text
final-verification.diff          28,911  BA944E7374086D9C7D4D8FC35B20DFC86B490527E9A5BD0DA073D11B462312B7
progress.diff                     2,755  7503CA85384F52951FBAFBFB516CA762BB72AE2346595C213DC9BB58E9F780DC
task-10-report.diff               2,942  A4A702DB33E734928CBEAD0241DC83BF60E1E793F5B1579672BC189443452122
test_accepted_experiments.diff   17,930  44E63D656D859B593982554E2B41926D3527D4DBEE110C48DFDCE8F63F461EBB
```

## Strict integration RED and GREEN

The untouched shared accepted contract ran against the regenerated 1C/1D/2A
publication first. It failed exactly three baseline-hash subtests:

```text
1C actual implemented 3E2FC848... versus stale planned 50EF3DDF...
1D actual implemented 7AB5802A... versus stale planned 6BA5DC42...
2A actual implemented 553AC3F3... versus stale planned D13CC250...
Ran 3 tests in 0.607s
FAILED (failures=3)
```

After the final reviewed 2A correction promoted, the partially reconciled
contract failed authentically on its first-reproduction 2A artifact size:

```text
2a_global_supermodes.png actual 195,612 versus stale 154,803
Ran 4 tests in 0.882s
FAILED (failures=1)
```

The final contract pins all 35 generated artifact hashes/sizes, current exact
baseline hashes and publication input hashes. It independently checks exact 1C
SI unit metadata, physical E/H scales, `|E|^2`, SI-to-`W/um^2` Poynting, and
the exact 1C/1D/2A convergence descriptions/series. The final GREEN was:

```text
experiments.test_accepted_experiments
Ran 4 tests in 0.925s
OK
```

## Final controller evidence

```text
accepted + structure + baseline/docs   22/22 / 1.002s / exit 0
wrapper duration                       1.317s
shared accepted py_compile             exit 0
all current PNGs Pillow decoded        24/24
required changed images manually viewed 5/5
asset inventories                      exact 9/10/10/10; 35 generated
work/staging/backup/test residue        0
reparse points                         0
result artifacts in source trees       0
```

The five manual reopens were 1C mode components, 1C intensity/Poynting, 1C
convergence, 1D convergence, and final 2A convergence. They visibly show the
correct SI labels and every required gate series; the 2A legend truthfully says
`full/reduced max ||Δa||_2 [1]`. Exact dimensions and verdicts are recorded in
`final-verification.md`.

Protected hashes remain exact:

```text
notes.md               55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
generate_1a_figures.py 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json        C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
notes_experiment.md    8F17D90D04B5EA620916D796B69ECF42AB8BD0D72604E37D0607CA1A25B7B386
```

## Re-review decision requested

Verify that both Important findings and the Minor are resolved without
changing protected files, frozen baselines, scalar science, thresholds, or
non-goals. In particular, recompute the 1C field identities and 2A
max(even,odd)/amplitude-norm definitions rather than trusting labels. Confirm
the current 35-file exact record, the five changed-image verdicts, and that the
historical Task 10 table is visibly superseded rather than silently rewritten.
Return `APPROVED` only if no Critical or Important finding remains; list any
Minor separately. Full canonical discovery remains controller-deferred.
