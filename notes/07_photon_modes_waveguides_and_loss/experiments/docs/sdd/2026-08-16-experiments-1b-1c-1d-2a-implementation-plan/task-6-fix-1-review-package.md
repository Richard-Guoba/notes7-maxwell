# Task 6 Fix Round 1 Review Package

Fix base: controller initial-review files
Head: current after fix round 1

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"
index 8a2cff3..9ba0a0e 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\slab_analytic.py"	
@@ -57,111 +57,158 @@ def normalized_frequency(
     n_clad: float,
     wavelength_um: float,
 ) -> float:
     """Return ``V = k0 a sqrt(n_core^2 - n_clad^2)``."""
     a, core, clad, wavelength = _validated_physics(
         a_um, n_core, n_clad, wavelength_um
     )
     return float(2.0 * math.pi / wavelength * a * math.sqrt(core**2 - clad**2))
 
 
+def _characteristic_uw(
+    u: float, w: float, *, parity: str, interface_factor: float
+) -> float:
+    if parity == "even":
+        return u * math.tan(u) - interface_factor * w
+    return -u / math.tan(u) - interface_factor * w
+
+
 def _characteristic(
     u: float,
     *,
     v: float,
     parity: str,
     interface_factor: float,
 ) -> float:
-    w = math.sqrt(max(0.0, v * v - u * u))
-    if parity == "even":
-        return u * math.tan(u) - interface_factor * w
-    return -u / math.tan(u) - interface_factor * w
+    w = math.sqrt(max(0.0, (v - u) * (v + u)))
+    return _characteristic_uw(
+        u, w, parity=parity, interface_factor=interface_factor
+    )
 
 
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
         a_um, n_core, n_clad, wavelength_um
     )
     tolerance = _positive_finite(root_tolerance, "root_tolerance")
     v = normalized_frequency(a, core, clad, wavelength)
     k0 = 2.0 * math.pi / wavelength
-    endpoint_offset = max(
-        10.0 * tolerance,
-        64.0 * np.finfo(float).eps * max(1.0, v),
-    )
     modes: list[SlabMode] = []
     branch_count = int(math.floor(2.0 * v / math.pi)) + 1
     for polarization, interface_factor in (
         ("TE", 1.0),
         ("TM", core**2 / clad**2),
     ):
         family: list[SlabMode] = []
         for order in range(branch_count):
             cutoff = order * math.pi / 2.0
             if not cutoff < v:
                 continue
             parity = "even" if order % 2 == 0 else "odd"
             pole_right = cutoff + math.pi / 2.0
             interval_right = min(pole_right, v)
-            left = cutoff + endpoint_offset
+            left = math.nextafter(cutoff, math.inf)
             # u=V is a regular physical cutoff boundary whenever it lies
             # strictly before the next trigonometric pole.  Evaluating it
             # exactly retains roots that approach V just above branch cutoff.
             right = (
-                interval_right - endpoint_offset
+                math.nextafter(interval_right, -math.inf)
                 if pole_right <= v
                 else interval_right
             )
             if not left < right:
                 continue
 
             def equation(u: float) -> float:
                 return _characteristic(
                     u,
                     v=v,
                     parity=parity,
                     interface_factor=interface_factor,
                 )
 
