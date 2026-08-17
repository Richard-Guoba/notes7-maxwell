"""Real DOLFINx/SLEPc tests for the locked PEC-cavity eigensolver."""

from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import basix.ufl
from dolfinx import fem
from dolfinx.fem import petsc as fem_petsc
from mpi4py import MPI
import numpy as np
from petsc4py import PETSc
import pytest
import ufl

from experiments.maxwell_solver.backends.cavity_mesh import build_cavity_mesh
from experiments.maxwell_solver.backends.dolfinx_3d import solve_case
from experiments.maxwell_solver.schema import load_case, validate_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.maxwell_3d


@pytest.fixture(scope="module")
def cavity_case():
    return load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")


@pytest.fixture(scope="module")
def coarse_result(cavity_case):
    return solve_case(cavity_case, "coarse", MPI.COMM_SELF)


@pytest.fixture(scope="module")
def medium_result(cavity_case):
    return solve_case(cavity_case, "medium", MPI.COMM_SELF)


def _independent_energy(field) -> float:
    local = fem.assemble_scalar(fem.form(ufl.inner(field, field) * ufl.dx))
    return float(field.function_space.mesh.comm.allreduce(local, op=MPI.SUM).real)


def _free_owned_dofs(result) -> np.ndarray:
    space = result.field.function_space
    index_map = space.dofmap.index_map
    owned_count = index_map.size_local * space.dofmap.index_map_bs
    constrained = fem.locate_dofs_topological(
        space, result.mesh.mesh.topology.dim - 1, result.mesh.pec_facets
    )
    free = np.ones(owned_count, dtype=bool)
    free[constrained[constrained < owned_count]] = False
    return np.flatnonzero(free)


def _independent_residual(result) -> float:
    """Reassemble both unconstrained operators and test only free rows."""
    space = result.field.function_space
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

    vector = result.field.x.petsc_vec
    ax = vector.duplicate()
    bx = vector.duplicate()
    remainder = vector.duplicate()
    stiffness.mult(vector, ax)
    mass.mult(vector, bx)
    ax.copy(remainder)
    remainder.axpy(-result.eigenvalue, bx)

    free = _free_owned_dofs(result)
    local_residual_sq = float(
        np.vdot(remainder.array_r[free], remainder.array_r[free]).real
    )
    local_ax_sq = float(np.vdot(ax.array_r[free], ax.array_r[free]).real)
    local_bx_sq = float(np.vdot(bx.array_r[free], bx.array_r[free]).real)
    comm = space.mesh.comm
    residual_norm = math.sqrt(comm.allreduce(local_residual_sq, op=MPI.SUM))
    denominator = math.sqrt(comm.allreduce(local_ax_sq, op=MPI.SUM)) + abs(
        result.eigenvalue
    ) * math.sqrt(comm.allreduce(local_bx_sq, op=MPI.SUM))

    remainder.destroy()
    bx.destroy()
    ax.destroy()
    mass.destroy()
    stiffness.destroy()
    return residual_norm / denominator


def _global_phase_reference(result) -> tuple[int, complex]:
    space = result.field.function_space
    index_map = space.dofmap.index_map
    block_size = space.dofmap.index_map_bs
    assert block_size == 1
    owned_count = index_map.size_local
    first_global = index_map.local_range[0]
    owned = result.field.x.array[:owned_count]
    local_index = min(
        range(owned_count), key=lambda index: (-abs(owned[index]), first_global + index)
    )
    local = (
        float(abs(owned[local_index])),
        first_global + local_index,
        owned[local_index],
    )
    candidates = space.mesh.comm.allgather(local)
    _, global_index, value = min(candidates, key=lambda item: (-item[0], item[1]))
    return int(global_index), complex(value)


def test_cavity_coarse_mode_is_finite_and_physical(coarse_result) -> None:
    assert np.isfinite(coarse_result.eigenfrequency_hz)
    assert coarse_result.eigenfrequency_hz > 0.0
    assert np.isfinite(coarse_result.eigenvalue)
    assert coarse_result.eigenvalue.real > 0.0
    assert abs(coarse_result.eigenvalue.imag) < 1e-10 * coarse_result.eigenvalue.real
    assert coarse_result.field_energy > 0.0
    assert coarse_result.residual < 1e-8
    assert coarse_result.dof_count < 250_000


