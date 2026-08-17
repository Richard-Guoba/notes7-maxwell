"""Experiment 2A full-vector uniform two-waveguide driver."""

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
        "uniform_pair",
        "ch02_two_waveguides",
        "experiments",
        "07_photon_modes_waveguides_and_loss",
        "notes",
    )
    actual_ancestors = tuple(driver_path.parents[index].name for index in range(5))
    notes_root = driver_path.parents[3]
    expected_driver = (
        notes_root
        / "experiments"
        / "ch02_two_waveguides"
        / "uniform_pair"
        / "run_2a.py"
    )
    if actual_ancestors != expected_ancestors or driver_path != expected_driver:
        raise RuntimeError(
            "direct Experiment 2A entry point has an unexpected Notes 7 ancestry"
        )
    package_markers = (
        notes_root / "experiments" / "__init__.py",
        notes_root / "experiments" / "ch02_two_waveguides" / "__init__.py",
        notes_root
        / "experiments"
        / "ch02_two_waveguides"
        / "uniform_pair"
        / "__init__.py",
    )
    if not all(marker.is_file() for marker in package_markers):
        raise RuntimeError("validated Experiment 2A package marker is missing")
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
import matplotlib.pyplot as plt
import numpy as np
import scipy
from scipy.constants import c
from scipy.linalg import expm, sqrtm
import skfem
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
    plot_sweep,
)
from experiments.common.fem_geometry import (
    build_waveguide_mesh,
    uniform_pair_cores,
)
from experiments.common.fem_modes import (
    ModeSolve,
    SolvedMode,
    assemble_mode_operators,
    solve_modes,
)
from experiments.common.modal_analysis import (
    FEMWELL_FIELD_TO_SI,
    classify_mode,
    group_response,
    integrated_longitudinal_poynting,
    track_modes,
    vector_overlap,
)
from experiments.common.parameter_schema import load_parameter_record, quantity_value
from experiments.common.paths import experiment_asset_dir
from experiments.common.photon_sources import normalize_forward_power, vector_gaussian


REQUIRED_ARTIFACTS = (
    "2a_geometry.png",
    "2a_global_supermodes.png",
    "2a_localized_basis.png",
    "2a_transfer.png",
    "2a_gap_wavelength_sweeps.png",
    "2a_convergence.png",
    "2a_results.json",
    "2a_fields.npz",
    "2a_mesh.msh",
)
PRODUCTION_RELATIVE_FREQUENCIES = np.asarray(
    [-5.00e-4, -3.75e-4, -2.50e-4, -1.25e-4, 0.0, 1.25e-4, 2.50e-4, 3.75e-4, 5.00e-4],
    dtype=float,
)
PRODUCTION_SWEEPS = {
    "edge_gap_um": (0.25, 0.30, 0.40, 0.60, 0.80),
    "width_mismatch_um": (-0.04, 0.0, 0.04),
    "wavelength_um": (1.50, 1.55, 1.60),
    "relative_phase_rad": (0.0, math.pi / 2.0, math.pi),
}
TEST_SWEEPS = {
    "edge_gap_um": (0.30, 0.40),
    "width_mismatch_um": (0.0, 0.04),
    "wavelength_um": (1.55, 1.60),
    "relative_phase_rad": (0.0, math.pi / 2.0),
}
PRODUCTION_MESH_SCALES = (1.50, 1.00, 0.75)
PRODUCTION_DOMAIN_SCALES = (0.80, 1.00, 1.25)
COMMON_BASIS_RETAINED_POWER_THRESHOLD = 0.80
LOCALIZED_GATE_THRESHOLD = 1e-3
PARITY_OVERLAP_THRESHOLD = 0.80

# Experiment 2A inherits these reviewed Experiment 1C physical conventions;
# they are deliberately not inferred from mutable runtime files.
INHERITED_1C = {
    "width_um": 0.66,
    "height_um": 0.30,
    "corner_radius_um": 0.0,
    "n_core": 2.0,
    "n_clad": 1.44,
    "waist_x_um": 0.45,
    "waist_y_um": 0.30,
    "jones": (1.0 + 0.0j, 0.0 + 0.0j),
    "phase_rad": 0.0,
    "isolated_domain_width_um": 4.0,
    "isolated_domain_height_um": 4.0,
}

# Immutable approved external record.  The runtime file cannot redefine the
# contract against which it is authenticated.
APPROVED_EXTERNAL_RECORD_JSON = r"""
{
  "experiment_id": "2A",
  "title": "uniform pair of straight waveguides",
  "status": "planned",
  "solver": {
    "name": "femwell",
    "version": {"femwell": "0.1.12", "scikit-fem": "12.0.2", "gmsh": "4.15.2"}
  },
  "geometry": {
    "guide_a_experiment": {"value": "1C", "unit": "experiment-id", "selection_status": "unselected"},
    "guide_b_experiment": {"value": "1C", "unit": "experiment-id", "selection_status": "unselected"},
    "edge_gap": {"value": 0.30, "unit": "um", "selection_status": "unselected"},
    "lateral_offset": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "vertical_offset": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "orientation_difference": {"value": 0.0, "unit": "deg", "selection_status": "unselected"},
    "width_mismatch": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "height_mismatch": {"value": 0.0, "unit": "um", "selection_status": "unselected"}
  },
  "materials": {
    "guide_a_material_model": {"value": "SiN/SiO2", "unit": "label", "selection_status": "unselected"},
    "guide_b_material_model": {"value": "SiN/SiO2", "unit": "label", "selection_status": "unselected"},
    "index_mismatch": {"value": 0.0, "unit": "1", "selection_status": "unselected"},
    "material_dispersion_model": {"value": "nondispersive", "unit": "label", "selection_status": "unselected"},
    "anisotropy_model": {"value": "isotropic", "unit": "label", "selection_status": "unselected"},
    "absorption_imag_epsilon": {"value": 0.0, "unit": "1", "selection_status": "unselected"}
  },
  "wavelength": {
    "vacuum_wavelength": {"value": 1.55, "unit": "um", "selection_status": "unselected"}
  },
  "source": {
    "excited_guide": {"value": "A", "unit": "label", "selection_status": "unselected"},
    "guide_a_amplitude": {"value": "1+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
    "guide_b_amplitude": {"value": "0+0j", "unit": "complex-amplitude", "selection_status": "unselected"},
    "relative_phase": {"value": 0.0, "unit": "rad", "selection_status": "unselected"},
    "polarization": {"value": "quasi-TE", "unit": "label", "selection_status": "unselected"},
    "spectral_bandwidth": {"value": 1.215259e12, "unit": "rad/s", "selection_status": "unselected"}
  },
  "numerical": {
    "mesh_order": {"value": 1, "unit": "count", "selection_status": "unselected"},
    "core_mesh_size": {"value": 0.06, "unit": "um", "selection_status": "unselected"},
    "gap_mesh_size": {"value": 0.03, "unit": "um", "selection_status": "unselected"},
    "cladding_mesh_size": {"value": 0.20, "unit": "um", "selection_status": "unselected"},
    "domain_width": {"value": 5.0, "unit": "um", "selection_status": "unselected"},
    "domain_height": {"value": 4.0, "unit": "um", "selection_status": "unselected"},
    "pml_thickness": {"value": 0.0, "unit": "um", "selection_status": "unselected"},
    "eigenvalue_search_center": {"value": 1.70, "unit": "1", "selection_status": "unselected"},
    "requested_mode_count": {"value": 8, "unit": "count", "selection_status": "unselected"},
    "eigensolver_tolerance": {"value": 1e-8, "unit": "1", "selection_status": "unselected"},
    "spectral_samples": {"value": 9, "unit": "count", "selection_status": "unselected"}
  },
  "requested_outputs": [
    "isolated_mode_data",
    "global_supermode_fields",
    "global_mode_classification",
    "global_propagation_constants",
    "beta_plus",
    "beta_minus",
    "delta_beta",
    "gram_matrix",
    "projected_beta_matrix",
    "onsite_beta_a",
    "onsite_beta_b",
    "kappa",
    "detuning",
    "generalized_rabi_frequency",
    "isolated_to_onsite_discrepancy",
    "basis_validity_residual",
    "localized_basis_transformation",
    "maximum_transfer",
    "length_50_50",
    "length_transfer",
    "localized_complex_amplitudes",
    "group_response",
    "dispersion_bandwidth",
    "desired_guide_power",
    "unwanted_guided_power",
    "leaky_radiative_power",
    "absorption",
    "numerical_residual",
    "convergence_records"
  ]
}
"""


def _q(record: Mapping[str, Any], section: str, name: str) -> Any:
    return quantity_value(record, section, name)


def _require_frozen_integer(record: Mapping[str, Any], name: str, expected: int) -> int:
    value = _q(record, "numerical", name)
    if type(value) is not int or value != expected:
        raise ValueError(f"Experiment 2A {name} must be exact integer {expected}")
    return value


def _require_exact_zero(value: Any, label: str) -> None:
    numeric = float(value)
    if not np.isfinite(numeric) or not math.isclose(numeric, 0.0, rel_tol=0.0, abs_tol=0.0):
        raise ValueError(f"Experiment 2A requires zero {label}")


