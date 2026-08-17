"""Analytic symmetric-slab modes and an independent 1D FEM check."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

import numpy as np
from scipy.optimize import brentq
from scipy.sparse.linalg import eigsh
from skfem import Basis, BilinearForm, ElementLineP1, MeshLine, asm
from skfem.helpers import dot, grad

from experiments.common.convergence import GateDecision, require_all_gates
from experiments.common.parameter_schema import quantity_value, validate_parameter_record


class RootRepresentationError(RuntimeError):
    """A continuous guided branch has no interior binary64 coordinate."""


@dataclass(frozen=True)
class SlabMode:
    polarization: str
    parity: str
    order: int
    u: float
    w: float
    beta_per_um: float
    n_eff: float
    cutoff_v: float
    requested_root_tolerance: float
    characteristic_residual: float
    machine_residual_floor: float
    effective_residual_tolerance: float


def _positive_finite(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and positive")
    return result


def _validated_physics(
    a_um: float,
    n_core: float,
    n_clad: float,
    wavelength_um: float,
) -> tuple[float, float, float, float]:
    a = _positive_finite(a_um, "a_um")
    core = _positive_finite(n_core, "n_core")
    clad = _positive_finite(n_clad, "n_clad")
    wavelength = _positive_finite(wavelength_um, "wavelength_um")
    if core <= clad:
        raise ValueError("n_core must exceed n_clad")
    return a, core, clad, wavelength


def normalized_frequency(
    a_um: float,
    n_core: float,
    n_clad: float,
    wavelength_um: float,
) -> float:
    """Return ``V = k0 a sqrt(n_core^2 - n_clad^2)``."""
    a, core, clad, wavelength = _validated_physics(
        a_um, n_core, n_clad, wavelength_um
    )
    return float(2.0 * math.pi / wavelength * a * math.sqrt(core**2 - clad**2))


def _characteristic_uw(
    u: float, w: float, *, parity: str, interface_factor: float
) -> float:
    if parity == "even":
        return u * math.tan(u) - interface_factor * w
    return -u / math.tan(u) - interface_factor * w


def _characteristic(
    u: float,
    *,
    v: float,
    parity: str,
    interface_factor: float,
) -> float:
    w = math.sqrt(max(0.0, (v - u) * (v + u)))
    return _characteristic_uw(
        u, w, parity=parity, interface_factor=interface_factor
    )


def _transverse_characteristic_derivative(u: float, parity: str) -> float:
    if parity == "even":
        tangent = math.tan(u)
        return tangent + u * (1.0 + tangent * tangent)
    cotangent = 1.0 / math.tan(u)
    return -cotangent + u * (1.0 + cotangent * cotangent)


def _validate_returned_root(
    *,
    u: float,
    w: float,
    parity: str,
    interface_factor: float,
    requested_root_tolerance: float,
    polarization: str,
    order: int,
) -> tuple[float, float, float]:
    """Validate a binary64 root using a conditioning/ULP residual floor.

    ``requested_root_tolerance`` controls the root solve.  The returned pair
    can have a larger equation residual when the mathematical distance from a
    cutoff is below one representable ``u`` step.  The separate machine floor
    accounts for one ULP in each returned coordinate and a conservative
    eight-operation floating evaluation bound.
    """
    residual = abs(
        _characteristic_uw(
            u,
            w,
            parity=parity,
            interface_factor=interface_factor,
        )
    )
    transverse = (
        u * math.tan(u) if parity == "even" else -u / math.tan(u)
    )
    derivative = _transverse_characteristic_derivative(u, parity)
    coordinate_floor = (
        abs(derivative) * math.ulp(u)
        + abs(interface_factor) * math.ulp(w)
    )
    epsilon = np.finfo(float).eps
    gamma_eight = 8.0 * epsilon / (1.0 - 8.0 * epsilon)
    evaluation_floor = gamma_eight * max(
        1.0,
        abs(u),
        abs(transverse),
        abs(interface_factor * w),
    )
    machine_floor = coordinate_floor + evaluation_floor
    effective_tolerance = max(requested_root_tolerance, machine_floor)
    if not all(
        math.isfinite(value)
        for value in (residual, machine_floor, effective_tolerance)
    ):
        raise RuntimeError(
            f"non-finite returned root diagnostic for {polarization} branch {order}"
        )
    if residual > effective_tolerance:
        raise RuntimeError(
            f"returned root residual for {polarization} branch {order} is "
            f"{residual:.17g}, exceeding effective tolerance "
            f"{effective_tolerance:.17g} (requested solve tolerance "
            f"{requested_root_tolerance:.17g}, machine floor "
            f"{machine_floor:.17g})"
        )
    return residual, machine_floor, effective_tolerance


def _best_representable_bracket_root(
    equation: Any,
    left: float,
    right: float,
    f_left: float,
    f_right: float,
    initial: float,
) -> float:
    """Polish a bracket to adjacent floats and return the lower residual."""
    low, high = left, right
    f_low, f_high = f_left, f_right
    f_initial = equation(initial)
    if f_initial == 0.0:
        return initial
    if f_low * f_initial < 0.0:
        high, f_high = initial, f_initial
    elif f_initial * f_high < 0.0:
        low, f_low = initial, f_initial
    else:
        raise RuntimeError("initial root did not retain the sign-changing bracket")
    while math.nextafter(low, math.inf) < high:
        midpoint = low + (high - low) / 2.0
        if not low < midpoint < high:
            break
        f_midpoint = equation(midpoint)
        if f_midpoint == 0.0:
            return midpoint
        if f_low * f_midpoint < 0.0:
            high, f_high = midpoint, f_midpoint
        else:
            low, f_low = midpoint, f_midpoint
    return low if abs(f_low) <= abs(f_high) else high


def enumerate_slab_modes(
    *,
    a_um: float,
    n_core: float,
    n_clad: float,
    wavelength_um: float,
    root_tolerance: float,
) -> Sequence[SlabMode]:
    """Enumerate every guided TE/TM parity branch in pole-free intervals."""
    a, core, clad, wavelength = _validated_physics(
        a_um, n_core, n_clad, wavelength_um
    )
    tolerance = _positive_finite(root_tolerance, "root_tolerance")
    v = normalized_frequency(a, core, clad, wavelength)
    k0 = 2.0 * math.pi / wavelength
    modes: list[SlabMode] = []
    branch_count = int(math.floor(2.0 * v / math.pi)) + 1
    for polarization, interface_factor in (
        ("TE", 1.0),
        ("TM", core**2 / clad**2),
    ):
        family: list[SlabMode] = []
        for order in range(branch_count):
            cutoff = order * math.pi / 2.0
            if not cutoff < v:
                continue
            parity = "even" if order % 2 == 0 else "odd"
            pole_right = cutoff + math.pi / 2.0
            interval_right = min(pole_right, v)
            left = math.nextafter(cutoff, math.inf)
            # u=V is a regular physical cutoff boundary whenever it lies
            # strictly before the next trigonometric pole.  Evaluating it
            # exactly retains roots that approach V just above branch cutoff.
            right = (
                math.nextafter(interval_right, -math.inf)
                if pole_right <= v
                else interval_right
            )
            if not left < right:
                raise RootRepresentationError(
                    "cannot represent guided root: "
                    f"polarization={polarization} parity={parity} order={order} "
                    f"cutoff={cutoff!r} V={v!r}; no binary64 interior u exists"
                )

            def equation(u: float) -> float:
                return _characteristic(
                    u,
                    v=v,
                    parity=parity,
                    interface_factor=interface_factor,
                )

            solver_xtol = max(np.finfo(float).tiny, tolerance * 0.01)
            solver_rtol = max(tolerance * 0.01, 4.0 * np.finfo(float).eps)
            physical_endpoint = pole_right > v
            if physical_endpoint:
                maximum_w = math.sqrt(max(0.0, (v - left) * (v + left)))

                def equation_w(w_value: float) -> float:
                    u_value = math.sqrt(max(0.0, (v - w_value) * (v + w_value)))
                    return _characteristic_uw(
                        u_value,
                        w_value,
                        parity=parity,
                        interface_factor=interface_factor,
                    )

                f_zero = equation_w(0.0)
                f_maximum = equation_w(maximum_w)
                if not (math.isfinite(f_zero) and math.isfinite(f_maximum)):
                    raise RuntimeError(
                        "non-finite characteristic value in pole-free interval"
                    )
                if f_zero * f_maximum >= 0.0:
                    raise RuntimeError(
                        f"failed to bracket {polarization} {parity} branch {order}"
                    )
                w = float(
                    brentq(
                        equation_w,
                        0.0,
                        maximum_w,
                        xtol=solver_xtol,
                        rtol=solver_rtol,
                    )
                )
                u = math.sqrt(max(0.0, (v - w) * (v + w)))
                if u >= v and w > 0.0:
                    u = math.nextafter(v, -math.inf)
                if not left < u <= right or w <= 0.0:
                    raise RuntimeError("root escaped its pole-free interval")
                beta = math.sqrt((clad * k0) ** 2 + (w / a) ** 2)
            else:
                f_left = equation(left)
                f_right = equation(right)
                if not (math.isfinite(f_left) and math.isfinite(f_right)):
                    raise RuntimeError(
                        "non-finite characteristic value in pole-free interval"
                    )
                if f_left * f_right >= 0.0:
                    raise RuntimeError(
                        f"failed to bracket {polarization} {parity} branch {order}"
                    )
                initial_u = float(
                    brentq(
                        equation,
                        left,
                        right,
                        xtol=solver_xtol,
                        rtol=solver_rtol,
                    )
                )
                u = _best_representable_bracket_root(
                    equation,
                    left,
                    right,
                    f_left,
                    f_right,
                    initial_u,
                )
                if not left < u < right:
                    raise RuntimeError("root escaped its pole-free interval")
                w = math.sqrt(max(0.0, (v - u) * (v + u)))
                beta = math.sqrt((core * k0) ** 2 - (u / a) ** 2)
            n_eff = beta / k0
            if physical_endpoint and n_eff <= clad:
                n_eff = math.nextafter(clad, core)
                beta = n_eff * k0
            if not clad < n_eff < core:
                raise RuntimeError("guided root violates propagation-constant bounds")
            (
                characteristic_residual,
                machine_residual_floor,
                effective_residual_tolerance,
            ) = _validate_returned_root(
                u=u,
                w=w,
                parity=parity,
                interface_factor=interface_factor,
                requested_root_tolerance=tolerance,
                polarization=polarization,
                order=order,
            )
            family.append(
                SlabMode(
                    polarization=polarization,
                    parity=parity,
                    order=order,
                    u=u,
                    w=w,
                    beta_per_um=beta,
                    n_eff=n_eff,
                    cutoff_v=cutoff,
                    requested_root_tolerance=tolerance,
                    characteristic_residual=characteristic_residual,
                    machine_residual_floor=machine_residual_floor,
                    effective_residual_tolerance=effective_residual_tolerance,
                )
            )
        roots = np.asarray([mode.u for mode in family])
        if len(roots) != len(np.unique(np.round(roots, decimals=13))):
            raise RuntimeError(f"duplicate {polarization} roots")
        modes.extend(family)
    return tuple(modes)


def normalized_profile(mode: SlabMode, x_um: np.ndarray, a_um: float) -> np.ndarray:
    """Evaluate a real signed scalar profile with exact infinite-line L2 norm."""
    if not isinstance(mode, SlabMode):
        raise TypeError("mode must be a SlabMode")
    a = _positive_finite(a_um, "a_um")
    x = np.asarray(x_um, dtype=float)
    if not np.all(np.isfinite(x)):
        raise ValueError("x_um must contain only finite values")
    if mode.parity not in {"even", "odd"} or mode.polarization not in {"TE", "TM"}:
        raise ValueError("mode has an invalid family label")
    if mode.u <= 0.0 or mode.w <= 0.0:
        raise ValueError("mode roots must be positive")

    coordinate = x / a
    core = np.abs(coordinate) <= 1.0
    profile = np.empty_like(coordinate, dtype=float)
    if mode.parity == "even":
        profile[core] = np.cos(mode.u * coordinate[core])
        profile[~core] = math.cos(mode.u) * np.exp(
            -mode.w * (np.abs(coordinate[~core]) - 1.0)
        )
        core_integral = a * (1.0 + math.sin(2.0 * mode.u) / (2.0 * mode.u))
        tail_integral = a * math.cos(mode.u) ** 2 / mode.w
    else:
        profile[core] = np.sin(mode.u * coordinate[core])
        profile[~core] = (
            np.sign(coordinate[~core])
            * math.sin(mode.u)
            * np.exp(-mode.w * (np.abs(coordinate[~core]) - 1.0))
        )
        core_integral = a * (1.0 - math.sin(2.0 * mode.u) / (2.0 * mode.u))
        tail_integral = a * math.sin(mode.u) ** 2 / mode.w
    return profile / math.sqrt(core_integral + tail_integral)


def _numerical_inputs(parameters: Mapping[str, Any]) -> tuple[float, ...]:
    validated = validate_parameter_record(parameters)
    return (
        float(quantity_value(validated, "geometry", "half_width")),
        float(quantity_value(validated, "materials", "core_index")),
        float(quantity_value(validated, "materials", "cladding_index")),
        float(quantity_value(validated, "wavelength", "vacuum_wavelength")),
        float(quantity_value(validated, "numerical", "domain_half_width")),
        float(quantity_value(validated, "numerical", "grid_spacing")),
    )


def numerical_slab_modes_1d(
    parameters: Mapping[str, Any],
) -> Sequence[dict[str, float]]:
    """Solve an independent scalar 1D scikit-fem generalized eigenproblem."""
    a, core, clad, wavelength, domain, spacing = _numerical_inputs(parameters)
    _validated_physics(a, core, clad, wavelength)
    domain = _positive_finite(domain, "domain_half_width")
    spacing = _positive_finite(spacing, "grid_spacing")
    if domain <= a:
        raise ValueError("domain_half_width must exceed a_um")
    element_count = int(round(2.0 * domain / spacing))
    if element_count < 16:
        raise ValueError("1D numerical grid requires at least 16 elements")
    nodes = np.linspace(-domain, domain, element_count + 1)
    actual_spacing = float(nodes[1] - nodes[0])
    mesh = MeshLine(nodes)
    basis = Basis(mesh, ElementLineP1())
    k0 = 2.0 * math.pi / wavelength

    @BilinearForm
    def propagation_form(u, v, w):
        index_squared = np.where(np.abs(w.x[0]) <= a, core**2, clad**2)
        return (k0**2 * index_squared) * u * v - dot(grad(u), grad(v))

    @BilinearForm
    def mass_form(u, v, _w):
        return u * v

    full_operator = asm(propagation_form, basis).tocsr()
    full_mass = asm(mass_form, basis).tocsr()
    interior = np.arange(1, basis.N - 1)
    operator = full_operator[interior][:, interior]
    mass = full_mass[interior][:, interior]
    candidate_count = min(10, operator.shape[0] - 1)
    deterministic_start = np.linspace(1.0, 2.0, operator.shape[0])
    eigenvalues, eigenvectors = eigsh(
        operator,
        k=candidate_count,
        M=mass,
        sigma=(core * k0) ** 2,
        which="LM",
        tol=1e-12,
        v0=deterministic_start,
    )
    order = np.argsort(eigenvalues)[::-1]
    numerical_modes: list[dict[str, float]] = []
    lower_bound = (clad * k0) ** 2
    upper_bound = (core * k0) ** 2
    for eigen_index in order:
        eigenvalue = float(eigenvalues[eigen_index])
        if not lower_bound < eigenvalue < upper_bound:
            continue
        vector = eigenvectors[:, eigen_index]
        residual_vector = operator @ vector - eigenvalue * (mass @ vector)
        denominator = np.linalg.norm(operator @ vector) + abs(eigenvalue) * np.linalg.norm(
            mass @ vector
        )
        residual = float(np.linalg.norm(residual_vector) / denominator)
        beta = math.sqrt(eigenvalue)
        numerical_modes.append(
            {
                "order": float(len(numerical_modes)),
                "beta_per_um": beta,
                "n_eff": beta / k0,
                "residual": residual,
                "domain_half_width_um": domain,
                "grid_spacing_um": actual_spacing,
            }
        )
    if not numerical_modes:
        raise RuntimeError("independent 1D solve found no bound slab mode")
    return tuple(numerical_modes)


def require_numerical_agreement(
    analytic_n_eff: float,
    numerical_modes: Sequence[Mapping[str, float]],
    *,
    tolerance: float,
) -> GateDecision:
    """Require the independent fundamental effective index to agree."""
    target = float(analytic_n_eff)
    threshold = _positive_finite(tolerance, "tolerance")
    if not math.isfinite(target) or not numerical_modes:
        raise ValueError("analytic target and numerical modes must be finite and nonempty")
    numerical_n_eff = max(float(mode["n_eff"]) for mode in numerical_modes)
    discrepancy = abs(numerical_n_eff - target)
    decision = GateDecision(
        "analytic_numeric_neff", discrepancy, "<", threshold, discrepancy < threshold
    )
    require_all_gates((decision,))
    return decision
