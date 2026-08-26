"""Deterministic, solver-independent two-dimensional geometry primitives."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
import math
from numbers import Real
from typing import Protocol, Sequence, runtime_checkable


Point = tuple[float, float]


def _finite(value: float, label: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return 0.0 if result == 0.0 else result


def _point(value: Sequence[float], label: str = "point") -> Point:
    if len(value) != 2:
        raise ValueError(f"{label} must contain exactly two coordinates")
    return (_finite(value[0], f"{label} x"), _finite(value[1], f"{label} y"))


def _unit(vector: Sequence[float], label: str = "tangent") -> Point:
    x, y = _point(vector, label)
    magnitude = math.hypot(x, y)
    if magnitude == 0.0:
        raise ValueError(f"{label} must be nonzero")
    return (x / magnitude, y / magnitude)


def _sample_count(samples: int, minimum: int = 2) -> int:
    try:
        numeric = float(samples)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"samples must be an integer of at least {minimum}"
        ) from error
    if (
        isinstance(samples, bool)
        or not math.isfinite(numeric)
        or not numeric.is_integer()
        or numeric < minimum
    ):
        raise ValueError(f"samples must be an integer of at least {minimum}")
    return int(numeric)


def _linspace(count: int) -> tuple[float, ...]:
    return tuple(index / (count - 1) for index in range(count))


def _rotate(point: Point, angle: float) -> Point:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        point[0] * cosine - point[1] * sine,
        point[0] * sine + point[1] * cosine,
    )


@runtime_checkable
class CenterlineProtocol(Protocol):
    """Runtime contract for ordered centerline samples and port metadata."""

    @property
    def points(self) -> tuple[Point, ...]: ...

    @property
    def start_point(self) -> Point: ...

    @property
    def end_point(self) -> Point: ...

    @property
    def start_tangent(self) -> Point: ...

    @property
    def end_tangent(self) -> Point: ...


@dataclass(frozen=True, init=False)
class Centerline:
    """Immutable ordered samples with unit start/end port tangents.

    ``start_point`` and ``end_point`` are the first and last samples. Tangents
    point in increasing sample order and default to their adjacent chords.
    """

    points: tuple[Point, ...]
    start_tangent: Point
    end_tangent: Point

    def __init__(
        self,
        points: Sequence[Sequence[float]],
        start_tangent: Sequence[float] | None = None,
        end_tangent: Sequence[float] | None = None,
        *,
        maximum_step: float | None = None,
    ) -> None:
        normalized_points = tuple(_point(point) for point in points)
        if len(normalized_points) < 2:
            raise ValueError("a centerline requires at least two samples")
        if any(
            left == right
            for left, right in zip(normalized_points, normalized_points[1:])
        ):
            raise ValueError("centerline samples must not contain consecutive duplicates")
        if maximum_step is not None:
            limit = _finite(maximum_step, "maximum step")
            if limit <= 0.0:
                raise ValueError("maximum step must be positive")
            if any(
                math.dist(left, right) > limit
                for left, right in zip(normalized_points, normalized_points[1:])
            ):
                raise ValueError("centerline exceeds the maximum step continuity limit")
        first_chord = (
            normalized_points[1][0] - normalized_points[0][0],
            normalized_points[1][1] - normalized_points[0][1],
        )
        last_chord = (
            normalized_points[-1][0] - normalized_points[-2][0],
            normalized_points[-1][1] - normalized_points[-2][1],
        )
        object.__setattr__(self, "points", normalized_points)
        object.__setattr__(
            self,
            "start_tangent",
            _unit(
                first_chord if start_tangent is None else start_tangent,
                "start tangent",
            ),
        )
        object.__setattr__(
            self,
            "end_tangent",
            _unit(
                last_chord if end_tangent is None else end_tangent,
                "end tangent",
            ),
        )

    @property
    def start_point(self) -> Point:
        return self.points[0]

    @property
    def end_point(self) -> Point:
        return self.points[-1]


def straight_centerline(
    start: Sequence[float],
    end: Sequence[float],
    *,
    samples: int = 2,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample the segment from ``start`` to ``end`` with chord-aligned ports."""
    count = _sample_count(samples)
    first = _point(start, "start")
    last = _point(end, "end")
    tangent = _unit((last[0] - first[0], last[1] - first[1]))
    points = tuple(
        (first[0] + t * (last[0] - first[0]), first[1] + t * (last[1] - first[1]))
        for t in _linspace(count)
    )
    return _check_minimum_radius(Centerline(points, tangent, tangent), minimum_radius)


