# Task 1 Review Package

Base: pre-task filesystem snapshot (no Git repository)
Head: current working tree after Task 1

## Unified diffs

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\parameter_schema.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\parameter_schema.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\parameter_schema.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\parameter_schema.py"
index c3c489c..4f5ed37 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\parameter_schema.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\parameter_schema.py"	
@@ -1,61 +1,183 @@
 import json
 from collections.abc import Mapping
+from math import isfinite
+from numbers import Real
 from pathlib import Path
 from typing import Any
 
 
 ALLOWED_STATUSES = {"planned", "smoke-test", "implemented"}
 QUANTITY_SECTIONS = ("geometry", "materials", "wavelength", "source", "numerical")
 REQUIRED_KEYS = {
     "experiment_id",
     "title",
     "status",
     "solver",
     *QUANTITY_SECTIONS,
     "requested_outputs",
 }
+POSITIVE_QUANTITY_NAMES = {
+    "half_width",
+    "width",
+    "height",
+    "base_width",
+    "gaussian_width",
+    "waist_x",
+    "waist_y",
+    "vacuum_wavelength",
+    "domain_half_width",
+    "grid_spacing",
+    "mesh_size",
+    "bulk_mesh_size",
+    "core_mesh_size",
+    "cladding_mesh_size",
+    "gap_mesh_size",
+    "corner_refinement_size",
+    "edge_gap",
+}
+BOUND_BASELINE_EXPERIMENTS = {"1C", "1D", "2A"}
 
 
 class ParameterRecordError(ValueError):
     pass
 
 
+def _is_finite_number(value: Any) -> bool:
+    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
+
+
+def _validate_finite_numbers(value: Any, quantity_path: str) -> None:
+    if isinstance(value, Mapping):
+        for name, nested_value in value.items():
+            _validate_finite_numbers(nested_value, f"{quantity_path}.{name}")
+    elif isinstance(value, (list, tuple)):
+        for index, nested_value in enumerate(value):
+            _validate_finite_numbers(nested_value, f"{quantity_path}[{index}]")
+    elif isinstance(value, Real) and not _is_finite_number(value):
+        raise ParameterRecordError(f"{quantity_path} must be finite")
+
+
+def _validate_complex_amplitude(value: Any, quantity_path: str) -> None:
+    if isinstance(value, str):
+        encoded = value
+    elif isinstance(value, Mapping) and set(value) == {"real", "imag"}:
+        real = value["real"]
+        imaginary = value["imag"]
+        if not _is_finite_number(real) or not _is_finite_number(imaginary):
+            raise ParameterRecordError(f"{quantity_path} complex components must be finite numbers")
+        encoded = f"{real}{imaginary:+}j"
+    else:
+        raise ParameterRecordError(
+            f"{quantity_path} must be a complex string or {{real, imag}} mapping"
+        )
+    try:
+        amplitude = complex(encoded)
+    except ValueError as error:
+        raise ParameterRecordError(f"{quantity_path} must be a valid complex amplitude") from error
+    if not isfinite(amplitude.real) or not isfinite(amplitude.imag):
+        raise ParameterRecordError(f"{quantity_path} must be finite")
+
+
+def quantity_value(record: Mapping[str, Any], section: str, name: str) -> Any:
+    try:
+        quantity = record[section][name]
+    except (KeyError, TypeError) as error:
+        raise ParameterRecordError(f"Missing quantity: {section}.{name}") from error
+    if not isinstance(quantity, Mapping) or "value" not in quantity:
+        raise ParameterRecordError(f"{section}.{name} requires a value")
+    return quantity["value"]
+
+
+def _validate_solver(solver: Any) -> None:
+    if not isinstance(solver, Mapping) or not isinstance(solver.get("name"), str) or not solver["name"]:
+        raise ParameterRecordError("solver requires a non-empty name")
+    version = solver.get("version")
+    if isinstance(version, str) and version:
+        return
+    if isinstance(version, Mapping) and version and all(
+        isinstance(name, str) and name and isinstance(value, str) and value
+        for name, value in version.items()
+    ):
+        return
+    raise ParameterRecordError("solver version must be a non-empty string or string mapping")
+
+
+def _validate_material_indices(record: Mapping[str, Any]) -> None:
+    materials = record["materials"]
+    core_index = quantity_value(record, "materials", "core_index") if "core_index" in materials else None
+    if core_index is None:
+        return
+    if not _is_finite_number(core_index):
+        raise ParameterRecordError("materials.core_index must be a finite number")
+    for name, quantity in materials.items():
+        if name.endswith("cladding_index"):
+            cladding_index = quantity["value"]
+            if not _is_finite_number(cladding_index):
+                raise ParameterRecordError(f"materials.{name} must be a finite number")
+            if core_index <= cladding_index:
+                raise ParameterRecordError("core refractive index must exceed each cladding index")
+
+
 def validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]:
     missing = sorted(REQUIRED_KEYS.difference(record))
     if missing:
         raise ParameterRecordError(f"Missing required keys: {', '.join(missing)}")
     if record["status"] not in ALLOWED_STATUSES:
         raise ParameterRecordError(f"Invalid status: {record['status']}")
