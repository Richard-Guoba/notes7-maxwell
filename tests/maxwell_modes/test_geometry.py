from __future__ import annotations

from copy import deepcopy

import pytest


@pytest.mark.parametrize(
    ("geometry", "region_count"),
    [
        ({"kind": "rectangular", "width": {"value": 0.8, "unit": "um"}, "height": {"value": 0.4, "unit": "um"}}, 1),
        ({"kind": "circular", "radius": {"value": 0.4, "unit": "um"}}, 1),
        ({"kind": "elliptical", "radius_x": {"value": 0.5, "unit": "um"}, "radius_y": {"value": 0.3, "unit": "um"}}, 1),
        ({"kind": "polygonal", "vertices": [[-0.4, -0.2], [0.4, -0.2], [0.0, 0.4]], "vertex_unit": "um"}, 1),
        ({"kind": "slot", "rail_width": {"value": 0.25, "unit": "um"}, "height": {"value": 0.3, "unit": "um"}, "gap": {"value": 0.1, "unit": "um"}}, 2),
        ({"kind": "ridge", "base_width": {"value": 1.0, "unit": "um"}, "base_height": {"value": 0.2, "unit": "um"}, "ridge_width": {"value": 0.5, "unit": "um"}, "ridge_height": {"value": 0.3, "unit": "um"}}, 1),
    ],
)
def test_geometry_contract_builds_valid_regions(
    rectangular_case_record: dict, geometry: dict, region_count: int
) -> None:
    from experiments.maxwell_modes.geometry import build_regions
    from experiments.maxwell_modes.schema import validate_case

    record = deepcopy(rectangular_case_record)
    record["geometry"] = geometry
    case = validate_case(record)
    built = build_regions(case)

    assert len(built.polygons) == region_count
    assert all(polygon.is_valid and polygon.area > 0 for polygon in built.polygons.values())
    assert set(built.indices) == {*built.polygons, "cladding"}


def test_overlapping_multi_region_geometry_fails_during_check(rectangular_case_record: dict) -> None:
    from experiments.maxwell_modes.geometry import build_regions
    from experiments.maxwell_modes.schema import ModeCaseValidationError, validate_case

    record = deepcopy(rectangular_case_record)
    record["geometry"] = {
        "kind": "multi_region",
        "regions": [
            {"name": "a", "refractive_index": 2.0, "shape": {"kind": "rectangular", "width": {"value": 1, "unit": "um"}, "height": {"value": 1, "unit": "um"}}},
            {"name": "b", "refractive_index": 1.8, "shape": {"kind": "circular", "radius": {"value": 0.4, "unit": "um"}}},
        ],
    }
    case = validate_case(record)

    with pytest.raises(ModeCaseValidationError, match="regions 'a' and 'b' overlap"):
        build_regions(case)
