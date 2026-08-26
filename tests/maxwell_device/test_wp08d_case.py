from __future__ import annotations

import json
from itertools import product

import pytest

from experiments.maxwell_device.case import DeviceCase
from scripts import run_wp08d_directional_coupler as campaign


def test_parent_preserves_original_planar_cross_section_and_four_ports() -> None:
    """Changing a 0.66-um guide or a four-port contract is a geometry bug."""
    case = campaign.load_parent()

    assert {path.width_um for path in case.geometry.paths} == {0.66}
    assert {port.width_um for port in case.ports} == {0.66}
    assert "height_um" not in json.dumps(case.canonical_record(), sort_keys=True)
    assert case.materials.core_epsilon == 4.0
    assert case.materials.cladding_epsilon == 2.0736
    assert case.wavelength.center_um == 1.55
    assert case.source.polarization == "Ez"
    assert case.source.mode_band == 1
    assert case.boundaries.cell_size_um == (60.0, 12.0)
    assert case.solver.convergence_resolutions == [10, 14, 18]
    assert [(port.name, port.role) for port in case.ports] == [
        ("active_left", "active_input"),
        ("passive_left", "unexcited_input_return"),
        ("bar_right", "forward_output"),
        ("cross_right", "forward_output"),
    ]


def test_parent_is_a_geometry_audit_baseline() -> None:
    """The canonical parent itself must be suitable for screening preflight."""
    assert campaign.coupler_geometry_audit(campaign.load_parent())["accepted"] is True


ROUND1_FACTORS = tuple(
    {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
    for gap, length in product((0.2, 0.4, 0.6), (2.0, 4.0, 6.0, 8.0, 10.0))
)
ROUND2_BOUNDARY_FACTORS = (
    *(
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap, length in product((0.3, 0.4, 0.5), (4.5, 5.0, 5.5))
    ),
    *(
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": transition}
        for transition in (14.0, 16.0)
        for gap, length in ((0.4, 5.0), (0.3, 5.0), (0.5, 5.0), (0.4, 4.5), (0.4, 5.5))
    ),
)


@pytest.mark.parametrize("factors", ROUND1_FACTORS + ROUND2_BOUNDARY_FACTORS)
def test_candidate_derives_only_the_declared_coupler_factors(
    factors: dict[str, float],
) -> None:
    """A factor must rebuild the physical geometry, not merely annotate it."""
    parent = campaign.load_parent()
    case = campaign.candidate_case(parent, **factors)
    audit = campaign.coupler_geometry_audit(case)

    assert audit["guide_width_um"] == 0.66
    assert audit["coupling_gap_um"] == pytest.approx(factors["gap_um"])
    assert audit["parallel_coupling_length_um"] == factors["coupling_length_um"]
    assert audit["transition_length_um"] == factors["transition_length_um"]
    assert audit["factor_record"] == factors
    assert audit["maximum_join_error_um"] <= 1e-6
    assert audit["maximum_join_tangent_error"] <= 1e-12
    assert audit["maximum_mirrored_path_error_um"] <= 1e-12
    assert audit["minimum_edge_separation_um"] == pytest.approx(factors["gap_um"])
    assert audit["guides_do_not_overlap"] is True
    assert audit["minimum_sampled_radius_um"] >= 12.0
    assert audit["height_modelled"] is False
    assert audit["port_positions_um"] == {
        "active_left": [-25.5, -2.53],
        "passive_left": [-25.5, 2.53],
        "bar_right": [25.5, -2.53],
        "cross_right": [25.5, 2.53],
    }
    assert audit["fixed_cell_accepted"] is True
    assert audit["cell_grid_products"] == {
        "10": [600, 120],
        "14": [840, 168],
        "18": [1080, 216],
    }
    assert audit["accepted"] is True


def test_geometry_audit_rejects_mutated_fixed_or_derived_controls() -> None:
    """Wrong materials, geometry family, or fixed controls must fail preflight."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    record = case.model_dump(mode="json")
    paths = record["geometry"]["paths"]
    paths[1] = {
        "kind": "straight",
        "name": "active_approach",
        "start": paths[1]["start"],
        "end": [-3.0, -0.53],
        "width_um": paths[1]["width_um"],
        "samples": paths[1]["samples"],
    }
    transition_family_changed = DeviceCase.model_validate(record)

    width_record = case.model_dump(mode="json")
    for path in width_record["geometry"]["paths"]:
        path["width_um"] = 0.65
    for port in width_record["ports"]:
        port["width_um"] = 0.65
    width_changed = DeviceCase.model_validate(width_record)

    changed_cases = (
        width_changed,
        case.model_copy(
            update={
                "boundaries": case.boundaries.model_copy(
                    update={"cell_size_um": (62.0, 12.0)}
                )
            }
        ),
        case.model_copy(
            update={"source": case.source.model_copy(update={"mode_band": 2})}
        ),
        case.model_copy(
            update={
                "materials": case.materials.model_copy(
                    update={"cladding_epsilon": 2.0}
                )
            }
        ),
        transition_family_changed,
        case.model_copy(
            update={
                "geometry": case.geometry.model_copy(
                    update={
                        "paths": tuple(
                            path.model_copy(update={"minimum_radius_um": 11.99})
                            if path.name.endswith(("approach", "departure"))
                            else path
                            for path in case.geometry.paths
                        )
                    }
                )
            }
        ),
    )

    for changed in changed_cases:
        assert campaign.coupler_geometry_audit(changed)["accepted"] is False


def test_geometry_audit_rejects_wavelength_mutation() -> None:
    """The 1.55-um operating wavelength is a fixed physical control."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    changed = case.model_copy(
        update={"wavelength": case.wavelength.model_copy(update={"center_um": 1.5})}
    )

    assert campaign.coupler_geometry_audit(changed)["accepted"] is False


