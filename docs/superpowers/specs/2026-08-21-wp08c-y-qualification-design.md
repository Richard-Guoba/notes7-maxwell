# WP-08C Symmetric Y-Junction Qualification Design

## Purpose

WP-08C will qualify one two-dimensional symmetric Y-junction beamsplitter, or
produce a documented rejection proving that the candidate is unsuitable. The
work starts exactly from commit
`a6522c54b7879cecaf20f456395b296fdcfca598` on the isolated branch
`feature/wp-08c-y-qualification`. It must not change the fixed numerical gates,
the already-qualified smooth S-bend, or any WP-08/WP-08B evidence.

All new permanent numerical evidence is append-only below
`/home/guoba/projects/summer-research/maxwell-results/wp08c-y-qualification`.
Directional couplers, MMIs, three-dimensional work, and changes to the
qualified S-bend are outside WP-08C under every outcome. If the complete
investigation proves the symmetric Y-junction unsuitable, WP-08C will only
document that failure and recommend whether a separately authorized follow-on
study is warranted; it will not begin that study.

## Fixed acceptance policy

WP-08C retains these fail-closed limits without rounding, clipping, or
tolerance changes:

- absolute signed physical-monitor-flux power residual `<= 0.02` at R10, R14,
  and R18;
- R14-to-R18 total-transmission drift `<= 0.02`;
- every sensitivity metric and split-ratio change `<= 0.02`;
- desired-mode purity at each output `>= 0.95`;
- aggregate desired-mode purity `>= 0.95`;
- normalized forward-output imbalance `<= 0.02`, calculated exactly as
  `abs(F_upper - F_lower) / (F_upper + F_lower)`, where `F_upper` and
  `F_lower` are the positive outward signed physical monitor fluxes; a
  non-finite or non-positive denominator is rejected;
- the existing field-decay, transmission-overshoot, source-identity, geometry,
  and backend-acceptance requirements inherited from WP-08B.

The official R10/R14/R18 sequence is forbidden until geometry, source,
monitor, mode-search, modal-ledger, and metric preflight pass. Sensitivity is
forbidden until every convergence record and the R14-to-R18 drift pass.

## Modal ledger and purity definition

The configured output-port mode search is a contiguous inclusive band range.
The desired mode is the source band and must be present in that range. For each
output port and every band in the configured search, the solver records:

- band index;
- forward complex amplitude and raw forward power `abs(alpha_forward)**2`;
- backward complex amplitude and raw backward power
  `abs(alpha_backward)**2`;
- group velocity, solved wavevector, and dominant wavevector metadata used to
  establish that the returned entry is propagating;
- the monitor orientation and the coefficient-array direction indices.

No backward or evanescent contribution enters a purity denominator. For output
port `p`, define:

`forward_modal_total[p] = sum(forward power of every calculated propagating band in the configured search at p)`

`desired_forward_modal_power[p] = forward power of the desired band at p`

`per_output_purity[p] = desired_forward_modal_power[p] / forward_modal_total[p]`

Across all forward output ports, define:

`aggregate_purity = sum(desired_forward_modal_power[p]) / sum(forward_modal_total[p])`

The calculation rejects purity qualification rather than returning a usable
purity when any numerator or denominator is non-finite or negative, a
denominator is zero, the desired band is absent, a calculated propagating band
is omitted, or the resulting ratio is outside `[0, 1]`. Values are never
clipped. Raw amplitudes, powers, sums, ratios, and invalidity reasons remain in
the result record.

## Search completeness and modal coverage

Mode-search completeness is evaluated separately at each output. It requires:

- a nonempty contiguous configured band range;
- one explicit classification for every configured band: propagating or
  evanescent/non-propagating;
- one returned coefficient pair and one complete set of finite group-velocity
  and wavevector metadata for every band classified as propagating;
- retention of every explicitly classified evanescent/non-propagating search
  result while excluding it from both purity numerator and denominator;
- no unclassified, missing, duplicate, extra, or direction-ambiguous entry;
- the desired band to be present;
- the same configured search and classification rules at the mirrored upper
  and lower ports.

If the backend cannot classify every configured band, or cannot calculate the
coefficients and metadata of every band classified as propagating, the search
is incomplete and purity is unusable. The result preserves backend warnings,
failures, evanescent classifications, and the partial ledger. WP-08C does not
silently drop a band, reinterpret an evanescent result as propagating, or
shrink the configured search.

For each output, the report distinguishes:

- `forward_modal_total`;
- `backward_modal_total`;
- `modal_net_flux = forward_modal_total - backward_modal_total`;
- outward signed physical monitor flux;
- modal coverage fraction `modal_net_flux / signed_monitor_flux`;
- unrepresented signed monitor flux
  `signed_monitor_flux - modal_net_flux`.

