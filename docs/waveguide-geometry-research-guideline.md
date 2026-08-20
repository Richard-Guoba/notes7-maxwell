# Waveguide Geometry Research Guideline

## Purpose

This document defines the future research programme for studying how waveguide
geometry and physical parameters affect electromagnetic modes and finite-device
performance.

The scientific contribution is the relationship between geometry, parameters,
fields, loss, splitting, bandwidth, and robustness. Developing another Maxwell
solver is explicitly out of scope. Established solvers should own the numerical
solution of Maxwell's equations, while Python owns case generation, sweeps,
quality checks, analysis, plotting, and reproducibility.

## Research principle

Use a small number of validated simulation workflows as assembly lines:

1. A fixed-cross-section eigenmode workflow.
2. A finite single-waveguide propagation workflow.
3. A finite two-waveguide splitter workflow.

Validate each workflow with one known case before applying it to new geometry.
A solver returning a number is not sufficient evidence that a physical setup is
correct. Port modes, boundaries, PML, mesh, mode tracking, power conservation,
and convergence must also pass their acceptance checks.

## Scope levels

### Minimum programme

The minimum programme is the smallest coherent research project.

| Track | Minimum cases |
|---|---|
| Existing validation | Current 1B, 1C, 1D, and 2A results |
| New cross-sections | Rectangle baseline, trapezoid, and slot |
| Single-waveguide bends | Circular, Euler, and Bezier |
| Two-waveguide splitters | Uniform coupler, coupler with S-bend ports, and adiabatic coupler |
| Expensive verification | Best four to six cases in full 3D |
| Literature | At least one numerical and one experimental paper per geometry family |

This minimum programme answers three questions:

1. How does cross-section geometry change modes and confinement?
2. How does bend curvature change loss and mode conversion?
3. How does two-waveguide geometry change splitting, bandwidth, and sensitivity?

### Maximum programme

The maximum programme is the complete representative case catalogue below.
Cases may be added incrementally without changing the workflows or result
format. Optional cases should only be run when they answer a clear scientific
question.

## Case catalogue

### A. Fixed cross-sections

| ID | Case | Minimum | Main parameters |
|---|---|---:|---|
| X1 | Rectangle | Yes, existing baseline | Width, height |
| X2 | Trapezoid | Yes | Top width, height, sidewall angle |
| X3 | Triangle | Existing result | Base, height, apex position |
| X4 | Circle or ellipse | Existing circle; ellipse optional | Radii, aspect ratio |
| X5 | Rib or ridge | No | Width, etch depth, slab height |
| X6 | Slot | Yes | Rail widths, slot gap, height |
| X7 | Annular or hollow core | No | Inner radius, outer radius |
| X8 | Asymmetric polygon or L-shape | No | Vertices, orientation |
| X9 | Multiple-slot cross-section | No | Rail number, gaps, widths |
| X10 | Freeform smooth cross-section | No | Boundary control points |

These cases represent rectangular, polygonal, smooth, asymmetric, partially
etched, hollow, and disconnected high-index structures.

### B. One-waveguide propagation geometry

A fixed-angle bend and an S-bend perform different functions. They must be
treated as separate comparison campaigns rather than placed in one ranking.

#### B1. Fixed-angle routing

| ID | Case | Minimum | Main parameters |
|---|---|---:|---|
| B1 | Circular bend | Yes | Radius, angle, width |
| B2 | Euler or partial-Euler bend | Yes | Radius, Euler fraction |
| B3 | Bezier bend | Yes | Control points, footprint |
| B4 | Optimized spline bend | No | Control points, curvature constraint |
| B5 | Mitered or sharp bend | No; negative control | Miter size, corner angle |

#### B2. Lateral-offset routing

| ID | Case | Minimum | Main parameters |
|---|---|---:|---|
| B6 | Sine S-bend | No | Offset, length |
| B7 | Cosine S-bend | No | Offset, length |
| B8 | Bezier S-bend | No | Offset, length, control points |
| B9 | Euler S-bend | No | Offset, maximum curvature |
| B10 | Cubic-spline S-bend | No | Offset, length, smoothness |

#### B3. Longitudinal shape changes

| ID | Case | Minimum | Main parameters |
|---|---|---:|---|
| B11 | Linear width taper | No | Input width, output width, length |
| B12 | Exponential taper | No | Taper rate, length |
| B13 | Bezier or adiabatic taper | No | Profile, length |
| B14 | Serpentine or U-bend | No | Radius, spacing, number of turns |

### C. Two-waveguide devices

| ID | Case | Minimum | Main parameters |
|---|---|---:|---|
| C1 | Uniform straight directional coupler | Yes, existing baseline | Gap, widths, interaction length |
| C2 | Straight coupler with S-bend ports | Yes | Approach length, bend shape, gap |
| C3 | Curved varying-gap coupler | No | Minimum gap, curvature, length |
| C4 | Asymmetric-width coupler | No | Both widths, gap, length |
| C5 | Adiabatic coupler | Yes | Width profiles, gap profile, length |
| C6 | Bezier approach and exit coupler | No | Control points, gap, interaction length |
| C7 | Pulley or arc coupler | No | Radius, angular interaction length, gap |
| C8 | Symmetric Y-branch | No; 1x2 only | Branch angle, taper length |
| C9 | Adiabatic Y-branch | No; 1x2 only | Junction profile, length |
| C10 | Freeform two-waveguide coupler | No | Both centreline functions |

