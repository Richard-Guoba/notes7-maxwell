from __future__ import annotations

import math
import importlib

import pytest

from experiments.maxwell_device.multiport import Channel, ModeAmplitudeFlux, analyze_multiport
from experiments.maxwell_device.ports import ModeBand, Port, PortKind, TravelDirection


def _port(name: str, kind: PortKind, direction: TravelDirection) -> Port:
    return Port(name, kind, (0, 0), (1, 0), 1.0, ModeBand(1, 1), direction)


def _record(port: str, direction: TravelDirection, amplitude: complex) -> ModeAmplitudeFlux:
    power = abs(amplitude) ** 2
    sign = -1 if direction is TravelDirection.TOWARD_DEVICE else 1
    return ModeAmplitudeFlux(Channel(port, 1), 0.64, direction, amplitude, power, sign * power)


def test_multiport_record_preserves_complex_amplitude_power_phase_and_direction() -> None:
    adapter = importlib.import_module("experiments.maxwell_device.meep_adapter")
    ports = (
        _port("in", PortKind.INPUT, TravelDirection.TOWARD_DEVICE),
        _port("a", PortKind.OUTPUT, TravelDirection.AWAY_FROM_DEVICE),
        _port("b", PortKind.OUTPUT, TravelDirection.AWAY_FROM_DEVICE),
    )
    metrics = analyze_multiport(
        ports,
        (
            _record("in", TravelDirection.TOWARD_DEVICE, 1 + 0j),
            _record("a", TravelDirection.AWAY_FROM_DEVICE, 0.5 + 0.5j),
            _record("b", TravelDirection.AWAY_FROM_DEVICE, 0.5 - 0.5j),
        ),
        source=Channel("in", 1),
        power_tolerance=1e-12,
    )

    record = adapter.serialize_multiport_metrics(metrics)

    assert record["s_parameters"]["a:1"] == {
        "real": 0.5,
        "imag": 0.5,
        "magnitude": pytest.approx(1 / math.sqrt(2)),
        "phase_rad": pytest.approx(math.pi / 4),
        "power": pytest.approx(0.5),
    }
    assert record["power_balance"]["passed"] is True
    assert record["unmonitored_power"] == 0.0
    assert "radiation" not in record


def test_complete_s_matrix_requires_one_single_input_excitation_per_column() -> None:
    adapter = importlib.import_module("experiments.maxwell_device.meep_adapter")
    a = Channel("a", 1)
    b = Channel("b", 1)

    matrix = adapter.assemble_s_matrix({a: {a: 0.1, b: 0.9j}, b: {a: 0.9j, b: 0.1}})

    assert matrix["columns"] == ["a:1", "b:1"]
    assert matrix["s_parameters"]["b:1,a:1"]["imag"] == 0.9
    assert matrix["reciprocity"]["passed"] is True
    with pytest.raises(ValueError, match="complete S-matrix"):
        adapter.assemble_s_matrix({a: {a: 0.1, b: 0.9j}})


def test_mode_records_retain_direction_flux_and_evanescent_status() -> None:
    adapter = importlib.import_module("experiments.maxwell_device.meep_adapter")
    records = adapter.serialize_mode_records([
        _record("in", TravelDirection.TOWARD_DEVICE, 1 + 0j),
        ModeAmplitudeFlux(Channel("a", 2), 0.64, TravelDirection.AWAY_FROM_DEVICE, 0.2j, 0.0, 0.0, evanescent=True),
    ])

    assert records[0]["direction"] == "toward_device"
    assert records[0]["signed_flux"] == -1.0
    assert records[0]["propagating"] is True
    assert records[1]["evanescent"] is True
    assert records[1]["amplitude"]["imag"] == 0.2
