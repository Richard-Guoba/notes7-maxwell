"""Meep implementation of the normalized 2D circular-bend workflow."""

from __future__ import annotations

from importlib import metadata
import json
from pathlib import Path
import sys
import math
import time
from typing import Any

import numpy as np

from .case import DeviceCase
from .geometry import DeviceLayout, build_layout
from .metrics import evaluate_power_metrics
from .types import BendResult


def _environment_package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        records = sorted((Path(sys.prefix) / "conda-meta").glob(f"{name}-*.json"))
        if not records:
            return "unknown"
        return str(json.loads(records[-1].read_text(encoding="utf-8"))["version"])


def solver_versions() -> dict[str, str]:
    return {
        "python": metadata.version("python") if False else __import__("platform").python_version(),
        "meep": _environment_package_version("pymeep"),
        "numpy": metadata.version("numpy"),
        "mpich": _environment_package_version("mpich"),
    }


def _vector(mp: Any, point: tuple[float, float], z: float = 0.0) -> Any:
    return mp.Vector3(point[0], point[1], z)


def _source(mp: Any, case: DeviceCase, layout: DeviceLayout) -> Any:
    frequency = 1.0 / case.wavelength.center_um
    return mp.EigenModeSource(
        src=mp.GaussianSource(
            frequency=frequency,
            fwidth=case.wavelength.fractional_bandwidth * frequency,
        ),
        center=_vector(mp, layout.source_center),
        size=mp.Vector3(0, case.source.transverse_span_um, 0),
        direction=mp.X,
        eig_band=case.source.mode_band,
        eig_parity=mp.ODD_Z,
        eig_match_freq=True,
    )


def _straight_geometry(mp: Any, case: DeviceCase, layout: DeviceLayout) -> list[Any]:
    return [
        mp.Block(
            size=mp.Vector3(*layout.straight_block_size, mp.inf),
            center=_vector(mp, layout.straight_block_center),
            material=mp.Medium(epsilon=case.materials.core_epsilon),
        )
    ]


def _bend_geometry(mp: Any, case: DeviceCase, layout: DeviceLayout) -> list[Any]:
    core = mp.Medium(epsilon=case.materials.core_epsilon)
    vertices = [_vector(mp, point) for point in layout.arc_vertices]
    return [
        mp.Block(
            size=mp.Vector3(*layout.input_block_size, mp.inf),
            center=_vector(mp, layout.input_block_center),
            material=core,
        ),
        mp.Prism(vertices=vertices, height=mp.inf, material=core),
        mp.Block(
            size=mp.Vector3(*layout.output_block_size, mp.inf),
            center=_vector(mp, layout.output_block_center),
            material=core,
        ),
    ]


def _simulation(
    mp: Any,
    case: DeviceCase,
    layout: DeviceLayout,
    resolution: int,
    geometry: list[Any],
) -> Any:
    return mp.Simulation(
        cell_size=mp.Vector3(*layout.cell_size, 0),
        boundary_layers=[mp.PML(case.boundaries.pml_um)],
        geometry=geometry,
        sources=[_source(mp, case, layout)],
        default_material=mp.Medium(epsilon=case.materials.cladding_epsilon),
        resolution=resolution,
    )


def _run_until_decayed(mp: Any, sim: Any, case: DeviceCase, point: tuple[float, float]) -> None:
    sim.run(
        until_after_sources=mp.stop_when_fields_decayed(
            case.solver.decay_check_time,
            mp.Ez,
            _vector(mp, point),
            case.solver.decay_by,
        )
    )


