# Three-Dimensional Rectangular PEC Cavity Verification

## Scope and evidence status

This report records the Task 14 smoke verification of the locked three-
dimensional Maxwell backend. The result has `status: smoke-test` and
`research_experiment: false`; it is an analytically verifiable PEC-cavity
benchmark, not an accepted Notes 7 research result. It makes no claim for
ports, PML, radiation loss, driven devices, or scattering parameters.

Three review-hardening rounds supersede the first three bundles for current
provenance and path-safety claims. All immutable predecessors remain
preserved at fingerprints
`fbe01bd2e1397e49e6e5b996559ba52e432273c9c300358ea2ce3c72ba06800e`
and
`47f087cf37911be92db20ce11f2fc65edc227d0be3c4fe0575fe8fc56d1416e8`,
and
`f637e4b56dbfa60618dc17c9297412d9b8ad88bf330fb9319cf2fcf751806142`.
The current source-bound evidence is:

```text
assets/experiments/wsl_validation/_smoke/3d_pec_cavity_te101/
  a7d0836f4ddf7d1403c013c61dafa1078fd48e01cd54c443a673198f915c2099/
```

The fingerprint binds the fully materialized case, numerical/rendering
versions, lock SHA-256
`67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80`,
and generator-source SHA-256
`8b96b5cd736530235c245b26cfe04491d7e0d90244e895a94aa5dad81f0e7d77`.
`environment.json` also records the relative path and SHA-256 of each of the
16 mechanically discovered local generating source files and active versions
for Basix, UFL, petsc4py, and slepc4py in addition to PETSc/SLEPc/MPI. A
source-content change therefore changes both source identity and case
fingerprint. Stable double scans guard all serial/MPI work and publication,
and the MPI child emits the same identity. A verified cache hit is checked
before any solve or render; the current cache-hit command returned in 1.02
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
| coarse | 2.0 | 3,712 | 5,351 | 15.720800087 | 5.040982e-3 | 8.527849e-14 | 1.000000000000 | 0.9789469074 | 0.355231 |
| medium | 1.0 | 26,992 | 35,158 | 15.782822196 | 1.115644e-3 | 1.312377e-13 | 1.000000000000 | 0.9950463512 | 2.591497 |
| fine | 0.6 | 122,222 | 152,366 | 15.795045253 | 3.420551e-4 | 7.243123e-13 | 1.000000000000 | 0.9982811843 | 13.707853 |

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
`15,795,045,252.827269 Hz`, residual `9.6774273590e-13`, unit B-energy,
TE101 overlap `0.9982811843`, 122,222 cells, 152,366 DOFs, and 21,042
constrained DOFs. Its serial/MPI relative frequency difference is
`8.4529295206e-16`, below `1e-8`. Measured MPI wall time was 927.491373
seconds in the superseded round-one bundle and 819.993618 seconds in the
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

The current manifest binds 15 artifacts plus `manifest.json`. All four
immutable manifests independently rehash with no links or inventory mismatch.
The oldest preserved bundle predates source identity and `field_metadata.json`;
it remains valid historical smoke evidence but is superseded for those claims.

| artifact | bytes | SHA-256 |
| --- | ---: | --- |
| `convergence.png` | 64,546 | `590ec973c29b01668761e1b0df8a196348b0e7ccf86cd1007c22a6f1514fede7` |
| `electric_field.png` | 90,359 | `5f4989cf6561adb02850ecff7494cec4aa845b85f0a8405d1487b2c3e4837350` |
| `environment.json` | 4,175 | `3db6f9876abe1a44cdeccbd9e9a1432ab3d9339db0d9e0fcb641563de1b534a8` |
| `field_isosurface.png` | 72,164 | `ef2cab92ca66c1ab1ac22f6e4f87d6de8270eb3d0571106475b37d81022f13dd` |
| `field_metadata.json` | 1,744 | `c1997b920deeefe7de3c94d4ec332a10faeaa6406acfbb9d5196c4fa864aeb69` |
| `field_vectors.png` | 63,416 | `4667c8fba06dd16ad0dfd90aecb76ee458da81d43054583277ec721bb712fb8a` |
| `fields.h5` | 40,475,910 | `f0b40b96ea1a3724437908584d96ba9704f059e848e4d2e33bbd3898285179ab` |
| `fields.xdmf` | 1,119 | `d6a26dbfddad721bdd2204f5d893b15139dc97e3502157352e97f06d32465402` |
| `geometry.png` | 41,887 | `a55ecdf3888c57a60e3acebbbc4cf728e6d6125fc87b4b816ad655699290d757` |
| `input.json` | 1,840 | `432d253749e6caa8b8ca6a44b5385585c43aab8c15fcb9422ff2b5620ea997c5` |
| `mesh.png` | 505,444 | `a8b2cdae7f10ac0a1b7c121f377dcb0e3d9ac464b4ed7cbbd1de0522f565ccca` |
| `phase.png` | 40,721 | `fbc506414eaf6a2f3e670077e5081cf1f4a1866a3cd80c818bee6382729cba9a` |
| `result.json` | 27,411 | `c1bd63abb5407ae05c76c7d88228eda87bad8a563bf5222afdf1c38ba8d461ba` |
| `solver.log` | 578 | `323d575651f0b8a61a41a5d9d0faeb1de62a256552400dde6886364ed4f6e0e2` |
| `validation.json` | 2,266 | `11be4cb4894ebd58e284be470bac312f8407a9fd9470d9eced4ba819d124d2c4` |

## Verification evidence

The round-three final shared numerical/render/publication run collected and
passed 115 tests in 851.75 seconds. `/usr/bin/time -v` measured 15:19.52 wall,
21,191.96 user seconds, 258.00 system seconds, 2,918,516 KiB maximum RSS, and
zero swap. One upstream VTK/NumPy deprecation warning was recorded. The one
retained run created the new source-bound bundle; a subsequent invocation
proved the verified cache path without starting a solver.

Final bounded post-publication verification recorded:

```text
Task 11-13 regressions:             61 passed in 13.24s
artifact/provenance regressions:    37 passed in 0.24s
cheap Task 14 policy tests:         46 passed, 11 deselected in 6.85s
cheap visualization semantics:     11 passed, 10 deselected in 0.63s
real 2D-only visualization import:  1 passed in 0.40s
2D publication/qualification:       50 passed in 6.06s
```

The frozen Windows-source audit rehashed 349/349 entries with no change.
`compileall`, `git diff --check`, independent XDMF parsing, all four immutable
manifest audits, PNG inspection, and a 1.02-second pre-solve cache-hit proof
also passed. The first sandboxed visualization-only post-check exited 143 at
MPI initialization because UCX could not open its native socket; the identical
narrowly unsandboxed command produced the recorded 11/11 pass. Descriptor-
relative ancestor-swap tests cover probe output,
export commit, manifest hashing, and final publication; immutable directory
promotion uses `renameat2(RENAME_NOREPLACE)`. Round-three failure-injection
tests also cover final mount-validation fd cleanup, temp-file `fstat`, write,
file-fsync and directory-fsync failures, source-entry replacement immediately
before and after promotion, and same-content/inode-changing cache mutation on
both accepted and smoke returns. Rollback removes only entries whose inode and
device remain proven to be the operation's own.
