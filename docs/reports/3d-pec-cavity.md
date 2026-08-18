# Three-Dimensional Rectangular PEC Cavity Verification

## Scope and evidence status

This report records the Task 14 smoke verification of the locked three-
dimensional Maxwell backend. The result has `status: smoke-test` and
`research_experiment: false`; it is an analytically verifiable PEC-cavity
benchmark, not an accepted Notes 7 research result. It makes no claim for
ports, PML, radiation loss, driven devices, or scattering parameters.

Seven immutable qualification directories are preserved. The six superseded
predecessors remain available as historical evidence at fingerprints:

- `47f087cf37911be92db20ce11f2fc65edc227d0be3c4fe0575fe8fc56d1416e8`
- `944725c2e7c277577c34a0d61607a14491f9d2b00d54144101b721eaaf6f8e0e`
- `a081a798dd2e193d5e09915402c2ed9976e224df5b5c288049847d015f313bed`
- `a7d0836f4ddf7d1403c013c61dafa1078fd48e01cd54c443a673198f915c2099`
- `f637e4b56dbfa60618dc17c9297412d9b8ad88bf330fb9319cf2fcf751806142`
- `fbe01bd2e1397e49e6e5b996559ba52e432273c9c300358ea2ce3c72ba06800e`

The current source-bound evidence is:

```text
assets/experiments/wsl_validation/_smoke/3d_pec_cavity_te101/
  5b0f344588b07f77f3d28cc37394cde18157559b7df71f513cae54dfcb885bd9/
```

The fingerprint binds the fully materialized case, numerical/rendering
versions, lock SHA-256
`67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80`,
and generator-source SHA-256
`bb2387881fe5212da47dc5b471b60465e87ec7ffe728cc21cab92c43b65a9f81`.
Both `result.json` and `environment.json` record the relative path and SHA-256
of each of the 16 mechanically discovered local generating source files.
`environment.json` also records active Basix, UFL, petsc4py, and slepc4py
versions in addition to PETSc/SLEPc/MPI. The manifest hashes both identity-
carrying records, so the source identity is transitively manifest-bound even
though it is not duplicated at manifest top level. A source-content change
therefore changes both source identity and case fingerprint. Stable double
scans guard all serial/MPI work and publication, and the MPI child emits the
same identity. A verified cache hit is checked before any solve or render.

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
| coarse | 2.0 | 3,712 | 5,351 | 15.720800087 | 5.040982e-3 | 6.706193e-14 | 1.000000000000 | 0.9789469074 | 0.358220 |
| medium | 1.0 | 26,992 | 35,158 | 15.782822196 | 1.115644e-3 | 1.836657e-13 | 1.000000000000 | 0.9950463512 | 2.353788 |
| fine | 0.6 | 122,222 | 152,366 | 15.795045253 | 3.420551e-4 | 5.219568e-13 | 1.000000000000 | 0.9982811843 | 15.567425 |

The validation record gives an exact fine relative error of
`0.00034205508203463876`, independent residual
`5.219568055732546e-13`, B-energy `0.9999999999999996`, and TE101 overlap
`0.998281184338631`. The error is 0.03421%, below the strict 2% gate and lower
than the coarse error. Its 152,366 DOFs are below the 250,000 cap. Fine
Cartesian energy fractions are `Ex=0.000928679`, `Ey=0.997925155`, and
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
`15,795,045,252.827269 Hz`, residual `6.0205204946e-13`, unit B-energy,
TE101 overlap `0.9982811843`, 122,222 cells, 152,366 DOFs, and 21,042
constrained DOFs. Its serial/MPI relative frequency difference is
`8.452929520602444e-16`, below `1e-8`. Measured MPI wall time in the current
bundle was 823.128486578 seconds.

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

The current manifest binds 15 artifacts; the bundle also contains the
`manifest.json` publication index itself. All seven immutable manifests
independently rehash with no links or inventory mismatch. The oldest preserved
bundle predates source identity and `field_metadata.json`; it remains valid
historical smoke evidence but is superseded for those claims.

