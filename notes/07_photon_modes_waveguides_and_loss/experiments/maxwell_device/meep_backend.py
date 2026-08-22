"""Meep implementation of the normalized 2D circular-bend workflow."""

from __future__ import annotations

from importlib import metadata
import json
from pathlib import Path
import sys
import math
import time
from types import SimpleNamespace
from typing import Any

import numpy as np

from .case import DeviceCase
from .geometry import DeviceLayout, PathDeviceLayout, build_layout, build_path_layout
from .metrics import evaluate_power_metrics
from .meep_adapter import serialize_mode_records, serialize_multiport_metrics
from .modal_ledger import aggregate_modal_ledgers, evaluate_output_modal_ledger
from .multiport import Channel, ModeAmplitudeFlux, analyze_multiport
from .ports import Port, PortKind, TravelDirection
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


def monitor_port(port: Port, displacement_um: float) -> Port:
    """Move only a monitor plane along its unchanged uniform port lead.

    Positive displacement is toward the finite device for both input and
    output ports.  The physical port used by sources, geometry, and lead
    extensions remains unchanged.
    """
    displacement = float(displacement_um)
    if not math.isfinite(displacement):
        raise ValueError("monitor displacement must be finite")
    sign = 1.0 if port.kind is PortKind.INPUT else -1.0
    return Port(
        port.name,
        port.kind,
        (
            port.position[0] + sign * displacement * port.tangent[0],
            port.position[1] + sign * displacement * port.tangent[1],
        ),
        port.tangent,
        port.width,
        port.mode_band,
        port.direction,
    )


def path_geometry_objects(
    mp: Any,
    case: DeviceCase,
    layout: PathDeviceLayout,
) -> list[Any]:
    """Create one Meep prism per validated WP-01 polygon, preserving order."""
    core = mp.Medium(epsilon=case.materials.core_epsilon)
    return [
        mp.Prism(
            vertices=[_vector(mp, point) for point in polygon],
            height=mp.inf,
            material=core,
        )
        for polygon in layout.polygon_vertices
    ]


def path_port_lead_objects(
    mp: Any,
    case: DeviceCase,
    layout: PathDeviceLayout,
) -> list[Any]:
    """Extend every declared port core beyond the outer cell boundary."""
    core = mp.Medium(epsilon=case.materials.core_epsilon)
    return [mp.Block(size=mp.Vector3(*record["size"], mp.inf), center=_vector(mp, record["center"]), material=core)
            for record in path_port_lead_records(case, layout)]


def path_port_lead_records(case: DeviceCase, layout: PathDeviceLayout) -> list[dict[str, object]]:
    """Return auditable lead rectangles that cross the complete PML/cell.

    One micron of overhang matches the straight reference and avoids relying on
    rasterization exactly at the clipped cell boundary.
    """
    records: list[dict[str, object]] = []
    for port in layout.ports:
        x, y = port.outward_tangent
        if abs(abs(x) - 1.0) <= 1e-12 and abs(y) <= 1e-12:
            sign, axis = (1 if x > 0 else -1), "x"
            edge = sign * (0.5 * layout.cell_size[0] + 1.0)
            length = abs(edge - port.position[0])
            center, size = (0.5 * (edge + port.position[0]), port.position[1]), (length, port.width)
        elif abs(abs(y) - 1.0) <= 1e-12 and abs(x) <= 1e-12:
            sign, axis = (1 if y > 0 else -1), "y"
            edge = sign * (0.5 * layout.cell_size[1] + 1.0)
            length = abs(edge - port.position[1])
            center, size = (port.position[0], 0.5 * (edge + port.position[1])), (port.width, length)
        else:
            raise ValueError("Meep eigenmode monitors require an axis-aligned port normal")
        records.append({"port_name": port.name, "axis": axis, "outer_edge": edge, "center": center, "size": size})
    return records


def meep_monitor_mapping(mp: Any, normal: tuple[float, float], span: float) -> SimpleNamespace:
    """Map an axis-aligned device-relative normal to a Meep monitor orientation."""
    x, y = normal
    tolerance = 1e-12
    if abs(abs(x) - 1.0) <= tolerance and abs(y) <= tolerance:
        return SimpleNamespace(axis=mp.X, sign=1 if x > 0 else -1, size=mp.Vector3(0, span, 0))
    if abs(abs(y) - 1.0) <= tolerance and abs(x) <= tolerance:
        return SimpleNamespace(axis=mp.Y, sign=1 if y > 0 else -1, size=mp.Vector3(span, 0, 0))
    raise ValueError("Meep eigenmode monitors require an axis-aligned port normal")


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


def _field_decay_condition(
    *, component: Any, point: Any, check_time: float, decay_by: float
) -> tuple[Any, dict[str, float | None]]:
    """Mirror Meep's windowed field-decay condition while retaining its final ratio."""
    state: dict[str, float | None] = {
        "maximum": 0.0,
        "window_maximum": 0.0,
        "last_check_time": 0.0,
        "ratio": None,
    }

    def should_stop(sim: Any) -> bool:
        field_squared = float(abs(sim.get_field_point(component, point)) ** 2)
        state["window_maximum"] = max(float(state["window_maximum"]), field_squared)
        current_time = float(sim.round_time())
        if current_time <= check_time + float(state["last_check_time"]):
            return False
        previous_window_maximum = float(state["window_maximum"])
        state["window_maximum"] = 0.0
        state["last_check_time"] = current_time
        state["maximum"] = max(float(state["maximum"]), previous_window_maximum)
        maximum = float(state["maximum"])
        if maximum == 0.0:
            state["ratio"] = 0.0
            return True
        ratio = previous_window_maximum / maximum
        state["ratio"] = ratio
        return previous_window_maximum <= maximum * decay_by

    return should_stop, state


