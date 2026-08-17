# Experiments 1B, 1C, 1D, and 2A Implementation Design

Date: 2026-08-16  
Status: approved conversational design; written-spec review requested before implementation

## Goal

Implement reproducible baseline calculations for Experiments 1B, 1C, 1D,
and 2A using the same visible five-stage workflow as Experiment 1A:

```text
frozen parameters -> modes -> normalized photon projection
                  -> selected sweeps and convergence
                  -> JSON/field data/figures -> notes_experiment.md
```

The four experiments share numerical infrastructure but retain separate
drivers, tests, result records, figures, and five-stage documentation. The
implementation must not turn an uncomputed quantity into a numerical claim.

## Scope and non-goals

The accepted baseline runs are lossless, isotropic, uniform-guide
eigenproblems. They implement representative parameter sweeps and convergence
checks in the style of 1A. They do not exhaust every controlled case listed in
Stage 5; unrun lossy, anisotropic, broadband, multimode, and fabrication
tolerance studies remain explicitly planned.

The following are outside this implementation:

- PML-derived leaky-mode loss and non-Hermitian left/right normalization;
- a resolved radiation continuum for 1C and 1D;
- finite launch-interface reflection or insertion loss;
- the finite-length directional coupler and scattering problem of 2B;
- fabrication sign-off against a proprietary foundry PDK.

For 1C and 1D, source probability not assigned to retained guided modes is
reported as `radiation_or_unrepresented_probability`, not as measured
propagation loss. For the lossless symmetric 2A baseline, the retained
two-supermode channel ledger is valid only after its basis and convergence
gates pass.

## Physical platform

The common comparison platform is a buried silicon-nitride core in silica at
1550 nm:

- core refractive index: `2.00`;
- cladding/substrate refractive index: `1.44`;
- vacuum wavelength: `1.55 um`;
- relative permeability: `1`;
- material model: nondispersive, isotropic, and lossless for the baseline;
- absorption imaginary permittivity: `0.0`.

This is consistent with the existing 1B analytic target. It is also close to
public SiN platforms: LIGENTEC reports an SiN index near 2 at 1550 nm and
CORNERSTONE documents a 300 nm fully etched SiN process with a 660 nm target
strip width and 250 nm minimum gap. These public values motivate a realistic
study baseline but do not substitute for a project-specific PDK.

References:

- https://www.ligentec.com/technology/
- https://cornerstone.sotonfab.co.uk/wp-content/uploads/2025/07/CORNERSTONE-Silicon-Nitride-MPW-10-Design-Rules.pdf
- https://github.com/HelgeGehring/femwell

## Frozen experiment baselines

### Experiment 1B — symmetric slab

Physical and source parameters:

- half-width `a = 0.25 um`;
- `n_core = 2.00`, `n_clad = 1.44`;
- `lambda_0 = 1.55 um`;
- enumerate every guided TE and TM even/odd branch;
- primary regression source: even TE Gaussian
  `g(x) proportional to exp(-x^2/(2 sigma^2))` with `sigma = 0.40 um`;
- lateral offset `0.0 um`, relative phase `0.0 rad`;
- relative spectral bandwidth `1e-3`, equivalent to
  `1.215259e12 rad/s` at the carrier.

Numerical controls:

- transverse half-domain `4.0 um`;
- signed-profile grid spacing `0.0025 um`;
- quadrature order `8` for fixed-order convergence comparisons;
- bracketed-root tolerance `1e-12`;
- nine spectral samples for central group-response checks.

Regression targets from the authoritative protocol:

- `V = 1.406570`;
- fundamental TE `u_0 = 0.887759`, `w_0 = 1.091019`;
- `n_eff,0 = 1.797947`;
- `c_0 approximately 0.971998` and `|c_0|^2 approximately 0.944780`.

The analytic solver is independently checked with a one-dimensional
scikit-fem generalized eigenproblem. It is not represented as a two-dimensional
FEMWELL result.

Selected sweeps cover half-width, core/cladding contrast, wavelength, source
width, and lateral source offset. Each device/frequency point re-enumerates all
continuous TE/TM parity intervals. Source-only points reuse accepted modes.

### Experiment 1C — rectangular dielectric guide

Geometry and materials:

- width `0.66 um`, height `0.30 um`, aspect ratio `2.2`;
- nominal corner radius `0.0 um` and sidewall angle `90 deg`;
- SiN core `n = 2.00`;
- upper cladding, lower cladding, and substrate `n = 1.44`;
- nondispersive, isotropic, lossless baseline at `1.55 um`.

