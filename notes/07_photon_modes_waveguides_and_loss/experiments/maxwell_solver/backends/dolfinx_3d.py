"""Complex H(curl) eigensolver for the locked rectangular PEC cavity."""

from __future__ import annotations

from dataclasses import dataclass
import math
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
from .cavity_mesh import CavityMesh, build_cavity_mesh
from .cavity_reference import cavity_frequency


_SPEED_OF_LIGHT_M_PER_S = 299_792_458.0
_MAX_DOF_COUNT = 250_000
_REQUESTED_EIGENPAIRS = 8
_SUBSPACE_DIMENSION = 24
_SOLVER_TOLERANCE = 1e-11
_MAX_ITERATIONS = 500
_PHYSICAL_RESIDUAL_LIMIT = 1e-8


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
    phase_reference: complex
    phase_reference_global_dof: int
    mesh_metadata: Mapping[str, Any]
    solver_metadata: Mapping[str, Any]
    mesh: CavityMesh
    field: Any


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
