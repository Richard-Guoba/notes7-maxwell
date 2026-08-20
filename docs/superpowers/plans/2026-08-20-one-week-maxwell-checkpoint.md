# One-Week Maxwell Research Checkpoint

Start: 2026-08-20

Review: 2026-08-27

Final deadline: none fixed

## Purpose

Produce enough physically interpretable results in one week to decide whether the baseline, 2D reduction, geometry families, parameter ranges, and metrics are useful. This checkpoint is not expected to complete the maximum plan or produce publication-ready evidence.

## Research baseline

- Vacuum wavelength: `1.55 um`
- Idealized core index: `2.0`
- Idealized cladding index: `1.44`
- Rectangular cross-section reference: `0.66 x 0.30 um`
- Primary polarization: TE or quasi-TE
- Secondary polarization: TM or quasi-TM on representative cases only
- Two-waveguide reference gap: `0.30 um`
- Material model: lossless, isotropic, nondispersive
- Main method: full-vector cross-section modes plus labelled 2D Meep screening

## One-week minimum deliverables

- Reproduced straight-waveguide modal baseline with mode fields and effective index.
- Documented mapping from the full-vector quasi-TE mode to the 2D screening model.
- Straight-device Meep normalization reference.
- Circular, Euler, and S-bend demonstration cases.
- Small radius or length sweep for each bend family.
- Directional-coupler demonstration with gap and interaction-length effects.
- One symmetric Y-junction demonstration.
- Reflection, total transmission, modal transmission, radiation estimate, mode purity, and insertion loss for one-output devices.
- Splitting ratio, imbalance, excess loss, reflection, radiation, and relative phase for two-output devices.
- Convergence checks for representative cases, not every screening point.
- One summary table and one comparable plot per device family.
- A checkpoint report separating useful trends, numerical problems, model limitations, and recommended adjustments.

## Execution sequence

### Day 1: Physical reference

- Reproduce Notes7 Experiment 1C at `1.55 um`.
- Confirm mode count, fundamental quasi-TE mode, effective index, confinement, and field components.
- Calculate the vertical effective-index reduction or document the alternative 2D mapping.
- Confirm that the old result, new wrapper, and selected 2D model are not being compared as identical quantities.
- Freeze the first-week baseline only after this gate passes.

Gate:

- The input mode and dimensional reduction are explicit.
- The fundamental mode is guided and numerically converged.
- Any disagreement with Notes7 is quantified before device sweeps begin.

### Day 2: Geometry and sweep path

- Complete the minimum centerline geometry API needed by circular, Euler, and sine S-bends.
- Complete a small deterministic sweep runner with resume and fingerprinting.
- Generate geometry previews and reject self-intersections before simulation.
- Prepare low-cost screening cases.

Gate:

- Every planned bend passes geometry validation.
- Repeated study generation produces identical fingerprints.
- Interrupted synthetic sweeps resume without duplication.

### Day 3: Single-waveguide bend effects

- Run the straight normalization reference.
- Run circular, Euler, and S-bend demonstrations.
- Sweep at least three representative radii or lengths per family.
- Record fields and standard one-output metrics.
- Converge one representative bend and the most promising bend.

Gate:

- Power accounting is accepted or its residual is explained.
- Parameter changes produce stable, interpretable effects.
- No screening trend depends only on one coarse mesh.

### Day 4: Directional coupler

- Extend the Experiment 2A geometry into a finite interaction region.
- Start with gaps `0.25`, `0.30`, `0.40`, and `0.60 um`.
- Sweep interaction length coarsely enough to locate coupling oscillation or a 50:50 region.
- Record output powers, phases, reflection, radiation, and mode purity.
- Compare the observed coupling length with the Experiment 2A supermode prediction where the models are equivalent.

Gate:

- The output-port power ledger closes within the screening tolerance.
- At least one gap produces measurable but non-saturated coupling.
- The relation between `delta_beta` and coupling length is checked.

### Day 5: Symmetric Y-junction

- Implement one symmetric Y-junction with validated input and output ports.
- Sweep at least three transition lengths or branch angles.
- Record splitting ratio, imbalance, excess loss, reflection, radiation, phase, and fields.
- Converge one representative case.

Gate:

- Symmetry produces equal outputs within numerical tolerance.
- Any imbalance is traced to geometry, meshing, source, monitor placement, or numerical error.

### Day 6: Consolidation and sensitivity

- Aggregate all accepted and rejected screening results.
- Plot comparable geometry parameters against loss, transmission, mode purity, splitting ratio, and footprint.
- Repeat selected cases with changed resolution, PML thickness, padding, and port position.
- Mark every result as demonstration, screening, converged, qualified, rejected, or failed.
- Identify missing parameter regions suggested by the first trends.

Gate:

- Every plotted point links to a fingerprinted result.
- Rejected and failed points are visible and excluded from fitted conclusions.
- Numerical sensitivity is separated from geometry sensitivity.

### Day 7: Review and adjustment

- Produce a concise checkpoint report.
- Show representative permittivity and field maps.
- Report which geometry parameters have clear effects.
- Report where the parameter range was too weak, too strong, or physically unhelpful.
- Report whether the 2D reduction is adequate for shallow trends.
- Recommend which cases to expand, change, defer, or remove.
- Propose the second-week work only after reviewing this evidence.

## Adjustment triggers

Adjust the platform or study before expansion if any condition occurs:

- The 2D reference cannot reproduce the intended guided-mode character.
- Mode identity changes silently across a parameter sweep.
- Power accounting fails repeatedly.
- Two finest meshes disagree beyond the declared convergence tolerance.
- PML, padding, or port placement changes the main conclusion.
- All selected gap values show effectively zero coupling or complete immediate transfer.
- Bend parameter changes produce no measurable trend.
- A symmetric splitter has unexplained persistent imbalance.
- Fields indicate boundary, source, or monitor contamination.
- The calculated quantity is not comparable to the Notes7 or literature quantity.

## What may be deferred after one week

- Full maximum-plan case catalogue.
- Extensive TM or quasi-TM sweeps.
- Fabrication tolerance and roughness.
- Material absorption and detailed dispersion.
- Automated optimization.
- Extensive 3D simulations.
- Publication-level uncertainty analysis.

## Researcher involvement

No daily coding or simulation work is required from the researcher. At the Day 7 review, the researcher selects which observed effects are scientifically interesting and approves the next expansion. Codex handles implementation, execution, convergence, aggregation, plots, and the checkpoint report.

## Success definition

The checkpoint succeeds even if some designs perform poorly. Success means that the workflow produces trustworthy comparisons, reveals at least one interpretable geometry effect, identifies numerical or physical limitations, and provides evidence for adjusting the next study.
