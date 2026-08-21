from __future__ import annotations

from dataclasses import FrozenInstanceError
import importlib
import math
import sys

import pytest


def _geometry_paths():
    try:
        return importlib.import_module("experiments.maxwell_device.geometry_paths")
    except ModuleNotFoundError:
        pytest.fail("experiments.maxwell_device.geometry_paths is not implemented")


def test_centerline_value_is_immutable_runtime_protocol_with_normalized_ports():
    geometry = _geometry_paths()
    centerline = geometry.Centerline(((0, 0), (3, 0), (3, 4)))

    assert isinstance(centerline, geometry.CenterlineProtocol)
    assert centerline.points == ((0.0, 0.0), (3.0, 0.0), (3.0, 4.0))
    assert centerline.start_point == (0.0, 0.0)
    assert centerline.end_point == (3.0, 4.0)
    assert centerline.start_tangent == (1.0, 0.0)
    assert centerline.end_tangent == (0.0, 1.0)
    with pytest.raises(FrozenInstanceError):
        centerline.points = ((0.0, 0.0), (1.0, 0.0))


def test_all_seven_factories_have_deterministic_endpoint_and_tangent_contracts():
    geometry = _geometry_paths()

    straight = geometry.straight_centerline((1, 2), (5, 2), samples=5)
    assert straight.points == (
        (1.0, 2.0),
        (2.0, 2.0),
        (3.0, 2.0),
        (4.0, 2.0),
        (5.0, 2.0),
    )
    assert straight.start_tangent == straight.end_tangent == (1.0, 0.0)

    circular = geometry.circular_centerline(
        (0, 0), 2, -0.5 * math.pi, 0.5 * math.pi, samples=3
    )
    assert circular.points[0] == pytest.approx((0.0, -2.0), abs=1e-12)
    assert circular.points[1] == pytest.approx((math.sqrt(2), -math.sqrt(2)))
    assert circular.points[2] == pytest.approx((2.0, 0.0), abs=1e-12)
    assert circular.start_tangent == pytest.approx((1.0, 0.0), abs=1e-12)
    assert circular.end_tangent == pytest.approx((0.0, 1.0), abs=1e-12)

    sine = geometry.sine_centerline(
        (0, 0), length=4, amplitude=1, cycles=1, samples=5
    )
    assert tuple(point[0] for point in sine.points) == (0.0, 1.0, 2.0, 3.0, 4.0)
    assert tuple(point[1] for point in sine.points) == pytest.approx(
        (0.0, 1.0, 0.0, -1.0, 0.0), abs=1e-12
    )
    sine_norm = math.sqrt(1.0 + (0.5 * math.pi) ** 2)
    assert sine.start_tangent == pytest.approx(
        (1.0 / sine_norm, 0.5 * math.pi / sine_norm)
    )
    assert sine.end_tangent == pytest.approx(sine.start_tangent)

    s_bend = geometry.s_bend_centerline(
        (1, 2), length=4, offset=2, samples=5
    )
    assert s_bend.start_point == (1.0, 2.0)
    assert s_bend.end_point == (5.0, 4.0)
    assert s_bend.start_tangent == s_bend.end_tangent == (1.0, 0.0)
    assert s_bend.points[2] == (3.0, 3.0)


