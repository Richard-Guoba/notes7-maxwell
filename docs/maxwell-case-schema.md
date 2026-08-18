# Maxwell case schema

The command-line interface accepts strict UTF-8 JSON with `schema_version: 1`.
Validation completes before backend selection, meshing, or solving.

Every case has these top-level fields:

- `case_id`: lowercase letters, digits, underscores, and hyphens.
- `analysis_type`: `analytic_mode`, `waveguide_mode_2d`,
  `coupled_waveguide_mode_2d`, or `cavity_eigenmode_3d`.
- `geometry`, `materials`, `wavelength`, `boundary_conditions`,
  `source`, `solver`, `outputs`, and `acceptance`: JSON objects.
- `boundary_conditions` must be explicit and non-empty.

A dimensional scalar is written as:

~~~json
{"value": 1.55, "unit": "um"}
~~~

The numeric conversion vocabulary is `m`, `mm`, `um`, `nm`, `Hz`, `GHz`,
`THz`, `s`, `rad`, and dimensionless `1`. Backend contracts also use the
field-specific unit tags `deg`, `label`, and `experiment-id`. For example,
triangular orientation is declared in `deg`, a polarization may use
`{"value": "TE", "unit": "label"}`, and coupled-guide provenance uses
`{"value": "1C", "unit": "experiment-id"}`. These tags are exact schema
semantics, not freely interchangeable SI units; use the unit required by the
selected checked-in template.

A complex scalar is always explicit:

~~~json
{"real": 1.0, "imag": -0.25}
~~~

A tensor uses JSON arrays in row-major order. If it is dimensional, wrap the
array in a `value` and `unit` object. Complex tensor entries use the
real/imaginary representation above.

Before backend-specific validation, the solver materializes these two
defaults into the input record. This snippet is not a complete solver object:

~~~json
{
  "solver": {
    "backend": "auto",
    "profile": "production"
  }
}
~~~

Solver objects are backend-specific and strict; arbitrary user-supplied keys
are rejected instead of being retained. After `backend` and `profile` defaults
are materialized, every supported checked case requires a positive-integer
`target_modes`. The circular analytic case permits only those shared keys. The
slab analytic case additionally requires `root_tolerance`,
`domain_half_width`, and `grid_spacing`. FEMWELL cases require the appropriate
`accepted_parameter_sha256`, with
`accepted_guide_parameter_sha256` also required for the coupled pair. The 3D
cavity requires its exact `target_mode`, `element_family`, `element_order`,
and three-level `mesh_levels` object. Unknown keys in any backend-owned
geometry, material, wavelength, boundary, source, solver, or output object are
also rejected; start from the matching checked-in case.

Acceptance declarations name a metric, comparison, and finite limit:

~~~json
{
  "acceptance": {
    "power_error": {"operator": "lt", "limit": 1e-6},
    "tracked_overlap": {"operator": "ge", "limit": 0.80}
  }
}
~~~

Supported operators are `lt`, `le`, `gt`, `ge`, and `eq`. JSON
`NaN`, `Infinity`, missing units, non-finite complex parts, unknown
top-level keys, nonpositive refractive indices, and unsupported analysis types
are rejected.