| artifact | bytes | SHA-256 |
| --- | ---: | --- |
| `convergence.png` | 64,432 | `dd44d696a0383fb736c7fce9a881e88c839c6faef075de2e4a610b103185d113` |
| `electric_field.png` | 90,359 | `5f4989cf6561adb02850ecff7494cec4aa845b85f0a8405d1487b2c3e4837350` |
| `environment.json` | 4,175 | `6454178dbe039829fc7df64c8147ab388315457a50abf7d32db9c4828638438c` |
| `field_isosurface.png` | 72,164 | `ef2cab92ca66c1ab1ac22f6e4f87d6de8270eb3d0571106475b37d81022f13dd` |
| `field_metadata.json` | 1,742 | `9d0ccbac0d337434b499a43969b750a3c518191d3214526d4c5effba6163fd4c` |
| `field_vectors.png` | 63,416 | `4667c8fba06dd16ad0dfd90aecb76ee458da81d43054583277ec721bb712fb8a` |
| `fields.h5` | 40,489,438 | `2860d992f49974636928328f404fc4aa7861d80fbf64c342d28ef7d805f94368` |
| `fields.xdmf` | 1,119 | `d6a26dbfddad721bdd2204f5d893b15139dc97e3502157352e97f06d32465402` |
| `geometry.png` | 41,887 | `a55ecdf3888c57a60e3acebbbc4cf728e6d6125fc87b4b816ad655699290d757` |
| `input.json` | 1,840 | `432d253749e6caa8b8ca6a44b5385585c43aab8c15fcb9422ff2b5620ea997c5` |
| `mesh.png` | 505,444 | `a8b2cdae7f10ac0a1b7c121f377dcb0e3d9ac464b4ed7cbbd1de0522f565ccca` |
| `phase.png` | 40,721 | `fbc506414eaf6a2f3e670077e5081cf1f4a1866a3cd80c818bee6382729cba9a` |
| `result.json` | 27,430 | `75cc0f83cc8ec1697811795285a9aebefb37d2bd9d9413a8a7541576969f7add` |
| `solver.log` | 578 | `c0fca0e818939d2c628ccff60626fc37b5171bf5a6f257bd7688f4739ab136d0` |
| `validation.json` | 2,266 | `84894e1a153a21a0bee99f21bddc60f3409967730a4680081cbf1808ccf73869` |
| `manifest.json` (publication index) | 5,811 | `6116ce1d7106f4be1af47ec5e8ba9e160ab22dcce76247d12a00acbddc7b3067` |

## Verification evidence

The current result and validation records agree on fingerprint
`5b0f344588b07f77f3d28cc37394cde18157559b7df71f513cae54dfcb885bd9`,
`status: smoke-test`, and every numerical gate above. The current
`solver.log` records serial level timings of 0.358219598, 2.353788089, and
15.567424970 seconds and a two-rank fine timing of 823.128486578 seconds. Its
15 artifact entries rehash exactly, and `manifest.json` itself is 5,811 bytes
with SHA-256
`6116ce1d7106f4be1af47ec5e8ba9e160ab22dcce76247d12a00acbddc7b3067`.
All seven preserved directories have independently valid manifests and no
link or inventory mismatch.

The frozen Windows-source audit rehashed 349/349 entries with no change. The
current 16-file 3D generator closure also rehashes to
`bb2387881fe5212da47dc5b471b60465e87ec7ffe728cc21cab92c43b65a9f81`.
Independent XDMF parsing and PNG inspection cover the field and rendering
claims above. Regression tests cover descriptor-relative ancestor swaps in
probe output, export commit, manifest hashing, cache verification, and final
publication; immutable directory promotion uses
`renameat2(RENAME_NOREPLACE)`. Failure-injection coverage includes
mount-validation descriptor cleanup, temporary-file `fstat`, write and fsync
failures, source replacement around promotion, stable directory inventories,
in-place mutations around quarantine, and rollback ownership checks.
