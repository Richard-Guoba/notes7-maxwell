from __future__ import annotations

from types import SimpleNamespace
import sys

import numpy as np
import pytest

from experiments.maxwell_device import meep_backend
from experiments.maxwell_device.case import DeviceCase
from experiments.maxwell_device.geometry import build_path_layout
from experiments.maxwell_device.meep_backend import evaluate_path_power_accounting
from experiments.maxwell_device.modal_ledger import evaluate_output_modal_ledger


def test_output_port_classification_keeps_orthogonal_bend_forward_and_passive_left_return() -> None:
    ports = (
        SimpleNamespace(name="bend_out", outward_tangent=(0.0, 1.0)),
        SimpleNamespace(name="passive_left", outward_tangent=(-1.0, 0.0)),
    )

    forward, returned = meep_backend._classify_path_outputs((1.0, 0.0), ports)

    assert [port.name for port in forward] == ["bend_out"]
    assert [port.name for port in returned] == ["passive_left"]


def test_path_power_accounting_uses_monitor_flux_for_total_transmission() -> None:
    """Physical totals come from signed monitor flux, not selected modal power."""
    report = evaluate_path_power_accounting(
        incident_power=100.0,
        reflected_power=3.0,
        output_fluxes={"out": 95.0},
        desired_mode_power=97.0,
        power_tolerance=0.02,
    )

    assert report["total_transmitted_power"] == pytest.approx(95.0)
    assert report["total_transmission"] == pytest.approx(0.95)
    assert report["modal_transmission"] == pytest.approx(0.97)
    assert report["mode_purity"] == pytest.approx(97.0 / 95.0)
    assert report["mode_purity_usable"] is False
    assert report["power_balance_residual"] == pytest.approx(0.02)
    assert report["unmonitored_power"] == pytest.approx(0.02)
    assert report["accepted"] is False


def test_path_power_accounting_preserves_negative_balance_as_overshoot() -> None:
    report = evaluate_path_power_accounting(
        incident_power=100.0,
        reflected_power=3.0,
        output_fluxes={"out": 100.0},
        desired_mode_power=97.0,
        power_tolerance=0.02,
    )

    assert report["power_balance_residual"] == pytest.approx(-0.03)
    assert report["unmonitored_power"] == 0.0
    assert report["power_overshoot"] == pytest.approx(0.03)
    assert report["total_outgoing_power"] == pytest.approx(103.0)
    assert report["total_outgoing_overshoot_accepted"] is False
    assert report["accepted"] is False


@pytest.mark.parametrize(
    ("reflected", "outputs", "failure_key"),
    [(-0.021, {"out": 0.9}, "nonnegative_reflection_accepted"), (0.05, {"out": -0.021}, "nonnegative_output_fluxes_accepted")],
)
def test_path_power_accounting_rejects_materially_negative_outward_flux(reflected, outputs, failure_key) -> None:
    report = evaluate_path_power_accounting(
        incident_power=1.0, reflected_power=reflected, output_fluxes=outputs,
        desired_mode_power=0.0, power_tolerance=0.02,
    )
    assert report[failure_key] is False
    assert report["accepted"] is False


def test_explicit_forward_role_is_u_turn_safe(path_case_record) -> None:
    path_case_record["ports"][0]["role"] = "active_input"
    path_case_record["ports"][1]["role"] = "forward_output"
    case = DeviceCase.model_validate(path_case_record)
    layout = build_path_layout(case)
    ports = (layout.ports[0], SimpleNamespace(name="out", kind=layout.ports[1].kind, outward_tangent=(-1.0, 0.0)))
    forward, returned, verified = meep_backend._resolve_path_outputs(case, ports)
    assert [port.name for port in forward] == ["out"]
    assert returned == ()
    assert verified is True


def test_path_power_accounting_marks_superunit_mode_purity_unusable() -> None:
    report = evaluate_path_power_accounting(
        incident_power=100.0,
        reflected_power=0.0,
        output_fluxes={"out": 100.0},
        desired_mode_power=100.000001,
        power_tolerance=0.02,
    )

    assert report["mode_purity"] == pytest.approx(1.00000001)
    assert report["mode_purity_usable"] is False


