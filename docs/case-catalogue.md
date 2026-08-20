# Representative device-template catalogue

This catalogue contains configuration-only, low-resolution demonstrations for the
WP-06 finite-device interface at `05e4193e59155bb068dc7d69ba27cbd3b51831c4`.
Every case has `research_experiment: false`, enables `outputs.fields`, and is
**demonstration-only, not research-qualified**. They use a scalar 2D `Ez` model,
ideal lossless nondispersive materials (`epsilon_core=4`, `epsilon_cladding=2.0736`),
`lambda0=1.55 um`, one `Ez` first-band source, 1-um PML, 1.5-um padding, and
resolution 5. The common source span is 2 um; all widths, lengths, radii,
coordinates, and offsets are in um; angles are radians; curvature is per um;
dimensionless quantities are epsilon, mode band, resolution, fractional bandwidth,
and decay ratio.

## Common screening, validation, and result contract

Each matching study in `studies/templates/` expands explicit resolutions 5 and 6
and deliberately retains the explicit resolution-4 combination as a rejected
record under `resolution-at-least-five` (`solver.resolution >= 5`). This is an
auditable safe-screening schedule, not a claim of convergence. Expected output
ports use first-band modes: the straight, bend, sine, spline, and polygon cases
have `in/out`; the coupler has `in/bar/cross`; the two Y cases and MMI have
`in/upper/lower`.

If a solve starts, the expected field records are the dielectric grid and driven
classical `Ez` field. Expected metric records are `accepted`, incident/reflected
power, total/modal transmission, mode purity, `unmonitored_power`, per-port
mode-amplitude fluxes, and direction-aware S-parameter terms. Acceptance checks
are power conservation plus unmonitored power at or below 0.5; convergence drift
is configured at or below 0.5. These permissive numbers are only demonstration
screening gates and are not physical performance targets.

The exact batch commands used (with `MPLCONFIGDIR=/tmp/maxwell-wp07-mpl`) were:

```bash
ENV_PY=/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python
export MPLCONFIGDIR=/tmp/maxwell-wp07-mpl
export PYTHONPATH=notes/07_photon_modes_waveguides_and_loss
for f in cases/device/templates/*.json; do
  "$ENV_PY" -m experiments.maxwell_device check "$f"
done

"$ENV_PY" -c 'import glob,json; from pathlib import Path; from experiments.maxwell_device.case import DeviceCase; from experiments.maxwell_device.study import StudyConfig,generate_cases; rows=[]; [(lambda plan: rows.append((Path(p).name, len(plan.cases), len(plan.rejected), [DeviceCase.model_validate(item.case).case_id for item in plan.cases])))(generate_cases(StudyConfig.from_record(json.loads(Path(p).read_text())))) for p in glob.glob("studies/templates/*.json")]; print(json.dumps(rows, indent=2)); assert len(rows)==10 and all(item[1:3]==(2,1) and len(item[3])==2 for item in rows)'

for f in cases/device/templates/*.json; do
  stem=$(basename "$f" .json)
  "$ENV_PY" -m experiments.maxwell_device solve "$f" --output /tmp/maxwell-wp07-results \
    > "/tmp/maxwell-wp07-results/${stem}.solve.json" 2>&1
  printf '%s exit=%s\n' "$stem" "$?"
done
```

All ten `check` commands returned a valid record. All ten studies parsed and
generated two valid cases plus one retained rejection. All ten solve attempts
exited 15 before a simulation began: sandboxed MPI/UCX could not auto-bind its
Unix-domain socket (`Operation not permitted`), so no fields, metrics, or result
artifacts were produced. The exact stderr/stdout for each attempt is retained at
the result paths below; those paths are deliberately outside Git.

## Templates and observed demonstration status