def test_medium_targets_te101_more_accurately(coarse_result, medium_result) -> None:
    assert medium_result.relative_error < 0.05
    assert medium_result.relative_error < coarse_result.relative_error
    accepted = [
        candidate
        for candidate in medium_result.solver_metadata["candidates"]
        if candidate["accepted"]
    ]
    selected = medium_result.solver_metadata["selected_candidate"]
    assert accepted
    assert selected["target_distance"] == pytest.approx(
        min(candidate["target_distance"] for candidate in accepted)
    )


def test_returned_field_has_unit_distributed_b_energy(coarse_result) -> None:
    independent_energy = _independent_energy(coarse_result.field)

    assert independent_energy == pytest.approx(1.0, rel=1e-11, abs=1e-12)
    assert coarse_result.field_energy == pytest.approx(
        independent_energy, rel=1e-12, abs=1e-12
    )


def test_returned_residual_matches_independent_free_space_residual(
    coarse_result,
) -> None:
    independent = _independent_residual(coarse_result)

    assert independent < 1e-8
    assert coarse_result.residual == pytest.approx(independent, rel=1e-9, abs=1e-14)


def test_all_pec_tangential_dofs_are_zero(coarse_result) -> None:
    space = coarse_result.field.function_space
    constrained = fem.locate_dofs_topological(
        space, coarse_result.mesh.mesh.topology.dim - 1, coarse_result.mesh.pec_facets
    )

    assert len(constrained) > 0
    assert np.count_nonzero(coarse_result.field.x.array[constrained]) == 0
    assert coarse_result.solver_metadata["constrained_dof_count"] > 0


def test_phase_is_fixed_at_deterministic_global_largest_dof(coarse_result) -> None:
    global_index, value = _global_phase_reference(coarse_result)

    assert coarse_result.phase_reference_global_dof == global_index
    assert coarse_result.phase_reference == pytest.approx(value)
    assert coarse_result.phase_reference.real > 0.0
    assert coarse_result.phase_reference.imag == pytest.approx(0.0, abs=1e-12)


def test_result_records_mesh_and_exact_slepc_configuration(coarse_result) -> None:
    metadata = coarse_result.solver_metadata

    assert coarse_result.mesh_metadata["level"] == "coarse"
    assert coarse_result.mesh_metadata["global_cell_count"] > 0
    assert coarse_result.mesh_metadata["global_dof_count"] == coarse_result.dof_count
    assert metadata["solver_type"] == "krylovschur"
    assert metadata["problem_type"] == "ghep"
    assert metadata["which_eigenpairs"] == "target_magnitude"
    assert metadata["spectral_transform"] == "sinvert"
    assert metadata["target"] > 0.0
    assert metadata["tolerance"] <= 1e-10
    assert metadata["iteration_count"] > 0
    assert metadata["converged_count"] >= 1


def test_actual_fine_n1curl_dof_count_stays_below_cap(cavity_case) -> None:
    built = build_cavity_mesh(cavity_case, "fine", MPI.COMM_SELF)
    element = basix.ufl.element(
        "N1curl", built.mesh.basix_cell(), 1, dtype=built.mesh.geometry.x.dtype
    )
    space = fem.functionspace(built.mesh, element)
    actual_global_dofs = space.dofmap.index_map.size_global * space.dofmap.index_map_bs

    assert actual_global_dofs == 160_756
    assert actual_global_dofs < 250_000


def test_unsupported_case_and_mesh_level_fail_explicitly(cavity_case) -> None:
    raw = deepcopy(cavity_case.materialized_record())
    raw["solver"]["element_order"] = 2
    unsupported = validate_case(raw)

    with pytest.raises(ValueError, match="Nedelec order one"):
        solve_case(unsupported, "coarse", MPI.COMM_SELF)
    with pytest.raises(ValueError, match="unknown cavity mesh level"):
        solve_case(cavity_case, "missing", MPI.COMM_SELF)


def test_repeated_coarse_solve_has_same_target_and_phase(cavity_case, coarse_result) -> None:
    repeated = solve_case(cavity_case, "coarse", MPI.COMM_SELF)

    assert repeated.eigenfrequency_hz == pytest.approx(
        coarse_result.eigenfrequency_hz, rel=1e-12
    )
    assert (
        repeated.phase_reference_global_dof
        == coarse_result.phase_reference_global_dof
    )
    assert repeated.phase_reference.real > 0.0
    assert repeated.phase_reference.imag == pytest.approx(0.0, abs=1e-12)
    assert repeated.field.x.array == pytest.approx(
        coarse_result.field.x.array, rel=1e-9
    )
