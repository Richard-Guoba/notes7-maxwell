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


def _quantity_contract(unit: str, *values: object) -> tuple[object, ...]:
    return ("quantity", unit, values or None)


_COMPLEX = ("complex",)
_POSITIVE_INT = ("positive-int",)
_SHA256 = ("sha256",)
_PRODUCTION_BACKEND = {
    "scipy-analytic": ("enum", ("scipy-analytic", "auto")),
    "femwell-2d": ("enum", ("femwell-2d", "auto")),
    "dolfinx-3d": ("enum", ("dolfinx-3d", "auto")),
}


def _solver_contract(backend: str, **extra: object) -> dict[str, object]:
    return {
        "backend": _PRODUCTION_BACKEND[backend],
        "profile": ("enum", ("production",)),
        "target_modes": _POSITIVE_INT,
        **extra,
    }


_VECTOR_SOURCE = {
    "waist_x": _quantity_contract("um"),
    "waist_y": _quantity_contract("um"),
    "offset_x": _quantity_contract("um"),
    "offset_y": _quantity_contract("um"),
    "jones_x": _COMPLEX,
    "jones_y": _COMPLEX,
}


_SEMANTIC_CONTRACTS: dict[tuple[str, str], dict[str, object]] = {
    ("analytic_mode", "circular_step_index"): {
        "geometry": {
            "kind": "circular_step_index",
            "radius": _quantity_contract("um"),
        },
        "materials": {
            "core_refractive_index": _quantity_contract("1"),
            "cladding_refractive_index": _quantity_contract("1"),
        },
        "wavelength": {"vacuum": _quantity_contract("um")},
        "boundary_conditions": {"radial": "decay_at_infinity"},
        "source": {
            "polarization": _quantity_contract("label", "LP01"),
            "gaussian_width": _quantity_contract("um"),
            "amplitude": _COMPLEX,
        },
        "solver": _solver_contract("scipy-analytic"),
        "outputs": {"fields": True, "plots": True},
    },
    ("analytic_mode", "symmetric_slab"): {
        "geometry": {
            "kind": "symmetric_slab",
            "half_width": _quantity_contract("um"),
        },
        "materials": {
            "core_refractive_index": _quantity_contract("1"),
            "cladding_refractive_index": _quantity_contract("1"),
        },
        "wavelength": {"vacuum": _quantity_contract("um")},
        "boundary_conditions": {"transverse": "decay_at_infinity"},
        "source": {
            "polarization": _quantity_contract("label", "TE"),
            "gaussian_width": _quantity_contract("um"),
            "lateral_offset": _quantity_contract("um"),
            "relative_phase": _quantity_contract("rad"),
            "amplitude": _COMPLEX,
        },
        "solver": _solver_contract(
            "scipy-analytic",
            root_tolerance=_quantity_contract("1"),
            domain_half_width=_quantity_contract("um"),
            grid_spacing=_quantity_contract("um"),
        ),
        "outputs": {"fields": True, "plots": True},
    },
    ("waveguide_mode_2d", "symmetric_slab"): {
        "geometry": {
            "kind": "symmetric_slab",
            "half_width": _quantity_contract("um"),
        },
        "materials": {
            "core_index": _quantity_contract("1"),
            "cladding_index": _quantity_contract("1"),
        },
        "wavelength": {"vacuum_wavelength": _quantity_contract("um")},
        "boundary_conditions": {"transverse": "decay_at_infinity"},
        "source": {
            "polarization": _quantity_contract("label", "TE"),
            "gaussian_width": _quantity_contract("um"),
            "lateral_offset": _quantity_contract("um"),
            "relative_phase": _quantity_contract("rad"),
        },
        "solver": _solver_contract(
            "femwell-2d", accepted_parameter_sha256=_SHA256
        ),
        "outputs": {"fields": True, "plots": True, "mesh": False},
    },
    ("waveguide_mode_2d", "rectangular_waveguide"): {
        "geometry": {
            "kind": "rectangular_waveguide",
            "width": _quantity_contract("um"),
            "height": _quantity_contract("um"),
            "corner_radius": _quantity_contract("um"),
        },
        "materials": {
            "core_index": _quantity_contract("1"),
            "upper_cladding_index": _quantity_contract("1"),
            "lower_cladding_index": _quantity_contract("1"),
            "substrate_index": _quantity_contract("1"),
        },
        "wavelength": {"vacuum_wavelength": _quantity_contract("um")},
        "boundary_conditions": {
            "outer": "finite_cladding_dirichlet",
            "longitudinal": "modal_ansatz",
        },
        "source": dict(_VECTOR_SOURCE),
        "solver": _solver_contract(
            "femwell-2d", accepted_parameter_sha256=_SHA256
        ),
        "outputs": {"fields": True, "plots": True, "mesh": True},
    },
    ("waveguide_mode_2d", "triangular_waveguide"): {
        "geometry": {
            "kind": "triangular_waveguide",
            "base_width": _quantity_contract("um"),
            "height": _quantity_contract("um"),
            "orientation_angle": _quantity_contract("deg"),
            "corner_radius": _quantity_contract("um"),
        },
        "materials": {
            "core_index": _quantity_contract("1"),
            "cladding_index": _quantity_contract("1"),
            "substrate_index": _quantity_contract("1"),
        },
        "wavelength": {"vacuum_wavelength": _quantity_contract("um")},
        "boundary_conditions": {
            "outer": "finite_cladding_dirichlet",
            "longitudinal": "modal_ansatz",
        },
        "source": dict(_VECTOR_SOURCE),
        "solver": _solver_contract(
            "femwell-2d", accepted_parameter_sha256=_SHA256
        ),
        "outputs": {"fields": True, "plots": True, "mesh": True},
    },
    ("coupled_waveguide_mode_2d", "uniform_rectangular_pair"): {
        "geometry": {
            "kind": "uniform_rectangular_pair",
            "guide_a_experiment": _quantity_contract("experiment-id", "1C"),
            "guide_b_experiment": _quantity_contract("experiment-id", "1C"),
            "edge_gap": _quantity_contract("um"),
            "lateral_offset": _quantity_contract("um"),
            "vertical_offset": _quantity_contract("um"),
            "width_mismatch": _quantity_contract("um"),
            "height_mismatch": _quantity_contract("um"),
        },
        "materials": {
            "guide_a_material_model": _quantity_contract("label", "SiN/SiO2"),
            "guide_b_material_model": _quantity_contract("label", "SiN/SiO2"),
            "index_mismatch": _quantity_contract("1"),
        },
        "wavelength": {"vacuum_wavelength": _quantity_contract("um")},
        "boundary_conditions": {
            "outer": "finite_cladding_dirichlet",
            "longitudinal": "coupled_modal_ansatz",
        },
        "source": {
            "excited_guide": _quantity_contract("label", "A", "B"),
            "guide_a_amplitude": _COMPLEX,
            "guide_b_amplitude": _COMPLEX,
            "relative_phase": _quantity_contract("rad"),
            "polarization": _quantity_contract("label", "quasi-TE"),
        },
        "solver": _solver_contract(
            "femwell-2d",
            accepted_parameter_sha256=_SHA256,
            accepted_guide_parameter_sha256=_SHA256,
        ),
        "outputs": {"fields": True, "plots": True, "mesh": True},
    },
    ("cavity_eigenmode_3d", "rectangular_pec_cavity"): {
        "geometry": {
            "kind": "rectangular_pec_cavity",
            "length_x": _quantity_contract("mm"),
            "length_y": _quantity_contract("mm"),
            "length_z": _quantity_contract("mm"),
        },
        "materials": {
            "medium": "vacuum",
            "relative_permittivity": _quantity_contract("1"),
            "relative_permeability": _quantity_contract("1"),
        },
        "wavelength": {"reference_frequency": _quantity_contract("GHz")},
        "boundary_conditions": {
            name: "pec"
            for name in ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max")
        },
        "source": {
            "target_mode": {"family": "TE", "indices": [1, 0, 1]},
        },
        "solver": _solver_contract(
            "dolfinx-3d",
            target_mode={"family": "TE", "indices": [1, 0, 1]},
            element_family="N1curl",
            element_order=1,
            mesh_levels={
                level: {"characteristic_length": _quantity_contract("mm")}
                for level in ("coarse", "medium", "fine")
            },
        ),
        "outputs": {"fields": True, "mesh": True, "plots": True},
    },
}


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


