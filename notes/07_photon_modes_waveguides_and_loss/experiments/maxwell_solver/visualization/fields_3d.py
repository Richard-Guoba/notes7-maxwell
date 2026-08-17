"""Discontinuous visualization and portable export for the PEC cavity."""

from __future__ import annotations

import errno
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping
import warnings

import basix.ufl
from dolfinx import fem, plot
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import meshio
import numpy as np
from PIL import Image
import pyvista as pv

from ..backends.dolfinx_3d import CavityConvergence, CavityResult
from .fields_2d import ArtifactRecord


_FIELD_UNITS = "normalized B-energy amplitude"
_INVENTORY: Mapping[str, tuple[str, str]] = {
    "geometry.png": ("rectangular PEC cavity geometry", "m"),
    "mesh.png": ("actual tetrahedral cavity mesh", "m"),
    "electric_field.png": (
        "orthogonal slices of a signed electric-field component",
        _FIELD_UNITS,
    ),
    "phase.png": ("cyclic phase on orthogonal electric-field slices", "rad"),
    "field_vectors.png": (
        "deterministically downsampled real electric-field vectors",
        _FIELD_UNITS,
    ),
    "field_isosurface.png": (
        "electric-field magnitude isosurface",
        _FIELD_UNITS,
    ),
    "convergence.png": ("mesh convergence and acceptance thresholds", "mixed"),
    "fields.xdmf": (
        "cell-discontinuous complex electric field on a duplicated tetrahedral mesh",
        _FIELD_UNITS,
    ),
    "fields.h5": (
        "XDMF companion arrays for the cell-discontinuous electric field",
        _FIELD_UNITS,
    ),
}


def to_discontinuous_field(result: CavityResult) -> Any:
    """Interpolate the H(curl) field into vector DG1 on the same mesh."""
    source = result.field.function_space.element.basix_element
    if source.family.name != "N1E":
        raise ValueError("3D export requires a first-kind Nedelec source field")
    mesh = result.mesh.mesh
    element = basix.ufl.element(
        "Lagrange",
        mesh.basix_cell(),
        1,
        discontinuous=True,
        shape=(mesh.geometry.dim,),
        dtype=mesh.geometry.x.dtype,
    )
    space = fem.functionspace(mesh, element)
    converted = fem.Function(space, name="E_DG1")
    converted.interpolate(result.field)
    converted.x.scatter_forward()
    if not np.all(np.isfinite(converted.x.array)):
        raise ValueError("discontinuous electric field contains nonfinite values")
    return converted


