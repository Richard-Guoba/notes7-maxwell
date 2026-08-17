# Notes 7 Maxwell 1A–2A cross-platform qualification

Date: 2026-08-17
Platform: WSL2/Linux, Python 3.12.3
Decision: **accepted** for the production profiles

## Provenance

The Windows Notes 7 tree was imported read-only and is tracked by
`manifests/windows-notes7-source.sha256.json` (349 files; manifest SHA-256
`74d50f6da3806a19b2fc0adffef6fc3fcc7965767206668f81ba84217749949e`).
No qualification output was written into the Windows-reference directories.

The Linux 2D environment used lock SHA-256
`5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a`.
Its accepted audit is `environments/linux-2d-audit.json` (SHA-256
`5c0aa1febadcad71b7501598b445a3685df0aebec31d3837cf13951170bdc91e`).
The numerical backend versions were FEMWELL 0.1.12, Gmsh 4.15.2,
scikit-fem 12.0.2, NumPy 2.5.2, SciPy 1.18.0, and Matplotlib 3.11.1.
The current accepted publication identity hashes this lock together with the
materialized case and backend versions; earlier backend-only identities remain
retained as immutable legacy evidence and cannot satisfy the current cache.

## Analytic regressions

The common analytic adapter recomputed the accepted values from the materialized
case files. The automated gates passed.

| Case | V | u | w | n_eff | beta (1/um) | root residual | overlap | guided probability |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1A circular LP01 | 2.190064550298251 | 1.5881551367574014 | 1.508027186778859 | 1.4468479282391995 | 5.865041060926299 | 8.19e-14 | 0.9814879622109736 | 0.9633186199650494 |
| 1B symmetric slab TE0 | 1.4065702050570639 | 0.8877591934710543 | 1.0910194114505452 | 1.7979471001124276 | 7.2882805177500325 | 0 | 0.9719981326938867 | 0.9447803699604026 |

For 1A, the normalization and probability-closure errors were zero. For 1B,
the normalization error was `9.97e-11` and probability closure was zero. The
1B dimensionless accepted-target tolerance remained `1e-5`.

## Numerical production regressions

The effective-index comparison used the required strict absolute difference
`<1e-3`; other cross-platform scalars used relative tolerance `1e-3`.
Phase-invariant sampled field overlaps required at least `0.80`, and every E/H
component of a mode used one shared global phase before its phase-aligned error
was tested at no more than `1.0`. The original numerical gates remained power error `<1e-6`,
eigenpair residual `<1e-8`, probability closure `<1e-3`, tracked overlap
`>=0.80`, and applicable 2A reduced-basis errors `<1e-3`.

| Case | Fingerprint | n_eff absolute error | max other scalar relative error | min field overlap | power error | eigen residual | tracked overlap | Decision |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1B FEM slab | `a06073c220bf…446d` | 0 | 0 | 1.000000 | 0 | 1.33e-12 | 0.998078 | accepted |
| 1C rectangular | `c1a5676a6425…ded9` | 4.44e-16 | 9.20e-15 | 1.000000 | 4.44e-16 | 2.35e-13 | 0.993806 | accepted |
| 1D triangular | `9b11a635a18e…892d3` | 1.11e-15 | 7.28e-15 | 1.000000 | 4.44e-16 | 2.51e-13 | 0.984917 | accepted |
| 2A uniform pair | `254f99eca590…1958` | 6.66e-16 | 9.30e-15 | 1.000000 | 4.44e-16 | 1.73e-13 | 0.916794 | accepted |

The 1C and 1D comparisons covered n_eff, beta, confinement, effective area,
source-overlap amplitude, guided probability, all Ex/Ey/Ez/Hx/Hy/Hz complex
fields under one shared mode phase, mesh/domain/order sensitivity, power,
residual, closure, tracked overlap, and complete driver-artifact inventory.
Their largest shared-phase field errors were `5.23e-13` and `3.37e-13`,
respectively.

The 2A comparison additionally covered all six E/H components of both even and
odd modes, coupling coefficient, 50/50 and full-transfer lengths, maximum
transferable power, localized-basis Gram deviation (`1.08e-6`), two-state basis
residual (`1.72e-8`), and full global versus reduced-model discrepancy
(`7.86e-7`). The complete
metric-by-metric values, thresholds, pass/fail decisions, reference hashes,
and empty failure lists are stored in each `regression.json` below.

## Reference hashes and evidence

