from __future__ import annotations

from copy import deepcopy

import pytest


def test_unknown_geometry_fails_before_backend_execution(rectangular_case_record: dict) -> None:
    from experiments.maxwell_modes.schema import ModeCaseValidationError, validate_case

    record = deepcopy(rectangular_case_record)
    record["geometry"] = {"kind": "superellipse", "radius": {"value": 1, "unit": "um"}}

    with pytest.raises(ModeCaseValidationError, match="unsupported geometry kind 'superellipse'"):
        validate_case(record)


def test_materialized_case_is_stable_and_does_not_mutate_input(rectangular_case_record: dict) -> None:
    from experiments.maxwell_modes.schema import validate_case

    original = deepcopy(rectangular_case_record)
    case = validate_case(rectangular_case_record)

    assert rectangular_case_record == original
    assert case.materialized_record()["geometry"]["kind"] == "rectangular"
    assert case.materialized_record()["terminology"] == {
        "e_m": "complex electric modal field E_m(x, y)",
        "h_m": "complex magnetic modal field H_m(x, y)",
        "Psi": "not produced; requires a source-weighted normalized modal reconstruction",
    }


@pytest.mark.parametrize(
    "kind",
    ["rectangular", "circular", "elliptical", "polygonal", "slot", "ridge", "multi_region"],
)
def test_capability_report_names_all_contract_shapes(kind: str) -> None:
    from experiments.maxwell_modes.capabilities import capability_report

    report = capability_report()
    assert report["backend"] == "femwell"
    assert report["geometries"][kind]["supported"] is True
    assert report["outputs"]["polarization_fraction"]["supported"] is True
    assert any("Psi is not produced" in limitation for limitation in report["limitations"])
