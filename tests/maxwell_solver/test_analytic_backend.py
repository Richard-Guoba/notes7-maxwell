"""Regression contract for the accepted 1A and 1B analytic solvers."""

from __future__ import annotations

from copy import deepcopy
import importlib.metadata
from pathlib import Path

import numpy as np
import pytest

from experiments.maxwell_solver.model import CaseValidationError
from experiments.maxwell_solver.schema import load_case, validate_case
from experiments.maxwell_solver.validation.convergence import evaluate_gates


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _solve(case_name: str):
    from experiments.maxwell_solver.backends.analytic import solve

    return solve(load_case(PROJECT_ROOT / "cases" / case_name))


def test_1a_matches_accepted_reference():
    result = _solve("1a_circular_analytic.json")

    assert result.case_id == "1a_circular_analytic"
    assert result.backend_name == "scipy-analytic"
    assert result.metrics["V"] == pytest.approx(2.190064550298251, abs=1e-12)
    assert result.metrics["u"] == pytest.approx(1.5881551367574014, abs=1e-12)
    assert result.metrics["w"] == pytest.approx(1.508027186778859, abs=1e-12)
    assert result.metrics["beta_per_um"] == pytest.approx(
        5.865041060926299, abs=1e-12
    )
    assert result.metrics["n_eff"] == pytest.approx(
        1.4468479282391995, abs=1e-12
    )
    assert abs(result.metrics["root_residual"]) < 1e-12
    assert result.metrics["normalization_error"] < 1e-12
    assert result.metrics["overlap_amplitude"] == pytest.approx(
        0.9814879622109736, abs=1e-12
    )
    assert result.metrics["guided_probability"] == pytest.approx(
        0.9633186199650494, abs=1e-12
    )


def test_1b_matches_dimensionless_targets_from_accepted_driver():
    from experiments.ch01_single_waveguide.slab.run_1b import ANALYTIC_TARGETS

    result = _solve("1b_slab_analytic.json")

    for key, target in ANALYTIC_TARGETS.items():
        assert abs(result.metrics[key] - target) < 1e-5
    assert result.metrics["root_residual"] < 1e-12
    assert result.metrics["probability_closure_error"] < 1e-12


@pytest.mark.parametrize(
    "case_name", ["1a_circular_analytic.json", "1b_slab_analytic.json"]
)
def test_analytic_fields_are_complex_normalized_and_phase_fixed(case_name):
    result = _solve(case_name)
    field = np.asarray(result.arrays["field"])

    assert np.iscomplexobj(field)
    assert np.all(np.isfinite(field))
    reference = field.reshape(-1)[int(np.argmax(np.abs(field)))]
    assert reference.real > 0.0
    assert reference.imag == pytest.approx(0.0, abs=1e-14)
    assert result.metrics["normalization_error"] < 1e-5
    assert result.metrics["probability_closure_error"] < 1e-12


def test_backend_records_resolved_versions():
    result = _solve("1b_slab_analytic.json")
    versions = result.metadata["backend_versions"]

    assert versions["numpy"] == importlib.metadata.version("numpy")
    assert versions["scipy"] == importlib.metadata.version("scipy")
    assert versions["scikit-fem"] == importlib.metadata.version("scikit-fem")
    assert result.metadata["accepted_source_modules"] == [
        "experiments.ch01_single_waveguide.slab.slab_analytic",
        "experiments.ch01_single_waveguide.slab.run_1b",
    ]


@pytest.mark.parametrize(
    "case_name", ["1a_circular_analytic.json", "1b_slab_analytic.json"]
)
def test_locked_case_acceptance_gates_pass(case_name):
    case = load_case(PROJECT_ROOT / "cases" / case_name)
    result = _solve(case_name)

    report = evaluate_gates(result.metrics, case.acceptance)

    assert report.accepted, report.failures


def test_case_values_drive_the_circular_solution():
    from experiments.maxwell_solver.backends.analytic import solve

    path = PROJECT_ROOT / "cases" / "1a_circular_analytic.json"
    baseline = load_case(path)
    changed_record = deepcopy(baseline.materialized_record())
    changed_record["case_id"] = "1a_changed_radius"
    changed_record["geometry"]["radius"]["value"] = 4.3
    changed = solve(validate_case(changed_record))

    assert changed.metrics["V"] != pytest.approx(baseline.geometry["radius"]["value"])
    assert changed.metrics["V"] != pytest.approx(2.190064550298251, abs=1e-8)


def test_backend_rejects_an_unknown_analytic_geometry():
    from experiments.maxwell_solver.backends.analytic import solve

    baseline = load_case(PROJECT_ROOT / "cases" / "1a_circular_analytic.json")
    record = deepcopy(baseline.materialized_record())
    record["case_id"] = "unsupported_analytic_geometry"
    record["geometry"] = {
        "kind": "hexagonal_fiber",
        "radius": {"value": 4.1, "unit": "um"},
    }

    with pytest.raises(CaseValidationError, match="backend semantics"):
        solve(validate_case(record))
