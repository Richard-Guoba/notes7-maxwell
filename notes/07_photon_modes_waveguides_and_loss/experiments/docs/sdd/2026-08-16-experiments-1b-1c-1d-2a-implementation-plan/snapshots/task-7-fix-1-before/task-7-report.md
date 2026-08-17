# Task 7 report — Experiment 1C full-vector rectangular-guide workflow

## Outcome and scope

Implemented the Experiment 1C full-vector rectangular dielectric-waveguide
workflow with real reduced FEMWELL meshes and modes. The driver consumes the
frozen `planned` 1C parameter record and the shared geometry, FEM-mode,
photon-source, modal-analysis, convergence, plotting, and transactional
artifact modules. No FEM response is mocked.

No production or accepted artifact was published. Every generated 1C result
used `profile="test"`, carried `status="test"`, and existed only in an
automatically removed temporary directory under Notes 7. The real
`assets/experiments/ch01/rectangular` directory remains README-only.

No Git operation, commit, installation, WSL command, root-note edit, 1A edit,
or 1B edit was performed.

## Files and compatibility changes

Created:

- `experiments/ch01_single_waveguide/rectangular/run_1c.py`
- `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`
- `experiments/ch01_single_waveguide/rectangular/__init__.py`
- this report

Narrowly modified:

- `experiments/test_environment_structure.py`

The structure-test change adds only the three declared 1C Python sources to
the rectangular scaffold allowance. The package marker was required for
recursive `unittest` discovery, exactly as Task 6's slab precedent predicted.
No shared scientific module was changed.

The final rectangular source inventory, excluding generated `__pycache__`, is:

```text
.gitkeep                        0 bytes
README.md                     815 bytes
__init__.py                    58 bytes
baseline_parameters.json    3,476 bytes
run_1c.py                  42,588 bytes
test_run_1c.py             12,821 bytes
```

## TDD evidence

### Recursive-discovery RED

After adding the integration test but before adding the rectangular package
marker:

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1c.py' -v
```

Observed:

```text
Ran 0 tests in 0.000s
NO TESTS RAN
TASK7_DISCOVERY_RED_EXIT_CODE=5
```

This behaviorally proved the discovery gap. After adding only `__init__.py`
and the exact scaffold allowance, the intended missing-driver RED was visible:

```text
ImportError: cannot import name 'run_1c' from
'experiments.ch01_single_waveguide.rectangular'
Ran 1 test in 0.000s
FAILED (errors=1)
TASK7_IMPORT_RED_EXIT_CODE=1
```

### Interface-resolution RED/GREEN

Self-review added a behavior assertion for the frozen corner/interface mesh
control. Before the driver exposed or used it, the focused suite produced:

```text
AssertionError: None != 0.12
Ran 5 tests in 5.125s
FAILED (failures=1)
TASK7_REFINEMENT_ASSERTION_RED_EXIT_CODE=1
```

The minimal implementation then used the shared mesher's one per-core
resolution conservatively at the frozen corner/interface value. The test
profile therefore records:

```text
bulk mesh request                 0.12 um  (.06 * 2)
core/interface mesh resolution   0.06 um  (.03 * 2)
cladding maximum                 0.40 um  (.20 * 2)
```

Focused GREEN after that change:

```text
Ran 5 tests in 8.047s
OK
TASK7_REFINEMENT_GREEN_EXIT_CODE=0
```

### Final verification

Fresh bytecode compilation:

```text
TASK7_PYCOMPILE_EXIT_CODE=0
```

The focused 1C suite covers the real solve and exact artifact inventory,
frozen grids, rebuild/reuse behavior, tracking rejection, failure
preservation, probability terminology, and protected state:

```text
Ran 5 tests in 8.047s
OK
```

The focused structure suite passed before final canonical discovery:

```text
Ran 12 tests in 0.016s
OK
TASK7_STRUCTURE_GREEN_EXIT_CODE=0
```

Fresh canonical discovery after the final implementation:

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_*.py' -v
```

Observed:

```text
Ran 115 tests in 13.940s
OK
TASK7_FINAL_CANONICAL_EXIT_CODE=0
```

## Real test-profile FEM evidence

The final evidence run called `run(..., profile="test")` in a fresh temporary
directory and then reopened every artifact with
`validate_artifact_inventory`. It exited `0`.

The test profile used one carrier, the baseline source, order 1, four
candidate modes, accepted test mesh scale `2.0`, domain scale `0.80`, two real
mesh-convergence levels, two real domain levels, and baseline plus one
off-baseline point in every sweep family. It returned one bound positive-power
quasi-TE mode; it did not return accepted production status.

