"""Experiment 1B analytic slab driver with independent 1D FEM validation."""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import sys
from typing import Any, Mapping, Sequence


def _absolute_path_key(value: object) -> str | None:
    """Return a lexical key for an absolute path without following it."""
    try:
        raw_path = os.fspath(value)
    except TypeError:
        return None
    if not isinstance(raw_path, str) or not raw_path:
        return None
    if not Path(raw_path).is_absolute():
        return None
    return os.path.normcase(os.path.normpath(raw_path))


def _bootstrap_direct_execution_imports() -> None:
    """Expose the validated Notes 7 package root for direct file execution."""
    if __package__ not in {None, ""}:
        return
    driver_path = Path(__file__).resolve()
    expected_ancestors = (
        "slab",
        "ch01_single_waveguide",
        "experiments",
        "07_photon_modes_waveguides_and_loss",
        "notes",
    )
    actual_ancestors = tuple(driver_path.parents[index].name for index in range(5))
    notes_root = driver_path.parents[3]
    expected_driver = (
        notes_root
        / "experiments"
        / "ch01_single_waveguide"
        / "slab"
        / "run_1b.py"
    )
    if actual_ancestors != expected_ancestors or driver_path != expected_driver:
        raise RuntimeError(
            "direct Experiment 1B entry point has an unexpected Notes 7 ancestry"
        )
    if not (notes_root / "experiments" / "__init__.py").is_file():
        raise RuntimeError("validated Notes 7 experiments package is missing")
    notes_root_text = str(notes_root)
    notes_root_key = _absolute_path_key(notes_root_text)
    sys.path[:] = [
        entry
        for entry in sys.path
        if _absolute_path_key(entry) != notes_root_key
    ]
    sys.path.insert(0, notes_root_text)


_bootstrap_direct_execution_imports()

import matplotlib

matplotlib.use("Agg")
import matplotlib as mpl
import numpy as np
import scipy
import skfem
from numpy.polynomial.legendre import leggauss
from scipy.constants import c

from experiments.common.convergence import (
    DOMAIN_NEFF_DRIFT_THRESHOLD,
    EIGENPAIR_RESIDUAL_THRESHOLD,
    MESH_NEFF_DRIFT_THRESHOLD,
    PROBABILITY_CLOSURE_THRESHOLD,
    GateDecision,
    evaluate_convergence,
    require_all_gates,
)
from experiments.common.experiment_artifacts import (
    RESULT_SCHEMA_VERSION,
    canonical_scientific_parameter_hash,
    staged_publication,
    write_complex_npz,
    write_results_json,
)
from experiments.common.experiment_plots import (
    plot_convergence,
    plot_geometry,
    plot_projection,
    plot_sweep,
)
from experiments.common.parameter_schema import (
    load_parameter_record,
    quantity_value,
    validate_parameter_record,
)
from experiments.common.paths import experiment_asset_dir
from experiments.common.photon_sources import slab_gaussian
from experiments.ch01_single_waveguide.slab.slab_analytic import (
    SlabMode,
    enumerate_slab_modes,
    normalized_frequency,
    normalized_profile,
    numerical_slab_modes_1d,
    require_numerical_agreement,
)


