# Progressive S5 Formal Numerical Qualification Design

Date: 2026-08-27  
Stage: S5  
Permanent result root: `/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/`

## 1. Purpose and authority

S5 asks whether representative devices selected from the completed S2-S4 evidence remain stable under the preregistered numerical qualification checks and, where a function was defined before solving, satisfy that function. This design specializes section 11 of `docs/superpowers/specs/2026-08-22-maxwell-progressive-stability-research-design.md` without changing its gates, labels, or 24-invocation hard limit.

The campaign must freeze `qualification-selection.json` before its first solver invocation. The record contains the selected candidates, immutable upstream fingerprints, function targets, reuse ledger, planned new tasks, adaptive-task rule, reporting scope, and budget. Selection or thresholds may not be changed after results are observed.

## 2. Frozen candidate policy

The user approved the conservative central-geometry strategy.

### 2.1 Selected 1x1 candidate

- Family: `s2-single-waveguide`
- Case: `s2-symmetric-taper`
- Geometry: unchanged S2/S4 central geometry, including central peak width `0.90 um`
- Intended input: `in`
- Forward convergence evidence: S2 grids R10/R14/R18/R22; final comparison R18/R22
- Intended-input qualification evidence: reuse the complete passed S2 OFAT ledger
- Function definition: stable target-mode single-channel transmission under the common residual, purity, overshoot, decay, convergence, and OFAT gates. No post-hoc insertion-loss or phase limit is added; insertion loss remains a reported ranking metric.
- Maximum label if every applicable gate passes: `function-qualified stable single-channel transmission`

S4 did not resolve a five-point taper parameter law, but the central taper itself remained converged and numerically qualified. S5 qualifies only this exact central object and makes no taper-law claim.

### 2.2 Selected 2x2 candidate

- Family: `s3-2x2`
- Case: `s3-varying-gap-coupler`
- Geometry: unchanged S3/S4 central geometry, including central minimum gap `0.40 um`
- Port order: `a_in`, `b_in`, `a_out`, `b_out`
- Intended input: `a_in`
- Intended-input convergence evidence: S3 grids R14/R18/R22
- Intended-input qualification evidence: reuse the complete passed S3 OFAT ledger
- Complementary-column evidence: reuse the existing R22 S3 screening columns for `b_in`, `a_out`, and `b_out`
- Function definition: none. The observed approximately 92.8:7.2 split is not converted into a target after observing S3/S4 results.
- Maximum intended-input label if every applicable gate passes: `numerically-qualified intended-input response`
- Maximum matrix label if every column passes the two-grid checks: `converged physical-port band-1 S matrix`

The matrix label does not mean `all-column numerically-qualified S matrix`, because only `a_in` has full OFAT evidence. It also does not mean a complete Maxwell scattering operator or full unitarity because higher bands, radiation channels, and other open channels are outside the declared matrix.

### 2.3 Omitted 1x2 family

S3's `s3-asymmetric-y` remained grid-sensitive and S4 omitted the 1x2 family. S5 therefore records `s3-1x2` as omitted with no solver task and no transferred budget.

## 3. Immutable upstream evidence

Preflight must hash and verify every reused bundle and source summary against the selection record. At minimum the record pins:

- the S2 central taper R18 and R22 bundles and all of its OFAT bundles;
- the S3 central varying-gap R14, R18, and R22 intended-input bundles and all of its OFAT bundles;
- the S3 R22 complementary-input bundles used by the accepted screening matrix;
- S2, S3, and S4 summary and manifest hashes;
- the stable Maxwell device source commit `ae5606ad4bdc2be508ae649107e0a501627cafa8` and environment interpreter `/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python`.

An absent, hash-mismatched, measurement-invalid, failed, or wrong-geometry bundle blocks only the dependent candidate/task. It may not be replaced by a near match.

## 4. Solver schedule and budget

### 4.1 Initial new tasks

Exactly four initial solver invocations are planned:

1. `s2-symmetric-taper`, active input `out`, R22, unchanged geometry;
2. `s3-varying-gap-coupler`, active input `b_in`, R18, unchanged geometry;
3. `s3-varying-gap-coupler`, active input `a_out`, R18, unchanged geometry;
4. `s3-varying-gap-coupler`, active input `b_out`, R18, unchanged geometry.

For sources on output-facing ports, S3's accepted reflected-source construction is reused so the active wave travels inward while preserving the physical port definition and reference-plane gauge.

### 4.2 Adaptive third-grid checks

After all four S-matrix columns have accepted R18/R22 comparisons, compute per-column contributions to the declared complex and power reciprocity errors. Rank only complementary columns that currently have two grids. Schedule an R14 third-grid cross-check for the two highest-ranked columns, or all eligible columns if fewer than two exist. No third-grid task is scheduled when the matrix cannot first receive the `converged physical-port band-1 S matrix` label.

The ranking rule, including deterministic tie-breaking by frozen port order, is written into `qualification-selection.json`; it is not chosen interactively after results appear.

### 4.3 Retries and hard stop

- Initial tasks: 4
- Adaptive third-grid tasks: at most 2
- Completely identical retries: at most 2, and only for solver invocation failure
- Planned non-retry maximum: 6 new solver invocations
- Operational maximum including both permitted retries: 8 new solver invocations
- Authoritative S5 hard limit: 24 new solver invocations

