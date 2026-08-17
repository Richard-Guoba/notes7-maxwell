# Task 1 Fix Round 1 Review Package

Fix base: files seen by the initial reviewer
Head: current files after fix round 1

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-fix-1-before\parameter_schema.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\parameter_schema.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\parameter_schema.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\parameter_schema.py"
index 4492542..995628e 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\parameter_schema.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\parameter_schema.py"	
@@ -19,20 +19,22 @@ REQUIRED_KEYS = {
 POSITIVE_QUANTITY_NAMES = {
     "half_width",
     "width",
     "height",
     "base_width",
     "gaussian_width",
     "waist_x",
     "waist_y",
     "vacuum_wavelength",
     "domain_half_width",
+    "domain_width",
+    "domain_height",
     "grid_spacing",
     "mesh_size",
     "bulk_mesh_size",
     "core_mesh_size",
     "cladding_mesh_size",
     "gap_mesh_size",
     "corner_refinement_size",
     "edge_gap",
 }
 BOUND_BASELINE_EXPERIMENTS = {"1C", "1D", "2A"}
@@ -174,11 +176,10 @@ def validate_accepted_baseline_physics(record: Mapping[str, Any]) -> dict[str, A
         raise ParameterRecordError("accepted bound baselines require mesh order 1 or 2")
     return validated
 
 
 def load_parameter_record(path: Path) -> dict[str, Any]:
     with path.open("r", encoding="utf-8") as handle:
         record = json.load(handle)
     if not isinstance(record, Mapping):
         raise ParameterRecordError("parameter file root must be a mapping")
     return validate_parameter_record(record)
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-fix-1-before\test_baseline_parameters.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_baseline_parameters.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\test_baseline_parameters.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_baseline_parameters.py"
index eaae59e..d3a4e1c 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\test_baseline_parameters.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_baseline_parameters.py"	
@@ -90,20 +90,24 @@ class BaselineParameterTest(unittest.TestCase):
                 for section_name in ("geometry", "materials", "wavelength", "source", "numerical"):
                     for quantity_name, quantity in record[section_name].items():
                         self.assertIsNotNone(quantity["value"], (experiment_id, section_name, quantity_name))
 
     def test_invalid_physical_or_solver_inputs_are_rejected(self):
         baseline = load_parameter_record(BASELINE_PATHS["1C"])
         cases = (
             ("non-finite number", "geometry", "width", math.nan),
             ("malformed Jones value", "source", "jones_x", "not-a-complex-amplitude"),
             ("negative width", "geometry", "width", -0.66),
+            ("zero domain width", "numerical", "domain_width", 0.0),
+            ("negative domain width", "numerical", "domain_width", -4.0),
+            ("zero domain height", "numerical", "domain_height", 0.0),
+            ("negative domain height", "numerical", "domain_height", -4.0),
             ("inverted indices", "materials", "core_index", 1.44),
             ("nonzero PML", "numerical", "pml_thickness", 0.01, validate_accepted_baseline_physics),
             ("unsupported mesh order", "numerical", "mesh_order", 3, validate_accepted_baseline_physics),
         )
         for case in cases:
             label, section_name, quantity_name, invalid_value, *validator = case
             with self.subTest(label=label):
                 record = deepcopy(baseline)
                 record[section_name][quantity_name]["value"] = invalid_value
                 with self.assertRaises(ParameterRecordError):
@@ -114,11 +118,10 @@ class BaselineParameterTest(unittest.TestCase):
         record["status"] = "implemented"
         record["numerical"]["grid_spacing"]["value"] = None
         record["numerical"]["grid_spacing"]["selection_status"] = "unselected"
 
         with self.assertRaises(ParameterRecordError):
             validate_parameter_record(record)
 
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-1-fix-1-before\task-1-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-1-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\task-1-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-1-report.md"
index 616b776..1b4a5d8 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-1-fix-1-before\\task-1-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-1-report.md"	
@@ -118,10 +118,77 @@ generate_1a_figures.py: 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243E
 
 - Complex amplitudes require a string or exact `{real, imag}` numeric mapping before `complex(...)`; non-finite components are rejected.
 - Positive-value rules exclude valid zero-valued offsets, corner radii, phases, and PML thicknesses.
 - The PML/mesh-order restriction is limited to 1C, 1D, and 2A, preserving future open-boundary records.
 - Full discovery includes the existing 1A regressions and passed 31 tests.
 
 ## Concerns
 
 None. The preproduction hash manifest referenced by the wider plan is absent, so the protected-file check records fresh hashes and confirms this task made no writes outside its allowed scope.
 
+## Fix Round 1 — domain-dimension validation
+
+### Files changed
+
+- `experiments/common/test_baseline_parameters.py`
+- `experiments/common/parameter_schema.py`
+- `docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-1-report.md`
+
+### Root cause and RED evidence
+
+`POSITIVE_QUANTITY_NAMES` did not include `domain_width` or `domain_height`,
+so the generic positive-dimension check never ran for either field. Added four
+behavioral cases: zero and negative values for each dimension.
+
+Command:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_baseline_parameters.py' -v
+```
+
+Output:
+
+```text
+test_invalid_physical_or_solver_inputs_are_rejected ...
+  (label='zero domain width') ... FAIL
+  (label='negative domain width') ... FAIL
+  (label='zero domain height') ... FAIL
+  (label='negative domain height') ... FAIL
+
+AssertionError: ParameterRecordError not raised
+
+Ran 4 tests in 0.004s
+
+FAILED (failures=4)
+```
+
+### GREEN evidence
+
+Minimum implementation change: added `domain_width` and `domain_height` to
+`POSITIVE_QUANTITY_NAMES`.
+
+Focused command/output:
+
+```text
+Ran 4 tests in 0.003s
+
+OK
+```
+
+Full Notes 7 discovery command/output:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
+
+...............................
+----------------------------------------------------------------------
+Ran 31 tests in 0.019s
+
+OK
+```
+
+### Self-review
+
+The added names use the existing generic finite-and-positive branch, so no
+second validation path or experiment-specific exception was introduced. Zero
+PML remains valid because `pml_thickness` is deliberately absent from this
+positive-dimension set.

```
