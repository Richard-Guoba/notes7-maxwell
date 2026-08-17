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

## Initial implementation TDD evidence (pre-review)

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

## Initial real test-profile FEM evidence (pre-review)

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

## Initial exact nine-file validation (pre-review)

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

## Fix Round 1 — independent-review findings

This section supersedes the earlier numerical evidence wherever the retained
mode count, projection keys, artifact sizes, or verification counts differ.
The earlier sections are retained as the pre-review TDD record.

### Snapshot and change scope

Before changing any live production, test, or report file, exact normalized
text copies were created with `apply_patch` under
`snapshots/task-7-fix-1-before`:

```text
run_1c.py       SHA-256 2B5145C4C524880735B53E83F7C1AB660DF16879FBC42AF32CEC5A953B39BB36
test_run_1c.py  SHA-256 F5B2BCC1883C3A4E82106366802F2C7BCA42BC513F1E5D50B81092B275B04713
task-7-report.md SHA-256 B5A5CDEDB55076F7A5A0F0115BF8286CED4327C0C1C227D0AF8EA561CABD30E8
```

Fix Round 1 changed only live `run_1c.py`, `test_run_1c.py`, and this report,
and created those three snapshot files. The earlier `__init__.py` and narrow
scaffold-inventory compatibility allowance were not changed. Current live
source hashes and sizes are:

```text
run_1c.py       48,998 bytes  9B94DDDD6FB29333CED935FC58C260F77E72DD23584C70687E5830232F279010
test_run_1c.py  18,976 bytes  CE1E3BDC8533C43A2D134C099350736C3226F63437E9A8230221528B929E44A7
```

### Fix Round 1 RED

The three regressions were added before the production fix. The focused real
FEM suite then reported:

```text
Ran 8 tests in 8.315s
FAILED (failures=9, errors=1)
TASK7_FIX1_RED_EXIT_CODE=1
```

The y-polarized regression failed because the serialized mode basis contained
only `TE`; the order regression errored because no matching-scale order helper
existed; and eight mutation subtests reached the patched case builder rather
than being rejected before meshing. The pre-existing tests and the two
already-guarded uniform-cladding/PML mutation cases remained green, localizing
the RED to the three Important review findings.

### Minimal fixes

Principal-mode selection and tracking now operate only on the bound quasi-TE
branch, while source projections, probability ledgers, power/residual gates,
plots, NPZ arrays, and serialized `modes`/`projections` use the complete
positive-power bound-mode set. The principal mode retains the explicit role
`principal_quasi_te`; other bound modes use `retained_bound_mode`. Serialization
now says `complex_bound_mode_amplitudes` and
`retained_bound_mode_probability_ledger`, including at source-sweep points.

The production order spot check retains the already computed order-1
medium/nominal mesh-convergence case (`mesh_scale=1.0`,
`domain_scale=1.0`), tracks the order-2 branch against that mode, and passes
both cases through a helper that rejects any unequal mesh or domain scale.
The two serialized solve tokens are `order-1-medium-nominal` and
`order-2-medium-nominal`. The behavioral regression obtains a drift of
`0.0002` from equal-scale fake numerical records and rejects an attempted
fine/medium comparison (`0.75` versus `1.0`). No production calculation or
publication was performed.

Frozen input preflight now runs before temporary work creation, mesh building,
or FEM solving. It rejects nonzero absorption, a non-`nondispersive` material
model, non-`isotropic` anisotropy, a sidewall angle other than 90 degrees, an
`aspect_ratio` inconsistent with `width / height`, nonuniform cladding,
nonzero PML, `mesh_order` other than 1, eigensolver tolerance other than
`1e-8`, and spectral sample count other than 9. Width and height device sweeps
update the derived aspect ratio before rebuilding. The mutation regression
patches the case builder to fail if reached and observes an empty output
directory for every rejected record.

The cross-mesh tracker also clips overlap roundoff only within `1e-12` of the
physical `[0,1]` interval and rejects values farther outside. This converted a
real `1.0000000000000002` roundoff value to `1.0` before the shared gate while
preserving the existing numerical `.79` rejection.