def test_path_power_accounting_enforces_configured_mode_purity_floor() -> None:
    report = evaluate_path_power_accounting(
        incident_power=100.0,
        reflected_power=0.0,
        output_fluxes={"out": 100.0},
        desired_mode_power=90.0,
        power_tolerance=0.02,
        minimum_mode_purity=0.95,
    )

    assert report["mode_purity"] == pytest.approx(0.9)
    assert report["mode_purity_usable"] is True
    assert report["mode_purity_accepted"] is False
    assert report["accepted"] is False


def test_field_decay_condition_records_observed_windowed_ratio() -> None:
    """The solver must serialize the measured terminal decay, not just its threshold."""

    class DecaySimulation:
        def __init__(self) -> None:
            self.time = 0.0
            self.fields = SimpleNamespace(t=0)

        def round_time(self) -> float:
            return self.time

        def get_field_point(self, _component, _point) -> float:
            return 2.0 if self.time < 10.0 else np.sqrt(0.002)

    condition, state = meep_backend._field_decay_condition(
        component="Ez", point=(0.0, 0.0), check_time=4.0, decay_by=0.001
    )
    simulation = DecaySimulation()
    for time in (0.0, 5.0, 10.0):
        simulation.time = time
        simulation.fields.t += 1
        if condition(simulation):
            break
    else:
        raise AssertionError("decay condition did not stop")

    assert state["ratio"] == pytest.approx(0.0005)


def test_field_decay_condition_stops_zero_field_with_zero_ratio() -> None:
    """Meep treats a zero current window and zero history as decayed."""

    class ZeroFieldSimulation:
        fields = SimpleNamespace(t=0)

        def __init__(self, time: float) -> None:
            self.time = time

        def round_time(self) -> float:
            return self.time

        def get_field_point(self, _component, _point) -> float:
            return 0.0

    condition, state = meep_backend._field_decay_condition(
        component="Ez", point=(0.0, 0.0), check_time=4.0, decay_by=0.001
    )

    assert condition(ZeroFieldSimulation(0.0)) is False
    assert condition(ZeroFieldSimulation(5.0)) is True
    assert state["ratio"] == 0.0


class _FakeMeep:
    X = "X"
    Y = "Y"
    ODD_Z = "ODD_Z"
    Ez = "Ez"
    Dielectric = "Dielectric"
    inf = float("inf")

    class Vector3(tuple):
        def __new__(cls, x=0.0, y=0.0, z=0.0):
            return tuple.__new__(cls, (x, y, z))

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
    def count_processors():
        return 1

    @staticmethod
    def get_fluxes(monitor):
        return [monitor.flux]


def _fake_coefficients(alpha: np.ndarray):
    band_count = alpha.shape[0]
    return SimpleNamespace(
        alpha=alpha,
        vgrp=np.linspace(0.4, 0.3, band_count),
        kpoints=[(0.2 / (index + 1), 0.0, 0.0) for index in range(band_count)],
        kdom=[(0.2 / (index + 1), 0.0, 0.0) for index in range(band_count)],
        cscale=np.ones(band_count),
    )


def test_output_mode_search_maps_negative_axis_direction_indices() -> None:
    alpha = np.zeros((1, 1, 2), dtype=complex)
    alpha[0, 0, :] = (2.0, 3.0)

    records = meep_backend._output_mode_search_records(
        _fake_coefficients(alpha),
        (1,),
        outgoing_index=1,
        incoming_index=0,
    )

    assert records[0]["forward_power"] == pytest.approx(9.0)
    assert records[0]["backward_power"] == pytest.approx(4.0)
    assert records[0]["outgoing_direction_index"] == 1
    assert records[0]["incoming_direction_index"] == 0


def test_output_mode_search_preserves_incomplete_metadata_as_unclassified() -> None:
    alpha = np.zeros((1, 1, 2), dtype=complex)
    coefficients = _fake_coefficients(alpha)
    coefficients.vgrp = np.array([])

    records = meep_backend._output_mode_search_records(
        coefficients,
        (1,),
        outgoing_index=0,
        incoming_index=1,
    )

    assert records[0]["classification"] == "unclassified"
    assert records[0]["forward_amplitude"] == {"real": 0.0, "imag": 0.0}
    ledger = evaluate_output_modal_ledger(
        port_name="out",
        desired_band=1,
        configured_bands=(1,),
        signed_monitor_flux=1.0,
        band_records=records,
        minimum_purity=0.95,
    )
    assert ledger["search_complete"] is False
    assert ledger["purity_usable"] is False


