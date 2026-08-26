# WP-08D Directional-Coupler Qualification Design

## Purpose and fixed scope

WP-08D will qualify one two-dimensional 50:50 directional-coupler
beamsplitter, or publish an honest source-pinned rejection. Work starts exactly
from commit `b087b60d25f7b03df32a5f01bf76b634d4147372` on branch
`feature/wp-08d-directional-coupler` in the isolated worktree
`/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler`.
All new permanent numerical evidence is append-only below
`/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler`.

The device remains a two-dimensional scalar-`Ez` model at wavelength
`1.55 um`, with core index `2.0` (`epsilon = 4.0`), cladding index `1.44`
(`epsilon = 2.0736`), the original `0.66 um` guide width, and the established
band-1 source. The original `0.30 um` guide height is explicitly deferred to
the three-dimensional WP-09 model and is not represented or approximated in
WP-08D's two-dimensional scalar geometry.
It reuses the qualified WP-08B curvature-continuous quintic S-bend family for
mirrored approach and departure transitions. WP-08D does not alter the
qualified WP-08B S-bend, existing code or evidence before approval, or any
WP-08/WP-08B/WP-08C permanent result. Y-junctions, MMIs, unrelated geometry,
and three-dimensional cases are outside scope under every outcome.

## Approaches considered

Three screening strategies were considered:

1. A full three-factor Cartesian sweep is simple but spends many R10 solves
   far from a 50:50 crossing and is therefore rejected as unnecessarily
   expensive.
2. A separate supermode or coupled-mode estimator could reduce finite-device
   solves, but it adds another numerical model and an equivalence argument that
   this work package does not need.
3. The selected strategy uses direct finite-device R10 simulations in exactly
   two deterministic screening rounds: a broad gap/length screen followed by
   one capped final round that jointly refines gap, coupling length, and
   transition length around the best observed 50:50 crossing basin. It keeps
   all selection evidence in the same physical model while bounding the
   number of solves.

## Device and port design

The coupler has two separated left access leads, two mirrored approach
transitions, a straight parallel coupling section, two mirrored departure
transitions, and two separated right leads. The left and right access-guide
centre separation is fixed at `5.06 um`. With `0.66 um` guides this preserves
the conventional WP-08 coupler's `4.4 um` separated-access edge clearance
while centring the `0.4 um`-gap transition on the qualified WP-08B `2 um`
offset. For guide width `w = 0.66 um` and coupling gap `g`, each transition
offset is derived, not independently tuned:

`offset = (5.06 um - (w + g)) / 2`.

Each approach/departure is the same quintic centerline used by the qualified
WP-08B S-bend, mirrored as required. Every generated transition is sampled at
the WP-08B qualified density or finer and must pass the same endpoint,
tangent, connectivity, curvature, and `Rmin >= 12 um` audit with
`1e-6 um` geometric tolerance. A proposed point that violates the radius or
connectivity audit is invalid without a solve; the grid is never widened into
a different transition family to rescue it.

All four physical ports are explicit:

- `active_left`: the driven guide, with incident power and reflected outward
  power reported separately;
- `passive_left`: the unexcited guide's left-facing outward return port;
- `bar_right`: the driven-guide forward output;
- `cross_right`: the coupled-guide forward output.

Every port lies on a uniform separated lead, has an outward tangent and signed
physical flux convention, and is sufficiently separated from the transition,
lead end, and PML for the geometry/monitor audit. The source/reference
simulation contains both separated access guides, the same materials,
cross-section, cell height, boundaries, source plane, and monitor plane as the
device input region. This replaces the known non-equivalent isolated-guide
normalization of the rejected WP-08 coupler. Reference equivalence and the
negligible excitation assumption at the passive reference guide are recorded
and fail closed if they cannot be demonstrated.

The fixed physical cell is derived from the largest screened geometry and is
used unchanged for all R10 screening records so candidates differ only in the
three declared geometry factors and their dependent path coordinates. The
selected candidate then has one fixed physical parent and fixed cell for
official R10/R14/R18 convergence. Cell dimensions must be exactly
representable at all three resolutions.