### Focused GREEN, canonical regression, and compilation

Fresh focused verification after the implementation:

```text
Ran 8 tests in 8.099s
OK
TASK7_FIX1_FOCUSED_GREEN_EXIT_CODE=0
```

The eight tests cover the real test-profile FEM run, exact inherited grids and
rebuild/reuse counts, `.79` tracking rejection with prior-inventory
preservation, probability terminology, all-bound y-polarized projection,
matching-scale order reference selection, pre-mesh unsupported-input
rejection, and protected state.

Fresh canonical discovery:

```text
Ran 118 tests in 14.048s
OK
TASK7_FIX1_CANONICAL_EXIT_CODE=0
```

Fresh compilation of the two changed Python sources:

```text
TASK7_FIX1_PYCOMPILE_EXIT_CODE=0
```

### Final real FEM mode and projection evidence

The final isolated test-profile evidence run retained two real
positive-power bound modes on the 722-triangle mesh:

```text
role                       principal_quasi_te       retained_bound_mode
polarization               TE                       TM
mode index                 0                        1
n_eff                      1.5123895448710363       1.4743093112872874
beta                       6.130725011010140        5.976360388979574 rad/um
power                      1.0                      1.0 W
power error                0.0                      0.0
algebraic residual         1.0726196496507486e-14   9.790832621216925e-15
phase rotation             1+0j                     1+0j
phase reference integral   3.696766272126831+0j     2.544258551757628+0j
TE fraction                0.9900192448409059       0.008857005213408087
effective area             1.1393332998808379       1.8959577849803488 um^2
core confinement           0.4482735881068687       0.2292285287775556
S_z min/mean/max           1.27490/1.33197/1.41423  0.69073/0.70385/0.72672 W/um^2
```

For the baseline x-polarized source, the complex TE/TM amplitudes are
`0.9640435670428394+0j` and `0.0006353241879526893+0j`. The total retained
bound probability is `0.9293804027935054`, the unrepresented probability is
`0.07061959720649458`, and closure error is zero. The latter is explicitly an
unrepresented source channel, not propagation loss.

For the real y-polarized source, the complex TE/TM amplitudes are
`-0.0008250761158048681+0j` and `0.9032280952035401+0j`. The quasi-TM
contribution is `0.8158209919650152`, the total retained bound probability is
`0.8158216727156121`, the unrepresented probability is
`0.18417832728438788`, and closure error is zero. This is the regression
witness that the physically bound quasi-TM contribution is no longer
misreported as unrepresented probability.

Final test-profile gates remain:

```text
mesh_neff_drift            1.6245835963224486e-4 < 1e-3  PASS
domain_neff_drift          1.5151552139469615e-4 < 1e-3  PASS
power_error                4.440892098500626e-16 < 1e-6 PASS
eigenpair_residual         4.176736728856485e-14 < 1e-8 PASS
tracked_overlap            0.9928832365385216 >= 0.80    PASS
probability_closure_error  0.0 < 1e-3                     PASS
```

The final evidence inventory was exactly nine valid files:

```text
1c_geometry.png              30,957 bytes
1c_mode_components.png       76,395 bytes
1c_intensity_poynting.png    41,615 bytes
1c_photon_projection.png     54,466 bytes
1c_parameter_sweeps.png      87,086 bytes
1c_convergence.png           43,028 bytes
1c_results.json              18,442 bytes
1c_fields.npz               280,162 bytes
1c_mesh.msh                  37,805 bytes
```

The focused failure-preservation regression remains green: the deliberately
rejected `.79` tracking result leaves all prior nine files byte-identical and
valid. A final scan found zero `task7-*`, `.work-1c-*`, `.staging-*`, or
`.backup-*` directories. The real rectangular asset directory remains exactly
`README.md` (178 bytes), the frozen record remains `planned`, and every
protected hash listed earlier in this report is unchanged.

### Deferred Minor findings

The two Minor review findings are intentionally not changed in Fix Round 1:

1. Common-basis projection accuracy is not separately recorded or gated.
   Diagnostic projected self-powers are approximately `0.9874–0.9908`, while
   raw cross-overlaps are approximately `0.9929–0.9953`. Future work should
   record common-basis self-powers or normalized overlap plus a distinct
   projection-quality diagnostic.
