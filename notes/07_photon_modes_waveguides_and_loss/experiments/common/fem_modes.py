"""Shared FEMWELL waveguide-mode solves and algebraic diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, replace
from importlib import metadata
from typing import Any, Sequence

import numpy as np
import skfem
from scipy.sparse.linalg import ArpackError
from skfem import (
    BilinearForm,
    ElementTriN1,
    ElementTriN2,
    ElementTriP1,
    ElementTriP2,
    Functional,
)
from skfem.helpers import curl, dot, grad, inner

from experiments.common.fem_geometry import MeshBuild


class ModeSolveError(RuntimeError):
    """Report an iterative eigensolver failure with solve context."""


@dataclass(frozen=True)
class OperatorAssembly:
    basis: skfem.Basis
    epsilon_basis: skfem.Basis
    A: Any
    B: Any
    k0_per_um: float


@dataclass
class SolvedMode:
    mode_index: int
    beta_per_um: complex
    n_eff: complex
    basis: skfem.Basis
    epsilon_basis: skfem.Basis
    epsilon_r: np.ndarray
    e: np.ndarray
    h: np.ndarray
    power_w: complex
    power_error: float
    algebraic_residual: float
    phase_rotation: complex


@dataclass(frozen=True)
class ModeSolve:
    modes: Sequence[SolvedMode]
    wavelength_um: float
    mesh_order: int
    solver_name: str
    solver_version: str


def assemble_mode_operators(
    epsilon_basis,
    epsilon_r,
    wavelength_um,
    *,
    order: int,
    mu_r: float = 1.0,
) -> OperatorAssembly:
    """Reassemble FEMWELL 0.1.12's default-radius waveguide eigenoperators."""
    if order == 1:
        element = ElementTriN1() * ElementTriP1()
    elif order == 2:
        element = ElementTriN2() * ElementTriP2()
    else:
        raise AssertionError("Only order 1 and 2 implemented by now.")

    epsilon_r = np.asarray(epsilon_r)
    k0 = 2 * np.pi / float(wavelength_um)
    radius = np.inf
    basis = epsilon_basis.with_element(element)
    adjusted_epsilon_basis = basis.with_element(epsilon_basis.elem)

    @BilinearForm(dtype=epsilon_r.dtype)
    def aform(e_t, e_z, v_t, v_z, w):
        epsilon = w.epsilon * (1 + w.x[0] / radius) ** 2

        return (
            1 / mu_r * curl(e_t) * curl(v_t) / k0**2
            - epsilon * dot(e_t, v_t)
            + 1 / mu_r * dot(grad(e_z), v_t)
            + epsilon * inner(e_t, grad(v_z))
            - epsilon * e_z * v_z * k0**2
        )

    @BilinearForm(dtype=epsilon_r.dtype)
    def bform(e_t, e_z, v_t, v_z, w):
        return -1 / mu_r * dot(e_t, v_t) / k0**2

    interpolated_epsilon = adjusted_epsilon_basis.interpolate(epsilon_r)
    return OperatorAssembly(
        basis=basis,
        epsilon_basis=adjusted_epsilon_basis,
        A=aform.assemble(basis, epsilon=interpolated_epsilon),
        B=bform.assemble(basis, epsilon=interpolated_epsilon),
        k0_per_um=k0,
    )


def generalized_eigenpair_residual(A, B, scaled_vector, eigenvalue) -> float:
    """Return the scale-independent residual for ``A x = eigenvalue B x``."""
    vector = np.asarray(scaled_vector)
    left = A @ vector
    right = eigenvalue * (B @ vector)
    denominator = np.linalg.norm(left) + np.linalg.norm(right)
    if denominator == 0:
        return float("inf")
    return float(np.linalg.norm(left - right) / denominator)