Cases C8 and C9 must not be ranked directly against 2x2 couplers because their
port topology is different.

## Assembly-line workflows

### Workflow A: Cross-section eigenmodes

```text
Case specification
  -> Generate 2D material geometry
  -> Generate relative-permittivity map and mesh
  -> Solve several eigenmodes
  -> Identify and track each mode
  -> Normalize electric and magnetic fields
  -> Calculate mode indicators
  -> Refine mesh and domain
  -> Run parameter sweep
  -> Generate plots and result table
```

The pilot is the existing rectangular 1C case.

Required results:

- `epsilon_r(x, y)`
- Complex `Ex`, `Ey`, `Ez`, `Hx`, `Hy`, and `Hz`
- Electric-field intensity and Poynting-vector distribution
- Effective index, propagation constant, and group index
- Effective mode area and confinement factor
- Polarization fraction and number of guided modes
- Mesh and domain convergence

For mode `m`, define the saved electromagnetic state explicitly as

```text
Psi_m = (Ex, Ey, Ez, Hx, Hy, Hz)_m
```

`Psi` is not a universal scalar Maxwell field and must not be used without this
definition.

### Workflow B: One finite waveguide

```text
Case specification
  -> Generate 3D or effective-2D path
  -> Solve input and output port modes
  -> Place the selected mode source
  -> Add output mode, reflection, field, and flux monitors
  -> Add absorbing boundaries or PML
  -> Run the propagation solver
  -> Decompose the output into waveguide modes
  -> Calculate transmission, reflection, and loss
  -> Check power conservation
  -> Refine mesh, PML, domain, and simulation time
  -> Run parameter sweep
  -> Generate report
```

The pilot is the circular bend B1.

Required results:

- Complete complex electromagnetic fields
- Transmission, reflection, and radiation loss
- Desired-mode and higher-order-mode powers
- Insertion loss, phase delay, and bandwidth
- Footprint and convergence evidence

### Workflow C: Two-waveguide splitter

```text
Case specification
  -> Generate both waveguides
  -> Solve input and output port modes
  -> Inject one selected input mode
  -> Place monitors at every output
  -> Run the propagation solver
  -> Decompose fields at every port
  -> Calculate the scattering matrix
  -> Calculate splitting, phase, and excess loss
  -> Check power conservation
  -> Sweep geometry and wavelength
  -> Refine selected candidates
  -> Generate report
```

The pilot is the existing C1 or 2A uniform coupler.

Required results:

- Relevant scattering coefficients such as `S11`, `S21`, and `S31`
- Power in every output mode
- Splitting ratio and excess loss
- Reflection, relative output phase, and crosstalk
- Bandwidth and fabrication sensitivity

## Standard case specification

Every case should use the same input contract.

```yaml
case_id: string
problem_type: mode | single_device | splitter
geometry_family: string
materials: {}
wavelengths: []
polarization: string
input_mode: integer
geometry_parameters: {}
fixed_parameters: {}
sweep_parameters: {}
solver: {}
mesh_levels: []
boundary_conditions: {}
sources: []
monitors: []
requested_outputs: []
literature_references: []
```

## Standard result bundle

Every run should produce the same artifact structure.

```text
case-definition.json
geometry.png
permittivity.png
mesh.png
port-modes.h5
fields.h5
metrics.json
sweep-results.csv
convergence.csv
parameter-plots/
field-plots/
literature-comparison.md
run-manifest.json
```

The manifest must record the solver and version, date, input fingerprint, mesh
settings, material model, runtime, convergence status, and warnings.

## Indicators

### Cross-section indicators

- Effective index and propagation constant
- Group index
- Effective mode area
- Core confinement factor
- Polarization fraction
- Number of guided modes and distance from cutoff
- TE-TM birefringence
- Field maximum and its location
- Eigenvalue residual
- Mesh and domain convergence

### Finite-device indicators

For output mode `m`, define modal transmission by

```text
T_m = P_output,m / P_input
IL_m = -10 log10(T_m)
```

For a two-output splitter, define

```text
excess_loss_dB = -10 log10((P1 + P2) / P_input)
imbalance_dB = abs(10 log10(P1 / P2))
```

Also report reflection, radiation, unwanted-mode power, crosstalk, output phase,
operating bandwidth, footprint, fabrication sensitivity, and power-conservation
error.

Material absorption, straight propagation loss, bend radiation, transition
loss, splitter excess loss, and surface-roughness loss must remain separate.
A smooth lossless model cannot predict fabrication-roughness loss unless an
explicit roughness model is added.