def test_geometry_audit_rejects_convergence_grid_mutation() -> None:
    """The R10/R14/R18 grid contract cannot be silently changed."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    changed = case.model_copy(
        update={
            "solver": case.solver.model_copy(
                update={"convergence_resolutions": [10, 12, 18]}
            )
        }
    )

    assert campaign.coupler_geometry_audit(changed)["accepted"] is False


def test_geometry_audit_rejects_port_only_width_mutation() -> None:
    """Ports must retain the same 0.66-um cross-section as their guides."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    changed = case.model_copy(
        update={
            "ports": tuple(
                port.model_copy(update={"width_um": 0.65})
                if port.name == "bar_right"
                else port
                for port in case.ports
            )
        }
    )

    assert campaign.coupler_geometry_audit(changed)["accepted"] is False


def test_geometry_audit_rejects_nonstraight_coupling_path() -> None:
    """A nominal coupling section must not change to another path family."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    record = case.model_dump(mode="json")
    bar = record["geometry"]["paths"][2]
    record["geometry"]["paths"][2] = {
        "kind": "s_bend",
        "name": bar["name"],
        "start": bar["start"],
        "length_um": 6.0,
        "offset_um": 0.0,
        "width_um": bar["width_um"],
        "samples": bar["samples"],
    }
    changed = DeviceCase.model_validate(record)

    assert campaign.coupler_geometry_audit(changed)["accepted"] is False


def test_geometry_audit_rejects_coupling_tilt_and_varying_separation() -> None:
    """Mirrored tilted paths must not masquerade as a parallel coupler."""
    case = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=6.0, transition_length_um=12.0
    )
    record = case.model_dump(mode="json")
    paths = record["geometry"]["paths"]
    paths[1]["offset_um"] = 2.1
    paths[2]["start"] = [-3.0, -0.43]
    paths[2]["end"] = [3.0, -0.53]
    paths[6]["offset_um"] = -2.1
    paths[7]["start"] = [-3.0, 0.43]
    paths[7]["end"] = [3.0, 0.53]
    changed = DeviceCase.model_validate(record)

    assert campaign.coupler_geometry_audit(changed)["accepted"] is False
