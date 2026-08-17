# Task 2 Review Package

Base: all four task files absent
Head: current working tree after Task 2

## Added-file diffs

```diff
diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_geometry.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_geometry.py
+"""Validated two-dimensional waveguide shapes and named-material FEM meshes."""
+
+from __future__ import annotations
+
+from collections import OrderedDict
+from dataclasses import dataclass
+from pathlib import Path
+from typing import Mapping, Sequence
+
+import numpy as np
+import skfem
+from shapely import affinity
+from shapely.geometry import Polygon, box
+
+from experiments.common.paths import NOTES_ROOT, require_within_notes
+
+
+@dataclass(frozen=True)
+class MeshBuild:
+    mesh_path: Path
+    mesh: skfem.MeshTri
+    epsilon_basis: skfem.Basis
+    epsilon_r: np.ndarray
+    triangle_count: int
+    material_cells: dict[str, int]
+    bounds_um: tuple[float, float, float, float]
+
+
+def _positive(value: float, label: str) -> float:
+    value = float(value)
+    if not np.isfinite(value) or value <= 0:
+        raise ValueError(f"{label} must be finite and positive")
+    return value
+
+
+def _rounded_inward(polygon: Polygon, corner_radius_um: float) -> Polygon:
+    radius = float(corner_radius_um)
+    if not np.isfinite(radius) or radius < 0:
+        raise ValueError("corner_radius_um must be finite and nonnegative")
+    if radius == 0:
+        return polygon
+    inset = polygon.buffer(-radius, join_style="mitre")
+    if inset.is_empty:
+        raise ValueError("corner_radius_um is too large for this polygon")
+    rounded = inset.buffer(radius, join_style="round")
+    if rounded.is_empty or not rounded.is_valid or rounded.area <= 0:
+        raise ValueError("corner_radius_um produces an invalid polygon")
+    return rounded
+
+
+def rectangle_core(
+    width_um: float,
+    height_um: float,
+    *,
+    center: tuple[float, float] = (0.0, 0.0),
+    corner_radius_um: float = 0.0,
+) -> Polygon:
+    """Return a centered rectangular core, optionally with inward rounded corners."""
+    width = _positive(width_um, "width_um")
+    height = _positive(height_um, "height_um")
+    if len(center) != 2 or not all(np.isfinite(component) for component in center):
+        raise ValueError("center must contain two finite coordinates")
+    x, y = (float(component) for component in center)
+    sharp = box(x - width / 2, y - height / 2, x + width / 2, y + height / 2)
+    return _rounded_inward(sharp, corner_radius_um)
+
+
+def triangle_core(
+    vertices_um: Sequence[Sequence[float]],
+    *,
+    orientation_deg: float = 0.0,
+    corner_radius_um: float = 0.0,
+) -> Polygon:
+    """Return a valid triangle, rotating about its centroid after optional rounding."""
+    vertices = tuple(tuple(float(value) for value in point) for point in vertices_um)
+    if len(vertices) != 3 or any(len(point) != 2 for point in vertices):
+        raise ValueError("vertices_um must contain exactly three two-dimensional vertices")
+    if not all(np.isfinite(value) for point in vertices for value in point):
+        raise ValueError("vertices_um must be finite")
+    sharp = Polygon(vertices)
+    if not sharp.is_valid or sharp.area <= 0:
+        raise ValueError("vertices_um must define a simple positive-area triangle")
+    orientation = float(orientation_deg)
+    if not np.isfinite(orientation):
+        raise ValueError("orientation_deg must be finite")
+    rounded = _rounded_inward(sharp, corner_radius_um)
+    return affinity.rotate(rounded, orientation, origin="centroid")
+
+
+def uniform_pair_cores(
+    width_um: float,
+    height_um: float,
+    edge_gap_um: float,
+    width_mismatch_um: float = 0.0,
+    height_mismatch_um: float = 0.0,
+) -> tuple[Polygon, Polygon]:
+    """Return horizontally separated cores with the requested nearest-edge gap."""
+    width = _positive(width_um, "width_um")
+    height = _positive(height_um, "height_um")
+    gap = _positive(edge_gap_um, "edge_gap_um")
+    second_width = _positive(width + float(width_mismatch_um), "width_um + width_mismatch_um")
+    second_height = _positive(height + float(height_mismatch_um), "height_um + height_mismatch_um")
+    first = rectangle_core(width, height, center=(-(gap + width) / 2, 0.0))
+    second = rectangle_core(second_width, second_height, center=((gap + second_width) / 2, 0.0))
+    return first, second
+
+
+def _output_path_within_notes(output_path: Path) -> Path:
+    raw_path = Path(output_path)
+    if not raw_path.is_absolute():
+        raw_path = Path.cwd() / raw_path
+    raw_path = raw_path.absolute()
+    notes_root = NOTES_ROOT.resolve()
+    current = raw_path
+    while True:
+        is_junction = getattr(current, "is_junction", lambda: False)()
+        if current.is_symlink() or is_junction:
+            raise ValueError(f"Output path contains a reparse point: {current}")
+        if current == notes_root:
+            break
+        parent = current.parent
+        if parent == current:
+            break
+        current = parent
+    resolved = require_within_notes(raw_path)
+    if not resolved.parent.is_dir():
+        raise ValueError(f"Output directory does not exist: {resolved.parent}")
+    return resolved
+
+
+def build_waveguide_mesh(
+    *,
+    cores: Mapping[str, Polygon],
+    domain: Polygon,
+    indices: Mapping[str, float],
+    resolutions_um: Mapping[str, float],
+    default_resolution_um: float,
+    output_path: Path,
+    order: int,
+) -> MeshBuild:
+    """Mesh non-overlapping cores inside a domain and attach P0 relative permittivity."""
+    from femwell.mesh import mesh_from_OrderedDict
+    import meshio
+    from skfem import Basis, ElementTriP0
+    from skfem.io.meshio import from_meshio
+
+    if not cores:
+        raise ValueError("at least one core is required")
+    if not isinstance(domain, Polygon) or not domain.is_valid or domain.area <= 0:
+        raise ValueError("domain must be a valid positive-area Polygon")
+    if order < 1:
+        raise ValueError("order must be at least one")
+    default_resolution = _positive(default_resolution_um, "default_resolution_um")
+    core_names = tuple(cores)
+    required_names = set(core_names) | {"cladding"}
+    if set(indices) != required_names:
+        raise ValueError("indices must name each core and cladding exactly once")
+    if set(resolutions_um) != set(core_names):
+        raise ValueError("resolutions_um must name each core exactly once")
+    for name, core in cores.items():
+        if not isinstance(core, Polygon) or not core.is_valid or core.area <= 0:
+            raise ValueError(f"core {name!r} must be a valid positive-area Polygon")
+        if not domain.contains(core):
+            raise ValueError(f"core {name!r} must lie strictly inside domain")
+    for first_index, first_name in enumerate(core_names):
+        for second_name in core_names[first_index + 1 :]:
+            if cores[first_name].intersection(cores[second_name]).area > 0:
+                raise ValueError(f"cores {first_name!r} and {second_name!r} overlap")
+    numeric_indices = {name: _positive(index, f"index for {name}") for name, index in indices.items()}
+    resolutions = {
+        name: {"resolution": _positive(value, f"resolution for {name}"), "distance": default_resolution}
+        for name, value in resolutions_um.items()
+    }
+    mesh_path = _output_path_within_notes(output_path)
+    polygons = OrderedDict((name, cores[name]) for name in core_names)
+    polygons["cladding"] = domain
+    generated_mesh = mesh_from_OrderedDict(
+        polygons,
+        resolutions,
+        default_resolution_max=default_resolution,
+    )
+    meshio.write(mesh_path, generated_mesh, file_format="gmsh")
+    mesh = from_meshio(meshio.read(mesh_path))
+    basis = Basis(mesh, ElementTriP0(), intorder=2 * order)
+    epsilon_r = basis.zeros()
+    material_cells = {}
+    for name, refractive_index in numeric_indices.items():
+        cells = mesh.subdomains.get(name)
+        if cells is None or len(cells) == 0:
+            raise RuntimeError(f"mesh has no cells for material {name!r}")
+        material_cells[name] = len(cells)
+        epsilon_r[cells] = refractive_index**2
+    return MeshBuild(
+        mesh_path=mesh_path,
+        mesh=mesh,
+        epsilon_basis=basis,
+        epsilon_r=epsilon_r,
+        triangle_count=mesh.t.shape[1],
+        material_cells=material_cells,
+        bounds_um=tuple(float(value) for value in domain.bounds),
+    )
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/photon_sources.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/photon_sources.py
+"""Analytic, finite-window-normalized Gaussian photon source primitives."""
+
+from __future__ import annotations
+
+from dataclasses import dataclass, replace
+
+import numpy as np
+from scipy.constants import physical_constants
+from scipy.special import erf
+
+
+Z0 = physical_constants["characteristic impedance of vacuum"][0]
+
+
+def slab_gaussian(
+    x_um: np.ndarray,
+    *,
+    sigma_um: float,
+    offset_um: float,
+    phase_rad: float,
+) -> np.ndarray:
+    """Return a scalar Gaussian amplitude with an explicit global phase."""
+    sigma = float(sigma_um)
+    if not np.isfinite(sigma) or sigma <= 0:
+        raise ValueError("sigma_um must be finite and positive")
+    if not np.isfinite(offset_um) or not np.isfinite(phase_rad):
+        raise ValueError("offset_um and phase_rad must be finite")
+    x = np.asarray(x_um, dtype=float)
+    return np.exp(-0.5 * ((x - offset_um) / sigma) ** 2 + 1j * phase_rad)
+
+
+def _finite_gaussian_intensity_integral(sigma_um: float, offset_um: float, lower: float, upper: float) -> float:
+    return float(
+        np.sqrt(np.pi) * sigma_um / 2
+        * (erf((upper - offset_um) / sigma_um) - erf((lower - offset_um) / sigma_um))
+    )
+
+
+@dataclass(frozen=True)
+class VectorGaussianSource:
+    sigma_x_um: float
+    sigma_y_um: float
+    offset_um: tuple[float, float]
+    jones: tuple[complex, complex]
+    phase_rad: float
+    background_index: float
+    integration_bounds_um: tuple[float, float, float, float]
+    electric_scale: complex
+    power_w: complex
+
+    def electric_xy(self, coords_um: np.ndarray) -> np.ndarray:
+        coords = np.asarray(coords_um, dtype=float)
+        if coords.ndim < 1 or coords.shape[0] != 2:
+            raise ValueError("coords_um must have shape (2, ...)")
+        envelope = np.exp(
+            -0.5 * ((coords[0] - self.offset_um[0]) / self.sigma_x_um) ** 2
+            -0.5 * ((coords[1] - self.offset_um[1]) / self.sigma_y_um) ** 2
+            + 1j * self.phase_rad
+        )
+        return self.electric_scale * np.asarray(self.jones, dtype=complex).reshape((2,) + (1,) * envelope.ndim) * envelope
+
+    def magnetic_xy(self, coords_um: np.ndarray) -> np.ndarray:
+        electric = self.electric_xy(coords_um)
+        factor = self.background_index / Z0
+        return np.stack((-factor * electric[1], factor * electric[0]))
+
+
+def vector_gaussian(
+    *,
+    sigma_x_um: float,
+    sigma_y_um: float,
+    offset_um: tuple[float, float],
+    jones: tuple[complex, complex],
+    phase_rad: float,
+    background_index: float,
+    integration_bounds_um: tuple[float, float, float, float],
+) -> VectorGaussianSource:
+    """Create a unit-electric-scale Gaussian source with analytic finite-window power."""
+    sigma_x = float(sigma_x_um)
+    sigma_y = float(sigma_y_um)
+    index = float(background_index)
+    if not np.isfinite(sigma_x) or sigma_x <= 0 or not np.isfinite(sigma_y) or sigma_y <= 0:
+        raise ValueError("Gaussian widths must be finite and positive")
+    if not np.isfinite(index) or index <= 0:
+        raise ValueError("background_index must be finite and positive")
+    if len(offset_um) != 2 or not all(np.isfinite(value) for value in offset_um):
+        raise ValueError("offset_um must contain two finite values")
+    if len(jones) != 2:
+        raise ValueError("jones must contain exactly two components")
+    jones_value = tuple(complex(value) for value in jones)
+    jones_norm = sum(abs(value) ** 2 for value in jones_value)
+    if not np.isfinite(jones_norm) or jones_norm == 0:
+        raise ValueError("jones must have nonzero finite norm")
+    if not np.isfinite(phase_rad):
+        raise ValueError("phase_rad must be finite")
+    if len(integration_bounds_um) != 4 or not all(np.isfinite(value) for value in integration_bounds_um):
+        raise ValueError("integration_bounds_um must contain four finite values")
+    xmin, xmax, ymin, ymax = (float(value) for value in integration_bounds_um)
+    if not xmin < xmax or not ymin < ymax:
+        raise ValueError("integration bounds must have positive area")
+    x_integral = _finite_gaussian_intensity_integral(sigma_x, float(offset_um[0]), xmin, xmax)
+    y_integral = _finite_gaussian_intensity_integral(sigma_y, float(offset_um[1]), ymin, ymax)
+    power = complex(index / (2 * Z0) * jones_norm * x_integral * y_integral * 1e-12)
+    return VectorGaussianSource(
+        sigma_x_um=sigma_x,
+        sigma_y_um=sigma_y,
+        offset_um=(float(offset_um[0]), float(offset_um[1])),
+        jones=jones_value,
+        phase_rad=float(phase_rad),
+        background_index=index,
+        integration_bounds_um=(xmin, xmax, ymin, ymax),
+        electric_scale=1.0 + 0.0j,
+        power_w=power,
+    )
+
+
+def normalize_forward_power(source: VectorGaussianSource, tolerance: float = 1e-12) -> VectorGaussianSource:
+    """Rescale a source so its analytic forward power is one watt."""
+    if not isinstance(source, VectorGaussianSource):
+        raise TypeError("source must be a VectorGaussianSource")
+    if not np.isfinite(tolerance) or tolerance <= 0:
+        raise ValueError("tolerance must be finite and positive")
+    power = source.power_w
+    if abs(power.imag) > tolerance or power.real <= 0:
+        raise ValueError("source must have positive real forward power")
+    scale = 1 / np.sqrt(power.real)
+    normalized_power = power * abs(scale) ** 2
+    if abs(normalized_power - 1.0) > tolerance:
+        raise RuntimeError("analytic source normalization failed")
+    return replace(
+        source,
+        electric_scale=source.electric_scale * scale,
+        power_w=complex(normalized_power),
+    )
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_fem_geometry.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_fem_geometry.py
+from __future__ import annotations
+
+import os
+from pathlib import Path
+import subprocess
+import tempfile
+import unittest
+
+from shapely.geometry import Polygon, box
+
+from experiments.common.fem_geometry import (
+    build_waveguide_mesh,
+    rectangle_core,
+    triangle_core,
+    uniform_pair_cores,
+)
+from experiments.common.paths import NOTES_ROOT
+
+
+class CoreGeometryTest(unittest.TestCase):
+    def test_rectangle_has_exact_requested_area(self):
+        core = rectangle_core(0.66, 0.30)
+
+        self.assertAlmostEqual(core.area, 0.198, places=15)
+
+    def test_triangle_has_exact_requested_area(self):
+        core = triangle_core(((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)))
+
+        self.assertAlmostEqual(core.area, 0.200, places=15)
+
+    def test_rounded_shapes_are_valid_and_have_positive_realized_area(self):
+        rectangle = rectangle_core(0.66, 0.30, corner_radius_um=0.02)
+        triangle = triangle_core(
+            ((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)),
+            corner_radius_um=0.05,
+        )
+
+        for shape in (rectangle, triangle):
+            self.assertTrue(shape.is_valid)
+            self.assertGreater(shape.area, 0.0)
+        self.assertLess(rectangle.area, 0.198)
+        self.assertLess(triangle.area, 0.200)
+
+    def test_uniform_pair_has_requested_edge_gap_without_overlap(self):
+        first, second = uniform_pair_cores(0.66, 0.30, 0.30)
+
+        self.assertAlmostEqual(first.distance(second), 0.30, places=15)
+        self.assertTrue(first.intersection(second).is_empty)
+
+    def test_triangle_rejects_self_intersecting_vertices(self):
+        with self.assertRaises(ValueError):
+            triangle_core(((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0)))
+
+
+class MeshBuildTest(unittest.TestCase):
+    def _temporary_notes_directory(self):
+        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task2-mesh-")
+
+    def _assert_mesh_for(self, cores):
+        domain = box(-2.0, -2.0, 2.0, 2.0)
+        indices = {**{name: 2.0 for name in cores}, "cladding": 1.44}
+        resolutions = {name: 0.25 for name in cores}
+        with self._temporary_notes_directory() as temporary_directory:
+            temporary_root = Path(temporary_directory)
+            mesh_path = Path(temporary_directory) / "mesh.msh"
+            built = build_waveguide_mesh(
+                cores=cores,
+                domain=domain,
+                indices=indices,
+                resolutions_um=resolutions,
+                default_resolution_um=0.50,
+                output_path=mesh_path,
+                order=1,
+            )
+
+            self.assertTrue(mesh_path.is_file())
+            self.assertGreater(built.triangle_count, 0)
+            self.assertEqual(built.bounds_um, (-2.0, -2.0, 2.0, 2.0))
+            self.assertEqual(set(built.material_cells), set(indices))
+            self.assertTrue(all(count > 0 for count in built.material_cells.values()))
+            self.assertEqual(built.mesh_path, mesh_path.resolve())
+        self.assertFalse(temporary_root.exists())
+
+    def test_coarse_mesh_has_cells_for_rectangle_and_cladding(self):
+        self._assert_mesh_for({"core": rectangle_core(0.66, 0.30)})
+
+    def test_coarse_mesh_has_cells_for_triangle_and_cladding(self):
+        self._assert_mesh_for(
+            {"core": triangle_core(((-0.4, -0.25), (0.4, -0.25), (0.0, 0.25)))}
+        )
+
+    def test_coarse_mesh_has_cells_for_each_pair_core_and_cladding(self):
+        first, second = uniform_pair_cores(0.66, 0.30, 0.30)
+        self._assert_mesh_for({"core_a": first, "core_b": second})
+
+    def test_mesh_rejects_core_outside_domain(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            with self.assertRaises(ValueError):
+                build_waveguide_mesh(
+                    cores={"core": rectangle_core(1.0, 1.0, center=(2.0, 0.0))},
+                    domain=box(-1.0, -1.0, 1.0, 1.0),
+                    indices={"core": 2.0, "cladding": 1.44},
+                    resolutions_um={"core": 0.25},
+                    default_resolution_um=0.5,
+                    output_path=Path(temporary_directory) / "mesh.msh",
+                    order=1,
+                )
+
+    def test_mesh_rejects_overlapping_cores(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            with self.assertRaises(ValueError):
+                build_waveguide_mesh(
+                    cores={
+                        "core_a": rectangle_core(1.0, 1.0),
+                        "core_b": rectangle_core(1.0, 1.0, center=(0.25, 0.0)),
+                    },
+                    domain=box(-2.0, -2.0, 2.0, 2.0),
+                    indices={"core_a": 2.0, "core_b": 2.0, "cladding": 1.44},
+                    resolutions_um={"core_a": 0.25, "core_b": 0.25},
+                    default_resolution_um=0.5,
+                    output_path=Path(temporary_directory) / "mesh.msh",
+                    order=1,
+                )
+
+    def test_mesh_rejects_nonpositive_resolution_and_path_escape(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            shared = dict(
+                cores={"core": rectangle_core(0.66, 0.30)},
+                domain=box(-2.0, -2.0, 2.0, 2.0),
+                indices={"core": 2.0, "cladding": 1.44},
+                resolutions_um={"core": 0.25},
+                default_resolution_um=0.5,
+                order=1,
+            )
+            with self.assertRaises(ValueError):
+                invalid_resolutions = {"core": 0.0}
+                build_waveguide_mesh(
+                    cores=shared["cores"],
+                    domain=shared["domain"],
+                    indices=shared["indices"],
+                    resolutions_um=invalid_resolutions,
+                    default_resolution_um=shared["default_resolution_um"],
+                    output_path=Path(temporary_directory) / "mesh.msh",
+                    order=shared["order"],
+                )
+            with self.assertRaises(ValueError):
+                build_waveguide_mesh(
+                    **shared,
+                    output_path=NOTES_ROOT.parent / "escaped.msh",
+                )
+
+    def test_mesh_rejects_output_reparse_point(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            parent = Path(temporary_directory)
+            link = parent / "reparse"
+            try:
+                os.symlink(parent, link, target_is_directory=True)
+            except OSError as error:
+                destination = parent / "reparse-target"
+                destination.mkdir()
+                junction = subprocess.run(
+                    ["cmd", "/c", "mklink", "/J", str(link), str(destination)],
+                    capture_output=True,
+                    text=True,
+                    check=False,
+                )
+                if junction.returncode:
+                    self.skipTest(
+                        "creating a real directory reparse point is unavailable: "
+                        f"{error}; {junction.stderr}"
+                    )
+            try:
+                with self.assertRaises(ValueError):
+                    build_waveguide_mesh(
+                        cores={"core": rectangle_core(0.66, 0.30)},
+                        domain=box(-2.0, -2.0, 2.0, 2.0),
+                        indices={"core": 2.0, "cladding": 1.44},
+                        resolutions_um={"core": 0.25},
+                        default_resolution_um=0.5,
+                        output_path=link / "mesh.msh",
+                        order=1,
+                    )
+            finally:
+                link.rmdir()
+
+
+if __name__ == "__main__":
+    unittest.main()
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_photon_sources.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_photon_sources.py
+from __future__ import annotations
+
+import unittest
+
+import numpy as np
+from scipy.constants import physical_constants
+
+from experiments.common.photon_sources import (
+    normalize_forward_power,
+    slab_gaussian,
+    vector_gaussian,
+)
+
+
+Z0 = physical_constants["characteristic impedance of vacuum"][0]
+
+
+class PhotonSourceTest(unittest.TestCase):
+    def test_slab_gaussian_is_even_at_zero_offset_and_retains_phase(self):
+        x = np.array([-0.30, 0.30])
+        values = slab_gaussian(x, sigma_um=0.40, offset_um=0.0, phase_rad=0.37)
+
+        self.assertAlmostEqual(values[0], values[1])
+        self.assertAlmostEqual(
+            slab_gaussian(np.array([0.0]), sigma_um=0.40, offset_um=0.0, phase_rad=0.37)[0],
+            np.exp(1j * 0.37),
+        )
+
+    def test_vector_source_preserves_two_dimensional_jones_polarization(self):
+        source = vector_gaussian(
+            sigma_x_um=0.45,
+            sigma_y_um=0.30,
+            offset_um=(0.10, -0.05),
+            jones=(1.0 + 0.0j, 0.0 + 1.0j),
+            phase_rad=0.20,
+            background_index=1.44,
+            integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
+        )
+        field = source.electric_xy(np.array([[0.10], [-0.05]]))
+
+        self.assertEqual(field.shape, (2, 1))
+        self.assertAlmostEqual(field[1, 0] / field[0, 0], 1j)
+
+    def test_magnetic_field_obeys_forward_silica_impedance_relation(self):
+        source = vector_gaussian(
+            sigma_x_um=0.45,
+            sigma_y_um=0.30,
+            offset_um=(0.0, 0.0),
+            jones=(1.0 + 0.0j, 0.25 - 0.5j),
+            phase_rad=0.20,
+            background_index=1.44,
+            integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
+        )
+        coordinates = np.array([[0.15, -0.10], [0.20, 0.05]])
+        electric = source.electric_xy(coordinates)
+        magnetic = source.magnetic_xy(coordinates)
+
+        np.testing.assert_allclose(magnetic[0], -(1.44 / Z0) * electric[1])
+        np.testing.assert_allclose(magnetic[1], (1.44 / Z0) * electric[0])
+
+    def test_finite_bound_forward_power_is_positive_and_normalizes_to_one_watt(self):
+        source = vector_gaussian(
+            sigma_x_um=0.45,
+            sigma_y_um=0.30,
+            offset_um=(0.10, -0.05),
+            jones=(1.0 + 0.0j, 0.25 - 0.5j),
+            phase_rad=0.20,
+            background_index=1.44,
+            integration_bounds_um=(-1.5, 1.5, -1.0, 1.0),
+        )
+        normalized = normalize_forward_power(source)
+
+        self.assertGreater(source.power_w.real, 0.0)
+        self.assertLess(abs(normalized.power_w - 1.0), 1e-12)
+
+    def test_zero_jones_vector_is_rejected(self):
+        with self.assertRaises(ValueError):
+            vector_gaussian(
+                sigma_x_um=0.45,
+                sigma_y_um=0.30,
+                offset_um=(0.0, 0.0),
+                jones=(0.0j, 0.0j),
+                phase_rad=0.0,
+                background_index=1.44,
+                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
+            )
+
+
+if __name__ == "__main__":
+    unittest.main()
+

```