def _run_until_decayed(mp: Any, sim: Any, case: DeviceCase, point: tuple[float, float]) -> float:
    condition, state = _field_decay_condition(
        component=mp.Ez,
        point=_vector(mp, point),
        check_time=case.solver.decay_check_time,
        decay_by=case.solver.decay_by,
    )
    sim.run(until_after_sources=condition)
    ratio = state["ratio"]
    if ratio is None or not math.isfinite(ratio):
        raise RuntimeError("field-decay condition terminated without a finite ratio")
    return ratio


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
    field_decay_ratio = _run_until_decayed(mp, bend, case, layout.bend_transmission_center)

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
    result_metrics = report.to_record()
    result_metrics["field_decay_ratio"] = field_decay_ratio
    result_metrics["field_decay_accepted"] = field_decay_ratio <= case.solver.decay_by
    result_metrics["accepted"] = bool(result_metrics["accepted"] and result_metrics["field_decay_accepted"])
    return BendResult(
        resolution=resolution,
        incident_power=incident_power,
        reflected_power=reflected_power,
        total_transmitted_power=total_transmitted_power,
        desired_mode_power=desired_mode_power,
        metrics=result_metrics,
        epsilon=epsilon,
        ez=ez,
        x=x,
        y=y,
        geometry=layout.to_record(),
        runtime_seconds=runtime,
    )


def _path_source(mp: Any, case: DeviceCase, port: Any) -> Any:
    mapping = meep_monitor_mapping(
        mp,
        port.outward_tangent,
        case.source.transverse_span_um,
    )
    toward = (-port.outward_tangent[0], -port.outward_tangent[1])
    source_center = (
        port.position[0] - 0.5 * toward[0],
        port.position[1] - 0.5 * toward[1],
    )
    return mp.EigenModeSource(
        src=mp.GaussianSource(
            frequency=1.0 / case.wavelength.center_um,
            fwidth=case.wavelength.fractional_bandwidth / case.wavelength.center_um,
        ),
        center=_vector(mp, source_center),
        size=mapping.size,
        direction=mapping.axis,
        eig_band=case.source.mode_band,
        eig_parity=mp.ODD_Z,
        eig_kpoint=_vector(mp, toward),
        eig_match_freq=True,
    )


def _path_simulation(
    mp: Any,
    case: DeviceCase,
    layout: PathDeviceLayout,
    resolution: int,
    geometry: list[Any],
    default_material: Any | None = None,
) -> Any:
    input_port = next(port for port in layout.ports if port.kind is PortKind.INPUT)
    return mp.Simulation(
        cell_size=mp.Vector3(*layout.cell_size, 0),
        boundary_layers=[mp.PML(case.boundaries.pml_um)],
        geometry=geometry,
        sources=[_path_source(mp, case, input_port)],
        default_material=(
            default_material
            if default_material is not None
            else mp.Medium(epsilon=case.materials.cladding_epsilon)
        ),
        resolution=resolution,
    )


def _path_reference_ports(
    case: DeviceCase, layout: PathDeviceLayout
) -> tuple[Port, ...]:
    """Return only access guides explicitly present at the excited boundary."""
    by_name = {record.name: record for record in case.ports}
    input_port = next(port for port in layout.ports if port.kind is PortKind.INPUT)
    selected = [input_port]
    selected.extend(
        port
        for port in layout.ports
        if by_name[port.name].role == "unexcited_input_return"
    )
    normal = input_port.outward_tangent
    axis_is_x = abs(normal[0]) > abs(normal[1])
    return tuple(
        sorted(
            selected,
            key=lambda port: (
                port.position[1] if axis_is_x else port.position[0],
                port.name,
            ),
        )
    )


def _path_reference_geometry(
    mp: Any,
    case: DeviceCase,
    layout: PathDeviceLayout,
    ports: tuple[Port, ...],
) -> list[Any]:
    """Build one separated, full-cell straight core per access guide."""
    if not ports:
        raise ValueError("path reference requires at least one access guide")
    first_mapping = meep_monitor_mapping(
        mp, ports[0].outward_tangent, ports[0].width
    )
    axis_is_x = first_mapping.axis == mp.X
    transverse_records: list[tuple[float, float, Port]] = []
    for port in ports:
        mapping = meep_monitor_mapping(mp, port.outward_tangent, port.width)
        if (mapping.axis == mp.X) != axis_is_x:
            raise ValueError("path reference access guides must be parallel")
        transverse_coordinate = port.position[1] if axis_is_x else port.position[0]
        transverse_records.append((transverse_coordinate, port.width, port))
    transverse_records.sort(key=lambda record: (record[0], record[2].name))
    for left, right in zip(transverse_records, transverse_records[1:]):
        separation = right[0] - left[0]
        if separation < 0.5 * (left[1] + right[1]) - 1e-12:
            raise ValueError("path reference access guides overlap")

    core = mp.Medium(epsilon=case.materials.core_epsilon)
    blocks: list[Any] = []
    for transverse_coordinate, width, _port in transverse_records:
        if axis_is_x:
            size = mp.Vector3(layout.cell_size[0] + 2.0, width, mp.inf)
            center = mp.Vector3(0, transverse_coordinate, 0)
        else:
            size = mp.Vector3(width, layout.cell_size[1] + 2.0, mp.inf)
            center = mp.Vector3(transverse_coordinate, 0, 0)
        blocks.append(mp.Block(size=size, center=center, material=core))
    return blocks


def _straight_reference_geometry(
    mp: Any, case: DeviceCase, layout: PathDeviceLayout, port: Port
) -> list[Any]:
    """Compatibility wrapper for callers constructing one-guide references."""
    return _path_reference_geometry(mp, case, layout, (port,))


