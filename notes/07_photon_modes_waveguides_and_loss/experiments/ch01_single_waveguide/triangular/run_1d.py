"""Experiment 1D full-vector triangular dielectric-waveguide driver."""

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
        "triangular",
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
        / "triangular"
        / "run_1d.py"
    )
    if actual_ancestors != expected_ancestors or driver_path != expected_driver:
        raise RuntimeError(
            "direct Experiment 1D entry point has an unexpected Notes 7 ancestry"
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
from experiments.common.fem_geometry import build_waveguide_mesh, triangle_core
from experiments.common.fem_modes import ModeSolve, SolvedMode, solve_modes
from experiments.common.modal_analysis import (
    FEMWELL_FIELD_TO_SI,
    classify_mode,
    core_confinement,
    effective_area,
    group_response,
    integrated_longitudinal_poynting,
    longitudinal_poynting,
    probability_ledger,
    source_mode_overlap,
    track_modes,
    vector_overlap,
)
from experiments.common.parameter_schema import load_parameter_record, quantity_value
from experiments.common.paths import experiment_asset_dir
from experiments.common.photon_sources import (
    VectorGaussianSource,
    normalize_forward_power,
    vector_gaussian,
)


REQUIRED_ARTIFACTS = (
    "1d_geometry.png",
    "1d_mode_components.png",
    "1d_intensity_poynting.png",
    "1d_photon_projection.png",
    "1d_corner_parameter_sweeps.png",
    "1d_convergence.png",
    "1d_results.json",
    "1d_fields.npz",
    "1d_mesh.msh",
)
PRODUCTION_RELATIVE_FREQUENCIES = np.asarray(
    [-5.00e-4, -3.75e-4, -2.50e-4, -1.25e-4, 0.0, 1.25e-4, 2.50e-4, 3.75e-4, 5.00e-4],
    dtype=float,
)
PRODUCTION_SWEEPS = {
    "base_width_um": (0.70, 0.80, 0.90),
    "height_um": (0.40, 0.50, 0.60),
    "orientation_deg": (-10.0, 0.0, 10.0),
    "source_offset_x_um": (-0.25, 0.0, 0.25),
    "corner_radius_um": (0.0, 0.02, 0.05),
}
TEST_SWEEPS = {
    "base_width_um": (0.80, 0.90),
    "height_um": (0.50, 0.60),
    "orientation_deg": (0.0, 10.0),
    "source_offset_x_um": (0.0, 0.25),
    # All three values are retained because corner behavior, unlike the other
    # reduced sweeps, is itself a required test-profile numerical gate.
    "corner_radius_um": PRODUCTION_SWEEPS["corner_radius_um"],
}
PRODUCTION_MESH_SCALES = (1.50, 1.00, 0.75)
PRODUCTION_DOMAIN_SCALES = (0.80, 1.00, 1.25)
COMMON_BASIS_RETAINED_POWER_THRESHOLD = 0.80
# Immutable approved scientific input contract.  This deliberately does not
# read the runtime parameter file: that file cannot also be its own source of
# truth.  The lifecycle status is validated separately below because the same
# reviewed science is valid both before and after its production transition.
APPROVED_EXTERNAL_RECORD_JSON = r"""
{
  "experiment_id": "1D",
  "title": "triangular dielectric waveguide",
  "status": "planned",
  "solver": {
    "name": "femwell",
    "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}
  },
  "geometry": {
    "base_width": {"value": 0.80, "unit": "um", "selection_status": "unselected"},
    "height": {"value": 0.50, "unit": "um", "selection_status": "unselected"},
    "apex_angle": {"value": 77.3196, "unit": "deg", "selection_status": "unselected"},
    "sidewall_angle": {"value": 51.3402, "unit": "deg", "selection_status": "unselected"},
    "orientation_angle": {"value": 0.0, "unit": "deg", "selection_status": "unselected"},
    "corner_radius": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "exact_vertices": {"value": [[-0.4, -0.25], [0.4, -0.25], [0.0, 0.25]], "unit": "coordinate-list", "selection_status": "unselected"}
  },
  "materials": {
    "core_index": {"value": 2.0, "unit": "1", "selection_status": "unselected"},
    "cladding_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
    "substrate_index": {"value": 1.44, "unit": "1", "selection_status": "unselected"},
    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": 0.0, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": 1.55, "unit": "um", "selection_status": "unselected"}
  },
  "source": {
    "waist_x": {"value": 0.45, "unit": "um", "selection_status": "unselected"},
    "waist_y": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
    "offset_x": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "offset_y": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "jones_x": {"value": "1+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
    "jones_y": {"value": "0+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "mesh_order": {"value": 1, "unit": "count", "selection_status": "unselected"},
    "bulk_mesh_size": {"value": 0.08, "unit": "um", "selection_status": "unselected"},
    "corner_refinement_size": {"value": 0.025, "unit": "um", "selection_status": "unselected"},
    "cladding_mesh_size": {"value": 0.20, "unit": "um", "selection_status": "unselected"},
    "domain_width": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
    "domain_height": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
    "pml_thickness": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "eigenvalue_search_center": {"value": 1.70, "unit": "1", "selection_status": "unselected"},
    "requested_mode_count": {"value": 6, "unit": "count", "selection_status": "unselected"},
    "eigensolver_tolerance": {"value": 1e-8, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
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
"""


def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
    return quantity_value(record, section, name)


def _require_frozen_integer(
    record: Mapping[str, Any], name: str, expected: int
) -> int:
    value = _q(record, "numerical", name)
    if type(value) is not int or value != expected:
        raise ValueError(f"Experiment 1D {name} must be exact integer {expected}")
    return value


def _derived_triangle(base_width_um: float, height_um: float) -> dict[str, Any]:
    base = float(base_width_um)
    height = float(height_um)
    if not np.isfinite(base) or base <= 0 or not np.isfinite(height) or height <= 0:
        raise ValueError("Experiment 1D base_width and height must be finite and positive")
    return {
        "vertices": [[-base / 2, -height / 2], [base / 2, -height / 2], [0.0, height / 2]],
        "apex_angle_deg": math.degrees(2.0 * math.atan(base / (2.0 * height))),
        "sidewall_angle_deg": math.degrees(math.atan(2.0 * height / base)),
    }


def _validate_supported_1d_physics(record: Mapping[str, Any]) -> None:
    """Reject external model changes before temporary work or meshing."""
    _require_frozen_integer(record, "mesh_order", 1)
    _require_frozen_integer(record, "requested_mode_count", 6)
    _require_frozen_integer(record, "spectral_samples", 9)
    base = float(_q(record, "geometry", "base_width"))
    height = float(_q(record, "geometry", "height"))
    derived = _derived_triangle(base, height)
    vertices = _q(record, "geometry", "exact_vertices")
    try:
        numeric_vertices = [[float(value) for value in point] for point in vertices]
    except (TypeError, ValueError) as exc:
        raise ValueError("Experiment 1D exact_vertices must be the derived triangle vertices") from exc
    if len(numeric_vertices) != 3 or any(len(point) != 2 for point in numeric_vertices):
        raise ValueError("Experiment 1D exact_vertices must contain exactly three 2D vertices")
    if not np.allclose(numeric_vertices, derived["vertices"], rtol=0.0, atol=1e-12):
        raise ValueError("Experiment 1D exact_vertices must match base_width and height")
    if not math.isclose(
        float(_q(record, "geometry", "apex_angle")),
        derived["apex_angle_deg"],
        rel_tol=0.0,
        abs_tol=5e-5,
    ):
        raise ValueError("Experiment 1D apex_angle must equal the derived value 77.3196 deg at baseline")
    if not math.isclose(
        float(_q(record, "geometry", "sidewall_angle")),
        derived["sidewall_angle_deg"],
        rel_tol=0.0,
        abs_tol=5e-5,
    ):
        raise ValueError("Experiment 1D sidewall_angle must equal the derived value 51.3402 deg at baseline")
    orientation = float(_q(record, "geometry", "orientation_angle"))
    radius = float(_q(record, "geometry", "corner_radius"))
    if not np.isfinite(orientation):
        raise ValueError("Experiment 1D orientation_angle must be finite")
    if not np.isfinite(radius) or radius < 0:
        raise ValueError("Experiment 1D corner_radius must be finite and nonnegative")
    if _q(record, "materials", "material_dispersion_model") != "nondispersive":
        raise ValueError("Experiment 1D supports the nondispersive material model only")
    if not math.isclose(
        float(_q(record, "materials", "absorption_imag_epsilon")),
        0.0,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1D requires zero absorption_imag_epsilon")
    if not math.isclose(
        float(_q(record, "numerical", "pml_thickness")),
        0.0,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1D requires zero PML thickness")
    if not math.isclose(
        float(_q(record, "numerical", "eigensolver_tolerance")),
        EIGENPAIR_RESIDUAL_THRESHOLD,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 1D eigensolver_tolerance must be 1e-8")


def _validate_frozen_external_record(record: Mapping[str, Any]) -> None:
    """Require the exact reviewed 1D science and lifecycle before temp work."""
    for name, expected in (("mesh_order", 1), ("requested_mode_count", 6), ("spectral_samples", 9)):
        _require_frozen_integer(record, name, expected)
    bandwidth = float(_q(record, "source", "spectral_bandwidth"))
    if not np.isfinite(bandwidth) or bandwidth <= 0:
        raise ValueError("Experiment 1D spectral_bandwidth must be finite and nonzero")
    jones = np.asarray(
        [complex(_q(record, "source", "jones_x")), complex(_q(record, "source", "jones_y"))],
        dtype=complex,
    )
    if not np.all(np.isfinite(jones)) or float(np.linalg.norm(jones)) == 0.0:
        raise ValueError("Experiment 1D Jones vector must be finite and nonzero")
    status = record.get("status")
    if type(status) is not str or status not in {"planned", "implemented"}:
        raise ValueError(
            "Experiment 1D status must be exactly 'planned' or 'implemented'"
        )
    approved = json.loads(APPROVED_EXTERNAL_RECORD_JSON)
    comparable = dict(record)
    comparable["status"] = approved["status"]
    if comparable != approved:
        raise ValueError(
            "Experiment 1D external parameters must exactly match the approved scientific baseline"
        )


def _baseline_values(record: Mapping[str, Any]) -> dict[str, Any]:
    _validate_supported_1d_physics(record)
    n_clad = float(_q(record, "materials", "cladding_index"))
    substrate = float(_q(record, "materials", "substrate_index"))
    if n_clad != substrate:
        raise ValueError("Experiment 1D requires the frozen uniform cladding indices")
    return {
        "base_width_um": float(_q(record, "geometry", "base_width")),
        "height_um": float(_q(record, "geometry", "height")),
        "apex_angle_deg": float(_q(record, "geometry", "apex_angle")),
        "sidewall_angle_deg": float(_q(record, "geometry", "sidewall_angle")),
        "orientation_deg": float(_q(record, "geometry", "orientation_angle")),
        "corner_radius_um": float(_q(record, "geometry", "corner_radius")),
        "vertices_um": [[float(value) for value in point] for point in _q(record, "geometry", "exact_vertices")],
        "n_core": float(_q(record, "materials", "core_index")),
        "n_clad": n_clad,
        "wavelength_um": float(_q(record, "wavelength", "vacuum_wavelength")),
        "waist_x_um": float(_q(record, "source", "waist_x")),
        "waist_y_um": float(_q(record, "source", "waist_y")),
        "offset_x_um": float(_q(record, "source", "offset_x")),
        "offset_y_um": float(_q(record, "source", "offset_y")),
        "jones": (complex(_q(record, "source", "jones_x")), complex(_q(record, "source", "jones_y"))),
        "phase_rad": float(_q(record, "source", "relative_phase")),
        "spectral_bandwidth_rad_s": float(_q(record, "source", "spectral_bandwidth")),
        "bulk_mesh_size_um": float(_q(record, "numerical", "bulk_mesh_size")),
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
    if section == "geometry" and name in {"base_width", "height"}:
        base = float(_q(changed, "geometry", "base_width"))
        height = float(_q(changed, "geometry", "height"))
        derived = _derived_triangle(base, height)
        changed["geometry"]["exact_vertices"]["value"] = derived["vertices"]
        changed["geometry"]["apex_angle"]["value"] = derived["apex_angle_deg"]
        changed["geometry"]["sidewall_angle"]["value"] = derived["sidewall_angle_deg"]
    return changed


def build_1d_case(
    parameters: Mapping[str, Any],
    *,
    corner_radius_um: float,
    mesh_scale: float = 1.0,
    domain_scale: float = 1.0,
    order: int = 1,
    candidate_mode_count: int | None = None,
    work_dir: Path,
) -> dict:
    """Build, solve, phase-fix, classify, and select one real 1D FEM case."""
    values = _baseline_values(parameters)
    mesh_multiplier = float(mesh_scale)
    domain_multiplier = float(domain_scale)
    radius = float(corner_radius_um)
    if not np.isfinite(mesh_multiplier) or mesh_multiplier <= 0:
        raise ValueError("mesh_scale must be finite and positive")
    if not np.isfinite(domain_multiplier) or domain_multiplier <= 0:
        raise ValueError("domain_scale must be finite and positive")
    if not np.isfinite(radius) or radius < 0:
        raise ValueError("corner_radius_um must be finite and nonnegative")
    if type(order) is not int or order not in {1, 2}:
        raise ValueError("order must be an exact integer equal to 1 or 2")
    if candidate_mode_count is None:
        solver_mode_count = values["num_modes"]
    elif type(candidate_mode_count) is not int or candidate_mode_count <= 0:
        raise ValueError("candidate_mode_count must be a positive exact integer")
    else:
        solver_mode_count = candidate_mode_count
    directory = Path(work_dir).resolve()
    if not directory.is_dir():
        raise ValueError(f"work_dir does not exist: {directory}")

    core = triangle_core(
        values["vertices_um"],
        orientation_deg=values["orientation_deg"],
        corner_radius_um=radius,
    )
    half_width = values["domain_width_um"] * domain_multiplier / 2
    half_height = values["domain_height_um"] * domain_multiplier / 2
    domain = box(-half_width, -half_height, half_width, half_height)
    bulk_resolution = values["bulk_mesh_size_um"] * mesh_multiplier
    core_resolution = values["corner_refinement_um"] * mesh_multiplier
    cladding_resolution = values["cladding_mesh_size_um"] * mesh_multiplier
    mesh_build = build_waveguide_mesh(
        cores={"core": core},
        domain=domain,
        indices={"core": values["n_core"], "cladding": values["n_clad"]},
        resolutions_um={"core": bulk_resolution},
        interface_resolutions_um={"core": core_resolution},
        default_resolution_um=cladding_resolution,
        output_path=directory / "1d_mesh.msh",
        order=order,
        gmsh_file_format="gmsh22",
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
        _select_bound_modes(mode_solve, n_clad=values["n_clad"], n_core=values["n_core"])
    )
    quasi_te_modes = tuple(
        select_1d_modes(mode_solve, n_clad=values["n_clad"], n_core=values["n_core"])
    )
    if not bound_modes:
        raise ConvergenceError("Experiment 1D found no bound positive-power mode")
    if not quasi_te_modes:
        raise ConvergenceError("Experiment 1D found no bound positive-power quasi-TE mode")
    classifications = {
        mode.mode_index: classify_mode(
            mode, n_clad=values["n_clad"], n_core=values["n_core"], symmetry_axis=None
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
        "corner_radius_um": radius,
        "realized_area_um2": float(core.area),
        "mesh_scale": mesh_multiplier,
        "domain_scale": domain_multiplier,
        "order": int(order),
        "bulk_core_resolution_um": bulk_resolution,
        "core_interface_resolution_um": core_resolution,
        "cladding_resolution_um": cladding_resolution,
    }


def select_1d_modes(
    mode_solve: ModeSolve,
    *,
    n_clad: float,
    n_core: float,
) -> Sequence[SolvedMode]:
    """Return bound positive-power quasi-TE modes by decreasing effective index."""
    selected = []
    for mode in mode_solve.modes:
        classification = classify_mode(
            mode, n_clad=n_clad, n_core=n_core, symmetry_axis=None
        )
        if (
            classification.bound
            and classification.polarization == "TE"
            and float(np.real(mode.power_w)) > 0.0
        ):
            selected.append(mode)
    return tuple(sorted(selected, key=lambda mode: float(np.real(mode.n_eff)), reverse=True))


def _select_bound_modes(
    mode_solve: ModeSolve,
    *,
    n_clad: float,
    n_core: float,
) -> Sequence[SolvedMode]:
    selected = []
    for mode in mode_solve.modes:
        classification = classify_mode(
            mode, n_clad=n_clad, n_core=n_core, symmetry_axis=None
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
            jones=values["jones"],
            phase_rad=values["phase_rad"],
            background_index=values["n_clad"],
            integration_bounds_um=(xmin, xmax, ymin, ymax),
        )
    )


def _projection(case: Mapping[str, Any], source: VectorGaussianSource) -> dict[str, Any]:
    amplitudes = tuple(source_mode_overlap(source, mode) for mode in case["bound_modes"])
    return {
        "source": source,
        "amplitudes": amplitudes,
        "ledger": probability_ledger(amplitudes, source_power=float(source.power_w.real)),
    }


def _mode_amplitude(
    case: Mapping[str, Any], projection: Mapping[str, Any], mode: SolvedMode
) -> complex:
    for retained, amplitude in zip(
        case["bound_modes"], projection["amplitudes"], strict=True
    ):
        if retained.mode_index == mode.mode_index:
            return complex(amplitude)
    raise ConvergenceError(
        f"tracked principal mode {mode.mode_index} is absent from the retained bound basis"
    )


def _project_mode_to_basis(mode: SolvedMode, target: SolvedMode) -> SolvedMode:
    """L2-project a complex vector/scalar E/H pair to a physically common basis."""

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
            longitudinal_values = longitudinal_interpolator(flattened).reshape(trailing_shape)
            return transverse_values, longitudinal_values

        return target.basis.project(values_at, dtype=complex)

    return replace(
        mode,
        basis=target.basis,
        e=project_field(mode.e),
        h=project_field(mode.h),
    )


def _common_basis_self_power(mode: SolvedMode) -> float:
    """Return a validated real vector self-product on the common basis."""
    product = vector_overlap(mode, mode)
    scale = max(1.0, abs(product.real))
    if (
        not np.isfinite(product.real)
        or not np.isfinite(product.imag)
        or product.real <= 0.0
        or abs(product.imag) > 1e-8 * scale
    ):
        raise ConvergenceError(
            f"projection_retained_power: invalid common-basis self-product {product!r}"
        )
    return float(product.real)


def _normalized_common_basis_mode(mode: SolvedMode, retained_power: float) -> SolvedMode:
    normalization = math.sqrt(retained_power)
    return replace(mode, e=mode.e / normalization, h=mode.h / normalization)


def _track_principal(reference: SolvedMode, current: Sequence[SolvedMode]) -> dict[str, Any]:
    if not current:
        raise ConvergenceError("tracked_overlap: no current quasi-TE mode")

    def bounds(mode: SolvedMode) -> tuple[float, float, float, float]:
        return (
            float(np.min(mode.basis.mesh.p[0])),
            float(np.min(mode.basis.mesh.p[1])),
            float(np.max(mode.basis.mesh.p[0])),
            float(np.max(mode.basis.mesh.p[1])),
        )

    def contains(outer, inner) -> bool:
        return bool(
            outer[0] <= inner[0]
            and outer[1] <= inner[1]
            and outer[2] >= inner[2]
            and outer[3] >= inner[3]
        )

    reference_bounds = bounds(reference)
    current_bounds = bounds(current[0])
    if contains(current_bounds, reference_bounds):
        tracking_reference = reference
        tracking_current = tuple(_project_mode_to_basis(mode, reference) for mode in current)
    else:
        if not contains(reference_bounds, current_bounds):
            raise ConvergenceError("tracked_overlap: mesh domains do not contain one another")
        tracking_reference = _project_mode_to_basis(reference, current[0])
        tracking_current = tuple(current)
    reference_power = _common_basis_self_power(tracking_reference)
    current_powers = tuple(_common_basis_self_power(mode) for mode in tracking_current)
    if reference_power < COMMON_BASIS_RETAINED_POWER_THRESHOLD:
        raise ConvergenceError(
            "projection_retained_power: "
            f"{reference_power:.17g} >= {COMMON_BASIS_RETAINED_POWER_THRESHOLD:.17g} required"
        )
    normalized_reference = _normalized_common_basis_mode(
        tracking_reference, reference_power
    )
    normalized_current = tuple(
        _normalized_common_basis_mode(mode, power)
        for mode, power in zip(tracking_current, current_powers, strict=True)
    )
    assignments = tuple(
        track_modes(
            (normalized_reference,),
            normalized_current,
            minimum_overlap=TRACKED_OVERLAP_THRESHOLD,
        )
    )
    assignment = next((item for item in assignments if item.previous_index == 0), None)
    if assignment is None:
        raise ConvergenceError("tracked_overlap: no principal-mode assignment")
    if assignment.overlap < -1e-12 or assignment.overlap > 1.0 + 1e-12:
        raise ConvergenceError(
            f"tracked_overlap: {assignment.overlap:.17g} is outside [0, 1]"
        )
    assignment = replace(assignment, overlap=float(np.clip(assignment.overlap, 0.0, 1.0)))
    if (
        not np.isfinite(assignment.overlap)
        or assignment.overlap < TRACKED_OVERLAP_THRESHOLD
        or not assignment.accepted
    ):
        raise ConvergenceError(
            f"tracked_overlap: {assignment.overlap:.17g} >= {TRACKED_OVERLAP_THRESHOLD:.17g} required"
        )
    if not 0 <= assignment.current_index < len(current):
        raise ConvergenceError("tracked_overlap: assignment index is out of range")
    assigned_power = current_powers[assignment.current_index]
    if assigned_power < COMMON_BASIS_RETAINED_POWER_THRESHOLD:
        raise ConvergenceError(
            "projection_retained_power: "
            f"{assigned_power:.17g} >= {COMMON_BASIS_RETAINED_POWER_THRESHOLD:.17g} required"
        )
    normalized_reference_power = _common_basis_self_power(normalized_reference)
    normalized_assigned_power = _common_basis_self_power(
        normalized_current[assignment.current_index]
    )
    quality = {
        "reference_retained_power": reference_power,
        "assigned_retained_power": assigned_power,
        "normalized_reference_power": normalized_reference_power,
        "normalized_assigned_power": normalized_assigned_power,
        "minimum_retained_power": COMMON_BASIS_RETAINED_POWER_THRESHOLD,
        "passed": True,
    }
    return {
        "mode": current[assignment.current_index],
        "assignment": assignment,
        "projection_quality": quality,
    }


def _case_diagnostics(case: Mapping[str, Any]) -> list[dict[str, Any]]:
    diagnostics = []
    principal_index = case["principal_quasi_te_mode"].mode_index
    for mode in case["bound_modes"]:
        poynting = longitudinal_poynting(
            mode, np.asarray([[0.0, 0.1, -0.1], [0.0, 0.0, 0.0]], dtype=float)
        )
        diagnostics.append(
            {
                "mode_index": mode.mode_index,
                "role": "principal_quasi_te" if mode.mode_index == principal_index else "retained_bound_mode",
                "beta_per_um": mode.beta_per_um,
                "n_eff": mode.n_eff,
                "power_w": mode.power_w,
                "integrated_longitudinal_power_w": integrated_longitudinal_poynting(mode),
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
    electric_xy = electric_t_basis.interpolator(electric_t)(points) * FEMWELL_FIELD_TO_SI
    magnetic_xy = magnetic_t_basis.interpolator(magnetic_t)(points) * FEMWELL_FIELD_TO_SI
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


def _corner_field_metrics(case: Mapping[str, Any], mode: SolvedMode) -> dict[str, Any]:
    core = case["cores"]["core"]
    centroid = np.asarray([core.centroid.x, core.centroid.y])
    boundary = np.asarray(core.exterior.coords[:-1], dtype=float)
    probes = centroid + 0.97 * (boundary - centroid)
    points = probes.T
    (electric_t, electric_t_basis), (electric_z, electric_z_basis) = mode.basis.split(mode.e)
    electric_xy = electric_t_basis.interpolator(electric_t)(points) * FEMWELL_FIELD_TO_SI
    electric_longitudinal = (
        electric_z_basis.interpolator(electric_z)(points) * FEMWELL_FIELD_TO_SI
    )
    magnitudes = np.sqrt(
        np.abs(electric_xy[0]) ** 2
        + np.abs(electric_xy[1]) ** 2
        + np.abs(electric_longitudinal) ** 2
    )
    poynting = longitudinal_poynting(mode, points)
    top_index = int(np.argmax(probes[:, 1]))
    return {
        "corner_abs_e_max_v_per_m": float(np.max(magnitudes)),
        "signed_corner_ex_v_per_m": float(np.real(electric_xy[0][top_index])),
        "complex_corner_ex_v_per_m": complex(electric_xy[0][top_index]),
        "signed_corner_poynting_w_per_um2": float(poynting[top_index]),
        "probe_count": int(points.shape[1]),
    }


def _convergence_point(
    case: Mapping[str, Any],
    principal: SolvedMode,
    token: str,
    projection_quality: Mapping[str, Any] | None = None,
):
    point = {
        "solve_token": token,
        "mesh_scale": case["mesh_scale"],
        "domain_scale": case["domain_scale"],
        "order": case["order"],
        "triangle_count": case["mesh_build"].triangle_count,
        "n_eff": principal.n_eff,
        "power_error": principal.power_error,
        "algebraic_residual": principal.algebraic_residual,
    }
    if projection_quality is not None:
        point["projection_quality"] = dict(projection_quality)
    return point


def _order_sensitivity(
    order_one_case: Mapping[str, Any],
    order_one_mode: SolvedMode,
    order_two_case: Mapping[str, Any],
    order_two_mode: SolvedMode,
) -> tuple[list[dict[str, Any]], GateDecision]:
    if order_one_case["order"] != 1 or order_two_case["order"] != 2:
        raise ValueError("order sensitivity requires order-1 and order-2 cases")
    if (
        order_one_case["mesh_scale"] != order_two_case["mesh_scale"]
        or order_one_case["domain_scale"] != order_two_case["domain_scale"]
    ):
        raise ValueError("order sensitivity requires matching mesh and domain scales")
    points = [
        _convergence_point(order_one_case, order_one_mode, "order-1-medium-nominal"),
        _convergence_point(order_two_case, order_two_mode, "order-2-medium-nominal"),
    ]
    drift = float(abs(order_two_mode.n_eff - order_one_mode.n_eff))
    return points, GateDecision(
        "order_spot_neff_drift",
        drift,
        "<",
        MESH_NEFF_DRIFT_THRESHOLD,
        bool(drift < MESH_NEFF_DRIFT_THRESHOLD),
    )


def validate_1d_result_semantics(record: Mapping[str, Any]) -> None:
    source = record.get("source")
    if not isinstance(source, Mapping):
        raise ValueError("Experiment 1D result requires a source mapping")
    if "propagation_loss" in source:
        raise ValueError(
            "radiation_or_unrepresented_probability is unrepresented source probability, not propagation loss"
        )
    sweeps = record.get("sweeps")
    corner = sweeps.get("corner_radius_um") if isinstance(sweeps, Mapping) else None
    if isinstance(corner, Mapping) and corner.get("pointwise_convergence_status") == "converged":
        raise ValueError("mesh-dependent corner maxima cannot establish pointwise convergence")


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
        staging / "1d_geometry.png",
        "Experiment 1D geometry — triangular SiN core in uniform silica cladding",
    )
    grid = {"x": sampled["x"], "y": sampled["y"]}
    fields = sampled["fields"]
    plot_mode_components(
        grid,
        {name.removeprefix("principal_"): fields[name] for name in ("principal_Ex", "principal_Ey", "principal_Ez")},
        accepted["cores"],
        staging / "1d_mode_components.png",
        "Experiment 1D mode components (V/m) — signed complex phase-fixed corner fields",
    )
    plot_mode_components(
        grid,
        {"|E|^2 [(V/m)^2]": fields["electric_intensity"], "S_z [W/um^2]": fields["poynting_z"]},
        accepted["cores"],
        staging / "1d_intensity_poynting.png",
        "Experiment 1D intensity and signed longitudinal Poynting flux — principal mode",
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
        staging / "1d_photon_projection.png",
        "Experiment 1D photon projection — all retained bound-mode amplitudes",
    )
    maximum_points = max(len(sweep["points"]) for sweep in sweeps.values())
    # The common plot contract requires one finite abscissa shared by every
    # series.  The reduced test profile deliberately has two-point device
    # sweeps but all three required corner cases, so its figure shows the full
    # corner series rather than inventing or padding a nonexistent device point.
    sweep_series = {
        name: [point["guided_probability"] for point in sweep["points"]]
        for name, sweep in sweeps.items()
        if len(sweep["points"]) == maximum_points
    }
    plot_sweep(
        np.arange(maximum_points),
        sweep_series,
        "ordered sweep point (values recorded in JSON)",
        "guided probability",
        staging / "1d_corner_parameter_sweeps.png",
        "Experiment 1D corner and parameter sweeps — rebuilt geometry versus reused source basis",
    )
    mesh_points = convergence[0]["points"]
    domain_points = convergence[1]["points"]
    order_points = convergence[2]["points"]
    mesh_values = np.asarray([point["n_eff"] for point in mesh_points], dtype=complex)
    domain_values = np.asarray([point["n_eff"] for point in domain_points], dtype=complex)
    metrics = {
        "mesh Δn_eff [1]": np.abs(mesh_values[-2:] - mesh_values[-1]),
        "domain Δn_eff [1]": np.abs(domain_values[-2:] - domain_values[-1]),
    }
    thresholds = {
        "mesh Δn_eff [1]": MESH_NEFF_DRIFT_THRESHOLD,
        "domain Δn_eff [1]": DOMAIN_NEFF_DRIFT_THRESHOLD,
    }
    caption = (
        "Experiment 1D convergence — final mesh and domain n_eff drift "
        "(dimensionless); strict threshold 1e-3; order spot check not run in test profile"
    )
    if len(order_points) >= 2:
        order_values = np.asarray(
            [point["n_eff"] for point in order_points], dtype=complex
        )
        order_label = "order Δn_eff [1]"
        metrics[order_label] = np.abs(order_values[-2:] - order_values[-1])
        thresholds[order_label] = MESH_NEFF_DRIFT_THRESHOLD
        caption = (
            "Experiment 1D convergence — final mesh, domain, and order n_eff drift "
            "(dimensionless); strict threshold 1e-3"
        )
    plot_convergence(
        ("comparison case", "family reference"),
        metrics,
        thresholds,
        staging / "1d_convergence.png",
        caption,
    )


def _execute_production_spectrum(
    relative_frequencies: Sequence[float],
    *,
    accepted_beta_per_um: complex,
    accepted_overlap_amplitude: complex,
    solve_off_carrier,
) -> list[dict[str, Any]]:
    """Reuse the accepted carrier and rebuild exactly the off-carrier samples."""
    samples: list[dict[str, Any]] = []
    for index, relative_offset in enumerate(relative_frequencies):
        offset = float(relative_offset)
        if offset == 0.0:
            samples.append(
                {
                    "solve_token": "accepted",
                    "basis_policy": "accepted_modal_basis_reused",
                    "beta_per_um": complex(accepted_beta_per_um),
                    "overlap_amplitude": complex(accepted_overlap_amplitude),
                    "tracking": None,
                }
            )
            continue
        token = f"spectral-{index}"
        rebuilt = dict(solve_off_carrier(index, offset, token))
        rebuilt.update(
            {
                "solve_token": token,
                "basis_policy": "mesh_and_modes_rebuilt",
            }
        )
        samples.append(rebuilt)
    return samples


def run(parameters_path: Path, output_dir: Path, *, profile: str = "production") -> dict:
    """Run Experiment 1D and publish only after every scientific gate passes."""
    if profile not in {"production", "test"}:
        raise ValueError("profile must be 'production' or 'test'")
    parameter_path = Path(parameters_path).resolve()
    output = Path(output_dir).resolve()
    if not output.is_dir():
        raise ValueError(f"output_dir does not exist: {output}")
    record = load_parameter_record(parameter_path)
    if record["experiment_id"] != "1D":
        raise ValueError("Experiment 1D driver requires an experiment_id of '1D'")
    base_values = _baseline_values(record)
    _validate_frozen_external_record(record)

    if profile == "test":
        candidate_mode_count = 4
        accepted_mesh_scale = 2.0
        accepted_domain_scale = 0.80
        mesh_scales = (1.50, 1.00)
        domain_scales = (0.80, 1.00)
        sweep_values = TEST_SWEEPS
    else:
        candidate_mode_count = None
        accepted_mesh_scale = 0.75
        accepted_domain_scale = 1.00
        mesh_scales = PRODUCTION_MESH_SCALES
        domain_scales = PRODUCTION_DOMAIN_SCALES
        sweep_values = PRODUCTION_SWEEPS

    solve_index = 0
    with tempfile.TemporaryDirectory(dir=output, prefix=".work-1d-") as work_name:
        work_root = Path(work_name)

        def solve_case(
            case_record: Mapping[str, Any],
            *,
            corner_radius_um: float,
            mesh_scale: float,
            domain_scale: float,
            order: int,
            token: str,
        ) -> dict[str, Any]:
            nonlocal solve_index
            solve_index += 1
            case_dir = work_root / f"{solve_index:03d}-{token}"
            case_dir.mkdir()
            return build_1d_case(
                case_record,
                corner_radius_um=corner_radius_um,
                mesh_scale=mesh_scale,
                domain_scale=domain_scale,
                order=order,
                candidate_mode_count=candidate_mode_count,
                work_dir=case_dir,
            )

        accepted = solve_case(
            record,
            corner_radius_um=base_values["corner_radius_um"],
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
                corner_radius_um=base_values["corner_radius_um"],
                mesh_scale=scale,
                domain_scale=1.0 if profile == "production" else 0.80,
                order=1,
                token=f"mesh-{index}",
            )
            tracked = _track_principal(principal, case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            mesh_points.append(
                _convergence_point(
                    case,
                    tracked["mode"],
                    f"mesh-{index}",
                    tracked["projection_quality"],
                )
            )
            if profile == "production" and scale == 1.00:
                medium_nominal_case = case
                medium_nominal_mode = tracked["mode"]
            all_cases.append(case)

        domain_points = []
        for index, scale in enumerate(domain_scales):
            case = solve_case(
                record,
                corner_radius_um=base_values["corner_radius_um"],
                mesh_scale=0.75 if profile == "production" else 1.00,
                domain_scale=scale,
                order=1,
                token=f"domain-{index}",
            )
            tracked = _track_principal(principal, case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            domain_points.append(
                _convergence_point(
                    case,
                    tracked["mode"],
                    f"domain-{index}",
                    tracked["projection_quality"],
                )
            )
            all_cases.append(case)

        order_points = [_convergence_point(accepted, principal, "test-order-1-only")]
        order_decisions: tuple[GateDecision, ...] = ()
        if profile == "production":
            order_case = solve_case(
                record,
                corner_radius_um=base_values["corner_radius_um"],
                mesh_scale=1.00,
                domain_scale=1.00,
                order=2,
                token="order-2-medium",
            )
            if medium_nominal_case is None or medium_nominal_mode is None:
                raise RuntimeError("missing computed order-1 medium/nominal reference")
            tracked = _track_principal(medium_nominal_mode, order_case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            order_points, order_decision = _order_sensitivity(
                medium_nominal_case, medium_nominal_mode, order_case, tracked["mode"]
            )
            order_points[1]["projection_quality"] = tracked["projection_quality"]
            order_decisions = (order_decision,)
            all_cases.append(order_case)

        sweeps: dict[str, Any] = {}
        sweep_closures: list[float] = []
        device_specs = (
            ("base_width_um", "geometry", "base_width"),
            ("height_um", "geometry", "height"),
            ("orientation_deg", "geometry", "orientation_angle"),
        )
        for sweep_name, section, quantity_name in device_specs:
            points = []
            for index, value in enumerate(sweep_values[sweep_name]):
                changed = _changed_quantity(record, section, quantity_name, value)
                case = solve_case(
                    changed,
                    corner_radius_um=base_values["corner_radius_um"],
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
                        "complex_principal_amplitude": _mode_amplitude(case, projection, tracked["mode"]),
                        "tracking": asdict(tracked["assignment"]),
                        "projection_quality": tracked["projection_quality"],
                    }
                )
                all_cases.append(case)
            sweeps[sweep_name] = {
                "basis_policy": "mesh_and_modes_rebuilt",
                "values": list(sweep_values[sweep_name]),
                "points": points,
            }

        corner_points = []
        for index, radius in enumerate(sweep_values["corner_radius_um"]):
            token = f"corner_radius_um-{index}"
            case = solve_case(
                record,
                corner_radius_um=float(radius),
                mesh_scale=accepted_mesh_scale,
                domain_scale=accepted_domain_scale,
                order=1,
                token=token,
            )
            tracked = _track_principal(principal, case["quasi_te_modes"])
            tracked_overlaps.append(tracked["assignment"].overlap)
            projection = _projection(case, _source(case))
            sweep_closures.append(projection["ledger"]["numerical_closure_error"])
            corner_points.append(
                {
                    "value": radius,
                    "corner_radius_um": radius,
                    "solve_token": token,
                    "realized_area_um2": case["realized_area_um2"],
                    "valid_polygon": bool(case["cores"]["core"].is_valid),
                    "triangle_count": case["mesh_build"].triangle_count,
                    "material_cells": case["mesh_build"].material_cells,
                    "core_interface_resolution_um": case["core_interface_resolution_um"],
                    "n_eff": tracked["mode"].n_eff,
                    "guided_probability": projection["ledger"]["guided_probability"],
                    "tracking": asdict(tracked["assignment"]),
                    "projection_quality": tracked["projection_quality"],
                    **_corner_field_metrics(case, tracked["mode"]),
                }
            )
            all_cases.append(case)
        sweeps["corner_radius_um"] = {
            "basis_policy": "mesh_and_modes_rebuilt",
            "values": list(sweep_values["corner_radius_um"]),
            "points": corner_points,
            "cases": corner_points,
            "pointwise_convergence_status": "not_claimed",
            "limitation": "Corner maxima and signed samples are mesh-dependent; integrated/modal quantities are reported separately and no pointwise convergence claim is made.",
        }

        offset_points = []
        for value in sweep_values["source_offset_x_um"]:
            projection = _projection(accepted, _source(accepted, offset_x_um=float(value)))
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

        omega_0 = 2 * np.pi * c / (base_values["wavelength_um"] * 1e-6)
        if profile == "test":
            relative_frequencies = np.asarray([0.0])
            omega = np.asarray([omega_0])
            spectral_samples = _execute_production_spectrum(
                relative_frequencies,
                accepted_beta_per_um=principal.beta_per_um,
                accepted_overlap_amplitude=_mode_amplitude(
                    accepted, accepted_projection, principal
                ),
                solve_off_carrier=lambda *_: (_ for _ in ()).throw(
                    AssertionError("test carrier must reuse the accepted basis")
                ),
            )
        else:
            relative_frequencies = PRODUCTION_RELATIVE_FREQUENCIES.copy()
            omega = omega_0 * (1.0 + relative_frequencies)
            def solve_off_carrier(index: int, relative_offset: float, token: str):
                omega_value = omega[index]
                wavelength_um = 2 * np.pi * c / omega_value * 1e6
                changed = _changed_quantity(
                    record, "wavelength", "vacuum_wavelength", float(wavelength_um)
                )
                case = solve_case(
                    changed,
                    corner_radius_um=base_values["corner_radius_um"],
                    mesh_scale=accepted_mesh_scale,
                    domain_scale=accepted_domain_scale,
                    order=1,
                    token=token,
                )
                tracked = _track_principal(principal, case["quasi_te_modes"])
                tracked_overlaps.append(tracked["assignment"].overlap)
                projection = _projection(case, _source(case))
                sweep_closures.append(projection["ledger"]["numerical_closure_error"])
                all_cases.append(case)
                return {
                    "beta_per_um": tracked["mode"].beta_per_um,
                    "overlap_amplitude": _mode_amplitude(case, projection, tracked["mode"]),
                    "tracking": asdict(tracked["assignment"]),
                    "projection_quality": tracked["projection_quality"],
                }

            spectral_samples = _execute_production_spectrum(
                relative_frequencies,
                accepted_beta_per_um=principal.beta_per_um,
                accepted_overlap_amplitude=_mode_amplitude(
                    accepted, accepted_projection, principal
                ),
                solve_off_carrier=solve_off_carrier,
            )
        spectral_betas = np.asarray(
            [sample["beta_per_um"] for sample in spectral_samples], dtype=complex
        )
        spectral_overlaps = np.asarray(
            [sample["overlap_amplitude"] for sample in spectral_samples], dtype=complex
        )
        spectral_tracking = [
            sample["tracking"] for sample in spectral_samples if sample["tracking"] is not None
        ]

        spectral_envelope = np.exp(
            -((omega - omega_0) ** 2) / (4 * base_values["spectral_bandwidth_rad_s"] ** 2)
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
            "projection_quality": [sample.get("projection_quality") for sample in spectral_samples],
            "solve_tokens": [sample["solve_token"] for sample in spectral_samples],
            "basis_policies": [sample["basis_policy"] for sample in spectral_samples],
            "rebuilt_case_count": sum(
                sample["basis_policy"] == "mesh_and_modes_rebuilt"
                for sample in spectral_samples
            ),
            "spectral_amplitude_convention": "f_source proportional to exp[-(omega-omega0)^2/(4 sigma_omega^2)]; discrete sum |f_source|^2=1; f_m=c_m f_source",
        }
        if profile == "production":
            spectral_response.update(group_response(omega, spectral_betas, carrier_index=len(omega) // 2))
        else:
            spectral_response["group_response_status"] = (
                "one-carrier test profile; nine-frequency derivatives are a production calculation"
            )

        power_errors = [mode.power_error for case in all_cases for mode in case["bound_modes"]]
        residuals = [mode.algebraic_residual for case in all_cases for mode in case["bound_modes"]]
        closure_errors = [accepted_projection["ledger"]["numerical_closure_error"], *sweep_closures]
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
                "spot_check_policy": "order-2 medium/nominal" if profile == "production" else "order-1 only in test profile",
                "points": order_points,
            },
        ]

        mode_diagnostics = _case_diagnostics(accepted)
        sampled = _sample_fields(accepted, principal, 41 if profile == "test" else 81)
        source_grid = accepted_source.electric_xy(sampled["points"])
        source_magnetic_grid = accepted_source.magnetic_xy(sampled["points"])
        grid_shape = (len(sampled["y"]), len(sampled["x"]))
        field_arrays: dict[str, np.ndarray] = {
            "x_um": sampled["x"],
            "y_um": sampled["y"],
            **sampled["fields"],
            "source_Ex": source_grid[0].reshape(grid_shape),
            "source_Ey": source_grid[1].reshape(grid_shape),
            "source_Hx": source_magnetic_grid[0].reshape(grid_shape),
            "source_Hy": source_magnetic_grid[1].reshape(grid_shape),
            "complex_bound_mode_amplitudes": np.asarray(accepted_projection["amplitudes"], dtype=complex),
            "corner_radius_um": np.asarray([point["corner_radius_um"] for point in corner_points]),
            "corner_realized_area_um2": np.asarray([point["realized_area_um2"] for point in corner_points]),
            "corner_complex_ex_v_per_m": np.asarray([point["complex_corner_ex_v_per_m"] for point in corner_points], dtype=complex),
            "corner_abs_e_max_v_per_m": np.asarray([point["corner_abs_e_max_v_per_m"] for point in corner_points]),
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
            "experiment_id": "1D",
            "status": status,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "command": [
                "python", "run_1d.py", "--parameters", str(parameter_path), "--output-dir", str(output), "--profile", profile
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
                "geometry": {
                    "exact_sharp_vertices_um": base_values["vertices_um"],
                    "base_width_um": base_values["base_width_um"],
                    "height_um": base_values["height_um"],
                    "apex_angle_deg": base_values["apex_angle_deg"],
                    "sidewall_base_angle_deg": base_values["sidewall_angle_deg"],
                    "orientation_deg": base_values["orientation_deg"],
                    "nominal_corner_radius_um": base_values["corner_radius_um"],
                    "sharp_area_um2": 0.5 * base_values["base_width_um"] * base_values["height_um"],
                    "rectangle_1c_area_um2": 0.198,
                    "relative_area_difference_percent": 100.0 * (0.200 - 0.198) / 0.198,
                    "comparison_scope": "near-area shape comparison (about one percent), not equal geometry",
                    "fabrication_scope": "This comparison is not a claim of direct CORNERSTONE fabricability.",
                },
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
                    "artifact": "1d_mesh.msh",
                    "triangle_count": mesh_build.triangle_count,
                    "material_cells": mesh_build.material_cells,
                    "bounds_um": mesh_build.bounds_um,
                    "bulk_core_resolution_um": accepted["bulk_core_resolution_um"],
                    "core_interface_resolution_um": accepted["core_interface_resolution_um"],
                    "cladding_resolution_um": accepted["cladding_resolution_um"],
                    "observed_mesh_size_statistics": mesh_build.mesh_size_statistics,
                    "resolution_policy": "bulk material sizing is generated first; interface-adjacent elements are then locally refined to the independent corner/interface target",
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
                    "role": "principal_quasi_te" if mode.mode_index == principal.mode_index else "retained_bound_mode",
                    "classification": asdict(accepted["classifications"][mode.mode_index]),
                    "complex_amplitude": amplitude,
                    "probability": abs(amplitude) ** 2,
                }
                for mode, amplitude in zip(accepted["bound_modes"], accepted_projection["amplitudes"], strict=True)
            ],
            "sweeps": sweeps,
            "convergence": convergence,
            "acceptance": [asdict(decision) for decision in decisions],
            "limitations": [
                "The retained guided-mode basis does not represent every radiation or cladding channel.",
                "Unrepresented source probability is not propagation attenuation or material loss.",
                "The frozen baseline is nondispersive and lossless; material absorption is zero by construction.",
                "Corner-field maxima are mesh-dependent diagnostics, not a pointwise convergence result.",
                "The near-area comparison does not make the triangle equal to 1C or establish direct CORNERSTONE fabricability.",
                "Test-profile output is reduced real-solver evidence and can never carry accepted production status.",
            ],
            "artifacts": {name: name for name in REQUIRED_ARTIFACTS},
        }
        validate_1d_result_semantics(result_record)

        with staged_publication(output, REQUIRED_ARTIFACTS) as staging:
            _write_figures(
                staging,
                accepted=accepted,
                sampled=sampled,
                projection=accepted_projection,
                sweeps=sweeps,
                convergence=convergence,
            )
            write_complex_npz(field_arrays, staging / "1d_fields.npz")
            shutil.copyfile(mesh_build.mesh_path, staging / "1d_mesh.msh")
            write_results_json(result_record, staging / "1d_results.json")

    return json.loads((output / "1d_results.json").read_text(encoding="utf-8"))


def _default_parameters() -> Path:
    return Path(__file__).resolve().parent / "baseline_parameters.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=Path, default=_default_parameters())
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=experiment_asset_dir("ch01", "triangular"),
    )
    parser.add_argument("--profile", choices=("production", "test"), default="production")
    arguments = parser.parse_args(argv)
    run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