Source:

- centred forward vector Gaussian with
  `sigma_x = 0.45 um`, `sigma_y = 0.30 um`;
- Jones vector `(1+0j, 0+0j)` in the transverse `(x,y)` convention;
- zero offset and phase;
- relative spectral bandwidth `1e-3` (`1.215259e12 rad/s`);
- the accompanying transverse magnetic field uses the forward-wave silica
  impedance relation before unit-power normalization.

Numerical controls:

- `4.0 um x 4.0 um` distant-decay computational domain;
- first-order FEMWELL vector basis for production, with a second-order
  medium-mesh spot check;
- nominal core mesh size `0.06 um`, corner/interface size `0.03 um`, and
  cladding maximum `0.20 um`;
- no PML in the bound lossless baseline (`pml_thickness = 0.0 um`);
- search centre `n_eff = 1.70`, six candidate modes;
- algebraic eigenpair residual acceptance `1e-8`;
- nine spectral samples.

Selected sweeps cover width, height, wavelength, source offset, and source
polarization. Source-only sweeps reuse the accepted modal basis. Device and
wavelength sweeps rebuild, solve, classify, and track the mode set.

### Experiment 1D — triangular dielectric guide

The triangle is a near-area-matched shape comparison rather than a claim that
the CORNERSTONE strip process directly fabricates this cross-section. Its
`0.20 um^2` area differs from the rectangular core's `0.198 um^2` area by
about one percent, which is recorded rather than hidden.

Geometry and materials:

- base width `0.80 um`, height `0.50 um`, area `0.20 um^2`;
- centred nominal sharp vertices, in micrometres:
  `(-0.40, -0.25)`, `(0.40, -0.25)`, `(0.00, 0.25)`;
- apex angle `77.3196 deg`, sidewall/base angle `51.3402 deg`;
- orientation `0.0 deg`, nominal corner radius `0.0 um`;
- the same SiN/SiO2 material, wavelength, and loss model as 1C.

Source:

- the same centred unit-power forward Gaussian and spectral convention as 1C;
- quasi-TE Jones vector `(1+0j, 0+0j)`.

Numerical controls:

- `4.0 um x 4.0 um` distant-decay domain;
- first-order production basis plus a second-order spot check;
- nominal bulk/core mesh `0.08 um`, interface/corner mesh `0.025 um`, and
  cladding maximum `0.20 um`;
- `pml_thickness = 0.0 um`, search centre `1.70`, six candidates;
- eigenpair residual acceptance `1e-8`, nine spectral samples.

Selected sweeps cover base, height, orientation, source offset, and corner
radius `0.00`, `0.02`, and `0.05 um`. Every corner case is remeshed and
tracked independently.

### Experiment 2A — identical uniform pair

Geometry and materials:

- guide A and guide B are exact copies of the accepted 1C baseline;
- horizontal edge-to-edge gap `0.30 um`;
- zero vertical offset, orientation difference, width mismatch, height
  mismatch, and index mismatch;
- the same lossless SiN/SiO2 material and `1.55 um` wavelength.

Source and basis:

- reproduce each isolated 1C guide under the pair conventions;
- excite localized guide A with complex amplitudes `(a_A,a_B)=(1+0j,0+0j)`;
- construct the localized basis from phase-fixed global even/odd supermodes;
- use the same quasi-TE channel and relative spectral bandwidth `1e-3`.

Numerical controls:

- `5.0 um x 4.0 um` distant-decay domain;
- first-order production basis plus a second-order spot check;
- nominal core mesh `0.06 um`, gap/interface mesh `0.03 um`, cladding maximum
  `0.20 um`;
- `pml_thickness = 0.0 um`, search centre `1.70`, eight candidates;
- eigenpair residual acceptance `1e-8`, nine spectral samples.

Selected sweeps cover gap, deliberate guide-B width mismatch about the
symmetric baseline, wavelength, and initial relative phase. The gap sweep
begins at `0.25 um`, respecting the
public reference minimum, and extends to `0.80 um`. A transfer length is always
derived from the converged propagation constants; it is never selected as an
input.

## Shared software architecture

The user-facing drivers are separate:

- `experiments/ch01_single_waveguide/slab/run_1b.py`;
- `experiments/ch01_single_waveguide/rectangular/run_1c.py`;
- `experiments/ch01_single_waveguide/triangular/run_1d.py`;
- `experiments/ch02_two_waveguides/uniform_pair/run_2a.py`.

The shared implementation is divided by responsibility:

