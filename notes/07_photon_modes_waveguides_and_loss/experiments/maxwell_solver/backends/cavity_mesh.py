"""Gmsh/DOLFINx mesh construction for the locked rectangular PEC cavity."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping

import numpy as np

from ..model import MaxwellCase, Quantity


_FACE_NAMES = ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max")
_PEC_TAG = 1
_VOLUME_TAG = 1


@dataclass(frozen=True)
class CavityGeometry:
    """SI geometry and face naming retained with a generated cavity mesh."""

    lengths_m: tuple[float, float, float]
    characteristic_length_m: float
    face_names: tuple[str, str, str, str, str, str] = _FACE_NAMES


@dataclass(frozen=True)
class CavityMesh:
    """Distributed mesh and physical tags for a PEC cavity level."""

    mesh: Any
    cell_tags: Any
    facet_tags: Any
    pec_facets: np.ndarray
    geometry: CavityGeometry
    level: str
    global_cell_count: int


def _quantity_to_si(value: object, path: str) -> float:
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must be a quantity object")
    try:
        quantity = Quantity(float(value["value"]), str(value["unit"]))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{path} must contain numeric value and unit") from error
    result = quantity.to_si()
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{path} must be positive")
    return result


def _parameters(case: MaxwellCase, level: str) -> tuple[CavityGeometry, float]:
    if case.analysis_type != "cavity_eigenmode_3d":
        raise ValueError("cavity mesh requires cavity_eigenmode_3d analysis")
    if case.geometry.get("kind") != "rectangular_pec_cavity":
        raise ValueError("cavity mesh requires rectangular_pec_cavity geometry")
    lengths = tuple(
        _quantity_to_si(case.geometry.get(name), f"geometry.{name}")
        for name in ("length_x", "length_y", "length_z")
    )
    if case.materials.get("medium") != "vacuum":
        raise ValueError("cavity mesh requires a vacuum medium")
    for name in ("relative_permittivity", "relative_permeability"):
        if _quantity_to_si(case.materials.get(name), f"materials.{name}") != 1.0:
            raise ValueError(f"cavity mesh requires {name} equal to one")
    if set(case.boundary_conditions) != set(_FACE_NAMES) or any(
        case.boundary_conditions[name] != "pec" for name in _FACE_NAMES
    ):
        raise ValueError("cavity mesh requires PEC on all six named faces")
    if case.solver.get("element_family") != "N1curl" or case.solver.get(
        "element_order"
    ) != 1:
        raise ValueError("cavity mesh requires first-kind Nedelec order one")
    mesh_levels = case.solver.get("mesh_levels")
    if not isinstance(mesh_levels, Mapping) or level not in mesh_levels:
        raise ValueError(f"unknown cavity mesh level: {level}")
    entry = mesh_levels[level]
    if not isinstance(entry, Mapping):
        raise ValueError(f"solver.mesh_levels.{level} must be an object")
    characteristic_length = _quantity_to_si(
        entry.get("characteristic_length"),
        f"solver.mesh_levels.{level}.characteristic_length",
    )
    return CavityGeometry(lengths, characteristic_length), characteristic_length


def _surface_tags_by_face(
    gmsh: Any, volume: int, lengths: tuple[float, ...]
) -> list[int]:
    surfaces = gmsh.model.getBoundary(
        [(3, volume)], combined=False, oriented=False, recursive=False
    )
    classified: dict[str, int] = {}
    tolerance = max(lengths) * 1e-10
    for dimension, surface in surfaces:
        if dimension != 2:
            continue
        centre = gmsh.model.occ.getCenterOfMass(dimension, surface)
        for axis, (lower_name, upper_name) in enumerate(
            (("x_min", "x_max"), ("y_min", "y_max"), ("z_min", "z_max"))
        ):
            if abs(centre[axis]) <= tolerance:
                classified[lower_name] = surface
            if abs(centre[axis] - lengths[axis]) <= tolerance:
                classified[upper_name] = surface
    if set(classified) != set(_FACE_NAMES):
        raise RuntimeError("Gmsh did not return all six rectangular cavity surfaces")
    return [classified[name] for name in _FACE_NAMES]


def build_cavity_mesh(case: MaxwellCase, level: str, communicator: Any) -> CavityMesh:
    """Create and distribute one explicitly tagged tetrahedral PEC mesh.

    Gmsh model creation is limited to rank zero.  The supported DOLFINx 0.11
    ``dolfinx.io.gmsh.model_to_mesh`` importer performs the distribution.
    """
    geometry, characteristic_length = _parameters(case, level)

    import gmsh
    from dolfinx.io import gmsh as gmshio

    initialized_here = False
    if communicator.rank == 0:
        initialized_here = not gmsh.isInitialized()
        if initialized_here:
            gmsh.initialize()
        gmsh.model.add(f"{case.case_id}-{level}")
        volume = gmsh.model.occ.addBox(0.0, 0.0, 0.0, *geometry.lengths_m)
        gmsh.model.occ.synchronize()
        surface_tags = _surface_tags_by_face(gmsh, volume, geometry.lengths_m)
        gmsh.model.addPhysicalGroup(3, [volume], _VOLUME_TAG)
        gmsh.model.setPhysicalName(3, _VOLUME_TAG, "cavity_volume")
        gmsh.model.addPhysicalGroup(2, surface_tags, _PEC_TAG)
        gmsh.model.setPhysicalName(2, _PEC_TAG, "pec_walls")
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", characteristic_length)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", characteristic_length)
        gmsh.model.mesh.generate(3)

    try:
        mesh_data = gmshio.model_to_mesh(gmsh.model, communicator, rank=0, gdim=3)
    finally:
        if communicator.rank == 0:
            gmsh.model.remove()
            if initialized_here:
                gmsh.finalize()

    if mesh_data.cell_tags is None or mesh_data.facet_tags is None:
        raise RuntimeError("Gmsh import did not retain cavity physical tags")
    pec_facets = mesh_data.facet_tags.find(_PEC_TAG)
    global_cell_count = mesh_data.mesh.topology.index_map(3).size_global
    return CavityMesh(
        mesh=mesh_data.mesh,
        cell_tags=mesh_data.cell_tags,
        facet_tags=mesh_data.facet_tags,
        pec_facets=pec_facets,
        geometry=geometry,
        level=level,
        global_cell_count=global_cell_count,
    )
