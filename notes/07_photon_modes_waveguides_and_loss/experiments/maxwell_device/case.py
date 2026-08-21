"""Validated input contract for finite-device Maxwell calculations."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CircularBendGeometry(_FrozenModel):
    kind: Literal["circular_bend"]
    radius_um: float = Field(gt=0)
    width_um: float = Field(gt=0)
    bend_angle_degrees: float
    arc_segments: int = Field(ge=8, le=2048)
    input_length_um: float = Field(gt=0)
    output_length_um: float = Field(gt=0)

    @model_validator(mode="after")
    def _validate_supported_bend(self) -> "CircularBendGeometry":
        if self.radius_um <= 0.5 * self.width_um:
            raise ValueError("bend radius must exceed half the waveguide width")
        if abs(self.bend_angle_degrees - 90.0) > 1e-12:
            raise ValueError("the first workflow supports a 90 degree bend only")
        return self


class _PathBase(_FrozenModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    width_um: float | tuple[float, ...]
    samples: int = Field(ge=2, le=10001)
    minimum_radius_um: float | None = Field(default=None, gt=0)

    @field_validator("width_um")
    @classmethod
    def _positive_width(cls, value: float | tuple[float, ...]):
        values = (value,) if isinstance(value, (int, float)) else value
        if not values or any(item <= 0 for item in values):
            raise ValueError("path width must be positive")
        return value


class StraightPath(_PathBase):
    kind: Literal["straight"]
    start: tuple[float, float]
    end: tuple[float, float]


class CircularPath(_PathBase):
    kind: Literal["circular"]
    center: tuple[float, float]
    radius_um: float = Field(gt=0)
    start_angle_rad: float
    sweep_angle_rad: float


class SinePath(_PathBase):
    kind: Literal["sine"]
    start: tuple[float, float]
    length_um: float = Field(gt=0)
    amplitude_um: float
    cycles: float = 1.0
    angle_rad: float = 0.0


class SBendPath(_PathBase):
    kind: Literal["s_bend"]
    start: tuple[float, float]
    length_um: float = Field(gt=0)
    offset_um: float
    angle_rad: float = 0.0


class EulerPath(_PathBase):
    kind: Literal["euler"]
    start: tuple[float, float]
    length_um: float = Field(gt=0)
    start_tangent: tuple[float, float]
    end_curvature_per_um: float
    start_curvature_per_um: float = 0.0


class PolynomialPath(_PathBase):
    kind: Literal["polynomial"]
    x_coefficients: tuple[float, ...]
    y_coefficients: tuple[float, ...]
    parameter_start: float = 0.0
    parameter_end: float = 1.0


class SplinePath(_PathBase):
    kind: Literal["spline"]
    control_points: tuple[tuple[float, float], ...]


PathDefinition = Annotated[
    StraightPath | CircularPath | SinePath | SBendPath | EulerPath | PolynomialPath | SplinePath,
    Field(discriminator="kind"),
]


class ArbitraryPolygon(_FrozenModel):
    kind: Literal["polygon"]
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    vertices: tuple[tuple[float, float], ...]


class GdsPolygons(_FrozenModel):
    kind: Literal["gds"]
    path: str
    cell_name: str
    layer: int | None = Field(default=None, ge=0)
    datatype: int | None = Field(default=None, ge=0)
    scale: float = Field(default=1.0, gt=0)


PolygonDefinition = Annotated[ArbitraryPolygon | GdsPolygons, Field(discriminator="kind")]


class PathLayoutGeometry(_FrozenModel):
    kind: Literal["path_layout"]
    sampling_density: int = Field(ge=2, le=10001)
    geometric_tolerance_um: float = Field(gt=0)
    paths: tuple[PathDefinition, ...] = ()
    polygons: tuple[PolygonDefinition, ...] = ()

    @model_validator(mode="after")
    def _not_empty(self) -> "PathLayoutGeometry":
        if not self.paths and not self.polygons:
            raise ValueError("path layout requires at least one path or polygon")
        return self


class ModeBandRecord(_FrozenModel):
    first: int = Field(ge=1)
    last: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> "ModeBandRecord":
        if self.last < self.first:
            raise ValueError("mode band must be ordered")
        return self


class PortRecord(_FrozenModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    kind: Literal["input", "output"]
    position_um: tuple[float, float]
    tangent: tuple[float, float]
    width_um: float = Field(gt=0)
    direction: Literal["toward_device", "away_from_device"]
    role: Literal["active_input", "unexcited_input_return", "forward_output"] | None = None
    mode_band: ModeBandRecord
    path_name: str | None = None
    sample_index: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _path_reference_complete(self) -> "PortRecord":
        if (self.path_name is None) != (self.sample_index is None):
            raise ValueError("path_name and sample_index must be supplied together")
        if self.kind == "input" and self.direction != "toward_device":
            raise ValueError("input ports must point toward the device")
        if self.kind == "output" and self.direction != "away_from_device":
            raise ValueError("output ports must point away from the device")
        if self.role == "active_input" and self.kind != "input":
            raise ValueError("active_input role requires an input port")
        if self.role in {"unexcited_input_return", "forward_output"} and self.kind != "output":
            raise ValueError("return and forward roles require output ports")
        return self


class Materials(_FrozenModel):
    core_epsilon: float = Field(gt=0)
    cladding_epsilon: float = Field(gt=0)

    @model_validator(mode="after")
    def _validate_index_guiding(self) -> "Materials":
        if self.core_epsilon <= self.cladding_epsilon:
            raise ValueError("core epsilon must exceed cladding epsilon")
        return self


class Wavelength(_FrozenModel):
    center_um: float = Field(gt=0)
    fractional_bandwidth: float = Field(gt=0, le=1)


class Source(_FrozenModel):
    polarization: Literal["Ez"]
    mode_band: int = Field(ge=1)
    transverse_span_um: float = Field(gt=0)


class Boundaries(_FrozenModel):
    pml_um: float = Field(gt=0)
    padding_um: float = Field(gt=0)
    cell_size_um: tuple[float, float] | None = None

    @field_validator("cell_size_um")
    @classmethod
    def _positive_cell_size(
        cls, value: tuple[float, float] | None
    ) -> tuple[float, float] | None:
        if value is not None and any(
            not math.isfinite(component) or component <= 0.0 for component in value
        ):
            raise ValueError("cell dimensions must be finite and positive")
        return value


class Solver(_FrozenModel):
    backend: Literal["meep"]
    profile: Literal["qualification", "production"]
    resolution: int = Field(ge=5, le=500)
    convergence_resolutions: list[int] = Field(min_length=2)
    decay_check_time: float = Field(gt=0)
    decay_by: float = Field(gt=0, lt=1)
    monitor_displacements_um: dict[str, float] = Field(default_factory=dict)

    @field_validator("convergence_resolutions")
    @classmethod
    def _strictly_increasing(cls, values: list[int]) -> list[int]:
        if any(value < 5 for value in values):
            raise ValueError("convergence resolutions must be at least 5")
        if any(right <= left for left, right in zip(values, values[1:])):
            raise ValueError("convergence resolutions must be strictly increasing")
        return values

    @field_validator("monitor_displacements_um")
    @classmethod
    def _finite_monitor_displacements(cls, values: dict[str, float]) -> dict[str, float]:
        if any(not name or not name.strip() for name in values):
            raise ValueError("monitor displacement names must not be empty")
        if any(not math.isfinite(float(value)) for value in values.values()):
            raise ValueError("monitor displacements must be finite")
        return values


class Outputs(_FrozenModel):
    fields: bool
    plots: bool


class Acceptance(_FrozenModel):
    max_resolution_transmission_drift: float = Field(gt=0, lt=1)
    power_tolerance: float = Field(gt=0, lt=1)
    minimum_mode_purity: float = Field(ge=0, le=1)


class DeviceCase(_FrozenModel):
    schema_version: Literal[1, 2]
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    analysis_type: Literal["waveguide_bend_2d", "waveguide_device_2d"]
    research_experiment: bool
    dimensional_model: Literal["2d_scalar_ez"] = "2d_scalar_ez"
    geometry: Annotated[CircularBendGeometry | PathLayoutGeometry, Field(discriminator="kind")]
    ports: tuple[PortRecord, ...] = ()
    materials: Materials
    wavelength: Wavelength
    source: Source
    boundaries: Boundaries
    solver: Solver
    outputs: Outputs
    acceptance: Acceptance
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _protect_qualification_status(self) -> "DeviceCase":
        if self.solver.profile == "qualification" and self.research_experiment:
            raise ValueError("qualification cases cannot claim research status")
        if isinstance(self.geometry, CircularBendGeometry):
            if self.source.transverse_span_um <= self.geometry.width_um:
                raise ValueError("source span must exceed the waveguide width")
        else:
            if self.schema_version != 2 or self.analysis_type != "waveguide_device_2d":
                raise ValueError("path layouts require schema version 2 waveguide_device_2d")
            if not self.ports:
                raise ValueError("path layouts require typed ports")
            if sum(port.kind == "input" for port in self.ports) != 1:
                raise ValueError("one single-input excitation must be configured")
            if not any(port.kind == "output" for port in self.ports):
                raise ValueError("at least one output port must be configured")
            if len({port.name for port in self.ports}) != len(self.ports):
                raise ValueError("port names must be unique")
            roles = [port.role for port in self.ports]
            if any(role is not None for role in roles):
                if any(role is None for role in roles):
                    raise ValueError("explicit port roles must cover every port")
                if roles.count("active_input") != 1 or "forward_output" not in roles:
                    raise ValueError("explicit roles require one active input and a forward output")
            if self.source.transverse_span_um <= max(port.width_um for port in self.ports):
                raise ValueError("source span must exceed every port width")
            from .geometry import build_path_layout

            build_path_layout(self, validate_ports=True)
            by_port = {port.name: port for port in self.ports}
            by_path = {path.name: path for path in self.geometry.paths}
            tolerance = self.geometry.geometric_tolerance_um
            for name, displacement in self.solver.monitor_displacements_um.items():
                port = by_port.get(name)
                if port is None:
                    raise ValueError(f"unknown monitor port: {name}")
                path = by_path.get(str(port.path_name))
                if path is None or path.kind != "straight":
                    raise ValueError(
                        f"monitor {name} must remain on the same uniform straight lead"
                    )
                direction_sign = 1.0 if port.kind == "input" else -1.0
                target = (
                    port.position_um[0]
                    + direction_sign * float(displacement) * port.tangent[0],
                    port.position_um[1]
                    + direction_sign * float(displacement) * port.tangent[1],
                )
                segment = (path.end[0] - path.start[0], path.end[1] - path.start[1])
                length_squared = segment[0] ** 2 + segment[1] ** 2
                relative = (target[0] - path.start[0], target[1] - path.start[1])
                cross = abs(relative[0] * segment[1] - relative[1] * segment[0])
                projection = relative[0] * segment[0] + relative[1] * segment[1]
                if (
                    cross > tolerance * math.sqrt(length_squared)
                    or projection < -tolerance
                    or projection > length_squared + tolerance
                ):
                    raise ValueError(
                        f"monitor {name} must remain on the same uniform straight lead"
                    )
        return self

    def canonical_record(self) -> dict[str, object]:
        record = self.model_dump(mode="json")
        if isinstance(self.geometry, PathLayoutGeometry):
            from .geometry import build_path_layout

            record["canonical_geometry"] = build_path_layout(self).canonical_geometry
        return record


def load_case(path: Path) -> DeviceCase:
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    geometry = record.get("geometry") if isinstance(record, dict) else None
    if isinstance(geometry, dict) and geometry.get("kind") == "path_layout":
        for polygon in geometry.get("polygons", []):
            if isinstance(polygon, dict) and polygon.get("kind") == "gds":
                source = Path(str(polygon.get("path", "")))
                if not source.is_absolute():
                    polygon["path"] = str((Path(path).parent / source).resolve())
    return DeviceCase.model_validate(record)
