# Representative device-template catalogue

This is a configuration-only, low-resolution catalogue for the WP-06
finite-device interface at `05e4193e59155bb068dc7d69ba27cbd3b51831c4`.  Every
case and generated study case has `research_experiment: false`: every result
below is **demonstration-only and not research-qualified**, including the five
that pass their configured low-resolution gates.  The model is scalar 2D `Ez`
with ideal, lossless, nondispersive materials; it is neither a benchmark nor a
fabrication or convergence claim.

## Scope, screening, and expected records

The ten templates are a straight reference, circular bend, Euler bend, sine
S-bend, directional coupler, symmetric Y-junction, cubic-spline path,
polygon-defined path, asymmetric Y-junction, and MMI splitter.  Every matching
study generates resolutions 5 and 6 and deliberately retains resolution 4 as
the `resolution-at-least-five` rejection.  Input/output ports are `in/out` for
straight, circular, Euler, sine, spline, and polygon; `in/bar/cross` for the
coupler; and `in/upper/lower` for both Y-junctions and the MMI.

The expected field artifacts are the driven classical `Ez` field and dielectric
grid.  Expected metrics are incident/reflected power, total/modal transmission,
mode purity, unmonitored power, output fluxes, power balance, and S-parameters.
Configured gates are power residual at most `0.5`, resolution-transmission drift
at most `0.5`, and minimum mode purity `0`; these are permissive demonstration
screens, not physical design targets.  `unmonitored_power` is a residual, not
an identified radiation or absorption term.

## Complete key-by-key parameter glossary

Case keys also occur below `base_case` in each study. Coordinate pairs and
point lists are in the catalogue coordinates (um). “Dimensionless” includes
strings, booleans, enums, identifiers, indexes, and counts with no physical
unit.

