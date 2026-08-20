"""Solver-neutral geometry for finite waveguide devices."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import numpy as np

from .case import DeviceCase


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


def geometry_summary(case: DeviceCase) -> dict[str, object]:
    return build_layout(case).to_record()
