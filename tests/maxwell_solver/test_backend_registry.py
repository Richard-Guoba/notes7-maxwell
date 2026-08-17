from __future__ import annotations

from copy import deepcopy

import pytest

from experiments.maxwell_solver.schema import validate_case


def case_for(analysis_type: str):
    geometry_kind = {
        "analytic_mode": "circular_step_index",
        "waveguide_mode_2d": "rectangular",
        "coupled_waveguide_mode_2d": "uniform_pair",
        "cavity_eigenmode_3d": "rectangular_cavity",
    }[analysis_type]
    return validate_case(
        {
            "schema_version": 1,
            "case_id": "backend_case",
            "analysis_type": analysis_type,
            "geometry": {
                "kind": geometry_kind,
                "width": {"value": 1.0, "unit": "um"},
            },
            "materials": {
                "refractive_index": {"value": 1.5, "unit": "1"}
            },
            "wavelength": {"vacuum": {"value": 1.55, "unit": "um"}},
            "boundary_conditions": {"outer": "pec"},
            "source": {},
            "solver": {},
            "outputs": {},
            "acceptance": {},
        }
    )


def _registry():
    from experiments.maxwell_solver import backend_registry

    return backend_registry


@pytest.mark.parametrize(
    ("analysis_type", "backend"),
    [
        ("analytic_mode", "scipy-analytic"),
        ("waveguide_mode_2d", "femwell-2d"),
        ("coupled_waveguide_mode_2d", "femwell-2d"),
        ("cavity_eigenmode_3d", "dolfinx-3d"),
    ],
)
def test_backend_selection_is_deterministic(
    analysis_type: str, backend: str
) -> None:
    assert _registry().backend_for(case_for(analysis_type)).name == backend


def test_explicit_incompatible_backend_is_rejected() -> None:
    record = case_for("analytic_mode").materialized_record()
    record["solver"]["backend"] = "dolfinx-3d"

    with pytest.raises(ValueError, match="does not support analytic_mode"):
        _registry().backend_for(validate_case(record))


def test_backend_listing_has_stable_capabilities() -> None:
    specs = _registry().list_backends()

    assert [(item.name, item.environment) for item in specs] == [
        ("scipy-analytic", "maxwell-2d"),
        ("femwell-2d", "maxwell-2d"),
        ("dolfinx-3d", "maxwell-3d"),
    ]
    assert specs[-1].research_capable is False

