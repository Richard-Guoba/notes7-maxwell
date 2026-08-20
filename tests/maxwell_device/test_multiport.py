from __future__ import annotations

import math

import pytest

from experiments.maxwell_device.multiport import (
    Channel,
    ModeAmplitudeFlux,
    MultipleIncidentWavesError,
    ZeroIncidentPowerError,
    analyze_multiport,
    check_power_conservation,
    check_reciprocity,
    compute_s_parameters,
)
from experiments.maxwell_device.ports import (
    ModeBand,
    Port,
    PortKind,
    TravelDirection,
)


def _port(name: str, kind: PortKind, direction: TravelDirection) -> Port:
    return Port(
        name=name,
        kind=kind,
        position=(0.0, 0.0),
        tangent=(1.0, 0.0),
        width=1.0,
        mode_band=ModeBand(1, 2),
        direction=direction,
    )


INPUT = _port("in", PortKind.INPUT, TravelDirection.TOWARD_DEVICE)
OUT_A = _port("a", PortKind.OUTPUT, TravelDirection.AWAY_FROM_DEVICE)
OUT_B = _port("b", PortKind.OUTPUT, TravelDirection.AWAY_FROM_DEVICE)
SOURCE = Channel("in", 1)


def _record(
    port: str,
    *,
    direction: TravelDirection,
    amplitude: complex,
    power: float,
    mode: int = 1,
    evanescent: bool = False,
) -> ModeAmplitudeFlux:
    outward_sign = 1.0 if direction is TravelDirection.AWAY_FROM_DEVICE else -1.0
    return ModeAmplitudeFlux(
        channel=Channel(port, mode),
        frequency=0.64,
        direction=direction,
        amplitude=amplitude,
        power=power,
        signed_flux=outward_sign * max(power, 0.0),
        evanescent=evanescent,
    )


def test_lossless_50_50_splitter_metrics_and_complex_s_parameters() -> None:
    quarter_turn = complex(0.0, 1.0 / math.sqrt(2.0))
    records = [
        _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1),
        _record("in", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=0, power=0),
        _record(
            "a",
            direction=TravelDirection.AWAY_FROM_DEVICE,
            amplitude=1 / math.sqrt(2),
            power=0.5,
        ),
        _record("b", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=quarter_turn, power=0.5),
    ]

    metrics = analyze_multiport([INPUT, OUT_A, OUT_B], records, source=SOURCE)

    assert metrics.s_parameters[Channel("a", 1)] == pytest.approx(1 / math.sqrt(2))
    assert metrics.s_parameters[Channel("b", 1)] == pytest.approx(quarter_turn)
    assert metrics.reflection == 0.0
    assert metrics.total_transmission == 1.0
    assert metrics.modal_transmission == {
        Channel("a", 1): 0.5,
        Channel("b", 1): 0.5,
    }
    assert metrics.splitting_ratio == {"a": 0.5, "b": 0.5}
    assert metrics.imbalance == 0.0
    assert metrics.imbalance_db == 0.0
    assert metrics.excess_loss_db == 0.0
    assert metrics.radiation == 0.0
    assert metrics.output_phase_difference_rad == pytest.approx(math.pi / 2)
    assert metrics.power_conservation.passed


def test_asymmetric_reflective_and_lossy_device_metrics() -> None:
    records = [
        _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1),
        _record("in", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=0.2, power=0.04),
        _record(
            "a",
            direction=TravelDirection.AWAY_FROM_DEVICE,
            amplitude=math.sqrt(0.56),
            power=0.56,
        ),
        _record(
            "b",
            direction=TravelDirection.AWAY_FROM_DEVICE,
            amplitude=math.sqrt(0.24),
            power=0.24,
        ),
    ]

    metrics = analyze_multiport([INPUT, OUT_A, OUT_B], records, source=SOURCE)

    assert metrics.reflection == pytest.approx(0.04)
    assert metrics.total_transmission == pytest.approx(0.8)
    assert metrics.splitting_ratio == pytest.approx({"a": 0.7, "b": 0.3})
    assert metrics.imbalance == pytest.approx(0.4)
    assert metrics.imbalance_db == pytest.approx(10 * math.log10(0.7 / 0.3))
    assert metrics.excess_loss_db == pytest.approx(-10 * math.log10(0.8))
    assert metrics.radiation == pytest.approx(0.16)


def test_absorbed_power_is_not_reported_as_radiation() -> None:
    records = [
        _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=2, power=4),
        _record("a", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=math.sqrt(3), power=3),
    ]

    metrics = analyze_multiport(
        [INPUT, OUT_A],
        records,
        source=SOURCE,
        absorbed_power=0.5,
    )

    assert metrics.total_transmission == pytest.approx(0.75)
    assert metrics.absorption == pytest.approx(0.125)
    assert metrics.radiation == pytest.approx(0.125)
    assert metrics.power_conservation.passed


