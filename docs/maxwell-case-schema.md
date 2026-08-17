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

Supported SI conversions are `m`, `mm`, `um`, `nm`, `Hz`, `GHz`,
`THz`, `s`, `rad`, and dimensionless `1`. Labels may use
`{"value": "TE", "unit": "label"}`; labels are not converted to SI.

A complex scalar is always explicit:

~~~json
{"real": 1.0, "imag": -0.25}
~~~

A tensor uses JSON arrays in row-major order. If it is dimensional, wrap the
array in a `value` and `unit` object. Complex tensor entries use the
real/imaginary representation above.

The solver materializes these defaults into the accepted input record:

~~~json
{
  "solver": {
    "backend": "auto",
    "profile": "production"
  }
}
~~~

User-supplied solver keys are retained. `target_modes`, when supplied, is a
positive integer.

Acceptance declarations name a metric, comparison, and finite limit:

~~~json
{
  "acceptance": {
    "power_normalization_error": {"operator": "lt", "limit": 1e-6},
    "tracked_mode_overlap": {"operator": "ge", "limit": 0.80}
  }
}
~~~

Supported operators are `lt`, `le`, `gt`, `ge`, and `eq`. JSON
`NaN`, `Infinity`, missing units, non-finite complex parts, unknown
top-level keys, nonpositive refractive indices, and unsupported analysis types
are rejected.