class _FakeSimulation:
    def __init__(self, kind: str):
        self.kind = kind
        self.monitor_count = 0

    def add_flux(self, *_args):
        self.monitor_count += 1
        if self.kind == "reference":
            return SimpleNamespace(name="reference", flux=100.0)
        return SimpleNamespace(
            name=("reflected" if self.monitor_count == 1 else "output"),
            flux=(-3.0 if self.monitor_count == 1 else 95.0),
        )

    def get_flux_data(self, monitor):
        return monitor.name

    def get_eigenmode_coefficients(self, monitor, *_args, **_kwargs):
        alpha = np.zeros((1, 1, 2), dtype=complex)
        if monitor.name == "reference":
            alpha[0, 0, 0] = 10.0
        elif monitor.name == "reflected":
            alpha[0, 0, 1] = 1.0
        else:
            alpha[0, 0, 0] = np.sqrt(97.0)
        return _fake_coefficients(alpha)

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


def test_solve_path_device_serializes_monitor_flux_as_authoritative_power(
    path_case_record, monkeypatch
) -> None:
    """A modal-only implementation would report 0.97, 1.0, and 1.0 here."""
    simulations = iter((_FakeSimulation("reference"), _FakeSimulation("device")))
    monkeypatch.setitem(sys.modules, "meep", _FakeMeep)
    monkeypatch.setattr(meep_backend, "_path_simulation", lambda *_args: next(simulations))
    monkeypatch.setattr(meep_backend, "_path_reference_geometry", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_port_lead_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "_run_until_decayed", lambda *_args: 0.0005)

    result = meep_backend.solve_path_device(DeviceCase.model_validate(path_case_record), 8)

    assert result.incident_power == pytest.approx(100.0)
    assert result.reflected_power == pytest.approx(3.0)
    assert result.total_transmitted_power == pytest.approx(95.0)
    assert result.metrics["total_transmission"] == pytest.approx(0.95)
    assert result.metrics["modal_transmission"] == pytest.approx(0.97)
    assert result.metrics["incoming_output_mode_powers"] == {"out:1": 0.0}
    assert result.metrics["power_balance_residual"] == pytest.approx(0.02)
    assert result.metrics["field_decay_ratio"] == pytest.approx(0.0005)
    assert result.metrics["field_decay_accepted"] is False
    assert result.metrics["nonnegative_reflection_accepted"] is True
    assert result.metrics["nonnegative_output_fluxes_accepted"] is True
    assert result.power_checks["conservation"]["passed"] is True


def test_solve_path_device_gates_purity_separately_at_each_output(
    path_case_record, monkeypatch
) -> None:
    """Aggregate splitter purity must not hide one impure output arm."""

    class MultiOutputSimulation(_FakeSimulation):
        def add_flux(self, *_args):
            self.monitor_count += 1
            if self.kind == "reference":
                return SimpleNamespace(name="reference", flux=100.0)
            names = (("reflected", 0.0), ("upper", 51.0), ("lower", 51.0))
            name, flux = names[self.monitor_count - 1]
            return SimpleNamespace(name=name, flux=flux)

        def get_eigenmode_coefficients(self, monitor, bands, **_kwargs):
            alpha = np.zeros((len(bands), 1, 2), dtype=complex)
            if monitor.name == "reference":
                alpha[0, 0, 0] = 10.0
            elif monitor.name == "upper":
                alpha[0, 0, 0] = np.sqrt(49.0)
                alpha[1, 0, 0] = np.sqrt(1.0)
            elif monitor.name == "lower":
                alpha[0, 0, 0] = np.sqrt(40.0)
                alpha[1, 0, 0] = np.sqrt(10.0)
            return _fake_coefficients(alpha)

    path_case_record["ports"][0]["role"] = "active_input"
    path_case_record["ports"][1]["name"] = "upper"
    path_case_record["ports"][1]["role"] = "forward_output"
    path_case_record["ports"][1]["mode_band"] = {"first": 1, "last": 2}
    path_case_record["geometry"]["paths"].append({
        "kind": "straight", "name": "lower_core", "start": [-5.0, 1.2],
        "end": [5.0, 1.2], "width_um": 1.0, "samples": 9,
    })
    path_case_record["ports"].append({
        "name": "lower", "kind": "output", "position_um": [2.5, 1.2],
        "tangent": [1.0, 0.0], "width_um": 1.0,
        "direction": "away_from_device", "mode_band": {"first": 1, "last": 2},
        "role": "forward_output", "path_name": "lower_core", "sample_index": 6,
    })
    path_case_record["acceptance"]["minimum_mode_purity"] = 0.95
    simulations = iter((MultiOutputSimulation("reference"), MultiOutputSimulation("device")))
    monkeypatch.setitem(sys.modules, "meep", _FakeMeep)
    monkeypatch.setattr(meep_backend, "_path_simulation", lambda *_args: next(simulations))
    monkeypatch.setattr(meep_backend, "_path_reference_geometry", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_port_lead_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "_run_until_decayed", lambda *_args: 0.0005)

    result = meep_backend.solve_path_device(DeviceCase.model_validate(path_case_record), 8)

    assert result.desired_mode_power == pytest.approx(89.0)
    assert result.metrics["mode_purity"] == pytest.approx(0.89)
    assert result.metrics["output_mode_purities"] == {
        "upper": pytest.approx(0.98),
        "lower": pytest.approx(0.80),
    }
    assert result.metrics["output_mode_purity_usable"] == {
        "upper": True,
        "lower": True,
    }
    assert result.metrics["output_mode_purity_accepted"] == {
        "upper": True,
        "lower": False,
    }
    assert result.metrics["all_output_mode_purities_accepted"] is False
    assert result.metrics["accepted"] is False


