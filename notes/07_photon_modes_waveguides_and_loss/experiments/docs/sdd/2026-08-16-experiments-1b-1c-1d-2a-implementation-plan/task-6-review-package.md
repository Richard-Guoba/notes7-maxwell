# Task 6 Review Package

Base: planned Task 6 source/test/package-marker files absent. `test_environment_structure.py` is supplied as its complete current post-task view because no Git/base snapshot exists.
Head: current after Task 6

## Added files

```diff
diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/slab_analytic.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/slab_analytic.py
+"""Analytic symmetric-slab modes and an independent 1D FEM check."""
+
+from __future__ import annotations
+
+from collections.abc import Mapping, Sequence
+from dataclasses import dataclass
+import math
+from typing import Any
+
+import numpy as np
+from scipy.optimize import brentq
+from scipy.sparse.linalg import eigsh
+from skfem import Basis, BilinearForm, ElementLineP1, MeshLine, asm
+from skfem.helpers import dot, grad
+
+from experiments.common.convergence import GateDecision, require_all_gates
+from experiments.common.parameter_schema import quantity_value, validate_parameter_record
+
+
+@dataclass(frozen=True)
+class SlabMode:
+    polarization: str
+    parity: str
+    order: int
+    u: float
+    w: float
+    beta_per_um: float
+    n_eff: float
+    cutoff_v: float
+
+
+def _positive_finite(value: float, name: str) -> float:
+    result = float(value)
+    if not math.isfinite(result) or result <= 0.0:
+        raise ValueError(f"{name} must be finite and positive")
+    return result
+
+
+def _validated_physics(
+    a_um: float,
+    n_core: float,
+    n_clad: float,
+    wavelength_um: float,
+) -> tuple[float, float, float, float]:
+    a = _positive_finite(a_um, "a_um")
+    core = _positive_finite(n_core, "n_core")
+    clad = _positive_finite(n_clad, "n_clad")
+    wavelength = _positive_finite(wavelength_um, "wavelength_um")
+    if core <= clad:
+        raise ValueError("n_core must exceed n_clad")
+    return a, core, clad, wavelength
+
+
+def normalized_frequency(
+    a_um: float,
+    n_core: float,
+    n_clad: float,
+    wavelength_um: float,
+) -> float:
+    """Return ``V = k0 a sqrt(n_core^2 - n_clad^2)``."""
+    a, core, clad, wavelength = _validated_physics(
+        a_um, n_core, n_clad, wavelength_um
+    )
+    return float(2.0 * math.pi / wavelength * a * math.sqrt(core**2 - clad**2))
+
+
+def _characteristic(
+    u: float,
+    *,
+    v: float,
+    parity: str,
+    interface_factor: float,
+) -> float:
+    w = math.sqrt(max(0.0, v * v - u * u))
+    if parity == "even":
+        return u * math.tan(u) - interface_factor * w
+    return -u / math.tan(u) - interface_factor * w
+
+
+def enumerate_slab_modes(
+    *,
+    a_um: float,
+    n_core: float,
+    n_clad: float,
+    wavelength_um: float,
+    root_tolerance: float,
+) -> Sequence[SlabMode]:
+    """Enumerate every guided TE/TM parity branch in pole-free intervals."""
+    a, core, clad, wavelength = _validated_physics(
+        a_um, n_core, n_clad, wavelength_um
+    )
+    tolerance = _positive_finite(root_tolerance, "root_tolerance")
+    v = normalized_frequency(a, core, clad, wavelength)
+    k0 = 2.0 * math.pi / wavelength
+    endpoint_offset = max(
+        10.0 * tolerance,
+        64.0 * np.finfo(float).eps * max(1.0, v),
+    )
+    modes: list[SlabMode] = []
+    branch_count = int(math.floor(2.0 * v / math.pi)) + 1
+    for polarization, interface_factor in (
+        ("TE", 1.0),
+        ("TM", core**2 / clad**2),
+    ):
+        family: list[SlabMode] = []
+        for order in range(branch_count):
+            cutoff = order * math.pi / 2.0
+            if not cutoff < v:
+                continue
+            parity = "even" if order % 2 == 0 else "odd"
+            pole_right = cutoff + math.pi / 2.0
+            interval_right = min(pole_right, v)
+            left = cutoff + endpoint_offset
+            # u=V is a regular physical cutoff boundary whenever it lies
+            # strictly before the next trigonometric pole.  Evaluating it
+            # exactly retains roots that approach V just above branch cutoff.
+            right = (
+                interval_right - endpoint_offset
+                if pole_right <= v
+                else interval_right
+            )
+            if not left < right:
+                continue
+
+            def equation(u: float) -> float:
+                return _characteristic(
+                    u,
+                    v=v,
+                    parity=parity,
+                    interface_factor=interface_factor,
+                )
+
+            f_left = equation(left)
+            f_right = equation(right)
+            if not (math.isfinite(f_left) and math.isfinite(f_right)):
+                raise RuntimeError("non-finite characteristic value in pole-free interval")
+            if f_left * f_right >= 0.0:
+                raise RuntimeError(
+                    f"failed to bracket {polarization} {parity} branch {order}"
+                )
+            u = float(
+                brentq(
+                    equation,
+                    left,
+                    right,
+                    # A near-cutoff root can lie less than the requested
+                    # tolerance below V.  Solve two decimal digits tighter so
+                    # it remains distinguishable from the physical endpoint.
+                    xtol=max(np.finfo(float).tiny, tolerance * 0.01),
+                    rtol=max(tolerance * 0.01, 4.0 * np.finfo(float).eps),
+                )
+            )
+            if not left < u < right:
+                raise RuntimeError("root escaped its pole-free interval")
+            w = math.sqrt(v * v - u * u)
+            beta = math.sqrt((core * k0) ** 2 - (u / a) ** 2)
+            n_eff = beta / k0
+            if not clad < n_eff < core:
+                raise RuntimeError("guided root violates propagation-constant bounds")
+            family.append(
+                SlabMode(
+                    polarization=polarization,
+                    parity=parity,
+                    order=order,
+                    u=u,
+                    w=w,
+                    beta_per_um=beta,
+                    n_eff=n_eff,
+                    cutoff_v=cutoff,
+                )
+            )
+        roots = np.asarray([mode.u for mode in family])
+        if len(roots) != len(np.unique(np.round(roots, decimals=13))):
+            raise RuntimeError(f"duplicate {polarization} roots")
+        modes.extend(family)
+    return tuple(modes)
+
+
+def normalized_profile(mode: SlabMode, x_um: np.ndarray, a_um: float) -> np.ndarray:
+    """Evaluate a real signed scalar profile with exact infinite-line L2 norm."""
+    if not isinstance(mode, SlabMode):
+        raise TypeError("mode must be a SlabMode")
+    a = _positive_finite(a_um, "a_um")
+    x = np.asarray(x_um, dtype=float)
+    if not np.all(np.isfinite(x)):
+        raise ValueError("x_um must contain only finite values")
+    if mode.parity not in {"even", "odd"} or mode.polarization not in {"TE", "TM"}:
+        raise ValueError("mode has an invalid family label")
+    if mode.u <= 0.0 or mode.w <= 0.0:
+        raise ValueError("mode roots must be positive")
+
+    coordinate = x / a
+    core = np.abs(coordinate) <= 1.0
+    profile = np.empty_like(coordinate, dtype=float)
+    if mode.parity == "even":
+        profile[core] = np.cos(mode.u * coordinate[core])
+        profile[~core] = math.cos(mode.u) * np.exp(
+            -mode.w * (np.abs(coordinate[~core]) - 1.0)
+        )
+        core_integral = a * (1.0 + math.sin(2.0 * mode.u) / (2.0 * mode.u))
+        tail_integral = a * math.cos(mode.u) ** 2 / mode.w
+    else:
+        profile[core] = np.sin(mode.u * coordinate[core])
+        profile[~core] = (
+            np.sign(coordinate[~core])
+            * math.sin(mode.u)
+            * np.exp(-mode.w * (np.abs(coordinate[~core]) - 1.0))
+        )
+        core_integral = a * (1.0 - math.sin(2.0 * mode.u) / (2.0 * mode.u))
+        tail_integral = a * math.sin(mode.u) ** 2 / mode.w
+    return profile / math.sqrt(core_integral + tail_integral)
+
+
+def _numerical_inputs(parameters: Mapping[str, Any]) -> tuple[float, ...]:
+    validated = validate_parameter_record(parameters)
+    return (
+        float(quantity_value(validated, "geometry", "half_width")),
+        float(quantity_value(validated, "materials", "core_index")),
+        float(quantity_value(validated, "materials", "cladding_index")),
+        float(quantity_value(validated, "wavelength", "vacuum_wavelength")),
+        float(quantity_value(validated, "numerical", "domain_half_width")),
+        float(quantity_value(validated, "numerical", "grid_spacing")),
+    )
+
+
+def numerical_slab_modes_1d(
+    parameters: Mapping[str, Any],
+) -> Sequence[dict[str, float]]:
+    """Solve an independent scalar 1D scikit-fem generalized eigenproblem."""
+    a, core, clad, wavelength, domain, spacing = _numerical_inputs(parameters)
+    _validated_physics(a, core, clad, wavelength)
+    domain = _positive_finite(domain, "domain_half_width")
+    spacing = _positive_finite(spacing, "grid_spacing")
+    if domain <= a:
+        raise ValueError("domain_half_width must exceed a_um")
+    element_count = int(round(2.0 * domain / spacing))
+    if element_count < 16:
+        raise ValueError("1D numerical grid requires at least 16 elements")
+    nodes = np.linspace(-domain, domain, element_count + 1)
+    actual_spacing = float(nodes[1] - nodes[0])
+    mesh = MeshLine(nodes)
+    basis = Basis(mesh, ElementLineP1())
+    k0 = 2.0 * math.pi / wavelength
+
+    @BilinearForm
+    def propagation_form(u, v, w):
+        index_squared = np.where(np.abs(w.x[0]) <= a, core**2, clad**2)
+        return (k0**2 * index_squared) * u * v - dot(grad(u), grad(v))
+
+    @BilinearForm
+    def mass_form(u, v, _w):
+        return u * v
+
+    full_operator = asm(propagation_form, basis).tocsr()
+    full_mass = asm(mass_form, basis).tocsr()
+    interior = np.arange(1, basis.N - 1)
+    operator = full_operator[interior][:, interior]
+    mass = full_mass[interior][:, interior]
+    candidate_count = min(10, operator.shape[0] - 1)
+    deterministic_start = np.linspace(1.0, 2.0, operator.shape[0])
+    eigenvalues, eigenvectors = eigsh(
+        operator,
+        k=candidate_count,
+        M=mass,
+        sigma=(core * k0) ** 2,
+        which="LM",
+        tol=1e-12,
+        v0=deterministic_start,
+    )
+    order = np.argsort(eigenvalues)[::-1]
+    numerical_modes: list[dict[str, float]] = []
+    lower_bound = (clad * k0) ** 2
+    upper_bound = (core * k0) ** 2
+    for eigen_index in order:
+        eigenvalue = float(eigenvalues[eigen_index])
+        if not lower_bound < eigenvalue < upper_bound:
+            continue
+        vector = eigenvectors[:, eigen_index]
+        residual_vector = operator @ vector - eigenvalue * (mass @ vector)
+        denominator = np.linalg.norm(operator @ vector) + abs(eigenvalue) * np.linalg.norm(
+            mass @ vector
+        )
+        residual = float(np.linalg.norm(residual_vector) / denominator)
+        beta = math.sqrt(eigenvalue)
+        numerical_modes.append(
+            {
+                "order": float(len(numerical_modes)),
+                "beta_per_um": beta,
+                "n_eff": beta / k0,
+                "residual": residual,
+                "domain_half_width_um": domain,
+                "grid_spacing_um": actual_spacing,
+            }
+        )
+    if not numerical_modes:
+        raise RuntimeError("independent 1D solve found no bound slab mode")
+    return tuple(numerical_modes)
+
+
+def require_numerical_agreement(
+    analytic_n_eff: float,
+    numerical_modes: Sequence[Mapping[str, float]],
+    *,
+    tolerance: float,
+) -> GateDecision:
+    """Require the independent fundamental effective index to agree."""
+    target = float(analytic_n_eff)
+    threshold = _positive_finite(tolerance, "tolerance")
+    if not math.isfinite(target) or not numerical_modes:
+        raise ValueError("analytic target and numerical modes must be finite and nonempty")
+    numerical_n_eff = max(float(mode["n_eff"]) for mode in numerical_modes)
+    discrepancy = abs(numerical_n_eff - target)
+    decision = GateDecision(
+        "analytic_numeric_neff", discrepancy, "<", threshold, discrepancy < threshold
+    )
+    require_all_gates((decision,))
+    return decision
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/run_1b.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/run_1b.py
+"""Experiment 1B analytic slab driver with independent 1D FEM validation."""
+
+from __future__ import annotations
+
+import argparse
+from copy import deepcopy
+from dataclasses import asdict
+from datetime import datetime, timezone
+import hashlib
+import json
+import math
+from pathlib import Path
+import platform
+from typing import Any, Mapping, Sequence
+
+import matplotlib
+
+matplotlib.use("Agg")
+import matplotlib as mpl
+import numpy as np
+import scipy
+import skfem
+from numpy.polynomial.legendre import leggauss
+from scipy.constants import c
+
+from experiments.common.convergence import (
+    DOMAIN_NEFF_DRIFT_THRESHOLD,
+    EIGENPAIR_RESIDUAL_THRESHOLD,
+    MESH_NEFF_DRIFT_THRESHOLD,
+    PROBABILITY_CLOSURE_THRESHOLD,
+    GateDecision,
+    evaluate_convergence,
+    require_all_gates,
+)
+from experiments.common.experiment_artifacts import (
+    RESULT_SCHEMA_VERSION,
+    canonical_scientific_parameter_hash,
+    staged_publication,
+    write_complex_npz,
+    write_results_json,
+)
+from experiments.common.experiment_plots import (
+    plot_convergence,
+    plot_geometry,
+    plot_projection,
+    plot_sweep,
+)
+from experiments.common.parameter_schema import (
+    load_parameter_record,
+    quantity_value,
+    validate_parameter_record,
+)
+from experiments.common.paths import experiment_asset_dir
+from experiments.common.photon_sources import slab_gaussian
+from experiments.ch01_single_waveguide.slab.slab_analytic import (
+    SlabMode,
+    enumerate_slab_modes,
+    normalized_frequency,
+    normalized_profile,
+    numerical_slab_modes_1d,
+    require_numerical_agreement,
+)
+
+
+ANALYTIC_TARGETS = {
+    "V": 1.406570,
+    "u": 0.887759,
+    "w": 1.091019,
+    "n_eff": 1.797947,
+    "overlap_amplitude": 0.971998,
+    "probability": 0.944780,
+}
+ANALYTIC_TOLERANCE = 1e-5
+NUMERICAL_NEFF_TOLERANCE = 1e-3
+REQUIRED_ARTIFACTS = (
+    "1b_geometry.png",
+    "1b_allowed_modes.png",
+    "1b_photon_projection.png",
+    "1b_spatial_amplitude.png",
+    "1b_parameter_sweeps.png",
+    "1b_convergence.png",
+    "1b_results.json",
+    "1b_fields.npz",
+)
+PRODUCTION_SWEEPS = {
+    "half_width_um": (0.20, 0.25, 0.30),
+    "core_index": (1.90, 2.00, 2.10),
+    "cladding_index": (1.42, 1.44, 1.46),
+    "wavelength_um": (1.50, 1.55, 1.60),
+    "source_width_um": (0.30, 0.40, 0.50),
+    "source_offset_um": (-0.25, 0.0, 0.25),
+}
+TEST_SWEEPS = {
+    "half_width_um": (0.25, 0.20),
+    "core_index": (2.00, 1.90),
+    "cladding_index": (1.44, 1.42),
+    "wavelength_um": (1.55, 1.50),
+    "source_width_um": (0.40, 0.30),
+    "source_offset_um": (0.0, 0.25),
+}
+PRODUCTION_RELATIVE_FREQUENCIES = np.asarray(
+    [-5e-4, -3.75e-4, -2.5e-4, -1.25e-4, 0.0, 1.25e-4, 2.5e-4, 3.75e-4, 5e-4]
+)
+
+
+def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
+    return quantity_value(record, section, name)
+
+
+def _baseline_values(record: Mapping[str, Any]) -> dict[str, float]:
+    return {
+        "a_um": float(_q(record, "geometry", "half_width")),
+        "n_core": float(_q(record, "materials", "core_index")),
+        "n_clad": float(_q(record, "materials", "cladding_index")),
+        "wavelength_um": float(_q(record, "wavelength", "vacuum_wavelength")),
+        "sigma_um": float(_q(record, "source", "gaussian_width")),
+        "offset_um": float(_q(record, "source", "lateral_offset")),
+        "phase_rad": float(_q(record, "source", "relative_phase")),
+        "domain_um": float(_q(record, "numerical", "domain_half_width")),
+        "spacing_um": float(_q(record, "numerical", "grid_spacing")),
+        "root_tolerance": float(_q(record, "numerical", "root_tolerance")),
+        "quadrature_order": int(_q(record, "numerical", "quadrature_order")),
+        "spectral_samples": int(_q(record, "numerical", "spectral_samples")),
+        "spectral_bandwidth_rad_s": float(_q(record, "source", "spectral_bandwidth")),
+    }
+
+
+def _coordinate_grid(domain_um: float, spacing_um: float) -> np.ndarray:
+    point_count = int(round(2.0 * domain_um / spacing_um)) + 1
+    return np.linspace(-domain_um, domain_um, point_count)
+
+
+def _mode_key(mode: SlabMode) -> str:
+    return f"{mode.polarization}_{mode.parity}_{mode.order}"
+
+
+def _projection(
+    modes: Sequence[SlabMode],
+    x_um: np.ndarray,
+    *,
+    a_um: float,
+    sigma_um: float,
+    offset_um: float,
+    phase_rad: float,
+    polarization: str = "TE",
+) -> dict[str, Any]:
+    source = slab_gaussian(
+        x_um,
+        sigma_um=sigma_um,
+        offset_um=offset_um,
+        phase_rad=phase_rad,
+    )
+    source_norm = float(np.trapezoid(np.abs(source) ** 2, x_um))
+    source = source / math.sqrt(source_norm)
+    normalization_error = abs(float(np.trapezoid(np.abs(source) ** 2, x_um)) - 1.0)
+    compatible = tuple(mode for mode in modes if mode.polarization == polarization)
+    if not compatible:
+        raise RuntimeError(f"no {polarization} guided slab mode")
+    profiles = {
+        _mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in compatible
+    }
+    amplitudes = {
+        _mode_key(mode): complex(
+            np.trapezoid(profiles[_mode_key(mode)].conjugate() * source, x_um)
+        )
+        for mode in compatible
+    }
+    guided_probability = float(sum(abs(value) ** 2 for value in amplitudes.values()))
+    radiation_residual = max(0.0, 1.0 - guided_probability)
+    closure_error = abs(guided_probability + radiation_residual - 1.0)
+    reconstructed = np.zeros_like(source, dtype=complex)
+    for name, amplitude in amplitudes.items():
+        reconstructed += amplitude * profiles[name]
+    return {
+        "source": source,
+        "profiles": profiles,
+        "amplitudes": amplitudes,
+        "guided_probability": guided_probability,
+        "radiation_residual": radiation_residual,
+        "material_absorption": 0.0,
+        "reflection_not_modelled": 0.0,
+        "closure_error": closure_error,
+        "normalization_error": normalization_error,
+        "reconstructed": reconstructed,
+    }
+
+
+def _characteristic_residual(mode: SlabMode, n_core: float, n_clad: float) -> float:
+    left = mode.u * math.tan(mode.u) if mode.parity == "even" else -mode.u / math.tan(mode.u)
+    factor = 1.0 if mode.polarization == "TE" else n_core**2 / n_clad**2
+    return abs(left - factor * mode.w)
+
+
+def _profile_checks(
+    modes: Sequence[SlabMode],
+    x_um: np.ndarray,
+    *,
+    a_um: float,
+    n_core: float,
+    n_clad: float,
+) -> tuple[float, float, float, float, float, float]:
+    profiles = {_mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in modes}
+    normalization_error = max(
+        abs(float(np.trapezoid(profile**2, x_um)) - 1.0)
+        for profile in profiles.values()
+    )
+    orthogonality_error = 0.0
+    index = np.where(np.abs(x_um) <= a_um, n_core, n_clad)
+    for polarization in ("TE", "TM"):
+        family = [mode for mode in modes if mode.polarization == polarization]
+        weight = np.ones_like(x_um) if polarization == "TE" else 1.0 / index**2
+        for left_index, left in enumerate(family):
+            for right in family[left_index + 1 :]:
+                overlap = np.trapezoid(
+                    profiles[_mode_key(left)] * profiles[_mode_key(right)] * weight,
+                    x_um,
+                )
+                orthogonality_error = max(orthogonality_error, abs(float(overlap)))
+    interface_residuals = {"TE": 0.0, "TM": 0.0}
+    parity_error = 0.0
+    decay_error = 0.0
+    derivative_step = a_um * 1e-6
+    for mode in modes:
+        profile = profiles[_mode_key(mode)]
+        expected = profile[::-1] if mode.parity == "even" else -profile[::-1]
+        parity_error = max(parity_error, float(np.max(np.abs(profile - expected))))
+        for sign in (-1.0, 1.0):
+            boundary = sign * a_um
+            outside = np.nextafter(boundary, sign * math.inf)
+            field_values = normalized_profile(
+                mode, np.asarray([boundary, outside]), a_um
+            )
+            field_residual = abs(float(field_values[0] - field_values[1]))
+            if sign > 0:
+                inside_x = np.asarray(
+                    [boundary, boundary - derivative_step, boundary - 2 * derivative_step]
+                )
+                outside_x = np.asarray(
+                    [boundary, boundary + derivative_step, boundary + 2 * derivative_step]
+                )
+                inside_values = normalized_profile(mode, inside_x, a_um)
+                outside_values = normalized_profile(mode, outside_x, a_um)
+                inside_derivative = (
+                    3 * inside_values[0] - 4 * inside_values[1] + inside_values[2]
+                ) / (2 * derivative_step)
+                outside_derivative = (
+                    -3 * outside_values[0] + 4 * outside_values[1] - outside_values[2]
+                ) / (2 * derivative_step)
+            else:
+                inside_x = np.asarray(
+                    [boundary, boundary + derivative_step, boundary + 2 * derivative_step]
+                )
+                outside_x = np.asarray(
+                    [boundary, boundary - derivative_step, boundary - 2 * derivative_step]
+                )
+                inside_values = normalized_profile(mode, inside_x, a_um)
+                outside_values = normalized_profile(mode, outside_x, a_um)
+                inside_derivative = (
+                    -3 * inside_values[0] + 4 * inside_values[1] - inside_values[2]
+                ) / (2 * derivative_step)
+                outside_derivative = (
+                    3 * outside_values[0] - 4 * outside_values[1] + outside_values[2]
+                ) / (2 * derivative_step)
+            if mode.polarization == "TM":
+                inside_derivative /= n_core**2
+                outside_derivative /= n_clad**2
+            interface_residuals[mode.polarization] = max(
+                interface_residuals[mode.polarization],
+                field_residual,
+                abs(float(inside_derivative - outside_derivative)),
+            )
+        tail_step = a_um / mode.w
+        tail = normalized_profile(
+            mode, np.asarray([a_um + tail_step, a_um + 2 * tail_step]), a_um
+        )
+        decay_error = max(decay_error, abs(float(tail[1] / tail[0]) - math.exp(-1)))
+    return (
+        normalization_error,
+        orthogonality_error,
+        interface_residuals["TE"],
+        interface_residuals["TM"],
+        parity_error,
+        decay_error,
+    )
+
+
+def _multimode_orthogonality_error(values: Mapping[str, float]) -> float:
+    validation_a = 4.0 * values["a_um"]
+    modes = tuple(
+        enumerate_slab_modes(
+            a_um=validation_a,
+            n_core=values["n_core"],
+            n_clad=values["n_clad"],
+            wavelength_um=values["wavelength_um"],
+            root_tolerance=values["root_tolerance"],
+        )
+    )
+    smallest_w = min(mode.w for mode in modes)
+    extent = validation_a * (1.0 + 18.0 / smallest_w)
+    regions = (
+        (np.linspace(-extent, -validation_a, 20_001), values["n_clad"]),
+        (np.linspace(-validation_a, validation_a, 30_001), values["n_core"]),
+        (np.linspace(validation_a, extent, 20_001), values["n_clad"]),
+    )
+    maximum = 0.0
+    for polarization in ("TE", "TM"):
+        family = [mode for mode in modes if mode.polarization == polarization]
+        for left_index, left in enumerate(family):
+            for right in family[left_index + 1 :]:
+                overlap = 0.0
+                for region_x, index in regions:
+                    weight = 1.0 if polarization == "TE" else 1.0 / index**2
+                    overlap += float(
+                        np.trapezoid(
+                            normalized_profile(left, region_x, validation_a)
+                            * normalized_profile(right, region_x, validation_a)
+                            * weight,
+                            region_x,
+                        )
+                    )
+                maximum = max(maximum, abs(overlap))
+    return maximum
+
+
+def _composite_gauss_integral(x_edges: np.ndarray, values_function, order: int) -> complex:
+    nodes, weights = leggauss(int(order))
+    left = x_edges[:-1]
+    right = x_edges[1:]
+    midpoints = 0.5 * (left + right)
+    half_widths = 0.5 * (right - left)
+    sample_points = midpoints[:, None] + half_widths[:, None] * nodes[None, :]
+    values = np.asarray(values_function(sample_points.reshape(-1))).reshape(sample_points.shape)
+    return complex(np.sum(half_widths[:, None] * weights[None, :] * values))
+
+
+def _analytic_convergence(
+    modes: Sequence[SlabMode], values: Mapping[str, float], *, profile: str
+) -> tuple[dict[str, Any], tuple[GateDecision, ...]]:
+    te0 = _fundamental_te(modes)
+    alternate_tolerance = max(values["root_tolerance"] * 1e4, 1e-8)
+    root_tolerances = (alternate_tolerance, values["root_tolerance"])
+    alternate_modes = tuple(
+        enumerate_slab_modes(
+            a_um=values["a_um"],
+            n_core=values["n_core"],
+            n_clad=values["n_clad"],
+            wavelength_um=values["wavelength_um"],
+            root_tolerance=alternate_tolerance,
+        )
+    )
+    root_neff = (_fundamental_te(alternate_modes).n_eff, te0.n_eff)
+    grid_spacings = (
+        (0.01, 0.005, values["spacing_um"])
+        if profile == "production"
+        else (0.01, 0.005)
+    )
+    grid_amplitudes: list[complex] = []
+    for spacing in grid_spacings:
+        grid = _coordinate_grid(values["domain_um"], spacing)
+        projected = _projection(
+            modes,
+            grid,
+            a_um=values["a_um"],
+            sigma_um=values["sigma_um"],
+            offset_um=values["offset_um"],
+            phase_rad=values["phase_rad"],
+        )
+        grid_amplitudes.append(projected["amplitudes"][_mode_key(te0)])
+    quadrature_orders = (max(2, values["quadrature_order"] // 2), values["quadrature_order"])
+    x_edges = _coordinate_grid(values["domain_um"], values["spacing_um"])
+    quadrature_amplitudes: list[complex] = []
+    for order in quadrature_orders:
+        source_norm = _composite_gauss_integral(
+            x_edges,
+            lambda x: np.abs(
+                slab_gaussian(
+                    x,
+                    sigma_um=values["sigma_um"],
+                    offset_um=values["offset_um"],
+                    phase_rad=values["phase_rad"],
+                )
+            ) ** 2,
+            order,
+        ).real
+        amplitude = _composite_gauss_integral(
+            x_edges,
+            lambda x: normalized_profile(te0, x, values["a_um"])
+            * slab_gaussian(
+                x,
+                sigma_um=values["sigma_um"],
+                offset_um=values["offset_um"],
+                phase_rad=values["phase_rad"],
+            ),
+            order,
+        ) / math.sqrt(source_norm)
+        quadrature_amplitudes.append(amplitude)
+    root_drift = abs(root_neff[-1] - root_neff[-2])
+    grid_drift = abs(grid_amplitudes[-1] - grid_amplitudes[-2])
+    quadrature_drift = abs(quadrature_amplitudes[-1] - quadrature_amplitudes[-2])
+    decisions = (
+        _upper_bound_decision("root_tolerance_neff_drift", root_drift, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("projection_grid_drift", grid_drift, NUMERICAL_NEFF_TOLERANCE),
+        _upper_bound_decision("quadrature_projection_drift", quadrature_drift, ANALYTIC_TOLERANCE),
+    )
+    return (
+        {
+            "root_tolerances": list(root_tolerances),
+            "root_tolerance_n_eff": list(root_neff),
+            "projection_grid_spacings_um": list(grid_spacings),
+            "projection_grid_amplitudes": grid_amplitudes,
+            "quadrature_orders": list(quadrature_orders),
+            "quadrature_amplitudes": quadrature_amplitudes,
+        },
+        decisions,
+    )
+
+
+def _target_decision(name: str, value: float, target: float) -> GateDecision:
+    error = abs(float(value) - float(target))
+    return GateDecision(name, error, "<", ANALYTIC_TOLERANCE, error < ANALYTIC_TOLERANCE)
+
+
+def _upper_bound_decision(name: str, value: float, threshold: float) -> GateDecision:
+    numeric = abs(float(value))
+    return GateDecision(name, numeric, "<", threshold, numeric < threshold)
+
+
+def _fundamental_te(modes: Sequence[SlabMode]) -> SlabMode:
+    candidates = [mode for mode in modes if mode.polarization == "TE"]
+    if not candidates:
+        raise RuntimeError("analytic enumeration found no TE mode")
+    return max(candidates, key=lambda mode: mode.n_eff)
+
+
+def _modified_numerics(
+    record: Mapping[str, Any], *, domain_um: float, spacing_um: float
+) -> dict[str, Any]:
+    modified = deepcopy(record)
+    modified["numerical"]["domain_half_width"]["value"] = float(domain_um)
+    modified["numerical"]["grid_spacing"]["value"] = float(spacing_um)
+    return validate_parameter_record(modified)
+
+
+def _numerical_convergence(
+    record: Mapping[str, Any], *, profile: str
+) -> tuple[dict[str, Any], list[complex], list[complex], float]:
+    values = _baseline_values(record)
+    if profile == "production":
+        mesh_spacings = (0.01, 0.005, values["spacing_um"])
+        domain_widths = (3.2, values["domain_um"], 5.0)
+    else:
+        mesh_spacings = (0.01, 0.005)
+        domain_widths = (3.2, values["domain_um"])
+    cache: dict[tuple[float, float], Sequence[dict[str, float]]] = {}
+
+    def solve(domain_um: float, spacing_um: float):
+        key = (float(domain_um), float(spacing_um))
+        if key not in cache:
+            cache[key] = numerical_slab_modes_1d(
+                _modified_numerics(record, domain_um=domain_um, spacing_um=spacing_um)
+            )
+        return cache[key]
+
+    mesh_modes = [solve(values["domain_um"], spacing) for spacing in mesh_spacings]
+    domain_modes = [solve(domain, 0.01) for domain in domain_widths]
+    mesh_neff = [complex(max(modes, key=lambda mode: mode["n_eff"])["n_eff"]) for modes in mesh_modes]
+    domain_neff = [complex(max(modes, key=lambda mode: mode["n_eff"])["n_eff"]) for modes in domain_modes]
+    maximum_residual = max(
+        mode["residual"]
+        for collection in tuple(mesh_modes) + tuple(domain_modes)
+        for mode in collection
+    )
+    return (
+        {
+            "mesh_grid_spacings_um": list(mesh_spacings),
+            "mesh_n_eff": [value.real for value in mesh_neff],
+            "domain_half_widths_um": list(domain_widths),
+            "domain_n_eff": [value.real for value in domain_neff],
+            "maximum_eigenpair_residual": maximum_residual,
+        },
+        mesh_neff,
+        domain_neff,
+        maximum_residual,
+    )
+
+
+def _sweeps(
+    baseline_modes: Sequence[SlabMode],
+    x_um: np.ndarray,
+    values: Mapping[str, float],
+    *,
+    profile: str,
+) -> tuple[dict[str, Any], float]:
+    sweep_values = PRODUCTION_SWEEPS if profile == "production" else TEST_SWEEPS
+    result: dict[str, Any] = {}
+    tracked_overlaps: list[float] = []
+    baseline_te = _fundamental_te(baseline_modes)
+    baseline_profile = normalized_profile(baseline_te, x_um, values["a_um"])
+    device_members = {
+        "half_width_um": "a_um",
+        "core_index": "n_core",
+        "cladding_index": "n_clad",
+        "wavelength_um": "wavelength_um",
+    }
+    for sweep_name, member in device_members.items():
+        n_eff_values: list[float] = []
+        mode_counts: list[int] = []
+        guided_probabilities: list[float] = []
+        local_overlaps: list[float] = []
+        point_records: list[dict[str, Any]] = []
+        for sweep_value in sweep_values[sweep_name]:
+            point = dict(values)
+            point[member] = float(sweep_value)
+            point_modes = tuple(
+                enumerate_slab_modes(
+                    a_um=point["a_um"],
+                    n_core=point["n_core"],
+                    n_clad=point["n_clad"],
+                    wavelength_um=point["wavelength_um"],
+                    root_tolerance=point["root_tolerance"],
+                )
+            )
+            point_te = _fundamental_te(point_modes)
+            point_projection = _projection(
+                point_modes,
+                x_um,
+                a_um=point["a_um"],
+                sigma_um=values["sigma_um"],
+                offset_um=values["offset_um"],
+                phase_rad=values["phase_rad"],
+            )
+            point_profile = normalized_profile(point_te, x_um, point["a_um"])
+            overlap = abs(complex(np.trapezoid(baseline_profile * point_profile, x_um)))
+            local_overlaps.append(float(overlap))
+            tracked_overlaps.append(float(overlap))
+            n_eff_values.append(point_te.n_eff)
+            mode_counts.append(len(point_modes))
+            guided_probabilities.append(point_projection["guided_probability"])
+            point_records.append(
+                {
+                    "value": float(sweep_value),
+                    "V": normalized_frequency(
+                        point["a_um"],
+                        point["n_core"],
+                        point["n_clad"],
+                        point["wavelength_um"],
+                    ),
+                    "modes": [asdict(mode) for mode in point_modes],
+                    "complex_projections": dict(point_projection["amplitudes"]),
+                    "guided_probability": point_projection["guided_probability"],
+                    "radiation_or_unrepresented_probability": point_projection[
+                        "radiation_residual"
+                    ],
+                }
+            )
+        result[sweep_name] = {
+            "values": list(sweep_values[sweep_name]),
+            "fundamental_te_n_eff": n_eff_values,
+            "mode_count_te_tm": mode_counts,
+            "guided_probability": guided_probabilities,
+            "tracked_principal_overlap": local_overlaps,
+            "points": point_records,
+            "basis_policy": "modes_reenumerated_at_every_point",
+        }
+    for sweep_name, source_member in (
+        ("source_width_um", "sigma_um"),
+        ("source_offset_um", "offset_um"),
+    ):
+        guided_probabilities: list[float] = []
+        amplitudes: list[complex] = []
+        for sweep_value in sweep_values[sweep_name]:
+            source_values = dict(values)
+            source_values[source_member] = float(sweep_value)
+            projection = _projection(
+                baseline_modes,
+                x_um,
+                a_um=values["a_um"],
+                sigma_um=source_values["sigma_um"],
+                offset_um=source_values["offset_um"],
+                phase_rad=values["phase_rad"],
+            )
+            principal_name = _mode_key(baseline_te)
+            amplitudes.append(projection["amplitudes"][principal_name])
+            guided_probabilities.append(projection["guided_probability"])
+        result[sweep_name] = {
+            "values": list(sweep_values[sweep_name]),
+            "principal_te_amplitude": amplitudes,
+            "guided_probability": guided_probabilities,
+            "basis_policy": "accepted_basis_reused",
+        }
+    return result, min(tracked_overlaps, default=1.0)
+
+
+def _spectral_response(
+    baseline_modes: Sequence[SlabMode],
+    x_um: np.ndarray,
+    values: Mapping[str, float],
+    *,
+    profile: str,
+    sample_count: int | None = None,
+) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
+    count = (1 if profile == "test" else values["spectral_samples"]) if sample_count is None else int(sample_count)
+    if count == 1:
+        offsets = np.asarray([0.0])
+        mode_sets = (tuple(baseline_modes),)
+    else:
+        if count < 3 or count % 2 == 0:
+            raise ValueError("spectral sample count must be one or an odd integer at least three")
+        offsets = (
+            PRODUCTION_RELATIVE_FREQUENCIES
+            if count == len(PRODUCTION_RELATIVE_FREQUENCIES)
+            else np.linspace(-5e-4, 5e-4, count)
+        )
+        mode_sets = tuple(
+            enumerate_slab_modes(
+                a_um=values["a_um"],
+                n_core=values["n_core"],
+                n_clad=values["n_clad"],
+                wavelength_um=values["wavelength_um"] / (1.0 + float(offset)),
+                root_tolerance=values["root_tolerance"],
+            )
+            for offset in offsets
+        )
+    betas: list[float] = []
+    overlaps: list[complex] = []
+    profiles: list[np.ndarray] = []
+    k0_values: list[float] = []
+    for offset, modes in zip(offsets, mode_sets):
+        wavelength = values["wavelength_um"] / (1.0 + float(offset))
+        mode = _fundamental_te(modes)
+        projection = _projection(
+            modes,
+            x_um,
+            a_um=values["a_um"],
+            sigma_um=values["sigma_um"],
+            offset_um=values["offset_um"],
+            phase_rad=values["phase_rad"],
+        )
+        betas.append(mode.beta_per_um)
+        overlaps.append(projection["amplitudes"][_mode_key(mode)])
+        profiles.append(normalized_profile(mode, x_um, values["a_um"]))
+        k0_values.append(2.0 * math.pi / wavelength)
+    group_index = None
+    if len(k0_values) >= 3:
+        group_index = float(np.gradient(np.asarray(betas), np.asarray(k0_values))[len(betas) // 2])
+    carrier_omega = 2.0 * math.pi * c / (values["wavelength_um"] * 1e-6)
+    sigma_relative = values["spectral_bandwidth_rad_s"] / (2.0 * carrier_omega)
+    source_spectrum = np.exp(-0.5 * (offsets / sigma_relative) ** 2).astype(complex)
+    source_spectrum /= math.sqrt(float(np.sum(np.abs(source_spectrum) ** 2)))
+    modal_spectrum = np.asarray(overlaps, dtype=complex) * source_spectrum
+    time_scale_ps = 1e12 / values["spectral_bandwidth_rad_s"]
+    time_ps = np.linspace(-2.0 * time_scale_ps, 2.0 * time_scale_ps, 5)
+    angular_frequencies = carrier_omega * (1.0 + offsets)
+    space_time = np.zeros((len(time_ps), len(x_um)), dtype=complex)
+    for amplitude, mode_profile, omega in zip(modal_spectrum, profiles, angular_frequencies):
+        phase = np.exp(-1j * (omega - carrier_omega) * time_ps * 1e-12)
+        space_time += phase[:, None] * amplitude * mode_profile[None, :]
+    record = {
+        "relative_frequency_offsets": offsets.tolist(),
+        "angular_frequencies_rad_per_s": angular_frequencies.tolist(),
+        "fundamental_te_beta_per_um": betas,
+        "overlap_amplitude_c_m": overlaps,
+        "source_spectral_amplitude": source_spectrum,
+        "modal_spectral_amplitude": modal_spectrum,
+        "central_group_index": group_index,
+        "spectral_amplitude_convention": "f_m(omega_j)=c_m(omega_j) f_source(omega_j); discrete source sum |f_source|^2=1",
+    }
+    arrays = {
+        "spectral_relative_frequency_offsets": offsets,
+        "source_spectral_amplitude": source_spectrum,
+        "modal_spectral_amplitude": modal_spectrum,
+        "time_ps": time_ps,
+        "space_time_amplitude": space_time,
+    }
+    return record, arrays
+
+
+def _mode_records(
+    modes: Sequence[SlabMode], n_core: float, n_clad: float
+) -> list[dict[str, Any]]:
+    records = []
+    for mode in modes:
+        record = asdict(mode)
+        record["characteristic_residual"] = _characteristic_residual(mode, n_core, n_clad)
+        record["scalar_normalization"] = "unit_L2_over_infinite_x"
+        record["field_quantity"] = "E_y" if mode.polarization == "TE" else "H_y"
+        records.append(record)
+    return records
+
+
+def _write_figures(
+    staging: Path,
+    *,
+    values: Mapping[str, float],
+    x_um: np.ndarray,
+    modes: Sequence[SlabMode],
+    projection: Mapping[str, Any],
+    sweeps: Mapping[str, Any],
+    convergence: Mapping[str, Any],
+) -> None:
+    domain = values["domain_um"]
+    a_um = values["a_um"]
+    domain_boundary = np.asarray(
+        [[-domain, -0.35], [domain, -0.35], [domain, 0.35], [-domain, 0.35], [-domain, -0.35]]
+    )
+    core_boundary = np.asarray(
+        [[-a_um, -0.25], [a_um, -0.25], [a_um, 0.25], [-a_um, 0.25], [-a_um, -0.25]]
+    )
+    plot_geometry(
+        {"slab_core": core_boundary},
+        domain_boundary,
+        {"slab_core": f"n={values['n_core']:.3f}; cladding n={values['n_clad']:.3f}"},
+        staging / "1b_geometry.png",
+        "Experiment 1B geometry — symmetric slab, boundaries at x=±a",
+    )
+    all_profiles = {
+        _mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in modes
+    }
+    plot_sweep(
+        x_um,
+        all_profiles,
+        "x (µm)",
+        "signed unit-L2 scalar field",
+        staging / "1b_allowed_modes.png",
+        "Experiment 1B allowed modes — signed TE E_y and TM H_y profiles",
+    )
+    labels = tuple(projection["amplitudes"])
+    amplitudes = tuple(projection["amplitudes"].values())
+    ledger = {
+        "guided": projection["guided_probability"],
+        "radiation residual": projection["radiation_residual"],
+        "absorption": projection["material_absorption"],
+        "closure error": projection["closure_error"],
+    }
+    plot_projection(
+        labels,
+        amplitudes,
+        ledger,
+        staging / "1b_photon_projection.png",
+        "Experiment 1B photon projection — complex amplitudes and probability ledger",
+    )
+    spatial_series = {
+        "normalized source Re(g)": np.asarray(projection["source"]).real,
+        "guided reconstruction Re(psi)": np.asarray(projection["reconstructed"]).real,
+    }
+    spatial_series.update({f"mode {name}": profile for name, profile in projection["profiles"].items()})
+    plot_sweep(
+        x_um,
+        spatial_series,
+        "x (µm)",
+        "signed amplitude",
+        staging / "1b_spatial_amplitude.png",
+        "Experiment 1B spatial amplitude — normalized source and signed guided reconstruction",
+    )
+    first_sweep = next(iter(sweeps.values()))
+    point_axis = np.arange(len(first_sweep["values"]))
+    sweep_series = {
+        name: sweep["guided_probability"] for name, sweep in sweeps.items()
+    }
+    plot_sweep(
+        point_axis,
+        sweep_series,
+        "sweep point (ordered values recorded in JSON)",
+        "guided probability",
+        staging / "1b_parameter_sweeps.png",
+        "Experiment 1B parameter sweeps — half-width/index/wavelength/source-width/source-offset",
+    )
+    mesh_values = np.asarray(convergence["mesh_n_eff"])
+    domain_values = np.asarray(convergence["domain_n_eff"])
+    plot_convergence(
+        [f"level {index}" for index in range(len(mesh_values))],
+        {
+            "mesh_neff_drift": np.abs(mesh_values - mesh_values[-1]),
+            "domain_neff_drift": np.abs(domain_values - domain_values[-1]),
+        },
+        {
+            "mesh_neff_drift": MESH_NEFF_DRIFT_THRESHOLD,
+            "domain_neff_drift": DOMAIN_NEFF_DRIFT_THRESHOLD,
+        },
+        staging / "1b_convergence.png",
+        "Experiment 1B convergence — independent 1D FEM grid and domain checks",
+    )
+
+
+def run(parameters_path: Path, output_dir: Path, *, profile: str = "production") -> dict:
+    """Run Experiment 1B and atomically publish only after all gates pass."""
+    if profile not in {"production", "test"}:
+        raise ValueError("profile must be 'production' or 'test'")
+    parameter_path = Path(parameters_path).resolve()
+    output = Path(output_dir).resolve()
+    record = load_parameter_record(parameter_path)
+    if record["experiment_id"] != "1B":
+        raise ValueError("Experiment 1B driver requires an experiment_id of '1B'")
+    source_polarization = str(_q(record, "source", "polarization"))
+    if source_polarization != "TE":
+        raise ValueError(
+            "Experiment 1B accepted projection only supports the frozen TE source; "
+            "TM requires complementary-field reconstruction and common power normalization"
+        )
+    values = _baseline_values(record)
+    modes = tuple(
+        enumerate_slab_modes(
+            a_um=values["a_um"],
+            n_core=values["n_core"],
+            n_clad=values["n_clad"],
+            wavelength_um=values["wavelength_um"],
+            root_tolerance=values["root_tolerance"],
+        )
+    )
+    te0 = _fundamental_te(modes)
+    x_um = _coordinate_grid(values["domain_um"], values["spacing_um"])
+    projection = _projection(
+        modes,
+        x_um,
+        a_um=values["a_um"],
+        sigma_um=values["sigma_um"],
+        offset_um=values["offset_um"],
+        phase_rad=values["phase_rad"],
+    )
+    v = normalized_frequency(
+        values["a_um"], values["n_core"], values["n_clad"], values["wavelength_um"]
+    )
+    (
+        normalization_error,
+        baseline_orthogonality_error,
+        te_interface,
+        tm_interface,
+        parity_error,
+        decay_error,
+    ) = _profile_checks(
+        modes,
+        x_um,
+        a_um=values["a_um"],
+        n_core=values["n_core"],
+        n_clad=values["n_clad"],
+    )
+    orthogonality_error = max(
+        baseline_orthogonality_error, _multimode_orthogonality_error(values)
+    )
+    te0_name = _mode_key(te0)
+    te0_amplitude = projection["amplitudes"][te0_name]
+    analytic_decisions = (
+        _target_decision("V_target", v, ANALYTIC_TARGETS["V"]),
+        _target_decision("te0_u_target", te0.u, ANALYTIC_TARGETS["u"]),
+        _target_decision("te0_w_target", te0.w, ANALYTIC_TARGETS["w"]),
+        _target_decision("te0_neff_target", te0.n_eff, ANALYTIC_TARGETS["n_eff"]),
+        _target_decision(
+            "te0_overlap_amplitude_target",
+            abs(te0_amplitude),
+            ANALYTIC_TARGETS["overlap_amplitude"],
+        ),
+        _target_decision(
+            "te0_probability_target",
+            abs(te0_amplitude) ** 2,
+            ANALYTIC_TARGETS["probability"],
+        ),
+        _upper_bound_decision("te_interface_continuity", te_interface, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("tm_interface_continuity", tm_interface, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("normalization", normalization_error, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("orthogonality", orthogonality_error, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("parity", parity_error, ANALYTIC_TOLERANCE),
+        _upper_bound_decision("exponential_decay", decay_error, ANALYTIC_TOLERANCE),
+    )
+
+    numerical_modes = tuple(numerical_slab_modes_1d(record))
+    numerical_decision = require_numerical_agreement(
+        te0.n_eff, numerical_modes, tolerance=NUMERICAL_NEFF_TOLERANCE
+    )
+    numerical_fundamental = max(numerical_modes, key=lambda mode: mode["n_eff"])
+    convergence_record, mesh_neff, domain_neff, maximum_residual = _numerical_convergence(
+        record, profile=profile
+    )
+    sweeps, minimum_tracked_overlap = _sweeps(
+        modes, x_um, values, profile=profile
+    )
+    analytic_convergence_record, analytic_convergence_decisions = _analytic_convergence(
+        modes, values, profile=profile
+    )
+    convergence_record.update(analytic_convergence_record)
+    spectral, spectral_arrays = _spectral_response(
+        modes, x_um, values, profile=profile
+    )
+    spectral_decisions: tuple[GateDecision, ...] = ()
+    if profile == "production":
+        coarse_spectral, _ = _spectral_response(
+            modes, x_um, values, profile=profile, sample_count=5
+        )
+        spectral_drift = abs(
+            float(spectral["central_group_index"])
+            - float(coarse_spectral["central_group_index"])
+        )
+        convergence_record["spectral_sample_counts"] = [5, values["spectral_samples"]]
+        convergence_record["spectral_group_indices"] = [
+            coarse_spectral["central_group_index"],
+            spectral["central_group_index"],
+        ]
+        spectral_decisions = (
+            _upper_bound_decision(
+                "spectral_sampling_group_index_drift",
+                spectral_drift,
+                NUMERICAL_NEFF_TOLERANCE,
+            ),
+        )
+    else:
+        convergence_record["spectral_sampling_status"] = (
+            "single-carrier test profile; 5-versus-9 sample convergence is a production gate"
+        )
+    common_decisions = tuple(
+        evaluate_convergence(
+            mesh_neff=mesh_neff,
+            domain_neff=domain_neff,
+            power_errors=(projection["normalization_error"],),
+            residuals=(maximum_residual,),
+            tracked_overlaps=(minimum_tracked_overlap,),
+            closure_errors=(projection["closure_error"],),
+        )
+    )
+    decisions = (
+        analytic_decisions
+        + analytic_convergence_decisions
+        + (numerical_decision,)
+        + common_decisions
+        + spectral_decisions
+    )
+    require_all_gates(decisions)
+
+    convergence_record["analytic_n_eff"] = te0.n_eff
+    convergence_record["numerical_n_eff"] = numerical_fundamental["n_eff"]
+    convergence_record["analytic_numeric_neff_discrepancy"] = abs(
+        te0.n_eff - numerical_fundamental["n_eff"]
+    )
+    convergence_record["numerical_grid_spacing_um"] = numerical_fundamental[
+        "grid_spacing_um"
+    ]
+    convergence_record["numerical_domain_half_width_um"] = numerical_fundamental[
+        "domain_half_width_um"
+    ]
+    convergence_record["numerical_residual"] = numerical_fundamental["residual"]
+
+    status = "accepted" if profile == "production" else "test"
+    result_record: dict[str, Any] = {
+        "schema_version": RESULT_SCHEMA_VERSION,
+        "experiment_id": "1B",
+        "status": status,
+        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
+        "command": [
+            "python",
+            "run_1b.py",
+            "--parameters",
+            str(parameter_path),
+            "--output-dir",
+            str(output),
+            "--profile",
+            profile,
+        ],
+        "input_parameter_file_sha256": hashlib.sha256(parameter_path.read_bytes()).hexdigest(),
+        "scientific_parameter_sha256": canonical_scientific_parameter_hash(record),
+        "versions": {
+            "python": platform.python_version(),
+            "numpy": np.__version__,
+            "scipy": scipy.__version__,
+            "scikit-fem": skfem.__version__,
+            "matplotlib": mpl.__version__,
+        },
+        "inputs": {
+            "parameter_status": record["status"],
+            "profile": profile,
+            "half_width_um": values["a_um"],
+            "core_index": values["n_core"],
+            "cladding_index": values["n_clad"],
+            "vacuum_wavelength_um": values["wavelength_um"],
+            "domain_half_width_um": values["domain_um"],
+            "grid_spacing_um": values["spacing_um"],
+            "root_tolerance": values["root_tolerance"],
+            "quadrature_order": values["quadrature_order"],
+            "spectral_samples": 1 if profile == "test" else values["spectral_samples"],
+            "normalized_frequency_V": v,
+        },
+        "modes": _mode_records(modes, values["n_core"], values["n_clad"]),
+        "source": {
+            "polarization": source_polarization,
+            "gaussian_width_um": values["sigma_um"],
+            "lateral_offset_um": values["offset_um"],
+            "relative_phase_rad": values["phase_rad"],
+            "normalization": "unit_L2_on_declared_transverse_window",
+            "normalization_error": projection["normalization_error"],
+            "spectral_bandwidth_rad_per_s": float(
+                _q(record, "source", "spectral_bandwidth")
+            ),
+            "spectral_response": spectral,
+            "probability_ledger": {
+                "guided_probability": projection["guided_probability"],
+                "radiation_or_unrepresented_probability": projection[
+                    "radiation_residual"
+                ],
+                "material_absorption": projection["material_absorption"],
+                "reflection": "not modelled",
+                "probability_closure_error": projection["closure_error"],
+            },
+        },
+        "projections": [
+            {
+                "mode": name,
+                "complex_amplitude": amplitude,
+                "probability": abs(amplitude) ** 2,
+            }
+            for name, amplitude in projection["amplitudes"].items()
+        ],
+        "sweeps": sweeps,
+        "convergence": [convergence_record],
+        "acceptance": [asdict(decision) for decision in decisions],
+        "limitations": [
+            "TE E_y and TM H_y use separate scalar unit-L2 conventions; they are not compared as electromagnetic powers.",
+            "The independent 1D FEM check applies to the scalar TE equation with distant Dirichlet truncation.",
+            "Radiation residual is unrepresented source probability, not measured propagation loss.",
+            "Reflection is not determined by this uniform-guide eigenmode/projection calculation.",
+            "Material absorption is zero in the frozen lossless baseline.",
+        ],
+        "artifacts": {name: name for name in REQUIRED_ARTIFACTS},
+    }
+
+    field_arrays: dict[str, np.ndarray] = {
+        "x_um": x_um,
+        "index_profile": np.where(
+            np.abs(x_um) <= values["a_um"], values["n_core"], values["n_clad"]
+        ),
+        "source_amplitude": np.asarray(projection["source"], dtype=complex),
+        "guided_reconstruction": np.asarray(projection["reconstructed"], dtype=complex),
+        "te0_profile": normalized_profile(te0, x_um, values["a_um"]),
+        "te0_profile_gradient": np.gradient(
+            normalized_profile(te0, x_um, values["a_um"]), x_um
+        ),
+    }
+    field_arrays.update(spectral_arrays)
+    for mode in modes:
+        field_arrays[f"mode_{_mode_key(mode)}"] = normalized_profile(
+            mode, x_um, values["a_um"]
+        )
+
+    with staged_publication(output, REQUIRED_ARTIFACTS) as staging:
+        _write_figures(
+            staging,
+            values=values,
+            x_um=x_um,
+            modes=modes,
+            projection=projection,
+            sweeps=sweeps,
+            convergence=convergence_record,
+        )
+        write_complex_npz(field_arrays, staging / "1b_fields.npz")
+        write_results_json(result_record, staging / "1b_results.json")
+    return json.loads((output / "1b_results.json").read_text(encoding="utf-8"))
+
+
+def _default_parameters() -> Path:
+    return Path(__file__).resolve().parent / "baseline_parameters.json"
+
+
+def main(argv: Sequence[str] | None = None) -> int:
+    parser = argparse.ArgumentParser(description=__doc__)
+    parser.add_argument("--parameters", type=Path, default=_default_parameters())
+    parser.add_argument("--output-dir", type=Path, default=experiment_asset_dir("ch01", "slab"))
+    parser.add_argument("--profile", choices=("production", "test"), default="production")
+    arguments = parser.parse_args(argv)
+    run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
+    return 0
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/test_slab_analytic.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/test_slab_analytic.py
+from __future__ import annotations
+
+import json
+import math
+from pathlib import Path
+from unittest import TestCase, mock
+
+import numpy as np
+
+from experiments.common.convergence import ConvergenceError
+from experiments.common.photon_sources import slab_gaussian
+from experiments.ch01_single_waveguide.slab.slab_analytic import (
+    enumerate_slab_modes,
+    normalized_frequency,
+    normalized_profile,
+    numerical_slab_modes_1d,
+    require_numerical_agreement,
+)
+
+
+SLAB_DIRECTORY = Path(__file__).resolve().parent
+PARAMETERS_PATH = SLAB_DIRECTORY / "baseline_parameters.json"
+
+
+class SlabAnalyticTest(TestCase):
+    A_UM = 0.25
+    N_CORE = 2.0
+    N_CLAD = 1.44
+    WAVELENGTH_UM = 1.55
+    ROOT_TOLERANCE = 1e-12
+
+    def modes(self, *, a_um: float | None = None):
+        return tuple(
+            enumerate_slab_modes(
+                a_um=self.A_UM if a_um is None else a_um,
+                n_core=self.N_CORE,
+                n_clad=self.N_CLAD,
+                wavelength_um=self.WAVELENGTH_UM,
+                root_tolerance=self.ROOT_TOLERANCE,
+            )
+        )
+
+    def test_baseline_roots_match_literal_targets_and_avoid_poles_duplicates(self):
+        # Break caught: a wrong dispersion equation, a pole accepted as a root,
+        # or the same physical branch emitted twice.
+        v = normalized_frequency(
+            self.A_UM, self.N_CORE, self.N_CLAD, self.WAVELENGTH_UM
+        )
+        self.assertAlmostEqual(v, 1.406570, delta=1e-5)
+        modes = self.modes()
+        self.assertEqual(
+            [(mode.polarization, mode.parity, mode.order) for mode in modes],
+            [("TE", "even", 0), ("TM", "even", 0)],
+        )
+        self.assertEqual(
+            len({(mode.polarization, round(mode.u, 11)) for mode in modes}),
+            len(modes),
+        )
+        for mode in modes:
+            poles = (
+                [math.pi / 2]
+                if mode.parity == "even"
+                else [0.0, math.pi]
+            )
+            self.assertGreater(min(abs(mode.u - pole) for pole in poles), 1e-8)
+            self.assertGreater(mode.n_eff, self.N_CLAD)
+            self.assertLess(mode.n_eff, self.N_CORE)
+        te0 = next(mode for mode in modes if mode.polarization == "TE")
+        self.assertAlmostEqual(te0.u, 0.887759, delta=1e-5)
+        self.assertAlmostEqual(te0.w, 1.091019, delta=1e-5)
+        self.assertAlmostEqual(te0.n_eff, 1.797947, delta=1e-5)
+
+    def test_multimode_enumeration_covers_every_continuous_guided_branch(self):
+        # Break caught: scanning only the fundamental interval or crossing a
+        # tangent/cotangent singularity while bracketing.
+        modes = self.modes(a_um=1.0)
+        for polarization in ("TE", "TM"):
+            family = [mode for mode in modes if mode.polarization == polarization]
+            self.assertEqual([mode.order for mode in family], [0, 1, 2, 3])
+            self.assertEqual(
+                [mode.parity for mode in family], ["even", "odd", "even", "odd"]
+            )
+            self.assertTrue(
+                np.allclose(
+                    [mode.cutoff_v for mode in family],
+                    [0.0, math.pi / 2, math.pi, 3 * math.pi / 2],
+                    atol=1e-12,
+                    rtol=0.0,
+                )
+            )
+            self.assertTrue(all(mode.u < self.modes_v(1.0) for mode in family))
+
+    def test_branch_just_above_cutoff_uses_physical_endpoint_not_pole_offset(self):
+        # Break caught: subtracting the pole safety offset from u=V and losing
+        # the sign change of a root that approaches cutoff from below.
+        requested_v = math.pi / 2 + 1e-6
+        a_um = (
+            requested_v
+            * self.WAVELENGTH_UM
+            / (2 * math.pi * math.sqrt(self.N_CORE**2 - self.N_CLAD**2))
+        )
+        modes = self.modes(a_um=a_um)
+        for polarization in ("TE", "TM"):
+            odd = [
+                mode
+                for mode in modes
+                if mode.polarization == polarization and mode.order == 1
+            ]
+            self.assertEqual(len(odd), 1)
+            self.assertEqual(odd[0].parity, "odd")
+            self.assertLess(odd[0].u, requested_v)
+
+    def modes_v(self, a_um: float) -> float:
+        return normalized_frequency(
+            a_um, self.N_CORE, self.N_CLAD, self.WAVELENGTH_UM
+        )
+
+    def test_profiles_have_declared_parity_decay_and_interface_conditions(self):
+        # Break caught: exporting |field|, using the TE derivative condition
+        # for TM, or attaching the wrong evanescent tail.
+        a_um = 1.0
+        h = 1e-6
+        for mode in self.modes(a_um=a_um):
+            points = np.array([-0.63 * a_um, 0.63 * a_um])
+            values = normalized_profile(mode, points, a_um)
+            expected_sign = 1.0 if mode.parity == "even" else -1.0
+            self.assertAlmostEqual(values[0], expected_sign * values[1], delta=1e-11)
+
+            boundary = normalized_profile(
+                mode, np.array([a_um - h, a_um, a_um + h]), a_um
+            )
+            self.assertAlmostEqual(boundary[0], boundary[1], delta=2e-5)
+            self.assertAlmostEqual(boundary[1], boundary[2], delta=2e-5)
+            inside_derivative = (
+                normalized_profile(mode, np.array([a_um - h]), a_um)[0]
+                - normalized_profile(mode, np.array([a_um - 2 * h]), a_um)[0]
+            ) / h
+            outside_derivative = (
+                normalized_profile(mode, np.array([a_um + 2 * h]), a_um)[0]
+                - normalized_profile(mode, np.array([a_um + h]), a_um)[0]
+            ) / h
+            if mode.polarization == "TE":
+                self.assertAlmostEqual(
+                    inside_derivative, outside_derivative, delta=3e-4
+                )
+            else:
+                self.assertAlmostEqual(
+                    inside_derivative / self.N_CORE**2,
+                    outside_derivative / self.N_CLAD**2,
+                    delta=3e-4,
+                )
+
+            tail_step = a_um / mode.w
+            tail = normalized_profile(
+                mode,
+                np.array([a_um + tail_step, a_um + 2 * tail_step]),
+                a_um,
+            )
+            self.assertAlmostEqual(tail[1] / tail[0], math.exp(-1), delta=1e-11)
+
+    def test_profiles_are_unit_l2_and_orthogonal_in_physical_family_metric(self):
+        # Break caught: normalizing only on the core, discarding signed lobes,
+        # or using the wrong Sturm-Liouville inner product for TM.
+        a_um = 1.0
+        modes = self.modes(a_um=a_um)
+        smallest_w = min(mode.w for mode in modes)
+        extent = a_um * (1.0 + 18.0 / smallest_w)
+        x_um = np.linspace(-extent, extent, 120_001)
+        profiles = {
+            (mode.polarization, mode.order): normalized_profile(mode, x_um, a_um)
+            for mode in modes
+        }
+        for mode in modes:
+            norm = np.trapezoid(
+                profiles[(mode.polarization, mode.order)] ** 2, x_um
+            )
+            self.assertAlmostEqual(norm, 1.0, delta=2e-7)
+        index = np.where(np.abs(x_um) <= a_um, self.N_CORE, self.N_CLAD)
+        for polarization in ("TE", "TM"):
+            family = [mode for mode in modes if mode.polarization == polarization]
+            for left_index, left in enumerate(family):
+                for right in family[left_index + 1 :]:
+                    # Put quadrature endpoints exactly at both material
+                    # interfaces; otherwise the discontinuous TM weight adds
+                    # a first-order trapezoid artifact unrelated to the mode.
+                    regions = (
+                        (np.linspace(-extent, -a_um, 30_001), self.N_CLAD),
+                        (np.linspace(-a_um, a_um, 40_001), self.N_CORE),
+                        (np.linspace(a_um, extent, 30_001), self.N_CLAD),
+                    )
+                    overlap = 0.0
+                    for region_x, region_index in regions:
+                        weight = (
+                            1.0 if polarization == "TE" else 1.0 / region_index**2
+                        )
+                        overlap += np.trapezoid(
+                            normalized_profile(left, region_x, a_um)
+                            * normalized_profile(right, region_x, a_um)
+                            * weight,
+                            region_x,
+                        )
+                    self.assertAlmostEqual(overlap, 0.0, delta=2e-7)
+
+    def test_baseline_signed_gaussian_projection_matches_literal_target(self):
+        # Break caught: overlap of intensities/magnitudes instead of normalized
+        # signed amplitudes, or a changed Gaussian-width convention.
+        te0 = next(mode for mode in self.modes() if mode.polarization == "TE")
+        x_um = np.arange(-4.0, 4.0 + 0.0025 / 2, 0.0025)
+        source = slab_gaussian(
+            x_um, sigma_um=0.4, offset_um=0.0, phase_rad=0.0
+        )
+        source /= math.sqrt(float(np.trapezoid(np.abs(source) ** 2, x_um)))
+        overlap = np.trapezoid(
+            normalized_profile(te0, x_um, self.A_UM).conjugate() * source,
+            x_um,
+        )
+        self.assertAlmostEqual(overlap.real, 0.971998, delta=1e-5)
+        self.assertAlmostEqual(overlap.imag, 0.0, delta=1e-12)
+        self.assertAlmostEqual(abs(overlap) ** 2, 0.944780, delta=1e-5)
+
+
+class IndependentSlabCheckTest(TestCase):
+    def parameters(self):
+        return json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
+
+    def test_scikit_fem_fundamental_is_independent_and_agrees_with_analytic(self):
+        # Break caught: implementing the numerical check by calling the
+        # analytic enumerator, or assembling the generalized eigenproblem with
+        # the wrong sign/index units.
+        parameters = self.parameters()
+        with mock.patch(
+            "experiments.ch01_single_waveguide.slab.slab_analytic.enumerate_slab_modes",
+            side_effect=AssertionError("analytic enumeration must stay independent"),
+        ):
+            numerical = tuple(numerical_slab_modes_1d(parameters))
+        self.assertTrue(numerical)
+        fundamental = max(numerical, key=lambda mode: mode["n_eff"])
+        self.assertLess(abs(fundamental["n_eff"] - 1.797947), 1e-3)
+        self.assertLess(fundamental["residual"], 1e-8)
+
+    def test_shifted_analytic_target_is_rejected_by_independent_check(self):
+        # Break caught: a cross-check that records discrepancies but never
+        # enforces the frozen convergence tolerance.
+        numerical = tuple(numerical_slab_modes_1d(self.parameters()))
+        with self.assertRaisesRegex(ConvergenceError, "analytic_numeric_neff"):
+            require_numerical_agreement(
+                1.797947 + 0.002,
+                numerical,
+                tolerance=1e-3,
+            )
+
+    def test_scikit_fem_repeat_has_deterministic_eigenpair_diagnostics(self):
+        # Break caught: SciPy choosing a different implicit random start and
+        # changing serialized scientific values between identical runs.
+        first = tuple(numerical_slab_modes_1d(self.parameters()))
+        second = tuple(numerical_slab_modes_1d(self.parameters()))
+        self.assertEqual(first, second)
+
+
+if __name__ == "__main__":
+    import unittest
+
+    unittest.main()
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/test_run_1b.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/test_run_1b.py
+from __future__ import annotations
+
+import hashlib
+import json
+from pathlib import Path
+import tempfile
+from unittest import TestCase, mock
+
+import numpy as np
+from PIL import Image
+
+from experiments.common.convergence import ConvergenceError
+from experiments.common.experiment_artifacts import (
+    validate_artifact_inventory,
+    write_results_json,
+)
+from experiments.ch01_single_waveguide.slab import run_1b
+
+
+NOTES_ROOT = Path(__file__).resolve().parents[3]
+SLAB_DIRECTORY = Path(__file__).resolve().parent
+PARAMETERS_PATH = SLAB_DIRECTORY / "baseline_parameters.json"
+REAL_ASSET_DIRECTORY = NOTES_ROOT / "assets" / "experiments" / "ch01" / "slab"
+
+
+class Run1BTest(TestCase):
+    REQUIRED = (
+        "1b_geometry.png",
+        "1b_allowed_modes.png",
+        "1b_photon_projection.png",
+        "1b_spatial_amplitude.png",
+        "1b_parameter_sweeps.png",
+        "1b_convergence.png",
+        "1b_results.json",
+        "1b_fields.npz",
+    )
+
+    def temporary_output(self):
+        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task6-1b-")
+
+    @staticmethod
+    def hashes(directory: Path, names):
+        return {
+            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
+            for name in names
+        }
+
+    def test_test_profile_writes_exact_valid_inventory_and_all_scientific_gates(self):
+        # Break caught: missing/malformed artifacts, mesh leakage into the 1D
+        # workflow, untested analytic targets, or missing sweep families.
+        with self.temporary_output() as directory:
+            output = Path(directory)
+            result = run_1b.run(PARAMETERS_PATH, output, profile="test")
+            self.assertEqual(set(path.name for path in output.iterdir()), set(self.REQUIRED))
+            validate_artifact_inventory(output, self.REQUIRED)
+            self.assertEqual(result["status"], "test")
+            persisted = json.loads((output / "1b_results.json").read_text(encoding="utf-8"))
+            self.assertEqual(persisted, result)
+            self.assertEqual(persisted["inputs"]["parameter_status"], "planned")
+            self.assertAlmostEqual(
+                persisted["inputs"]["normalized_frequency_V"], 1.406570, delta=1e-5
+            )
+            ledger = persisted["source"]["probability_ledger"]
+            self.assertAlmostEqual(
+                ledger["guided_probability"] + ledger["radiation_or_unrepresented_probability"],
+                1.0,
+                delta=1e-12,
+            )
+            spectral = persisted["source"]["spectral_response"]
+            self.assertIn("source_spectral_amplitude", spectral)
+            self.assertIn("modal_spectral_amplitude", spectral)
+            self.assertNotIn("fundamental_te_spectral_amplitude", spectral)
+            self.assertTrue(all(gate["passed"] for gate in persisted["acceptance"]))
+            analytic_names = {
+                "V_target",
+                "te0_u_target",
+                "te0_w_target",
+                "te0_neff_target",
+                "te0_overlap_amplitude_target",
+                "te0_probability_target",
+                "te_interface_continuity",
+                "tm_interface_continuity",
+                "normalization",
+                "orthogonality",
+                "analytic_numeric_neff",
+                "parity",
+                "exponential_decay",
+                "root_tolerance_neff_drift",
+                "projection_grid_drift",
+                "quadrature_projection_drift",
+            }
+            self.assertTrue(
+                analytic_names.issubset({gate["name"] for gate in persisted["acceptance"]})
+            )
+            self.assertLess(
+                persisted["convergence"][0]["analytic_numeric_neff_discrepancy"],
+                1e-3,
+            )
+            self.assertEqual(
+                set(persisted["sweeps"]),
+                {
+                    "half_width_um",
+                    "core_index",
+                    "cladding_index",
+                    "wavelength_um",
+                    "source_width_um",
+                    "source_offset_um",
+                },
+            )
+            for name, sweep in persisted["sweeps"].items():
+                self.assertEqual(len(sweep["values"]), 2, name)
+                expected_policy = (
+                    "accepted_basis_reused"
+                    if name.startswith("source_")
+                    else "modes_reenumerated_at_every_point"
+                )
+                self.assertEqual(sweep["basis_policy"], expected_policy)
+                if not name.startswith("source_"):
+                    for point in sweep["points"]:
+                        self.assertIn("V", point)
+                        self.assertIn("modes", point)
+                        self.assertIn("complex_projections", point)
+                        self.assertTrue(
+                            {"u", "w", "parity", "cutoff_v", "beta_per_um", "n_eff"}
+                            .issubset(point["modes"][0])
+                        )
+            self.assertFalse(any(path.suffix == ".msh" for path in output.iterdir()))
+
+            with np.load(output / "1b_fields.npz", allow_pickle=False) as archive:
+                self.assertTrue(archive.files)
+                bases = {name.rsplit("_", 1)[0] for name in archive.files}
+                for base in bases:
+                    self.assertIn(f"{base}_real", archive.files)
+                    self.assertIn(f"{base}_imag", archive.files)
+                self.assertTrue(np.any(archive["te0_profile_gradient_real"] < 0))
+                self.assertTrue(np.any(archive["te0_profile_gradient_real"] > 0))
+                self.assertEqual(
+                    archive["source_amplitude_real"].shape,
+                    archive["source_amplitude_imag"].shape,
+                )
+                self.assertEqual(archive["space_time_amplitude_real"].ndim, 2)
+                self.assertEqual(
+                    archive["space_time_amplitude_real"].shape,
+                    archive["space_time_amplitude_imag"].shape,
+                )
+                self.assertIn("time_ps_real", archive.files)
+            for name in self.REQUIRED:
+                if name.endswith(".png"):
+                    with Image.open(output / name) as image:
+                        self.assertIn("Experiment 1B", image.info["Description"])
+
+    def test_device_sweeps_reenumerate_and_source_sweeps_reuse_baseline_basis(self):
+        # Break caught: reusing stale device modes or needlessly resolving the
+        # eigenproblem for source-only changes.
+        real_enumerate = run_1b.enumerate_slab_modes
+        with self.temporary_output() as directory, mock.patch.object(
+            run_1b, "enumerate_slab_modes", wraps=real_enumerate
+        ) as enumerator:
+            run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
+        # One baseline enumeration, one multimode orthogonality validation,
+        # one alternate root-tolerance solve, plus
+        # two points for each of four device/frequency sweep families; source
+        # and grid/quadrature sweeps add no calls.
+        self.assertEqual(enumerator.call_count, 11)
+
+    def test_profile_discontinuity_is_rejected_by_named_interface_gate(self):
+        # Break caught: publishing characteristic-equation residuals under an
+        # interface-continuity label without sampling the exported profile.
+        real_profile = run_1b.normalized_profile
+
+        def discontinuous_profile(mode, x_um, a_um):
+            values = real_profile(mode, x_um, a_um).copy()
+            if np.asarray(x_um).size <= 5:
+                values[np.asarray(x_um) > a_um] *= 1.05
+            return values
+
+        with self.temporary_output() as directory, mock.patch.object(
+            run_1b, "normalized_profile", side_effect=discontinuous_profile
+        ):
+            with self.assertRaisesRegex(ConvergenceError, "te_interface_continuity"):
+                run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
+            self.assertEqual(list(Path(directory).iterdir()), [])
+
+    def test_non_te_source_is_explicitly_rejected_before_publication(self):
+        # Break caught: reporting TM input while silently projecting the TE
+        # family and applying frozen TE regression targets.
+        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
+        parameters["source"]["polarization"]["value"] = "TM"
+        with tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task6-params-") as parameter_dir:
+            changed_path = Path(parameter_dir) / "parameters.json"
+            changed_path.write_text(json.dumps(parameters), encoding="utf-8")
+            with self.temporary_output() as directory:
+                with self.assertRaisesRegex(ValueError, "only supports the frozen TE"):
+                    run_1b.run(changed_path, Path(directory), profile="test")
+                self.assertEqual(list(Path(directory).iterdir()), [])
+
+    def test_failed_gate_publishes_nothing_and_preserves_prior_temporary_set(self):
+        # Break caught: replacing any prior accepted/test bytes before every
+        # scientific gate has passed.
+        with self.temporary_output() as directory:
+            output = Path(directory)
+            run_1b.run(PARAMETERS_PATH, output, profile="test")
+            prior_record = json.loads(
+                (output / "1b_results.json").read_text(encoding="utf-8")
+            )
+            prior_record["status"] = "accepted"
+            write_results_json(prior_record, output / "1b_results.json")
+            before = self.hashes(output, self.REQUIRED)
+            shifted = dict(run_1b.ANALYTIC_TARGETS)
+            shifted["n_eff"] += 0.01
+            with mock.patch.object(run_1b, "ANALYTIC_TARGETS", shifted):
+                with self.assertRaisesRegex(ConvergenceError, "te0_neff_target"):
+                    run_1b.run(PARAMETERS_PATH, output, profile="test")
+            self.assertEqual(before, self.hashes(output, self.REQUIRED))
+            validate_artifact_inventory(output, self.REQUIRED)
+            self.assertEqual(
+                json.loads((output / "1b_results.json").read_text(encoding="utf-8"))[
+                    "status"
+                ],
+                "accepted",
+            )
+            self.assertFalse(
+                any(
+                    path.name.startswith((".staging-", ".backup-"))
+                    for path in output.iterdir()
+                )
+            )
+
+        with self.temporary_output() as empty_directory:
+            output = Path(empty_directory)
+            shifted = dict(run_1b.ANALYTIC_TARGETS)
+            shifted["n_eff"] += 0.01
+            with mock.patch.object(run_1b, "ANALYTIC_TARGETS", shifted):
+                with self.assertRaises(ConvergenceError):
+                    run_1b.run(PARAMETERS_PATH, output, profile="test")
+            self.assertEqual(list(output.iterdir()), [])
+
+    def test_real_asset_directory_and_frozen_parameter_status_are_untouched(self):
+        # Break caught: a test-profile run mutating production assets or
+        # prematurely advancing the frozen baseline to implemented.
+        before = {
+            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
+            for path in REAL_ASSET_DIRECTORY.iterdir()
+            if path.is_file()
+        }
+        with self.temporary_output() as directory:
+            run_1b.run(PARAMETERS_PATH, Path(directory), profile="test")
+        after = {
+            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
+            for path in REAL_ASSET_DIRECTORY.iterdir()
+            if path.is_file()
+        }
+        self.assertEqual(before, after)
+        self.assertEqual(set(after), {"README.md"})
+        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
+        self.assertEqual(parameters["status"], "planned")
+
+
+if __name__ == "__main__":
+    import unittest
+
+    unittest.main()
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/__init__.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/__init__.py
+"""Single-waveguide experiment implementations."""
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/__init__.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/slab/__init__.py
+"""Experiment 1B symmetric-slab implementation."""
+

```

