from __future__ import annotations

from types import SimpleNamespace

import pytest

from experiments.maxwell_device.case import DeviceCase
from experiments.maxwell_device.geometry import build_path_layout
from experiments.maxwell_device import meep_backend


class FakeMeep:
    inf = float("inf")
    X = "X"
    Y = "Y"
    ODD_Z = "ODD_Z"

    class Vector3(tuple):
        def __new__(cls, x=0.0, y=0.0, z=0.0):
            return tuple.__new__(cls, (x, y, z))

    class Medium:
        def __init__(self, *, epsilon):
            self.epsilon = epsilon

    class Prism:
        def __init__(self, *, vertices, height, material):
            self.vertices = vertices
            self.height = height
            self.material = material

    class Block:
        def __init__(self, *, size, center, material):
            self.size = size
            self.center = center
            self.material = material

    class GaussianSource:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class EigenModeSource:
        def __init__(self, **kwargs):
            self.kwargs = kwargs


def test_wp01_polygons_become_separate_oriented_meep_prisms(path_case_record) -> None:
    second = dict(path_case_record["geometry"]["paths"][0])
    second.update({"name": "independent", "start": [-5.0, 3.0], "end": [5.0, 3.0]})
    path_case_record["geometry"]["paths"].append(second)
    case = DeviceCase.model_validate(path_case_record)
    layout = build_path_layout(case)

    prisms = meep_backend.path_geometry_objects(FakeMeep, case, layout)

    assert len(prisms) == 2
    assert all(prism.material.epsilon == 4.0 for prism in prisms)
    assert all(prism.height == FakeMeep.inf for prism in prisms)
    assert prisms[0].vertices != prisms[1].vertices
    for prism in prisms:
        xy = [(point[0], point[1]) for point in prism.vertices]
        area2 = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]))
        assert area2 > 0


def test_path_ports_get_core_leads_through_the_full_cell(path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    layout = build_path_layout(case)

    leads = meep_backend.path_port_lead_objects(FakeMeep, case, layout)

    assert len(leads) == 2
    for port, lead in zip(layout.ports, leads, strict=True):
        half_length = 0.5 * lead.size[0]
        outer_edge = lead.center[0] + (half_length if port.outward_tangent[0] > 0 else -half_length)
        assert abs(outer_edge) > 0.5 * layout.cell_size[0]


def test_vertical_and_multiport_leads_cross_the_full_cell(path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    layout = SimpleNamespace(
        cell_size=(14.0, 12.0),
        ports=(
            SimpleNamespace(name="bottom", position=(0, -2.5), outward_tangent=(0, -1), width=1),
            SimpleNamespace(name="top", position=(0, 2.5), outward_tangent=(0, 1), width=1),
            SimpleNamespace(name="right", position=(2.5, 0), outward_tangent=(1, 0), width=1),
        ),
    )
    records = meep_backend.path_port_lead_records(case, layout)
    assert [item["axis"] for item in records] == ["y", "y", "x"]
    assert all(abs(float(item["outer_edge"])) > 0.5 * layout.cell_size[0 if item["axis"] == "x" else 1] for item in records)


@pytest.mark.parametrize(
    ("normal", "axis", "sign", "size"),
    [((1.0, 0.0), "X", 1, (0.0, 2.0)), ((-1.0, 0.0), "X", -1, (0.0, 2.0)), ((0.0, 1.0), "Y", 1, (2.0, 0.0))],
)
def test_device_relative_port_normal_maps_explicitly_to_meep_axis(normal, axis, sign, size) -> None:
    mapping = meep_backend.meep_monitor_mapping(FakeMeep, normal, 2.0)
    assert mapping == SimpleNamespace(axis=axis, sign=sign, size=FakeMeep.Vector3(*size, 0))


def test_oblique_monitor_normal_is_rejected_before_meep() -> None:
    with pytest.raises(ValueError, match="axis-aligned"):
        meep_backend.meep_monitor_mapping(FakeMeep, (0.5, 0.5), 2.0)


def test_solver_dispatch_preserves_legacy_and_routes_path_cases(path_case_record, valid_case_record, monkeypatch) -> None:
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(meep_backend, "solve_circular_bend", lambda _case, resolution: calls.append(("legacy", resolution)) or "legacy")
    monkeypatch.setattr(meep_backend, "solve_path_device", lambda _case, resolution: calls.append(("path", resolution)) or "path")

    assert meep_backend.solve_device(DeviceCase.model_validate(valid_case_record), 14) == "legacy"
    assert meep_backend.solve_device(DeviceCase.model_validate(path_case_record), 9) == "path"
    assert calls == [("legacy", 14), ("path", 9)]


def test_path_source_uses_declared_transverse_span(path_case_record) -> None:
    case = DeviceCase.model_validate(path_case_record)
    input_port = build_path_layout(case).ports[0]

    source = meep_backend._path_source(FakeMeep, case, input_port)

    assert source.kwargs["size"] == FakeMeep.Vector3(0, 2.0, 0)
