# Task 7: Implement Experiment 1C full-vector rectangular-guide workflow

## Files

- Create: `experiments/ch01_single_waveguide/rectangular/run_1c.py`
- Create: `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`

## Interfaces

```text
def build_1c_case(parameters: Mapping[str, Any], *, mesh_scale: float = 1.0,
                  domain_scale: float = 1.0, order: int = 1,
                  work_dir: Path) -> dict
def select_1c_modes(mode_solve: ModeSolve, *, n_clad: float,
                    n_core: float) -> Sequence[SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

## Step 1: Write RED integration tests

Run a reduced real mesh in a temporary directory. Require a valid named mesh, at least one bound positive-power quasi-TE mode, `1.44 < n_eff < 2`, power error `<1e-6`, residual `<1e-8`, deterministic phase, finite TE fraction/effective area/confinement/Poynting data, a complex source amplitude, and a probability ledger closing within `1e-3`.

## Step 2: Test the experiment policies

Assert width/height/wavelength points rebuild the mesh or solve; source offset/polarization points reuse the accepted modal basis. Track the principal mode by overlap, reject an injected `.79` assignment, and require the exact nine-file 1C inventory. Reject any result that calls `radiation_or_unrepresented_probability` propagation loss.

## Exact inherited grids and inventory

- Nine-frequency response offsets: `[-5.00e-4,-3.75e-4,-2.50e-4,-1.25e-4,0,1.25e-4,2.50e-4,3.75e-4,5.00e-4] * omega_0`.
- Sweeps: widths `[.60,.66,.72] um`; heights `[.25,.30,.35] um`; wavelengths `[1.50,1.55,1.60] um`; source x-offsets `[-.25,0,.25] um`; Jones vectors `[(1,0),(1/sqrt(2),1/sqrt(2)),(0,1)]` labelled `x`, `45-deg`, `y`.
- Convergence: mesh scales `[1.50,1.00,.75]`; domain scales `[.80,1.00,1.25]`; order-2 medium/nominal spot check; accepted arrays are fine mesh `.75` at nominal domain `1.00`, with the separate `1.25` enlargement gate.
- Test profile: one carrier, baseline source, order 1, four candidate modes, domain scale `.80`, resolution scale `2.0`, one off-baseline point per sweep family; it never returns accepted production status.

```text
1c_geometry.png
1c_mode_components.png
1c_intensity_poynting.png
1c_photon_projection.png
1c_parameter_sweeps.png
1c_convergence.png
1c_results.json
1c_fields.npz
1c_mesh.msh
```

## Step 3: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1c.py' -v
```

Expected: import error for `run_1c`.

## Step 4: Implement the driver

Build the `.66 x .30 um` core and `4 x 4 um` domain, request six modes around `n_eff=1.70`, classify bound modes, phase-fix, project the unit-power Gaussian, and compute the mesh/domain/order tables. Production scales are `[1.50,1.00,.75]`, domain scales `[.80,1.00,1.25]`, with a second-order medium spot check. The test profile uses coarse/medium meshes and reduced sweep counts but no mocked solver.

## Step 5: Run GREEN and regression

Run Step 3 and canonical discovery.

## Verification checkpoint

No file is published to `assets/experiments/ch01/rectangular`; all integration artifacts are confined to the temporary directory.
