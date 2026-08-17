# Task 5 review package

This package contains the complete Task 5 production and test files for a read-only review in a workspace without Git.

## `experiments/environment/verify_environment.py`

```python
"""Verify that the Notes 7 FEM environment can import and solve a smoke case."""

from collections import OrderedDict
from datetime import datetime, timezone
import importlib
import importlib.metadata
import json
from pathlib import Path
import sys


DIRECT_IMPORTS = {
    "numpy": "numpy",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
    "PIL": "Pillow",
    "shapely": "shapely",
    "gmsh": "gmsh",
    "meshio": "meshio",
    "skfem": "scikit-fem",
    "femwell": "femwell",
    "pytest": "pytest",
}


NOTES_ROOT = Path(__file__).resolve().parents[2]
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.common.paths import require_within_notes


def verify_imports():
    """Return installed versions for every direct dependency."""
    versions = {}
    for name, distribution in DIRECT_IMPORTS.items():
        try:
            importlib.import_module(name)
            versions[name] = importlib.metadata.version(distribution)
        except Exception as error:
            raise RuntimeError(f"Dependency import failed: {name}") from error
    return versions


def run_mesh_and_mode_smoke(work_dir):
    """Run a deliberately small FEMWELL mode problem for environment validation."""
    import meshio
    from shapely.geometry import box
    from skfem import Basis, ElementTriP0
    from skfem.io.meshio import from_meshio

    from femwell.maxwell.waveguide import compute_modes
    from femwell.mesh import mesh_from_OrderedDict

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    mesh_path = work_dir / "smoke_mesh.msh"

    polygons = OrderedDict(
        (
            ("core", box(-0.5, -0.25, 0.5, 0.25)),
            ("cladding", box(-2.0, -2.0, 2.0, 2.0)),
        )
    )
    resolutions = {"core": {"resolution": 0.08, "distance": 0.40}}
    generated_mesh = mesh_from_OrderedDict(
        polygons,
        resolutions,
        default_resolution_max=0.40,
    )
    meshio.write(mesh_path, generated_mesh, file_format="gmsh")
    meshio_mesh = meshio.read(mesh_path)
    triangles = meshio_mesh.cells_dict.get("triangle")
    triangle_count = 0 if triangles is None else len(triangles)
    if triangle_count < 1:
        raise RuntimeError("Smoke mesh contains no triangular cells")

    mesh = from_meshio(meshio_mesh)
    basis0 = Basis(mesh, ElementTriP0(), intorder=4)
    epsilon = basis0.zeros()
    for subdomain, index in {"core": 2.0, "cladding": 1.44}.items():
        epsilon[basis0.get_dofs(elements=subdomain)] = index**2

    modes = compute_modes(
        basis0,
        epsilon,
        wavelength=1.55,
        num_modes=1,
        n_guess=1.8,
    )
    if len(modes) < 1:
        raise RuntimeError("FEMWELL smoke solve returned no modes")
    effective_index = float(complex(modes[0].n_eff).real)
    if not 1.44 < effective_index < 2.0:
        raise RuntimeError(
            "Smoke effective index is outside the cladding/core index interval: "
            f"{effective_index}"
        )

    return {
        "status": "smoke-test",
        "research_experiment": False,
        "mesh_path": str(mesh_path),
        "triangle_count": triangle_count,
        "effective_index": effective_index,
        "inputs": {
            "core_width_um": 1.0,
            "core_height_um": 0.5,
            "core_index": 2.0,
            "cladding_width_um": 4.0,
            "cladding_height_um": 4.0,
            "cladding_index": 1.44,
            "wavelength_um": 1.55,
            "core_resolution_um": 0.08,
            "default_resolution_max_um": 0.40,
        },
    }


def write_report(report, path):
    """Write a UTF-8, indented JSON verification report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main():
    """Run the import and FEM smoke checks, returning a process status code."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    logs_dir = require_within_notes(Path(__file__).resolve().parent / "logs")
    work_dir = require_within_notes(logs_dir / f"smoke-{timestamp}")
    report_path = require_within_notes(logs_dir / f"verify-{timestamp}.json")

    try:
        dependency_versions = verify_imports()
        smoke = run_mesh_and_mode_smoke(work_dir)
        report = {"dependencies": dependency_versions, "smoke": smoke}
        write_report(report, report_path)
    except Exception as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1

    print(report_path)
    print(
        "smoke-test passed: "
        f"{smoke['triangle_count']} triangles, n_eff={smoke['effective_index']:.6f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

## `experiments/environment/test_verify_environment.py`

```python
import importlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


NOTES_ROOT = Path(__file__).resolve().parents[2]
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))


class VerifyImportsTest(unittest.TestCase):
    def setUp(self):
        self.verifier = importlib.import_module(
            "experiments.environment.verify_environment"
        )

    def test_returns_versions_for_every_direct_import(self):
        def version_for(distribution):
            return f"{distribution}-version"

        with patch.object(
            self.verifier.importlib, "import_module", return_value=object()
        ) as import_module, patch.object(
            self.verifier.importlib.metadata, "version", side_effect=version_for
        ) as version:
            result = self.verifier.verify_imports()

        self.assertEqual(
            result,
            {
                "numpy": "numpy-version",
                "scipy": "scipy-version",
                "matplotlib": "matplotlib-version",
                "PIL": "Pillow-version",
                "shapely": "shapely-version",
                "gmsh": "gmsh-version",
                "meshio": "meshio-version",
                "skfem": "scikit-fem-version",
                "femwell": "femwell-version",
                "pytest": "pytest-version",
            },
        )
        self.assertEqual(
            [call.args[0] for call in import_module.call_args_list],
            list(self.verifier.DIRECT_IMPORTS),
        )
        self.assertEqual(
            [call.args[0] for call in version.call_args_list],
            list(self.verifier.DIRECT_IMPORTS.values()),
        )

    def test_names_module_when_a_dependency_import_fails(self):
        def import_dependency(name):
            if name == "meshio":
                raise ImportError("not installed")
            return object()

        with patch.object(
            self.verifier.importlib, "import_module", side_effect=import_dependency
        ), patch.object(self.verifier.importlib.metadata, "version", return_value="1.0"):
            with self.assertRaisesRegex(
                RuntimeError, r"^Dependency import failed: meshio$"
            ) as error:
                self.verifier.verify_imports()

        self.assertIsInstance(error.exception.__cause__, ImportError)


class WriteReportTest(unittest.TestCase):
    def test_writes_valid_json_beneath_environment_logs(self):
        verifier = importlib.import_module("experiments.environment.verify_environment")
        logs_root = Path(__file__).resolve().parent / "logs"
        logs_root.mkdir(exist_ok=True)
        report = {"status": "smoke-test", "research_experiment": False}

        with tempfile.TemporaryDirectory(dir=logs_root) as temporary_directory:
            path = Path(temporary_directory) / "nested" / "report.json"
            verifier.write_report(report, path)

            self.assertEqual(
                __import__("json").loads(path.read_text(encoding="utf-8")), report
            )


if __name__ == "__main__":
    unittest.main()
```
