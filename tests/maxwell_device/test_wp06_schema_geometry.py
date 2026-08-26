from __future__ import annotations

import sys

import pytest

from experiments.maxwell_device.case import DeviceCase, PathLayoutGeometry
from experiments.maxwell_device import geometry


def test_path_case_canonicalizes_wp01_geometry_without_importing_meep(path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    before = set(sys.modules)

    layout = geometry.build_path_layout(case)

    assert "meep" not in set(sys.modules) - before
    assert layout.canonical_geometry["paths"][0]["name"] == "core"
    assert layout.canonical_geometry["paths"][0]["polygon"][0] == [-5.0, -0.5]
    assert [port.name for port in layout.ports] == ["in", "out"]
    record = case.canonical_record()
    assert record["dimensional_model"] == "2d_scalar_ez"
    assert record["canonical_geometry"] == layout.canonical_geometry
    assert record["ports"][0]["direction"] == "toward_device"


def test_port_must_match_its_declared_path_sample(path_case_record) -> None:
    record = path_case_record
    record["ports"][1]["position_um"] = [2.0, 0.0]  # type: ignore[index]

    with pytest.raises(ValueError, match="path sample"):
        DeviceCase.model_validate(record)


def test_port_tangent_cannot_reverse_the_declared_path_direction(path_case_record) -> None:
    path_case_record["ports"][1]["tangent"] = [-1.0, 0.0]

    with pytest.raises(ValueError, match="tangent"):
        DeviceCase.model_validate(path_case_record)


def test_port_role_requires_consistent_device_relative_direction(path_case_record) -> None:
    path_case_record["ports"][1]["direction"] = "toward_device"

    with pytest.raises(ValueError, match="output ports.*away"):
        DeviceCase.model_validate(path_case_record)


def test_pathological_offset_is_rejected_during_case_validation(path_case_record) -> None:
    record = path_case_record
    record["geometry"]["paths"][0] = {  # type: ignore[index]
        "kind": "circular",
        "name": "core",
        "center": [0.0, 0.0],
        "radius_um": 1.0,
        "start_angle_rad": 0.0,
        "sweep_angle_rad": 1.57,
        "width_um": 3.0,
        "samples": 9,
    }

    with pytest.raises(ValueError, match="offset"):
        DeviceCase.model_validate(record)


@pytest.mark.parametrize(
    "path",
    [
        {"kind": "circular", "name": "extra", "center": [20, 0], "radius_um": 2, "start_angle_rad": 0, "sweep_angle_rad": 1.0, "width_um": 0.3, "samples": 9},
        {"kind": "sine", "name": "extra", "start": [20, 0], "length_um": 4, "amplitude_um": 0.2, "cycles": 1, "width_um": 0.3, "samples": 9},
        {"kind": "s_bend", "name": "extra", "start": [20, 0], "length_um": 4, "offset_um": 0.5, "width_um": 0.3, "samples": 9},
        {"kind": "euler", "name": "extra", "start": [20, 0], "length_um": 4, "start_tangent": [1, 0], "end_curvature_per_um": 0.05, "width_um": 0.3, "samples": 9},
        {"kind": "polynomial", "name": "extra", "x_coefficients": [20, 4], "y_coefficients": [0, 0, 0.2], "width_um": 0.3, "samples": 9},
        {"kind": "spline", "name": "extra", "control_points": [[20, 0], [22, 0.3], [24, 0]], "width_um": 0.3, "samples": 9},
    ],
)
def test_every_wp01_centerline_family_reaches_the_canonical_adapter(path_case_record, path) -> None:
    path_case_record["geometry"]["paths"].append(path)
    case = DeviceCase.model_validate(path_case_record)

    names = [item["name"] for item in build_names(case)]
    assert names == ["core", "extra"]


def build_names(case):
    return geometry.build_path_layout(case).canonical_geometry["paths"]


def test_arbitrary_and_gds_polygon_inputs_are_discriminated() -> None:
    arbitrary = PathLayoutGeometry.model_validate({
        "kind": "path_layout",
        "sampling_density": 8,
        "geometric_tolerance_um": 1e-9,
        "polygons": [{"kind": "polygon", "name": "triangle", "vertices": [[0, 0], [1, 0], [0, 1]]}],
    })
    gds = PathLayoutGeometry.model_validate({
        "kind": "path_layout",
        "sampling_density": 8,
        "geometric_tolerance_um": 1e-9,
        "polygons": [{"kind": "gds", "path": "layout.gds", "cell_name": "TOP", "layer": 1}],
    })

    assert arbitrary.polygons[0].kind == "polygon"
    assert gds.polygons[0].kind == "gds"