def test_one_and_three_output_devices_have_deterministic_split_metrics() -> None:
    out_c = _port("c", PortKind.OUTPUT, TravelDirection.AWAY_FROM_DEVICE)
    incident = _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1)

    one = analyze_multiport(
        [INPUT, OUT_A],
        [incident, _record("a", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=1, power=1)],
        source=SOURCE,
    )
    assert one.splitting_ratio == {"a": 1.0}
    assert one.imbalance == 0.0
    assert one.output_phase_difference_rad is None

    three = analyze_multiport(
        [INPUT, OUT_A, OUT_B, out_c],
        [
            incident,
            _record(
                "a",
                direction=TravelDirection.AWAY_FROM_DEVICE,
                amplitude=math.sqrt(0.5),
                power=0.5,
            ),
            _record("b", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=0.5, power=0.25),
            _record("c", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=0.5j, power=0.25),
        ],
        source=SOURCE,
    )
    assert three.splitting_ratio == {"a": 0.5, "b": 0.25, "c": 0.25}
    assert three.imbalance == 0.25
    assert len(three.phase_differences_rad) == 3
    assert three.output_phase_difference_rad is None


def test_evanescent_modes_and_numerical_noise_do_not_add_power() -> None:
    records = [
        _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1),
        _record("a", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=1, power=1),
        _record(
            "a",
            mode=2,
            direction=TravelDirection.AWAY_FROM_DEVICE,
            amplitude=10,
            power=0,
            evanescent=True,
        ),
        _record("b", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=1e-14, power=-1e-14),
    ]

    metrics = analyze_multiport([INPUT, OUT_A, OUT_B], records, source=SOURCE, noise_floor=1e-12)

    assert Channel("a", 2) not in metrics.s_parameters
    assert metrics.total_transmission == 1.0
    assert metrics.splitting_ratio == {"a": 1.0, "b": 0.0}


def test_zero_input_and_unrequested_backward_incidence_fail_explicitly() -> None:
    zero = _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=0, power=0)
    with pytest.raises(ZeroIncidentPowerError, match="zero incident power"):
        analyze_multiport([INPUT, OUT_A], [zero], source=SOURCE)

    records = [
        _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1),
        _record("a", direction=TravelDirection.TOWARD_DEVICE, amplitude=0.1, power=0.01),
    ]
    with pytest.raises(MultipleIncidentWavesError, match="backward/incoming"):
        compute_s_parameters([INPUT, OUT_A], records, source=SOURCE)


def test_inconsistent_negative_power_and_out_of_band_modes_fail() -> None:
    incident = _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1)
    negative = _record("a", direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=0, power=-0.01)
    with pytest.raises(ValueError, match="negative modal power"):
        analyze_multiport([INPUT, OUT_A], [incident, negative], source=SOURCE)

    outside = _record("a", mode=3, direction=TravelDirection.AWAY_FROM_DEVICE, amplitude=1, power=1)
    with pytest.raises(ValueError, match="outside configured mode band"):
        analyze_multiport([INPUT, OUT_A], [incident, outside], source=SOURCE)


def test_analysis_requires_selected_input_and_at_least_one_output() -> None:
    incident = _record("in", direction=TravelDirection.TOWARD_DEVICE, amplitude=1, power=1)
    with pytest.raises(ValueError, match="at least one output"):
        analyze_multiport([INPUT], [incident], source=SOURCE)

    mislabeled = _port("in", PortKind.OUTPUT, TravelDirection.TOWARD_DEVICE)
    with pytest.raises(ValueError, match="configured input port"):
        analyze_multiport([mislabeled, OUT_A], [incident], source=SOURCE)


def test_flux_sign_must_agree_with_device_relative_direction() -> None:
    inconsistent = ModeAmplitudeFlux(
        channel=SOURCE,
        frequency=0.64,
        direction=TravelDirection.TOWARD_DEVICE,
        amplitude=1,
        power=1,
        signed_flux=1,
    )
    with pytest.raises(ValueError, match="positive signed flux"):
        analyze_multiport([INPUT, OUT_A], [inconsistent], source=SOURCE)


def test_power_conservation_reports_missing_and_inconsistent_terms() -> None:
    missing = check_power_conservation(
        incident_power=1.0,
        reflected_power=0.1,
        transmitted_power=0.7,
    )
    assert not missing.passed
    assert missing.residual_power == pytest.approx(0.2)
    assert "missing power term" in missing.message

    inconsistent = check_power_conservation(
        incident_power=1.0,
        reflected_power=0.2,
        transmitted_power=0.9,
        radiated_power=0.0,
        absorbed_power=0.0,
    )
    assert not inconsistent.passed
    assert "exceeds incident power" in inconsistent.message

    balanced = check_power_conservation(
        incident_power=1.0,
        reflected_power=0.1,
        transmitted_power=0.7,
        radiated_power=0.15,
        absorbed_power=0.05,
    )
    assert balanced.passed


def test_reciprocity_checks_complex_s_matrix_and_missing_reverse_terms() -> None:
    a = Channel("a", 1)
    b = Channel("b", 1)
    reciprocal = check_reciprocity({(a, b): 0.3 + 0.2j, (b, a): 0.3 + 0.2j})
    assert reciprocal.passed
    assert reciprocal.max_error == 0.0

    nonreciprocal = check_reciprocity({(a, b): 0.3, (b, a): 0.5})
    assert not nonreciprocal.passed
    assert nonreciprocal.max_error == pytest.approx(0.2)
    assert "inconsistent reciprocal pair" in nonreciprocal.failures[0]

    missing = check_reciprocity({(a, b): 0.3})
    assert not missing.passed
    assert "missing reverse term" in missing.failures[0]