def _reference_core_integrals(mode: SolvedMode, reference_core: str) -> np.ndarray:
    try:
        elements = mode.basis.mesh.subdomains[reference_core]
    except KeyError as error:
        raise ValueError(f"Unknown reference core {reference_core!r}") from error
    core_basis = mode.basis.with_elements(elements)
    electric = core_basis.interpolate(mode.e)
    integrals = np.empty(2, dtype=complex)
    for component in range(2):

        @Functional(dtype=complex)
        def component_integral(w):
            return w["electric"][0][component]

        integrals[component] = component_integral.assemble(core_basis, electric=electric)
    return integrals


def phase_fix_mode(mode: SolvedMode, reference_core: str) -> SolvedMode:
    """Rotate E and H so the dominant reference-core transverse E integral is positive."""
    integrals = _reference_core_integrals(mode, reference_core)
    reference = integrals[int(np.argmax(np.abs(integrals)))]
    if abs(reference) == 0:
        raise ModeSolveError(
            f"Mode {mode.mode_index} has zero transverse electric integral in {reference_core!r}"
        )
    rotation = complex(np.exp(-1j * np.angle(reference)))
    return replace(
        mode,
        e=np.asarray(mode.e, dtype=complex) * rotation,
        h=np.asarray(mode.h, dtype=complex) * rotation,
        phase_rotation=mode.phase_rotation * rotation,
    )


def solve_modes(
    mesh_build: MeshBuild,
    *,
    wavelength_um: float,
    num_modes: int,
    n_guess: float,
    order: int,
    reference_core: str,
) -> ModeSolve:
    """Solve and phase-fix power-normalized FEMWELL modes on a named mesh."""
    from femwell.maxwell.waveguide import calculate_overlap, compute_modes

    try:
        femwell_modes = compute_modes(
            mesh_build.epsilon_basis,
            mesh_build.epsilon_r,
            wavelength_um,
            num_modes=num_modes,
            order=order,
            n_guess=n_guess,
            solver="scipy",
        )
    except ArpackError as error:
        raise ModeSolveError(
            "FEMWELL scipy eigensolver failed "
            f"at wavelength_um={wavelength_um}, num_modes={num_modes}, "
            f"n_guess={n_guess}, order={order}"
        ) from error

    assembly = assemble_mode_operators(
        mesh_build.epsilon_basis,
        mesh_build.epsilon_r,
        wavelength_um,
        order=order,
    )
    solved_modes = []
    for mode_index, femwell_mode in enumerate(femwell_modes.modes):
        beta = complex(femwell_mode.k)
        eigenvalue = beta**2
        electric = np.asarray(femwell_mode.E, dtype=complex).copy()
        magnetic = np.asarray(femwell_mode.H, dtype=complex).copy()
        power = complex(
            calculate_overlap(
                femwell_mode.basis,
                electric,
                magnetic,
                femwell_mode.basis,
                electric,
                magnetic,
            )
        )
        scaled_vector = electric.copy()
        longitudinal_indices = assembly.basis.split_indices()[1]
        scaled_vector[longitudinal_indices] *= 1j * np.sqrt(
            eigenvalue / assembly.k0_per_um**4
        )
        residual = generalized_eigenpair_residual(
            assembly.A,
            assembly.B,
            scaled_vector,
            eigenvalue,
        )
        solved = SolvedMode(
            mode_index=mode_index,
            beta_per_um=beta,
            n_eff=beta / assembly.k0_per_um,
            basis=femwell_mode.basis,
            epsilon_basis=femwell_mode.basis_epsilon_r,
            epsilon_r=np.asarray(femwell_mode.epsilon_r),
            e=electric,
            h=magnetic,
            power_w=power,
            power_error=float(abs(power - 1.0)),
            algebraic_residual=residual,
            phase_rotation=1.0 + 0.0j,
        )
        solved_modes.append(phase_fix_mode(solved, reference_core))

    return ModeSolve(
        modes=tuple(solved_modes),
        wavelength_um=float(wavelength_um),
        mesh_order=order,
        solver_name="femwell",
        solver_version=metadata.version("femwell"),
    )
