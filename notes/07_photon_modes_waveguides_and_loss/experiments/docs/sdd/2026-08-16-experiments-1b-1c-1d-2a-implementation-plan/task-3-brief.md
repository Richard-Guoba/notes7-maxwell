# Task 3: Implement FEMWELL mode solving, normalization, phase, and residual diagnostics

## Files

- Create: `experiments/common/fem_modes.py`
- Create: `experiments/common/test_fem_modes.py`

## Interfaces

```text
@dataclass
class SolvedMode:
    mode_index: int
    beta_per_um: complex
    n_eff: complex
    basis: skfem.Basis
    epsilon_basis: skfem.Basis
    epsilon_r: np.ndarray
    e: np.ndarray
    h: np.ndarray
    power_w: complex
    power_error: float
    algebraic_residual: float
    phase_rotation: complex

@dataclass(frozen=True)
class ModeSolve:
    modes: Sequence[SolvedMode]
    wavelength_um: float
    mesh_order: int
    solver_name: str
    solver_version: str

def assemble_mode_operators(epsilon_basis, epsilon_r, wavelength_um,
                            *, order: int, mu_r: float = 1.0) -> OperatorAssembly
generalized_eigenpair_residual(A, B, scaled_vector, eigenvalue) -> float
def solve_modes(mesh_build: MeshBuild, *, wavelength_um: float,
                num_modes: int, n_guess: float, order: int,
                reference_core: str) -> ModeSolve
phase_fix_mode(mode: SolvedMode, reference_core: str) -> SolvedMode
```

## Step 1: Write RED tests on the real smoke geometry

Solve a coarse `1.0 x .5 um` core. Assert at least one mode, `1.44 < Re(n_eff) < 2.0`, positive power, power error `<1e-6`, and a deterministic phase whose dominant transverse electric component has a positive-real reference-core integral. Solve twice and require overlap magnitude `> .999` after phase fixing.

## Step 2: Write a non-vacuous residual test

Reassemble the exact FEMWELL 0.1.12 `aform` and `bform`. FEMWELL solves `(-A)x=lambda(-B)x`, then divides longitudinal DOFs by `1j*sqrt(lambda/k0**4)`. Reapply that factor before evaluating the residual. Assert the returned eigenvector residual is `<1e-8`; perturb a deterministic transverse coefficient by `1e-3` and require the residual to increase by at least `100x` and exceed `1e-7`.

## Step 3: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_fem_modes.py' -v
```

Expected: import error for `fem_modes`.

## Step 4: Implement the smallest exact wrapper

Call `femwell.maxwell.waveguide.compute_modes` with `solver='scipy'`. Preserve its complex E/H arrays and its power normalization. Calculate power independently with `femwell.maxwell.waveguide.calculate_overlap`. Phase-rotate E and H by the same unit complex factor. Catch an eigensolver exception only to raise `ModeSolveError(context_message) from error`.

## Step 5: Run GREEN and regression

Run Step 3 and the canonical discovery command.

## Verification checkpoint

Record the focused test's triangle count, `n_eff`, power error, and residual in the task report; no accepted result JSON is allowed yet.
