# WP-08 definitive qualification report

## Superseding final v3 outcome

**Zero cases are qualified.** This section supersedes every later historical
“current/final” table and the fix4 outcome retained below for auditability.
The overall work base is `388e6ac`; authoritative numerical artifacts were
produced from clean commit `85120c26e61895e65a813f7df419c608980ec094`
(producer schema 2, solver-source digest
`5a727a01ee91b8cbec741ebc1f01a6d2bb521e4803256d0a2e04137c6418084c`).
The final report/table commit is intentionally separate from that producer
commit and is identified by the repository HEAD accompanying this report.

The authoritative sensitivity root is
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-final-full-cell-v3`,
execution `f20218ab90ca1dd469b0`; its pinned campaign-manifest SHA-256 is
`afc1f1877410ea168ab850b37de51e10a2b82ebb98971057ad10128f5452d4dd`.
It contains 40 records: eight straight screening acceptances that remain
unqualified, 32 rejections, and zero failures. The R10/R14/R18 grid contains
three accepted-but-unqualified straight records and 18 rejected records, plus
four separate geometry/comparison rejections.

| case | base | PML- | PML+ | pad- | pad+ | decay 1e-4 | ports toward | ports away | final conclusion |
|---|---|---|---|---|---|---|---|---|---|
| straight | A | A | A | A | A | A | A | A | sensitivity-unstable rejection |
| circular bend | R | R | R | R | R | R | R | R | convergence-failing rejection |
| conventional-v2 coupler | R | R | R | R | R | R | R | R | convergence-failing rejection |
| symmetric Y | R | R | R | R | R | R | R | R | convergence-failing rejection |
| 1x2 MMI | R | R | R | R | R | R | R | R | convergence-failing rejection |

The previous lead-equivalence claim was false and is superseded: device lead
blocks stopped at the inner PML while the reference crossed the full cell.
The v3 backend extends typed leads beyond the outer cell, includes those blocks
in geometry audit plots, uses explicit physical port roles (including U-turn
safe forward outputs), and rejects materially negative reflected/output flux.
Fingerprints and manifests now pin a clean commit and recomputed solver-source
digest; source-identity-less legacy lineage is never accepted.

The final aligned bend audit uses immutable root
`bend-screening-final-full-cell-v4`, produced from clean commit
`d01caf908dc61fe079db1ea9f1db55107242e7c6` with solver-source digest
`6e4f878857c1589c18b0b901bb4612c448bfd38a3583b1e0348e67c9e6052a55`.

## Scientific outcome

**Zero cases are qualified.** WP-08 produced useful rejected screening evidence,
found and corrected central backend/provenance defects, and bounded several
numerical sensitivities. It did not establish a trusted finite-device physical
result. Stable rejection, passing drift, balanced outputs, and a corrected
backend are not qualification.

The authoritative sensitivity evidence is the immutable root
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4`,
execution `b480b110cfc76712f142`. It contains 40 numerical R18 records: **40
rejected, zero accepted, zero failed**. Across the retained R10/R14/R18 screens,
all 21 numerical records are rejected. Four original geometry/comparison cases
are separately rejected. Historical failed and superseded attempts remain in
the audit trail; they are not silently reclassified.

The tracked machine tables are:

- [`qualification-evidence.json`](qualification/wp08/qualification-evidence.json), the normative consolidated evidence;
- [`grid-screening.csv`](qualification/wp08/grid-screening.csv), the exact 21 numerical grid records plus the unsimulated sine rejection;
- [`sensitivity-records.csv`](qualification/wp08/sensitivity-records.csv), all 40 fix4 conditions;
- [`sensitivity-conclusions.csv`](qualification/wp08/sensitivity-conclusions.csv), the five final family conclusions and maximum deltas;
- [`evidence-inventory.csv`](qualification/wp08/evidence-inventory.csv), current, failed, diagnostic, and superseded roots;
- [`historical-task4-failures.csv`](qualification/wp08/historical-task4-failures.csv), the exact eight original circular failed conditions/logs with hashes;
- [`preliminary-infrastructure-failures.csv`](qualification/wp08/preliminary-infrastructure-failures.csv), the ten permanent byte-for-byte MPI/UCX failure archives with original `/tmp` provenance and hashes;
- [`plot-inventory.csv`](qualification/wp08/plot-inventory.csv), 100 exact verified plot paths.

