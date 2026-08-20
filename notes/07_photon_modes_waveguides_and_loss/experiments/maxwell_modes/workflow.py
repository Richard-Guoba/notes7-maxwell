"""FEMWELL solve, field extraction, reproduction, and convergence workflows."""

from __future__ import annotations

from contextlib import contextmanager
from importlib import metadata
import json
from pathlib import Path
import platform
import tempfile
from typing import Any, Iterator

import numpy as np
from shapely.geometry import box

from experiments.common.fem_geometry import build_waveguide_mesh
from experiments.common.fem_modes import solve_modes

from .capabilities import capability_report
from experiments.common.modal_analysis import (
    FEMWELL_FIELD_TO_SI,
    classify_mode,
    core_confinement,
    effective_area,
)

from .artifacts import publish_run
from .geometry import BuiltRegions, build_regions
from .schema import ModeCase, ModeCaseValidationError, quantity_um, validate_case


@contextmanager
def _portable_mesh_output(root: Path) -> Iterator[None]:
    """Scope the frozen Notes7 mesh path guard to one external staging tree."""
    from experiments.common import fem_geometry

    trusted = root.resolve(strict=True)
    original = fem_geometry._output_path_within_notes

    def validate(path: Path) -> Path:
        candidate = Path(path).resolve(strict=False)
        if candidate != trusted and not candidate.is_relative_to(trusted):
            raise ValueError(f"mesh output escaped staging directory: {candidate}")
        if not candidate.parent.is_dir():
            raise ValueError(f"mesh output parent does not exist: {candidate.parent}")
        return candidate

    fem_geometry._output_path_within_notes = validate
    try:
        yield
    finally:
        fem_geometry._output_path_within_notes = original


def _mesh(case: ModeCase, regions: BuiltRegions, staging: Path):
    width = quantity_um(case.solver["domain_width"], "solver.domain_width")
    height = quantity_um(case.solver["domain_height"], "solver.domain_height")
    domain = box(-width / 2, -height / 2, width / 2, height / 2)
    for name, polygon in regions.polygons.items():
        if not domain.contains(polygon):
            raise ModeCaseValidationError(
                f"region {name!r} must lie strictly inside the solver domain"
            )
    mesh_size = quantity_um(case.solver["mesh_size"], "solver.mesh_size")
    cladding_size = quantity_um(
        case.solver["cladding_mesh_size"], "solver.cladding_mesh_size"
    )
    mesh_path = staging / "mesh.msh"
    with _portable_mesh_output(staging):
        return build_waveguide_mesh(
            cores=regions.polygons,
            domain=domain,
            indices=regions.indices,
            resolutions_um={name: mesh_size for name in regions.polygons},
            default_resolution_um=cladding_size,
            output_path=mesh_path,
            order=int(case.solver["mesh_order"]),
        )


def _sample_mode_fields(mode, case: ModeCase, mode_index: int) -> dict[str, np.ndarray]:
    count = int(case.solver["field_grid_points"])
    width = quantity_um(case.solver["domain_width"], "solver.domain_width")
    height = quantity_um(case.solver["domain_height"], "solver.domain_height")
    x = np.linspace(-0.499 * width, 0.499 * width, count)
    y = np.linspace(-0.499 * height, 0.499 * height, count)
    xx, yy = np.meshgrid(x, y)
    points = np.vstack((xx.ravel(), yy.ravel()))
    (electric_t, electric_t_basis), (electric_z, electric_z_basis) = mode.basis.split(mode.e)
    (magnetic_t, magnetic_t_basis), (magnetic_z, magnetic_z_basis) = mode.basis.split(mode.h)
    electric_xy = electric_t_basis.interpolator(electric_t)(points) * FEMWELL_FIELD_TO_SI
    electric_longitudinal = electric_z_basis.interpolator(electric_z)(points) * FEMWELL_FIELD_TO_SI
    magnetic_xy = magnetic_t_basis.interpolator(magnetic_t)(points) * FEMWELL_FIELD_TO_SI
    magnetic_longitudinal = magnetic_z_basis.interpolator(magnetic_z)(points) * FEMWELL_FIELD_TO_SI
    shape = (count, count)
    prefix = f"mode_{mode_index}"
    return {
        "x_um": x,
        "y_um": y,
        f"{prefix}_Ex_v_per_m": np.asarray(electric_xy[0]).reshape(shape),
        f"{prefix}_Ey_v_per_m": np.asarray(electric_xy[1]).reshape(shape),
        f"{prefix}_Ez_v_per_m": np.asarray(electric_longitudinal).reshape(shape),
        f"{prefix}_Hx_a_per_m": np.asarray(magnetic_xy[0]).reshape(shape),
        f"{prefix}_Hy_a_per_m": np.asarray(magnetic_xy[1]).reshape(shape),
        f"{prefix}_Hz_a_per_m": np.asarray(magnetic_longitudinal).reshape(shape),
    }


def _environment() -> dict[str, Any]:
    packages = {}
    for name in ("femwell", "scikit-fem", "gmsh", "meshio", "numpy", "shapely"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = "not-installed"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": packages,
        "backend": "FEMWELL full-vector cross-section eigenmode solve",
    }


