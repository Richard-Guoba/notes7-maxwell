# Waveguide Geometry Research Specification

Status: initial shallow-study contract

Date: 2026-08-20

Final deadline: none fixed

First review checkpoint: 2026-08-27

## 1. Research objective

Study how representative single-waveguide geometry and two-waveguide or beamsplitter geometry affect Maxwell solutions and physically meaningful device metrics. The creative objective is the relationship between geometry, fields, modal content, transmission, reflection, radiation, loss, splitting, and phase. Developing a new Maxwell solver is not a research objective.

The first stage is a shallow but broad numerical study. It will use the original Notes7 theoretical conditions as the reproduction baseline, then extend those conditions to bends, arbitrary paths, and beamsplitters with Meep.

## 2. Authoritative inputs

Original Windows source:

`D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss`

Mounted Linux source:

`/mnt/d/Desktop/summer research/notes/07_photon_modes_waveguides_and_loss`

Working program:

`/home/guoba/projects/summer-research/.worktrees/maxwell-solver`

The original Notes7 baseline records are authoritative for reproduction. The existing Meep circular-bend pilot with wavelength `6.67 um` and permittivity `12/1` is a software qualification example only. It is not a research baseline.

## 3. Physical model and units

| Item | Initial specification |
|---|---|
| Length unit | `um` |
| Vacuum wavelength | `1.55 um` |
| Core refractive index | `2.0` |
| Cladding refractive index | `1.44` |
| Relative core permittivity for nondispersive Meep studies | `4.0` |
| Relative cladding permittivity for nondispersive Meep studies | `2.0736` |
| Material model | isotropic, nondispersive baseline |
| Absorption | zero in the baseline |
| Primary source family | TE or quasi-TE, matching Notes7 |
| Secondary polarization | TM or quasi-TM on representative cases |
| Dimensional strategy | full-vector cross-section modes plus 2D finite-device screening |
| 3D strategy | deferred until selected representative cases justify it |

The labels `SiN/SiO2` appear in the two-guide baseline, but the numerical model is defined by the frozen indices `2.0/1.44`. Results must describe this as an idealized nondispersive dielectric model unless a later material platform supplies wavelength-dependent data.

## 4. Three different calculated objects

The following objects must remain separate in code, artifacts, plots, and reports.

### 4.1 Maxwell mode profile

`e_m(x,y;omega)` and `h_m(x,y;omega)` are allowed eigenmode profiles of a declared cross-section Maxwell problem. Their associated quantities include propagation constant `beta_m`, effective index, polarization, symmetry, confinement, effective area, and normalization.

### 4.2 Reconstructed photon detection amplitude

`Psi(r,t)` is reconstructed from selected normalized Maxwell modes, source spectral amplitudes, and complex modal occupation coefficients. It is not a universal photon-position wavefunction and is not equal to an arbitrary raw field array.

The reconstruction must preserve the Notes7 convention and declare:

- source spatial and polarization profile;
- source spectral amplitude;
- modal overlap or scattering normalization;
- retained channels;
- phase convention;
- frequency samples;
- detector or interpretation convention.

### 4.3 Driven finite-device field

The Meep time-domain or Fourier-domain field is a classical driven scattering solution. It provides fields, fluxes, modal amplitudes, reflection, transmission, radiation estimates, splitting, and phase. It must not be labelled `Psi` unless a separate, documented reconstruction maps a normalized single-photon input into the device scattering channels.

## 5. Frozen Notes7 reproduction baselines

### 5.1 Experiment 1A

Use the existing Notes7 circular analytic case without changing its equation, normalization, boundary conditions, or accepted result. It remains a scalar circular-waveguide validation and a reference for the original `psi(r)` convention.

### 5.2 Experiment 1B: symmetric slab

| Parameter | Value |
|---|---:|
| Half-width | `0.25 um` |
| Core index | `2.0` |
| Cladding index | `1.44` |
| Wavelength | `1.55 um` |
| Source polarization | `TE` |
| Gaussian width | `0.40 um` |
| Lateral offset | `0.0 um` |
| Domain half-width | `4.0 um` |
| Grid spacing | `0.0025 um` |

Required outputs include mode count, parity, cutoff, propagation constant, effective index, group index, complex mode fields, complex overlap, guided probability, radiation residual, reconstructed spacetime amplitude, and convergence records.

### 5.3 Experiment 1C: rectangular waveguide

| Parameter | Value |
|---|---:|
| Width | `0.66 um` |
| Height | `0.30 um` |
| Core index | `2.0` |
| Upper/lower cladding and substrate index | `1.44` |
| Wavelength | `1.55 um` |
| Source Jones vector | `(1+0j, 0+0j)` |
| Source waists | `0.45 x 0.30 um` |
| FEM domain | `4.0 x 4.0 um` |
| Requested modes | `6` |

Required outputs include full complex mode fields, effective index, propagation constant, polarization fraction, effective area, confinement, longitudinal Poynting flux, overlap, guided probability, and convergence.

### 5.4 Experiment 1D: triangular waveguide

| Parameter | Value |
|---|---:|
| Base width | `0.80 um` |
| Height | `0.50 um` |
| Vertices | `(-0.4,-0.25), (0.4,-0.25), (0.0,0.25) um` |
| Core index | `2.0` |
| Cladding/substrate index | `1.44` |
| Wavelength | `1.55 um` |
| Source Jones vector | `(1+0j, 0+0j)` |
| Requested modes | `6` |

