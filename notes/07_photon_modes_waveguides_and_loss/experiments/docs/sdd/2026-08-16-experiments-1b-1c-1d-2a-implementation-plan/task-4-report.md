# Task 4 report — shared modal analysis and two-guide algebra

## Status

Implemented and verified the shared vector-overlap, analytic-source projection,
classification, Hungarian tracking, unrenormalized probability ledger,
real-field diagnostics, spectral group response, localized-basis Gram algebra,
Gram-aware beta projection, and exact symmetric transfer layer.  The numerical
checkpoint uses a real coarse FEMWELL mode; the exact two-guide checkpoint uses
orthonormalized synthetic plus/minus fields represented on that faithful FEM
basis.  No accepted result artifact was created.

## Files changed

- Created `experiments/common/modal_analysis.py`.
- Created `experiments/common/test_modal_analysis.py`.
- Created this `task-4-report.md`.
- No Task 1--3 production module, experiment driver, root note, 1A file,
  environment file, asset, or accepted artifact was changed.

## Implemented conventions and interfaces

- `vector_overlap` delegates to FEMWELL 0.1.12 `calculate_overlap`, including
  its automatic interpolation path for unequal modal bases and its
  left-conjugated product
  `0.5 integral(cross(conj(E_i), H_j) + cross(E_j, conj(H_i)))`.
- `source_mode_overlap` assembles the same product as a `skfem.Functional` at
  the mode quadrature coordinates.  The Task 2 source is normalized by the
  physical time-averaged `0.5 Re(E x H*)` integral in SI units, whereas
  FEMWELL's self-overlap has no remaining physical factor of one half after
  symmetrization.  Each analytic field is therefore mapped onto the FEM
  micrometre-coordinate measure by `1e-6 / sqrt(2)`, preserving one-watt power
  in the FEMWELL product.
- `classify_mode` uses strict
  `n_clad < real(n_eff) < n_core`, positive forward modal power, integrated
  transverse `|E_x|^2/(|E_x|^2+|E_y|^2)`, and a 0.5 TE/TM split.  It returns no
  parity without an explicit geometry flag.  Axis `x` reflects the x
  coordinate about zero; axis `y` reflects y.
- `track_modes` minimizes the negative absolute overlap matrix with
  `scipy.optimize.linear_sum_assignment`; it does not sort by eigenvalue or
  choose each row greedily.  Sequence positions are the recorded indices.
- `probability_ledger` calculates retained power directly from
  `sum(abs(amplitude)^2) / source_power`.  It never rescales coefficients.
  A small overshoot remains visible as closure error with zero residual
  channel; an overshoot above `1e-3` raises.
- Effective area is the transverse-electric
  `(integral |E_t|^2)^2 / integral |E_t|^4` in square micrometres.  Core
  confinement is the named-core fraction of the full relative-permittivity
  weighted electric-energy integral.  Longitudinal Poynting samples retain
  the signed `0.5 Re(E_x conj(H_y) - E_y conj(H_x))` values.
- `group_response` converts beta from inverse micrometres to inverse metres
  before differentiating, and returns `beta1_s_per_m`, `beta2_s2_per_m`, group
  index, and group velocity.
- `localized_basis` uses columns
  `[[1,1],[1,-1]]/sqrt(2)` and exports the global Gram matrix, actual localized
  Gram matrix, and Frobenius deviation from identity.
- `projected_beta_matrix` applies
  `G^{-1} C^H diag(beta) C` through `numpy.linalg.solve`.  Hermiticity and
  finiteness are checked, and a Gram deviation above `1e-3` is rejected.
- `symmetric_transfer` uses the declared `exp(+i beta z)` convention, retains
  signed `kappa=(beta_plus-beta_minus)/2`, and derives both lengths from
  `abs(kappa)`.

## TDD evidence

### Initial RED — missing Task 4 module

