from __future__ import annotations

import json

import numpy as np

from experiments.maxwell_device.artifacts import publish_convergence, publish_result
from experiments.maxwell_device.case import DeviceCase
from experiments.maxwell_device.types import BendResult
from experiments.maxwell_device.metrics import ConvergenceReport

def test_manifest_carries_study_geometry_ports_and_scattering_provenance(tmp_path, path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    result = BendResult(
        resolution=8,
        incident_power=1.0,
        reflected_power=0.05,
        total_transmitted_power=0.9,
        desired_mode_power=0.85,
        metrics={"accepted": True, "total_transmission": 0.9},
        epsilon=np.ones((2, 2)),
        ez=np.ones((2, 2), dtype=complex),
        x=np.array([-1.0, 1.0]),
        y=np.array([-1.0, 1.0]),
        geometry={"kind": "path_layout"},
        runtime_seconds=0.1,
        source_excitation={"port": "in", "mode": 1},
        s_parameters={"out:1,in:1": {"real": 0.9, "imag": 0.1}},
        multiport_metrics={"unmonitored_power": 0.05},
        power_checks={"conservation": {"passed": True}},
    )

    destination = publish_result(
        case=case,
        result=result,
        output_root=tmp_path,
        solver_versions={"meep": "test"},
        study_id="demo-study",
        parent_case="parent-fingerprint",
        ranking={"rank": 1},
    )
    manifest = json.loads((destination / "manifest.json").read_text())
    published = json.loads((destination / "result.json").read_text())

    assert manifest["study_id"] == "demo-study"
    assert manifest["geometry_family"] == "path_layout"
    assert manifest["dimensional_model"] == "2d_scalar_ez"
    assert manifest["ports"][0]["name"] == "in"
    assert published["source_excitation"]["port"] == "in"
    assert published["s_parameters"]["out:1,in:1"]["imag"] == 0.1
    assert published["power_checks"]["conservation"]["passed"] is True


def test_study_identity_prevents_cross_study_overwrite(tmp_path, path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    result = BendResult(
        resolution=8,
        incident_power=1.0,
        reflected_power=0.0,
        total_transmitted_power=1.0,
        desired_mode_power=1.0,
        metrics={"accepted": True},
        epsilon=np.ones((2, 2)),
        ez=np.ones((2, 2), dtype=complex),
        x=np.array([-1.0, 1.0]),
        y=np.array([-1.0, 1.0]),
        geometry={"kind": "path_layout"},
        runtime_seconds=0.1,
    )

    first = publish_result(case=case, result=result, output_root=tmp_path, solver_versions={"meep": "test"}, study_id="first")
    second = publish_result(case=case, result=result, output_root=tmp_path, solver_versions={"meep": "test"}, study_id="second")

    assert first != second


def test_convergence_manifest_retains_device_labels(tmp_path, path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    destination = publish_convergence(
        case=case,
        levels=[{"resolution": 8, "total_transmission": 0.9}, {"resolution": 10, "total_transmission": 0.91}],
        report=ConvergenceReport(0.01, 0.1, True, ()),
        output_root=tmp_path,
        solver_versions={"meep": "test"},
    )

    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["geometry_family"] == "path_layout"
    assert manifest["dimensional_model"] == "2d_scalar_ez"
    assert manifest["ports"][1]["name"] == "out"
