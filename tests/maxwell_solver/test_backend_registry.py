from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from experiments.maxwell_solver.model import CaseValidationError
from experiments.maxwell_solver.schema import load_case, validate_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def case_for(analysis_type: str):
    case_name = {
        "analytic_mode": "1a_circular_analytic.json",
        "waveguide_mode_2d": "1c_rectangular.json",
        "coupled_waveguide_mode_2d": "2a_uniform_pair.json",
        "cavity_eigenmode_3d": "3d_pec_cavity_te101.json",
    }[analysis_type]
    return load_case(PROJECT_ROOT / "cases" / case_name)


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

    with pytest.raises(CaseValidationError, match="solver.backend"):
        validate_case(record)


def test_backend_listing_has_stable_capabilities() -> None:
    specs = _registry().list_backends()

    assert [(item.name, item.environment) for item in specs] == [
        ("scipy-analytic", "maxwell-2d"),
        ("femwell-2d", "maxwell-2d"),
        ("dolfinx-3d", "maxwell-3d"),
    ]
    assert specs[-1].research_capable is False