## Parameter-study levels

| Quantity | Minimum sweep | Maximum study |
|---|---|---|
| Wavelength | Centre plus five to nine points | Full operating band |
| Width | Five values | Width-height response map |
| Sidewall angle | Three to five values | Angle-width map |
| Bend size | Seven values | Radius-width-wavelength map |
| S-bend | Offset or length only | Offset-length-curvature map |
| Coupler | Gap by length | Gap-width-length-wavelength map |
| Adiabatic coupler | Taper length | Width profiles and gap profile |
| Fabrication | Best design at plus/minus one tolerance | Statistical tolerance study |

For the minimum programme, vary one shape parameter and wavelength for a
cross-section, bend size and wavelength for a bend, and gap by length plus
wavelength for a coupler.

Use normalized parameters when extracting broader relationships:

```text
w / lambda0
h / lambda0
g / lambda0
R / lambda0
L / lambda0
index contrast
```

For a uniform coupler, also use the supermode beat length

```text
L_beat = pi / abs(beta_even - beta_odd)
```

For bends, record curvature `kappa(s)` and its rate of change along arc length.
Use Pareto comparisons such as loss versus footprint, bandwidth versus length,
and splitting accuracy versus fabrication sensitivity instead of claiming one
universal best shape.

## Automatic quality gates

```text
Geometry valid
  -> Intended port mode selected
  -> Fields decay before boundaries
  -> Simulation reaches its stopping condition
  -> Power-conservation error passes
  -> Result is stable under mesh refinement
  -> Result is stable under PML and domain changes
  -> The same physical mode is tracked through the sweep
```

Suggested initial project thresholds are:

- Effective-index refinement change below `1e-4`.
- Power-conservation error below `1%`.
- Transmission change below `0.5%` after refinement.
- Important final cases reproduced within `2%` power by a second method.

These are project criteria, not universal standards. Tighten them when the
physical effect under study is smaller. Failed cases must remain in the dataset
with a machine-readable failure reason rather than being silently removed.

## Literature workflow

For every geometry family:

```text
Find a foundational paper
  -> Find a recent optimization
  -> Find an experimental demonstration
  -> Record material, wavelength, geometry, and dimensions
  -> Record solver, reported metrics, and loss definition
  -> Reproduce one published geometry when practical
  -> Compare fields and indicators
```

Initial literature anchors:

- Slot waveguides: [Almeida et al.](https://opg.optica.org/ol/abstract.cfm?uri=ol-29-11-1209)
- Rib waveguides: [Soref, Schmidtchen, and Petermann](https://digitale-sammlungen.de/en/details/bsb00065818)
- Trapezoidal rib guides: [single-mode-condition study](https://www.sciencedirect.com/science/article/pii/S0030401803022508)
- Bezier bends: [modified Bezier experiment](https://pubmed.ncbi.nlm.nih.gov/35473000/)
- Euler bends: [Euler-bend comparison](https://www.nature.com/articles/s42005-022-00851-0)
- Adiabatic splitters: [broadband splitter study](https://pubmed.ncbi.nlm.nih.gov/29877416/)

Only overlay literature and new results directly when their material models,
dimensions, ports, and loss definitions are compatible. Otherwise use the
literature as context rather than as an exact validation target.

## Execution gates

There is no fixed weekly schedule. Work proceeds through gates:

1. Select the propagation solver and freeze the first material platform,
   wavelength range, polarization, fabrication limits, and splitter topology.
2. Validate Workflow A with the existing rectangular case.
3. Validate Workflow B with a circular bend.
4. Validate Workflow C with the existing uniform coupler.
5. Automate and run the minimum case catalogue.
6. Review which families produce meaningful differences.
7. Add maximum cases only when they answer a scientific question.
8. Run full 3D and an independent solver only for selected final cases.
9. Extract dimensionless relationships and compare them with literature.

The first implementation milestone is one validated mode workflow, one
validated finite-waveguide workflow, and one validated splitter workflow. Once
those three assembly lines work, adding geometry families should require case
definitions and geometry generators rather than new solver logic.

## Selected propagation solver

Meep is the principal finite-device propagation solver. Its dedicated Conda
environment is defined by `environments/maxwell-device.yml`, installed at
`.environments/maxwell-device`, and frozen by
`environments/maxwell-device-explicit.lock.txt`.

Do not implement a generic adapter for multiple propagation solvers initially.
Implement and validate the three workflows with Meep, then add Tidy3D,
Lumerical, or COMSOL only for independent verification of selected final cases.

## Existing solver retention

Keep the existing Notes 7 solver and its accepted results. Its role is frozen:

- It remains the validated analytical and straight-waveguide mode benchmark.
- It remains the reference for cases 1A through 2A and the PEC-cavity smoke test.
- It may receive reproducibility or correctness fixes when necessary.
- It must not be expanded into a general bend, taper, or scattering solver.
- Its accepted artifacts must not be deleted or overwritten.

This separation preserves already validated work while preventing solver
development from displacing the geometry research.