def _validate_supported_2a_physics(record: Mapping[str, Any]) -> None:
    """Reject models that the lossless uniform-pair solver does not represent."""
    _require_frozen_integer(record, "mesh_order", 1)
    _require_frozen_integer(record, "requested_mode_count", 8)
    _require_frozen_integer(record, "spectral_samples", 9)
    if _q(record, "geometry", "guide_a_experiment") != "1C" or _q(
        record, "geometry", "guide_b_experiment"
    ) != "1C":
        raise ValueError("Experiment 2A requires two inherited Experiment 1C guides")
    gap = float(_q(record, "geometry", "edge_gap"))
    mismatch = float(_q(record, "geometry", "width_mismatch"))
    if not np.isfinite(gap) or gap <= 0:
        raise ValueError("Experiment 2A edge_gap must be finite and positive")
    if not np.isfinite(mismatch) or INHERITED_1C["width_um"] + mismatch <= 0:
        raise ValueError("Experiment 2A width_mismatch produces a nonpositive guide")
    for name in ("lateral_offset", "vertical_offset", "orientation_difference", "height_mismatch"):
        _require_exact_zero(_q(record, "geometry", name), name)
    if _q(record, "materials", "guide_a_material_model") != "SiN/SiO2" or _q(
        record, "materials", "guide_b_material_model"
    ) != "SiN/SiO2":
        raise ValueError("Experiment 2A requires the inherited SiN/SiO2 material labels")
    _require_exact_zero(_q(record, "materials", "index_mismatch"), "index_mismatch")
    _require_exact_zero(
        _q(record, "materials", "absorption_imag_epsilon"),
        "absorption_imag_epsilon",
    )
    if _q(record, "materials", "material_dispersion_model") != "nondispersive":
        raise ValueError("Experiment 2A supports the nondispersive model only")
    if _q(record, "materials", "anisotropy_model") != "isotropic":
        raise ValueError("Experiment 2A supports isotropic materials only")
    _require_exact_zero(_q(record, "numerical", "pml_thickness"), "PML thickness")
    if not math.isclose(
        float(_q(record, "numerical", "eigensolver_tolerance")),
        EIGENPAIR_RESIDUAL_THRESHOLD,
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError("Experiment 2A eigensolver_tolerance must be 1e-8")
    if _q(record, "source", "excited_guide") != "A" or _q(
        record, "source", "polarization"
    ) != "quasi-TE":
        raise ValueError("Experiment 2A supports the frozen guide-A quasi-TE source only")
    amplitudes = np.asarray(
        [
            complex(_q(record, "source", "guide_a_amplitude")),
            complex(_q(record, "source", "guide_b_amplitude")),
        ],
        dtype=complex,
    )
    if not np.all(np.isfinite(amplitudes)) or not math.isclose(
        float(np.sum(np.abs(amplitudes) ** 2)), 1.0, rel_tol=0.0, abs_tol=1e-12
    ):
        raise ValueError("Experiment 2A localized source amplitudes must have unit norm")


def _validate_frozen_external_record(record: Mapping[str, Any]) -> None:
    _validate_supported_2a_physics(record)
    status = record.get("status")
    if type(status) is not str or status not in {"planned", "implemented"}:
        raise ValueError(
            "Experiment 2A status must be exactly 'planned' or 'implemented'"
        )
    approved = json.loads(APPROVED_EXTERNAL_RECORD_JSON)
    comparable = dict(record)
    comparable["status"] = approved["status"]
    canonical_options = {
        "allow_nan": False,
        "separators": (",", ":"),
        "sort_keys": True,
    }
    if json.dumps(comparable, **canonical_options) != json.dumps(
        approved, **canonical_options
    ):
        raise ValueError(
            "Experiment 2A external parameters must exactly match the approved scientific baseline"
        )


def _baseline_values(record: Mapping[str, Any]) -> dict[str, Any]:
    _validate_supported_2a_physics(record)
    return {
        **INHERITED_1C,
        "edge_gap_um": float(_q(record, "geometry", "edge_gap")),
        "width_mismatch_um": float(_q(record, "geometry", "width_mismatch")),
        "height_mismatch_um": float(_q(record, "geometry", "height_mismatch")),
        "wavelength_um": float(_q(record, "wavelength", "vacuum_wavelength")),
        "initial_amplitudes": (
            complex(_q(record, "source", "guide_a_amplitude")),
            complex(_q(record, "source", "guide_b_amplitude")),
        ),
        "relative_phase_rad": float(_q(record, "source", "relative_phase")),
        "spectral_bandwidth_rad_s": float(_q(record, "source", "spectral_bandwidth")),
        "core_mesh_size_um": float(_q(record, "numerical", "core_mesh_size")),
        "gap_mesh_size_um": float(_q(record, "numerical", "gap_mesh_size")),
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
    return changed


def _select_bound_quasi_te(
    mode_solve: ModeSolve, *, n_clad: float, n_core: float
) -> tuple[SolvedMode, ...]:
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
    return tuple(
        sorted(selected, key=lambda mode: float(np.real(mode.n_eff)), reverse=True)
    )


def _phase_reference(mode: SolvedMode, core_name: str = "core_a") -> complex:
    core_elements = mode.basis.mesh.subdomains[core_name]
    core_basis = mode.basis.with_elements(core_elements)
    electric = core_basis.interpolate(mode.e)
    integrals = []
    for component in range(2):

        @Functional(dtype=complex)
        def component_integral(w):
            return w["electric"][0][component]

        integrals.append(component_integral.assemble(core_basis, electric=electric))
    return complex(integrals[int(np.argmax(np.abs(integrals)))])


def _validated_self_power(mode: SolvedMode, label: str) -> float:
    value = vector_overlap(mode, mode)
    scale = max(1.0, abs(value.real))
    if (
        not np.isfinite(value.real)
        or not np.isfinite(value.imag)
        or value.real <= 0.0
        or abs(value.imag) > 1e-8 * scale
    ):
        raise ConvergenceError(f"{label}: invalid vector self-product {value!r}")
    return float(value.real)


def _full_vector_mirror_overlap(mode: SolvedMode) -> complex:
    """Return a normalized six-component physical mirror correlation.

    Direct H(curl) coefficient projection across a reflection can acquire
    edge-orientation signs from the finite-element basis itself.  Parity is a
    physical-field statement, so evaluate E (polar) and H (axial) on the same
    symmetric coordinate grid and apply their tensor reflection signs there.
    """
    xmin, ymin, xmax, ymax = _mode_bounds(mode)
    x_extent = min(abs(xmin), abs(xmax))
    if x_extent <= 0 or not math.isclose(abs(xmin), abs(xmax), rel_tol=0.0, abs_tol=1e-8):
        raise ConvergenceError("Experiment 2A parity requires an x-mirror-symmetric domain")
    margin = 1e-8
    x_axis = np.linspace(-x_extent + margin, x_extent - margin, 41)
    y_axis = np.linspace(ymin + margin, ymax - margin, 33)
    xx, yy = np.meshgrid(x_axis, y_axis)
    points = np.vstack((xx.ravel(), yy.ravel()))
    reflected = points.copy()
    reflected[0] *= -1.0

    def sampled(coefficients: np.ndarray, coordinates: np.ndarray) -> np.ndarray:
        (transverse, transverse_basis), (longitudinal, longitudinal_basis) = mode.basis.split(
            coefficients
        )
        return np.vstack(
            (
                transverse_basis.interpolator(transverse)(coordinates),
                longitudinal_basis.interpolator(longitudinal)(coordinates),
            )
        )

    electric = sampled(mode.e, points)
    electric_reflected = sampled(mode.e, reflected) * np.asarray(
        (-1.0, 1.0, 1.0)
    ).reshape(3, 1)
    magnetic = sampled(mode.h, points)
    magnetic_reflected = sampled(mode.h, reflected) * np.asarray(
        (1.0, -1.0, -1.0)
    ).reshape(3, 1)

    def correlation(left: np.ndarray, right: np.ndarray) -> complex:
        denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
        if denominator == 0.0 or not np.isfinite(denominator):
            raise ConvergenceError("Experiment 2A parity field norm is invalid")
        return complex(np.vdot(left, right) / denominator)

    return 0.5 * (
        correlation(electric, electric_reflected)
        + correlation(magnetic, magnetic_reflected)
    )


def select_supermode_pair(mode_solve: ModeSolve) -> tuple[SolvedMode, SolvedMode]:
    """Select quasi-TE even/odd modes by full-vector mirror overlap, not beta order."""
    candidates = _select_bound_quasi_te(
        mode_solve,
        n_clad=float(INHERITED_1C["n_clad"]),
        n_core=float(INHERITED_1C["n_core"]),
    )
    parity_groups: dict[str, list[tuple[SolvedMode, complex]]] = {"even": [], "odd": []}
    for mode in candidates:
        overlap = _full_vector_mirror_overlap(mode)
        if not np.isfinite(overlap.real) or not np.isfinite(overlap.imag):
            raise ConvergenceError("Experiment 2A supermode parity overlap is nonfinite")
        if abs(overlap.imag) > 0.20 or abs(overlap.real) < PARITY_OVERLAP_THRESHOLD:
            continue
        parity_groups["even" if overlap.real > 0 else "odd"].append((mode, overlap))
    if not parity_groups["even"] or not parity_groups["odd"]:
        raise ConvergenceError(
            "Experiment 2A could not identify an unambiguous quasi-TE even/odd supermode pair"
        )
    even = max(parity_groups["even"], key=lambda item: float(np.real(item[0].n_eff)))[0]
    odd = max(parity_groups["odd"], key=lambda item: float(np.real(item[0].n_eff)))[0]
    if even.mode_index == odd.mode_index:
        raise ConvergenceError("Experiment 2A even/odd supermodes are not distinct")
    return even, odd


def build_2a_case(
    parameters: Mapping[str, Any],
    *,
    mesh_scale: float = 1.0,
    domain_scale: float = 1.0,
    order: int = 1,
    work_dir: Path,
    candidate_mode_count: int | None = None,
) -> dict:
    """Build, solve, and classify one real two-core FEM case."""
    values = _baseline_values(parameters)
    mesh_multiplier = float(mesh_scale)
    domain_multiplier = float(domain_scale)
    if not np.isfinite(mesh_multiplier) or mesh_multiplier <= 0:
        raise ValueError("mesh_scale must be finite and positive")
    if not np.isfinite(domain_multiplier) or domain_multiplier <= 0:
        raise ValueError("domain_scale must be finite and positive")
    if type(order) is not int or order not in {1, 2}:
        raise ValueError("order must be an exact integer equal to 1 or 2")
    if candidate_mode_count is None:
        solver_count = values["num_modes"]
    elif type(candidate_mode_count) is not int or candidate_mode_count <= 0:
        raise ValueError("candidate_mode_count must be a positive exact integer")
    else:
        solver_count = candidate_mode_count
    directory = Path(work_dir).resolve()
    if not directory.is_dir():
        raise ValueError(f"work_dir does not exist: {directory}")

    core_a, core_b = uniform_pair_cores(
        values["width_um"],
        values["height_um"],
        values["edge_gap_um"],
        values["width_mismatch_um"],
        values["height_mismatch_um"],
    )
    cores = {"core_a": core_a, "core_b": core_b}
    half_width = values["domain_width_um"] * domain_multiplier / 2.0
    half_height = values["domain_height_um"] * domain_multiplier / 2.0
    domain = box(-half_width, -half_height, half_width, half_height)
    bulk_resolution = values["core_mesh_size_um"] * mesh_multiplier
    interface_resolution = values["gap_mesh_size_um"] * mesh_multiplier
    cladding_resolution = values["cladding_mesh_size_um"] * mesh_multiplier
    mesh_build = build_waveguide_mesh(
        cores=cores,
        domain=domain,
        indices={
            "core_a": values["n_core"],
            "core_b": values["n_core"],
            "cladding": values["n_clad"],
        },
        resolutions_um={"core_a": bulk_resolution, "core_b": bulk_resolution},
        interface_resolutions_um={
            "core_a": interface_resolution,
            "core_b": interface_resolution,
        },
        default_resolution_um=cladding_resolution,
        output_path=directory / "2a_mesh.msh",
        order=order,
        gmsh_file_format="gmsh22",
    )
    mode_solve = solve_modes(
        mesh_build,
        wavelength_um=values["wavelength_um"],
        num_modes=solver_count,
        n_guess=values["n_guess"],
        order=order,
        reference_core="core_a",
    )
    candidates = _select_bound_quasi_te(
        mode_solve, n_clad=values["n_clad"], n_core=values["n_core"]
    )
    if len(candidates) < 2:
        raise ConvergenceError("Experiment 2A found fewer than two bound quasi-TE modes")
    symmetric = math.isclose(
        values["width_mismatch_um"], 0.0, rel_tol=0.0, abs_tol=0.0
    )
    selected_pair = select_supermode_pair(mode_solve) if symmetric else candidates[:2]
    classifications = {
        mode.mode_index: classify_mode(
            mode, n_clad=values["n_clad"], n_core=values["n_core"], symmetry_axis=None
        )
        for mode in candidates
    }
    return {
        "cores": cores,
        "domain": domain,
        "mesh_build": mesh_build,
        "mode_solve": mode_solve,
        "quasi_te_modes": candidates,
        "selected_pair": selected_pair,
        "classifications": classifications,
        "values": values,
        "symmetric": symmetric,
        "measured_edge_gap_um": float(core_a.distance(core_b)),
        "mesh_scale": mesh_multiplier,
        "domain_scale": domain_multiplier,
        "order": order,
        "bulk_core_resolution_um": bulk_resolution,
        "gap_interface_resolution_um": interface_resolution,
        "cladding_resolution_um": cladding_resolution,
    }


def _build_isolated_case(
    parameters: Mapping[str, Any],
    *,
    guide_name: str,
    mesh_scale: float,
    domain_scale: float,
    order: int,
    work_dir: Path,
) -> dict:
    values = _baseline_values(parameters)
    if guide_name not in {"A", "B"}:
        raise ValueError("guide_name must be 'A' or 'B'")
    pair_cores = uniform_pair_cores(
        values["width_um"],
        values["height_um"],
        values["edge_gap_um"],
        values["width_mismatch_um"],
        values["height_mismatch_um"],
    )
    core = pair_cores[0 if guide_name == "A" else 1]
    width_um = values["width_um"] + (
        0.0 if guide_name == "A" else values["width_mismatch_um"]
    )
    height_um = values["height_um"] + (
        0.0 if guide_name == "A" else values["height_mismatch_um"]
    )
    domain = box(
        -values["domain_width_um"] * domain_scale / 2.0,
        -values["domain_height_um"] * domain_scale / 2.0,
        values["domain_width_um"] * domain_scale / 2.0,
        values["domain_height_um"] * domain_scale / 2.0,
    )
    mesh_build = build_waveguide_mesh(
        cores={"core": core},
        domain=domain,
        indices={"core": values["n_core"], "cladding": values["n_clad"]},
        resolutions_um={"core": values["core_mesh_size_um"] * mesh_scale},
        interface_resolutions_um={"core": values["gap_mesh_size_um"] * mesh_scale},
        default_resolution_um=values["cladding_mesh_size_um"] * mesh_scale,
        output_path=work_dir / "isolated_mesh.msh",
        order=order,
        gmsh_file_format="gmsh22",
    )
    mode_solve = solve_modes(
        mesh_build,
        wavelength_um=values["wavelength_um"],
        num_modes=6,
        n_guess=values["n_guess"],
        order=order,
        reference_core="core",
    )
    modes = _select_bound_quasi_te(
        mode_solve, n_clad=values["n_clad"], n_core=values["n_core"]
    )
    if not modes:
        raise ConvergenceError("Experiment 2A isolated guide found no bound quasi-TE mode")
    xmin, ymin, xmax, ymax = mesh_build.bounds_um
    source = normalize_forward_power(
        vector_gaussian(
            sigma_x_um=INHERITED_1C["waist_x_um"],
            sigma_y_um=INHERITED_1C["waist_y_um"],
            offset_um=(float(core.centroid.x), float(core.centroid.y)),
            jones=INHERITED_1C["jones"],
            phase_rad=INHERITED_1C["phase_rad"],
            background_index=values["n_clad"],
            integration_bounds_um=(xmin, xmax, ymin, ymax),
        )
    )
    return {
        "core": core,
        "domain": domain,
        "mesh_build": mesh_build,
        "mode_solve": mode_solve,
        "mode": modes[0],
        "source": source,
        "values": values,
        "guide_name": guide_name,
        "width_um": width_um,
        "height_um": height_um,
        "center_um": (float(core.centroid.x), float(core.centroid.y)),
        "mesh_scale": float(mesh_scale),
        "domain_scale": float(domain_scale),
        "order": order,
    }


def _reproduce_isolated_guides_for_case(
    parameters: Mapping[str, Any],
    *,
    mesh_scale: float,
    domain_scale: float,
    order: int,
    work_dir: Path,
) -> tuple[dict, dict]:
    root = Path(work_dir).resolve()
    if not root.is_dir():
        raise ValueError(f"work_dir does not exist: {root}")
    guide_a_dir = root / "isolated-guide-a"
    guide_b_dir = root / "isolated-guide-b"
    guide_a_dir.mkdir()
    guide_b_dir.mkdir()
    return (
        _build_isolated_case(
            parameters,
            guide_name="A",
            mesh_scale=mesh_scale,
            domain_scale=domain_scale,
            order=order,
            work_dir=guide_a_dir,
        ),
        _build_isolated_case(
            parameters,
            guide_name="B",
            mesh_scale=mesh_scale,
            domain_scale=domain_scale,
            order=order,
            work_dir=guide_b_dir,
        ),
    )


def reproduce_isolated_guides(
    parameters: Mapping[str, Any], *, profile: str, work_dir: Path
) -> tuple[dict, dict]:
    """Independently mesh and solve the two inherited isolated 1C guides."""
    if profile not in {"production", "test"}:
        raise ValueError("profile must be 'production' or 'test'")
    _validate_supported_2a_physics(parameters)
    return _reproduce_isolated_guides_for_case(
        parameters,
        mesh_scale=2.0 if profile == "test" else 0.75,
        domain_scale=0.80 if profile == "test" else 1.00,
        order=1,
        work_dir=work_dir,
    )


def two_state_transfer(
    beta_local_per_um: np.ndarray,
    initial_amplitudes: Sequence[complex],
    z_um: np.ndarray,
) -> dict[str, Any]:
    """Evolve a normalized two-guide state and derive all coupling lengths."""
    beta = np.asarray(beta_local_per_um, dtype=complex)
    initial = np.asarray(tuple(initial_amplitudes), dtype=complex)
    z = np.asarray(z_um, dtype=float)
    if beta.shape != (2, 2) or not np.all(np.isfinite(beta)):
        raise ValueError("beta_local_per_um must be a finite 2x2 matrix")
    if not np.allclose(beta, beta.conj().T, rtol=0.0, atol=1e-9):
        raise ValueError("beta_local_per_um must be Hermitian")
    if initial.shape != (2,) or not np.all(np.isfinite(initial)):
        raise ValueError("initial_amplitudes must contain two finite values")
    if not math.isclose(float(np.sum(np.abs(initial) ** 2)), 1.0, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("initial_amplitudes must have unit norm")
    if z.ndim != 1 or not np.all(np.isfinite(z)) or np.any(z < 0):
        raise ValueError("z_um must be a finite nonnegative vector")
    diagonal_imag = float(np.max(np.abs(np.imag(np.diag(beta)))))
    if diagonal_imag > 1e-9:
        raise ValueError("onsite propagation constants must be real")
    coupling = complex(0.5 * (beta[0, 1] + np.conj(beta[1, 0])))
    if abs(coupling.imag) > 1e-8 * max(1.0, abs(coupling.real)):
        raise ValueError("localized coupling must have a deterministic real signed convention")
    beta_a = float(beta[0, 0].real)
    beta_b = float(beta[1, 1].real)
    kappa = float(coupling.real)
    delta = 0.5 * (beta_a - beta_b)
    omega = float(math.hypot(delta, kappa))
    maximum_transfer = 0.0 if omega == 0.0 else float(kappa**2 / omega**2)
    peak_length = None if omega == 0.0 else float(math.pi / (2.0 * omega))
    if omega == 0.0 or maximum_transfer < 0.5:
        length_50_50 = None
    else:
        length_50_50 = float(
            math.asin(math.sqrt(0.5 / maximum_transfer)) / omega
        )
    length_full = peak_length if math.isclose(maximum_transfer, 1.0, abs_tol=1e-9) else None
    evolution = np.column_stack(
        [expm(1j * beta * distance) @ initial for distance in z]
    )
    return {
        "beta_A_per_um": beta_a,
        "beta_B_per_um": beta_b,
        "kappa_per_um": kappa,
        "delta_per_um": float(delta),
        "Omega_per_um": omega,
        "maximum_transferable_power": maximum_transfer,
        "length_50_50_um": length_50_50,
        "length_peak_transfer_um": peak_length,
        "length_full_transfer_um": length_full,
        "z_um": z,
        "amplitudes": evolution,
        "power_A": np.abs(evolution[0]) ** 2,
        "power_B": np.abs(evolution[1]) ** 2,
    }


def localized_matrix_analysis(
    global_gram: np.ndarray,
    target_overlaps: np.ndarray,
    target_self_powers: np.ndarray,
    betas_per_um: np.ndarray,
    *,
    isolated_betas: np.ndarray,
    initial_amplitudes: Sequence[complex],
    fem_A: Any,
    fem_B: Any,
    scaled_global_vectors: np.ndarray,
    symmetric: bool = False,
    parity_signs: np.ndarray | None = None,
    operator_matrix_perturbation: np.ndarray | None = None,
    reduced_matrix_perturbation: np.ndarray | None = None,
) -> dict[str, Any]:
    """Build a Löwdin-localized basis and independently reduced FEM operator."""
    global_gram_value = np.asarray(global_gram, dtype=complex)
    overlap_value = np.asarray(target_overlaps, dtype=complex)
    target_powers = np.asarray(target_self_powers, dtype=float)
    betas = np.asarray(betas_per_um, dtype=complex)
    isolated = np.asarray(isolated_betas, dtype=complex)
    scaled_vectors = np.asarray(scaled_global_vectors, dtype=complex)
    if (
        global_gram_value.shape != (2, 2)
        or overlap_value.shape != (2, 2)
        or target_powers.shape != (2,)
        or betas.shape != (2,)
        or isolated.shape != (2,)
        or not all(
            np.all(np.isfinite(value))
            for value in (
                global_gram_value,
                overlap_value,
                target_powers,
                betas,
                isolated,
            )
        )
    ):
        raise ValueError("localized matrix inputs must have finite two-state shapes")
    if (
        scaled_vectors.ndim != 2
        or scaled_vectors.shape[1] != 2
        or not np.all(np.isfinite(scaled_vectors))
        or getattr(fem_A, "shape", None)
        != (scaled_vectors.shape[0], scaled_vectors.shape[0])
        or getattr(fem_B, "shape", None)
        != (scaled_vectors.shape[0], scaled_vectors.shape[0])
    ):
        raise ValueError("FEM operators and scaled vectors have incompatible shapes")
    if np.any(target_powers <= 0.0):
        raise ValueError("physical target self-powers must be positive")
    if not np.allclose(
        global_gram_value,
        global_gram_value.conj().T,
        rtol=0.0,
        atol=1e-10,
    ):
        raise ValueError("global Gram matrix must be Hermitian")
    global_eigenvalues = np.linalg.eigvalsh(global_gram_value)
    if np.min(global_eigenvalues) <= 0.0:
        raise ValueError("global Gram matrix must be positive definite")
    gram_deviation = float(
        np.linalg.norm(global_gram_value - np.eye(2), ord="fro")
    )
    if gram_deviation >= LOCALIZED_GATE_THRESHOLD:
        raise ValueError(
            f"Gram deviation {gram_deviation:.17g} must be < {LOCALIZED_GATE_THRESHOLD:.17g}"
        )

    normalized_overlaps = overlap_value / np.sqrt(target_powers)[None, :]
    measured_projected_targets = np.linalg.solve(
        global_gram_value, normalized_overlaps
    )
    measured_metric = (
        measured_projected_targets.conj().T
        @ global_gram_value
        @ measured_projected_targets
    )
    measured_metric = 0.5 * (measured_metric + measured_metric.conj().T)
    measured_eigenvalues = np.linalg.eigvalsh(measured_metric)
    if np.min(measured_eigenvalues) <= 1e-12:
        raise ConvergenceError(
            "physical isolated-guide projections are rank deficient in the global span"
        )
    projection_condition = float(
        np.max(measured_eigenvalues) / np.min(measured_eigenvalues)
    )
    if not np.isfinite(projection_condition) or projection_condition > 1e8:
        raise ConvergenceError(
            f"physical isolated-guide projection condition {projection_condition:.17g} is invalid"
        )

    localization_overlaps = normalized_overlaps.copy()
    parity_value: np.ndarray | None = None
    target_swap_phase: complex | None = None
    if symmetric:
        if parity_signs is None:
            raise ValueError("symmetric localization requires measured parity signs")
        parity_value = np.asarray(parity_signs, dtype=float)
        if (
            parity_value.shape != (2,)
            or not np.all(np.isfinite(parity_value))
            or set(np.sign(parity_value)) != {-1.0, 1.0}
        ):
            raise ValueError("symmetric localization requires one even and one odd mode")
        signed_guide_a = np.sign(parity_value) * normalized_overlaps[:, 0]
        swap_correlation = complex(
            np.vdot(signed_guide_a, normalized_overlaps[:, 1])
        )
        if abs(swap_correlation) <= 1e-12 or not np.isfinite(swap_correlation):
            raise ConvergenceError("symmetric target swap phase is indeterminate")
        target_swap_phase = swap_correlation / abs(swap_correlation)
        averaged_guide_a = 0.5 * (
            normalized_overlaps[:, 0]
            + np.conj(target_swap_phase)
            * np.sign(parity_value)
            * normalized_overlaps[:, 1]
        )
        localization_overlaps[:, 0] = averaged_guide_a
        localization_overlaps[:, 1] = (
            target_swap_phase * np.sign(parity_value) * averaged_guide_a
        )

    try:
        projected_targets = np.linalg.solve(
            global_gram_value, localization_overlaps
        )
    except np.linalg.LinAlgError as error:
        raise ValueError("global Gram matrix must be nonsingular") from error
    raw_metric = (
        projected_targets.conj().T @ global_gram_value @ projected_targets
    )
    raw_metric = 0.5 * (raw_metric + raw_metric.conj().T)
    raw_eigenvalues = np.linalg.eigvalsh(raw_metric)
    if np.min(raw_eigenvalues) <= 1e-12:
        raise ConvergenceError(
            "physical isolated-guide projections are rank deficient in the global span"
        )
    localization_condition = float(
        np.max(raw_eigenvalues) / np.min(raw_eigenvalues)
    )
    if not np.isfinite(localization_condition) or localization_condition > 1e8:
        raise ConvergenceError(
            f"localized projection condition {localization_condition:.17g} is invalid"
        )

    metric_eigenvalues, metric_eigenvectors = np.linalg.eigh(raw_metric)
    inverse_square_root = (
        metric_eigenvectors
        @ np.diag(1.0 / np.sqrt(metric_eigenvalues))
        @ metric_eigenvectors.conj().T
    )
    transform_value = projected_targets @ inverse_square_root
    localized_gram = transform_value.conj().T @ global_gram_value @ transform_value
    localized_gram_deviation = float(
        np.linalg.norm(localized_gram - np.eye(2), ord="fro")
    )
    if localized_gram_deviation >= 1e-10:
        raise ConvergenceError(
            "measured localized transformation failed metric orthonormalization"
        )

    target_reconstruction_overlaps = np.asarray(
        [
            transform_value[:, guide_index].conj().T
            @ normalized_overlaps[:, guide_index]
            for guide_index in range(2)
        ],
        dtype=complex,
    )
    target_residual_powers = np.maximum(
        0.0,
        1.0 - np.abs(target_reconstruction_overlaps) ** 2,
    )
    physical_target_basis_residual = float(np.max(target_residual_powers))
    target_span_captured_powers = np.asarray(
        [
            np.real(
                normalized_overlaps[:, guide_index].conj().T
                @ measured_projected_targets[:, guide_index]
            )
            for guide_index in range(2)
        ],
        dtype=float,
    )

    scaled_localized_vectors = scaled_vectors @ transform_value
    operator_left = fem_A @ scaled_localized_vectors
    operator_metric_vectors = fem_B @ scaled_localized_vectors
    fem_metric = scaled_localized_vectors.conj().T @ operator_metric_vectors
    fem_projected_operator = scaled_localized_vectors.conj().T @ operator_left
    try:
        k2_local = np.linalg.solve(fem_metric, fem_projected_operator)
    except np.linalg.LinAlgError as error:
        raise ConvergenceError("localized FEM metric is singular") from error
    if symmetric:
        guide_swap = np.asarray([[0.0, 1.0], [1.0, 0.0]], dtype=complex)
        k2_local = 0.5 * (k2_local + guide_swap @ k2_local @ guide_swap)
    if operator_matrix_perturbation is not None:
        perturbation = np.asarray(operator_matrix_perturbation, dtype=complex)
        if perturbation.shape != (2, 2) or not np.all(np.isfinite(perturbation)):
            raise ValueError("operator_matrix_perturbation must be a finite 2x2 matrix")
        if not np.allclose(
            perturbation, perturbation.conj().T, rtol=0.0, atol=1e-12
        ):
            raise ValueError("operator_matrix_perturbation must be Hermitian")
        k2_local = k2_local + perturbation
    operator_right = operator_metric_vectors @ k2_local
    operator_denominator = np.linalg.norm(operator_left) + np.linalg.norm(
        operator_right
    )
    two_state_basis_residual = (
        float("inf")
        if operator_denominator == 0.0
        else float(
            np.linalg.norm(operator_left - operator_right)
            / operator_denominator
        )
    )
    metric_operator = fem_metric @ k2_local
    lossless_metric_hermitian_residual = float(
        np.linalg.norm(metric_operator - metric_operator.conj().T, ord="fro")
        / max(np.linalg.norm(metric_operator, ord="fro"), np.finfo(float).eps)
    )
    if lossless_metric_hermitian_residual >= LOCALIZED_GATE_THRESHOLD:
        raise ConvergenceError(
            "localized FEM K2 fails lossless metric Hermiticity: "
            f"{lossless_metric_hermitian_residual:.17g}"
        )
    k2_eigenvalues = np.linalg.eigvals(k2_local)
    if (
        not np.all(np.isfinite(k2_eigenvalues))
        or np.max(np.abs(np.imag(k2_eigenvalues)))
        > 1e-7 * max(1.0, float(np.max(np.abs(np.real(k2_eigenvalues)))))
        or np.min(np.real(k2_eigenvalues)) <= 0.0
    ):
        raise ConvergenceError("localized FEM K2 lacks a positive lossless spectrum")
    beta_local_raw = np.asarray(sqrtm(k2_local), dtype=complex)
    square_root_residual = float(
        np.linalg.norm(beta_local_raw @ beta_local_raw - k2_local, ord="fro")
        / max(np.linalg.norm(k2_local, ord="fro"), np.finfo(float).eps)
    )
    if square_root_residual >= 1e-10:
        raise ConvergenceError(
            "localized FEM positive matrix square root is inaccurate: "
            f"{square_root_residual:.17g}"
        )
    hermitian_residual = float(
        np.linalg.norm(beta_local_raw - beta_local_raw.conj().T, ord="fro")
        / max(np.linalg.norm(beta_local_raw, ord="fro"), np.finfo(float).eps)
    )
    if hermitian_residual >= LOCALIZED_GATE_THRESHOLD:
        raise ConvergenceError(
            "localized positive beta matrix fails lossless Hermiticity: "
            f"{hermitian_residual:.17g}"
        )
    hermitian_projection = 0.5 * (
        beta_local_raw + beta_local_raw.conj().T
    )
    coupling = complex(
        0.5 * (
            hermitian_projection[0, 1]
            + np.conj(hermitian_projection[1, 0])
        )
    )
    if abs(coupling.imag) > 1e-8 * max(1.0, abs(coupling.real)):
        raise ConvergenceError(
            "measured physical guide phases do not define a real signed coupling"
        )
    beta_local = np.asarray(
        [
            [float(hermitian_projection[0, 0].real), float(coupling.real)],
            [float(coupling.real), float(hermitian_projection[1, 1].real)],
        ],
        dtype=complex,
    )
    preliminary = two_state_transfer(
        beta_local, initial_amplitudes, np.asarray([0.0])
    )
    length_scale = preliminary["length_peak_transfer_um"]
    if length_scale is None or not np.isfinite(length_scale):
        length_scale = 1.0
    z = np.linspace(0.0, 2.0 * float(length_scale), 201)
    transfer = two_state_transfer(beta_local, initial_amplitudes, z)
    initial = np.asarray(tuple(initial_amplitudes), dtype=complex)
    dual_localized_basis = np.linalg.solve(
        localized_gram,
        transform_value.conj().T @ global_gram_value,
    )
    global_coefficients = np.column_stack(
        [
            np.exp(1j * betas * distance) * (transform_value @ initial)
            for distance in z
        ]
    )
    global_evolution = dual_localized_basis @ global_coefficients
    reduced_matrix = beta_local.copy()
    if reduced_matrix_perturbation is not None:
        perturbation = np.asarray(reduced_matrix_perturbation, dtype=complex)
        if perturbation.shape != (2, 2) or not np.all(np.isfinite(perturbation)):
            raise ValueError("reduced_matrix_perturbation must be a finite 2x2 matrix")
        if not np.allclose(
            perturbation, perturbation.conj().T, rtol=0.0, atol=1e-12
        ):
            raise ValueError("reduced_matrix_perturbation must be Hermitian")
        reduced_matrix += perturbation
    reduced_evolution = np.column_stack(
        [expm(1j * reduced_matrix * distance) @ initial for distance in z]
    )
    evolution_discrepancy = float(
        np.max(np.linalg.norm(global_evolution - reduced_evolution, axis=0))
    )
    isolated_discrepancy = float(
        max(
            abs(transfer["beta_A_per_um"] - isolated[0]),
            abs(transfer["beta_B_per_um"] - isolated[1]),
        )
    )
    return {
        "global_gram": global_gram_value,
        "target_overlap_matrix": overlap_value,
        "normalized_target_overlap_matrix": normalized_overlaps,
        "symmetry_averaged_target_overlap_matrix": localization_overlaps,
        "symmetric_target_averaging": bool(symmetric),
        "parity_signs": parity_value,
        "target_swap_phase": target_swap_phase,
        "measured_target_projection_coefficients": measured_projected_targets,
        "measured_target_projection_metric": measured_metric,
        "raw_target_projection_coefficients": projected_targets,
        "raw_target_projection_metric": raw_metric,
        "target_projection_condition": projection_condition,
        "localization_projection_condition": localization_condition,
        "target_span_captured_powers": target_span_captured_powers,
        "target_reconstruction_overlaps": target_reconstruction_overlaps,
        "target_residual_powers": target_residual_powers,
        "localized_transform": transform_value,
        "scaled_localized_vectors": scaled_localized_vectors,
        "localized_gram": localized_gram,
        "gram_deviation": gram_deviation,
        "localized_gram_deviation": localized_gram_deviation,
        "B_local_raw_per_um": beta_local_raw,
        "B_local_per_um": beta_local,
        "fem_localized_metric": fem_metric,
        "fem_localized_projected_operator": fem_projected_operator,
        "K2_local_per_um2": k2_local,
        "K2_eigenvalues_per_um2": k2_eigenvalues,
        "two_state_basis_residual": two_state_basis_residual,
        "lossless_metric_hermitian_residual": lossless_metric_hermitian_residual,
        "positive_square_root_residual": square_root_residual,
        "projected_matrix_hermitian_residual": hermitian_residual,
        "physical_target_basis_residual": physical_target_basis_residual,
        "full_global_vs_reduced_discrepancy": evolution_discrepancy,
        "isolated_to_onsite_discrepancy": isolated_discrepancy,
        "dual_localized_basis": dual_localized_basis,
        "global_propagated_coefficients": global_coefficients,
        "global_to_local_amplitudes": global_evolution,
        "reduced_local_amplitudes": reduced_evolution,
        **transfer,
    }


def localized_gate_decisions(analysis: Mapping[str, Any]) -> tuple[GateDecision, ...]:
    return tuple(
        GateDecision(
            decision_name,
            float(analysis[value_name]),
            "<",
            LOCALIZED_GATE_THRESHOLD,
            bool(float(analysis[value_name]) < LOCALIZED_GATE_THRESHOLD),
        )
        for decision_name, value_name in (
            ("localized_gram_deviation", "gram_deviation"),
            ("two_state_basis_residual", "two_state_basis_residual"),
            (
                "full_global_vs_reduced_discrepancy",
                "full_global_vs_reduced_discrepancy",
            ),
        )
    )


def require_localized_gates(
    analysis: Mapping[str, Any],
) -> tuple[GateDecision, ...]:
    decisions = localized_gate_decisions(analysis)
    require_all_gates(decisions)
    return decisions


def _localized_analysis(
    pair: Sequence[SolvedMode],
    isolated_guides: Sequence[Mapping[str, Any]],
    initial_amplitudes: Sequence[complex],
    *,
    wavelength_um: float,
    order: int,
    symmetric: bool,
) -> dict[str, Any]:
    if len(pair) != 2 or len(isolated_guides) != 2:
        raise ValueError("localized analysis requires two global and two isolated modes")
    projected_targets = tuple(
        _project_mode_to_basis(guide["mode"], pair[0])
        for guide in isolated_guides
    )
    target_self_powers = np.asarray(
        [
            _validated_self_power(target, "physical_target_projection")
            for target in projected_targets
        ],
        dtype=float,
    )
    if np.min(target_self_powers) < COMMON_BASIS_RETAINED_POWER_THRESHOLD:
        raise ConvergenceError(
            "physical_target_projection: "
            f"{np.min(target_self_powers):.17g} >= "
            f"{COMMON_BASIS_RETAINED_POWER_THRESHOLD:.17g} required"
        )
    global_gram = np.asarray(
        [[vector_overlap(left, right) for right in pair] for left in pair],
        dtype=complex,
    )
    target_overlaps = np.asarray(
        [
            [vector_overlap(global_mode, target) for target in projected_targets]
            for global_mode in pair
        ],
        dtype=complex,
    )
    assembly = assemble_mode_operators(
        pair[0].epsilon_basis,
        pair[0].epsilon_r,
        wavelength_um,
        order=order,
    )
    scaled_global_vectors = []
    longitudinal_indices = assembly.basis.split_indices()[1]
    for mode in pair:
        scaled_vector = np.asarray(mode.e, dtype=complex).copy()
        scaled_vector[longitudinal_indices] *= 1j * np.sqrt(
            mode.beta_per_um**2 / assembly.k0_per_um**4
        )
        scaled_global_vectors.append(scaled_vector)
    analysis = localized_matrix_analysis(
        global_gram,
        target_overlaps,
        target_self_powers,
        np.asarray([mode.beta_per_um for mode in pair], dtype=complex),
        isolated_betas=np.asarray(
            [guide["mode"].beta_per_um for guide in isolated_guides],
            dtype=complex,
        ),
        initial_amplitudes=initial_amplitudes,
        fem_A=assembly.A,
        fem_B=assembly.B,
        scaled_global_vectors=np.column_stack(scaled_global_vectors),
        symmetric=symmetric,
        parity_signs=np.asarray([1.0, -1.0]) if symmetric else None,
    )
    analysis.update(
        {
            "target_projection_retained_powers": target_self_powers,
            "guide_A_width_um": float(isolated_guides[0]["width_um"]),
            "guide_B_width_um": float(isolated_guides[1]["width_um"]),
            "guide_A_beta_isolated_per_um": isolated_guides[0]["mode"].beta_per_um,
            "guide_B_beta_isolated_per_um": isolated_guides[1]["mode"].beta_per_um,
        }
    )
    return analysis


def _project_mode_to_basis(mode: SolvedMode, target: SolvedMode) -> SolvedMode:
    def project_field(coefficients: np.ndarray) -> np.ndarray:
        (transverse, transverse_basis), (longitudinal, longitudinal_basis) = mode.basis.split(
            coefficients
        )
        transverse_interpolator = transverse_basis.interpolator(transverse)
        longitudinal_interpolator = longitudinal_basis.interpolator(longitudinal)

        def values_at(coordinates):
            trailing_shape = coordinates.shape[1:]
            flattened = coordinates.reshape(2, -1)
            return (
                transverse_interpolator(flattened).reshape((2,) + trailing_shape),
                longitudinal_interpolator(flattened).reshape(trailing_shape),
            )

        return target.basis.project(values_at, dtype=complex)

    return replace(
        mode,
        basis=target.basis,
        e=project_field(mode.e),
        h=project_field(mode.h),
    )


def _mode_bounds(mode: SolvedMode) -> tuple[float, float, float, float]:
    return (
        float(np.min(mode.basis.mesh.p[0])),
        float(np.min(mode.basis.mesh.p[1])),
        float(np.max(mode.basis.mesh.p[0])),
        float(np.max(mode.basis.mesh.p[1])),
    )


def _contains(outer, inner) -> bool:
    return bool(
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[2] >= inner[2]
        and outer[3] >= inner[3]
    )


def _track_supermode_pair(
    reference_pair: Sequence[SolvedMode],
    current_modes: Sequence[SolvedMode],
    *,
    require_parity: bool,
) -> dict[str, Any]:
    if len(reference_pair) != 2 or len(current_modes) < 2:
        raise ConvergenceError("tracked_overlap: two reference and current modes are required")
    reference_bounds = _mode_bounds(reference_pair[0])
    current_bounds = _mode_bounds(current_modes[0])
    if _contains(current_bounds, reference_bounds):
        common_reference = tuple(reference_pair)
        common_current = tuple(
            _project_mode_to_basis(mode, reference_pair[0]) for mode in current_modes
        )
    elif _contains(reference_bounds, current_bounds):
        common_reference = tuple(
            _project_mode_to_basis(mode, current_modes[0]) for mode in reference_pair
        )
        common_current = tuple(current_modes)
    else:
        raise ConvergenceError("tracked_overlap: mesh domains do not contain one another")
    reference_powers = tuple(
        _validated_self_power(mode, "projection_retained_power") for mode in common_reference
    )
    current_powers = tuple(
        _validated_self_power(mode, "projection_retained_power") for mode in common_current
    )
    minimum_retained = min((*reference_powers, *current_powers))
    if minimum_retained < COMMON_BASIS_RETAINED_POWER_THRESHOLD:
        raise ConvergenceError(
            "projection_retained_power: "
            f"{minimum_retained:.17g} >= {COMMON_BASIS_RETAINED_POWER_THRESHOLD:.17g} required"
        )
    normalized_reference = tuple(
        replace(mode, e=mode.e / math.sqrt(power), h=mode.h / math.sqrt(power))
        for mode, power in zip(common_reference, reference_powers, strict=True)
    )
    normalized_current = tuple(
        replace(mode, e=mode.e / math.sqrt(power), h=mode.h / math.sqrt(power))
        for mode, power in zip(common_current, current_powers, strict=True)
    )
    raw_assignments = tuple(
        track_modes(
            normalized_reference,
            normalized_current,
            minimum_overlap=TRACKED_OVERLAP_THRESHOLD,
        )
    )
    assignments = []
    ordered_modes = []
    for previous_index in range(2):
        assignment = next(
            (item for item in raw_assignments if item.previous_index == previous_index), None
        )
        if assignment is None:
            raise ConvergenceError("tracked_overlap: incomplete two-branch assignment")
        if assignment.overlap < -1e-12 or assignment.overlap > 1.0 + 1e-12:
            raise ConvergenceError("tracked_overlap: normalized overlap lies outside [0, 1]")
        assignment = replace(
            assignment, overlap=float(np.clip(assignment.overlap, 0.0, 1.0))
        )
        if (
            not assignment.accepted
            or not np.isfinite(assignment.overlap)
            or assignment.overlap < TRACKED_OVERLAP_THRESHOLD
        ):
            raise ConvergenceError(
                f"tracked_overlap: {assignment.overlap:.17g} >= {TRACKED_OVERLAP_THRESHOLD:.17g} required"
            )
        assignments.append(assignment)
        ordered_modes.append(current_modes[assignment.current_index])
    if require_parity:
        even_overlap = _full_vector_mirror_overlap(ordered_modes[0])
        odd_overlap = _full_vector_mirror_overlap(ordered_modes[1])
        if even_overlap.real < PARITY_OVERLAP_THRESHOLD or odd_overlap.real > -PARITY_OVERLAP_THRESHOLD:
            raise ConvergenceError("Experiment 2A tracked symmetric pair has ambiguous even/odd parity")
    return {
        "modes": tuple(ordered_modes),
        "assignments": tuple(assignments),
        "projection_quality": {
            "reference_retained_power": reference_powers,
            "assigned_retained_power": tuple(
                current_powers[assignment.current_index] for assignment in assignments
            ),
            "minimum_observed_retained_power": minimum_retained,
            "minimum_retained_power": COMMON_BASIS_RETAINED_POWER_THRESHOLD,
            "passed": True,
        },
    }


def _channel_ledger(initial_amplitudes: Sequence[complex]) -> dict[str, float]:
    values = np.asarray(tuple(initial_amplitudes), dtype=complex)
    if values.shape != (2,) or not np.all(np.isfinite(values)):
        raise ValueError("localized initial amplitudes must contain two finite values")
    desired = float(abs(values[0]) ** 2)
    unwanted = float(abs(values[1]) ** 2)
    leaky = max(0.0, 1.0 - desired - unwanted)
    absorption = 0.0
    closure = desired + unwanted + leaky + absorption
    residual = abs(closure - 1.0)
    if residual >= LOCALIZED_GATE_THRESHOLD:
        raise ConvergenceError(
            f"probability_closure_error: {residual:.17g} < {LOCALIZED_GATE_THRESHOLD:.17g} required"
        )
    return {
        "desired_guide_power": desired,
        "unwanted_guided_power": unwanted,
        "leaky_or_radiative_probability": leaky,
        "absorption": absorption,
        "numerical_residual": residual,
        "closure": closure,
    }


def _localized_modes(pair: Sequence[SolvedMode], transform: np.ndarray) -> tuple[SolvedMode, SolvedMode]:
    modes = []
    for column in range(2):
        modes.append(
            replace(
                pair[0],
                mode_index=column,
                e=sum(pair[row].e * transform[row, column] for row in range(2)),
                h=sum(pair[row].h * transform[row, column] for row in range(2)),
            )
        )
    return tuple(modes)


def _sample_fields(
    case: Mapping[str, Any],
    pair: Sequence[SolvedMode],
    local_modes: Sequence[SolvedMode],
    points_per_axis: int,
) -> dict[str, Any]:
    xmin, ymin, xmax, ymax = case["mesh_build"].bounds_um
    margin = 1e-9
    x_axis = np.linspace(xmin + margin, xmax - margin, points_per_axis)
    y_axis = np.linspace(ymin + margin, ymax - margin, points_per_axis)
    xx, yy = np.meshgrid(x_axis, y_axis)
    points = np.vstack((xx.ravel(), yy.ravel()))
    shape = xx.shape

    def sample(mode: SolvedMode, prefix: str) -> dict[str, np.ndarray]:
        (electric_t, electric_t_basis), (electric_z, electric_z_basis) = mode.basis.split(mode.e)
        (magnetic_t, magnetic_t_basis), (magnetic_z, magnetic_z_basis) = mode.basis.split(mode.h)
        electric_xy = electric_t_basis.interpolator(electric_t)(points) * FEMWELL_FIELD_TO_SI
        magnetic_xy = magnetic_t_basis.interpolator(magnetic_t)(points) * FEMWELL_FIELD_TO_SI
        electric_longitudinal = electric_z_basis.interpolator(electric_z)(points) * FEMWELL_FIELD_TO_SI
        magnetic_longitudinal = magnetic_z_basis.interpolator(magnetic_z)(points) * FEMWELL_FIELD_TO_SI
        return {
            f"{prefix}_Ex": np.asarray(electric_xy[0]).reshape(shape),
            f"{prefix}_Ey": np.asarray(electric_xy[1]).reshape(shape),
            f"{prefix}_Ez": np.asarray(electric_longitudinal).reshape(shape),
            f"{prefix}_Hx": np.asarray(magnetic_xy[0]).reshape(shape),
            f"{prefix}_Hy": np.asarray(magnetic_xy[1]).reshape(shape),
            f"{prefix}_Hz": np.asarray(magnetic_longitudinal).reshape(shape),
        }

    fields = {
        **sample(pair[0], "global_even"),
        **sample(pair[1], "global_odd"),
        **sample(local_modes[0], "localized_A"),
        **sample(local_modes[1], "localized_B"),
    }
    return {"x": x_axis, "y": y_axis, "points": points, "fields": fields}


def _mode_diagnostics(case: Mapping[str, Any], pair: Sequence[SolvedMode]) -> list[dict[str, Any]]:
    diagnostics = []
    for parity, mode in zip(("even", "odd"), pair, strict=True):
        mirror = _full_vector_mirror_overlap(mode)
        diagnostics.append(
            {
                "mode_index": mode.mode_index,
                "parity": parity,
                "beta_per_um": mode.beta_per_um,
                "n_eff": mode.n_eff,
                "power_w": mode.power_w,
                "integrated_longitudinal_power_w": integrated_longitudinal_poynting(mode),
                "power_error": mode.power_error,
                "algebraic_residual": mode.algebraic_residual,
                "phase_rotation": mode.phase_rotation,
                "phase_reference_integral": _phase_reference(mode),
                "full_vector_mirror_overlap": mirror,
                "classification": asdict(case["classifications"][mode.mode_index]),
            }
        )
    return diagnostics


def _convergence_point(
    case: Mapping[str, Any],
    pair: Sequence[SolvedMode],
    token: str,
    quality: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    point = {
        "solve_token": token,
        "mesh_scale": case["mesh_scale"],
        "domain_scale": case["domain_scale"],
        "order": case["order"],
        "triangle_count": case["mesh_build"].triangle_count,
        "even_n_eff": pair[0].n_eff,
        "odd_n_eff": pair[1].n_eff,
        "maximum_power_error": max(mode.power_error for mode in pair),
        "maximum_algebraic_residual": max(mode.algebraic_residual for mode in pair),
    }
    if quality is not None:
        point["projection_quality"] = dict(quality)
    return point


def _order_sensitivity(
    order_one_case: Mapping[str, Any],
    order_one_pair: Sequence[SolvedMode],
    order_two_case: Mapping[str, Any],
    order_two_pair: Sequence[SolvedMode],
) -> tuple[list[dict[str, Any]], GateDecision]:
    if order_one_case["order"] != 1 or order_two_case["order"] != 2:
        raise ValueError("order sensitivity requires order 1 and order 2")
    if (
        order_one_case["mesh_scale"] != order_two_case["mesh_scale"]
        or order_one_case["domain_scale"] != order_two_case["domain_scale"]
    ):
        raise ValueError("order sensitivity requires matching medium nominal scales")
    drift = max(
        abs(order_two_pair[index].n_eff - order_one_pair[index].n_eff)
        for index in range(2)
    )
    return (
        [
            _convergence_point(order_one_case, order_one_pair, "order-1-medium-nominal"),
            _convergence_point(order_two_case, order_two_pair, "order-2-medium-nominal"),
        ],
        GateDecision(
            "order_spot_neff_drift",
            float(drift),
            "<",
            MESH_NEFF_DRIFT_THRESHOLD,
            bool(drift < MESH_NEFF_DRIFT_THRESHOLD),
        ),
    )


def validate_2a_result_semantics(record: Mapping[str, Any]) -> None:
    source = record.get("source")
    if not isinstance(source, Mapping):
        raise ValueError("Experiment 2A result requires a source mapping")
    if "propagation_loss" in source:
        raise ValueError(
            "leaky_or_radiative_probability and numerical residual are not propagation loss"
        )
    localized = source.get("localized_basis")
    if not isinstance(localized, Mapping):
        raise ValueError("Experiment 2A result requires localized-basis algebra")
    for name in (
        "gram_deviation",
        "two_state_basis_residual",
        "full_global_vs_reduced_discrepancy",
    ):
        if float(localized[name]) >= LOCALIZED_GATE_THRESHOLD:
            raise ValueError(f"Experiment 2A {name} fails its strict localized-basis gate")


def _save_pair_figure(fig, path: Path, caption: str) -> None:
    fig.suptitle(caption)
    fig.savefig(
        path,
        dpi=140,
        bbox_inches="tight",
        metadata={"Description": caption},
    )
    plt.close(fig)


def _write_figures(
    staging: Path,
    *,
    accepted: Mapping[str, Any],
    sampled: Mapping[str, Any],
    algebra: Mapping[str, Any],
    sweeps: Mapping[str, Any],
    convergence: Sequence[Mapping[str, Any]],
) -> None:
    values = accepted["values"]
    plot_geometry(
        accepted["cores"],
        accepted["domain"],
        {
            "core_a": f"SiN n={values['n_core']:.2f}",
            "core_b": f"SiN n={values['n_core']:.2f}",
        },
        staging / "2a_geometry.png",
        "Experiment 2A geometry — two named nonoverlapping SiN cores in silica",
    )
    grid = {"x": sampled["x"], "y": sampled["y"]}
    fields = sampled["fields"]
    plot_mode_components(
        grid,
        {
            "even Ex [V/m]": fields["global_even_Ex"],
            "odd Ex [V/m]": fields["global_odd_Ex"],
            "even Hy [A/m]": fields["global_even_Hy"],
            "odd Hy [A/m]": fields["global_odd_Hy"],
        },
        accepted["cores"],
        staging / "2a_global_supermodes.png",
        "Experiment 2A global supermodes — signed, phase-fixed complex E/H fields",
    )
    plot_mode_components(
        grid,
        {
            "localized A Ex [V/m]": fields["localized_A_Ex"],
            "localized B Ex [V/m]": fields["localized_B_Ex"],
            "localized A Hy [A/m]": fields["localized_A_Hy"],
            "localized B Hy [A/m]": fields["localized_B_Hy"],
        },
        accepted["cores"],
        staging / "2a_localized_basis.png",
        "Experiment 2A localized basis — complex Hadamard E/H combinations",
    )
    plot_sweep(
        algebra["z_um"],
        {"guide A": algebra["power_A"], "guide B": algebra["power_B"]},
        "z (µm)",
        "guided power",
        staging / "2a_transfer.png",
        "Experiment 2A transfer — full reduced two-state evolution from guide A",
    )

    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), constrained_layout=True)
    gap = sweeps["edge_gap_um"]["points"]
    wavelength = sweeps["wavelength_um"]["points"]
    axes[0].plot(
        [point["value"] for point in gap],
        [point["kappa_per_um"] for point in gap],
        marker="o",
    )
    axes[0].set(xlabel="edge gap (µm)", ylabel="signed κ (rad/µm)")
    axes[1].plot(
        [point["value"] for point in wavelength],
        [point["maximum_transferable_power"] for point in wavelength],
        marker="o",
    )
    axes[1].set(xlabel="wavelength (µm)", ylabel="maximum transferable power")
    for axis in axes:
        axis.grid(alpha=0.25)
    _save_pair_figure(
        fig,
        staging / "2a_gap_wavelength_sweeps.png",
        "Experiment 2A gap and wavelength sweeps — rebuilt and overlap-tracked branches",
    )

    mesh_points = convergence[0]["points"]
    domain_points = convergence[1]["points"]
    order_points = convergence[2]["points"]
    mesh_values = np.asarray([point["even_n_eff"] for point in mesh_points], dtype=complex)
    domain_values = np.asarray([point["even_n_eff"] for point in domain_points], dtype=complex)
    metrics = {
        "mesh Δn_eff [1]": np.asarray((abs(mesh_values[-2] - mesh_values[-1]), 0.0)),
        "domain Δn_eff [1]": np.asarray(
            (abs(domain_values[-2] - domain_values[-1]), 0.0)
        ),
    }
    thresholds = {
        "mesh Δn_eff [1]": MESH_NEFF_DRIFT_THRESHOLD,
        "domain Δn_eff [1]": DOMAIN_NEFF_DRIFT_THRESHOLD,
    }
    caption = (
        "Experiment 2A convergence — accepted final mesh and domain n_eff drift; "
        "global Gram, FEM two-state, and full-vs-reduced diagnostics "
        "(dimensionless); strict threshold 1e-3; "
        "order spot check not run in test profile"
    )
    if len(order_points) >= 2:
        order_values = np.asarray(
            [point["even_n_eff"] for point in order_points], dtype=complex
        )
        order_odd_values = np.asarray(
            [point["odd_n_eff"] for point in order_points], dtype=complex
        )
        order_drift = max(
            abs(order_values[-2] - order_values[-1]),
            abs(order_odd_values[-2] - order_odd_values[-1]),
        )
        metrics["order Δn_eff [1]"] = np.asarray(
            (order_drift, 0.0)
        )
        thresholds["order Δn_eff [1]"] = MESH_NEFF_DRIFT_THRESHOLD
        caption = (
            "Experiment 2A convergence — accepted final mesh, domain, order n_eff "
            "drift; global Gram, FEM two-state, and full-vs-reduced diagnostics "
            "(dimensionless); strict threshold 1e-3"
        )
    localized_metrics = {
        "global Gram ||G-I||_F [1]": algebra["gram_deviation"],
        "FEM two-state residual [1]": algebra["two_state_basis_residual"],
        "full/reduced max ||Δa||_2 [1]": algebra[
            "full_global_vs_reduced_discrepancy"
        ],
    }
    metrics.update(
        {name: np.asarray((float(value), 0.0)) for name, value in localized_metrics.items()}
    )
    thresholds.update({name: LOCALIZED_GATE_THRESHOLD for name in localized_metrics})
    plot_convergence(
        ("accepted metric", "ideal zero"),
        metrics,
        thresholds,
        staging / "2a_convergence.png",
        caption,
    )


def _isolated_result(case: Mapping[str, Any]) -> dict[str, Any]:
    mode = case["mode"]
    return {
        "guide_name": case["guide_name"],
        "width_um": case["width_um"],
        "height_um": case["height_um"],
        "center_um": case["center_um"],
        "n_eff": mode.n_eff,
        "beta_per_um": mode.beta_per_um,
        "power_w": mode.power_w,
        "power_error": mode.power_error,
        "algebraic_residual": mode.algebraic_residual,
        "triangle_count": case["mesh_build"].triangle_count,
        "material_cells": case["mesh_build"].material_cells,
        "mesh_scale": case["mesh_scale"],
        "domain_scale": case["domain_scale"],
        "order": case["order"],
        "source_power_w": case["source"].power_w,
        "source_convention": "1C centred unit-power quasi-TE Gaussian",
    }


def _localized_point_record(
    analysis: Mapping[str, Any],
    decisions: Sequence[GateDecision],
    isolated_guides: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Serialize independent-target diagnostics for one rebuilt physical case."""
    return {
        "localized_gates": [asdict(decision) for decision in decisions],
        "isolated_guides": {
            "guide_A": _isolated_result(isolated_guides[0]),
            "guide_B": _isolated_result(isolated_guides[1]),
        },
        "target_projection_condition": analysis["target_projection_condition"],
        "target_projection_retained_powers": analysis[
            "target_projection_retained_powers"
        ],
        "target_span_captured_powers": analysis["target_span_captured_powers"],
        "target_reconstruction_overlaps": analysis[
            "target_reconstruction_overlaps"
        ],
        "target_residual_powers": analysis["target_residual_powers"],
        "gram_deviation": analysis["gram_deviation"],
        "physical_target_basis_residual": analysis[
            "physical_target_basis_residual"
        ],
        "two_state_basis_residual": analysis["two_state_basis_residual"],
        "full_global_vs_reduced_discrepancy": analysis[
            "full_global_vs_reduced_discrepancy"
        ],
    }


def run(parameters_path: Path, output_dir: Path, *, profile: str = "production") -> dict:
    """Run Experiment 2A and publish only after every scientific gate passes."""
    if profile not in {"production", "test"}:
        raise ValueError("profile must be 'production' or 'test'")
    parameter_path = Path(parameters_path).resolve()
    output = Path(output_dir).resolve()
    if not output.is_dir():
        raise ValueError(f"output_dir does not exist: {output}")
    record = load_parameter_record(parameter_path)
    if record["experiment_id"] != "2A":
        raise ValueError("Experiment 2A driver requires experiment_id '2A'")
    base_values = _baseline_values(record)
    _validate_frozen_external_record(record)

    if profile == "test":
        candidate_mode_count = 6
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
    with tempfile.TemporaryDirectory(dir=output, prefix=".work-2a-") as work_name:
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
            case = build_2a_case(
                case_record,
                mesh_scale=mesh_scale,
                domain_scale=domain_scale,
                order=order,
                candidate_mode_count=candidate_mode_count,
                work_dir=case_dir,
            )
            case["isolated_guides"] = _reproduce_isolated_guides_for_case(
                case_record,
                mesh_scale=mesh_scale,
                domain_scale=domain_scale,
                order=order,
                work_dir=case_dir,
            )
            return case

        def evaluate_localized_case(
            case: dict[str, Any], pair: Sequence[SolvedMode]
        ) -> tuple[dict[str, Any], tuple[GateDecision, ...]]:
            analysis = _localized_analysis(
                pair,
                case["isolated_guides"],
                initial,
                wavelength_um=case["mode_solve"].wavelength_um,
                order=case["order"],
                symmetric=case["symmetric"],
            )
            localized_decisions = require_localized_gates(analysis)
            case["localized_analysis"] = analysis
            case["localized_decisions"] = localized_decisions
            return analysis, localized_decisions

        accepted = solve_case(
            record,
            mesh_scale=accepted_mesh_scale,
            domain_scale=accepted_domain_scale,
            order=1,
            token="accepted",
        )
        accepted_pair = tuple(accepted["selected_pair"])
        initial = base_values["initial_amplitudes"]
        accepted_isolated = accepted["isolated_guides"]
        if abs(
            accepted_isolated[0]["mode"].n_eff
            - accepted_isolated[1]["mode"].n_eff
        ) >= 1e-3:
            raise ConvergenceError(
                "Experiment 2A symmetric isolated 1C guide reproduction differs by >= 1e-3"
            )
        accepted_algebra, accepted_localized_decisions = evaluate_localized_case(
            accepted, accepted_pair
        )
        accepted_ledger = _channel_ledger(initial)

        all_cases = [accepted]
        tracked_overlaps: list[float] = []
        mesh_points = []
        medium_nominal_case = None
        medium_nominal_pair = None
        for index, scale in enumerate(mesh_scales):
            case = solve_case(
                record,
                mesh_scale=scale,
                domain_scale=1.0 if profile == "production" else 0.80,
                order=1,
                token=f"mesh-{index}",
            )
            tracked = _track_supermode_pair(
                accepted_pair, case["quasi_te_modes"], require_parity=True
            )
            tracked_overlaps.extend(item.overlap for item in tracked["assignments"])
            algebra, localized_decisions = evaluate_localized_case(
                case, tracked["modes"]
            )
            point = _convergence_point(
                case, tracked["modes"], f"mesh-{index}", tracked["projection_quality"]
            )
            point.update(
                _localized_point_record(
                    algebra, localized_decisions, case["isolated_guides"]
                )
            )
            mesh_points.append(point)
            if profile == "production" and scale == 1.00:
                medium_nominal_case = case
                medium_nominal_pair = tracked["modes"]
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
            tracked = _track_supermode_pair(
                accepted_pair, case["quasi_te_modes"], require_parity=True
            )
            tracked_overlaps.extend(item.overlap for item in tracked["assignments"])
            algebra, localized_decisions = evaluate_localized_case(
                case, tracked["modes"]
            )
            point = _convergence_point(
                case, tracked["modes"], f"domain-{index}", tracked["projection_quality"]
            )
            point.update(
                _localized_point_record(
                    algebra, localized_decisions, case["isolated_guides"]
                )
            )
            domain_points.append(point)
            all_cases.append(case)

        order_points = [_convergence_point(accepted, accepted_pair, "test-order-1-only")]
        order_points[0].update(
            _localized_point_record(
                accepted_algebra,
                accepted_localized_decisions,
                accepted["isolated_guides"],
            )
        )
        order_decisions: tuple[GateDecision, ...] = ()
        if profile == "production":
            order_case = solve_case(
                record,
                mesh_scale=1.00,
                domain_scale=1.00,
                order=2,
                token="order-2-medium",
            )
            if medium_nominal_case is None or medium_nominal_pair is None:
                raise RuntimeError("missing order-1 medium/nominal reference")
            tracked = _track_supermode_pair(
                medium_nominal_pair, order_case["quasi_te_modes"], require_parity=True
            )
            tracked_overlaps.extend(item.overlap for item in tracked["assignments"])
            order_points, order_decision = _order_sensitivity(
                medium_nominal_case,
                medium_nominal_pair,
                order_case,
                tracked["modes"],
            )
            order_points[1]["projection_quality"] = tracked["projection_quality"]
            order_one_algebra = medium_nominal_case["localized_analysis"]
            order_one_decisions = medium_nominal_case["localized_decisions"]
            order_two_algebra, order_two_localized_decisions = evaluate_localized_case(
                order_case, tracked["modes"]
            )
            order_points[0].update(
                _localized_point_record(
                    order_one_algebra,
                    order_one_decisions,
                    medium_nominal_case["isolated_guides"],
                )
            )
            order_points[1].update(
                _localized_point_record(
                    order_two_algebra,
                    order_two_localized_decisions,
                    order_case["isolated_guides"],
                )
            )
            order_decisions = (order_decision,)
            all_cases.append(order_case)

        sweeps: dict[str, Any] = {}
        sweep_closures: list[float] = []
        device_specs = (
            ("edge_gap_um", "geometry", "edge_gap"),
            ("width_mismatch_um", "geometry", "width_mismatch"),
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
                require_parity = sweep_name != "width_mismatch_um" or float(value) == 0.0
                tracked = _track_supermode_pair(
                    accepted_pair,
                    case["quasi_te_modes"],
                    require_parity=require_parity,
                )
                tracked_overlaps.extend(item.overlap for item in tracked["assignments"])
                algebra, localized_decisions = evaluate_localized_case(
                    case, tracked["modes"]
                )
                ledger = _channel_ledger(initial)
                sweep_closures.append(ledger["numerical_residual"])
                point = {
                    "value": value,
                    "solve_token": f"{sweep_name}-{index}",
                    "branch_n_eff": [mode.n_eff for mode in tracked["modes"]],
                    "tracking": [asdict(item) for item in tracked["assignments"]],
                    "projection_quality": tracked["projection_quality"],
                    "kappa_per_um": algebra["kappa_per_um"],
                    "delta_per_um": algebra["delta_per_um"],
                    "Omega_per_um": algebra["Omega_per_um"],
                    "maximum_transferable_power": algebra[
                        "maximum_transferable_power"
                    ],
                    "length_50_50_um": algebra["length_50_50_um"],
                    "length_full_transfer_um": algebra["length_full_transfer_um"],
                    "channel_ledger": ledger,
                }
                point.update(
                    _localized_point_record(
                        algebra, localized_decisions, case["isolated_guides"]
                    )
                )
                points.append(point)
                all_cases.append(case)
            sweeps[sweep_name] = {
                "basis_policy": "mesh_and_modes_rebuilt",
                "values": list(sweep_values[sweep_name]),
                "points": points,
            }

        phase_points = []
        for phase in sweep_values["relative_phase_rad"]:
            phase_state = np.asarray(
                [1.0, np.exp(1j * float(phase))], dtype=complex
            ) / math.sqrt(2.0)
            phase_transfer = two_state_transfer(
                accepted_algebra["B_local_per_um"],
                phase_state,
                accepted_algebra["z_um"],
            )
            ledger = _channel_ledger(phase_state)
            sweep_closures.append(ledger["numerical_residual"])
            phase_points.append(
                {
                    "value": phase,
                    "solve_token": "accepted",
                    "initial_amplitudes": phase_state,
                    "maximum_observed_guide_b_power": float(
                        np.max(phase_transfer["power_B"])
                    ),
                    "channel_ledger": ledger,
                }
            )
        sweeps["relative_phase_rad"] = {
            "basis_policy": "accepted_global_and_localized_basis_reused",
            "values": list(sweep_values["relative_phase_rad"]),
            "points": phase_points,
        }

        omega_0 = 2.0 * np.pi * c / (base_values["wavelength_um"] * 1e-6)
        if profile == "test":
            relative_frequencies = np.asarray([0.0])
        else:
            relative_frequencies = PRODUCTION_RELATIVE_FREQUENCIES.copy()
        omega_values = omega_0 * (1.0 + relative_frequencies)
        spectral_samples = []
        for index, (relative_offset, omega_value) in enumerate(
            zip(relative_frequencies, omega_values, strict=True)
        ):
            if float(relative_offset) == 0.0:
                sample = {
                    "solve_token": "accepted",
                    "basis_policy": "accepted_global_and_localized_basis_reused",
                    "betas_per_um": np.asarray(
                        [mode.beta_per_um for mode in accepted_pair], dtype=complex
                    ),
                    "tracking": None,
                }
                sample.update(
                    _localized_point_record(
                        accepted_algebra,
                        accepted_localized_decisions,
                        accepted["isolated_guides"],
                    )
                )
                spectral_samples.append(sample)
                continue
            wavelength_um = 2.0 * np.pi * c / omega_value * 1e6
            changed = _changed_quantity(
                record, "wavelength", "vacuum_wavelength", float(wavelength_um)
            )
            case = solve_case(
                changed,
                mesh_scale=accepted_mesh_scale,
                domain_scale=accepted_domain_scale,
                order=1,
                token=f"spectral-{index}",
            )
            tracked = _track_supermode_pair(
                accepted_pair, case["quasi_te_modes"], require_parity=True
            )
            tracked_overlaps.extend(item.overlap for item in tracked["assignments"])
            algebra, localized_decisions = evaluate_localized_case(
                case, tracked["modes"]
            )
            sample = {
                "solve_token": f"spectral-{index}",
                "basis_policy": "mesh_and_modes_rebuilt",
                "betas_per_um": np.asarray(
                    [mode.beta_per_um for mode in tracked["modes"]], dtype=complex
                ),
                "tracking": [asdict(item) for item in tracked["assignments"]],
                "projection_quality": tracked["projection_quality"],
            }
            sample.update(
                _localized_point_record(
                    algebra, localized_decisions, case["isolated_guides"]
                )
            )
            spectral_samples.append(sample)
            all_cases.append(case)
        spectral_betas = np.asarray(
            [sample["betas_per_um"] for sample in spectral_samples], dtype=complex
        )
        spectral_envelope = np.exp(
            -((omega_values - omega_0) ** 2)
            / (4.0 * base_values["spectral_bandwidth_rad_s"] ** 2)
        ).astype(complex)
        spectral_source = spectral_envelope / np.linalg.norm(spectral_envelope)
        spectral_response: dict[str, Any] = {
            "relative_frequency_offsets": relative_frequencies,
            "reported_full_relative_span": 1e-3,
            "omega_rad_s": omega_values,
            "global_beta_per_um": spectral_betas,
            "source_spectral_amplitude": spectral_source,
            "solve_tokens": [sample["solve_token"] for sample in spectral_samples],
            "basis_policies": [sample["basis_policy"] for sample in spectral_samples],
            "tracking": [
                sample["tracking"]
                for sample in spectral_samples
                if sample["tracking"] is not None
            ],
            "localized_gates": [
                sample["localized_gates"] for sample in spectral_samples
            ],
            "physical_target_basis_residuals": [
                sample["physical_target_basis_residual"]
                for sample in spectral_samples
            ],
            "full_global_vs_reduced_discrepancies": [
                sample["full_global_vs_reduced_discrepancy"]
                for sample in spectral_samples
            ],
            "rebuilt_case_count": sum(
                sample["basis_policy"] == "mesh_and_modes_rebuilt"
                for sample in spectral_samples
            ),
            "spectral_amplitude_convention": "f_source proportional to exp[-(omega-omega0)^2/(4 sigma_omega^2)]; discrete sum |f_source|^2=1",
        }
        if profile == "production":
            spectral_response["even_group_response"] = group_response(
                omega_values, spectral_betas[:, 0], carrier_index=len(omega_values) // 2
            )
            spectral_response["odd_group_response"] = group_response(
                omega_values, spectral_betas[:, 1], carrier_index=len(omega_values) // 2
            )
        else:
            spectral_response["group_response_status"] = (
                "one-carrier test profile; nine-frequency derivatives are production calculations"
            )

        pair_modes = [
            mode
            for case in all_cases
            for mode in case["quasi_te_modes"]
        ]
        isolated_modes = [
            guide["mode"]
            for case in all_cases
            for guide in case["isolated_guides"]
        ]
        power_errors = [mode.power_error for mode in (*pair_modes, *isolated_modes)]
        residuals = [mode.algebraic_residual for mode in (*pair_modes, *isolated_modes)]
        closure_errors = [accepted_ledger["numerical_residual"], *sweep_closures]
        decisions = tuple(
            evaluate_convergence(
                mesh_neff=[point["even_n_eff"] for point in mesh_points],
                domain_neff=[point["even_n_eff"] for point in domain_points],
                power_errors=power_errors,
                residuals=residuals,
                tracked_overlaps=tracked_overlaps,
                closure_errors=closure_errors,
            )
        ) + order_decisions + accepted_localized_decisions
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

        local_modes = _localized_modes(
            accepted_pair, accepted_algebra["localized_transform"]
        )
        sampled = _sample_fields(
            accepted,
            accepted_pair,
            local_modes,
            41 if profile == "test" else 81,
        )
        mesh_build = accepted["mesh_build"]
        field_arrays: dict[str, np.ndarray] = {
            "x_um": sampled["x"],
            "y_um": sampled["y"],
            **sampled["fields"],
            "localized_transform": accepted_algebra["localized_transform"],
            "global_gram": accepted_algebra["global_gram"],
            "localized_gram": accepted_algebra["localized_gram"],
            "B_local_per_um": accepted_algebra["B_local_per_um"],
            "z_um": accepted_algebra["z_um"],
            "global_to_local_amplitudes": accepted_algebra[
                "global_to_local_amplitudes"
            ],
            "reduced_local_amplitudes": accepted_algebra[
                "reduced_local_amplitudes"
            ],
            "transfer_amplitudes": accepted_algebra[
                "reduced_local_amplitudes"
            ],
            "transfer_power_A": accepted_algebra["power_A"],
            "transfer_power_B": accepted_algebra["power_B"],
            "relative_frequency_offsets": relative_frequencies,
            "omega_rad_s": omega_values,
            "spectral_global_beta_per_um": spectral_betas,
            "source_spectral_amplitude": spectral_source,
        }

        result_record: dict[str, Any] = {
            "schema_version": RESULT_SCHEMA_VERSION,
            "experiment_id": "2A",
            "status": "test" if profile == "test" else "accepted",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "command": [
                "python",
                "run_2a.py",
                "--parameters",
                str(parameter_path),
                "--output-dir",
                str(output),
                "--profile",
                profile,
            ],
            "input_parameter_file_sha256": hashlib.sha256(
                parameter_path.read_bytes()
            ).hexdigest(),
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
                    "inherited_guide_experiment": "1C",
                    "guide_width_um": base_values["width_um"],
                    "guide_height_um": base_values["height_um"],
                    "declared_edge_gap_um": base_values["edge_gap_um"],
                    "measured_edge_gap_um": accepted["measured_edge_gap_um"],
                    "cores_overlap": bool(
                        accepted["cores"]["core_a"].intersection(
                            accepted["cores"]["core_b"]
                        ).area
                        > 0
                    ),
                    "named_cores": ["core_a", "core_b"],
                },
                "core_index": base_values["n_core"],
                "cladding_index": base_values["n_clad"],
                "vacuum_wavelength_um": base_values["wavelength_um"],
                "mesh_order": 1,
                "requested_mode_count": candidate_mode_count
                if candidate_mode_count is not None
                else base_values["num_modes"],
                "accepted_mesh_scale": accepted_mesh_scale,
                "accepted_domain_scale": accepted_domain_scale,
                "test_resolution_scale": 2.0 if profile == "test" else None,
                "spectral_samples": 1
                if profile == "test"
                else len(PRODUCTION_RELATIVE_FREQUENCIES),
                "mesh": {
                    "artifact": "2a_mesh.msh",
                    "triangle_count": mesh_build.triangle_count,
                    "material_cells": mesh_build.material_cells,
                    "bounds_um": mesh_build.bounds_um,
                    "bulk_core_resolution_um": accepted["bulk_core_resolution_um"],
                    "gap_interface_resolution_um": accepted[
                        "gap_interface_resolution_um"
                    ],
                    "cladding_resolution_um": accepted["cladding_resolution_um"],
                    "observed_mesh_size_statistics": mesh_build.mesh_size_statistics,
                    "resolution_policy": "independent bulk and locally refined gap/interface targets",
                },
                "units": {
                    "geometry": "um",
                    "wavelength": "um",
                    "beta": "rad/um",
                    "electric_field": "V/m",
                    "magnetic_field": "A/m",
                    "power": "W",
                    "angular_frequency": "rad/s",
                },
                "isolated_guides": {
                    "guide_A": _isolated_result(accepted_isolated[0]),
                    "guide_B": _isolated_result(accepted_isolated[1]),
                },
            },
            "modes": _mode_diagnostics(accepted, accepted_pair),
            "source": {
                "initial_localized_amplitudes": initial,
                "relative_phase_rad": base_values["relative_phase_rad"],
                "polarization": "quasi-TE",
                "channel_ledger": accepted_ledger,
                "channel_ledger_interpretation": "leaky_or_radiative_probability is unrepresented probability; numerical residual is not propagation loss",
                "localized_basis": {
                    **{
                        name: accepted_algebra[name]
                        for name in (
                            "global_gram",
                            "localized_transform",
                            "localized_gram",
                            "gram_deviation",
                            "B_local_per_um",
                            "projected_matrix_hermitian_residual",
                            "target_projection_condition",
                            "target_projection_retained_powers",
                            "target_span_captured_powers",
                            "target_reconstruction_overlaps",
                            "target_residual_powers",
                            "physical_target_basis_residual",
                            "two_state_basis_residual",
                            "lossless_metric_hermitian_residual",
                            "positive_square_root_residual",
                            "full_global_vs_reduced_discrepancy",
                            "isolated_to_onsite_discrepancy",
                            "beta_A_per_um",
                            "beta_B_per_um",
                            "kappa_per_um",
                            "delta_per_um",
                            "Omega_per_um",
                            "maximum_transferable_power",
                            "length_50_50_um",
                            "length_peak_transfer_um",
                            "length_full_transfer_um",
                        )
                    },
                    "beta_plus_per_um": accepted_pair[0].beta_per_um,
                    "beta_minus_per_um": accepted_pair[1].beta_per_um,
                    "delta_beta_per_um": (
                        accepted_pair[0].beta_per_um
                        - accepted_pair[1].beta_per_um
                    ),
                },
                "spectral_response": spectral_response,
            },
            "projections": [
                {
                    "localized_guide": "A",
                    "complex_amplitude": initial[0],
                    "probability": abs(initial[0]) ** 2,
                },
                {
                    "localized_guide": "B",
                    "complex_amplitude": initial[1],
                    "probability": abs(initial[1]) ** 2,
                },
            ],
            "sweeps": sweeps,
            "convergence": convergence,
            "acceptance": [asdict(decision) for decision in decisions],
            "limitations": [
                "The baseline is a lossless uniform-guide eigenproblem, not the finite-length 2B scattering problem.",
                "No reflection, insertion loss, material absorption, or PML-derived leakage is claimed.",
                "The two-state channel ledger is valid only after Gram, basis, evolution, tracking, and convergence gates pass.",
                "A detuned width-mismatch case reports maximum transferable power and generalized Rabi frequency rather than inventing full transfer.",
                "Test-profile output is reduced real-solver evidence and can never carry accepted production status.",
            ],
            "artifacts": {name: name for name in REQUIRED_ARTIFACTS},
        }
        validate_2a_result_semantics(result_record)

        with staged_publication(output, REQUIRED_ARTIFACTS) as staging:
            _write_figures(
                staging,
                accepted=accepted,
                sampled=sampled,
                algebra=accepted_algebra,
                sweeps=sweeps,
                convergence=convergence,
            )
            write_complex_npz(field_arrays, staging / "2a_fields.npz")
            shutil.copyfile(mesh_build.mesh_path, staging / "2a_mesh.msh")
            write_results_json(result_record, staging / "2a_results.json")

    return json.loads((output / "2a_results.json").read_text(encoding="utf-8"))


def _default_parameters() -> Path:
    return Path(__file__).resolve().parent / "baseline_parameters.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=Path, default=_default_parameters())
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=experiment_asset_dir("ch02", "uniform_pair"),
    )
    parser.add_argument("--profile", choices=("production", "test"), default="production")
    arguments = parser.parse_args(argv)
    run(arguments.parameters, arguments.output_dir, profile=arguments.profile)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