## Classification accounting

| Evidence class | Accepted | Rejected | Failed | Ruling |
| --- | ---: | ---: | ---: | --- |
| Physical qualification | 0 | — | — | no qualified result |
| Retained R10/R14/R18 numerical screening records | 0 | 21 | 0 | all rejected by one or more fixed gates/physical limitations |
| Original geometry/comparison cases | 0 | 4 | 0 | sine, original coupler, original Y, and original MMI rejected separately |
| Authoritative fix4 sensitivity records | 0 | 40 | 0 | every R18 condition rejected |
| Original Task 4 sensitivity root | 0 | 32 | 8 | superseded backend-regression evidence; eight circular records failed before a solve result |
| Preliminary WP-07 MPI/UCX attempts | 0 | 0 | 10 | infrastructure failures before simulation; no physical metrics |

“Accepted” above means physical qualification, not a local boolean. The no-
qualification rules are fixed: screening acceptance alone is insufficient;
stable rejection, passing drift, balanced outputs, or a backend fix cannot be
promoted; missing/unverified exact lineage cannot pass convergence; and a
non-equivalent external case has numerical difference `null/not_applicable`.

## Fixed prospective gates

The gates were declared before the campaigns and were never relaxed:

| Gate | Fixed value |
| --- | ---: |
| absolute signed monitor-flux power-balance residual | `<= 0.02` |
| total transmission | `<= 1.02` |
| R14→R18 total-transmission drift | `<= 0.02` |
| observed terminal field-decay ratio | `<= 0.001` (or the configured stricter `0.0001` condition) |
| desired-mode purity | usable in `[0,1]` and `>= 0.95` |
| symmetric/forward output normalized imbalance | `<= 0.02` where applicable |
| each absolute sensitivity metric/split delta | `<= 0.02` |

The current straight case declares the `0.95` purity floor. Its older final
screening bundles serialize the then-current floor `0`; this policy-only
artifact mismatch did not trigger a physics rerun because all three purities
are already unusable (`>1`) and every record remains rejected. The machine
table preserves both the artifact value and current policy instead of rewriting
history.

## Final grid screening

`T` is signed output-monitor total transmission; `r` is the signed monitor-flux
balance residual; `d` is the observed field-decay ratio; `p` is desired-mode
purity. Null straight `d` values mean that the Task 1 bundle did not serialize
the observed ratio; fix4 later serialized the R18 baseline value
`0.00013467012216439363`. Null is not treated as passing evidence.

### Straight

| R | T | r | d in final bundle | p | purity usable | R14→R18 drift | Classification |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 10 | 0.9561998450127881 | 0.024375074856347125 | null | 1.0157107930161597 | no | 0.008246078901859355 | rejected |
| 14 | 0.9458193915319884 | 0.03247166598879083 | null | 1.0262711531778992 | no | 0.008246078901859355 | rejected |
| 18 | 0.9540654704338477 | 0.021790494050805704 | null | 1.0297218166292865 | no | 0.008246078901859355 | rejected |

Drift and transmission pass, but the finest-grid residual still exceeds 0.02
and every purity is physically unusable. Lead termination equivalence was
repaired; the remaining monitor/eigenmode discrepancy is unresolved.

### Bends and original sine

