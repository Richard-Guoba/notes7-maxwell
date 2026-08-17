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
