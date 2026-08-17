# Task 9: Implement Experiment 2A global supermodes, localized basis, and transfer

## Files

- Create: `experiments/ch02_two_waveguides/uniform_pair/run_2a.py`
- Create: `experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py`
- Add only a minimal package marker and exact scaffold-discovery allowance if a demonstrated RED requires them.
- Write evidence to `task-9-report.md` in this SDD directory.

## Required interfaces

```text
def reproduce_isolated_guides(parameters: Mapping[str, Any], *,
                              profile: str, work_dir: Path) -> tuple[dict, dict]
def build_2a_case(parameters: Mapping[str, Any], *, mesh_scale: float = 1.0,
                  domain_scale: float = 1.0, order: int = 1,
                  work_dir: Path) -> dict
def select_supermode_pair(mode_solve: ModeSolve) -> tuple[SolvedMode, SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

## Frozen baseline

- Guide A and B reproduce the 1C `.66 x .30 um` rectangular SiN/SiO2 guide conventions.
- Pair: horizontal edge gap `.30 um`, zero lateral/vertical offset, zero orientation/width/height/index mismatch; lossless, isotropic, nondispersive baseline; wavelength `1.55 um`.
- Source/localized initial state: excited guide A, `(a_A,a_B)=(1+0j,0+0j)`, relative phase 0, quasi-TE, bandwidth `1.215259e12 rad/s`.
- Domain `5 x 4 um`, order 1, core bulk `.06 um`, gap/interface `.03 um`, cladding target `.20 um`, PML 0, search center 1.70, eight candidates, residual tolerance `1e-8`, nine spectral samples.
- Use a complete immutable approved external contract at `run()` entry before temporary work. Reject unsupported external changes, invalid units/types/solver/status/source/model values. Keep internally constructed sweep records separate.

## Exact sampling, convergence, and artifacts

- Frequencies: `omega_j = omega_0 * (1+q_j)`, `q=[-5,-3.75,-2.5,-1.25,0,1.25,2.5,3.75,5]e-4`; reported full relative span `1e-3`.
- Gaps `[.25,.30,.40,.60,.80] um`.
- Guide-B width mismatches `[-.04,0,.04] um`.
- Wavelengths `[1.50,1.55,1.60] um`.
- Relative phases `[0,pi/2,pi]` with normalized localized inputs `(1,exp(i phase))/sqrt(2)`. Baseline/device/wavelength points use `(1,0)`.
- Mesh scales `[1.50,1.00,.75]`; domain scales `[.80,1.00,1.25]`; order-2 versus order-1 at equal medium/nominal `1.00/1.00`. Production accepted arrays use `.75/1.00`, with separate `1.25` enlargement gate.
- Test profile: real solver, one carrier, order 1, explicit internal six candidates, domain `.80`, resolution scale `2.0`, one off-baseline point per sweep family; never accepted production status.

```text
2a_geometry.png
2a_global_supermodes.png
2a_localized_basis.png
2a_transfer.png
2a_gap_wavelength_sweeps.png
2a_convergence.png
2a_results.json
2a_fields.npz
2a_mesh.msh
```

## Step 1: Strict RED isolated/global tests

- Reproduce isolated guides A and B with exact 1C geometry/material/source conventions in independently built real FEM cases; their principal quasi-TE `n_eff` values must agree within `1e-3`.
- Build the real symmetric pair with two named nonoverlapping cores and measured `.30 um` edge gap.
- Request the candidate set, classify positive-power bound modes, phase-fix, and select a quasi-TE even/odd global pair by mirrored full-vector overlap/symmetry, never by eigenvalue order alone. Reject absent/ambiguous parity.
- Require power error `<1e-6`, residual `<1e-8`, deterministic phase, complex/SI E and H fields, correct signed Poynting normalization, and observed bulk/gap-interface/cladding mesh statistics.

## Step 2: Strict RED localized-basis/algebra tests

Use the shared modal-analysis interfaces and export the complete complex algebra:

- global Gram matrix `G`;
- localized transformation `C` and localized complex E/H fields;
- projected `B_local` / propagation matrix;
- onsite `beta_A`, `beta_B`, signed `kappa`, `delta`, nonnegative `Omega`;
- isolated-to-onsite discrepancy and two-state basis residual;
- global-to-local evolution comparison and full-versus-reduced discrepancy;
- localized initial state `(1,0)`, desired/unwanted guided powers, leaky/radiative probability, absorption, numerical residual, and closure.

Gate localized Gram identity deviation, two-state basis residual, and full-global versus reduced evolution discrepancy each `<1e-3`. Reject a deliberately perturbed/failing Gram case. Derive `L_50_50` and full-transfer length only from converged propagation constants/coupling; never treat length as an input. In detuned cases serialize maximum transferable power and generalized Rabi frequency with consistent signed conventions.

Test the synthetic exact symmetric checkpoint independently of the expensive real FEM fixture, including `delta`, `Omega`, 50:50, and full-transfer formulas.

## Step 3: Sweeps and tracking

- Every gap, width-mismatch, and wavelength point rebuilds geometry/modes and tracks both supermode branches using normalized full-vector common-basis overlaps with separately recorded retained-power quality.
- Relative-phase points reuse the accepted global/localized basis and only change initial amplitudes.
- The central frequency reuses the accepted modes; eight off-carrier production frequencies rebuild.
- Reject numerical tracking overlap `<.80`, ambiguous even/odd parity, failed Gram/basis/evolution gates, or incomplete closure before publication.
- Preserve an existing exact nine-file inventory byte-for-byte on injected failure and leave no work/staging/backup residue.

## Step 4: RED command

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_2a.py' -v
```

Expected: discovery/package gap or import error for `run_2a`, followed by behaviorally failing tests before implementation.

## Step 5: Minimal real implementation

Build the `5 x 4 um` domain with two `.66 x .30 um` cores and `.30 um` edge gap. Use the corrected shared mesher for distinct bulk and gap/interface targets, the shared FEM solver, corrected SI/Poynting conventions, normalized tracking, modal algebra, convergence, plots, and transactional publication. Do not mock the eigensolver or algebra in integration tests. Do not invent 2B scattering/reflection claims.

## Step 6: GREEN and evidence

Run focused tests, canonical Notes 7 discovery, and py_compile. Record exact RED/GREEN evidence, real triangle/material counts, isolated and global `n_eff`/power/residual/parity, G/C/B matrices, all discrepancies/gates, kappa/delta/Omega/lengths, sweep tracking minima, closure, exact artifacts, preservation hashes, and cleanup in `task-9-report.md`.

## Preservation checkpoint

- Publish nothing to `assets/experiments/ch02/uniform_pair`; keep README-only.
- Keep 2A frozen record `planned`.
- Do not edit root notes, 1A, 1B, 1C, 1D, or shared modules unless a demonstrated shared defect makes it unavoidable; snapshot and document any such change before editing.