| Case / R | T | r | d | p | R14→R18 drift | Classification |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| circular R10 | 0.9032831396620626 | 0.08979506830472375 | 0.0006289898853132777 | 0.9074790039993723 | 0.015489091521290299 | rejected |
| circular R14 | 0.8841223227818865 | 0.1115387534820405 | 0.000384842166797642 | 0.8923081081272228 | 0.015489091521290299 | rejected |
| circular R18 | 0.8686332312605962 | 0.12639535261728674 | 0.0003389318718407155 | 0.8770976044675386 | 0.015489091521290299 | rejected |
| Euler R10 | 0.5312538774799803 | 0.46686309781017776 | 0.0003396551997816649 | 0.7348715423377875 | 0.0001533224268540634 | rejected |
| Euler R14 | 0.5370155415091147 | 0.46123770558233274 | 0.00002389712955132822 | 0.7197444196805559 | 0.0001533224268540634 | rejected |
| Euler R18 | 0.5368622190822606 | 0.4618164231180943 | 0.000039396004860090324 | 0.7280994908694237 | 0.0001533224268540634 | rejected |
| smooth S R10 | 0.9431712847474112 | 0.0552053689349569 | 0.0006829522817910218 | 0.9755161951358552 | 0.005101057639256612 | rejected |
| smooth S R14 | 0.9551020023904208 | 0.044770039953521544 | 0.0006246088223675523 | 0.954386985149208 | 0.005101057639256612 | rejected |
| smooth S R18 | 0.9602030600296774 | 0.039396700560332655 | 0.0007489506368414891 | 0.9461161610850495 | 0.005101057639256612 | rejected |
| original sine | — | — | — | — | — | rejected geometry; not simulated |

The sine’s L=6 um, amplitude=0.2 um endpoints meet horizontal leads with
11.829018355416308-degree tangent mismatches (analytic minimum radius
4.5594532639052 um). All numerical bends pass transmission, decay, and drift;
all fail residual, while circular/Euler fail purity throughout and smooth S
fails purity at R18.

Meep emitted `grid volume is not an integer number of pixels; cell size will
be rounded to nearest pixel` for every Euler resolution. The resulting cells
were 16.6×13.3 um at R10, 16.6429×13.2857 um at R14, and
16.6111×13.2778 um at R18. Consequently the small Euler drift does not isolate
resolution alone: domain extent/cell alignment changed with resolution. A
future convergence campaign must snap a common physical domain to compatible
cell boundaries (or explicitly sweep alignment) before claiming grid-only
convergence.

### Multi-output candidates

| Case / R | T | r | d | p | forward split | imbalance | phase rad | Drift | Classification |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| coupler R10 | 0.12721826988870222 | 0.8702095072242759 | 0.00048385969056434806 | 0.5115801681182106 | bar/cross 0.1433238358776233/0.8566761641223767 | 0.7133523282447534 | -1.5952978548064678 | 0.02751784928279155 | rejected |
| coupler R14 | 0.1650882665131264 | 0.8346823422310504 | 0.0007012650054729267 | 0.44705915890044184 | 0.273045587965652/0.726954412034348 | 0.453908824068696 | -0.941054580715541 | 0.02751784928279155 | rejected |
| coupler R18 | 0.19260611579591796 | 0.8071844810379741 | 0.00040193850077893586 | 0.4623413724159585 | 0.3679894372151861/0.6320105627848139 | 0.2640211255696278 | -0.9340499910376039 | 0.02751784928279155 | rejected |
| symmetric Y R10 | 0.9390745700638614 | 0.061269884123453376 | 0.0004486319719792313 | 0.844216626778718 | upper/lower 0.46573715257064663/0.5342628474293533 | 0.06852569485870667 | -0.0301102401200799 | 0.009837980103799882 | rejected |
| symmetric Y R14 | 0.9373867578287367 | 0.06252093650309135 | 0.00038098893121046835 | 0.8768234873653427 | 0.48101668035401984/0.5189833196459801 | 0.03796663929196022 | -0.01760661112267181 | 0.009837980103799882 | rejected |
| symmetric Y R18 | 0.9275487777249368 | 0.07223888466875204 | 0.000917036218926089 | 0.8910642369165285 | 0.4874277183467172/0.5125722816532827 | 0.02514456330656552 | -0.012250985981738793 | 0.009837980103799882 | rejected |
| MMI R10 | 0.7850376399324974 | 0.21331357400877385 | 0.000661199262368904 | 0.6128255355878834 | upper/lower 0.49999999991045985/0.5000000000895402 | 1.7908032696677516e-10 | -1.992663811734019e-10 | 0.0026341478587642575 | rejected |
| MMI R14 | 0.7868348340587293 | 0.2104925248136316 | 0.0007735617955704633 | 0.5728235078978382 | 0.49999999939605466/0.5000000006039453 | 1.2078906334639106e-09 | -4.2741903349963195e-09 | 0.0026341478587642575 | rejected |
| MMI R18 | 0.7894689819174936 | 0.20888466975865458 | 0.0006733997535036576 | 0.5419967997505338 | 0.5000000002552151/0.49999999974478493 | 5.104301082496756e-10 | -7.041194294288289e-10 | 0.0026341478587642575 | rejected |

