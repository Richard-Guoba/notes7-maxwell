from __future__ import annotations

import importlib

import pytest


def _metrics_module():
    try:
        return importlib.import_module("experiments.maxwell_device.metrics")
    except ModuleNotFoundError:
        pytest.fail("experiments.maxwell_device.metrics is not implemented")


def test_power_metrics_keep_total_and_modal_transmission_separate():
    report = _metrics_module().evaluate_power_metrics(
        incident_power=10.0,
        reflected_power=1.0,
        total_transmitted_power=8.0,
        desired_mode_power=7.6,
        power_tolerance=0.05,
        minimum_mode_purity=0.75,
    )

    assert report.reflectance == pytest.approx(0.1)
    assert report.total_transmission == pytest.approx(0.8)
    assert report.modal_transmission == pytest.approx(0.76)
    assert report.radiation_fraction == pytest.approx(0.1)
    assert report.mode_purity == pytest.approx(0.95)
    assert report.accepted is True


def test_power_metrics_reject_nonpositive_normalization():
    with pytest.raises(ValueError, match="incident power"):
        _metrics_module().evaluate_power_metrics(
            incident_power=0.0,
            reflected_power=0.0,
            total_transmitted_power=0.0,
            desired_mode_power=0.0,
            power_tolerance=0.05,
            minimum_mode_purity=0.75,
        )


def test_convergence_uses_two_finest_resolutions():
    report = _metrics_module().evaluate_convergence(
        levels=[
            {"resolution": 10, "total_transmission": 0.70},
            {"resolution": 14, "total_transmission": 0.76},
            {"resolution": 18, "total_transmission": 0.78},
        ],
        maximum_drift=0.03,
    )

    assert report.final_drift == pytest.approx(0.02)
    assert report.accepted is True