def _mode_record(mode, *, regions: BuiltRegions) -> dict[str, Any]:
    n_cladding = float(regions.indices["cladding"])
    n_core = max(float(value) for name, value in regions.indices.items() if name != "cladding")
    classification = classify_mode(
        mode,
        n_clad=n_cladding,
        n_core=n_core,
        symmetry_axis=None,
    )
    return {
        "mode_index": int(mode.mode_index),
        "effective_index": float(np.real(mode.n_eff)),
        "effective_index_imaginary": float(np.imag(mode.n_eff)),
        "propagation_constant_per_um": float(np.real(mode.beta_per_um)),
        "propagation_constant_imaginary_per_um": float(np.imag(mode.beta_per_um)),
        "confinement_factor": core_confinement(mode, tuple(regions.polygons)),
        "effective_area_um2": effective_area(mode),
        "polarization_fraction_te": classification.te_fraction,
        "polarization_label": classification.polarization,
        "bound": classification.bound,
        "power_w": float(np.real(mode.power_w)),
        "power_error": float(mode.power_error),
        "eigenpair_residual": float(mode.algebraic_residual),
        "terminology": {
            "e_m": f"mode_{mode.mode_index} electric field arrays in fields.npz",
            "h_m": f"mode_{mode.mode_index} magnetic field arrays in fields.npz",
            "Psi": "not produced; requires a source-weighted normalized modal reconstruction",
        },
    }


def _solve_level(case: ModeCase, run_root: Path, *, label: str) -> dict[str, Any]:
    regions = build_regions(case)
    with tempfile.TemporaryDirectory(prefix="notes7-modes-") as temporary:
        staging = Path(temporary)
        mesh = _mesh(case, regions, staging)
        solved = solve_modes(
            mesh,
            wavelength_um=quantity_um(case.wavelength, "wavelength"),
            num_modes=int(case.solver["mode_count"]),
            n_guess=float(case.solver["effective_index_guess"]),
            order=int(case.solver["mesh_order"]),
            reference_core=next(iter(regions.polygons)),
        )
        mode_records = [_mode_record(mode, regions=regions) for mode in solved.modes]
        if not mode_records:
            raise RuntimeError("FEMWELL returned no modes")
        fields: dict[str, np.ndarray] = {}
        if bool(case.outputs.get("fields", True)):
            for mode in solved.modes:
                fields.update(_sample_mode_fields(mode, case, mode.mode_index))
        result = {
            "schema_version": 1,
            "case_id": case.case_id,
            "status": "accepted",
            "backend": "femwell",
            "wavelength_um": quantity_um(case.wavelength, "wavelength"),
            "mesh": {
                "triangle_count": int(mesh.triangle_count),
                "material_cells": dict(mesh.material_cells),
                "bounds_um": list(mesh.bounds_um),
            },
            "modes": mode_records,
            "capability_limitations": capability_report()["limitations"],
        }
        reference = None
        if case.reference is not None:
            observed = mode_records[0]["effective_index"]
            expected = float(case.reference["expected"])
            tolerance = float(case.reference["absolute_tolerance"])
            error = abs(observed - expected)
            reference = {
                "source_case": case.reference.get("source_case"),
                "metric": "effective_index",
                "expected": expected,
                "observed": observed,
                "absolute_tolerance": tolerance,
                "absolute_error": error,
                "accepted": error <= tolerance,
            }
            result["reference"] = reference
            result["status"] = "accepted" if reference["accepted"] else "rejected"
        solver_log = (
            f"label={label}\nbackend=femwell\n"
            f"mesh_triangles={mesh.triangle_count}\nmode_count={len(mode_records)}\n"
        )
        run = publish_run(
            case,
            output_root=run_root,
            result=result,
            fields=fields,
            environment=_environment(),
            solver_log=solver_log,
            extra_files={"mesh.msh": mesh.mesh_path},
        )
    return {
        "status": result["status"],
        "case_id": case.case_id,
        "artifact_directory": str(run),
        "reference": reference,
        "capability_limitations": result["capability_limitations"],
        "result": result,
    }


def solve_case(case: ModeCase, output_root: Path) -> dict[str, Any]:
    outcome = _solve_level(case, Path(output_root), label="solve")
    return {key: value for key, value in outcome.items() if key != "result"}


def converge_case(case: ModeCase, output_root: Path) -> dict[str, Any]:
    convergence = case.solver.get("convergence")
    if not isinstance(convergence, dict):
        raise ModeCaseValidationError("solver.convergence is required by converge")
    mesh_sizes = convergence.get("mesh_sizes")
    if not isinstance(mesh_sizes, list) or len(mesh_sizes) < 2:
        raise ModeCaseValidationError("solver.convergence.mesh_sizes requires at least two levels")
    threshold = float(convergence.get("max_effective_index_drift", 0.0))
    if threshold <= 0:
        raise ModeCaseValidationError("solver.convergence.max_effective_index_drift must be positive")
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    points = []
    effective_indices = []
    for index, quantity in enumerate(mesh_sizes):
        mesh_size = quantity_um(quantity, f"solver.convergence.mesh_sizes[{index}]")
        record = case.materialized_record()
        record["solver"]["mesh_size"] = {"value": mesh_size, "unit": "um"}
        level_case = validate_case(record)
        outcome = _solve_level(level_case, root / "runs", label=f"level-{index}")
        observed = float(outcome["result"]["modes"][0]["effective_index"])
        effective_indices.append(observed)
        points.append(
            {
                "mesh_size_um": mesh_size,
                "effective_index": observed,
                "artifact_directory": outcome["artifact_directory"],
            }
        )
    drift = round(abs(effective_indices[-1] - effective_indices[-2]), 15)
    result = {
        "schema_version": 1,
        "case_id": case.case_id,
        "status": "accepted" if drift <= threshold else "rejected",
        "effective_index_drift": drift,
        "maximum_effective_index_drift": threshold,
        "points": points,
        "capability_limitations": capability_report()["limitations"],
    }
    (root / "convergence.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return result
