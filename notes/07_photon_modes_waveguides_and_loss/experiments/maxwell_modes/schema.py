"""Versioned, backend-stable cross-section case schema."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Mapping

from .capabilities import supported_geometry_kinds


class ModeCaseValidationError(ValueError):
    """Raised before backend execution when a mode case is invalid."""


_TERMINOLOGY = {
    "e_m": "complex electric modal field E_m(x, y)",
    "h_m": "complex magnetic modal field H_m(x, y)",
    "Psi": "not produced; requires a source-weighted normalized modal reconstruction",
}


def quantity_um(record: Mapping[str, Any], path: str, *, allow_zero: bool = False) -> float:
    if not isinstance(record, Mapping) or record.get("unit") != "um":
        raise ModeCaseValidationError(f"{path} must be a quantity in um")
    try:
        value = float(record["value"])
    except (KeyError, TypeError, ValueError) as error:
        raise ModeCaseValidationError(f"{path}.value must be finite") from error
    if not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        adjective = "nonnegative" if allow_zero else "positive"
        raise ModeCaseValidationError(f"{path}.value must be finite and {adjective}")
    return value


def _positive_number(value: Any, path: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as error:
        raise ModeCaseValidationError(f"{path} must be finite and positive") from error
    if not math.isfinite(numeric) or numeric <= 0:
        raise ModeCaseValidationError(f"{path} must be finite and positive")
    return numeric


def _validate_shape(shape: Mapping[str, Any], path: str, *, nested: bool = False) -> None:
    if not isinstance(shape, Mapping):
        raise ModeCaseValidationError(f"{path} must be an object")
    kind = shape.get("kind")
    if kind not in supported_geometry_kinds():
        raise ModeCaseValidationError(f"unsupported geometry kind {kind!r}")
    if nested and kind in {"slot", "ridge", "multi_region"}:
        raise ModeCaseValidationError(f"{path}.kind={kind!r} is not a primitive region shape")
    fields = {
        "rectangular": ("width", "height"),
        "circular": ("radius",),
        "elliptical": ("radius_x", "radius_y"),
        "slot": ("rail_width", "height", "gap"),
        "ridge": ("base_width", "base_height", "ridge_width", "ridge_height"),
    }
    for field in fields.get(str(kind), ()):
        quantity_um(shape.get(field), f"{path}.{field}")
    if kind == "polygonal":
        if shape.get("vertex_unit") != "um":
            raise ModeCaseValidationError(f"{path}.vertex_unit must be 'um'")
        vertices = shape.get("vertices")
        if not isinstance(vertices, list) or len(vertices) < 3:
            raise ModeCaseValidationError(f"{path}.vertices must contain at least three points")
        if any(
            not isinstance(point, list)
            or len(point) != 2
            or any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in point)
            for point in vertices
        ):
            raise ModeCaseValidationError(f"{path}.vertices must contain finite [x, y] points")
    if kind == "multi_region":
        regions = shape.get("regions")
        if not isinstance(regions, list) or not regions:
            raise ModeCaseValidationError(f"{path}.regions must be a non-empty list")
        names: set[str] = set()
        for index, region in enumerate(regions):
            if not isinstance(region, Mapping):
                raise ModeCaseValidationError(f"{path}.regions[{index}] must be an object")
            name = region.get("name")
            if not isinstance(name, str) or not name or name in names or name == "cladding":
                raise ModeCaseValidationError(f"{path}.regions[{index}].name must be unique")
            names.add(name)
            _positive_number(region.get("refractive_index"), f"{path}.regions[{index}].refractive_index")
            _validate_shape(region.get("shape"), f"{path}.regions[{index}].shape", nested=True)


@dataclass(frozen=True)
class ModeCase:
    schema_version: int
    case_id: str
    geometry: Mapping[str, Any]
    materials: Mapping[str, Any]
    wavelength: Mapping[str, Any]
    solver: Mapping[str, Any]
    outputs: Mapping[str, Any]
    reference: Mapping[str, Any] | None
    terminology: Mapping[str, str]

    def materialized_record(self) -> dict[str, Any]:
        return deepcopy(
            {
                "schema_version": self.schema_version,
                "case_id": self.case_id,
                "geometry": dict(self.geometry),
                "materials": dict(self.materials),
                "wavelength": dict(self.wavelength),
                "solver": dict(self.solver),
                "outputs": dict(self.outputs),
                "reference": None if self.reference is None else dict(self.reference),
                "terminology": dict(self.terminology),
            }
        )


def validate_case(raw: Mapping[str, Any]) -> ModeCase:
    if not isinstance(raw, Mapping):
        raise ModeCaseValidationError("case must be a JSON object")
    record = deepcopy(dict(raw))
    if record.get("schema_version") != 1:
        raise ModeCaseValidationError("schema_version must be 1")
    case_id = record.get("case_id")
    if not isinstance(case_id, str) or not case_id or any(char.isspace() for char in case_id):
        raise ModeCaseValidationError("case_id must be a non-empty identifier without whitespace")
    _validate_shape(record.get("geometry"), "geometry")
    materials = record.get("materials")
    if not isinstance(materials, Mapping):
        raise ModeCaseValidationError("materials must be an object")
    cladding = _positive_number(materials.get("cladding_refractive_index"), "materials.cladding_refractive_index")
    if record["geometry"]["kind"] != "multi_region":
        core = _positive_number(materials.get("core_refractive_index"), "materials.core_refractive_index")
        if core <= cladding:
            raise ModeCaseValidationError("core refractive index must exceed cladding refractive index")
    quantity_um(record.get("wavelength"), "wavelength")
    solver = record.setdefault("solver", {})
    if not isinstance(solver, dict):
        raise ModeCaseValidationError("solver must be an object")
    defaults = {
        "backend": "femwell",
        "profile": "production",
        "mode_count": 4,
        "mesh_order": 1,
        "mesh_size": {"value": 0.08, "unit": "um"},
        "cladding_mesh_size": {"value": 0.25, "unit": "um"},
        "domain_width": {"value": 4.0, "unit": "um"},
        "domain_height": {"value": 4.0, "unit": "um"},
        "effective_index_guess": max(cladding + 0.1, 1.5),
        "field_grid_points": 81,
    }
    for key, value in defaults.items():
        solver.setdefault(key, value)
    if solver["backend"] != "femwell":
        raise ModeCaseValidationError(f"unsupported backend {solver['backend']!r}")
    if solver["profile"] not in {"test", "production"}:
        raise ModeCaseValidationError("solver.profile must be 'test' or 'production'")
    for name in ("mode_count", "mesh_order", "field_grid_points"):
        if type(solver[name]) is not int or solver[name] <= 0:
            raise ModeCaseValidationError(f"solver.{name} must be a positive integer")
    if solver["mesh_order"] not in {1, 2}:
        raise ModeCaseValidationError("solver.mesh_order must be 1 or 2")
    for name in ("mesh_size", "cladding_mesh_size", "domain_width", "domain_height"):
        quantity_um(solver[name], f"solver.{name}")
    _positive_number(solver["effective_index_guess"], "solver.effective_index_guess")
    outputs = record.setdefault("outputs", {"fields": True, "mesh": True})
    if not isinstance(outputs, Mapping):
        raise ModeCaseValidationError("outputs must be an object")
    reference = record.get("reference")
    if reference is not None:
        if not isinstance(reference, Mapping) or reference.get("metric") != "effective_index":
            raise ModeCaseValidationError("reference.metric must be 'effective_index'")
        _positive_number(reference.get("expected"), "reference.expected")
        _positive_number(reference.get("absolute_tolerance"), "reference.absolute_tolerance")
    return ModeCase(
        schema_version=1,
        case_id=case_id,
        geometry=record["geometry"],
        materials=materials,
        wavelength=record["wavelength"],
        solver=solver,
        outputs=outputs,
        reference=reference,
        terminology=_TERMINOLOGY,
    )


def load_case(path: Path | str) -> ModeCase:
    case_path = Path(path)
    try:
        raw = json.loads(case_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ModeCaseValidationError(f"cannot load case {case_path}: {error}") from error
    return validate_case(raw)