| Key | Unit or status | Physical / computational meaning |
| --- | --- | --- |
| `schema_version` | dimensionless integer | Record-schema revision (2). |
| `case_id` | dimensionless identifier | Stable case or generated-base-case name. |
| `analysis_type` | dimensionless enum | Analysis contract: `waveguide_device_2d`. |
| `research_experiment` | dimensionless boolean | Research-qualification flag; false in all templates. |
| `dimensional_model` | dimensionless enum | EM model: `2d_scalar_ez`. |
| `limitations[]` | dimensionless text | Declared interpretation and model limits. |
| `geometry.kind` | dimensionless enum | Geometry container, `path_layout`. |
| `geometry.sampling_density` | dimensionless count | Default geometry-sampling density. |
| `geometry.geometric_tolerance_um` | um | Geometry comparison / validation tolerance. |
| `geometry.paths[].kind` | dimensionless enum | Path variant: `straight`, `circular`, `euler`, `sine`, `s_bend`, or `spline`. |
| `geometry.paths[].name` | dimensionless identifier | Unique path name used by port anchoring. |
| `geometry.paths[].start[]` | um pair | Start centreline coordinate (straight, Euler, sine, S-bend). |
| `geometry.paths[].end[]` | um pair | Straight-path endpoint. |
| `geometry.paths[].width_um` | um | Core width swept around the centreline. |
| `geometry.paths[].samples` | dimensionless count | Explicit centreline discretization samples. |
| `geometry.paths[].center[]` | um pair | Circular-path centre. |
| `geometry.paths[].radius_um` | um | Circular-path radius. |
| `geometry.paths[].start_angle_rad` | rad | Circular-path start polar angle. |
| `geometry.paths[].sweep_angle_rad` | rad | Signed circular angular sweep. |
| `geometry.paths[].minimum_radius_um` | um | Curved-path screening limit; not a fabrication qualification. |
| `geometry.paths[].length_um` | um | Euler, sine, or S-bend longitudinal parameter length. |
| `geometry.paths[].start_tangent[]` | dimensionless vector | Euler initial unit tangent. |
| `geometry.paths[].start_curvature_per_um` | 1/um | Euler curvature at path start. |
| `geometry.paths[].end_curvature_per_um` | 1/um | Euler curvature at path end. |
| `geometry.paths[].amplitude_um` | um | Sine lateral displacement amplitude. |
| `geometry.paths[].cycles` | dimensionless count | Sine cycles over `length_um`. |
| `geometry.paths[].angle_rad` | rad | Rotation of the sine parameterization. |
| `geometry.paths[].offset_um` | um | Signed cubic S-bend lateral endpoint shift. |
| `geometry.paths[].control_points[][]` | um pairs | Ordered spline interpolation control points. |
| `geometry.polygons[].kind` | dimensionless enum | Polygon variant, `polygon`. |
| `geometry.polygons[].name` | dimensionless identifier | Polygonal core-body name. |
| `geometry.polygons[].vertices[][]` | um pairs | Ordered polygon vertices. |
| `ports[].name` | dimensionless identifier | Unique name used in flux / S-parameter records. |
| `ports[].kind` | dimensionless enum | Port role: `input` or `output`. |
| `ports[].position_um[]` | um pair | Source/monitor centre. |
| `ports[].tangent[]` | dimensionless vector | Propagation direction; current adapter needs axis-aligned leads. |
| `ports[].width_um` | um | Transverse source/monitor extent. |
| `ports[].direction` | dimensionless enum | Power sign: `toward_device` or `away_from_device`. |
| `ports[].mode_band.first` | dimensionless positive integer | Lowest monitored modal band. |
| `ports[].mode_band.last` | dimensionless positive integer | Highest monitored modal band. |
| `ports[].path_name` | dimensionless identifier | Sampled path that anchors the port. |
| `ports[].sample_index` | dimensionless array index | Anchor sample on `path_name`. |
| `materials.core_epsilon` | dimensionless relative permittivity | Ideal core epsilon (4). |
| `materials.cladding_epsilon` | dimensionless relative permittivity | Ideal cladding epsilon (2.0736). |
| `wavelength.center_um` | um | Vacuum centre wavelength (1.55). |
| `wavelength.fractional_bandwidth` | dimensionless ratio | Relative source bandwidth (0.1). |
| `source.polarization` | dimensionless enum | Driven component, `Ez`. |
| `source.mode_band` | dimensionless positive integer | Excited guided-mode band (1). |
| `source.transverse_span_um` | um | Source transverse span (2). |
| `boundaries.pml_um` | um | PML thickness. |
| `boundaries.padding_um` | um | Geometry-to-PML clearance. |
| `solver.backend` | dimensionless enum | Backend, `meep`. |
| `solver.profile` | dimensionless enum | Workflow profile, `qualification`; does not override `research_experiment: false`. |
| `solver.resolution` | dimensionless pixels/um count | Spatial-grid resolution. |
| `solver.convergence_resolutions[]` | dimensionless pixels/um counts | Unqualified comparison candidates (5, 6). |
| `solver.decay_check_time` | solver time units | Time at which field decay is checked; no physical-time calibration claimed. |
| `solver.decay_by` | dimensionless ratio | Required decay ratio (0.001). |
| `outputs.fields` | dimensionless boolean | Request the field-array artifact. |
| `outputs.plots` | dimensionless boolean | Request plot-image artifacts. |
| `acceptance.max_resolution_transmission_drift` | dimensionless fractional drift | Maximum transmission change allowed across resolution checks. |
| `acceptance.power_tolerance` | dimensionless fractional residual | Maximum power-balance residual. |
| `acceptance.minimum_mode_purity` | dimensionless fraction | Minimum desired-mode fraction. |
| `study_id` | dimensionless identifier | Stable study-template name. |
| `base_case` | dimensionless object | Complete case record copied into a study before explicit parameter values are applied. |
| `explicit_parameters[].solver.resolution` | dimensionless pixels/um count | Candidate resolution: 5 and 6 generate; 4 is retained rejected. |
| `constraints[].name` | dimensionless identifier | Constraint label, `resolution-at-least-five`. |
| `constraints[].left.field` | dimensionless key path | Compared field, `solver.resolution`. |
| `constraints[].operator` | dimensionless enum | Comparison operator, `ge`. |
| `constraints[].right` | dimensionless pixels/um count | Constraint threshold, 5. |
| `ranking_metrics[].path` | dimensionless result-key path | Ranking metric, `total_transmission`. |
| `ranking_metrics[].goal` | dimensionless enum | Ranking direction, `maximize`. |

### Geometry-variant coverage