-            f_left = equation(left)
-            f_right = equation(right)
-            if not (math.isfinite(f_left) and math.isfinite(f_right)):
-                raise RuntimeError("non-finite characteristic value in pole-free interval")
-            if f_left * f_right >= 0.0:
-                raise RuntimeError(
-                    f"failed to bracket {polarization} {parity} branch {order}"
+            solver_xtol = max(np.finfo(float).tiny, tolerance * 0.01)
+            solver_rtol = max(tolerance * 0.01, 4.0 * np.finfo(float).eps)
+            physical_endpoint = pole_right > v
+            if physical_endpoint:
+                maximum_w = math.sqrt(max(0.0, (v - left) * (v + left)))
+
+                def equation_w(w_value: float) -> float:
+                    u_value = math.sqrt(max(0.0, (v - w_value) * (v + w_value)))
+                    return _characteristic_uw(
+                        u_value,
+                        w_value,
+                        parity=parity,
+                        interface_factor=interface_factor,
+                    )
+
+                f_zero = equation_w(0.0)
+                f_maximum = equation_w(maximum_w)
+                if not (math.isfinite(f_zero) and math.isfinite(f_maximum)):
+                    raise RuntimeError(
+                        "non-finite characteristic value in pole-free interval"
+                    )
+                if f_zero * f_maximum >= 0.0:
+                    raise RuntimeError(
+                        f"failed to bracket {polarization} {parity} branch {order}"
+                    )
+                w = float(
+                    brentq(
+                        equation_w,
+                        0.0,
+                        maximum_w,
+                        xtol=solver_xtol,
+                        rtol=solver_rtol,
+                    )
                 )
-            u = float(
-                brentq(
-                    equation,
-                    left,
-                    right,
-                    # A near-cutoff root can lie less than the requested
-                    # tolerance below V.  Solve two decimal digits tighter so
-                    # it remains distinguishable from the physical endpoint.
-                    xtol=max(np.finfo(float).tiny, tolerance * 0.01),
-                    rtol=max(tolerance * 0.01, 4.0 * np.finfo(float).eps),
+                u = math.sqrt(max(0.0, (v - w) * (v + w)))
+                if u >= v and w > 0.0:
+                    u = math.nextafter(v, -math.inf)
+                if not left < u <= right or w <= 0.0:
+                    raise RuntimeError("root escaped its pole-free interval")
+                beta = math.sqrt((clad * k0) ** 2 + (w / a) ** 2)
+            else:
+                f_left = equation(left)
+                f_right = equation(right)
+                if not (math.isfinite(f_left) and math.isfinite(f_right)):
+                    raise RuntimeError(
+                        "non-finite characteristic value in pole-free interval"
+                    )
+                if f_left * f_right >= 0.0:
+                    raise RuntimeError(
+                        f"failed to bracket {polarization} {parity} branch {order}"
+                    )
+                u = float(
+                    brentq(
+                        equation,
+                        left,
+                        right,
+                        xtol=solver_xtol,
+                        rtol=solver_rtol,
+                    )
                 )
-            )
-            if not left < u < right:
-                raise RuntimeError("root escaped its pole-free interval")
-            w = math.sqrt(v * v - u * u)
-            beta = math.sqrt((core * k0) ** 2 - (u / a) ** 2)
+                if not left < u < right:
+                    raise RuntimeError("root escaped its pole-free interval")
+                w = math.sqrt(max(0.0, (v - u) * (v + u)))
+                beta = math.sqrt((core * k0) ** 2 - (u / a) ** 2)
             n_eff = beta / k0
+            if physical_endpoint and n_eff <= clad:
+                n_eff = math.nextafter(clad, core)
+                beta = n_eff * k0
             if not clad < n_eff < core:
                 raise RuntimeError("guided root violates propagation-constant bounds")
             family.append(
                 SlabMode(
                     polarization=polarization,
                     parity=parity,
                     order=order,
                     u=u,
                     w=w,
                     beta_per_um=beta,
@@ -308,11 +355,10 @@ def require_numerical_agreement(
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

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\run_1b.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\run_1b.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\run_1b.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\run_1b.py"
index 70af3db..c60857b 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\run_1b.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\run_1b.py"	
@@ -94,20 +94,21 @@ TEST_SWEEPS = {
     "half_width_um": (0.25, 0.20),
     "core_index": (2.00, 1.90),
     "cladding_index": (1.44, 1.42),
     "wavelength_um": (1.55, 1.50),
     "source_width_um": (0.40, 0.30),
     "source_offset_um": (0.0, 0.25),
 }
 PRODUCTION_RELATIVE_FREQUENCIES = np.asarray(
     [-5e-4, -3.75e-4, -2.5e-4, -1.25e-4, 0.0, 1.25e-4, 2.5e-4, 3.75e-4, 5e-4]
 )
+SPECTRAL_SIGMA_RELATIVE = 1e-3
 
 
 def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
     return quantity_value(record, section, name)
 
 
 def _baseline_values(record: Mapping[str, Any]) -> dict[str, float]:
     return {
         "a_um": float(_q(record, "geometry", "half_width")),
         "n_core": float(_q(record, "materials", "core_index")),
@@ -637,43 +638,51 @@ def _spectral_response(
             phase_rad=values["phase_rad"],
         )
         betas.append(mode.beta_per_um)
         overlaps.append(projection["amplitudes"][_mode_key(mode)])
         profiles.append(normalized_profile(mode, x_um, values["a_um"]))
         k0_values.append(2.0 * math.pi / wavelength)
     group_index = None
     if len(k0_values) >= 3:
         group_index = float(np.gradient(np.asarray(betas), np.asarray(k0_values))[len(betas) // 2])
     carrier_omega = 2.0 * math.pi * c / (values["wavelength_um"] * 1e-6)
-    sigma_relative = values["spectral_bandwidth_rad_s"] / (2.0 * carrier_omega)
-    source_spectrum = np.exp(-0.5 * (offsets / sigma_relative) ** 2).astype(complex)
+    sigma_relative = SPECTRAL_SIGMA_RELATIVE
+    sigma_omega = sigma_relative * carrier_omega
+    source_envelope = np.exp(-(offsets**2) / (4.0 * sigma_relative**2)).astype(
+        complex
+    )
+    source_spectrum = source_envelope.copy()
     source_spectrum /= math.sqrt(float(np.sum(np.abs(source_spectrum) ** 2)))
     modal_spectrum = np.asarray(overlaps, dtype=complex) * source_spectrum
-    time_scale_ps = 1e12 / values["spectral_bandwidth_rad_s"]
+    time_scale_ps = 1e12 / sigma_omega
     time_ps = np.linspace(-2.0 * time_scale_ps, 2.0 * time_scale_ps, 5)
     angular_frequencies = carrier_omega * (1.0 + offsets)
     space_time = np.zeros((len(time_ps), len(x_um)), dtype=complex)
     for amplitude, mode_profile, omega in zip(modal_spectrum, profiles, angular_frequencies):
         phase = np.exp(-1j * (omega - carrier_omega) * time_ps * 1e-12)
         space_time += phase[:, None] * amplitude * mode_profile[None, :]
     record = {
         "relative_frequency_offsets": offsets.tolist(),
         "angular_frequencies_rad_per_s": angular_frequencies.tolist(),
         "fundamental_te_beta_per_um": betas,
         "overlap_amplitude_c_m": overlaps,
+        "source_spectral_envelope": source_envelope,
         "source_spectral_amplitude": source_spectrum,
         "modal_spectral_amplitude": modal_spectrum,
         "central_group_index": group_index,
-        "spectral_amplitude_convention": "f_m(omega_j)=c_m(omega_j) f_source(omega_j); discrete source sum |f_source|^2=1",
+        "sigma_omega_rad_per_s": sigma_omega,
+        "sigma_omega_over_omega0": sigma_relative,
+        "spectral_amplitude_convention": "raw f_source envelope exp[-(omega-omega0)^2/(4 sigma_omega^2)]; normalized discrete source sum |f_source|^2=1; f_m=c_m f_source",
     }
     arrays = {
         "spectral_relative_frequency_offsets": offsets,
+        "source_spectral_envelope": source_envelope,
         "source_spectral_amplitude": source_spectrum,
         "modal_spectral_amplitude": modal_spectrum,
         "time_ps": time_ps,
         "space_time_amplitude": space_time,
     }
     return record, arrays
 
 
 def _mode_records(
     modes: Sequence[SlabMode], n_core: float, n_clad: float
@@ -1061,11 +1070,10 @@ def main(argv: Sequence[str] | None = None) -> int:
     parser.add_argument("--parameters", type=Path, default=_default_parameters())
     parser.add_argument("--output-dir", type=Path, default=experiment_asset_dir("ch01", "slab"))
     parser.add_argument("--profile", choices=("production", "test"), default="production")
     arguments = parser.parse_args(argv)
     run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
     return 0
 
 
 if __name__ == "__main__":
     raise SystemExit(main())
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\test_slab_analytic.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_slab_analytic.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"
index 0b13911..46b2d41 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_slab_analytic.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_slab_analytic.py"	
@@ -103,20 +103,57 @@ class SlabAnalyticTest(TestCase):
         for polarization in ("TE", "TM"):
             odd = [
                 mode
                 for mode in modes
                 if mode.polarization == polarization and mode.order == 1
             ]
             self.assertEqual(len(odd), 1)
             self.assertEqual(odd[0].parity, "odd")
             self.assertLess(odd[0].u, requested_v)
 
+    def test_higher_order_branch_survives_sub_endpoint_offset_cutoff_delta(self):
+        # Break caught: shifting the left endpoint by 10*root_tolerance and
+        # silently skipping a real interval whose positive width is smaller.
+        cutoff = 3 * math.pi / 2
+        requested_v = cutoff + 5e-12
+        self.assertGreater(requested_v, cutoff)
+        self.assertLess(requested_v - cutoff, 10 * self.ROOT_TOLERANCE)
+        a_um = (
+            requested_v
+            * self.WAVELENGTH_UM
+            / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
+        )
+        modes = self.modes(a_um=a_um)
+        for polarization in ("TE", "TM"):
+            family = [mode for mode in modes if mode.polarization == polarization]
+            self.assertEqual([mode.order for mode in family], [0, 1, 2, 3])
+            near_cutoff = family[-1]
+            self.assertEqual(near_cutoff.parity, "odd")
+            self.assertGreater(near_cutoff.u, cutoff)
+            self.assertLessEqual(near_cutoff.u, requested_v)
+            self.assertGreater(near_cutoff.w, 0.0)
+            interface_factor = (
+                1.0
+                if polarization == "TE"
+                else self.N_CORE**2 / self.N_CLAD**2
+            )
+            self.assertLess(
+                abs(
+                    -near_cutoff.u / math.tan(near_cutoff.u)
+                    - interface_factor * near_cutoff.w
+                ),
+                self.ROOT_TOLERANCE,
+            )
+            self.assertEqual(
+                len({round(mode.u, 13) for mode in family}), len(family)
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
@@ -254,11 +291,10 @@ class IndependentSlabCheckTest(TestCase):
         # changing serialized scientific values between identical runs.
         first = tuple(numerical_slab_modes_1d(self.parameters()))
         second = tuple(numerical_slab_modes_1d(self.parameters()))
         self.assertEqual(first, second)
 
 
 if __name__ == "__main__":
     import unittest
 
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\test_run_1b.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\test_run_1b.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_run_1b.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_run_1b.py"
index d72e658..6018b0e 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\test_run_1b.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\ch01_single_waveguide\\slab\\test_run_1b.py"	
@@ -187,20 +187,48 @@ class Run1BTest(TestCase):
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
@@ -253,11 +281,10 @@ class Run1BTest(TestCase):
         self.assertEqual(before, after)
         self.assertEqual(set(after), {"README.md"})
         parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
         self.assertEqual(parameters["status"], "planned")
 
 
 if __name__ == "__main__":
     import unittest
 
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-6-fix-1-before\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-6-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\task-6-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"
index ca7ebcf..faea1ba 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-6-fix-1-before\\task-6-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-6-report.md"	
@@ -388,10 +388,191 @@ projection, stale device modes, needless source-only solves, missing/extra or
 malformed artifacts, mesh leakage, baseline/asset mutation, gate failure on
 an empty destination, and byte changes to a prior valid accepted set.
 
 No production results were accepted or published in this task; the only
 generated artifacts were controlled `test` outputs in temporary Notes 7
 directories, plus one controlled production-profile smoke whose `accepted`
 artifacts existed only inside an automatically removed temporary directory.
 Production sampling was not published because Task 6 explicitly requires the
 real asset directory to remain at its pre-production README-only state.
 
+## Controller Fix Round 1
+
+### Findings, covering tests, and witnessed RED
+
+Two controller findings were reproduced with regressions before changing the
+production implementation:
+
+- `test_higher_order_branch_survives_sub_endpoint_offset_cutoff_delta` sets the
+  higher odd-parity cutoff to `3*pi/2`, requests the representable positive
+  increment `5e-12 < 10*root_tolerance`, and requires TE and TM orders
+  `[0, 1, 2, 3]`, positive `w`, an in-interval root, no per-family duplicate,
+  and a characteristic residual below the authoritative `1e-12` tolerance.
+- `test_production_spectral_envelope_uses_frozen_sigma_omega_convention`
+  requires the production source amplitude convention
+  `exp[-(omega-omega0)^2/(4 sigma_omega^2)]` with
+  `sigma_omega/omega0=1e-3`, its endpoint-to-carrier amplitude ratio at relative
+  offset `5e-4`, and the exact identities `f_m=c_m f_source` in both returned
+  records and reconstruction arrays.
+
+The initial focused RED diagnostics were:
+
+```text
+near-cutoff regression:
+  emitted orders [0, 1, 2], expected [0, 1, 2, 3]
+spectral-envelope regression:
+  actual endpoint ratio 0.6065306219395008
+  expected endpoint ratio 0.9394130628
+TASK6_CONTROLLER_FIX1_RED_EXIT_CODES=1,1
+```
+
+After replacing tolerance-sized endpoints, the strengthened root regression
+also witnessed the remaining cancellation error before the stable pair
+evaluation was added:
+
+```text
+AssertionError: 7.297691908962265e-08 not less than 1e-12
+Ran 1 test in 0.001s
+FAILED (failures=1)
+TASK6_CONTROLLER_FIX1_PAIR_RED_EXIT_CODE=1
+```
+
+### Implementation and numerical evidence
+
+`slab_analytic.py` now starts each branch at the machine-adjacent interior
+value `nextafter(cutoff, +inf)` and excludes a trigonometric pole with
+`nextafter(pole, -inf)`. A branch ending at the regular physical boundary
+`u=V` is parameterized and bracketed in `w`, avoiding any tolerance-sized
+endpoint displacement. The characteristic is evaluated directly from its
+emitted `(u,w)` pair, while all conversions use difference-of-squares products
+instead of subtracting nearly equal squares. The public root tolerance remains
+exactly `1e-12`; the internal Brent solve remains two decimal digits tighter,
+not weaker. Pole rejection and the existing per-polarization duplicate gate
+remain active.
+
+For the controller regression, the requested values and emitted roots were:
+
+```text
+requested V-(3*pi/2)       5e-12
+represented requested gap  4.999556324492005e-12
+internal normalized V      4.712388980389690
+machine-interior u          4.712388980389689
+
+TE orders                   [0, 1, 2, 3]
+TE order-3 w                2.356309304775070e-11
+TE characteristic residual 4.1045691891743045e-15
+TE unique roots             4
+
+TM orders                   [0, 1, 2, 3]
+TM order-3 w                1.2215127626789783e-11
+TM characteristic residual 4.1435175607415036e-15
+TM unique roots             4
+```
+
+The physical differences between `u` and `V`, and between `n_eff` and the
+cladding index, are below binary64 resolution in this constructed case. The
+record therefore retains the solved positive `w`, represents `u` at the
+machine-adjacent interior float, and represents guided `n_eff` as
+`nextafter(n_clad, n_core)`; the direct pair residual above is the applicable
+equation check.
+
+`run_1b.py` now uses the frozen `sigma_omega/omega0=1e-3` directly. It retains
+the raw complex source envelope, normalizes the discrete spectral amplitudes,
+forms `f_m=c_m f_source`, and uses those same modal amplitudes in the
+space-time reconstruction. No half-width substitution remains. The focused
+result is:
+
+```text
+raw endpoint/carrier amplitude ratio        0.9394130628134758
+normalized endpoint/carrier amplitude ratio 0.9394130628134758
+sum |f_source|^2                            1.0000000000000002
+expected exp(-0.0625)                       0.9394130628134758
+```
+
+### GREEN, production smoke, and full regression
+
+Fresh focused GREEN after both fixes:
+
+```text
+test_slab_analytic.py: Ran 10 tests in 0.089s — OK
+test_run_1b.py:        Ran 7 tests in 3.865s — OK
+TASK6_CONTROLLER_FIX1_GREEN_EXIT_CODES=0,0
+```
+
+A controlled production-profile run published only inside a Notes 7
+`TemporaryDirectory`. It returned `accepted`, had no failed gate, reopened the
+exact eight-file inventory, and was removed afterward:
+
+```text
+1b_allowed_modes.png
+1b_convergence.png
+1b_fields.npz
+1b_geometry.png
+1b_parameter_sweeps.png
+1b_photon_projection.png
+1b_results.json
+1b_spatial_amplitude.png
+
+spectral samples                   9
+central group index                2.020642630468501
+five-versus-nine group-index drift 3.3905962482094765e-09
+space-time array shape             (5, 3201)
+failed gates                       []
+```
+
+The driver failure-preservation behavior remains covered by
+`test_failed_gate_publishes_nothing_and_preserves_prior_temporary_set`, which
+passed in the focused driver suite and again in canonical discovery.
+
+Fresh full Notes 7 discovery after the controller fixes:
+
+```text
+python -m unittest discover -s experiments -p test*.py -v
+Ran 107 tests in 5.906s
+OK
+TASK6_CONTROLLER_FIX1_FULL_EXIT_CODE=0
+```
+
+`py_compile` returned exit code `0` for the two implementation modules and two
+Task 6 test modules.
+
+### Files changed and protected-directory evidence
+
+Controller Fix Round 1 changed only:
+
+```text
+experiments/ch01_single_waveguide/slab/slab_analytic.py
+experiments/ch01_single_waveguide/slab/run_1b.py
+experiments/ch01_single_waveguide/slab/test_slab_analytic.py
+experiments/ch01_single_waveguide/slab/test_run_1b.py
+experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-6-report.md
+```
+
+Final protection evidence is unchanged:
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
+### Round 1 self-review and concerns
+
+The new tests would fail if a fixed/tolerance-scaled endpoint offset returns,
+if a higher-parity branch is skipped, if a pole or duplicate is emitted, if
+the stable `w` solve is converted back through cancellation, if the frozen
+spectral sigma is treated as a half-width, or if the corrected amplitude is
+used only for reporting but not modal spectra/reconstruction.
+
+The only numerical edge to call out is binary64 representation at deliberately
+sub-ulp confinement: `u` and `n_eff` cannot encode the full mathematical
+distance from their physical boundaries. The positive solved `w`, direct
+characteristic residual, machine-interior `u`, and directed `n_eff` rounding
+make that limitation explicit without changing the authoritative tolerance.
+No real asset, frozen parameter record, authoritative note, or 1A artifact was
+edited or restored.

```