def test_solve_path_device_excludes_passive_left_return_from_forward_transmission(
    path_case_record, monkeypatch
) -> None:
    """A passive left port returns power; it is not a forward splitter output."""

    class FourPortSimulation(_FakeSimulation):
        def add_flux(self, *_args):
            self.monitor_count += 1
            if self.kind == "reference":
                return SimpleNamespace(name="reference", flux=100.0)
            names = (("reflected", -3.0), ("through", 80.0), ("passive_left", -7.0))
            name, flux = names[self.monitor_count - 1]
            return SimpleNamespace(name=name, flux=flux)

        def get_eigenmode_coefficients(self, monitor, *_args, **_kwargs):
            alpha = np.zeros((1, 1, 2), dtype=complex)
            if monitor.name == "reference":
                alpha[0, 0, 0] = 10.0
            elif monitor.name == "through":
                alpha[0, 0, 0] = np.sqrt(75.0)
            elif monitor.name == "passive_left":
                alpha[0, 0, 1] = np.sqrt(7.0)
            return _fake_coefficients(alpha)

    path_case_record["geometry"]["paths"].append({
        "kind": "straight", "name": "passive_left", "start": [5.0, 1.2],
        "end": [-5.0, 1.2], "width_um": 1.0, "samples": 9,
    })
    path_case_record["ports"].append({
        "name": "passive_left", "kind": "output", "position_um": [-2.5, 1.2],
        "tangent": [-1.0, 0.0], "width_um": 1.0,
        "direction": "away_from_device", "mode_band": {"first": 1, "last": 1},
        "path_name": "passive_left", "sample_index": 6,
    })
    simulations = iter((FourPortSimulation("reference"), FourPortSimulation("device")))
    monkeypatch.setitem(sys.modules, "meep", _FakeMeep)
    monkeypatch.setattr(meep_backend, "_path_simulation", lambda *_args: next(simulations))
    monkeypatch.setattr(meep_backend, "_path_reference_geometry", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_port_lead_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "_run_until_decayed", lambda *_args: 0.0005)

    result = meep_backend.solve_path_device(DeviceCase.model_validate(path_case_record), 8)

    assert result.total_transmitted_power == pytest.approx(80.0)
    assert result.reflected_power == pytest.approx(10.0)
    assert result.metrics["active_input_reflected_flux_power"] == pytest.approx(3.0)
    assert result.metrics["outgoing_left_fluxes"] == {"passive_left": pytest.approx(7.0)}
    assert result.metrics["desired_mode_power"] == pytest.approx(75.0)


