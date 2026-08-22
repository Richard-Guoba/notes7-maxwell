from __future__ import annotations

from pathlib import Path

import pytest
from shapely.geometry import box
from shapely.ops import unary_union


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_ROOT = PROJECT_ROOT / "cases" / "research" / "progressive_s1"

EXPECTED_SOLVER = {
    "backend": "femwell",
    "profile": "production",
    "mode_count": 8,
    "mesh_order": 1,
    "mesh_size": {"value": 0.10, "unit": "um"},
    "cladding_mesh_size": {"value": 0.20, "unit": "um"},
    "domain_width": {"value": 4.0, "unit": "um"},
    "domain_height": {"value": 4.0, "unit": "um"},
    "effective_index_guess": 1.7,
    "field_grid_points": 161,
}

EXPECTED_CASES = {
    "s1-rectangle-anchor": {
        "filename": "rectangle-anchor.json",
        "geometry": {
            "kind": "rectangular",
            "width": {"value": 0.66, "unit": "um"},
            "height": {"value": 0.30, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-circle-equal-area": {
        "filename": "circle-equal-area.json",
        "geometry": {"kind": "circular", "radius": {"value": 0.251048516156520, "unit": "um"}},
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-ellipse-equal-area-ar2p2": {
        "filename": "ellipse-equal-area-ar2p2.json",
        "geometry": {
            "kind": "elliptical",
            "radius_x": {"value": 0.372365125141519, "unit": "um"},
            "radius_y": {"value": 0.169256875064327, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-trapezoid-equal-area": {
        "filename": "trapezoid-equal-area.json",
        "geometry": {
            "kind": "polygonal",
            "vertex_unit": "um",
            "vertices": [[-0.40, -0.15], [0.40, -0.15], [0.26, 0.15], [-0.26, 0.15]],
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-slot-g0p10": {
        "filename": "slot-g0p10.json",
        "geometry": {
            "kind": "slot",
            "rail_width": {"value": 0.33, "unit": "um"},
            "height": {"value": 0.30, "unit": "um"},
            "gap": {"value": 0.10, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-ridge-equal-area": {
        "filename": "ridge-equal-area.json",
        "geometry": {
            "kind": "ridge",
            "base_width": {"value": 0.90, "unit": "um"},
            "base_height": {"value": 0.10, "unit": "um"},
            "ridge_width": {"value": 0.54, "unit": "um"},
            "ridge_height": {"value": 0.20, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-hybrid-disconnected-g0p10": {
        "filename": "hybrid-disconnected-g0p10.json",
        "geometry": {
            "kind": "multi_region",
            "regions": [
                {
                    "name": "rectangle_core",
                    "refractive_index": 2.0,
                    "offset": [-0.154980976127541, 0.0],
                    "shape": {
                        "kind": "rectangular",
                        "width": {"value": 0.44, "unit": "um"},
                        "height": {"value": 0.30, "unit": "um"},
                    },
                },
                {
                    "name": "circle_core",
                    "refractive_index": 2.0,
                    "offset": [0.309961952255082, 0.0],
                    "shape": {"kind": "circular", "radius": {"value": 0.144942928382623, "unit": "um"}},
                },
            ],
        },
        "materials": {"cladding_refractive_index": 1.44},
    },
}


@pytest.mark.parametrize("case_id", EXPECTED_CASES, ids=EXPECTED_CASES)
def test_progressive_s1_case_contract(case_id: str) -> None:
    """Preregistered S1 producer cases preserve the frozen coarse-level inputs."""
    from experiments.maxwell_modes.schema import load_case

    expected = EXPECTED_CASES[case_id]
    case = load_case(CASE_ROOT / expected["filename"])

    assert case.case_id == case_id
    assert case.geometry == expected["geometry"]
    assert case.materials == expected["materials"]
    assert case.wavelength == {"value": 1.55, "unit": "um"}
    assert case.solver == EXPECTED_SOLVER
    assert case.outputs == {"fields": True, "mesh": True}
    assert case.reference is None


@pytest.mark.parametrize("case_id", EXPECTED_CASES, ids=EXPECTED_CASES)
def test_progressive_s1_producer_geometry(case_id: str) -> None:
    """Each producer input materializes a contained, near-equal-area core geometry."""
    from experiments.maxwell_modes.geometry import build_regions
    from experiments.maxwell_modes.schema import load_case

    expected = EXPECTED_CASES[case_id]
    case = load_case(CASE_ROOT / expected["filename"])
    regions = build_regions(case)
    domain = box(-2.0, -2.0, 2.0, 2.0)

    assert abs(sum(p.area for p in regions.polygons.values()) - 0.198) / 0.198 <= 0.001
    assert domain.contains(unary_union(tuple(regions.polygons.values())))
    if case_id == "s1-hybrid-disconnected-g0p10":
        assert abs(regions.polygons["rectangle_core"].distance(regions.polygons["circle_core"]) - 0.10) <= 1e-12
    if case_id == "s1-slot-g0p10":
        assert abs(regions.polygons["rail_left"].distance(regions.polygons["rail_right"]) - 0.10) <= 1e-12