| Case | Windows result SHA-256 | Windows fields SHA-256 | Linux evidence directory |
| --- | --- | --- | --- |
| 1B | `8557bb81a1f4f8038c3b93be5e0d704b52eccf805ab6ef2c2e9750306f86ac81` | `afa85532e8b656a773247829ed8f1316f712fa12120cb977335efa039e6865b0` | `assets/experiments/wsl_validation/1b_slab_fem/a06073c220bf526a97c0c208b2aca8c55edbf65f871a815cfe4a44588ec2446d/` |
| 1C | `eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11` | `6a7def0c45a50f3e17ed304bd7f6599174274760db12e8376d36c439159e7645` | `assets/experiments/wsl_validation/1c_rectangular/c1a5676a642571a043e865a595d6843d567f7d7767220d60f6537161fee9ded9/` |
| 1D | `f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01` | `75a1d5ea72f67b1371af98d78d2f5570f0cb4ca037ea687d503173c2785455b8` | `assets/experiments/wsl_validation/1d_triangular/9b11a635a18ef2954138da88af5b9daa89b5ca6c4ce5eb4004b2c3661b4892d3/` |
| 2A | `b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66` | `5be52b222f62db9302bb52df9f43155d6761438c65d1fe8c25927f2b901d4774` | `assets/experiments/wsl_validation/2a_uniform_pair/254f99eca590d4bf889c33dda03ed873557f395ccf1449ffe617e7d76e601958/` |

Each two-dimensional vector case includes the frozen driver plots and portable
NPZ/mesh data plus common geometry, mesh, signed real/imaginary E and H,
intensity, cyclic phase, signed longitudinal Poynting, source-projection with
its probability-channel ledger, and convergence plots. Numerical 1B is
one-dimensional and retains its eight accepted driver artifacts instead of
being presented as a 2D field. Every case also contains canonical input,
result, validation, environment, solver-log, and SHA-256 manifest records; the
four records contain 32, 26, 26, and 43 acceptance decisions respectively.
The current lock-aware full-batch invocation summary is
`assets/experiments/wsl_validation/_summaries/75f7fb32bb098a6386cf60594319ac41b15b53f288532dd822027d123651a761.json`.

## Commands

```bash
bash scripts/bootstrap_maxwell_2d.sh --refresh-lock
.environments/maxwell-2d/bin/python scripts/verify_maxwell_2d.py \
  --output environments/linux-2d-audit.json
.environments/maxwell-2d/bin/python -m pytest \
  tests/maxwell_solver/test_analytic_backend.py \
  tests/maxwell_solver/test_regression_2d.py \
  tests/maxwell_solver/test_visualization_2d.py
.environments/maxwell-2d/bin/python scripts/qualify_maxwell_2d.py \
  --profile production \
  --output-root assets/experiments/wsl_validation
```

This command generated the committed evidence directly. The qualifier publishes
accepted or smoke-test output atomically as
`{output-root}/{case-id}/{case-fingerprint}/` for accepted production evidence
and `{output-root}/_smoke/{case-id}/{case-fingerprint}/` for reduced smoke
evidence. A populated production root is safe to re-run: a matching
manifest-verified accepted fingerprint is reused, only an absent fingerprint
is published atomically, and no existing accepted destination is replaced.
Rejected evidence remains separately preserved under `{output-root}/_unaccepted/`.

## Portable Linux provenance correction

The first accepted Linux evidence set exposed its internal adapter temporary
directory in the two path operands of each copied `*_results.json` command.
Those paths are execution scaffolding, not numerical inputs, and included the
host-specific `/home/guoba/.../.maxwell-adapter-*/` prefix. The adapter now
publishes the stable command operands
`<adapter-staging>/materialized-parameters.json` and
`<adapter-staging>/driver-output` for every newly generated driver record.

The committed production evidence was updated without a second numerical run:
for each of the four already accepted result records, a deterministic
postprocessor verified the two expected transient operands, replaced only
those operands, checked that restoring the original command made the complete
JSON record byte-for-value equivalent, revalidated the accepted result schema,
and rebuilt that directory's manifest using its existing artifact descriptions
and fingerprint. No field archive, mesh, plot, metric, gate, source reference,
or accepted parameter record was changed. This preserves the accepted raw
numerical outputs while making the copied provenance portable.

## Negative evidence and limitations

A separate test-profile run correctly left 1C, 1D, and 2A as
`computed-unaccepted`: its deliberately coarser meshes exceeded one or more
unchanged production cross-platform tolerances. This confirms that a plausible
plot or successful eigensolve alone cannot promote reduced evidence.

The complete production batch took about 40 minutes on this WSL host; most of
that time was 2A's 27 coupled FEM solves. The current backend covers the locked
Notes 7 geometries and parameter semantics only. Arbitrary CAD, anisotropic or
dispersive tensor materials, radiation/PML studies beyond the accepted drivers,
and general three-dimensional devices remain outside this 2D qualification.