def _nondispersive_isotropic_epsilon(material: Any) -> float | None:
    """Return a scalar dielectric constant only for an auditable medium.

    FakeMeep stores the constructor's scalar on ``epsilon``.  Native Meep
    instead exposes ``epsilon`` as a frequency-taking method and keeps the
    nondispersive tensor in ``epsilon_diag`` and ``epsilon_offdiag``.
    """

    try:
        def scalar(value: object) -> float | None:
            if isinstance(value, bool):
                return None
            try:
                result = float(value)
            except (TypeError, ValueError, OverflowError):
                return None
            return result if math.isfinite(result) else None

        def vector_components(value: object) -> tuple[float, float, float] | None:
            raw_components = (value.x, value.y, value.z)  # type: ignore[union-attr]
            components = tuple(scalar(component) for component in raw_components)
            if any(component is None for component in components):
                return None
            return components  # type: ignore[return-value]

        epsilon = getattr(material, "epsilon", None)
        if not callable(epsilon):
            return scalar(epsilon)

        diagonal = vector_components(getattr(material, "epsilon_diag", None))
        offdiagonal = vector_components(getattr(material, "epsilon_offdiag", None))
        magnetic_diagonal = vector_components(getattr(material, "mu_diag", None))
        magnetic_offdiagonal = vector_components(getattr(material, "mu_offdiag", None))
        if (
            diagonal is None
            or offdiagonal is None
            or magnetic_diagonal != (1.0, 1.0, 1.0)
            or magnetic_offdiagonal is None
        ):
            return None
        if len(set(diagonal)) != 1 or any(component != 0.0 for component in offdiagonal):
            return None
        if any(component != 0.0 for component in magnetic_offdiagonal):
            return None

        for name in ("E_susceptibilities", "H_susceptibilities"):
            susceptibilities = getattr(material, name, None)
            if len(susceptibilities) != 0:  # type: ignore[arg-type]
                return None
        for name in (
            "D_conductivity_diag",
            "D_conductivity_offdiag",
            "B_conductivity_diag",
            "B_conductivity_offdiag",
            "E_chi2_diag",
            "E_chi3_diag",
            "H_chi2_diag",
            "H_chi3_diag",
        ):
            components = vector_components(getattr(material, name, None))
            if components is None or any(component != 0.0 for component in components):
                return None
        return diagonal[0]
    except Exception:
        return None


def _path_reference_structural_audit(
    case: DeviceCase,
    layout: PathDeviceLayout,
    reference_ports: tuple[Port, ...],
    measured_ports: dict[str, Port],
    reference_geometry: list[Any],
    device_access_geometry: list[Any],
    reference_default_material: Any,
    device_default_material: Any,
) -> dict[str, object]:
    """Compare the actual access blocks and simulation material contexts."""
    active = next(port for port in reference_ports if port.kind is PortKind.INPUT)
    axis_is_x = abs(active.outward_tangent[0]) > abs(active.outward_tangent[1])
    device_access_ports = tuple(
        port for port in layout.ports if port.name in {item.name for item in reference_ports}
    )

    def scalar(value: object) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError):
            return None
        return result if math.isfinite(result) else None

    def block_record(block: Any, port: Port) -> dict[str, object]:
        size = getattr(block, "size", None)
        center = getattr(block, "center", None)
        material = getattr(block, "material", None)
        return {
            "port_name": port.name,
            "core_epsilon": _nondispersive_isotropic_epsilon(material),
            "width_um": scalar(
                getattr(size, "y" if axis_is_x else "x", None)
            ),
            "transverse_center_um": scalar(
                getattr(center, "y" if axis_is_x else "x", None)
            ),
            "geometry_type": type(block).__name__,
        }

    reference_sections = [
        block_record(block, port)
        for block, port in zip(reference_geometry, reference_ports)
    ]
    device_sections = [
        block_record(block, port)
        for block, port in zip(device_access_geometry, device_access_ports)
    ]
    reference_by_name = {
        str(record["port_name"]): record for record in reference_sections
    }
    device_by_name = {
        str(record["port_name"]): record for record in device_sections
    }
    expected_names = {port.name for port in reference_ports}
    common_names = (
        set(reference_by_name) == expected_names
        and set(device_by_name) == expected_names
        and len(reference_sections) == len(reference_ports)
        and len(device_sections) == len(device_access_ports)
    )

    def geometry_complete(
        records: dict[str, dict[str, object]], ports: tuple[Port, ...]
    ) -> bool:
        return set(records) == {port.name for port in ports} and all(
            records[port.name]["core_epsilon"] == case.materials.core_epsilon
            and records[port.name]["width_um"] == port.width
            and records[port.name]["transverse_center_um"]
            == (port.position[1] if axis_is_x else port.position[0])
            for port in ports
        )

    actual_reference_geometry_complete = geometry_complete(
        reference_by_name, reference_ports
    )
    actual_device_access_geometry_complete = geometry_complete(
        device_by_name, device_access_ports
    )
    reference_core_values = {
        record["core_epsilon"] for record in reference_sections
    }
    device_core_values = {record["core_epsilon"] for record in device_sections}
    reference_material_context = {
        "core_epsilon": (
            next(iter(reference_core_values))
            if len(reference_core_values) == 1
            else None
        ),
        "cladding_epsilon": scalar(
            _nondispersive_isotropic_epsilon(reference_default_material)
        ),
    }
    device_material_context = {
        "core_epsilon": (
            next(iter(device_core_values))
            if len(device_core_values) == 1
            else None
        ),
        "cladding_epsilon": scalar(
            _nondispersive_isotropic_epsilon(device_default_material)
        ),
    }
    materials_equivalent = (
        actual_reference_geometry_complete
        and actual_device_access_geometry_complete
        and reference_material_context == device_material_context
        and reference_material_context
        == {
            "core_epsilon": case.materials.core_epsilon,
            "cladding_epsilon": case.materials.cladding_epsilon,
        }
    )
    widths_equivalent = common_names and all(
        reference_by_name[name]["width_um"] == device_by_name[name]["width_um"]
        for name in reference_by_name
    )
    centres_equivalent = common_names and all(
        reference_by_name[name]["transverse_center_um"]
        == device_by_name[name]["transverse_center_um"]
        for name in reference_by_name
    )
    materials_equivalent = materials_equivalent and common_names and all(
        reference_by_name[name]["core_epsilon"]
        == device_by_name[name]["core_epsilon"]
        for name in reference_by_name
    )
    toward = (-active.outward_tangent[0], -active.outward_tangent[1])
    reference_source_plane = [
        active.position[0] - 0.5 * toward[0],
        active.position[1] - 0.5 * toward[1],
    ]
    device_source_plane = list(reference_source_plane)
    reference_monitor_planes = {
        port.name: list(measured_ports[port.name].position)
        for port in reference_ports
    }
    device_monitor_planes = {
        port.name: list(measured_ports[port.name].position)
        for port in device_access_ports
    }
    reference_boundaries = {
        "pml_um": case.boundaries.pml_um,
        "padding_um": case.boundaries.padding_um,
    }
    device_boundaries = dict(reference_boundaries)
    reference_cell = list(layout.cell_size)
    device_cell = list(layout.cell_size)
    source_plane_equivalent = reference_source_plane == device_source_plane
    monitor_planes_equivalent = reference_monitor_planes == device_monitor_planes
    boundaries_equivalent = reference_boundaries == device_boundaries
    cell_equivalent = reference_cell == device_cell
    structural_equivalent = bool(
        actual_reference_geometry_complete
        and actual_device_access_geometry_complete
        and materials_equivalent
        and widths_equivalent
        and centres_equivalent
        and common_names
        and source_plane_equivalent
        and monitor_planes_equivalent
        and boundaries_equivalent
        and cell_equivalent
    )
    return {
        "reference_port_names": [port.name for port in reference_ports],
        "device_access_port_names": [port.name for port in device_access_ports],
        "reference_cross_sections": reference_sections,
        "device_input_cross_sections": device_sections,
        "actual_reference_geometry_complete": actual_reference_geometry_complete,
        "actual_device_access_geometry_complete": actual_device_access_geometry_complete,
        "reference_material_context": reference_material_context,
        "device_material_context": device_material_context,
        "materials_equivalent": materials_equivalent,
        "widths_equivalent": widths_equivalent,
        "centres_equivalent": centres_equivalent,
        "reference_source_plane_um": reference_source_plane,
        "device_source_plane_um": device_source_plane,
        "source_plane_equivalent": source_plane_equivalent,
        "reference_monitor_planes_um": reference_monitor_planes,
        "device_monitor_planes_um": device_monitor_planes,
        "monitor_planes_equivalent": monitor_planes_equivalent,
        "reference_boundaries": reference_boundaries,
        "device_boundaries": device_boundaries,
        "boundaries_equivalent": boundaries_equivalent,
        "reference_cell_size_um": reference_cell,
        "device_cell_size_um": device_cell,
        "cell_equivalent": cell_equivalent,
        "structural_equivalent": structural_equivalent,
    }


