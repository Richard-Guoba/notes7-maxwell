from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _schema():
    from experiments.maxwell_solver import schema

    return schema


def _model():
    from experiments.maxwell_solver import model

    return model


def valid_case() -> dict:
    return {
        "schema_version": 1,
        "case_id": "1a_circular",
        "analysis_type": "analytic_mode",
        "geometry": {
            "kind": "circular_step_index",
            "radius": {"value": 4.1, "unit": "um"},
        },
        "materials": {
            "core_refractive_index": {"value": 1.45, "unit": "1"},
            "cladding_refractive_index": {"value": 1.444, "unit": "1"},
        },
        "wavelength": {"vacuum": {"value": 1.55, "unit": "um"}},
        "boundary_conditions": {"radial": "decay_at_infinity"},
        "source": {
            "amplitude": {"real": 1.0, "imag": 0.0},
            "polarization": {"value": "LP01", "unit": "label"},
            "gaussian_width": {"value": 4.1, "unit": "um"},
        },
        "solver": {"target_modes": 1},
        "outputs": {"fields": True, "plots": True},
        "acceptance": {
            "root_residual": {"operator": "lt", "limit": 1e-12}
        },
    }


def test_case_materializes_defaults_without_mutating_input() -> None:
    raw = valid_case()
    before = deepcopy(raw)

    case = _schema().validate_case(raw)
    record = case.materialized_record()

    assert raw == before
    assert record["solver"] == {
        "backend": "auto",
        "profile": "production",
        "target_modes": 1,
    }
    assert record["wavelength"]["vacuum"] == {"value": 1.55, "unit": "um"}


def test_dimension_without_unit_is_rejected() -> None:
    raw = valid_case()
    raw["geometry"]["radius"] = {"value": 4.1}

    with pytest.raises(_schema().CaseValidationError, match="geometry.radius.unit"):
        _schema().validate_case(raw)


def test_complex_value_requires_real_and_imaginary_parts() -> None:
    raw = valid_case()
    raw["source"]["amplitude"] = {"real": 1.0}

    with pytest.raises(
        _schema().CaseValidationError, match="source.amplitude.imag"
    ):
        _schema().validate_case(raw)


def test_nonfinite_complex_value_is_rejected() -> None:
    raw = valid_case()
    raw["source"]["amplitude"] = {"real": 1.0, "imag": float("inf")}

    with pytest.raises(
        _schema().CaseValidationError, match="source.amplitude.imag.*finite"
    ):
        _schema().validate_case(raw)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("case_id", "../escape", "case_id"),
        ("analysis_type", "fdtd", "unsupported analysis_type"),
        ("schema_version", 2, "schema_version"),
    ],
)
def test_invalid_identity_fields_are_rejected(
    field: str, value: object, message: str
) -> None:
    raw = valid_case()
    raw[field] = value

    with pytest.raises(_schema().CaseValidationError, match=message):
        _schema().validate_case(raw)


def test_empty_boundary_conditions_are_rejected() -> None:
    raw = valid_case()
    raw["boundary_conditions"] = {}

    with pytest.raises(
        _schema().CaseValidationError, match="boundary_conditions.*non-empty"
    ):
        _schema().validate_case(raw)


def test_nonphysical_material_index_is_rejected() -> None:
    raw = valid_case()
    raw["materials"]["core_refractive_index"]["value"] = 0.0

    with pytest.raises(
        _schema().CaseValidationError,
        match="materials.core_refractive_index.value.*positive",
    ):
        _schema().validate_case(raw)


def test_zero_mismatch_is_allowed_but_negative_mismatch_is_rejected() -> None:
    raw = json.loads((PROJECT_ROOT / "cases/2a_uniform_pair.json").read_text())
    assert _schema().validate_case(raw).geometry["width_mismatch"]["value"] == 0.0

    raw["geometry"]["width_mismatch"]["value"] = -0.01
    with pytest.raises(
        _schema().CaseValidationError, match="width_mismatch.value.*nonnegative"
    ):
        _schema().validate_case(raw)


def test_unknown_top_level_key_is_rejected() -> None:
    raw = valid_case()
    raw["plot_only_physics"] = {"hidden_value": 3.0}

    with pytest.raises(
        _schema().CaseValidationError, match="unknown top-level key"
    ):
        _schema().validate_case(raw)


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (2.0, "m", 2.0),
        (3.0, "mm", 3e-3),
        (4.0, "um", 4e-6),
        (5.0, "nm", 5e-9),
        (193.5, "THz", 193.5e12),
        (1.45, "1", 1.45),
    ],
)
def test_quantity_converts_to_si(value: float, unit: str, expected: float) -> None:
    assert _model().Quantity(value, unit).to_si() == pytest.approx(expected)


def test_unsupported_unit_is_rejected() -> None:
    with pytest.raises(
        _schema().CaseValidationError, match="unsupported unit: furlong"
    ):
        _model().Quantity(1.0, "furlong").to_si()


def test_load_case_rejects_json_nan(tmp_path: Path) -> None:
    path = tmp_path / "case.json"
    raw = valid_case()
    path.write_text(
        json.dumps(raw).replace("1.55", "NaN", 1),
        encoding="utf-8",
    )

    with pytest.raises(_schema().CaseValidationError, match="non-standard JSON"):
        _schema().load_case(path)
