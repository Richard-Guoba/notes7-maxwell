from __future__ import annotations

import math
from pathlib import Path
from types import ModuleType

import pytest

from experiments.maxwell_device.case import load_case
from experiments.maxwell_device.geometry import _centerline, build_path_layout

try:
    from scripts import run_wp08b_requalification as campaign
except ImportError:
    campaign: ModuleType | None = None


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_s_bend_has_fixed_geometry_cell_ports_and_sampled_radius() -> None:
    case = load_case(PROJECT_ROOT / "cases/device/wp08b-smooth-s-bend.json")
    bend = next(path for path in case.geometry.paths if path.name == "smooth_s_bend")
    audit = campaign.sampled_curvature_audit(case)

    assert bend.length_um == 12.0
    assert bend.offset_um == 2.0
    assert bend.minimum_radius_um == 12.0
    assert bend.samples == 257
    assert case.boundaries.cell_size_um == (30.0, 8.0)
    assert build_path_layout(case).cell_size == (30.0, 8.0)
    assert {port.name: port.tangent for port in case.ports} == {
        "in": (1.0, 0.0),
        "out": (1.0, 0.0),
    }
    assert audit["radius_tolerance_um"] == 1e-6
    assert audit["sampled_minimum_radius_um"] + audit["radius_tolerance_um"] >= 12.0
    assert audit["input_tangent_error"] <= 1e-12
    assert audit["output_tangent_error"] <= 1e-12
    assert audit["accepted"] is True


def test_y_has_connected_throat_mirrored_branches_and_forward_outputs() -> None:
    case = load_case(PROJECT_ROOT / "cases/device/wp08b-symmetric-y.json")
    audit = campaign.connected_y_audit(case)
    layout = build_path_layout(case, validate_ports=True)

    assert case.boundaries.cell_size_um == (44.0, 12.0)
    assert layout.cell_size == (44.0, 12.0)
    assert next(
        path for path in case.geometry.paths if path.name == "upper_branch"
    ).length_um == 16.0
    assert audit["input_throat_overlap_um"] == pytest.approx(0.5)
    assert audit["throat_exit_y_um"] == [-0.5, 0.5]
    assert audit["branch_start_centers_um"] == {
        "upper_branch": [-2.0, 0.25],
        "lower_branch": [-2.0, -0.25],
    }
    assert audit["throat_branch_boundary_error_um"] == 0.0
    assert audit["maximum_branch_mirror_error_um"] == 0.0
    assert audit["connected"] is True
    assert {
        port.name: list(port.outward_tangent)
        for port in layout.ports
        if port.name in {"upper", "lower"}
    } == {"upper": [1.0, 0.0], "lower": [1.0, 0.0]}
    assert {
        port.width for port in layout.ports if port.name in {"upper", "lower"}
    } == {0.5}
    assert audit["fixed_cell_accepted"] is True


def test_y_geometry_audit_rejects_changed_fixed_cell() -> None:
    case = load_case(PROJECT_ROOT / "cases/device/wp08b-symmetric-y.json")
    changed = case.model_copy(
        update={
            "boundaries": case.boundaries.model_copy(
                update={"cell_size_um": (46.0, 12.0)}
            )
        }
    )

    audit = campaign.connected_y_audit(changed)

    assert audit["fixed_cell_accepted"] is False
    assert audit["connected"] is False


@pytest.mark.parametrize(
    ("case_name", "audit_function"),
    [
        ("wp08b-smooth-s-bend.json", campaign.sampled_curvature_audit),
        ("wp08b-euler-fallback.json", campaign.euler_audit),
    ],
)
def test_bend_geometry_audit_rejects_input_tangent_discontinuity(
    case_name, audit_function
) -> None:
    case = load_case(PROJECT_ROOT / "cases/device" / case_name)
    paths = list(case.geometry.paths)
    paths[0] = paths[0].model_copy(update={"start": (-12.0, 1.0)})
    changed = case.model_copy(
        update={"geometry": case.geometry.model_copy(update={"paths": tuple(paths)})}
    )

    audit = audit_function(changed)

    assert audit["input_tangent_error"] > 0.0
    assert audit["accepted"] is False


def test_euler_has_exact_linear_curvature_and_aligned_fixed_cell() -> None:
    case = load_case(PROJECT_ROOT / "cases/device/wp08b-euler-fallback.json")
    euler = next(path for path in case.geometry.paths if path.name == "euler")
    line = _centerline(euler)
    audit = campaign.euler_audit(case)

    assert euler.length_um == pytest.approx(5.0 * math.pi)
    assert euler.start_curvature_per_um == 0.0
    assert euler.end_curvature_per_um == 0.2
    assert euler.minimum_radius_um == 5.0
    assert euler.samples == 1001
    assert audit["integrated_terminal_angle_rad"] == pytest.approx(math.pi / 2.0)
    assert audit["terminal_radius_um"] == pytest.approx(5.0)
    assert line.end_tangent == pytest.approx((0.0, 1.0), abs=1e-12)
    assert case.boundaries.cell_size_um == (26.5, 21.0)
    assert audit["cell_grid_products"] == {
        "10": [265, 210],
        "14": [371, 294],
        "18": [477, 378],
    }
    assert audit["cell_aligned_at_all_resolutions"] is True
    assert audit["accepted"] is True
    assert audit["input_tangent_error"] <= 1e-12
    assert audit["terminal_output_tangent_error"] <= 1e-12