def test_s_bend_is_curvature_continuous_with_straight_leads():
    geometry = _geometry_paths()
    centerline = geometry.s_bend_centerline(
        (0, 0), length=12, offset=2, samples=257, minimum_radius=12
    )

    # A smooth bend joined to a straight lead has zero endpoint curvature.
    # With this sampling, the first transverse increment is sub-micro-scale
    # for the C2 quintic profile; the former C1 cubic jumps to R=12 um and is
    # two orders of magnitude larger here.
    assert centerline.points[1][1] < 2e-6

    euler = geometry.euler_centerline(
        (1, -1),
        length=2,
        start_tangent=(1, 0),
        end_curvature=0.5 * math.pi,
        samples=3,
    )
    assert euler.start_point == (1.0, -1.0)
    assert euler.points[1] == pytest.approx(
        (1.995184726672197, -0.9019828596704393)
    )
    assert euler.end_point == pytest.approx(
        (2.6295780108358424, -0.12897240630770235)
    )
    assert euler.start_tangent == (1.0, 0.0)
    assert euler.end_tangent == pytest.approx((0.0, 1.0), abs=1e-12)

    polynomial = geometry.polynomial_centerline(
        (0, 2), (0, 0, 1), samples=3
    )
    assert polynomial.points == ((0.0, 0.0), (1.0, 0.25), (2.0, 1.0))
    assert polynomial.start_tangent == (1.0, 0.0)
    assert polynomial.end_tangent == pytest.approx(
        (math.sqrt(0.5), math.sqrt(0.5))
    )

    spline = geometry.cubic_spline_centerline(
        ((0, 0), (1, 1), (2, 0)), samples=5
    )
    assert spline.start_point == (0.0, 0.0)
    assert spline.end_point == (2.0, 0.0)
    assert spline.points[2] == (1.0, 1.0)
    assert spline.start_tangent == pytest.approx(
        (2.0 / math.sqrt(13), 3.0 / math.sqrt(13))
    )
    assert spline.end_tangent == pytest.approx(
        (2.0 / math.sqrt(13), -3.0 / math.sqrt(13))
    )


@pytest.mark.parametrize(
    "call",
    [
        lambda geometry: geometry.Centerline(((0, 0), (0, 0))),
        lambda geometry: geometry.Centerline(((0, 0), (math.inf, 1))),
        lambda geometry: geometry.straight_centerline((0, 0), (1, 0), samples=1),
        lambda geometry: geometry.straight_centerline(
            (0, 0), (1, 0), samples=math.inf
        ),
        lambda geometry: geometry.straight_centerline((0, 0), (0, 0)),
        lambda geometry: geometry.circular_centerline((0, 0), 0, 0, 1),
        lambda geometry: geometry.sine_centerline((0, 0), length=-1, amplitude=1),
        lambda geometry: geometry.s_bend_centerline((0, 0), length=0, offset=1),
        lambda geometry: geometry.euler_centerline(
            (0, 0), length=1, start_tangent=(0, 0), end_curvature=1
        ),
        lambda geometry: geometry.polynomial_centerline((1,), (2,)),
        lambda geometry: geometry.cubic_spline_centerline(((0, 0), (1, 1)), samples=4),
    ],
)
def test_centerline_factories_reject_invalid_parameters(call):
    with pytest.raises(ValueError):
        call(_geometry_paths())


def test_all_curve_factories_accept_optional_minimum_radius_validation():
    geometry = _geometry_paths()
    calls = (
        lambda: geometry.straight_centerline(
            (0, 0), (2, 0), samples=3, minimum_radius=0.1
        ),
        lambda: geometry.circular_centerline(
            (0, 0), 2, 0, 0.5, samples=5, minimum_radius=1.9
        ),
        lambda: geometry.sine_centerline(
            (0, 0), length=2, amplitude=0.1, samples=9, minimum_radius=0.1
        ),
        lambda: geometry.s_bend_centerline(
            (0, 0), length=2, offset=0.1, samples=9, minimum_radius=0.1
        ),
        lambda: geometry.euler_centerline(
            (0, 0),
            length=2,
            start_tangent=(1, 0),
            end_curvature=0.1,
            samples=9,
            minimum_radius=0.1,
        ),
        lambda: geometry.polynomial_centerline(
            (0, 2), (0, 0.1), samples=5, minimum_radius=0.1
        ),
        lambda: geometry.cubic_spline_centerline(
            ((0, 0), (1, 0.1), (2, 0)), samples=9, minimum_radius=0.1
        ),
    )

    assert all(len(call().points) >= 3 for call in calls)
    with pytest.raises(ValueError, match="minimum bend radius"):
        geometry.circular_centerline(
            (0, 0), 2, 0, 0.5, samples=5, minimum_radius=2.1
        )