The unused portion of the 24-run ceiling may not be spent on new candidates, new parameter points, threshold changes, or extra wavelengths. Durable invocation claims are created before launching the solver. Reconciliation must count completed, failed, and interrupted claims so resuming the runner cannot exceed either retry or hard-invocation limits.

## 5. Qualification gates

All reused and new results use the common physical and numerical gates already frozen by the progressive research design:

- power-balance residual `<= 0.02`;
- corrected desired-mode purity `>= 0.95`;
- no raw transmission overshoot;
- field-decay ratio `<= 0.001`;
- complete requested band 1-4 port records, propagation directions, and modal ledgers;
- mode-purity, transmission, reflection, residual, split-fraction, and imbalance grid drift `<= 0.02` where applicable;
- insertion-loss grid drift `<= 0.05 dB`;
- insertion-loss OFAT change `<= 0.02 dB`;
- corrected-phase convergence/OFAT drift `<= 0.05 rad` after the declared reference-plane gauge correction;
- phase-aligned cross-grid complex-field overlap `>= 0.98`;
- geometry-representation changes `<= 0.01` for non-phase metrics, `<= 0.01 dB` for insertion loss, `<= 0.05 rad` for corrected phase, and field overlap `>= 0.99`;
- passivity diagnostic maximum singular value `<= 1.02`;
- physical-port band-1 power reciprocity difference `<= 0.02`;
- common-gauge complex reciprocity difference `<= 0.02`;
- the existing measurement-validity and mode/channel-identity gates from S2/S3.

The reverse taper run is compared with the mapped reciprocal forward observables at R22. Full internal-field overlap is diagnostic rather than a gate because the reverse excitation is a different boundary-value problem.

Any OFAT failure immediately stops that candidate's qualification upgrade. S5 does not repair geometry, move ports, alter source definitions, relax thresholds, or repeat a valid negative result.

## 6. Decision labels

Candidate decisions are deterministic and use the narrowest supported label:

- `blocked-upstream-evidence`: required immutable evidence is missing or mismatched;
- `measurement-invalid`: declared observables cannot be compared under the frozen measurement definition;
- `failed`: solver invocation failed after permitted identical retry handling;
- `rejected-physics`: numerical evidence is stable but a public physical/function gate fails;
- `grid-sensitive`: the required two-grid comparison fails;
- `numerically-qualified`: applicable convergence and OFAT gates pass;
- `function-qualified`: numerical qualification passes and a preregistered function target passes.

The taper may receive both numerical and single-channel function qualification. The coupler has no preregistered target ratio, so it cannot receive function qualification. A converged two-grid S matrix is reported separately from intended-input numerical qualification.

## 7. Campaign architecture

Implement one resumable S5 runner that:

1. loads and hash-verifies S2-S4 evidence without mutating it;
2. builds and atomically freezes the selection record during zero-solver preflight;
3. reuses S2/S3 case builders and solve adapters rather than duplicating Maxwell geometry logic;
4. claims and executes only the frozen initial tasks;
5. evaluates column convergence and deterministically claims permitted R14 cross-checks;
6. assembles R18 and R22 physical-port band-1 matrices under one port order and phase gauge;
7. applies qualification and label rules;
8. generates tables, plots, manifests, and the terminal report from verified bundles.

Preflight must prove schema validity, unchanged geometry, correct active direction, valid port/reference-plane mapping, stable source commit, complete reusable evidence, output-root policy, and a zero solver-invocation count.

## 8. Outputs and visualization

Permanent output is written only under `/home/guoba/projects/summer-research/maxwell-results/progressive-s5-qualification/` and includes:

- `qualification-selection.json`;
- `campaign-manifest.json` and durable invocation claims;
- `qualification-summary.json`;
- `qualification-gates.csv`;
- `s-matrix-columns.csv`;
- R18 and R22 physical-port band-1 S matrices with evidence scope;
- `research-report.md`;
- candidate field comparisons;
- gate-utilization plots;
- OFAT metric-change plots;
- S-magnitude and phase heatmaps by qualifying grid;
- passivity and reciprocity diagnostic plots;
- a plot inventory with source references, units, semantics, and SHA-256 hashes.

Every terminal candidate and new validation solve must have the declared field/permittivity visualization or an explicit unavailable reason. Plotting is a zero-solver step after analysis and before terminal finalization.

## 9. Testing and verification

Development follows test-driven implementation. Tests cover:

- exact central candidate selection and 1x2 omission;
- immutable selection and upstream hash verification;
- exact four-task initial schedule and active-port mapping;
- central/OFAT/screening-column reuse;
- durable claims, retry limits, reconciliation, and the 24-run hard stop;
- two-grid column convergence and deterministic R14 ranking;
- reverse taper reciprocity mapping;
- passivity, reciprocity, function, and scope-label gates;
- stop-on-OFAT-failure behavior;
- report, table, plot, and inventory completeness;
- direct zero-solver preflight and safe resume.

Before a completion claim, run the S5, S4, S3, S2, and relevant visualization tests in the Maxwell device environment, compile the runner, assert manifest and claim invariants, verify every required artifact is nonempty, and visually inspect representative qualification plots.

## 10. Non-goals

S5 does not optimize a geometry, infer a splitter target from observed data, qualify every S-matrix column under OFAT, claim full scattering-operator unitarity, introduce wavelengths or fabrication perturbations, change material physics, perform 3D simulation, or spend unused budget on exploratory cases. Those topics remain governed by later separately authorized stages.
