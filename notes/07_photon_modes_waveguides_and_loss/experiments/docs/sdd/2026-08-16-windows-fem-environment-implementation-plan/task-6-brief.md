# Task 6: Create and run the isolated Windows setup

## Scope

- Create `experiments/environment/setup_environment.ps1`.
- Add the setup-contract test to `experiments/test_environment_structure.py`.
- Run the setup to create only the local `.venv`, `requirements-win.lock`, and timestamped logs/report under `experiments/environment/`.
- Do not edit root notes, Experiment 1A, or planned experiment records.

## Required implementation sequence

1. Add a failing structural test that reads the setup script and requires:
   `$PSScriptRoot`, `.venv`, `-m venv`, `requirements-win.txt`,
   `requirements-win.lock`, `verify_environment.py`, and `Start-Transcript`.
   It must reject `--user`, `Remove-Item`, and `wsl`.
2. Run the focused structural test and record the expected RED failure.
3. Implement the script with `$ErrorActionPreference = 'Stop'` and this exact
   bootstrap interpreter:

   ```powershell
   $BootstrapPython = 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
   ```

4. Resolve project targets from `$PSScriptRoot`. Validate the full venv target
   is strictly inside the full Notes 7 root using a directory-boundary-aware
   comparison before creating it.
5. Create `logs/` if needed, start a timestamped transcript, then in
   `try/finally`:
   - verify the bootstrap interpreter exists;
   - create `.venv` with `-m venv` only if its Python executable is absent;
   - use only the venv Python to upgrade pip;
   - install `-r requirements-win.txt` without `--user`;
   - write the output of `-m pip freeze` as UTF-8 to
     `requirements-win.lock`;
   - run the venv Python on `verify_environment.py`;
   - check `$LASTEXITCODE` after every native process and throw on nonzero;
   - always stop the transcript in `finally`.
6. Never delete or automatically recreate an existing venv.
7. Run the setup-contract test, then execute the setup script.
8. Inspect evidence: all ten direct distributions in the lock; the latest
   transcript has no terminating error; the newest verification JSON records
   a `smoke-test`, `research_experiment: false`, positive triangle count, and
   `1.44 < effective_index < 2.0`.

## Commands

Focused test:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

Setup:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\setup_environment.ps1'
```

If installation is blocked by restricted network access, retry the exact setup
command through the normal approval mechanism. Do not install globally, enable
WSL, change Windows settings, or substitute commercial software.

## Report

Write `task-6-report.md` in this SDD directory with RED/GREEN evidence,
installation and smoke evidence, exact generated paths, files changed, a
self-review, and any concerns. No Git commands or commits.
