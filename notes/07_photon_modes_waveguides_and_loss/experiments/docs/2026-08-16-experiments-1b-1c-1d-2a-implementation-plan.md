# Experiments 1B, 1C, 1D, and 2A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Use `superpowers:test-driven-development` for every production change and `superpowers:verification-before-completion` before reporting any task or production run complete.

**Goal:** Produce accepted, reproducible calculations for Experiments 1B, 1C, 1D, and 2A with the same five-stage scientific workflow as Experiment 1A, while preserving 1A and the root Notes 7 files until accepted results are ready.

**Architecture:** Four experiment-specific drivers own their frozen inputs, selections, sweeps, and figures. Shared modules own geometry/meshing, FEMWELL modes, photon sources, modal analysis, convergence, plotting, and transactional artifact publication. Fast tests run reduced real meshes in temporary directories; production runs publish only after all scientific acceptance gates pass.

**Tech Stack:** Python 3.12, NumPy, SciPy, scikit-fem, FEMWELL 0.1.12, Shapely, Gmsh, meshio, Matplotlib/Agg, Pillow, JSON, NPZ, `unittest`/`pytest`, PowerShell 7.

**Approved design:** `experiments/docs/2026-08-16-experiments-1b-1c-1d-2a-design.md`

## Global constraints

- Work only beneath `notes/07_photon_modes_waveguides_and_loss/`.
- Do not initialize Git. This workspace is not a Git repository; the fresh test command at the end of each task is the checkpoint that replaces a commit.
- Do not modify or regenerate Experiment 1A source or accepted assets.
- Keep `notes.md` and `notes_experiment.md` at the Notes 7 root. Do not update `notes_experiment.md` until Task 10 has accepted artifacts from every production run.
- Use `experiments/environment/.venv/Scripts/python.exe`; do not install globally and do not migrate to WSL.
- Use micrometres for transverse geometry and wavelength, radians for phase, radians/second for bandwidth, and SI units only inside field/power formulas that explicitly require them.
- Preserve complex data. JSON complex values use two finite numeric members named `real` and `imag`; NPZ stores named `_real` and `_imag` arrays.
- Every production output is first written to a unique staging directory inside the target asset directory, verified, and only then promoted. A rejected run must leave any prior accepted artifact set unchanged.
- Never label distant-boundary truncation, unrepresented modal probability, or an algebraic residual as physical loss.
- The required baseline acceptance gates are: power error `< 1e-6`; applicable eigenpair residual `< 1e-8`; principal-mode mesh and domain `n_eff` drift `< 1e-3`; tracked overlap `>= 0.80`; probability closure error `< 1e-3`; and, for 2A, Gram, basis, and full-versus-reduced discrepancies `< 1e-3`.

## Exact accepted artifact inventories

```text
1B: 1b_geometry.png
    1b_allowed_modes.png
    1b_photon_projection.png
    1b_spatial_amplitude.png
    1b_parameter_sweeps.png
    1b_convergence.png
    1b_results.json
    1b_fields.npz

1C: 1c_geometry.png
    1c_mode_components.png
    1c_intensity_poynting.png
    1c_photon_projection.png
    1c_parameter_sweeps.png
    1c_convergence.png
    1c_results.json
    1c_fields.npz
    1c_mesh.msh

1D: 1d_geometry.png
    1d_mode_components.png
    1d_intensity_poynting.png
    1d_photon_projection.png
    1d_corner_parameter_sweeps.png
    1d_convergence.png
    1d_results.json
    1d_fields.npz
    1d_mesh.msh

2A: 2a_geometry.png
    2a_global_supermodes.png
    2a_localized_basis.png
    2a_transfer.png
    2a_gap_wavelength_sweeps.png
    2a_convergence.png
    2a_results.json
    2a_fields.npz
    2a_mesh.msh
```

## Exact production sampling grids

- At every carrier, the nine-frequency group-response grid is `omega_j = omega_0 * (1 + q_j)` with `q_j = [-5.00e-4, -3.75e-4, -2.50e-4, -1.25e-4, 0, 1.25e-4, 2.50e-4, 3.75e-4, 5.00e-4]`. The reported bandwidth is the full relative span `1e-3`.
- 1B uses half-widths `[.20,.25,.30] um`, core indices `[1.90,2.00,2.10]` with cladding fixed, cladding indices `[1.42,1.44,1.46]` with core fixed, wavelengths `[1.50,1.55,1.60] um`, Gaussian widths `[.30,.40,.50] um`, and offsets `[-.25,0,.25] um`.
- 1C uses widths `[.60,.66,.72] um`, heights `[.25,.30,.35] um`, wavelengths `[1.50,1.55,1.60] um`, source x-offsets `[-.25,0,.25] um`, and Jones vectors `[(1,0),(1/sqrt(2),1/sqrt(2)),(0,1)]` labelled `x`, `45-deg`, and `y`.
- 1D uses bases `[.70,.80,.90] um`, heights `[.40,.50,.60] um`, orientations `[-10,0,10] deg`, source x-offsets `[-.25,0,.25] um`, and inward corner radii `[0,.02,.05] um`.
- 2A uses gaps `[.25,.30,.40,.60,.80] um`, guide-B width mismatches `[-.04,0,.04] um`, wavelengths `[1.50,1.55,1.60] um`, and phases `[0,pi/2,pi]`. The phase sweep uses normalized localized input amplitudes `(a_A,a_B)=(1,exp(i*phase))/sqrt(2)`; the baseline and every device/wavelength sweep use `(1,0)`.
- FEM convergence uses mesh scale factors `[1.50,1.00,.75]`, domain scale factors `[.80,1.00,1.25]`, and an order-2 spot check at the medium mesh and nominal domain. The accepted arrays come from mesh scale `.75` on the nominal domain scale `1.00`; the separate `1.25` solve must demonstrate enlargement drift below `1e-3`, otherwise the production run is rejected.