ANALYTIC_TARGETS = {
    "V": 1.406570,
    "u": 0.887759,
    "w": 1.091019,
    "n_eff": 1.797947,
    "overlap_amplitude": 0.971998,
    "probability": 0.944780,
}
ANALYTIC_TOLERANCE = 1e-5
NUMERICAL_NEFF_TOLERANCE = 1e-3
REQUIRED_ARTIFACTS = (
    "1b_geometry.png",
    "1b_allowed_modes.png",
    "1b_photon_projection.png",
    "1b_spatial_amplitude.png",
    "1b_parameter_sweeps.png",
    "1b_convergence.png",
    "1b_results.json",
    "1b_fields.npz",
)
PRODUCTION_SWEEPS = {
    "half_width_um": (0.20, 0.25, 0.30),
    "core_index": (1.90, 2.00, 2.10),
    "cladding_index": (1.42, 1.44, 1.46),
    "wavelength_um": (1.50, 1.55, 1.60),
    "source_width_um": (0.30, 0.40, 0.50),
    "source_offset_um": (-0.25, 0.0, 0.25),
}
TEST_SWEEPS = {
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
SPECTRAL_SIGMA_RELATIVE = 1e-3


def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
    return quantity_value(record, section, name)


def _baseline_values(record: Mapping[str, Any]) -> dict[str, float]:
    return {
        "a_um": float(_q(record, "geometry", "half_width")),
        "n_core": float(_q(record, "materials", "core_index")),
        "n_clad": float(_q(record, "materials", "cladding_index")),
        "wavelength_um": float(_q(record, "wavelength", "vacuum_wavelength")),
        "sigma_um": float(_q(record, "source", "gaussian_width")),
        "offset_um": float(_q(record, "source", "lateral_offset")),
        "phase_rad": float(_q(record, "source", "relative_phase")),
        "domain_um": float(_q(record, "numerical", "domain_half_width")),
        "spacing_um": float(_q(record, "numerical", "grid_spacing")),
        "root_tolerance": float(_q(record, "numerical", "root_tolerance")),
        "quadrature_order": int(_q(record, "numerical", "quadrature_order")),
        "spectral_samples": int(_q(record, "numerical", "spectral_samples")),
        "spectral_bandwidth_rad_s": float(_q(record, "source", "spectral_bandwidth")),
    }


def _coordinate_grid(domain_um: float, spacing_um: float) -> np.ndarray:
    point_count = int(round(2.0 * domain_um / spacing_um)) + 1
    return np.linspace(-domain_um, domain_um, point_count)


def _mode_key(mode: SlabMode) -> str:
    return f"{mode.polarization}_{mode.parity}_{mode.order}"


def _projection(
    modes: Sequence[SlabMode],
    x_um: np.ndarray,
    *,
    a_um: float,
    sigma_um: float,
    offset_um: float,
    phase_rad: float,
    polarization: str = "TE",
) -> dict[str, Any]:
    source = slab_gaussian(
        x_um,
        sigma_um=sigma_um,
        offset_um=offset_um,
        phase_rad=phase_rad,
    )
    source_norm = float(np.trapezoid(np.abs(source) ** 2, x_um))
    source = source / math.sqrt(source_norm)
    normalization_error = abs(float(np.trapezoid(np.abs(source) ** 2, x_um)) - 1.0)
    compatible = tuple(mode for mode in modes if mode.polarization == polarization)
    if not compatible:
        raise RuntimeError(f"no {polarization} guided slab mode")
    profiles = {
        _mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in compatible
    }
    amplitudes = {
        _mode_key(mode): complex(
            np.trapezoid(profiles[_mode_key(mode)].conjugate() * source, x_um)
        )
        for mode in compatible
    }
    guided_probability = float(sum(abs(value) ** 2 for value in amplitudes.values()))
    radiation_residual = max(0.0, 1.0 - guided_probability)
    closure_error = abs(guided_probability + radiation_residual - 1.0)
    reconstructed = np.zeros_like(source, dtype=complex)
    for name, amplitude in amplitudes.items():
        reconstructed += amplitude * profiles[name]
    return {
        "source": source,
        "profiles": profiles,
        "amplitudes": amplitudes,
        "guided_probability": guided_probability,
        "radiation_residual": radiation_residual,
        "material_absorption": 0.0,
        "reflection_not_modelled": 0.0,
        "closure_error": closure_error,
        "normalization_error": normalization_error,
        "reconstructed": reconstructed,
    }


def _characteristic_residual(mode: SlabMode, n_core: float, n_clad: float) -> float:
    left = mode.u * math.tan(mode.u) if mode.parity == "even" else -mode.u / math.tan(mode.u)
    factor = 1.0 if mode.polarization == "TE" else n_core**2 / n_clad**2
    return abs(left - factor * mode.w)


def _profile_checks(
    modes: Sequence[SlabMode],
    x_um: np.ndarray,
    *,
    a_um: float,
    n_core: float,
    n_clad: float,
) -> tuple[float, float, float, float, float, float]:
    profiles = {_mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in modes}
    normalization_error = max(
        abs(float(np.trapezoid(profile**2, x_um)) - 1.0)
        for profile in profiles.values()
    )
    orthogonality_error = 0.0
    index = np.where(np.abs(x_um) <= a_um, n_core, n_clad)
    for polarization in ("TE", "TM"):
        family = [mode for mode in modes if mode.polarization == polarization]
        weight = np.ones_like(x_um) if polarization == "TE" else 1.0 / index**2
        for left_index, left in enumerate(family):
            for right in family[left_index + 1 :]:
                overlap = np.trapezoid(
                    profiles[_mode_key(left)] * profiles[_mode_key(right)] * weight,
                    x_um,
                )
                orthogonality_error = max(orthogonality_error, abs(float(overlap)))
    interface_residuals = {"TE": 0.0, "TM": 0.0}
    parity_error = 0.0
    decay_error = 0.0
    derivative_step = a_um * 1e-6
    for mode in modes:
        profile = profiles[_mode_key(mode)]
        expected = profile[::-1] if mode.parity == "even" else -profile[::-1]
        parity_error = max(parity_error, float(np.max(np.abs(profile - expected))))
        for sign in (-1.0, 1.0):
            boundary = sign * a_um
            outside = np.nextafter(boundary, sign * math.inf)
            field_values = normalized_profile(
                mode, np.asarray([boundary, outside]), a_um
            )
            field_residual = abs(float(field_values[0] - field_values[1]))
            if sign > 0:
                inside_x = np.asarray(
                    [boundary, boundary - derivative_step, boundary - 2 * derivative_step]
                )
                outside_x = np.asarray(
                    [boundary, boundary + derivative_step, boundary + 2 * derivative_step]
                )
                inside_values = normalized_profile(mode, inside_x, a_um)
                outside_values = normalized_profile(mode, outside_x, a_um)
                inside_derivative = (
                    3 * inside_values[0] - 4 * inside_values[1] + inside_values[2]
                ) / (2 * derivative_step)
                outside_derivative = (
                    -3 * outside_values[0] + 4 * outside_values[1] - outside_values[2]
                ) / (2 * derivative_step)
            else:
                inside_x = np.asarray(
                    [boundary, boundary + derivative_step, boundary + 2 * derivative_step]
                )
                outside_x = np.asarray(
                    [boundary, boundary - derivative_step, boundary - 2 * derivative_step]
                )
                inside_values = normalized_profile(mode, inside_x, a_um)
                outside_values = normalized_profile(mode, outside_x, a_um)
                inside_derivative = (
                    -3 * inside_values[0] + 4 * inside_values[1] - inside_values[2]
                ) / (2 * derivative_step)
                outside_derivative = (
                    3 * outside_values[0] - 4 * outside_values[1] + outside_values[2]
                ) / (2 * derivative_step)
            if mode.polarization == "TM":
                inside_derivative /= n_core**2
                outside_derivative /= n_clad**2
            interface_residuals[mode.polarization] = max(
                interface_residuals[mode.polarization],
                field_residual,
                abs(float(inside_derivative - outside_derivative)),
            )
        tail_step = a_um / mode.w
        tail = normalized_profile(
            mode, np.asarray([a_um + tail_step, a_um + 2 * tail_step]), a_um
        )
        decay_error = max(decay_error, abs(float(tail[1] / tail[0]) - math.exp(-1)))
    return (
        normalization_error,
        orthogonality_error,
        interface_residuals["TE"],
        interface_residuals["TM"],
        parity_error,
        decay_error,
    )


def _multimode_orthogonality_error(values: Mapping[str, float]) -> float:
    validation_a = 4.0 * values["a_um"]
    modes = tuple(
        enumerate_slab_modes(
            a_um=validation_a,
            n_core=values["n_core"],
            n_clad=values["n_clad"],
            wavelength_um=values["wavelength_um"],
            root_tolerance=values["root_tolerance"],
        )
    )
    smallest_w = min(mode.w for mode in modes)
    extent = validation_a * (1.0 + 18.0 / smallest_w)
    regions = (
        (np.linspace(-extent, -validation_a, 20_001), values["n_clad"]),
        (np.linspace(-validation_a, validation_a, 30_001), values["n_core"]),
        (np.linspace(validation_a, extent, 20_001), values["n_clad"]),
    )
    maximum = 0.0
    for polarization in ("TE", "TM"):
        family = [mode for mode in modes if mode.polarization == polarization]
        for left_index, left in enumerate(family):
            for right in family[left_index + 1 :]:
                overlap = 0.0
                for region_x, index in regions:
                    weight = 1.0 if polarization == "TE" else 1.0 / index**2
                    overlap += float(
                        np.trapezoid(
                            normalized_profile(left, region_x, validation_a)
                            * normalized_profile(right, region_x, validation_a)
                            * weight,
                            region_x,
                        )
                    )
                maximum = max(maximum, abs(overlap))
    return maximum


def _composite_gauss_integral(x_edges: np.ndarray, values_function, order: int) -> complex:
    nodes, weights = leggauss(int(order))
    left = x_edges[:-1]
    right = x_edges[1:]
    midpoints = 0.5 * (left + right)
    half_widths = 0.5 * (right - left)
    sample_points = midpoints[:, None] + half_widths[:, None] * nodes[None, :]
    values = np.asarray(values_function(sample_points.reshape(-1))).reshape(sample_points.shape)
    return complex(np.sum(half_widths[:, None] * weights[None, :] * values))


def _analytic_convergence(
    modes: Sequence[SlabMode], values: Mapping[str, float], *, profile: str
) -> tuple[dict[str, Any], tuple[GateDecision, ...]]:
    te0 = _fundamental_te(modes)
    alternate_tolerance = max(values["root_tolerance"] * 1e4, 1e-8)
    root_tolerances = (alternate_tolerance, values["root_tolerance"])
    alternate_modes = tuple(
        enumerate_slab_modes(
            a_um=values["a_um"],
            n_core=values["n_core"],
            n_clad=values["n_clad"],
            wavelength_um=values["wavelength_um"],
            root_tolerance=alternate_tolerance,
        )
    )
    root_neff = (_fundamental_te(alternate_modes).n_eff, te0.n_eff)
    grid_spacings = (
        (0.01, 0.005, values["spacing_um"])
        if profile == "production"
        else (0.01, 0.005)
    )
    grid_amplitudes: list[complex] = []
    for spacing in grid_spacings:
        grid = _coordinate_grid(values["domain_um"], spacing)
        projected = _projection(
            modes,
            grid,
            a_um=values["a_um"],
            sigma_um=values["sigma_um"],
            offset_um=values["offset_um"],
            phase_rad=values["phase_rad"],
        )
        grid_amplitudes.append(projected["amplitudes"][_mode_key(te0)])
    quadrature_orders = (max(2, values["quadrature_order"] // 2), values["quadrature_order"])
    x_edges = _coordinate_grid(values["domain_um"], values["spacing_um"])
    quadrature_amplitudes: list[complex] = []
    for order in quadrature_orders:
        source_norm = _composite_gauss_integral(
            x_edges,
            lambda x: np.abs(
                slab_gaussian(
                    x,
                    sigma_um=values["sigma_um"],
                    offset_um=values["offset_um"],
                    phase_rad=values["phase_rad"],
                )
            ) ** 2,
            order,
        ).real
        amplitude = _composite_gauss_integral(
            x_edges,
            lambda x: normalized_profile(te0, x, values["a_um"])
            * slab_gaussian(
                x,
                sigma_um=values["sigma_um"],
                offset_um=values["offset_um"],
                phase_rad=values["phase_rad"],
            ),
            order,
        ) / math.sqrt(source_norm)
        quadrature_amplitudes.append(amplitude)
    root_drift = abs(root_neff[-1] - root_neff[-2])
    grid_drift = abs(grid_amplitudes[-1] - grid_amplitudes[-2])
    quadrature_drift = abs(quadrature_amplitudes[-1] - quadrature_amplitudes[-2])
    decisions = (
        _upper_bound_decision("root_tolerance_neff_drift", root_drift, ANALYTIC_TOLERANCE),
        _upper_bound_decision("projection_grid_drift", grid_drift, NUMERICAL_NEFF_TOLERANCE),
        _upper_bound_decision("quadrature_projection_drift", quadrature_drift, ANALYTIC_TOLERANCE),
    )
    return (
        {
            "root_tolerances": list(root_tolerances),
            "root_tolerance_n_eff": list(root_neff),
            "projection_grid_spacings_um": list(grid_spacings),
            "projection_grid_amplitudes": grid_amplitudes,
            "quadrature_orders": list(quadrature_orders),
            "quadrature_amplitudes": quadrature_amplitudes,
        },
        decisions,
    )


def _target_decision(name: str, value: float, target: float) -> GateDecision:
    error = abs(float(value) - float(target))
    return GateDecision(name, error, "<", ANALYTIC_TOLERANCE, error < ANALYTIC_TOLERANCE)


def _upper_bound_decision(name: str, value: float, threshold: float) -> GateDecision:
    numeric = abs(float(value))
    return GateDecision(name, numeric, "<", threshold, numeric < threshold)


def _fundamental_te(modes: Sequence[SlabMode]) -> SlabMode:
    candidates = [mode for mode in modes if mode.polarization == "TE"]
    if not candidates:
        raise RuntimeError("analytic enumeration found no TE mode")
    return max(candidates, key=lambda mode: mode.n_eff)


def _modified_numerics(
    record: Mapping[str, Any], *, domain_um: float, spacing_um: float
) -> dict[str, Any]:
    modified = deepcopy(record)
    modified["numerical"]["domain_half_width"]["value"] = float(domain_um)
    modified["numerical"]["grid_spacing"]["value"] = float(spacing_um)
    return validate_parameter_record(modified)


def _numerical_convergence(
    record: Mapping[str, Any], *, profile: str
) -> tuple[dict[str, Any], list[complex], list[complex], float]:
    values = _baseline_values(record)
    if profile == "production":
        mesh_spacings = (0.01, 0.005, values["spacing_um"])
        domain_widths = (3.2, values["domain_um"], 5.0)
    else:
        mesh_spacings = (0.01, 0.005)
        domain_widths = (3.2, values["domain_um"])
    cache: dict[tuple[float, float], Sequence[dict[str, float]]] = {}

    def solve(domain_um: float, spacing_um: float):
        key = (float(domain_um), float(spacing_um))
        if key not in cache:
            cache[key] = numerical_slab_modes_1d(
                _modified_numerics(record, domain_um=domain_um, spacing_um=spacing_um)
            )
        return cache[key]

    mesh_modes = [solve(values["domain_um"], spacing) for spacing in mesh_spacings]
    domain_modes = [solve(domain, 0.01) for domain in domain_widths]
    mesh_neff = [complex(max(modes, key=lambda mode: mode["n_eff"])["n_eff"]) for modes in mesh_modes]
    domain_neff = [complex(max(modes, key=lambda mode: mode["n_eff"])["n_eff"]) for modes in domain_modes]
    maximum_residual = max(
        mode["residual"]
        for collection in tuple(mesh_modes) + tuple(domain_modes)
        for mode in collection
    )
    return (
        {
            "mesh_grid_spacings_um": list(mesh_spacings),
            "mesh_n_eff": [value.real for value in mesh_neff],
            "domain_half_widths_um": list(domain_widths),
            "domain_n_eff": [value.real for value in domain_neff],
            "maximum_eigenpair_residual": maximum_residual,
        },
        mesh_neff,
        domain_neff,
        maximum_residual,
    )


def _sweeps(
    baseline_modes: Sequence[SlabMode],
    x_um: np.ndarray,
    values: Mapping[str, float],
    *,
    profile: str,
) -> tuple[dict[str, Any], float]:
    sweep_values = PRODUCTION_SWEEPS if profile == "production" else TEST_SWEEPS
    result: dict[str, Any] = {}
    tracked_overlaps: list[float] = []
    baseline_te = _fundamental_te(baseline_modes)
    baseline_profile = normalized_profile(baseline_te, x_um, values["a_um"])
    device_members = {
        "half_width_um": "a_um",
        "core_index": "n_core",
        "cladding_index": "n_clad",
        "wavelength_um": "wavelength_um",
    }
    for sweep_name, member in device_members.items():
        n_eff_values: list[float] = []
        mode_counts: list[int] = []
        guided_probabilities: list[float] = []
        local_overlaps: list[float] = []
        point_records: list[dict[str, Any]] = []
        for sweep_value in sweep_values[sweep_name]:
            point = dict(values)
            point[member] = float(sweep_value)
            point_modes = tuple(
                enumerate_slab_modes(
                    a_um=point["a_um"],
                    n_core=point["n_core"],
                    n_clad=point["n_clad"],
                    wavelength_um=point["wavelength_um"],
                    root_tolerance=point["root_tolerance"],
                )
            )
            point_te = _fundamental_te(point_modes)
            point_projection = _projection(
                point_modes,
                x_um,
                a_um=point["a_um"],
                sigma_um=values["sigma_um"],
                offset_um=values["offset_um"],
                phase_rad=values["phase_rad"],
            )
            point_profile = normalized_profile(point_te, x_um, point["a_um"])
            overlap = abs(complex(np.trapezoid(baseline_profile * point_profile, x_um)))
            local_overlaps.append(float(overlap))
            tracked_overlaps.append(float(overlap))
            n_eff_values.append(point_te.n_eff)
            mode_counts.append(len(point_modes))
            guided_probabilities.append(point_projection["guided_probability"])
            point_records.append(
                {
                    "value": float(sweep_value),
                    "V": normalized_frequency(
                        point["a_um"],
                        point["n_core"],
                        point["n_clad"],
                        point["wavelength_um"],
                    ),
                    "modes": [asdict(mode) for mode in point_modes],
                    "complex_projections": dict(point_projection["amplitudes"]),
                    "guided_probability": point_projection["guided_probability"],
                    "radiation_or_unrepresented_probability": point_projection[
                        "radiation_residual"
                    ],
                }
            )
        result[sweep_name] = {
            "values": list(sweep_values[sweep_name]),
            "fundamental_te_n_eff": n_eff_values,
            "mode_count_te_tm": mode_counts,
            "guided_probability": guided_probabilities,
            "tracked_principal_overlap": local_overlaps,
            "points": point_records,
            "basis_policy": "modes_reenumerated_at_every_point",
        }
    for sweep_name, source_member in (
        ("source_width_um", "sigma_um"),
        ("source_offset_um", "offset_um"),
    ):
        guided_probabilities: list[float] = []
        amplitudes: list[complex] = []
        for sweep_value in sweep_values[sweep_name]:
            source_values = dict(values)
            source_values[source_member] = float(sweep_value)
            projection = _projection(
                baseline_modes,
                x_um,
                a_um=values["a_um"],
                sigma_um=source_values["sigma_um"],
                offset_um=source_values["offset_um"],
                phase_rad=values["phase_rad"],
            )
            principal_name = _mode_key(baseline_te)
            amplitudes.append(projection["amplitudes"][principal_name])
            guided_probabilities.append(projection["guided_probability"])
        result[sweep_name] = {
            "values": list(sweep_values[sweep_name]),
            "principal_te_amplitude": amplitudes,
            "guided_probability": guided_probabilities,
            "basis_policy": "accepted_basis_reused",
        }
    return result, min(tracked_overlaps, default=1.0)


def _spectral_response(
    baseline_modes: Sequence[SlabMode],
    x_um: np.ndarray,
    values: Mapping[str, float],
    *,
    profile: str,
    sample_count: int | None = None,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    count = (1 if profile == "test" else values["spectral_samples"]) if sample_count is None else int(sample_count)
    if count == 1:
        offsets = np.asarray([0.0])
        mode_sets = (tuple(baseline_modes),)
    else:
        if count < 3 or count % 2 == 0:
            raise ValueError("spectral sample count must be one or an odd integer at least three")
        offsets = (
            PRODUCTION_RELATIVE_FREQUENCIES
            if count == len(PRODUCTION_RELATIVE_FREQUENCIES)
            else np.linspace(-5e-4, 5e-4, count)
        )
        mode_sets = tuple(
            enumerate_slab_modes(
                a_um=values["a_um"],
                n_core=values["n_core"],
                n_clad=values["n_clad"],
                wavelength_um=values["wavelength_um"] / (1.0 + float(offset)),
                root_tolerance=values["root_tolerance"],
            )
            for offset in offsets
        )
    betas: list[float] = []
    overlaps: list[complex] = []
    profiles: list[np.ndarray] = []
    k0_values: list[float] = []
    for offset, modes in zip(offsets, mode_sets):
        wavelength = values["wavelength_um"] / (1.0 + float(offset))
        mode = _fundamental_te(modes)
        projection = _projection(
            modes,
            x_um,
            a_um=values["a_um"],
            sigma_um=values["sigma_um"],
            offset_um=values["offset_um"],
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
    sigma_relative = SPECTRAL_SIGMA_RELATIVE
    sigma_omega = sigma_relative * carrier_omega
    source_envelope = np.exp(-(offsets**2) / (4.0 * sigma_relative**2)).astype(
        complex
    )
    source_spectrum = source_envelope.copy()
    source_spectrum /= math.sqrt(float(np.sum(np.abs(source_spectrum) ** 2)))
    modal_spectrum = np.asarray(overlaps, dtype=complex) * source_spectrum
    time_scale_ps = 1e12 / sigma_omega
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
        "source_spectral_envelope": source_envelope,
        "source_spectral_amplitude": source_spectrum,
        "modal_spectral_amplitude": modal_spectrum,
        "central_group_index": group_index,
        "sigma_omega_rad_per_s": sigma_omega,
        "sigma_omega_over_omega0": sigma_relative,
        "spectral_amplitude_convention": "raw f_source envelope exp[-(omega-omega0)^2/(4 sigma_omega^2)]; normalized discrete source sum |f_source|^2=1; f_m=c_m f_source",
    }
    arrays = {
        "spectral_relative_frequency_offsets": offsets,
        "source_spectral_envelope": source_envelope,
        "source_spectral_amplitude": source_spectrum,
        "modal_spectral_amplitude": modal_spectrum,
        "time_ps": time_ps,
        "space_time_amplitude": space_time,
    }
    return record, arrays


def _mode_records(
    modes: Sequence[SlabMode], n_core: float, n_clad: float
) -> list[dict[str, Any]]:
    records = []
    for mode in modes:
        record = asdict(mode)
        record["characteristic_residual"] = _characteristic_residual(mode, n_core, n_clad)
        record["scalar_normalization"] = "unit_L2_over_infinite_x"
        record["field_quantity"] = "E_y" if mode.polarization == "TE" else "H_y"
        records.append(record)
    return records


def _write_figures(
    staging: Path,
    *,
    values: Mapping[str, float],
    x_um: np.ndarray,
    modes: Sequence[SlabMode],
    projection: Mapping[str, Any],
    sweeps: Mapping[str, Any],
    convergence: Mapping[str, Any],
) -> None:
    domain = values["domain_um"]
    a_um = values["a_um"]
    domain_boundary = np.asarray(
        [[-domain, -0.35], [domain, -0.35], [domain, 0.35], [-domain, 0.35], [-domain, -0.35]]
    )
    core_boundary = np.asarray(
        [[-a_um, -0.25], [a_um, -0.25], [a_um, 0.25], [-a_um, 0.25], [-a_um, -0.25]]
    )
    plot_geometry(
        {"slab_core": core_boundary},
        domain_boundary,
        {"slab_core": f"n={values['n_core']:.3f}; cladding n={values['n_clad']:.3f}"},
        staging / "1b_geometry.png",
        "Experiment 1B geometry — symmetric slab, boundaries at x=±a",
    )
    all_profiles = {
        _mode_key(mode): normalized_profile(mode, x_um, a_um) for mode in modes
    }
    plot_sweep(
        x_um,
        all_profiles,
        "x (µm)",
        "signed unit-L2 scalar field",
        staging / "1b_allowed_modes.png",
        "Experiment 1B allowed modes — signed TE E_y and TM H_y profiles",
    )
    labels = tuple(projection["amplitudes"])
    amplitudes = tuple(projection["amplitudes"].values())
    ledger = {
        "guided": projection["guided_probability"],
        "radiation residual": projection["radiation_residual"],
        "absorption": projection["material_absorption"],
        "closure error": projection["closure_error"],
    }
    plot_projection(
        labels,
        amplitudes,
        ledger,
        staging / "1b_photon_projection.png",
        "Experiment 1B photon projection — complex amplitudes and probability ledger",
    )
    spatial_series = {
        "normalized source Re(g)": np.asarray(projection["source"]).real,
        "guided reconstruction Re(psi)": np.asarray(projection["reconstructed"]).real,
    }
    spatial_series.update({f"mode {name}": profile for name, profile in projection["profiles"].items()})
    plot_sweep(
        x_um,
        spatial_series,
        "x (µm)",
        "signed amplitude",
        staging / "1b_spatial_amplitude.png",
        "Experiment 1B spatial amplitude — normalized source and signed guided reconstruction",
    )
    first_sweep = next(iter(sweeps.values()))
    point_axis = np.arange(len(first_sweep["values"]))
    sweep_series = {
        name: sweep["guided_probability"] for name, sweep in sweeps.items()
    }
    plot_sweep(
        point_axis,
        sweep_series,
        "sweep point (ordered values recorded in JSON)",
        "guided probability",
        staging / "1b_parameter_sweeps.png",
        "Experiment 1B parameter sweeps — half-width/index/wavelength/source-width/source-offset",
    )
    mesh_values = np.asarray(convergence["mesh_n_eff"])
    domain_values = np.asarray(convergence["domain_n_eff"])
    plot_convergence(
        [f"level {index}" for index in range(len(mesh_values))],
        {
            "mesh_neff_drift": np.abs(mesh_values - mesh_values[-1]),
            "domain_neff_drift": np.abs(domain_values - domain_values[-1]),
        },
        {
            "mesh_neff_drift": MESH_NEFF_DRIFT_THRESHOLD,
            "domain_neff_drift": DOMAIN_NEFF_DRIFT_THRESHOLD,
        },
        staging / "1b_convergence.png",
        "Experiment 1B convergence — independent 1D FEM grid and domain checks",
    )


def run(parameters_path: Path, output_dir: Path, *, profile: str = "production") -> dict:
    """Run Experiment 1B and atomically publish only after all gates pass."""
    if profile not in {"production", "test"}:
        raise ValueError("profile must be 'production' or 'test'")
    parameter_path = Path(parameters_path).resolve()
    output = Path(output_dir).resolve()
    record = load_parameter_record(parameter_path)
    if record["experiment_id"] != "1B":
        raise ValueError("Experiment 1B driver requires an experiment_id of '1B'")
    source_polarization = str(_q(record, "source", "polarization"))
    if source_polarization != "TE":
        raise ValueError(
            "Experiment 1B accepted projection only supports the frozen TE source; "
            "TM requires complementary-field reconstruction and common power normalization"
        )
    values = _baseline_values(record)
    modes = tuple(
        enumerate_slab_modes(
            a_um=values["a_um"],
            n_core=values["n_core"],
            n_clad=values["n_clad"],
            wavelength_um=values["wavelength_um"],
            root_tolerance=values["root_tolerance"],
        )
    )
    te0 = _fundamental_te(modes)
    x_um = _coordinate_grid(values["domain_um"], values["spacing_um"])
    projection = _projection(
        modes,
        x_um,
        a_um=values["a_um"],
        sigma_um=values["sigma_um"],
        offset_um=values["offset_um"],
        phase_rad=values["phase_rad"],
    )
    v = normalized_frequency(
        values["a_um"], values["n_core"], values["n_clad"], values["wavelength_um"]
    )
    (
        normalization_error,
        baseline_orthogonality_error,
        te_interface,
        tm_interface,
        parity_error,
        decay_error,
    ) = _profile_checks(
        modes,
        x_um,
        a_um=values["a_um"],
        n_core=values["n_core"],
        n_clad=values["n_clad"],
    )
    orthogonality_error = max(
        baseline_orthogonality_error, _multimode_orthogonality_error(values)
    )
    te0_name = _mode_key(te0)
    te0_amplitude = projection["amplitudes"][te0_name]
    analytic_decisions = (
        _target_decision("V_target", v, ANALYTIC_TARGETS["V"]),
        _target_decision("te0_u_target", te0.u, ANALYTIC_TARGETS["u"]),
        _target_decision("te0_w_target", te0.w, ANALYTIC_TARGETS["w"]),
        _target_decision("te0_neff_target", te0.n_eff, ANALYTIC_TARGETS["n_eff"]),
        _target_decision(
            "te0_overlap_amplitude_target",
            abs(te0_amplitude),
            ANALYTIC_TARGETS["overlap_amplitude"],
        ),
        _target_decision(
            "te0_probability_target",
            abs(te0_amplitude) ** 2,
            ANALYTIC_TARGETS["probability"],
        ),
        _upper_bound_decision("te_interface_continuity", te_interface, ANALYTIC_TOLERANCE),
        _upper_bound_decision("tm_interface_continuity", tm_interface, ANALYTIC_TOLERANCE),
        _upper_bound_decision("normalization", normalization_error, ANALYTIC_TOLERANCE),
        _upper_bound_decision("orthogonality", orthogonality_error, ANALYTIC_TOLERANCE),
        _upper_bound_decision("parity", parity_error, ANALYTIC_TOLERANCE),
        _upper_bound_decision("exponential_decay", decay_error, ANALYTIC_TOLERANCE),
    )

    numerical_modes = tuple(numerical_slab_modes_1d(record))
    numerical_decision = require_numerical_agreement(
        te0.n_eff, numerical_modes, tolerance=NUMERICAL_NEFF_TOLERANCE
    )
    numerical_fundamental = max(numerical_modes, key=lambda mode: mode["n_eff"])
    convergence_record, mesh_neff, domain_neff, maximum_residual = _numerical_convergence(
        record, profile=profile
    )
    sweeps, minimum_tracked_overlap = _sweeps(
        modes, x_um, values, profile=profile
    )
    analytic_convergence_record, analytic_convergence_decisions = _analytic_convergence(
        modes, values, profile=profile
    )
    convergence_record.update(analytic_convergence_record)
    spectral, spectral_arrays = _spectral_response(
        modes, x_um, values, profile=profile
    )
    spectral_decisions: tuple[GateDecision, ...] = ()
    if profile == "production":
        coarse_spectral, _ = _spectral_response(
            modes, x_um, values, profile=profile, sample_count=5
        )
        spectral_drift = abs(
            float(spectral["central_group_index"])
            - float(coarse_spectral["central_group_index"])
        )
        convergence_record["spectral_sample_counts"] = [5, values["spectral_samples"]]
        convergence_record["spectral_group_indices"] = [
            coarse_spectral["central_group_index"],
            spectral["central_group_index"],
        ]
        spectral_decisions = (
            _upper_bound_decision(
                "spectral_sampling_group_index_drift",
                spectral_drift,
                NUMERICAL_NEFF_TOLERANCE,
            ),
        )
    else:
        convergence_record["spectral_sampling_status"] = (
            "single-carrier test profile; 5-versus-9 sample convergence is a production gate"
        )
    common_decisions = tuple(
        evaluate_convergence(
            mesh_neff=mesh_neff,
            domain_neff=domain_neff,
            power_errors=(projection["normalization_error"],),
            residuals=(maximum_residual,),
            tracked_overlaps=(minimum_tracked_overlap,),
            closure_errors=(projection["closure_error"],),
        )
    )
    decisions = (
        analytic_decisions
        + analytic_convergence_decisions
        + (numerical_decision,)
        + common_decisions
        + spectral_decisions
    )
    require_all_gates(decisions)

    convergence_record["analytic_n_eff"] = te0.n_eff
    convergence_record["numerical_n_eff"] = numerical_fundamental["n_eff"]
    convergence_record["analytic_numeric_neff_discrepancy"] = abs(
        te0.n_eff - numerical_fundamental["n_eff"]
    )
    convergence_record["numerical_grid_spacing_um"] = numerical_fundamental[
        "grid_spacing_um"
    ]
    convergence_record["numerical_domain_half_width_um"] = numerical_fundamental[
        "domain_half_width_um"
    ]
    convergence_record["numerical_residual"] = numerical_fundamental["residual"]

    status = "accepted" if profile == "production" else "test"
    result_record: dict[str, Any] = {
        "schema_version": RESULT_SCHEMA_VERSION,
        "experiment_id": "1B",
        "status": status,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "command": [
            "python",
            "run_1b.py",
            "--parameters",
            str(parameter_path),
            "--output-dir",
            str(output),
            "--profile",
            profile,
        ],
        "input_parameter_file_sha256": hashlib.sha256(parameter_path.read_bytes()).hexdigest(),
        "scientific_parameter_sha256": canonical_scientific_parameter_hash(record),
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "scikit-fem": skfem.__version__,
            "matplotlib": mpl.__version__,
        },
        "inputs": {
            "parameter_status": record["status"],
            "profile": profile,
            "half_width_um": values["a_um"],
            "core_index": values["n_core"],
            "cladding_index": values["n_clad"],
            "vacuum_wavelength_um": values["wavelength_um"],
            "domain_half_width_um": values["domain_um"],
            "grid_spacing_um": values["spacing_um"],
            "root_tolerance": values["root_tolerance"],
            "quadrature_order": values["quadrature_order"],
            "spectral_samples": 1 if profile == "test" else values["spectral_samples"],
            "normalized_frequency_V": v,
        },
        "modes": _mode_records(modes, values["n_core"], values["n_clad"]),
        "source": {
            "polarization": source_polarization,
            "gaussian_width_um": values["sigma_um"],
            "lateral_offset_um": values["offset_um"],
            "relative_phase_rad": values["phase_rad"],
            "normalization": "unit_L2_on_declared_transverse_window",
            "normalization_error": projection["normalization_error"],
            "spectral_bandwidth_rad_per_s": float(
                _q(record, "source", "spectral_bandwidth")
            ),
            "spectral_response": spectral,
            "probability_ledger": {
                "guided_probability": projection["guided_probability"],
                "radiation_or_unrepresented_probability": projection[
                    "radiation_residual"
                ],
                "material_absorption": projection["material_absorption"],
                "reflection": "not modelled",
                "probability_closure_error": projection["closure_error"],
            },
        },
        "projections": [
            {
                "mode": name,
                "complex_amplitude": amplitude,
                "probability": abs(amplitude) ** 2,
            }
            for name, amplitude in projection["amplitudes"].items()
        ],
        "sweeps": sweeps,
        "convergence": [convergence_record],
        "acceptance": [asdict(decision) for decision in decisions],
        "limitations": [
            "TE E_y and TM H_y use separate scalar unit-L2 conventions; they are not compared as electromagnetic powers.",
            "The independent 1D FEM check applies to the scalar TE equation with distant Dirichlet truncation.",
            "Radiation residual is unrepresented source probability, not measured propagation loss.",
            "Reflection is not determined by this uniform-guide eigenmode/projection calculation.",
            "Material absorption is zero in the frozen lossless baseline.",
        ],
        "artifacts": {name: name for name in REQUIRED_ARTIFACTS},
    }

    field_arrays: dict[str, np.ndarray] = {
        "x_um": x_um,
        "index_profile": np.where(
            np.abs(x_um) <= values["a_um"], values["n_core"], values["n_clad"]
        ),
        "source_amplitude": np.asarray(projection["source"], dtype=complex),
        "guided_reconstruction": np.asarray(projection["reconstructed"], dtype=complex),
        "te0_profile": normalized_profile(te0, x_um, values["a_um"]),
        "te0_profile_gradient": np.gradient(
            normalized_profile(te0, x_um, values["a_um"]), x_um
        ),
    }
    field_arrays.update(spectral_arrays)
    for mode in modes:
        field_arrays[f"mode_{_mode_key(mode)}"] = normalized_profile(
            mode, x_um, values["a_um"]
        )

    with staged_publication(output, REQUIRED_ARTIFACTS) as staging:
        _write_figures(
            staging,
            values=values,
            x_um=x_um,
            modes=modes,
            projection=projection,
            sweeps=sweeps,
            convergence=convergence_record,
        )
        write_complex_npz(field_arrays, staging / "1b_fields.npz")
        write_results_json(result_record, staging / "1b_results.json")
    return json.loads((output / "1b_results.json").read_text(encoding="utf-8"))


def _default_parameters() -> Path:
    return Path(__file__).resolve().parent / "baseline_parameters.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=Path, default=_default_parameters())
    parser.add_argument("--output-dir", type=Path, default=experiment_asset_dir("ch01", "slab"))
    parser.add_argument("--profile", choices=("production", "test"), default="production")
    arguments = parser.parse_args(argv)
    run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
