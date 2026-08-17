import json
from collections.abc import Mapping
from math import isfinite
from numbers import Real
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {"planned", "smoke-test", "implemented"}
QUANTITY_SECTIONS = ("geometry", "materials", "wavelength", "source", "numerical")
REQUIRED_KEYS = {
    "experiment_id",
    "title",
    "status",
    "solver",
    *QUANTITY_SECTIONS,
    "requested_outputs",
}
POSITIVE_QUANTITY_NAMES = {
    "half_width",
    "width",
    "height",
    "base_width",
    "gaussian_width",
    "waist_x",
    "waist_y",
    "vacuum_wavelength",
    "domain_half_width",
    "domain_width",
    "domain_height",
    "grid_spacing",
    "mesh_size",
    "bulk_mesh_size",
    "core_mesh_size",
    "cladding_mesh_size",
    "gap_mesh_size",
    "corner_refinement_size",
    "edge_gap",
}
BOUND_BASELINE_EXPERIMENTS = {"1C", "1D", "2A"}


class ParameterRecordError(ValueError):
    pass


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


def _validate_finite_numbers(value: Any, quantity_path: str) -> None:
    if isinstance(value, Mapping):
        for name, nested_value in value.items():
            _validate_finite_numbers(nested_value, f"{quantity_path}.{name}")
    elif isinstance(value, (list, tuple)):
        for index, nested_value in enumerate(value):
            _validate_finite_numbers(nested_value, f"{quantity_path}[{index}]")
    elif isinstance(value, Real) and not _is_finite_number(value):
        raise ParameterRecordError(f"{quantity_path} must be finite")


def _validate_complex_amplitude(value: Any, quantity_path: str) -> None:
    if isinstance(value, str):
        encoded = value
    elif isinstance(value, Mapping) and set(value) == {"real", "imag"}:
        real = value["real"]
        imaginary = value["imag"]
        if not _is_finite_number(real) or not _is_finite_number(imaginary):
            raise ParameterRecordError(f"{quantity_path} complex components must be finite numbers")
        encoded = f"{real}{imaginary:+}j"
    else:
        raise ParameterRecordError(
            f"{quantity_path} must be a complex string or {{real, imag}} mapping"
        )
    try:
        amplitude = complex(encoded)
    except ValueError as error:
        raise ParameterRecordError(f"{quantity_path} must be a valid complex amplitude") from error
    if not isfinite(amplitude.real) or not isfinite(amplitude.imag):
        raise ParameterRecordError(f"{quantity_path} must be finite")


def quantity_value(record: Mapping[str, Any], section: str, name: str) -> Any:
    try:
        quantity = record[section][name]
    except (KeyError, TypeError) as error:
        raise ParameterRecordError(f"Missing quantity: {section}.{name}") from error
    if not isinstance(quantity, Mapping) or "value" not in quantity:
        raise ParameterRecordError(f"{section}.{name} requires a value")
    return quantity["value"]


def _validate_solver(solver: Any) -> None:
    if not isinstance(solver, Mapping) or not isinstance(solver.get("name"), str) or not solver["name"]:
        raise ParameterRecordError("solver requires a non-empty name")
    version = solver.get("version")
    if isinstance(version, str) and version:
        return
    if isinstance(version, Mapping) and version and all(
        isinstance(name, str) and name and isinstance(value, str) and value
        for name, value in version.items()
    ):
        return
    raise ParameterRecordError("solver version must be a non-empty string or string mapping")


def _validate_material_indices(record: Mapping[str, Any]) -> None:
    materials = record["materials"]
    core_index = quantity_value(record, "materials", "core_index") if "core_index" in materials else None
    if core_index is None:
        return
    if not _is_finite_number(core_index):
        raise ParameterRecordError("materials.core_index must be a finite number")
    for name, quantity in materials.items():
        if name.endswith("cladding_index"):
            cladding_index = quantity["value"]
            if not _is_finite_number(cladding_index):
                raise ParameterRecordError(f"materials.{name} must be a finite number")
            if core_index <= cladding_index:
                raise ParameterRecordError("core refractive index must exceed each cladding index")


def validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]:
    missing = sorted(REQUIRED_KEYS.difference(record))
    if missing:
        raise ParameterRecordError(f"Missing required keys: {', '.join(missing)}")
    if record["status"] not in ALLOWED_STATUSES:
        raise ParameterRecordError(f"Invalid status: {record['status']}")
    _validate_solver(record["solver"])
    for section_name in QUANTITY_SECTIONS:
        section = record[section_name]
        if not isinstance(section, Mapping) or not section:
            raise ParameterRecordError(f"{section_name} must be a non-empty mapping")
        for quantity_name, quantity in section.items():
            if not isinstance(quantity, Mapping):
                raise ParameterRecordError(f"{section_name}.{quantity_name} must be a mapping")
            if "value" not in quantity or not quantity.get("unit"):
                raise ParameterRecordError(
                    f"{section_name}.{quantity_name} requires value and unit"
                )
            if quantity["value"] is None and quantity.get("selection_status") != "unselected":
                raise ParameterRecordError(
                    f"{section_name}.{quantity_name} null value must be explicitly unselected"
                )
            if record["status"] == "implemented" and quantity["value"] is None:
                raise ParameterRecordError(
                    f"implemented records require {section_name}.{quantity_name}"
                )
            if quantity["value"] is not None:
                _validate_finite_numbers(quantity["value"], f"{section_name}.{quantity_name}")
                if quantity["unit"] == "complex-amplitude":
                    _validate_complex_amplitude(quantity["value"], f"{section_name}.{quantity_name}")
                if quantity_name in POSITIVE_QUANTITY_NAMES:
                    if not _is_finite_number(quantity["value"]) or quantity["value"] <= 0:
                        raise ParameterRecordError(
                            f"{section_name}.{quantity_name} must be a positive finite number"
                        )
    _validate_material_indices(record)
    outputs = record["requested_outputs"]
    if not isinstance(outputs, list) or not outputs or not all(
        isinstance(item, str) and item for item in outputs
    ):
        raise ParameterRecordError("requested_outputs must be a non-empty string list")
    return dict(record)


def validate_accepted_baseline_physics(record: Mapping[str, Any]) -> dict[str, Any]:
    validated = validate_parameter_record(record)
    if validated["experiment_id"] not in BOUND_BASELINE_EXPERIMENTS:
        return validated
    pml_thickness = quantity_value(validated, "numerical", "pml_thickness")
    if pml_thickness != 0:
        raise ParameterRecordError("accepted bound baselines require zero PML thickness")
    mesh_order = quantity_value(validated, "numerical", "mesh_order")
    if mesh_order not in {1, 2}:
        raise ParameterRecordError("accepted bound baselines require mesh order 1 or 2")
    return validated


def load_parameter_record(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        record = json.load(handle)
    if not isinstance(record, Mapping):
        raise ParameterRecordError("parameter file root must be a mapping")
    return validate_parameter_record(record)
