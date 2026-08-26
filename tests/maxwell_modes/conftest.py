from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def rectangular_case_record() -> dict:
    return {
        "schema_version": 1,
        "case_id": "rectangular-smoke",
        "geometry": {
            "kind": "rectangular",
            "width": {"value": 0.66, "unit": "um"},
            "height": {"value": 0.30, "unit": "um"},
        },
        "materials": {
            "core_refractive_index": 2.0,
            "cladding_refractive_index": 1.44,
        },
        "wavelength": {"value": 1.55, "unit": "um"},
        "solver": {
            "backend": "femwell",
            "profile": "test",
            "mode_count": 2,
            "mesh_order": 1,
            "mesh_size": {"value": 0.12, "unit": "um"},
            "cladding_mesh_size": {"value": 0.35, "unit": "um"},
            "domain_width": {"value": 4.0, "unit": "um"},
            "domain_height": {"value": 4.0, "unit": "um"},
            "effective_index_guess": 1.7,
            "field_grid_points": 21,
            "convergence": {
                "mesh_sizes": [
                    {"value": 0.16, "unit": "um"},
                    {"value": 0.12, "unit": "um"},
                ],
                "max_effective_index_drift": 0.02,
            },
        },
        "outputs": {"fields": True, "mesh": True},
        "reference": {
            "source_case": "Notes7 1C rectangular accepted result",
            "metric": "effective_index",
            "expected": 1.5129597347474169,
            "absolute_tolerance": 0.03,
        },
    }


@pytest.fixture
def rectangular_case_path(tmp_path: Path, rectangular_case_record: dict) -> Path:
    path = tmp_path / "case.json"
    path.write_text(json.dumps(rectangular_case_record), encoding="utf-8")
    return path
