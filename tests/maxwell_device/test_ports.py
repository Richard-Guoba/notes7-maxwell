from __future__ import annotations

import math

import pytest

from experiments.maxwell_device.ports import (
    EigenmodeMonitorRequest,
    ModeBand,
    Port,
    PortKind,
    TravelDirection,
)


def test_port_canonicalizes_tangent_and_builds_monitor_request() -> None:
    port = Port(
        name="out-a",
        kind=PortKind.OUTPUT,
        position=(4.0, -1.5),
        tangent=(3.0, 4.0),
        width=0.8,
        mode_band=ModeBand(1, 3),
        direction=TravelDirection.AWAY_FROM_DEVICE,
    )

    assert port.tangent == pytest.approx((0.6, 0.8))
    assert port.mode_band.indices == (1, 2, 3)
    assert port.outward_tangent == pytest.approx((0.6, 0.8))

    request = EigenmodeMonitorRequest.from_port(
        port,
        frequencies=(0.62, 0.64),
    )
    assert request.port_name == "out-a"
    assert request.center == (4.0, -1.5)
    assert request.normal == pytest.approx((0.6, 0.8))
    assert request.transverse_span == 0.8
    assert request.mode_indices == (1, 2, 3)
    assert request.frequencies == (0.62, 0.64)


def test_inward_tangent_is_converted_to_outward_monitor_normal() -> None:
    port = Port(
        name="input",
        kind=PortKind.INPUT,
        position=(0.0, 0.0),
        tangent=(1.0, 0.0),
        width=1.0,
        mode_band=ModeBand(1, 1),
        direction=TravelDirection.TOWARD_DEVICE,
    )

    assert port.outward_tangent == (-1.0, 0.0)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"name": "", "width": 1.0, "tangent": (1.0, 0.0)}, "name"),
        ({"name": "p", "width": 0.0, "tangent": (1.0, 0.0)}, "width"),
        ({"name": "p", "width": 1.0, "tangent": (0.0, 0.0)}, "tangent"),
        ({"name": "p", "width": math.inf, "tangent": (1.0, 0.0)}, "width"),
    ],
)
def test_port_rejects_invalid_geometry(kwargs: dict[str, object], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Port(
            kind=PortKind.INPUT,
            position=(0.0, 0.0),
            mode_band=ModeBand(1, 1),
            direction=TravelDirection.TOWARD_DEVICE,
            **kwargs,
        )


def test_mode_band_and_monitor_frequencies_must_be_physical() -> None:
    with pytest.raises(TypeError, match="integers"):
        ModeBand(1.5, 2)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="positive"):
        ModeBand(0, 1)
    with pytest.raises(ValueError, match="ordered"):
        ModeBand(3, 2)

    port = Port(
        name="p",
        kind=PortKind.OUTPUT,
        position=(0.0, 0.0),
        tangent=(1.0, 0.0),
        width=1.0,
        mode_band=ModeBand(1, 1),
        direction=TravelDirection.AWAY_FROM_DEVICE,
    )
    with pytest.raises(ValueError, match="frequency"):
        EigenmodeMonitorRequest.from_port(port, frequencies=(0.0,))
