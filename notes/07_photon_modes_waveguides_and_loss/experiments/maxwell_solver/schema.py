"""Strict schema-version-1 validation for Maxwell solver cases."""

from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping

from .model import CaseValidationError, MaxwellCase


SUPPORTED_ANALYSIS_TYPES = frozenset(
    {
        "analytic_mode",
        "waveguide_mode_2d",
        "coupled_waveguide_mode_2d",
        "cavity_eigenmode_3d",
    }
)

_TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "case_id",
        "analysis_type",
        "geometry",
        "materials",
        "wavelength",
        "boundary_conditions",
        "source",
        "solver",
        "outputs",
        "acceptance",
    }
)
_MAPPING_KEYS = (
    "geometry",
    "materials",
    "wavelength",
    "boundary_conditions",
    "source",
    "solver",
    "outputs",
    "acceptance",
)
_CASE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_POSITIVE_MATERIAL_TOKENS = ("index", "permittivity", "permeability")
_POSITIVE_GEOMETRY_TOKENS = (
    "radius",
    "width",
    "height",
    "length",
    "diameter",
    "thickness",
    "gap",
)
_ACCEPTANCE_OPERATORS = frozenset({"lt", "le", "gt", "ge", "eq"})
_NONNEGATIVE_QUANTITY_NAMES = frozenset(
    {"corner_radius", "index_mismatch", "pml_thickness"}
)


def _finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _mapping(value: object, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CaseValidationError(f"{path} must be an object")
    return value


def _validate_tree(value: object, path: str) -> None:
    if isinstance(value, Mapping):
        has_real = "real" in value
        has_imag = "imag" in value
        if has_real or has_imag:
            if not has_real:
                raise CaseValidationError(f"{path}.real is required")
            if not has_imag:
                raise CaseValidationError(f"{path}.imag is required")
            for component in ("real", "imag"):
                if not _finite_number(value[component]):
                    raise CaseValidationError(
                        f"{path}.{component} must be a finite number"
                    )
        if "value" in value:
            if "unit" not in value:
                raise CaseValidationError(f"{path}.unit is required")
            if not isinstance(value["unit"], str) or not value["unit"].strip():
                raise CaseValidationError(f"{path}.unit must be a non-empty string")
            quantity_value = value["value"]
            if isinstance(quantity_value, (int, float)) and not _finite_number(
                quantity_value
            ):
                raise CaseValidationError(f"{path}.value must be a finite number")
        for key, child in value.items():
            if not isinstance(key, str) or not key:
                raise CaseValidationError(f"{path} contains an invalid key")
            _validate_tree(child, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _validate_tree(child, f"{path}[{index}]")
        return
    if isinstance(value, float) and not math.isfinite(value):
        raise CaseValidationError(f"{path} must be finite")


def _validate_positive_quantities(
    section: Mapping[str, Any], section_path: str, tokens: tuple[str, ...]
) -> None:
    for name, value in section.items():
        path = f"{section_path}.{name}"
        if isinstance(value, Mapping):
            if "value" in value and any(token in name.lower() for token in tokens):
                candidate = value["value"]
                normalized_name = name.lower()
                nonnegative = (
                    normalized_name in _NONNEGATIVE_QUANTITY_NAMES
                    or normalized_name.endswith("_mismatch")
                )
                invalid = (
                    not _finite_number(candidate)
                    or float(candidate) < 0.0
                    or (float(candidate) == 0.0 and not nonnegative)
                )
                if invalid:
                    requirement = "nonnegative" if nonnegative else "positive"
                    raise CaseValidationError(
                        f"{path}.value must be {requirement}"
                    )
            _validate_positive_quantities(value, path, tokens)


def _validate_acceptance(acceptance: Mapping[str, Any]) -> None:
    for name, declaration in acceptance.items():
        path = f"acceptance.{name}"
        declaration = _mapping(declaration, path)
        operator = declaration.get("operator")
        if operator not in _ACCEPTANCE_OPERATORS:
            raise CaseValidationError(f"{path}.operator is unsupported: {operator}")
        if not _finite_number(declaration.get("limit")):
            raise CaseValidationError(f"{path}.limit must be a finite number")


def validate_case(data: Mapping[str, Any]) -> MaxwellCase:
    """Validate and materialize a schema-version-1 case without mutating input."""
    raw = _mapping(data, "case")
    unknown = sorted(set(raw) - _TOP_LEVEL_KEYS)
    if unknown:
        raise CaseValidationError(f"unknown top-level key: {unknown[0]}")
    missing = sorted(_TOP_LEVEL_KEYS - set(raw))
    if missing:
        raise CaseValidationError(f"missing top-level key: {missing[0]}")

    if raw["schema_version"] != 1 or isinstance(raw["schema_version"], bool):
        raise CaseValidationError("schema_version must be exactly 1")
    case_id = raw["case_id"]
    if not isinstance(case_id, str) or _CASE_ID.fullmatch(case_id) is None:
        raise CaseValidationError("case_id must use lowercase letters, digits, _ or -")
    analysis_type = raw["analysis_type"]
    if analysis_type not in SUPPORTED_ANALYSIS_TYPES:
        raise CaseValidationError(f"unsupported analysis_type: {analysis_type}")

    sections = {name: _mapping(raw[name], name) for name in _MAPPING_KEYS}
    if not sections["boundary_conditions"]:
        raise CaseValidationError("boundary_conditions must be non-empty")
    _validate_tree(raw, "case")
    _validate_positive_quantities(
        sections["materials"], "materials", _POSITIVE_MATERIAL_TOKENS
    )
    _validate_positive_quantities(
        sections["geometry"], "geometry", _POSITIVE_GEOMETRY_TOKENS
    )
    _validate_positive_quantities(
        sections["wavelength"], "wavelength", ("wavelength", "vacuum", "frequency")
    )
    _validate_acceptance(sections["acceptance"])

    solver = {"backend": "auto", "profile": "production"}
    solver.update(deepcopy(dict(sections["solver"])))
    target_modes = solver.get("target_modes")
    if target_modes is not None and (
        not isinstance(target_modes, int)
        or isinstance(target_modes, bool)
        or target_modes < 1
    ):
        raise CaseValidationError("solver.target_modes must be a positive integer")

    return MaxwellCase(
        schema_version=1,
        case_id=case_id,
        analysis_type=analysis_type,
        geometry=deepcopy(dict(sections["geometry"])),
        materials=deepcopy(dict(sections["materials"])),
        wavelength=deepcopy(dict(sections["wavelength"])),
        boundary_conditions=deepcopy(dict(sections["boundary_conditions"])),
        source=deepcopy(dict(sections["source"])),
        solver=solver,
        outputs=deepcopy(dict(sections["outputs"])),
        acceptance=deepcopy(dict(sections["acceptance"])),
    )


def _reject_json_constant(value: str) -> None:
    raise CaseValidationError(f"non-standard JSON numeric constant: {value}")


def load_case(path: Path) -> MaxwellCase:
    """Load strict JSON and return a validated, materialized case."""
    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=_reject_json_constant,
        )
    except CaseValidationError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise CaseValidationError(f"cannot load case JSON {path}: {error}") from error
    return validate_case(_mapping(data, "case"))