def path_reference_structural_audit(
    case: DeviceCase, *, meep_module: Any | None = None
) -> dict[str, object]:
    """Build and audit path-reference structure without constructing a simulation.

    Passive-guide excitation is a measured physical-solve property.  This helper
    deliberately records that check as deferred while making ``accepted`` mean
    only that the complete structural equivalence audit passed.
    """
    if meep_module is None:
        import meep as meep_module

    layout = build_path_layout(case)
    measured_ports = {
        port.name: monitor_port(
            port, case.solver.monitor_displacements_um.get(port.name, 0.0)
        )
        for port in layout.ports
    }
    reference_ports = _path_reference_ports(case, layout)
    reference_geometry = _path_reference_geometry(
        meep_module, case, layout, reference_ports
    )
    device_port_leads = path_port_lead_objects(meep_module, case, layout)
    reference_names = {port.name for port in reference_ports}
    device_access_geometry = [
        block
        for block, port in zip(device_port_leads, layout.ports, strict=True)
        if port.name in reference_names
    ]
    reference_default_material = meep_module.Medium(
        epsilon=case.materials.cladding_epsilon
    )
    device_default_material = meep_module.Medium(
        epsilon=case.materials.cladding_epsilon
    )
    audit = _path_reference_structural_audit(
        case,
        layout,
        reference_ports,
        measured_ports,
        reference_geometry,
        device_access_geometry,
        reference_default_material,
        device_default_material,
    )
    audit.update(
        {
            "passive_reference_excitation_status": "deferred_to_physical_solve",
            "passive_reference_fluxes": None,
            "passive_reference_excitation_ratios": None,
            "passive_reference_excitation_accepted": None,
            "accepted": bool(audit["structural_equivalent"]),
        }
    )
    return audit


def _mode_amplitude(coefficients: Any, band_offset: int, direction_index: int) -> complex:
    return complex(coefficients.alpha[band_offset, 0, direction_index])


def _complex_record(value: complex) -> dict[str, float]:
    return {"real": float(value.real), "imag": float(value.imag)}


def _vector3_record(value: object) -> list[float] | None:
    try:
        components = [float(value.x), float(value.y), float(value.z)]
    except (AttributeError, TypeError, ValueError):
        try:
            components = [float(component) for component in value]  # type: ignore[union-attr]
        except (TypeError, ValueError):
            return None
    if len(components) != 3 or not all(math.isfinite(component) for component in components):
        return None
    return components


def _output_mode_search_records(
    coefficients: Any,
    bands: tuple[int, ...],
    *,
    outgoing_index: int,
    incoming_index: int,
) -> tuple[dict[str, object], ...]:
    """Serialize every configured search result without hiding missing metadata."""
    alpha = np.asarray(getattr(coefficients, "alpha", np.empty((0, 0, 0))))
    velocities = np.asarray(getattr(coefficients, "vgrp", ())).reshape(-1)
    kpoints = list(getattr(coefficients, "kpoints", ()))
    dominant_kpoints = list(getattr(coefficients, "kdom", ()))
    records: list[dict[str, object]] = []
    for offset, band_index in enumerate(bands):
        has_alpha = (
            alpha.ndim == 3
            and offset < alpha.shape[0]
            and alpha.shape[1] >= 1
            and alpha.shape[2] >= 2
        )
        forward_amplitude = (
            complex(alpha[offset, 0, outgoing_index]) if has_alpha else None
        )
        backward_amplitude = (
            complex(alpha[offset, 0, incoming_index]) if has_alpha else None
        )
        velocity = float(velocities[offset]) if offset < len(velocities) else None
        kpoint = _vector3_record(kpoints[offset]) if offset < len(kpoints) else None
        dominant_kpoint = (
            _vector3_record(dominant_kpoints[offset])
            if offset < len(dominant_kpoints)
            else None
        )
        metadata_complete = (
            velocity is not None
            and math.isfinite(velocity)
            and kpoint is not None
            and dominant_kpoint is not None
        )
        if not has_alpha or not metadata_complete:
            classification = "unclassified"
        elif velocity == 0.0:
            classification = "evanescent"
        else:
            classification = "propagating"
        records.append(
            {
                "band_index": band_index,
                "classification": classification,
                "forward_amplitude": (
                    _complex_record(forward_amplitude)
                    if forward_amplitude is not None
                    else None
                ),
                "backward_amplitude": (
                    _complex_record(backward_amplitude)
                    if backward_amplitude is not None
                    else None
                ),
                "forward_power": (
                    float(abs(forward_amplitude) ** 2)
                    if forward_amplitude is not None
                    else None
                ),
                "backward_power": (
                    float(abs(backward_amplitude) ** 2)
                    if backward_amplitude is not None
                    else None
                ),
                "group_velocity": velocity,
                "kpoint": kpoint,
                "dominant_kpoint": dominant_kpoint,
                "outgoing_direction_index": outgoing_index,
                "incoming_direction_index": incoming_index,
            }
        )
    return tuple(records)


