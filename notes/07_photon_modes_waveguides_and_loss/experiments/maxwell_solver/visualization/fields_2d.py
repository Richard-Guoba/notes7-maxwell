"""Signed and phase-sensitive plots for sampled two-dimensional Maxwell fields."""

from __future__ import annotations

from dataclasses import dataclass
import errno
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
import numpy as np

from ..model import BackendResult


@dataclass(frozen=True)
class ArtifactRecord:
    """One rendered file and the physical quantity it depicts."""

    path: Path
    physical_meaning: str
    units: str


_INVENTORY = {
    "geometry.png": ("material geometry and electric intensity", "um"),
    "mesh.png": ("finite-element mesh edges", "um"),
    "electric_field.png": ("signed real and imaginary electric components", "V/m"),
    "magnetic_field.png": ("signed real and imaginary magnetic components", "A/m"),
    "intensity.png": ("electric-field magnitude squared", "(V/m)^2"),
    "phase.png": ("electric-field complex phase", "rad"),
    "poynting_vector.png": ("longitudinal time-averaged Poynting flux", "W/um^2"),
    "source_projection.png": ("source intensity and modal projection", "normalized"),
    "convergence.png": ("numerical metrics with acceptance thresholds", "mixed"),
}


def _array(result: BackendResult, *names: str) -> np.ndarray:
    for name in names:
        if name in result.arrays:
            value = np.asarray(result.arrays[name])
            if value.size and np.all(np.isfinite(value)):
                return value
    raise ValueError(f"result is missing a finite array from {names}")


def _coordinates(result: BackendResult) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.real(_array(result, "x_um", "coordinate_x_um")),
        np.real(_array(result, "y_um", "coordinate_y_um")),
    )


def _component(result: BackendResult, field: str, component: str) -> np.ndarray:
    prefixes = (
        "principal",
        "global_even",
        "localized_A",
    )
    return _array(result, *(f"{prefix}_{field}{component}" for prefix in prefixes))


def _extent(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float]:
    return float(x.min()), float(x.max()), float(y.min()), float(y.max())


def _image(
    axis: Any,
    values: np.ndarray,
    extent: tuple[float, float, float, float],
    *,
    title: str,
    cmap: str,
    symmetric: bool = False,
) -> None:
    values = np.asarray(values, dtype=float)
    options: dict[str, Any] = {}
    if symmetric:
        scale = float(np.max(np.abs(values)))
        scale = scale if scale > 0.0 else 1.0
        options.update(vmin=-scale, vmax=scale)
    shown = axis.imshow(
        values,
        origin="lower",
        extent=extent,
        aspect="equal",
        interpolation="nearest",
        cmap=cmap,
        **options,
    )
    axis.set_title(title)
    axis.set_xlabel("x (um)")
    axis.set_ylabel("y (um)")
    plt.colorbar(shown, ax=axis, shrink=0.78)


def _field_figure(
    result: BackendResult,
    field: str,
    units: str,
    extent: tuple[float, float, float, float],
) -> plt.Figure:
    figure, axes = plt.subplots(2, 3, figsize=(13.5, 8.0), constrained_layout=True)
    for column, component in enumerate(("x", "y", "z")):
        values = _component(result, field, component)
        _image(
            axes[0, column],
            np.real(values),
            extent,
            title=f"Re {field}_{component} ({units})",
            cmap="RdBu_r",
            symmetric=True,
        )
        _image(
            axes[1, column],
            np.imag(values),
            extent,
            title=f"Im {field}_{component} ({units})",
            cmap="RdBu_r",
            symmetric=True,
        )
    figure.suptitle(f"{result.case_id}: signed complex {field}-field components")
    return figure


def _geometry_figure(
    result: BackendResult,
    extent: tuple[float, float, float, float],
) -> plt.Figure:
    ex = _component(result, "E", "x")
    ey = _component(result, "E", "y")
    ez = _component(result, "E", "z")
    intensity = np.abs(ex) ** 2 + np.abs(ey) ** 2 + np.abs(ez) ** 2
    figure, axis = plt.subplots(figsize=(8.2, 6.8), constrained_layout=True)
    _image(axis, intensity, extent, title="Material geometry over |E|^2", cmap="magma")
    outlines = result.metadata.get("geometry_outlines", [])
    for outline in outlines:
        axis.plot(
            outline["x_um"],
            outline["y_um"],
            linewidth=2.0,
            label=str(outline.get("label", "material boundary")),
        )
    if outlines:
        axis.legend(loc="upper right")
    return figure


