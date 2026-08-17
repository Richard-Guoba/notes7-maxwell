"""Experiment 1C full-vector rectangular dielectric-waveguide driver."""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import math
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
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
        "rectangular",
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
        / "rectangular"
        / "run_1c.py"
    )
    if actual_ancestors != expected_ancestors or driver_path != expected_driver:
        raise RuntimeError(
            "direct Experiment 1C entry point has an unexpected Notes 7 ancestry"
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
from scipy.constants import c
from shapely.geometry import box
from skfem import Functional

from experiments.common.convergence import (
    DOMAIN_NEFF_DRIFT_THRESHOLD,
    EIGENPAIR_RESIDUAL_THRESHOLD,
    MESH_NEFF_DRIFT_THRESHOLD,
    TRACKED_OVERLAP_THRESHOLD,
    ConvergenceError,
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
    plot_mode_components,
    plot_projection,
    plot_sweep,
)
from experiments.common.fem_geometry import build_waveguide_mesh, rectangle_core
from experiments.common.fem_modes import ModeSolve, SolvedMode, solve_modes
from experiments.common.modal_analysis import (
    FEMWELL_FIELD_TO_SI,
    classify_mode,
    core_confinement,
    effective_area,
    group_response,
    longitudinal_poynting,
    probability_ledger,
    source_mode_overlap,
    track_modes,
)
from experiments.common.parameter_schema import load_parameter_record, quantity_value
from experiments.common.paths import experiment_asset_dir
from experiments.common.photon_sources import (
    VectorGaussianSource,
    normalize_forward_power,
    vector_gaussian,
)


REQUIRED_ARTIFACTS = (
    "1c_geometry.png",
    "1c_mode_components.png",
    "1c_intensity_poynting.png",
    "1c_photon_projection.png",
    "1c_parameter_sweeps.png",
    "1c_convergence.png",
    "1c_results.json",
    "1c_fields.npz",
    "1c_mesh.msh",
)
PRODUCTION_RELATIVE_FREQUENCIES = np.asarray(
    [-5.00e-4, -3.75e-4, -2.50e-4, -1.25e-4, 0.0, 1.25e-4, 2.50e-4, 3.75e-4, 5.00e-4],
    dtype=float,
)
PRODUCTION_SWEEPS = {
    "width_um": (0.60, 0.66, 0.72),
    "height_um": (0.25, 0.30, 0.35),
    "wavelength_um": (1.50, 1.55, 1.60),
    "source_offset_x_um": (-0.25, 0.0, 0.25),
}
PRODUCTION_POLARIZATIONS = {
    "x": (1.0, 0.0),
    "45-deg": (1 / math.sqrt(2), 1 / math.sqrt(2)),
    "y": (0.0, 1.0),
}
TEST_SWEEPS = {
    "width_um": (0.66, 0.72),
    "height_um": (0.30, 0.35),
    "wavelength_um": (1.55, 1.60),
    "source_offset_x_um": (0.0, 0.25),
}
TEST_POLARIZATIONS = {
    "x": PRODUCTION_POLARIZATIONS["x"],
    "y": PRODUCTION_POLARIZATIONS["y"],
}


def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
    return quantity_value(record, section, name)


def _require_frozen_integer(
    record: Mapping[str, Any], name: str, expected: int
) -> int:
    value = _q(record, "numerical", name)
    if type(value) is not int or value != expected:
        raise ValueError(f"Experiment 1C {name} must be exact integer {expected}")
    return value


def _validate_supported_1c_physics(record: Mapping[str, Any]) -> None:
    """Reject frozen inputs whose physical models this driver does not represent."""
    _require_frozen_integer(record, "mesh_order", 1)
    _require_frozen_integer(record, "requested_mode_count", 6)
    _require_frozen_integer(record, "spectral_samples", 9)
    width = float(_q(record, "geometry", "width"))
    height = float(_q(record, "geometry", "height"))
    aspect_ratio = float(_q(record, "geometry", "aspect_ratio"))
    if not math.isclose(
        float(_q(record, "geometry", "sidewall_angle")),
        90.0,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise ValueError("Experiment 1C supports sidewall_angle = 90 deg only")
    if not math.isclose(aspect_ratio, width / height, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("Experiment 1C requires aspect_ratio = width / height")
    if _q(record, "materials", "material_dispersion_model") != "nondispersive":
        raise ValueError("Experiment 1C supports the nondispersive material model only")
    if _q(record, "materials", "anisotropy_model") != "isotropic":
        raise ValueError("Experiment 1C supports isotropic materials only")
    if not math.isclose(
        float(_q(record, "materials", "absorption_imag_epsilon")),
        0.0,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1C requires zero absorption_imag_epsilon")
    if not math.isclose(
        float(_q(record, "numerical", "pml_thickness")),
        0.0,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1C requires zero PML thickness")
    if not math.isclose(
        float(_q(record, "numerical", "eigensolver_tolerance")),
        EIGENPAIR_RESIDUAL_THRESHOLD,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1C eigensolver_tolerance must be 1e-8")


def _baseline_values(record: Mapping[str, Any]) -> dict[str, Any]:
    _validate_supported_1c_physics(record)
    upper = float(_q(record, "materials", "upper_cladding_index"))
    lower = float(_q(record, "materials", "lower_cladding_index"))
    substrate = float(_q(record, "materials", "substrate_index"))
    if not (upper == lower == substrate):
        raise ValueError("Experiment 1C requires the frozen uniform cladding indices")
    return {
        "width_um": float(_q(record, "geometry", "width")),
        "height_um": float(_q(record, "geometry", "height")),
        "corner_radius_um": float(_q(record, "geometry", "corner_radius")),
        "n_core": float(_q(record, "materials", "core_index")),
        "n_clad": upper,
        "wavelength_um": float(_q(record, "wavelength", "vacuum_wavelength")),
        "waist_x_um": float(_q(record, "source", "waist_x")),
        "waist_y_um": float(_q(record, "source", "waist_y")),
        "offset_x_um": float(_q(record, "source", "offset_x")),
        "offset_y_um": float(_q(record, "source", "offset_y")),
        "jones": (
            complex(_q(record, "source", "jones_x")),
            complex(_q(record, "source", "jones_y")),
        ),
        "phase_rad": float(_q(record, "source", "relative_phase")),
        "spectral_bandwidth_rad_s": float(_q(record, "source", "spectral_bandwidth")),
        "mesh_size_um": float(_q(record, "numerical", "mesh_size")),
        "corner_refinement_um": float(_q(record, "numerical", "corner_refinement_size")),
        "cladding_mesh_size_um": float(_q(record, "numerical", "cladding_mesh_size")),
        "domain_width_um": float(_q(record, "numerical", "domain_width")),
        "domain_height_um": float(_q(record, "numerical", "domain_height")),
        "n_guess": float(_q(record, "numerical", "eigenvalue_search_center")),
        "num_modes": _q(record, "numerical", "requested_mode_count"),
    }


def _changed_quantity(
    record: Mapping[str, Any], section: str, name: str, value: Any
) -> dict[str, Any]:
    changed = deepcopy(record)
    changed[section][name]["value"] = value
    if section == "geometry" and name in {"width", "height"}:
        width = float(_q(changed, "geometry", "width"))
        height = float(_q(changed, "geometry", "height"))
        changed["geometry"]["aspect_ratio"]["value"] = width / height
    return changed


def build_1c_case(
    parameters: Mapping[str, Any],
    *,
    mesh_scale: float = 1.0,
    domain_scale: float = 1.0,
    order: int = 1,
    candidate_mode_count: int | None = None,
    work_dir: Path,
) -> dict:
    """Build, solve, phase-fix, classify, and select one real 1C FEM case."""
    values = _baseline_values(parameters)
    mesh_multiplier = float(mesh_scale)
    domain_multiplier = float(domain_scale)
    if not np.isfinite(mesh_multiplier) or mesh_multiplier <= 0:
        raise ValueError("mesh_scale must be finite and positive")
    if not np.isfinite(domain_multiplier) or domain_multiplier <= 0:
        raise ValueError("domain_scale must be finite and positive")
    if order not in {1, 2}:
        raise ValueError("order must be 1 or 2")
    if candidate_mode_count is None:
        solver_mode_count = values["num_modes"]
    elif type(candidate_mode_count) is not int or candidate_mode_count <= 0:
        raise ValueError("candidate_mode_count must be a positive exact integer")
    else:
        solver_mode_count = candidate_mode_count
    directory = Path(work_dir).resolve()
    if not directory.is_dir():
        raise ValueError(f"work_dir does not exist: {directory}")

    core = rectangle_core(
        values["width_um"],
        values["height_um"],
        corner_radius_um=values["corner_radius_um"],
    )
    half_width = values["domain_width_um"] * domain_multiplier / 2
    half_height = values["domain_height_um"] * domain_multiplier / 2
    domain = box(-half_width, -half_height, half_width, half_height)
    # The shared mesher exposes one per-core resolution rather than separate
    # bulk and boundary controls. Use the finer frozen corner/interface value
    # conservatively and keep the requested bulk size explicit in the result.
    core_resolution = values["corner_refinement_um"] * mesh_multiplier
    cladding_resolution = values["cladding_mesh_size_um"] * mesh_multiplier
    mesh_build = build_waveguide_mesh(
        cores={"core": core},
        domain=domain,
        indices={"core": values["n_core"], "cladding": values["n_clad"]},
        resolutions_um={"core": core_resolution},
        default_resolution_um=cladding_resolution,
        output_path=directory / "1c_mesh.msh",
        order=order,
    )
    mode_solve = solve_modes(
        mesh_build,
        wavelength_um=values["wavelength_um"],
        num_modes=solver_mode_count,
        n_guess=values["n_guess"],
        order=order,
        reference_core="core",
    )
    bound_modes = tuple(
        _select_bound_modes(
            mode_solve,
            n_clad=values["n_clad"],
            n_core=values["n_core"],
        )
    )
    quasi_te_modes = tuple(
        select_1c_modes(
            mode_solve,
            n_clad=values["n_clad"],
            n_core=values["n_core"],
        )
    )
    if not bound_modes:
        raise ConvergenceError("Experiment 1C found no bound positive-power mode")
    if not quasi_te_modes:
        raise ConvergenceError("Experiment 1C found no bound positive-power quasi-TE mode")
    classifications = {
        mode.mode_index: classify_mode(
            mode,
            n_clad=values["n_clad"],
            n_core=values["n_core"],
            symmetry_axis=None,
        )
        for mode in bound_modes
    }
    return {
        "cores": {"core": core},
        "domain": domain,
        "mesh_build": mesh_build,
        "mode_solve": mode_solve,
        "bound_modes": bound_modes,
        "quasi_te_modes": quasi_te_modes,
        "principal_quasi_te_mode": quasi_te_modes[0],
        "classifications": classifications,
        "values": values,
        "mesh_scale": mesh_multiplier,
        "domain_scale": domain_multiplier,
        "order": int(order),
        "bulk_mesh_size_um": values["mesh_size_um"] * mesh_multiplier,
        "core_interface_resolution_um": core_resolution,
        "cladding_resolution_um": cladding_resolution,
    }


def select_1c_modes(
    mode_solve: ModeSolve,
    *,
    n_clad: float,
    n_core: float,
) -> Sequence[SolvedMode]:
    """Return bound positive-power quasi-TE modes, highest effective index first."""
    selected = []
    for mode in mode_solve.modes:
        classification = classify_mode(
            mode,
            n_clad=n_clad,
            n_core=n_core,
            symmetry_axis=None,
        )
        if classification.bound and classification.polarization == "TE":
            selected.append(mode)
    return tuple(sorted(selected, key=lambda mode: float(np.real(mode.n_eff)), reverse=True))


def _select_bound_modes(
    mode_solve: ModeSolve,
    *,
    n_clad: float,
    n_core: float,
) -> Sequence[SolvedMode]:
    """Return every positive-power bound mode retained by the real FEM solve."""
    selected = []
    for mode in mode_solve.modes:
        classification = classify_mode(
            mode,
            n_clad=n_clad,
            n_core=n_core,
            symmetry_axis=None,
        )
        if classification.bound and float(np.real(mode.power_w)) > 0.0:
            selected.append(mode)
    return tuple(sorted(selected, key=lambda mode: float(np.real(mode.n_eff)), reverse=True))


def _phase_reference(mode: SolvedMode) -> complex:
    core_elements = mode.basis.mesh.subdomains["core"]
    core_basis = mode.basis.with_elements(core_elements)
    electric = core_basis.interpolate(mode.e)
    integrals = []
    for component in range(2):

        @Functional(dtype=complex)
        def component_integral(w):
            return w["electric"][0][component]

        integrals.append(component_integral.assemble(core_basis, electric=electric))
    return complex(integrals[int(np.argmax(np.abs(integrals)))])


def _source(
    case: Mapping[str, Any],
    *,
    offset_x_um: float | None = None,
    jones: tuple[complex, complex] | None = None,
) -> VectorGaussianSource:
    values = case["values"]
    xmin, ymin, xmax, ymax = case["mesh_build"].bounds_um
    return normalize_forward_power(
        vector_gaussian(
            sigma_x_um=values["waist_x_um"],
            sigma_y_um=values["waist_y_um"],
            offset_um=(
                values["offset_x_um"] if offset_x_um is None else float(offset_x_um),
                values["offset_y_um"],
            ),
            jones=values["jones"] if jones is None else jones,
            phase_rad=values["phase_rad"],
            background_index=values["n_clad"],
            integration_bounds_um=(xmin, xmax, ymin, ymax),
        )
    )


def _projection(case: Mapping[str, Any], source: VectorGaussianSource) -> dict[str, Any]:
    amplitudes = tuple(
        source_mode_overlap(source, mode) for mode in case["bound_modes"]
    )
    return {
        "source": source,
        "amplitudes": amplitudes,
        "ledger": probability_ledger(amplitudes, source_power=float(source.power_w.real)),
    }


def _mode_amplitude(
    case: Mapping[str, Any],
    projection: Mapping[str, Any],
    mode: SolvedMode,
) -> complex:
    for retained, amplitude in zip(
        case["bound_modes"], projection["amplitudes"], strict=True
    ):
        if retained.mode_index == mode.mode_index:
            return complex(amplitude)
    raise ConvergenceError(
        f"tracked principal mode {mode.mode_index} is absent from the retained bound basis"
    )


def _track_principal(
    reference: SolvedMode,
    current: Sequence[SolvedMode],
) -> dict[str, Any]:
    reference_bounds = (
        float(np.min(reference.basis.mesh.p[0])),
        float(np.min(reference.basis.mesh.p[1])),
        float(np.max(reference.basis.mesh.p[0])),
        float(np.max(reference.basis.mesh.p[1])),
    )
    current_bounds = (
        float(np.min(current[0].basis.mesh.p[0])),
        float(np.min(current[0].basis.mesh.p[1])),
        float(np.max(current[0].basis.mesh.p[0])),
        float(np.max(current[0].basis.mesh.p[1])),
    )

    def contains(outer, inner) -> bool:
        return bool(
            outer[0] <= inner[0]
            and outer[1] <= inner[1]
            and outer[2] >= inner[2]
            and outer[3] >= inner[3]
        )

    if contains(current_bounds, reference_bounds):
        tracking_reference = reference
        tracking_current = tuple(
            _project_mode_to_basis(mode, reference) for mode in current
        )
    else:
        if not contains(reference_bounds, current_bounds):
            raise ConvergenceError("tracked_overlap: mesh domains do not contain one another")
        tracking_reference = _project_mode_to_basis(reference, current[0])
        tracking_current = tuple(current)
    assignments = tuple(
        track_modes(
            (tracking_reference,),
            tracking_current,
            minimum_overlap=TRACKED_OVERLAP_THRESHOLD,
        )
    )
    assignment = next(
        (item for item in assignments if item.previous_index == 0),
        None,
    )
    if assignment is None:
        raise ConvergenceError("tracked_overlap: no principal-mode assignment")
    if assignment.overlap < -1e-12 or assignment.overlap > 1.0 + 1e-12:
        raise ConvergenceError(
            f"tracked_overlap: {assignment.overlap:.17g} is outside [0, 1]"
        )
    assignment = replace(
        assignment,
        overlap=float(np.clip(assignment.overlap, 0.0, 1.0)),
    )
    if (
        not np.isfinite(assignment.overlap)
        or assignment.overlap < TRACKED_OVERLAP_THRESHOLD
        or not assignment.accepted
    ):
        raise ConvergenceError(
            f"tracked_overlap: {assignment.overlap:.17g} >= "
            f"{TRACKED_OVERLAP_THRESHOLD:.17g} required"
        )
    if not 0 <= assignment.current_index < len(current):
        raise ConvergenceError("tracked_overlap: assignment index is out of range")
    return {
        "mode": current[assignment.current_index],
        "assignment": assignment,
    }


def _project_mode_to_basis(mode: SolvedMode, target: SolvedMode) -> SolvedMode:
    """L2-project one complex vector/scalar field pair onto a target mesh basis."""

    def project_field(coefficients: np.ndarray) -> np.ndarray:
        (transverse, transverse_basis), (longitudinal, longitudinal_basis) = mode.basis.split(
            coefficients
        )
        transverse_interpolator = transverse_basis.interpolator(transverse)
        longitudinal_interpolator = longitudinal_basis.interpolator(longitudinal)

        def values_at(coordinates):
            trailing_shape = coordinates.shape[1:]
            flattened = coordinates.reshape(2, -1)
            transverse_values = transverse_interpolator(flattened).reshape(
                (2,) + trailing_shape
            )
            longitudinal_values = longitudinal_interpolator(flattened).reshape(
                trailing_shape
            )
            return transverse_values, longitudinal_values

        return target.basis.project(
            values_at,
            dtype=complex,
        )

    return replace(
        mode,
        basis=target.basis,
        e=project_field(mode.e),
        h=project_field(mode.h),
    )


def _case_diagnostics(case: Mapping[str, Any]) -> list[dict[str, Any]]:
    diagnostics = []
    principal_index = case["principal_quasi_te_mode"].mode_index
    for mode in case["bound_modes"]:
        poynting = longitudinal_poynting(
            mode,
            np.asarray([[0.0, 0.1, -0.1], [0.0, 0.0, 0.0]], dtype=float),
        )
        diagnostics.append(
            {
                "mode_index": mode.mode_index,
                "role": (
                    "principal_quasi_te"
                    if mode.mode_index == principal_index
                    else "retained_bound_mode"
                ),
                "beta_per_um": mode.beta_per_um,
                "n_eff": mode.n_eff,
                "power_w": mode.power_w,
                "power_error": mode.power_error,
                "algebraic_residual": mode.algebraic_residual,
                "phase_rotation": mode.phase_rotation,
                "phase_reference_integral": _phase_reference(mode),
                "classification": asdict(case["classifications"][mode.mode_index]),
                "effective_area_um2": effective_area(mode),
                "core_confinement": core_confinement(mode, ("core",)),
                "longitudinal_poynting_w_per_um2": {
                    "minimum": float(np.min(poynting)),
                    "maximum": float(np.max(poynting)),
                    "mean": float(np.mean(poynting)),
                },
            }
        )
    return diagnostics


def _sample_fields(case: Mapping[str, Any], mode: SolvedMode, points_per_axis: int):
    xmin, ymin, xmax, ymax = case["mesh_build"].bounds_um
    margin = 1e-9
    x_axis = np.linspace(xmin + margin, xmax - margin, points_per_axis)
    y_axis = np.linspace(ymin + margin, ymax - margin, points_per_axis)
    xx, yy = np.meshgrid(x_axis, y_axis)
    points = np.vstack((xx.ravel(), yy.ravel()))
    (electric_t, electric_t_basis), (electric_z, electric_z_basis) = mode.basis.split(mode.e)
    (magnetic_t, magnetic_t_basis), (magnetic_z, magnetic_z_basis) = mode.basis.split(mode.h)
    electric_xy = (
        electric_t_basis.interpolator(electric_t)(points) * FEMWELL_FIELD_TO_SI
    )
    magnetic_xy = (
        magnetic_t_basis.interpolator(magnetic_t)(points) * FEMWELL_FIELD_TO_SI
    )
    electric_longitudinal = (
        electric_z_basis.interpolator(electric_z)(points) * FEMWELL_FIELD_TO_SI
    )
    magnetic_longitudinal = (
        magnetic_z_basis.interpolator(magnetic_z)(points) * FEMWELL_FIELD_TO_SI
    )
    shape = xx.shape
    fields = {
        "principal_Ex": np.asarray(electric_xy[0]).reshape(shape),
        "principal_Ey": np.asarray(electric_xy[1]).reshape(shape),
        "principal_Ez": np.asarray(electric_longitudinal).reshape(shape),
        "principal_Hx": np.asarray(magnetic_xy[0]).reshape(shape),
        "principal_Hy": np.asarray(magnetic_xy[1]).reshape(shape),
        "principal_Hz": np.asarray(magnetic_longitudinal).reshape(shape),
    }
    fields["electric_intensity"] = sum(
        np.abs(fields[name]) ** 2
        for name in ("principal_Ex", "principal_Ey", "principal_Ez")
    )
    fields["poynting_z"] = longitudinal_poynting(mode, points).reshape(shape)
    return {"x": x_axis, "y": y_axis, "points": points, "fields": fields}


def _convergence_point(case: Mapping[str, Any], principal: SolvedMode, token: str):
    return {
        "solve_token": token,
        "mesh_scale": case["mesh_scale"],
        "domain_scale": case["domain_scale"],
        "order": case["order"],
        "triangle_count": case["mesh_build"].triangle_count,
        "n_eff": principal.n_eff,
        "power_error": principal.power_error,
        "algebraic_residual": principal.algebraic_residual,
    }


def _order_sensitivity(
    order_one_case: Mapping[str, Any],
    order_one_mode: SolvedMode,
    order_two_case: Mapping[str, Any],
    order_two_mode: SolvedMode,
) -> tuple[list[dict[str, Any]], GateDecision]:
    """Compare polynomial orders only on exactly matching mesh/domain scales."""
    if order_one_case["order"] != 1 or order_two_case["order"] != 2:
        raise ValueError("order sensitivity requires order-1 and order-2 cases")
    if (
        order_one_case["mesh_scale"] != order_two_case["mesh_scale"]
        or order_one_case["domain_scale"] != order_two_case["domain_scale"]
    ):
        raise ValueError("order sensitivity requires matching mesh and domain scales")
    points = [
        _convergence_point(
            order_one_case, order_one_mode, "order-1-medium-nominal"
        ),
        _convergence_point(
            order_two_case, order_two_mode, "order-2-medium-nominal"
        ),
    ]
    drift = float(abs(order_two_mode.n_eff - order_one_mode.n_eff))
    return points, GateDecision(
        "order_spot_neff_drift",
        drift,
        "<",
        MESH_NEFF_DRIFT_THRESHOLD,
        bool(drift < MESH_NEFF_DRIFT_THRESHOLD),
    )


def validate_1c_result_semantics(record: Mapping[str, Any]) -> None:
    """Reject the unrepresented source channel when labelled as propagation loss."""
    source = record.get("source")
    if not isinstance(source, Mapping):
        raise ValueError("Experiment 1C result requires a source mapping")
    loss = source.get("propagation_loss")
    if isinstance(loss, str) and "radiation_or_unrepresented_probability" in loss:
        raise ValueError(
            "radiation_or_unrepresented_probability is unrepresented source probability, not propagation loss"
        )


def _write_figures(
    staging: Path,
    *,
    accepted: Mapping[str, Any],
    sampled: Mapping[str, Any],
    projection: Mapping[str, Any],
    sweeps: Mapping[str, Any],
    convergence: Sequence[Mapping[str, Any]],
) -> None:
    values = accepted["values"]
    plot_geometry(
        accepted["cores"],
        accepted["domain"],
        {"core": f"n={values['n_core']:.2f}; cladding n={values['n_clad']:.2f}"},
        staging / "1c_geometry.png",
        "Experiment 1C geometry — rectangular SiN core in uniform silica cladding",
    )
    grid = {"x": sampled["x"], "y": sampled["y"]}
    fields = sampled["fields"]
    plot_mode_components(
        grid,
        {
            f"{name.removeprefix('principal_')} [V/m]": fields[name]
            for name in ("principal_Ex", "principal_Ey", "principal_Ez")
        }
        | {
            f"{name.removeprefix('principal_')} [A/m]": fields[name]
            for name in ("principal_Hx", "principal_Hy", "principal_Hz")
        },
        accepted["cores"],
        staging / "1c_mode_components.png",
        "Experiment 1C mode components — signed complex phase-fixed E (V/m) and H (A/m)",
    )
    plot_mode_components(
        grid,
        {
            "|E|^2 [(V/m)^2]": fields["electric_intensity"],
            "S_z [W/um^2]": fields["poynting_z"],
        },
        accepted["cores"],
        staging / "1c_intensity_poynting.png",
        "Experiment 1C intensity (V/m)^2 and longitudinal Poynting flux W/um^2 — full-vector principal mode",
    )
    ledger = projection["ledger"]
    plot_projection(
        [
            f"{accepted['classifications'][mode.mode_index].polarization}{mode.mode_index}"
            for mode in accepted["bound_modes"]
        ],
        projection["amplitudes"],
        {
            "guided": ledger["guided_probability"],
            "unrepresented": ledger["radiation_or_unrepresented_probability"],
            "closure error": ledger["numerical_closure_error"],
        },
        staging / "1c_photon_projection.png",
        "Experiment 1C photon projection — complex retained-mode amplitudes and probability ledger",
    )
    plot_sweep(
        np.arange(len(next(iter(sweeps.values()))["points"])),
        {
            name: [point["guided_probability"] for point in sweep["points"]]
            for name, sweep in sweeps.items()
        },
        "ordered sweep point (values recorded in JSON)",
        "guided probability",
        staging / "1c_parameter_sweeps.png",
        "Experiment 1C parameter sweeps — rebuilt device and reused-source policies",
    )
    mesh_points = convergence[0]["points"]
    domain_points = convergence[1]["points"]
    order_points = convergence[2]["points"]
    mesh_values = np.asarray([point["n_eff"] for point in mesh_points], dtype=complex)
    domain_values = np.asarray([point["n_eff"] for point in domain_points], dtype=complex)
    mesh_name = "mesh delta n_eff (dimensionless)"
    domain_name = "domain delta n_eff (dimensionless)"
    metrics = {
        mesh_name: np.abs(mesh_values - mesh_values[-1]),
        domain_name: np.abs(domain_values - domain_values[-1]),
    }
    thresholds = {
        mesh_name: MESH_NEFF_DRIFT_THRESHOLD,
        domain_name: DOMAIN_NEFF_DRIFT_THRESHOLD,
    }
    if len(order_points) >= 2:
        order_values = np.asarray(
            [point["n_eff"] for point in order_points],
            dtype=complex,
        )
        order_drift = float(abs(order_values[-1] - order_values[0]))
        order_name = (
            "order 1-to-2 delta n_eff at medium/nominal (dimensionless)"
        )
        # The shared plot contract uses one categorical abscissa for every
        # metric.  Order sensitivity is one accepted two-point gate, so repeat
        # that scalar across the mesh/domain levels instead of inventing
        # additional polynomial-order solves.
        metrics[order_name] = np.full(len(mesh_points), order_drift)
        thresholds[order_name] = MESH_NEFF_DRIFT_THRESHOLD
    plot_convergence(
        [f"level {index}" for index in range(len(mesh_points))],
        metrics,
        thresholds,
        staging / "1c_convergence.png",
        (
            "Experiment 1C convergence — dimensionless delta n_eff with strict "
            "mesh/domain/order thresholds"
            if len(order_points) >= 2
            else "Experiment 1C convergence — dimensionless mesh/domain delta n_eff; order gate is production-only"
        ),
    )


def run(parameters_path: Path, output_dir: Path, *, profile: str = "production") -> dict:
    """Run Experiment 1C and publish only after every scientific gate passes."""
    if profile not in {"production", "test"}:
        raise ValueError("profile must be 'production' or 'test'")
    parameter_path = Path(parameters_path).resolve()
    output = Path(output_dir).resolve()
    if not output.is_dir():
        raise ValueError(f"output_dir does not exist: {output}")
    record = load_parameter_record(parameter_path)
    if record["experiment_id"] != "1C":
        raise ValueError("Experiment 1C driver requires an experiment_id of '1C'")
    base_values = _baseline_values(record)
    if float(_q(record, "numerical", "pml_thickness")) != 0.0:
        raise ValueError("Experiment 1C bound baseline requires zero PML thickness")

    if profile == "test":
        candidate_mode_count = 4
        accepted_mesh_scale = 2.0
        accepted_domain_scale = 0.80
        mesh_scales = (1.50, 1.00)
        domain_scales = (0.80, 1.00)
        sweep_values = TEST_SWEEPS
        polarization_values = TEST_POLARIZATIONS
    else:
        candidate_mode_count = None
        accepted_mesh_scale = 0.75
        accepted_domain_scale = 1.00
        mesh_scales = (1.50, 1.00, 0.75)
        domain_scales = (0.80, 1.00, 1.25)
        sweep_values = PRODUCTION_SWEEPS
        polarization_values = PRODUCTION_POLARIZATIONS

    solve_index = 0
    with tempfile.TemporaryDirectory(dir=output, prefix=".work-1c-") as work_name:
        work_root = Path(work_name)

        def solve_case(
            case_record: Mapping[str, Any],
            *,
            mesh_scale: float,
            domain_scale: float,
            order: int,
            token: str,
        ) -> dict[str, Any]:
            nonlocal solve_index
            solve_index += 1
            case_dir = work_root / f"{solve_index:03d}-{token}"
            case_dir.mkdir()
            return build_1c_case(
                case_record,
                mesh_scale=mesh_scale,
                domain_scale=domain_scale,
                order=order,
                candidate_mode_count=candidate_mode_count,
                work_dir=case_dir,
            )

        accepted = solve_case(
            record,
            mesh_scale=accepted_mesh_scale,
            domain_scale=accepted_domain_scale,
            order=1,
            token="accepted",
        )
        principal = accepted["principal_quasi_te_mode"]
        accepted_source = _source(accepted)
        accepted_projection = _projection(accepted, accepted_source)

        all_cases = [accepted]
        tracked_overlaps: list[float] = []
        mesh_points = []
        medium_nominal_case: dict[str, Any] | None = None
        medium_nominal_mode: SolvedMode | None = None
        for index, scale in enumerate(mesh_scales):
            case = solve_case(
                record,
                mesh_scale=scale,
                domain_scale=1.0 if profile == "production" else 0.80,
                order=1,
                token=f"mesh-{index}",
            )
            tracked = _track_principal(principal, case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            mesh_points.append(_convergence_point(case, tracked["mode"], f"mesh-{index}"))
            if profile == "production" and scale == 1.00:
                medium_nominal_case = case
                medium_nominal_mode = tracked["mode"]
            all_cases.append(case)

        domain_points = []
        for index, scale in enumerate(domain_scales):
            case = solve_case(
                record,
                mesh_scale=0.75 if profile == "production" else 1.00,
                domain_scale=scale,
                order=1,
                token=f"domain-{index}",
            )
            tracked = _track_principal(principal, case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            domain_points.append(_convergence_point(case, tracked["mode"], f"domain-{index}"))
            all_cases.append(case)

        order_points = [_convergence_point(accepted, principal, "test-order-1-only")]
        order_decisions: tuple[GateDecision, ...] = ()
        if profile == "production":
            order_case = solve_case(
                record,
                mesh_scale=1.00,
                domain_scale=1.00,
                order=2,
                token="order-2-medium",
            )
            if medium_nominal_case is None or medium_nominal_mode is None:
                raise RuntimeError("missing computed order-1 medium/nominal reference")
            tracked = _track_principal(
                medium_nominal_mode,
                order_case["quasi_te_modes"],
            )
            tracked_overlaps.append(tracked["assignment"].overlap)
            order_points, order_decision = _order_sensitivity(
                medium_nominal_case,
                medium_nominal_mode,
                order_case,
                tracked["mode"],
            )
            order_decisions = (order_decision,)
            all_cases.append(order_case)

        sweeps: dict[str, Any] = {}
        sweep_closures: list[float] = []
        device_specs = (
            ("width_um", "geometry", "width"),
            ("height_um", "geometry", "height"),
            ("wavelength_um", "wavelength", "vacuum_wavelength"),
        )
        for sweep_name, section, quantity_name in device_specs:
            points = []
            for index, value in enumerate(sweep_values[sweep_name]):
                changed = _changed_quantity(record, section, quantity_name, value)
                case = solve_case(
                    changed,
                    mesh_scale=accepted_mesh_scale,
                    domain_scale=accepted_domain_scale,
                    order=1,
                    token=f"{sweep_name}-{index}",
                )
                tracked = _track_principal(principal, case["quasi_te_modes"])
                tracked_overlaps.append(tracked["assignment"].overlap)
                projection = _projection(case, _source(case))
                sweep_closures.append(projection["ledger"]["numerical_closure_error"])
                points.append(
                    {
                        "value": value,
                        "solve_token": f"{sweep_name}-{index}",
                        "n_eff": tracked["mode"].n_eff,
                        "guided_probability": projection["ledger"]["guided_probability"],
                        "complex_principal_amplitude": _mode_amplitude(
                            case, projection, tracked["mode"]
                        ),
                        "tracking": asdict(tracked["assignment"]),
                    }
                )
                all_cases.append(case)
            sweeps[sweep_name] = {
                "basis_policy": "mesh_and_modes_rebuilt",
                "values": list(sweep_values[sweep_name]),
                "points": points,
            }

        offset_points = []
        for value in sweep_values["source_offset_x_um"]:
            projection = _projection(
                accepted,
                _source(accepted, offset_x_um=float(value)),
            )
            sweep_closures.append(projection["ledger"]["numerical_closure_error"])
            offset_points.append(
                {
                    "value": value,
                    "solve_token": "accepted",
                    "guided_probability": projection["ledger"]["guided_probability"],
                    "complex_bound_mode_amplitudes": projection["amplitudes"],
                    "retained_bound_mode_probability_ledger": projection["ledger"],
                }
            )
        sweeps["source_offset_x_um"] = {
            "basis_policy": "accepted_modal_basis_reused",
            "values": list(sweep_values["source_offset_x_um"]),
            "points": offset_points,
        }

        polarization_points = []
        for label, jones in polarization_values.items():
            projection = _projection(
                accepted,
                _source(accepted, jones=tuple(complex(value) for value in jones)),
            )
            sweep_closures.append(projection["ledger"]["numerical_closure_error"])
            polarization_points.append(
                {
                    "value": label,
                    "jones": tuple(complex(value) for value in jones),
                    "solve_token": "accepted",
                    "guided_probability": projection["ledger"]["guided_probability"],
                    "complex_bound_mode_amplitudes": projection["amplitudes"],
                    "retained_bound_mode_probability_ledger": projection["ledger"],
                }
            )
        sweeps["source_polarization"] = {
            "basis_policy": "accepted_modal_basis_reused",
            "values": list(polarization_values),
            "points": polarization_points,
        }

        omega_0 = 2 * np.pi * c / (base_values["wavelength_um"] * 1e-6)
        if profile == "test":
            relative_frequencies = np.asarray([0.0])
            omega = np.asarray([omega_0])
            spectral_betas = np.asarray([principal.beta_per_um], dtype=complex)
            spectral_overlaps = np.asarray(
                [_mode_amplitude(accepted, accepted_projection, principal)], dtype=complex
            )
            spectral_tracking: list[dict[str, Any]] = []
        else:
            relative_frequencies = PRODUCTION_RELATIVE_FREQUENCIES.copy()
            omega = omega_0 * (1.0 + relative_frequencies)
            spectral_betas_list = []
            spectral_overlaps_list = []
            spectral_tracking = []
            for index, omega_value in enumerate(omega):
                wavelength_um = 2 * np.pi * c / omega_value * 1e6
                spectral_record = _changed_quantity(
                    record,
                    "wavelength",
                    "vacuum_wavelength",
                    float(wavelength_um),
                )
                case = solve_case(
                    spectral_record,
                    mesh_scale=accepted_mesh_scale,
                    domain_scale=accepted_domain_scale,
                    order=1,
                    token=f"spectral-{index}",
                )
                tracked = _track_principal(principal, case["quasi_te_modes"])
                tracked_overlaps.append(tracked["assignment"].overlap)
                projection = _projection(case, _source(case))
                spectral_betas_list.append(tracked["mode"].beta_per_um)
                spectral_overlaps_list.append(
                    _mode_amplitude(case, projection, tracked["mode"])
                )
                spectral_tracking.append(asdict(tracked["assignment"]))
                sweep_closures.append(projection["ledger"]["numerical_closure_error"])
                all_cases.append(case)
            spectral_betas = np.asarray(spectral_betas_list, dtype=complex)
            spectral_overlaps = np.asarray(spectral_overlaps_list, dtype=complex)

        spectral_envelope = np.exp(
            -((omega - omega_0) ** 2)
            / (4 * base_values["spectral_bandwidth_rad_s"] ** 2)
        ).astype(complex)
        spectral_source = spectral_envelope / np.linalg.norm(spectral_envelope)
        spectral_modal = spectral_overlaps * spectral_source
        spectral_response: dict[str, Any] = {
            "relative_frequency_offsets": relative_frequencies,
            "omega_rad_s": omega,
            "beta_per_um": spectral_betas,
            "source_spectral_amplitude": spectral_source,
            "overlap_amplitude_c_m": spectral_overlaps,
            "modal_spectral_amplitude": spectral_modal,
            "tracking": spectral_tracking,
            "spectral_amplitude_convention": "f_source proportional to exp[-(omega-omega0)^2/(4 sigma_omega^2)]; discrete sum |f_source|^2=1; f_m=c_m f_source",
        }
        if profile == "production":
            spectral_response.update(
                group_response(omega, spectral_betas, carrier_index=len(omega) // 2)
            )
        else:
            spectral_response["group_response_status"] = (
                "one-carrier test profile; nine-frequency derivatives are a production calculation"
            )

        power_errors = [
            mode.power_error
            for case in all_cases
            for mode in case["bound_modes"]
        ]
        residuals = [
            mode.algebraic_residual
            for case in all_cases
            for mode in case["bound_modes"]
        ]
        closure_errors = [accepted_projection["ledger"]["numerical_closure_error"]]
        closure_errors.extend(sweep_closures)
        decisions = tuple(
            evaluate_convergence(
                mesh_neff=[point["n_eff"] for point in mesh_points],
                domain_neff=[point["n_eff"] for point in domain_points],
                power_errors=power_errors,
                residuals=residuals,
                tracked_overlaps=tracked_overlaps,
                closure_errors=closure_errors,
            )
        ) + order_decisions
        require_all_gates(decisions)

        convergence = [
            {
                "family": "mesh_scale",
                "accepted_array_policy": (
                    "fine 0.75 at nominal domain 1.00"
                    if profile == "production"
                    else "coarse/medium real-solver test gate"
                ),
                "points": mesh_points,
            },
            {
                "family": "domain_scale",
                "enlargement_gate": 1.25 if profile == "production" else 1.00,
                "points": domain_points,
            },
            {
                "family": "order",
                "spot_check_policy": (
                    "order-2 medium/nominal"
                    if profile == "production"
                    else "order-1 only in test profile"
                ),
                "points": order_points,
            },
        ]

        mode_diagnostics = _case_diagnostics(accepted)
        sampled = _sample_fields(
            accepted,
            principal,
            41 if profile == "test" else 81,
        )
        source_grid = accepted_source.electric_xy(sampled["points"])
        grid_shape = (len(sampled["y"]), len(sampled["x"]))
        field_arrays: dict[str, np.ndarray] = {
            "x_um": sampled["x"],
            "y_um": sampled["y"],
            **sampled["fields"],
            "source_Ex": source_grid[0].reshape(grid_shape),
            "source_Ey": source_grid[1].reshape(grid_shape),
            "complex_bound_mode_amplitudes": np.asarray(
                accepted_projection["amplitudes"], dtype=complex
            ),
            "relative_frequency_offsets": relative_frequencies,
            "omega_rad_s": omega,
            "spectral_beta_per_um": spectral_betas,
            "source_spectral_amplitude": spectral_source,
            "modal_spectral_amplitude": spectral_modal,
        }

        mesh_build = accepted["mesh_build"]
        status = "test" if profile == "test" else "accepted"
        result_record: dict[str, Any] = {
            "schema_version": RESULT_SCHEMA_VERSION,
            "experiment_id": "1C",
            "status": status,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "command": [
                "python",
                "run_1c.py",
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
                "femwell": metadata.version("femwell"),
                "gmsh": metadata.version("gmsh"),
                "matplotlib": mpl.__version__,
            },
            "inputs": {
                "parameter_status": record["status"],
                "profile": profile,
                "width_um": base_values["width_um"],
                "height_um": base_values["height_um"],
                "core_index": base_values["n_core"],
                "cladding_index": base_values["n_clad"],
                "vacuum_wavelength_um": base_values["wavelength_um"],
                "mesh_order": 1,
                "requested_mode_count": 4 if profile == "test" else base_values["num_modes"],
                "eigenvalue_search_center": base_values["n_guess"],
                "accepted_mesh_scale": accepted_mesh_scale,
                "accepted_domain_scale": accepted_domain_scale,
                "test_resolution_scale": 2.0 if profile == "test" else None,
                "spectral_samples": 1 if profile == "test" else len(PRODUCTION_RELATIVE_FREQUENCIES),
                "mesh": {
                    "artifact": "1c_mesh.msh",
                    "triangle_count": mesh_build.triangle_count,
                    "material_cells": mesh_build.material_cells,
                    "bounds_um": mesh_build.bounds_um,
                    "bulk_mesh_size_um": accepted["bulk_mesh_size_um"],
                    "core_interface_resolution_um": accepted[
                        "core_interface_resolution_um"
                    ],
                    "cladding_resolution_um": accepted["cladding_resolution_um"],
                    "resolution_policy": "shared single-core resolution uses the frozen corner/interface value conservatively",
                },
                "units": {
                    "geometry": "um",
                    "wavelength": "um",
                    "beta_per_um": "rad/um",
                    "power": "W",
                    "effective_area": "um^2",
                    "electric_field": "V/m",
                    "magnetic_field": "A/m",
                    "electric_intensity": "(V/m)^2",
                    "longitudinal_poynting": "W/um^2",
                    "spectral_angular_frequency": "rad/s",
                },
            },
            "modes": mode_diagnostics,
            "source": {
                "normalization": "unit forward time-averaged power on the finite FEM domain",
                "power_w": accepted_source.power_w,
                "electric_scale": accepted_source.electric_scale,
                "waist_x_um": accepted_source.sigma_x_um,
                "waist_y_um": accepted_source.sigma_y_um,
                "offset_um": accepted_source.offset_um,
                "jones": accepted_source.jones,
                "integration_bounds_um": accepted_source.integration_bounds_um,
                "complex_bound_mode_amplitudes": accepted_projection["amplitudes"],
                "retained_bound_mode_probability_ledger": accepted_projection["ledger"],
                "retained_bound_mode_probability_ledger_interpretation": "radiation_or_unrepresented_probability is unrepresented source probability, not propagation loss",
                "spectral_response": spectral_response,
            },
            "projections": [
                {
                    "mode_index": mode.mode_index,
                    "role": (
                        "principal_quasi_te"
                        if mode.mode_index == principal.mode_index
                        else "retained_bound_mode"
                    ),
                    "classification": asdict(
                        accepted["classifications"][mode.mode_index]
                    ),
                    "complex_amplitude": amplitude,
                    "probability": abs(amplitude) ** 2,
                }
                for mode, amplitude in zip(
                    accepted["bound_modes"],
                    accepted_projection["amplitudes"],
                    strict=True,
                )
            ],
            "sweeps": sweeps,
            "convergence": convergence,
            "acceptance": [asdict(decision) for decision in decisions],
            "limitations": [
                "The retained guided-mode basis does not represent every radiation or cladding channel.",
                "Unrepresented source probability is not propagation attenuation or material loss.",
                "The frozen baseline is nondispersive and lossless; material absorption is zero by construction.",
                "A uniform cross-section eigenmode calculation does not determine reflection.",
                "Test-profile output is reduced real-solver evidence and can never carry accepted production status.",
            ],
            "artifacts": {name: name for name in REQUIRED_ARTIFACTS},
        }
        validate_1c_result_semantics(result_record)

        with staged_publication(output, REQUIRED_ARTIFACTS) as staging:
            _write_figures(
                staging,
                accepted=accepted,
                sampled=sampled,
                projection=accepted_projection,
                sweeps=sweeps,
                convergence=convergence,
            )
            write_complex_npz(field_arrays, staging / "1c_fields.npz")
            shutil.copyfile(mesh_build.mesh_path, staging / "1c_mesh.msh")
            write_results_json(result_record, staging / "1c_results.json")

    return json.loads((output / "1c_results.json").read_text(encoding="utf-8"))


def _default_parameters() -> Path:
    return Path(__file__).resolve().parent / "baseline_parameters.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=Path, default=_default_parameters())
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=experiment_asset_dir("ch01", "rectangular"),
    )
    parser.add_argument("--profile", choices=("production", "test"), default="production")
    arguments = parser.parse_args(argv)
    run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
