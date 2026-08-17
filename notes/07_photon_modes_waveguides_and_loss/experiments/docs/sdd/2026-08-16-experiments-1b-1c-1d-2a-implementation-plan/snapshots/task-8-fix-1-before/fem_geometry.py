"""Validated two-dimensional waveguide shapes and named-material FEM meshes."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
import stat
from typing import Mapping, Sequence

import numpy as np
import skfem
from shapely import affinity
from shapely.geometry import Polygon, box

from experiments.common.paths import NOTES_ROOT, require_within_notes


@dataclass(frozen=True)
class MeshBuild:
    mesh_path: Path
    mesh: skfem.MeshTri
    epsilon_basis: skfem.Basis
    epsilon_r: np.ndarray
    triangle_count: int
    material_cells: dict[str, int]
    bounds_um: tuple[float, float, float, float]


def _positive(value: float, label: str) -> float:
    value = float(value)
    if not np.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be finite and positive")
    return value


def _rounded_inward(polygon: Polygon, corner_radius_um: float) -> Polygon:
    radius = float(corner_radius_um)
    if not np.isfinite(radius) or radius < 0:
        raise ValueError("corner_radius_um must be finite and nonnegative")
    if radius == 0:
        return polygon
    inset = polygon.buffer(-radius, join_style="mitre")
    if inset.is_empty:
        raise ValueError("corner_radius_um is too large for this polygon")
    rounded = inset.buffer(radius, join_style="round")
    if rounded.is_empty or not rounded.is_valid or rounded.area <= 0:
        raise ValueError("corner_radius_um produces an invalid polygon")
    return rounded


def rectangle_core(
    width_um: float,
    height_um: float,
    *,
    center: tuple[float, float] = (0.0, 0.0),
    corner_radius_um: float = 0.0,
) -> Polygon:
    """Return a centered rectangular core, optionally with inward rounded corners."""
    width = _positive(width_um, "width_um")
    height = _positive(height_um, "height_um")
    if len(center) != 2 or not all(np.isfinite(component) for component in center):
        raise ValueError("center must contain two finite coordinates")
    x, y = (float(component) for component in center)
    sharp = box(x - width / 2, y - height / 2, x + width / 2, y + height / 2)
    return _rounded_inward(sharp, corner_radius_um)


def triangle_core(
    vertices_um: Sequence[Sequence[float]],
    *,
    orientation_deg: float = 0.0,
    corner_radius_um: float = 0.0,
) -> Polygon:
    """Return a valid triangle, rotating about its centroid after optional rounding."""
    vertices = tuple(tuple(float(value) for value in point) for point in vertices_um)
    if len(vertices) != 3 or any(len(point) != 2 for point in vertices):
        raise ValueError("vertices_um must contain exactly three two-dimensional vertices")
    if not all(np.isfinite(value) for point in vertices for value in point):
        raise ValueError("vertices_um must be finite")
    sharp = Polygon(vertices)
    if not sharp.is_valid or sharp.area <= 0:
        raise ValueError("vertices_um must define a simple positive-area triangle")
    orientation = float(orientation_deg)
    if not np.isfinite(orientation):
        raise ValueError("orientation_deg must be finite")
    rounded = _rounded_inward(sharp, corner_radius_um)
    return affinity.rotate(rounded, orientation, origin="centroid")


def uniform_pair_cores(
    width_um: float,
    height_um: float,
    edge_gap_um: float,
    width_mismatch_um: float = 0.0,
    height_mismatch_um: float = 0.0,
) -> tuple[Polygon, Polygon]:
    """Return horizontally separated cores with the requested nearest-edge gap."""
    width = _positive(width_um, "width_um")
    height = _positive(height_um, "height_um")
    gap = _positive(edge_gap_um, "edge_gap_um")
    second_width = _positive(width + float(width_mismatch_um), "width_um + width_mismatch_um")
    second_height = _positive(height + float(height_mismatch_um), "height_um + height_mismatch_um")
    first = rectangle_core(width, height, center=(-(gap + width) / 2, 0.0))
    second = rectangle_core(second_width, second_height, center=((gap + second_width) / 2, 0.0))
    return first, second


def _output_path_within_notes(output_path: Path) -> Path:
    raw_path = Path(output_path)
    if not raw_path.is_absolute():
        raw_path = Path.cwd() / raw_path
    raw_path = raw_path.absolute()
    notes_root = NOTES_ROOT.resolve()
    current = raw_path
    while True:
        is_junction = getattr(current, "is_junction", lambda: False)()
        try:
            attributes = current.stat(follow_symlinks=False).st_file_attributes
        except FileNotFoundError:
            attributes = 0
        reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if current.is_symlink() or is_junction or attributes & reparse_attribute:
            raise ValueError(f"Output path contains a reparse point: {current}")
        if current == notes_root:
            break
        parent = current.parent
        if parent == current:
            break
        current = parent
    resolved = require_within_notes(raw_path)
    if not resolved.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {resolved.parent}")
    return resolved


def _mesh_bounds_um(mesh: skfem.MeshTri) -> tuple[float, float, float, float]:
    """Return extrema from the generated mesh coordinates, in micrometres."""
    return (
        float(np.min(mesh.p[0])),
        float(np.min(mesh.p[1])),
        float(np.max(mesh.p[0])),
        float(np.max(mesh.p[1])),
    )


def build_waveguide_mesh(
    *,
    cores: Mapping[str, Polygon],
    domain: Polygon,
    indices: Mapping[str, float],
    resolutions_um: Mapping[str, float],
    default_resolution_um: float,
    output_path: Path,
    order: int,
    gmsh_file_format: str = "gmsh",
) -> MeshBuild:
    """Mesh non-overlapping cores inside a domain and attach P0 relative permittivity."""
    from femwell.mesh import mesh_from_OrderedDict
    import meshio
    from skfem import Basis, ElementTriP0
    from skfem.io.meshio import from_meshio

    if not cores:
        raise ValueError("at least one core is required")
    if not isinstance(domain, Polygon) or not domain.is_valid or domain.area <= 0:
        raise ValueError("domain must be a valid positive-area Polygon")
    if order < 1:
        raise ValueError("order must be at least one")
    if gmsh_file_format not in {"gmsh", "gmsh22"}:
        raise ValueError("gmsh_file_format must be 'gmsh' or 'gmsh22'")
    default_resolution = _positive(default_resolution_um, "default_resolution_um")
    core_names = tuple(cores)
    required_names = set(core_names) | {"cladding"}
    if set(indices) != required_names:
        raise ValueError("indices must name each core and cladding exactly once")
    if set(resolutions_um) != set(core_names):
        raise ValueError("resolutions_um must name each core exactly once")
    for name, core in cores.items():
        if not isinstance(core, Polygon) or not core.is_valid or core.area <= 0:
            raise ValueError(f"core {name!r} must be a valid positive-area Polygon")
        if not domain.contains(core):
            raise ValueError(f"core {name!r} must lie strictly inside domain")
    for first_index, first_name in enumerate(core_names):
        for second_name in core_names[first_index + 1 :]:
            if cores[first_name].intersection(cores[second_name]).area > 0:
                raise ValueError(f"cores {first_name!r} and {second_name!r} overlap")
    numeric_indices = {name: _positive(index, f"index for {name}") for name, index in indices.items()}
    resolutions = {
        name: {"resolution": _positive(value, f"resolution for {name}"), "distance": default_resolution}
        for name, value in resolutions_um.items()
    }
    mesh_path = _output_path_within_notes(output_path)
    polygons = OrderedDict((name, cores[name]) for name in core_names)
    polygons["cladding"] = domain
    generated_mesh = mesh_from_OrderedDict(
        polygons,
        resolutions,
        default_resolution_max=default_resolution,
    )
    meshio.write(mesh_path, generated_mesh, file_format=gmsh_file_format)
    reopened_mesh = meshio.read(mesh_path)
    if gmsh_file_format == "gmsh22":
        # meshio 5 no longer reconstructs cell_sets when reading MSH 2.2.
        # Restore them from the physical tags so scikit-fem receives named
        # subdomains and boundaries without falling into its lossy fallback.
        physical_data = reopened_mesh.cell_data.get("gmsh:physical")
        if physical_data is None:
            raise RuntimeError("Gmsh 2.2 mesh is missing physical cell tags")
        reopened_mesh.cell_sets = {
            name: [
                np.flatnonzero(block == int(field[0])).astype(np.int32)
                for block in physical_data
            ]
            for name, field in reopened_mesh.field_data.items()
        }
    mesh = from_meshio(reopened_mesh)
    basis = Basis(mesh, ElementTriP0(), intorder=2 * order)
    epsilon_r = basis.zeros()
    material_cells = {}
    for name, refractive_index in numeric_indices.items():
        cells = mesh.subdomains.get(name)
        if cells is None or len(cells) == 0:
            raise RuntimeError(f"mesh has no cells for material {name!r}")
        material_cells[name] = len(cells)
        epsilon_r[cells] = refractive_index**2
    return MeshBuild(
        mesh_path=mesh_path,
        mesh=mesh,
        epsilon_basis=basis,
        epsilon_r=epsilon_r,
        triangle_count=mesh.t.shape[1],
        material_cells=material_cells,
        bounds_um=_mesh_bounds_um(mesh),
    )