- `common/fem_geometry.py`: validated Shapely geometries, Gmsh/meshio export,
  material-domain names, and mesh metadata;
- `common/fem_modes.py`: FEMWELL solve, reconstructed E/H fields, power
  normalization, phase convention, and generalized-eigenpair diagnostics;
- `common/modal_analysis.py`: bound-mode classification, vector overlaps,
  mode tracking, effective area, confinement, group response, Gram matrices,
  projected propagation matrices, and channel ledgers;
- `common/photon_sources.py`: normalized slab and two-dimensional complex
  Gaussian sources plus localized-guide initial states;
- `common/convergence.py`: mesh, domain, order, and root convergence records
  and acceptance decisions;
- `common/experiment_artifacts.py`: JSON/NPZ serialization, field/mesh
  references, atomic publication, version metadata, and containment checks;
- `common/experiment_plots.py`: consistent headless Matplotlib figures with
  geometry overlays, signed/phase-sensitive fields, and metadata.

No common module chooses experiment-specific geometry or sweep values. Each
driver owns its frozen baseline, experiment-specific mode selection, figures,
and Stage 5 sweep policy.

## Mode and photon conventions

FEMWELL 0.1.12 supplies complex electric and reconstructed magnetic fields and
normalizes modes by its fully vectorial power overlap. The implementation
checks this power after every solve and applies a deterministic phase:

1. select the dominant transverse electric component;
2. integrate it over the declared reference core;
3. rotate the mode so that integral is positive real;
4. use symmetry labels only after the geometry symmetry check passes.

Modes are tracked between parameter points by maximum absolute vector overlap,
subject to polarization, bound-mode, and continuity checks. Eigenvalue sorting
alone is not a tracking rule.

The 1C/1D Gaussian source includes transverse E and H fields, is normalized to
unit forward power, and is projected with the same vector power product as the
modes. Complex amplitudes retain real and imaginary parts and a phase; figures
must not replace signed or complex fields with magnitude-only data.

For symmetric 2A, phase-fixed global modes `(e_plus,e_minus)` define

```text
u_A = (e_plus + e_minus) / sqrt(2)
u_B = (e_plus - e_minus) / sqrt(2)
```

using both E and H fields. The implementation exports the actual Gram matrix
`G`, localized transformation, and

```text
B_local = C^H diag(beta_plus, beta_minus) C.
```

It compares projected onsite values with the isolated-guide propagation
constant, reports `kappa`, `delta`, and `Omega`, and verifies full global-mode
evolution against the ideal symmetric formulas before reporting 50:50 or
complete-transfer lengths.

## Convergence and acceptance gates

Each FEM baseline uses frozen coarse, medium, and fine mesh scale factors
`1.50`, `1.00`, and `0.75` relative to its nominal sizes. Domain scale factors
are `0.80`, `1.00`, and `1.25`. A second-order medium-mesh calculation checks
element-order sensitivity. The accepted field arrays and figures come from the
fine mesh on the nominal-or-larger converged domain.

All applicable gates must pass:

- unit-power normalization error below `1e-6`;
- 1B analytic targets within `1e-5` in their stated dimensionless quantities;
- accepted bound modes satisfy
  `n_clad < real(n_eff) < n_core` with positive forward power;
- relative generalized-eigenpair residual below `1e-8`;
- principal-mode absolute `n_eff` drift below `1e-3` between the last two mesh
  levels and below `1e-3` under the final domain enlargement;
- tracked-mode absolute overlap at least `0.80`, otherwise record a tracking
  ambiguity and reject the affected sweep claim;
- photon/channel probability closure within `1e-3`;
- for the symmetric 2A baseline, localized-basis Gram deviation, two-state
  basis residual, and full-versus-reduced evolution discrepancy each below
  `1e-3`.

An algebraic residual diagnostic reassembles the FEMWELL weak-form matrices and
evaluates `||A x - lambda B x|| / (||A x|| + |lambda| ||B x||)`, accounting for
FEMWELL's longitudinal-field scaling. This is tested against a deliberately
perturbed eigenvector so the residual test cannot pass vacuously.

## Error handling and publication

Every driver supports:

```powershell
python run_1x.py
python run_1x.py --parameters baseline_parameters.json --output-dir <path>
```

It validates all quantities before meshing. A null value, malformed complex
amplitude, nonphysical index ordering, invalid polygon, empty mesh, missing
material subdomain, absent bound mode, failed tracking assignment,
nonconvergence, or unclosed ledger causes a nonzero exit.

