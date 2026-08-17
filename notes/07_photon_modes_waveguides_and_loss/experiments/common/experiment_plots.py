"""Headless, metadata-bearing plots shared by the Notes 7 experiments."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.common.experiment_artifacts import _validated_output_path


def _finite_array(values: Any, label: str) -> np.ndarray:
    array = np.asarray(values)
    if array.dtype.kind not in "biufc" or not np.all(np.isfinite(array)):
        raise ValueError(f"{label} must contain only finite numeric values")
    return array


def _real_array(values: Any, label: str) -> np.ndarray:
    array = _finite_array(values, label)
    if np.iscomplexobj(array) and np.any(array.imag != 0):
        raise ValueError(f"{label} must be real")
    return np.asarray(array.real, dtype=float)


def _boundary_xy(boundary: Any) -> tuple[np.ndarray, np.ndarray]:
    coordinates = (
        np.asarray(boundary.exterior.coords)
        if hasattr(boundary, "exterior")
        else np.asarray(boundary)
    )
    if coordinates.ndim != 2 or coordinates.shape[1] != 2 or len(coordinates) < 2:
        raise ValueError("boundaries must provide at least two x/y coordinates")
    coordinates = _finite_array(coordinates, "boundary")
    return coordinates[:, 0], coordinates[:, 1]


def _save(fig, output_path: Path, caption: str) -> None:
    if not isinstance(caption, str) or not caption:
        raise ValueError("caption must be a nonempty string")
    output = _validated_output_path(output_path, ".png")
    fig.suptitle(caption)
    fig.savefig(
        output,
        dpi=140,
        bbox_inches="tight",
        metadata={"Description": caption},
    )
    plt.close(fig)


def plot_geometry(cores, domain, materials, output_path: Path, caption: str) -> None:
    """Plot the domain, named material cores, and their declared labels."""
    if not isinstance(cores, Mapping) or not cores:
        raise ValueError("cores must be a nonempty mapping")
    if not isinstance(materials, Mapping):
        raise ValueError("materials must be a mapping")
    fig, axis = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    domain_x, domain_y = _boundary_xy(domain)
    axis.plot(domain_x, domain_y, color="black", linewidth=1.5, label="domain")
    colors = plt.get_cmap("tab10")
    for index, (name, core) in enumerate(cores.items()):
        x_values, y_values = _boundary_xy(core)
        material = materials.get(name, name)
        axis.fill(
            x_values,
            y_values,
            color=colors(index % 10),
            alpha=0.55,
            label=f"{name}: {material}",
        )
    axis.set_aspect("equal", adjustable="box")
    axis.set_xlabel("x (µm)")
    axis.set_ylabel("y (µm)")
    axis.legend(loc="best")
    _save(fig, output_path, caption)


def _grid_axes(grid) -> tuple[np.ndarray, np.ndarray]:
    if isinstance(grid, Mapping):
        x_values = grid["x"]
        y_values = grid["y"]
    else:
        x_values, y_values = grid
    x_axis = _finite_array(x_values, "grid x").reshape(-1)
    y_axis = _finite_array(y_values, "grid y").reshape(-1)
    if len(x_axis) < 2 or len(y_axis) < 2:
        raise ValueError("grid axes must contain at least two points")
    return x_axis, y_axis


def plot_mode_components(grid, mode, boundaries, output_path: Path, caption: str) -> None:
    """Plot signed real components, retaining phase panels for complex fields."""
    if not isinstance(mode, Mapping) or not mode:
        raise ValueError("mode must be a nonempty component mapping")
    x_axis, y_axis = _grid_axes(grid)
    panels = []
    for name, values in mode.items():
        field = _finite_array(values, f"mode component {name}")
        if field.shape != (len(y_axis), len(x_axis)):
            raise ValueError(
                f"mode component {name!r} must have shape {(len(y_axis), len(x_axis))}"
            )
        panels.append((f"Re({name})", field.real, "RdBu_r"))
        if np.iscomplexobj(field) and np.any(field.imag != 0):
            panels.append((f"phase({name})", np.angle(field), "twilight"))
    columns = min(3, len(panels))
    rows = int(np.ceil(len(panels) / columns))
    fig, axes = plt.subplots(
        rows,
        columns,
        figsize=(4.1 * columns, 3.3 * rows),
        squeeze=False,
        constrained_layout=True,
    )
    boundary_values = tuple(
        boundaries.values() if isinstance(boundaries, Mapping) else boundaries
    )
    for axis, (title, values, color_map) in zip(axes.flat, panels):
        image = axis.pcolormesh(x_axis, y_axis, values, shading="auto", cmap=color_map)
        for boundary in boundary_values:
            boundary_x, boundary_y = _boundary_xy(boundary)
            axis.plot(boundary_x, boundary_y, color="black", linewidth=0.7)
        axis.set_title(title)
        axis.set_aspect("equal", adjustable="box")
        axis.set_xlabel("x (µm)")
        axis.set_ylabel("y (µm)")
        fig.colorbar(image, ax=axis)
    for axis in axes.flat[len(panels) :]:
        axis.set_visible(False)
    _save(fig, output_path, caption)


def plot_projection(labels, amplitudes, ledger, output_path: Path, caption: str) -> None:
    """Plot complex modal probabilities and the complete probability ledger."""
    names = tuple(str(label) for label in labels)
    values = _finite_array(amplitudes, "amplitudes").reshape(-1)
    if not names or len(names) != len(values):
        raise ValueError("labels and amplitudes must have equal nonzero length")
    if not isinstance(ledger, Mapping) or not ledger:
        raise ValueError("ledger must be a nonempty mapping")
    ledger_names = tuple(str(name) for name in ledger)
    ledger_values = _real_array(tuple(ledger.values()), "ledger")
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), constrained_layout=True)
    axes[0].bar(names, np.abs(values) ** 2, color="#31688e")
    axes[0].set_ylabel("probability |a|²")
    phase_axis = axes[0].twinx()
    phase_axis.plot(names, np.angle(values), "o", color="#d1495b")
    phase_axis.set_ylabel("phase (rad)")
    axes[0].set_title("Complex modal projection")
    axes[1].bar(ledger_names, ledger_values, color="#35b779")
    axes[1].tick_params(axis="x", rotation=25)
    axes[1].set_ylabel("probability / error")
    axes[1].set_title("Channel ledger")
    _save(fig, output_path, caption)


def plot_sweep(
    x,
    series,
    xlabel: str,
    ylabel: str,
    output_path: Path,
    caption: str,
) -> None:
    """Plot one or more finite sweep series against a shared coordinate."""
    x_values = _finite_array(x, "sweep x").reshape(-1)
    if not isinstance(series, Mapping) or not series or not len(x_values):
        raise ValueError("series and x must be nonempty")
    fig, axis = plt.subplots(figsize=(6.4, 4.4), constrained_layout=True)
    for name, values in series.items():
        y_values = _finite_array(values, f"sweep series {name}").reshape(-1)
        if len(y_values) != len(x_values):
            raise ValueError(f"sweep series {name!r} does not match x")
        axis.plot(x_values, y_values, marker="o", label=str(name))
    axis.set_xlabel(str(xlabel))
    axis.set_ylabel(str(ylabel))
    axis.grid(alpha=0.25)
    axis.legend(loc="best")
    _save(fig, output_path, caption)


def plot_convergence(levels, metrics, thresholds, output_path: Path, caption: str) -> None:
    """Plot convergence metrics and their named strict thresholds."""
    level_names = tuple(str(level) for level in levels)
    if not level_names or not isinstance(metrics, Mapping) or not metrics:
        raise ValueError("levels and metrics must be nonempty")
    if not isinstance(thresholds, Mapping):
        raise ValueError("thresholds must be a mapping")
    x_values = np.arange(len(level_names))
    fig, axis = plt.subplots(figsize=(7.0, 4.8), constrained_layout=True)
    all_positive = True
    for name, values in metrics.items():
        metric = _real_array(values, f"convergence metric {name}").reshape(-1)
        if len(metric) != len(level_names):
            raise ValueError(f"convergence metric {name!r} does not match levels")
        all_positive = all_positive and bool(np.all(metric > 0))
        axis.plot(x_values, metric, marker="o", label=str(name))
        if name in thresholds:
            threshold = float(thresholds[name])
            if not np.isfinite(threshold) or threshold <= 0:
                raise ValueError(f"threshold {name!r} must be finite and positive")
            axis.axhline(threshold, linestyle="--", linewidth=1.0, label=f"{name} threshold")
    axis.set_xticks(x_values, level_names)
    axis.set_ylabel("error / drift")
    if all_positive:
        axis.set_yscale("log")
    axis.grid(alpha=0.25)
    axis.legend(loc="best")
    _save(fig, output_path, caption)