The conventional-v2 coupler additionally has
`reference_geometry_equivalent=false`: one isolated driven-guide reference is
not a physically equivalent two-guide normalization and is not a full 4×4 S
matrix. The Y fails residual, purity, and the fixed imbalance gate. The MMI’s
excellent balance does not offset its residual/purity failures.

## Authoritative 5×8 sensitivity result

`R` means rejected under unchanged gates. No row contains a failed fix4 solve.

| Family | base | PML- | PML+ | pad- | pad+ | decay 1e-4 | ports toward | ports away | Final conclusion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| straight | R | R | R | R | R | R | R | R | sensitivity-unstable; exact prior lineage absent |
| circular | R | R | R | R | R | R | R | R | sensitivity-unstable; legacy lineage unverified |
| conventional-v2 coupler | R | R | R | R | R | R | R | R | convergence-failing rejection |
| symmetric Y | R | R | R | R | R | R | R | R | sensitivity-unstable rejection |
| 1x2 MMI | R | R | R | R | R | R | R | R | sensitivity-stable rejection |

Maximum absolute deltas across each family’s seven non-baseline conditions:

| Family | max ΔT | max Δresidual | max Δpurity | max Δimbalance | max named split Δ | Lineage/drift |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| straight | 0.03008551739186527 | 0.03509261080813425 | 0.005221166971798752 | n/a | n/a | missing exact lineage; drift unaccepted/null |
| circular | 0.027068868456856743 | 0.031040661853402318 | 0.007096262550844168 | n/a | n/a | unverified exact lineage; drift unaccepted/null |
| coupler | 0.012220652799913995 | 0.012236707470831276 | 0.014041682242471432 | 0.009822971337006936 | 0.0049114856685035235 | validated lineage; drift 0.02751784928279155 fails |
| symmetric Y | 0.029800844485266875 | 0.029977005837765983 | 0.009383692760481233 | 0.0004958060692974442 | 0.0002479030346487221 | validated lineage; drift 0.009837980103799882 passes |
| MMI | 0.01933524931819608 | 0.01927363625282469 | 0.01736042281184802 | 5.219842774684125e-08 | 2.6586270129858036e-08 | validated lineage; drift 0.0026341478587642575 passes |

Straight instability is driven by stricter decay and padding changes; circular
exceeds the delta gate and cannot claim legacy convergence; Y exceeds the delta
gate under padding. Coupler and MMI deltas are within 0.02, but these are stable
rejections. Coupler independently fails convergence.

Each fix4 absolute-metrics plot now renders desired-mode purity with an
accepted `[0.95,1.0]` band, a visible upper cap at `1.0`, and red `x` markers
for superunit/unusable points. Thus a purity above one cannot visually resemble
a passing high-purity result. The five changed plots and unchanged five delta
plots are covered by the rebuilt 416-file fix4 campaign manifest.

## Independent comparison rulings

Every load-bearing WP-05 comparison is non-equivalent, so the numerical
difference is `null/not_applicable`, not zero and not an uncomputed pass.

