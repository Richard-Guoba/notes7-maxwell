"""Real Gmsh/DOLFINx mesh tests for the rectangular PEC cavity."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from dolfinx import mesh as dmesh
from mpi4py import MPI

from experiments.maxwell_solver.backends.cavity_mesh import build_cavity_mesh
from experiments.maxwell_solver.schema import load_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.maxwell_3d


@pytest.fixture(scope="module")
def cavity_case():
    return load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")


def _facet_centres(built):
    mesh = built.mesh
    facet_indices = built.facet_tags.indices
    geometry_dofs = dmesh.entities_to_geometry(
        mesh,
        mesh.topology.dim - 1, facet_indices, permute=False
    )
    return facet_indices, mesh.geometry.x[geometry_dofs].mean(axis=1)


def test_all_six_geometric_faces_are_present_and_pec(cavity_case) -> None:
    built = build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)
    facets, centres = _facet_centres(built)
    lengths = built.geometry.lengths_m

    assert set(np.unique(built.cell_tags.values)) == {1}
    assert set(np.unique(built.facet_tags.values)) == {1}
    assert set(built.pec_facets) == set(facets)
    assert built.global_cell_count > 0
    assert built.geometry.face_names == (
        "x_min", "x_max", "y_min", "y_max", "z_min", "z_max"
    )
    face_coordinates = (
        (0, 0.0),
        (0, lengths[0]),
        (1, 0.0),
        (1, lengths[1]),
        (2, 0.0),
        (2, lengths[2]),
    )
    for axis, coordinate in face_coordinates:
        face_facets = facets[np.isclose(centres[:, axis], coordinate, atol=1e-12)]
        assert len(face_facets) > 0
        assert set(built.facet_tags.values[np.isin(facets, face_facets)]) == {1}


def test_mesh_levels_refine_and_can_be_built_repeatedly(cavity_case) -> None:
    first = {
        level: build_cavity_mesh(cavity_case, level, MPI.COMM_SELF)
        for level in ("coarse", "medium", "fine")
    }
    second = build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert first["coarse"].global_cell_count < first["medium"].global_cell_count
    assert first["medium"].global_cell_count < first["fine"].global_cell_count
    assert second.global_cell_count == first["coarse"].global_cell_count
