from __future__ import annotations

import math
from types import SimpleNamespace
import sys

import numpy as np
import pytest

from experiments.maxwell_device import meep_backend
from experiments.maxwell_device.case import DeviceCase
from experiments.maxwell_device.geometry import build_path_layout
from experiments.maxwell_device.ports import ModeBand, Port, PortKind, TravelDirection
from scripts import run_wp08d_directional_coupler as campaign


class _Vector3:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = x
        self.y = y
        self.z = z

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def __eq__(self, other):
        return tuple(self) == tuple(other)


@pytest.fixture
def fake_mp():
    class FakeMeep:
        X = "X"
        Y = "Y"
        inf = float("inf")
        Vector3 = _Vector3

        @staticmethod
        def Medium(**kwargs):
            return SimpleNamespace(**kwargs)

        @staticmethod
        def Block(**kwargs):
            return SimpleNamespace(**kwargs)

    return FakeMeep


def test_wp08d_reference_contains_both_separated_access_guides(fake_mp) -> None:
    """Dropping the passive access guide makes WP-08D normalization inequivalent."""
    case = campaign.load_parent()
    layout = build_path_layout(case)

    ports = meep_backend._path_reference_ports(case, layout)
    blocks = meep_backend._path_reference_geometry(fake_mp, case, layout, ports)

    assert [port.name for port in ports] == ["active_left", "passive_left"]
    assert [block.center.y for block in blocks] == [-2.53, 2.53]
    assert [block.size.y for block in blocks] == [0.66, 0.66]
    assert [block.size.x for block in blocks] == [62.0, 62.0]
    assert [block.material.epsilon for block in blocks] == [4.0, 4.0]


def test_wp08d_fake_meep_preflight_reference_audit_is_complete_without_solving(
    fake_mp, monkeypatch
) -> None:
    """Preflight must audit constructed reference/device media without a simulation."""
    monkeypatch.setattr(
        meep_backend,
        "_path_simulation",
        lambda *_args, **_kwargs: pytest.fail("preflight must not construct a simulation"),
    )

    audit = meep_backend.path_reference_structural_audit(
        campaign.load_parent(), meep_module=fake_mp
    )

    assert audit["reference_port_names"] == ["active_left", "passive_left"]
    assert audit["actual_reference_geometry_complete"] is True
    assert audit["actual_device_access_geometry_complete"] is True
    assert audit["reference_material_context"] == {
        "core_epsilon": 4.0,
        "cladding_epsilon": 2.0736,
    }
    assert audit["device_material_context"] == audit["reference_material_context"]
    assert audit["source_plane_equivalent"] is True
    assert audit["monitor_planes_equivalent"] is True
    assert audit["boundaries_equivalent"] is True
    assert audit["cell_equivalent"] is True
    assert audit["structural_equivalent"] is True
    assert audit["passive_reference_excitation_status"] == "deferred_to_physical_solve"
    assert audit["passive_reference_fluxes"] is None
    assert audit["passive_reference_excitation_ratios"] is None
    assert audit["passive_reference_excitation_accepted"] is None
    assert audit["accepted"] is audit["structural_equivalent"]


def test_wp08d_native_meep_preflight_reference_audit_is_no_solve(
    monkeypatch,
) -> None:
    """The production preflight helper must work against native Meep constructors."""
    monkeypatch.setattr(
        meep_backend,
        "_path_simulation",
        lambda *_args, **_kwargs: pytest.fail("preflight must not construct a simulation"),
    )
    audit = meep_backend.path_reference_structural_audit(campaign.load_parent())

    assert audit["actual_reference_geometry_complete"] is True
    assert audit["actual_device_access_geometry_complete"] is True
    assert audit["materials_equivalent"] is True
    assert audit["structural_equivalent"] is True
    assert audit["accepted"] is True
    assert audit["passive_reference_excitation_status"] == "deferred_to_physical_solve"
    assert audit["passive_reference_fluxes"] is None
    assert audit["passive_reference_excitation_ratios"] is None
    assert audit["passive_reference_excitation_accepted"] is None


