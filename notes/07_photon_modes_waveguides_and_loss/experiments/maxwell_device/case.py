"""Validated input contract for finite-device Maxwell calculations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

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


class Solver(_FrozenModel):
    backend: Literal["meep"]
    profile: Literal["qualification", "production"]
    resolution: int = Field(ge=5, le=500)
    convergence_resolutions: list[int] = Field(min_length=2)
    decay_check_time: float = Field(gt=0)
    decay_by: float = Field(gt=0, lt=1)

    @field_validator("convergence_resolutions")
    @classmethod
    def _strictly_increasing(cls, values: list[int]) -> list[int]:
        if any(value < 5 for value in values):
            raise ValueError("convergence resolutions must be at least 5")
        if any(right <= left for left, right in zip(values, values[1:])):
            raise ValueError("convergence resolutions must be strictly increasing")
        return values


class Outputs(_FrozenModel):
    fields: bool
    plots: bool


class Acceptance(_FrozenModel):
    max_resolution_transmission_drift: float = Field(gt=0, lt=1)
    power_tolerance: float = Field(gt=0, lt=1)
    minimum_mode_purity: float = Field(ge=0, le=1)


class DeviceCase(_FrozenModel):
    schema_version: Literal[1]
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    analysis_type: Literal["waveguide_bend_2d"]
    research_experiment: bool
    geometry: CircularBendGeometry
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
        if self.source.transverse_span_um <= self.geometry.width_um:
            raise ValueError("source span must exceed the waveguide width")
        return self

    def canonical_record(self) -> dict[str, object]:
        return self.model_dump(mode="json")


def load_case(path: Path) -> DeviceCase:
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    return DeviceCase.model_validate(record)