## Current compatibility-test view

```python
from pathlib import Path
from copy import deepcopy
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common.parameter_schema import load_parameter_record


NOTES_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
REQUIRED_STAGES = (
    "Stage 1 — Present the complete equation and conditions",
    "Stage 2 — Solve and calculate the allowed modes",
    "Stage 3 — Define the photon and calculate its amplitudes",
    "Stage 4 — Generate the required pictures",
    "Stage 5 — Study parameters and determine function",
)
CASES = (
    ("ch01_single_waveguide/slab", "1B"),
    ("ch01_single_waveguide/rectangular", "1C"),
    ("ch01_single_waveguide/triangular", "1D"),
    ("ch02_two_waveguides/uniform_pair", "2A"),
)
RECORD_CONTRACTS = {
    "1B": {
        "solver": {"name": "analytic-and-scikit-fem", "version": {"scipy": "1.18.0", "scikit-fem": "12.0.2"}},
        "sections": {
            "geometry": {"half_width": "um"},
            "materials": {
                "core_index": "1", "cladding_index": "1",
                "material_dispersion_model": "label", "absorption_imag_epsilon": "1",
            },
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {
                "polarization": "label", "gaussian_width": "um", "lateral_offset": "um",
                "relative_phase": "rad", "spectral_bandwidth": "rad/s",
            },
            "numerical": {
                "domain_half_width": "um", "grid_spacing": "um",
                "quadrature_order": "count", "root_tolerance": "1", "spectral_samples": "count",
            },
        },
        "outputs": {
            "V", "mode_count", "parity", "cutoff", "beta", "effective_index", "group_index",
            "complex_mode_fields", "complex_overlap", "spectral_amplitude", "guided_probability",
            "radiation_residual", "material_absorption", "reconstructed_space_time_amplitude",
            "convergence_records",
        },
    },
    "1C": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"width": "um", "height": "um", "aspect_ratio": "1", "corner_radius": "um", "sidewall_angle": "deg"},
            "materials": {"core_index": "1", "upper_cladding_index": "1", "lower_cladding_index": "1", "substrate_index": "1", "material_dispersion_model": "label", "anisotropy_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"waist_x": "um", "waist_y": "um", "offset_x": "um", "offset_y": "um", "jones_x": "complex-amplitude", "jones_y": "complex-amplitude", "relative_phase": "rad", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "mesh_size": "um", "corner_refinement_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"V", "mode_count", "beta", "effective_index", "complex_mode_fields", "complex_overlap", "guided_probability", "convergence_records", "group_index", "polarization_fraction", "effective_area", "confinement", "longitudinal_poynting_flux"},
    },
    "1D": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"base_width": "um", "height": "um", "apex_angle": "deg", "sidewall_angle": "deg", "orientation_angle": "deg", "corner_radius": "um", "exact_vertices": "coordinate-list"},
            "materials": {"core_index": "1", "cladding_index": "1", "substrate_index": "1", "material_dispersion_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"waist_x": "um", "waist_y": "um", "offset_x": "um", "offset_y": "um", "jones_x": "complex-amplitude", "jones_y": "complex-amplitude", "relative_phase": "rad", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "bulk_mesh_size": "um", "corner_refinement_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"V", "mode_count", "beta", "effective_index", "complex_mode_fields", "complex_overlap", "guided_probability", "convergence_records", "group_index", "polarization_fraction", "effective_area", "confinement", "longitudinal_poynting_flux", "corner_field_convergence", "symmetry_classification"},
    },
    "2A": {
        "solver": {"name": "femwell", "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}},
        "sections": {
            "geometry": {"guide_a_experiment": "experiment-id", "guide_b_experiment": "experiment-id", "edge_gap": "um", "lateral_offset": "um", "vertical_offset": "um", "orientation_difference": "deg", "width_mismatch": "um", "height_mismatch": "um"},
            "materials": {"guide_a_material_model": "label", "guide_b_material_model": "label", "index_mismatch": "1", "material_dispersion_model": "label", "anisotropy_model": "label", "absorption_imag_epsilon": "1"},
            "wavelength": {"vacuum_wavelength": "um"},
            "source": {"excited_guide": "label", "guide_a_amplitude": "complex-amplitude", "guide_b_amplitude": "complex-amplitude", "relative_phase": "rad", "polarization": "label", "spectral_bandwidth": "rad/s"},
            "numerical": {"mesh_order": "count", "core_mesh_size": "um", "gap_mesh_size": "um", "cladding_mesh_size": "um", "domain_width": "um", "domain_height": "um", "pml_thickness": "um", "eigenvalue_search_center": "1", "requested_mode_count": "count", "eigensolver_tolerance": "1", "spectral_samples": "count"},
        },
        "outputs": {"isolated_mode_data", "global_supermode_fields", "beta_plus", "beta_minus", "delta_beta", "kappa", "detuning", "maximum_transfer", "length_50_50", "length_transfer", "localized_complex_amplitudes", "convergence_records", "global_mode_classification", "global_propagation_constants", "gram_matrix", "projected_beta_matrix", "onsite_beta_a", "onsite_beta_b", "generalized_rabi_frequency", "isolated_to_onsite_discrepancy", "basis_validity_residual", "localized_basis_transformation", "group_response", "dispersion_bandwidth", "desired_guide_power", "unwanted_guided_power", "leaky_radiative_power", "absorption", "numerical_residual"},
    },
}


class EnvironmentStructureTest(unittest.TestCase):
    def test_authoritative_notes_remain_at_root(self):
        self.assertTrue((NOTES_ROOT / "notes.md").is_file())
        self.assertTrue((NOTES_ROOT / "notes_experiment.md").is_file())

    def test_environment_declarations_exist(self):
        for relative in (
            "README.md",
            "environment/README.md",
            "environment/requirements-win.txt",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_file(), relative)

    def test_direct_dependencies_are_declared(self):
        text = (EXPERIMENTS_ROOT / "environment/requirements-win.txt").read_text(
            encoding="utf-8"
        ).lower()
        for name in (
            "numpy", "scipy", "matplotlib", "pillow", "shapely",
            "gmsh", "meshio", "scikit-fem", "femwell", "pytest",
        ):
            self.assertIn(name, text)

    def test_setup_script_bootstraps_only_a_safe_local_environment(self):
        """Reject setup code that can bypass the local-environment safeguards."""
        text = (EXPERIMENTS_ROOT / "environment/setup_environment.ps1").read_text(
            encoding="utf-8"
        )
        for required in (
            "$PSScriptRoot",
            ".venv",
            "-m venv",
            "requirements-win.txt",
            "requirements-win.lock",
            "verify_environment.py",
            "Start-Transcript",
            "$ErrorActionPreference = 'Stop'",
            "Assert-NotReparsePoint",
            "$NotesPrefix",
            "StartsWith",
            "try {",
            "finally {",
            "Stop-Transcript",
            "[guid]::NewGuid()",
            "[switch]$RefreshLock",
            "setup-output-",
            "Tee-Object",
            "Select-RequirementsFile",
        ):
            self.assertIn(required, text)
        self.assertIn(
            "$BootstrapPython = 'C:\\Users\\29440\\.cache\\codex-runtimes"
            "\\codex-primary-runtime\\dependencies\\python\\python.exe'",
            text,
        )
        self.assertGreaterEqual(text.count("& $VenvPython -m pip"), 3)
        self.assertNotIn("& $BootstrapPython -m pip", text)
        self.assertGreaterEqual(text.count("$LASTEXITCODE"), 1)
        self.assertNotIn("Start-Transcript -LiteralPath $TranscriptPath -Force", text)
        for forbidden in ("--user", "Remove-Item", "wsl"):
            self.assertNotIn(forbidden, text)

    def _assert_record_contract(self, record, experiment_id):
        contract = RECORD_CONTRACTS[experiment_id]
        self.assertEqual(
            set(record),
            {"experiment_id", "title", "status", "solver", "geometry", "materials", "wavelength", "source", "numerical", "requested_outputs"},
        )
        self.assertEqual(record["experiment_id"], experiment_id)
        self.assertEqual(record["status"], "planned")
        self.assertEqual(record["solver"], contract["solver"])
        for section_name, expected_inventory in contract["sections"].items():
            section = record[section_name]
            self.assertEqual(
                {name: quantity["unit"] for name, quantity in section.items()},
                expected_inventory,
                (experiment_id, section_name),
            )
        self.assertEqual(set(record["requested_outputs"]), contract["outputs"])
        self.assertEqual(len(record["requested_outputs"]), len(contract["outputs"]))
        if experiment_id == "1B":
            self.assertEqual(record["materials"]["absorption_imag_epsilon"], {"value": 0.0, "unit": "1"})

    def test_planned_source_and_asset_directories_exist(self):
        for relative in (
            "ch01_single_waveguide/slab",
            "ch01_single_waveguide/rectangular",
            "ch01_single_waveguide/triangular",
            "ch02_two_waveguides/uniform_pair",
        ):
            self.assertTrue((EXPERIMENTS_ROOT / relative).is_dir(), relative)
        for relative in (
            "ch01/slab/README.md",
            "ch01/rectangular/README.md",
            "ch01/triangular/README.md",
            "ch02/uniform_pair/README.md",
        ):
            self.assertTrue(
                (NOTES_ROOT / "assets" / "experiments" / relative).is_file(),
                relative,
            )

    def test_planned_experiment_records_and_scaffolds_are_complete(self):
        for relative, experiment_id in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self._assert_record_contract(record, experiment_id)

            text = (experiment_dir / "README.md").read_text(encoding="utf-8")
            positions = [text.index(stage) for stage in REQUIRED_STAGES]
            self.assertEqual(positions, sorted(positions))

    def _assert_scaffold_inventory(self, experiment_dir):
        allowed_paths = {".gitkeep", "README.md", "baseline_parameters.json"}
        if experiment_dir.resolve() == (EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab").resolve():
            allowed_paths.update(
                {
                    "__init__.py",
                    "slab_analytic.py",
                    "run_1b.py",
                    "test_slab_analytic.py",
                    "test_run_1b.py",
                }
            )
        descendants = [
            path
            for path in experiment_dir.rglob("*")
            if "__pycache__" not in path.relative_to(experiment_dir).parts
        ]
        relative_paths = {
            path.relative_to(experiment_dir).as_posix() for path in descendants
        }
        descendant_directories = {
            path.relative_to(experiment_dir).as_posix()
            for path in descendants
            if path.is_dir()
        }
        self.assertFalse(descendant_directories, (experiment_dir, descendant_directories))
        self.assertTrue(relative_paths.issubset(allowed_paths), (experiment_dir, relative_paths))
        return relative_paths

    def test_planned_directories_contain_only_declared_sources_and_remain_planned(self):
        """Reject result artifacts or an implemented status in planned experiments."""
        for relative, _ in CASES:
            experiment_dir = EXPERIMENTS_ROOT / relative
            files = self._assert_scaffold_inventory(experiment_dir)
            self.assertTrue(files, relative)
            self.assertFalse(
                any("result" in name.lower() for name in files), (relative, files)
            )
            record = load_parameter_record(experiment_dir / "baseline_parameters.json")
            self.assertEqual(record["status"], "planned", relative)

    def test_planned_inventory_rejects_nested_result_artifacts(self):
        """Reject a nested results tree before it can evade the scaffold guard."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            experiment_dir = Path(temporary_directory)
            results_dir = experiment_dir / "results"
            results_dir.mkdir()
            (results_dir / "artifact.json").write_text("{}\n", encoding="utf-8")

            with self.assertRaises(AssertionError):
                self._assert_scaffold_inventory(experiment_dir)

    def _assert_asset_inventory(self, asset_dir):
        descendants = list(asset_dir.rglob("*"))
        relative_paths = {
            path.relative_to(asset_dir).as_posix() for path in descendants
        }
        self.assertEqual(relative_paths, {"README.md"}, (asset_dir, relative_paths))

    def test_planned_asset_directories_contain_exactly_their_readme(self):
        for relative in (
            "ch01/slab", "ch01/rectangular", "ch01/triangular", "ch02/uniform_pair",
        ):
            self._assert_asset_inventory(NOTES_ROOT / "assets" / "experiments" / relative)

    def test_record_contract_rejects_missing_required_output(self):
        record = load_parameter_record(
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab" / "baseline_parameters.json"
        )
        record = deepcopy(record)
        record["requested_outputs"].remove("beta")

        with self.assertRaises(AssertionError):
            self._assert_record_contract(record, "1B")

    def test_record_contract_rejects_missing_required_field(self):
        record = load_parameter_record(
            EXPERIMENTS_ROOT / "ch02_two_waveguides" / "uniform_pair" / "baseline_parameters.json"
        )
        record = deepcopy(record)
        del record["numerical"]["gap_mesh_size"]

        with self.assertRaises(AssertionError):
            self._assert_record_contract(record, "2A")

    def test_planned_asset_inventory_rejects_nested_result_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            asset_dir = Path(temporary_directory)
            nested = asset_dir / "results"
            nested.mkdir()
            (nested / "artifact.json").write_text("{}\n", encoding="utf-8")
            (asset_dir / "README.md").write_text("placeholder\n", encoding="utf-8")

            with self.assertRaises(AssertionError):
                self._assert_asset_inventory(asset_dir)


if __name__ == "__main__":
    unittest.main()


```