## Physical power and modal ledgers

Signed physical monitor flux is authoritative for power conservation,
transmission, return power, and imbalance. With every quantity normalized by
raw incident power:

`P_out = P_reflected + P_passive_left + P_bar + P_cross`

`signed_residual = 1 - P_out`

`forward_transmission = P_bar + P_cross`

`imbalance = abs(P_bar - P_cross) / (P_bar + P_cross)`.

All operands must be finite. Each outward contribution must be nonnegative
within the existing physical-flux validity policy, and the imbalance
denominator must be positive. The result preserves the signed residual,
positive missing power, positive overshoot, every raw port flux, and all
normalization operands. Nothing is clipped or silently replaced by zero.
`No transmission overshoot` means both `forward_transmission <= 1.0` and
`P_out <= 1.0`; any positive raw overshoot rejects the record even if the
absolute residual would otherwise pass.

The corrected WP-08C modal extraction is run and retained separately at all
four physical ports with each port's true outward direction. For every
configured band it retains forward/outward and backward/inward complex
amplitudes, raw powers, classification, group velocity, wavevector metadata,
dominant wavevector, and coefficient-array direction indices. At each right
output, search bands form a nonempty contiguous range containing source band
1. Every configured right-output band must be classified exactly once;
propagating bands require complete finite coefficient and propagation
metadata; evanescent results remain in the ledger but do not enter purity
denominators.

The `active_left` and `passive_left` modal records likewise preserve their
forward/backward amplitudes, powers, classifications, propagation metadata,
and coverage diagnostics.
Left-port modal completeness, purity, and coverage are diagnostic evidence
only: they do not enter qualification, candidate ranking, convergence, or
sensitivity gates. Signed physical flux at both left ports remains mandatory
and authoritative for four-port power accounting.

At each desired right output `p`:

`purity[p] = desired_forward_modal_power[p] / forward_modal_total[p]`,

where the denominator sums every forward propagating mode in the configured
search. Aggregate purity is the sum of desired forward modal power at
`bar_right` and `cross_right` divided by their summed forward modal totals.
Backward and evanescent powers never enter a purity denominator. Modal net
flux, signed monitor flux, modal coverage fraction, unrepresented flux, and
the labelled raw legacy desired-mode/signed-flux ratio are retained for every
port. Search incompleteness, inconsistent coverage, a missing desired band,
non-finite or negative operands, a non-positive denominator, or a ratio
outside `[0, 1]` makes purity unusable. Per-output and aggregate purity gates,
complete search, and mathematically consistent modal coverage apply to
`bar_right` and `cross_right` only. Reflected and passive-left power remain
fully represented by required signed physical flux and preserved diagnostic
modal records without turning a left-port modal diagnostic into a gate.

## Fixed qualification gates

The following limits are literal, evaluated on raw unrounded values, and will
not be loosened:

- `abs(signed_residual) <= 0.02` at every official resolution;
- R14-to-R18 forward-transmission drift `<= 0.02`;
- every declared sensitivity change `<= 0.02` and every sensitivity record
  also passes all absolute gates;
- corrected purity at each desired right output `>= 0.95`;
- corrected aggregate desired-output purity `>= 0.95`;
- normalized `bar_right`/`cross_right` imbalance `<= 0.02`;
- no forward-transmission or total-outgoing-power overshoot;
- complete clean source-pinned lineage, reference equivalence, four-port
  signed physical-flux accounting, and right-output mode-search completeness
  and modal coverage.

The established terminal field-decay target `<= 0.001`, finite backend
outputs, exact geometry audit, and monitor/PML clearance are run-validity
requirements. A failed or incomplete solve never counts as a gate pass. Values
equal to a threshold pass; reported or compared values are never rounded
before classification.

## Exactly two R10 screening rounds and deterministic selection

### Stage 0: fail-closed preflight

