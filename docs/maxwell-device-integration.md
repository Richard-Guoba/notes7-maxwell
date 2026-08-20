# Maxwell device integration

WP-06 preserves schema-version-1 circular-bend cases and adds
schema-version-2 `path_layout` cases. A path layout accepts straight,
circular, sine, cubic S-bend, Euler, polynomial, and cubic-spline centerlines,
arbitrary polygons, GDS polygon imports, and multiple named paths. WP-01
validates and canonicalizes every polygon before Meep is imported. Sampling
density and geometric tolerance remain part of the input fingerprint.

Every schema-version-2 port declares its input/output role, position,
tangent, width, device-relative travel direction, one-based mode band, and a
referenced centerline sample. Validation checks those relationships against
the canonical geometry. Meep integration currently requires axis-aligned
monitor normals; unsupported oblique monitors fail before simulation.

Device solves use a separate straight reference run for incident amplitude
and reflection subtraction. Output artifacts retain complex normalized mode
amplitudes, magnitude, phase, modal power, direction-aware S-parameters,
signed flux records, splitting metrics, and separate power checks. A complete
S-matrix requires repeated single-input excitations; one run contributes only
one column. Positive power-balance residual is labelled `unmonitored_power`,
not radiation, unless every absorption and radiation channel is independently
known.

The stored `Ez` array is a classical driven 2D Meep scattering field. It is
not a full-vector quasi-TE cross-section mode and is never named `Psi`.
Cross-section `e_m` and `h_m` profiles remain in the independent
`maxwell_modes` workflow. That workflow does not produce `Psi`; a future
`Psi` requires an explicit source-weighted, normalized reconstruction.

`sweep` uses WP-02 fingerprints and run directories. Completed fingerprints
are skipped, failed cases remain recorded unless `--retry-failed` is used,
and stale interrupted cases are eligible for recovery. When stages are
configured, screening completes before selected ranked cases expand into
convergence levels. `report` emits deterministic CSV and JSON, retains
accepted, rejected, failed, and missing rows, and gives every row its expected
fingerprinted run directory. Designs missing a required ranking metric remain
unranked.

The included `straight_path_demo.json` and `two_output_parallel_demo.json` are 2D
demonstrations only. The latter is deliberately a two-independent-core
monitor-contract test, not a qualified splitter. Splitter and literature
qualification remain WP-08 work.
