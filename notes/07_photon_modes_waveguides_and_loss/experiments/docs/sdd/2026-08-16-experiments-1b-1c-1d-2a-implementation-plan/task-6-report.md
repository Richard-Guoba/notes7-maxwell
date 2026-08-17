# Task 6 report — Experiment 1B analytic slab and independent 1D check

## Status and scope

Implemented the Experiment 1B analytic TE/TM slab solver, independent scalar
one-dimensional scikit-fem cross-check, normalized Gaussian projection,
test/production sweep policies, convergence and analytic acceptance gates,
figures, deterministic JSON/NPZ output, and rollback-safe artifact publication.

Created the four planned Task 6 files:

- `experiments/ch01_single_waveguide/slab/slab_analytic.py`
- `experiments/ch01_single_waveguide/slab/run_1b.py`
- `experiments/ch01_single_waveguide/slab/test_slab_analytic.py`
- `experiments/ch01_single_waveguide/slab/test_run_1b.py`

The plan's exact recursive discovery command initially found zero tests because
the existing `ch01_single_waveguide/slab` scaffold was not a Python package.
Minimal package markers were therefore added at
`ch01_single_waveguide/__init__.py` and `ch01_single_waveguide/slab/__init__.py`.
The pre-Task-6 source-inventory assertion in
`experiments/test_environment_structure.py` was updated to admit exactly these
declared 1B source/test files while continuing to reject generated result
artifacts and nested directories. Runtime `__pycache__` entries are ignored by
that source-inventory assertion.

No Git operation, dependency installation, WSL operation, root-notes edit,
Experiment 1A edit, baseline status change, or real 1B artifact publication
was performed. `baseline_parameters.json` remains `planned`.

## Analytic roots, targets, and errors

The implementation brackets with `scipy.optimize.brentq` only inside the
physical pole-free intervals. Branch order alternates even/odd at cutoffs
`0, pi/2, pi, 3pi/2, ...`; the `a=1.0 um` completeness case found exactly four
TE and four TM branches with orders `0..3` and no pole/duplicate root.

The baseline enumeration found one guided root in each scalar polarization
family:

| Quantity | Computed | Recorded target | Absolute error | Gate |
| --- | ---: | ---: | ---: | --- |
| `V` | `1.4065702050570638` | `1.406570` | `2.0505706377349497e-7` | `< 1e-5`, pass |
| TE-even `u_0` | `0.8877591934710543` | `0.887759` | `1.934710542883522e-7` | `< 1e-5`, pass |
| TE-even `w_0` | `1.0910194114505452` | `1.091019` | `4.114505451902062e-7` | `< 1e-5`, pass |
| TE-even `n_eff,0` | `1.7979471001124279` | `1.797947` | `1.0011242790319841e-7` | `< 1e-5`, pass |
| TE-even overlap amplitude | `0.9719981326938862+0j` | `0.971998+0j` | `1.3269388621228728e-7` | `< 1e-5`, pass |
| TE-even probability | `0.9447803699604017` | `0.944780` | `3.699604017581848e-7` | `< 1e-5`, pass |

The separately normalized baseline TM-even root is
`u=1.0469052704256014`, `w=0.9393769725245393`,
`beta=6.9420980078773225 /um`, and `n_eff=1.7125472807422166`.
The TE-even propagation constant is `7.288280517750033 /um`.

## Interface, parity, decay, normalization, and orthogonality

The signed profiles use `cos`/`sin` in the core and signed exponential tails
outside. The test suite checks parity directly, checks the tail ratio after one
decay length against `exp(-1)`, and uses separate TE derivative continuity and
TM epsilon-weighted derivative continuity at the interfaces.

For the eight-mode `a=1.0 um` completeness case:

- maximum interface field-continuity residual: `0.0`;
- maximum TE derivative-continuity residual: `1.8673951274195133e-12`;
- maximum TM `(1/n^2) dH_y/dx` continuity residual:
  `6.161737786669619e-15`;
- maximum one-decay-length ratio error: `2.220446049250313e-16`;
- maximum numerical unit-L2 normalization error over an 18-decay-length
  window: `1.903240232081771e-9`;
- maximum pairwise TE L2 / TM dielectric-weighted orthogonality residual:
  `4.003665158430758e-8`.

The baseline test-profile finite-window/grid normalization gate recorded
`4.332910565452153e-6 < 1e-5`. Direct one-sided checks of the exported profiles
recorded TE interface residual `1.1102230246251565e-16`, TM epsilon-weighted
interface residual `3.577385054853721e-10`, parity residual
`2.4424906541753444e-15`, and decay-ratio residual
`1.1102230246251565e-16`. Because baseline within-family orthogonality would be
vacuous, the production gate deliberately runs the non-vacuous eight-mode
reference check and recorded `9.05504872611429e-8 < 1e-5`. A fault-injection
test discontinuates only the exported tail samples and proves the named
interface gate rejects it.

## Independent scikit-fem cross-check

`numerical_slab_modes_1d` independently assembles

`(k0^2 n(x)^2 mass - stiffness) e = beta^2 mass e`

with first-order line elements on `[-4,4] um` and distant homogeneous
Dirichlet endpoints. It does not call `enumerate_slab_modes`; the test patches
that function to raise and the real scikit-fem solve still completes.

At the frozen `0.0025 um` spacing the independent fundamental was:

```text
beta             7.288273449567826 /um
n_eff            1.7979453564614154
analytic n_eff   1.7979471001124279
discrepancy      1.7436510124646531e-6  (< 1e-3)
eigenpair residual 1.3136292933658674e-12  (< 1e-8)
```

