"""Serializable backend-neutral Maxwell case and result models."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math
from typing import Any, Mapping


class CaseValidationError(ValueError):
    """Raised when a versioned Maxwell case violates its input contract."""


_SI_FACTORS = {
    "1": 1.0,
    "m": 1.0,
    "mm": 1e-3,
    "um": 1e-6,
    "nm": 1e-9,
    "Hz": 1.0,
    "GHz": 1e9,
    "THz": 1e12,
    "s": 1.0,
    "rad": 1.0,
}


@dataclass(frozen=True)
class Quantity:
    """A finite scalar carrying an explicit unit."""

    value: float
    unit: str

    def to_si(self) -> float:
        try:
            factor = _SI_FACTORS[self.unit]
        except KeyError as error:
            raise CaseValidationError(f"unsupported unit: {self.unit}") from error
        converted = float(self.value) * factor
        if not math.isfinite(converted):
            raise CaseValidationError("quantity must convert to a finite SI value")
        return converted


@dataclass(frozen=True)
class ComplexValue:
    """An unambiguous JSON-compatible complex scalar."""

    real: float
    imag: float

    def as_complex(self) -> complex:
        return complex(self.real, self.imag)

    def materialized_record(self) -> dict[str, float]:
        return {"real": float(self.real), "imag": float(self.imag)}


@dataclass(frozen=True)
class MaxwellCase:
    """A validated and fully defaulted schema-version-1 solver request."""

    schema_version: int
    case_id: str
    analysis_type: str
    geometry: Mapping[str, Any]
    materials: Mapping[str, Any]
    wavelength: Mapping[str, Any]
    boundary_conditions: Mapping[str, Any]
    source: Mapping[str, Any]
    solver: Mapping[str, Any]
    outputs: Mapping[str, Any]
    acceptance: Mapping[str, Any]

    def materialized_record(self) -> dict[str, Any]:
        return deepcopy(
            {
                "schema_version": self.schema_version,
                "case_id": self.case_id,
                "analysis_type": self.analysis_type,
                "geometry": dict(self.geometry),
                "materials": dict(self.materials),
                "wavelength": dict(self.wavelength),
                "boundary_conditions": dict(self.boundary_conditions),
                "source": dict(self.source),
                "solver": dict(self.solver),
                "outputs": dict(self.outputs),
                "acceptance": dict(self.acceptance),
            }
        )


@dataclass(frozen=True)
class BackendResult:
    """Ordinary arrays and metadata returned across a backend boundary."""

    case_id: str
    analysis_type: str
    backend_name: str
    metrics: Mapping[str, Any]
    arrays: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