def evaluate_path_power_accounting(
    *,
    incident_power: float,
    reflected_power: float,
    output_fluxes: dict[str, float],
    desired_mode_power: float,
    power_tolerance: float,
    minimum_mode_purity: float = 0.0,
) -> dict[str, float | bool]:
    """Keep measured port flux separate from the selected-mode power."""
    incident = float(incident_power)
    reflected = float(reflected_power)
    desired = float(desired_mode_power)
    tolerance = float(power_tolerance)
    minimum_purity = float(minimum_mode_purity)
    outputs = {name: float(power) for name, power in output_fluxes.items()}
    values = (incident, reflected, tolerance, minimum_purity, *outputs.values())
    if not all(math.isfinite(value) for value in values):
        raise ValueError("path power-accounting values must be finite")
    if incident <= 0.0:
        raise ValueError("incident power must be positive")
    if tolerance < 0.0:
        raise ValueError("power tolerance must be non-negative")
    if not 0.0 <= minimum_purity <= 1.0:
        raise ValueError("minimum mode purity must be in [0, 1]")

    total_transmitted = sum(outputs.values())
    total_outgoing = reflected + total_transmitted
    total_transmission = total_transmitted / incident
    modal_transmission = desired / incident
    mode_purity = desired / total_transmitted if total_transmitted > 0.0 else 0.0
    relative_residual = (incident - reflected - total_transmitted) / incident
    mode_purity_usable = 0.0 <= mode_purity <= 1.0
    mode_purity_accepted = mode_purity_usable and mode_purity >= minimum_purity
    nonnegative_reflection_accepted = reflected >= -tolerance * incident
    nonnegative_output_fluxes_accepted = all(power >= -tolerance * incident for power in outputs.values())
    total_outgoing_overshoot_accepted = relative_residual >= 0.0
    return {
        "incident_power": incident,
        "reflected_power": reflected,
        "total_transmitted_power": total_transmitted,
        "total_outgoing_power": total_outgoing,
        "total_transmission": total_transmission,
        "modal_transmission": modal_transmission,
        "mode_purity": mode_purity,
        "minimum_mode_purity": minimum_purity,
        "mode_purity_usable": mode_purity_usable,
        "mode_purity_accepted": mode_purity_accepted,
        "unmonitored_power": max(0.0, relative_residual),
        "power_overshoot": max(0.0, -relative_residual),
        "power_balance_residual": relative_residual,
        "power_balance_accepted": abs(relative_residual) <= tolerance,
        "transmission_accepted": total_transmission <= 1.0,
        "total_outgoing_overshoot_accepted": total_outgoing_overshoot_accepted,
        "nonnegative_reflection_accepted": nonnegative_reflection_accepted,
        "nonnegative_output_fluxes_accepted": nonnegative_output_fluxes_accepted,
        "accepted": (
            abs(relative_residual) <= tolerance
            and total_transmission <= 1.0
            and total_outgoing_overshoot_accepted
            and mode_purity_accepted
            and nonnegative_reflection_accepted
            and nonnegative_output_fluxes_accepted
        ),
    }


def _classify_path_outputs(forward_direction: tuple[float, float], output_ports: tuple[Any, ...]) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    """Only a port exactly opposed to excitation is a return channel.

    A 90-degree bend is physical forward transmission even though its outward
    normal is orthogonal to the input direction.  The explicit passive-left
    coupler access is the sole return class when its normal opposes input.
    """
    returned = tuple(
        port for port in output_ports
        if sum(a * b for a, b in zip(port.outward_tangent, forward_direction)) < -1.0 + 1e-12
    )
    return tuple(port for port in output_ports if port not in returned), returned


def _resolve_path_outputs(case: DeviceCase, ports: tuple[Any, ...]) -> tuple[tuple[Any, ...], tuple[Any, ...], bool]:
    by_name = {record.name: record for record in case.ports}
    if all(by_name[port.name].role is not None for port in ports):
        forward = tuple(port for port in ports if by_name[port.name].role == "forward_output")
        returned = tuple(port for port in ports if by_name[port.name].role == "unexcited_input_return")
        return forward, returned, True
    input_port = next(port for port in ports if port.kind is PortKind.INPUT)
    outputs = tuple(port for port in ports if port.kind is PortKind.OUTPUT)
    direction = (-input_port.outward_tangent[0], -input_port.outward_tangent[1])
    forward, returned = _classify_path_outputs(direction, outputs)
    return forward, returned, False


