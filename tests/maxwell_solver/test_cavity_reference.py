"""Analytic-contract tests for the rectangular PEC cavity benchmark."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c

from experiments.maxwell_solver.backends.cavity_reference import cavity_frequency
from experiments.maxwell_solver.schema import load_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.maxwell_3d


def test_non_cubic_te101_frequency() -> None:
    lengths = (0.030, 0.019, 0.010)
    expected = 0.5 * c * np.sqrt((1 / 0.030) ** 2 + (1 / 0.010) ** 2)

    assert cavity_frequency(lengths, (1, 0, 1)) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("lengths", "indices"),
    [
        ((0.030, 0.019, 0.0), (1, 0, 1)),
        ((0.030, -0.019, 0.010), (1, 0, 1)),
        ((0.030, 0.019), (1, 0, 1)),
        ((0.030, 0.019, 0.010), (0, 0, 0)),
        ((0.030, 0.019, 0.010), (1, -1, 0)),
        ((0.030, 0.019, 0.010), (True, 0, 1)),
    ],
)
def test_cavity_frequency_rejects_invalid_geometry_or_modes(
    lengths: tuple[float, ...], indices: tuple[int, ...]
) -> None:
    with pytest.raises(ValueError):
        cavity_frequency(lengths, indices)


def test_locked_cavity_case_declares_vacuum_te101_and_three_meshes() -> None:
    case = load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")

    assert case.analysis_type == "cavity_eigenmode_3d"
    assert case.geometry == {
        "kind": "rectangular_pec_cavity",
        "length_x": {"value": 30.0, "unit": "mm"},
        "length_y": {"value": 19.0, "unit": "mm"},
        "length_z": {"value": 10.0, "unit": "mm"},
    }
    assert case.materials["medium"] == "vacuum"
    assert case.materials["relative_permittivity"] == {"value": 1.0, "unit": "1"}
    assert case.materials["relative_permeability"] == {"value": 1.0, "unit": "1"}
    assert set(case.boundary_conditions.values()) == {"pec"}
    assert case.solver["target_mode"] == {"family": "TE", "indices": [1, 0, 1]}
    assert case.solver["element_family"] == "N1curl"
    assert case.solver["element_order"] == 1
    assert set(case.solver["mesh_levels"]) == {"coarse", "medium", "fine"}


def test_locked_te101_is_uniquely_isolated_in_low_order_spectrum() -> None:
    case = load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")
    lengths = tuple(
        case.geometry[name]["value"] * 1e-3
        for name in ("length_x", "length_y", "length_z")
    )
    target = 0.5 * c * np.sqrt(
        (1.0 / lengths[0]) ** 2 + (1.0 / lengths[2]) ** 2
    )
    modes: list[tuple[str, tuple[int, int, int], float]] = []
    for m, n in product(range(5), repeat=2):
        for p in range(1, 5):
            if m != 0 or n != 0:
                frequency = 0.5 * c * np.sqrt(
                    (m / lengths[0]) ** 2
                    + (n / lengths[1]) ** 2
                    + (p / lengths[2]) ** 2
                )
                modes.append(("TE", (m, n, p), frequency))
    for m, n in product(range(1, 5), repeat=2):
        for p in range(5):
            frequency = 0.5 * c * np.sqrt(
                (m / lengths[0]) ** 2
                + (n / lengths[1]) ** 2
                + (p / lengths[2]) ** 2
            )
            modes.append(("TM", (m, n, p), frequency))

    coincident = [
        (family, indices)
        for family, indices, frequency in modes
        if np.isclose(frequency, target, rtol=1e-12, atol=0.0)
    ]
    relative_gaps = [
        abs(frequency - target) / target
        for family, indices, frequency in modes
        if (family, indices) != ("TE", (1, 0, 1))
    ]

    assert coincident == [("TE", (1, 0, 1))]
    assert min(relative_gaps) > 0.04
