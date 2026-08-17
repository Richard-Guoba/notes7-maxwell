# Task 5: Implement convergence decisions, figures, schemas, and atomic publication

## Files

- Create: `experiments/common/convergence.py`
- Create: `experiments/common/experiment_plots.py`
- Create: `experiments/common/experiment_artifacts.py`
- Create: `experiments/common/test_convergence.py`
- Create: `experiments/common/test_experiment_plots.py`
- Create: `experiments/common/test_experiment_artifacts.py`

## Interfaces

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

## Step 1: Write convergence RED tests

Use exact passing and boundary/failing vectors for all approved thresholds. Require a named decision for every gate and a raised `ConvergenceError` listing every failed gate rather than only the first.

The results JSON test requires these exact top-level members: `schema_version`, `experiment_id`, `status`, `generated_at_utc`, `command`, `input_parameter_file_sha256`, `scientific_parameter_sha256`, `versions`, `inputs`, `modes`, `source`, `projections`, `sweeps`, `convergence`, `acceptance`, `limitations`, and `artifacts`. The accepted result status string is `accepted`; parameter-file status remains a separate concept.

## Step 2: Write artifact and plot RED tests

In a temporary Notes 7 directory, round-trip complex scalars/arrays, UTF-8 JSON, finite-only values, and NPZ names. Generate a small Agg PNG, reopen with Pillow, require nonzero dimensions, and require the supplied description to exist in PNG metadata. Test path escape, a reparse-point target, missing required names, zero-byte files, invalid JSON/NPZ/PNG/MSH, publication failure, and an existing accepted set. A failed staging context must preserve the existing set byte-for-byte.

## Step 3: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_convergence.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_experiment_*.py' -v
```

Expected: imports fail.

## Step 4: Implement deterministic output

Force `matplotlib.use('Agg')` before importing pyplot. Use sorted JSON keys, finite-number validation, explicit schema version `1`, dependency versions, UTC timestamp, pre-acceptance parameter-file SHA-256, a canonical scientific-parameter SHA-256 that excludes only the mutable `status` member, and command line. Stage with `tempfile.mkdtemp(dir=target_dir, prefix='.staging-')` and verify exact required filenames and formats. Before promotion, move any existing required files into a unique same-volume backup directory; promote every staged file; on any exception, move promoted files back to staging and restore every backup before re-raising. Remove the backup only after the full inventory reopens successfully. Never use recursive deletion against an unvalidated path.

## Step 5: Run GREEN and regression

Run Step 3 and canonical discovery.

## Verification checkpoint

The preservation test must compare SHA-256 before/after a deliberate gate failure; no material accepted artifact may exist outside the temporary test directory.