Shifting the analytic comparison value upward by `0.002` produces
`analytic_numeric_neff = 0.0020016435385847`, so the strict `< 0.001` check
raises `ConvergenceError`. A deterministic non-symmetric starting vector is
passed to `eigsh`; an added RED/GREEN regression proves identical input gives
exactly identical serialized eigenpair diagnostics on repeat calls.

The test-profile convergence vectors were:

```text
grid spacing (um)       0.01, 0.005
n_eff                   1.7979192005888833, 1.797940125452956
last grid drift         2.0924864072568994e-5  (< 1e-3)

domain half-width (um)  3.2, 4.0
n_eff                   1.7979192005872895, 1.7979192005888833
last domain drift       1.5940582187567998e-12  (< 1e-3)
maximum solve residual  3.27310085352809e-13  (< 1e-8)
```

Additional analytic convergence evidence consumed the frozen controls:

```text
root tolerances             1e-8, 1e-12
fundamental n_eff           identical at 1.7979471001124279; drift 0.0
projection grid (um)        0.01, 0.005
complex amplitudes          0.9719981256312888+0j, 0.9719981322784674+0j
grid amplitude drift        6.647178585339475e-9 (< 1e-3)
Gauss orders                4, 8
complex amplitudes          0.9719981327215805+0j, 0.9719981327215806+0j
quadrature drift            1.1102230246251565e-16 (< 1e-5)
```

The single-carrier test profile records spectral convergence as not applicable.
A controlled temporary production-profile smoke used all nine approved samples,
computed central group index `2.020642630468501`, and passed its five-versus-nine
sample group-index drift gate at `3.3896867535077035e-9 < 1e-3`.

## Projection and probability ledger

The shared `slab_gaussian` source is normalized as a complex signed amplitude
on the declared transverse window before projection against the separately
unit-L2 TE profiles. The baseline ledger is:

```text
TE_even_0 amplitude           0.9719981326938862 + 0j
guided probability           0.9447803699604017
radiation/unrepresented      0.0552196300395983
material absorption          0.0
reflection                   not modelled (0.0 ledger placeholder)
probability closure error    0.0
```

The radiation entry is explicitly described as unrepresented source
probability, not physical propagation loss. TM uses its separate scalar
`H_y` convention and is not compared to the TE result as electromagnetic
power.

## Sweep labels and basis policy

The production grids are the exact approved arrays. The `test` profile uses
the baseline and one off-baseline point per family through the same functions
and gates:

| JSON label | Test values | Policy |
| --- | --- | --- |
| `half_width_um` | `[0.25, 0.20]` | re-enumerate every point |
| `core_index` | `[2.00, 1.90]` | re-enumerate every point |
| `cladding_index` | `[1.44, 1.42]` | re-enumerate every point |
| `wavelength_um` | `[1.55, 1.50]` | re-enumerate every point |
| `source_width_um` | `[0.40, 0.30]` | reuse accepted baseline basis |
| `source_offset_um` | `[0.0, 0.25]` | reuse accepted baseline basis |

The behavior test observes exactly eleven analytic enumeration calls: one
baseline, one non-vacuous multimode orthogonality validation, one alternate
root-tolerance point, and two points in each of four device/frequency families.
Neither source-only family nor grid/quadrature convergence adds a call. The
minimum tracked principal-mode overlap was `0.9980779449759468 >= 0.80`.

## Exact artifact inventory and format validation

The test profile publishes exactly:

```text
1b_geometry.png
1b_allowed_modes.png
1b_photon_projection.png
1b_spatial_amplitude.png
1b_parameter_sweeps.png
1b_convergence.png
1b_results.json
1b_fields.npz
```

There is no `.msh` file. `validate_artifact_inventory` reopens every real
format. JSON has schema version 1, status `test`, UTC/hash/version metadata,
finite explicit complex values, actual `V`, the complete probability ledger,
every analytic/common gate, sweep policy, and all artifact references. Each
device/frequency sweep point retains its `V`, full roots, parity, cutoffs,
`beta`, `n_eff`, and complex projections. NPZ reopens with
`allow_pickle=False`; every array has complete `_real`/`_imag` members. It
includes the coordinate/index arrays, complex source and reconstruction,
signed TE/TM modes, a sign-changing TE profile gradient, explicit source and
modal spectra satisfying `f_m=c_m f_source`, time samples, and a two-dimensional
complex space-time reconstruction. Pillow reopens all six
nonzero PNGs and verifies an embedded `Description` containing
`Experiment 1B`.

A manual visual QA pass inspected all six temporary PNGs. The panels visibly
retain slab boundaries/material labels, signed scalar mode/source curves,
complex projection phase and probability ledger, source-versus-guided
reconstruction, all six sweep labels, and grid/domain convergence thresholds.
The controlled visual directory contained only the exact eight artifacts and
was removed file-by-file after validation.

## Failure preservation

The driver evaluates every gate before entering publication. The failure test
first creates a valid temporary set, rewrites its JSON through the real writer
to valid status `accepted`, records SHA-256 for all eight files, shifts the
frozen `n_eff` target by `0.01`, and requires `te0_neff_target` to reject the
second run. Every SHA is identical afterward, the accepted JSON status remains
accepted, the complete set reopens, and no `.staging-`/`.backup-` directory is
left. The same injected failure against an empty output directory leaves it
empty.

Exact preservation hashes from the final evidence run are recorded in the
final-verification section below.

