from __future__ import annotations

import importlib

import numpy as np
import pytest


def _modules():
    try:
        case_module = importlib.import_module("experiments.maxwell_device.case")
        types_module = importlib.import_module("experiments.maxwell_device.types")
        artifacts_module = importlib.import_module("experiments.maxwell_device.artifacts")
    except ModuleNotFoundError:
        pytest.fail("maxwell_device artifact interfaces are not implemented")
    return case_module, types_module, artifacts_module


def test_result_publication_creates_standard_immutable_bundle(
    tmp_path, valid_case_record
):
    case_module, types_module, artifacts_module = _modules()
    case = case_module.DeviceCase.model_validate(valid_case_record)
    result = types_module.BendResult(
        resolution=16,
        incident_power=10.0,
        reflected_power=1.0,
        total_transmitted_power=8.0,
        desired_mode_power=7.6,
        metrics={"accepted": True, "total_transmission": 0.8},
        epsilon=np.ones((4, 5)),
        ez=np.ones((4, 5), dtype=np.complex128) * (1 + 2j),
        x=np.linspace(-1, 1, 4),
        y=np.linspace(-2, 2, 5),
        geometry={"kind": "circular_bend"},
        runtime_seconds=0.25,
    )

    destination = artifacts_module.publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
    )

    expected = {
        "input.json",
        "result.json",
        "fields.npz",
        "permittivity.png",
        "field_ez_magnitude.png",
        "solver.log",
        "manifest.json",
    }
    assert {path.name for path in destination.iterdir()} == expected
    assert artifacts_module.publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
    ) == destination