def _discontinuous_arrays(field: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if field.function_space.mesh.comm.size != 1:
        raise ValueError("portable 3D export currently requires a serial result")
    topology, cell_types, points = plot.vtk_mesh(field.function_space)
    if not len(cell_types) or not np.all(cell_types == 10):
        raise ValueError("discontinuous visualization mesh must contain tetrahedra")
    packed = np.asarray(topology, dtype=np.int64).reshape(len(cell_types), -1)
    if packed.shape[1] != 5 or not np.all(packed[:, 0] == 4):
        raise ValueError("unexpected tetrahedral visualization connectivity")
    cells = packed[:, 1:].copy()
    points = np.asarray(points, dtype=float)
    values = np.asarray(field.x.array).reshape(-1, 3).copy()
    if len(points) != 4 * len(cells) or len(values) != len(points):
        raise ValueError("DG1 topology and field cardinalities do not agree")
    if len(np.unique(cells)) != len(points):
        raise ValueError("DG1 visualization mesh is not cell-discontinuous")
    if not np.all(np.isfinite(points)) or not np.all(np.isfinite(values)):
        raise ValueError("DG1 visualization arrays must be finite")
    return points, cells, values


def _original_mesh_arrays(result: CavityResult) -> tuple[np.ndarray, np.ndarray]:
    mesh = result.mesh.mesh
    if mesh.comm.size != 1:
        raise ValueError("3D rendering currently requires a serial result")
    owned_cells = mesh.topology.index_map(mesh.topology.dim).size_local
    cells = np.asarray(mesh.geometry.dofmaps[0][:owned_cells], dtype=np.int64)
    points = np.asarray(mesh.geometry.x, dtype=float)
    if cells.ndim != 2 or cells.shape[1] != 4:
        raise ValueError("actual cavity mesh must use linear tetrahedra")
    return points, cells


def _portable_point_data(values: np.ndarray) -> dict[str, np.ndarray]:
    return {
        "E_real": np.asarray(values.real, dtype=np.float64),
        "E_imag": np.asarray(values.imag, dtype=np.float64),
        "E_magnitude": np.asarray(np.linalg.norm(values, axis=1), dtype=np.float64),
        "E_phase": np.asarray(np.angle(values), dtype=np.float64),
    }


def _write_portable_field(
    path: Path, points: np.ndarray, cells: np.ndarray, values: np.ndarray
) -> None:
    mesh = meshio.Mesh(
        points=points,
        cells=[("tetra", cells)],
        point_data=_portable_point_data(values),
    )
    meshio.write(path, mesh, file_format="xdmf", data_format="HDF")


def validate_portable_export(path: Path) -> dict[str, Any]:
    """Round-trip XDMF/HDF5 through meshio as an independent reader."""
    xdmf = Path(path)
    companion = xdmf.with_suffix(".h5")
    if xdmf.is_symlink() or not xdmf.is_file():
        raise ValueError("portable XDMF is missing or invalid")
    if companion.is_symlink() or not companion.is_file():
        raise ValueError("portable XDMF companion data is missing or invalid")
    try:
        loaded = meshio.read(xdmf)
    except Exception as error:
        raise ValueError(f"portable XDMF companion round-trip failed: {error}") from error
    cells = loaded.get_cells_type("tetra")
    required = {"E_real", "E_imag", "E_magnitude", "E_phase"}
    if not len(cells) or set(loaded.point_data) != required:
        raise ValueError("portable XDMF has incomplete topology or field arrays")
    point_count = len(loaded.points)
    if point_count != 4 * len(cells) or len(np.unique(cells)) != point_count:
        raise ValueError("portable XDMF is not a duplicated discontinuous mesh")
    if not np.all(np.isfinite(loaded.points)):
        raise ValueError("portable XDMF coordinates are nonfinite")
    expected_shapes = {
        "E_real": (point_count, 3),
        "E_imag": (point_count, 3),
        "E_magnitude": (point_count,),
        "E_phase": (point_count, 3),
    }
    for name, expected_shape in expected_shapes.items():
        values = np.asarray(loaded.point_data[name])
        if values.shape != expected_shape or not np.all(np.isfinite(values)):
            raise ValueError(f"portable XDMF array is invalid: {name}")
    return {
        "cell_type": "tetra",
        "cell_count": len(cells),
        "point_count": point_count,
        "arrays": sorted(required),
        "companion": companion.name,
        "representation": "cell-duplicated DG1 vector mesh",
    }


def _pyvista_grid(
    points: np.ndarray,
    cells: np.ndarray,
    point_data: Mapping[str, np.ndarray] | None = None,
) -> pv.UnstructuredGrid:
    packed = np.column_stack(
        (np.full(len(cells), 4, dtype=np.int64), cells.astype(np.int64, copy=False))
    ).ravel()
    cell_types = np.full(len(cells), pv.CellType.TETRA, dtype=np.uint8)
    grid = pv.UnstructuredGrid(packed, cell_types, points)
    if point_data:
        for name, values in point_data.items():
            grid.point_data[name] = values
    return grid


def _new_plotter() -> pv.Plotter:
    plotter = pv.Plotter(off_screen=True, window_size=(900, 700))
    plotter.set_background("white")
    return plotter


def _save_plotter(plotter: pv.Plotter, destination: Path) -> None:
    try:
        plotter.view_isometric()
        plotter.camera.zoom(1.15)
        plotter.screenshot(destination)
    finally:
        plotter.close()


def _render_geometry(result: CavityResult, destination: Path) -> None:
    lengths = result.mesh.geometry.lengths_m
    box = pv.Box(bounds=(0.0, lengths[0], 0.0, lengths[1], 0.0, lengths[2]))
    plotter = _new_plotter()
    plotter.add_mesh(box, color="#78a9d1", opacity=0.24, show_edges=True)
    plotter.add_axes()
    plotter.add_title("30 x 19 x 10 mm PEC cavity geometry", font_size=14)
    _save_plotter(plotter, destination)


def _render_mesh(result: CavityResult, destination: Path) -> None:
    points, cells = _original_mesh_arrays(result)
    surface = _pyvista_grid(points, cells).extract_surface(
        algorithm="dataset_surface"
    )
    plotter = _new_plotter()
    plotter.add_mesh(
        surface,
        color="#d9e7f2",
        show_edges=True,
        edge_color="#2c4f69",
        line_width=0.35,
    )
    plotter.add_axes()
    plotter.add_title(
        f"Actual fine tetrahedral mesh ({result.mesh_metadata['global_cell_count']:,} cells)",
        font_size=14,
    )
    _save_plotter(plotter, destination)


def _slice_origins(result: CavityResult) -> tuple[float, float, float]:
    return tuple(length / 2.0 for length in result.mesh.geometry.lengths_m)


def _render_slices(
    result: CavityResult,
    grid: pv.UnstructuredGrid,
    destination: Path,
    *,
    scalar: str,
    title: str,
    cmap: str,
    clim: tuple[float, float],
) -> None:
    origin = _slice_origins(result)
    plotter = _new_plotter()
    for normal in ("x", "y", "z"):
        sliced = grid.slice(normal=normal, origin=origin)
        plotter.add_mesh(sliced, scalars=scalar, cmap=cmap, clim=clim)
    plotter.add_axes()
    plotter.add_title(title, font_size=14)
    _save_plotter(plotter, destination)


def _render_vectors(
    result: CavityResult,
    grid: pv.UnstructuredGrid,
    destination: Path,
) -> None:
    sample_count = min(700, grid.n_points)
    indices = np.linspace(0, grid.n_points - 1, sample_count, dtype=int)
    cloud = pv.PolyData(grid.points[indices])
    vectors = np.asarray(grid.point_data["E_real"])[indices]
    cloud.point_data["E_real"] = vectors
    nonzero = np.linalg.norm(vectors, axis=1) > 1e-14
    cloud = cloud.extract_points(nonzero, adjacent_cells=False)
    factor = result.mesh.geometry.characteristic_length_m * 0.65
    arrows = cloud.glyph(orient="E_real", scale=False, factor=factor)
    plotter = _new_plotter()
    plotter.add_mesh(arrows, color="#b23a48")
    lengths = result.mesh.geometry.lengths_m
    plotter.add_mesh(
        pv.Box(bounds=(0.0, lengths[0], 0.0, lengths[1], 0.0, lengths[2])),
        style="wireframe",
        color="#35506d",
    )
    plotter.add_axes()
    plotter.add_title("Deterministically downsampled Re(E) vectors", font_size=14)
    _save_plotter(plotter, destination)


def _render_isosurface(
    result: CavityResult,
    grid: pv.UnstructuredGrid,
    destination: Path,
) -> None:
    magnitude = np.asarray(grid.point_data["E_magnitude"])
    level = float(np.quantile(magnitude, 0.72))
    if not math.isfinite(level) or level <= 0.0:
        raise ValueError("cannot render a nonpositive field isosurface")
    surface = grid.contour(isosurfaces=[level], scalars="E_magnitude")
    if surface.n_cells == 0:
        raise ValueError("field-magnitude isosurface is empty")
    plotter = _new_plotter()
    plotter.add_mesh(surface, scalars="E_magnitude", cmap="viridis")
    lengths = result.mesh.geometry.lengths_m
    plotter.add_mesh(
        pv.Box(bounds=(0.0, lengths[0], 0.0, lengths[1], 0.0, lengths[2])),
        style="wireframe",
        color="#35506d",
    )
    plotter.add_axes()
    plotter.add_title("Genuine |E| isosurface", font_size=14)
    _save_plotter(plotter, destination)


def _render_convergence(
    result: CavityResult,
    convergence: CavityConvergence | None,
    destination: Path,
) -> None:
    levels = convergence.levels if convergence is not None else (result,)
    names = [entry.mesh_metadata["level"] for entry in levels]
    sizes_mm = [entry.mesh_metadata["characteristic_length_m"] * 1e3 for entry in levels]
    errors = [entry.relative_error for entry in levels]
    residuals = [entry.residual for entry in levels]
    figure, (error_axis, residual_axis) = plt.subplots(
        1, 2, figsize=(10.0, 6.0), constrained_layout=True
    )
    error_axis.plot(sizes_mm, errors, "o-", color="#245a78", linewidth=2.0)
    error_axis.axhline(0.02, color="#b23a48", linestyle="--", label="2% limit")
    error_axis.set_yscale("log")
    error_axis.invert_xaxis()
    error_axis.set_xlabel("characteristic mesh size (mm)")
    error_axis.set_ylabel("relative frequency error")
    error_axis.set_title("Analytic frequency convergence")
    error_axis.legend()
    error_axis.grid(True, which="both", alpha=0.25)
    residual_axis.bar(names, residuals, color="#4f8f6b")
    residual_axis.axhline(1e-8, color="#b23a48", linestyle="--", label="1e-8 limit")
    residual_axis.set_yscale("log")
    residual_axis.set_ylabel("independent algebraic residual")
    residual_axis.set_title("Eigensolver residual audit")
    residual_axis.legend()
    residual_axis.grid(True, axis="y", which="both", alpha=0.25)
    figure.suptitle("PEC cavity mesh-convergence evidence")
    try:
        figure.savefig(destination, format="png", dpi=120)
    finally:
        plt.close(figure)


def _validate_png(path: Path) -> None:
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.width < 640 or image.height < 480:
                raise ValueError(f"rendered PNG is too small: {path.name}")
            pixels = np.asarray(image.convert("RGB"), dtype=float)
    except (OSError, ValueError) as error:
        raise ValueError(f"rendered PNG is unreadable: {path.name}") from error
    if not np.all(np.isfinite(pixels)) or float(pixels.std()) <= 2.0:
        raise ValueError(f"rendered PNG is blank or nonfinite: {path.name}")


def _render_images(
    result: CavityResult,
    staging: Path,
    visualization: tuple[np.ndarray, np.ndarray, np.ndarray],
    convergence: CavityConvergence | None,
) -> None:
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            category=DeprecationWarning,
            module=r"vtkmodules\.util\.numpy_support",
        )
        points, cells, values = visualization
        point_data = _portable_point_data(values)
        grid = _pyvista_grid(points, cells, point_data)
        real_y = np.asarray(point_data["E_real"])[:, 1]
        phase_y = np.asarray(point_data["E_phase"])[:, 1]
        grid.point_data["E_real_y"] = real_y
        grid.point_data["E_phase_y"] = phase_y
        signed_scale = float(np.max(np.abs(real_y)))
        signed_scale = signed_scale if signed_scale > 0.0 else 1.0

        _render_geometry(result, staging / "geometry.png")
        _render_mesh(result, staging / "mesh.png")
        _render_slices(
            result,
            grid,
            staging / "electric_field.png",
            scalar="E_real_y",
            title="Orthogonal x/y/z slices of signed Re(E_y)",
            cmap="coolwarm",
            clim=(-signed_scale, signed_scale),
        )
        _render_slices(
            result,
            grid,
            staging / "phase.png",
            scalar="E_phase_y",
            title="Orthogonal x/y/z slices of phase(E_y)",
            cmap="twilight",
            clim=(-math.pi, math.pi),
        )
        _render_vectors(result, grid, staging / "field_vectors.png")
        _render_isosurface(result, grid, staging / "field_isosurface.png")
        _render_convergence(result, convergence, staging / "convergence.png")
    for name in _INVENTORY:
        if name.endswith(".png"):
            _validate_png(staging / name)