2. `bulk_mesh_size_um` is a requested control, not an independently enforced
   realized mesh control. Future work should rename it to
   `requested_bulk_mesh_size_um` and retain `core_interface_resolution_um` as
   the actual applied control.

These are recorded as deferred concerns only; neither behavior nor key was
changed in this round.

## Fix Round 2 — exact count-valued input types

### Snapshot and scope

Before editing any live production, test, or report file, exact normalized
copies were created with `apply_patch` under
`snapshots/task-7-fix-2-before` and verified character-for-character:

```text
run_1c.py        9B94DDDD6FB29333CED935FC58C260F77E72DD23584C70687E5830232F279010
test_run_1c.py   CE1E3BDC8533C43A2D134C099350736C3226F63437E9A8230221528B929E44A7
task-7-report.md 7307A93433D169DCF15382588A15E9766287A51657A69294387A5AEC831DE021
```

Fix Round 2 changed only live `run_1c.py`, `test_run_1c.py`, and this
report, and created those three snapshot files. Current live code hashes and
sizes are:

```text
run_1c.py       49,359 bytes  657C54F3C8C01F73246159E851A6DE3FD1D1811AADF8A5885123FD7132DA87BD
test_run_1c.py  22,155 bytes  9A2259397CBD59987D2C593AE26E9E540019FF17C5C6267D0D7FC99E8B5BAB22
```

No shared module, compatibility file, frozen record, real asset, prior
snapshot, protected note, 1A file, or deferred-Minor behavior was changed.

### Count inventory and RED

Inspection of the full frozen 1C record found exactly three quantities whose
unit is `count`: `mesh_order`, `requested_mode_count`, and
`spectral_samples`. The production driver coerced all three through `int(...)`
either during validation or value extraction. Consequently fractional or
numeric-string values could truncate or parse and reach temporary work.

A new behavioral regression mutates every field with a fractional float, an
integral float, a boolean, and a numeric string. It also mutates
`requested_mode_count` to the exact integer 7 to prove that correct type alone
does not bypass the frozen value. The test makes temporary-work creation,
case building, and solving raise if reached, and requires the output directory
to remain empty.

The first run used an over-specific driver-message assertion for booleans and
reported 13 failures. Inspection showed the shared parameter loader already
rejects booleans before driver preflight as non-finite. The assertion was
corrected to preserve that earlier rejection while retaining the no-work and
empty-output contract. The authoritative implementation RED was then:

```text
Ran 9 tests in 8.296s
FAILED (failures=10)
TASK7_FIX2_RED_EXIT_CODE=1
```

All fractional, integral-float, string, and changed-integer cases reached the
patched temporary-work constructor. The three boolean cases passed because
the shared loader rejected them before any work. All eight pre-existing Task
7 tests remained green.

### Minimal implementation

One helper now requires `type(value) is int` and the exact frozen value before
any temporary directory, mesh, or solve:

```text
mesh_order             exact built-in integer 1
requested_mode_count   exact built-in integer 6
spectral_samples       exact built-in integer 9
```

This deliberately rejects booleans, floats including `1.0`, `6.0`, and
`9.0`, strings including `"1"`, `"6"`, and `"9"`, fractional values, and
wrong integers. The later `int(...)` conversions were removed.

The test-profile four-candidate reduction is now an explicit
`candidate_mode_count=4` driver argument to each real solve. It no longer
changes `requested_mode_count` in a copied parameter record. Production uses
the validated frozen six-mode value. The frozen scientific input therefore
remains exact and unchanged while the documented reduced test policy remains
observable as four requested solver candidates in the result.

### GREEN and preservation

Fresh focused real-FEM verification:

```text
Ran 9 tests in 8.334s
OK
TASK7_FIX2_FOCUSED_GREEN_EXIT_CODE=0
```

Fresh canonical discovery:

```text
Ran 119 tests in 14.368s
OK
TASK7_FIX2_CANONICAL_EXIT_CODE=0
```

Fresh compilation of both changed Python sources:

```text
TASK7_FIX2_PYCOMPILE_EXIT_CODE=0
```

The focused run still performs the full reduced real-FEM workflow and keeps
the prior exact nine-file, all-bound TE/TM projection, y-polarized TM,
matching-scale order, gate, and `.79` failure-preservation regressions green.
Every new invalid-count case is rejected before temporary work and leaves an
empty output directory. A final scan found zero `task7-*`, `.work-1c-*`,
`.staging-*`, or `.backup-*` directories.

The frozen record remains `planned` with integer values `1`, `6`, and `9` and
the unchanged SHA-256
`50EF3DDF902DFF53F1EE638BC6DCDB4983842F10E4D21041B32C985E17CDD23D`.
The real rectangular asset inventory remains exactly `README.md` (178 bytes).
All protected hashes listed earlier remain unchanged. No production or
accepted artifact was generated or published.

The two Minor findings deferred in Fix Round 1 remain deferred without any
change: common-basis projection accuracy is still not separately recorded or
gated, and `bulk_mesh_size_um` remains the existing requested-control name.

## Production-entry fix — direct absolute-file CLI

### Trigger and snapshots

Task 10's exact direct `run_1c.py` invocation from the workspace root failed
before numerical work at the first project import with
`ModuleNotFoundError: No module named 'experiments'`, exit 1. This was an entry
path defect, not a FEM or scientific-gate failure.

Before changing any live file, exact normalized copies were created with
`apply_patch` under `snapshots/task-7-production-entry-before` and verified
character-for-character:

```text
run_1c.py        657C54F3C8C01F73246159E851A6DE3FD1D1811AADF8A5885123FD7132DA87BD
test_run_1c.py   9A2259397CBD59987D2C593AE26E9E540019FF17C5C6267D0D7FC99E8B5BAB22
task-7-report.md 0813D99B64588ED13ACF0AA27654410ED8FD733E1D3423465831ACFFDF1E4669
```

Only live `run_1c.py`, `test_run_1c.py`, and this report were changed, and
only those three snapshots were added. No shared module, status record,
scientific parameter, accepted 1B artifact, Notes document, 1A file, or real
1C asset was edited.

### Strict TDD RED

Three subprocess/entry regressions were added first:

1. invoke the absolute `run_1c.py` file from the workspace root with child
   `PYTHONPATH` removed, require `--help`, then run a real temporary test
   profile and reopen its exact nine-file inventory with `status="test"`;
2. prove package import is a no-op, reject unexpected file ancestry and a
   missing `experiments/__init__.py`, and behaviorally verify lexical
   normalization/deduplication while preserving unrelated absolute and
   relative path order; and
3. invoke `--help` with an invalid shadow `experiments` package first in
   `PYTHONPATH`, followed by dot-form and canonical duplicates of the valid
   Notes root.

The focused RED was:

```text
Ran 12 tests in 9.319s
FAILED (failures=2, errors=1)
TASK7_ENTRY_RED_EXIT_CODE=1
```

The clean child failed at line 30 with `ModuleNotFoundError`; the shadow child
imported the deliberate invalid package; and the bootstrap API did not exist.
All nine prior Task 7 tests remained green.

### Minimal bootstrap

The reviewed Task 6 pattern is now placed after standard-library imports but
before `matplotlib` and every project import. It:

- returns immediately when `__package__` represents normal package import;
- resolves `__file__` and requires the exact file-relative ancestry
  `notes/07_photon_modes_waveguides_and_loss/experiments/`
  `ch01_single_waveguide/rectangular/run_1c.py`;
- requires the validated Notes root's `experiments/__init__.py` marker;
- computes lexical keys only for absolute path entries with
  `normcase(normpath(...))`, without resolving or following them;
- removes every absolute lexical equivalent of the validated Notes root;
- leaves unrelated absolute paths and all relative entries in their original
  order; and
- inserts the canonical validated Notes root at `sys.path[0]` before any
  project import.

No bootstrap helper is imported through project code before the path exists.
The behavior is direct-execution-only and package import remains a no-op.

Current changed-source hashes and sizes are:

