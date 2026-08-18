# Three-Dimensional Rectangular PEC Cavity Verification

## Scope and evidence status

This report records the Task 14 smoke verification of the locked three-
dimensional Maxwell backend. The result has `status: smoke-test` and
`research_experiment: false`; it is an analytically verifiable PEC-cavity
benchmark, not an accepted Notes 7 research result. It makes no claim for
ports, PML, radiation loss, driven devices, or scattering parameters.

Four review-hardening rounds supersede the first four bundles for current
provenance and path-safety claims. All immutable predecessors remain
preserved at fingerprints
`fbe01bd2e1397e49e6e5b996559ba52e432273c9c300358ea2ce3c72ba06800e`
and
`47f087cf37911be92db20ce11f2fc65edc227d0be3c4fe0575fe8fc56d1416e8`,
and
`f637e4b56dbfa60618dc17c9297412d9b8ad88bf330fb9319cf2fcf751806142`,
and
`a7d0836f4ddf7d1403c013c61dafa1078fd48e01cd54c443a673198f915c2099`.
The current source-bound evidence is:

```text
assets/experiments/wsl_validation/_smoke/3d_pec_cavity_te101/
  944725c2e7c277577c34a0d61607a14491f9d2b00d54144101b721eaaf6f8e0e/
```

The fingerprint binds the fully materialized case, numerical/rendering
versions, lock SHA-256
`67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80`,
and generator-source SHA-256
`dec65105ca72d6d18b65287eececaad62353b49b3e71c60920dc7dd50eff527f`.
`environment.json` also records the relative path and SHA-256 of each of the
16 mechanically discovered local generating source files and active versions
for Basix, UFL, petsc4py, and slepc4py in addition to PETSc/SLEPc/MPI. A
source-content change therefore changes both source identity and case
fingerprint. Stable double scans guard all serial/MPI work and publication,
and the MPI child emits the same identity. A verified cache hit is checked
before any solve or render; the current cache-hit command returned in 0.86
seconds.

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
| coarse | 2.0 | 3,712 | 5,351 | 15.720800087 | 5.040982e-3 | 1.137718e-13 | 1.000000000000 | 0.9789469074 | 0.574634 |
| medium | 1.0 | 26,992 | 35,158 | 15.782822196 | 1.115644e-3 | 1.609150e-13 | 1.000000000000 | 0.9950463512 | 2.515399 |
| fine | 0.6 | 122,222 | 152,366 | 15.795045253 | 3.420551e-4 | 6.407501e-13 | 1.000000000000 | 0.9982811843 | 14.083774 |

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
`15,795,045,252.827269 Hz`, residual `7.7895668379e-13`, unit B-energy,
TE101 overlap `0.9982811843`, 122,222 cells, 152,366 DOFs, and 21,042
constrained DOFs. Its serial/MPI relative frequency difference is
`8.4529295206e-16`, below `1e-8`. Measured MPI wall time was 927.491373
seconds in the superseded round-one bundle and 819.846475 seconds in the
current bundle.

Qualification and convergence require singleton `MPI.COMM_WORLD`; only the
backend probe runs under two ranks. The subprocess uses
`Popen(start_new_session=True)` with a 1,200-second timeout, TERM, a bounded
10-second grace, and KILL of the exact owned process group if needed. Unsafe
Python overrides are stripped, `PYTHONNOUSERSITE=1` is pinned, and
`PYTHONPATH` is the project Notes 7 root while system/MPI state is retained.
A real sleeping `mpiexec -n 2` timeout test confirmed that both rank PIDs were
gone after cleanup. No MPI, UCX, thread, or system setting was changed.
KeyboardInterrupt and a TERM-resistant descendant with closed output pipes
also leave no owned process or zombie. The candidate PID-as-PGID is retained
when an already-confirmed session leader exits before `getpgid`, so its live
descendants are still cleaned without broad or unowned signalling.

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

The current manifest binds 15 artifacts plus `manifest.json`. All five
immutable manifests independently rehash with no links or inventory mismatch.
The oldest preserved bundle predates source identity and `field_metadata.json`;
it remains valid historical smoke evidence but is superseded for those claims.

