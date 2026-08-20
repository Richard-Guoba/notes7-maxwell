from __future__ import annotations

import pytest

from experiments.maxwell_device.meep_backend import evaluate_path_power_accounting


def test_path_power_accounting_uses_monitor_flux_for_total_transmission() -> None:
    """Changing the total to summed modal power must fail this physical budget."""
    report = evaluate_path_power_accounting(
        incident_power=100.0,
        reflected_power=3.0,
        output_fluxes={"out": 95.0},
        desired_mode_power=97.0,
        power_tolerance=0.02,
    )

    assert report["total_transmitted_power"] == pytest.approx(95.0)
    assert report["total_transmission"] == pytest.approx(0.95)
    assert report["modal_transmission"] == pytest.approx(0.97)
    assert report["mode_purity"] == pytest.approx(97.0 / 95.0)
    assert report["power_balance_residual"] == pytest.approx(0.02)
    assert report["unmonitored_power"] == pytest.approx(0.02)
    assert report["accepted"] is True