def test_two_sample_circle_validates_its_analytic_minimum_radius():
    geometry = _geometry_paths()

    accepted = geometry.circular_centerline(
        (0, 0), 2, 0, 0.5 * math.pi, samples=2, minimum_radius=1.9
    )
    assert accepted.start_point == (2.0, 0.0)
    assert accepted.end_point == pytest.approx((0.0, 2.0), abs=1e-12)
    with pytest.raises(ValueError, match="minimum bend radius"):
        geometry.circular_centerline(
            (0, 0), 2, 0, 0.5 * math.pi, samples=2, minimum_radius=2.1
        )


def test_minimum_radius_requires_evidence_for_curves_but_allows_infinite_radius():
    geometry = _geometry_paths()

    assert geometry.straight_centerline(
        (0, 0), (1, 0), samples=2, minimum_radius=1e6
    ).end_point == (1.0, 0.0)
    assert geometry.sine_centerline(
        (0, 0),
        length=1,
        amplitude=0,
        samples=2,
        minimum_radius=1e6,
    ).end_point == (1.0, 0.0)
    assert geometry.s_bend_centerline(
        (0, 0), length=1, offset=0, samples=2, minimum_radius=1e6
    ).end_point == (1.0, 0.0)
    assert geometry.polynomial_centerline(
        (0, 1, 1),
        (0, 2, 2),
        samples=2,
        minimum_radius=1e6,
    ).end_point == (2.0, 4.0)

    under_sampled_curves = (
        lambda: geometry.sine_centerline(
            (0, 0), length=1, amplitude=1, samples=2, minimum_radius=0.1
        ),
        lambda: geometry.s_bend_centerline(
            (0, 0), length=1, offset=1, samples=3, minimum_radius=0.1
        ),
        lambda: geometry.polynomial_centerline(
            (0, 1), (0, 0, 1), samples=2, minimum_radius=0.1
        ),
    )
    for call in under_sampled_curves:
        with pytest.raises(ValueError, match="curvature estimate"):
            call()

    assert len(
        geometry.euler_centerline(
            (0, 0),
            length=1,
            start_tangent=(1, 0),
            end_curvature=1,
            samples=2,
            minimum_radius=0.9,
        ).points
    ) == 2
    with pytest.raises(ValueError, match="minimum bend radius"):
        geometry.euler_centerline(
            (0, 0),
            length=1,
            start_tangent=(1, 0),
            end_curvature=1,
            samples=2,
            minimum_radius=1.1,
        )

    assert geometry.cubic_spline_centerline(
        ((0, 0), (1, 1), (2, 0)), samples=3, minimum_radius=0.9
    ).end_point == (2.0, 0.0)
    with pytest.raises(ValueError, match="minimum bend radius"):
        geometry.cubic_spline_centerline(
            ((0, 0), (1, 1), (2, 0)), samples=3, minimum_radius=1.1
        )


def test_explicit_maximum_step_rejects_discontinuous_sampling():
    geometry = _geometry_paths()

    with pytest.raises(ValueError, match="maximum step"):
        geometry.Centerline(((0, 0), (1, 0), (10, 0)), maximum_step=2)


def test_straight_constant_and_variable_width_polygons_have_literal_bounds():
    geometry = _geometry_paths()
    centerline = geometry.straight_centerline((0, 0), (4, 0), samples=3)

    constant = geometry.centerline_to_polygon(centerline, 2)
    variable = geometry.centerline_to_polygon(centerline, (2, 4, 2))

    assert constant.vertices == (
        (0.0, -1.0),
        (2.0, -1.0),
        (4.0, -1.0),
        (4.0, 1.0),
        (2.0, 1.0),
        (0.0, 1.0),
    )
    assert constant.bounds == (0.0, -1.0, 4.0, 1.0)
    assert variable.vertices == (
        (0.0, -1.0),
        (2.0, -2.0),
        (4.0, -1.0),
        (4.0, 1.0),
        (2.0, 2.0),
        (0.0, 1.0),
    )
    assert variable.bounds == (0.0, -2.0, 4.0, 2.0)