def solve_circular_bend(case: DeviceCase, resolution: int) -> BendResult:
    import meep as mp

    if mp.count_processors() != 1:
        raise RuntimeError("qualification publication currently requires a serial Meep run")
    started = time.perf_counter()
    layout = build_layout(case)
    frequency = 1.0 / case.wavelength.center_um
    monitor_span = case.source.transverse_span_um

    straight = _simulation(
        mp, case, layout, resolution, _straight_geometry(mp, case, layout)
    )
    reflection = straight.add_flux(
        frequency,
        0,
        1,
        mp.FluxRegion(
            center=_vector(mp, layout.reflection_center),
            size=mp.Vector3(0, monitor_span, 0),
        ),
    )
    straight_transmission = straight.add_flux(
        frequency,
        0,
        1,
        mp.FluxRegion(
            center=_vector(mp, layout.straight_transmission_center),
            size=mp.Vector3(0, monitor_span, 0),
        ),
    )
    _run_until_decayed(mp, straight, case, layout.straight_transmission_center)
    incident_power = float(mp.get_fluxes(straight_transmission)[0])
    incident_reflection_data = straight.get_flux_data(reflection)
    if not math.isfinite(incident_power) or incident_power <= 0:
        raise RuntimeError(f"straight normalization power is invalid: {incident_power}")
    straight.reset_meep()

    bend = _simulation(mp, case, layout, resolution, _bend_geometry(mp, case, layout))
    reflected_monitor = bend.add_flux(
        frequency,
        0,
        1,
        mp.FluxRegion(
            center=_vector(mp, layout.reflection_center),
            size=mp.Vector3(0, monitor_span, 0),
        ),
    )
    transmitted_monitor = bend.add_flux(
        frequency,
        0,
        1,
        mp.FluxRegion(
            center=_vector(mp, layout.bend_transmission_center),
            size=mp.Vector3(monitor_span, 0, 0),
        ),
    )
    bend.load_minus_flux_data(reflected_monitor, incident_reflection_data)
    field_volume = mp.Volume(
        center=_vector(mp, layout.field_center),
        size=mp.Vector3(*layout.field_size, 0),
    )
    dft_fields = bend.add_dft_fields([mp.Ez], frequency, 0, 1, where=field_volume)
    _run_until_decayed(mp, bend, case, layout.bend_transmission_center)

    reflected_power = -float(mp.get_fluxes(reflected_monitor)[0])
    total_transmitted_power = float(mp.get_fluxes(transmitted_monitor)[0])
    coefficients = bend.get_eigenmode_coefficients(
        transmitted_monitor,
        [case.source.mode_band],
        eig_parity=mp.ODD_Z,
        direction=mp.Y,
    )
    desired_mode_power = float(abs(coefficients.alpha[0, 0, 0]) ** 2)
    report = evaluate_power_metrics(
        incident_power=incident_power,
        reflected_power=reflected_power,
        total_transmitted_power=total_transmitted_power,
        desired_mode_power=desired_mode_power,
        power_tolerance=case.acceptance.power_tolerance,
        minimum_mode_purity=case.acceptance.minimum_mode_purity,
    )
    epsilon = np.asarray(
        bend.get_array(
            center=_vector(mp, layout.field_center),
            size=mp.Vector3(*layout.field_size, 0),
            component=mp.Dielectric,
        )
    )
    ez = np.asarray(bend.get_dft_array(dft_fields, mp.Ez, 0))
    if epsilon.shape != ez.shape:
        raise RuntimeError(f"epsilon and Ez grid mismatch: {epsilon.shape} vs {ez.shape}")
    x = np.linspace(
        -0.5 * layout.field_size[0], 0.5 * layout.field_size[0], epsilon.shape[0]
    )
    y = np.linspace(
        -0.5 * layout.field_size[1], 0.5 * layout.field_size[1], epsilon.shape[1]
    )
    runtime = time.perf_counter() - started
    bend.reset_meep()
    return BendResult(
        resolution=resolution,
        incident_power=incident_power,
        reflected_power=reflected_power,
        total_transmitted_power=total_transmitted_power,
        desired_mode_power=desired_mode_power,
        metrics=report.to_record(),
        epsilon=epsilon,
        ez=ez,
        x=x,
        y=y,
        geometry=layout.to_record(),
        runtime_seconds=runtime,
    )
