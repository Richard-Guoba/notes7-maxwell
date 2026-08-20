"""Solver result types without a dependency on Meep."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

import numpy as np


@dataclass(frozen=True)
class BendResult:
    resolution: int
    incident_power: float
    reflected_power: float
    total_transmitted_power: float
    desired_mode_power: float
    metrics: Mapping[str, object]
    epsilon: np.ndarray
    ez: np.ndarray
    x: np.ndarray
    y: np.ndarray
    geometry: Mapping[str, object]
    runtime_seconds: float
    source_excitation: Mapping[str, object] = field(default_factory=dict)
    s_parameters: Mapping[str, object] = field(default_factory=dict)
    multiport_metrics: Mapping[str, object] = field(default_factory=dict)
    power_checks: Mapping[str, object] = field(default_factory=dict)