@pytest.mark.parametrize(
    "width",
    [0, -1, math.nan, math.inf, (1, 2), (1, 0, 1)],
)
def test_waveguide_polygon_rejects_invalid_width(width):
    geometry = _geometry_paths()
    centerline = geometry.straight_centerline((0, 0), (2, 0), samples=3)

    with pytest.raises(ValueError):
        geometry.centerline_to_polygon(centerline, width)


def test_waveguide_polygon_rejects_radius_violation_collapse_and_crossing():
    geometry = _geometry_paths()
    arc = geometry.circular_centerline((0, 0), 2, 0, 0.5 * math.pi, samples=17)

    assert geometry.centerline_to_polygon(
        arc, 1, minimum_radius=1.9
    ).bounds == pytest.approx((0.0, 0.0, 2.5, 2.5), abs=2e-3)
    with pytest.raises(ValueError, match="minimum bend radius"):
        geometry.centerline_to_polygon(arc, 1, minimum_radius=2.1)
    with pytest.raises(ValueError, match="offset collapse"):
        geometry.centerline_to_polygon(arc, 4)

    crossing = geometry.Centerline(((0, 0), (2, 2), (0, 2), (2, 0)))
    with pytest.raises(ValueError, match="self-intersects"):
        geometry.centerline_to_polygon(crossing, 0.1)


def test_offset_collapse_associates_width_with_its_local_bend():
    geometry = _geometry_paths()
    centerline = geometry.Centerline(
        (
            (-10, 0),
            (-5, 0),
            (0, 0),
            (math.sqrt(2), 2 - math.sqrt(2)),
            (2, 2),
        )
    )

    accepted = geometry.centerline_to_polygon(
        centerline, (6, 6, 0.5, 0.5, 0.5)
    )
    assert accepted.signed_area > 0
    with pytest.raises(ValueError, match="offset collapse"):
        geometry.centerline_to_polygon(centerline, (6, 6, 0.5, 4, 0.5))


def test_arbitrary_polygons_normalize_closure_winding_and_start_vertex():
    geometry = _geometry_paths()

    canonical = geometry.Polygon(((0, 0), (1, 0), (1, 1), (0, 1)))
    rotated_clockwise_closed = geometry.Polygon(
        ((1, 1), (1, 0), (0, 0), (0, 1), (1, 1))
    )

    expected = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    assert canonical.vertices == expected
    assert rotated_clockwise_closed.vertices == expected
    assert canonical.signed_area == 1.0


@pytest.mark.parametrize(
    "vertices",
    [
        ((0, 0), (1, 0)),
        ((0, 0), (1, 0), (2, 0)),
        ((0, 0), (1, 1), (0, 1), (1, 0)),
        ((0, 0), (1, 0), (math.nan, 1)),
        ((0, 0), (1, 0), (1, 0), (0, 1)),
    ],
)
def test_arbitrary_polygon_rejects_degenerate_or_self_intersecting_input(vertices):
    with pytest.raises(ValueError):
        _geometry_paths().Polygon(vertices)


def test_layout_supports_multiple_named_paths_polygons_and_unique_names():
    geometry = _geometry_paths()
    horizontal = geometry.waveguide_path(
        "horizontal", geometry.straight_centerline((0, 0), (2, 0)), 1
    )
    vertical = geometry.waveguide_path(
        "vertical", geometry.straight_centerline((4, 0), (4, 2)), (1, 2)
    )
    mask = geometry.NamedPolygon("mask", ((8, 0), (9, 0), (9, 1), (8, 1)))

    layout = geometry.GeometryLayout((vertical, horizontal), (mask,))
    record = layout.canonical_record()

    assert [path["name"] for path in record["paths"]] == ["horizontal", "vertical"]
    assert record["polygons"] == [
        {
            "name": "mask",
            "vertices": [[8.0, 0.0], [9.0, 0.0], [9.0, 1.0], [8.0, 1.0]],
        }
    ]
    with pytest.raises(ValueError, match="nonempty"):
        geometry.waveguide_path(" ", horizontal.centerline, 1)
    with pytest.raises(ValueError, match="unique"):
        geometry.GeometryLayout((horizontal, horizontal))
    with pytest.raises(ValueError, match="unique"):
        geometry.GeometryLayout((horizontal,), (geometry.NamedPolygon("horizontal", mask.vertices),))