| WP-08 vs comparison | Principal mismatch | Ruling | Numerical difference |
| --- | --- | --- | --- |
| circular vs WP-05 BEND-01 | 4 um/1 um circular, eps 4/2.0736, 1.55 um, 2D Ez/PML versus 40/50 um partial-Euler, 0.7/0.68 um, SiN/SiO2, 0.85 um and different model/metric | reject non-equivalent | null/not_applicable |
| coupler vs WP-05 DC-01 | incomplete single-input/two-guide normalization versus canonical modal S parameters; materials and dimensional model differ | reject non-equivalent | null/not_applicable |
| Y vs WP-05 YJ-01 | ideal smooth 2D branches versus unavailable fabricated 3D spline/throat/source convention | reject non-equivalent | null/not_applicable |
| 1x2 MMI vs WP-05 MMI-01 | 8×4 um 1x2 scalar-Ez versus 11.15×4.9 um optimized 1x4 3D Si/GaN/SiO2 with different ports | reject non-equivalent | null/not_applicable |
| Windows Notes7 1B/1C/1D/2A | eigenmode/coupled-mode objects, not completed finite scattering | reject non-equivalent | null/not_applicable |
| Windows Notes7 Experiment 2B | completed finite-scattering artifact absent; experiment remains planned | absent/planned | null/not_applicable |

The final comparison JSON hashes 14 inspected inputs and records the executed
`find` and `sha256sum` commands, stdout, stderr, and exit codes. No manifest-
named file existed in the mounted target directories; that empty result is
recorded rather than assigned an invented hash.

## Backend and tooling defects

| Defect | Evidence/consequence | Disposition |
| --- | --- | --- |
| Modal/eigenmode amplitude squares used as physical total transmission and power accounting | could report apparently conserved or superunit physical totals while monitor flux disagreed | corrected: physical totals use reference/input/output monitor flux; modal values remain diagnostics |
| Device/reference path termination mismatch | device polygons ended at ±8 while the reference continued to PML | corrected by extending typed port leads to the inner PML; remaining discrepancy still rejects straight |
| Unphysical purity and signed residual masking | purity could exceed one; negative residual became zero “unmonitored loss” | corrected with `mode_purity_usable`, separate positive missing power/overshoot, and preserved signed residual |
| Multi-output purity used only the largest arm | splitter desired content was a split fraction, not all desired outputs | corrected to sum selected modes across forward output ports and serialize per-output powers |
| Observed field-decay evidence absent | backend passed a stop target but discarded the attained ratio | corrected and gated; zero-history/zero-window semantics now match Meep with finite ratio 0 |
| Passive-left return detection classified orthogonal bend output as return | original Task 4 produced eight circular failures (`requires at least one forward output port`) | corrected: only the exactly opposing normal is a return channel; orthogonal output is forward |
| Coupler output reporting included passive-left in the named forward split | phase/split could describe the wrong port set | corrected: named bar/cross forward metrics explicitly exclude passive-left |
| Captured-log/execution/manifest/dedup/lineage defects | assemblies could overwrite execution metadata or imply a new producer for an old fingerprint; corrupt/incomplete bundles could be reused | corrected through immutable execution history, native captured logs, strict hashes/bytes/identity, producer-vs-aggregation IDs, corrupt-destination stop, and explicit missing/unverified lineage |

These fixes improve tooling trustworthiness. They do not retroactively qualify
the physical devices.

## Failed and superseded evidence

All exact paths and status/failure classes are in
[`evidence-inventory.csv`](qualification/wp08/evidence-inventory.csv). Key
audit items are:

- Preliminary UCX/MPI infrastructure failures: the ten exact files
  originally at `/tmp/maxwell-wp07-results/01-straight-reference.solve.json`
  through `/tmp/maxwell-wp07-results/10-mmi-splitter.solve.json`. Exact bytes
  are now durably archived under
  `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/wp07-preliminary-mpi-ucx-failures`;
  its manifest and the tracked preliminary-failures CSV preserve each original
  path, permanent path, byte count, and SHA-256. The originals remain visible
  and were not hidden or rewritten. Each exited 15 before simulation because
  UCX could not bind a sandbox Unix socket and MPI failed in
  `MPIDI_UCX_init_world`.