`straight` uses `start`, `end`, `width_um`, and `samples`, including the
axis-aligned leads. `circular` adds `center`, `radius_um`,
`start_angle_rad`, `sweep_angle_rad`, and `minimum_radius_um`. `euler` uses
`start`, `length_um`, `start_tangent`, start/end curvature, and minimum radius.
`sine` uses `start`, `length_um`, `amplitude_um`, `cycles`, `angle_rad`, and
minimum radius. `s_bend` uses `start`, `length_um`, `offset_um`, and minimum
radius. `spline` uses `control_points`; polygonal taper/MMI bodies use
`polygons[].vertices`. The polygon family retains its straight `port_core`
because current ports must reference sampled path points.

## Exact solve, validation, and study commands

The completed demonstration runs used the exact interpreter, absolute module
root, and artifact root below:

```bash
cd /tmp/maxwell-wp07
ENV_PY=/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python
export PYTHONPATH=/tmp/maxwell-wp07/notes/07_photon_modes_waveguides_and_loss
export MPLCONFIGDIR=/tmp/maxwell-wp07-mpl
for f in /tmp/maxwell-wp07/cases/device/templates/*.json; do
  "$ENV_PY" -m experiments.maxwell_device solve "$f" --output /tmp/maxwell-wp07-results
done
```

```bash
cd /tmp/maxwell-wp07
ENV_PY=/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python
export PYTHONPATH=/tmp/maxwell-wp07/notes/07_photon_modes_waveguides_and_loss
for f in cases/device/templates/*.json; do "$ENV_PY" -m experiments.maxwell_device check "$f"; done
"$ENV_PY" -c 'import glob,json; from pathlib import Path; from experiments.maxwell_device.case import DeviceCase; from experiments.maxwell_device.study import StudyConfig,generate_cases; rows=[generate_cases(StudyConfig.from_record(json.loads(Path(p).read_text()))) for p in glob.glob("studies/templates/*.json")]; assert len(rows)==10 and all(len(x.cases)==2 and len(x.rejected)==1 for x in rows); [DeviceCase.model_validate(x.case) for row in rows for x in row.cases]; print("10 studies: 20 generated, 10 retained rejections")'
```

## Actual demonstration status: historical screen labels, superseded where noted

This table is copied from every actual `result.json` under
`/tmp/maxwell-wp07-results`; values are not rounded. `PB` is
`power_balance_accepted`, and `residual` is `power_balance_residual`. Every row
is demonstration-only and not research-qualified, irrespective of status.

| Family / exact status | Resolution; total / modal transmission; reflectance | Purity; insertion loss dB; unmonitored power | PB / residual; output fluxes; total output power |
| --- | --- | --- | --- |
| 1 straight — **accepted** | 5; `0.9953154254970538` / `0.9953154254970538`; `0.0016004106925590934` | `1`; `0.02039265139540759`; `0.00308416381038717` | true / `0`; `{out: 347.3558409363647}`; `362.3050517278179` |
| 2 circular — **accepted** | 5; `0.9886117519486434` / `0.9886117519486434`; `0.00452094288712134` | `1`; `0.04974231245146933`; `0.006867305164235344` | true / `0`; `{out: 338.5657495967703}`; `358.5293384241594` |
| 3 Euler — **rejected** | 5; `0.40347330441673424` / `0.40347330441673424`; `0.0002851027335649357` | `1`; `3.9418519484040355`; `0.5962415928497008` | true / `0`; `{out: 173.07765179306648}`; `129.64914974730533` |
| 4 sine — **rejected** | 5; `0.27432612414333263` / `0.27432612414333263`; `0.0010298404064833667` | `1`; `5.617328324572427`; `0.7246440354501839` | true / `0`; `{out: 256.5548318937493}`; `99.38678174793647` |
| 5 coupler — **historically accepted; WP-08 rejected** | 5; `1.0314004070510117` / `1.0314004070510117`; `0.001237249402946758` | `0.519569448974911`; `-0.13427298468769858`; `0` | true / `-0.03263765645395844`; `{bar: 230.30099389827967, cross: 221.0942363103033}`; `375.4409242639508` |
| 6 symmetric Y — **rejected** | 5; `0.08354859105733414` / `0.08354859105733414`; `0.0006423640982122098` | `0.500000029272974`; `10.780608695429956`; `0.9158090448444537` | true / `0`; `{lower: 62.64678616624075, upper: 62.64678567007178}`; `27.14847787830069` |
| 7 spline — **rejected** | 5; `0.2625137847447342` / `0.2625137847447342`; `0.004568609821373689` | `1`; `5.80847886614638`; `0.7329176054338923` | true / `-1.5416091879746705e-16`; `{out: 118.55812456069583}`; `96.7961344508158` |
| 8 polygon — **accepted** | 5; `0.6965375744619295` / `0.6965375744619295`; `0.0015231733271792302` | `1`; `1.5705545075283318`; `0.3019392522108913` | true / `0`; `{out: 311.61338909147673}`; `253.547943858856` |
| 9 asymmetric Y — **rejected** | 5; `0.42376488436397997` / `0.42376488436397997`; `0.0008807026397328001` | `0.7995354108153165`; `3.728750343142485`; `0.5753544129962873` | true / `0`; `{lower: 203.7704860115726, upper: 45.73224049955561}`; `137.69911265083087` |
| 10 MMI — **accepted** | 5; `0.8712730072794862` / `0.8712730072794862`; `0.00983243087861259` | `0.5000000010592554`; `0.5984574054088138`; `0.1188945618419012` | true / `0`; `{lower: 173.5037189163889, upper: 173.50371903068753}`; `328.97829453968495` |