```text
1b_geometry.png          d561432022a380fb74d52c38d984046398ad204cdefd479a2559a2e89e12b915
1b_allowed_modes.png     765434b635fd9c3681ad0c2034fe72040a196a13d9ecf172dc8e42b0882f9447
1b_photon_projection.png 22d56238f90087d1b604f996844d74dcd64562a5ec4425142a12e7b5c2a2abd6
1b_spatial_amplitude.png 9d76d728c7c5b8c614b9c218e328aa2d550ece24bf0738d5e17e93e51415a963
1b_parameter_sweeps.png  a1884d73b3127872f9a73ced8370ab3645fa39f551b4fc64537496171778a0fc
1b_convergence.png       044a6b7f97c5f1833910ffa91496251eec9e7d0c8f452a24f059ac2425063739
1b_results.json          e650157032ae9d00225d9534193ff63db4a2492c2e1a54da152d1ff65465f4be
1b_fields.npz            cd07933767f1b6b7b315d535bb6d5344ae4b66ea817fe957104f73225b81eaf1
```

## TDD evidence

### Discovery precondition

Before adding package markers, the plan's two exact commands each returned
`Ran 0 tests / NO TESTS RAN`, exit codes `5,5`. This was a scaffold/discovery
defect, not accepted RED evidence.

### Witnessed required RED

After the minimal package markers and before either production module existed:

```text
test_slab_analytic.py:
ModuleNotFoundError: No module named
'experiments.ch01_single_waveguide.slab.slab_analytic'
Ran 1 test
FAILED (errors=1)

test_run_1b.py:
ImportError: cannot import name 'run_1b'
Ran 1 test
FAILED (errors=1)

TASK6_WITNESSED_RED_EXIT_CODES=1,1
```

### Focused GREEN before independent review

```text
test_slab_analytic.py: Ran 7 tests — OK
test_run_1b.py:        Ran 4 tests — OK
```

The first analytic GREEN attempt had one false orthogonality failure of
`1.0614816373029933e-6`: the test trapezoid crossed the discontinuous TM
weight without an interface node. Splitting test quadrature into
cladding/core/cladding regions reduced the independently measured maximum
eight-mode residual to `4.003665158430758e-8`; no production equation changed.

A later determinism test witnessed RED because repeated default `eigsh` starts
changed `n_eff` by `2.220446049250313e-16` and the residual at roughly
`1e-13`. Adding a fixed non-symmetric start made that exact-repeat test GREEN.

The first full regression after Task 6 production code ran 101 tests with only
the anticipated stale source-scaffold assertion failing. Updating that
assertion to the exact declared 1B source inventory made its focused 12-test
suite GREEN while its nested-artifact rejection tests remained active.

## Independent review and review-fix TDD

The first independent read-only review found no Critical issue and five
Important gaps. Each was reproduced before its fix:

- `V=pi/2+1e-6` raised `failed to bracket TE odd branch 1`; the physical
  `u=V` endpoint is now evaluated exactly when it precedes the next pole, and
  the root solve runs two decimal digits tighter so the root remains strictly
  inside the interval;
- a deliberately discontinuous exported profile did not fail the named
  interface gate; gates now sample field and polarization-specific derivative
  continuity, plus parity and decay, while the orthogonality gate is
  non-vacuous;
- root tolerance, grid/quadrature, and spectral sampling were not convergence
  inputs; the controls and strict decisions above are now consumed;
- JSON lacked actual `V` and the probability ledger and mislabeled raw overlap
  as spectral amplitude; JSON/NPZ now retain `f_source`, `c_m`,
  `f_m=c_m f_source`, time, space-time amplitude, and full per-point sweep
  mode/projection records;
- changing source polarization to TM silently ran TE; unsupported non-TE input
  is now rejected before any solve/publication with the required
  complementary-field/power-normalization explanation.

Review RED exit codes were `1,1`. The review-fix focused GREEN was:

```text
test_slab_analytic.py: Ran 9 tests in 0.086s — OK
test_run_1b.py:        Ran 6 tests in 3.724s — OK
TASK6_REVIEW_GREEN_EXIT_CODES=0,0
```

The independent re-review verdict was **Approve**, with no remaining Critical
or Important finding. It independently reproduced the near-cutoff result and
confirmed exact spectral identity error `0.0` plus production space-time shape
`(5, 3201)`. Its sole Minor note is intentional profile separation: the
single-carrier `test` result documents rather than executes the production-only
five-versus-nine spectral gate; the controlled temporary production smoke
executes that path.

## Final verification

Fresh canonical discovery after all review fixes:

```text
python -m unittest discover -s notes\07_photon_modes_waveguides_and_loss -p test_*.py -v
Ran 105 tests in 6.120s
OK
TASK6_FINAL_CANONICAL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for both production modules and both Task 6
test modules. The controlled temporary production smoke published status
`accepted` only in its temporary directory, reopened the exact eight-file
inventory, used nine spectral samples, and had no failed gate. The directory
was removed by `TemporaryDirectory`; no production asset was touched.

Final safety scan:

```text
TASK6_TEMP_OR_INTERNAL_COUNT=0
TASK6_BASELINE_STATUS=planned
real slab inventory: README.md, 178 bytes
baseline_parameters.json SHA-256:
FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
```

## Protected-directory evidence

The real slab asset directory still contains exactly one file:

```text
README.md  178 bytes
```

The frozen baseline remains `planned`. The four protected hashes currently
match the pre-Task-6/Task-5 record:

```text
notes.md                 55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md      AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py   7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json          C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