Command run after the complete behavioral test file existed and before any
Task 4 production code existed:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_modal_analysis.py' -v
```

Output (exit 1):

```text
experiments.common.test_modal_analysis ... ERROR
ModuleNotFoundError: No module named 'experiments.common.modal_analysis'
Ran 1 test in 0.000s
FAILED (errors=1)
```

This was the intended missing-feature boundary, not a test setup error.

### First focused GREEN

The same command after the minimal implementation returned exit 0:

```text
test_probability_ledger_closes_without_renormalizing_an_overshoot ... ok
test_quadratic_beta_curve_has_exact_group_derivatives_with_unit_conversion ... ok
test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign ... ok
test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity ... ok
test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution ... ok
test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units ... ok
Ran 6 tests in 0.286s
OK
```

### Integration defect and source-normalization RED/GREEN

The first real source-ledger evidence calculation correctly failed instead of
renormalizing a bad ledger:

```text
ValueError: guided probability exceeds one beyond the numerical closure tolerance
```

Boundary diagnostics reproduced the cause:

```text
mode self power                    = 1.0
analytic source quadrature power  = 2.0000794811051863
source overlap before correction  = 1.4129454800653383
guided probability before fix     = 1.9964149296370692
```

The source itself remained a correct physical one-watt Task 2 source.  The
factor of two arose only at the Task 4 boundary: Task 2 retained the physical
time-average factor `0.5`; FEMWELL's symmetrized self-overlap does not.  No
Task 2 module was changed.

A regression was added before the boundary fix.  It independently assembled
unit source power under the FEMWELL convention, required a valid real-mode
ledger, and changed the expected mixed product to the derived
`1e-6/sqrt(2)` field conversion.  Focused output went RED for the intended
factor `sqrt(2)` (exit 1):

```text
test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units ... FAIL
Max absolute difference among violations: 0.41384215
Max relative difference among violations: 0.41421356
ACTUAL:  1.375738-0.322120j
DESIRED: 0.972793-0.227773j
Ran 6 tests in 0.296s
FAILED (failures=1)
```

Changing only the Task 4 source-to-FEM conversion made the same focused command
GREEN.  The final focused run after self-review returned:

```text
Ran 6 tests in 0.306s
OK
```

## Real FEM mode and source/ledger evidence

Fresh-process checkpoint geometry: a `1.0 x 0.5 um`, index-2.0 rectangle in
index-1.44 cladding, `4 x 4 um` domain, order 1, 0.20 um core resolution,
0.50 um default resolution, 1.55 um wavelength, two requested modes, and
search index 1.8.

```text
triangle_count=364
n_eff_te=(1.680445889684982+0j)
n_eff_tm=(1.6310567831746265+0j)
vector_self_overlap=(1.0000000000000002+0j)
source_power_w=(1.0000000000000004+0j)
source_overlap=(0.9727933379494861-0.22777310302059778j)
source_guided_probability=0.99820746481853495
source_radiation_or_unrepresented_probability=0.0017925351814650492
source_closure_error=0
te_fraction=0.98747348668416357; label=TE; symmetry=even; bound=True
tm_fraction=0.018542962726098778; label=TM; bound=True
effective_area_um2=0.77194182820802015
core_confinement=0.78992294454567757
```

The analytic source used the frozen 1C spatial widths `0.45 x 0.30 um`, a
centred x-polarized Jones vector, silica background impedance, finite
`[-2,2] x [-2,2] um` bounds, and a deliberately nonzero phase `0.23 rad` to
exercise complex conjugation.  Shifting only source phase by `0.41 rad`
multiplies the overlap by `exp(-0.41i)`, as required for a left source.

Signed Poynting samples at four real in-domain points were:

```text
[1.4536547245235114, 0.29916987379122123,
 0.6056936331562609, 0.8571253122378065]
```

Negating H alone returned the exact negatives, so an absolute-value or
magnitude-only implementation cannot satisfy the regression.

## Tracking and ledger-gate evidence

The synthetic current overlap matrix was arranged so a greedy first-row
choice is globally wrong:

```text
absolute overlap matrix = [[0.90, 0.81],
                           [0.85, 0.10]]
Hungarian assignments   = [(previous 0, current 1, overlap 0.81),
                           (previous 1, current 0, overlap 0.85)]
```

The ambiguity boundary remained explicit:

```text
overlap=0.79000000000000004
accepted=False
reason=overlap 0.790000 is below minimum 0.800000
```

The independent ledger fixture gave guided `0.49`, residual `0.51`, and zero
closure error.  A guided probability `1.0005` was not rescaled: it retained
guided `>1`, residual `0`, and closure error `0.0005`.  Guided probability
`1.002` raised rather than being normalized into acceptance.

## Exact synthetic 2A algebra evidence

The plus/minus fields were Gram-Schmidt orthonormalized with the FEMWELL vector
product, then treated as synthetic even/odd global supermodes.  The exported
matrices were:

```text
C = [[ 0.7071067811865475,  0.7071067811865475],
     [ 0.7071067811865475, -0.7071067811865475]]

G = [[9.999999999999999e-01, 8.865115929175827e-17],
     [8.865115929175827e-17, 9.999999999999999e-01]]

||G-I||_F = 2.0092276967955128e-16
```

For `beta_plus=10 /um` and `beta_minus=8 /um`:

```text
B_local = [[9.0, 0.9999999999999992],
           [0.9999999999999992, 9.0]] /um
kappa = 1 /um
L_50_50 = 0.78539816339744828 um
L_transfer = 1.5707963267948966 um
max |global evolution - reduced formula| = 2.2204460492503131e-16
```

The matrix is Hermitian to roundoff.  A separate small non-identity Hermitian
Gram fixture proves that the implementation actually uses `G^{-1}` rather than
silently assuming identity.  A diagonal perturbation to `1.002` gives
Frobenius deviation `0.002` and raises at the specified `1e-3` validity gate.

For the quadratic synthetic spectral curve, the independently declared SI
derivatives and returned response were:

```text
beta1 = 6.0e-9 s/m
beta2 = 3.9999999999999865e-24 s^2/m  (target 4.0e-24)
group_index = 1.798754748
group_velocity_m_s = 166666666.66666666
```

## Syntax and full regression

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m py_compile `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\modal_analysis.py' `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\test_modal_analysis.py'
```

Output: none; exit 0.

Canonical command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py' -v
```

