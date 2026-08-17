### Task 1: Establish the bootstrap-safe directory contract

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/requirements-win.txt`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/slab/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/README.md`
- Create: `notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/README.md`

**Interfaces:**
- Consumes: the existing Notes 7 root and Experiment 1A directories.
- Produces: a bootstrap test runnable before third-party dependencies exist, plus documented source/output boundaries.

- [ ] **Step 1: Write the failing structural test**

```python
from pathlib import Path
import unittest


NOTES_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"


class EnvironmentStructureTest(unittest.TestCase):
    def test_authoritative_notes_remain_at_root(self):
        self.assertTrue((NOTES_ROOT / "notes.md").is_file())
        self.assertTrue((NOTES_ROOT / "notes_experiment.md").is_file())

    def test_environment_declarations_exist(self):
        for relative in (
            "README.md",
            "environment/README.md",
            "environment/requirements-win.txt",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_file(), relative)

    def test_direct_dependencies_are_declared(self):
        text = (EXPERIMENTS_ROOT / "environment/requirements-win.txt").read_text(
            encoding="utf-8"
        ).lower()
        for name in (
            "numpy", "scipy", "matplotlib", "pillow", "shapely",
            "gmsh", "meshio", "scikit-fem", "femwell", "pytest",
        ):
            self.assertIn(name, text)

    def test_planned_source_and_asset_directories_exist(self):
        for relative in (
            "ch01_single_waveguide/slab",
            "ch01_single_waveguide/rectangular",
            "ch01_single_waveguide/triangular",
            "ch02_two_waveguides/uniform_pair",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_dir(), relative)
        for relative in (
            "ch01/slab/README.md",
            "ch01/rectangular/README.md",
            "ch01/triangular/README.md",
            "ch02/uniform_pair/README.md",
        ):
            self.assertTrue(
                (NOTES_ROOT / "assets" / "experiments" / relative).is_file(),
                relative,
            )


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the bootstrap test and verify it fails**

Run:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\test_environment_structure.py' -v
```

Expected: failures for the missing environment declarations and planned experiment directories; the two root-note assertions pass.

- [ ] **Step 3: Create the directories and direct-dependency declaration**

Create `requirements-win.txt` with exactly:

```text
numpy
scipy
matplotlib
pillow
shapely
gmsh
meshio
scikit-fem
femwell
pytest
```

Create each asset README with its own experiment name and this explicit status statement:

```markdown
# Generated outputs for Experiment 1B

This directory is reserved for generated data and figures. It contains no
implemented Experiment 1B result during environment preparation.
```

Use `1C`, `1D`, and `2A` respectively in the other three files. Create the source directories named in the test without adding solver files.

- [ ] **Step 4: Document the environment boundary**

In `experiments/README.md`, document the four layers: root notes, experiment code/configuration, environment/common tooling, and generated assets. In `environment/README.md`, document the future commands:

```powershell
& '.\setup_environment.ps1'
& '.\.venv\Scripts\python.exe' '.\verify_environment.py'
```

State that `.venv`, the lock file, and logs are local to Notes 7; WSL is not invoked; and 1B--2A remain planned.

- [ ] **Step 5: Run the bootstrap test and verify it passes**

Run the Step 2 command.

Expected: 4 tests pass with no failures or errors.

---