The concurrently user-owned root `notes.md` was never edited or restored.

## Self-review and concerns

Mutation review is covered by behavioral tests for wrong TE/TM equations,
missed branch intervals, accepted poles/duplicates, magnitude-only/parity
loss, wrong evanescent tail, TE derivative reuse for TM, core-only
normalization, wrong TM inner product, analytic-enumerator reuse by the FEM
check, wrong eigenproblem sign/units, unenforced shifted targets,
nondeterministic eigen diagnostics, intensity rather than signed-amplitude
projection, stale device modes, needless source-only solves, missing/extra or
malformed artifacts, mesh leakage, baseline/asset mutation, gate failure on
an empty destination, and byte changes to a prior valid accepted set.

No production results were accepted or published in this task; the only
generated artifacts were controlled `test` outputs in temporary Notes 7
directories, plus one controlled production-profile smoke whose `accepted`
artifacts existed only inside an automatically removed temporary directory.
Production sampling was not published because Task 6 explicitly requires the
real asset directory to remain at its pre-production README-only state.

## Controller Fix Round 1

### Findings, covering tests, and witnessed RED

Two controller findings were reproduced with regressions before changing the
production implementation:

- `test_higher_order_branch_survives_sub_endpoint_offset_cutoff_delta` sets the
  higher odd-parity cutoff to `3*pi/2`, requests the representable positive
  increment `5e-12 < 10*root_tolerance`, and requires TE and TM orders
  `[0, 1, 2, 3]`, positive `w`, an in-interval root, no per-family duplicate,
  and a characteristic residual below the authoritative `1e-12` tolerance.
- `test_production_spectral_envelope_uses_frozen_sigma_omega_convention`
  requires the production source amplitude convention
  `exp[-(omega-omega0)^2/(4 sigma_omega^2)]` with
  `sigma_omega/omega0=1e-3`, its endpoint-to-carrier amplitude ratio at relative
  offset `5e-4`, and the exact identities `f_m=c_m f_source` in both returned
  records and reconstruction arrays.

The initial focused RED diagnostics were:

```text
near-cutoff regression:
  emitted orders [0, 1, 2], expected [0, 1, 2, 3]
spectral-envelope regression:
  actual endpoint ratio 0.6065306219395008
  expected endpoint ratio 0.9394130628
TASK6_CONTROLLER_FIX1_RED_EXIT_CODES=1,1
```

After replacing tolerance-sized endpoints, the strengthened root regression
also witnessed the remaining cancellation error before the stable pair
evaluation was added:

```text
AssertionError: 7.297691908962265e-08 not less than 1e-12
Ran 1 test in 0.001s
FAILED (failures=1)
TASK6_CONTROLLER_FIX1_PAIR_RED_EXIT_CODE=1
```

### Implementation and numerical evidence

`slab_analytic.py` now starts each branch at the machine-adjacent interior
value `nextafter(cutoff, +inf)` and excludes a trigonometric pole with
`nextafter(pole, -inf)`. A branch ending at the regular physical boundary
`u=V` is parameterized and bracketed in `w`, avoiding any tolerance-sized
endpoint displacement. The characteristic is evaluated directly from its
emitted `(u,w)` pair, while all conversions use difference-of-squares products
instead of subtracting nearly equal squares. The public root tolerance remains
exactly `1e-12`; the internal Brent solve remains two decimal digits tighter,
not weaker. Pole rejection and the existing per-polarization duplicate gate
remain active.

For the controller regression, the requested values and emitted roots were:

```text
requested V-(3*pi/2)       5e-12
represented requested gap  4.999556324492005e-12
internal normalized V      4.712388980389690
machine-interior u          4.712388980389689

TE orders                   [0, 1, 2, 3]
TE order-3 w                2.356309304775070e-11
TE characteristic residual 4.1045691891743045e-15
TE unique roots             4

TM orders                   [0, 1, 2, 3]
TM order-3 w                1.2215127626789783e-11
TM characteristic residual 4.1435175607415036e-15
TM unique roots             4
```

The physical differences between `u` and `V`, and between `n_eff` and the
cladding index, are below binary64 resolution in this constructed case. The
record therefore retains the solved positive `w`, represents `u` at the
machine-adjacent interior float, and represents guided `n_eff` as
`nextafter(n_clad, n_core)`; the direct pair residual above is the applicable
equation check.

`run_1b.py` now uses the frozen `sigma_omega/omega0=1e-3` directly. It retains
the raw complex source envelope, normalizes the discrete spectral amplitudes,
forms `f_m=c_m f_source`, and uses those same modal amplitudes in the
space-time reconstruction. No half-width substitution remains. The focused
result is:

```text
raw endpoint/carrier amplitude ratio        0.9394130628134758
normalized endpoint/carrier amplitude ratio 0.9394130628134758
sum |f_source|^2                            1.0000000000000002
expected exp(-0.0625)                       0.9394130628134758
```

### GREEN, production smoke, and full regression

Fresh focused GREEN after both fixes:

```text
test_slab_analytic.py: Ran 10 tests in 0.089s — OK
test_run_1b.py:        Ran 7 tests in 3.865s — OK
TASK6_CONTROLLER_FIX1_GREEN_EXIT_CODES=0,0
```

A controlled production-profile run published only inside a Notes 7
`TemporaryDirectory`. It returned `accepted`, had no failed gate, reopened the
exact eight-file inventory, and was removed afterward:

```text
1b_allowed_modes.png
1b_convergence.png
1b_fields.npz
1b_geometry.png
1b_parameter_sweeps.png
1b_photon_projection.png
1b_results.json
1b_spatial_amplitude.png

spectral samples                   9
central group index                2.020642630468501
five-versus-nine group-index drift 3.3905962482094765e-09
space-time array shape             (5, 3201)
failed gates                       []
```

The driver failure-preservation behavior remains covered by
`test_failed_gate_publishes_nothing_and_preserves_prior_temporary_set`, which
passed in the focused driver suite and again in canonical discovery.

Fresh full Notes 7 discovery after the controller fixes:

```text
python -m unittest discover -s experiments -p test*.py -v
Ran 107 tests in 5.906s
OK
TASK6_CONTROLLER_FIX1_FULL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for the two implementation modules and two
Task 6 test modules.

### Files changed and protected-directory evidence

Controller Fix Round 1 changed only:

```text
experiments/ch01_single_waveguide/slab/slab_analytic.py
experiments/ch01_single_waveguide/slab/run_1b.py
experiments/ch01_single_waveguide/slab/test_slab_analytic.py
experiments/ch01_single_waveguide/slab/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
```

Final protection evidence is unchanged:

```text
baseline status            planned
baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
real slab asset inventory  README.md, 178 bytes
Task 6 temporary dirs      0

notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

### Round 1 self-review and concerns

The new tests would fail if a fixed/tolerance-scaled endpoint offset returns,
if a higher-parity branch is skipped, if a pole or duplicate is emitted, if
the stable `w` solve is converted back through cancellation, if the frozen
spectral sigma is treated as a half-width, or if the corrected amplitude is
used only for reporting but not modal spectra/reconstruction.

The only numerical edge to call out is binary64 representation at deliberately
sub-ulp confinement: `u` and `n_eff` cannot encode the full mathematical
distance from their physical boundaries. The positive solved `w`, direct
characteristic residual, machine-interior `u`, and directed `n_eff` rounding
make that limitation explicit without changing the authoritative tolerance.
No real asset, frozen parameter record, authoritative note, or 1A artifact was
edited or restored.

## Controller Fix Round 2

### High-order RED and contract tests

The order-45 and order-200 cutoff-adjacent probes were first encoded in
`test_high_order_cutoff_roots_expose_and_obey_float_residual_contract`. For
each TE/TM branch it requires an explicit requested solve tolerance, observed
returned-pair residual, conditioning/ULP machine floor, and enforced effective
residual tolerance. `test_returned_root_validation_rejects_pair_outside_effective_tolerance`
supplies an inconsistent pair and requires rejection rather than diagnostic-only
reporting. The driver inventory test now requires the four fields in persisted
mode records.

The witnessed RED was:

```text
high-order contract:
  AttributeError: 'SlabMode' object has no attribute 'requested_root_tolerance'
enforcement mutation:
  AttributeError: module 'slab_analytic' has no attribute '_validate_returned_root'
Ran 2 tests in 0.003s
FAILED (errors=2)
TASK6_FIX2_ANALYTIC_RED_EXIT_CODE=1

driver serialization:
  AssertionError: required residual-contract fields were not a subset
Ran 1 test in 0.983s
FAILED (failures=1)
TASK6_FIX2_DRIVER_RED_EXIT_CODE=1
```

The pre-fix probes reproduced the controller finding exactly:

```text
order 45 TE residual   1.0048123841868874e-12
order 45 TM residual   1.0020728753712797e-12
order 200 TE residual  1.7857886709770090e-11
order 200 TM residual  1.7857886709799870e-11
requested tolerance    1.0000000000000000e-12
```

### Returned-float residual contract and enforcement

Every `SlabMode` now carries four distinct values:

```text
requested_root_tolerance
characteristic_residual
machine_residual_floor
effective_residual_tolerance
```

The requested value continues to control the Brent root solve and remains
`1e-12` for the frozen baseline. It is not silently rewritten. The separate
machine floor is the sum of:

1. the absolute local transverse-characteristic derivative times one ULP of
   returned `u`, plus the interface factor times one ULP of returned `w`; and
2. a conservative binary64 evaluation allowance
   `gamma_8 * max(1, |u|, |transverse|, |factor*w|)`, where
   `gamma_8 = 8*eps/(1-8*eps)`.

The effective returned-pair residual tolerance is
`max(requested_root_tolerance, machine_residual_floor)`. Before a mode is
appended, `_validate_returned_root` recomputes the characteristic residual,
rejects non-finite diagnostics, and raises if the residual exceeds that
effective tolerance. Thus a branch cannot be silently emitted outside the
declared bound. It is also never silently dropped: an unrepresentable or
invalid result fails the enumeration with a branch-labelled error.

For pole-ended intervals, the initial Brent result is further polished within
its sign-changing pole-free bracket until the endpoints are adjacent binary64
values; the endpoint with the lower residual is retained. This was required
because enabling enforcement exposed a non-cutoff TE order-2 residual of
`2.3305801732931286e-12` above its then-effective
`1.1080413832632768e-12`. Adjacent-float polishing corrected that solver
representation without weakening the requested tolerance.

Exact post-fix high-order evidence:

```text
order 45, V=70.68583470577535, V-cutoff=5.002220859751105e-12
  TE u=70.68583470577533, w=3.5351725471909733e-10
     residual=1.0048123841868874e-12
     machine/effective tolerance=1.1300693933549993e-12
  TM u=70.68583470577533, w=1.8326192468501003e-10
     residual=1.0020728753712797e-12
     machine/effective tolerance=1.1300693933549975e-12

order 200, V=314.1592653589843, V-cutoff=5.002220859751105e-12
  TE u=314.15926535898427, w=1.572111160752767e-09
     residual=1.785788670977009e-11
     machine/effective tolerance=1.8415945669486356e-11
  TM u=314.15926535898427, w=8.149824257342498e-10
     residual=1.785788670979987e-11
     machine/effective tolerance=1.8415945669486350e-11
```

Both high-order families still include every order through the requested
cutoff-adjacent branch; pole and per-family duplicate rejection remain in
place. The Round 1 production spectral convention is unchanged and its
`0.9394130628` regression remains GREEN.

### GREEN and full regression

Fresh focused results:

```text
test_slab_analytic.py: Ran 12 tests in 0.118s — OK
test_run_1b.py:        Ran 7 tests in 3.927s — OK
TASK6_FIX2_FOCUSED_EXIT_CODES=0,0
```

Fresh complete Notes 7 discovery:

```text
python -m unittest discover -s experiments -p test*.py -v
Ran 109 tests in 6.080s
OK
TASK6_FIX2_FULL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for both implementation modules and both
Task 6 test modules.

### Files changed, protection, and self-review

Round 2 changed only:

```text
experiments/ch01_single_waveguide/slab/slab_analytic.py
experiments/ch01_single_waveguide/slab/test_slab_analytic.py
experiments/ch01_single_waveguide/slab/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
```

Protection evidence remains:

```text
baseline status            planned
baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
real slab asset inventory  README.md, 178 bytes
Task 6 temporary dirs      0

notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Self-review specifically checked low-order target stability, higher-parity
branch retention, pole exclusion, duplicate rejection, both high-order
parities and polarizations, enforcement failure on a bad pair, and JSON
publication of the distinct tolerances. The effective floor is intentionally
local and conservative rather than an empirical order-based constant. Its
growth at large `u` makes the binary64 conditioning visible; it does not relax
the requested solve tolerance or hide a solver failure. No protected file or
real artifact was edited, restored, or published.

## Controller Fix Round 3

### Exact-boundary RED

`test_one_ulp_above_cutoff_raises_instead_of_dropping_branch` fixes order 45
and checks the two distinct binary64 cases:

- at `V=cutoff`, no order-45 branch exists and the last TE order remains 44;
- at `V=nextafter(cutoff,+inf)`, the continuous branch exists but no binary64
  `u` lies strictly between the cutoff and `V`, so enumeration must raise a
  deterministic representation exception rather than return or omit a mode.

Before the implementation change, the second case was silently skipped:

```text
AssertionError: RuntimeError not raised
Ran 1 test in 0.014s
FAILED (failures=1)
TASK6_FIX3_RED_EXIT_CODE=1
```

The exact boundary values were:

```text
order       45
parity      odd
cutoff      70.68583470577035  (0x1.1abe4b73fefb5p+6)
V           70.68583470577036  (0x1.1abe4b73fefb6p+6)
V relation  nextafter(cutoff, +inf)
```

### Deterministic representation failure

`RootRepresentationError`, a `RuntimeError` subclass, now identifies the case
where `cutoff < V` but `nextafter(cutoff,+inf) >= V`. The check occurs before
any root solve or `SlabMode` construction, so it cannot serialize a fabricated
root. It replaces only the former silent `continue`; the earlier
`if not cutoff < V: continue` remains unchanged for the ordinary no-branch
case.

The exact emitted exception is:

```text
RootRepresentationError:
cannot represent guided root: polarization=TE parity=odd order=45 cutoff=70.68583470577035 V=70.68583470577036; no binary64 interior u exists
```

This supplies polarization, parity, order, cutoff, and `V` in deterministic
branch order. The Round 2 order-45/order-200 represented-root test remains
GREEN, including its per-mode requested/effective residual contract.

### GREEN and full verification

Targeted GREEN:

```text
exact one-ULP representation case                         ok
order-45/order-200 returned-float residual contract       ok
representable 3*pi/2 + 5e-12 cutoff-adjacent branches     ok
Ran 3 tests in 0.029s
OK
TASK6_FIX3_TARGETED_EXIT_CODE=0
```

Fresh focused analytic suite:

```text
test_slab_analytic.py: Ran 13 tests in 0.118s — OK
TASK6_FIX3_ANALYTIC_EXIT_CODE=0
```

Fresh complete Notes 7 discovery:

```text
python -m unittest discover -s experiments -p test*.py -v
Ran 110 tests in 6.070s
OK
TASK6_FIX3_FULL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for the changed implementation and test
modules.

### Files, prior diff inventory, and protection

Round 3 changed only:

```text
experiments/ch01_single_waveguide/slab/slab_analytic.py
experiments/ch01_single_waveguide/slab/test_slab_analytic.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
```

The Round 2 file inventory above intentionally and accurately includes
`experiments/ch01_single_waveguide/slab/test_run_1b.py`: that prior change added
the persisted residual-contract field assertion. Round 3 made no further
driver-test change.

Protected state remains unchanged:

```text
baseline status            planned
baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
real slab asset inventory  README.md, 178 bytes
Task 6 temporary dirs      0

notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Self-review found no alternate silent path at this boundary: `V<=cutoff`
continues as a physical no-branch condition, exactly one-ULP positive width
raises, wider representable branches solve and receive the Round 2 residual
validation, and a failed enumeration returns no mode record for the
unrepresentable branch. The spectrum fix and all protected state are
unchanged.

