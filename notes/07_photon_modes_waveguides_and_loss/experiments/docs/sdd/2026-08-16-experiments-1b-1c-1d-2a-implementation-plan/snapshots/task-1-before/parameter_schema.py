import json
from collections.abc import Mapping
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


class ParameterRecordError(ValueError):
    pass


def validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]:
    missing = sorted(REQUIRED_KEYS.difference(record))
    if missing:
        raise ParameterRecordError(f"Missing required keys: {', '.join(missing)}")
    if record["status"] not in ALLOWED_STATUSES:
        raise ParameterRecordError(f"Invalid status: {record['status']}")
    solver = record["solver"]
    if not isinstance(solver, Mapping) or not solver.get("name") or not solver.get("version"):
        raise ParameterRecordError("solver requires non-empty name and version")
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
    outputs = record["requested_outputs"]
    if not isinstance(outputs, list) or not outputs or not all(
        isinstance(item, str) and item for item in outputs
    ):
        raise ParameterRecordError("requested_outputs must be a non-empty string list")
    return dict(record)


def load_parameter_record(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        record = json.load(handle)
    if not isinstance(record, Mapping):
        raise ParameterRecordError("parameter file root must be a mapping")
    return validate_parameter_record(record)

