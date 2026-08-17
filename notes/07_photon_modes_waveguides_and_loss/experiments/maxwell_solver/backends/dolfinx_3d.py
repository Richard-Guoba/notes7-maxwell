"""Complex H(curl) eigensolver for the locked rectangular PEC cavity."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Any, Mapping

import basix.ufl
from dolfinx import fem
from dolfinx.fem import petsc as fem_petsc
from mpi4py import MPI
import numpy as np
from petsc4py import PETSc
from slepc4py import SLEPc
import ufl

from ..model import MaxwellCase
from ..schema import load_case
from ..artifacts.path_safety import open_owned_directory
from ..artifacts.records import (
    canonical_json_bytes,
    generator_source_identity,
    verify_generator_source_identity,
    verified_generator_snapshot,
)
from .cavity_mesh import CavityMesh, build_cavity_mesh
from .cavity_reference import cavity_frequency


_SPEED_OF_LIGHT_M_PER_S = 299_792_458.0
_MAX_DOF_COUNT = 250_000
_REQUESTED_EIGENPAIRS = 8
_SUBSPACE_DIMENSION = 24
_SOLVER_TOLERANCE = 1e-11
_MAX_ITERATIONS = 500
_PHYSICAL_RESIDUAL_LIMIT = 1e-8
_MPI_TIMEOUT_SECONDS = 1200.0
_MPI_TERMINATION_GRACE_SECONDS = 10.0
_UNSAFE_PYTHON_ENVIRONMENT = frozenset(
    {
        "PYTHONHOME",
        "PYTHONPATH",
        "PYTHONSTARTUP",
        "PYTHONINSPECT",
        "PYTHONUSERBASE",
        "PYTHONEXECUTABLE",
        "__PYVENV_LAUNCHER__",
    }
)


@dataclass(frozen=True)
class CavityResult:
    """Selected cavity eigenpair plus its distributed DOLFINx state."""

    eigenfrequency_hz: float
    analytic_frequency_hz: float
    relative_error: float
    eigenvalue: complex
    residual: float
    dof_count: int
    field_energy: float
    analytic_mode_overlap: float
    component_energy_fractions: Mapping[str, float]
    phase_reference: complex
    phase_reference_global_dof: int
    mesh_metadata: Mapping[str, Any]
    solver_metadata: Mapping[str, Any]
    mesh: CavityMesh
    field: Any


@dataclass(frozen=True)
class CavityGateReport:
    """Pure, serializable numerical decisions for one convergence study."""

    accepted: bool
    metrics: Mapping[str, Any]
    decisions: Mapping[str, Mapping[str, Any]]
    failures: tuple[str, ...]


@dataclass(frozen=True)
class CavityConvergence:
    """Three real serial levels and the real two-rank fine comparison."""

    coarse: CavityResult
    medium: CavityResult
    fine: CavityResult
    serial_mpi_relative_difference: float
    serial_timings_seconds: Mapping[str, float]
    mpi_wall_time_seconds: float
    mpi_audit: Mapping[str, Any]
    metrics: Mapping[str, Any]
    decisions: Mapping[str, Mapping[str, Any]]
    failures: tuple[str, ...]
    accepted: bool
    materialized_case_json: str
    generator_source_sha256: str
    generator_source_files: tuple[tuple[str, str], ...]

    @property
    def levels(self) -> tuple[CavityResult, CavityResult, CavityResult]:
        return self.coarse, self.medium, self.fine

    @property
    def generator_source_identity(self) -> dict[str, Any]:
        return {
            "algorithm": "sha256",
            "aggregate_sha256": self.generator_source_sha256,
            "files": [
                {"path": path, "sha256": digest}
                for path, digest in self.generator_source_files
            ],
        }


def _function_space(built: CavityMesh) -> Any:
    element = basix.ufl.element(
        "N1curl",
        built.mesh.basix_cell(),
        1,
        dtype=built.mesh.geometry.x.dtype,
    )
    return fem.functionspace(built.mesh, element)


def _assemble_operators(space: Any) -> tuple[PETSc.Mat, PETSc.Mat]:
    trial = ufl.TrialFunction(space)
    test = ufl.TestFunction(space)
    stiffness = fem_petsc.assemble_matrix(
        fem.form(ufl.inner(ufl.curl(trial), ufl.curl(test)) * ufl.dx)
    )
    mass = fem_petsc.assemble_matrix(
        fem.form(ufl.inner(trial, test) * ufl.dx)
    )
    stiffness.assemble()
    mass.assemble()
    stiffness.setOption(PETSc.Mat.Option.HERMITIAN, True)
    mass.setOption(PETSc.Mat.Option.HERMITIAN, True)
    return stiffness, mass


def _free_dof_index_set(
    space: Any, built: CavityMesh, communicator: Any
) -> tuple[PETSc.IS, np.ndarray, int]:
    """Return a parallel global IS that excludes every PEC trace DOF."""
    index_map = space.dofmap.index_map
    block_size = space.dofmap.index_map_bs
    if block_size != 1:
        raise RuntimeError("locked N1curl space unexpectedly has blocked DOFs")
    constrained = np.unique(
        fem.locate_dofs_topological(
            space, built.mesh.topology.dim - 1, built.pec_facets
        )
    )
    owned_count = index_map.size_local
    constrained_owned = constrained[constrained < owned_count]
    free_mask = np.ones(owned_count, dtype=bool)
    free_mask[constrained_owned] = False
    free_owned = np.flatnonzero(free_mask).astype(PETSc.IntType, copy=False)
    global_start = index_map.local_range[0]
    free_global = free_owned + global_start
    free_is = PETSc.IS().createGeneral(free_global, comm=communicator)
    constrained_count = int(
        communicator.allreduce(len(constrained_owned), op=MPI.SUM)
    )
    if free_is.getSize() == 0:
        free_is.destroy()
        raise RuntimeError("PEC constraints removed every cavity degree of freedom")
    return free_is, free_owned, constrained_count


def _configure_solver(
    stiffness: PETSc.Mat,
    mass: PETSc.Mat,
    target: float,
    communicator: Any,
) -> SLEPc.EPS:
    solver = SLEPc.EPS().create(comm=communicator)
    solver.setOperators(stiffness, mass)
    solver.setProblemType(SLEPc.EPS.ProblemType.GHEP)
    solver.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
    solver.setDimensions(nev=_REQUESTED_EIGENPAIRS, ncv=_SUBSPACE_DIMENSION)
    solver.setTolerances(tol=_SOLVER_TOLERANCE, max_it=_MAX_ITERATIONS)
    solver.setTarget(PETSc.ScalarType(target))
    solver.setWhichEigenpairs(SLEPc.EPS.Which.TARGET_MAGNITUDE)

    transform = solver.getST()
    transform.setType(SLEPc.ST.Type.SINVERT)
    transform.setShift(PETSc.ScalarType(target))
    ksp = transform.getKSP()
    ksp.setType(PETSc.KSP.Type.PREONLY)
    preconditioner = ksp.getPC()
    preconditioner.setType(PETSc.PC.Type.LU)
    if PETSc.Sys.hasExternalPackage("mumps"):
        preconditioner.setFactorSolverType("mumps")
    return solver


def _algebraic_residual(
    stiffness: PETSc.Mat, mass: PETSc.Mat, vector: PETSc.Vec, eigenvalue: complex
) -> float:
    """Compute the distributed relative residual independently of SLEPc."""
    ax = vector.duplicate()
    bx = vector.duplicate()
    remainder = vector.duplicate()
    try:
        stiffness.mult(vector, ax)
        mass.mult(vector, bx)
        ax.copy(remainder)
        remainder.axpy(-eigenvalue, bx)
        denominator = ax.norm() + abs(eigenvalue) * bx.norm()
        if not math.isfinite(denominator) or denominator <= 0.0:
            return math.inf
        return float(remainder.norm() / denominator)
    finally:
        remainder.destroy()
        bx.destroy()
        ax.destroy()


def _mass_energy(mass: PETSc.Mat, vector: PETSc.Vec) -> float:
    mass_vector = vector.duplicate()
    try:
        mass.mult(vector, mass_vector)
        energy = complex(vector.dot(mass_vector))
    finally:
        mass_vector.destroy()
    imaginary_limit = 1e-10 * max(abs(energy.real), 1.0)
    if abs(energy.imag) > imaginary_limit:
        raise RuntimeError("cavity B-energy acquired a nonphysical imaginary part")
    return float(energy.real)


def _independent_field_audit(
    space: Any,
    free_is: PETSc.IS,
    vector: PETSc.Vec,
    eigenvalue: complex,
) -> tuple[float, float]:
    """Reassemble fresh operators for the final energy and residual audit."""
    stiffness, mass = _assemble_operators(space)
    free_stiffness: PETSc.Mat | None = None
    free_mass: PETSc.Mat | None = None
    try:
        free_stiffness = stiffness.createSubMatrix(free_is, free_is)
        free_mass = mass.createSubMatrix(free_is, free_is)
        energy = _mass_energy(free_mass, vector)
        residual = _algebraic_residual(
            free_stiffness, free_mass, vector, eigenvalue
        )
        return energy, residual
    finally:
        if free_mass is not None:
            free_mass.destroy()
        if free_stiffness is not None:
            free_stiffness.destroy()
        mass.destroy()
        stiffness.destroy()


def _candidate_record(
    index: int,
    eigenvalue: complex,
    b_energy: float,
    residual: float,
    slepc_error: float,
    target: float,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not math.isfinite(eigenvalue.real) or not math.isfinite(eigenvalue.imag):
        reasons.append("nonfinite_eigenvalue")
    if eigenvalue.real <= target * 1e-8:
        reasons.append("null_or_gradient")
    if abs(eigenvalue.imag) > 1e-9 * max(abs(eigenvalue.real), 1.0):
        reasons.append("nonhermitian_eigenvalue")
    if not math.isfinite(b_energy) or b_energy <= 0.0:
        reasons.append("nonpositive_b_energy")
    if not math.isfinite(residual) or residual >= _PHYSICAL_RESIDUAL_LIMIT:
        reasons.append("algebraic_residual")
    target_distance = abs(eigenvalue.real - target)
    if target_distance >= target:
        reasons.append("outside_physical_target_window")
    return {
        "index": index,
        "eigenvalue_real": float(eigenvalue.real),
        "eigenvalue_imag": float(eigenvalue.imag),
        "target_distance": float(target_distance),
        "b_energy": float(b_energy),
        "algebraic_residual": float(residual),
        "slepc_error": float(slepc_error),
        "accepted": not reasons,
        "rejection_reasons": tuple(reasons),
    }


def _nearest_physical_candidate(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    accepted = [record for record in records if record["accepted"]]
    if not accepted:
        raise RuntimeError(
            "SLEPc converged without a finite positive physical cavity candidate"
        )
    return min(
        accepted,
        key=lambda record: (record["target_distance"], record["index"]),
    )


def _require_converged(converged_reason: int, converged_count: int) -> None:
    if converged_reason <= 0:
        raise RuntimeError(
            "SLEPc cavity eigensolve did not converge "
            f"(reason={converged_reason}, converged={converged_count})"
        )
    if converged_count < 1:
        raise RuntimeError("SLEPc cavity eigensolve returned no eigenpairs")


def _enforce_dof_cap(dof_count: int) -> None:
    if dof_count > _MAX_DOF_COUNT:
        raise RuntimeError(
            f"cavity space has {dof_count} DOFs, exceeding the {_MAX_DOF_COUNT} cap"
        )


def _select_candidate(
    solver: SLEPc.EPS,
    stiffness: PETSc.Mat,
    mass: PETSc.Mat,
    target: float,
) -> tuple[complex, PETSc.Vec, list[dict[str, Any]], dict[str, Any]]:
    records: list[dict[str, Any]] = []
    accepted_vectors: dict[int, tuple[complex, PETSc.Vec]] = {}
    try:
        for index in range(solver.getConverged()):
            vector = stiffness.createVecRight()
            try:
                eigenvalue = complex(solver.getEigenpair(index, vector))
                b_energy = _mass_energy(mass, vector)
                residual = _algebraic_residual(
                    stiffness, mass, vector, eigenvalue
                )
                slepc_error = float(
                    solver.computeError(index, SLEPc.EPS.ErrorType.RELATIVE)
                )
                record = _candidate_record(
                    index, eigenvalue, b_energy, residual, slepc_error, target
                )
                records.append(record)
                if record["accepted"]:
                    accepted_vectors[index] = (eigenvalue, vector.copy())
            finally:
                vector.destroy()
        selected_record = _nearest_physical_candidate(records)
        selected_value, selected_vector = accepted_vectors.pop(
            selected_record["index"]
        )
        return selected_value, selected_vector, records, selected_record
    finally:
        for _, vector in accepted_vectors.values():
            vector.destroy()


def _scatter_to_field(
    reduced_vector: PETSc.Vec, space: Any, free_owned: np.ndarray
) -> Any:
    field = fem.Function(space, name="E")
    field.x.array[:] = 0.0
    reduced_owned = reduced_vector.array_r
    if len(reduced_owned) != len(free_owned):
        raise RuntimeError("reduced eigenvector ownership does not match free DOFs")
    field.x.array[free_owned] = reduced_owned
    field.x.scatter_forward()
    return field


def _fix_distributed_phase(field: Any) -> tuple[int, complex]:
    space = field.function_space
    index_map = space.dofmap.index_map
    owned_count = index_map.size_local * space.dofmap.index_map_bs
    global_start = index_map.local_range[0] * space.dofmap.index_map_bs
    owned = field.x.array[:owned_count]
    if owned_count:
        local_index = min(
            range(owned_count),
            key=lambda index: (-abs(owned[index]), global_start + index),
        )
        local = (
            float(abs(owned[local_index])),
            int(global_start + local_index),
            complex(owned[local_index]),
        )
    else:
        local = (-1.0, np.iinfo(np.int64).max, 0.0j)
    candidates = space.mesh.comm.allgather(local)
    amplitude, global_index, reference = min(
        candidates, key=lambda item: (-item[0], item[1])
    )
    if amplitude <= 0.0 or not math.isfinite(amplitude):
        raise RuntimeError("cannot phase-fix a zero or nonfinite cavity eigenfield")
    phase = np.conjugate(reference) / amplitude
    field.x.petsc_vec.scale(PETSc.ScalarType(phase))
    field.x.scatter_forward()

    reference_after = reference * phase
    if abs(reference_after.imag) <= 1e-14 * max(reference_after.real, 1.0):
        reference_after = complex(reference_after.real, 0.0)
    return int(global_index), complex(reference_after)


def _analytic_te101_metrics(
    field: Any,
    field_energy: float,
    lengths_m: tuple[float, float, float],
) -> tuple[float, dict[str, float]]:
    """Return a distributed volume-overlap and Cartesian energy fractions."""
    mesh = field.function_space.mesh
    length_x, _, length_z = lengths_m
    coordinate = ufl.SpatialCoordinate(mesh)
    analytic = ufl.as_vector(
        (
            0.0,
            ufl.sin(math.pi * coordinate[0] / length_x)
            * ufl.sin(math.pi * coordinate[2] / length_z),
            0.0,
        )
    )
    local_product = fem.assemble_scalar(
        fem.form(ufl.inner(field, analytic) * ufl.dx)
    )
    local_analytic_energy = fem.assemble_scalar(
        fem.form(ufl.inner(analytic, analytic) * ufl.dx)
    )
    product = mesh.comm.allreduce(local_product, op=MPI.SUM)
    analytic_energy = float(
        mesh.comm.allreduce(local_analytic_energy, op=MPI.SUM).real
    )
    if (
        not math.isfinite(field_energy)
        or field_energy <= 0.0
        or not math.isfinite(analytic_energy)
        or analytic_energy <= 0.0
    ):
        raise RuntimeError("cannot audit TE101 overlap with nonpositive energy")
    overlap = float(abs(product) / math.sqrt(field_energy * analytic_energy))

    fractions: dict[str, float] = {}
    for index, name in enumerate(("x", "y", "z")):
        local = fem.assemble_scalar(
            fem.form(ufl.inner(field[index], field[index]) * ufl.dx)
        )
        energy = float(mesh.comm.allreduce(local, op=MPI.SUM).real)
        fractions[name] = energy / field_energy
    if not math.isfinite(overlap) or not all(
        math.isfinite(value) for value in fractions.values()
    ):
        raise RuntimeError("TE101 field audit produced nonfinite values")
    return overlap, fractions


def solve_case(
    case: MaxwellCase, mesh_level: str, communicator: Any
) -> CavityResult:
    """Solve and select the physical TE101 mode of the locked PEC cavity."""
    if np.dtype(PETSc.ScalarType).kind != "c":
        raise RuntimeError("the DOLFINx cavity eigensolver requires complex PETSc")

    built = build_cavity_mesh(case, mesh_level, communicator)
    space = _function_space(built)
    dof_count = int(
        space.dofmap.index_map.size_global * space.dofmap.index_map_bs
    )
    _enforce_dof_cap(dof_count)

    target_mode = case.solver["target_mode"]
    analytic_frequency = cavity_frequency(
        built.geometry.lengths_m, target_mode["indices"]
    )
    target = (2.0 * math.pi * analytic_frequency / _SPEED_OF_LIGHT_M_PER_S) ** 2

    stiffness, mass = _assemble_operators(space)
    free_is: PETSc.IS | None = None
    free_stiffness: PETSc.Mat | None = None
    free_mass: PETSc.Mat | None = None
    solver: SLEPc.EPS | None = None
    selected_vector: PETSc.Vec | None = None
    try:
        free_is, free_owned, constrained_count = _free_dof_index_set(
            space, built, communicator
        )
        free_stiffness = stiffness.createSubMatrix(free_is, free_is)
        free_mass = mass.createSubMatrix(free_is, free_is)
        free_stiffness.setOption(PETSc.Mat.Option.HERMITIAN, True)
        free_mass.setOption(PETSc.Mat.Option.HERMITIAN, True)
        solver = _configure_solver(free_stiffness, free_mass, target, communicator)
        solver.solve()

        converged_reason = int(solver.getConvergedReason())
        converged_count = int(solver.getConverged())
        _require_converged(converged_reason, converged_count)

        eigenvalue, selected_vector, candidates, selected = _select_candidate(
            solver, free_stiffness, free_mass, target
        )
        initial_energy = _mass_energy(free_mass, selected_vector)
        if not math.isfinite(initial_energy) or initial_energy <= 0.0:
            raise RuntimeError("selected cavity eigenvector has invalid B-energy")
        selected_vector.scale(1.0 / math.sqrt(initial_energy))
        field = _scatter_to_field(selected_vector, space, free_owned)
        phase_global_dof, phase_reference = _fix_distributed_phase(field)

        # Mirror the normalized, phase-fixed owned coefficients back into the
        # reduced vector for the final independent algebraic audit.
        field_owned = field.x.array[free_owned]
        selected_vector.array[:] = field_owned
        final_energy, residual = _independent_field_audit(
            space, free_is, selected_vector, eigenvalue
        )
        if not math.isfinite(residual) or residual >= _PHYSICAL_RESIDUAL_LIMIT:
            raise RuntimeError(
                f"selected cavity eigenpair failed residual audit: {residual:.3e}"
            )
        analytic_overlap, component_fractions = _analytic_te101_metrics(
            field, final_energy, built.geometry.lengths_m
        )

        eigenfrequency = (
            math.sqrt(eigenvalue.real) * _SPEED_OF_LIGHT_M_PER_S / (2.0 * math.pi)
        )
        relative_error = abs(eigenfrequency - analytic_frequency) / analytic_frequency
        mesh_metadata = {
            "level": built.level,
            "lengths_m": built.geometry.lengths_m,
            "characteristic_length_m": built.geometry.characteristic_length_m,
            "face_names": built.geometry.face_names,
            "global_cell_count": built.global_cell_count,
            "global_dof_count": dof_count,
        }
        transform = solver.getST()
        ksp = transform.getKSP()
        solver_metadata = {
            "solver_type": solver.getType(),
            "problem_type": "ghep",
            "which_eigenpairs": "target_magnitude",
            "spectral_transform": transform.getType(),
            "linear_solver_type": ksp.getType(),
            "preconditioner_type": ksp.getPC().getType(),
            "factor_solver_type": ksp.getPC().getFactorSolverType(),
            "target": float(target),
            "requested_eigenpairs": _REQUESTED_EIGENPAIRS,
            "subspace_dimension": _SUBSPACE_DIMENSION,
            "tolerance": _SOLVER_TOLERANCE,
            "maximum_iterations": _MAX_ITERATIONS,
            "iteration_count": int(solver.getIterationNumber()),
            "converged_reason": converged_reason,
            "converged_count": converged_count,
            "selected_candidate": dict(selected),
            "candidates": tuple(candidates),
            "boundary_elimination": "free_dof_submatrix",
            "constrained_dof_count": constrained_count,
            "free_dof_count": int(free_is.getSize()),
            "global_dof_count": dof_count,
            "phase_reference_global_dof": phase_global_dof,
        }
        return CavityResult(
            eigenfrequency_hz=float(eigenfrequency),
            analytic_frequency_hz=float(analytic_frequency),
            relative_error=float(relative_error),
            eigenvalue=eigenvalue,
            residual=float(residual),
            dof_count=dof_count,
            field_energy=float(final_energy),
            analytic_mode_overlap=analytic_overlap,
            component_energy_fractions=component_fractions,
            phase_reference=phase_reference,
            phase_reference_global_dof=phase_global_dof,
            mesh_metadata=mesh_metadata,
            solver_metadata=solver_metadata,
            mesh=built,
            field=field,
        )
    finally:
        if selected_vector is not None:
            selected_vector.destroy()
        if solver is not None:
            solver.destroy()
        if free_mass is not None:
            free_mass.destroy()
        if free_stiffness is not None:
            free_stiffness.destroy()
        if free_is is not None:
            free_is.destroy()
        mass.destroy()
        stiffness.destroy()


def _finite_scalar(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        return None
    converted = float(value)
    return converted if math.isfinite(converted) else None


def _evaluate_cavity_gates(metrics: Mapping[str, Any]) -> CavityGateReport:
    """Evaluate every smoke gate without short-circuiting missing metrics."""
    decisions: dict[str, dict[str, Any]] = {}
    failures: list[str] = []

    def scalar_gate(
        name: str, operator: str, limit: float, predicate: Any
    ) -> None:
        observed = _finite_scalar(metrics.get(name))
        passed = observed is not None and bool(predicate(observed))
        decisions[name] = {
            "observed": metrics.get(name),
            "operator": operator,
            "limit": limit,
            "passed": passed,
        }
        if not passed:
            failures.append(name)

    scalar_gate(
        "coarse_frequency_relative_error",
        "finite_ge",
        0.0,
        lambda value: value >= 0.0,
    )
    scalar_gate(
        "fine_frequency_relative_error",
        "finite_ge_lt",
        0.02,
        lambda value: 0.0 <= value < 0.02,
    )
    scalar_gate(
        "fine_algebraic_residual", "lt", 1e-8, lambda value: 0.0 <= value < 1e-8
    )
    scalar_gate(
        "fine_b_energy",
        "abs(value-1)_lt",
        1e-10,
        lambda value: value > 0.0 and abs(value - 1.0) < 1e-10,
    )
    scalar_gate(
        "fine_te101_overlap", "gt", 0.95, lambda value: value > 0.95
    )
    scalar_gate(
        "fine_global_dof_count",
        "le",
        float(_MAX_DOF_COUNT),
        lambda value: value.is_integer() and 0 < value <= _MAX_DOF_COUNT,
    )
    scalar_gate(
        "serial_mpi_relative_difference",
        "lt",
        1e-8,
        lambda value: 0.0 <= value < 1e-8,
    )

    fine_error = _finite_scalar(metrics.get("fine_frequency_relative_error"))
    coarse_error = _finite_scalar(metrics.get("coarse_frequency_relative_error"))
    convergence_passed = (
        fine_error is not None
        and coarse_error is not None
        and fine_error < coarse_error
    )
    decisions["fine_error_lower_than_coarse"] = {
        "observed": {
            "fine": metrics.get("fine_frequency_relative_error"),
            "coarse": metrics.get("coarse_frequency_relative_error"),
        },
        "operator": "fine_lt_coarse",
        "limit": None,
        "passed": convergence_passed,
    }
    if not convergence_passed:
        failures.append("fine_error_lower_than_coarse")

    metadata_gates = {
        "mpi_size": metrics.get("mpi_size") == 2,
        "mpi_ranks": metrics.get("mpi_ranks") == [0, 1],
        "mpi_rank_consistent": metrics.get("mpi_rank_consistent") is True,
    }
    expected = {"mpi_size": 2, "mpi_ranks": [0, 1], "mpi_rank_consistent": True}
    for name, passed in metadata_gates.items():
        decisions[name] = {
            "observed": metrics.get(name),
            "operator": "eq",
            "limit": expected[name],
            "passed": passed,
        }
        if not passed:
            failures.append(name)

    return CavityGateReport(
        accepted=not failures,
        metrics=dict(metrics),
        decisions=decisions,
        failures=tuple(failures),
    )


def _probe_result(result: CavityResult, rank: int) -> dict[str, Any]:
    return {
        "rank": rank,
        "eigenfrequency_hz": result.eigenfrequency_hz,
        "analytic_frequency_hz": result.analytic_frequency_hz,
        "relative_error": result.relative_error,
        "eigenvalue_real": result.eigenvalue.real,
        "eigenvalue_imag": result.eigenvalue.imag,
        "residual": result.residual,
        "global_dof_count": result.dof_count,
        "global_cell_count": result.mesh_metadata["global_cell_count"],
        "constrained_dof_count": result.solver_metadata["constrained_dof_count"],
        "field_energy": result.field_energy,
        "analytic_mode_overlap": result.analytic_mode_overlap,
        "component_energy_fractions": dict(result.component_energy_fractions),
        "phase_reference_global_dof": result.phase_reference_global_dof,
    }


def _rank_records_consistent(records: list[Mapping[str, Any]]) -> bool:
    if not records:
        return False
    reference = records[0]
    exact_names = (
        "global_dof_count",
        "global_cell_count",
        "constrained_dof_count",
        "phase_reference_global_dof",
    )
    scalar_names = (
        "eigenfrequency_hz",
        "analytic_frequency_hz",
        "relative_error",
        "eigenvalue_real",
        "eigenvalue_imag",
        "residual",
        "field_energy",
        "analytic_mode_overlap",
    )
    for record in records[1:]:
        if any(record.get(name) != reference.get(name) for name in exact_names):
            return False
        for name in scalar_names:
            left = _finite_scalar(reference.get(name))
            right = _finite_scalar(record.get(name))
            if left is None or right is None or not math.isclose(
                left, right, rel_tol=1e-12, abs_tol=1e-14
            ):
                return False
        if record.get("component_energy_fractions") != reference.get(
            "component_energy_fractions"
        ):
            return False
    return True


def _mpi_probe_record(
    case: MaxwellCase,
    mesh_level: str,
    gathered: list[Mapping[str, Any]],
    communicator: Any,
    generator_identity: Mapping[str, Any],
) -> dict[str, Any]:
    ranks = [int(record.get("rank", -1)) for record in gathered]
    result = dict(gathered[0]) if gathered else {}
    result.pop("rank", None)
    return {
        "schema_version": 1,
        "probe": "maxwell-cavity-mpi",
        "case_id": case.case_id,
        "mesh_level": mesh_level,
        "size": communicator.size,
        "ranks": ranks,
        "rank_consistent": ranks == list(range(communicator.size))
        and _rank_records_consistent(gathered),
        "result": result,
        "mpi_library": MPI.Get_library_version().splitlines()[0],
        "petsc_version": ".".join(str(part) for part in PETSc.Sys.getVersion()),
        "slepc_version": ".".join(str(part) for part in SLEPc.Sys.getVersion()),
        "generator_source_identity": json.loads(
            canonical_json_bytes(generator_identity)
        ),
    }


def _validate_mpi_probe_record(
    record: Mapping[str, Any],
    *,
    expected_size: int,
    mesh_level: str,
    case_id: str | None = None,
    mpi_library: str | None = None,
    petsc_version: str | None = None,
    slepc_version: str | None = None,
    expected_generator_source_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate an untrusted rank-zero subprocess record."""
    try:
        if record.get("schema_version") != 1:
            raise ValueError("schema_version")
        if record.get("probe") != "maxwell-cavity-mpi":
            raise ValueError("probe name")
        observed_case = record.get("case_id")
        if not isinstance(observed_case, str) or not observed_case:
            raise ValueError("case_id")
        if case_id is not None and observed_case != case_id:
            raise ValueError("case_id")
        if record.get("mesh_level") != mesh_level:
            raise ValueError("mesh level")
        if record.get("size") != expected_size:
            raise ValueError("rank count")
        if record.get("ranks") != list(range(expected_size)):
            raise ValueError("rank inventory")
        if record.get("rank_consistent") is not True:
            raise ValueError("rank consistency")
        identities = (
            ("mpi_library", mpi_library, "MPI library identity"),
            ("petsc_version", petsc_version, "PETSc identity"),
            ("slepc_version", slepc_version, "SLEPc identity"),
        )
        for name, expected, error_label in identities:
            observed = record.get(name)
            if not isinstance(observed, str) or not observed:
                raise ValueError(error_label)
            if expected is not None and observed != expected:
                raise ValueError(error_label)
        observed_source = record.get("generator_source_identity")
        if (
            not isinstance(observed_source, Mapping)
            or observed_source.get("algorithm") != "sha256"
            or not isinstance(observed_source.get("aggregate_sha256"), str)
            or len(observed_source["aggregate_sha256"]) != 64
            or not isinstance(observed_source.get("files"), list)
        ):
            raise ValueError("generator source identity")
        if expected_generator_source_identity is not None and canonical_json_bytes(
            observed_source
        ) != canonical_json_bytes(expected_generator_source_identity):
            raise ValueError("generator source identity")
        result = record.get("result")
        if not isinstance(result, Mapping):
            raise ValueError("result object")
        required_scalars = (
            "eigenfrequency_hz",
            "analytic_frequency_hz",
            "relative_error",
            "eigenvalue_real",
            "eigenvalue_imag",
            "residual",
            "global_dof_count",
            "global_cell_count",
            "constrained_dof_count",
            "field_energy",
            "analytic_mode_overlap",
            "phase_reference_global_dof",
        )
        if any(_finite_scalar(result.get(name)) is None for name in required_scalars):
            raise ValueError("nonfinite or missing scalar")
        fractions = result.get("component_energy_fractions")
        if not isinstance(fractions, Mapping) or set(fractions) != {"x", "y", "z"}:
            raise ValueError("component energy fractions")
        if any(_finite_scalar(fractions.get(name)) is None for name in fractions):
            raise ValueError("nonfinite component energy fraction")
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError(f"invalid MPI probe record: {error}") from error
    return dict(record)