-    solver = record["solver"]
-    if not isinstance(solver, Mapping) or not solver.get("name") or not solver.get("version"):
-        raise ParameterRecordError("solver requires non-empty name and version")
+    _validate_solver(record["solver"])
     for section_name in QUANTITY_SECTIONS:
         section = record[section_name]
         if not isinstance(section, Mapping) or not section:
             raise ParameterRecordError(f"{section_name} must be a non-empty mapping")
         for quantity_name, quantity in section.items():
             if not isinstance(quantity, Mapping):
                 raise ParameterRecordError(f"{section_name}.{quantity_name} must be a mapping")
             if "value" not in quantity or not quantity.get("unit"):
                 raise ParameterRecordError(
                     f"{section_name}.{quantity_name} requires value and unit"
                 )
             if quantity["value"] is None and quantity.get("selection_status") != "unselected":
                 raise ParameterRecordError(
                     f"{section_name}.{quantity_name} null value must be explicitly unselected"
                 )
+            if record["status"] == "implemented" and quantity["value"] is None:
+                raise ParameterRecordError(
+                    f"implemented records require {section_name}.{quantity_name}"
+                )
+            if quantity["value"] is not None:
+                _validate_finite_numbers(quantity["value"], f"{section_name}.{quantity_name}")
+                if quantity["unit"] == "complex-amplitude":
+                    _validate_complex_amplitude(quantity["value"], f"{section_name}.{quantity_name}")
+                if quantity_name in POSITIVE_QUANTITY_NAMES:
+                    if not _is_finite_number(quantity["value"]) or quantity["value"] <= 0:
+                        raise ParameterRecordError(
+                            f"{section_name}.{quantity_name} must be a positive finite number"
+                        )
+    _validate_material_indices(record)
     outputs = record["requested_outputs"]
     if not isinstance(outputs, list) or not outputs or not all(
         isinstance(item, str) and item for item in outputs
     ):
         raise ParameterRecordError("requested_outputs must be a non-empty string list")
     return dict(record)
 
 
+def validate_accepted_baseline_physics(record: Mapping[str, Any]) -> dict[str, Any]:
+    validated = validate_parameter_record(record)
+    if validated["experiment_id"] not in BOUND_BASELINE_EXPERIMENTS:
+        return validated
+    pml_thickness = quantity_value(validated, "numerical", "pml_thickness")
+    if pml_thickness != 0:
+        raise ParameterRecordError("accepted bound baselines require zero PML thickness")
+    mesh_order = quantity_value(validated, "numerical", "mesh_order")
+    if mesh_order not in {1, 2}:
+        raise ParameterRecordError("accepted bound baselines require mesh order 1 or 2")
+    return validated
+
+
 def load_parameter_record(path: Path) -> dict[str, Any]:
     with path.open("r", encoding="utf-8") as handle:
         record = json.load(handle)
     if not isinstance(record, Mapping):
         raise ParameterRecordError("parameter file root must be a mapping")
     return validate_parameter_record(record)
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\test_common_structure.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_common_structure.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\test_common_structure.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_common_structure.py"
index 71fe597..7f01c70 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\test_common_structure.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_common_structure.py"	
@@ -1,30 +1,35 @@
 from pathlib import Path
 import unittest
 
 try:
     from experiments.common.parameter_schema import (
         ParameterRecordError,
+        quantity_value,
         validate_parameter_record,
     )
     from experiments.common.paths import (
         ASSETS_ROOT,
         EXPERIMENTS_ROOT,
         NOTES_ROOT,
         experiment_asset_dir,
         experiment_source_dir,
         require_within_notes,
     )
 except ModuleNotFoundError as error:
     if error.name != "experiments":
         raise
