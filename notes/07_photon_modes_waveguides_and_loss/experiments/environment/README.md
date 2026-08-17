# Notes 7 Windows FEM environment

This directory contains the installed and smoke-verified local Windows FEM
environment for Notes 7 finite-element preparation. Direct dependencies are
declared in `requirements-win.txt`; the reproducible installed set is recorded
in `requirements-win.lock`.

From this `environment` directory, perform an ordinary setup/rerun and an
independent verifier rerun with:

```powershell
& '.\setup_environment.ps1'
& '.\.venv\Scripts\python.exe' '.\verify_environment.py'
```

When a non-empty `requirements-win.lock` exists, the default setup restores
from it and reuses the existing `.venv`. To explicitly resolve from
`requirements-win.txt` and regenerate the lock, run:

```powershell
& '.\setup_environment.ps1' -RefreshLock
```

`logs/setup-*.txt` is the PowerShell transcript, while the GUID-bearing
`logs/setup-output-*.txt` retains the native pip and verifier output. The
latest `logs/verify-*.json` is the smoke-verification record and names its
corresponding mesh beneath `logs/smoke-*/`; the lock records the installed
packages.

If a dependency operation cannot reach the network, restore connectivity (or
obtain the required network approval) and rerun the exact local command. Do
not install globally or with `--user`. Setup refuses to delete or recreate an
incomplete existing `.venv`; inspect and repair or deliberately replace it
before rerunning.

The `.venv`, lock file, and logs are local to Notes 7. WSL is not invoked.
Generated data and figures belong under `../../assets/experiments/`, while
experiment source/configuration remains under the `ch01_*` and `ch02_*`
directories. Experiments 1B--2A remain planned, with no physical results.
