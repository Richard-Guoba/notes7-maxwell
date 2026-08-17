### Task 3: Define the planned-parameter record contract

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/common/parameter_schema.py`
- Modify: `notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py`

**Interfaces:**
- Consumes: JSON-compatible mappings.
- Produces: `ParameterRecordError`, `validate_parameter_record(record) -> dict`, and `load_parameter_record(path: Path) -> dict`.

- [ ] **Step 1: Add failing schema tests**

Append tests that construct this minimal valid record:

```python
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
```

Assert that the valid record is returned, a missing required section raises `ParameterRecordError`, a quantity without a unit raises, and `None` without `selection_status: unselected` raises.

- [ ] **Step 2: Run the common tests and verify the schema import fails**

Run the Task 2 Step 2 command.

Expected: FAIL because `parameter_schema.py` does not exist.

- [ ] **Step 3: Implement the validator and loader**

```python
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {"planned", "smoke-test", "implemented"}
QUANTITY_SECTIONS = ("geometry", "materials", "wavelength", "source", "numerical")
REQUIRED_KEYS = {
    "experiment_id", "title", "status", "solver",
    *QUANTITY_SECTIONS, "requested_outputs",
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

- [ ] **Step 4: Run the common tests**

Run the Task 2 Step 2 command.

Expected: all path and schema tests pass.

---

