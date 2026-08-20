"""Solver result types without a dependency on Meep."""

from __future__ import annotations

from dataclasses import dataclass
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