The `test` execution profile never produces an accepted status. It uses a single carrier, the baseline source, order 1, four candidate modes for 1C/1D and six for 2A, nominal domain scale `.80`, and resolution scale `2.0`; it exercises one off-baseline point per sweep family. Unit tests supply synthetic convergence vectors to test threshold logic. The `production` profile alone runs every grid above and may publish.

## Canonical commands

Run all commands from:

```powershell
Set-Location 'D:\Desktop\summer research'
$python = 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe'
```

The focused command named in each task must be followed by this regression command:

```powershell
& $python -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Before Task 10 changes documentation, save SHA-256 hashes of the protected Experiment 1A files and root notes:

```powershell
Get-FileHash -Algorithm SHA256 `
  'notes\07_photon_modes_waveguides_and_loss\notes.md', `
  'notes\07_photon_modes_waveguides_and_loss\notes_experiment.md', `
  'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\circular\generate_1a_figures.py', `
  'notes\07_photon_modes_waveguides_and_loss\assets\experiments\ch01\circular\1a_results.json' |
  ConvertTo-Json -Depth 3 |
  Set-Content -Encoding utf8 `
  'notes\07_photon_modes_waveguides_and_loss\experiments\docs\1a-and-root-preproduction-hashes.json'
```

Task 11 must prove that the two 1A hashes are unchanged. It must also prove that `notes.md` is unchanged; `notes_experiment.md` is expected to change only in Task 10.

---

### Task 1: Freeze validated baseline contracts without claiming results

**Files:**

- Modify: `experiments/common/parameter_schema.py`
- Modify: `experiments/common/test_common_structure.py`
- Modify: `experiments/ch01_single_waveguide/slab/baseline_parameters.json`
- Modify: `experiments/ch01_single_waveguide/rectangular/baseline_parameters.json`
- Modify: `experiments/ch01_single_waveguide/triangular/baseline_parameters.json`
- Modify: `experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json`
- Create: `experiments/common/test_baseline_parameters.py`

**Interfaces:**

```text
quantity_value(record: Mapping[str, Any], section: str, name: str) -> Any
validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]
validate_accepted_baseline_physics(record: Mapping[str, Any]) -> dict[str, Any]
load_parameter_record(path: Path) -> dict[str, Any]
```

`validate_parameter_record` must additionally reject non-finite numeric values, malformed complex amplitudes, non-positive dimensions/wavelengths, `n_core <= n_cladding`, and a status of `implemented` when required baseline quantities are null. An experiment-ID-specific `validate_accepted_baseline_physics` rule rejects nonzero PML and mesh orders outside `{1,2}` for 1C, 1D, and 2A; it must not impose the bound-mode restriction on future open-boundary experiments.

**Step 1: Write failing behavioral tests.**

Create table-driven tests that load all four files and assert these exact frozen values while status remains `planned`:

- 1B: `a=.25`, indices `2.0/1.44`, wavelength `1.55`, Gaussian width `.40`, phase `0`, bandwidth `1.215259e12`, domain half-width `4`, grid `.0025`, quadrature `8`, root tolerance `1e-12`, spectral samples `9`.
- 1C: rectangle `.66 x .30`, radius `0`, sidewall `90`, indices `2.0/1.44`, wavelength `1.55`, waists `.45/.30`, Jones strings `1+0j/0+0j`, phase `0`, bandwidth `1.215259e12`, order `1`, mesh `.06`, corner `.03`, cladding `.20`, domain `4 x 4`, PML `0`, search `1.70`, six modes, residual `1e-8`, nine samples.
- 1D: base `.80`, height `.50`, angles `77.3196/51.3402/0`, radius `0`, vertices `[[-.4,-.25],[.4,-.25],[0,.25]]`, same material/source values as 1C, bulk `.08`, corner `.025`, cladding `.20`, domain `4 x 4`, order `1`, PML `0`, search `1.70`, six modes, residual `1e-8`, nine samples.
- 2A: `guide_a_experiment=1C`, `guide_b_experiment=1C`, gap `.30`, all offsets/orientation/mismatches `0`, SiN/SiO2 labels, index mismatch `0`, wavelength `1.55`, excited guide `A`, amplitudes `1+0j/0+0j`, phase `0`, polarization `quasi-TE`, bandwidth `1.215259e12`, order `1`, core `.06`, gap `.03`, cladding `.20`, domain `5 x 4`, PML `0`, search `1.70`, eight modes, residual `1e-8`, nine samples.

