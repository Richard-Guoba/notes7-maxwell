# Task 2 report: canonical path and containment interfaces

## Implementation

Added the `experiments` and `experiments.common` package initializers and
implemented `experiments.common.paths` with the required public interfaces:

- `NOTES_ROOT`, `EXPERIMENTS_ROOT`, and `ASSETS_ROOT` derive from the fixed
  Notes 7 layout.
- `experiment_source_dir(name)` maps the five named experiment source
  directories from the brief and rejects unknown names with `ValueError`.
- `experiment_asset_dir(chapter, name)` supports `ch01` and `ch02` and rejects
  unknown chapters with `ValueError`.
- `require_within_notes(path)` resolves a candidate path and rejects paths that
  escape `NOTES_ROOT` with `ValueError`.

Added `common/README.md` documenting these names and the no-path-escape rule.
Added the exact three-test contract in `common/test_common_structure.py`.

## TDD checkpoints

### RED

Command, run from `notes/07_photon_modes_waveguides_and_loss`:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'experiments\common\test_common_structure.py' -v
```

Relevant failure before implementation:

```text
ImportError: Failed to import test module: test_common_structure
ModuleNotFoundError: No module named 'experiments.common.paths'
Ran 1 test in 0.000s
FAILED (errors=1)
```

### GREEN

The same command after implementation produced:

```text
test_escape_is_rejected (...) ... ok
test_known_experiment_paths (...) ... ok
test_roots_are_inside_notes_7 (...) ... ok
----------------------------------------------------------------------
Ran 3 tests in 0.001s

OK
```

Additional regression check, run from the same Notes 7 directory:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s experiments -p 'test*.py' -v
```

Result: `Ran 14 tests in 0.005s` and `OK`.

## Files changed

- `experiments/__init__.py`
- `experiments/common/__init__.py`
- `experiments/common/paths.py`
- `experiments/common/test_common_structure.py`
- `experiments/common/README.md`
- This report file.

Existing Notes 7 root notes and Experiment 1A files were not modified.

## Self-review

- The root calculation uses `Path(__file__).resolve().parents[2]`, which points
  to the Notes 7 directory for this module.
- All produced paths pass through `require_within_notes`, including paths for
  directories that do not yet exist.
- `Path.resolve()` plus `relative_to()` rejects traversal outside Notes 7 and
  handles filesystem-resolved paths consistently.
- The public behavior is covered by the requested root, known-path, and escape
  tests; the full existing experiment test suite remains green.

## Concerns

No known concerns for the Task 2 contract. The implementation intentionally
validates the fixed chapter/name vocabulary and does not create directories.