def _commit_inventory(staging: Path, output: Path) -> None:
    created: list[Path] = []
    try:
        for name in _INVENTORY:
            source = staging / name
            if source.is_symlink() or not source.is_file():
                raise ValueError(f"staged 3D artifact is missing: {name}")
            destination = output / name
            os.link(source, destination)
            created.append(destination)
    except BaseException:
        for destination in reversed(created):
            destination.unlink(missing_ok=True)
        raise


def export_3d(
    result: CavityResult,
    output_dir: Path,
    *,
    convergence: CavityConvergence | None = None,
) -> tuple[ArtifactRecord, ...]:
    """Export complete 3D evidence without partial writes or overwrites."""
    output = Path(output_dir).absolute()
    if output.is_symlink() or not output.is_dir():
        raise ValueError(f"output_dir must be an existing regular directory: {output}")
    for name in _INVENTORY:
        destination = output / name
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(
                errno.EEXIST, "refusing to overwrite 3D artifact", str(destination)
            )

    converted = to_discontinuous_field(result)
    visualization = _discontinuous_arrays(converted)
    with tempfile.TemporaryDirectory(dir=output, prefix=".export-3d-") as temporary:
        staging = Path(temporary)
        points, cells, values = visualization
        _write_portable_field(staging / "fields.xdmf", points, cells, values)
        validate_portable_export(staging / "fields.xdmf")
        _render_images(result, staging, visualization, convergence)
        _commit_inventory(staging, output)

    return tuple(
        ArtifactRecord(output / name, physical_meaning, units)
        for name, (physical_meaning, units) in _INVENTORY.items()
    )
