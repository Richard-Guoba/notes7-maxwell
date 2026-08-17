import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).with_name("generate_1a_figures.py")
sys.path.insert(0, str(SCRIPT.parent))

from generate_1a_figures import default_output_directory


class Generate1AFiguresTest(unittest.TestCase):
    def test_default_output_stays_inside_this_notes_directory(self):
        """Catches an incorrect parent index that exports into notes/assets."""
        note_directory = Path(__file__).resolve().parents[3]
        self.assertEqual(
            default_output_directory(),
            note_directory / "assets" / "experiments" / "ch01" / "circular",
        )

    def test_cli_solves_normalizes_projects_and_writes_all_figures(self):
        """Catches a broken eigensolve, normalization, overlap, or artifact export."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_directory = Path(temporary_directory)
            completed = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--output-dir",
                    str(output_directory),
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)

            result_path = output_directory / "1a_results.json"
            self.assertTrue(result_path.is_file())
            results = json.loads(result_path.read_text(encoding="utf-8"))

            self.assertAlmostEqual(results["mode"]["V"], 2.19006455, places=7)
            self.assertAlmostEqual(
                results["mode"]["n_eff"], 1.44685, delta=2.0e-5
            )
            self.assertLess(abs(results["mode"]["root_residual"]), 1.0e-9)
            self.assertLess(abs(results["mode"]["normalization"] - 1.0), 2.0e-5)

            guided_probability = results["photon"]["guided_probability"]
            coefficient_probability = (
                results["photon"]["coefficient_real"] ** 2
                + results["photon"]["coefficient_imag"] ** 2
            )
            remainder = results["photon"]["radiation_or_unrepresented_probability"]
            self.assertGreater(guided_probability, 0.90)
            self.assertLessEqual(guided_probability, 1.0)
            self.assertAlmostEqual(
                guided_probability, coefficient_probability, delta=1.0e-12
            )
            self.assertAlmostEqual(guided_probability + remainder, 1.0, places=10)
            self.assertLess(
                abs(results["photon"]["source_normalization"] - 1.0), 2.0e-5
            )
            self.assertIn("group_index", results["photon"])
            self.assertGreater(results["photon"]["group_index"], 1.44)
            self.assertLess(results["photon"]["group_index"], 1.47)
            self.assertIn("axial_amplitude_length_um", results["photon"])
            self.assertGreater(
                results["photon"]["axial_amplitude_length_um"], 100.0
            )
            self.assertLess(
                results["photon"]["axial_amplitude_length_um"], 300.0
            )

            expected_sweeps = {
                "Core radius a",
                "Core index",
                "Cladding index",
                "Vacuum wavelength",
            }
            sweeps = results["sweeps"]
            self.assertTrue(expected_sweeps.issubset(sweeps))
            for sweep_name in expected_sweeps:
                sweep = sweeps[sweep_name]
                parameter_values = sweep["x"]
                effective_indices = sweep["n_eff"]
                overlap_probabilities = sweep["overlap_probability"]
                self.assertGreater(len(parameter_values), 0, sweep_name)
                self.assertEqual(
                    len(parameter_values), len(effective_indices), sweep_name
                )
                self.assertEqual(
                    len(parameter_values), len(overlap_probabilities), sweep_name
                )
                for values in (
                    parameter_values,
                    effective_indices,
                    overlap_probabilities,
                ):
                    self.assertTrue(
                        all(math.isfinite(value) for value in values), sweep_name
                    )

            expected_figures = [
                "1a_geometry.png",
                "1a_allowed_mode.png",
                "1a_mode_parameter_sweeps.png",
                "1a_photon_projection.png",
                "1a_overlap_parameter_sweeps.png",
                "1a_spatial_amplitude.png",
            ]
            for filename in expected_figures:
                figure_path = output_directory / filename
                self.assertTrue(figure_path.is_file(), filename)
                self.assertGreater(figure_path.stat().st_size, 10_000, filename)
                with Image.open(figure_path) as image:
                    self.assertGreaterEqual(image.width, 1200, filename)
                    self.assertGreaterEqual(image.height, 700, filename)

            with Image.open(output_directory / "1a_allowed_mode.png") as image:
                description = image.info.get("Description", "")
                self.assertIn("psi_0", description)
                self.assertNotIn("e_0", description)

            with Image.open(output_directory / "1a_spatial_amplitude.png") as image:
                description = image.info.get("Description", "")
                self.assertIn("guided-photon amplitude", description)
                self.assertIn("x-z", description)


if __name__ == "__main__":
    unittest.main()
