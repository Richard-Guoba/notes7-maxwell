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
_LENGTH_UNITS = frozenset({"m", "mm", "um", "nm"})
_LOCKED_LENGTHS_M = (0.030, 0.020, 0.010)
_LOCKED_TARGET_MODE = {"family": "TE", "indices": [1, 0, 1]}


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


def _quantity_to_si(
    value: object, path: str, *, allowed_units: frozenset[str] | None = None
) -> float:
    if not isinstance(value, Mapping):
        raise ValueError(f"{path} must be a quantity object")
    if allowed_units is not None and value.get("unit") not in allowed_units:
        units = ", ".join(sorted(allowed_units))
        raise ValueError(f"{path} must use a length unit ({units})")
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
        _quantity_to_si(
            case.geometry.get(name), f"geometry.{name}", allowed_units=_LENGTH_UNITS
        )
        for name in ("length_x", "length_y", "length_z")
    )
    if any(
        not math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-15)
        for actual, expected in zip(lengths, _LOCKED_LENGTHS_M, strict=True)
    ):
        raise ValueError("cavity mesh requires the locked dimensions 30/20/10 mm")
    if case.materials.get("medium") != "vacuum":
        raise ValueError("cavity mesh requires a vacuum medium")
    for name in ("relative_permittivity", "relative_permeability"):
        value = case.materials.get(name)
        if not isinstance(value, Mapping) or value.get("unit") != "1":
            raise ValueError(f"materials.{name} must use dimensionless unit 1")
        if _quantity_to_si(value, f"materials.{name}") != 1.0:
            raise ValueError(f"cavity mesh requires {name} equal to one")
    if set(case.boundary_conditions) != set(_FACE_NAMES) or any(
        case.boundary_conditions[name] != "pec" for name in _FACE_NAMES
    ):
        raise ValueError("cavity mesh requires PEC on all six named faces")
    if case.solver.get("element_family") != "N1curl" or case.solver.get(
        "element_order"
    ) != 1:
        raise ValueError("cavity mesh requires first-kind Nedelec order one")
    solver_target = case.solver.get("target_mode")
    source_target = case.source.get("target_mode")
    if (
        solver_target != _LOCKED_TARGET_MODE
        or source_target != _LOCKED_TARGET_MODE
        or source_target != solver_target
    ):
        raise ValueError(
            "cavity mesh requires matching solver and source TE101 target modes"
        )
    mesh_levels = case.solver.get("mesh_levels")
    if not isinstance(mesh_levels, Mapping) or level not in mesh_levels:
        raise ValueError(f"unknown cavity mesh level: {level}")
    entry = mesh_levels[level]
    if not isinstance(entry, Mapping):
        raise ValueError(f"solver.mesh_levels.{level} must be an object")
    characteristic_length = _quantity_to_si(
        entry.get("characteristic_length"),
        f"solver.mesh_levels.{level}.characteristic_length",
        allowed_units=_LENGTH_UNITS,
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


def _mesh_dependencies() -> tuple[Any, Any]:
    """Load optional 3D dependencies only after case validation succeeds."""
    import gmsh
    from dolfinx.io import gmsh as gmshio

    return gmsh, gmshio


@dataclass
class _GmshLifecycle:
    """Track only the Gmsh model/runtime this call owns on rank zero."""

    gmsh: Any
    initialized_here: bool = False
    model_created: bool = False
    previous_terminal: float | None = None
    closed: bool = False

    def prepare(
        self, case: MaxwellCase, level: str, geometry: CavityGeometry
    ) -> None:
        self.initialized_here = not self.gmsh.isInitialized()
        if self.initialized_here:
            self.gmsh.initialize()
        else:
            self.previous_terminal = self.gmsh.option.getNumber("General.Terminal")
        self.gmsh.model.add(f"{case.case_id}-{level}")
        self.model_created = True
        volume = self.gmsh.model.occ.addBox(0.0, 0.0, 0.0, *geometry.lengths_m)
        self.gmsh.model.occ.synchronize()
        surface_tags = _surface_tags_by_face(self.gmsh, volume, geometry.lengths_m)
        self.gmsh.model.addPhysicalGroup(3, [volume], _VOLUME_TAG)
        self.gmsh.model.setPhysicalName(3, _VOLUME_TAG, "cavity_volume")
        self.gmsh.model.addPhysicalGroup(2, surface_tags, _PEC_TAG)
        self.gmsh.model.setPhysicalName(2, _PEC_TAG, "pec_walls")
        self.gmsh.option.setNumber("General.Terminal", 0)
        self.gmsh.option.setNumber(
            "Mesh.CharacteristicLengthMin", geometry.characteristic_length_m
        )
        self.gmsh.option.setNumber(
            "Mesh.CharacteristicLengthMax", geometry.characteristic_length_m
        )
        self.gmsh.model.mesh.generate(3)

    def close(self) -> BaseException | None:
        """Release owned resources, retaining the first cleanup failure."""
        if self.closed:
            return None
        cleanup_error: BaseException | None = None
        try:
            if self.model_created:
                try:
                    self.gmsh.model.remove()
                except BaseException as error:
                    cleanup_error = error
            if self.previous_terminal is not None:
                try:
                    self.gmsh.option.setNumber(
                        "General.Terminal", self.previous_terminal
                    )
                except BaseException as error:
                    if cleanup_error is None:
                        cleanup_error = error
            if self.initialized_here:
                try:
                    self.gmsh.finalize()
                except BaseException as error:
                    if cleanup_error is None:
                        cleanup_error = error
        finally:
            self.closed = True
        return cleanup_error


def _error_payload(
    error: BaseException | None, phase: str
) -> tuple[str, str, str] | None:
    if error is None:
        return None
    return phase, type(error).__name__, str(error)


def _raise_distributed_error(
    payload: tuple[str, str, str], local_error: BaseException | None
) -> None:
    phase, error_type, message = payload
    raise RuntimeError(
        f"rank-zero Gmsh {phase} failure ({error_type}): {message}"
    ) from local_error


def build_cavity_mesh(case: MaxwellCase, level: str, communicator: Any) -> CavityMesh:
    """Create and distribute one explicitly tagged tetrahedral PEC mesh.

    Gmsh model creation is limited to rank zero.  The supported DOLFINx 0.11
    ``dolfinx.io.gmsh.model_to_mesh`` importer performs the distribution.
    """
    geometry, _ = _parameters(case, level)

    gmsh, gmshio = _mesh_dependencies()
    lifecycle: _GmshLifecycle | None = None
    preparation_error: BaseException | None = None
    if communicator.rank == 0:
        lifecycle = _GmshLifecycle(gmsh)
        try:
            lifecycle.prepare(case, level, geometry)
        except BaseException as error:
            preparation_error = error
            lifecycle.close()

    import_error: BaseException | None = None
    cleanup_error: BaseException | None = None
    try:
        preparation_payload = communicator.bcast(
            _error_payload(preparation_error, "preparation"), root=0
        )
        if preparation_payload is not None:
            _raise_distributed_error(preparation_payload, preparation_error)
        try:
            mesh_data = gmshio.model_to_mesh(
                gmsh.model, communicator, rank=0, gdim=3
            )
        except BaseException as error:
            import_error = error
    finally:
        if lifecycle is not None:
            cleanup_error = lifecycle.close()

    completion_error = import_error if import_error is not None else cleanup_error
    completion_phase = "import" if import_error is not None else "cleanup"
    completion_payload = communicator.bcast(
        _error_payload(completion_error, completion_phase), root=0
    )
    if completion_payload is not None:
        _raise_distributed_error(completion_payload, completion_error)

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