- Straight history:
  `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/straight-normalization-initial`,
  `straight-normalization-attempt-2`, `straight-normalization-corrected`,
  `straight-normalization-flux-diagnosis`, and
  `straight-screening-port-leads`; these preserve the missing-PYTHONPATH,
  modal-accounting, raw-flux, and path-equivalence stages.
- Original sine rejection is serialized in
  `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening-final-captured-logs/run-summary.json`.
- Superseded coupler/provenance roots:
  `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening`
  (abrupt three-port geometry), `multioutput-screening-fix1`, and the current
  strict `multioutput-screening-fix2`.
- Original Task 4 eight-failure root:
  `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign`;
  the exact summary is
  `campaign-summary-d0088616201375a72b7d.json`, which machine-counts 32
  rejected and 8 failed records. The eight circular conditions—`baseline`,
  `pml_low`, `pml_high`, `padding_low`, `padding_high`, `decay_stricter`,
  `toward_device_0.5um`, and `away_from_device_0.5um`—and their exact captured
  log paths/bytes/SHA-256 values are in `historical-task4-failures.csv`;
  corrected but superseded assemblies are `sensitivity-campaign-fix1`,
  `sensitivity-campaign-fix2`, and `sensitivity-campaign-fix3`. Fix4 alone is
  authoritative.

## Unresolved central limitations

- The finest straight screen still fails the residual gate and has superunit,
  unusable purity; the precise monitor/eigenmode discrepancy is not isolated.
- No physically equivalent straight normalization exists for the conventional
  two-guide coupler, and no complete four-input/four-output S matrix was run.
- Exact legacy straight lineage is absent; circular legacy lineage is present
  but unverified under the strict producer schema.
- Euler R10/R14/R18 domains were rounded to different cell-aligned extents, so
  its apparently small drift includes unresolved domain/cell-alignment
  sensitivity and is not a pure resolution result.
- Residual/purity gaps remain across every candidate; Y also misses imbalance,
  and the coupler misses drift/reference equivalence.
- No WP-05 case is physically equivalent to these finite devices, so no
  literature-model numerical difference is valid.
- Windows Notes7 finite-scattering Experiment 2B remains planned/absent.
- The models remain ideal 2D scalar Ez with ideal materials; fabrication and
  equivalent 3D polarization/material comparisons are not established.

## Recommended next experiments

Do not relax thresholds.

1. Run a new 90-degree linear-curvature Euler candidate with terminal radius
   **5 um**, terminal curvature **0.2/um**, and length **5π =
   15.707963267948966 um**. The repository path implementation gives endpoint
   `(12.250536886240399, 6.884158589050328) um` and terminal tangent `(0,1)`.
   Use input lead `(-8,0)->(0,0)` and vertical output lead
   `(12.250536886240399,6.884158589050328)->(12.250536886240399,12.884158589050328)`.
2. Retain the separately named smooth S candidate at **L=12 um, offset=2 um,
   Rmin=12 um** for a sensitivity/normalization rerun; do not relabel it as the
   original sine geometry.
3. For the conventional coupler, build a two-guide-equivalent normalization
   cross-section, excite every input channel, and assemble the full 4×4 modal S
   matrix before optimizing gap or interaction length.
4. For the Y, define a fabricated throat/split topology and verify exact
   upper/lower port, monitor, and fabricated-geometry symmetry before rerun.
5. Optimize MMI geometry only after monitor-flux normalization/accounting and
   residual/purity closure; its near-perfect balance is not an optimization
   license by itself.

## Permanent artifacts and plots

Final permanent screening roots:

- straight: `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/straight-screening-final-modal-accounting`;
- bends: `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening-final-captured-logs`;
- multi-output: `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2`;
- sensitivity: `/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4`.

Each exact retained result bundle path and manifest is in the grid/sensitivity
tables. Bulk `fields.npz` arrays remain only in those roots. The exact plot
inventory was existence-checked path by path and contains:

- 42 retained R10/R14/R18 field/permittivity plots;
- 6 produced convergence plots (three bends and three multi-output cases;
  Task 1 produced no straight convergence PNG);
- 2 bend/multi-output geometry-audit plots;
- all 40 final fix4 per-condition geometry plots;
- all 5 fix4 absolute-metric and all 5 fix4 delta plots.

The exact 100 literal paths are the rows of
[`plot-inventory.csv`](qualification/wp08/plot-inventory.csv); the same rows
are embedded in the normative JSON. The fix4 campaign manifest
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4/campaign-manifest-b480b110cfc76712f142.json`
covers 416 files with byte counts and SHA-256 hashes.

## Reproduction and environment

Branch: `feature/wp-08-qualification`. Tasks 1–4 were handed to this assembly
at exact base `77bad58682c5c7aba74643ef243138f3c0a38b4f`; the Task 5 commit is the
commit containing this report and is identified in its implementer handoff.
Runtime recorded by fix4: Python `3.11.15`, Meep `1.34.0`, MPICH `4.3.2`,
NumPy `2.4.6`; interpreter
`/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python3.11`.

From the repository root, exact campaign commands were:

```bash
RESULT_ROOT=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/straight-screening-final-modal-accounting
MPLCONFIGDIR="$RESULT_ROOT/matplotlib" PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_straight_screening.py --output "$RESULT_ROOT"

MPLCONFIGDIR=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening-final-captured-logs/matplotlib \
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_bend_screening.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/bend-screening-final-captured-logs

PYTHONDONTWRITEBYTECODE=1 \
MPLCONFIGDIR=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/mplconfig-task3-fix2 \
PYTHONPATH=/home/guoba/projects/summer-research/.worktrees/wp08-qualification/notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_multioutput_screening.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2

PYTHONDONTWRITEBYTECODE=1 \
MPLCONFIGDIR=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/mplconfig-task3-fix2 \
PYTHONPATH=/home/guoba/projects/summer-research/.worktrees/wp08-qualification/notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_multioutput_screening.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2 --reuse-existing

PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 \
MPLCONFIGDIR=/tmp/wp08-fix4-mpl \
  .environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4
```

The two multi-output commands above retain the exact historical worktree
invocation. From any checkout root of this commit, their repo-root-relative
replay equivalents are:

```bash
PYTHONDONTWRITEBYTECODE=1 \
MPLCONFIGDIR=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/mplconfig-task3-fix2 \
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_multioutput_screening.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2

PYTHONDONTWRITEBYTECODE=1 \
MPLCONFIGDIR=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/mplconfig-task3-fix2 \
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  .environments/maxwell-device/bin/python scripts/run_wp08_multioutput_screening.py \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/multioutput-screening-fix2 --reuse-existing
```

The final fix4 command exited 0 and reported `Elapsed run time = 285.8993 s`.
Task 5 did not rerun physics. It assembled and checked the tracked tables with:

```bash
PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python \
  scripts/assemble_wp08_qualification_report.py
PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python \
  scripts/assemble_wp08_qualification_report.py --check
```

Focused validation is restricted to `tests/maxwell_device/test_wp08_*.py` and
the exact result is recorded in the Task 5 implementer report. No unrestricted
repository-wide pytest was run.

## Final v3 reproducibility appendix

Authoritative command/root:

```bash
env MPLCONFIGDIR=/tmp/wp08-mpl-final-v3 PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-final-full-cell-v3
```

It exited `0` with `Elapsed run time = 281.5389 s`. The literal focused and
configured-artifact command is recorded in the Task 4 final v3 appendix; its
output was `82 passed in 10.80s`. The report base is `388e6ac`, the immutable
artifact producer is clean commit `85120c26e61895e65a813f7df419c608980ec094`,
and the separate report/table commit is the final repository HEAD delivered
with this report. No prior result root was overwritten and no threshold or
qualification rule changed.
