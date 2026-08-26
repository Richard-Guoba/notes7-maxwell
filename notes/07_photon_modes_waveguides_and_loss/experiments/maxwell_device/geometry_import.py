"""Lazy, solver-independent geometry import entry points."""

from __future__ import annotations

import math
from pathlib import Path

from .geometry_paths import NamedPolygon


def _filter_value(value: int | None, label: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def import_gds_polygons(
    path: str | Path,
    *,
    cell_name: str,
    layer: int | None = None,
    datatype: int | None = None,
    scale: float = 1.0,
) -> tuple[NamedPolygon, ...]:
    """Import canonical polygons from one GDS cell.

    ``layer`` and ``datatype`` are independent optional filters. Coordinates
    are multiplied by the positive finite ``scale`` after GDS decoding.
    ``gdstk`` is deliberately imported only when this function is called.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"GDS file does not exist: {source}")
    if not isinstance(cell_name, str) or not cell_name:
        raise ValueError("cell_name must be nonempty")
    selected_layer = _filter_value(layer, "layer")
    selected_datatype = _filter_value(datatype, "datatype")
    factor = float(scale)
    if not math.isfinite(factor) or factor <= 0.0:
        raise ValueError("scale must be positive and finite")

    import gdstk

    library = gdstk.read_gds(source)
    matches = [cell for cell in library.cells if cell.name == cell_name]
    if not matches:
        available = ", ".join(sorted(cell.name for cell in library.cells)) or "<none>"
        raise ValueError(
            f"GDS cell {cell_name!r} was not found; available cells: {available}"
        )
    cell = matches[0]
    candidates = cell.get_polygons(apply_repetitions=True, include_paths=True)
    selected = [
        polygon
        for polygon in candidates
        if (selected_layer is None or polygon.layer == selected_layer)
        and (selected_datatype is None or polygon.datatype == selected_datatype)
    ]
    if not selected:
        filters = []
        if selected_layer is not None:
            filters.append(f"layer={selected_layer}")
        if selected_datatype is not None:
            filters.append(f"datatype={selected_datatype}")
        description = ", ".join(filters) if filters else "without filters"
        raise ValueError(
            f"GDS cell {cell_name!r} contains no matching polygons ({description})"
        )
    return tuple(
        NamedPolygon(
            f"{cell_name}_{index:04d}",
            tuple(
                (float(point[0]) * factor, float(point[1]) * factor)
                for point in polygon.points
            ),
        )
        for index, polygon in enumerate(selected)
    )
