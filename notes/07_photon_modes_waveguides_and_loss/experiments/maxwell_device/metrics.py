"""Physical indicators and acceptance decisions for finite devices."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Mapping, Sequence


@dataclass(frozen=True)
class PowerReport:
    reflectance: float
    total_transmission: float
    modal_transmission: float
    radiation_fraction: float
    mode_purity: float
    insertion_loss_db: float
    accepted: bool
    failures: tuple[str, ...]

    def to_record(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class ConvergenceReport:
    final_drift: float
    maximum_drift: float
    accepted: bool
    failures: tuple[str, ...]

    def to_record(self) -> dict[str, object]:
        return asdict(self)


def _finite(name: str, value: float) -> float:
    converted = float(value)
    if not math.isfinite(converted):
        raise ValueError(f"{name} must be finite")
    return converted


def evaluate_power_metrics(
    *,
    incident_power: float,
    reflected_power: float,
    total_transmitted_power: float,
    desired_mode_power: float,
    power_tolerance: float,
    minimum_mode_purity: float,
) -> PowerReport:
    incident = _finite("incident power", incident_power)
    if incident <= 0:
        raise ValueError("incident power must be positive")
    reflected = _finite("reflected power", reflected_power) / incident
    transmitted = _finite("total transmitted power", total_transmitted_power) / incident
    modal = _finite("desired mode power", desired_mode_power) / incident
    tolerance = _finite("power tolerance", power_tolerance)
    if not 0 < tolerance < 1:
        raise ValueError("power tolerance must lie between zero and one")

    failures: list[str] = []
    if reflected < -tolerance:
        failures.append("negative reflectance exceeds tolerance")
    if transmitted < -tolerance:
        failures.append("negative total transmission exceeds tolerance")
    if modal < -tolerance:
        failures.append("negative modal transmission exceeds tolerance")
    reflected = max(0.0, reflected)
    transmitted = max(0.0, transmitted)
    modal = max(0.0, modal)
    if reflected + transmitted > 1.0 + tolerance:
        failures.append("reflected plus transmitted power exceeds incident power")
    if modal > transmitted + tolerance:
        failures.append("desired-mode power exceeds total transmitted power")
    radiation = 1.0 - reflected - transmitted
    purity = modal / transmitted if transmitted > 0 else 0.0
    if purity < minimum_mode_purity:
        failures.append("output mode purity is below the declared minimum")
    insertion_loss = -10.0 * math.log10(modal) if modal > 0 else math.inf
    return PowerReport(
        reflectance=reflected,
        total_transmission=transmitted,
        modal_transmission=modal,
        radiation_fraction=radiation,
        mode_purity=purity,
        insertion_loss_db=insertion_loss,
        accepted=not failures,
        failures=tuple(failures),
    )


def evaluate_convergence(
    *, levels: Sequence[Mapping[str, float]], maximum_drift: float
) -> ConvergenceReport:
    if len(levels) < 2:
        raise ValueError("convergence requires at least two levels")
    resolutions = [int(level["resolution"]) for level in levels]
    if any(right <= left for left, right in zip(resolutions, resolutions[1:])):
        raise ValueError("convergence levels must have increasing resolution")
    transmissions = [
        _finite("total transmission", level["total_transmission"])
        for level in levels
    ]
    drift = abs(transmissions[-1] - transmissions[-2])
    limit = _finite("maximum drift", maximum_drift)
    failures = () if drift <= limit else ("resolution transmission drift exceeds limit",)
    return ConvergenceReport(
        final_drift=drift,
        maximum_drift=limit,
        accepted=not failures,
        failures=failures,
    )