| Family and committed case | Physical meaning and family parameters | Screening range / constraint | Actual result and limitations |
| --- | --- | --- | --- |
| 1. [Straight reference](../cases/device/templates/01-straight-reference.json) | Uniform 1-um core from x=-8 to 8 um; reference transmission. `start/end` are centreline coordinates (um), `width_um` is core width. | resolution 5, 6; retain reject 4. Ports: `in/out`. | **Demonstration-only; not research-qualified.** CLI valid; solve rejected by sandbox before metrics. Log: `/tmp/maxwell-wp07-results/01-straight-reference.solve.json`. No fields/metrics. Scalar 2D and ideal-material limits apply. |
| 2. [Circular bend](../cases/device/templates/02-circular-bend.json) | 90-degree circular centreline: `center` (um), `radius_um=4`, `start_angle_rad=-pi/2`, `sweep_angle_rad=pi/2`; 1-um leads and width. | resolution 5, 6; retain reject 4. Ports: `in/out` (horizontal/vertical leads). | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/02-circular-bend.solve.json`. Axis-aligned lead monitors only; no bend-loss claim. |
| 3. [Euler bend](../cases/device/templates/03-euler-bend.json) | Clothoid centreline: `length_um=4`, `start_tangent=(1,0)`, `start/end_curvature_per_um=0, pi/4`; discretized endpoint joins a vertical lead. | resolution 5, 6; retain reject 4. Ports: `in/out`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/03-euler-bend.solve.json`. Endpoint is numerical discretization; no fabrication or loss qualification. |
| 4. [Sine S-bend](../cases/device/templates/04-sine-s-bend.json) | Sinusoidal offset path: `length_um=6`, `amplitude_um=0.2`, `cycles=1`, `angle_rad=0`; 1-um width/leads. | resolution 5, 6; retain reject 4. Ports: `in/out`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/04-sine-s-bend.solve.json`. Oblique interior tangent is not monitored; no adiabaticity claim. |
| 5. [Directional coupler](../cases/device/templates/05-directional-coupler.json) | Two parallel 1-um cores separated by 1.2 um centre-to-centre; `start/end` set 16-um coupling length. | resolution 5, 6; retain reject 4. Ports: `in/bar/cross`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/05-directional-coupler.solve.json`. Gap/length are illustrative, not a designed coupling ratio. |
| 6. [Symmetric Y-junction](../cases/device/templates/06-symmetric-y-junction.json) | One 1-um input splits through two cubic S-bends (`length_um=4`, `offset_um=+/-2`) to symmetric output leads. | resolution 5, 6; retain reject 4. Ports: `in/upper/lower`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/06-symmetric-y-junction.solve.json`. Overlapping path polygons are illustrative, not fabricated union geometry. |
| 7. [Cubic-spline arbitrary path](../cases/device/templates/07-cubic-spline-path.json) | Natural cubic spline through control points (um) `(-2,0),(0,0),(2,2),(4,2)` with 1-um leads/width. | resolution 5, 6; retain reject 4. Ports: `in/out`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/07-cubic-spline-path.solve.json`. Natural-spline continuity is not a fabrication rule. |
| 8. [Polygon-defined path](../cases/device/templates/08-polygon-defined-path.json) | A simple six-vertex polygonal taper body (vertices are um) overlays a 1-um path-backed port core. | resolution 5, 6; retain reject 4. Ports: `in/out`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/08-polygon-defined-path.solve.json`. Pure polygon/GDS ports are unsupported by the present sample-anchored port contract, so the core path is intentional. |
| 9. [Asymmetric Y-junction](../cases/device/templates/09-asymmetric-y-junction.json) | One input branches via S-bends with `offset_um=+3` and `-1` (both `length_um=4`) to unequal output positions. | resolution 5, 6; retain reject 4. Ports: `in/upper/lower`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/09-asymmetric-y-junction.solve.json`. Geometry has no target split ratio or tolerance. |
| 10. [MMI splitter](../cases/device/templates/10-mmi-splitter.json) | A 4-by-3-um polygonal multimode body joins a 1-um input lead to output leads at y=+/-0.8 um. | resolution 5, 6; retain reject 4. Ports: `in/upper/lower`. | **Demonstration-only; not research-qualified.** CLI valid; sandbox rejection before metrics. Log: `/tmp/maxwell-wp07-results/10-mmi-splitter.solve.json`. Body dimensions are pedagogical, not an optimized MMI design. |

## Result interpretation

There are no actual numerical metrics to report for this batch: the Meep import
caused MPI/UCX initialization before `solve_device` could construct a simulation.
Each log records the exact same environmental cause: `Failed to auto-bind unix
domain socket: Operation not permitted`, followed by `MPIDI_UCX_init_world` input/
output error. This is an execution-environment rejection, not an accepted or
failed physical design result. Re-run the listed solve commands in an approved
unsandboxed serial `maxwell-device` environment before interpreting any field or
metric as a demonstration result.