Coverage is consistent only when all terms are finite, the outgoing signed
monitor flux is positive, both modal totals are nonnegative, modal net flux is
nonnegative, modal net flux does not exceed signed monitor flux, and the
coverage fraction lies in `[0, 1]`. Coverage outside this mathematical range,
missing coverage evidence, or different mode-search semantics between the two
outputs makes purity unusable. The signed monitor flux remains authoritative
for total transmission, imbalance, and power residual; modal coverage does not
replace it.

For historical comparison only, each output and the aggregate record retain
the labelled diagnostic
`legacy_forward_mode_over_signed_flux_ratio`. It is the former forward
desired-mode power divided by signed physical monitor flux. It is raw,
unclipped, excluded from acceptance, and may exceed one.

## Investigation order

### 1. Metric root-cause investigation

Reproduce the WP-08B superunit result from immutable evidence and trace every
operand. Add focused regression tests before changing production code. The
tests cover forward and backward direction indexing on both monitor signs,
multiple propagating bands, aggregate and per-output denominators, legacy raw
ratio preservation, modal coverage, incomplete search, missing desired mode,
zero denominator, non-finite values, and out-of-range results.

The metric change must preserve the existing signed-flux transmission and
residual calculation. No geometry changes are permitted in this stage.

### 2. R10 residual diagnostics and geometry preflight

After metric tests pass, audit and serialize the existing Y-junction geometry
and monitor arrangement before any qualification sequence. The audit covers:

- distance from the branch split to each output monitor;
- uniform output lead length before and after each monitor;
- distance from each monitor and physical lead end to the PML;
- PML thickness and non-PML padding;
- input-lead, connected-throat, branch, and output-lead overlap/continuity;
- mirror symmetry and branch tangent continuity;
- configured port roles, outward directions, mode directions, and flux signs;
- modal-ledger coverage and the remaining unrepresented monitor flux;
- field evidence for radiation that leaves without crossing an output monitor.

Diagnostic single-resolution probes are explicitly labelled preflight and are
not convergence or qualification records. They change one factor at a time in
this order: output monitor distance from the split, output lead length, PML
distance, padding, then only supported branch/throat continuity hypotheses.
Each probe has its own source-pinned parent, exact structural diff, raw solver
record, and stated hypothesis. Geometry changes are allowed only after the
metric preflight passes and a diagnostic probe identifies a supported physical
cause. The symmetric mirror constraint and fixed thresholds remain intact.

### 3. Official convergence

Once the selected geometry and metric preflight pass, run exactly R10, R14,
and R18 with a fixed physical parent. Canonical records may differ only in
`solver.resolution`. Every resolution must pass power residual, aggregate and
per-output purity usability and floor, modal-search completeness, modal
coverage consistency, imbalance, decay, transmission, geometry, source, and
backend gates. R14-to-R18 total-transmission drift must be `<= 0.02`.

Any failure stops qualification and prevents sensitivity. Raw failed evidence
is retained permanently.

### 4. Conditional sensitivity

Only a convergence-passing R18 parent receives one-factor-at-a-time PML,
padding, and monitor-position sensitivity. Each allowed structural diff and
dependent cell-size change follows the WP-08B lineage contract. Every absolute
metric change, including aggregate purity, each output purity, imbalance,
transmission, residual, modal coverage, and named split ratio, must be
`<= 0.02`. Every sensitivity variant must also pass the absolute gates.

## Source identity and evidence

Every physical candidate has one exact source-pinned identity containing the
clean producer commit, solver-source digest, canonical case, materials,
geometry, ports, configured mode search, boundaries, stopping condition, and
physical cell. Every diagnostic, convergence, or sensitivity run declares its
parent identity and unique run fingerprint. A dirty producer, stale summary,
source mismatch, or unapproved structural difference fails closed before
publication or further simulation.

Permanent evidence contains canonical inputs, complete result records, modal
ledgers, geometry and monitor audits, native solver logs, fields, plots,
execution metadata, manifests, file hashes, exact commands, focused test logs,
and a final machine-readable qualification decision. Existing WP-08 and
WP-08B paths remain unchanged.

## Verification and WP-09 decision

Only focused pytest selections are allowed; unrestricted repository-wide
pytest is forbidden. Production behavior follows red-green-refactor, including
proof that each new regression fails for the expected reason before the
implementation is added. Before final completion, rerun every touched focused
test file, validate every selected manifest and hash, confirm a clean worktree,
and audit the requirements against permanent evidence.

Recommend the symmetric Y-junction for WP-09 only if the final sensitivity
classification is qualified. If convergence or sensitivity fails, recommend
no WP-09 beamsplitter, document whether the evidence proves the Y-junction
unsuitable, and state whether a separately authorized MMI or
directional-coupler study is warranted. WP-08C never begins that follow-on
work.
