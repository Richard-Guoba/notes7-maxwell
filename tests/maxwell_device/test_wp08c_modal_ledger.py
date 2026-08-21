from __future__ import annotations

import math

import pytest

from experiments.maxwell_device.modal_ledger import (
    aggregate_modal_ledgers,
    evaluate_output_modal_ledger,
)


def _complex_record(value: complex) -> dict[str, float]:
    return {"real": value.real, "imag": value.imag}


def _propagating(
    band: int,
    *,
    forward_power: float,
    backward_power: float,
    outgoing_index: int = 0,
) -> dict[str, object]:
    return {
        "band_index": band,
        "classification": "propagating",
        "forward_amplitude": _complex_record(complex(math.sqrt(abs(forward_power)))),
        "backward_amplitude": _complex_record(complex(math.sqrt(abs(backward_power)))),
        "forward_power": forward_power,
        "backward_power": backward_power,
        "group_velocity": 0.4 / band,
        "kpoint": [0.2 / band, 0.0, 0.0],
        "dominant_kpoint": [0.2 / band, 0.0, 0.0],
        "outgoing_direction_index": outgoing_index,
        "incoming_direction_index": 1 - outgoing_index,
    }


def _evanescent(band: int) -> dict[str, object]:
    return {
        "band_index": band,
        "classification": "evanescent",
        "forward_amplitude": None,
        "backward_amplitude": None,
        "forward_power": None,
        "backward_power": None,
        "group_velocity": None,
        "kpoint": None,
        "dominant_kpoint": None,
        "outgoing_direction_index": 0,
        "incoming_direction_index": 1,
    }


def _ledger(
    *,
    port: str = "upper",
    signed_flux: float = 96.0,
    records: tuple[dict[str, object], ...] | None = None,
) -> dict[str, object]:
    return evaluate_output_modal_ledger(
        port_name=port,
        desired_band=1,
        configured_bands=(1, 2, 3),
        signed_monitor_flux=signed_flux,
        band_records=records
        or (
            _propagating(1, forward_power=90.0, backward_power=4.0),
            _propagating(2, forward_power=10.0, backward_power=1.0),
            _evanescent(3),
        ),
        minimum_purity=0.95,
    )


def test_purity_uses_all_forward_propagating_modes_not_signed_flux() -> None:
    records = (
        _propagating(1, forward_power=90.0, backward_power=4.0),
        _propagating(2, forward_power=10.0, backward_power=1.0),
        _evanescent(3),
    )

    ledger = _ledger(records=records)

    assert ledger["forward_modal_total"] == 100.0
    assert ledger["backward_modal_total"] == 5.0
    assert ledger["modal_net_flux"] == 95.0
    assert ledger["desired_forward_modal_power"] == 90.0
    assert ledger["purity"] == 0.9
    assert ledger["modal_coverage_fraction"] == 95.0 / 96.0
    assert ledger["unrepresented_signed_monitor_flux"] == 1.0
    assert ledger["legacy_forward_mode_over_signed_flux_ratio"] == 90.0 / 96.0
    assert ledger["search_complete"] is True
    assert ledger["coverage_consistent"] is True
    assert ledger["purity_usable"] is True
    assert ledger["purity_accepted"] is False
    assert ledger["band_records"] == list(records)


def test_modal_coverage_above_signed_flux_is_preserved_and_rejected() -> None:
    ledger = _ledger(signed_flux=94.0)

    assert ledger["modal_net_flux"] == 95.0
    assert ledger["modal_coverage_fraction"] == 95.0 / 94.0
    assert ledger["unrepresented_signed_monitor_flux"] == -1.0
    assert ledger["coverage_consistent"] is False
    assert ledger["purity_usable"] is False
    assert "modal net flux exceeds signed monitor flux" in ledger["invalidity_reasons"]


def test_evanescent_search_result_is_retained_but_excluded() -> None:
    ledger = _ledger()

    assert ledger["configured_bands"] == [1, 2, 3]
    assert ledger["propagating_bands"] == [1, 2]
    assert ledger["evanescent_bands"] == [3]
    assert ledger["forward_modal_total"] == 100.0