-    from common.parameter_schema import ParameterRecordError, validate_parameter_record
+    from common.parameter_schema import (
+        ParameterRecordError,
+        quantity_value,
+        validate_parameter_record,
+    )
     from common.paths import (
         ASSETS_ROOT,
         EXPERIMENTS_ROOT,
         NOTES_ROOT,
         experiment_asset_dir,
         experiment_source_dir,
         require_within_notes,
     )
 
 
@@ -66,20 +71,26 @@ class CommonPathTest(unittest.TestCase):
     def test_escape_is_rejected(self):
         outside = NOTES_ROOT.parent / "outside-notes-7.txt"
         with self.assertRaises(ValueError):
             require_within_notes(outside)
 
 
 class ParameterRecordTest(unittest.TestCase):
     def test_valid_record_is_returned(self):
         self.assertEqual(validate_parameter_record(VALID_RECORD), VALID_RECORD)
 
+    def test_quantity_value_returns_the_consumer_facing_quantity_value(self):
+        self.assertEqual(
+            quantity_value(VALID_RECORD, "geometry", "half_width"),
+            0.25,
+        )
+
     def test_missing_required_section_is_rejected(self):
         record = dict(VALID_RECORD)
         del record["geometry"]
 
         with self.assertRaises(ParameterRecordError):
             validate_parameter_record(record)
 
     def test_quantity_without_unit_is_rejected(self):
         record = dict(VALID_RECORD)
         record["geometry"] = {"half_width": {"value": 0.25}}