def circular_centerline(
    center: Sequence[float],
    radius: float,
    start_angle: float,
    sweep_angle: float,
    *,
    samples: int = 65,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample an arc from ``start_angle`` through signed ``sweep_angle``.

    Endpoints lie at the corresponding polar angles around ``center``. Port
    tangents follow increasing sample order, including for negative sweeps.
    """
    count = _sample_count(samples)
    origin = _point(center, "center")
    curve_radius = _finite(radius, "radius")
    first_angle = _finite(start_angle, "start angle")
    sweep = _finite(sweep_angle, "sweep angle")
    if curve_radius <= 0.0:
        raise ValueError("radius must be positive")
    if sweep == 0.0:
        raise ValueError("sweep angle must be nonzero")
    angles = tuple(first_angle + t * sweep for t in _linspace(count))
    points = tuple(
        (
            origin[0] + curve_radius * math.cos(angle),
            origin[1] + curve_radius * math.sin(angle),
        )
        for angle in angles
    )
    direction = 1.0 if sweep > 0.0 else -1.0
    start_tangent = direction * -math.sin(angles[0]), direction * math.cos(angles[0])
    end_tangent = direction * -math.sin(angles[-1]), direction * math.cos(angles[-1])
    return _check_known_minimum_radius(
        Centerline(points, start_tangent, end_tangent),
        minimum_radius,
        curve_radius,
    )


def sine_centerline(
    start: Sequence[float],
    *,
    length: float,
    amplitude: float,
    cycles: float = 1.0,
    angle: float = 0.0,
    samples: int = 101,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample ``y=amplitude*sin(2*pi*cycles*x/length)`` in a local frame.

    The start is supplied; the endpoint is ``length`` along ``angle`` when
    ``cycles`` is integral. Port tangents are the analytic curve derivatives.
    """
    count = _sample_count(samples)
    origin = _point(start, "start")
    run = _finite(length, "length")
    height = _finite(amplitude, "amplitude")
    cycle_count = _finite(cycles, "cycles")
    heading = _finite(angle, "angle")
    if run <= 0.0:
        raise ValueError("length must be positive")

    def local(t: float) -> Point:
        return run * t, height * math.sin(2.0 * math.pi * cycle_count * t)

    points = tuple(
        (origin[0] + rotated[0], origin[1] + rotated[1])
        for rotated in (_rotate(local(t), heading) for t in _linspace(count))
    )
    slope_scale = 2.0 * math.pi * cycle_count * height
    start_tangent = _rotate((run, slope_scale), heading)
    end_tangent = _rotate(
        (run, slope_scale * math.cos(2.0 * math.pi * cycle_count)), heading
    )
    return _check_minimum_radius(
        Centerline(points, start_tangent, end_tangent),
        minimum_radius,
        curvature_expected=height != 0.0 and cycle_count != 0.0,
    )


def s_bend_centerline(
    start: Sequence[float],
    *,
    length: float,
    offset: float,
    angle: float = 0.0,
    samples: int = 101,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample a curvature-continuous quintic S-bend in a rotated local frame.

    The endpoint is ``start + rotate((length, offset), angle)`` and both port
    tangents follow the local positive x axis.
    """
    count = _sample_count(samples)
    origin = _point(start, "start")
    run = _finite(length, "length")
    displacement = _finite(offset, "offset")
    heading = _finite(angle, "angle")
    if run <= 0.0:
        raise ValueError("length must be positive")
    points = []
    for t in _linspace(count):
        # Quintic smoothstep is C2 at both endpoints, so joining the bend to
        # straight leads does not introduce the cubic profile's curvature
        # discontinuity and associated mode conversion.
        smooth = 10.0 * t**3 - 15.0 * t**4 + 6.0 * t**5
        rotated = _rotate((run * t, displacement * smooth), heading)
        points.append((origin[0] + rotated[0], origin[1] + rotated[1]))
    tangent = _rotate((1.0, 0.0), heading)
    return _check_minimum_radius(
        Centerline(points, tangent, tangent),
        minimum_radius,
        curvature_expected=displacement != 0.0,
    )


def euler_centerline(
    start: Sequence[float],
    *,
    length: float,
    start_tangent: Sequence[float],
    end_curvature: float,
    start_curvature: float = 0.0,
    samples: int = 101,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample a clothoid whose curvature varies linearly with arc length.

    The supplied point and tangent define the start port. The endpoint is the
    integrated curve end; its tangent is rotated by the exact curvature
    integral ``length*(start_curvature + end_curvature)/2``.
    """
    count = _sample_count(samples)
    origin = _point(start, "start")
    run = _finite(length, "length")
    initial_tangent = _unit(start_tangent, "start tangent")
    first_curvature = _finite(start_curvature, "start curvature")
    last_curvature = _finite(end_curvature, "end curvature")
    if run <= 0.0:
        raise ValueError("length must be positive")
    initial_heading = math.atan2(initial_tangent[1], initial_tangent[0])

    def heading(distance: float) -> float:
        curvature_rate = (last_curvature - first_curvature) / run
        return (
            initial_heading
            + first_curvature * distance
            + 0.5 * curvature_rate * distance**2
        )

    step = run / (count - 1)
    points = [origin]
    for index in range(count - 1):
        midpoint_heading = heading((index + 0.5) * step)
        previous = points[-1]
        points.append(
            (
                previous[0] + step * math.cos(midpoint_heading),
                previous[1] + step * math.sin(midpoint_heading),
            )
        )
    final_heading = heading(run)
    maximum_curvature = max(abs(first_curvature), abs(last_curvature))
    analytic_radius = math.inf if maximum_curvature == 0.0 else 1.0 / maximum_curvature
    return _check_known_minimum_radius(
        Centerline(
            points,
            initial_tangent,
            (math.cos(final_heading), math.sin(final_heading)),
        ),
        minimum_radius,
        analytic_radius,
    )


def _polynomial_value(coefficients: tuple[float, ...], parameter: float) -> float:
    result = 0.0
    for coefficient in reversed(coefficients):
        result = result * parameter + coefficient
    return result


def _polynomial_derivative(coefficients: tuple[float, ...], parameter: float) -> float:
    result = 0.0
    for power in range(len(coefficients) - 1, 0, -1):
        result = result * parameter + power * coefficients[power]
    return result


def _derivative_coefficients(coefficients: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(
        power * coefficients[power] for power in range(1, len(coefficients))
    )


def _convolve(first: tuple[float, ...], second: tuple[float, ...]) -> tuple[float, ...]:
    if not first or not second:
        return ()
    result = [0.0] * (len(first) + len(second) - 1)
    for first_index, first_value in enumerate(first):
        for second_index, second_value in enumerate(second):
            result[first_index + second_index] += first_value * second_value
    return tuple(result)


def _polynomial_has_curvature(
    x_coefficients: tuple[float, ...], y_coefficients: tuple[float, ...]
) -> bool:
    x_first = _derivative_coefficients(x_coefficients)
    y_first = _derivative_coefficients(y_coefficients)
    x_second = _derivative_coefficients(x_first)
    y_second = _derivative_coefficients(y_first)
    left = _convolve(x_first, y_second)
    right = _convolve(y_first, x_second)
    length = max(len(left), len(right))
    return any(
        abs(
            (left[index] if index < len(left) else 0.0)
            - (right[index] if index < len(right) else 0.0)
        )
        > 1e-12
        for index in range(length)
    )


def polynomial_centerline(
    x_coefficients: Sequence[float],
    y_coefficients: Sequence[float],
    *,
    parameter_start: float = 0.0,
    parameter_end: float = 1.0,
    samples: int = 101,
    minimum_radius: float | None = None,
) -> Centerline:
    """Sample ascending-power parametric polynomials between two parameters.

    The endpoint samples are polynomial values at the supplied parameter
    limits. Port tangents are the normalized analytic derivatives.
    """
    count = _sample_count(samples)
    x_values = tuple(_finite(value, "x coefficient") for value in x_coefficients)
    y_values = tuple(_finite(value, "y coefficient") for value in y_coefficients)
    if not x_values or not y_values:
        raise ValueError("both coefficient sequences must be nonempty")
    first = _finite(parameter_start, "parameter start")
    last = _finite(parameter_end, "parameter end")
    if first == last:
        raise ValueError("parameter limits must be distinct")
    parameters = tuple(first + t * (last - first) for t in _linspace(count))
    points = tuple(
        (_polynomial_value(x_values, value), _polynomial_value(y_values, value))
        for value in parameters
    )
    direction = 1.0 if last > first else -1.0
    start_tangent = (
        direction * _polynomial_derivative(x_values, first),
        direction * _polynomial_derivative(y_values, first),
    )
    end_tangent = (
        direction * _polynomial_derivative(x_values, last),
        direction * _polynomial_derivative(y_values, last),
    )
    return _check_minimum_radius(
        Centerline(points, start_tangent, end_tangent),
        minimum_radius,
        curvature_expected=_polynomial_has_curvature(x_values, y_values),
    )


def _natural_second_derivatives(values: tuple[float, ...]) -> tuple[float, ...]:
    interior_count = len(values) - 2
    if interior_count <= 0:
        return (0.0,) * len(values)
    lower = [1.0] * max(0, interior_count - 1)
    diagonal = [4.0] * interior_count
    upper = [1.0] * max(0, interior_count - 1)
    right = [
        6.0 * (values[index + 1] - 2.0 * values[index] + values[index - 1])
        for index in range(1, len(values) - 1)
    ]
    for index in range(1, interior_count):
        multiplier = lower[index - 1] / diagonal[index - 1]
        diagonal[index] -= multiplier * upper[index - 1]
        right[index] -= multiplier * right[index - 1]
    solution = [0.0] * interior_count
    solution[-1] = right[-1] / diagonal[-1]
    for index in range(interior_count - 2, -1, -1):
        solution[index] = (
            right[index] - upper[index] * solution[index + 1]
        ) / diagonal[index]
    return (0.0, *solution, 0.0)


def _spline_value(
    values: tuple[float, ...], second: tuple[float, ...], parameter: float
) -> float:
    segment = min(int(parameter), len(values) - 2)
    local = parameter - segment
    inverse = 1.0 - local
    return (
        second[segment] * inverse**3 / 6.0
        + second[segment + 1] * local**3 / 6.0
        + (values[segment] - second[segment] / 6.0) * inverse
        + (values[segment + 1] - second[segment + 1] / 6.0) * local
    )


def _spline_endpoint_derivative(
    values: tuple[float, ...], second: tuple[float, ...], *, end: bool
) -> float:
    if end:
        index = len(values) - 2
        return (
            values[index + 1]
            - values[index]
            + (second[index] + 2.0 * second[index + 1]) / 6.0
        )
    return values[1] - values[0] - (2.0 * second[0] + second[1]) / 6.0


def cubic_spline_centerline(
    control_points: Sequence[Sequence[float]],
    *,
    samples: int = 101,
    minimum_radius: float | None = None,
) -> Centerline:
    """Interpolate controls with a natural parametric cubic spline.

    The first and last controls are exact endpoints. Port tangents are the
    normalized one-sided derivatives of the C2-continuous natural spline.
    """
    controls = tuple(_point(point, "control point") for point in control_points)
    if len(controls) < 3:
        raise ValueError("a cubic spline requires at least three control points")
    if len(set(controls)) != len(controls):
        raise ValueError("spline control points must be distinct")
    count = _sample_count(samples, len(controls))
    x_values = tuple(point[0] for point in controls)
    y_values = tuple(point[1] for point in controls)
    x_second = _natural_second_derivatives(x_values)
    y_second = _natural_second_derivatives(y_values)
    end_parameter = float(len(controls) - 1)
    parameters = tuple(t * end_parameter for t in _linspace(count))
    points = tuple(
        (
            _spline_value(x_values, x_second, parameter),
            _spline_value(y_values, y_second, parameter),
        )
        for parameter in parameters
    )
    start_tangent = (
        _spline_endpoint_derivative(x_values, x_second, end=False),
        _spline_endpoint_derivative(y_values, y_second, end=False),
    )
    end_tangent = (
        _spline_endpoint_derivative(x_values, x_second, end=True),
        _spline_endpoint_derivative(y_values, y_second, end=True),
    )
    return _check_minimum_radius(
        Centerline(points, start_tangent, end_tangent),
        minimum_radius,
        curvature_expected=bool(_curvature_radii(controls)),
    )


def _cross(origin: Point, first: Point, second: Point) -> float:
    return (first[0] - origin[0]) * (second[1] - origin[1]) - (
        first[1] - origin[1]
    ) * (second[0] - origin[0])


def _on_segment(start: Point, point: Point, end: Point) -> bool:
    return (
        min(start[0], end[0]) <= point[0] <= max(start[0], end[0])
        and min(start[1], end[1]) <= point[1] <= max(start[1], end[1])
    )


def _segments_intersect(first: tuple[Point, Point], second: tuple[Point, Point]) -> bool:
    a, b = first
    c, d = second
    ab_c = _cross(a, b, c)
    ab_d = _cross(a, b, d)
    cd_a = _cross(c, d, a)
    cd_b = _cross(c, d, b)
    if ((ab_c > 0.0 and ab_d < 0.0) or (ab_c < 0.0 and ab_d > 0.0)) and (
        (cd_a > 0.0 and cd_b < 0.0) or (cd_a < 0.0 and cd_b > 0.0)
    ):
        return True
    return (
        (ab_c == 0.0 and _on_segment(a, c, b))
        or (ab_d == 0.0 and _on_segment(a, d, b))
        or (cd_a == 0.0 and _on_segment(c, a, d))
        or (cd_b == 0.0 and _on_segment(c, b, d))
    )


def _polyline_self_intersects(points: tuple[Point, ...], *, closed: bool) -> bool:
    segments = list(zip(points, points[1:]))
    if closed:
        segments.append((points[-1], points[0]))
    for first_index, first in enumerate(segments):
        for second_index in range(first_index + 1, len(segments)):
            if second_index == first_index + 1:
                continue
            if closed and first_index == 0 and second_index == len(segments) - 1:
                continue
            if _segments_intersect(first, segments[second_index]):
                return True
    return False


def _signed_area(vertices: tuple[Point, ...]) -> float:
    return 0.5 * sum(
        start[0] * end[1] - end[0] * start[1]
        for start, end in zip(vertices, vertices[1:] + vertices[:1])
    )


def _normalize_polygon(vertices: Sequence[Sequence[float]]) -> tuple[Point, ...]:
    normalized = tuple(_point(vertex, "polygon vertex") for vertex in vertices)
    if len(normalized) > 1 and normalized[0] == normalized[-1]:
        normalized = normalized[:-1]
    if len(normalized) < 3 or len(set(normalized)) < 3:
        raise ValueError("a polygon requires at least three distinct vertices")
    if len(set(normalized)) != len(normalized):
        raise ValueError("polygon vertices must not repeat")
    area = _signed_area(normalized)
    if area == 0.0:
        raise ValueError("polygon area must be nonzero")
    if _polyline_self_intersects(normalized, closed=True):
        raise ValueError("polygon must be simple and non-self-intersecting")
    if area < 0.0:
        normalized = tuple(reversed(normalized))
    start_index = min(range(len(normalized)), key=normalized.__getitem__)
    return normalized[start_index:] + normalized[:start_index]


@dataclass(frozen=True, init=False)
class Polygon:
    """Immutable simple polygon in canonical open, counter-clockwise form."""

    vertices: tuple[Point, ...]

    def __init__(self, vertices: Sequence[Sequence[float]]) -> None:
        object.__setattr__(self, "vertices", _normalize_polygon(vertices))

    @property
    def signed_area(self) -> float:
        return _signed_area(self.vertices)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        x_values = tuple(point[0] for point in self.vertices)
        y_values = tuple(point[1] for point in self.vertices)
        return min(x_values), min(y_values), max(x_values), max(y_values)


def _curvature_samples(points: tuple[Point, ...]) -> tuple[tuple[int, float], ...]:
    samples = []
    for index, (first, middle, last) in enumerate(
        zip(points, points[1:], points[2:]),
        start=1,
    ):
        twice_area = abs(_cross(first, middle, last))
        if twice_area == 0.0:
            continue
        samples.append(
            (
                index,
                math.dist(first, middle)
                * math.dist(middle, last)
                * math.dist(last, first)
                / (2.0 * twice_area),
            )
        )
    return tuple(samples)


def _curvature_radii(points: tuple[Point, ...]) -> tuple[float, ...]:
    return tuple(radius for _, radius in _curvature_samples(points))


def _minimum_radius_limit(minimum_radius: float | None) -> float | None:
    if minimum_radius is None:
        return None
    limit = _finite(minimum_radius, "minimum bend radius")
    if limit <= 0.0:
        raise ValueError("minimum bend radius must be positive")
    return limit


def _check_known_minimum_radius(
    centerline: Centerline,
    minimum_radius: float | None,
    analytic_radius: float,
) -> Centerline:
    limit = _minimum_radius_limit(minimum_radius)
    if limit is not None and analytic_radius + 1e-12 < limit:
        raise ValueError("centerline violates the minimum bend radius")
    return centerline


def _check_minimum_radius(
    centerline: Centerline,
    minimum_radius: float | None,
    *,
    curvature_expected: bool = False,
) -> Centerline:
    limit = _minimum_radius_limit(minimum_radius)
    if limit is None:
        return centerline
    radii = _curvature_radii(centerline.points)
    if not radii and curvature_expected:
        raise ValueError(
            "minimum bend radius curvature estimate is unavailable; increase samples"
        )
    if radii and min(radii) + 1e-12 < limit:
        raise ValueError("centerline violates the minimum bend radius")
    return centerline


def _widths(width: float | Sequence[float], count: int) -> tuple[float, ...]:
    if isinstance(width, Real):
        values = (width,) * count
    else:
        try:
            values = tuple(width)
        except TypeError as error:
            raise ValueError("width must be a number or a per-sample sequence") from error
        if len(values) != count:
            raise ValueError("per-sample widths must match the centerline sample count")
    normalized = tuple(_finite(value, "width") for value in values)
    if any(value <= 0.0 for value in normalized):
        raise ValueError("all widths must be positive")
    return normalized


def _segment_directions(points: tuple[Point, ...]) -> tuple[Point, ...]:
    return tuple(
        _unit((end[0] - start[0], end[1] - start[1]), "centerline segment")
        for start, end in zip(points, points[1:])
    )


def centerline_to_polygon(
    centerline: CenterlineProtocol,
    width: float | Sequence[float],
    *,
    minimum_radius: float | None = None,
) -> Polygon:
    """Offset a valid sampled centerline into a simple CCW waveguide polygon."""
    points = tuple(_point(point, "centerline point") for point in centerline.points)
    validated = Centerline(points, centerline.start_tangent, centerline.end_tangent)
    if _polyline_self_intersects(validated.points, closed=False):
        raise ValueError("centerline self-intersects")
    path_widths = _widths(width, len(points))
    radii = _curvature_radii(points)
    if minimum_radius is not None:
        limit = _finite(minimum_radius, "minimum bend radius")
        if limit <= 0.0:
            raise ValueError("minimum bend radius must be positive")
        if radii and min(radii) + 1e-12 < limit:
            raise ValueError("centerline violates the minimum bend radius")
    if any(
        radius <= 0.5 * path_widths[index] + 1e-12
        for index, radius in _curvature_samples(points)
    ):
        raise ValueError("waveguide offset collapse at the sampled bend radius")

    directions = _segment_directions(points)
    left_offsets: list[Point] = []
    right_offsets: list[Point] = []
    for index, (point, sample_width) in enumerate(zip(points, path_widths)):
        if index == 0:
            tangent = _unit(validated.start_tangent)
            normal = (-tangent[1], tangent[0])
            scale = 0.5 * sample_width
        elif index == len(points) - 1:
            tangent = _unit(validated.end_tangent)
            normal = (-tangent[1], tangent[0])
            scale = 0.5 * sample_width
        else:
            previous = directions[index - 1]
            following = directions[index]
            previous_normal = (-previous[1], previous[0])
            following_normal = (-following[1], following[0])
            summed = (
                previous_normal[0] + following_normal[0],
                previous_normal[1] + following_normal[1],
            )
            normal = _unit(summed, "offset normal")
            projection = normal[0] * previous_normal[0] + normal[1] * previous_normal[1]
            if projection <= 0.0:
                raise ValueError("waveguide offset collapse at a centerline reversal")
            scale = 0.5 * sample_width / projection
        offset = (normal[0] * scale, normal[1] * scale)
        left_offsets.append((point[0] + offset[0], point[1] + offset[1]))
        right_offsets.append((point[0] - offset[0], point[1] - offset[1]))
    try:
        return Polygon((*right_offsets, *reversed(left_offsets)))
    except ValueError as error:
        raise ValueError(f"waveguide offset is invalid: {error}") from error


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("geometry names must be nonempty")
    return value


@dataclass(frozen=True, init=False)
class NamedPolygon:
    """An independently named arbitrary polygon."""

    name: str
    vertices: tuple[Point, ...]

    def __init__(self, name: str, vertices: Sequence[Sequence[float]]) -> None:
        polygon = Polygon(vertices)
        object.__setattr__(self, "name", _name(name))
        object.__setattr__(self, "vertices", polygon.vertices)

    @property
    def polygon(self) -> Polygon:
        return Polygon(self.vertices)


@dataclass(frozen=True, init=False)
class WaveguidePath:
    """Named centerline, per-sample widths, and its validated polygon."""

    name: str
    centerline: Centerline
    widths: tuple[float, ...]
    polygon: Polygon

    def __init__(
        self,
        name: str,
        centerline: CenterlineProtocol,
        width: float | Sequence[float],
        polygon: Polygon | None = None,
        *,
        minimum_radius: float | None = None,
    ) -> None:
        validated_name = _name(name)
        concrete = Centerline(
            centerline.points,
            centerline.start_tangent,
            centerline.end_tangent,
        )
        path_widths = _widths(width, len(concrete.points))
        derived_polygon = centerline_to_polygon(
            concrete,
            path_widths,
            minimum_radius=minimum_radius,
        )
        if polygon is not None:
            if not isinstance(polygon, Polygon):
                raise ValueError("supplied path polygon must be a Polygon")
            if polygon != derived_polygon:
                raise ValueError(
                    "supplied path polygon does not match the centerline and widths"
                )
        object.__setattr__(self, "name", validated_name)
        object.__setattr__(self, "centerline", concrete)
        object.__setattr__(self, "widths", path_widths)
        object.__setattr__(self, "polygon", derived_polygon)


def waveguide_path(
    name: str,
    centerline: CenterlineProtocol,
    width: float | Sequence[float],
    *,
    minimum_radius: float | None = None,
) -> WaveguidePath:
    """Build one independently named, validated centerline-derived path."""
    return WaveguidePath(
        name,
        centerline,
        width,
        minimum_radius=minimum_radius,
    )


def _mapping_values(
    values: Sequence[object] | Mapping[str, object], label: str
) -> tuple[object, ...]:
    if isinstance(values, Mapping):
        result = tuple(values.values())
        for key, value in values.items():
            if not hasattr(value, "name") or key != value.name:
                raise ValueError(f"{label} mapping keys must match geometry names")
        return result
    return tuple(values)


@dataclass(frozen=True, init=False)
class GeometryLayout:
    """Deterministically ordered collection of paths and arbitrary polygons."""

    paths: tuple[WaveguidePath, ...]
    polygons: tuple[NamedPolygon, ...]

    def __init__(
        self,
        paths: Sequence[WaveguidePath] | Mapping[str, WaveguidePath] = (),
        polygons: Sequence[NamedPolygon] | Mapping[str, NamedPolygon] = (),
    ) -> None:
        normalized_paths = tuple(_mapping_values(paths, "path"))
        normalized_polygons = tuple(_mapping_values(polygons, "polygon"))
        if not all(isinstance(path, WaveguidePath) for path in normalized_paths):
            raise ValueError("layout paths must be WaveguidePath values")
        if not all(isinstance(polygon, NamedPolygon) for polygon in normalized_polygons):
            raise ValueError("layout polygons must be NamedPolygon values")
        names = [item.name for item in (*normalized_paths, *normalized_polygons)]
        if len(names) != len(set(names)):
            raise ValueError("geometry names must be unique across the layout")
        object.__setattr__(
            self,
            "paths",
            tuple(sorted(normalized_paths, key=lambda item: item.name)),
        )
        object.__setattr__(
            self,
            "polygons",
            tuple(sorted(normalized_polygons, key=lambda item: item.name)),
        )

    def canonical_record(self) -> dict[str, object]:
        """Return the schema-versioned record consumed by downstream solvers."""
        return {
            "schema_version": 1,
            "paths": [
                {
                    "name": path.name,
                    "centerline": {
                        "points": [list(point) for point in path.centerline.points],
                        "start_tangent": list(path.centerline.start_tangent),
                        "end_tangent": list(path.centerline.end_tangent),
                    },
                    "widths": list(path.widths),
                    "polygon": [list(point) for point in path.polygon.vertices],
                }
                for path in self.paths
            ],
            "polygons": [
                {
                    "name": polygon.name,
                    "vertices": [list(point) for point in polygon.vertices],
                }
                for polygon in self.polygons
            ],
        }

    def canonical_bytes(self) -> bytes:
        """Return byte-stable, finite UTF-8 JSON for the canonical record."""
        return json.dumps(
            self.canonical_record(),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")


def canonical_geometry_record(layout: GeometryLayout) -> dict[str, object]:
    """Functional form of :meth:`GeometryLayout.canonical_record`."""
    return layout.canonical_record()


def canonical_geometry_bytes(layout: GeometryLayout) -> bytes:
    """Functional form of :meth:`GeometryLayout.canonical_bytes`."""
    return layout.canonical_bytes()