## Production-entry fix round

### Required pre-fix snapshot

Before editing the driver, its test, or this report, exact copies were created
with `apply_patch` under:

```text
snapshots/task-6-production-entry-fix-before/run_1b.py
snapshots/task-6-production-entry-fix-before/test_run_1b.py
snapshots/task-6-production-entry-fix-before/task-6-report.md
```

The copies were compared with the source files before the fix and matched
byte-for-byte:

```text
run_1b.py         42776 bytes  FDD870FAAE29D0FD8EF0E21E91279A1AA139B831A318AE199CBF003FFDDF0D1C
test_run_1b.py    13704 bytes  71B3C890C7C17EC7FA4B1A54B0B3657FD643241FF15DC97A4342BD524DEC84C0
task-6-report.md  34944 bytes  98627E980B31089BCF68F408D13F8C81F734DBF3AECB5B9545543E42AD75B7D3
```

### Direct-file RED

`test_driver_file_path_cli_bootstraps_notes_package_root` launches the real
driver with `sys.executable` and its absolute file path, sets the subprocess
working directory to the workspace root, and removes `PYTHONPATH` from the
child environment. It first requires `--help` argument parsing, then executes
an explicit temporary `--profile test` run and reopens the exact artifact
inventory. The initial `--help` step reproduced the Task 10 blocker before any
numerical work:

```text
test_driver_file_path_cli_bootstraps_notes_package_root ... FAIL

AssertionError: 1 != 0 : Traceback (most recent call last):
  File "D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\run_1b.py", line 26, in <module>
    from experiments.common.convergence import (
ModuleNotFoundError: No module named 'experiments'

Ran 1 test in 0.562s
FAILED (failures=1)
TASK6_PRODUCTION_ENTRY_RED_EXIT_CODE=1
```

### Minimal validated bootstrap

`run_1b.py` now performs a bootstrap only when `__package__` is `None` or the
empty string, which is the direct-file execution case. Before the first
third-party or project import it:

1. resolves `Path(__file__)`;
2. requires the exact ancestor sequence
   `slab/ch01_single_waveguide/experiments/07_photon_modes_waveguides_and_loss/notes`;
3. reconstructs and compares the exact expected driver path;
4. requires `experiments/__init__.py`; and
5. inserts the validated Notes 7 root into this process's `sys.path` only when
   absent.

There is no current-working-directory dependency and no persistent or parent
environment mutation. Normal package imports return before any validation or
path operation. `test_entry_bootstrap_is_import_noop_and_rejects_unexpected_ancestry`
records `sys.path`, confirms an imported call is a no-op, injects an unexpected
`__file__` under direct-execution semantics, requires the labelled ancestry
error, and confirms `sys.path` remains byte-for-byte/order-for-order unchanged.

### GREEN and direct CLI evidence

Targeted entry tests:

```text
test_driver_file_path_cli_bootstraps_notes_package_root ... ok
test_entry_bootstrap_is_import_noop_and_rejects_unexpected_ancestry ... ok
Ran 2 tests in 2.660s
OK
TASK6_PRODUCTION_ENTRY_TARGETED_EXIT_CODE=0
```

The subprocess test's temporary test-profile run returned exit `0`, persisted
`status="test"`, and reopened exactly:

```text
1b_allowed_modes.png
1b_convergence.png
1b_fields.npz
1b_geometry.png
1b_parameter_sweeps.png
1b_photon_projection.png
1b_results.json
1b_spatial_amplitude.png
```

The temporary directory was removed on context exit. A separate direct
file-path `--help` invocation from the workspace root with `PYTHONPATH`
removed returned:

```text
usage: run_1b.py [-h] [--parameters PARAMETERS] [--output-dir OUTPUT_DIR]
                 [--profile {production,test}]
DIRECT_HELP_EXIT=0
```

No production profile or real-asset output path was used.

### Focused, canonical, and syntax verification

Fresh Task 6 suites:

```text
test_slab_analytic.py: Ran 13 tests in 0.121s — OK
test_run_1b.py:        Ran 9 tests in 6.489s — OK
TASK6_PRODUCTION_ENTRY_FOCUSED_EXIT_CODES=0,0
```

Fresh canonical discovery, including the concurrently completed Tasks 7–10
test modules:

```text
python -m unittest discover -s experiments -p test*.py
Ran 155 tests in 265.859s
OK
TASK6_PRODUCTION_ENTRY_CANONICAL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for `run_1b.py` and `test_run_1b.py`.

### Preservation, files changed, and self-review

This fix changed or added only:

```text
experiments/ch01_single_waveguide/slab/run_1b.py
experiments/ch01_single_waveguide/slab/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-before/run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-before/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-before/task-6-report.md
```

Final driver/test hashes before this report append were:

```text
run_1b.py       1DBCFDC1FD943ABBAB9405C3A8977C6CF41D504B811C0FA18E1A4D03982EE1C0
test_run_1b.py  9FE1EE267A072C75EA492F37A1163A200057F26A52B1D5B0E8431BEC4CF1C518
```

Protected state is unchanged:

```text
baseline status            planned
baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
real slab asset inventory  README.md, 178 bytes
Task 6 temporary dirs      0

notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Self-review checked direct execution with no `PYTHONPATH`, argument parsing,
full temporary CLI execution, exact artifact validation, package-import
invariance, ancestry rejection before mutation, no environment writes, and no
real publication. The scientific solver, spectrum convention, root-residual
contract, CLI arguments/defaults, and imported package behavior were not
changed. No remaining blocker was found for the approved Task 10 entry point;
independent review is still required before Task 10 resumes.

