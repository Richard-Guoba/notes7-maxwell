# Task 6 report — isolated Windows FEM setup

## RED

Added `test_setup_script_bootstraps_only_a_safe_local_environment` to
`experiments/test_environment_structure.py`. The test names the protected
break: a missing setup entry point or one that can escape the approved local
environment boundary. The approved focused command was run before the setup
script existed:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

Result: 5 existing tests passed and the new test raised the expected
`FileNotFoundError` for
`experiments/environment/setup_environment.ps1`; the suite reported `Ran 6`
and `FAILED (errors=1)`.

## GREEN

Created `experiments/environment/setup_environment.ps1` with the required
bundled bootstrap interpreter, project targets rooted at `$PSScriptRoot`, a
directory-boundary-aware venv containment check, local `.venv` creation only
when no venv Python exists, checked native-process exit codes, UTF-8 lock
generation, verification, and transcript cleanup in `finally`.

The same focused command was rerun after implementation and again after
installation. The fresh final result was `Ran 6 tests in 0.002s` and `OK`.
The contract test confirms all required setup tokens and rejects `--user`,
`Remove-Item`, and `wsl`.

## Installation and smoke evidence

The first setup invocation encountered the expected restricted-network failure
(`WinError 10013`) while resolving pip packages. The exact approved setup
command was retried with network approval:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\setup_environment.ps1'
```

It installed the dependency stack into the local environment only. The lock
contains every direct distribution: `numpy`, `scipy`, `matplotlib`, `pillow`,
`shapely`, `gmsh`, `meshio`, `scikit-fem`, `femwell`, and `pytest`.

The setup transcript ended normally and a literal search found no `Terminating
error`. The setup-created verification report is
`verify-20260816T170525659621Z.json`; an additional explicit verification
check generated `verify-20260816T170700640046Z.json`. The newest report records:

- `status`: `smoke-test`
- `research_experiment`: `false`
- `triangle_count`: `1016`
- `effective_index`: `1.68757123011532`
- Python: `3.12.13`; FEMWELL: `0.1.12`; Gmsh: `4.15.2`; SciPy: `1.18.0`

The effective index satisfies `1.44 < 1.68757123011532 < 2.0`. This is the
explicit environment smoke test only; no 1B, 1C, 1D, or 2A physical solve was
performed.

## Generated paths

- `experiments/environment/.venv/`
- `experiments/environment/requirements-win.lock`
- `experiments/environment/logs/setup-20260816T180042696.txt`
- `experiments/environment/logs/verify-20260816T170525659621Z.json`
- `experiments/environment/logs/verify-20260816T170700640046Z.json`
- `experiments/environment/logs/smoke-20260816T170700640046Z/smoke_mesh.msh`

All paths are beneath `notes/07_photon_modes_waveguides_and_loss/`.

## Files changed

- `experiments/test_environment_structure.py`
- `experiments/environment/setup_environment.ps1`
- `experiments/docs/sdd/2026-08-16-windows-fem-environment-implementation-plan/task-6-report.md`

## Self-review and concern

Reviewed the setup entry point against the Task 6 contract: it has no global
or user-scoped installation, no deletion/recreation path for an existing
environment, no system-setting changes, and uses only the approved smoke
verification. The initial sandbox network denial is documented above; the
approved retry completed. `Start-Transcript` recorded the session header and
normal footer but did not reproduce the native pip output in the transcript;
the lock file and setup-created verification JSON provide the direct
completion evidence.

## Fix round 1 — containment and preservation review

### RED/GREEN

The setup-contract test was extended before changing the script to require the
exact bootstrap interpreter, `$ErrorActionPreference = 'Stop'`, containment
signals, reparse-point protection, a `try`/`finally` with `Stop-Transcript`,
venv-only pip invocations, at least five `$LASTEXITCODE` checks, and a GUID in
the transcript name. It also now rejects forced transcript overwrites and
checks that every planned source directory contains only `.gitkeep`,
`README.md`, and `baseline_parameters.json`, with status still `planned` and
no filename containing `result`.

RED command (same focused command as above) reported `Ran 7 tests` and
`FAILED (failures=1)`: the expected missing `Assert-NotReparsePoint` safeguard
caused the failure. GREEN rerun reported `Ran 7 tests in 0.003s` and `OK`.

`setup_environment.ps1` now defines `Assert-NotReparsePoint`. Before
creating, writing, or executing project targets, it rejects existing reparse
points for the script/environment root, `.venv`, venv Python, requirements,
verifier, existing lock, logs directory, and transcript path. The original
directory-boundary-aware venv check remains. The transcript name now combines
a timestamp and a GUID, and `Start-Transcript` no longer uses `-Force`.

### Revised setup evidence

The revised setup command was run once with the existing local venv; it did
not delete or recreate it. It created this new transcript and smoke evidence:

- `experiments/environment/logs/setup-20260816T181537510-ab50af638d2e4bc39bd6d7b3d8683b53.txt`
- `experiments/environment/logs/verify-20260816T171547540473Z.json`
- `experiments/environment/logs/smoke-20260816T171547540473Z/smoke_mesh.msh`

The transcript has no `Terminating error`. The JSON again records
`smoke-test`, `research_experiment: false`, `1016` triangles, and
`effective_index: 1.68757123011532`.

### Independent preservation evidence

The following observed `LastWriteTimeUtc` values all predate the
`2026-08-16T16:59:00Z` pre-work/baseline checkpoint:

- `notes.md`: `2026-08-13T08:30:23.5553357Z`
- `notes_experiment.md`: `2026-08-16T16:58:09.5591639Z`
- `experiments/ch01_single_waveguide/circular/generate_1a_figures.py`:
  `2026-08-16T14:26:55.6440252Z`
- `experiments/ch01_single_waveguide/circular/test_generate_1a_figures.py`:
  `2026-08-16T16:18:51.7776577Z`
- `assets/experiments/ch01/circular/1a_allowed_mode.png`:
  `2026-08-16T15:43:48.8659448Z`
- `assets/experiments/ch01/circular/1a_geometry.png`:
  `2026-08-16T15:43:48.2510511Z`
- `assets/experiments/ch01/circular/1a_mode_parameter_sweeps.png`:
  `2026-08-16T15:43:48.9538917Z`
- `assets/experiments/ch01/circular/1a_overlap_parameter_sweeps.png`:
  `2026-08-16T15:43:49.3328915Z`
- `assets/experiments/ch01/circular/1a_photon_projection.png`:
  `2026-08-16T15:43:49.0261625Z`
- `assets/experiments/ch01/circular/1a_results.json`:
  `2026-08-16T15:43:49.3338911Z`
- `assets/experiments/ch01/circular/1a_spatial_amplitude.png`:
  `2026-08-16T15:43:49.2500920Z`

The exact current planned-directory inventories are:

- `ch01_single_waveguide/slab`: `.gitkeep`, `baseline_parameters.json`, `README.md`
- `ch01_single_waveguide/rectangular`: `.gitkeep`, `baseline_parameters.json`, `README.md`
- `ch01_single_waveguide/triangular`: `.gitkeep`, `baseline_parameters.json`, `README.md`
- `ch02_two_waveguides/uniform_pair`: `.gitkeep`, `baseline_parameters.json`, `README.md`

No pre-work checksums were supplied, so this report makes no checksum-based
preservation claim. The timestamp and inventory evidence is an independent
read-only audit; the strengthened test confirms all four records remain
`planned` and contain no result artifact.

## Fix round 2 — recursive planned-directory inventory

The planned-directory inventory guard now enumerates every descendant with
`rglob("*")`, converts each path to a relative POSIX path, and allows only the
three exact root-level paths `.gitkeep`, `README.md`, and
`baseline_parameters.json`. It separately rejects every descendant directory,
so a nested `results/` tree cannot satisfy the allowlist. The existing
planned-status and `result`-name checks remain in place.

RED: the new temporary-directory regression test and the existing inventory
test failed as expected because `_assert_scaffold_inventory` was absent
(`AttributeError`; 8 tests run, 2 errors). The temporary fixture created
`results/artifact.json` only beneath the operating system temporary directory;
no planned directory was modified.

GREEN: after adding the recursive helper, the focused structural suite reported
`Ran 8 tests in 0.007s` and `OK`, including
`test_planned_inventory_rejects_nested_result_artifacts`. No setup execution
was needed because this round modifies only bootstrap-safe structural tests;
the prior Task 6 setup and smoke evidence remains unchanged.
