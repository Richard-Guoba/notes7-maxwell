from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from shapely.geometry import Polygon, box

from experiments.common.fem_geometry import (
    build_waveguide_mesh,
    rectangle_core,
    triangle_core,
    uniform_pair_cores,
)
from experiments.common.paths import NOTES_ROOT


class CoreGeometryTest(unittest.TestCase):
    def test_rectangle_has_exact_requested_area(self):
        core = rectangle_core(0.66, 0.30)

        self.assertAlmostEqual(core.area, 0.198, places=15)

    def test_triangle_has_exact_requested_area(self):
        core = triangle_core(((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)))

        self.assertAlmostEqual(core.area, 0.200, places=15)

    def test_rounded_shapes_are_valid_and_have_positive_realized_area(self):
        rectangle = rectangle_core(0.66, 0.30, corner_radius_um=0.02)
        triangle = triangle_core(
            ((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)),
            corner_radius_um=0.05,
        )

        for shape in (rectangle, triangle):
            self.assertTrue(shape.is_valid)
            self.assertGreater(shape.area, 0.0)
        self.assertLess(rectangle.area, 0.198)
        self.assertLess(triangle.area, 0.200)

    def test_uniform_pair_has_requested_edge_gap_without_overlap(self):
        first, second = uniform_pair_cores(0.66, 0.30, 0.30)

        self.assertAlmostEqual(first.distance(second), 0.30, places=15)
        self.assertTrue(first.intersection(second).is_empty)

    def test_triangle_rejects_self_intersecting_vertices(self):
        with self.assertRaises(ValueError):
            triangle_core(((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0)))


class MeshBuildTest(unittest.TestCase):
    def _temporary_notes_directory(self):
        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task2-mesh-")

    def _assert_mesh_for(self, cores):
        domain = box(-2.0, -2.0, 2.0, 2.0)
        indices = {**{name: 2.0 for name in cores}, "cladding": 1.44}
        resolutions = {name: 0.25 for name in cores}
        with self._temporary_notes_directory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            mesh_path = Path(temporary_directory) / "mesh.msh"
            built = build_waveguide_mesh(
                cores=cores,
                domain=domain,
                indices=indices,
                resolutions_um=resolutions,
                default_resolution_um=0.50,
                output_path=mesh_path,
                order=1,
            )

            self.assertTrue(mesh_path.is_file())
            self.assertGreater(built.triangle_count, 0)
            self.assertEqual(built.bounds_um, (-2.0, -2.0, 2.0, 2.0))
            self.assertEqual(set(built.material_cells), set(indices))
            self.assertTrue(all(count > 0 for count in built.material_cells.values()))
            self.assertEqual(built.mesh_path, mesh_path.resolve())
        self.assertFalse(temporary_root.exists())

    def test_coarse_mesh_has_cells_for_rectangle_and_cladding(self):
        self._assert_mesh_for({"core": rectangle_core(0.66, 0.30)})

    def test_coarse_mesh_has_cells_for_triangle_and_cladding(self):
        self._assert_mesh_for(
            {"core": triangle_core(((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)))}
        )

    def test_coarse_mesh_has_cells_for_each_pair_core_and_cladding(self):
        first, second = uniform_pair_cores(0.66, 0.30, 0.30)
        self._assert_mesh_for({"core_a": first, "core_b": second})

    def test_mesh_rejects_core_outside_domain(self):
        with self._temporary_notes_directory() as temporary_directory:
            with self.assertRaises(ValueError):
                build_waveguide_mesh(
                    cores={"core": rectangle_core(1.0, 1.0, center=(2.0, 0.0))},
                    domain=box(-1.0, -1.0, 1.0, 1.0),
                    indices={"core": 2.0, "cladding": 1.44},
                    resolutions_um={"core": 0.25},
                    default_resolution_um=0.5,
                    output_path=Path(temporary_directory) / "mesh.msh",
                    order=1,
                )

    def test_mesh_rejects_overlapping_cores(self):
        with self._temporary_notes_directory() as temporary_directory:
            with self.assertRaises(ValueError):
                build_waveguide_mesh(
                    cores={
                        "core_a": rectangle_core(1.0, 1.0),
                        "core_b": rectangle_core(1.0, 1.0, center=(0.25, 0.0)),
                    },
                    domain=box(-2.0, -2.0, 2.0, 2.0),
                    indices={"core_a": 2.0, "core_b": 2.0, "cladding": 1.44},
                    resolutions_um={"core_a": 0.25, "core_b": 0.25},
                    default_resolution_um=0.5,
                    output_path=Path(temporary_directory) / "mesh.msh",
                    order=1,
                )

    def test_mesh_rejects_nonpositive_resolution_and_path_escape(self):
        with self._temporary_notes_directory() as temporary_directory:
            shared = dict(
                cores={"core": rectangle_core(0.66, 0.30)},
                domain=box(-2.0, -2.0, 2.0, 2.0),
                indices={"core": 2.0, "cladding": 1.44},
                resolutions_um={"core": 0.25},
                default_resolution_um=0.5,
                order=1,
            )
            with self.assertRaises(ValueError):
                invalid_resolutions = {"core": 0.0}
                build_waveguide_mesh(
                    cores=shared["cores"],
                    domain=shared["domain"],
                    indices=shared["indices"],
                    resolutions_um=invalid_resolutions,
                    default_resolution_um=shared["default_resolution_um"],
                    output_path=Path(temporary_directory) / "mesh.msh",
                    order=shared["order"],
                )
            with self.assertRaises(ValueError):
                build_waveguide_mesh(
                    **shared,
                    output_path=NOTES_ROOT.parent / "escaped.msh",
                )

    def test_mesh_rejects_output_reparse_point(self):
        with self._temporary_notes_directory() as temporary_directory:
            parent = Path(temporary_directory)
            link = parent / "reparse"
            try:
                os.symlink(parent, link, target_is_directory=True)
            except OSError as error:
                destination = parent / "reparse-target"
                destination.mkdir()
                junction = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link), str(destination)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if junction.returncode:
                    self.skipTest(
                        "creating a real directory reparse point is unavailable: "
                        f"{error}; {junction.stderr}"
                    )
            try:
                with self.assertRaises(ValueError):
                    build_waveguide_mesh(
                        cores={"core": rectangle_core(0.66, 0.30)},
                        domain=box(-2.0, -2.0, 2.0, 2.0),
                        indices={"core": 2.0, "cladding": 1.44},
                        resolutions_um={"core": 0.25},
                        default_resolution_um=0.5,
                        output_path=link / "mesh.msh",
                        order=1,
                    )
            finally:
                link.rmdir()


if __name__ == "__main__":
    unittest.main()

