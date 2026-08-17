from pathlib import Path
import unittest

try:
    from experiments.common.parameter_schema import (
        ParameterRecordError,
        quantity_value,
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
except ModuleNotFoundError as error:
    if error.name != "experiments":
        raise
    from common.parameter_schema import (
        ParameterRecordError,
        quantity_value,
        validate_parameter_record,
    )
    from common.paths import (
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

    def test_quantity_value_returns_the_consumer_facing_quantity_value(self):
        self.assertEqual(
            quantity_value(VALID_RECORD, "geometry", "half_width"),
            0.25,
        )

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
