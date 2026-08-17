# Task 7: Run the complete preparation gate

This task is verification-only except for its report. Do not alter production,
test, note, experiment, or asset files.

## Required checks

1. With the local venv Python, run full experiment test discovery from the
   workspace root:

   ```powershell
   & 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments' -p 'test_*.py' -v
   ```

2. Re-run existing Experiment 1A tests unchanged:

   ```powershell
   & 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\circular' -p 'test_*.py' -v
   ```

3. Re-run the environment verifier and retain the new report:

   ```powershell
   & 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\verify_environment.py'
   ```

4. Perform read-only audits proving:
   - `notes.md` and `notes_experiment.md` exist directly at the Notes 7 root;
   - all four baseline records validate, have the intended experiment IDs, and
     remain `planned`;
   - all four README scaffolds contain the exact five stages in order;
   - the lock, at least one setup transcript, and verification report exist;
   - new preparation files and referenced generated paths stay beneath Notes 7;
   - no 1B/1C/1D/2A JSON or README claims `implemented` status/results;
   - existing 1A source and accepted assets remain intact. Use the pre-work
     baseline and task reports as evidence; do not rewrite or regenerate 1A.
5. Record exact Python, FEMWELL, Gmsh, and SciPy versions; test counts; latest
   smoke triangle count and effective index; lock/report absolute paths; and
   explicitly state that physical solving for 1B–2A has not begun.

## Constraints

- No file changes except `task-7-report.md` in this SDD directory and the new
  verifier-generated timestamped smoke evidence.
- No package installation, setup rerun, WSL/system/commercial tools, Git init,
  Experiment 1A generation, or 1B–2A solve.
- If any check fails, diagnose and report it; do not broaden scope or silently
  patch production code.

## Report

Write `task-7-report.md` with commands, exit codes/counts, audit evidence,
versions, absolute evidence paths, and any concerns.
