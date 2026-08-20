# WP-07 catalogue batch report

## Outcome

Created the requested catalogue-layer deliverables only: ten schema-v2 device
templates, ten matching small studies, and catalogue documentation. Every case
is low resolution, `research_experiment: false`, records fields, and states it
is demonstration-only and not research-qualified.

## Changed files

- `cases/device/templates/01-straight-reference.json` through
  `10-mmi-splitter.json`: straight, circular, Euler, sine, coupler, symmetric
  Y, cubic-spline, polygon, asymmetric Y, and MMI templates.
- `studies/templates/01-straight-reference-study.json` through
  `10-mmi-splitter-study.json`: matching explicit-resolution studies. Each
  yields resolutions 5 and 6 and retains the resolution-4 rejection.
- `docs/case-catalogue.md`: parameter units, ports, expected fields/metrics,
  screening constraints, acceptance gates, commands, result paths, observed
  statuses, and limitations.
- This report.

No backend, central package, CLI, geometry, artifact, study implementation, or
notes entrypoint files were changed. No GDS asset was needed; the polygon family
is a committed inline polygon plus its required path-backed port core.

## Commands and outcomes

Every command used
`/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python`,
`PYTHONPATH=/tmp/maxwell-wp07/notes/07_photon_modes_waveguides_and_loss`, and
`MPLCONFIGDIR=/tmp/maxwell-wp07-mpl`.

1. `python -m experiments.maxwell_device check` executed once for each template
   — all ten returned `status: valid`.
2. A direct `StudyConfig.from_record`, `generate_cases`, and
   `DeviceCase.model_validate` loop over `studies/templates/*.json` — all ten
   parsed; each generated two valid cases and retained one rejection; aggregate:
   20 valid generated cases and 10 retained rejections.
3. `python -m experiments.maxwell_device solve <template> --output
   /tmp/maxwell-wp07-results` executed once for each template — all exits were
   15 before simulation or artifact publication. Exact commands are in
   `docs/case-catalogue.md`.
4. Final verification runs `git diff --check` plus repeat scoped CLI checks and
   study generation before commit/amend.

## Result paths, metrics, and rejected demonstrations

Every attempted result is demonstration-only and failed before physical
evaluation. The paths are outside Git:

| Family | Solve exit | Metrics/fields | Exact log path |
| --- | ---: | --- | --- |
| straight | 15 | none produced | `/tmp/maxwell-wp07-results/01-straight-reference.solve.json` |
| circular | 15 | none produced | `/tmp/maxwell-wp07-results/02-circular-bend.solve.json` |
| Euler | 15 | none produced | `/tmp/maxwell-wp07-results/03-euler-bend.solve.json` |
| sine S-bend | 15 | none produced | `/tmp/maxwell-wp07-results/04-sine-s-bend.solve.json` |
| directional coupler | 15 | none produced | `/tmp/maxwell-wp07-results/05-directional-coupler.solve.json` |
| symmetric Y | 15 | none produced | `/tmp/maxwell-wp07-results/06-symmetric-y-junction.solve.json` |
| cubic spline | 15 | none produced | `/tmp/maxwell-wp07-results/07-cubic-spline-path.solve.json` |
| polygon | 15 | none produced | `/tmp/maxwell-wp07-results/08-polygon-defined-path.solve.json` |
| asymmetric Y | 15 | none produced | `/tmp/maxwell-wp07-results/09-asymmetric-y-junction.solve.json` |
| MMI | 15 | none produced | `/tmp/maxwell-wp07-results/10-mmi-splitter.solve.json` |

Each log records the same sandbox cause: UCX failed to auto-bind a Unix-domain
socket with `Operation not permitted`; MPI then failed in `MPIDI_UCX_init_world`.
This is an environment rejection, not a failed physical acceptance. Thus no
transmission, reflection, purity, power-balance, or field metric exists. The
study resolution-4 candidates remain explicit `resolution-at-least-five`
rejections rather than being silently dropped.

## Limitations and self-review

- Meep monitor mapping presently requires axis-aligned port normals; curved
  interiors use axis-aligned straight source/monitor leads.
- Pure polygon/GDS geometry cannot presently satisfy the sample-anchored port
  validation; the polygon template's port core is intentional.
- Scalar 2D Ez, ideal materials, low resolution, permissive screening gates,
  overlapping pedagogical path polygons, and no convergence proof prohibit
  research or benchmark claims.
- Self-review checked file scope, JSON schema validation, field-record flags,
  `research_experiment: false`, demonstration wording, study rejection
  retention, commands/result-path coverage, and central-file non-modification.

## Commit

Catalogue deliverables were committed as
`af9c2c184a60ca84ce1f0de2ee04cfa95469ee7a` (`docs: add WP-07 device template
catalogue`). This report commit record is updated in a follow-on metadata commit.
