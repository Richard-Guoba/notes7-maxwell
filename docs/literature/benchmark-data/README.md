# Benchmark data schema

`benchmarks.json` is the machine-readable index for WP-05. It stores only
values supported by the cited primary paper or official example. It does not
contain digitized plot values or copied proprietary model files.

Each entry supplies a stable `id`, family, source keys from `sources.bib`,
reproduction status, physical inputs, reference observations, ambiguities, and
priority. `evidence` distinguishes values printed by a source from numerical
criteria inferred from source prose. A consumer must not silently promote an
`inferred` or `incomplete` item to a directly reported acceptance value.

All lengths are explicitly unit-tagged. Scalar JSON numbers are not assumed to
share a global unit.
