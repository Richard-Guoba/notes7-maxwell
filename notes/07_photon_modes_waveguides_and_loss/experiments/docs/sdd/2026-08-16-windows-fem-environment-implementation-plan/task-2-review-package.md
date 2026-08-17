# Task 2 review package

Base: working tree after approved Task 1; Task 2 files were absent.
Head: current working tree after Task 2.

## File: notes/07_photon_modes_waveguides_and_loss/experiments/__init__.py

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/__init__.py

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/paths.py

```text
from pathlib import Path


NOTES_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
ASSETS_ROOT = NOTES_ROOT / "assets" / "experiments"

_SOURCE_LOCATIONS = {
    "circular": ("ch01_single_waveguide", "circular"),
    "slab": ("ch01_single_waveguide", "slab"),
    "rectangular": ("ch01_single_waveguide", "rectangular"),
    "triangular": ("ch01_single_waveguide", "triangular"),
    "uniform_pair": ("ch02_two_waveguides", "uniform_pair"),
}


def require_within_notes(path: Path) -> Path:
    candidate = path.resolve()
    try:
        candidate.relative_to(NOTES_ROOT.resolve())
    except ValueError as error:
        raise ValueError(f"Path escapes Notes 7: {candidate}") from error
    return candidate


def experiment_source_dir(name: str) -> Path:
    try:
        chapter, directory = _SOURCE_LOCATIONS[name]
    except KeyError as error:
        raise ValueError(f"Unknown experiment directory: {name}") from error
    return require_within_notes(EXPERIMENTS_ROOT / chapter / directory)


def experiment_asset_dir(chapter: str, name: str) -> Path:
    if chapter not in {"ch01", "ch02"}:
        raise ValueError(f"Unknown asset chapter: {chapter}")
    return require_within_notes(ASSETS_ROOT / chapter / name)


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py

```text
from pathlib import Path
import unittest

from experiments.common.paths import (
    ASSETS_ROOT,
    EXPERIMENTS_ROOT,
    NOTES_ROOT,
    experiment_asset_dir,
    experiment_source_dir,
    require_within_notes,
)


class CommonPathTest(unittest.TestCase):
    def test_roots_are_inside_notes_7(self):
        self.assertEqual(EXPERIMENTS_ROOT, NOTES_ROOT / "experiments")
        self.assertEqual(ASSETS_ROOT, NOTES_ROOT / "assets" / "experiments")

    def test_known_experiment_paths(self):
        self.assertEqual(
            experiment_source_dir("slab"),
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab",
        )
        self.assertEqual(
            experiment_asset_dir("ch02", "uniform_pair"),
            ASSETS_ROOT / "ch02" / "uniform_pair",
        )

    def test_escape_is_rejected(self):
        outside = NOTES_ROOT.parent / "outside-notes-7.txt"
        with self.assertRaises(ValueError):
            require_within_notes(outside)


if __name__ == "__main__":
    unittest.main()


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/README.md

```text
# Common experiment paths

`experiments.common.paths` defines the canonical Notes 7 locations used by
experiment source and asset code:

- `NOTES_ROOT`: the Notes 7 directory.
- `EXPERIMENTS_ROOT`: `NOTES_ROOT / "experiments"`.
- `ASSETS_ROOT`: `NOTES_ROOT / "assets" / "experiments"`.
- `experiment_source_dir(name)`: returns the canonical source directory for a
  known experiment name.
- `experiment_asset_dir(chapter, name)`: returns an asset directory for
  chapter `ch01` or `ch02`.
- `require_within_notes(path)`: resolves and validates a path under
  `NOTES_ROOT`.

All returned paths are checked by `require_within_notes`; paths that escape the
Notes 7 directory are rejected with `ValueError`.


```
