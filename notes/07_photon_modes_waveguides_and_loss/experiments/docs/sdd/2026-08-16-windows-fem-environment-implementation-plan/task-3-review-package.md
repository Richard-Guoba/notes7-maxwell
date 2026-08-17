# Task 3 review package

Base: approved working tree after Task 2.
Head: current working tree after Task 3.

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/parameter_schema.py

```text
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


```

## File: notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py

```text
from pathlib import Path
import unittest

from experiments.common.parameter_schema import (
    ParameterRecordError,
    validate_parameter_record,
)
from experiments.common.paths import (
    ASSETS_ROOT,
    EXPERIMENTS_ROOT,
    NOTES_ROOT,
    experiment_asset_dir,
    experiment_source_dir,
    require_within_notes,
)


VALID_RECORD = {
    "experiment_id": "1B",
    "title": "symmetric slab validation",
    "status": "planned",
    "solver": {"name": "analytic-and-femwell", "version": "not-installed"},
    "geometry": {"half_width": {"value": 0.25, "unit": "um"}},
    "materials": {"core_index": {"value": 2.0, "unit": "1"}},
    "wavelength": {"vacuum_wavelength": {"value": 1.55, "unit": "um"}},
    "source": {"polarization": {"value": "TE", "unit": "label"}},
    "numerical": {
        "mesh_resolution": {
            "value": None,
            "unit": "um",
            "selection_status": "unselected",
        }
    },
    "requested_outputs": ["effective_index", "complex_mode_fields"],
}


class CommonPathTest(unittest.TestCase):
    def test_roots_are_inside_notes_7(self):
        self.assertEqual(EXPERIMENTS_ROOT, NOTES_ROOT / "experiments")
        self.assertEqual(ASSETS_ROOT, NOTES_ROOT / "assets" / "experiments")

    def test_known_experiment_paths(self):
        self.assertEqual(
            experiment_source_dir("slab"),
            EXPERIMENTS_ROOT / "ch01_single_waveguide" / "slab",
        )
        self.assertEqual(
            experiment_asset_dir("ch02", "uniform_pair"),
            ASSETS_ROOT / "ch02" / "uniform_pair",
        )

    def test_escape_is_rejected(self):
        outside = NOTES_ROOT.parent / "outside-notes-7.txt"
        with self.assertRaises(ValueError):
            require_within_notes(outside)


class ParameterRecordTest(unittest.TestCase):
    def test_valid_record_is_returned(self):
        self.assertEqual(validate_parameter_record(VALID_RECORD), VALID_RECORD)

    def test_missing_required_section_is_rejected(self):
        record = dict(VALID_RECORD)
        del record["geometry"]

        with self.assertRaises(ParameterRecordError):
            validate_parameter_record(record)

    def test_quantity_without_unit_is_rejected(self):
        record = dict(VALID_RECORD)
        record["geometry"] = {"half_width": {"value": 0.25}}

        with self.assertRaises(ParameterRecordError):
            validate_parameter_record(record)

    def test_null_quantity_without_explicit_unselected_status_is_rejected(self):
        record = dict(VALID_RECORD)
        record["numerical"] = {
            "mesh_resolution": {"value": None, "unit": "um"}
        }

        with self.assertRaises(ParameterRecordError):
            validate_parameter_record(record)


if __name__ == "__main__":
    unittest.main()


```