def _write_rank_zero_probe(
    path: Path,
    record: Mapping[str, Any],
    *,
    trusted_root: Path | None = None,
) -> None:
    """Create one strict JSON file atomically, never replacing any entry."""
    destination = Path(path) if Path(path).is_absolute() else Path.cwd() / Path(path)
    root = Path("/") if trusted_root is None else Path(trusted_root)
    encoded = (
        json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")
    with open_owned_directory(
        destination.parent,
        trusted_root=root,
        label="MPI probe parent",
    ) as parent:
        if parent.exists(destination.name):
            raise FileExistsError(f"refusing to overwrite MPI probe: {destination}")
        try:
            parent.write_new_atomic(destination.name, encoded)
        except FileExistsError as error:
            raise FileExistsError(
                f"refusing to overwrite MPI probe: {destination}"
            ) from error


def _locked_project_root() -> Path:
    return Path(__file__).resolve().parents[5]


def _locked_case_path() -> Path:
    return _locked_project_root() / "cases" / "3d_pec_cavity_te101.json"


def _require_singleton_world(operation: str) -> None:
    if MPI.COMM_WORLD.size != 1:
        raise RuntimeError(
            f"{operation} requires MPI.COMM_WORLD size 1; "
            f"observed {MPI.COMM_WORLD.size}"
        )


def _sanitized_mpi_environment() -> dict[str, str]:
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in _UNSAFE_PYTHON_ENVIRONMENT
    }
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONPATH"] = str(
        _locked_project_root() / "notes" / "07_photon_modes_waveguides_and_loss"
    )
    return environment


