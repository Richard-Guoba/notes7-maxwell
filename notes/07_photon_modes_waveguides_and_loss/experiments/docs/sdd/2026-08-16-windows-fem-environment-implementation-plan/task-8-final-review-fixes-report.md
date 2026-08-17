# Task 8 final-review fixes report

Date: 2026-08-16

## Scope and corrections

Updated `experiments/README.md` and `experiments/environment/README.md` to
describe the installed, smoke-verified local environment, ordinary lock-based
reruns, `-RefreshLock`, direct verifier invocation, retained evidence, and
safe recovery boundaries. No WSL, global installation, `--user` installation,
or automatic deletion/recreation is used.

`environment/setup_environment.ps1` now accepts `-RefreshLock`, selects a
non-empty `requirements-win.lock` by default, and otherwise selects
`requirements-win.txt`. It retains each native pip/verifier command's combined
output and exit label in a fresh GUID-bearing `logs/setup-output-*.txt` while
also forwarding native output to the caller. It preserves the existing Notes 7
containment checks, reparse-point checks, transcript, incomplete-venv refusal,
and nonzero-exit handling. A successful `pip freeze` still regenerates the
UTF-8 lock.

`test_environment_structure.py` now enforces the exact input-unit inventories,
solver/status/top-level boundary, required output sets, and empty planned asset
directories for 1B, 1C, 1D, and 2A. Its temporary regression fixtures reject a
missing output, a missing input field, and a nested asset result. The
`common/test_common_structure.py` fallback now only handles a missing
top-level `experiments` module.

The 1B record now declares the known lossless analytic baseline
`absorption_imag_epsilon: { value: 0.0, unit: 1 }` without a selection status,
and names the protocol parity, cutoff, group, spectral, residual, absorption,
and reconstruction outputs. The 2A record preserves its prior outputs and
adds global-mode, Gram/projected-beta, onsite-beta, Omega, basis, group/bandwidth,
and separately named loss-channel outputs. All four records remain `planned`.

The implementation-plan addendum records these authoritative-protocol and
reproducibility corrections without changing either root note.

## TDD evidence

RED command:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

The first run executed 12 tests and reported the intended failures for the
missing 1B protocol outputs and missing setup lock/output-log contract. It
also exposed a test-fixture mistake (removing an output that did not yet exist);
that fixture was corrected to remove the existing `beta` output before the
production changes were made.

GREEN command (same command): 12 tests passed.

Bootstrap-safe unit discovery before setup:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments' -p 'test_*.py' -v
```

Result: 26 tests passed.

## Default lock-restoration setup evidence

The revised setup was run once from `experiments/environment` with:

```powershell
& '.\setup_environment.ps1'
```

It selected `requirements-win.lock` and completed successfully. The generated
native-output evidence is
`environment/logs/setup-output-20260816T184449842-11ed2853d9254cd0bb95b5b7cc32a5c7.txt`
(17,962 bytes). Its concise relevant entries include:

- `Dependency installation from requirements-win.lock` followed by exit code 0.
- `Smoke verifier`, `smoke-test passed: 1016 triangles, n_eff=1.687571`, and
  verifier exit code 0.

The pip-upgrade attempt emitted sandbox network-retry warnings but exited 0;
dependency installation used the existing lock and completed locally. No
alternative installer or unsafe workaround was used.

The newest verifier report is
`environment/logs/verify-20260816T174500056468Z.json`, with mesh
`environment/logs/smoke-20260816T174500056468Z/smoke_mesh.msh`. Inspection
found `status: smoke-test`, `research_experiment: false`, 1,016 triangles, and
effective index `1.6875712301153196`, which is strictly between 1.44 and 2.0.

## Final verification

Full venv discovery suite:

```powershell
& '.\environment\.venv\Scripts\python.exe' -m unittest discover -s '.' -p 'test_*.py' -v
```

Result: 26 tests passed.

Unchanged Experiment 1A suite:

```powershell
& '.\environment\.venv\Scripts\python.exe' -m unittest discover -s '.\ch01_single_waveguide\circular' -p 'test_*.py' -v
```

Result: 2 tests passed. No Experiment 1A source or accepted asset was edited.

Experiments 1B--2A physical solving has not begun. No 1B--2A result artifact
or status change was created.
