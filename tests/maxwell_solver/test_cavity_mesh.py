"""Real Gmsh/DOLFINx mesh tests for the rectangular PEC cavity."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys

import basix.ufl
import numpy as np
import pytest
from dolfinx import fem
from dolfinx import mesh as dmesh
from mpi4py import MPI

from experiments.maxwell_solver.backends.cavity_mesh import build_cavity_mesh
from experiments.maxwell_solver.schema import CaseValidationError, load_case, validate_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.maxwell_3d


@pytest.fixture(scope="module")
def cavity_case():
    return load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")


@pytest.fixture(scope="module")
def cavity_meshes(cavity_case):
    return {
        level: build_cavity_mesh(cavity_case, level, MPI.COMM_SELF)
        for level in ("coarse", "medium", "fine")
    }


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


def test_mesh_levels_refine_and_can_be_built_repeatedly(
    cavity_case, cavity_meshes
) -> None:
    second = build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert (
        cavity_meshes["coarse"].global_cell_count
        < cavity_meshes["medium"].global_cell_count
    )
    assert (
        cavity_meshes["medium"].global_cell_count
        < cavity_meshes["fine"].global_cell_count
    )
    assert (
        second.global_cell_count == cavity_meshes["coarse"].global_cell_count
    )


def test_mesh_levels_have_locked_cells_facets_and_actual_dofs(
    cavity_meshes,
) -> None:
    expected = {
        "coarse": (3_712, 1_346, 5_351),
        "medium": (26_992, 5_048, 35_158),
        "fine": (122_222, 14_028, 152_366),
    }
    for level, built in cavity_meshes.items():
        element = basix.ufl.element(
            "N1curl",
            built.mesh.basix_cell(),
            1,
            dtype=built.mesh.geometry.x.dtype,
        )
        space = fem.functionspace(built.mesh, element)
        dof_count = (
            space.dofmap.index_map.size_global * space.dofmap.index_map_bs
        )
        assert (
            built.global_cell_count,
            len(built.facet_tags.indices),
            dof_count,
        ) == expected[level]


def _changed_record(cavity_case, change):
    raw = deepcopy(cavity_case.materialized_record())
    change(raw)
    return raw


@pytest.mark.parametrize(
    ("change", "schema_message", "mesh_message"),
    [
        (
            lambda raw: raw["solver"].update(
                {"target_mode": {"family": "TM", "indices": [1, 0, 1]}}
            ),
            "solver.target_mode.family",
            None,
        ),
        (
            lambda raw: raw["solver"].update(
                {"target_mode": {"family": "TE", "indices": [1, 1, 0]}}
            ),
            "solver.target_mode.indices",
            None,
        ),
        (
            lambda raw: raw["geometry"]["length_x"].update({"unit": "GHz"}),
            "geometry.length_x.unit",
            None,
        ),
        (
            lambda raw: raw["geometry"]["length_x"].update({"value": 29.0}),
            None,
            "locked dimensions",
        ),
        (
            lambda raw: raw["boundary_conditions"].update({"x_min": "pmc"}),
            "boundary_conditions.x_min",
            None,
        ),
        (
            lambda raw: raw["solver"].update({"element_family": "Lagrange"}),
            "solver.element_family",
            None,
        ),
        (
            lambda raw: raw["source"].update(
                {"target_mode": {"family": "TM", "indices": [9, 9, 9]}}
            ),
            "source.target_mode.family",
            None,
        ),
    ],
)
def test_locked_mesh_rejects_unsupported_case_variants(
    cavity_case, change, schema_message, mesh_message
) -> None:
    raw = _changed_record(cavity_case, change)
    if schema_message is not None:
        with pytest.raises(CaseValidationError, match=schema_message):
            validate_case(raw)
        return

    invalid_case = validate_case(raw)
    with pytest.raises(ValueError, match=mesh_message):
        build_cavity_mesh(invalid_case, "coarse", MPI.COMM_SELF)


class _FakeGmsh:
    def __init__(self, *, generation_error: bool = False, cleanup_error: bool = False):
        self.events: list[str] = []
        self.generation_error = generation_error
        self.cleanup_error = cleanup_error
        self.initialized = False
        self.terminal = 7.0
        self.lengths = (0.03, 0.019, 0.01)
        self.model = SimpleNamespace(
            add=self._add,
            remove=self._remove,
            occ=SimpleNamespace(
                addBox=self._add_box,
                synchronize=self._synchronize,
                getCenterOfMass=self._center_of_mass,
            ),
            mesh=SimpleNamespace(generate=self._generate),
            getBoundary=self._boundary,
            addPhysicalGroup=self._physical_group,
            setPhysicalName=self._physical_name,
        )
        self.option = SimpleNamespace(
            getNumber=self._get_option,
            setNumber=self._option,
        )

    def isInitialized(self):
        return self.initialized

    def initialize(self):
        self.events.append("initialize")
        self.initialized = True

    def finalize(self):
        self.events.append("finalize")
        self.initialized = False

    def _add(self, _name):
        self.events.append("add")

    def _remove(self):
        self.events.append("remove")
        if self.cleanup_error:
            raise RuntimeError("simulated cleanup failure")

    def _add_box(self, _x, _y, _z, *lengths):
        self.events.append("add_box")
        self.lengths = lengths
        return 1

    def _synchronize(self):
        self.events.append("synchronize")

    def _center_of_mass(self, _dimension, surface):
        x, y, z = self.lengths
        return {
            1: (0.0, y / 2, z / 2),
            2: (x, y / 2, z / 2),
            3: (x / 2, 0.0, z / 2),
            4: (x / 2, y, z / 2),
            5: (x / 2, y / 2, 0.0),
            6: (x / 2, y / 2, z),
        }[surface]

    def _boundary(self, _entities, **_kwargs):
        return [(2, tag) for tag in range(1, 7)]

    def _physical_group(self, _dimension, _tags, _physical_tag):
        self.events.append("physical_group")

    def _physical_name(self, _dimension, _tag, _name):
        self.events.append("physical_name")

    def _option(self, _name, _value):
        self.events.append("option")
        if _name == "General.Terminal":
            self.terminal = _value

    def _get_option(self, name):
        assert name == "General.Terminal"
        return self.terminal

    def _generate(self, _dimension):
        self.events.append("generate")
        if self.generation_error:
            raise RuntimeError("simulated generation failure")


class _FakeMeshIo:
    def __init__(self):
        self.import_calls = 0

    def model_to_mesh(self, _model, _communicator, **_kwargs):
        self.import_calls += 1
        tags = SimpleNamespace(values=np.array([1]), find=lambda _tag: np.array([0]))
        mesh = SimpleNamespace(
            topology=SimpleNamespace(
                index_map=lambda _dimension: SimpleNamespace(size_global=1)
            )
        )
        return SimpleNamespace(mesh=mesh, cell_tags=tags, facet_tags=tags)


class _ReplayCommunicator:
    def __init__(self, rank: int, shared: dict[str, object]):
        self.rank = rank
        self.size = 2
        self.shared = shared

    def bcast(self, value, root):
        assert root == 0
        if self.rank == 0:
            self.shared["broadcast"] = value
        return self.shared.get("broadcast")


class _FailingBroadcastCommunicator:
    rank = 0

    def bcast(self, _value, root):
        assert root == 0
        raise RuntimeError("simulated broadcast failure")


def _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io) -> None:
    monkeypatch.setitem(sys.modules, "gmsh", fake_gmsh)
    import dolfinx.io

    monkeypatch.setattr(dolfinx.io, "gmsh", fake_mesh_io)


def test_generation_failure_releases_owned_model_and_runtime(
    cavity_case, monkeypatch
) -> None:
    fake_gmsh = _FakeGmsh(generation_error=True)
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)

    with pytest.raises(RuntimeError, match="simulated generation failure"):
        build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert fake_mesh_io.import_calls == 0
    assert fake_gmsh.events[-2:] == ["remove", "finalize"]


def test_cleanup_failure_still_finalizes_owned_runtime(cavity_case, monkeypatch) -> None:
    fake_gmsh = _FakeGmsh(cleanup_error=True)
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)

    with pytest.raises(RuntimeError, match="simulated cleanup failure"):
        build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert fake_mesh_io.import_calls == 1
    assert fake_gmsh.events[-2:] == ["remove", "finalize"]


def test_primary_generation_failure_is_not_masked_by_cleanup_failure(
    cavity_case, monkeypatch
) -> None:
    fake_gmsh = _FakeGmsh(generation_error=True, cleanup_error=True)
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)

    with pytest.raises(RuntimeError, match="simulated generation failure") as error:
        build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert isinstance(error.value.__cause__, RuntimeError)
    assert str(error.value.__cause__) == "simulated generation failure"
    assert fake_gmsh.events[-2:] == ["remove", "finalize"]


def test_preexisting_gmsh_runtime_is_preserved_and_terminal_restored(
    cavity_case, monkeypatch
) -> None:
    fake_gmsh = _FakeGmsh()
    fake_gmsh.initialized = True
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)

    build_cavity_mesh(cavity_case, "coarse", MPI.COMM_SELF)

    assert fake_gmsh.initialized is True
    assert fake_gmsh.terminal == 7.0
    assert "finalize" not in fake_gmsh.events


def test_pre_import_broadcast_failure_releases_owned_gmsh_resources(
    cavity_case, monkeypatch
) -> None:
    fake_gmsh = _FakeGmsh()
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)

    with pytest.raises(RuntimeError, match="simulated broadcast failure"):
        build_cavity_mesh(cavity_case, "coarse", _FailingBroadcastCommunicator())

    assert fake_mesh_io.import_calls == 0
    assert fake_gmsh.events[-2:] == ["remove", "finalize"]


def test_root_generation_failure_reaches_peer_before_mesh_import(
    cavity_case, monkeypatch
) -> None:
    fake_gmsh = _FakeGmsh(generation_error=True)
    fake_mesh_io = _FakeMeshIo()
    _fake_mesh_dependencies(monkeypatch, fake_gmsh, fake_mesh_io)
    shared: dict[str, object] = {}

    with pytest.raises(RuntimeError, match="simulated generation failure"):
        build_cavity_mesh(cavity_case, "coarse", _ReplayCommunicator(0, shared))
    with pytest.raises(RuntimeError, match="simulated generation failure"):
        build_cavity_mesh(cavity_case, "coarse", _ReplayCommunicator(1, shared))

    assert fake_mesh_io.import_calls == 0
