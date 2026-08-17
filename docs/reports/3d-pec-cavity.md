# Three-Dimensional Rectangular PEC Cavity Verification

## Scope and evidence status

This report records the Task 14 smoke verification of the locked three-
dimensional Maxwell backend. The result has `status: smoke-test` and
`research_experiment: false`; it is an analytically verifiable PEC-cavity
benchmark, not an accepted Notes 7 research result. It makes no claim for
ports, PML, radiation loss, driven devices, or scattering parameters.

Review hardening supersedes the first bundle for provenance and visualization
claims. The first immutable bundle remains preserved at fingerprint
`fbe01bd2e1397e49e6e5b996559ba52e432273c9c300358ea2ce3c72ba06800e`.
The current source-bound evidence is:

```text
assets/experiments/wsl_validation/_smoke/3d_pec_cavity_te101/
  47f087cf37911be92db20ce11f2fc65edc227d0be3c4fe0575fe8fc56d1416e8/
```

The fingerprint binds the fully materialized case, numerical/rendering
versions, lock SHA-256
`67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80`,
and generator-source SHA-256
`6805bfc2c9826c4a9541fc9c0b9d9c1160a9cd2c19c5f533c5e81fd33c4ccc8b`.
`environment.json` also records the relative path and SHA-256 of each of the
ten generating source files. A source-content change therefore changes both
source identity and case fingerprint. A verified cache hit is checked before
any solve or render; the current cache-hit command returned in 0.99 seconds.

## Problem, discretization, and serial convergence

The vacuum cavity is 30 mm by 19 mm by 10 mm, with PEC tangential-field
conditions on all six faces. The non-degenerate TE101 analytic frequency is

```text
f_101 = c/2 sqrt((1/Lx)^2 + (1/Lz)^2)
      = 15,800,449,877.006119 Hz.
```

The discrete problem uses first-kind degree-one Nedelec elements. PEC trace
DOFs are removed before the generalized Hermitian SLEPc solve. Krylov-Schur
with shift-and-invert targets the analytic eigenvalue and MUMPS factors the
shifted operator. The selected field is normalized to unit distributed mass
energy and phase-fixed at its deterministic largest global DOF. Freshly
assembled operators supply the independent residual.

| level | h (mm) | tetrahedra | N1curl DOFs | frequency (GHz) | relative error | residual | B-energy | TE101 overlap | wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| coarse | 2.0 | 3,712 | 5,351 | 15.720800087 | 5.040982e-3 | 9.454949e-14 | 1.000000000000 | 0.9789469074 | 0.354469 |
| medium | 1.0 | 26,992 | 35,158 | 15.782822196 | 1.115644e-3 | 1.677757e-13 | 1.000000000000 | 0.9950463512 | 2.684629 |
| fine | 0.6 | 122,222 | 152,366 | 15.795045253 | 3.420551e-4 | 7.668658e-13 | 1.000000000000 | 0.9982811843 | 12.858085 |

The fine error is 0.03421%, below the strict 2% gate and lower than the
coarse error. Its 152,366 DOFs are below the 250,000 cap. Fine Cartesian
energy fractions are `Ex=0.000928679`, `Ey=0.997925155`, and
`Ez=0.001146167`, independently supporting TE101 identity.

## Two-rank equivalence and bounded orchestration

The real two-rank fine probe used the portable command:

```text
.environments/maxwell-3d/bin/mpiexec -n 2 \
  .environments/maxwell-3d/bin/python \
  -m experiments.maxwell_solver.backends.dolfinx_3d \
  --case cases/3d_pec_cavity_te101.json \
  --mesh-level fine --json-output -
```

The record reports size 2, ranks `[0, 1]`, rank consistency true, frequency
`15,795,045,252.827269 Hz`, residual `7.2882861751e-13`, unit B-energy,
TE101 overlap `0.9982811843`, 122,222 cells, 152,366 DOFs, and 21,042
constrained DOFs. Its serial/MPI relative frequency difference is
`8.4529295206e-16`, below `1e-8`. Measured MPI wall time was 927.491373
seconds.

Qualification and convergence require singleton `MPI.COMM_WORLD`; only the
backend probe runs under two ranks. The subprocess uses
`Popen(start_new_session=True)` with a 1,200-second timeout, TERM, a bounded
10-second grace, and KILL of the exact owned process group if needed. Unsafe
Python overrides are stripped, `PYTHONNOUSERSITE=1` is pinned, and
`PYTHONPATH` is the project Notes 7 root while system/MPI state is retained.
A real sleeping `mpiexec -n 2` timeout test confirmed that both rank PIDs were
gone after cleanup. No MPI, UCX, thread, or system setting was changed.

## Portable field and plotting-only continuity

Nedelec coefficients are never interpreted as nodal vectors. The complex
H(curl) field is interpolated into vector DG1. XDMF/HDF5 preserves the fully
cell-duplicated topology: 122,222 positive-orientation tetrahedra, 488,888
points, and 488,888 unique topology indices. Independent meshio parsing
verified bounds, orientation, finiteness, and exact derived-array relations:

| array | shape | physical meaning | units |
| --- | --- | --- | --- |
| `E_real` | `(488888, 3)` | real Cartesian components | normalized B-energy amplitude |
| `E_imag` | `(488888, 3)` | imaginary Cartesian components | normalized B-energy amplitude |
| `E_magnitude` | `(488888,)` | complex-vector Euclidean magnitude | normalized B-energy amplitude |
| `E_phase` | `(488888, 3)` | component-wise complex phase | rad |

The XDMF/HDF5 container units are `mixed`; `field_metadata.json` records
per-array meaning and units and is manifest-bound.

For plotting only, coordinates are assigned deterministic 1e-15 m keys and
DG values sharing a key are arithmetically averaged. This collapses 488,888
portable points to 23,279 plotting points without changing the portable
data. The plotting volume has one connected component and an absolute TE101
coordinate correlation of `0.9997735088`. The magnitude contour has 15,613
raw cells in two components; its 15,612-cell dominant component fraction is
`0.9999359508`, and only that coherent component is rendered. Phase below 5%
component amplitude is masked. Arrow directions are normalized and their
lengths encode relative amplitude after the same noise mask.

Manual inspection confirmed readable signed center slices, physically nearly
uniform phase for the phase-fixed lossless mode, amplitude-scaled vectors, a
coherent TE101 magnitude surface, actual cavity mesh/geometry, and the
three-level convergence plot.

## Current artifact inventory

The current manifest binds 15 artifacts plus `manifest.json`. Both current
and superseded manifests independently rehash with no links or inventory
mismatch.

| artifact | bytes | SHA-256 |
| --- | ---: | --- |
| `convergence.png` | 64,545 | `27b624495aba8aaa2c68b95c8ac18678091ad920e17e0c3cbc1d1b64b9b232cb` |
| `electric_field.png` | 90,359 | `5f4989cf6561adb02850ecff7494cec4aa845b85f0a8405d1487b2c3e4837350` |
| `environment.json` | 2,832 | `66d2bd1a0a68e9eec3fb15b2c0de584b6dd68ffba6485ecc88c7edaac5c1392c` |
| `field_isosurface.png` | 72,164 | `ef2cab92ca66c1ab1ac22f6e4f87d6de8270eb3d0571106475b37d81022f13dd` |
| `field_metadata.json` | 1,746 | `0cce1e5fb703c76a3add35c753c676bb77a799dd3e085ced21cccac090ef302a` |
| `field_vectors.png` | 63,416 | `4667c8fba06dd16ad0dfd90aecb76ee458da81d43054583277ec721bb712fb8a` |
| `fields.h5` | 40,429,396 | `98ca3e990edaa74f83fbd82f0b655e10c9265a74fcad67e5c216a4ae138f1c34` |
| `fields.xdmf` | 1,119 | `d6a26dbfddad721bdd2204f5d893b15139dc97e3502157352e97f06d32465402` |
| `geometry.png` | 41,887 | `a55ecdf3888c57a60e3acebbbc4cf728e6d6125fc87b4b816ad655699290d757` |
| `input.json` | 1,840 | `432d253749e6caa8b8ca6a44b5385585c43aab8c15fcb9422ff2b5620ea997c5` |
| `mesh.png` | 505,444 | `a8b2cdae7f10ac0a1b7c121f377dcb0e3d9ac464b4ed7cbbd1de0522f565ccca` |
| `phase.png` | 40,721 | `fbc506414eaf6a2f3e670077e5081cf1f4a1866a3cd80c818bee6382729cba9a` |
| `result.json` | 22,572 | `bd93131ccb2fc6bb6e0e7f9f6e8db395d5e2fdc1183a1df8a548654f89f80cb1` |
| `solver.log` | 578 | `201b0414e6a21c9ab948f9749a8cbea63b9f907cc4b0bc0d145e5451b3ac8c35` |
| `validation.json` | 2,258 | `209b5d7ca048f247388f6f61091c0d62aeac6b0ed1d625cee323d526c366c329` |

## Verification evidence

The one final shared numerical/render/publication run collected 60 tests.
It completed all real numerical and publication work with 59 passes; the
remaining failure was an obsolete error-message regex after the validator
became stricter (`contains a link`). The corrected path test was then run
alone without numerical fixtures and passed. The full run took 15:51 in
pytest (16:59 including `/usr/bin/time -v`), maximum RSS was 2,914,788 KiB,
and swap was zero. One upstream VTK/NumPy deprecation warning was recorded.

Pre-run verification also recorded:

```text
Task 11-13 regressions:             61 passed in 12.27s
artifact/provenance regressions:    17 passed in 0.03s
cheap Task 14 policy tests:         30 passed in 4.62s
cheap visualization semantics:     10 passed in 0.75s
real 2D-only visualization import:  no Basix or DOLFINx imported
real mpiexec timeout cleanup:        1 passed in 3.67s
```

The frozen Windows-source audit rehashed 349/349 entries with no change.
`compileall`, `git diff --check`, independent XDMF parsing, both immutable
manifest audits, PNG inspection, and a 0.99-second pre-solve cache-hit proof
also passed.
