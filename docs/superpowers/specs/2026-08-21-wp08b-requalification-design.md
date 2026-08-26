# WP-08B Requalification Design

## Purpose

WP-08B must produce at least one qualified two-dimensional single-waveguide
bend and one qualified two-dimensional beamsplitter before WP-09. It starts
from commit `fad2ca4b8ce079fb721eeea3652837ef2768f743`, preserves all WP-08
evidence, retains every documented numerical gate, and writes new immutable
evidence below
`/home/guoba/projects/summer-research/maxwell-results/wp08b-requalification`.

Directional-coupler and MMI candidates are frozen. Three-dimensional solves
are outside this work package.

## Fixed acceptance policy

The prospective gates remain unchanged:

- absolute signed monitor-flux power-balance residual `<= 0.02`;
- total transmission `<= 1.02`, with any outgoing-power or transmission
  overshoot serialized explicitly and never clipped;
- R14-to-R18 total-transmission drift `<= 0.02`;
- observed field-decay ratio `<= 0.001`;
- desired-mode purity must be usable, lie in `[0, 1]`, and be `>= 0.95`;
- each symmetric Y-junction output must separately have usable desired-mode
  purity in `[0, 1]` and be `>= 0.95`; aggregate Y-junction purity is reported
  in addition and cannot substitute for either per-output gate;
- symmetric Y-junction normalized output imbalance `<= 0.02`;
- every absolute sensitivity metric and split-ratio delta `<= 0.02`.

A case is rejected as soon as geometry, source identity, power accounting, or
purity fails. Rejected cases do not receive sensitivity runs. A stable
rejection is never promoted to qualification.

## Source and result identity

Each physical candidate has one source-pinned parent identity containing the
clean producer commit, solver-source digest, canonical physical source,
materials, geometry, ports, boundaries, stopping condition, and physical cell.
Each numerical run has its own fingerprint and declares its parent identity.

For R10/R14/R18 convergence records, the canonical records must be identical
after removing only the active grid resolution. Physical geometry, physical
cell dimensions, source, PML, padding, port positions, monitor definitions,
and all other physical parameters must compare equal. The code rejects the
campaign before solving if any additional field differs.

Sensitivity records use one-factor-at-a-time variants of the accepted R18
parent baseline. PML sensitivity may change PML thickness and consequent total
cell size. Padding sensitivity may change padding and consequent total cell
size. Port sensitivity may move only the monitor/eigenmode plane along the
same uniform lead. Geometry, source, materials, lead dimensions, lead
cross-section, and all other physical parameters remain unchanged. Each
variant records the unchanged parent fingerprint, condition name, changed
parameter, parent value, variant value, and an exact structural diff. The
structural diff must contain only the allowed parameter and its documented
dependent cell-size changes; all other physical and source fields remain
equal.

## Staged campaign

### 1. Lineage and campaign gates

Add reusable identity validation for convergence and sensitivity campaigns.
Add a preflight decision that prevents sensitivity execution unless the parent
case passes geometry, verified source lineage, power accounting, decay,
purity, convergence, and device-specific checks. Focused regression tests
precede any backend correction discovered during this work.

### 2. Smooth S-bend

Use the fixed smooth S-bend with length `12 um`, offset `2 um`, and declared
minimum radius `12 um`. Audit centerline continuity, fixed cell dimensions,
input/output port positions and outward directions, forward-mode definitions,
and modal decomposition. Calculate the actual minimum radius from the sampled
centerline and require `Rmin >= 12 um` within a documented numerical tolerance;
the audit must serialize the tolerance, sampled curvature extrema, and the
resulting radius. Improve output purity through physically justified geometry
sampling, lead, port, source, or mode-definition corrections without changing
gates or the requested physical bend dimensions.

After preflight, run R10/R14/R18. Only if the candidate passes all screening
and convergence requirements, run one-factor-at-a-time PML, padding, and port
position sensitivities from the R18 baseline.

### 3. Symmetric Y-junction

Construct a connected input throat that overlaps or joins both smooth mirrored
branches without a material gap. Audit throat connectivity, mirror symmetry,
branch smoothness, both output outward directions, mode definitions, and fixed
cell dimensions. Measure signed power residual, total transmission, aggregate
desired-mode purity across both outputs, desired-mode purity separately at
each output, individual output powers, normalized imbalance, and output phase.
Each output must independently pass the fixed `0.95` purity floor.

After preflight, run R10/R14/R18. Only if geometry, lineage, power accounting,
purity, imbalance, and convergence pass, run one-factor-at-a-time PML, padding,
and port position sensitivities from the R18 baseline.

### 4. Linear-curvature Euler bend

Implement the recommended linear-curvature Euler centerline only after the
S-bend and Y-junction stages. Its terminal radius is exactly `5 um`, terminal
curvature is exactly `0.2 / um`, and centerline length is exactly `5*pi um`.
Use one fixed, explicitly aligned physical cell whose dimensions are exactly
representable at R10, R14, and R18. Audit endpoint positions, endpoint
tangents, the linear curvature law from zero to `0.2 / um`, port directions,
and mode definitions. Apply the same screening, convergence, and conditional
sensitivity process. If the S-bend fails qualification, this Euler candidate
is the required fallback bend and must complete its qualification campaign;
if the S-bend qualifies, Euler remains lower priority.

## Evidence and reporting

Every solve bundle contains canonical input, result, fields, plots, native
solver log, run metadata, source identity, run fingerprint, parent identity,
and a manifest with file hashes. Execution histories and campaign manifests
are append-only. Existing WP-08 roots and tracked WP-08 evidence remain
unchanged.

The final WP-08B report and machine-readable tables provide:

- qualified and rejected cases with exact failed or passed gates;
- exact permanent result and plot paths;
- field, geometry-audit, convergence, and sensitivity plots;
- the complete convergence equality audit and sensitivity structural diff;
- explicit signed residual, missing power, and overshoot values;
- exact commands, environment, clean commit, solver digest, and manifests;
- recommended WP-09 bend and beamsplitter candidates, limited to qualified
  cases.

## Verification strategy

Use focused pytest selections only; unrestricted repository-wide pytest is
forbidden. New behavior follows red-green-refactor tests. Before each expensive
stage, run case checks and identity preflight. Before final reporting, validate
every manifest and hash, rerun all touched focused test files, audit the clean
Git diff, and independently assemble the final report from permanent evidence.
