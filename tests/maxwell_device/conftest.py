from __future__ import annotations

from copy import deepcopy

import pytest


@pytest.fixture
def valid_case_record() -> dict[str, object]:
    record: dict[str, object] = {
        "schema_version": 1,
        "case_id": "circular_bend_pilot",
        "analysis_type": "waveguide_bend_2d",
        "research_experiment": False,
        "geometry": {
            "kind": "circular_bend",
            "radius_um": 3.0,
            "width_um": 1.0,
            "bend_angle_degrees": 90.0,
            "arc_segments": 64,
            "input_length_um": 5.0,
            "output_length_um": 5.0,
        },
        "materials": {"core_epsilon": 12.0, "cladding_epsilon": 1.0},
        "wavelength": {"center_um": 6.67, "fractional_bandwidth": 0.2},
        "source": {
            "polarization": "Ez",
            "mode_band": 1,
            "transverse_span_um": 3.0,
        },
        "boundaries": {"pml_um": 1.0, "padding_um": 2.0},
        "solver": {
            "backend": "meep",
            "profile": "qualification",
            "resolution": 16,
            "convergence_resolutions": [10, 14, 18],
            "decay_check_time": 20.0,
            "decay_by": 1e-5,
        },
        "outputs": {"fields": True, "plots": True},
        "acceptance": {
            "max_resolution_transmission_drift": 0.08,
            "power_tolerance": 0.05,
            "minimum_mode_purity": 0.75,
        },
        "limitations": [
            "2D scalar Ez qualification only",
            "ideal lossless nondispersive materials",
            "not a research result",
        ],
    }
    return deepcopy(record)
