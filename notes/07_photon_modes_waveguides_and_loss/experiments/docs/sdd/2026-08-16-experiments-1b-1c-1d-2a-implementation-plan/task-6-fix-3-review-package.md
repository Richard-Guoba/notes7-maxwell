# Task 6 Fix Round 3 Review Package

Fix base: fix-round-2 reviewed files
Head: current after fix round 3

## Fix-round-3 diff

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-3-before\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"
index 38bfdcf..12fc78a 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"	
@@ -10,20 +10,24 @@ from typing import Any
 import numpy as np
 from scipy.optimize import brentq
 from scipy.sparse.linalg import eigsh
 from skfem import Basis, BilinearForm, ElementLineP1, MeshLine, asm
 from skfem.helpers import dot, grad
 
 from experiments.common.convergence import GateDecision, require_all_gates
 from experiments.common.parameter_schema import quantity_value, validate_parameter_record
 
 
+class RootRepresentationError(RuntimeError):
+    """A continuous guided branch has no interior binary64 coordinate."""
+
+
 @dataclass(frozen=True)
 class SlabMode:
     polarization: str
     parity: str
     order: int
     u: float
     w: float
     beta_per_um: float
     n_eff: float
     cutoff_v: float
@@ -225,21 +229,25 @@ def enumerate_slab_modes(
             left = math.nextafter(cutoff, math.inf)
             # u=V is a regular physical cutoff boundary whenever it lies
             # strictly before the next trigonometric pole.  Evaluating it
             # exactly retains roots that approach V just above branch cutoff.
             right = (
                 math.nextafter(interval_right, -math.inf)
                 if pole_right <= v
                 else interval_right
             )
             if not left < right:
-                continue
+                raise RootRepresentationError(
+                    "cannot represent guided root: "
+                    f"polarization={polarization} parity={parity} order={order} "
+                    f"cutoff={cutoff!r} V={v!r}; no binary64 interior u exists"
+                )
 
             def equation(u: float) -> float:
                 return _characteristic(
                     u,
                     v=v,
                     parity=parity,
                     interface_factor=interface_factor,
                 )
 
             solver_xtol = max(np.finfo(float).tiny, tolerance * 0.01)
@@ -488,11 +496,10 @@ def require_numerical_agreement(
     threshold = _positive_finite(tolerance, "tolerance")
     if not math.isfinite(target) or not numerical_modes:
         raise ValueError("analytic target and numerical modes must be finite and nonempty")
     numerical_n_eff = max(float(mode["n_eff"]) for mode in numerical_modes)
     discrepancy = abs(numerical_n_eff - target)
     decision = GateDecision(
         "analytic_numeric_neff", discrepancy, "<", threshold, discrepancy < threshold
     )
     require_all_gates((decision,))
     return decision
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-3-before\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\test_slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"
index a61bd1f..7e4180c 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\test_slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"	
@@ -185,20 +185,52 @@ class SlabAnalyticTest(TestCase):
                 self.assertGreater(mode.machine_residual_floor, 0.0)
                 self.assertEqual(
                     mode.effective_residual_tolerance,
                     max(self.ROOT_TOLERANCE, mode.machine_residual_floor),
                 )
                 self.assertLessEqual(
                     mode.characteristic_residual,
                     mode.effective_residual_tolerance,
                 )
 
+    def test_one_ulp_above_cutoff_raises_instead_of_dropping_branch(self):
+        # Break caught: left=nextafter(cutoff,+inf) equalling right=V and the
+        # enumerator silently continuing despite the continuous branch.
+        order = 45
+        cutoff = order * math.pi / 2
+
+        def half_width_for_v(v: float) -> float:
+            return (
+                v
+                * self.WAVELENGTH_UM
+                / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
+            )
+
+        at_cutoff = self.modes(a_um=half_width_for_v(cutoff))
+        self.assertNotIn(order, [mode.order for mode in at_cutoff])
+
+        represented_v = math.nextafter(cutoff, math.inf)
+        a_um = half_width_for_v(represented_v)
+        self.assertEqual(self.modes_v(a_um), represented_v)
+        with self.assertRaisesRegex(RuntimeError, "binary64 interior") as caught:
+            self.modes(a_um=a_um)
+        self.assertEqual(type(caught.exception).__name__, "RootRepresentationError")
+        message = str(caught.exception)
+        for required in (
+            "polarization=TE",
+            "parity=odd",
+            f"order={order}",
+            f"cutoff={cutoff!r}",
+            f"V={represented_v!r}",
+        ):
+            self.assertIn(required, message)
+
     def test_returned_root_validation_rejects_pair_outside_effective_tolerance(self):
         # Break caught: computing residual diagnostics for reporting but never
         # enforcing them before a mode is emitted.
         with self.assertRaisesRegex(RuntimeError, "returned root residual"):
             slab_analytic._validate_returned_root(
                 u=0.8,
                 w=10.0,
                 parity="even",
                 interface_factor=1.0,
                 requested_root_tolerance=self.ROOT_TOLERANCE,
@@ -350,11 +382,10 @@ class IndependentSlabCheckTest(TestCase):
         # changing serialized scientific values between identical runs.
         first = tuple(numerical_slab_modes_1d(self.parameters()))
         second = tuple(numerical_slab_modes_1d(self.parameters()))
         self.assertEqual(first, second)
 
 
 if __name__ == "__main__":
     import unittest
 
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-3-before\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\task-6-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"
index b7f3f08..93e7322 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-3-before\\task-6-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"	
@@ -729,10 +729,128 @@ generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C02
 
 Self-review specifically checked low-order target stability, higher-parity
 branch retention, pole exclusion, duplicate rejection, both high-order
 parities and polarizations, enforcement failure on a bad pair, and JSON
 publication of the distinct tolerances. The effective floor is intentionally
 local and conservative rather than an empirical order-based constant. Its
 growth at large `u` makes the binary64 conditioning visible; it does not relax
 the requested solve tolerance or hide a solver failure. No protected file or
 real artifact was edited, restored, or published.
 
+## Controller Fix Round 3
+
+### Exact-boundary RED
+
+`test_one_ulp_above_cutoff_raises_instead_of_dropping_branch` fixes order 45
+and checks the two distinct binary64 cases:
+
+- at `V=cutoff`, no order-45 branch exists and the last TE order remains 44;
+- at `V=nextafter(cutoff,+inf)`, the continuous branch exists but no binary64
+  `u` lies strictly between the cutoff and `V`, so enumeration must raise a
+  deterministic representation exception rather than return or omit a mode.
+
+Before the implementation change, the second case was silently skipped:
+
+```text
+AssertionError: RuntimeError not raised
+Ran 1 test in 0.014s
+FAILED (failures=1)
+TASK6_FIX3_RED_EXIT_CODE=1
+```
+
+The exact boundary values were:
+
+```text
+order       45
+parity      odd
+cutoff      70.68583470577035  (0x1.1abe4b73fefb5p+6)
+V           70.68583470577036  (0x1.1abe4b73fefb6p+6)
+V relation  nextafter(cutoff, +inf)
+```
+
+### Deterministic representation failure
+
+`RootRepresentationError`, a `RuntimeError` subclass, now identifies the case
+where `cutoff < V` but `nextafter(cutoff,+inf) >= V`. The check occurs before
+any root solve or `SlabMode` construction, so it cannot serialize a fabricated
+root. It replaces only the former silent `continue`; the earlier
+`if not cutoff < V: continue` remains unchanged for the ordinary no-branch
+case.
+
+The exact emitted exception is:
+
+```text
+RootRepresentationError:
+cannot represent guided root: polarization=TE parity=odd order=45 cutoff=70.68583470577035 V=70.68583470577036; no binary64 interior u exists
+```
+
+This supplies polarization, parity, order, cutoff, and `V` in deterministic
+branch order. The Round 2 order-45/order-200 represented-root test remains
+GREEN, including its per-mode requested/effective residual contract.
+
+### GREEN and full verification
+
+Targeted GREEN:
+
+```text
+exact one-ULP representation case                         ok
+order-45/order-200 returned-float residual contract       ok
+representable 3*pi/2 + 5e-12 cutoff-adjacent branches     ok
+Ran 3 tests in 0.029s
+OK
+TASK6_FIX3_TARGETED_EXIT_CODE=0
+```
+
+Fresh focused analytic suite:
+
+```text
+test_slab_analytic.py: Ran 13 tests in 0.118s — OK
+TASK6_FIX3_ANALYTIC_EXIT_CODE=0
+```
+
+Fresh complete Notes 7 discovery:
+
+```text
+python -m unittest discover -s experiments -p test*.py -v
+Ran 110 tests in 6.070s
+OK
+TASK6_FIX3_FULL_EXIT_CODE=0
+```
+
+`py_compile` returned exit code `0` for the changed implementation and test
+modules.
+
+### Files, prior diff inventory, and protection
+
+Round 3 changed only:
+
+```text
+experiments/ch01_single_waveguide/slab/slab_analytic.py
+experiments/ch01_single_waveguide/slab/test_slab_analytic.py
+experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
+```
+
+The Round 2 file inventory above intentionally and accurately includes
+`experiments/ch01_single_waveguide/slab/test_run_1b.py`: that prior change added
+the persisted residual-contract field assertion. Round 3 made no further
+driver-test change.
+
+Protected state remains unchanged:
+
+```text
+baseline status            planned
+baseline SHA-256           FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5
+real slab asset inventory  README.md, 178 bytes
+Task 6 temporary dirs      0
+
+notes.md                   55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
+notes_experiment.md        AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
+generate_1a_figures.py     7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
+1a_results.json            C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
+```
+
+Self-review found no alternate silent path at this boundary: `V<=cutoff`
+continues as a physical no-branch condition, exactly one-ULP positive width
+raises, wider representable branches solve and receive the Round 2 residual
+validation, and a failed enumeration returns no mode record for the
+unrepresentable branch. The spectrum fix and all protected state are
+unchanged.

```

## Supplemental prior Round-2 driver-test diff omitted from the prior package

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\test_run_1b.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\test_run_1b.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_run_1b.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_run_1b.py"
index d72e658..031e0cb 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_run_1b.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_run_1b.py"	
@@ -63,20 +63,28 @@ class Run1BTest(TestCase):
             ledger = persisted["source"]["probability_ledger"]
             self.assertAlmostEqual(
                 ledger["guided_probability"] + ledger["radiation_or_unrepresented_probability"],
                 1.0,
                 delta=1e-12,
             )
             spectral = persisted["source"]["spectral_response"]
             self.assertIn("source_spectral_amplitude", spectral)
             self.assertIn("modal_spectral_amplitude", spectral)
             self.assertNotIn("fundamental_te_spectral_amplitude", spectral)
+            self.assertTrue(
+                {
+                    "requested_root_tolerance",
+                    "characteristic_residual",
+                    "machine_residual_floor",
+                    "effective_residual_tolerance",
+                }.issubset(persisted["modes"][0])
+            )
             self.assertTrue(all(gate["passed"] for gate in persisted["acceptance"]))
             analytic_names = {
                 "V_target",
                 "te0_u_target",
                 "te0_w_target",
                 "te0_neff_target",
                 "te0_overlap_amplitude_target",
                 "te0_probability_target",
                 "te_interface_continuity",
                 "tm_interface_continuity",
@@ -187,20 +195,48 @@ class Run1BTest(TestCase):
         parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
         parameters["source"]["polarization"]["value"] = "TM"
         with tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task6-params-") as parameter_dir:
             changed_path = Path(parameter_dir) / "parameters.json"
             changed_path.write_text(json.dumps(parameters), encoding="utf-8")
             with self.temporary_output() as directory:
                 with self.assertRaisesRegex(ValueError, "only supports the frozen TE"):
                     run_1b.run(changed_path, Path(directory), profile="test")
                 self.assertEqual(list(Path(directory).iterdir()), [])
 
+    def test_production_spectral_envelope_uses_frozen_sigma_omega_convention(self):
+        # Break caught: treating sigma_omega/omega0=1e-3 as a full width and
+        # substituting half of it into a different Gaussian exponent.
+        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
+        values = run_1b._baseline_values(parameters)
+        modes = tuple(
+            run_1b.enumerate_slab_modes(
+                a_um=values["a_um"],
+                n_core=values["n_core"],
+                n_clad=values["n_clad"],
+                wavelength_um=values["wavelength_um"],
+                root_tolerance=values["root_tolerance"],
+            )
+        )
+        x_um = run_1b._coordinate_grid(values["domain_um"], 0.01)
+        spectral, arrays = run_1b._spectral_response(
+            modes, x_um, values, profile="production", sample_count=9
+        )
+        source = np.asarray(spectral["source_spectral_amplitude"], dtype=complex)
+        relative_amplitude = abs(source[-1] / source[len(source) // 2])
+        self.assertAlmostEqual(relative_amplitude, 0.9394130628, delta=1e-10)
+        overlaps = np.asarray(spectral["overlap_amplitude_c_m"], dtype=complex)
+        modal = np.asarray(spectral["modal_spectral_amplitude"], dtype=complex)
+        np.testing.assert_allclose(modal, overlaps * source, rtol=0.0, atol=1e-15)
+        np.testing.assert_allclose(
+            arrays["modal_spectral_amplitude"], modal, rtol=0.0, atol=0.0
+        )
+
     def test_failed_gate_publishes_nothing_and_preserves_prior_temporary_set(self):
         # Break caught: replacing any prior accepted/test bytes before every
         # scientific gate has passed.
         with self.temporary_output() as directory:
             output = Path(directory)
             run_1b.run(PARAMETERS_PATH, output, profile="test")
             prior_record = json.loads(
                 (output / "1b_results.json").read_text(encoding="utf-8")
             )
             prior_record["status"] = "accepted"
@@ -253,11 +289,10 @@ class Run1BTest(TestCase):
         self.assertEqual(before, after)
         self.assertEqual(set(after), {"README.md"})
         parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
         self.assertEqual(parameters["status"], "planned")
 
 
 if __name__ == "__main__":
     import unittest
 
     unittest.main()
-

```
