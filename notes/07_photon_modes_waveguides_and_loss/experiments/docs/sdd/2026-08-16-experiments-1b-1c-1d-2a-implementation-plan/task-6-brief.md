# Task 6: Implement Experiment 1B analytic slab solution and independent 1D numerical check

## Files

- Create: `experiments/ch01_single_waveguide/slab/slab_analytic.py`
- Create: `experiments/ch01_single_waveguide/slab/run_1b.py`
- Create: `experiments/ch01_single_waveguide/slab/test_slab_analytic.py`
- Create: `experiments/ch01_single_waveguide/slab/test_run_1b.py`

## Interfaces

```text
@dataclass(frozen=True)
class SlabMode:
    polarization: str
    parity: str
    order: int
    u: float
    w: float
    beta_per_um: float
    n_eff: float
    cutoff_v: float

def normalized_frequency(a_um: float, n_core: float, n_clad: float,
                         wavelength_um: float) -> float
def enumerate_slab_modes(*, a_um: float, n_core: float, n_clad: float,
                         wavelength_um: float, root_tolerance: float) -> Sequence[SlabMode]
normalized_profile(mode: SlabMode, x_um: np.ndarray, a_um: float) -> np.ndarray
numerical_slab_modes_1d(parameters: Mapping[str, Any]) -> Sequence[dict[str, float]]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

## Step 1: Write analytic RED tests

Enumerate each continuous TE/TM even/odd interval between trigonometric poles; require no duplicate roots, no root on a pole, correct parity, exponential decay, interface field/derivative continuity, normalized integral one, and pairwise orthogonality. At the baseline require `V=1.406570`, fundamental TE `u=.887759`, `w=1.091019`, `n_eff=1.797947`, overlap amplitude `.971998`, and probability `.944780`, each within `1e-5`.

## Step 2: Write independent-check RED tests

Assemble a scalar 1D scikit-fem generalized eigenproblem on `[-4,4] um`, solve without calling `enumerate_slab_modes`, and require fundamental `n_eff` agreement within the frozen grid convergence tolerance. Deliberately shift the analytic target and prove the cross-check fails.

## Step 3: Write driver RED tests

Run `profile='test'` in a temporary asset directory. Require the exact eight-file inventory from the design, valid JSON/NPZ, all analytic gates, sweeps with half-width/index/wavelength/source-width/source-offset labels, and no mesh file because 1B is a 1D analytic/scikit-fem calculation. Inject a failed gate and assert nothing is published.

## Exact inventory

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

## Step 4: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_slab_analytic.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1b.py' -v
```

Expected: imports fail.

## Step 5: Implement analytic equations and driver

Use `scipy.optimize.brentq` only inside pole-free intervals. Implement TE even `u tan(u)=w`, TE odd `-u cot(u)=w`, TM even `u tan(u)=(n_core^2/n_clad^2) w`, and TM odd `-u cot(u)=(n_core^2/n_clad^2) w`. Normalize signed profiles before overlap. Re-enumerate modes for device/wavelength sweeps; reuse the accepted basis only for source-only sweeps. The test profile may use fewer sweep points but must use the same functions and gates.

## Step 6: Run GREEN and regression

Run Step 4 and canonical discovery.

## Verification checkpoint

Results remain in the test temporary directory; the real slab asset directory still contains only its pre-production README.