Before a physical solve, focused tests cover geometry generation, the four
port roles/signs, two-guide reference equivalence, power accounting, the
WP-08C modal ledger on positive and negative port normals, source identity,
campaign structural diffs, selection, and stop conditions. Geometry preflight
serializes transition endpoints and tangents, all joins, minimum radii,
parallel length and gap, guide overlap/separation, lead uniformity, monitor
clearances, PML clearances, cell alignment, and port/modal directions.

### Round 1: broad screen

At R10, hold transition length at `12 um` and simulate the deterministic
Cartesian grid:

- gaps: `0.2`, `0.4`, `0.6 um`;
- parallel coupling lengths: `2`, `4`, `6`, `8`, `10 um`.

This is at most 15 solves. Every record is labelled broad screening, not
convergence or qualification. A point may seed local refinement only when its
geometry, source/reference lineage, solver completion, four-port accounting,
right-output modal search/coverage, residual, purity, and no-overshoot
requirements are valid. Imbalance is not waived: a broad point above `0.02`
is still rejected, but two valid neighboring lengths whose signed split error
`P_bar - P_cross` brackets zero may define a local 50:50 crossing basin. Rank
valid basins by the smallest endpoint imbalance, then smaller absolute
residual, higher minimum right-output purity, higher aggregate purity, higher
forward transmission, and lexicographically smaller `(gap, coupling_length)`.
Only the first basin seeds Round 2. If no valid sign-changing bracket exists,
Round 2 is recorded as `not_run_no_valid_broad_bracket` and screening rejects.

### Round 2: combined final refinement

Linearly interpolate the zero of the raw signed split error in the selected
Round 1 basin. Construct one local three-factor design at R10:

- gap values are the basin gap and its immediate `+/-0.1 um` neighbors,
  bounded to `[0.2, 0.6] um`;
- coupling lengths are the nearest `0.5 um` value to the interpolated crossing
  and its immediate `+/-0.5 um` neighbors;
- transition lengths are `12`, `14`, and `16 um`.

The final-round schedule uses all nine local gap/length combinations at
`12 um`, then the centre plus four axial gap/length neighbors at each of
`14 um` and `16 um`. This is at most 19 generated points. Deduplicate any
point already solved in Round 1, and enforce a hard cap of 25 additional R10
solver invocations, including infrastructure retries. A failed solve may be
retried only for a documented infrastructure failure; a
completed physical rejection is never retried. No third screening round,
uncapped expansion, extra gap, extra coupling length, or extra transition
length is allowed.

If no Round 2 point passes every fixed R10 gate, WP-08D stops with a documented
screening rejection. A near miss is not promoted and does not receive
convergence.

Exactly one finalist is chosen from all physically valid R10 records that pass
every fixed absolute gate. The deterministic ordering is: smallest raw
imbalance, smallest absolute signed residual, highest minimum of the two
output purities, highest aggregate purity, highest forward transmission,
shortest transition length, shortest coupling length, then largest gap. The
campaign summary records every candidate, exclusion reason, score operand,
tie-break, and the unique selected parent. If no record passes, the official
convergence and sensitivity stages are marked `not_run_screen_rejected`.

## Official convergence and conditional sensitivity

Only the selected finalist receives official R10, R14, and R18 runs. Their
canonical parent records must be identical after removing only
`solver.resolution`; geometry, cell, materials, source/reference, port and
monitor positions, configured modal search, PML, padding, stopping condition,
and every other physical field remain equal. Each resolution independently
passes every absolute gate and run-validity check. R14-to-R18
forward-transmission drift is calculated from raw values and must be
`<= 0.02`. Any failure rejects the candidate and prevents sensitivity.

Only a convergence-passing R18 parent receives one-factor-at-a-time
sensitivity runs:

- PML thickness: baseline `1.0 um`, variants `0.75` and `1.25 um`, changing
  only PML and the consequent total cell dimensions;
- non-PML padding: baseline `1.5 um`, variants `1.25` and `1.75 um`, changing
  only padding and the consequent total cell dimensions;