Add negative tests for `NaN`, a malformed Jones value, negative width, inverted indices, PML `> 0`, mesh order `3`, and `implemented` with a null value.

**Step 2: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_baseline_parameters.py' -v
```

Expected: failures because values are still null and validation is not strict enough.

**Step 3: Implement the minimum contract changes.**

Parse complex amplitudes only with `complex(value)` after requiring a string or a two-number `{real, imag}` mapping. Keep all four records `planned`. Use the exact 1B solver declaration `{\"name\": \"analytic-and-scikit-fem\", \"version\": {\"scipy\": \"1.18.0\", \"scikit-fem\": \"12.0.2\"}}`; use `{\"name\": \"femwell\", \"version\": {\"femwell\": \"0.1.12\", \"scikit-fem\": \"12.0.2\", \"gmsh\": \"4.15.2\"}}` for 1C/1D/2A. Extend solver validation to accept either a nonempty version string or a nonempty string-to-string version mapping. Add `cladding_mesh_size` or `core_mesh_size` keys where the approved design requires them. Do not add result values to any parameter file.

**Step 4: Run GREEN and regression.**

Run the focused command from Step 2, then the canonical discovery command. Expected: all tests pass; 1A tests remain green.

**Verification checkpoint:** Reopen each JSON with `load_parameter_record`; assert no nulls remain in the accepted baseline fields, all four statuses are `planned`, and no output artifact has been created.

---

### Task 2: Implement validated geometry, meshing, and normalized source primitives

**Files:**

- Create: `experiments/common/fem_geometry.py`
- Create: `experiments/common/photon_sources.py`
- Create: `experiments/common/test_fem_geometry.py`
- Create: `experiments/common/test_photon_sources.py`

**Interfaces:**

```text
@dataclass(frozen=True)
class MeshBuild:
    mesh_path: Path
    mesh: skfem.MeshTri
    epsilon_basis: skfem.Basis
    epsilon_r: np.ndarray
    triangle_count: int
    material_cells: dict[str, int]
    bounds_um: tuple[float, float, float, float]

def rectangle_core(width_um: float, height_um: float, *, center=(0.0, 0.0),
                   corner_radius_um: float = 0.0) -> Polygon
def triangle_core(vertices_um: Sequence[Sequence[float]], *,
                  orientation_deg: float = 0.0,
                  corner_radius_um: float = 0.0) -> Polygon
def uniform_pair_cores(width_um: float, height_um: float,
                       edge_gap_um: float, width_mismatch_um: float = 0.0,
                       height_mismatch_um: float = 0.0) -> tuple[Polygon, Polygon]
def build_waveguide_mesh(*, cores: Mapping[str, Polygon], domain: Polygon,
                         indices: Mapping[str, float], resolutions_um: Mapping[str, float],
                         default_resolution_um: float, output_path: Path,
                         order: int) -> MeshBuild

@dataclass(frozen=True)
class VectorGaussianSource:
    sigma_x_um: float
    sigma_y_um: float
    offset_um: tuple[float, float]
    jones: tuple[complex, complex]
    phase_rad: float
    background_index: float
    integration_bounds_um: tuple[float, float, float, float]
    electric_scale: complex
    power_w: complex

    electric_xy(coords_um: np.ndarray) -> np.ndarray
    magnetic_xy(coords_um: np.ndarray) -> np.ndarray

def slab_gaussian(x_um: np.ndarray, *, sigma_um: float,
                  offset_um: float, phase_rad: float) -> np.ndarray
def vector_gaussian(*, sigma_x_um: float, sigma_y_um: float,
                    offset_um: tuple[float, float],
                    jones: tuple[complex, complex], phase_rad: float,
                    background_index: float,
                    integration_bounds_um: tuple[float, float, float, float]) -> VectorGaussianSource
normalize_forward_power(source: VectorGaussianSource,
                        tolerance: float = 1e-12) -> VectorGaussianSource
```

**Step 1: Write geometry RED tests.**

Assert exact rectangle area `0.198 um^2`, triangle area `0.200 um^2`, valid positive-area rounded polygons at radii `.02` and `.05`, pair edge gap `.30`, and non-overlap. Build a deliberately coarse temporary real mesh for each geometry, then assert triangle cells exist, every declared material has cells, and bounds match the requested domain. Reject self-intersecting vertices, cores outside the domain, overlapping pair cores, nonpositive resolution, path escape, and output reparse points.

**Step 2: Write source RED tests.**

Check slab even parity at zero offset, phase retention, 2D Jones polarization, the forward silica impedance relation `H = (n/Z0) z-hat cross E`, positive forward power over the declared finite integration bounds, and normalization error below `1e-12`. A zero Jones vector must raise `ValueError`.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_fem_geometry.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_photon_sources.py' -v
```

Expected: import errors for the two new modules.

**Step 4: Implement real geometry and source behavior.**

Use `OrderedDict` with cores before cladding when calling `femwell.mesh.mesh_from_OrderedDict`; write Gmsh with meshio; load with `skfem.io.meshio.from_meshio`; create `ElementTriP0` epsilon values by named subdomain. Use an inward rounded polygon construction and record its realized area; do not silently preserve the sharp-triangle area. Use `scipy.constants` for `Z0`, analytic error-function integrals over the finite rectangular bounds, and SI area conversion in the source power normalization. Evaluate the source on a plotting grid only when creating a figure; retain the analytic callable for FEM quadrature.

**Step 5: Run GREEN and regression.**

Run Step 3 and the canonical discovery command. Expected: all tests pass without writing outside temporary directories.

**Verification checkpoint:** Inspect one temporary `.msh` in the test before cleanup and prove named material cell counts are nonzero; test cleanup must remove only its own temporary directory.

---

### Task 3: Implement FEMWELL mode solving, normalization, phase, and residual diagnostics

**Files:**

- Create: `experiments/common/fem_modes.py`
- Create: `experiments/common/test_fem_modes.py`

**Interfaces:**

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

**Step 1: Write RED tests on the real smoke geometry.**

Solve a coarse `1.0 x .5 um` core. Assert at least one mode, `1.44 < Re(n_eff) < 2.0`, positive power, power error `<1e-6`, and a deterministic phase whose dominant transverse electric component has a positive-real reference-core integral. Solve twice and require overlap magnitude `> .999` after phase fixing.

**Step 2: Write a non-vacuous residual test.**

Reassemble the exact FEMWELL 0.1.12 `aform` and `bform`. FEMWELL solves `(-A)x=lambda(-B)x`, then divides longitudinal DOFs by `1j*sqrt(lambda/k0**4)`. Reapply that factor before evaluating the residual. Assert the returned eigenvector residual is `<1e-8`; perturb a deterministic transverse coefficient by `1e-3` and require the residual to increase by at least `100x` and exceed `1e-7`.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_fem_modes.py' -v
```

Expected: import error for `fem_modes`.

**Step 4: Implement the smallest exact wrapper.**

Call `femwell.maxwell.waveguide.compute_modes` with `solver='scipy'`. Preserve its complex E/H arrays and its power normalization. Calculate power independently with `femwell.maxwell.waveguide.calculate_overlap`. Phase-rotate E and H by the same unit complex factor. Catch an eigensolver exception only to raise `ModeSolveError(context_message) from error`.

**Step 5: Run GREEN and regression.**

Run Step 3 and the canonical discovery command.

**Verification checkpoint:** Record the focused test's triangle count, `n_eff`, power error, and residual in the task report; no accepted result JSON is allowed yet.

---

### Task 4: Implement vector overlaps, classification, tracking, ledgers, and two-guide algebra

**Files:**

- Create: `experiments/common/modal_analysis.py`
- Create: `experiments/common/test_modal_analysis.py`

**Interfaces:**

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

**Step 1: Write RED tests with analytic arrays and real FEM modes.**

Test complex conjugation and phase sensitivity of overlaps, `n_eff` bound classification, TE/TM labeling, symmetry only when a geometry symmetry flag is present, Hungarian maximum-overlap assignment, and rejection when the best overlap is `.79`. Evaluate the analytic Gaussian at FEM quadrature coordinates and use the same symmetrized vector power product as FEMWELL. A ledger must return guided probability, `radiation_or_unrepresented_probability`, numerical closure error, and reject guided probability above one beyond tolerance. Test effective area and confinement bounds, signed longitudinal Poynting data, and a quadratic synthetic beta-versus-frequency curve whose group derivative is known exactly.

**Step 2: Test the 2A algebra independently.**

Use orthonormal synthetic even/odd fields. Require localized transform `[[1,1],[1,-1]]/sqrt(2)`, identity Gram matrix, Hermitian projected beta matrix, `kappa=(beta_plus-beta_minus)/2`, `L_50_50=pi/(4*abs(kappa))`, `L_transfer=pi/(2*abs(kappa))`, and exact agreement between global evolution and the reduced formula. Perturb the Gram matrix and require the validity gate to fail above `1e-3`.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_modal_analysis.py' -v
```

Expected: import error for `modal_analysis`.

**Step 4: Implement behavior.**

Use FEMWELL's vector power product when modal bases differ, an equivalent `skfem.Functional` with the same `0.5 * integral(cross(conj(E_i),H_j)+cross(E_j,conj(H_i)))` convention for the analytic source, `scipy.optimize.linear_sum_assignment` for tracking, and explicit complex linear algebra. Use `G^{-1} C^H diag(beta) C` when the localized basis is non-orthogonal; record both raw `G` and its deviation from identity. Never renormalize a bad ledger to make it close.

**Step 5: Run GREEN and regression.**

Run Step 3 and canonical discovery.

**Verification checkpoint:** Keep the synthetic transfer test exact and the real-mode overlap test numerical; both must pass in a fresh process.

---

### Task 5: Implement convergence decisions, figures, schemas, and atomic publication

**Files:**

- Create: `experiments/common/convergence.py`
- Create: `experiments/common/experiment_plots.py`
- Create: `experiments/common/experiment_artifacts.py`
- Create: `experiments/common/test_convergence.py`
- Create: `experiments/common/test_experiment_plots.py`
- Create: `experiments/common/test_experiment_artifacts.py`

**Interfaces:**

```text
@dataclass(frozen=True)
class GateDecision:
    name: str
    value: float
    operator: str
    threshold: float
    passed: bool

def evaluate_convergence(*, mesh_neff: Sequence[complex],
                         domain_neff: Sequence[complex], power_errors: Sequence[float],
                         residuals: Sequence[float], tracked_overlaps: Sequence[float],
                         closure_errors: Sequence[float]) -> Sequence[GateDecision]
require_all_gates(decisions: Sequence[GateDecision]) -> None

plot_geometry(cores, domain, materials, output_path: Path, caption: str) -> None
plot_mode_components(grid, mode, boundaries, output_path: Path, caption: str) -> None
plot_projection(labels, amplitudes, ledger, output_path: Path, caption: str) -> None
plot_sweep(x, series, xlabel: str, ylabel: str, output_path: Path, caption: str) -> None
plot_convergence(levels, metrics, thresholds, output_path: Path, caption: str) -> None

complex_json(value: complex) -> dict[str, float]
canonical_scientific_parameter_hash(record: Mapping[str, Any]) -> str
write_results_json(record: Mapping[str, Any], output_path: Path) -> None
write_complex_npz(arrays: Mapping[str, np.ndarray], output_path: Path) -> None
@contextmanager
staged_publication(target_dir: Path, required_names: Sequence[str]) -> Iterator[Path]
validate_artifact_inventory(directory: Path, required_names: Sequence[str]) -> None
```

**Step 1: Write convergence RED tests.**

Use exact passing and boundary/failing vectors for all approved thresholds. Require a named decision for every gate and a raised `ConvergenceError` listing every failed gate rather than only the first.

The results JSON test requires these exact top-level members: `schema_version`, `experiment_id`, `status`, `generated_at_utc`, `command`, `input_parameter_file_sha256`, `scientific_parameter_sha256`, `versions`, `inputs`, `modes`, `source`, `projections`, `sweeps`, `convergence`, `acceptance`, `limitations`, and `artifacts`. The accepted result status string is `accepted`; parameter-file status remains a separate concept.

**Step 2: Write artifact and plot RED tests.**

In a temporary Notes 7 directory, round-trip complex scalars/arrays, UTF-8 JSON, finite-only values, and NPZ names. Generate a small Agg PNG, reopen with Pillow, require nonzero dimensions, and require the supplied description to exist in PNG metadata. Test path escape, a reparse-point target, missing required names, zero-byte files, invalid JSON/NPZ/PNG/MSH, publication failure, and an existing accepted set. A failed staging context must preserve the existing set byte-for-byte.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_convergence.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_experiment_*.py' -v
```

Expected: imports fail.

**Step 4: Implement deterministic output.**

Force `matplotlib.use('Agg')` before importing pyplot. Use sorted JSON keys, finite-number validation, explicit schema version `1`, dependency versions, UTC timestamp, pre-acceptance parameter-file SHA-256, a canonical scientific-parameter SHA-256 that excludes only the mutable `status` member, and command line. Stage with `tempfile.mkdtemp(dir=target_dir, prefix='.staging-')` and verify exact required filenames and formats. Before promotion, move any existing required files into a unique same-volume backup directory; promote every staged file; on any exception, move promoted files back to staging and restore every backup before re-raising. Remove the backup only after the full inventory reopens successfully. Never use recursive deletion against an unvalidated path.

**Step 5: Run GREEN and regression.**

Run Step 3 and canonical discovery.

**Verification checkpoint:** The preservation test must compare SHA-256 before/after a deliberate gate failure; no material accepted artifact may exist outside the temporary test directory.

---

### Task 6: Implement Experiment 1B analytic slab solution and independent 1D numerical check

**Files:**

- Create: `experiments/ch01_single_waveguide/slab/slab_analytic.py`
- Create: `experiments/ch01_single_waveguide/slab/run_1b.py`
- Create: `experiments/ch01_single_waveguide/slab/test_slab_analytic.py`
- Create: `experiments/ch01_single_waveguide/slab/test_run_1b.py`

**Interfaces:**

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

**Step 1: Write analytic RED tests.**

Enumerate each continuous TE/TM even/odd interval between trigonometric poles; require no duplicate roots, no root on a pole, correct parity, exponential decay, interface field/derivative continuity, normalized integral one, and pairwise orthogonality. At the baseline require `V=1.406570`, fundamental TE `u=.887759`, `w=1.091019`, `n_eff=1.797947`, overlap amplitude `.971998`, and probability `.944780`, each within `1e-5`.

**Step 2: Write independent-check RED tests.**

Assemble a scalar 1D scikit-fem generalized eigenproblem on `[-4,4] um`, solve without calling `enumerate_slab_modes`, and require fundamental `n_eff` agreement within the frozen grid convergence tolerance. Deliberately shift the analytic target and prove the cross-check fails.

**Step 3: Write driver RED tests.**

Run `profile='test'` in a temporary asset directory. Require the exact eight-file inventory from the design, valid JSON/NPZ, all analytic gates, sweeps with half-width/index/wavelength/source-width/source-offset labels, and no mesh file because 1B is a 1D analytic/scikit-fem calculation. Inject a failed gate and assert nothing is published.

**Step 4: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_slab_analytic.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1b.py' -v
```

Expected: imports fail.

**Step 5: Implement analytic equations and driver.**

Use `scipy.optimize.brentq` only inside pole-free intervals. Implement TE even `u tan(u)=w`, TE odd `-u cot(u)=w`, TM even `u tan(u)=(n_core^2/n_clad^2) w`, and TM odd `-u cot(u)=(n_core^2/n_clad^2) w`. Normalize signed profiles before overlap. Re-enumerate modes for device/wavelength sweeps; reuse the accepted basis only for source-only sweeps. The test profile may use fewer sweep points but must use the same functions and gates.

**Step 6: Run GREEN and regression.**

Run Step 4 and canonical discovery.

**Verification checkpoint:** Results remain in the test temporary directory; the real slab asset directory still contains only its pre-production README.

---

### Task 7: Implement Experiment 1C full-vector rectangular-guide workflow

**Files:**

- Create: `experiments/ch01_single_waveguide/rectangular/run_1c.py`
- Create: `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`

**Interfaces:**

```text
def build_1c_case(parameters: Mapping[str, Any], *, mesh_scale: float = 1.0,
                  domain_scale: float = 1.0, order: int = 1,
                  work_dir: Path) -> dict
def select_1c_modes(mode_solve: ModeSolve, *, n_clad: float,
                    n_core: float) -> Sequence[SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

**Step 1: Write RED integration tests.**

Run a reduced real mesh in a temporary directory. Require a valid named mesh, at least one bound positive-power quasi-TE mode, `1.44 < n_eff < 2`, power error `<1e-6`, residual `<1e-8`, deterministic phase, finite TE fraction/effective area/confinement/Poynting data, a complex source amplitude, and a probability ledger closing within `1e-3`.

**Step 2: Test the experiment policies.**

Assert width/height/wavelength points rebuild the mesh or solve; source offset/polarization points reuse the accepted modal basis. Track the principal mode by overlap, reject an injected `.79` assignment, and require the exact nine-file 1C inventory. Reject any result that calls `radiation_or_unrepresented_probability` propagation loss.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1c.py' -v
```

Expected: import error for `run_1c`.

**Step 4: Implement the driver.**

Build the `.66 x .30 um` core and `4 x 4 um` domain, request six modes around `n_eff=1.70`, classify bound modes, phase-fix, project the unit-power Gaussian, and compute the mesh/domain/order tables. Production scales are `[1.50,1.00,.75]`, domain scales `[.80,1.00,1.25]`, with a second-order medium spot check. The test profile uses coarse/medium meshes and reduced sweep counts but no mocked solver.

**Step 5: Run GREEN and regression.**

Run Step 3 and canonical discovery.

**Verification checkpoint:** No file is published to `assets/experiments/ch01/rectangular`; all integration artifacts are confined to the temporary directory.

---

### Task 8: Implement Experiment 1D triangular-guide and corner workflow

**Files:**

- Create: `experiments/ch01_single_waveguide/triangular/run_1d.py`
- Create: `experiments/ch01_single_waveguide/triangular/test_run_1d.py`

**Interfaces:**

```text
def build_1d_case(parameters: Mapping[str, Any], *, corner_radius_um: float,
                  mesh_scale: float = 1.0, domain_scale: float = 1.0,
                  order: int = 1, work_dir: Path) -> dict
def select_1d_modes(mode_solve: ModeSolve, *, n_clad: float,
                    n_core: float) -> Sequence[SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

**Step 1: Write RED integration tests.**

Run a reduced sharp-triangle mesh. Require exact nominal vertices and stated angles in metadata, realized area `0.200 um^2`, the recorded `~1%` difference from 1C, a bound quasi-TE mode, power/residual/ledger gates, and complex field data.

**Step 2: Test corner and tracking behavior.**

Mesh radius `0`, `.02`, and `.05 um` independently. Require valid polygons, distinct realized areas, nonempty corner-refined cells, mode tracking by overlap, and rejection of ambiguity. Require base/height/orientation/source-offset/corner-radius sweep labels and the exact nine-file 1D inventory.

**Step 3: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_1d.py' -v
```

Expected: import error for `run_1d`.

**Step 4: Implement the driver.**

Use the common vector workflow with bulk `.08 um`, corner `.025 um`, cladding `.20 um`, six modes, and the approved convergence scales. Plot signed/phase-sensitive corner fields and record mesh-dependent corner maxima separately from integrated/modal quantities; do not claim pointwise corner-field convergence when it fails.

**Step 5: Run GREEN and regression.**

Run Step 3 and canonical discovery.

**Verification checkpoint:** No file is published to `assets/experiments/ch01/triangular`; temporary artifacts alone must satisfy inventory validation.

---

### Task 9: Implement Experiment 2A global supermodes, localized basis, and transfer

**Files:**

- Create: `experiments/ch02_two_waveguides/uniform_pair/run_2a.py`
- Create: `experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py`

**Interfaces:**

```text
def reproduce_isolated_guides(parameters: Mapping[str, Any], *,
                              profile: str, work_dir: Path) -> tuple[dict, dict]
def build_2a_case(parameters: Mapping[str, Any], *, mesh_scale: float = 1.0,
                  domain_scale: float = 1.0, order: int = 1,
                  work_dir: Path) -> dict
select_supermode_pair(mode_solve: ModeSolve) -> tuple[SolvedMode, SolvedMode]
run(parameters_path: Path, output_dir: Path, *, profile: str = 'production') -> dict
```

**Step 1: Write RED isolated/global tests.**

Reproduce isolated guide A and B with the exact 1C geometry/material/source conventions and require their principal `n_eff` values to agree within `1e-3`. On the symmetric pair, identify phase-fixed even and odd quasi-TE global modes by mirrored vector overlap, not eigenvalue order alone.

**Step 2: Write RED localized-basis tests.**

Require exported complex Gram matrix `G`, transformation `C`, localized fields, projected `B_local`, onsite betas, `kappa`, `delta`, `Omega`, isolated-to-onsite discrepancy, and basis residual. Gate identity deviation, two-state residual, and full-global versus reduced evolution at `<1e-3`. Require localized guide-A initial amplitudes `(1,0)`, probability closure, and formulas for 50:50 and complete-transfer lengths derived only from converged betas.

**Step 3: Test sweeps and publication failure.**

Require gap points from `.25` through `.80 um`, deliberate guide-B width mismatch about zero, wavelength, and relative-phase sweeps. Every device/wavelength point must re-solve and track. Reject a case with ambiguous supermode parity or failed Gram gate. Require the exact nine-file 2A inventory and preservation of an existing set on failure.

**Step 4: Run RED.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_run_2a.py' -v
```

Expected: import error for `run_2a`.

**Step 5: Implement the driver.**

Build the `5 x 4 um` domain with two `.66 x .30 um` cores and `.30 um` edge gap. Request eight candidates, select the even/odd quasi-TE pair, construct localized E and H fields, and compute exact full-global evolution over at least one transfer period. Production uses all approved mesh/domain/order checks; the test profile uses reduced meshes but the same algebra and gates.

**Step 6: Run GREEN and regression.**

Run Step 4 and canonical discovery.

**Verification checkpoint:** No file is published to `assets/experiments/ch02/uniform_pair`; the reduced real solve and all 2A algebra gates must pass in temporary storage.

---

### Task 10: Run production calculations, publish accepted artifacts, and update the five-stage records

**Files:**

- Modify after each accepted run: the four `baseline_parameters.json` files
- Modify after all four accepted runs: the four experiment `README.md` files
- Modify after all four accepted runs: `notes/07_photon_modes_waveguides_and_loss/notes_experiment.md`
- Create: all required artifacts under:
  - `assets/experiments/ch01/slab/`
  - `assets/experiments/ch01/rectangular/`
  - `assets/experiments/ch01/triangular/`
  - `assets/experiments/ch02/uniform_pair/`
- Create: `experiments/test_accepted_experiments.py`

**Step 1: Freeze pre-production evidence.**

Run the hash command in Canonical Commands. Confirm the four asset directories contain no accepted result inventory. Run canonical discovery and save its terminal output in the task report.

**Step 2: Run 1B production.**

```powershell
& $python `
  'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\run_1b.py' `
  --parameters 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\baseline_parameters.json' `
  --output-dir 'notes\07_photon_modes_waveguides_and_loss\assets\experiments\ch01\slab'
```

Inspect `1b_results.json`; only after every decision is `passed: true`, change 1B status to `implemented` and verify the frozen solver-version mapping against the environment lock. If the run fails, diagnose and return to the responsible earlier task using TDD; do not relax a threshold in the production driver.

**Step 3: Run 1C production.**

```powershell
& $python `
  'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\rectangular\run_1c.py' `
  --parameters 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\rectangular\baseline_parameters.json' `
  --output-dir 'notes\07_photon_modes_waveguides_and_loss\assets\experiments\ch01\rectangular'
```

Require all 1C gates and exact inventory before changing status to `implemented`; verify the frozen FEMWELL/dependency version mapping against the result metadata.

**Step 4: Run 1D production.**

```powershell
& $python `
  'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\triangular\run_1d.py' `
  --parameters 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\triangular\baseline_parameters.json' `
  --output-dir 'notes\07_photon_modes_waveguides_and_loss\assets\experiments\ch01\triangular'
```

Require all 1D gates and exact inventory before its status transition.

**Step 5: Run 2A production.**

```powershell
& $python `
  'notes\07_photon_modes_waveguides_and_loss\experiments\ch02_two_waveguides\uniform_pair\run_2a.py' `
  --parameters 'notes\07_photon_modes_waveguides_and_loss\experiments\ch02_two_waveguides\uniform_pair\baseline_parameters.json' `
  --output-dir 'notes\07_photon_modes_waveguides_and_loss\assets\experiments\ch02\uniform_pair'
```

Require all common and 2A-specific gates and exact inventory before its status transition.

**Step 6: Write accepted-artifact RED tests before documentation edits.**

The test must reopen all four result JSON files, every NPZ, PNG, and applicable mesh; assert exact required inventories, `implemented` parameter status, finite values, complex encoding, current canonical scientific-parameter hash agreement, the recorded pre-acceptance full-file hash, version metadata, all gates passing, and every artifact reference resolving beneath Notes 7. It must assert 1B's analytic regression targets and 2A's isolated-to-1C and reduced-to-full agreements.

Run:

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_accepted_experiments.py' -v
```

Expected RED: README/notes links and implemented status assertions fail until the next step; numerical artifact assertions already pass.

**Step 7: Update documentation from accepted JSON only.**

For each experiment README and matching `notes_experiment.md` section, retain the exact headings:

```text
### Stage 1 — Present the complete equation and conditions
### Stage 2 — Solve and calculate the allowed modes
### Stage 3 — Define the photon and calculate its amplitudes
### Stage 4 — Generate the required pictures
### Stage 5 — Study parameters and determine function
```

Stage 1 records frozen equations, units, geometry, materials, source, boundary, and conventions. Stage 2 cites computed modes, betas, `n_eff`, residuals, and convergence. Stage 3 cites the normalized photon, complex amplitudes, and complete ledger. Stage 4 links every required PNG/JSON/NPZ/MSH. Stage 5 reports only executed sweeps, function conclusions, acceptance gates, and an explicit still-planned list. Preserve the existing broader analytic theory and replace only obsolete statements saying no executable result is claimed.

**Step 8: Run GREEN and regression.**

Run the accepted-artifact test and canonical discovery.

**Verification checkpoint:** All four production inventories exist and pass; all four records are implemented; no failed staging directory remains; 1A tests remain green.

---

### Task 11: Perform final scientific, structural, and preservation verification

**Files:**

- Create: `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/final-verification.md`
- Modify only if a verification failure is first reproduced by a test: the responsible production or test file

**Step 1: Run the complete suite in a fresh process.**

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_*.py' -v
```

Record the exact test count, exit code, and elapsed time. No filtered or previously cached result is sufficient.

**Step 2: Re-run the environment smoke test.**

```powershell
& $python `
  'notes\07_photon_modes_waveguides_and_loss\experiments\environment\verify_environment.py'
```

Require a new JSON report with `research_experiment: false`, a nonempty mesh, and bound `n_eff`.

**Step 3: Verify protected files and workspace boundaries.**

Recompute SHA-256. Require exact matches for the 1A generator and `1a_results.json`, and for root `notes.md`. Record the intended new hash for `notes_experiment.md` and compare it to the saved pre-production hash to prove that it changed only in the documentation task. Use `rg --files` to prove every new source, test, report, mesh, data file, and image is beneath Notes 7.

**Step 4: Inspect every accepted scientific decision.**

Build a compact table from the four result JSONs containing triangle counts, accepted mesh/domain/order, principal `n_eff`, power error, residual, last-two-level drift, tracking minimum, closure error, and all 2A-specific discrepancies. Assert units and definitions are present. Explicitly list the non-goals: no PML leakage result, no material loss result, no interface reflection result, and no 2B scattering result.

**Step 5: Inspect visual artifacts.**

Open all 24 PNGs with Pillow, check dimensions and metadata, and visually inspect at least geometry, signed/phase-sensitive field, projection/transfer, and convergence figures for every experiment. Confirm material boundaries are visible, axes/units are legible, phase is not reduced to magnitude alone, and captions match the parameter tag.

**Step 6: Record final verification.**

Write `final-verification.md` with commands, exact outputs, accepted metrics, file-preservation hashes, artifact inventories, and remaining limitations. Do not say complete if any gate, test, link, inventory, or preservation check fails.

**Final checkpoint:** Run the complete suite once more after any fix. The final user report may claim completion only from that fresh green run and the accepted artifact metrics.

## Execution order and dependency map

```text
Task 1 contracts
  -> Task 2 geometry/sources
  -> Task 3 FEM modes
  -> Task 4 modal analysis
  -> Task 5 convergence/artifacts
       -> Task 6 1B
       -> Task 7 1C
       -> Task 8 1D
       -> Task 9 2A (also consumes accepted 1C conventions)
            -> Task 10 production and documentation
                 -> Task 11 final verification
```

Tasks 6–8 can be developed independently after Tasks 1–5, but Task 9 must use the same frozen 1C conventions and Task 10 must publish 1C before 2A. Because all workers share one filesystem, only one worker may modify a shared module at a time; independent workers must receive disjoint ownership of experiment directories.

## Definition of done

- All four parameter records contain the approved frozen values and honest implemented solver versions.
- The exact 1B/1C/1D/2A artifact inventories exist beneath their Notes 7 asset subfolders and reopen successfully.
- Every applicable scientific gate passes without threshold relaxation.
- All four READMEs and `notes_experiment.md` retain the five-stage protocol and cite only accepted results.
- Existing 1A source/results and root `notes.md` are unchanged.
- The complete fresh test suite and environment smoke check pass.
- The final verification report states computed values, limitations, and preservation evidence.