## Production-entry fix Round 1

### Byte-exact pre-fix snapshot

Before this round changed the driver, driver test, or report, `apply_patch`
created:

```text
snapshots/task-6-production-entry-fix-1-before/run_1b.py
snapshots/task-6-production-entry-fix-1-before/test_run_1b.py
snapshots/task-6-production-entry-fix-1-before/task-6-report.md
```

Each snapshot matched its pre-fix source byte-for-byte:

```text
run_1b.py        1DBCFDC1FD943ABBAB9405C3A8977C6CF41D504B811C0FA18E1A4D03982EE1C0
test_run_1b.py   9FE1EE267A072C75EA492F37A1163A200057F26A52B1D5B0E8431BEC4CF1C518
task-6-report.md 47229353100D5105CBA59D57C80E85EE45468E8A7C0A8B7C0563CD97874CC666
```

### Shadow-package RED

`test_direct_entry_promotes_validated_root_ahead_of_shadow_package` creates a
real temporary `experiments/__init__.py` that raises if imported. It launches
the driver by file path from the workspace root with this child-only path
order:

```text
PYTHONPATH=<shadow root>;<Notes root>\.;<Notes root>
```

Thus the shadow package is first and two lexically equivalent spellings of the
valid Notes root appear later. Before the fix, the bootstrap observed the
literal Notes-root string somewhere in `sys.path`, declined to promote it, and
the project import resolved to the shadow package:

```text
test_direct_entry_promotes_validated_root_ahead_of_shadow_package ... FAIL

AssertionError: 1 != 0 : Traceback (most recent call last):
  File "...\slab\run_1b.py", line 62, in <module>
    from experiments.common.convergence import (
  File "...\task6-entry-shadow-...\experiments\__init__.py", line 1, in <module>
    raise RuntimeError("shadow experiments package imported")
RuntimeError: shadow experiments package imported

Ran 1 test in 0.557s
FAILED (failures=1)
TASK6_PRODUCTION_ENTRY_FIX1_RED_EXIT_CODE=1
```

### Narrow normalization and precedence fix

After the existing `Path(__file__).resolve()` ancestry and package-marker
validation succeeds, the bootstrap now builds a lexical key for the validated
absolute Notes root with `normpath` and `normcase`. It applies the same
key-building operation only to absolute string/path-like `sys.path` entries,
removes entries whose key exactly equals the validated key, and inserts the
canonical resolved Notes root at `sys.path[0]`.

This deliberately does not resolve, stat, or follow any caller-supplied path.
Relative, empty, non-path, and unrelated absolute entries are not treated as
equivalent and retain their original relative order. There is no broad path
deletion and no current-working-directory trust. Under normal package import,
the existing early return still precedes every normalization or mutation.

The safety regression explicitly supplies a relative unvalidated entry, an
unrelated absolute entry, `Notes root/.`, the canonical Notes root, and a
case-varied Notes root. It requires the exact result:

```text
[canonical validated Notes root, relative unvalidated entry, unrelated absolute entry]
```

### GREEN verification

Targeted direct-entry regressions:

```text
test_direct_entry_promotes_validated_root_ahead_of_shadow_package ... ok
test_driver_file_path_cli_bootstraps_notes_package_root ... ok
test_entry_bootstrap_is_import_noop_and_rejects_unexpected_ancestry ... ok
Ran 3 tests in 3.636s
OK
TASK6_PRODUCTION_ENTRY_FIX1_TARGETED_EXIT_CODE=0
```

Fresh Task 6 focused suites:

```text
test_slab_analytic.py: Ran 13 tests in 0.122s — OK
test_run_1b.py:        Ran 10 tests in 7.386s — OK
TASK6_PRODUCTION_ENTRY_FIX1_FOCUSED_EXIT_CODES=0,0
```

Fresh canonical discovery across the expanded Notes 7 suite:

```text
python -m unittest discover -s experiments -p test*.py
Ran 156 tests in 250.564s
OK
TASK6_PRODUCTION_ENTRY_FIX1_CANONICAL_EXIT_CODE=0
```

`py_compile` returned exit code `0` for the driver and driver test.

### Preservation, files, and self-review

This round changed or added only:

```text
experiments/ch01_single_waveguide/slab/run_1b.py
experiments/ch01_single_waveguide/slab/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-1-before/run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-1-before/test_run_1b.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/snapshots/task-6-production-entry-fix-1-before/task-6-report.md
```

Final driver/test hashes before this report append:

```text
run_1b.py       1449DD4867FA96DDB7372989C6DEA010B7FC63F29D8DA9E7053A67036935EC1F
test_run_1b.py  FB36225541E17B802B5F3FBE1E01EE8D4E653645E54AABD5CC9DE3B73DD7EF20
```

Protected state remains unchanged:

```text
baseline status            planned
baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
real slab asset inventory  README.md, 178 bytes
Task 6 temporary dirs      0

notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Self-review covered a real shadow package, duplicate dot/case/canonical Notes
root spellings, preservation of unvalidated entries, package-import no-op,
ordinary direct CLI/test-profile execution, and the full scientific regression
suite. No production profile ran, no real asset was published, and no status or
protected document changed. Per controller direction, the two Minor findings
remain explicitly deferred: shallow unexpected paths can still surface an
incidental `IndexError`, and there is no dedicated package-marker reparse
regression. Neither deferred item was broadened into this precedence fix.
