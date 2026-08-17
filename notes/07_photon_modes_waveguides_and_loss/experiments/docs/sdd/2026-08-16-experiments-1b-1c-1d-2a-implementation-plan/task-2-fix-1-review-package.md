# Task 2 Fix Round 1 Review Package

Fix base: files seen by initial Task 2 reviewer
Head: current files after fix round 1

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-2-fix-1-before\fem_geometry.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\fem_geometry.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\fem_geometry.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\fem_geometry.py"
index da108e0..edade1d 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\fem_geometry.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\fem_geometry.py"	
@@ -1,17 +1,18 @@
 """Validated two-dimensional waveguide shapes and named-material FEM meshes."""
 
 from __future__ import annotations
 
 from collections import OrderedDict
 from dataclasses import dataclass
 from pathlib import Path
+import stat
 from typing import Mapping, Sequence
 
 import numpy as np
 import skfem
 from shapely import affinity
 from shapely.geometry import Polygon, box
 
 from experiments.common.paths import NOTES_ROOT, require_within_notes
 
 
@@ -107,34 +108,49 @@ def uniform_pair_cores(
 
 def _output_path_within_notes(output_path: Path) -> Path:
     raw_path = Path(output_path)
     if not raw_path.is_absolute():
         raw_path = Path.cwd() / raw_path
     raw_path = raw_path.absolute()
     notes_root = NOTES_ROOT.resolve()
     current = raw_path
     while True:
         is_junction = getattr(current, "is_junction", lambda: False)()
-        if current.is_symlink() or is_junction:
+        try:
+            attributes = current.stat(follow_symlinks=False).st_file_attributes
+        except FileNotFoundError:
+            attributes = 0
+        reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
+        if current.is_symlink() or is_junction or attributes & reparse_attribute:
             raise ValueError(f"Output path contains a reparse point: {current}")
         if current == notes_root:
             break
         parent = current.parent
         if parent == current:
             break
         current = parent
     resolved = require_within_notes(raw_path)
     if not resolved.parent.is_dir():
         raise ValueError(f"Output directory does not exist: {resolved.parent}")
     return resolved
 
 
+def _mesh_bounds_um(mesh: skfem.MeshTri) -> tuple[float, float, float, float]:
+    """Return extrema from the generated mesh coordinates, in micrometres."""
+    return (
+        float(np.min(mesh.p[0])),
+        float(np.min(mesh.p[1])),
+        float(np.max(mesh.p[0])),
+        float(np.max(mesh.p[1])),
+    )
+
+
 def build_waveguide_mesh(
     *,
     cores: Mapping[str, Polygon],
     domain: Polygon,
     indices: Mapping[str, float],
     resolutions_um: Mapping[str, float],
     default_resolution_um: float,
     output_path: Path,
     order: int,
 ) -> MeshBuild:
@@ -190,13 +206,12 @@ def build_waveguide_mesh(
             raise RuntimeError(f"mesh has no cells for material {name!r}")
         material_cells[name] = len(cells)
         epsilon_r[cells] = refractive_index**2
     return MeshBuild(
         mesh_path=mesh_path,
         mesh=mesh,
         epsilon_basis=basis,
         epsilon_r=epsilon_r,
         triangle_count=mesh.t.shape[1],
         material_cells=material_cells,
-        bounds_um=tuple(float(value) for value in domain.bounds),
+        bounds_um=_mesh_bounds_um(mesh),
     )
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-2-fix-1-before\photon_sources.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\photon_sources.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\photon_sources.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\photon_sources.py"
index 1d3ba19..d15bf9a 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\photon_sources.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\photon_sources.py"	
@@ -29,20 +29,41 @@ def slab_gaussian(
     return np.exp(-0.5 * ((x - offset_um) / sigma) ** 2 + 1j * phase_rad)
 
 
 def _finite_gaussian_intensity_integral(sigma_um: float, offset_um: float, lower: float, upper: float) -> float:
     return float(
         np.sqrt(np.pi) * sigma_um / 2
         * (erf((upper - offset_um) / sigma_um) - erf((lower - offset_um) / sigma_um))
     )
 
 
+def _forward_power(source: "VectorGaussianSource") -> complex:
+    """Evaluate finite-window forward power from source parameters, not metadata."""
+    xmin, xmax, ymin, ymax = source.integration_bounds_um
+    x_integral = _finite_gaussian_intensity_integral(
+        source.sigma_x_um, source.offset_um[0], xmin, xmax
+    )
+    y_integral = _finite_gaussian_intensity_integral(
+        source.sigma_y_um, source.offset_um[1], ymin, ymax
+    )
+    jones_norm = sum(abs(value) ** 2 for value in source.jones)
+    return complex(
+        source.background_index
+        / (2 * Z0)
+        * jones_norm
+        * abs(source.electric_scale) ** 2
+        * x_integral
+        * y_integral
+        * 1e-12
+    )
+
+
 @dataclass(frozen=True)
 class VectorGaussianSource:
     sigma_x_um: float
     sigma_y_um: float
     offset_um: tuple[float, float]
     jones: tuple[complex, complex]
     phase_rad: float
     background_index: float
     integration_bounds_um: tuple[float, float, float, float]
     electric_scale: complex
@@ -91,45 +112,39 @@ def vector_gaussian(
     jones_norm = sum(abs(value) ** 2 for value in jones_value)
     if not np.isfinite(jones_norm) or jones_norm == 0:
         raise ValueError("jones must have nonzero finite norm")
     if not np.isfinite(phase_rad):
         raise ValueError("phase_rad must be finite")
     if len(integration_bounds_um) != 4 or not all(np.isfinite(value) for value in integration_bounds_um):
         raise ValueError("integration_bounds_um must contain four finite values")
     xmin, xmax, ymin, ymax = (float(value) for value in integration_bounds_um)
     if not xmin < xmax or not ymin < ymax:
         raise ValueError("integration bounds must have positive area")
-    x_integral = _finite_gaussian_intensity_integral(sigma_x, float(offset_um[0]), xmin, xmax)
-    y_integral = _finite_gaussian_intensity_integral(sigma_y, float(offset_um[1]), ymin, ymax)
-    power = complex(index / (2 * Z0) * jones_norm * x_integral * y_integral * 1e-12)
-    return VectorGaussianSource(
+    source = VectorGaussianSource(
         sigma_x_um=sigma_x,
         sigma_y_um=sigma_y,
         offset_um=(float(offset_um[0]), float(offset_um[1])),
         jones=jones_value,
         phase_rad=float(phase_rad),
         background_index=index,
         integration_bounds_um=(xmin, xmax, ymin, ymax),
         electric_scale=1.0 + 0.0j,
-        power_w=power,
+        power_w=0.0j,
     )
+    return replace(source, power_w=_forward_power(source))
 
 
 def normalize_forward_power(source: VectorGaussianSource, tolerance: float = 1e-12) -> VectorGaussianSource:
     """Rescale a source so its analytic forward power is one watt."""
     if not isinstance(source, VectorGaussianSource):
         raise TypeError("source must be a VectorGaussianSource")
     if not np.isfinite(tolerance) or tolerance <= 0:
         raise ValueError("tolerance must be finite and positive")
-    power = source.power_w
+    power = _forward_power(source)
     if abs(power.imag) > tolerance or power.real <= 0:
         raise ValueError("source must have positive real forward power")
     scale = 1 / np.sqrt(power.real)
-    normalized_power = power * abs(scale) ** 2
+    normalized = replace(source, electric_scale=source.electric_scale * scale)
+    normalized_power = _forward_power(normalized)
     if abs(normalized_power - 1.0) > tolerance:
         raise RuntimeError("analytic source normalization failed")
-    return replace(
-        source,
-        electric_scale=source.electric_scale * scale,
-        power_w=complex(normalized_power),
-    )
-
+    return replace(normalized, power_w=normalized_power)

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-2-fix-1-before\test_fem_geometry.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_fem_geometry.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\test_fem_geometry.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_fem_geometry.py"
index f66c8fa..304df4e 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\test_fem_geometry.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_fem_geometry.py"	
@@ -1,21 +1,25 @@
 from __future__ import annotations
 
 import os
 from pathlib import Path
 import subprocess
 import tempfile
 import unittest
+from unittest import mock
 
+import numpy as np
 from shapely.geometry import Polygon, box
+from skfem import MeshTri
 
 from experiments.common.fem_geometry import (
+    _mesh_bounds_um,
     build_waveguide_mesh,
     rectangle_core,
     triangle_core,
     uniform_pair_cores,
 )
 from experiments.common.paths import NOTES_ROOT
 
 
 class CoreGeometryTest(unittest.TestCase):
     def test_rectangle_has_exact_requested_area(self):
@@ -68,38 +72,54 @@ class MeshBuildTest(unittest.TestCase):
                 domain=domain,
                 indices=indices,
                 resolutions_um=resolutions,
                 default_resolution_um=0.50,
                 output_path=mesh_path,
                 order=1,
             )
 
             self.assertTrue(mesh_path.is_file())
             self.assertGreater(built.triangle_count, 0)
-            self.assertEqual(built.bounds_um, (-2.0, -2.0, 2.0, 2.0))
+            self.assertEqual(
+                built.bounds_um,
+                (
+                    float(np.min(built.mesh.p[0])),
+                    float(np.min(built.mesh.p[1])),
+                    float(np.max(built.mesh.p[0])),
+                    float(np.max(built.mesh.p[1])),
+                ),
+            )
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
 
+    def test_mesh_bounds_helper_uses_mesh_coordinates_not_requested_domain(self):
+        mesh = MeshTri(
+            np.array(((-1.5, 2.25, 0.5), (4.0, -3.0, 1.0))),
+            np.array(((0,), (1,), (2,))),
+        )
+
+        self.assertEqual(_mesh_bounds_um(mesh), (-1.5, -3.0, 2.25, 4.0))
+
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
@@ -176,14 +196,46 @@ class MeshBuildTest(unittest.TestCase):
                         domain=box(-2.0, -2.0, 2.0, 2.0),
                         indices={"core": 2.0, "cladding": 1.44},
                         resolutions_um={"core": 0.25},
                         default_resolution_um=0.5,
                         output_path=link / "mesh.msh",
                         order=1,
                     )
             finally:
                 link.rmdir()
 
+    def test_mesh_rejects_generic_windows_reparse_attribute(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            marker = Path(temporary_directory) / "attribute-only-reparse"
+            marker.mkdir()
+            self.assertFalse(marker.is_symlink())
+            self.assertFalse(getattr(marker, "is_junction", lambda: False)())
+            original_stat = Path.stat
+
+            def stat_with_reparse_attribute(path, *, follow_symlinks=True):
+                result = original_stat(path, follow_symlinks=follow_symlinks)
+                if path == marker:
+                    return type(
+                        "AttributeOnlyReparseStat",
+                        (),
+                        {
+                            "st_mode": result.st_mode,
+                            "st_file_attributes": 0x400,
+                        },
+                    )()
+                return result
+
+            with mock.patch.object(Path, "stat", new=stat_with_reparse_attribute):
+                with self.assertRaises(ValueError):
+                    build_waveguide_mesh(
+                        cores={"core": rectangle_core(0.66, 0.30)},
+                        domain=box(-2.0, -2.0, 2.0, 2.0),
+                        indices={"core": 2.0, "cladding": 1.44},
+                        resolutions_um={"core": 0.25},
+                        default_resolution_um=0.5,
+                        output_path=marker / "mesh.msh",
+                        order=1,
+                    )
+
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-2-fix-1-before\test_photon_sources.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_photon_sources.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\test_photon_sources.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_photon_sources.py"
index 0939750..4d1ee5b 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\test_photon_sources.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_photon_sources.py"	
@@ -1,12 +1,14 @@
 from __future__ import annotations
 
+from dataclasses import replace
+from math import erf, sqrt
 import unittest
 
 import numpy as np
 from scipy.constants import physical_constants
 
 from experiments.common.photon_sources import (
     normalize_forward_power,
     slab_gaussian,
     vector_gaussian,
 )
@@ -66,26 +68,59 @@ class PhotonSourceTest(unittest.TestCase):
             jones=(1.0 + 0.0j, 0.25 - 0.5j),
             phase_rad=0.20,
             background_index=1.44,
             integration_bounds_um=(-1.5, 1.5, -1.0, 1.0),
         )
         normalized = normalize_forward_power(source)
 
         self.assertGreater(source.power_w.real, 0.0)
         self.assertLess(abs(normalized.power_w - 1.0), 1e-12)
 
+    def test_normalization_recomputes_power_when_cached_metadata_is_stale(self):
+        source = vector_gaussian(
+            sigma_x_um=0.45,
+            sigma_y_um=0.30,
+            offset_um=(0.10, -0.05),
+            jones=(1.0 + 0.0j, 0.25 - 0.5j),
+            phase_rad=0.20,
+            background_index=1.44,
+            integration_bounds_um=(-1.5, 1.5, -1.0, 1.0),
+        )
+        stale = replace(source, electric_scale=2.5 - 0.5j)
+        normalized = normalize_forward_power(stale)
+
+        xmin, xmax, ymin, ymax = normalized.integration_bounds_um
+        integral_x = sqrt(np.pi) * normalized.sigma_x_um / 2 * (
+            erf((xmax - normalized.offset_um[0]) / normalized.sigma_x_um)
+            - erf((xmin - normalized.offset_um[0]) / normalized.sigma_x_um)
+        )
+        integral_y = sqrt(np.pi) * normalized.sigma_y_um / 2 * (
+            erf((ymax - normalized.offset_um[1]) / normalized.sigma_y_um)
+            - erf((ymin - normalized.offset_um[1]) / normalized.sigma_y_um)
+        )
+        independently_derived_power = (
+            normalized.background_index
+            / (2 * Z0)
+            * sum(abs(component) ** 2 for component in normalized.jones)
+            * abs(normalized.electric_scale) ** 2
+            * integral_x
+            * integral_y
+            * 1e-12
+        )
+        self.assertLess(abs(independently_derived_power - 1.0), 1e-12)
+        self.assertLess(abs(normalized.power_w - independently_derived_power), 1e-12)
+
     def test_zero_jones_vector_is_rejected(self):
         with self.assertRaises(ValueError):
             vector_gaussian(
                 sigma_x_um=0.45,
                 sigma_y_um=0.30,
                 offset_um=(0.0, 0.0),
                 jones=(0.0j, 0.0j),
                 phase_rad=0.0,
                 background_index=1.44,
                 integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
             )
 
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-2-fix-1-before\task-2-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-2-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\task-2-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-2-report.md"
index 67a73be..0b0aa95 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-2-fix-1-before\\task-2-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-2-report.md"	
@@ -132,10 +132,122 @@ cell count for every declared named material.
   Poynting expression.  The magnetic field implements
   `H = (n/Z0) z-hat cross E` using `scipy.constants`.
 - No source samples an integration grid; `electric_xy` and `magnetic_xy`
   remain vectorized analytic callables.
 
 ## Concerns
 
 None.  The mesh is deliberately coarse only in tests; later experiments must
 continue to take their mesh resolutions from their frozen baseline records.
 
+## Fix Round 1 — independently derived bounds, actual source power, and all reparse attributes
+
+### Files changed
+
+- `experiments/common/fem_geometry.py`
+- `experiments/common/photon_sources.py`
+- `experiments/common/test_fem_geometry.py`
+- `experiments/common/test_photon_sources.py`
+- `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-2-report.md`
+
+### RED evidence
+
+Added these behavioral regressions before the implementation changes:
+
+- `test_mesh_bounds_helper_uses_mesh_coordinates_not_requested_domain`
+- `test_mesh_rejects_generic_windows_reparse_attribute`
+- `test_normalization_recomputes_power_when_cached_metadata_is_stale`
+
+Command:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
+```
+
+Output:
+
+```text
+experiments.common.test_fem_geometry ... ERROR
+ImportError: cannot import name '_mesh_bounds_um' from
+'experiments.common.fem_geometry'
+Ran 1 test in 0.000s
+FAILED (errors=1)
+
+test_normalization_recomputes_power_when_cached_metadata_is_stale ... FAIL
+AssertionError: 5.499999999999998 not less than 1e-12
+Ran 6 tests in 0.001s
+FAILED (failures=1)
+```
+
+The geometry module correctly went RED because the new pure mesh-coordinate
+helper did not yet exist; this prevented both new geometry tests from loading.
+The source regression independently recomputed the actual power after changing
+`electric_scale` while retaining stale `power_w`: prior normalization trusted
+that stale metadata and produced actual power 6.5 W instead of 1 W.
+
+### GREEN evidence
+
+Focused commands:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
+```
+
+Output:
+
+```text
+test_fem_geometry.py: Ran 14 tests in 0.380s
+OK
+test_photon_sources.py: Ran 6 tests in 0.001s
+OK
+```
+
+The revised output path guard calls `stat(follow_symlinks=False)` for every
+existing ancestor/target and rejects `FILE_ATTRIBUTE_REPARSE_POINT` (`0x400`)
+in addition to ordinary symlinks and junctions.  The new generic-attribute
+test uses a narrowly scoped `Path.stat` OS-boundary fake: its real temporary
+directory is explicitly verified as neither a symlink nor a junction, while
+the fake result supplies only the Windows reparse flag.
+
+`MeshBuild.bounds_um` is now produced by `_mesh_bounds_um(mesh)`, which takes
+minima/maxima from the read-back mesh coordinate matrix.  The test's
+hand-built mesh has bounds `(-1.5, -3.0, 2.25, 4.0)`, deliberately unrelated
+to any requested domain.  Real mesh tests independently compare the returned
+bounds with extrema calculated directly from `built.mesh.p`.
+
+`normalize_forward_power` now computes finite-bound forward power from the
+source's widths, offsets, Jones norm, electric-scale magnitude, bounds, and
+vacuum impedance each time.  It then recomputes the returned source power
+after scaling; the regression independently derives that result and verifies
+an error below `1e-12`.
+
+### Full regression
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m py_compile `
+  'notes\07_photon_modes_waveguides_and_loss\experiments\common\fem_geometry.py' `
+  'notes\07_photon_modes_waveguides_and_loss\experiments\common\photon_sources.py'
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
+```
+
+Output:
+
+```text
+...................................................
+----------------------------------------------------------------------
+Ran 51 tests in 0.447s
+
+OK
+```
+
+### Self-review
+
+- The bounds helper consumes only `mesh.p`; it has no access to the requested
+  domain, so copying domain bounds cannot satisfy its regression.
+- The stale-power regression performs its error-function integral separately
+  from production code and includes the final complex scale magnitude, so a
+  cached `power_w` cannot satisfy it.
+- The OS-boundary fake is limited to file-attribute reporting; the tested
+  containment walk and all geometry validation remain real.
+- No deferred minor finding was changed.

```
