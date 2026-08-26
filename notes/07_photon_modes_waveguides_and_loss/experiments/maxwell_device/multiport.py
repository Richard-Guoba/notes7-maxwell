"""Multiport scattering metrics independent of any Maxwell backend.

The module uses power-wave S-parameters with an ``exp(-i omega t)`` time
convention. For one selected excitation ``j``, ``S[i, j]`` is the complex
outgoing modal amplitude in channel ``i`` divided by the incident amplitude
in channel ``j``. Amplitudes supplied by a backend must therefore use a
consistent phase reference and power normalization.

All directions are relative to the finite device, not Meep's global
coordinate axes. Propagating power is non-negative. ``signed_flux`` is
positive out of the device and negative into it. Evanescent records retain
their complex amplitude for provenance but are excluded from power metrics
and power-wave S-parameters.

Metric definitions
------------------
``reflection`` is all outgoing guided power at the excited input port divided
by incident guided power. ``total_transmission`` is outgoing guided power at
all configured output ports divided by incident power. Per-mode transmission
uses the same denominator. Splitting ratios normalize each output port's
guided power by total guided output power. Dimensionless imbalance is
``(max(T_port) - min(T_port)) / sum(T_port)``; ``imbalance_db`` is
``10 log10(max(T_port) / min(T_port))``. Excess loss is
``-10 log10(total_transmission)``. ``radiation`` is the non-negative residual
after reflection, guided transmission, and explicitly supplied absorption;
it includes any unmodelled loss and must not be interpreted as pure radiation
unless absorption and all other channels are independently accounted for.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import cmath
import math
from typing import Iterable, Mapping, Sequence

from .ports import Port, PortKind, TravelDirection


class ZeroIncidentPowerError(ValueError):
    """Raised when ratios cannot be normalized by a physical input."""


class MultipleIncidentWavesError(ValueError):
    """Raised when a single-excitation analysis contains another input wave."""


@dataclass(frozen=True, order=True, slots=True)
class Channel:
    """A port and one-based mode index."""

    port_name: str
    mode_index: int

    def __post_init__(self) -> None:
        if not self.port_name or not self.port_name.strip():
            raise ValueError("channel port name must not be empty")
        if self.mode_index < 1:
            raise ValueError("channel mode index must be positive and one-based")
        object.__setattr__(self, "port_name", self.port_name.strip())


@dataclass(frozen=True, slots=True)
class ModeAmplitudeFlux:
    """One modal coefficient and its solver-reported power/flux data."""

    channel: Channel
    frequency: float
    direction: TravelDirection
    amplitude: complex
    power: float
    signed_flux: float
    evanescent: bool = False

    def __post_init__(self) -> None:
        frequency = float(self.frequency)
        amplitude = complex(self.amplitude)
        power = float(self.power)
        signed_flux = float(self.signed_flux)
        if not math.isfinite(frequency) or frequency <= 0.0:
            raise ValueError("mode frequency must be finite and positive")
        if not math.isfinite(amplitude.real) or not math.isfinite(amplitude.imag):
            raise ValueError("mode amplitude must be finite")
        if not math.isfinite(power):
            raise ValueError("modal power must be finite")
        if not math.isfinite(signed_flux):
            raise ValueError("signed flux must be finite")
        object.__setattr__(self, "frequency", frequency)
        object.__setattr__(self, "amplitude", amplitude)
        object.__setattr__(self, "power", power)
        object.__setattr__(self, "signed_flux", signed_flux)


@dataclass(frozen=True, slots=True)
class PowerConservationCheck:
    passed: bool
    residual_power: float
    relative_residual: float
    message: str


@dataclass(frozen=True, slots=True)
class ReciprocityCheck:
    passed: bool
    max_error: float
    failures: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MultiportMetrics:
    source: Channel
    frequency: float
    s_parameters: Mapping[Channel, complex]
    reflection: float
    total_transmission: float
    modal_transmission: Mapping[Channel, float]
    splitting_ratio: Mapping[str, float]
    imbalance: float
    imbalance_db: float
    excess_loss_db: float
    absorption: float
    radiation: float
    phase_differences_rad: Mapping[tuple[Channel, Channel], float]
    output_phase_difference_rad: float | None
    power_conservation: PowerConservationCheck


def _port_map(ports: Sequence[Port]) -> dict[str, Port]:
    result: dict[str, Port] = {}
    for port in ports:
        if port.name in result:
            raise ValueError(f"duplicate port name: {port.name}")
        result[port.name] = port
    if not result:
        raise ValueError("at least one port is required")
    return result


def _clean_power(power: float, noise_floor: float) -> float:
    if power < -noise_floor:
        raise ValueError(f"negative modal power exceeds numerical noise: {power}")
    return 0.0 if abs(power) <= noise_floor else power


def _validated_records(
    ports: Sequence[Port],
    records: Iterable[ModeAmplitudeFlux],
    *,
    noise_floor: float,
) -> tuple[dict[str, Port], tuple[ModeAmplitudeFlux, ...]]:
    if not math.isfinite(noise_floor) or noise_floor < 0.0:
        raise ValueError("noise floor must be finite and non-negative")
    by_name = _port_map(ports)
    materialized = tuple(records)
    if not materialized:
        raise ValueError("at least one mode-amplitude record is required")

    frequencies = {record.frequency for record in materialized}
    if len(frequencies) != 1:
        raise ValueError("one analysis must contain exactly one frequency")

    seen: set[tuple[Channel, TravelDirection]] = set()
    for record in materialized:
        port = by_name.get(record.channel.port_name)
        if port is None:
            raise ValueError(f"record references unknown port: {record.channel.port_name}")
        if record.channel.mode_index not in port.mode_band:
            raise ValueError(
                f"mode {record.channel.mode_index} is outside configured mode band "
                f"for port {port.name}"
            )
        key = (record.channel, record.direction)
        if key in seen:
            raise ValueError(
                f"duplicate {record.direction.value} record for {record.channel}"
            )
        seen.add(key)
        _clean_power(record.power, noise_floor)
        if not record.evanescent:
            if (
                record.direction is TravelDirection.AWAY_FROM_DEVICE
                and record.signed_flux < -noise_floor
            ):
                raise ValueError("outgoing mode has inconsistent negative signed flux")
            if (
                record.direction is TravelDirection.TOWARD_DEVICE
                and record.signed_flux > noise_floor
            ):
                raise ValueError("incident mode has inconsistent positive signed flux")
    return by_name, materialized


def _source_record(
    records: Sequence[ModeAmplitudeFlux],
    source: Channel,
) -> ModeAmplitudeFlux:
    matches = [
        record
        for record in records
        if record.channel == source
        and record.direction is TravelDirection.TOWARD_DEVICE
        and not record.evanescent
    ]
    if len(matches) != 1:
        raise ZeroIncidentPowerError(
            f"source {source} requires exactly one propagating incident record"
        )
    return matches[0]


def compute_s_parameters(
    ports: Sequence[Port],
    records: Iterable[ModeAmplitudeFlux],
    *,
    source: Channel,
    noise_floor: float = 1e-12,
) -> dict[Channel, complex]:
    """Return one S-matrix column for a single incident channel."""

    _, checked = _validated_records(ports, records, noise_floor=noise_floor)
    incident = _source_record(checked, source)
    if abs(incident.amplitude) <= noise_floor:
        raise ZeroIncidentPowerError("zero incident amplitude prevents S-parameter normalization")

    for record in checked:
        if (
            record.direction is TravelDirection.TOWARD_DEVICE
            and record is not incident
            and not record.evanescent
            and (
                abs(record.amplitude) > noise_floor
                or _clean_power(record.power, noise_floor) > 0.0
            )
        ):
            raise MultipleIncidentWavesError(
                "backward/incoming modal power was found outside the selected source; "
                "run one excitation at a time"
            )

    return {
        record.channel: record.amplitude / incident.amplitude
        for record in checked
        if record.direction is TravelDirection.AWAY_FROM_DEVICE
        and not record.evanescent
    }


def _wrapped_phase_difference(first: complex, second: complex) -> float:
    difference = cmath.phase(second) - cmath.phase(first)
    return (difference + math.pi) % (2.0 * math.pi) - math.pi


def analyze_multiport(
    ports: Sequence[Port],
    records: Iterable[ModeAmplitudeFlux],
    *,
    source: Channel,
    absorbed_power: float = 0.0,
    noise_floor: float = 1e-12,
    power_tolerance: float = 1e-9,
) -> MultiportMetrics:
    """Compute single-excitation scattering and splitter metrics."""

    port_by_name, checked = _validated_records(
        ports,
        records,
        noise_floor=noise_floor,
    )
    source_port = port_by_name.get(source.port_name)
    if source_port is None or source_port.kind is not PortKind.INPUT:
        raise ValueError("selected source must belong to a configured input port")
    if not any(port.kind is PortKind.OUTPUT for port in ports):
        raise ValueError("multiport analysis requires at least one output port")
    incident = _source_record(checked, source)
    incident_power = _clean_power(incident.power, noise_floor)
    if incident_power == 0.0:
        raise ZeroIncidentPowerError("zero incident power prevents metric normalization")
    if not math.isfinite(absorbed_power) or absorbed_power < 0.0:
        raise ValueError("absorbed power must be finite and non-negative")

    s_parameters = compute_s_parameters(
        ports,
        checked,
        source=source,
        noise_floor=noise_floor,
    )
    outgoing = tuple(
        record
        for record in checked
        if record.direction is TravelDirection.AWAY_FROM_DEVICE
        and not record.evanescent
    )
    outgoing_power = {
        record.channel: _clean_power(record.power, noise_floor)
        for record in outgoing
    }

    reflected_power = sum(
        power
        for channel, power in outgoing_power.items()
        if channel.port_name == source.port_name
    )
    output_names = tuple(
        port.name for port in ports if port.kind is PortKind.OUTPUT
    )
    power_by_output = {
        name: sum(
            power
            for channel, power in outgoing_power.items()
            if channel.port_name == name
        )
        for name in output_names
    }
    transmitted_power = sum(power_by_output.values())

    reflection = reflected_power / incident_power
    total_transmission = transmitted_power / incident_power
    modal_transmission = {
        channel: power / incident_power
        for channel, power in outgoing_power.items()
        if port_by_name[channel.port_name].kind is PortKind.OUTPUT
        and power > 0.0
    }
    splitting_ratio = {
        name: (power / transmitted_power if transmitted_power > 0.0 else 0.0)
        for name, power in power_by_output.items()
    }

    if len(power_by_output) <= 1 or transmitted_power == 0.0:
        imbalance = 0.0
        imbalance_db = 0.0
    else:
        maximum = max(power_by_output.values())
        minimum = min(power_by_output.values())
        imbalance = (maximum - minimum) / transmitted_power
        imbalance_db = math.inf if minimum == 0.0 else 10.0 * math.log10(maximum / minimum)

    excess_loss_db = (
        math.inf
        if total_transmission == 0.0
        else -10.0 * math.log10(total_transmission)
    )
    absorption = absorbed_power / incident_power
    residual_power = incident_power - reflected_power - transmitted_power - absorbed_power
    radiation_power = 0.0 if residual_power <= noise_floor else residual_power
    radiation = radiation_power / incident_power

    phase_records = [
        record
        for record in outgoing
        if port_by_name[record.channel.port_name].kind is PortKind.OUTPUT
        and outgoing_power[record.channel] > noise_floor
        and abs(record.amplitude) > noise_floor
    ]
    phase_differences = {
        (first.channel, second.channel): _wrapped_phase_difference(
            first.amplitude,
            second.amplitude,
        )
        for first, second in combinations(phase_records, 2)
    }
    output_phase_difference = (
        next(iter(phase_differences.values()))
        if len(phase_records) == 2
        else None
    )

    conservation = check_power_conservation(
        incident_power=incident_power,
        reflected_power=reflected_power,
        transmitted_power=transmitted_power,
        radiated_power=radiation_power,
        absorbed_power=absorbed_power,
        tolerance=power_tolerance,
    )
    return MultiportMetrics(
        source=source,
        frequency=incident.frequency,
        s_parameters=s_parameters,
        reflection=reflection,
        total_transmission=total_transmission,
        modal_transmission=modal_transmission,
        splitting_ratio=splitting_ratio,
        imbalance=imbalance,
        imbalance_db=imbalance_db,
        excess_loss_db=excess_loss_db,
        absorption=absorption,
        radiation=radiation,
        phase_differences_rad=phase_differences,
        output_phase_difference_rad=output_phase_difference,
        power_conservation=conservation,
    )


def check_power_conservation(
    *,
    incident_power: float,
    reflected_power: float,
    transmitted_power: float,
    radiated_power: float | None = None,
    absorbed_power: float | None = None,
    tolerance: float = 1e-9,
) -> PowerConservationCheck:
    """Check a power budget and diagnose unaccounted or excessive power."""

    values = (incident_power, reflected_power, transmitted_power)
    if not all(math.isfinite(value) and value >= 0.0 for value in values):
        raise ValueError("incident, reflected, and transmitted powers must be non-negative")
    if incident_power == 0.0:
        raise ZeroIncidentPowerError("zero incident power cannot define a power balance")
    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("power tolerance must be finite and non-negative")
    for label, value in (
        ("radiated", radiated_power),
        ("absorbed", absorbed_power),
    ):
        if value is not None and (not math.isfinite(value) or value < 0.0):
            raise ValueError(f"{label} power must be finite and non-negative")

    accounted = (
        reflected_power
        + transmitted_power
        + (radiated_power or 0.0)
        + (absorbed_power or 0.0)
    )
    residual = incident_power - accounted
    relative = residual / incident_power
    passed = abs(relative) <= tolerance
    if passed:
        message = "power is conserved within tolerance"
    elif residual > 0.0:
        omitted = []
        if radiated_power is None:
            omitted.append("radiation")
        if absorbed_power is None:
            omitted.append("absorption")
        suffix = f"; unchecked terms: {', '.join(omitted)}" if omitted else ""
        message = f"missing power term of {residual:.12g}{suffix}"
    else:
        message = f"accounted outgoing/loss power exceeds incident power by {-residual:.12g}"
    return PowerConservationCheck(passed, residual, relative, message)


def check_reciprocity(
    s_matrix: Mapping[tuple[Channel, Channel], complex],
    *,
    tolerance: float = 1e-9,
) -> ReciprocityCheck:
    """Check ``S[i,j] == S[j,i]`` for all supplied off-diagonal terms."""

    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("reciprocity tolerance must be finite and non-negative")
    failures: list[str] = []
    errors: list[float] = []
    visited: set[frozenset[Channel]] = set()
    for destination, source in sorted(s_matrix):
        if destination == source:
            continue
        pair = frozenset((destination, source))
        if pair in visited:
            continue
        visited.add(pair)
        reverse_key = (source, destination)
        if reverse_key not in s_matrix:
            failures.append(
                f"missing reverse term S[{source},{destination}] for "
                f"S[{destination},{source}]"
            )
            continue
        error = abs(complex(s_matrix[(destination, source)]) - complex(s_matrix[reverse_key]))
        errors.append(error)
        if error > tolerance:
            failures.append(
                f"inconsistent reciprocal pair {destination}<->{source}: error {error:.12g}"
            )
    return ReciprocityCheck(
        passed=not failures,
        max_error=max(errors, default=0.0),
        failures=tuple(failures),
    )
