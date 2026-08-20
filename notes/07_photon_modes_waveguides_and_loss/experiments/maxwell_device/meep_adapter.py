"""Adapters for complex multiport records produced by Meep runs."""

from __future__ import annotations

import cmath
from typing import Iterable, Mapping

from .multiport import Channel, ModeAmplitudeFlux, MultiportMetrics, check_reciprocity


def _channel(channel: Channel) -> str:
    return f"{channel.port_name}:{channel.mode_index}"


def _complex(value: complex) -> dict[str, float]:
    number = complex(value)
    return {"real": number.real, "imag": number.imag, "magnitude": abs(number), "phase_rad": cmath.phase(number), "power": abs(number) ** 2}


def serialize_multiport_metrics(metrics: MultiportMetrics) -> dict[str, object]:
    """Preserve complex amplitude, phase, power, and honest residual labels."""
    return {
        "source": _channel(metrics.source),
        "frequency": metrics.frequency,
        "s_parameters": {_channel(channel): _complex(value) for channel, value in sorted(metrics.s_parameters.items())},
        "reflection": metrics.reflection,
        "total_transmission": metrics.total_transmission,
        "modal_transmission": {_channel(channel): power for channel, power in sorted(metrics.modal_transmission.items())},
        "splitting_ratio": dict(metrics.splitting_ratio),
        "imbalance": metrics.imbalance,
        "imbalance_db": metrics.imbalance_db,
        "excess_loss_db": metrics.excess_loss_db,
        "absorption": metrics.absorption,
        "unmonitored_power": metrics.radiation,
        "unmonitored_power_label": "power-balance residual; not identified as radiation or absorption",
        "phase_differences_rad": {f"{_channel(first)},{_channel(second)}": phase for (first, second), phase in metrics.phase_differences_rad.items()},
        "output_phase_difference_rad": metrics.output_phase_difference_rad,
        "power_balance": {
            "passed": metrics.power_conservation.passed,
            "residual_power": metrics.power_conservation.residual_power,
            "relative_residual": metrics.power_conservation.relative_residual,
            "message": metrics.power_conservation.message,
        },
    }


def serialize_mode_records(records: Iterable[ModeAmplitudeFlux]) -> list[dict[str, object]]:
    """Retain backend direction and propagation evidence for every channel."""
    return [
        {
            "channel": _channel(record.channel),
            "frequency": record.frequency,
            "direction": record.direction.value,
            "amplitude": _complex(record.amplitude),
            "power": record.power,
            "signed_flux": record.signed_flux,
            "propagating": not record.evanescent,
            "evanescent": record.evanescent,
        }
        for record in records
    ]


def assemble_s_matrix(columns: Mapping[Channel, Mapping[Channel, complex]], *, reciprocity_tolerance: float = 1e-9) -> dict[str, object]:
    """Assemble an S matrix only from repeated single-input excitations."""
    sources = set(columns)
    channels = sources | {destination for column in columns.values() for destination in column}
    if not columns or sources != channels:
        missing = sorted(_channel(channel) for channel in channels - sources)
        raise ValueError(f"complete S-matrix requires one excitation per column; missing {missing}")
    matrix = {(destination, source): value for source, column in columns.items() for destination, value in column.items()}
    if set(matrix) != {(destination, source) for source in channels for destination in channels}:
        raise ValueError("complete S-matrix requires every output channel in every column")
    reciprocity = check_reciprocity(matrix, tolerance=reciprocity_tolerance)
    return {
        "columns": [_channel(source) for source in sorted(sources)],
        "s_parameters": {f"{_channel(destination)},{_channel(source)}": _complex(value) for (destination, source), value in sorted(matrix.items())},
        "reciprocity": {"passed": reciprocity.passed, "max_error": reciprocity.max_error, "failures": list(reciprocity.failures)},
    }