def solve_path_device(case: DeviceCase, resolution: int) -> BendResult:
    """Run one axis-aligned single-input path-layout excitation in Meep."""
    import meep as mp

    if mp.count_processors() != 1:
        raise RuntimeError("qualification publication currently requires a serial Meep run")
    started = time.perf_counter()
    layout = build_path_layout(case)
    input_port = next(port for port in layout.ports if port.kind is PortKind.INPUT)
    output_ports = tuple(port for port in layout.ports if port.kind is PortKind.OUTPUT)
    measured_ports = {
        port.name: monitor_port(
            port, case.solver.monitor_displacements_um.get(port.name, 0.0)
        )
        for port in layout.ports
    }
    measured_input_port = measured_ports[input_port.name]
    reference_ports = _path_reference_ports(case, layout)
    passive_reference_ports = tuple(
        port for port in reference_ports if port.name != input_port.name
    )
    through_output_ports, left_output_ports, port_roles_verified = _resolve_path_outputs(case, layout.ports)
    if not through_output_ports:
        raise RuntimeError("path device requires at least one forward output port")
    frequency = 1.0 / case.wavelength.center_um
    input_mapping = meep_monitor_mapping(mp, measured_input_port.outward_tangent, case.source.transverse_span_um)

    reference_geometry = _path_reference_geometry(
        mp, case, layout, reference_ports
    )
    reference_default_material = mp.Medium(
        epsilon=case.materials.cladding_epsilon
    )
    reference = _path_simulation(
        mp,
        case,
        layout,
        resolution,
        reference_geometry,
        reference_default_material,
    )
    reference_monitor = reference.add_flux(
        frequency, 0, 1,
        mp.FluxRegion(center=_vector(mp, measured_input_port.position), size=input_mapping.size),
    )
    passive_reference_monitors: list[tuple[Port, Any, Any]] = []
    for port in passive_reference_ports:
        measured_port = measured_ports[port.name]
        mapping = meep_monitor_mapping(
            mp,
            measured_port.outward_tangent,
            max(case.source.transverse_span_um, measured_port.width),
        )
        monitor = reference.add_flux(
            frequency,
            0,
            1,
            mp.FluxRegion(
                center=_vector(mp, measured_port.position), size=mapping.size
            ),
        )
        passive_reference_monitors.append((port, mapping, monitor))
    decay_point = through_output_ports[0].position
    _run_until_decayed(mp, reference, case, decay_point)
    incident_flux_power = float(mp.get_fluxes(reference_monitor)[0])
    reference_flux = reference.get_flux_data(reference_monitor)
    reference_coefficients = reference.get_eigenmode_coefficients(
        reference_monitor,
        list(input_port.mode_band.indices),
        eig_parity=mp.ODD_Z,
        direction=input_mapping.axis,
    )
    incident_index = 0 if input_mapping.sign < 0 else 1
    # The incident wave travels opposite the outward normal.
    incident_amplitude = _mode_amplitude(reference_coefficients, case.source.mode_band - input_port.mode_band.first, incident_index)
    incident_power = abs(incident_amplitude) ** 2
    if not math.isfinite(incident_power) or incident_power <= 0:
        raise RuntimeError(f"straight normalization power is invalid: {incident_power}")
    passive_reference_fluxes = {
        port.name: mapping.sign * float(mp.get_fluxes(monitor)[0])
        for port, mapping, monitor in passive_reference_monitors
    }
    passive_reference_excitation_ratios = {
        name: abs(flux) / incident_flux_power
        for name, flux in passive_reference_fluxes.items()
    }
    passive_reference_excitation_accepted = all(
        math.isfinite(ratio)
        and ratio <= case.acceptance.power_tolerance
        for ratio in passive_reference_excitation_ratios.values()
    )
    reference.reset_meep()

    device_path_geometry = path_geometry_objects(mp, case, layout)
    device_port_lead_geometry = path_port_lead_objects(mp, case, layout)
    reference_names = {port.name for port in reference_ports}
    device_access_geometry = [
        block
        for block, port in zip(device_port_lead_geometry, layout.ports)
        if port.name in reference_names
    ]
    device_default_material = mp.Medium(epsilon=case.materials.cladding_epsilon)
    reference_equivalence_audit = _path_reference_structural_audit(
        case,
        layout,
        reference_ports,
        measured_ports,
        reference_geometry,
        device_access_geometry,
        reference_default_material,
        device_default_material,
    )
    reference_equivalence_audit.update(
        {
            "passive_reference_fluxes": passive_reference_fluxes,
            "passive_reference_excitation_ratios": passive_reference_excitation_ratios,
            "passive_reference_excitation_tolerance": case.acceptance.power_tolerance,
            "passive_reference_excitation_accepted": passive_reference_excitation_accepted,
            "accepted": bool(
                reference_equivalence_audit["structural_equivalent"]
                and passive_reference_excitation_accepted
            ),
        }
    )
    simulation = _path_simulation(
        mp,
        case,
        layout,
        resolution,
        [
            *device_path_geometry,
            *device_port_lead_geometry,
        ],
        device_default_material,
    )
    reflected_monitor = simulation.add_flux(
        frequency, 0, 1,
        mp.FluxRegion(center=_vector(mp, measured_input_port.position), size=input_mapping.size),
    )
    simulation.load_minus_flux_data(reflected_monitor, reference_flux)
    output_monitors: list[tuple[Any, Any, Any, Any]] = []
    for port in output_ports:
        measured_port = measured_ports[port.name]
        mapping = meep_monitor_mapping(mp, measured_port.outward_tangent, max(case.source.transverse_span_um, measured_port.width))
        monitor = simulation.add_flux(
            frequency, 0, 1,
            mp.FluxRegion(center=_vector(mp, measured_port.position), size=mapping.size),
        )
        output_monitors.append((port, measured_port, mapping, monitor))
    field_volume = mp.Volume(center=_vector(mp, layout.field_center), size=mp.Vector3(*layout.field_size, 0))
    dft_fields = simulation.add_dft_fields([mp.Ez], frequency, 0, 1, where=field_volume)
    field_decay_ratio = _run_until_decayed(mp, simulation, case, decay_point)
    reflected_flux_power = input_mapping.sign * float(mp.get_fluxes(reflected_monitor)[0])

    reflected_coefficients = simulation.get_eigenmode_coefficients(
        reflected_monitor,
        list(input_port.mode_band.indices),
        eig_parity=mp.ODD_Z,
        direction=input_mapping.axis,
    )
    reflected_index = 1 - incident_index
    port_mode_search_records: dict[
        str, tuple[dict[str, object], ...]
    ] = {
        input_port.name: _output_mode_search_records(
            reflected_coefficients,
            input_port.mode_band.indices,
            outgoing_index=reflected_index,
            incoming_index=incident_index,
        )
    }
    records = [
        ModeAmplitudeFlux(
            Channel(input_port.name, case.source.mode_band),
            frequency,
            TravelDirection.TOWARD_DEVICE,
            incident_amplitude,
            incident_power,
            -incident_power,
        )
    ]
    reflected_power = 0.0
    for offset, mode_index in enumerate(input_port.mode_band.indices):
        amplitude = _mode_amplitude(reflected_coefficients, offset, reflected_index)
        power = abs(amplitude) ** 2
        reflected_power += power
        records.append(ModeAmplitudeFlux(Channel(input_port.name, mode_index), frequency, TravelDirection.AWAY_FROM_DEVICE, amplitude, power, power))

    output_fluxes: dict[str, float] = {}
    outgoing_left_fluxes: dict[str, float] = {}
    incoming_output_mode_powers: dict[str, float] = {}
    selected_output_mode_powers: dict[str, float] = {}
    for port, measured_port, mapping, monitor in output_monitors:
        coefficients = simulation.get_eigenmode_coefficients(
            monitor,
            list(port.mode_band.indices),
            eig_parity=mp.ODD_Z,
            direction=mapping.axis,
        )
        outgoing_index = 0 if mapping.sign > 0 else 1
        incoming_index = 1 - outgoing_index
        outward_flux = mapping.sign * float(mp.get_fluxes(monitor)[0])
        if port in through_output_ports:
            output_fluxes[port.name] = outward_flux
        else:
            outgoing_left_fluxes[port.name] = outward_flux
        search_records = _output_mode_search_records(
            coefficients,
            port.mode_band.indices,
            outgoing_index=outgoing_index,
            incoming_index=incoming_index,
        )
        port_mode_search_records[port.name] = search_records
        for search_record in search_records:
            if search_record["classification"] != "propagating":
                continue
            mode_index = int(search_record["band_index"])
            forward_record = dict(search_record["forward_amplitude"])
            amplitude = complex(forward_record["real"], forward_record["imag"])
            power = float(search_record["forward_power"])
            backward_power = float(search_record["backward_power"])
            records.append(ModeAmplitudeFlux(Channel(port.name, mode_index), frequency, TravelDirection.AWAY_FROM_DEVICE, amplitude, power, power))
            if port in through_output_ports and mode_index == case.source.mode_band:
                selected_output_mode_powers[f"{port.name}:{mode_index}"] = power
            incoming_output_mode_powers[f"{port.name}:{mode_index}"] = backward_power

    # A splitter's desired-mode content is the selected mode over every
    # configured output port.  Taking the largest arm measures split fraction,
    # not purity, and rejects an otherwise pure balanced splitter.
    physical_port_fluxes = {
        input_port.name: reflected_flux_power,
        **outgoing_left_fluxes,
        **output_fluxes,
    }
    nonnegative_physical_port_fluxes_accepted = all(
        power >= -case.acceptance.power_tolerance * incident_flux_power
        for power in physical_port_fluxes.values()
    )
    port_modal_ledgers = {
        port.name: evaluate_output_modal_ledger(
            port_name=port.name,
            desired_band=case.source.mode_band,
            configured_bands=port.mode_band.indices,
            signed_monitor_flux=physical_port_fluxes[port.name],
            band_records=port_mode_search_records[port.name],
            minimum_purity=case.acceptance.minimum_mode_purity,
        )
        for port in layout.ports
    }
    output_modal_ledgers = {
        port.name: port_modal_ledgers[port.name]
        for port in through_output_ports
    }
    left_port_modal_diagnostics = {
        input_port.name: port_modal_ledgers[input_port.name],
        **{
            port.name: port_modal_ledgers[port.name]
            for port in left_output_ports
        },
    }
    aggregate_modal_ledger = aggregate_modal_ledgers(
        output_modal_ledgers,
        minimum_purity=case.acceptance.minimum_mode_purity,
    )
    desired_mode_power = float(aggregate_modal_ledger["desired_forward_modal_power"])
    selected_by_output = {
        name: ledger["desired_forward_modal_power"]
        for name, ledger in output_modal_ledgers.items()
    }
    output_mode_purities = {
        name: ledger["purity"] for name, ledger in output_modal_ledgers.items()
    }
    output_mode_purity_usable = {
        name: bool(ledger["purity_usable"])
        for name, ledger in output_modal_ledgers.items()
    }
    output_mode_purity_accepted = {
        name: bool(ledger["purity_accepted"])
        for name, ledger in output_modal_ledgers.items()
    }
    all_output_mode_purities_accepted = (
        bool(output_mode_purity_accepted)
        and all(output_mode_purity_accepted.values())
    )
    outgoing_left_power = sum(outgoing_left_fluxes.values())
    returned_power = reflected_flux_power + outgoing_left_power
    total_outgoing_power = sum(physical_port_fluxes.values())
    forward_output_imbalance = (
        abs(output_fluxes[through_output_ports[0].name] - output_fluxes[through_output_ports[1].name])
        / sum(output_fluxes.values())
        if len(through_output_ports) == 2 and sum(output_fluxes.values()) > 0.0
        else None
    )
    power_accounting = evaluate_path_power_accounting(
        incident_power=incident_flux_power,
        reflected_power=returned_power,
        output_fluxes=output_fluxes,
        desired_mode_power=desired_mode_power,
        power_tolerance=case.acceptance.power_tolerance,
        minimum_mode_purity=case.acceptance.minimum_mode_purity,
    )
    physical_power_accepted = bool(
        power_accounting["power_balance_accepted"]
        and power_accounting["transmission_accepted"]
        and power_accounting["total_outgoing_overshoot_accepted"]
        and power_accounting["nonnegative_reflection_accepted"]
        and power_accounting["nonnegative_output_fluxes_accepted"]
        and nonnegative_physical_port_fluxes_accepted
    )

    metrics = analyze_multiport(
        layout.ports,
        records,
        source=Channel(input_port.name, case.source.mode_band),
        power_tolerance=case.acceptance.power_tolerance,
    )
    multiport_record = serialize_multiport_metrics(metrics)
    multiport_record["mode_records"] = serialize_mode_records(records)
    multiport_record["incoming_output_mode_powers"] = incoming_output_mode_powers
    report = {
        "accepted": physical_power_accepted and bool(aggregate_modal_ledger["purity_accepted"]) and all_output_mode_purities_accepted and field_decay_ratio <= case.solver.decay_by and port_roles_verified and bool(reference_equivalence_audit["accepted"]),
        "qualified": False,
        "total_transmission": power_accounting["total_transmission"],
        "modal_transmission": power_accounting["modal_transmission"],
        "modal_total_transmission": metrics.total_transmission,
        "reflectance": returned_power / incident_flux_power,
        "mode_purity": aggregate_modal_ledger["purity"],
        "minimum_mode_purity": power_accounting["minimum_mode_purity"],
        "mode_purity_usable": aggregate_modal_ledger["purity_usable"],
        "mode_purity_accepted": aggregate_modal_ledger["purity_accepted"],
        "legacy_forward_mode_over_signed_flux_ratio": power_accounting["mode_purity"],
        "insertion_loss_db": metrics.excess_loss_db,
        "unmonitored_power": power_accounting["unmonitored_power"],
        "power_overshoot": power_accounting["power_overshoot"],
        "power_balance_residual": power_accounting["power_balance_residual"],
        "power_balance_accepted": power_accounting["power_balance_accepted"],
        "unmonitored_power_accepted": power_accounting["power_balance_accepted"],
        "transmission_accepted": power_accounting["transmission_accepted"],
        "total_outgoing_overshoot_accepted": power_accounting["total_outgoing_overshoot_accepted"],
        "nonnegative_reflection_accepted": power_accounting["nonnegative_reflection_accepted"],
        "nonnegative_output_fluxes_accepted": power_accounting["nonnegative_output_fluxes_accepted"],
        "nonnegative_physical_port_fluxes_accepted": nonnegative_physical_port_fluxes_accepted,
        "output_fluxes": output_fluxes,
        "physical_port_fluxes": physical_port_fluxes,
        "total_outgoing_power": total_outgoing_power,
        "forward_output_imbalance": forward_output_imbalance,
        "outgoing_left_fluxes": outgoing_left_fluxes,
        "active_input_reflected_flux_power": reflected_flux_power,
        "outgoing_left_power": outgoing_left_power,
        "returned_left_power": returned_power,
        "forward_output_port_names": [port.name for port in through_output_ports],
        "left_output_port_names": [port.name for port in left_output_ports],
        "port_roles_verified": port_roles_verified,
        "reference_geometry_equivalent": reference_equivalence_audit["accepted"],
        "reference_equivalence_audit": reference_equivalence_audit,
        "selected_output_mode_powers": selected_output_mode_powers,
        "selected_mode_powers_by_output": selected_by_output,
        "output_mode_purities": output_mode_purities,
        "output_mode_purity_usable": output_mode_purity_usable,
        "output_mode_purity_accepted": output_mode_purity_accepted,
        "all_output_mode_purities_accepted": all_output_mode_purities_accepted,
        "output_modal_ledgers": output_modal_ledgers,
        "port_modal_ledgers": port_modal_ledgers,
        "left_port_modal_diagnostics": left_port_modal_diagnostics,
        "aggregate_modal_ledger": aggregate_modal_ledger,
        "modal_search_complete": bool(aggregate_modal_ledger["search_complete"]),
        "modal_coverage_consistent": bool(aggregate_modal_ledger["coverage_consistent"]),
        "incoming_output_mode_powers": incoming_output_mode_powers,
        "incident_flux_power": incident_flux_power,
        "reflected_flux_power": reflected_flux_power,
        "incident_modal_power": incident_power,
        "reflected_modal_power": reflected_power,
        "desired_mode_power": desired_mode_power,
        "dimensional_model": case.dimensional_model,
        "field_decay_ratio": field_decay_ratio,
        "field_decay_accepted": field_decay_ratio <= case.solver.decay_by,
    }
    epsilon = np.asarray(simulation.get_array(center=_vector(mp, layout.field_center), size=mp.Vector3(*layout.field_size, 0), component=mp.Dielectric))
    ez = np.asarray(simulation.get_dft_array(dft_fields, mp.Ez, 0))
    if epsilon.shape != ez.shape:
        raise RuntimeError(f"epsilon and Ez grid mismatch: {epsilon.shape} vs {ez.shape}")
    x = np.linspace(-0.5 * layout.field_size[0], 0.5 * layout.field_size[0], epsilon.shape[0])
    y = np.linspace(-0.5 * layout.field_size[1], 0.5 * layout.field_size[1], epsilon.shape[1])
    runtime = time.perf_counter() - started
    simulation.reset_meep()
    source = Channel(input_port.name, case.source.mode_band)
    return BendResult(
        resolution=resolution,
        incident_power=incident_flux_power,
        reflected_power=returned_power,
        total_transmitted_power=float(power_accounting["total_transmitted_power"]),
        desired_mode_power=desired_mode_power,
        metrics=report,
        epsilon=epsilon,
        ez=ez,
        x=x,
        y=y,
        geometry=layout.to_record(),
        runtime_seconds=runtime,
        source_excitation={"port": input_port.name, "mode": case.source.mode_band, "amplitude": {"real": incident_amplitude.real, "imag": incident_amplitude.imag}},
        s_parameters={f"{channel},{source.port_name}:{source.mode_index}": value for channel, value in multiport_record["s_parameters"].items()},
        multiport_metrics=multiport_record,
        power_checks={
            "conservation": {
                "passed": power_accounting["power_balance_accepted"],
                "relative_residual": power_accounting["power_balance_residual"],
                "message": "monitor-flux power balance",
            },
            "modal_conservation": multiport_record["power_balance"],
            "mode_purity_usable": aggregate_modal_ledger["purity_usable"],
            "mode_purity_accepted": aggregate_modal_ledger["purity_accepted"],
            "modal_search_complete": aggregate_modal_ledger["search_complete"],
            "modal_coverage_consistent": aggregate_modal_ledger["coverage_consistent"],
            "output_mode_purity_accepted": output_mode_purity_accepted,
            "all_output_mode_purities_accepted": all_output_mode_purities_accepted,
            "nonnegative_reflection_accepted": power_accounting["nonnegative_reflection_accepted"],
            "nonnegative_output_fluxes_accepted": power_accounting["nonnegative_output_fluxes_accepted"],
            "unmonitored_power_within_tolerance": power_accounting["power_balance_accepted"],
            "field_decay": {
                "passed": field_decay_ratio <= case.solver.decay_by,
                "ratio": field_decay_ratio,
                "threshold": case.solver.decay_by,
                "message": "observed terminal windowed field-decay ratio",
            },
        },
    )


def solve_device(case: DeviceCase, resolution: int) -> BendResult:
    """Dispatch without altering the frozen circular-bend solver."""
    if case.geometry.kind == "circular_bend":
        return solve_circular_bend(case, resolution)
    return solve_path_device(case, resolution)