Final output summary (exit 0):

```text
Ran 60 tests in 0.665s
OK
```

## Self-review

- Mutation check: swapping overlap conjugation fails the independent phase
  relations; omitting `sqrt(2)` fails both source self power and the real
  ledger; using magnitude-only Poynting fails the reversed-H fixture; greedy
  tracking fails the 2-by-2 assignment; clipping or renormalizing guided power
  fails the overshoot fixtures; ignoring G fails the small nonorthogonal
  projection; relaxing the Gram gate fails the 0.002 fixture; wrong beta units
  or derivative order fails the literal quadratic targets.
- Modal fields and amplitudes stay complex.  No magnitude replaces an exported
  signed/phase-bearing quantity.
- Unequal modal bases route through FEMWELL's own interpolation code rather
  than a scalar surrogate.
- The source is evaluated at `w.x` quadrature coordinates; no plotting grid is
  used for projection.
- Raw G is exported and not replaced by identity.  The beta projection uses a
  linear solve rather than explicitly forming an inverse.
- Temporary real meshes are contained under Notes 7 and cleaned by the test
  class.  No mesh, JSON, NPZ, plot, or accepted artifact remains.

## Concerns

- The real checkpoint mesh is intentionally coarse and proves algebra,
  conventions, signed sampling, and integration behavior only.  It is not a
  production convergence result.
- Symmetry labels describe the dominant transverse electric component under
  reflection of the explicitly named coordinate about zero.  Callers must
  pass an axis only after their geometry/domain symmetry gate succeeds; the
  function deliberately does not infer geometry symmetry.
- `group_response` is the lossless real-beta path.  A future lossy calculation
  needs the protocol's left/right or reciprocity treatment rather than
  silently discarding a material/radiative imaginary beta.

## Fix Round 1 — symmetric detuning and generalized Rabi frequency

### Finding addressed

`symmetric_transfer` already exported signed `kappa`, derived transfer lengths,
complex amplitudes, and powers, but its returned record omitted the two named
symmetric two-state quantities required by the design: detuning `delta` and
generalized Rabi frequency `Omega`.  Because this helper has no asymmetric
onsite-detuning input, its exact symmetric value is `delta = 0.0`; under the
declared convention, `Omega = abs(kappa)`.

### Files changed in this fix round

- `experiments/common/test_modal_analysis.py`
- `experiments/common/modal_analysis.py`
- `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-4-report.md`

No deferred minor, earlier Task module, experiment driver, note, or artifact
was changed.

### Covering test and RED

Covering test:

```text
test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution
```

The exact `beta_plus=10 /um`, `beta_minus=8 /um` synthetic case first gained
literal assertions for returned `delta == 0.0` and `Omega == 1.0`.  Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_modal_analysis.py' -v
```

Output (exit 1, intended missing-field failure):

```text
test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution ... FAIL
AssertionError: None != 0.0
Ran 6 tests in 0.306s
FAILED (failures=1)
```

The other five focused tests remained green.  The failure was from the missing
returned `delta` field, not a test setup or numerical error.

### Minimal implementation and GREEN

The returned record gained only:

```text
delta = 0.0
Omega = abs(kappa)
```

No transfer amplitude, phase, power, signed-kappa, or length formula changed.
Running the same focused command returned exit 0:

```text
test_probability_ledger_closes_without_renormalizing_an_overshoot ... ok
test_quadratic_beta_curve_has_exact_group_derivatives_with_unit_conversion ... ok
test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign ... ok
test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity ... ok
test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution ... ok
test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units ... ok
Ran 6 tests in 0.298s
OK
```

### Full discovery

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Output (exit 0):

```text
............................................................
----------------------------------------------------------------------
Ran 60 tests in 0.664s

OK
```

### Self-review

- The synthetic expectations are independent literals: the chosen betas give
  `kappa=(10-8)/2=1`, so the symmetric detuning is exactly zero and
  `Omega=abs(1)=1`.
- Removing either returned field or changing either value fails the covering
  test.  Its reversed-order case has `kappa=-1` and still requires `Omega=1`,
  so a signed `Omega=kappa` mutation is also covered.
- Existing global-versus-reduced agreement, Hermitian projected beta matrix,
  signed `kappa`, `L_50_50`, `L_transfer`, and unit-power assertions run in the
  same covering test and remained green.
- Final fresh verification exposed that the unrelated accepted-tracking
  fixture used overlap `0.80` exactly at its `>=0.80` floating boundary; one
  real-FEM solve rounded below it.  The accepted fixture is now safely `0.81`,
  while the required exact `0.79` rejection remains unchanged.  No tracking
  production behavior changed.
- This fix round did not broaden into deferred naming aliases, asymmetric
  detuning, lossy coupling, or any experiment-driver change.

### Final post-self-review verification

After adding the reversed-beta-order `Omega=abs(kappa)` mutation check and
stabilizing the accepted tracking fixture away from its floating threshold,
the focused and full commands were run again in fresh processes:

```text
Focused: Ran 6 tests in 0.291s — OK
Full:    Ran 60 tests in 0.750s — OK
```