Incident/reflected power pairs, in catalogue order, are: straight
`364.01028502786966` / `0.5825659523600859`; circular `362.6593935561312` /
`1.63956240574533`; Euler `321.3326590088226` / `0.09161281946710469`; sine
`362.2942658425337` / `0.3731052740018678`; coupler `364.0108358473646` /
`0.4503721893183022`; symmetric Y `324.94237825830476` /
`0.2087313177808267`; spline `368.7278157409502` / `1.684573520407773`;
polygon `364.01186835429525` / `0.5544531686539398`; asymmetric Y
`324.94224446534935` / `0.286177492461334`; MMI `377.5834804832368` /
`3.712563472757392`. These remain demonstration-only and not research-qualified.

WP-08 corrected the multi-output total-accounting path so total transmission
comes from signed output-monitor flux rather than selected modal power. The
coupler's displayed `1.0314004070510117` therefore remains visible as
historical evidence, but is rejected: its isolated-straight reference omits
the second guide present at the physical input cross-section, and a localized
single-guide source is not a complete two-guide port basis. The separately
named WP-08 finite candidate is screening-only; neither outcome is qualified.

## Exact artifact locations

Each entry names an exact result path, exact captured run log, and exact
artifact directory. For each listed directory `D`, the exact fields/image
locations are `D/fields.npz`, `D/field_ez_magnitude.png`, and
`D/permittivity.png`, respectively. All are external, non-Git outputs.