### Mesh and principal mode

```text
mesh bounds                         [-1.6, -1.6, 1.6, 1.6] um
triangles                           722
core cells                          154
cladding cells                      568
selected bound quasi-TE modes       1
n_eff                               1.512389544871036 + 0j
beta                                6.1307250110101394 + 0j rad/um
power                               0.9999999999999998 + 0j W
principal power error               2.220446049250313e-16
principal eigenpair residual        9.715131019457476e-15
maximum power error over gate set   2.220446049250313e-16
maximum residual over gate set      4.042393991144249e-14
```

The named `.msh` mesh has nonempty `core` and `cladding` physical groups and
was reopened successfully by the common material-artifact validator.

### Deterministic phase, polarization, area, confinement, and Poynting flux

```text
phase rotation                      1 + 0j
dominant core reference integral    3.696766272126832 + 0j
quasi-TE fraction                   0.9900192448409059
effective area                      1.1393332998808365 um^2
core confinement                    0.4482735881068689
S_z minimum                         1.2749017631077726 W/um^2
S_z mean                            1.3319694214888205 W/um^2
S_z maximum                         1.4142319619086618 W/um^2
```

The positive real dominant reference integral with zero imaginary part is the
deterministic phase witness. Complex/signed `Ex`, `Ey`, `Ez`, `Hx`, `Hy`, and
`Hz` arrays are stored as explicit real/imaginary pairs; intensity and signed
longitudinal Poynting flux are separate arrays and plots.

### Source projection and probability ledger

The finite-domain analytic vector Gaussian is normalized to one watt with the
forward silica-impedance magnetic field. Its integration-bound ordering is
recorded explicitly as `(xmin, xmax, ymin, ymax)`.

```text
principal complex amplitude         0.9640435670428393 + 0j
principal probability               0.9293799991566815
guided probability                  0.9293799991566815
radiation/unrepresented probability 0.07062000084331854
numerical closure error              0.0
```

The result contains no `propagation_loss` member. A behavioral semantic check
rejects an injected
`propagation_loss="radiation_or_unrepresented_probability"` value. Both the
result and limitations state that the residual is unrepresented source-basis
probability, not propagation loss or material absorption.

## Convergence and test-profile gates

The final real test-profile gate vector was:

```text
mesh_neff_drift            1.6245835963202282e-4 < 1e-3  PASS
domain_neff_drift          1.5151552139447410e-4 < 1e-3  PASS
power_error                2.2204460492503130e-16 < 1e-6 PASS
eigenpair_residual         4.0423939911442490e-14 < 1e-8 PASS
tracked_overlap            0.9928832365385216 >= 0.80    PASS
probability_closure_error  0.0 < 1e-3                     PASS
```

Mesh sequence:

```text
scale 1.50: n_eff = 1.5126019694044532 + 0j
scale 1.00: n_eff = 1.5127644277640853 + 0j
```

Domain sequence:

```text
scale 0.80: n_eff = 1.5127644277640853 + 0j
scale 1.00: n_eff = 1.5129159432854797 + 0j
```

The production policy is encoded and behavior-tested without publishing it:
mesh scales `[1.50, 1.00, 0.75]`, domain scales `[0.80, 1.00, 1.25]`, accepted
arrays from fine `0.75` at nominal domain `1.00`, a distinct `1.25` enlargement
gate, and an order-2 medium/nominal spot check. The production response grid is
the exact nine offsets
`[-5,-3.75,-2.5,-1.25,0,1.25,2.5,3.75,5]e-4 * omega_0`.

## Rebuild, reuse, and tracking evidence

The focused test wrapped the real driver entry points without replacing their
behavior. It observed exactly 11 real mesh builds and 11 real FEM mode solves:

```text
accepted test basis                 1
mesh convergence                    2
domain convergence                  2
width sweep (baseline + one point)  2
height sweep (baseline + one point) 2
wavelength sweep (baseline + point) 2
source offset                       0 additional solves
source polarization                 0 additional solves
single test carrier                 0 additional solves
total                              11
```

Every width/height/wavelength point has a distinct non-`accepted` solve token
and the `mesh_and_modes_rebuilt` policy. Every source-offset and polarization
point carries the `accepted` token and
`accepted_modal_basis_reused` policy. Production sweep values are frozen as:

```text
widths          [0.60, 0.66, 0.72] um
heights         [0.25, 0.30, 0.35] um
wavelengths     [1.50, 1.55, 1.60] um
source offsets  [-0.25, 0.0, 0.25] um
Jones labels    x=(1,0), 45-deg=(1/sqrt(2),1/sqrt(2)), y=(0,1)
```

The minimum device-sweep principal overlap in the final evidence run was
`0.9928832365385216`. The test injects a `TrackingAssignment` with numerical
overlap `0.79` but a deliberately inconsistent `accepted=True`; the driver
rejects it from the numerical overlap itself with `ConvergenceError`. This
prevents a stale or forged accepted flag from weakening the `0.80` gate.

FEMWELL 0.1.12's cross-mesh overlap path incorrectly treats distinct bases as
equal when their reference-element quadrature arrays match, causing element
count broadcasting failures. The driver works around that upstream defect by
L2-projecting both complex vector/scalar field pairs onto the contained common
mesh basis, then calling the shared `track_modes` implementation. The tests
exercise this path with real independently rebuilt meshes.

## Exact nine-file validation

The final isolated evidence directory contained exactly these nine material
artifacts, all nonzero and reopened by their real format validators:

```text
1c_geometry.png              30,957 bytes
1c_mode_components.png       76,395 bytes
1c_intensity_poynting.png    41,615 bytes
1c_photon_projection.png     53,701 bytes
1c_parameter_sweeps.png      71,833 bytes
1c_convergence.png           43,028 bytes
1c_results.json              15,094 bytes
1c_fields.npz               280,126 bytes
1c_mesh.msh                  37,805 bytes
```

The result JSON persisted `status="test"`; the PNGs all carry Experiment 1C
description metadata; the NPZ contains explicit real/imaginary pairs for each
field, coordinate, projection, and spectral array; and the MSH contains real
points, cells, and named materials.

## Failure preservation

The `.79` injected failure is raised before transactional publication. The
test first copies a complete valid nine-file test inventory, records SHA-256
for every member, runs the rejected workflow against that same directory, and
then requires:

- the exact nine names remain;
- every before/after SHA-256 digest is identical;
- the common inventory validator still reopens every artifact; and
- no `.work-1c-*`, `.staging-*`, or `.backup-*` directory remains.

The test passed in focused verification and canonical discovery. A final Notes
7 scan found zero Task 7 work/staging/backup directories.

## Frozen, real-asset, and protected-state evidence

The frozen 1C record remains `planned`. Current protected hashes are:

```text
notes.md
55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440

notes_experiment.md
AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1

generate_1a_figures.py
7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50

1a_results.json
C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6

rectangular/baseline_parameters.json
50EF3DDF902DFF53F1EE638BC6DCDB4983842F10E4D21041B32C985E17CDD23D

rectangular source README.md
A39F628740F48BC7C683D8B42BF1A610BA733FFA9089B060E6B5EDD1FB724854

real rectangular asset README.md
8ACDA343FEE452488351AE27BB3231442217939C81E7A03E86F426C90306DD2A
```

The first four hashes match Task 6's recorded protected values. The 1C hashes
match the pre-implementation values recorded at the start of this task. The
real rectangular asset inventory is still exactly:

```text
README.md  178 bytes
```

## Self-review and concerns

Behavioral mutation coverage includes missing or malformed artifacts, mesh
material loss, non-bound/non-TE selection, nonpositive power, weakened power
or residual thresholds, nondeterministic phase, absent complex/signed fields,
missing TE/area/confinement/Poynting diagnostics, stale device bases,
needlessly rebuilt source bases, changed inherited grids, a forged accepted
`.79` assignment, incomplete probability closure, mislabeled propagation
loss, prior-inventory replacement on failure, real-asset mutation, and frozen
status mutation.

Two implementation constraints are explicit:

1. The shared geometry mesher has one per-core resolution, not independent
   bulk and corner/interface controls. The driver conservatively uses the
   finer frozen corner/interface value and records both requested scales; it
   does not silently discard the `.03 um` requirement.
2. Cross-mesh tracking needs the L2 common-basis projection described above
   because of FEMWELL 0.1.12's basis-equality defect. Projection is applied to
   the real complex E/H fields and the final numerical overlap gate remains
   `>= 0.80`.

The production profile and its order-2/nine-frequency workload were not run
or published in this task. Their exact grids, rebuild policies, accepted-array
selection, and status behavior are implemented and behavior-tested through
the reduced test profile. Production acceptance still requires running that
profile in a deliberate later publication step.