- monitor position: all four port planes move together by `+0.25 um` toward
  the device and `-0.25 um` away from the device on their same uniform leads,
  changing no geometry or cell field.

Each variant declares the unchanged R18 parent fingerprint, the single factor,
parent and variant values, and an exact structural diff containing only the
allowed factor and documented dependent cell changes. The sensitivity vector
is declared before execution and contains forward transmission, total outgoing
power, signed residual, active reflection, passive-left return, `bar_right`
and `cross_right` normalized powers and split fractions, imbalance, each
right-output purity, aggregate purity, and the two right-output modal coverage
fractions. For every finite scalar `m`,
`abs(m_variant - m_parent) <= 0.02`. Missing, non-finite, or unusable values
fail. Left-port modal values and raw output phase difference are preserved as
diagnostics but are not redefined as dimensionless `0.02` gates.

## Source identity, evidence, and rejection policy

Every solve is produced from a clean commit descended from the required base.
The source identity includes the clean producer commit, per-file solver-source
hashes and digest, canonical physical parent, two-guide reference, materials,
geometry, all four ports, source, configured modal searches, boundaries,
stopping condition, environment and solver versions, exact command, and
physical cell. Every run has a unique fingerprint and declares its screening
stage or its unchanged convergence/sensitivity parent. A dirty producer,
source mismatch, stale summary, corrupt manifest, reused bundle with different
identity, unapproved structural difference, or incomplete four-port evidence
fails closed before further simulation or publication.

Permanent evidence contains canonical inputs, reference and device results,
raw flux and modal ledgers, geometry/reference/monitor audits, fields, plots,
native solver logs, execution histories, selection records, campaign
manifests, file hashes, focused-test logs, and a final machine-readable
qualification decision. Screening, convergence, sensitivity, failed, and
not-run stages are distinguished. Existing worktrees and evidence are never
rewritten. A failed best candidate remains a documented rejection; WP-08D
does not switch topology or relax a gate.

## Proposed verification design

Implementation will use red-green-refactor with focused pytest selections
only. No unrestricted repository-wide pytest and no unrelated dependency
installation are permitted. The focused verification matrix is:

- case/geometry tests: exact `0.66 um` width, explicit absence of a modeled
  `0.30 um` height, materials, wavelength, polarization, factor
  grids, mirrored WP-08B quintic transitions, `Rmin`, joins, separation,
  fixed-cell alignment, four ports, and monitor/PML clearance;
- reference/accounting tests: two-guide reference equivalence, active
  incident/reflection separation, passive-left return, both right outputs,
  signed residual, raw overshoot, no clipping, and invalid/non-finite flux;
- modal tests: both normal signs, contiguous multi-band searches, every
  propagating/evanescent classification, forward/backward operands,
  right-output coverage and corrected purity gates, preserved diagnostic-only
  left-port modal records, and preservation of the legacy raw diagnostic;
- campaign tests: exactly two R10 rounds, the exact broad grid, combined local
  gap/length/transition design, deduplication, the hard 25-additional-solve
  cap, deterministic finalist selection, no finalist on any R10 gate failure,
  exactly one R10/R14/R18 triplet, and no sensitivity before convergence
  passes;
- lineage/sensitivity tests: resolution-only convergence diffs, exact OFAT
  diffs, all declared sensitivity deltas, source cleanliness and digest
  checks, immutable bundle reuse, manifests, hashes, and honest not-run or
  rejection classifications;
- final audit: rerun every touched focused test file in the pinned
  Maxwell-device environment, validate every selected manifest and hash,
  assemble the report independently from permanent evidence, run
  `git diff --check`, confirm the producer worktree was clean during every
  published solve, and confirm no pre-existing worktree or evidence path was
  modified.

Qualification is reported only if the one selected candidate passes R10,
R14, R18, drift, all six sensitivity variants, every absolute gate, complete
four-port signed-flux lineage, and both right-output modal-coverage gates.
Otherwise the final deliverable is an explicit rejection naming each failed
gate and every stage not run.
