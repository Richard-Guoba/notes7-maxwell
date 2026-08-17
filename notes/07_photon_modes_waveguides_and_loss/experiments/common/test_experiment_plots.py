from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from shapely.geometry import box

from experiments.common.experiment_plots import (
    plot_convergence,
    plot_geometry,
    plot_mode_components,
    plot_projection,
    plot_sweep,
)
from experiments.common.paths import NOTES_ROOT


class ExperimentPlotTest(unittest.TestCase):
    def _temporary_notes_directory(self):
        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-plots-")

    def _assert_png(self, output_path: Path, caption: str):
        with Image.open(output_path) as image:
            image.load()
            self.assertGreater(image.width, 0)
            self.assertGreater(image.height, 0)
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.info.get("Description"), caption)

    def test_all_plotters_write_real_pngs_with_supplied_description(self):
        caption = "Task 5 signed-field Δφ metadata"
        axis = np.linspace(-1.0, 1.0, 9)
        xx, yy = np.meshgrid(axis, axis)
        mode = {
            "Ex": np.exp(-(xx**2 + yy**2)) * np.exp(1j * xx),
            "Ey": yy * np.exp(-(xx**2 + yy**2)),
            "Hz": xx - 1j * yy,
        }

        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            plotters = {
                "geometry.png": lambda path: plot_geometry(
                    {"core": box(-0.33, -0.15, 0.33, 0.15)},
                    box(-1.0, -1.0, 1.0, 1.0),
                    {"core": "SiN", "cladding": "SiO₂"},
                    path,
                    caption,
                ),
                "mode.png": lambda path: plot_mode_components(
                    {"x": axis, "y": axis},
                    mode,
                    {"core": box(-0.33, -0.15, 0.33, 0.15)},
                    path,
                    caption,
                ),
                "projection.png": lambda path: plot_projection(
                    ("TE₀", "TE₁"),
                    np.array((0.8 + 0.1j, -0.2j)),
                    {"guided": 0.69, "radiation_residual": 0.30, "closure_error": 0.01},
                    path,
                    caption,
                ),
                "sweep.png": lambda path: plot_sweep(
                    np.array((1.50, 1.55, 1.60)),
                    {"Re(n_eff)": np.array((1.72, 1.70, 1.68)), "overlap": (0.9, 0.8, 0.7)},
                    "wavelength (µm)",
                    "metric",
                    path,
                    caption,
                ),
                "convergence.png": lambda path: plot_convergence(
                    ("coarse", "medium", "fine"),
                    {"power error": (1e-4, 1e-6, 1e-7), "residual": (1e-5, 1e-8, 1e-9)},
                    {"power error": 1e-6, "residual": 1e-8},
                    path,
                    caption,
                ),
            }
            for name, render in plotters.items():
                with self.subTest(name=name):
                    output_path = root / name
                    render(output_path)
                    self._assert_png(output_path, caption)

    def test_plot_rejects_path_escape_and_nonfinite_data(self):
        with self.assertRaises(ValueError):
            plot_sweep(
                (0.0, 1.0),
                {"metric": (0.0, 1.0)},
                "x",
                "y",
                NOTES_ROOT.parent / "escaped.png",
                "escape",
            )

        with self._temporary_notes_directory() as temporary_directory:
            with self.assertRaises(ValueError):
                plot_sweep(
                    (0.0, 1.0),
                    {"metric": (0.0, float("nan"))},
                    "x",
                    "y",
                    Path(temporary_directory) / "invalid.png",
                    "invalid",
                )

    def test_probability_and_error_plots_reject_nonreal_metrics(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            with self.assertRaises(ValueError):
                plot_projection(
                    ("mode",),
                    (1.0 + 0.0j,),
                    {"guided_probability": 1.0 + 0.25j},
                    root / "complex-ledger.png",
                    "invalid complex ledger",
                )
            with self.assertRaises(ValueError):
                plot_convergence(
                    ("coarse", "fine"),
                    {"residual": (1e-6 + 1e-7j, 1e-8 + 0.0j)},
                    {"residual": 1e-8},
                    root / "complex-convergence.png",
                    "invalid complex convergence",
                )


if __name__ == "__main__":
    unittest.main()