| artifact | bytes | SHA-256 |
| --- | ---: | --- |
| `convergence.png` | 64,085 | `f2e6178267335c7a94be3d35fcf9394252e98b0f3cac77d0501a4c1c1da3583e` |
| `electric_field.png` | 90,359 | `5f4989cf6561adb02850ecff7494cec4aa845b85f0a8405d1487b2c3e4837350` |
| `environment.json` | 4,175 | `22b55cbee2c27b836c6fff51c861f65ed830c7331c54d6a3eb324bc3d389fb83` |
| `field_isosurface.png` | 72,164 | `ef2cab92ca66c1ab1ac22f6e4f87d6de8270eb3d0571106475b37d81022f13dd` |
| `field_metadata.json` | 1,744 | `db40239767adbcdb8318602d6a4d8a4a3025ff103d57d94a8766b0d9517981d3` |
| `field_vectors.png` | 63,416 | `4667c8fba06dd16ad0dfd90aecb76ee458da81d43054583277ec721bb712fb8a` |
| `fields.h5` | 40,443,415 | `ddfdc0f45d2176c27b6212d5f2b62002c797b0f85e36036bb41b22bb5d0bed15` |
| `fields.xdmf` | 1,119 | `d6a26dbfddad721bdd2204f5d893b15139dc97e3502157352e97f06d32465402` |
| `geometry.png` | 41,887 | `a55ecdf3888c57a60e3acebbbc4cf728e6d6125fc87b4b816ad655699290d757` |
| `input.json` | 1,840 | `432d253749e6caa8b8ca6a44b5385585c43aab8c15fcb9422ff2b5620ea997c5` |
| `mesh.png` | 505,444 | `a8b2cdae7f10ac0a1b7c121f377dcb0e3d9ac464b4ed7cbbd1de0522f565ccca` |
| `phase.png` | 40,721 | `fbc506414eaf6a2f3e670077e5081cf1f4a1866a3cd80c818bee6382729cba9a` |
| `result.json` | 27,379 | `bdcb442ad69a90869fd64db2cedd08ca3fb5416ba7d0c8c85b0f38b26ab50ea9` |
| `solver.log` | 578 | `824d153be22479995155acb93f62bce88011a6d8939b6fded6c985bcaefa0e79` |
| `validation.json` | 2,268 | `c0b7f183b639631df7c364737678deb933fb6a78fc20c65d2b534cffeede077b` |

## Verification evidence

The round-four final shared numerical/render/publication run collected and
passed 168 tests and created the new source-bound bundle. Its final terminal
summary was not recoverable after the retained execution handle was lost, so
this report does not invent `/usr/bin/time` totals. Direct process telemetry
showed approximately 14 minutes 27 seconds wall time and peak observed MPI
rank RSS values of 2,038,208 and 1,549,876 KiB; the exact owned process tree
was absent afterward. A subsequent invocation proved the verified cache path
without starting a solver: 0.86 seconds wall, 265,384 KiB maximum RSS, zero
swap, and exit zero.

Final bounded post-publication verification recorded:

```text
Task 11-13 regressions:             61 passed in 13.64s
artifact/provenance regressions:    89 passed in 0.34s
cheap Task 14 policy tests:         47 passed, 11 deselected in 6.56s
cheap visualization semantics:     11 passed, 10 deselected in 0.64s
real 2D-only visualization import:   1 passed in 0.34s
2D publication/qualification:      102 passed in 6.46s
```

The frozen Windows-source audit rehashed 349/349 entries with no change.
`compileall`, `git diff --check`, independent XDMF parsing, all five immutable
manifest audits, PNG inspection, and a 0.86-second pre-solve cache-hit proof
also passed. Descriptor-
relative ancestor-swap tests cover probe output,
export commit, manifest hashing, and final publication; immutable directory
promotion uses `renameat2(RENAME_NOREPLACE)`. Round-three failure-injection
tests also cover final mount-validation fd cleanup, temp-file `fstat`, write,
file-fsync and directory-fsync failures, source-entry replacement immediately
before and after promotion, and same-content/inode-changing cache mutation on
both accepted and smoke returns. Round-four tests additionally cover complete
stable directory inventories, in-place write/chmod mutations before and after
quarantine, restoration on every missing/raised inspection, and fd-stable
child/temporary acquisition failure. Rollback removes only entries whose full
immutable stat snapshot remains proven to be the operation's own.