1. straight: result `/tmp/maxwell-wp07-results/catalogue-straight-reference/1e38ff1a98459a46b89733db355f81783ed78982ecdbeea01712bcebc2d13e38/result.json`; run log `/tmp/maxwell-wp07-results/logs/01-straight-reference.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-straight-reference/1e38ff1a98459a46b89733db355f81783ed78982ecdbeea01712bcebc2d13e38`.
2. circular: result `/tmp/maxwell-wp07-results/catalogue-circular-bend/e5d9fb43994cc176b9e84c59825b322ee7f61f1eba1e59c5e0bacc9aba671970/result.json`; run log `/tmp/maxwell-wp07-results/logs/02-circular-bend.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-circular-bend/e5d9fb43994cc176b9e84c59825b322ee7f61f1eba1e59c5e0bacc9aba671970`.
3. Euler: result `/tmp/maxwell-wp07-results/catalogue-euler-bend/115e1c5251e64a368ce1e99e54e5f9d6aded70b325cb5736d08ad1345082bfa7/result.json`; run log `/tmp/maxwell-wp07-results/logs/03-euler-bend.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-euler-bend/115e1c5251e64a368ce1e99e54e5f9d6aded70b325cb5736d08ad1345082bfa7`.
4. sine: result `/tmp/maxwell-wp07-results/catalogue-sine-s-bend/6da7edd675ec857e0e66f7446bb33aa5e8981d29989aa2c7defcb7c04629a183/result.json`; run log `/tmp/maxwell-wp07-results/logs/04-sine-s-bend.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-sine-s-bend/6da7edd675ec857e0e66f7446bb33aa5e8981d29989aa2c7defcb7c04629a183`.
5. coupler: result `/tmp/maxwell-wp07-results/catalogue-directional-coupler/fcb52ee90e01c034872584d522dc58bd1b2551fda02cd1c2dfa38c2b8b2e4cd0/result.json`; run log `/tmp/maxwell-wp07-results/logs/05-directional-coupler.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-directional-coupler/fcb52ee90e01c034872584d522dc58bd1b2551fda02cd1c2dfa38c2b8b2e4cd0`.
6. symmetric Y: result `/tmp/maxwell-wp07-results/catalogue-symmetric-y-junction/4886c37bcaf041cf6cb8b39baeec4d03501723d16c3720ef1ab7087f3082b766/result.json`; run log `/tmp/maxwell-wp07-results/logs/06-symmetric-y-junction.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-symmetric-y-junction/4886c37bcaf041cf6cb8b39baeec4d03501723d16c3720ef1ab7087f3082b766`.
7. spline: result `/tmp/maxwell-wp07-results/catalogue-cubic-spline-path/03fce1e8a458f5e36a82593439bb11227998741b11cb699a854c186e8616966f/result.json`; run log `/tmp/maxwell-wp07-results/logs/07-cubic-spline-path.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-cubic-spline-path/03fce1e8a458f5e36a82593439bb11227998741b11cb699a854c186e8616966f`.
8. polygon: result `/tmp/maxwell-wp07-results/catalogue-polygon-defined-path/3accf55f9cb8a551073a92a966189a4d5c36b6cb8dbd5e2ac31bc632ecb1356e/result.json`; run log `/tmp/maxwell-wp07-results/logs/08-polygon-defined-path.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-polygon-defined-path/3accf55f9cb8a551073a92a966189a4d5c36b6cb8dbd5e2ac31bc632ecb1356e`.
9. asymmetric Y: result `/tmp/maxwell-wp07-results/catalogue-asymmetric-y-junction/624ba16604d54f8b0d6511eb79b70793257859b594c474a429c662a352162289/result.json`; run log `/tmp/maxwell-wp07-results/logs/09-asymmetric-y-junction.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-asymmetric-y-junction/624ba16604d54f8b0d6511eb79b70793257859b594c474a429c662a352162289`.
10. MMI: result `/tmp/maxwell-wp07-results/catalogue-mmi-splitter/46fd9fcb04f40c2301a062e510137eb43ec8a4f3076da4fe2650233e88aeb603/result.json`; run log `/tmp/maxwell-wp07-results/logs/10-mmi-splitter.demonstration.log`; `D=/tmp/maxwell-wp07-results/catalogue-mmi-splitter/46fd9fcb04f40c2301a062e510137eb43ec8a4f3076da4fe2650233e88aeb603`.

## Preserved preliminary MPI/UCX sandbox failures

The earlier `/tmp/maxwell-wp07-results` attempts remain visible. All exited 15
before simulation/artifact publication: UCX failed to auto-bind a Unix-domain
socket (`Operation not permitted`), then MPI failed in `MPIDI_UCX_init_world`.
They are environment rejections, not physical accept/reject results, and have
no metrics or fields:

| Family | Captured preliminary log |
| --- | --- |
| straight | `/tmp/maxwell-wp07-results/01-straight-reference.solve.json` |
| circular | `/tmp/maxwell-wp07-results/02-circular-bend.solve.json` |
| Euler | `/tmp/maxwell-wp07-results/03-euler-bend.solve.json` |
| sine | `/tmp/maxwell-wp07-results/04-sine-s-bend.solve.json` |
| coupler | `/tmp/maxwell-wp07-results/05-directional-coupler.solve.json` |
| symmetric Y | `/tmp/maxwell-wp07-results/06-symmetric-y-junction.solve.json` |
| spline | `/tmp/maxwell-wp07-results/07-cubic-spline-path.solve.json` |
| polygon | `/tmp/maxwell-wp07-results/08-polygon-defined-path.solve.json` |
| asymmetric Y | `/tmp/maxwell-wp07-results/09-asymmetric-y-junction.solve.json` |
| MMI | `/tmp/maxwell-wp07-results/10-mmi-splitter.solve.json` |

## Interpretation limits

The accepted cases passed only their permissive low-resolution gates; the
rejected cases failed their acceptance record, chiefly through unmonitored
power. Scalar 2D `Ez`, coarse resolution, ideal materials, axis-aligned monitor
leads, illustrative overlapping Y polygons, absent fabrication tolerances, and
no convergence proof mean every record is demonstration-only and not
research-qualified.
