"""Physical-invariant regression tests for Linux and Windows 2D results."""

from __future__ import annotations

import numpy as np
import pytest
from pathlib import Path

from experiments.maxwell_solver.model import BackendResult


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WINDOWS_ASSETS = (
    PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss" / "assets"
)


def test_phase_invariant_field_overlap():
    from experiments.maxwell_solver.validation.regression_2d import compare_modes

    reference = np.array([1.0 + 0.2j, -0.3j, 2.0 - 0.7j])
    phase_rotated = reference * np.exp(1j * 0.73)

    comparison = compare_modes(reference, phase_rotated)

    assert comparison.absolute_overlap == pytest.approx(1.0, abs=1e-12)
    assert comparison.phase_aligned_relative_error == pytest.approx(0.0, abs=1e-12)


def test_resample_rectilinear_field_preserves_linear_complex_field():
    from experiments.maxwell_solver.validation.regression_2d import (
        resample_rectilinear_field,
    )

    reference_x = np.linspace(-2.0, 2.0, 7)
    reference_y = np.linspace(-1.0, 1.0, 5)
    grid_x, grid_y = np.meshgrid(reference_x, reference_y)
    reference_field = (2.0 * grid_x - 0.5 * grid_y) + 1j * (
        0.25 * grid_x + 3.0 * grid_y
    )
    target_x = np.linspace(-1.8, 1.8, 11)
    target_y = np.linspace(-0.9, 0.9, 9)

    observed = resample_rectilinear_field(
        reference_field,
        reference_x,
        reference_y,
        target_x,
        target_y,
    )

    target_grid_x, target_grid_y = np.meshgrid(target_x, target_y)
    expected = (2.0 * target_grid_x - 0.5 * target_grid_y) + 1j * (
        0.25 * target_grid_x + 3.0 * target_grid_y
    )
    assert observed.shape == (9, 11)
    np.testing.assert_allclose(observed, expected, rtol=0.0, atol=1e-12)


def test_compare_reference_checks_scalars_fields_and_inventory():
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    field = np.array([1.0 + 0.0j, 0.5j, -0.2 + 0.0j])
    linux = BackendResult(
        case_id="1c_rectangular",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={
            "n_eff": 1.51296,
            "beta_per_um": 6.13304,
            "power_error": 2e-12,
            "eigenpair_residual": 3e-12,
            "probability_closure_error": 0.0,
        },
        arrays={"principal_Ex": field * np.exp(0.41j)},
        metadata={"artifact_names": ["result.json", "fields.npz"]},
    )
    windows = {
        "metrics": {
            "n_eff": 1.5129597347474173,
            "beta_per_um": 6.133036371431805,
        },
        "artifact_names": ["result.json", "fields.npz"],
    }

    report = compare_reference(
        linux,
        windows,
        {"principal_Ex": field},
        scalar_relative_tolerance=1e-5,
        field_overlap_tolerance=0.999999,
    )

    assert report.accepted, report.failures
    assert report.metrics["principal_Ex_absolute_overlap"] == pytest.approx(
        1.0, abs=1e-12
    )
    assert report.metrics["artifact_inventory_match"] == 1.0


def test_compare_reference_rejects_a_physical_scalar_drift():
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    linux = BackendResult(
        case_id="drift",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={"n_eff": 1.6},
        arrays={},
        metadata={"artifact_names": []},
    )

    report = compare_reference(
        linux,
        {"metrics": {"n_eff": 1.5}, "artifact_names": []},
        {},
        scalar_relative_tolerance=1e-3,
    )

    assert not report.accepted
    assert "n_eff_absolute_error" in report.failures[0]


def test_effective_index_uses_the_strict_absolute_reference_gate():
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    linux = BackendResult(
        case_id="absolute-neff-gate",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={"n_eff": 1.5012},
        arrays={},
        metadata={"artifact_names": []},
    )

    report = compare_reference(
        linux,
        {"metrics": {"n_eff": 1.5}, "artifact_names": []},
        {},
        scalar_relative_tolerance=1e-3,
    )

    assert not report.accepted
    assert report.metrics["n_eff_absolute_error"] == pytest.approx(1.2e-3)
    assert report.limits["n_eff_absolute_error"] == {
        "operator": "lt",
        "limit": 1e-3,
    }


def test_vector_components_must_share_one_global_phase():
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    ex = np.array([1.0 + 0.0j, 0.5 + 0.2j])
    ey = np.array([0.3 - 0.1j, -0.4j])
    linux = BackendResult(
        case_id="inconsistent-component-phase",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={},
        arrays={"principal_Ex": 1j * ex, "principal_Ey": -1j * ey},
        metadata={"artifact_names": []},
    )

    report = compare_reference(
        linux,
        {"metrics": {}, "artifact_names": []},
        {"principal_Ex": ex, "principal_Ey": ey},
        field_overlap_tolerance=0.99,
        phase_aligned_error_tolerance=1e-6,
    )

    assert not report.accepted
    assert any("phase_aligned_relative_error" in item for item in report.failures)


def test_case_and_driver_numerical_limits_are_included():
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    linux = BackendResult(
        case_id="complete-gates",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={"mesh_neff_drift": 2e-4, "order_spot_neff_drift": 3e-4},
        arrays={},
        metadata={
            "artifact_names": [],
            "acceptance_limits": {
                "mesh_neff_drift": {"operator": "lt", "limit": 1e-3}
            },
            "driver_acceptance_limits": {
                "order_spot_neff_drift": {"operator": "lt", "limit": 1e-3}
            },
        },
    )

    report = compare_reference(linux, {"metrics": {}, "artifact_names": []}, {})

    assert report.accepted, report.failures
    assert report.metrics["mesh_neff_drift"] == 2e-4
    assert report.metrics["order_spot_neff_drift"] == 3e-4


@pytest.mark.parametrize("gate", ["mesh_neff_drift", "domain_neff_drift"])
def test_canonical_drift_limits_cannot_be_weakened_by_driver_metadata(
    gate: str,
) -> None:
    from experiments.maxwell_solver.validation.regression_2d import compare_reference

    linux = BackendResult(
        case_id="locked-drift-gate",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={gate: 5e-3},
        arrays={},
        metadata={
            "artifact_names": [],
            "driver_acceptance_limits": {
                gate: {"operator": "lt", "limit": 1e-2}
            },
        },
    )

    report = compare_reference(linux, {"metrics": {}, "artifact_names": []}, {})

    assert not report.accepted
    assert report.limits[gate] == {"operator": "lt", "limit": 1e-3}
    assert any(
        f"driver_acceptance_limits.{gate}" in failure and "weaker" in failure
        for failure in report.failures
    )


def test_accepted_reference_helpers_extract_physics_and_complex_fields():
    from experiments.maxwell_solver.validation.regression_2d import (
        accepted_result_reference,
        load_complex_npz,
    )

    root = WINDOWS_ASSETS / "experiments" / "ch01" / "rectangular"
    reference = accepted_result_reference(root / "1c_results.json")
    fields = load_complex_npz(root / "1c_fields.npz")

    assert reference["metrics"]["n_eff"] == pytest.approx(1.5129597347474173)
    assert reference["metrics"]["core_confinement"] > 0.0
    assert "1c_mesh.msh" in reference["artifact_names"]
    assert np.iscomplexobj(fields["principal_Ex"])
    assert fields["principal_Ex"].shape == (81, 81)