def _mesh_figure(
    result: BackendResult,
    x: np.ndarray,
    y: np.ndarray,
) -> plt.Figure:
    figure, axis = plt.subplots(figsize=(8.2, 6.8), constrained_layout=True)
    points = result.arrays.get("mesh_points_um")
    triangles = result.arrays.get("mesh_triangles")
    if points is not None and triangles is not None:
        points_array = np.asarray(points, dtype=float)
        triangle_array = np.asarray(triangles, dtype=int)
        triangulation = mtri.Triangulation(
            points_array[:, 0], points_array[:, 1], triangle_array
        )
        axis.triplot(triangulation, color="#35506d", linewidth=0.25)
    else:
        for coordinate in x[:: max(1, len(x) // 20)]:
            axis.axvline(coordinate, color="#35506d", linewidth=0.25)
        for coordinate in y[:: max(1, len(y) // 20)]:
            axis.axhline(coordinate, color="#35506d", linewidth=0.25)
    axis.set_aspect("equal")
    axis.set_xlim(float(x.min()), float(x.max()))
    axis.set_ylim(float(y.min()), float(y.max()))
    axis.set_xlabel("x (um)")
    axis.set_ylabel("y (um)")
    axis.set_title(f"{result.case_id}: finite-element mesh edges")
    return figure


def _scalar_figure(
    values: np.ndarray,
    extent: tuple[float, float, float, float],
    *,
    title: str,
    cmap: str,
    symmetric: bool = False,
) -> plt.Figure:
    figure, axis = plt.subplots(figsize=(8.2, 6.8), constrained_layout=True)
    _image(
        axis,
        values,
        extent,
        title=title,
        cmap=cmap,
        symmetric=symmetric,
    )
    return figure


def _source_figure(
    result: BackendResult,
    extent: tuple[float, float, float, float],
) -> plt.Figure:
    if "source_Ex" in result.arrays or "source_Ey" in result.arrays:
        source_x = _array(result, "source_Ex")
        source_y = _array(result, "source_Ey")
    elif (
        result.case_id == "2a_uniform_pair"
        and result.analysis_type == "coupled_waveguide_mode_2d"
    ):
        source_x = _array(result, "localized_A_Ex")
        source_y = _array(result, "localized_A_Ey")
    else:
        raise ValueError("result is missing explicit source field arrays")
    source_intensity = np.abs(source_x) ** 2 + np.abs(source_y) ** 2
    modal = np.abs(_component(result, "E", "x")) ** 2 + np.abs(
        _component(result, "E", "y")
    ) ** 2
    figure, axes = plt.subplots(1, 3, figsize=(15.5, 5.4), constrained_layout=True)
    _image(axes[0], source_intensity, extent, title="Source intensity", cmap="viridis")
    _image(axes[1], modal, extent, title="Selected-mode transverse intensity", cmap="magma")
    try:
        overlap = float(result.metrics["overlap_amplitude"])
        guided = float(result.metrics["guided_probability"])
    except KeyError as error:
        raise ValueError(f"result is missing {error.args[0]}") from error
    if not np.isfinite(overlap) or not 0.0 <= overlap <= 1.0:
        raise ValueError("overlap_amplitude must be finite and within [0, 1]")
    if not np.isfinite(guided) or not 0.0 <= guided <= 1.0:
        raise ValueError("guided_probability must be finite and within [0, 1]")
    if not np.isclose(guided, overlap**2, rtol=1e-6, atol=1e-9):
        raise ValueError("projection amplitude and probability violate closure")
    remainder = 1.0 - guided
    axes[2].bar(
        ("|amplitude|", "guided P", "remainder P"),
        (overlap, guided, remainder),
        color=("#35506d", "#32936f", "#c56b45"),
    )
    axes[2].set_ylim(0.0, max(1.05, overlap * 1.1))
    axes[2].set_title("Modal projection and channel ledger")
    axes[2].set_ylabel("normalized amplitude / probability")
    axes[2].tick_params(axis="x", rotation=20)
    axes[2].grid(axis="y", alpha=0.25)
    return figure


def _convergence_figure(result: BackendResult) -> plt.Figure:
    limits = result.metadata.get("acceptance_limits", {})
    names = [name for name in limits if name in result.metrics]
    if not names:
        names = [name for name in result.metrics if np.isscalar(result.metrics[name])][:8]
    utilization: list[float] = []
    for name in names:
        observed = float(result.metrics[name])
        declaration = limits.get(name, {})
        threshold = float(declaration.get("limit", observed or 1.0))
        operator = declaration.get("operator")
        if operator in {"lt", "le"}:
            ratio = observed / threshold if threshold != 0.0 else float("inf")
        elif operator in {"gt", "ge"}:
            ratio = threshold / observed if observed != 0.0 else float("inf")
        elif operator == "eq":
            scale = max(abs(threshold), 1.0)
            ratio = abs(observed - threshold) / scale
        else:
            ratio = observed
        utilization.append(float(ratio))
    figure, axis = plt.subplots(figsize=(10.5, 5.8), constrained_layout=True)
    positions = np.arange(len(names))
    axis.bar(positions, utilization, width=0.62, label="acceptance utilization")
    axis.axhline(1.0, color="black", linestyle="--", label="acceptance boundary")
    axis.set_xticks(positions, names, rotation=28, ha="right")
    axis.set_ylabel("observed / acceptance boundary")
    axis.set_title(f"{result.case_id}: convergence and acceptance metrics")
    axis.legend()
    axis.grid(axis="y", alpha=0.25)
    return figure


def _figures(
    result: BackendResult,
) -> Mapping[str, Callable[[], plt.Figure]]:
    x, y = _coordinates(result)
    extent = _extent(x, y)
    ex = _component(result, "E", "x")
    ey = _component(result, "E", "y")
    ez = _component(result, "E", "z")
    intensity = np.real(
        result.arrays.get(
            "electric_intensity", np.abs(ex) ** 2 + np.abs(ey) ** 2 + np.abs(ez) ** 2
        )
    )
    dominant = max((ex, ey, ez), key=lambda values: float(np.max(np.abs(values))))
    if "poynting_z" in result.arrays:
        poynting = np.real(_array(result, "poynting_z"))
    else:
        hx = _component(result, "H", "x")
        hy = _component(result, "H", "y")
        poynting = 0.5 * np.real(ex * np.conjugate(hy) - ey * np.conjugate(hx))
    return {
        "geometry.png": lambda: _geometry_figure(result, extent),
        "mesh.png": lambda: _mesh_figure(result, x, y),
        "electric_field.png": lambda: _field_figure(result, "E", "V/m", extent),
        "magnetic_field.png": lambda: _field_figure(result, "H", "A/m", extent),
        "intensity.png": lambda: _scalar_figure(
            intensity, extent, title="Electric intensity |E|^2", cmap="magma"
        ),
        "phase.png": lambda: _scalar_figure(
            np.angle(dominant),
            extent,
            title="Phase of dominant electric component",
            cmap="twilight",
        ),
        "poynting_vector.png": lambda: _scalar_figure(
            poynting,
            extent,
            title="Signed longitudinal Poynting flux",
            cmap="RdBu_r",
            symmetric=True,
        ),
        "source_projection.png": lambda: _source_figure(result, extent),
        "convergence.png": lambda: _convergence_figure(result),
    }


def render_2d(result: BackendResult, output_dir: Path) -> tuple[ArtifactRecord, ...]:
    """Render a complete plot inventory without overwriting prior artifacts."""
    output = Path(output_dir).absolute()
    if output.is_symlink() or not output.is_dir():
        raise ValueError(f"output_dir must be an existing regular directory: {output}")
    for name in _INVENTORY:
        destination = output / name
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(
                errno.EEXIST, "refusing to overwrite plot", str(destination)
            )

    factories = _figures(result)
    with tempfile.TemporaryDirectory(dir=output, prefix=".render-2d-") as temporary:
        staging = Path(temporary)
        for name, factory in factories.items():
            figure = factory()
            try:
                figure.savefig(
                    staging / name,
                    format="png",
                    dpi=160,
                    metadata={"Description": _INVENTORY[name][0]},
                )
            finally:
                plt.close(figure)
        for name in _INVENTORY:
            (staging / name).replace(output / name)

    return tuple(
        ArtifactRecord(
            path=output / name,
            physical_meaning=description,
            units=units,
        )
        for name, (description, units) in _INVENTORY.items()
    )
