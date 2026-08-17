# Task 8: Implement Experiment 1D triangular-guide and corner workflow

## Files

- Create: `experiments/ch01_single_waveguide/triangular/run_1d.py`
- Create: `experiments/ch01_single_waveguide/triangular/test_run_1d.py`
- Add only the minimal triangular package marker and narrowly scoped scaffold-discovery allowance if recursive `unittest` requires them; prove that need with RED first.
- Write implementation evidence to `task-8-report.md` in this SDD directory.

## Required interfaces

```text
def build_1d_case(parameters: Mapping[str, Any], *, corner_radius_um: float,
                  mesh_scale: float = 1.0, domain_scale: float = 1.0,
                  order: int = 1, work_dir: Path) -> dict
def select_1d_modes(mode_solve: ModeSolve, *, n_clad: float,
                    n_core: float) -> Sequence[SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

## Frozen baseline and physical contract

- Sharp nominal triangle: base `0.80 um`, height `0.50 um`, exact vertices `[[-0.40,-0.25],[0.40,-0.25],[0.00,0.25]] um`, area `0.200 um^2`.
- Metadata angles: apex `77.3196 deg`, sidewall/base `51.3402 deg`, orientation `0 deg`, radius `0`.
- Record the near-area comparison with 1C's `0.198 um^2` rectangle as about 1%; do not imply equal geometry or direct CORNERSTONE fabricability.
- Same SiN/SiO2, wavelength, unit-power forward Gaussian, spectral convention, and loss limitations as 1C.
- Numerical baseline: `4 x 4 um` domain, order 1, bulk `0.08 um`, corner/interface `0.025 um`, cladding maximum `0.20 um`, PML `0`, search center `1.70`, six candidates, residual tolerance `1e-8`, nine spectral samples.
- Validate every frozen external input before temporary work/meshing. Unsupported model changes must be rejected explicitly rather than silently ignored. Count fields must be exact built-in integers at the frozen values; a reduced internal test-profile candidate count must remain separate.

## Exact grids, convergence policy, and inventory

- Nine relative frequency offsets: `[-5.00e-4,-3.75e-4,-2.50e-4,-1.25e-4,0,1.25e-4,2.50e-4,3.75e-4,5.00e-4] * omega_0`.
- Sweeps: base widths `[.70,.80,.90] um`; heights `[.40,.50,.60] um`; orientations `[-10,0,10] deg`; source x-offsets `[-.25,0,.25] um`; inward corner radii `[0,.02,.05] um`.
- Mesh scales `[1.50,1.00,.75]`; domain scales `[.80,1.00,1.25]`; second-order medium/nominal spot check. Compare order 2 against order 1 at the same `1.00/1.00` mesh/domain scales. Production accepted arrays are fine `.75` at nominal domain `1.00`, subject to the separate `1.25` enlargement gate.
- Test profile: real solver, one carrier, baseline source, order 1, explicit internal four-candidate solve, domain scale `.80`, resolution scale `2.0`, baseline plus one off-baseline point per sweep family; never return accepted production status.

```text
1d_geometry.png
1d_mode_components.png
1d_intensity_poynting.png
1d_photon_projection.png
1d_corner_parameter_sweeps.png
1d_convergence.png
1d_results.json
1d_fields.npz
1d_mesh.msh
```

## Step 1: Strict RED integration tests

Run a reduced real sharp-triangle mesh in a temporary directory. Require exact nominal vertices/angles in metadata, realized area `0.200 um^2`, the recorded ~1% difference from 1C, named nonempty materials, at least one bound positive-power quasi-TE principal mode, `n_clad < real(n_eff) < n_core`, power error `<1e-6`, residual `<1e-8`, deterministic phase, finite TE fraction/effective area/confinement/signed Poynting data, complex/signed E/H fields, source amplitudes across every retained positive-power bound mode, and probability closure `<1e-3`.

Retain all positive-power bound modes for source projection and the total guided ledger; track the principal quasi-TE branch separately. Include a polarization/channel regression if a bound orthogonal-polarization mode exists.

## Step 2: Corner and tracking behavior

- Mesh radii `0`, `.02`, and `.05 um` independently using the shared inward-rounded triangle primitive.
- Require valid polygons, distinct realized areas, nonempty material cells and evidenced corner/interface refinement. Record realized area for each; never silently preserve sharp area for rounded geometry.
- Track rebuilt device/corner cases by full vector power overlap on a physically common basis; reject ambiguity at numerical overlap `<.80` regardless of metadata.
- Device/base/height/orientation/corner sweeps rebuild mesh and modes. Source offset and carrier reuse the accepted modal basis.
- Record signed/phase-sensitive corner fields and mesh-dependent corner maxima separately from integrated/modal quantities. Do not claim pointwise corner-field convergence when it fails; serialize an honest status/limitation.
- Require exact sweep labels, exact nine-file inventory, real JSON/NPZ/PNG/MSH reopening, and no propagation-loss label for unrepresented source probability.

## Step 3: RED command

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1d.py' -v
```

Expected: discovery/package gap or import error for `run_1d`, followed by behaviorally failing tests before production implementation.

## Step 4: Minimal implementation

Use the common geometry, FEM mode, source, modal-analysis, convergence, plot, and transactional artifact modules. Reuse 1C's scientifically corrected patterns where applicable: all-bound source basis, separate principal quasi-TE tracking, exact input preflight, equal-scale order comparison, no test-profile acceptance, and failure-preserving publication. Do not mock FEM.

## Step 5: GREEN and evidence

Run the focused suite, canonical Notes 7 discovery, and `py_compile`. Record exact RED/GREEN commands/results, triangle count, material cell counts, `n_eff`, power error, residual, corner realized areas/maxima/convergence status, tracking minimum, ledger closure, exact inventory, protected hashes, and temporary-work cleanup in `task-8-report.md`.

## Preservation checkpoint

- Publish nothing to `assets/experiments/ch01/triangular`; it must remain README-only.
- Keep the 1D parameter record `planned`.
- Do not edit root `notes.md`, `notes_experiment.md`, 1A, 1B, 1C, or shared scientific modules unless a demonstrated shared defect makes that unavoidable; report and snapshot any such compatibility change first.
