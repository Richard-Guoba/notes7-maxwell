"""Solver-neutral geometry for finite waveguide devices."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import TYPE_CHECKING

import numpy as np

from .geometry_import import import_gds_polygons
from .geometry_paths import (
    GeometryLayout,
    NamedPolygon,
    circular_centerline,
    cubic_spline_centerline,
    euler_centerline,
    polynomial_centerline,
    s_bend_centerline,
    sine_centerline,
    straight_centerline,
    waveguide_path,
)
from .ports import ModeBand, Port, PortKind, TravelDirection

if TYPE_CHECKING:
    from .case import DeviceCase, PathDefinition


def quarter_annulus_vertices(
    *, radius: float, width: float, segments: int
) -> np.ndarray:
    """Return a counter-clockwise polygon from a horizontal to vertical port."""
    if radius <= 0.5 * width:
        raise ValueError("radius must exceed half the width")
    if segments < 2:
        raise ValueError("segments must be at least 2")
    outer_angles = np.linspace(-0.5 * math.pi, 0.0, segments + 1)
    inner_angles = np.linspace(0.0, -0.5 * math.pi, segments + 1)
    outer_radius = radius + 0.5 * width
    inner_radius = radius - 0.5 * width
    outer = np.column_stack(
        (outer_radius * np.cos(outer_angles), outer_radius * np.sin(outer_angles))
    )
    inner = np.column_stack(
        (inner_radius * np.cos(inner_angles), inner_radius * np.sin(inner_angles))
    )
    outer[np.abs(outer) < 1e-15] = 0.0
    inner[np.abs(inner) < 1e-15] = 0.0
    return np.vstack((outer, inner))


@dataclass(frozen=True)
class DeviceLayout:
    cell_size: tuple[float, float]
    coordinate_shift: tuple[float, float]
    source_center: tuple[float, float]
    reflection_center: tuple[float, float]
    straight_transmission_center: tuple[float, float]
    bend_transmission_center: tuple[float, float]
    input_block_center: tuple[float, float]
    input_block_size: tuple[float, float]
    output_block_center: tuple[float, float]
    output_block_size: tuple[float, float]
    straight_block_center: tuple[float, float]
    straight_block_size: tuple[float, float]
    arc_vertices: tuple[tuple[float, float], ...]
    field_center: tuple[float, float]
    field_size: tuple[float, float]

    def to_record(self) -> dict[str, object]:
        return asdict(self)


def build_layout(case: DeviceCase) -> DeviceLayout:
    geometry = case.geometry
    boundary = case.boundaries
    radius = geometry.radius_um
    width = geometry.width_um
    pml = boundary.pml_um
    padding = boundary.padding_um

    x_min = -geometry.input_length_um - pml
    x_max = radius + padding + pml
    y_min = -radius - padding - pml
    y_max = geometry.output_length_um + pml
    center_x = 0.5 * (x_min + x_max)
    center_y = 0.5 * (y_min + y_max)

    def shifted(x: float, y: float) -> tuple[float, float]:
        return (x - center_x, y - center_y)

    arc = quarter_annulus_vertices(
        radius=radius, width=width, segments=geometry.arc_segments
    )
    arc_shifted = tuple(shifted(float(x), float(y)) for x, y in arc)
    input_start = x_min - 1.0
    output_end = y_max + 1.0
    source_x = x_min + pml + 0.5
    reflection_x = source_x + 0.75
    straight_transmission_x = x_max - pml - 0.5
    bend_transmission_y = y_max - pml - 0.5

    return DeviceLayout(
        cell_size=(x_max - x_min, y_max - y_min),
        coordinate_shift=(-center_x, -center_y),
        source_center=shifted(source_x, -radius),
        reflection_center=shifted(reflection_x, -radius),
        straight_transmission_center=shifted(straight_transmission_x, -radius),
        bend_transmission_center=shifted(radius, bend_transmission_y),
        input_block_center=shifted(0.5 * (input_start + 0.0), -radius),
        input_block_size=(0.0 - input_start, width),
        output_block_center=shifted(radius, 0.5 * output_end),
        output_block_size=(width, output_end),
        straight_block_center=shifted(0.5 * (input_start + x_max + 1.0), -radius),
        straight_block_size=(x_max + 1.0 - input_start, width),
        arc_vertices=arc_shifted,
        field_center=(0.0, 0.0),
        field_size=(x_max - x_min - 2.0 * pml, y_max - y_min - 2.0 * pml),
    )


@dataclass(frozen=True)
class PathDeviceLayout:
    canonical_geometry: dict[str, object]
    polygon_vertices: tuple[tuple[tuple[float, float], ...], ...]
    ports: tuple[Port, ...]
    cell_size: tuple[float, float]
    natural_cell_size: tuple[float, float]
    coordinate_shift: tuple[float, float]
    field_center: tuple[float, float]
    field_size: tuple[float, float]

    def to_record(self) -> dict[str, object]:
        return {
            "canonical_geometry": self.canonical_geometry,
            "polygon_vertices": [[list(point) for point in polygon] for polygon in self.polygon_vertices],
            "ports": [
                {
                    "name": port.name,
                    "kind": port.kind.value,
                    "position_um": list(port.position),
                    "tangent": list(port.tangent),
                    "width_um": port.width,
                    "direction": port.direction.value,
                    "mode_band": {"first": port.mode_band.first, "last": port.mode_band.last},
                }
                for port in self.ports
            ],
            "cell_size": list(self.cell_size),
            "natural_cell_size": list(self.natural_cell_size),
            "coordinate_shift": list(self.coordinate_shift),
            "field_center": list(self.field_center),
            "field_size": list(self.field_size),
        }


def _centerline(spec: "PathDefinition"):
    common = {"samples": spec.samples, "minimum_radius": spec.minimum_radius_um}
    if spec.kind == "straight":
        return straight_centerline(spec.start, spec.end, **common)
    if spec.kind == "circular":
        return circular_centerline(spec.center, spec.radius_um, spec.start_angle_rad, spec.sweep_angle_rad, **common)
    if spec.kind == "sine":
        return sine_centerline(spec.start, length=spec.length_um, amplitude=spec.amplitude_um, cycles=spec.cycles, angle=spec.angle_rad, **common)
    if spec.kind == "s_bend":
        return s_bend_centerline(spec.start, length=spec.length_um, offset=spec.offset_um, angle=spec.angle_rad, **common)
    if spec.kind == "euler":
        return euler_centerline(spec.start, length=spec.length_um, start_tangent=spec.start_tangent, end_curvature=spec.end_curvature_per_um, start_curvature=spec.start_curvature_per_um, **common)
    if spec.kind == "polynomial":
        return polynomial_centerline(spec.x_coefficients, spec.y_coefficients, parameter_start=spec.parameter_start, parameter_end=spec.parameter_end, **common)
    if spec.kind == "spline":
        return cubic_spline_centerline(spec.control_points, **common)
    raise AssertionError(f"unsupported path kind: {spec.kind}")


def build_path_layout(case: "DeviceCase", *, validate_ports: bool = False) -> PathDeviceLayout:
    """Adapt WP-01 canonical geometry and WP-03 ports without importing Meep."""
    geometry = case.geometry
    if geometry.kind != "path_layout":
        raise TypeError("build_path_layout requires path_layout geometry")
    paths = tuple(
        waveguide_path(spec.name, _centerline(spec), spec.width_um, minimum_radius=spec.minimum_radius_um)
        for spec in geometry.paths
    )
    polygons: list[NamedPolygon] = []
    for spec in geometry.polygons:
        if spec.kind == "polygon":
            polygons.append(NamedPolygon(spec.name, spec.vertices))
        else:
            polygons.extend(import_gds_polygons(spec.path, cell_name=spec.cell_name, layer=spec.layer, datatype=spec.datatype, scale=spec.scale))
    wp01 = GeometryLayout(paths, polygons)
    canonical = wp01.canonical_record()
    by_path = {path.name: path for path in paths}
    ports: list[Port] = []
    tolerance = geometry.geometric_tolerance_um
    for record in case.ports:
        port = Port(
            record.name,
            PortKind(record.kind),
            record.position_um,
            record.tangent,
            record.width_um,
            ModeBand(record.mode_band.first, record.mode_band.last),
            TravelDirection(record.direction),
        )
        if validate_ports:
            if record.path_name is None or record.sample_index is None:
                raise ValueError(f"port {record.name} must reference a path sample")
            path = by_path.get(record.path_name)
            if path is None or record.sample_index >= len(path.centerline.points):
                raise ValueError(f"port {record.name} references an invalid path sample")
            point = path.centerline.points[record.sample_index]
            if math.dist(point, port.position) > tolerance:
                raise ValueError(f"port {record.name} position does not match its path sample")
            if abs(path.widths[record.sample_index] - port.width) > tolerance:
                raise ValueError(f"port {record.name} width does not match its path sample")
            points = path.centerline.points
            if record.sample_index == 0:
                local = np.asarray(path.centerline.start_tangent)
            elif record.sample_index == len(points) - 1:
                local = np.asarray(path.centerline.end_tangent)
            else:
                local = np.asarray(points[record.sample_index + 1]) - np.asarray(points[record.sample_index - 1])
                local /= np.linalg.norm(local)
            if float(np.dot(local, port.tangent)) < 1.0 - tolerance:
                raise ValueError(f"port {record.name} tangent does not match its path sample")
        ports.append(port)
    vertices = tuple(
        item.polygon.vertices for item in wp01.paths
    ) + tuple(item.vertices for item in wp01.polygons)
    xs = [point[0] for polygon in vertices for point in polygon]
    ys = [point[1] for polygon in vertices for point in polygon]
    margin = case.boundaries.pml_um + case.boundaries.padding_um
    x_min, x_max = min(xs) - margin, max(xs) + margin
    y_min, y_max = min(ys) - margin, max(ys) + margin
    center = (0.5 * (x_min + x_max), 0.5 * (y_min + y_max))
    shift = (-center[0], -center[1])
    shifted_vertices = tuple(
        tuple((x + shift[0], y + shift[1]) for x, y in polygon) for polygon in vertices
    )
    shifted_ports = tuple(
        Port(port.name, port.kind, (port.position[0] + shift[0], port.position[1] + shift[1]), port.tangent, port.width, port.mode_band, port.direction)
        for port in ports
    )
    natural_cell = (x_max - x_min, y_max - y_min)
    explicit_cell = case.boundaries.cell_size_um
    if explicit_cell is not None:
        if any(
            explicit_cell[axis] + tolerance < natural_cell[axis]
            for axis in (0, 1)
        ):
            raise ValueError(
                "explicit cell does not contain geometry with requested PML and padding"
            )
        cell = explicit_cell
    else:
        cell = natural_cell
    field = (cell[0] - 2 * case.boundaries.pml_um, cell[1] - 2 * case.boundaries.pml_um)
    return PathDeviceLayout(
        canonical,
        shifted_vertices,
        shifted_ports,
        cell,
        natural_cell,
        shift,
        (0.0, 0.0),
        field,
    )


def geometry_summary(case: DeviceCase) -> dict[str, object]:
    if case.geometry.kind == "circular_bend":
        return build_layout(case).to_record()
    return build_path_layout(case).to_record()
