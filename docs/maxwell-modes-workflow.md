# Maxwell cross-section modes workflow

`notes7-modes` is a separate, versioned cross-section eigenmode workflow. It
uses the existing Notes7 FEMWELL 0.1.12 environment and shared mesh/mode
capability without changing `bin/notes7-maxwell`, the frozen accepted drivers,
or any `maxwell_device` file.

## Commands

Run from the repository root after creating `.environments/maxwell-2d` with the
existing Maxwell bootstrap:

```sh
bin/notes7-modes capabilities
bin/notes7-modes check cases/modes/1c_rectangular.json
bin/notes7-modes solve cases/modes/1c_rectangular.json --output assets/experiments/modes
bin/notes7-modes converge cases/modes/1c_rectangular.json --output assets/experiments/modes-convergence
```

`check` parses the schema, builds the exact polygons, checks region validity and
overlap, and reports the material regions without importing or launching the
eigensolver. Unsupported kinds therefore fail at input validation. `solve`
builds a named-material mesh, computes full-vector modes, samples the fields,
and publishes one content-addressed run. `converge` repeats the case at the
declared mesh sizes and accepts only when the last two principal effective
indices differ by no more than `max_effective_index_drift`.

## Case contract

All lengths use explicit `{ "value": ..., "unit": "um" }` quantities. The
top-level schema is version 1 and contains `case_id`, `geometry`, `materials`,
`wavelength`, `solver`, `outputs`, and an optional `reference`. Material models
are currently isotropic, scalar, real refractive indices. The cladding index is
global; `multi_region` assigns an index to each named region.

The supported geometry kinds are:

- `rectangular`: `width`, `height`.
- `circular`: `radius`.
- `elliptical`: `radius_x`, `radius_y`.
- `polygonal`: at least three `[x, y]` vertices and `vertex_unit: "um"`.
- `slot`: two rails described by `rail_width`, `height`, and `gap`.
- `ridge`: the union of a base and a centered upper ridge.
- `multi_region`: named, non-overlapping primitive rectangular, circular,
  elliptical, or polygonal regions, each with a refractive index and optional
  `[x, y]` offset in micrometres.

The machine-readable source of truth is `bin/notes7-modes capabilities`.
Circular and elliptical boundaries are polygonalized. Open boundaries are
approximated by the finite Dirichlet cladding box inherited from the Notes7
FEMWELL formulation. Anisotropy, dispersive material functions, PMLs, and
overlapping material regions are not supported and must not be inferred from
screening results.

## Results and terminology

Each mode reports effective index, propagation constant in inverse
micrometres, confinement factor, effective area in square micrometres,
transverse TE polarization fraction, power normalization error, and algebraic
eigenpair residual. `fields.npz` stores complex `Ex`, `Ey`, `Ez`, `Hx`, `Hy`,
and `Hz` grids for each mode, with `x_um` and `y_um` axes.

The original Notes7 terminology is preserved explicitly:

- `e_m` maps to the complex electric modal field `E_m(x, y)` and to the
  corresponding `mode_<m>_E*` arrays.
- `h_m` maps to the complex magnetic modal field `H_m(x, y)` and to the
  corresponding `mode_<m>_H*` arrays.
- `Psi` is not produced. A `Psi` artifact requires a separate, documented,
  source-weighted and normalized reconstruction from selected modes and
  complex occupation coefficients.

The six sampled eigenmode components are modal profiles, not a driven Meep
field and not a reconstructed `Psi`.

## Artifact contract

The run directory name is the SHA-256 fingerprint of the fully defaulted input.
It contains:

- `input.json`: exact materialized input, including defaults and terminology.
- `environment.json`: Python, platform, backend, and dependency versions.
- `mesh.msh`: named-material mesh used by the eigensolver.
- `fields.npz`: complex sampled fields.
- `result.json`: metrics, mesh summary, reference decision, and status.
- `solver.log`: compact execution facts.
- `manifest.json`: byte length and SHA-256 hash of every other artifact.

An existing fingerprint is never overwritten. Failed validation produces a
structured error on stderr and no run directory.

## Notes7 1C reproduction

`cases/modes/1c_rectangular.json` reproduces the original 1C geometry,
materials, wavelength, finite domain, and FEMWELL formulation. Its frozen
accepted reference is `n_eff = 1.5129597347474169`; the case tolerance is
`0.003`. The new workflow calculates the value independently through the
shared generic mesh and mode APIs. This tolerance covers its independently
generated mesh while remaining much smaller than the core/cladding index
contrast. Run convergence before treating the value as more than a screening
reproduction.
