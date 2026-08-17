# Task 4: Implement vector overlaps, classification, tracking, ledgers, and two-guide algebra

## Files

- Create: `experiments/common/modal_analysis.py`
- Create: `experiments/common/test_modal_analysis.py`

## Interfaces

```text
@dataclass(frozen=True)
class ModeClassification:
    bound: bool
    polarization: str
    te_fraction: float
    symmetry: str | None

@dataclass(frozen=True)
class TrackingAssignment:
    previous_index: int
    current_index: int
    overlap: float
    accepted: bool
    reason: str | None

vector_overlap(left: SolvedMode, right: SolvedMode) -> complex
source_mode_overlap(source: VectorGaussianSource, mode: SolvedMode) -> complex
def classify_mode(mode: SolvedMode, *, n_clad: float, n_core: float,
                  symmetry_axis: str | None) -> ModeClassification
def track_modes(previous: Sequence[SolvedMode], current: Sequence[SolvedMode],
                *, minimum_overlap: float = 0.80) -> Sequence[TrackingAssignment]
def probability_ledger(amplitudes: Sequence[complex], *,
                       source_power: float = 1.0) -> dict[str, float]
localized_basis(global_modes: Sequence[SolvedMode]) -> dict[str, np.ndarray]
def projected_beta_matrix(gram: np.ndarray, transform: np.ndarray,
                          betas: np.ndarray) -> np.ndarray
def symmetric_transfer(beta_plus: float, beta_minus: float,
                       z_um: np.ndarray) -> dict[str, np.ndarray | float]
effective_area(mode: SolvedMode) -> float
core_confinement(mode: SolvedMode, core_names: Sequence[str]) -> float
longitudinal_poynting(mode: SolvedMode, sample_points_um: np.ndarray) -> np.ndarray
group_response(omega_rad_s: np.ndarray, beta_per_um: np.ndarray,
               carrier_index: int) -> dict[str, float]
```

## Step 1: Write RED tests with analytic arrays and real FEM modes

Test complex conjugation and phase sensitivity of overlaps, `n_eff` bound classification, TE/TM labeling, symmetry only when a geometry symmetry flag is present, Hungarian maximum-overlap assignment, and rejection when the best overlap is `.79`. Evaluate the analytic Gaussian at FEM quadrature coordinates and use the same symmetrized vector power product as FEMWELL. A ledger must return guided probability, `radiation_or_unrepresented_probability`, numerical closure error, and reject guided probability above one beyond tolerance. Test effective area and confinement bounds, signed longitudinal Poynting data, and a quadratic synthetic beta-versus-frequency curve whose group derivative is known exactly.

## Step 2: Test the 2A algebra independently

Use orthonormal synthetic even/odd fields. Require localized transform `[[1,1],[1,-1]]/sqrt(2)`, identity Gram matrix, Hermitian projected beta matrix, `kappa=(beta_plus-beta_minus)/2`, `L_50_50=pi/(4*abs(kappa))`, `L_transfer=pi/(2*abs(kappa))`, and exact agreement between global evolution and the reduced formula. Perturb the Gram matrix and require the validity gate to fail above `1e-3`.

## Step 3: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_modal_analysis.py' -v
```

Expected: import error for `modal_analysis`.

## Step 4: Implement behavior

Use FEMWELL's vector power product when modal bases differ, an equivalent `skfem.Functional` with the same `0.5 * integral(cross(conj(E_i),H_j)+cross(E_j,conj(H_i)))` convention for the analytic source, `scipy.optimize.linear_sum_assignment` for tracking, and explicit complex linear algebra. Use `G^{-1} C^H diag(beta) C` when the localized basis is non-orthogonal; record both raw `G` and its deviation from identity. Never renormalize a bad ledger to make it close.

## Step 5: Run GREEN and regression

Run Step 3 and canonical discovery.

## Verification checkpoint

Keep the synthetic transfer test exact and the real-mode overlap test numerical; both must pass in a fresh process.
