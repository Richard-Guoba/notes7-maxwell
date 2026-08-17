from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import numpy as np
from shapely.geometry import Polygon, box
from skfem import MeshTri

from experiments.common.fem_geometry import (
    _mesh_bounds_um,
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
            self.assertEqual(
                built.bounds_um,
                (
                    float(np.min(built.mesh.p[0])),
                    float(np.min(built.mesh.p[1])),
                    float(np.max(built.mesh.p[0])),
                    float(np.max(built.mesh.p[1])),
                ),
            )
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

    def test_gmsh22_round_trips_rounded_triangles_with_named_materials(self):
        # Break caught: Gmsh 4.1 entity rereading fails for the many boundary
        # entities of the shared inward-rounded triangle, dropping the real
        # FEM workflow before named material cells can be reconstructed.
        domain = box(-1.6, -1.6, 1.6, 1.6)
        for radius in (0.02, 0.05):
            with self.subTest(radius=radius), self._temporary_notes_directory() as directory:
                mesh_path = Path(directory) / "rounded.msh"
                try:
                    with self.assertNoLogs("skfem.io.meshio", level="WARNING"):
                        built = build_waveguide_mesh(
                            cores={
                                "core": triangle_core(
                                    ((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)),
                                    corner_radius_um=radius,
                                )
                            },
                            domain=domain,
                            indices={"core": 2.0, "cladding": 1.44},
                            resolutions_um={"core": 0.05},
                            default_resolution_um=0.40,
                            output_path=mesh_path,
                            order=1,
                            gmsh_file_format="gmsh22",
                        )
                except TypeError as error:
                    self.fail(f"rounded-mesh compatibility option is absent: {error}")
                self.assertEqual(set(built.material_cells), {"core", "cladding"})
                self.assertTrue(all(count > 0 for count in built.material_cells.values()))
                self.assertGreater(built.triangle_count, 0)
                self.assertGreater(len(built.mesh.boundaries["core___cladding"]), 0)
                self.assertIn(b"$MeshFormat\n2.2", mesh_path.read_bytes()[:64])

    def test_bulk_and_interface_controls_have_distinct_observed_mesh_statistics(self):
        # Break caught: applying the interface target to the full core makes
        # the declared bulk control inert and leaves no realized evidence of
        # which region each requested size actually changed.
        core = triangle_core(((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)))
        builds = []
        with self._temporary_notes_directory() as directory:
            root = Path(directory)
            for name, bulk_size in (("fine-bulk", 0.08), ("coarse-bulk", 0.16)):
                builds.append(
                    build_waveguide_mesh(
                        cores={"core": core},
                        domain=box(-1.6, -1.6, 1.6, 1.6),
                        indices={"core": 2.0, "cladding": 1.44},
                        resolutions_um={"core": bulk_size},
                        interface_resolutions_um={"core": 0.025},
                        default_resolution_um=0.40,
                        output_path=root / f"{name}.msh",
                        order=1,
                        gmsh_file_format="gmsh22",
                    )
                )

        fine, coarse = builds
        for built, bulk_size in zip(builds, (0.08, 0.16), strict=True):
            statistics = built.mesh_size_statistics
            self.assertEqual(
                set(statistics),
                {"core_bulk", "core_interface", "cladding"},
            )
            self.assertEqual(statistics["core_bulk"]["requested_um"], bulk_size)
            self.assertEqual(statistics["core_interface"]["requested_um"], 0.025)
            self.assertEqual(statistics["cladding"]["requested_um"], 0.40)
            self.assertGreater(statistics["core_bulk"]["sample_count"], 0)
            self.assertGreater(statistics["core_interface"]["sample_count"], 0)
            self.assertGreater(statistics["cladding"]["sample_count"], 0)
            self.assertLessEqual(statistics["core_interface"]["maximum_um"], 0.0275)
            self.assertGreater(built.material_cells["core"], 0)
            self.assertGreater(built.material_cells["cladding"], 0)

        self.assertGreater(
            coarse.mesh_size_statistics["core_bulk"]["median_um"],
            1.20 * fine.mesh_size_statistics["core_bulk"]["median_um"],
        )
        self.assertAlmostEqual(
            coarse.mesh_size_statistics["core_interface"]["median_um"],
            fine.mesh_size_statistics["core_interface"]["median_um"],
            delta=0.003,
        )
        self.assertNotEqual(coarse.triangle_count, fine.triangle_count)

    def test_default_mesh_writer_contract_remains_gmsh_4_1(self):
        # Break caught: changing all existing callers to the compatibility
        # format instead of keeping the new behavior explicit and opt-in.
        with self._temporary_notes_directory() as directory:
            mesh_path = Path(directory) / "default.msh"
            build_waveguide_mesh(
                cores={
                    "core": triangle_core(
                        ((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25))
                    )
                },
                domain=box(-1.6, -1.6, 1.6, 1.6),
                indices={"core": 2.0, "cladding": 1.44},
                resolutions_um={"core": 0.25},
                default_resolution_um=0.40,
                output_path=mesh_path,
                order=1,
            )
            self.assertIn(b"$MeshFormat\n4.1", mesh_path.read_bytes()[:64])

    def test_mesh_writer_rejects_unknown_gmsh_format_before_meshing(self):
        # Break caught: forwarding an arbitrary or misspelled format to
        # meshio after FEMWELL has already done expensive meshing work.
        with self._temporary_notes_directory() as directory, mock.patch(
            "femwell.mesh.mesh_from_OrderedDict",
            side_effect=AssertionError("meshing was reached"),
        ):
            try:
                with self.assertRaisesRegex(ValueError, "gmsh_file_format"):
                    build_waveguide_mesh(
                        cores={"core": rectangle_core(0.66, 0.30)},
                        domain=box(-1.6, -1.6, 1.6, 1.6),
                        indices={"core": 2.0, "cladding": 1.44},
                        resolutions_um={"core": 0.25},
                        default_resolution_um=0.40,
                        output_path=Path(directory) / "invalid.msh",
                        order=1,
                        gmsh_file_format="vtk",
                    )
            except TypeError as error:
                self.fail(f"validated gmsh_file_format option is absent: {error}")

    def test_coarse_mesh_has_cells_for_each_pair_core_and_cladding(self):
        first, second = uniform_pair_cores(0.66, 0.30, 0.30)
        self._assert_mesh_for({"core_a": first, "core_b": second})

    def test_mesh_bounds_helper_uses_mesh_coordinates_not_requested_domain(self):
        mesh = MeshTri(
            np.array(((-1.5, 2.25, 0.5), (4.0, -3.0, 1.0))),
            np.array(((0,), (1,), (2,))),
        )

        self.assertEqual(_mesh_bounds_um(mesh), (-1.5, -3.0, 2.25, 4.0))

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

    def test_mesh_rejects_generic_windows_reparse_attribute(self):
        with self._temporary_notes_directory() as temporary_directory:
            marker = Path(temporary_directory) / "attribute-only-reparse"
            marker.mkdir()
            self.assertFalse(marker.is_symlink())
            self.assertFalse(getattr(marker, "is_junction", lambda: False)())
            original_stat = Path.stat

            def stat_with_reparse_attribute(path, *, follow_symlinks=True):
                result = original_stat(path, follow_symlinks=follow_symlinks)
                if path == marker:
                    return type(
                        "AttributeOnlyReparseStat",
                        (),
                        {
                            "st_mode": result.st_mode,
                            "st_file_attributes": 0x400,
                        },
                    )()
                return result

            with mock.patch.object(Path, "stat", new=stat_with_reparse_attribute):
                with self.assertRaises(ValueError):
                    build_waveguide_mesh(
                        cores={"core": rectangle_core(0.66, 0.30)},
                        domain=box(-2.0, -2.0, 2.0, 2.0),
                        indices={"core": 2.0, "cladding": 1.44},
                        resolutions_um={"core": 0.25},
                        default_resolution_um=0.5,
                        output_path=marker / "mesh.msh",
                        order=1,
                    )


if __name__ == "__main__":
    unittest.main()
