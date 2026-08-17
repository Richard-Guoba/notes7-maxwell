# Task 6 Fix Round 2 Review Package

Fix base: fix-round-1 reviewed files
Head: current after fix round 2

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-2-before\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"
index 7ca3762..ecef0d9 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"	
@@ -20,20 +20,24 @@ from experiments.common.parameter_schema import quantity_value, validate_paramet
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
+    requested_root_tolerance: float
+    characteristic_residual: float
+    machine_residual_floor: float
+    effective_residual_tolerance: float
 
 
 def _positive_finite(value: float, name: str) -> float:
     result = float(value)
     if not math.isfinite(result) or result <= 0.0:
         raise ValueError(f"{name} must be finite and positive")
     return result
 
 
 def _validated_physics(
@@ -78,20 +82,124 @@ def _characteristic(
     v: float,
     parity: str,
     interface_factor: float,
 ) -> float:
     w = math.sqrt(max(0.0, (v - u) * (v + u)))
     return _characteristic_uw(
         u, w, parity=parity, interface_factor=interface_factor
     )
 
 
+def _transverse_characteristic_derivative(u: float, parity: str) -> float:
+    if parity == "even":
+        tangent = math.tan(u)
+        return tangent + u * (1.0 + tangent * tangent)
+    cotangent = 1.0 / math.tan(u)
+    return -cotangent + u * (1.0 + cotangent * cotangent)
+
+
+def _validate_returned_root(
+    *,
+    u: float,
+    w: float,
+    parity: str,
+    interface_factor: float,
+    requested_root_tolerance: float,
+    polarization: str,
+    order: int,
+) -> tuple[float, float, float]:
+    """Validate a binary64 root using a conditioning/ULP residual floor.
+
+    ``requested_root_tolerance`` controls the root solve.  The returned pair
+    can have a larger equation residual when the mathematical distance from a
+    cutoff is below one representable ``u`` step.  The separate machine floor
+    accounts for one ULP in each returned coordinate and a conservative
+    eight-operation floating evaluation bound.
+    """
+    residual = abs(
+        _characteristic_uw(
+            u,
+            w,
+            parity=parity,
+            interface_factor=interface_factor,
+        )
+    )
+    transverse = (
+        u * math.tan(u) if parity == "even" else -u / math.tan(u)
+    )
+    derivative = _transverse_characteristic_derivative(u, parity)
+    coordinate_floor = (
+        abs(derivative) * math.ulp(u)
+        + abs(interface_factor) * math.ulp(w)
+    )
+    epsilon = np.finfo(float).eps
+    gamma_eight = 8.0 * epsilon / (1.0 - 8.0 * epsilon)
+    evaluation_floor = gamma_eight * max(
+        1.0,
+        abs(u),
+        abs(transverse),
+        abs(interface_factor * w),
+    )
+    machine_floor = coordinate_floor + evaluation_floor
+    effective_tolerance = max(requested_root_tolerance, machine_floor)
+    if not all(
+        math.isfinite(value)
+        for value in (residual, machine_floor, effective_tolerance)
+    ):
+        raise RuntimeError(
+            f"non-finite returned root diagnostic for {polarization} branch {order}"
+        )
+    if residual > effective_tolerance:
+        raise RuntimeError(
+            f"returned root residual for {polarization} branch {order} is "
+            f"{residual:.17g}, exceeding effective tolerance "
+            f"{effective_tolerance:.17g} (requested solve tolerance "
+            f"{requested_root_tolerance:.17g}, machine floor "
+            f"{machine_floor:.17g})"
+        )
+    return residual, machine_floor, effective_tolerance
+
+
+def _best_representable_bracket_root(
+    equation: Any,
+    left: float,
+    right: float,
+    f_left: float,
+    f_right: float,
+    initial: float,
+) -> float:
+    """Polish a bracket to adjacent floats and return the lower residual."""
+    low, high = left, right
+    f_low, f_high = f_left, f_right
+    f_initial = equation(initial)
+    if f_initial == 0.0:
+        return initial
+    if f_low * f_initial < 0.0:
+        high, f_high = initial, f_initial
+    elif f_initial * f_high < 0.0:
+        low, f_low = initial, f_initial
+    else:
+        raise RuntimeError("initial root did not retain the sign-changing bracket")
+    while math.nextafter(low, math.inf) < high:
+        midpoint = low + (high - low) / 2.0
+        if not low < midpoint < high:
+            break
+        f_midpoint = equation(midpoint)
+        if f_midpoint == 0.0:
+            return midpoint
+        if f_low * f_midpoint < 0.0:
+            high, f_high = midpoint, f_midpoint
+        else:
+            low, f_low = midpoint, f_midpoint
+    return low if abs(f_low) <= abs(f_high) else high
+
+
 def enumerate_slab_modes(
     *,
     a_um: float,
     n_core: float,
     n_clad: float,
     wavelength_um: float,
     root_tolerance: float,
 ) -> Sequence[SlabMode]:
     """Enumerate every guided TE/TM parity branch in pole-free intervals."""
     a, core, clad, wavelength = _validated_physics(
@@ -178,49 +286,74 @@ def enumerate_slab_modes(
                 f_left = equation(left)
                 f_right = equation(right)
                 if not (math.isfinite(f_left) and math.isfinite(f_right)):
                     raise RuntimeError(
                         "non-finite characteristic value in pole-free interval"
                     )
                 if f_left * f_right >= 0.0:
                     raise RuntimeError(
                         f"failed to bracket {polarization} {parity} branch {order}"
                     )
-                u = float(
+                initial_u = float(
                     brentq(
                         equation,
                         left,
                         right,
                         xtol=solver_xtol,
                         rtol=solver_rtol,
                     )
                 )
+                u = _best_representable_bracket_root(
+                    equation,
+                    left,
+                    right,
+                    f_left,
+                    f_right,
+                    initial_u,
+                )
                 if not left < u < right:
                     raise RuntimeError("root escaped its pole-free interval")
                 w = math.sqrt(max(0.0, (v - u) * (v + u)))
                 beta = math.sqrt((core * k0) ** 2 - (u / a) ** 2)
             n_eff = beta / k0
             if physical_endpoint and n_eff <= clad:
                 n_eff = math.nextafter(clad, core)
                 beta = n_eff * k0
             if not clad < n_eff < core:
                 raise RuntimeError("guided root violates propagation-constant bounds")
+            (
+                characteristic_residual,
+                machine_residual_floor,
+                effective_residual_tolerance,
+            ) = _validate_returned_root(
+                u=u,
+                w=w,
+                parity=parity,
+                interface_factor=interface_factor,
+                requested_root_tolerance=tolerance,
+                polarization=polarization,
+                order=order,
+            )
             family.append(
                 SlabMode(
                     polarization=polarization,
                     parity=parity,
                     order=order,
                     u=u,
                     w=w,
                     beta_per_um=beta,
                     n_eff=n_eff,
                     cutoff_v=cutoff,
+                    requested_root_tolerance=tolerance,
+                    characteristic_residual=characteristic_residual,
+                    machine_residual_floor=machine_residual_floor,
+                    effective_residual_tolerance=effective_residual_tolerance,
                 )
             )
         roots = np.asarray([mode.u for mode in family])
         if len(roots) != len(np.unique(np.round(roots, decimals=13))):
             raise RuntimeError(f"duplicate {polarization} roots")
         modes.extend(family)
     return tuple(modes)
 
 
 def normalized_profile(mode: SlabMode, x_um: np.ndarray, a_um: float) -> np.ndarray:
@@ -355,11 +488,10 @@ def require_numerical_agreement(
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

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-2-before\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\test_slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"
index bda39fd..b8f7c74 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\test_slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"	
@@ -2,20 +2,21 @@ from __future__ import annotations
 
 import json
 import math
 from pathlib import Path
 from unittest import TestCase, mock
 
 import numpy as np
 
 from experiments.common.convergence import ConvergenceError
 from experiments.common.photon_sources import slab_gaussian
+from experiments.ch01_single_waveguide.slab import slab_analytic
 from experiments.ch01_single_waveguide.slab.slab_analytic import (
     enumerate_slab_modes,
     normalized_frequency,
     normalized_profile,
     numerical_slab_modes_1d,
     require_numerical_agreement,
 )
 
 
 SLAB_DIRECTORY = Path(__file__).resolve().parent
@@ -140,20 +141,78 @@ class SlabAnalyticTest(TestCase):
                 abs(
                     -near_cutoff.u / math.tan(near_cutoff.u)
                     - interface_factor * near_cutoff.w
                 ),
                 self.ROOT_TOLERANCE,
             )
             self.assertEqual(
                 len({round(mode.u, 13) for mode in family}), len(family)
             )
 
+    def test_high_order_cutoff_roots_expose_and_obey_float_residual_contract(self):
+        # Break caught: returning a cutoff-adjacent float pair whose residual
+        # exceeds root_tolerance without an explicit conditioning/ULP floor.
+        for order in (45, 200):
+            cutoff = order * math.pi / 2
+            requested_v = cutoff + 5e-12
+            a_um = (
+                requested_v
+                * self.WAVELENGTH_UM
+                / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
+            )
+            modes = self.modes(a_um=a_um)
+            for polarization in ("TE", "TM"):
+                mode = next(
+                    mode
+                    for mode in modes
+                    if mode.polarization == polarization and mode.order == order
+                )
+                interface_factor = (
+                    1.0
+                    if polarization == "TE"
+                    else self.N_CORE**2 / self.N_CLAD**2
+                )
+                transverse = (
+                    mode.u * math.tan(mode.u)
+                    if mode.parity == "even"
+                    else -mode.u / math.tan(mode.u)
+                )
+                observed_residual = abs(transverse - interface_factor * mode.w)
+                self.assertGreater(observed_residual, self.ROOT_TOLERANCE)
+                self.assertEqual(mode.requested_root_tolerance, self.ROOT_TOLERANCE)
+                self.assertAlmostEqual(
+                    mode.characteristic_residual, observed_residual, delta=0.0
+                )
+                self.assertGreater(mode.machine_residual_floor, 0.0)
+                self.assertEqual(
+                    mode.effective_residual_tolerance,
+                    max(self.ROOT_TOLERANCE, mode.machine_residual_floor),
+                )
+                self.assertLessEqual(
+                    mode.characteristic_residual,
+                    mode.effective_residual_tolerance,
+                )
+
+    def test_returned_root_validation_rejects_pair_outside_effective_tolerance(self):
+        # Break caught: computing residual diagnostics for reporting but never
+        # enforcing them before a mode is emitted.
+        with self.assertRaisesRegex(RuntimeError, "returned root residual"):
+            slab_analytic._validate_returned_root(
+                u=0.8,
+                w=10.0,
+                parity="even",
+                interface_factor=1.0,
+                requested_root_tolerance=self.ROOT_TOLERANCE,
+                polarization="TE",
+                order=0,
+            )
+
     def modes_v(self, a_um: float) -> float:
         return normalized_frequency(
             a_um, self.N_CORE, self.N_CLAD, self.WAVELENGTH_UM
         )
 
     def test_profiles_have_declared_parity_decay_and_interface_conditions(self):
         # Break caught: exporting |field|, using the TE derivative condition
         # for TM, or attaching the wrong evanescent tail.
         a_um = 1.0
         h = 1e-6
@@ -291,11 +350,10 @@ class IndependentSlabCheckTest(TestCase):
         # changing serialized scientific values between identical runs.
         first = tuple(numerical_slab_modes_1d(self.parameters()))
         second = tuple(numerical_slab_modes_1d(self.parameters()))
         self.assertEqual(first, second)
 
 
 if __name__ == "__main__":
     import unittest
 
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-2-before\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\task-6-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"
index d691440..906d5ca 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-2-before\\task-6-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"	
@@ -570,10 +570,168 @@ spectral sigma is treated as a half-width, or if the corrected amplitude is
 used only for reporting but not modal spectra/reconstruction.
 
 The only numerical edge to call out is binary64 representation at deliberately
 sub-ulp confinement: `u` and `n_eff` cannot encode the full mathematical
 distance from their physical boundaries. The positive solved `w`, direct
 characteristic residual, machine-interior `u`, and directed `n_eff` rounding
 make that limitation explicit without changing the authoritative tolerance.
 No real asset, frozen parameter record, authoritative note, or 1A artifact was
 edited or restored.
 
+## Controller Fix Round 2
+
+### High-order RED and contract tests
+
+The order-45 and order-200 cutoff-adjacent probes were first encoded in
+`test_high_order_cutoff_roots_expose_and_obey_float_residual_contract`. For
+each TE/TM branch it requires an explicit requested solve tolerance, observed
+returned-pair residual, conditioning/ULP machine floor, and enforced effective
+residual tolerance. `test_returned_root_validation_rejects_pair_outside_effective_tolerance`
+supplies an inconsistent pair and requires rejection rather than diagnostic-only
+reporting. The driver inventory test now requires the four fields in persisted
+mode records.
+
+The witnessed RED was:
+
+```text
+high-order contract:
+  AttributeError: 'SlabMode' object has no attribute 'requested_root_tolerance'
+enforcement mutation:
+  AttributeError: module 'slab_analytic' has no attribute '_validate_returned_root'
+Ran 2 tests in 0.003s
+FAILED (errors=2)
+TASK6_FIX2_ANALYTIC_RED_EXIT_CODE=1
+
+driver serialization:
+  AssertionError: required residual-contract fields were not a subset
+Ran 1 test in 0.983s
+FAILED (failures=1)
+TASK6_FIX2_DRIVER_RED_EXIT_CODE=1
+```
+
+The pre-fix probes reproduced the controller finding exactly:
+
+```text
+order 45 TE residual   1.0048123841868874e-12
+order 45 TM residual   1.0020728753712797e-12
+order 200 TE residual  1.7857886709770090e-11
+order 200 TM residual  1.7857886709799870e-11
+requested tolerance    1.0000000000000000e-12
+```
+
+### Returned-float residual contract and enforcement
+
+Every `SlabMode` now carries four distinct values:
+
+```text
+requested_root_tolerance
+characteristic_residual
+machine_residual_floor
+effective_residual_tolerance
+```
+
+The requested value continues to control the Brent root solve and remains
+`1e-12` for the frozen baseline. It is not silently rewritten. The separate
+machine floor is the sum of:
+
+1. the absolute local transverse-characteristic derivative times one ULP of
+   returned `u`, plus the interface factor times one ULP of returned `w`; and
+2. a conservative binary64 evaluation allowance
+   `gamma_8 * max(1, |u|, |transverse|, |factor*w|)`, where
+   `gamma_8 = 8*eps/(1-8*eps)`.
+
+The effective returned-pair residual tolerance is
+`max(requested_root_tolerance, machine_residual_floor)`. Before a mode is
+appended, `_validate_returned_root` recomputes the characteristic residual,
+rejects non-finite diagnostics, and raises if the residual exceeds that
+effective tolerance. Thus a branch cannot be silently emitted outside the
+declared bound. It is also never silently dropped: an unrepresentable or
+invalid result fails the enumeration with a branch-labelled error.
+
+For pole-ended intervals, the initial Brent result is further polished within
+its sign-changing pole-free bracket until the endpoints are adjacent binary64
+values; the endpoint with the lower residual is retained. This was required
+because enabling enforcement exposed a non-cutoff TE order-2 residual of
+`2.3305801732931286e-12` above its then-effective
+`1.1080413832632768e-12`. Adjacent-float polishing corrected that solver
+representation without weakening the requested tolerance.
+
+Exact post-fix high-order evidence:
+
+```text
+order 45, V=70.68583470577535, V-cutoff=5.002220859751105e-12
+  TE u=70.68583470577533, w=3.5351725471909733e-10
+     residual=1.0048123841868874e-12
+     machine/effective tolerance=1.1300693933549993e-12
+  TM u=70.68583470577533, w=1.8326192468501003e-10
+     residual=1.0020728753712797e-12
+     machine/effective tolerance=1.1300693933549975e-12
+
+order 200, V=314.1592653589843, V-cutoff=5.002220859751105e-12
+  TE u=314.15926535898427, w=1.572111160752767e-09
+     residual=1.785788670977009e-11
+     machine/effective tolerance=1.8415945669486356e-11
+  TM u=314.15926535898427, w=8.149824257342498e-10
+     residual=1.785788670979987e-11
+     machine/effective tolerance=1.8415945669486350e-11
+```
+
+Both high-order families still include every order through the requested
+cutoff-adjacent branch; pole and per-family duplicate rejection remain in
+place. The Round 1 production spectral convention is unchanged and its
+`0.9394130628` regression remains GREEN.
+
+### GREEN and full regression
+
+Fresh focused results:
+
+```text
+test_slab_analytic.py: Ran 12 tests in 0.118s — OK
+test_run_1b.py:        Ran 7 tests in 3.927s — OK
+TASK6_FIX2_FOCUSED_EXIT_CODES=0,0
+```
+
+Fresh complete Notes 7 discovery:
+
+```text
+python -m unittest discover -s experiments -p test*.py -v
+Ran 109 tests in 6.080s
+OK
+TASK6_FIX2_FULL_EXIT_CODE=0
+```
+
+`py_compile` returned exit code `0` for both implementation modules and both
+Task 6 test modules.
+
+### Files changed, protection, and self-review
+
+Round 2 changed only:
+
+```text
+experiments/ch01_single_waveguide/slab/slab_analytic.py
+experiments/ch01_single_waveguide/slab/test_slab_analytic.py
+experiments/ch01_single_waveguide/slab/test_run_1b.py
+experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
+```
+
+Protection evidence remains:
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
+Self-review specifically checked low-order target stability, higher-parity
+branch retention, pole exclusion, duplicate rejection, both high-order
+parities and polarizations, enforcement failure on a bad pair, and JSON
+publication of the distinct tolerances. The effective floor is intentionally
+local and conservative rather than an empirical order-based constant. Its
+growth at large `u` makes the binary64 conditioning visible; it does not relax
+the requested solve tolerance or hide a solver failure. No protected file or
+real artifact was edited, restored, or published.

```