def test_direct_waveguide_path_construction_cannot_bypass_invariants():
    geometry = _geometry_paths()
    centerline = geometry.straight_centerline((0, 0), (2, 0))
    matching = geometry.centerline_to_polygon(centerline, 1)
    unrelated = geometry.Polygon(((10, 0), (11, 0), (11, 1), (10, 1)))

    direct = geometry.WaveguidePath("direct", centerline, [1, 1], matching)
    assert direct == geometry.waveguide_path("direct", centerline, 1)
    with pytest.raises(ValueError, match="nonempty"):
        geometry.WaveguidePath(" ", centerline, (1, 1), matching)
    with pytest.raises(ValueError, match="finite"):
        geometry.WaveguidePath("direct", centerline, (1, math.inf), matching)
    with pytest.raises(ValueError, match="sample count"):
        geometry.WaveguidePath("direct", centerline, (1,), matching)
    with pytest.raises(ValueError, match="does not match"):
        geometry.WaveguidePath("direct", centerline, (1, 1), unrelated)


def test_canonical_geometry_bytes_ignore_mapping_order_sequence_type_and_polygon_form():
    geometry = _geometry_paths()
    tuple_path_a = geometry.waveguide_path(
        "a", geometry.straight_centerline((0, 0), (2, 0), samples=3), (1, 2, 1)
    )
    tuple_path_b = geometry.waveguide_path(
        "b", geometry.straight_centerline((3, 0), (3, 2)), (1, 1)
    )
    list_path_a = geometry.waveguide_path(
        "a", geometry.straight_centerline([0, 0], [2, 0], samples=3), [1, 2, 1]
    )
    list_path_b = geometry.waveguide_path(
        "b", geometry.straight_centerline([3, 0], [3, 2]), [1, 1]
    )
    tuple_polygon = geometry.NamedPolygon(
        "mask", ((0, 0), (1, 0), (1, 1), (0, 1))
    )
    list_polygon = geometry.NamedPolygon(
        "mask", [[1, 1], [1, 0], [0, 0], [0, 1]]
    )

    first = geometry.GeometryLayout(
        {"b": tuple_path_b, "a": tuple_path_a},
        {"mask": tuple_polygon},
    )
    second = geometry.GeometryLayout(
        {"a": list_path_a, "b": list_path_b},
        {"mask": list_polygon},
    )

    assert first.canonical_bytes() == second.canonical_bytes()
    assert first.canonical_bytes().startswith(b'{"paths":[')
    assert b'"schema_version":1' in first.canonical_bytes()
    assert first.canonical_record()["schema_version"] == 1


def test_geometry_modules_load_without_attempting_to_import_meep(monkeypatch):
    class RejectMeep:
        def find_spec(self, fullname, path=None, target=None):
            if fullname == "meep" or fullname.startswith("meep."):
                raise AssertionError(f"unexpected Meep import: {fullname}")
            return None

    monkeypatch.setattr(sys, "meta_path", [RejectMeep(), *sys.meta_path])
    sys.modules.pop("meep", None)
    sys.modules.pop("gdstk", None)
    for module_name in tuple(sys.modules):
        if module_name == "experiments.maxwell_device" or module_name.startswith(
            "experiments.maxwell_device."
        ):
            sys.modules.pop(module_name)

    importlib.import_module("experiments.maxwell_device.geometry_paths")
    importlib.import_module("experiments.maxwell_device.geometry_import")
    assert "gdstk" not in sys.modules