@pytest.mark.parametrize(
    ("records", "reason"),
    [
        (
            (
                _propagating(1, forward_power=90.0, backward_power=4.0),
                _evanescent(3),
            ),
            "configured mode 2 is missing",
        ),
        (
            (
                _propagating(1, forward_power=90.0, backward_power=4.0),
                _propagating(1, forward_power=10.0, backward_power=1.0),
                _evanescent(3),
            ),
            "mode 1 is duplicated",
        ),
        (
            (
                _propagating(1, forward_power=90.0, backward_power=4.0),
                {**_propagating(2, forward_power=10.0, backward_power=1.0), "classification": "unknown"},
                _evanescent(3),
            ),
            "mode 2 has unsupported classification",
        ),
    ],
)
def test_incomplete_mode_search_is_rejected(
    records: tuple[dict[str, object], ...], reason: str
) -> None:
    ledger = _ledger(records=records)

    assert ledger["search_complete"] is False
    assert ledger["purity_usable"] is False
    assert reason in ledger["invalidity_reasons"]


@pytest.mark.parametrize(
    ("records", "reason"),
    [
        (
            (
                _evanescent(1),
                _propagating(2, forward_power=10.0, backward_power=1.0),
                _evanescent(3),
            ),
            "desired mode 1 is not propagating",
        ),
        (
            (
                _propagating(1, forward_power=0.0, backward_power=0.0),
                _evanescent(2),
                _evanescent(3),
            ),
            "forward modal denominator is not positive",
        ),
        (
            (
                _propagating(1, forward_power=101.0, backward_power=0.0),
                _propagating(2, forward_power=-1.0, backward_power=0.0),
                _evanescent(3),
            ),
            "mode 2 forward power is negative",
        ),
    ],
)
def test_mathematically_invalid_purity_is_never_clipped(
    records: tuple[dict[str, object], ...], reason: str
) -> None:
    ledger = _ledger(records=records, signed_flux=101.0)

    assert ledger["purity_usable"] is False
    assert ledger["purity_accepted"] is False
    assert reason in ledger["invalidity_reasons"]


def test_nonfinite_raw_power_is_preserved_and_rejected() -> None:
    record = _propagating(1, forward_power=90.0, backward_power=4.0)
    record["forward_power"] = float("nan")
    ledger = _ledger(records=(record, _evanescent(2), _evanescent(3)))

    assert math.isnan(ledger["band_records"][0]["forward_power"])
    assert ledger["purity_usable"] is False
    assert "mode 1 forward power is not finite" in ledger["invalidity_reasons"]


@pytest.mark.parametrize("signed_flux", [0.0, -1.0, float("nan")])
def test_nonpositive_or_nonfinite_signed_flux_rejects_coverage(
    signed_flux: float,
) -> None:
    ledger = _ledger(signed_flux=signed_flux)

    assert ledger["coverage_consistent"] is False
    assert ledger["purity_usable"] is False


def test_aggregate_purity_uses_summed_forward_modal_denominator() -> None:
    upper = _ledger(port="upper")
    lower = evaluate_output_modal_ledger(
        port_name="lower",
        desired_band=1,
        configured_bands=(1, 2, 3),
        signed_monitor_flux=54.0,
        band_records=(
            _propagating(1, forward_power=40.0, backward_power=1.0),
            _propagating(2, forward_power=10.0, backward_power=0.0),
            _evanescent(3),
        ),
        minimum_purity=0.95,
    )

    aggregate = aggregate_modal_ledgers(
        {"upper": upper, "lower": lower}, minimum_purity=0.95
    )

    assert aggregate["desired_forward_modal_power"] == 130.0
    assert aggregate["forward_modal_total"] == 150.0
    assert aggregate["backward_modal_total"] == 6.0
    assert aggregate["purity"] == 130.0 / 150.0
    assert aggregate["legacy_forward_mode_over_signed_flux_ratio"] == 130.0 / 150.0
    assert aggregate["purity_usable"] is True
    assert aggregate["purity_accepted"] is False


def test_aggregate_rejects_inconsistent_output_search_semantics() -> None:
    upper = _ledger(port="upper")
    lower = evaluate_output_modal_ledger(
        port_name="lower",
        desired_band=1,
        configured_bands=(1, 2),
        signed_monitor_flux=96.0,
        band_records=(
            _propagating(1, forward_power=90.0, backward_power=4.0),
            _propagating(2, forward_power=10.0, backward_power=1.0),
        ),
        minimum_purity=0.95,
    )

    aggregate = aggregate_modal_ledgers(
        {"upper": upper, "lower": lower}, minimum_purity=0.95
    )

    assert aggregate["search_complete"] is False
    assert aggregate["purity_usable"] is False
    assert "output mode searches are inconsistent" in aggregate["invalidity_reasons"]
