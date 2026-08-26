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


@pytest.fixture
def path_case_record() -> dict[str, object]:
    return {
        "schema_version": 2,
        "case_id": "straight_path_demo",
        "analysis_type": "waveguide_device_2d",
        "research_experiment": False,
        "dimensional_model": "2d_scalar_ez",
        "geometry": {
            "kind": "path_layout",
            "sampling_density": 9,
            "geometric_tolerance_um": 1e-9,
            "paths": [{
                "kind": "straight", "name": "core", "start": [-5.0, 0.0],
                "end": [5.0, 0.0], "width_um": 1.0, "samples": 9,
            }],
            "polygons": [],
        },
        "ports": [
            {
                "name": "in", "kind": "input", "position_um": [-2.5, 0.0],
                "tangent": [1.0, 0.0], "width_um": 1.0,
                "direction": "toward_device", "mode_band": {"first": 1, "last": 1},
                "path_name": "core", "sample_index": 2,
            },
            {
                "name": "out", "kind": "output", "position_um": [2.5, 0.0],
                "tangent": [1.0, 0.0], "width_um": 1.0,
                "direction": "away_from_device", "mode_band": {"first": 1, "last": 1},
                "path_name": "core", "sample_index": 6,
            },
        ],
        "materials": {"core_epsilon": 4.0, "cladding_epsilon": 2.0736},
        "wavelength": {"center_um": 1.55, "fractional_bandwidth": 0.1},
        "source": {"polarization": "Ez", "mode_band": 1, "transverse_span_um": 2.0},
        "boundaries": {"pml_um": 1.0, "padding_um": 1.5},
        "solver": {
            "backend": "meep", "profile": "qualification", "resolution": 8,
            "convergence_resolutions": [8, 10], "decay_check_time": 10.0,
            "decay_by": 1e-4,
        },
        "outputs": {"fields": True, "plots": True},
        "acceptance": {
            "max_resolution_transmission_drift": 0.1, "power_tolerance": 0.1,
            "minimum_mode_purity": 0.5,
        },
        "limitations": [
            "2D scalar Ez finite-device scattering field",
            "unmonitored power is not independently identified as radiation",
        ],
    }