def test_wp08d_native_meep_material_audit_canonicalizes_isotropic_epsilon() -> None:
    """Native Meep exposes epsilon as a method, not the scalar FakeMeep stores."""
    import meep as native_mp

    case = campaign.load_parent()
    layout = build_path_layout(case)
    reference_ports = meep_backend._path_reference_ports(case, layout)
    reference_geometry = meep_backend._path_reference_geometry(
        native_mp, case, layout, reference_ports
    )
    device_access_geometry = [
        block
        for block, port in zip(
            meep_backend.path_port_lead_objects(native_mp, case, layout),
            layout.ports,
            strict=True,
        )
        if port.name in {reference_port.name for reference_port in reference_ports}
    ]

    audit = meep_backend._path_reference_structural_audit(
        case,
        layout,
        reference_ports,
        {port.name: port for port in layout.ports},
        reference_geometry,
        device_access_geometry,
        native_mp.Medium(epsilon=case.materials.cladding_epsilon),
        native_mp.Medium(epsilon=case.materials.cladding_epsilon),
    )

    expected_context = {
        "core_epsilon": 4.0,
        "cladding_epsilon": 2.0736,
    }
    assert audit["reference_material_context"] == expected_context
    assert audit["device_material_context"] == expected_context
    assert audit["materials_equivalent"] is True
    assert audit["structural_equivalent"] is True


@pytest.mark.parametrize(
    "material_kind", ["anisotropic", "offdiagonal", "nonfinite", "dispersive"]
)
def test_wp08d_native_meep_material_audit_rejects_noncanonical_epsilon(
    material_kind: str,
) -> None:
    """An audit must fail closed when native material tensors are not scalar dielectric."""
    import meep as native_mp

    case = campaign.load_parent()
    layout = build_path_layout(case)
    reference_ports = meep_backend._path_reference_ports(case, layout)
    reference_geometry = meep_backend._path_reference_geometry(
        native_mp, case, layout, reference_ports
    )
    if material_kind == "anisotropic":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, 4.1, 4.0)
        )
    elif material_kind == "offdiagonal":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, 4.0, 4.0),
            epsilon_offdiag=native_mp.Vector3(0.01, 0.0, 0.0),
        )
    elif material_kind == "nonfinite":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, float("nan"), 4.0)
        )
    elif material_kind == "dispersive":
        material = native_mp.Medium(
            epsilon=4.0,
            E_susceptibilities=[
                native_mp.LorentzianSusceptibility(
                    frequency=1.0, gamma=0.1, sigma=0.2
                )
            ],
        )
    else:
        raise AssertionError(f"unexpected material kind: {material_kind}")
    reference_geometry[0].material = material
    device_access_geometry = [
        block
        for block, port in zip(
            meep_backend.path_port_lead_objects(native_mp, case, layout),
            layout.ports,
            strict=True,
        )
        if port.name in {reference_port.name for reference_port in reference_ports}
    ]

    audit = meep_backend._path_reference_structural_audit(
        case,
        layout,
        reference_ports,
        {port.name: port for port in layout.ports},
        reference_geometry,
        device_access_geometry,
        native_mp.Medium(epsilon=case.materials.cladding_epsilon),
        native_mp.Medium(epsilon=case.materials.cladding_epsilon),
    )

    assert audit["reference_material_context"]["core_epsilon"] is None
    assert audit["actual_reference_geometry_complete"] is False
    assert audit["materials_equivalent"] is False
    assert audit["structural_equivalent"] is False


@pytest.mark.parametrize(
    "material_kind", ["anisotropic", "offdiagonal", "nonfinite", "dispersive"]
)
def test_wp08d_native_epsilon_canonicalizer_rejects_non_scalar_media(
    material_kind: str,
) -> None:
    """Accepting a native tensor or susceptibility as a scalar would mask a mismatch."""
    import meep as native_mp

    if material_kind == "anisotropic":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, 4.1, 4.0)
        )
    elif material_kind == "offdiagonal":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, 4.0, 4.0),
            epsilon_offdiag=native_mp.Vector3(0.01, 0.0, 0.0),
        )
    elif material_kind == "nonfinite":
        material = native_mp.Medium(
            epsilon_diag=native_mp.Vector3(4.0, float("nan"), 4.0)
        )
    elif material_kind == "dispersive":
        material = native_mp.Medium(
            epsilon=4.0,
            E_susceptibilities=[
                native_mp.LorentzianSusceptibility(
                    frequency=1.0, gamma=0.1, sigma=0.2
                )
            ],
        )
    else:
        raise AssertionError(f"unexpected material kind: {material_kind}")

    assert meep_backend._nondispersive_isotropic_epsilon(material) is None


