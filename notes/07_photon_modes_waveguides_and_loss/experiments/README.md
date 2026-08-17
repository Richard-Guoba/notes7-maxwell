# Notes 7 experiments

This directory is the source and environment boundary for the Notes 7 photon
modes, waveguides, and loss experiments. It keeps planned finite-element work
bootstrap-safe: declarations and documentation can be checked before any
third-party dependency is installed.

## Four layers

1. **Root notes** — `../notes.md` and `../notes_experiment.md` are the
   authoritative scientific notes and remain at the Notes 7 root.
2. **Experiment code/configuration** — the `ch01_*` and `ch02_*` directories
   hold experiment-specific source and configuration. Experiment 1A's
   existing circular implementation remains separate and unchanged.
3. **Environment/common tooling** — `environment/` contains the installed,
   smoke-verified local Windows FEM environment and the setup/verification
   tooling shared by experiments.
4. **Generated assets** — `../assets/experiments/` is the output boundary for
   generated data and figures. Its per-experiment README files reserve output
   locations without claiming that planned results exist.

## Local environment

From this `experiments` directory, use the reusable local environment:

```powershell
& '.\environment\setup_environment.ps1'
& '.\environment\.venv\Scripts\python.exe' '.\environment\verify_environment.py'
```

The ordinary setup command reuses the existing `.venv` and, when the non-empty
`environment/requirements-win.lock` exists, restores its pinned dependency
set. To deliberately resolve from `environment/requirements-win.txt` and
regenerate the lock, use:

```powershell
& '.\environment\setup_environment.ps1' -RefreshLock
```

`environment/logs/` retains a timestamped PowerShell transcript
(`setup-*.txt`), a GUID-bearing native-output log (`setup-output-*.txt`), and
the verifier's timestamped JSON report (`verify-*.json`). Each verifier report
points to its smoke mesh inside the matching `smoke-*` directory. The lock
records the installed dependency set; it is not an experiment result.

If dependency resolution cannot reach the network, restore connectivity (or
obtain the required network approval) and rerun the same local setup command;
do not use global or `--user` installation. If an existing `.venv` is
incomplete, setup stops and preserves it for inspection rather than deleting
or recreating it. Repair or deliberately replace it only after inspecting that
local directory, then rerun setup.

WSL is not invoked. Experiment 1B through 2A remain planned, and no physical
results for them are present.
