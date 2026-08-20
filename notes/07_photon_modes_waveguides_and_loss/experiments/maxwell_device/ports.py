"""Solver-neutral port and eigenmode-monitor contracts.

Coordinate and sign convention
------------------------------
``Port.tangent`` is the unit propagation direction of the port's nominal
mode. ``Port.direction`` says whether that direction points toward or away
from the finite device. ``Port.outward_tangent`` is therefore always the
normal pointing out of the device and is the normal used for signed flux.
Positive outward flux leaves the device; incident flux is negative.

Meep integration contract
--------------------------
For every :class:`EigenmodeMonitorRequest`, WP-06 must create a flux/mode
region centered at ``center``, spanning the complete transverse waveguide
cross-section, with normal ``normal`` and all requested frequencies. It must
retain:

* the complex ``alpha`` coefficient for every requested mode and both Meep
  propagation bands/directions;
* the corresponding mode number, frequency, dominant wave-vector direction,
  and group velocity (or an equivalent direction discriminator);
* per-mode power after Meep's eigenmode normalization, plus the signed total
  flux through the same monitor;
* incident/reference coefficients from a straight normalization run, before
  subtraction, as well as the device-run coefficients.

The integration layer maps Meep's coordinate-direction coefficients into
``TOWARD_DEVICE`` and ``AWAY_FROM_DEVICE`` using ``normal``. It must not infer
incident/outgoing direction from input/output role alone. Evanescent modes
must be flagged instead of being assigned propagating power. The complex
coefficients passed to :mod:`multiport` must share one time-harmonic and phase
reference convention; the repository contract uses ``exp(-i omega t)``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Iterable


Point2D = tuple[float, float]


class PortKind(str, Enum):
    """Role of a port in the requested device excitation."""

    INPUT = "input"
    OUTPUT = "output"


class TravelDirection(str, Enum):
    """Physical travel direction relative to the finite device."""

    TOWARD_DEVICE = "toward_device"
    AWAY_FROM_DEVICE = "away_from_device"


@dataclass(frozen=True, slots=True)
class ModeBand:
    """Inclusive, one-based eigenmode range."""

    first: int
    last: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.first, int)
            or isinstance(self.first, bool)
            or not isinstance(self.last, int)
            or isinstance(self.last, bool)
        ):
            raise TypeError("mode band endpoints must be integers")
        if self.first < 1 or self.last < 1:
            raise ValueError("mode indices must be positive and one-based")
        if self.last < self.first:
            raise ValueError("mode band must be ordered from first to last")

    @property
    def indices(self) -> tuple[int, ...]:
        return tuple(range(self.first, self.last + 1))

    def __contains__(self, mode_index: object) -> bool:
        return (
            isinstance(mode_index, int)
            and self.first <= mode_index <= self.last
        )


def _finite_pair(value: Iterable[float], *, field: str) -> Point2D:
    pair = tuple(float(component) for component in value)
    if len(pair) != 2 or not all(math.isfinite(component) for component in pair):
        raise ValueError(f"{field} must contain two finite coordinates")
    return pair[0], pair[1]


@dataclass(frozen=True, slots=True)
class Port:
    """A backend-independent input or output port."""

    name: str
    kind: PortKind
    position: Point2D
    tangent: Point2D
    width: float
    mode_band: ModeBand
    direction: TravelDirection

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("port name must not be empty")

        position = _finite_pair(self.position, field="position")
        tangent = _finite_pair(self.tangent, field="tangent")
        norm = math.hypot(*tangent)
        if norm == 0.0:
            raise ValueError("port tangent must be non-zero")
        width = float(self.width)
        if not math.isfinite(width) or width <= 0.0:
            raise ValueError("port width must be finite and positive")

        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "position", position)
        object.__setattr__(self, "tangent", (tangent[0] / norm, tangent[1] / norm))
        object.__setattr__(self, "width", width)

    @property
    def outward_tangent(self) -> Point2D:
        sign = 1.0 if self.direction is TravelDirection.AWAY_FROM_DEVICE else -1.0
        return sign * self.tangent[0], sign * self.tangent[1]


@dataclass(frozen=True, slots=True)
class EigenmodeMonitorRequest:
    """The solver-neutral data needed to place one Meep mode monitor."""

    port_name: str
    center: Point2D
    normal: Point2D
    transverse_span: float
    frequencies: tuple[float, ...]
    mode_indices: tuple[int, ...]

    @classmethod
    def from_port(
        cls,
        port: Port,
        *,
        frequencies: Iterable[float],
    ) -> "EigenmodeMonitorRequest":
        frequency_values = tuple(float(value) for value in frequencies)
        if not frequency_values or not all(
            math.isfinite(value) and value > 0.0 for value in frequency_values
        ):
            raise ValueError("monitor frequency values must be finite and positive")
        return cls(
            port_name=port.name,
            center=port.position,
            normal=port.outward_tangent,
            transverse_span=port.width,
            frequencies=frequency_values,
            mode_indices=port.mode_band.indices,
        )