def _as_text(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def _close_process_pipes(process: subprocess.Popen[str]) -> None:
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            stream.close()


def _cleanup_process_only(process: subprocess.Popen[str]) -> None:
    """Boundedly reap one process without ever signalling a process group."""
    if process.poll() is None:
        process.terminate()
    try:
        process.communicate(timeout=_MPI_TERMINATION_GRACE_SECONDS)
        return
    except subprocess.TimeoutExpired:
        if process.poll() is None:
            process.kill()
    try:
        process.communicate(timeout=_MPI_TERMINATION_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        _close_process_pipes(process)
        process.wait(timeout=_MPI_TERMINATION_GRACE_SECONDS)


def _process_group_exists(process_group: int) -> bool:
    try:
        os.killpg(process_group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_for_process_group_exit(process_group: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while _process_group_exists(process_group):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)
    return True


def _signal_owned_process_group(process_group: int, requested: signal.Signals) -> None:
    try:
        os.killpg(process_group, requested)
    except ProcessLookupError:
        pass


def _cleanup_owned_process_group(
    process: subprocess.Popen[str], process_group: int
) -> tuple[str, str]:
    """TERM, verify, KILL if necessary, and boundedly reap one owned group."""
    stdout = ""
    stderr = ""
    _signal_owned_process_group(process_group, signal.SIGTERM)
    try:
        stdout, stderr = process.communicate(
            timeout=_MPI_TERMINATION_GRACE_SECONDS
        )
    except subprocess.TimeoutExpired as error:
        stdout = _as_text(error.output)
        stderr = _as_text(error.stderr)

    if _process_group_exists(process_group):
        _signal_owned_process_group(process_group, signal.SIGKILL)
    if process.poll() is None:
        try:
            stdout, stderr = process.communicate(
                timeout=_MPI_TERMINATION_GRACE_SECONDS
            )
        except subprocess.TimeoutExpired:
            _close_process_pipes(process)
            process.wait(timeout=_MPI_TERMINATION_GRACE_SECONDS)
    if not _wait_for_process_group_exit(
        process_group, _MPI_TERMINATION_GRACE_SECONDS
    ):
        raise RuntimeError(
            f"owned MPI process group {process_group} did not exit after SIGKILL"
        )
    return _as_text(stdout), _as_text(stderr)


def _confirm_owned_process_group(process: subprocess.Popen[str]) -> int | None:
    """Return PID-as-PGID only for the new session created by this Popen."""
    candidate = process.pid
    try:
        process_group = os.getpgid(candidate)
    except ProcessLookupError:
        if process.poll() is not None:
            return candidate if _process_group_exists(candidate) else None
        _cleanup_process_only(process)
        raise RuntimeError("could not confirm spawned subprocess ownership")
    if process_group != candidate:
        _cleanup_process_only(process)
        raise RuntimeError(
            "spawned subprocess does not own its session and process group"
        )
    try:
        session = os.getsid(candidate)
    except ProcessLookupError:
        if process.poll() is not None:
            return candidate if _process_group_exists(candidate) else None
        _cleanup_process_only(process)
        raise RuntimeError("could not confirm spawned subprocess ownership")
    if session != candidate:
        _cleanup_process_only(process)
        raise RuntimeError(
            "spawned subprocess does not own its session and process group"
        )
    return process_group


def _run_mpi_subprocess(
    command: list[str],
    *,
    cwd: Path,
    timeout_seconds: float = _MPI_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """Run one isolated MPI process group with bounded exact-group cleanup."""
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0.0:
        raise ValueError("MPI subprocess timeout must be finite and positive")
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=_sanitized_mpi_environment(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    process_group = _confirm_owned_process_group(process)
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except BaseException as error:
        stdout = ""
        stderr = ""
        try:
            if process_group is None:
                _cleanup_process_only(process)
                stdout, stderr = "", ""
            else:
                stdout, stderr = _cleanup_owned_process_group(
                    process, process_group
                )
        except BaseException as cleanup_error:
            error.add_note(f"owned subprocess cleanup failed: {cleanup_error}")
        if isinstance(error, subprocess.TimeoutExpired):
            raise RuntimeError(
                "two-rank MPI subprocess timed out after "
                f"{timeout_seconds:.3f}s (exit={process.returncode}); "
                f"stderr={stderr.strip()}"
            ) from error
        raise
    if process_group is not None and _process_group_exists(process_group):
        _cleanup_owned_process_group(process, process_group)
        raise RuntimeError("MPI launcher exited while its owned process group remained")
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _mpi_command() -> tuple[list[str], list[str]]:
    root = _locked_project_root()
    python = root / ".environments" / "maxwell-3d" / "bin" / "python"
    mpiexec = python.parent / "mpiexec"
    if Path(sys.executable).resolve() != python.resolve():
        raise RuntimeError(f"cavity convergence requires locked interpreter {python}")
    actual = [
        str(mpiexec),
        "-n",
        "2",
        str(python),
        "-m",
        "experiments.maxwell_solver.backends.dolfinx_3d",
        "--case",
        "cases/3d_pec_cavity_te101.json",
        "--mesh-level",
        "fine",
        "--json-output",
        "-",
    ]
    portable = [
        ".environments/maxwell-3d/bin/mpiexec",
        "-n",
        "2",
        ".environments/maxwell-3d/bin/python",
        *actual[4:],
    ]
    return actual, portable


def _convergence_metrics(
    coarse: CavityResult,
    fine: CavityResult,
    mpi_difference: float,
    mpi_audit: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "coarse_frequency_relative_error": coarse.relative_error,
        "fine_frequency_relative_error": fine.relative_error,
        "fine_algebraic_residual": fine.residual,
        "fine_b_energy": fine.field_energy,
        "fine_te101_overlap": fine.analytic_mode_overlap,
        "fine_global_dof_count": fine.dof_count,
        "serial_mpi_relative_difference": mpi_difference,
        "mpi_size": mpi_audit.get("size"),
        "mpi_ranks": mpi_audit.get("ranks"),
        "mpi_rank_consistent": mpi_audit.get("rank_consistent"),
    }


def converge_cavity(
    case: MaxwellCase,
    *,
    expected_generator_source_identity: Mapping[str, Any],
) -> CavityConvergence:
    """Run coarse/medium/fine serial solves and one real two-rank fine solve."""
    _require_singleton_world("cavity convergence")
    locked = load_case(_locked_case_path())
    if case.materialized_record() != locked.materialized_record():
        raise ValueError("cavity convergence requires the materialized locked case")
    source_identity = json.loads(
        canonical_json_bytes(expected_generator_source_identity)
    )
    with verified_generator_snapshot(_locked_project_root(), source_identity):
        return _converge_cavity_guarded(case, source_identity)


def _converge_cavity_guarded(
    case: MaxwellCase, source_identity: Mapping[str, Any]
) -> CavityConvergence:
    """Run the numerical work inside a verified source-snapshot boundary."""

    serial_results: dict[str, CavityResult] = {}
    serial_timings: dict[str, float] = {}
    for mesh_level in ("coarse", "medium", "fine"):
        started = time.perf_counter()
        serial_results[mesh_level] = solve_case(case, mesh_level, MPI.COMM_SELF)
        serial_timings[mesh_level] = time.perf_counter() - started
    coarse = serial_results["coarse"]
    medium = serial_results["medium"]
    fine = serial_results["fine"]

    actual_command, portable_command = _mpi_command()
    mpi_started = time.perf_counter()
    completed = _run_mpi_subprocess(
        actual_command,
        cwd=_locked_project_root(),
        timeout_seconds=_MPI_TIMEOUT_SECONDS,
    )
    mpi_wall_time = time.perf_counter() - mpi_started
    if completed.returncode != 0:
        raise RuntimeError(
            "two-rank fine cavity solve failed "
            f"(exit={completed.returncode}): {completed.stderr.strip()}"
        )
    try:
        raw_record = json.loads(
            completed.stdout,
            parse_constant=lambda token: (_ for _ in ()).throw(
                ValueError(f"non-standard JSON constant: {token}")
            ),
        )
    except (json.JSONDecodeError, ValueError) as error:
        raise RuntimeError(f"two-rank cavity output was not one JSON record: {error}") from error
    if not isinstance(raw_record, Mapping):
        raise RuntimeError("two-rank cavity output must be one JSON object")
    mpi_audit = _validate_mpi_probe_record(
        raw_record,
        expected_size=2,
        mesh_level="fine",
        case_id=case.case_id,
        mpi_library=MPI.Get_library_version().splitlines()[0],
        petsc_version=".".join(str(part) for part in PETSc.Sys.getVersion()),
        slepc_version=".".join(str(part) for part in SLEPc.Sys.getVersion()),
        expected_generator_source_identity=source_identity,
    )
    mpi_audit["command"] = portable_command
    mpi_audit["orchestration"] = {
        "timeout_seconds": _MPI_TIMEOUT_SECONDS,
        "start_new_session": True,
        "termination": "TERM exact process group; 10s grace; KILL exact process group",
        "python_no_user_site": True,
        "pythonpath": "notes/07_photon_modes_waveguides_and_loss",
        "unsafe_python_overrides_removed": sorted(_UNSAFE_PYTHON_ENVIRONMENT),
    }
    mpi_frequency = float(mpi_audit["result"]["eigenfrequency_hz"])
    mpi_difference = abs(fine.eigenfrequency_hz - mpi_frequency) / abs(
        fine.eigenfrequency_hz
    )
    metrics = _convergence_metrics(coarse, fine, mpi_difference, mpi_audit)
    report = _evaluate_cavity_gates(metrics)
    return CavityConvergence(
        coarse=coarse,
        medium=medium,
        fine=fine,
        serial_mpi_relative_difference=mpi_difference,
        serial_timings_seconds=serial_timings,
        mpi_wall_time_seconds=mpi_wall_time,
        mpi_audit=mpi_audit,
        metrics=report.metrics,
        decisions=report.decisions,
        failures=report.failures,
        accepted=report.accepted,
        materialized_case_json=canonical_json_bytes(
            case.materialized_record()
        ).decode("utf-8"),
        generator_source_sha256=source_identity["aggregate_sha256"],
        generator_source_files=tuple(
            (entry["path"], entry["sha256"])
            for entry in source_identity["files"]
        ),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument(
        "--mesh-level", required=True, choices=("coarse", "medium", "fine")
    )
    parser.add_argument("--json-output", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    communicator = MPI.COMM_WORLD
    if arguments.json_output != "-":
        output_path = Path(arguments.json_output)
        if output_path.exists() or output_path.is_symlink():
            raise FileExistsError(
                f"refusing to overwrite MPI probe: {output_path.absolute()}"
            )
    case = load_case(arguments.case)
    source_identity = generator_source_identity(_locked_project_root())
    with verified_generator_snapshot(_locked_project_root(), source_identity):
        result = solve_case(case, arguments.mesh_level, communicator)
        local = _probe_result(result, communicator.rank)
        gathered = communicator.gather(local, root=0)
        record = None
        if communicator.rank == 0:
            record = _mpi_probe_record(
                case,
                arguments.mesh_level,
                gathered,
                communicator,
                source_identity,
            )
            _validate_mpi_probe_record(
                record,
                expected_size=communicator.size,
                mesh_level=arguments.mesh_level,
                case_id=case.case_id,
                mpi_library=MPI.Get_library_version().splitlines()[0],
                petsc_version=".".join(
                    str(part) for part in PETSc.Sys.getVersion()
                ),
                slepc_version=".".join(
                    str(part) for part in SLEPc.Sys.getVersion()
                ),
                expected_generator_source_identity=source_identity,
            )
        verify_generator_source_identity(
            _locked_project_root(),
            source_identity,
            phase="before MPI probe output",
        )
        if communicator.rank == 0:
            if arguments.json_output == "-":
                print(
                    json.dumps(
                        record,
                        sort_keys=True,
                        separators=(",", ":"),
                        allow_nan=False,
                    )
                )
            else:
                _write_rank_zero_probe(Path(arguments.json_output), record)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
