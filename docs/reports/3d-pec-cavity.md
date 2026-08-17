# Three-Dimensional Rectangular PEC Cavity Verification

## Scope and status

This report records the Task 14 smoke verification of the locked three-
dimensional Maxwell backend. The published result has `status: smoke-test`
and `research_experiment: false`. It is an analytically verifiable cavity
benchmark, not an accepted Notes 7 research result. It makes no claim for
ports, PML, radiation loss, driven finite devices, or scattering parameters.

The immutable result is:

```text
assets/experiments/wsl_validation/_smoke/3d_pec_cavity_te101/
  fbe01bd2e1397e49e6e5b996559ba52e432273c9c300358ea2ce3c72ba06800e/
```

The case fingerprint binds the fully materialized case, numerical and
rendering dependency versions, and SHA-256
`67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80`
of `environments/maxwell-3d-explicit.lock.txt`.

## Problem and discretization

The vacuum cavity dimensions are 30 mm by 19 mm by 10 mm, with perfect
electric conductor tangential-field conditions on all six faces. The target
is the non-degenerate TE101 mode. Its analytic frequency is

```text
f_mnp = c/2 sqrt((m/Lx)^2 + (n/Ly)^2 + (p/Lz)^2)
f_101 = 15,800,449,877.006119 Hz.
```

The nearest enumerated competing mode is TM120, separated by a relative
frequency gap of 0.0474874304. The discrete problem uses first-kind,
degree-one Nedelec elements and solves

```text
A_ij = integral curl(phi_j) dot conj(curl(phi_i)) dx
B_ij = integral      phi_j  dot conj(     phi_i ) dx
A_FF x = lambda B_FF x,
f = c sqrt(lambda)/(2 pi).
```

`F` contains only unconstrained global degrees of freedom. PEC trace degrees
of freedom are removed from both matrices before the generalized Hermitian
SLEPc solve. Krylov-Schur targets the analytic shift with shift-and-invert;
MUMPS factors the shifted operator. The requested eigenspace has eight modes,
the Krylov subspace dimension is 24, the EPS tolerance is `1e-11`, and the
iteration limit is 500. The selected field is normalized to unit distributed
mass (`B`) energy and phase-fixed at its deterministic largest global degree
of freedom. A newly assembled pair of operators supplies the reported
algebraic residual rather than SLEPc's estimate.

## Serial convergence

All three levels are real Gmsh/DOLFINx/SLEPc solves in the locked complex
environment.

