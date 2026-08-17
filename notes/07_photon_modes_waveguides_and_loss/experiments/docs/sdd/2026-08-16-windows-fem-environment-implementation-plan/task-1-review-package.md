# Task 1 review package

Base: no Git repository; files were absent before Task 1.
Head: current working tree after Task 1.

## File: notes/07_photon_modes_waveguides_and_loss/experiments/test_environment_structure.py

```text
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

## File: notes/07_photon_modes_waveguides_and_loss/experiments/README.md

```text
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
3. **Environment/common tooling** — `environment/` contains the Windows
   dependency declaration and future setup/verification documentation shared
   by experiments.
4. **Generated assets** — `../assets/experiments/` is the output boundary for
   generated data and figures. Its per-experiment README files reserve output
   locations without claiming that planned results exist.

Experiment 1B through 2A remain planned; this bootstrap contract does not
install dependencies or implement a solver.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/environment/README.md

```text
# Notes 7 Windows FEM environment

This directory declares the future Windows environment for Notes 7 finite
element experiments. The direct dependencies are listed in
`requirements-win.txt`; no installation is performed by the bootstrap
contract.

When environment setup is authorized, run from the Notes 7 `experiments`
directory:

```powershell
& '.\setup_environment.ps1'
& '.\.venv\Scripts\python.exe' '.\verify_environment.py'
```

The `.venv`, lock file, and logs are local to Notes 7. WSL is not invoked.
Generated data and figures belong under `../assets/experiments/`, while
experiment source/configuration remains under the `ch01_*` and `ch02_*`
directories. Experiments 1B--2A remain planned during environment
preparation.


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/environment/requirements-win.txt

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

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/.gitkeep

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/rectangular/.gitkeep

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/triangular/.gitkeep

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/.gitkeep

```text

```

## File: notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/slab/README.md

```text
# Generated outputs for Experiment 1B

This directory is reserved for generated data and figures. It contains no
implemented Experiment 1B result during environment preparation.


```

## File: notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/rectangular/README.md

```text
# Generated outputs for Experiment 1C

This directory is reserved for generated data and figures. It contains no
implemented Experiment 1C result during environment preparation.


```

## File: notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch01/triangular/README.md

```text
# Generated outputs for Experiment 1D

This directory is reserved for generated data and figures. It contains no
implemented Experiment 1D result during environment preparation.


```

## File: notes/07_photon_modes_waveguides_and_loss/assets/experiments/ch02/uniform_pair/README.md

```text
# Generated outputs for Experiment 2A

This directory is reserved for generated data and figures. It contains no
implemented Experiment 2A result during environment preparation.


```
