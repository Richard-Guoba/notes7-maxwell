# Task 3 report — shared FEMWELL modes and algebraic diagnostics

## Status

Implemented and verified the shared FEMWELL 0.1.12 mode wrapper, independent
power check, deterministic complex phase convention, exact default-radius
operator reassembly, and non-vacuous generalized-eigenpair residual diagnostic.
The real smoke geometry solves through FEMWELL's SciPy backend; no accepted
result JSON or experiment artifact was created.

## Files changed

- Created `experiments/common/fem_modes.py`.
- Created `experiments/common/test_fem_modes.py`.
- Created this `task-3-report.md`.
- No Task 1, Task 2, root-note, environment, asset, or accepted-artifact file
  was changed.

## Implemented interface and numerical conventions

- `SolvedMode`, frozen `ModeSolve`, and frozen `OperatorAssembly` implement the
  Task 3 data contracts. `OperatorAssembly` exposes `basis`, `epsilon_basis`,
  `A`, `B`, and `k0_per_um`.
- `solve_modes` calls `femwell.maxwell.waveguide.compute_modes` with
  `solver="scipy"`, preserves complex E/H values, independently recomputes
  power with `calculate_overlap`, and records solver name `femwell` plus the
  installed distribution version (`0.1.12`). SciPy is the eigensolver backend.
- The reassembly is the installed FEMWELL 0.1.12 default-radius `aform` and
  `bform`, including its signs and quadrature-adjusted epsilon basis.
- FEMWELL solves `(-A)x = lambda(-B)x`, which is algebraically
  `A x = lambda B x`. The residual is
  `||A x - lambda B x|| / (||A x|| + ||lambda B x||)`.
- Before the residual is evaluated, returned longitudinal E DOFs are multiplied
  by `1j * sqrt(lambda / k0**4)` to reconstruct the eigenvector used by
  FEMWELL's algebraic solve.
- `phase_fix_mode` integrates both transverse electric components over the
  named reference core, chooses the integral with greatest magnitude, and
  rotates E and H by the same unit complex factor so that integral is positive
  real.
- Only `scipy.sparse.linalg.ArpackError` is translated to `ModeSolveError`, with
  wavelength, mode count, index guess, and order in the message and the
  original exception retained as `__cause__`. Unrelated exceptions propagate.

## TDD evidence

### Initial RED — missing shared wrapper

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_modes.py' -v
```

Output (exit 1, expected missing-feature boundary):

```text
experiments.common.test_fem_modes ... ERROR
ModuleNotFoundError: No module named 'experiments.common.fem_modes'
Ran 1 test in 0.000s
FAILED (errors=1)
```

### First GREEN — real solve and non-vacuous residual

The same command after the minimal wrapper implementation returned exit 0:

```text
test_algebraic_residual_detects_a_transverse_coefficient_perturbation ... ok
test_real_smoke_mode_is_power_normalized_and_phase_deterministic ... ok
Ran 2 tests in 0.218s
OK
```

### Focused exception-boundary RED/GREEN cycle

Self-review identified that the explicit "catch an eigensolver exception only"
rule was not yet protected. The catch was removed before adding its boundary
test. The focused command then returned exit 1 for the intended reason:

```text
test_only_eigensolver_errors_are_wrapped_with_solve_context ... ERROR
scipy.sparse.linalg._eigen.arpack.arpack.ArpackError: ARPACK error -1: Unknown error
Ran 3 tests in 0.223s
FAILED (errors=1)
```

Restoring only the ARPACK translation made the same focused command GREEN:

```text
test_algebraic_residual_detects_a_transverse_coefficient_perturbation ... ok
test_only_eigensolver_errors_are_wrapped_with_solve_context ... ok
test_real_smoke_mode_is_power_normalized_and_phase_deterministic ... ok
Ran 3 tests in 0.260s
OK
```

The exception test also injects a non-eigensolver `ValueError` and asserts that
it is not wrapped.

## Real numerical checkpoint

The checkpoint is a fresh order-1 solve on the test's real Gmsh/scikit-fem
mesh: a `1.0 x 0.5 um`, index-2.0 rectangular core in index-1.44 cladding,
with a `4 x 4 um` domain, `0.20 um` core resolution, `0.50 um` default
resolution, `1.55 um` wavelength, one requested mode, and `n_guess=1.8`.

```text
triangle_count=364
n_eff=(1.6804458896849823+0j)
power_w=(1+0j)
power_error=0.00000000000000000e+00
unperturbed_residual=1.24780051492962768e-15
perturbed_residual=8.40831443992341916e-04
residual_ratio=6.73850855110251587e+11
repeat_overlap=(1-3.7264337936832206e-34j)
repeat_overlap_magnitude=1.00000000000000000e+00
phase_rotation=(-1-1.2246467991473532e-16j)
dominant_reference_integral=(8.283801155755674+1.014473057016933e-15j)
```

The perturbation is deterministic: the largest-magnitude transverse algebraic
coefficient is multiplied by `1 + 1e-3`. Its residual exceeds both required
gates (`1e-7` absolute and 100 times the unperturbed residual) by wide margins.
Power is recomputed from the returned complex E/H arrays rather than trusted
from the normalization step. The repeat overlap and positive-real reference
integral provide independent repeat-solve and phase evidence.

## Full regression and syntax verification

Syntax command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m py_compile 'notes\07_photon_modes_waveguides_and_loss\experiments\common\fem_modes.py' 'notes\07_photon_modes_waveguides_and_loss\experiments\common\test_fem_modes.py'
```

Output: none; exit 0.

Canonical regression command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py' -v
```

Final output summary (exit 0):

```text
Ran 54 tests in 0.558s
OK
```

## Self-review

- Compared the implemented terms, signs, element choices, epsilon
  interpolation, and matrix assembly directly with the installed
  `femwell/maxwell/waveguide.py`; no unrelated FEMWELL code was duplicated.
- Confirmed the longitudinal scaling direction empirically: applying the
  inverse of FEMWELL's post-solve division reduces the independent residual to
  `1.25e-15`.
- Confirmed the residual is not vacuous by the specified deterministic
  perturbation, which increases it by `6.74e11` times.
- Confirmed complex E and H remain complex and receive the same phase factor;
  power remains positive and unit normalized after the rotation.
- Confirmed repeated real solves select the same normalized/phase-fixed mode,
  with unit positive-real overlap to numerical precision.
- Confirmed the smoke mesh exists only in a Notes-7-contained temporary
  directory and is removed by class cleanup.
- Confirmed no solver result, plot, JSON, mesh, or accepted artifact remains.
- Mutation check: wrong operator signs/scaling fail the unperturbed residual;
  an inert residual fails the perturbation ratio; omitted E/H co-rotation or
  phase fixing fails the core-integral/repeat-overlap checks; trusting a wrong
  power fails the independent overlap check; broad or missing exception
  translation fails the boundary test.

## Concerns

- The requested integral-based phase convention is undefined when both
  reference-core transverse component integrals are exactly zero. The wrapper
  raises `ModeSolveError` in that case instead of silently choosing an unstable
  phase. The tested fundamental mode is well separated from this condition.
- This checkpoint deliberately uses a coarse smoke mesh; it proves wrapper and
  diagnostic behavior, not production convergence or physical accuracy.
