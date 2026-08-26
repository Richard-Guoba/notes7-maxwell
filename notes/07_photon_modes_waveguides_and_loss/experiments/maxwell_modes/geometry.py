"""Cross-section shape normalization into named Shapely polygons."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from .schema import ModeCase, ModeCaseValidationError, quantity_um


@dataclass(frozen=True)
class BuiltRegions:
    polygons: Mapping[str, Polygon]
    indices: Mapping[str, float]


def _primitive(shape: Mapping[str, Any]) -> Polygon:
    kind = shape["kind"]
    if kind == "rectangular":
        width = quantity_um(shape["width"], "geometry.width")
        height = quantity_um(shape["height"], "geometry.height")
        return box(-width / 2, -height / 2, width / 2, height / 2)
    if kind == "circular":
        radius = quantity_um(shape["radius"], "geometry.radius")
        return Point(0, 0).buffer(radius, quad_segs=32)
    if kind == "elliptical":
        radius_x = quantity_um(shape["radius_x"], "geometry.radius_x")
        radius_y = quantity_um(shape["radius_y"], "geometry.radius_y")
        return affinity.scale(Point(0, 0).buffer(1, quad_segs=32), radius_x, radius_y)
    if kind == "polygonal":
        return Polygon(shape["vertices"])
    raise ModeCaseValidationError(f"geometry kind {kind!r} is not a primitive shape")


def build_regions(case: ModeCase) -> BuiltRegions:
    geometry = case.geometry
    kind = geometry["kind"]
    cladding = float(case.materials["cladding_refractive_index"])
    core = float(case.materials.get("core_refractive_index", 0.0))
    polygons: dict[str, Polygon]
    indices: dict[str, float]
    if kind in {"rectangular", "circular", "elliptical", "polygonal"}:
        polygons = {"core": _primitive(geometry)}
        indices = {"core": core, "cladding": cladding}
    elif kind == "slot":
        width = quantity_um(geometry["rail_width"], "geometry.rail_width")
        height = quantity_um(geometry["height"], "geometry.height")
        gap = quantity_um(geometry["gap"], "geometry.gap")
        offset = (gap + width) / 2
        polygons = {
            "rail_left": box(-offset - width / 2, -height / 2, -offset + width / 2, height / 2),
            "rail_right": box(offset - width / 2, -height / 2, offset + width / 2, height / 2),
        }
        indices = {"rail_left": core, "rail_right": core, "cladding": cladding}
    elif kind == "ridge":
        base_width = quantity_um(geometry["base_width"], "geometry.base_width")
        base_height = quantity_um(geometry["base_height"], "geometry.base_height")
        ridge_width = quantity_um(geometry["ridge_width"], "geometry.ridge_width")
        ridge_height = quantity_um(geometry["ridge_height"], "geometry.ridge_height")
        if ridge_width > base_width:
            raise ModeCaseValidationError("geometry.ridge_width must not exceed base_width")
        base = box(-base_width / 2, -base_height / 2, base_width / 2, base_height / 2)
        ridge = box(-ridge_width / 2, base_height / 2, ridge_width / 2, base_height / 2 + ridge_height)
        merged = unary_union((base, ridge))
        polygons = {"core": merged}
        indices = {"core": core, "cladding": cladding}
    else:
        polygons = {}
        indices = {"cladding": cladding}
        for region in geometry["regions"]:
            polygon = _primitive(region["shape"])
            offset = region.get("offset", [0.0, 0.0])
            if not isinstance(offset, list) or len(offset) != 2:
                raise ModeCaseValidationError(f"region {region['name']!r} offset must be [x, y] in um")
            polygon = affinity.translate(polygon, float(offset[0]), float(offset[1]))
            polygons[region["name"]] = polygon
            indices[region["name"]] = float(region["refractive_index"])
    for name, polygon in polygons.items():
        if not isinstance(polygon, Polygon) or not polygon.is_valid or polygon.area <= 0:
            raise ModeCaseValidationError(f"region {name!r} is not a simple positive-area polygon")
    names = tuple(polygons)
    for index, first in enumerate(names):
        for second in names[index + 1 :]:
            if polygons[first].intersection(polygons[second]).area > 1e-15:
                raise ModeCaseValidationError(f"regions {first!r} and {second!r} overlap")
    return BuiltRegions(polygons=polygons, indices=indices)