@pytest.mark.parametrize(
    "material_kind", ["mu_scalar", "mu_offdiagonal", "conductivity", "nonlinear"]
)
def test_wp08d_native_epsilon_canonicalizer_rejects_nonunit_magnetic_or_lossy_media(
    material_kind: str,
) -> None:
    """A scalar dielectric audit cannot stand in for magnetic or lossy media."""
    import meep as native_mp

    if material_kind == "mu_scalar":
        material = native_mp.Medium(epsilon=4.0, mu=2.0)
    elif material_kind == "mu_offdiagonal":
        material = native_mp.Medium(
            epsilon=4.0,
            mu_offdiag=native_mp.Vector3(0.01, 0.0, 0.0),
        )
    elif material_kind == "conductivity":
        material = native_mp.Medium(epsilon=4.0, D_conductivity=0.1)
    elif material_kind == "nonlinear":
        material = native_mp.Medium(epsilon=4.0, E_chi2=0.1)
    else:
        raise AssertionError(f"unexpected material kind: {material_kind}")

    assert meep_backend._nondispersive_isotropic_epsilon(material) is None


def _native_shaped_material(**overrides):
    values = {
        "epsilon": lambda frequency: 4.0,
        "epsilon_diag": _Vector3(4.0, 4.0, 4.0),
        "epsilon_offdiag": _Vector3(0.0, 0.0, 0.0),
        "mu_diag": _Vector3(1.0, 1.0, 1.0),
        "mu_offdiag": _Vector3(0.0, 0.0, 0.0),
        "E_susceptibilities": [],
        "H_susceptibilities": [],
        "D_conductivity_diag": _Vector3(0.0, 0.0, 0.0),
        "D_conductivity_offdiag": _Vector3(0.0, 0.0, 0.0),
        "B_conductivity_diag": _Vector3(0.0, 0.0, 0.0),
        "B_conductivity_offdiag": _Vector3(0.0, 0.0, 0.0),
        "E_chi2_diag": _Vector3(0.0, 0.0, 0.0),
        "E_chi3_diag": _Vector3(0.0, 0.0, 0.0),
        "H_chi2_diag": _Vector3(0.0, 0.0, 0.0),
        "H_chi3_diag": _Vector3(0.0, 0.0, 0.0),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_wp08d_epsilon_canonicalizer_fails_closed_for_raising_attributes() -> None:
    """Hostile material attributes must not escape the equivalence audit."""

    class RaisingEpsilon:
        @property
        def epsilon(self):
            raise RuntimeError("unavailable")

    assert meep_backend._nondispersive_isotropic_epsilon(RaisingEpsilon()) is None


def test_wp08d_epsilon_canonicalizer_fails_closed_for_raising_len() -> None:
    """A malformed susceptibility collection must reject instead of raising."""

    class RaisingLength:
        def __len__(self):
            raise RuntimeError("unavailable")

    material = _native_shaped_material(E_susceptibilities=RaisingLength())

    assert meep_backend._nondispersive_isotropic_epsilon(material) is None


def test_wp08d_epsilon_canonicalizer_fails_closed_for_float_overflow() -> None:
    """An unrepresentable tensor component must reject instead of raising."""

    class OverflowingFloat:
        def __float__(self):
            raise OverflowError("unrepresentable")

    material = _native_shaped_material(
        epsilon_diag=_Vector3(OverflowingFloat(), 4.0, 4.0)
    )

    assert meep_backend._nondispersive_isotropic_epsilon(material) is None


def _fake_coefficients(power: float, direction_index: int, *, complete: bool):
    alpha = np.zeros((1, 1, 2), dtype=complex)
    alpha[0, 0, direction_index] = math.sqrt(power)
    return SimpleNamespace(
        alpha=alpha,
        vgrp=np.array([0.4]) if complete else np.array([]),
        kpoints=[(0.2, 0.0, 0.0)] if complete else [],
        kdom=[(0.2, 0.0, 0.0)] if complete else [],
        cscale=np.ones(1),
    )


class _FourPortMeep:
    X = "X"
    Y = "Y"
    ODD_Z = "ODD_Z"
    Ez = "Ez"
    Dielectric = "Dielectric"
    inf = float("inf")
    Vector3 = _Vector3

    class FluxRegion:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Volume:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    @staticmethod
    def Medium(**kwargs):
        return SimpleNamespace(**kwargs)

    @staticmethod
    def Block(**kwargs):
        return SimpleNamespace(**kwargs)

    @staticmethod
    def count_processors():
        return 1

    @staticmethod
    def get_fluxes(monitor):
        return [monitor.flux]


class _FourPortSimulation:
    def __init__(
        self,
        kind: str,
        *,
        passive_flux: float = 1.0,
        reference_passive_flux: float = 0.0,
        incomplete_right=False,
    ):
        self.kind = kind
        self.passive_flux = passive_flux
        self.reference_passive_flux = reference_passive_flux
        self.incomplete_right = incomplete_right
        self.monitor_count = 0

    def add_flux(self, *_args):
        self.monitor_count += 1
        if self.kind == "reference":
            name, flux = (
                ("reference", 100.0),
                ("passive_reference", self.reference_passive_flux),
            )[self.monitor_count - 1]
        else:
            name, flux = (
                ("active_left", -2.0),
                ("passive_left", -self.passive_flux),
                ("bar_right", 49.0),
                ("cross_right", 48.0),
            )[self.monitor_count - 1]
        return SimpleNamespace(name=name, flux=flux)

    def get_flux_data(self, monitor):
        return monitor.name

    def get_eigenmode_coefficients(self, monitor, *_args, **_kwargs):
        if monitor.name == "reference":
            return _fake_coefficients(100.0, 0, complete=True)
        if monitor.name == "active_left":
            return _fake_coefficients(2.0, 1, complete=False)
        if monitor.name == "passive_left":
            return _fake_coefficients(abs(self.passive_flux), 1, complete=False)
        if monitor.name == "bar_right":
            return _fake_coefficients(
                49.0, 0, complete=not self.incomplete_right
            )
        if monitor.name == "cross_right":
            return _fake_coefficients(48.0, 0, complete=True)
        raise AssertionError(f"unexpected monitor {monitor.name}")

    def load_minus_flux_data(self, *_args):
        return None

    def add_dft_fields(self, *_args, **_kwargs):
        return "dft"

    def get_array(self, **_kwargs):
        return np.ones((2, 2))

    def get_dft_array(self, *_args):
        return np.ones((2, 2), dtype=complex)

    def reset_meep(self):
        return None


def _solve_fake_four_port(
    monkeypatch,
    *,
    passive_flux: float = 1.0,
    reference_passive_flux: float = 0.0,
    incomplete_right: bool = False,
    device_access_geometry: str = "actual",
):
    simulations = iter(
        (
            _FourPortSimulation(
                "reference", reference_passive_flux=reference_passive_flux
            ),
            _FourPortSimulation(
                "device",
                passive_flux=passive_flux,
                incomplete_right=incomplete_right,
            ),
        )
    )
    monkeypatch.setitem(sys.modules, "meep", _FourPortMeep)
    monkeypatch.setattr(
        meep_backend, "_path_simulation", lambda *_args: next(simulations)
    )
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    if device_access_geometry == "missing":
        monkeypatch.setattr(
            meep_backend, "path_port_lead_objects", lambda *_args: []
        )
    elif device_access_geometry == "mismatched":
        lead_builder = meep_backend.path_port_lead_objects

        def mismatched_leads(*args):
            leads = lead_builder(*args)
            leads[0].size.y = 0.65
            return leads

        monkeypatch.setattr(
            meep_backend, "path_port_lead_objects", mismatched_leads
        )
    elif device_access_geometry != "actual":
        raise ValueError(f"unknown device access geometry: {device_access_geometry}")
    monkeypatch.setattr(
        meep_backend, "_run_until_decayed", lambda *_args: 0.0005
    )
    return meep_backend.solve_path_device(campaign.load_parent(), 10)


def test_wp08d_reference_audit_covers_structure_and_passive_excitation(
    monkeypatch,
) -> None:
    """Reference acceptance must prove structure and a dark passive guide."""
    audit = _solve_fake_four_port(monkeypatch).metrics[
        "reference_equivalence_audit"
    ]

    assert audit["reference_port_names"] == ["active_left", "passive_left"]
    assert audit["materials_equivalent"] is True
    assert audit["widths_equivalent"] is True
    assert audit["centres_equivalent"] is True
    assert audit["source_plane_equivalent"] is True
    assert audit["monitor_planes_equivalent"] is True
    assert audit["boundaries_equivalent"] is True
    assert audit["cell_equivalent"] is True
    assert audit["structural_equivalent"] is True
    assert audit["reference_material_context"] == {
        "core_epsilon": 4.0,
        "cladding_epsilon": 2.0736,
    }
    assert audit["device_material_context"] == audit[
        "reference_material_context"
    ]
    assert [record["width_um"] for record in audit["reference_cross_sections"]] == [
        0.66,
        0.66,
    ]
    assert [record["width_um"] for record in audit["device_input_cross_sections"]] == [
        0.66,
        0.66,
    ]
    assert audit["passive_reference_fluxes"] == {"passive_left": 0.0}
    assert audit["passive_reference_excitation_ratios"] == {"passive_left": 0.0}
    assert audit["passive_reference_excitation_accepted"] is True
    assert audit["accepted"] is True


@pytest.mark.parametrize("device_access_geometry", ["missing", "mismatched"])
def test_wp08d_reference_rejects_absent_or_mismatched_device_access_blocks(
    monkeypatch, device_access_geometry
) -> None:
    """Port metadata cannot certify geometry that was not passed to the device."""
    metrics = _solve_fake_four_port(
        monkeypatch, device_access_geometry=device_access_geometry
    ).metrics
    audit = metrics["reference_equivalence_audit"]

    assert audit["actual_device_access_geometry_complete"] is False
    assert audit["structural_equivalent"] is False
    assert audit["accepted"] is False
    assert metrics["accepted"] is False


@pytest.mark.parametrize("passive_flux", [2.1, float("nan")])
def test_wp08d_reference_rejects_excess_or_nonfinite_passive_excitation(
    monkeypatch, passive_flux
) -> None:
    """Reference equivalence fails closed above 0.02 or for non-finite flux."""
    metrics = _solve_fake_four_port(
        monkeypatch, reference_passive_flux=passive_flux
    ).metrics

    assert metrics["reference_equivalence_audit"][
        "passive_reference_excitation_accepted"
    ] is False
    assert metrics["reference_equivalence_audit"]["accepted"] is False
    assert metrics["accepted"] is False


def test_wp08d_serializes_four_signed_physical_port_fluxes(monkeypatch) -> None:
    """Every physical output contribution must remain individually auditable."""
    metrics = _solve_fake_four_port(monkeypatch).metrics

    assert metrics["physical_port_fluxes"] == {
        "active_left": 2.0,
        "passive_left": 1.0,
        "bar_right": 49.0,
        "cross_right": 48.0,
    }
    assert metrics["total_outgoing_power"] == 100.0
    assert metrics["power_balance_residual"] == 0.0
    assert metrics["total_transmission"] == 0.97
    assert metrics["forward_output_imbalance"] == pytest.approx(1.0 / 97.0)
    assert metrics["power_overshoot"] == 0.0
    assert metrics["accepted"] is True


def test_wp08d_preserves_raw_total_outgoing_overshoot_and_rejects(
    monkeypatch,
) -> None:
    """A small total-power overshoot is not clipped or hidden by tolerance."""
    metrics = _solve_fake_four_port(monkeypatch, passive_flux=1.1).metrics

    assert metrics["total_outgoing_power"] == pytest.approx(100.1)
    assert metrics["power_balance_residual"] == pytest.approx(-0.001)
    assert metrics["power_overshoot"] == pytest.approx(0.001)
    assert metrics["accepted"] is False


def test_wp08d_rejects_negative_individual_physical_port_flux(monkeypatch) -> None:
    """A combined return total must not hide a negative passive contribution."""
    metrics = _solve_fake_four_port(monkeypatch, passive_flux=-2.1).metrics

    assert metrics["physical_port_fluxes"]["passive_left"] == -2.1
    assert metrics["nonnegative_physical_port_fluxes_accepted"] is False
    assert metrics["accepted"] is False


def test_wp08d_left_modal_incompleteness_is_diagnostic_only(monkeypatch) -> None:
    """Left search defects stay visible without invalidating complete right purity."""
    metrics = _solve_fake_four_port(monkeypatch).metrics

    assert set(metrics["output_modal_ledgers"]) == {"bar_right", "cross_right"}
    assert set(metrics["port_modal_ledgers"]) == {
        "active_left",
        "passive_left",
        "bar_right",
        "cross_right",
    }
    assert metrics["left_port_modal_diagnostics"]["active_left"][
        "purity_usable"
    ] is False
    assert metrics["left_port_modal_diagnostics"]["passive_left"][
        "invalidity_reasons"
    ]
    assert metrics["mode_purity_usable"] is True
    assert metrics["accepted"] is True


def test_wp08d_incomplete_right_modal_coverage_rejects(monkeypatch) -> None:
    """The same incomplete search on a right output remains a hard gate."""
    metrics = _solve_fake_four_port(monkeypatch, incomplete_right=True).metrics

    assert metrics["port_modal_ledgers"]["bar_right"]["purity_usable"] is False
    assert metrics["output_modal_ledgers"]["bar_right"]["purity_usable"] is False
    assert metrics["accepted"] is False


def test_single_input_reference_does_not_infer_a_second_guide(
    fake_mp, path_case_record
) -> None:
    """Legacy one-guide layouts must remain one-guide references."""
    case = DeviceCase.model_validate(path_case_record)
    layout = build_path_layout(case)

    ports = meep_backend._path_reference_ports(case, layout)
    blocks = meep_backend._path_reference_geometry(fake_mp, case, layout, ports)

    assert [port.name for port in ports] == ["in"]
    assert len(blocks) == 1
    assert (blocks[0].center.x, blocks[0].center.y) == (0, 0.0)
    assert (blocks[0].size.x, blocks[0].size.y) == (
        layout.cell_size[0] + 2.0,
        1.0,
    )
    device_leads = meep_backend.path_port_lead_objects(fake_mp, case, layout)
    cladding = fake_mp.Medium(epsilon=case.materials.cladding_epsilon)
    audit = meep_backend._path_reference_structural_audit(
        case,
        layout,
        ports,
        {port.name: port for port in layout.ports},
        blocks,
        [device_leads[0]],
        cladding,
        cladding,
    )
    assert audit["actual_reference_geometry_complete"] is True
    assert audit["actual_device_access_geometry_complete"] is True
    assert audit["structural_equivalent"] is True


def test_reference_rejects_overlapping_access_cross_sections(fake_mp) -> None:
    """Two reference cores may not overlap or duplicate one another."""
    case = campaign.load_parent()
    layout = build_path_layout(case)
    active = layout.ports[0]
    overlapping = Port(
        "overlapping",
        PortKind.OUTPUT,
        (active.position[0], active.position[1] + 0.3),
        (-1.0, 0.0),
        active.width,
        ModeBand(active.mode_band.first, active.mode_band.last),
        TravelDirection.AWAY_FROM_DEVICE,
    )

    with pytest.raises(ValueError, match="overlap"):
        meep_backend._path_reference_geometry(
            fake_mp, case, layout, (active, overlapping)
        )