```text
run_1c.py       51,115 bytes  999B8D96814525CC668FA0703ECE7EBF1C36204F8BF12C097485328C99671620
test_run_1c.py  27,411 bytes  6F35E9D2CF00297FFBBEAB24190EA88C3E399D8219E76D4D1EF305A46B6B582E
```

### GREEN, real CLI evidence, and compatibility

Fresh focused verification exercised both the in-process real FEM workflow
and the new direct subprocess real FEM workflow:

```text
Ran 12 tests in 18.219s
OK
TASK7_ENTRY_FOCUSED_GREEN_EXIT_CODE=0
```

The direct child ran from the workspace root with no `PYTHONPATH`, returned
zero for `--help`, then produced exactly the nine required temporary 1C
artifacts. The common inventory validator reopened every file; the result
carried `status="test"` and the unchanged frozen parameter status `planned`.
The temporary directory was removed and nothing was published to real assets.

The two corresponding accepted Task 6 bootstrap compatibility tests passed:

```text
Ran 2 tests in 0.863s
OK
TASK7_ENTRY_COMPATIBILITY_EXIT_CODE=0
```

Fresh bytecode compilation of the changed Python files also passed:

```text
TASK7_ENTRY_PYCOMPILE_EXIT_CODE=0
```

### Required canonical attempt and known Task 10 transition failures

Fresh canonical discovery completed rather than being stopped at the first
failure:

```text
Ran 159 tests in 262.394s
FAILED (failures=6)
TASK7_ENTRY_CANONICAL_EXIT_CODE=1
```

Every Task 7 test passed. The six failures are exactly the known Task 10
transition gap after Experiment 1B was legitimately published and advanced to
`implemented` while stale tests still require it to be planned/README-only:

```text
Run1BTest.test_real_asset_directory_and_frozen_parameter_status_are_untouched
Run1BTest.test_test_profile_writes_exact_valid_inventory_and_all_scientific_gates
BaselineParameterTest.test_all_baselines_freeze_the_approved_input_values [1B]
EnvironmentStructureTest.test_planned_asset_directories_contain_exactly_their_readme
EnvironmentStructureTest.test_planned_directories_contain_only_declared_sources_and_remain_planned
EnvironmentStructureTest.test_planned_experiment_records_and_scaffolds_are_complete
```

Their failure evidence is exclusively the now-valid 1B status
`implemented` versus the old expected `planned`, and the now-valid eight 1B
artifacts versus the old expected README-only inventory. No such test was
changed in this Task 7 fix.

### Preservation and handoff gate

Experiment 1C remains `planned`; its baseline hash remains
`50EF3DDF902DFF53F1EE638BC6DCDB4983842F10E4D21041B32C985E17CDD23D`.
The real rectangular asset inventory remains exactly `README.md` (178 bytes),
with unchanged hash
`8ACDA343FEE452488351AE27BB3231442217939C81E7A03E86F426C90306DD2A`.
The earlier root-note, experiment-note, 1A, rectangular README, and failure-
preservation hashes remain unchanged. A recursive final scan found zero
`task7-entry-*`, `.work-1c-*`, `.staging-*`, or `.backup-*` directories.

The two deferred Minor findings remain untouched. Task 10 must not resume
until an independent review of this production-entry fix is recorded.

### Independent review result

An independent agent reviewed the final live driver, regressions, report, and
production-entry snapshots without editing them. Verdict: **Pass, with no
Important or Minor findings**. The review confirmed the direct-only ancestry
and package-marker checks, lexical absolute-root deduplication, canonical
root promotion, unrelated/relative order preservation, package-import no-op,
clean-`PYTHONPATH` and shadow-first subprocess coverage, exact nine-file test
inventory/status evidence, and unchanged publication/status behavior.

The reviewer independently reran the focused suite:

```text
Ran 12 tests in 18.243s
OK
TASK7_ENTRY_INDEPENDENT_REVIEW_EXIT_CODE=0
```

It also confirmed that the six documented canonical failures are solely the
stipulated stale Task 10 1B-transition assertions and are not Task 7 findings.
The independent-review handoff gate is therefore satisfied.
