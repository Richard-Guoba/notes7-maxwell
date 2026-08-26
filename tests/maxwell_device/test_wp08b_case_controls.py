from __future__ import annotations

from pathlib import Path

import pytest

from experiments.maxwell_device.case import DeviceCase, load_case
from experiments.maxwell_device.geometry import build_path_layout
from experiments.maxwell_device import meep_backend


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_PATH = PROJECT_ROOT / "cases/device/wp08-smooth-s-bend-screening.json"


def test_explicit_cell_is_used_without_resolution_rounding() -> None:
    base = load_case(CASE_PATH)
    case = base.model_copy(
        update={
            "boundaries": base.boundaries.model_copy(
                update={"cell_size_um": (30.0, 8.0)}
            )
        }
    )

    layout = build_path_layout(case)

    assert layout.cell_size == (30.0, 8.0)
    assert layout.natural_cell_size == pytest.approx((29.0, 8.0))
    assert all(
        layout.cell_size[axis] >= layout.natural_cell_size[axis]
        for axis in (0, 1)
    )


def test_too_small_explicit_cell_is_rejected() -> None:
    base = load_case(CASE_PATH)
    case = base.model_copy(
        update={
            "boundaries": base.boundaries.model_copy(
                update={"cell_size_um": (1.0, 1.0)}
            )
        }
    )

    with pytest.raises(ValueError, match="explicit cell does not contain"):
        build_path_layout(case)


def test_monitor_displacement_changes_plane_only() -> None:
    base = load_case(CASE_PATH)
    moved = base.model_copy(
        update={
            "solver": base.solver.model_copy(
                update={"monitor_displacements_um": {"out": 0.5}}
            )
        }
    )
    base_layout = build_path_layout(base)
    moved_layout = build_path_layout(moved)
    output = next(port for port in moved_layout.ports if port.name == "out")

    assert moved_layout.canonical_geometry == base_layout.canonical_geometry
    assert meep_backend.path_port_lead_records(
        moved, moved_layout
    ) == meep_backend.path_port_lead_records(
        base, base_layout
    )
    assert meep_backend.monitor_port(output, 0.5).position == pytest.approx(
        (10.0, 1.0)
    )
    assert output.position == pytest.approx((10.5, 1.0))
    assert moved.source == base.source
    assert moved.geometry == base.geometry
    assert moved.materials == base.materials


def test_monitor_displacement_rejects_unknown_port() -> None:
    base = load_case(CASE_PATH)
    record = base.model_dump()
    record["solver"]["monitor_displacements_um"] = {"missing": 0.5}

    with pytest.raises(ValueError, match="unknown monitor port"):
        DeviceCase.model_validate(record)


def test_monitor_displacement_rejects_plane_outside_uniform_lead() -> None:
    base = load_case(CASE_PATH)
    record = base.model_dump()
    record["solver"]["monitor_displacements_um"] = {"out": 8.0}

    with pytest.raises(ValueError, match="same uniform straight lead"):
        DeviceCase.model_validate(record)