Required outputs add corner-field convergence and symmetry classification to the rectangular-waveguide output contract.

### 5.5 Experiment 2A: two uniform straight waveguides

| Parameter | Value |
|---|---:|
| Individual guide | Experiment 1C rectangular guide |
| Edge gap | `0.30 um` |
| Width/height/index mismatch | `0` |
| Relative orientation and offsets | `0` |
| Wavelength | `1.55 um` |
| Excited guide | `A` |
| Input amplitudes | guide A `1+0j`, guide B `0+0j` |
| Polarization | `quasi-TE` |
| FEM domain | `5.0 x 4.0 um` |
| Requested modes | `8` |

Required outputs include even/odd global supermodes, `beta_plus`, `beta_minus`, `delta_beta`, localized basis transformation, coupling `kappa`, detuning, maximum transfer, 50:50 length, transfer length, desired and unwanted guided power, radiation, absorption, residual, group response, and convergence.

## 6. Extension from Notes7 to finite devices

The first finite-device reference must use the Experiment 1C cross-section values at `1.55 um`, not the demonstration bend values. The device workflow must first solve a straight reference and use its incident fields for reflection subtraction and normalized transmission.

The dimensional reduction must be declared. A full-vector quasi-TE cross-section mode is not automatically identical to a 2D scalar `Ez` or `Hz` field. The qualification campaign must determine and document the chosen 2D mapping. Until then:

- run the TE-like 2D formulation as the primary screen;
- run the complementary scalar polarization for representative cases;
- label all such results as 2D model results;
- do not claim direct equality with the full-vector FEMWELL mode;
- use selected 3D verification only after useful 2D trends appear.

## 7. Initial research priorities

Priority 1: single-waveguide bends and arbitrary paths.

Representative minimum families:

- straight reference;
- circular bend;
- Euler bend;
- sine or cosine S-bend;
- cubic-spline path;
- polygon or GDS-defined arbitrary path.

Priority 2: two-waveguide and beamsplitter devices.

Representative minimum families:

- uniform directional coupler extending Experiment 2A;
- symmetric Y-junction;
- asymmetric Y-junction;
- one MMI or adiabatic splitter.

Priority 3: cross-sections as supporting modal baselines.

Representative minimum families:

- slab;
- rectangular;
- circular;
- triangular;
- one additional irregular polygon.

## 8. Shallow-study parameter policy

The first pass should vary one or two important parameters per family rather than perform exhaustive optimization.

Recommended initial parameters:

| Family | Primary parameters |
|---|---|
| Cross-section | width, height or characteristic size |
| Circular/Euler bend | radius, width |
| S-bend | length, lateral displacement, curvature family |
| Arbitrary path | control points, width, minimum radius |
| Directional coupler | gap, interaction length, width mismatch |
| Y-junction | branch angle, transition length, output separation |
| MMI/adiabatic splitter | device length, device width, taper length |

Each family begins with a small screening grid. Only representative, best, unusual, or contradictory cases receive full convergence checks.

## 9. Required finite-device outputs

Every one-input/one-output result must report:

- total transmission;
- desired-mode transmission;
- reflection;
- estimated radiation or unmonitored power;
- mode purity;
- insertion loss;
- complex modal amplitude and phase;
- permittivity and relevant complex field arrays;
- geometry, field, and convergence plots;
- power-balance residual;
- acceptance and qualification status.

Every beamsplitter result must additionally report:

- power and complex modal amplitude at every output;
- splitting ratio;
- imbalance;
- excess loss;
- relative output phase;
- input reflection;
- S-parameters under the declared normalization.

## 10. Numerical evidence policy

Demonstration status requires a valid case and a completed solve.

Screening status requires field decay, straight normalization, power accounting, and a clearly labelled grid resolution.

Converged status requires agreement between the two finest declared resolutions and no failed power or field-decay check.

Qualified status additionally requires sensitivity to PML thickness, domain padding, and port position plus comparison with an independent analytic, numerical, or primary-literature reference.

Research evidence may use converged 2D results for shallow trends, but must state the dimensional approximation. No extensive 3D campaign is required in the current stage.

## 11. Comparison policy

Compare results only when geometry, materials, wavelength, dimensional model, polarization, boundary conditions, normalization, and reported quantity are equivalent.

Valid early comparisons include:

- Notes7 analytic versus numerical cross-section effective index and fields;
- old solver versus new cross-section wrapper for Experiments 1A through 2A;
- coupled-mode predictions versus finite directional-coupler scattering;
- Meep convergence levels for the same finite geometry;
- literature values with fully disclosed equivalent conditions.

An original modal eigenproblem result must not be presented as a direct transmission or bend-loss result. A raw Meep driven field must not be presented as the Notes7 reconstructed `Psi`.

## 12. User and Codex responsibilities

The researcher provides:

- scientific priorities and any later changes;
- access to original or unpublished data;
- interpretation or supervisor constraints when they arise;
- approval of final comparisons and conclusions.

Codex provides:

- geometry, solver, sweep, convergence, and reporting code;
- environment organization and reproducibility records;
- repetitive simulations and failure handling;
- plots, tables, comparisons, and literature matrix;
- explicit warnings when quantities are not comparable;
- a concise result report for researcher review.

## 13. Parallel execution

Use the work packages in:

`docs/superpowers/plans/2026-08-20-maxwell-platform-parallel-worklist.md`

WP-01 through WP-05 may proceed in isolated worktrees. WP-06 is the single integration package. Large scientific sweeps begin only after the integrated reference cases pass their numerical gates.
