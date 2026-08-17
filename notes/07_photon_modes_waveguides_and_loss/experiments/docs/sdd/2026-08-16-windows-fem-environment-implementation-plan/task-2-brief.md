### Task 2: Add canonical path and containment interfaces

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/__init__.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/__init__.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/paths.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/README.md`

**Interfaces:**
- Consumes: the fixed Notes 7 directory layout.
- Produces: `NOTES_ROOT`, `EXPERIMENTS_ROOT`, `ASSETS_ROOT`, `experiment_source_dir(name)`, `experiment_asset_dir(chapter, name)`, and `require_within_notes(path)`.

- [ ] **Step 1: Write failing path tests**

```python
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

- [ ] **Step 2: Run the test and verify the import fails**

Run from `notes/07_photon_modes_waveguides_and_loss`:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'experiments\common\test_common_structure.py' -v
```

Expected: FAIL because `experiments.common.paths` does not exist.

- [ ] **Step 3: Implement `paths.py`**

```python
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

Create empty `experiments/__init__.py` and `common/__init__.py` files. Document
these public names and the no-path-escape rule in `common/README.md`.

- [ ] **Step 4: Run the common path tests**

Run the Step 2 command.

Expected: 3 tests pass.

---