Production output is generated in a temporary directory inside the target
asset directory. The accepted artifact set is published only after every gate
passes. A failed run does not replace prior accepted data and does not change
the baseline record or README to `implemented`.

After acceptance:

- `baseline_parameters.json` contains the frozen values, `status:
  implemented`, and actual solver declaration;
- the experiment README becomes the exact five-stage reproduction guide;
- `1x_results.json` contains inputs, versions, modes, projections, sweeps,
  convergence, acceptance decisions, limitations, and references to field and
  mesh data;
- complex arrays are stored in `1x_fields.npz` with explicit real/imaginary
  arrays; the converged mesh is stored as `1x_mesh.msh`;
- PNGs and JSON/NPZ/mesh files remain inside the experiment's existing asset
  directory beneath Notes 7;
- `notes_experiment.md` is updated only from accepted artifacts.

## Required artifact inventory

Experiment 1B:

- `1b_geometry.png`;
- `1b_allowed_modes.png`;
- `1b_photon_projection.png`;
- `1b_spatial_amplitude.png`;
- `1b_parameter_sweeps.png`;
- `1b_convergence.png`;
- `1b_results.json`, `1b_fields.npz`.

Experiment 1C:

- `1c_geometry.png`;
- `1c_mode_components.png`;
- `1c_intensity_poynting.png`;
- `1c_photon_projection.png`;
- `1c_parameter_sweeps.png`;
- `1c_convergence.png`;
- `1c_results.json`, `1c_fields.npz`, `1c_mesh.msh`.

Experiment 1D:

- `1d_geometry.png`;
- `1d_mode_components.png`;
- `1d_intensity_poynting.png`;
- `1d_photon_projection.png`;
- `1d_corner_parameter_sweeps.png`;
- `1d_convergence.png`;
- `1d_results.json`, `1d_fields.npz`, `1d_mesh.msh`.

Experiment 2A:

- `2a_geometry.png`;
- `2a_global_supermodes.png`;
- `2a_localized_basis.png`;
- `2a_transfer.png`;
- `2a_gap_wavelength_sweeps.png`;
- `2a_convergence.png`;
- `2a_results.json`, `2a_fields.npz`, `2a_mesh.msh`.

All PNGs show material boundaries and retain signed or phase-sensitive
information where the protocol requires it. Each PNG embeds a short
description identifying the experiment, plotted field, normalization, and
parameter tag.

## Testing strategy

TDD is required for every production function. Tests use temporary output
directories and exercise real numerical code; mocks are restricted to an
unavoidable external boundary.

1B tests cover:

- every continuous TE/TM parity root interval;
- rejection of tangent/cotangent poles and duplicate roots;
- beta bounds, interface conditions, parity, decay, normalization, and
  orthogonality;
- the recorded TE root/effective-index/overlap targets;
- agreement with the independent 1D numerical eigenproblem.

Common/FEM tests cover:

- geometry/material labels and triangular-cell creation;
- vector power normalization and deterministic phase;
- analytic-source unit power and complex overlap;
- bound-mode classification, overlap-based tracking, and ambiguity rejection;
- real generalized-eigenpair residual behavior;
- JSON/NPZ complex serialization, containment, and atomic publication.

Experiment integration tests run reduced meshes in temporary directories and
assert physical bounds, normalization, expected figures, valid JSON, and no
publication on a failed gate. The 2A test also requires its isolated mode to
reproduce the 1C baseline within the declared convergence tolerance.

Full production calculations are separate verification commands. After they
pass, the complete test suite reopens the accepted JSON/NPZ/PNG/mesh inventory
and verifies every notes link and status transition. Existing Experiment 1A
tests remain green and its accepted assets are not regenerated.

## Documentation update

For each experiment, `notes_experiment.md` retains the five exact stages:

1. complete equation, geometry, materials, source, boundary, and conventions;
2. all accepted modes, fields, propagation constants, residuals, and
   convergence evidence;
3. normalized photon definition, complex amplitudes, and channel ledger;
4. links to every required accepted figure;
5. selected device/source/numerical sweeps, function/gate conclusions, and a
   precise list of still-planned controlled cases.

The notes distinguish analytic targets from values computed by the new code,
and distinguish physical channel quantities from numerical or unrepresented
residuals. No result is inserted into the notes before the corresponding
artifact passes its tests and acceptance gates.

## Workspace constraint

The workspace is not a Git repository. Implementation, tests, reports, data,
meshes, and figures remain beneath
`notes/07_photon_modes_waveguides_and_loss/`. Verification checkpoints and
independent review packages replace commits; Git is not initialized.
