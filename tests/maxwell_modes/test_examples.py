from __future__ import annotations

from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "name",
    [
        "1c_rectangular.json",
        "circular.json",
        "elliptical.json",
        "polygonal.json",
        "slot.json",
        "ridge.json",
        "multi_region.json",
    ],
)
def test_example_case_validates_and_builds_geometry(name: str) -> None:
    from experiments.maxwell_modes.geometry import build_regions
    from experiments.maxwell_modes.schema import load_case

    case = load_case(PROJECT_ROOT / "cases" / "modes" / name)
    regions = build_regions(case)

    assert regions.polygons
    assert all(index > 0 for index in regions.indices.values())
