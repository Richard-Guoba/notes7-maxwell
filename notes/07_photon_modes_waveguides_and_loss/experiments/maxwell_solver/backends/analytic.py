"""Adapters for the accepted circular and symmetric-slab analytic solvers."""

from __future__ import annotations

from dataclasses import asdict
import importlib.metadata
from typing import Any, Mapping

import numpy as np

from experiments.ch01_single_waveguide.circular.generate_1a_figures import (
    WaveguideParameters,
    attach_wavepacket_metrics,
    project_photon,
    solve_lp01,
)
from experiments.ch01_single_waveguide.slab import run_1b
from experiments.ch01_single_waveguide.slab.slab_analytic import (
    enumerate_slab_modes,
    normalized_frequency,
    normalized_profile,
)

from ..model import BackendResult, CaseValidationError, MaxwellCase, Quantity
from ..validation.normalization import deterministic_phase


BACKEND_NAME = "scipy-analytic"


def accepted_slab_coordinate_grid(domain_um: float, spacing_um: float) -> np.ndarray:
    """Expose the frozen 1B coordinate-grid helper through the adapter API."""
    return run_1b._coordinate_grid(domain_um, spacing_um)


def accepted_slab_projection(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Expose the frozen 1B projection helper without duplicating its equations."""
    return run_1b._projection(*args, **kwargs)


def accepted_slab_mode_key(mode: Any) -> str:
    """Expose the frozen 1B mode naming convention through the adapter API."""
    return run_1b._mode_key(mode)


def _record(section: Mapping[str, Any], name: str, path: str) -> Mapping[str, Any]:
    value = section.get(name)
    if not isinstance(value, Mapping) or "value" not in value or "unit" not in value:
        raise CaseValidationError(f"{path}.{name} must be a quantity")
    return value


def _quantity(
    section: Mapping[str, Any], name: str, path: str, *, unit: str
) -> float:
    record = _record(section, name, path)
    quantity = Quantity(float(record["value"]), str(record["unit"]))
    si_value = quantity.to_si()
    if unit == "um":
        return si_value * 1e6
    if unit == "1":
        return si_value
    if unit == "rad":
        return si_value
    raise RuntimeError(f"unsupported internal target unit: {unit}")


def _optional_quantity(
    section: Mapping[str, Any],
    name: str,
    path: str,
    *,
    unit: str,
    default: float,
) -> float:
    if name not in section:
        return float(default)
    return _quantity(section, name, path, unit=unit)


def _backend_versions() -> dict[str, str]:
    return {
        distribution: importlib.metadata.version(distribution)
        for distribution in ("numpy", "scipy", "scikit-fem", "pillow")
    }


def _common_metadata(
    *,
    geometry_kind: str,
    source_modules: list[str],
    phase_reference_index: int,
) -> dict[str, Any]:
    return {
        "backend_versions": _backend_versions(),
        "geometry_kind": geometry_kind,
        "accepted_source_modules": source_modules,
        "phase_convention": "largest_magnitude_component_positive_real",
        "phase_reference_index": phase_reference_index,
    }


def _solve_circular(case: MaxwellCase) -> BackendResult:
    radius_um = _quantity(case.geometry, "radius", "geometry", unit="um")
    n_core = _quantity(
        case.materials, "core_refractive_index", "materials", unit="1"
    )
    n_clad = _quantity(
        case.materials, "cladding_refractive_index", "materials", unit="1"
    )
    wavelength_um = _quantity(case.wavelength, "vacuum", "wavelength", unit="um")
    source_sigma_um = _optional_quantity(
        case.source,
        "gaussian_width",
        "source",
        unit="um",
        default=radius_um,
    )
    parameters = WaveguideParameters(
        radius_um=radius_um,
        n_core=n_core,
        n_clad=n_clad,
        wavelength_um=wavelength_um,
        source_sigma_um=source_sigma_um,
    )
    mode = solve_lp01(parameters)
    photon = project_photon(parameters, mode)
    attach_wavepacket_metrics(parameters, photon)

    field = deterministic_phase(np.asarray(mode.field, dtype=complex))
    source_field = np.asarray(photon.source_field, dtype=complex)
    phase_reference_index = int(np.argmax(np.abs(field)))
    closure_error = abs(
        photon.guided_probability
        + photon.radiation_or_unrepresented_probability
        - 1.0
    )
    metrics = {
        "V": mode.V,
        "u": mode.u,
        "w": mode.w,
        "beta_per_um": mode.beta_per_um,
        "n_eff": mode.n_eff,
        "root_residual": abs(mode.root_residual),
        "normalization": mode.normalization,
        "normalization_error": abs(mode.normalization - 1.0),
        "source_normalization": photon.source_normalization,
        "source_normalization_error": abs(photon.source_normalization - 1.0),
        "overlap_amplitude": abs(
            complex(photon.coefficient_real, photon.coefficient_imag)
        ),
        "overlap_real": photon.coefficient_real,
        "overlap_imag": photon.coefficient_imag,
        "guided_probability": photon.guided_probability,
        "radiation_or_unrepresented_probability": (
            photon.radiation_or_unrepresented_probability
        ),
        "probability_closure_error": closure_error,
        "group_index": photon.group_index,
        "axial_amplitude_length_um": photon.axial_amplitude_length_um,
    }
    metadata = _common_metadata(
        geometry_kind="circular_step_index",
        source_modules=[
            "experiments.ch01_single_waveguide.circular.generate_1a_figures"
        ],
        phase_reference_index=phase_reference_index,
    )
    metadata["mode"] = {
        "family": "LP01",
        "root": {"u": mode.u, "w": mode.w},
        "scalar_normalization": "unit_L2_over_infinite_cross_section",
    }
    return BackendResult(
        case_id=case.case_id,
        analysis_type=case.analysis_type,
        backend_name=BACKEND_NAME,
        metrics=metrics,
        arrays={
            "coordinate_um": np.asarray(mode.r_um),
            "field": field,
            "source_field": source_field,
        },
        metadata=metadata,
    )


def _solve_slab(case: MaxwellCase) -> BackendResult:
    half_width_um = _quantity(
        case.geometry, "half_width", "geometry", unit="um"
    )
    n_core = _quantity(
        case.materials, "core_refractive_index", "materials", unit="1"
    )
    n_clad = _quantity(
        case.materials, "cladding_refractive_index", "materials", unit="1"
    )
    wavelength_um = _quantity(case.wavelength, "vacuum", "wavelength", unit="um")
    sigma_um = _quantity(case.source, "gaussian_width", "source", unit="um")
    offset_um = _optional_quantity(
        case.source, "lateral_offset", "source", unit="um", default=0.0
    )
    phase_rad = _optional_quantity(
        case.source, "relative_phase", "source", unit="rad", default=0.0
    )
    root_tolerance = _optional_quantity(
        case.solver, "root_tolerance", "solver", unit="1", default=1e-12
    )
    domain_um = _optional_quantity(
        case.solver, "domain_half_width", "solver", unit="um", default=4.0
    )
    spacing_um = _optional_quantity(
        case.solver, "grid_spacing", "solver", unit="um", default=0.0025
    )

    modes = tuple(
        enumerate_slab_modes(
            a_um=half_width_um,
            n_core=n_core,
            n_clad=n_clad,
            wavelength_um=wavelength_um,
            root_tolerance=root_tolerance,
        )
    )
    fundamental = next(
        (
            mode
            for mode in modes
            if mode.polarization == "TE" and mode.parity == "even" and mode.order == 0
        ),
        None,
    )
    if fundamental is None:
        raise RuntimeError("accepted slab solver returned no fundamental TE mode")

    x_um = accepted_slab_coordinate_grid(domain_um, spacing_um)
    projection = accepted_slab_projection(
        modes,
        x_um,
        a_um=half_width_um,
        sigma_um=sigma_um,
        offset_um=offset_um,
        phase_rad=phase_rad,
    )
    mode_key = accepted_slab_mode_key(fundamental)
    raw_field = np.asarray(
        normalized_profile(fundamental, x_um, half_width_um), dtype=complex
    )
    field = deterministic_phase(raw_field)
    phase_reference_index = int(np.argmax(np.abs(field)))
    normalization = float(np.trapezoid(np.abs(field) ** 2, x_um))
    overlap = complex(projection["amplitudes"][mode_key])
    guided_probability = float(projection["guided_probability"])
    target_values = run_1b.ANALYTIC_TARGETS
    v_value = normalized_frequency(
        half_width_um, n_core, n_clad, wavelength_um
    )
    metrics = {
        "V": v_value,
        "u": fundamental.u,
        "w": fundamental.w,
        "beta_per_um": fundamental.beta_per_um,
        "n_eff": fundamental.n_eff,
        "root_residual": abs(fundamental.characteristic_residual),
        "normalization": normalization,
        "normalization_error": abs(normalization - 1.0),
        "source_normalization_error": projection["normalization_error"],
        "overlap_amplitude": abs(overlap),
        "overlap_real": overlap.real,
        "overlap_imag": overlap.imag,
        "probability": guided_probability,
        "guided_probability": guided_probability,
        "radiation_or_unrepresented_probability": projection["radiation_residual"],
        "probability_closure_error": projection["closure_error"],
        "V_target_error": abs(v_value - target_values["V"]),
        "u_target_error": abs(fundamental.u - target_values["u"]),
        "w_target_error": abs(fundamental.w - target_values["w"]),
        "n_eff_target_error": abs(fundamental.n_eff - target_values["n_eff"]),
        "overlap_amplitude_target_error": abs(
            abs(overlap) - target_values["overlap_amplitude"]
        ),
        "probability_target_error": abs(
            guided_probability - target_values["probability"]
        ),
    }
    metadata = _common_metadata(
        geometry_kind="symmetric_slab",
        source_modules=[
            "experiments.ch01_single_waveguide.slab.slab_analytic",
            "experiments.ch01_single_waveguide.slab.run_1b",
        ],
        phase_reference_index=phase_reference_index,
    )
    metadata["modes"] = [asdict(mode) for mode in modes]
    metadata["principal_mode_key"] = mode_key
    return BackendResult(
        case_id=case.case_id,
        analysis_type=case.analysis_type,
        backend_name=BACKEND_NAME,
        metrics=metrics,
        arrays={
            "coordinate_um": x_um,
            "field": field,
            "source_field": np.asarray(projection["source"], dtype=complex),
            "reconstructed_field": np.asarray(
                projection["reconstructed"], dtype=complex
            ),
        },
        metadata=metadata,
    )


def solve(case: MaxwellCase) -> BackendResult:
    """Solve one supported analytic case using only materialized case values."""
    if case.analysis_type != "analytic_mode":
        raise CaseValidationError(
            f"analytic backend does not support {case.analysis_type}"
        )
    geometry_kind = case.geometry.get("kind")
    try:
        if geometry_kind == "circular_step_index":
            return _solve_circular(case)
        if geometry_kind == "symmetric_slab":
            return _solve_slab(case)
    except CaseValidationError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise CaseValidationError(
            f"invalid {geometry_kind} analytic case: {error}"
        ) from error
    raise CaseValidationError(f"unsupported analytic geometry: {geometry_kind}")