def _exact_literal_match(value: object, expected: object) -> bool:
    """Compare semantic literals without Python's bool/int coercion."""
    if isinstance(expected, list):
        return (
            isinstance(value, list)
            and len(value) == len(expected)
            and all(
                _exact_literal_match(actual, required)
                for actual, required in zip(value, expected, strict=True)
            )
        )
    return type(value) is type(expected) and value == expected


def _validate_semantic_node(value: object, contract: object, path: str) -> None:
    if isinstance(contract, Mapping):
        actual = _mapping(value, path)
        unknown = sorted(set(actual) - set(contract))
        if unknown:
            raise CaseValidationError(f"unsupported backend field: {path}.{unknown[0]}")
        missing = sorted(set(contract) - set(actual))
        if missing:
            raise CaseValidationError(f"required backend field is missing: {path}.{missing[0]}")
        for name, child_contract in contract.items():
            _validate_semantic_node(actual[name], child_contract, f"{path}.{name}")
        return
    if isinstance(contract, list):
        if not _exact_literal_match(value, contract):
            raise CaseValidationError(f"{path} must be exactly {contract}")
        return
    if isinstance(contract, tuple):
        tag = contract[0]
        if tag == "quantity":
            quantity = _mapping(value, path)
            unknown = sorted(set(quantity) - {"value", "unit"})
            if unknown:
                raise CaseValidationError(f"unsupported backend field: {path}.{unknown[0]}")
            if set(quantity) != {"value", "unit"}:
                missing = sorted({"value", "unit"} - set(quantity))[0]
                raise CaseValidationError(f"required backend field is missing: {path}.{missing}")
            if quantity["unit"] != contract[1]:
                raise CaseValidationError(
                    f"{path}.unit must be {contract[1]}, found {quantity['unit']}"
                )
            allowed = contract[2]
            quantity_value = quantity["value"]
            if allowed is None:
                if not _finite_number(quantity_value):
                    raise CaseValidationError(
                        f"{path}.value must be a finite number"
                    )
            elif not any(
                _exact_literal_match(quantity_value, candidate)
                for candidate in allowed
            ):
                raise CaseValidationError(
                    f"{path}.value is unsupported: {quantity_value}"
                )
            return
        if tag == "complex":
            components = _mapping(value, path)
            if set(components) != {"real", "imag"}:
                raise CaseValidationError(f"{path} must contain exactly real and imag")
            for component in ("real", "imag"):
                if not _finite_number(components[component]):
                    raise CaseValidationError(
                        f"{path}.{component} must be a finite number"
                    )
            return
        if tag == "positive-int":
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise CaseValidationError(f"{path} must be a positive integer")
            return
        if tag == "sha256":
            if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise CaseValidationError(f"{path} must be a lowercase SHA-256 digest")
            return
        if tag == "enum":
            if not any(
                _exact_literal_match(value, candidate) for candidate in contract[1]
            ):
                raise CaseValidationError(f"{path} is unsupported: {value}")
            return
        raise AssertionError(f"unknown semantic contract tag: {tag}")
    if not _exact_literal_match(value, contract):
        if path == "solver.element_order":
            raise CaseValidationError("solver.element_order supports Nedelec order one only")
        raise CaseValidationError(f"{path} must be {contract!r}, found {value!r}")


def _validate_backend_semantics(
    analysis_type: str, sections: Mapping[str, Mapping[str, Any]]
) -> None:
    geometry_kind = sections["geometry"].get("kind")
    contract = _SEMANTIC_CONTRACTS.get((analysis_type, geometry_kind))
    if contract is None:
        raise CaseValidationError(
            "unsupported backend semantics: "
            f"analysis_type={analysis_type}, geometry.kind={geometry_kind}"
        )
    for section, section_contract in contract.items():
        _validate_semantic_node(sections[section], section_contract, section)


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
    semantic_sections = dict(sections)
    semantic_sections["solver"] = solver
    _validate_backend_semantics(analysis_type, semantic_sections)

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