| level | h (mm) | tetrahedra | N1curl DOFs | frequency (GHz) | relative error | independent residual | B-energy | TE101 mass overlap | wall time (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| coarse | 2.0 | 3,712 | 5,351 | 15.720800087 | 5.040982e-3 | 9.850685e-14 | 1.000000000000 | 0.9789469074 | 0.340641 |
| medium | 1.0 | 26,992 | 35,158 | 15.782822196 | 1.115644e-3 | 1.673892e-13 | 1.000000000000 | 0.9950463512 | 2.393840 |
| fine | 0.6 | 122,222 | 152,366 | 15.795045253 | 3.420551e-4 | 1.312436e-12 | 1.000000000000 | 0.9982811843 | 14.367018 |

The fine error is 0.03421%, below the strict 2% gate and about 14.7 times
lower than the coarse error. Its 152,366 actual global edge DOFs are below
the 250,000 cap. Its normalized Cartesian field-energy fractions are
`Ex=0.000928679`, `Ey=0.997925155`, and `Ez=0.001146167`, independently
supporting TE101 identity.

An instrumented standalone serial fine solve also completed in 19.42 seconds
with maximum RSS 2,812,708 KiB and no swap. Timing variation reflects the
shared host; numerical values remained within the stated equivalence gates.

## Two-rank equivalence

The backend rank-zero probe was executed as:

```text
.environments/maxwell-3d/bin/mpiexec -n 2 \
  .environments/maxwell-3d/bin/python \
  -m experiments.maxwell_solver.backends.dolfinx_3d \
  --case cases/3d_pec_cavity_te101.json \
  --mesh-level fine --json-output -
```

It returned one coherent record with MPI size 2 and gathered ranks `[0, 1]`.
Every rank agreed on the physical scalars and global counts. The two-rank
frequency was `15,795,045,252.827269 Hz`, with residual
`8.3783622880e-13`, unit B-energy, TE101 overlap `0.9982811843`, 122,222
cells, 152,366 global DOFs, and 21,042 constrained DOFs. Its relative
difference from the serial fine frequency was `8.4529295206e-16`, below the
strict `1e-8` gate. The measured two-rank wall time was 770.182119 seconds on
the recorded 24-thread host. No MPI, UCX, environment, or system setting was
changed.

## Discontinuous visualization and portable data

The exported field is not constructed from Nedelec coefficients as though
they were nodal vectors. The complex H(curl) field is first interpolated on
the same tetrahedral mesh into a vector discontinuous degree-one Lagrange
space. Portable output uses a documented cell-duplicated visualization mesh:
each of 122,222 tetrahedra owns four visualization vertices, giving 488,888
points. This representation prevents cross-cell averaging of discontinuous
values.

An independent `meshio` read of `fields.xdmf` and `fields.h5` verified the
tetrahedral topology, unique per-cell point inventory, finite coordinates,
and these finite point arrays:

| array | shape | meaning |
| --- | --- | --- |
| `E_real` | `(488888, 3)` | signed real vector components |
| `E_imag` | `(488888, 3)` | signed imaginary vector components |
| `E_magnitude` | `(488888,)` | vector magnitude |
| `E_phase` | `(488888, 3)` | component-wise cyclic phase in radians |

Field amplitude units are described as normalized B-energy amplitude, not
V/m. The PNG inventory contains the actual geometry and surface mesh,
orthogonal x/y/z signed field slices, cyclic phase slices, deterministic
downsampled arrows, a genuine field-magnitude isosurface, and convergence
information. Every PNG has a valid signature, is at least 640 by 480 pixels,
and is nonblank and distinct.

## Artifact provenance

The manifest contains 14 hash-bound artifacts plus `manifest.json` itself.

| artifact | bytes | SHA-256 |
| --- | ---: | --- |
| `convergence.png` | 64,482 | `77bfc5af1cba9d3f1aae8e15611ce031ecc109d71ad693666a2ff12f16c37304` |
| `electric_field.png` | 148,226 | `1cc814b29ad5344aa6ec3df87b1079a050caa3d3d3eb43a0ee2ac43ff9c240e8` |
| `environment.json` | 601 | `d9302b48d2071acda269426e2a4cc8e579d427f596f6ccdf8b58f77cd1292fb5` |
| `field_isosurface.png` | 243,883 | `b6a2fe25f391709b23440de5ccef93e450d546ade9f1d632786c34eb9e883e83` |
| `field_vectors.png` | 52,269 | `81c7312ba37fb3dd232486e991da2a8c075fceddc6331b35966edb636f567204` |
| `fields.h5` | 40,579,309 | `1640109702c402fc9590d1644b0d8631d775333247da23786ec5573119d10e86` |
| `fields.xdmf` | 1,119 | `d6a26dbfddad721bdd2204f5d893b15139dc97e3502157352e97f06d32465402` |
| `geometry.png` | 41,887 | `a55ecdf3888c57a60e3acebbbc4cf728e6d6125fc87b4b816ad655699290d757` |
| `input.json` | 1,840 | `432d253749e6caa8b8ca6a44b5385585c43aab8c15fcb9422ff2b5620ea997c5` |
| `mesh.png` | 505,444 | `a8b2cdae7f10ac0a1b7c121f377dcb0e3d9ac464b4ed7cbbd1de0522f565ccca` |
| `phase.png` | 67,111 | `45f83085d1067c0cbdebe3cf2262011751c7d42bde261bb1b67a7b6b9419e2c4` |
| `result.json` | 19,834 | `edef6eeb0ac3036435dd97c25e40fbbd7c2cc270df9efc6acf0dc3e646b20b4d` |
| `solver.log` | 578 | `75fd60fe590a530324fe405371310ba39e9c81fd159ceae4a95ab7df8e9c5a00` |
| `validation.json` | 2,260 | `bb56f2a06b58ee48c848c1dc01d136e7679af6e6a0a5c927598a153d9152f7b4` |

No committed record contains a transient `/tmp` or `/home/guoba` path. A
repeat qualification verifies and reuses byte-identical evidence; it never
overwrites an existing fingerprint directory. Failed gate records cannot be
published into the smoke cache.

## Verification commands

```text
.environments/maxwell-3d/bin/python -m pytest \
  tests/maxwell_solver/test_cavity_acceptance.py \
  tests/maxwell_solver/test_visualization_3d.py -v
# 27 passed in 796.31s

.environments/maxwell-3d/bin/python -m pytest \
  tests/maxwell_solver/test_environment_3d.py \
  tests/maxwell_solver/test_cavity_reference.py \
  tests/maxwell_solver/test_cavity_mesh.py \
  tests/maxwell_solver/test_dolfinx_3d.py -q
# 61 passed in 13.81s
```

The frozen imported-source audit rehashed 349 of 349 manifest entries with
zero missing or changed files.
