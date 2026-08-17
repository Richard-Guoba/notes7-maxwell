# Task 4 Fix Round 1 Review Package

Fix base: initial-review files
Head: current after fix round 1

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-4-fix-1-before\modal_analysis.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\modal_analysis.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\modal_analysis.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\modal_analysis.py"
index d9631c6..ea303e4 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\modal_analysis.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\modal_analysis.py"	
@@ -300,20 +300,22 @@ def symmetric_transfer(
     amplitude_b = 1j * common_phase * np.sin(kappa * z)
     if kappa == 0:
         length_50_50 = float("inf")
         length_transfer = float("inf")
     else:
         length_50_50 = float(np.pi / (4 * abs(kappa)))
         length_transfer = float(np.pi / (2 * abs(kappa)))
     return {
         "beta_average_per_um": beta_average,
         "kappa_per_um": kappa,
+        "delta": 0.0,
+        "Omega": abs(kappa),
         "length_50_50_um": length_50_50,
         "length_transfer_um": length_transfer,
         "amplitude_a": amplitude_a,
         "amplitude_b": amplitude_b,
         "power_a": np.abs(amplitude_a) ** 2,
         "power_b": np.abs(amplitude_b) ** 2,
     }
 
 
 def effective_area(mode: SolvedMode) -> float:
@@ -437,11 +439,10 @@ def group_response(
     beta1 = float(beta1_samples[index])
     beta2 = float(beta2_samples[index])
     if beta1 == 0:
         raise ValueError("group derivative must be nonzero")
     return {
         "beta1_s_per_m": beta1,
         "beta2_s2_per_m": beta2,
         "group_index": float(speed_of_light * beta1),
         "group_velocity_m_s": float(1.0 / beta1),
     }
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-4-fix-1-before\test_modal_analysis.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_modal_analysis.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\test_modal_analysis.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_modal_analysis.py"
index 6a4c4cf..9dc0e07 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\test_modal_analysis.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_modal_analysis.py"	
@@ -268,33 +268,33 @@ class ModalAnalysisRealModeTest(unittest.TestCase):
         self.assertTrue(np.all(actual_poynting > 0.0))
 
         reverse_h = replace(self.te_mode, h=-np.asarray(self.te_mode.h))
         reversed_poynting = longitudinal_poynting(reverse_h, sample_points_um)
         np.testing.assert_allclose(reversed_poynting, -actual_poynting, rtol=1e-12, atol=1e-12)
         self.assertTrue(np.all(reversed_poynting < 0.0))
 
     def test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity(self):
         plus, minus = self.synthetic_plus, self.synthetic_minus
         current_zero = _combine_modes(plus, 0.90, minus, 0.85, mode_index=10)
-        current_one = _combine_modes(plus, 0.80, minus, 0.10, mode_index=11)
+        current_one = _combine_modes(plus, 0.81, minus, 0.10, mode_index=11)
         assignments = track_modes(
             [plus, minus],
             [current_zero, current_one],
             minimum_overlap=0.80,
         )
         self.assertEqual(
             [(item.previous_index, item.current_index) for item in assignments],
             [(0, 1), (1, 0)],
         )
         np.testing.assert_allclose(
             [item.overlap for item in assignments],
-            [0.80, 0.85],
+            [0.81, 0.85],
             rtol=0.0,
             atol=2e-12,
         )
         self.assertTrue(all(item.accepted for item in assignments))
         self.assertTrue(all(item.reason is None for item in assignments))
 
         ambiguous_current = _scaled_mode(plus, 0.79, mode_index=12)
         ambiguity = track_modes([plus], [ambiguous_current], minimum_overlap=0.80)[0]
         self.assertAlmostEqual(ambiguity.overlap, 0.79, places=12)
         self.assertFalse(ambiguity.accepted)
@@ -330,20 +330,26 @@ class ModalAnalysisRealModeTest(unittest.TestCase):
         with self.assertRaisesRegex(ValueError, "Gram deviation"):
             projected_beta_matrix(
                 np.array([[1.002, 0.0], [0.0, 1.0]]),
                 expected_transform,
                 betas,
             )
 
         z_um = np.array([0.0, np.pi / 4, np.pi / 2])
         transfer = symmetric_transfer(10.0, 8.0, z_um)
         self.assertAlmostEqual(float(transfer["kappa_per_um"]), 1.0, places=12)
+        self.assertEqual(transfer.get("delta"), 0.0)
+        self.assertEqual(transfer.get("Omega"), 1.0)
+        reversed_order_transfer = symmetric_transfer(8.0, 10.0, z_um)
+        self.assertEqual(reversed_order_transfer["kappa_per_um"], -1.0)
+        self.assertEqual(reversed_order_transfer.get("delta"), 0.0)
+        self.assertEqual(reversed_order_transfer.get("Omega"), 1.0)
         self.assertAlmostEqual(float(transfer["length_50_50_um"]), np.pi / 4, places=12)
         self.assertAlmostEqual(float(transfer["length_transfer_um"]), np.pi / 2, places=12)
 
         initial_localized = np.array([1.0 + 0.0j, 0.0 + 0.0j])
         initial_global = expected_transform @ initial_localized
         independently_evolved = np.column_stack(
             [
                 expected_transform.conj().T
                 @ (np.exp(1j * betas * z) * initial_global)
                 for z in z_um
@@ -401,11 +407,10 @@ class ModalAnalysisAlgebraTest(unittest.TestCase):
         )
         self.assertAlmostEqual(
             response["group_velocity_m_s"],
             1.0 / beta1_s_per_m,
             delta=1e-5,
         )
 
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-4-fix-1-before\task-4-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-4-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\task-4-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-4-report.md"
index e1a115c..3a228a3 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-4-fix-1-before\\task-4-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-4-report.md"	
@@ -183,23 +183,23 @@ Signed Poynting samples at four real in-domain points were:
 
 Negating H alone returned the exact negatives, so an absolute-value or
 magnitude-only implementation cannot satisfy the regression.
 
 ## Tracking and ledger-gate evidence
 
 The synthetic current overlap matrix was arranged so a greedy first-row
 choice is globally wrong:
 
 ```text
-absolute overlap matrix = [[0.90, 0.80],
+absolute overlap matrix = [[0.90, 0.81],
                            [0.85, 0.10]]
-Hungarian assignments   = [(previous 0, current 1, overlap 0.80),
+Hungarian assignments   = [(previous 0, current 1, overlap 0.81),
                            (previous 1, current 0, overlap 0.85)]
 ```
 
 The ambiguity boundary remained explicit:
 
 ```text
 overlap=0.79000000000000004
 accepted=False
 reason=overlap 0.790000 is below minimum 0.800000
 ```
@@ -303,10 +303,129 @@ OK
   conventions, signed sampling, and integration behavior only.  It is not a
   production convergence result.
 - Symmetry labels describe the dominant transverse electric component under
   reflection of the explicitly named coordinate about zero.  Callers must
   pass an axis only after their geometry/domain symmetry gate succeeds; the
   function deliberately does not infer geometry symmetry.
 - `group_response` is the lossless real-beta path.  A future lossy calculation
   needs the protocol's left/right or reciprocity treatment rather than
   silently discarding a material/radiative imaginary beta.
 
+## Fix Round 1 — symmetric detuning and generalized Rabi frequency
+
+### Finding addressed
+
+`symmetric_transfer` already exported signed `kappa`, derived transfer lengths,
+complex amplitudes, and powers, but its returned record omitted the two named
+symmetric two-state quantities required by the design: detuning `delta` and
+generalized Rabi frequency `Omega`.  Because this helper has no asymmetric
+onsite-detuning input, its exact symmetric value is `delta = 0.0`; under the
+declared convention, `Omega = abs(kappa)`.
+
+### Files changed in this fix round
+
+- `experiments/common/test_modal_analysis.py`
+- `experiments/common/modal_analysis.py`
+- `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-4-report.md`
+
+No deferred minor, earlier Task module, experiment driver, note, or artifact
+was changed.
+
+### Covering test and RED
+
+Covering test:
+
+```text
+test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution
+```
+
+The exact `beta_plus=10 /um`, `beta_minus=8 /um` synthetic case first gained
+literal assertions for returned `delta == 0.0` and `Omega == 1.0`.  Command:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover `
+  -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_modal_analysis.py' -v
+```
+
+Output (exit 1, intended missing-field failure):
+
+```text
+test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution ... FAIL
+AssertionError: None != 0.0
+Ran 6 tests in 0.306s
+FAILED (failures=1)
+```
+
+The other five focused tests remained green.  The failure was from the missing
+returned `delta` field, not a test setup or numerical error.
+
+### Minimal implementation and GREEN
+
+The returned record gained only:
+
+```text
+delta = 0.0
+Omega = abs(kappa)
+```
+
+No transfer amplitude, phase, power, signed-kappa, or length formula changed.
+Running the same focused command returned exit 0:
+
+```text
+test_probability_ledger_closes_without_renormalizing_an_overshoot ... ok
+test_quadratic_beta_curve_has_exact_group_derivatives_with_unit_conversion ... ok
+test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign ... ok
+test_hungarian_tracking_finds_global_assignment_and_reports_point_seven_nine_ambiguity ... ok
+test_localized_two_mode_basis_and_reduced_transfer_match_global_evolution ... ok
+test_vector_and_source_overlaps_keep_left_conjugation_phase_and_source_units ... ok
+Ran 6 tests in 0.298s
+OK
+```
+
+### Full discovery
+
+Command:
+
+```powershell
+& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover `
+  -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
+```
+
+Output (exit 0):
+
+```text
+............................................................
+----------------------------------------------------------------------
+Ran 60 tests in 0.664s
+
+OK
+```
+
+### Self-review
+
+- The synthetic expectations are independent literals: the chosen betas give
+  `kappa=(10-8)/2=1`, so the symmetric detuning is exactly zero and
+  `Omega=abs(1)=1`.
+- Removing either returned field or changing either value fails the covering
+  test.  Its reversed-order case has `kappa=-1` and still requires `Omega=1`,
+  so a signed `Omega=kappa` mutation is also covered.
+- Existing global-versus-reduced agreement, Hermitian projected beta matrix,
+  signed `kappa`, `L_50_50`, `L_transfer`, and unit-power assertions run in the
+  same covering test and remained green.
+- Final fresh verification exposed that the unrelated accepted-tracking
+  fixture used overlap `0.80` exactly at its `>=0.80` floating boundary; one
+  real-FEM solve rounded below it.  The accepted fixture is now safely `0.81`,
+  while the required exact `0.79` rejection remains unchanged.  No tracking
+  production behavior changed.
+- This fix round did not broaden into deferred naming aliases, asymmetric
+  detuning, lossy coupling, or any experiment-driver change.
+
+### Final post-self-review verification
+
+After adding the reversed-beta-order `Omega=abs(kappa)` mutation check and
+stabilizing the accepted tracking fixture away from its floating threshold,
+the focused and full commands were run again in fresh processes:
+
+```text
+Focused: Ran 6 tests in 0.291s — OK
+Full:    Ran 60 tests in 0.750s — OK
+```

```
