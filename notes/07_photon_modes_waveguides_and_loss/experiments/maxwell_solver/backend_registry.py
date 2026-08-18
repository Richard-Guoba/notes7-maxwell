"""Deterministic capability registry for Maxwell solver backends."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .model import CaseValidationError, MaxwellCase


@dataclass(frozen=True)
class BackendSpec:
    """Static capabilities and environment ownership for one backend."""

    name: str
    analysis_types: tuple[str, ...]
    environment: str
    research_capable: bool
    module: str

    def as_record(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "analysis_types": list(self.analysis_types),
            "environment": self.environment,
            "research_capable": self.research_capable,
            "module": self.module,
        }


_BACKENDS = (
    BackendSpec(
        name="scipy-analytic",
        analysis_types=("analytic_mode",),
        environment="maxwell-2d",
        research_capable=True,
        module="experiments.maxwell_solver.backends.analytic",
    ),
    BackendSpec(
        name="femwell-2d",
        analysis_types=(
            "coupled_waveguide_mode_2d",
            "waveguide_mode_2d",
        ),
        environment="maxwell-2d",
        research_capable=True,
        module="experiments.maxwell_solver.backends.femwell_2d",
    ),
    BackendSpec(
        name="dolfinx-3d",
        analysis_types=("cavity_eigenmode_3d",),
        environment="maxwell-3d",
        research_capable=False,
        module="experiments.maxwell_solver.backends.dolfinx_3d",
    ),
)


def list_backends() -> tuple[BackendSpec, ...]:
    """Return backends in stable user-facing order."""
    return _BACKENDS


def backend_for(case: MaxwellCase) -> BackendSpec:
    """Select the sole capable backend and enforce any explicit request."""
    capable = next(
        (
            backend
            for backend in _BACKENDS
            if case.analysis_type in backend.analysis_types
        ),
        None,
    )
    if capable is None:
        raise ValueError(f"no backend supports {case.analysis_type}")

    requested = case.solver.get("backend", "auto")
    if requested == "auto" or requested == capable.name:
        return capable
    known = next((backend for backend in _BACKENDS if backend.name == requested), None)
    if known is None:
        raise ValueError(f"unknown backend: {requested}")
    raise ValueError(f"backend {requested} does not support {case.analysis_type}")


def validate_backend_case(
    case: MaxwellCase, *, project_root: Path | None = None
) -> BackendSpec:
    """Reject a schema-valid case the selected locked backend cannot execute."""
    backend = backend_for(case)
    if backend.name == "femwell-2d":
        from .backends.femwell_2d import materialize_parameters

        materialize_parameters(case)
    elif backend.name == "dolfinx-3d":
        from .schema import load_case

        root = (
            Path(project_root)
            if project_root is not None
            else Path(__file__).resolve().parents[4]
        )
        locked = load_case(root / "cases" / "3d_pec_cavity_te101.json")
        if case.materialized_record() != locked.materialized_record():
            raise CaseValidationError(
                "cavity backend requires the materialized locked case"
            )
    else:
        for name in ("root_tolerance", "domain_half_width", "grid_spacing"):
            declaration = case.solver.get(name)
            if declaration is None:
                continue
            value = float(declaration["value"])
            if value <= 0.0:
                raise CaseValidationError(f"solver.{name}.value must be positive")
    return backend