@@ -92,11 +103,10 @@ class ParameterRecordTest(unittest.TestCase):
         record["numerical"] = {
             "mesh_resolution": {"value": None, "unit": "um"}
         }
 
         with self.assertRaises(ParameterRecordError):
             validate_parameter_record(record)
 
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\1b-baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1b-baseline_parameters.json" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\baseline_parameters.json"
index 8a91a5d..42f9feb 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1b-baseline_parameters.json"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\baseline_parameters.json"	
@@ -1,53 +1,52 @@
 {
   "experiment_id": "1B",
   "title": "symmetric slab validation",
   "status": "planned",
   "solver": {
-    "name": "analytic-and-femwell",
-    "version": "not-installed"
+    "name": "analytic-and-scikit-fem",
+    "version": {"scipy": "1.18.0", "scikit-fem": "12.0.2"}
   },
   "geometry": {
     "half_width": {"value": 0.25, "unit": "um"}
   },
   "materials": {
     "core_index": {"value": 2.0, "unit": "1"},
     "cladding_index": {"value": 1.44, "unit": "1"},
-    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
+    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
     "absorption_imag_epsilon": {"value": 0.0, "unit": "1"}
   },
   "wavelength": {
     "vacuum_wavelength": {"value": 1.55, "unit": "um"}
   },
   "source": {
     "polarization": {"value": "TE", "unit": "label"},
     "gaussian_width": {"value": 0.4, "unit": "um"},
     "lateral_offset": {"value": 0.0, "unit": "um"},
-    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
-    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
+    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
+    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
   },
   "numerical": {
-    "domain_half_width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "grid_spacing": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "quadrature_order": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "root_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
+    "domain_half_width": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "grid_spacing": {"value": 0.0025, "unit": "um", "selection_status": "unselected"},
+    "quadrature_order": {"value": 8, "unit": "count", "selection_status": "unselected"},
+    "root_tolerance": {"value": 1e-12, "unit": "1", "selection_status": "unselected"},
+    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
   },
   "requested_outputs": [
     "V",
     "mode_count",
     "parity",
     "cutoff",
     "beta",
     "effective_index",
     "group_index",
     "complex_mode_fields",
     "complex_overlap",
     "spectral_amplitude",
     "guided_probability",
     "radiation_residual",
     "material_absorption",
     "reconstructed_space_time_amplitude",
     "convergence_records"
   ]
 }
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\1c-baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\rectangular\baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1c-baseline_parameters.json" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\rectangular\\baseline_parameters.json"
index 33b505b..299cf3d 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1c-baseline_parameters.json"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\rectangular\\baseline_parameters.json"	
@@ -1,66 +1,66 @@
 {
   "experiment_id": "1C",
   "title": "rectangular dielectric waveguide",
   "status": "planned",
   "solver": {
     "name": "femwell",
-    "version": "not-installed"
+    "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}
   },
   "geometry": {
-    "width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "height": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "aspect_ratio": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "corner_radius": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "sidewall_angle": {"value": null, "unit": "deg", "selection_status": "unselected"}
+    "width": {"value": 0.66, "unit": "um", "selection_status": "unselected"},
+    "height": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
+    "aspect_ratio": {"value": 2.2, "unit": "1", "selection_status": "unselected"},
+    "corner_radius": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "sidewall_angle": {"value": 90.0, "unit": "deg", "selection_status": "unselected"}
   },
   "materials": {
-    "core_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "upper_cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "lower_cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "substrate_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "anisotropy_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
+    "core_index": {"value": 2.0, "unit": "1", "selection_status": "unselected"},
+    "upper_cladding_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
+    "lower_cladding_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
+    "substrate_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
+    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
+    "anisotropy_model": {"value": "isotropic", "unit": "label", "selection_status": "unselected"},
+    "absorption_imag_epsilon": {"value": 0.0, "unit": "1", "selection_status": "unselected"}
   },
   "wavelength": {
-    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
+    "vacuum_wavelength": {"value": 1.55, "unit": "um", "selection_status": "unselected"}
   },
   "source": {
-    "waist_x": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "waist_y": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "offset_x": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "offset_y": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "jones_x": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "jones_y": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
-    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
+    "waist_x": {"value": 0.45, "unit": "um", "selection_status": "unselected"},
+    "waist_y": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
+    "offset_x": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "offset_y": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "jones_x": {"value": "1+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "jones_y": {"value": "0+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
+    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
   },
   "numerical": {
-    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "corner_refinement_size": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
+    "mesh_order": {"value": 1, "unit": "count", "selection_status": "unselected"},
+    "mesh_size": {"value": 0.06, "unit": "um", "selection_status": "unselected"},
+    "corner_refinement_size": {"value": 0.03, "unit": "um", "selection_status": "unselected"},
+    "cladding_mesh_size": {"value": 0.20, "unit": "um", "selection_status": "unselected"},
+    "domain_width": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "domain_height": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "pml_thickness": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "eigenvalue_search_center": {"value": 1.70, "unit": "1", "selection_status": "unselected"},
+    "requested_mode_count": {"value": 6, "unit": "count", "selection_status": "unselected"},
+    "eigensolver_tolerance": {"value": 1e-8, "unit": "1", "selection_status": "unselected"},
+    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
   },
   "requested_outputs": [
     "V",
     "mode_count",
     "beta",
     "effective_index",
     "complex_mode_fields",
     "complex_overlap",
     "guided_probability",
     "convergence_records",
     "group_index",
     "polarization_fraction",
     "effective_area",
     "confinement",
     "longitudinal_poynting_flux"
   ]
 }
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\1d-baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\triangular\baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1d-baseline_parameters.json" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\triangular\\baseline_parameters.json"
index f423304..4116ea8 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\1d-baseline_parameters.json"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\triangular\\baseline_parameters.json"	
@@ -1,68 +1,68 @@
 {
   "experiment_id": "1D",
   "title": "triangular dielectric waveguide",
   "status": "planned",
   "solver": {
     "name": "femwell",
-    "version": "not-installed"
+    "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}
   },
   "geometry": {
-    "base_width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "height": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "apex_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
-    "sidewall_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
-    "orientation_angle": {"value": null, "unit": "deg", "selection_status": "unselected"},
-    "corner_radius": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "exact_vertices": {"value": null, "unit": "coordinate-list", "selection_status": "unselected"}
+    "base_width": {"value": 0.80, "unit": "um", "selection_status": "unselected"},
+    "height": {"value": 0.50, "unit": "um", "selection_status": "unselected"},
+    "apex_angle": {"value": 77.3196, "unit": "deg", "selection_status": "unselected"},
+    "sidewall_angle": {"value": 51.3402, "unit": "deg", "selection_status": "unselected"},
+    "orientation_angle": {"value": 0.0, "unit": "deg", "selection_status": "unselected"},
+    "corner_radius": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "exact_vertices": {"value": [[-0.4, -0.25], [0.4, -0.25], [0.0, 0.25]], "unit": "coordinate-list", "selection_status": "unselected"}
   },
   "materials": {
-    "core_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "cladding_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "substrate_index": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
+    "core_index": {"value": 2.0, "unit": "1", "selection_status": "unselected"},
+    "cladding_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
+    "substrate_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
+    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
+    "absorption_imag_epsilon": {"value": 0.0, "unit": "1", "selection_status": "unselected"}
   },
   "wavelength": {
-    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
+    "vacuum_wavelength": {"value": 1.55, "unit": "um", "selection_status": "unselected"}
   },
   "source": {
-    "waist_x": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "waist_y": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "offset_x": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "offset_y": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "jones_x": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "jones_y": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
-    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
+    "waist_x": {"value": 0.45, "unit": "um", "selection_status": "unselected"},
+    "waist_y": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
+    "offset_x": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "offset_y": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "jones_x": {"value": "1+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "jones_y": {"value": "0+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
+    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
   },
   "numerical": {
-    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "bulk_mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "corner_refinement_size": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
+    "mesh_order": {"value": 1, "unit": "count", "selection_status": "unselected"},
+    "bulk_mesh_size": {"value": 0.08, "unit": "um", "selection_status": "unselected"},
+    "corner_refinement_size": {"value": 0.025, "unit": "um", "selection_status": "unselected"},
+    "cladding_mesh_size": {"value": 0.20, "unit": "um", "selection_status": "unselected"},
+    "domain_width": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "domain_height": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "pml_thickness": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "eigenvalue_search_center": {"value": 1.70, "unit": "1", "selection_status": "unselected"},
+    "requested_mode_count": {"value": 6, "unit": "count", "selection_status": "unselected"},
+    "eigensolver_tolerance": {"value": 1e-8, "unit": "1", "selection_status": "unselected"},
+    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
   },
   "requested_outputs": [
     "V",
     "mode_count",
     "beta",
     "effective_index",
     "complex_mode_fields",
     "complex_overlap",
     "guided_probability",
     "convergence_records",
     "group_index",
     "polarization_fraction",
     "effective_area",
     "confinement",
     "longitudinal_poynting_flux",
     "corner_field_convergence",
     "symmetry_classification"
   ]
 }
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-before\2a-baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch02_two_waveguides\uniform_pair\baseline_parameters.json', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\2a-baseline_parameters.json" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch02_two_waveguides\\uniform_pair\\baseline_parameters.json"
index 3ee2795..c59c490 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-before\\2a-baseline_parameters.json"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch02_two_waveguides\\uniform_pair\\baseline_parameters.json"	
@@ -1,57 +1,59 @@
 {
   "experiment_id": "2A",
   "title": "uniform pair of straight waveguides",
   "status": "planned",
   "solver": {
     "name": "femwell",
-    "version": "not-installed"
+    "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}
   },
   "geometry": {
-    "guide_a_experiment": {"value": null, "unit": "experiment-id", "selection_status": "unselected"},
-    "guide_b_experiment": {"value": null, "unit": "experiment-id", "selection_status": "unselected"},
-    "edge_gap": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "lateral_offset": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "vertical_offset": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "orientation_difference": {"value": null, "unit": "deg", "selection_status": "unselected"},
-    "width_mismatch": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "height_mismatch": {"value": null, "unit": "um", "selection_status": "unselected"}
+    "guide_a_experiment": {"value": "1C", "unit": "experiment-id", "selection_status": "unselected"},
+    "guide_b_experiment": {"value": "1C", "unit": "experiment-id", "selection_status": "unselected"},
+    "edge_gap": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
+    "lateral_offset": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "vertical_offset": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "orientation_difference": {"value": 0.0, "unit": "deg", "selection_status": "unselected"},
+    "width_mismatch": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "height_mismatch": {"value": 0.0, "unit": "um", "selection_status": "unselected"}
   },
   "materials": {
-    "guide_a_material_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "guide_b_material_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "index_mismatch": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "material_dispersion_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "anisotropy_model": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "absorption_imag_epsilon": {"value": null, "unit": "1", "selection_status": "unselected"}
+    "guide_a_material_model": {"value": "SiN/SiO2", "unit": "label", "selection_status": "unselected"},
+    "guide_b_material_model": {"value": "SiN/SiO2", "unit": "label", "selection_status": "unselected"},
+    "index_mismatch": {"value": 0.0, "unit": "1", "selection_status": "unselected"},
+    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
+    "anisotropy_model": {"value": "isotropic", "unit": "label", "selection_status": "unselected"},
+    "absorption_imag_epsilon": {"value": 0.0, "unit": "1", "selection_status": "unselected"}
   },
   "wavelength": {
-    "vacuum_wavelength": {"value": null, "unit": "um", "selection_status": "unselected"}
+    "vacuum_wavelength": {"value": 1.55, "unit": "um", "selection_status": "unselected"}
   },
   "source": {
-    "excited_guide": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "guide_a_amplitude": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "guide_b_amplitude": {"value": null, "unit": "complex-amplitude", "selection_status": "unselected"},
-    "relative_phase": {"value": null, "unit": "rad", "selection_status": "unselected"},
-    "polarization": {"value": null, "unit": "label", "selection_status": "unselected"},
-    "spectral_bandwidth": {"value": null, "unit": "rad/s", "selection_status": "unselected"}
+    "excited_guide": {"value": "A", "unit": "label", "selection_status": "unselected"},
+    "guide_a_amplitude": {"value": "1+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "guide_b_amplitude": {"value": "0+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
+    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
+    "polarization": {"value": "quasi-TE", "unit": "label", "selection_status": "unselected"},
+    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
   },
   "numerical": {
-    "mesh_order": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "gap_mesh_size": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_width": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "domain_height": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "pml_thickness": {"value": null, "unit": "um", "selection_status": "unselected"},
-    "eigenvalue_search_center": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "requested_mode_count": {"value": null, "unit": "count", "selection_status": "unselected"},
-    "eigensolver_tolerance": {"value": null, "unit": "1", "selection_status": "unselected"},
-    "spectral_samples": {"value": null, "unit": "count", "selection_status": "unselected"}
+    "mesh_order": {"value": 1, "unit": "count", "selection_status": "unselected"},
+    "core_mesh_size": {"value": 0.06, "unit": "um", "selection_status": "unselected"},
+    "gap_mesh_size": {"value": 0.03, "unit": "um", "selection_status": "unselected"},
+    "cladding_mesh_size": {"value": 0.20, "unit": "um", "selection_status": "unselected"},
+    "domain_width": {"value": 5.0, "unit": "um", "selection_status": "unselected"},
+    "domain_height": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
+    "pml_thickness": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
+    "eigenvalue_search_center": {"value": 1.70, "unit": "1", "selection_status": "unselected"},
+    "requested_mode_count": {"value": 8, "unit": "count", "selection_status": "unselected"},
+    "eigensolver_tolerance": {"value": 1e-8, "unit": "1", "selection_status": "unselected"},
+    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
   },
   "requested_outputs": [
     "isolated_mode_data",
     "global_supermode_fields",
     "global_mode_classification",
     "global_propagation_constants",
     "beta_plus",
     "beta_minus",
     "delta_beta",
     "gram_matrix",
@@ -71,11 +73,10 @@
     "group_response",
     "dispersion_bandwidth",
     "desired_guide_power",
     "unwanted_guided_power",
     "leaky_radiative_power",
     "absorption",
     "numerical_residual",
     "convergence_records"
   ]
 }
-

diff --git a/dev/null b/test_baseline_parameters.py
new file mode 100644
--- /dev/null
+++ b/test_baseline_parameters.py
+from copy import deepcopy
+from pathlib import Path
+import math
+import unittest
+
+try:
+    from experiments.common.parameter_schema import (
+        ParameterRecordError,
+        load_parameter_record,
+        validate_accepted_baseline_physics,
+        validate_parameter_record,
+    )
+except ModuleNotFoundError as error:
+    if error.name != "experiments":
+        raise
+    from common.parameter_schema import (
+        ParameterRecordError,
+        load_parameter_record,
+        validate_accepted_baseline_physics,
+        validate_parameter_record,
+    )
+
+
+EXPERIMENTS_ROOT = Path(__file__).resolve().parents[1]
+BASELINE_PATHS = {
+    "1B": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab" / "baseline_parameters.json",
+    "1C": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "rectangular" / "baseline_parameters.json",
+    "1D": EXPERIMENTS_ROOT / "ch01_single_waveguide" / "triangular" / "baseline_parameters.json",
+    "2A": EXPERIMENTS_ROOT / "ch02_two_waveguides" / "uniform_pair" / "baseline_parameters.json",
+}
+SOLVERS = {
+    "1B": {"name": "analytic-and-scikit-fem", "version": {"scipy": "1.18.0", "scikit-fem": "12.0.2"}},
+    "1C": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
+    "1D": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
+    "2A": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
+}
+
+
+FROZEN_VALUES = {
+    "1B": {
+        "geometry": {"half_width": 0.25},
+        "materials": {"core_index": 2.0, "cladding_index": 1.44},
+        "wavelength": {"vacuum_wavelength": 1.55},
+        "source": {"gaussian_width": 0.40, "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
+        "numerical": {"domain_half_width": 4.0, "grid_spacing": 0.0025, "quadrature_order": 8, "root_tolerance": 1e-12, "spectral_samples": 9},
+    },
+    "1C": {
+        "geometry": {"width": 0.66, "height": 0.30, "corner_radius": 0.0, "sidewall_angle": 90.0},
+        "materials": {"core_index": 2.0, "upper_cladding_index": 1.44, "lower_cladding_index": 1.44, "substrate_index": 1.44},
+        "wavelength": {"vacuum_wavelength": 1.55},
+        "source": {"waist_x": 0.45, "waist_y": 0.30, "jones_x": "1+0j", "jones_y": "0+0j", "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
+        "numerical": {"mesh_order": 1, "mesh_size": 0.06, "corner_refinement_size": 0.03, "cladding_mesh_size": 0.20, "domain_width": 4.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 6, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
+    },
+    "1D": {
+        "geometry": {"base_width": 0.80, "height": 0.50, "apex_angle": 77.3196, "sidewall_angle": 51.3402, "orientation_angle": 0.0, "corner_radius": 0.0, "exact_vertices": [[-0.4, -0.25], [0.4, -0.25], [0.0, 0.25]]},
+        "materials": {"core_index": 2.0, "cladding_index": 1.44, "substrate_index": 1.44},
+        "wavelength": {"vacuum_wavelength": 1.55},
+        "source": {"waist_x": 0.45, "waist_y": 0.30, "jones_x": "1+0j", "jones_y": "0+0j", "relative_phase": 0.0, "spectral_bandwidth": 1.215259e12},
+        "numerical": {"mesh_order": 1, "bulk_mesh_size": 0.08, "corner_refinement_size": 0.025, "cladding_mesh_size": 0.20, "domain_width": 4.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 6, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
+    },
+    "2A": {
+        "geometry": {"guide_a_experiment": "1C", "guide_b_experiment": "1C", "edge_gap": 0.30, "lateral_offset": 0.0, "vertical_offset": 0.0, "orientation_difference": 0.0, "width_mismatch": 0.0, "height_mismatch": 0.0},
+        "materials": {"guide_a_material_model": "SiN/SiO2", "guide_b_material_model": "SiN/SiO2", "index_mismatch": 0.0},
+        "wavelength": {"vacuum_wavelength": 1.55},
+        "source": {"excited_guide": "A", "guide_a_amplitude": "1+0j", "guide_b_amplitude": "0+0j", "relative_phase": 0.0, "polarization": "quasi-TE", "spectral_bandwidth": 1.215259e12},
+        "numerical": {"mesh_order": 1, "core_mesh_size": 0.06, "gap_mesh_size": 0.03, "cladding_mesh_size": 0.20, "domain_width": 5.0, "domain_height": 4.0, "pml_thickness": 0.0, "eigenvalue_search_center": 1.70, "requested_mode_count": 8, "eigensolver_tolerance": 1e-8, "spectral_samples": 9},
+    },
+}
+
+
+class BaselineParameterTest(unittest.TestCase):
+    def test_all_baselines_freeze_the_approved_input_values(self):
+        for experiment_id, expected_sections in FROZEN_VALUES.items():
+            with self.subTest(experiment_id=experiment_id):
+                record = load_parameter_record(BASELINE_PATHS[experiment_id])
+                self.assertEqual(record["status"], "planned")
+                self.assertEqual(record["solver"], SOLVERS[experiment_id])
+                for section_name, expected_quantities in expected_sections.items():
+                    for quantity_name, expected_value in expected_quantities.items():
+                        self.assertEqual(
+                            record[section_name][quantity_name]["value"],
+                            expected_value,
+                            (experiment_id, section_name, quantity_name),
+                        )
+
+    def test_frozen_baselines_have_no_unselected_values(self):
+        for experiment_id, path in BASELINE_PATHS.items():
+            with self.subTest(experiment_id=experiment_id):
+                record = load_parameter_record(path)
+                for section_name in ("geometry", "materials", "wavelength", "source", "numerical"):
+                    for quantity_name, quantity in record[section_name].items():
+                        self.assertIsNotNone(quantity["value"], (experiment_id, section_name, quantity_name))
+
+    def test_invalid_physical_or_solver_inputs_are_rejected(self):
+        baseline = load_parameter_record(BASELINE_PATHS["1C"])
+        cases = (
+            ("non-finite number", "geometry", "width", math.nan),
+            ("malformed Jones value", "source", "jones_x", "not-a-complex-amplitude"),
+            ("negative width", "geometry", "width", -0.66),
+            ("inverted indices", "materials", "core_index", 1.44),
+            ("nonzero PML", "numerical", "pml_thickness", 0.01, validate_accepted_baseline_physics),
+            ("unsupported mesh order", "numerical", "mesh_order", 3, validate_accepted_baseline_physics),
+        )
+        for case in cases:
+            label, section_name, quantity_name, invalid_value, *validator = case
+            with self.subTest(label=label):
+                record = deepcopy(baseline)
+                record[section_name][quantity_name]["value"] = invalid_value
+                with self.assertRaises(ParameterRecordError):
+                    (validator[0] if validator else validate_parameter_record)(record)
+
+    def test_implemented_record_cannot_leave_a_baseline_quantity_unselected(self):
+        record = deepcopy(load_parameter_record(BASELINE_PATHS["1B"]))
+        record["status"] = "implemented"
+        record["numerical"]["grid_spacing"]["value"] = None
+        record["numerical"]["grid_spacing"]["selection_status"] = "unselected"
+
+        with self.assertRaises(ParameterRecordError):
+            validate_parameter_record(record)
+
+
+if __name__ == "__main__":
+    unittest.main()
+
```
