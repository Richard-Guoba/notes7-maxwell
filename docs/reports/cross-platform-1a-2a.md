# Notes 7 Maxwell 1A–2A cross-platform qualification

Date: 2026-08-18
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
`d3235088cfba974c1005c8b6094e00e0194bd3646b821499dafbe227aa7c37a4`).
The numerical backend versions were FEMWELL 0.1.12, Gmsh 4.15.2,
scikit-fem 12.0.2, NumPy 2.5.2, SciPy 1.18.0, and Matplotlib 3.11.1.
The current accepted publication identity hashes this lock together with the
materialized case, backend versions, qualification inputs, and a mechanically
discovered 49-file generating-source closure. That closure has aggregate
SHA-256
`dc697860cae5efe0c3e79e380d4274a6533d44e1df751c1deca57ee87aa1c7c9`.
Each current result, environment, and manifest records the same identity.
Earlier identities remain retained as immutable historical evidence and
cannot satisfy the current cache.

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
| 1B FEM slab | `8f8f7e170f6f…f18da` | 0 | 0 | 1.000000 | 0 | 1.33e-12 | 0.998078 | accepted |
| 1C rectangular | `984b13c25ad6…c6bc` | 2.22e-16 | 8.22e-15 | 1.000000 | 4.44e-16 | 2.31e-13 | 0.993806 | accepted |
| 1D triangular | `fd9b76c13b6f…5e04` | 0 | 1.89e-15 | 1.000000 | 4.44e-16 | 2.41e-13 | 0.984917 | accepted |
| 2A uniform pair | `e3ec92090200…7e58` | 4.44e-16 | 4.12e-15 | 1.000000 | 4.44e-16 | 1.76e-13 | 0.916794 | accepted |

The 1C and 1D comparisons covered n_eff, beta, confinement, effective area,
source-overlap amplitude, guided probability, all Ex/Ey/Ez/Hx/Hy/Hz complex
fields under one shared mode phase, mesh/domain/order sensitivity, power,
residual, closure, tracked overlap, and complete driver-artifact inventory.
Their largest shared-phase field errors were `6.36e-13` and `2.76e-13`,
respectively.

The 2A comparison additionally covered all six E/H components of both even and
odd modes, coupling coefficient, 50/50 and full-transfer lengths, maximum
transferable power, localized-basis Gram deviation (`1.08e-6`), two-state basis
residual (`1.72e-8`), and full global versus reduced-model discrepancy
(`7.86e-7`). The complete
metric-by-metric values, thresholds, pass/fail decisions, reference hashes,
and empty failure lists are stored in each `regression.json` below.

## Reference hashes and evidence

| Case | Windows result SHA-256 | Windows fields SHA-256 | Linux evidence directory | Artifacts | Manifest SHA-256 |
| --- | --- | --- | --- | ---: | --- |
| 1B | `8557bb81a1f4f8038c3b93be5e0d704b52eccf805ab6ef2c2e9750306f86ac81` | `afa85532e8b656a773247829ed8f1316f712fa12120cb977335efa039e6865b0` | `assets/experiments/wsl_validation/1b_slab_fem/8f8f7e170f6fc79f915f35b8b6b24f4720949390e793fdb3232b56dcfc0f18da/` | 14 | `6bb508ce6c5e915a6818feb6c63b62c5096d0f9ed56138901ea6be5b4b35af19` |
| 1C | `eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11` | `6a7def0c45a50f3e17ed304bd7f6599174274760db12e8376d36c439159e7645` | `assets/experiments/wsl_validation/1c_rectangular/984b13c25ad6acf4cfe13d9cf28c9685f5300f31b99536157c7540b6079ac6bc/` | 24 | `131e1b929b4a34d12ae31c9d6ec594d49c9970e55204e6c6f2d94b37d11cd1f2` |
| 1D | `f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01` | `75a1d5ea72f67b1371af98d78d2f5570f0cb4ca037ea687d503173c2785455b8` | `assets/experiments/wsl_validation/1d_triangular/fd9b76c13b6fdc06bcfdbb7a6c97bbb684e4aa66a0af6a5881f241eee9835e04/` | 24 | `de8c5375d2065f423730b68bfd799c1ee5d9d476be3ea3b4c19692c36a7d6536` |
| 2A | `b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66` | `5be52b222f62db9302bb52df9f43155d6761438c65d1fe8c25927f2b901d4774` | `assets/experiments/wsl_validation/2a_uniform_pair/e3ec92090200e8ad156db2cf8ab05ea35293f2a4bca8064de891048e1d107e58/` | 24 | `061e6afab1ec188d4b3a201ad3a98c38a5632b06def719a48214febc983a27bd` |

The artifact counts are manifest entries and exclude the `manifest.json`
publication index itself.

Each two-dimensional vector case includes the frozen driver plots and portable
NPZ/mesh data plus common geometry, mesh, signed real/imaginary E and H,
intensity, cyclic phase, signed longitudinal Poynting, source-projection with
its probability-channel ledger, and convergence plots. Numerical 1B is
one-dimensional and retains its eight accepted driver artifacts instead of
being presented as a 2D field. Every case also contains canonical input,
result, validation, environment, solver-log, and SHA-256 manifest records; the
four records contain 32, 26, 26, and 43 acceptance decisions respectively.
The current source- and lock-aware accepted full-batch summary is
`assets/experiments/wsl_validation/_summaries/ab4438a507896d3a66e39be7f82dd2bb430f4de6024ba3eefc28dc4a1fd572be.json`.
It records all four current directories, `profile: production`, empty failure
lists, and overall `status: accepted`; its SHA-256 is the digest in its file
name.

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

## Superseded migration-era evidence

An earlier immutable evidence set exposed its internal adapter temporary
directory in two copied `*_results.json` command operands. A deterministic
postprocessor corrected only those transient operands and rebuilt those legacy
manifests without changing numerical data. Those directories remain preserved
as historical evidence, but their older identities and manual provenance
correction are superseded and do not satisfy the current cache.

The current four directories listed above were generated directly by the
production qualifier command. Their driver records already use the stable
operands `<adapter-staging>/materialized-parameters.json` and
`<adapter-staging>/driver-output`; no manual migration or post-publication
rewrite was used for the current accepted evidence.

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