def test_solve_path_device_uses_all_forward_propagating_modes_for_purity(
    path_case_record, monkeypatch
) -> None:
    """Signed physical flux and backward modal power do not define purity."""

    class TwoModeSimulation(_FakeSimulation):
        def add_flux(self, *_args):
            self.monitor_count += 1
            if self.kind == "reference":
                return SimpleNamespace(name="reference", flux=100.0)
            name, flux = (("reflected", 0.0), ("output", 52.0))[self.monitor_count - 1]
            return SimpleNamespace(name=name, flux=flux)

        def get_eigenmode_coefficients(self, monitor, bands, **_kwargs):
            alpha = np.zeros((len(bands), 1, 2), dtype=complex)
            if monitor.name == "reference":
                alpha[0, 0, 0] = 10.0
            elif monitor.name == "output":
                alpha[0, 0, :] = (np.sqrt(45.0), 1.0)
                alpha[1, 0, :] = (np.sqrt(5.0), 0.0)
            return _fake_coefficients(alpha)

    path_case_record["ports"][0]["role"] = "active_input"
    path_case_record["ports"][1]["role"] = "forward_output"
    path_case_record["ports"][1]["mode_band"] = {"first": 1, "last": 2}
    path_case_record["acceptance"]["minimum_mode_purity"] = 0.95
    simulations = iter((TwoModeSimulation("reference"), TwoModeSimulation("device")))
    monkeypatch.setitem(sys.modules, "meep", _FakeMeep)
    monkeypatch.setattr(meep_backend, "_path_simulation", lambda *_args: next(simulations))
    monkeypatch.setattr(meep_backend, "_path_reference_geometry", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_port_lead_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "_run_until_decayed", lambda *_args: 0.0005)

    result = meep_backend.solve_path_device(DeviceCase.model_validate(path_case_record), 8)

    ledger = result.metrics["output_modal_ledgers"]["out"]
    assert ledger["desired_forward_modal_power"] == pytest.approx(45.0)
    assert ledger["forward_modal_total"] == pytest.approx(50.0)
    assert ledger["backward_modal_total"] == pytest.approx(1.0)
    assert ledger["modal_net_flux"] == pytest.approx(49.0)
    assert ledger["signed_monitor_flux"] == pytest.approx(52.0)
    assert ledger["modal_coverage_fraction"] == pytest.approx(49.0 / 52.0)
    assert ledger["purity"] == pytest.approx(0.9)
    assert ledger["legacy_forward_mode_over_signed_flux_ratio"] == pytest.approx(45.0 / 52.0)
    assert result.metrics["mode_purity"] == pytest.approx(0.9)
    assert result.metrics["total_transmission"] == pytest.approx(0.52)
    assert result.metrics["power_balance_residual"] == pytest.approx(0.48)


def test_solve_path_device_rejects_incomplete_output_mode_search(
    path_case_record, monkeypatch
) -> None:
    class IncompleteSearchSimulation(_FakeSimulation):
        def get_eigenmode_coefficients(self, monitor, *_args, **_kwargs):
            alpha = np.zeros((1, 1, 2), dtype=complex)
            if monitor.name == "reference":
                alpha[0, 0, 0] = 10.0
                return _fake_coefficients(alpha)
            coefficients = _fake_coefficients(alpha)
            if monitor.name == "output":
                coefficients.vgrp = np.array([])
            return coefficients

    path_case_record["ports"][0]["role"] = "active_input"
    path_case_record["ports"][1]["role"] = "forward_output"
    simulations = iter(
        (IncompleteSearchSimulation("reference"), IncompleteSearchSimulation("device"))
    )
    monkeypatch.setitem(sys.modules, "meep", _FakeMeep)
    monkeypatch.setattr(meep_backend, "_path_simulation", lambda *_args: next(simulations))
    monkeypatch.setattr(meep_backend, "_path_reference_geometry", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_geometry_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "path_port_lead_objects", lambda *_args: [])
    monkeypatch.setattr(meep_backend, "_run_until_decayed", lambda *_args: 0.0005)

    result = meep_backend.solve_path_device(DeviceCase.model_validate(path_case_record), 8)

    assert result.total_transmitted_power == pytest.approx(95.0)
    assert result.metrics["power_balance_residual"] == pytest.approx(0.02)
    assert result.metrics["modal_search_complete"] is False
    assert result.metrics["mode_purity_usable"] is False
    assert result.metrics["accepted"] is False
    assert result.metrics["output_modal_ledgers"]["out"]["band_records"][0][
        "classification"
    ] == "unclassified"
