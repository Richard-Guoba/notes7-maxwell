"""Solve the scalar circular-waveguide baseline and generate Experiment 1A figures.

Dependencies: NumPy and Pillow.  SciPy and Matplotlib are intentionally not
required, so the numerical method and every plotted quantity remain explicit.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo


@dataclass(frozen=True)
class WaveguideParameters:
    radius_um: float = 4.1
    n_core: float = 1.450
    n_clad: float = 1.444
    wavelength_um: float = 1.55
    source_sigma_um: float = 4.1


@dataclass
class ModeSolution:
    V: float
    u: float
    w: float
    beta_per_um: float
    n_eff: float
    amplitude: float
    root_residual: float
    normalization: float
    r_um: np.ndarray
    field: np.ndarray


@dataclass
class PhotonProjection:
    coefficient_real: float
    coefficient_imag: float
    coefficient_phase_rad: float
    guided_probability: float
    radiation_or_unrepresented_probability: float
    source_normalization: float
    source_field: np.ndarray
    group_index: float = math.nan
    axial_amplitude_length_um: float = math.nan
    relative_spectral_bandwidth: float = 1.0e-3


J0_FIRST_ZERO = 2.404825557695773
IMAGE_SIZE = (1600, 900)
SWEEP_IMAGE_SIZE = (1700, 1120)
BACKGROUND = (249, 251, 253)
INK = (24, 35, 52)
MUTED = (82, 96, 113)
GRID = (214, 222, 232)
FRAME = (116, 131, 151)
BLUE = (42, 111, 184)
ORANGE = (224, 119, 47)
GREEN = (46, 139, 87)
RED = (196, 74, 74)
PALE_BLUE = (220, 235, 248)
SCALAR_MODE_SYMBOL = "psi_0"


def _return_like_input(original: np.ndarray | float, values: np.ndarray):
    if np.ndim(original) == 0:
        return float(values)
    return values


def bessel_j0(x: np.ndarray | float) -> np.ndarray | float:
    """J_0(x) from its convergent series; all uses here have |x| < 2.405."""
    original = x
    values = np.asarray(x, dtype=float)
    y = values * values / 4.0
    term = np.ones_like(values)
    total = term.copy()
    for order in range(1, 80):
        term *= -y / (order * order)
        total += term
        if np.max(np.abs(term)) < 1.0e-16:
            break
    return _return_like_input(original, total)


def bessel_j1(x: np.ndarray | float) -> np.ndarray | float:
    """J_1(x) from its convergent series; all uses here have |x| < 2.405."""
    original = x
    values = np.asarray(x, dtype=float)
    y = values * values / 4.0
    term = values / 2.0
    total = term.copy()
    for order in range(1, 80):
        term *= -y / (order * (order + 1))
        total += term
        if np.max(np.abs(term)) < 1.0e-16:
            break
    return _return_like_input(original, total)


_GL_NODES, _GL_WEIGHTS = np.polynomial.legendre.leggauss(192)
_K_T_MAX = 16.0
_K_T = 0.5 * (_GL_NODES + 1.0) * _K_T_MAX
_K_WEIGHTS = 0.5 * _K_T_MAX * _GL_WEIGHTS
_K_COSH_T = np.cosh(_K_T)


def modified_bessel_k(order: int, x: np.ndarray | float) -> np.ndarray | float:
    """K_0 or K_1 using K_nu(x)=integral exp(-x cosh(t)) cosh(nu*t) dt."""
    if order not in (0, 1):
        raise ValueError("Only K_0 and K_1 are needed for Experiment 1A.")
    original = x
    values = np.asarray(x, dtype=float)
    if np.any(values <= 0.0):
        raise ValueError("K_nu(x) requires x > 0.")
    flat = values.reshape(-1)
    result = np.empty_like(flat)
    order_factor = np.cosh(order * _K_T)
    block_size = 512
    for start in range(0, flat.size, block_size):
        block = flat[start : start + block_size]
        integrand = np.exp(-block[:, None] * _K_COSH_T[None, :])
        result[start : start + block_size] = (
            integrand * order_factor[None, :]
        ) @ _K_WEIGHTS
    shaped = result.reshape(values.shape)
    return _return_like_input(original, shaped)


def characteristic(u: float, V: float) -> float:
    w = math.sqrt(max(V * V - u * u, 1.0e-30))
    core = u * bessel_j1(u) / bessel_j0(u)
    clad = w * modified_bessel_k(1, w) / modified_bessel_k(0, w)
    return float(core - clad)


def bisect_root(
    function: Callable[[float], float],
    lower: float,
    upper: float,
    *,
    tolerance: float = 1.0e-13,
    maximum_iterations: int = 180,
) -> float:
    f_lower = function(lower)
    f_upper = function(upper)
    if f_lower == 0.0:
        return lower
    if f_upper == 0.0:
        return upper
    if f_lower * f_upper > 0.0:
        raise RuntimeError(
            f"Root is not bracketed: f({lower})={f_lower}, f({upper})={f_upper}."
        )
    for _ in range(maximum_iterations):
        midpoint = 0.5 * (lower + upper)
        f_midpoint = function(midpoint)
        if (
            abs(f_midpoint) < tolerance
            or 0.5 * abs(upper - lower) < tolerance
        ):
            return midpoint
        if f_lower * f_midpoint <= 0.0:
            upper = midpoint
            f_upper = f_midpoint
        else:
            lower = midpoint
            f_lower = f_midpoint
    raise RuntimeError("Bisection did not converge.")


def _radial_grid(radius_um: float, w: float) -> np.ndarray:
    outer_radius = radius_um * max(6.0, 12.0 / max(w, 0.15))
    core = np.linspace(0.0, radius_um, 900, endpoint=False)
    cladding = np.linspace(radius_um, outer_radius, 2100)
    return np.concatenate((core, cladding))


def _raw_mode_field(
    r_um: np.ndarray, parameters: WaveguideParameters, u: float, w: float
) -> np.ndarray:
    radius = parameters.radius_um
    values = np.empty_like(r_um)
    core = r_um < radius
    values[core] = bessel_j0(u * r_um[core] / radius)
    interface_ratio = bessel_j0(u) / modified_bessel_k(0, w)
    values[~core] = interface_ratio * modified_bessel_k(
        0, w * r_um[~core] / radius
    )
    return values


def solve_lp01(parameters: WaveguideParameters) -> ModeSolution:
    if not parameters.n_core > parameters.n_clad > 0.0:
        raise ValueError("Require n_core > n_clad > 0.")
    if parameters.radius_um <= 0.0 or parameters.wavelength_um <= 0.0:
        raise ValueError("Radius and wavelength must be positive.")

    k0 = 2.0 * math.pi / parameters.wavelength_um
    V = (
        k0
        * parameters.radius_um
        * math.sqrt(parameters.n_core**2 - parameters.n_clad**2)
    )
    upper = min(V * (1.0 - 1.0e-11), J0_FIRST_ZERO * (1.0 - 1.0e-11))
    if upper <= 1.0e-9:
        raise RuntimeError("The normalized frequency is too small to bracket.")

    root_function = lambda trial_u: characteristic(trial_u, V)
    u = bisect_root(root_function, 1.0e-9, upper)
    w = math.sqrt(V * V - u * u)
    beta = math.sqrt(
        parameters.n_core**2 * k0**2 - (u / parameters.radius_um) ** 2
    )
    n_eff = beta / k0

    r_um = _radial_grid(parameters.radius_um, w)
    raw_field = _raw_mode_field(r_um, parameters, u, w)
    raw_norm = 2.0 * math.pi * np.trapezoid(raw_field**2 * r_um, r_um)
    amplitude = 1.0 / math.sqrt(raw_norm)
    field = amplitude * raw_field
    normalization = float(
        2.0 * math.pi * np.trapezoid(field**2 * r_um, r_um)
    )

    return ModeSolution(
        V=V,
        u=u,
        w=w,
        beta_per_um=beta,
        n_eff=n_eff,
        amplitude=amplitude,
        root_residual=characteristic(u, V),
        normalization=normalization,
        r_um=r_um,
        field=field,
    )


def project_photon(
    parameters: WaveguideParameters, mode: ModeSolution
) -> PhotonProjection:
    sigma = parameters.source_sigma_um
    if sigma <= 0.0:
        raise ValueError("The source width must be positive.")
    source = np.exp(-(mode.r_um**2) / (2.0 * sigma**2)) / (
        math.sqrt(math.pi) * sigma
    )
    source_normalization = float(
        2.0 * math.pi * np.trapezoid(source**2 * mode.r_um, mode.r_um)
    )
    coefficient = float(
        2.0
        * math.pi
        * np.trapezoid(mode.field * source * mode.r_um, mode.r_um)
    )
    guided_probability = min(1.0, max(0.0, coefficient * coefficient))
    return PhotonProjection(
        coefficient_real=coefficient,
        coefficient_imag=0.0,
        coefficient_phase_rad=0.0,
        guided_probability=guided_probability,
        radiation_or_unrepresented_probability=1.0 - guided_probability,
        source_normalization=source_normalization,
        source_field=source,
    )


def calculate_group_index(
    parameters: WaveguideParameters, *, relative_step: float = 1.0e-4
) -> float:
    """Return n_g=n_eff-lambda*d(n_eff)/d(lambda) with fixed material indices."""
    wavelength_step = parameters.wavelength_um * relative_step
    shorter = WaveguideParameters(
        radius_um=parameters.radius_um,
        n_core=parameters.n_core,
        n_clad=parameters.n_clad,
        wavelength_um=parameters.wavelength_um - wavelength_step,
        source_sigma_um=parameters.source_sigma_um,
    )
    longer = WaveguideParameters(
        radius_um=parameters.radius_um,
        n_core=parameters.n_core,
        n_clad=parameters.n_clad,
        wavelength_um=parameters.wavelength_um + wavelength_step,
        source_sigma_um=parameters.source_sigma_um,
    )
    derivative = (solve_lp01(longer).n_eff - solve_lp01(shorter).n_eff) / (
        2.0 * wavelength_step
    )
    return solve_lp01(parameters).n_eff - parameters.wavelength_um * derivative


def attach_wavepacket_metrics(
    parameters: WaveguideParameters,
    photon: PhotonProjection,
    *,
    relative_spectral_bandwidth: float = 1.0e-3,
) -> None:
    """Attach the linear-dispersion Gaussian wavepacket scales to the result."""
    group_index = calculate_group_index(parameters)
    axial_length = parameters.wavelength_um / (
        2.0 * math.pi * group_index * relative_spectral_bandwidth
    )
    photon.group_index = group_index
    photon.axial_amplitude_length_um = axial_length
    photon.relative_spectral_bandwidth = relative_spectral_bandwidth


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    windows_font = Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf")
    if windows_font.is_file():
        return ImageFont.truetype(str(windows_font), size=size)
    try:
        return ImageFont.truetype(
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size=size
        )
    except OSError:
        return ImageFont.load_default(size=size)


FONT_SMALL = _font(22)
FONT_AXIS = _font(25)
FONT_BODY = _font(27)
FONT_SUBTITLE = _font(31, bold=True)
FONT_TITLE = _font(40, bold=True)


def _new_canvas(size: tuple[int, int], title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", size, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.text((65, 35), title, font=FONT_TITLE, fill=INK)
    draw.text((65, 88), subtitle, font=FONT_BODY, fill=MUTED)
    return image, draw


def _save(image: Image.Image, path: Path, *, description: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = None
    if description is not None:
        metadata = PngInfo()
        metadata.add_text("Description", description)
    image.save(
        path,
        format="PNG",
        optimize=True,
        dpi=(160, 160),
        pnginfo=metadata,
    )


def _nice_limits(values: np.ndarray, fraction: float = 0.08) -> tuple[float, float]:
    low = float(np.min(values))
    high = float(np.max(values))
    span = high - low
    if span <= 0.0:
        span = max(abs(high), 1.0)
    return low - fraction * span, high + fraction * span


def _format_tick(value: float, span: float) -> str:
    magnitude = abs(span)
    if magnitude < 0.02:
        return f"{value:.4f}"
    if magnitude < 0.2:
        return f"{value:.3f}"
    if magnitude < 2.0:
        return f"{value:.2f}"
    return f"{value:.3g}"


def _draw_axes(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    x_limits: tuple[float, float],
    y_limits: tuple[float, float],
    x_label: str,
    y_label: str,
    title: str,
    *,
    x_ticks: int = 5,
    y_ticks: int = 5,
) -> tuple[Callable[[np.ndarray], np.ndarray], Callable[[np.ndarray], np.ndarray]]:
    left, top, right, bottom = box
    draw.rectangle(box, fill=(255, 255, 255), outline=FRAME, width=2)
    draw.text((left, top - 47), title, font=FONT_SUBTITLE, fill=INK)
    y_label_box = draw.textbbox((0, 0), y_label, font=FONT_AXIS)
    draw.text(
        (right - (y_label_box[2] - y_label_box[0]), top - 42),
        y_label,
        font=FONT_AXIS,
        fill=INK,
    )

    for index in range(x_ticks):
        fraction = index / (x_ticks - 1)
        x = left + fraction * (right - left)
        value = x_limits[0] + fraction * (x_limits[1] - x_limits[0])
        draw.line((x, top, x, bottom), fill=GRID, width=1)
        label = _format_tick(value, x_limits[1] - x_limits[0])
        label_box = draw.textbbox((0, 0), label, font=FONT_SMALL)
        draw.text(
            (x - (label_box[2] - label_box[0]) / 2, bottom + 9),
            label,
            font=FONT_SMALL,
            fill=MUTED,
        )
    for index in range(y_ticks):
        fraction = index / (y_ticks - 1)
        y = bottom - fraction * (bottom - top)
        value = y_limits[0] + fraction * (y_limits[1] - y_limits[0])
        draw.line((left, y, right, y), fill=GRID, width=1)
        label = _format_tick(value, y_limits[1] - y_limits[0])
        label_box = draw.textbbox((0, 0), label, font=FONT_SMALL)
        draw.text(
            (left - (label_box[2] - label_box[0]) - 12, y - 12),
            label,
            font=FONT_SMALL,
            fill=MUTED,
        )

    draw.rectangle(box, outline=FRAME, width=2)
    x_box = draw.textbbox((0, 0), x_label, font=FONT_AXIS)
    draw.text(
        (
            0.5 * (left + right) - 0.5 * (x_box[2] - x_box[0]),
            bottom + 47,
        ),
        x_label,
        font=FONT_AXIS,
        fill=INK,
    )
    def map_x(values: np.ndarray) -> np.ndarray:
        return left + (np.asarray(values) - x_limits[0]) * (right - left) / (
            x_limits[1] - x_limits[0]
        )

    def map_y(values: np.ndarray) -> np.ndarray:
        return bottom - (np.asarray(values) - y_limits[0]) * (bottom - top) / (
            y_limits[1] - y_limits[0]
        )

    return map_x, map_y


def _draw_line(
    draw: ImageDraw.ImageDraw,
    x: np.ndarray,
    y: np.ndarray,
    map_x: Callable[[np.ndarray], np.ndarray],
    map_y: Callable[[np.ndarray], np.ndarray],
    color: tuple[int, int, int],
    *,
    width: int = 5,
) -> None:
    points = list(zip(map_x(x).tolist(), map_y(y).tolist()))
    if len(points) >= 2:
        draw.line(points, fill=color, width=width, joint="curve")


def _draw_vertical_reference(
    draw: ImageDraw.ImageDraw,
    value: float,
    map_x: Callable[[np.ndarray], np.ndarray],
    top: int,
    bottom: int,
    label: str,
) -> None:
    x = float(map_x(np.asarray([value]))[0])
    for y in range(top, bottom, 18):
        draw.line((x, y, x, min(y + 9, bottom)), fill=RED, width=3)
    draw.text((x + 9, top + 10), label, font=FONT_SMALL, fill=RED)


def _heat_colors(values: np.ndarray) -> np.ndarray:
    clipped = np.clip(values, 0.0, 1.0)
    low = np.array([227.0, 239.0, 249.0])
    middle = np.array([63.0, 126.0, 181.0])
    high = np.array([238.0, 142.0, 52.0])
    first = low + (middle - low) * np.minimum(clipped * 2.0, 1.0)[..., None]
    second_weight = np.maximum(clipped * 2.0 - 1.0, 0.0)[..., None]
    colors = first + (high - middle) * second_weight
    return np.asarray(colors, dtype=np.uint8)


def _paste_heatmap(
    image: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    values: np.ndarray,
    extent_um: float,
    radius_um: float,
    title: str,
    quantity_label: str,
) -> None:
    left, top, right, bottom = box
    rgb = _heat_colors(values)
    heatmap = Image.fromarray(rgb, mode="RGB").resize(
        (right - left, bottom - top), Image.Resampling.BICUBIC
    )
    image.paste(heatmap, (left, top))
    draw.rectangle(box, outline=FRAME, width=2)
    draw.text((left, top - 47), title, font=FONT_SUBTITLE, fill=INK)

    scale_x = (right - left) / (2.0 * extent_um)
    scale_y = (bottom - top) / (2.0 * extent_um)
    circle_box = (
        left + (extent_um - radius_um) * scale_x,
        top + (extent_um - radius_um) * scale_y,
        left + (extent_um + radius_um) * scale_x,
        top + (extent_um + radius_um) * scale_y,
    )
    draw.ellipse(circle_box, outline=INK, width=4)
    draw.line(
        (
            0.5 * (left + right),
            0.5 * (top + bottom),
            0.5 * (left + right) + radius_um * scale_x,
            0.5 * (top + bottom),
        ),
        fill=INK,
        width=3,
    )
    draw.text(
        (
            0.5 * (left + right) + 0.48 * radius_um * scale_x,
            0.5 * (top + bottom) + 8,
        ),
        "a",
        font=FONT_AXIS,
        fill=INK,
    )
    draw.text((left + 12, top + 10), quantity_label, font=FONT_AXIS, fill=INK)
    draw.text(
        (left + 12, bottom + 15),
        f"x, y in [{-extent_um:.1f}, {extent_um:.1f}] um",
        font=FONT_SMALL,
        fill=MUTED,
    )


def _field_on_radius(
    radius_values: np.ndarray,
    parameters: WaveguideParameters,
    mode: ModeSolution,
) -> np.ndarray:
    raw = _raw_mode_field(radius_values, parameters, mode.u, mode.w)
    return mode.amplitude * raw


def make_geometry_figure(parameters: WaveguideParameters, output_path: Path) -> None:
    image, draw = _new_canvas(
        IMAGE_SIZE,
        "Experiment 1A: circular waveguide geometry",
        (
            f"a = {parameters.radius_um:.2f} um, "
            f"n_core = {parameters.n_core:.3f}, "
            f"n_clad = {parameters.n_clad:.3f}, "
            f"lambda0 = {parameters.wavelength_um:.2f} um"
        ),
    )
    extent = 2.1 * parameters.radius_um
    coordinates = np.linspace(-extent, extent, 520)
    x, y = np.meshgrid(coordinates, coordinates)
    radius = np.sqrt(x * x + y * y)
    index_map = np.where(
        radius < parameters.radius_um, parameters.n_core, parameters.n_clad
    )
    normalized = (index_map - parameters.n_clad) / (
        parameters.n_core - parameters.n_clad
    )
    _paste_heatmap(
        image,
        draw,
        (90, 180, 760, 820),
        normalized,
        extent,
        parameters.radius_um,
        "Material field n(x, y)",
        "orange: core; blue: cladding",
    )

    radial_coordinate = np.linspace(0.0, 2.1 * parameters.radius_um, 500)
    radial_index = np.where(
        radial_coordinate < parameters.radius_um,
        parameters.n_core,
        parameters.n_clad,
    )
    map_x, map_y = _draw_axes(
        draw,
        (900, 205, 1500, 750),
        (0.0, 2.1 * parameters.radius_um),
        (parameters.n_clad - 0.001, parameters.n_core + 0.001),
        "radial position r (um)",
        "n(r)",
        "Piecewise refractive index",
    )
    _draw_line(draw, radial_coordinate, radial_index, map_x, map_y, BLUE)
    _draw_vertical_reference(
        draw,
        parameters.radius_um,
        map_x,
        205,
        750,
        "core boundary r = a",
    )
    _save(image, output_path)


def make_allowed_mode_figure(
    parameters: WaveguideParameters, mode: ModeSolution, output_path: Path
) -> None:
    image, draw = _new_canvas(
        IMAGE_SIZE,
        f"Scalar LP01 envelope {SCALAR_MODE_SYMBOL}",
        (
            f"V = {mode.V:.5f}, u = {mode.u:.5f}, w = {mode.w:.5f}, "
            f"n_eff = {mode.n_eff:.7f}"
        ),
    )
    shown = mode.r_um <= 4.0 * parameters.radius_um
    radial_coordinate = mode.r_um[shown]
    normalized_field = mode.field[shown] / mode.field[0]
    map_x, map_y = _draw_axes(
        draw,
        (95, 205, 750, 750),
        (0.0, 4.0 * parameters.radius_um),
        (-0.03, 1.05),
        "radial position r (um)",
        f"{SCALAR_MODE_SYMBOL}(r) / {SCALAR_MODE_SYMBOL}(0)",
        "Normalized radial profile",
    )
    _draw_line(
        draw, radial_coordinate, normalized_field, map_x, map_y, BLUE
    )
    _draw_vertical_reference(
        draw,
        parameters.radius_um,
        map_x,
        205,
        750,
        "r = a",
    )

    extent = 2.1 * parameters.radius_um
    coordinates = np.linspace(-extent, extent, 520)
    x, y = np.meshgrid(coordinates, coordinates)
    radius = np.sqrt(x * x + y * y)
    field = _field_on_radius(radius.reshape(-1), parameters, mode).reshape(
        radius.shape
    )
    intensity = (field / mode.field[0]) ** 2
    _paste_heatmap(
        image,
        draw,
        (880, 180, 1515, 815),
        intensity,
        extent,
        parameters.radius_um,
        "Transverse mode intensity",
        f"|{SCALAR_MODE_SYMBOL}(x, y)|^2 / max",
    )
    _save(
        image,
        output_path,
        description=(
            "Normalized scalar LP01 envelope psi_0 in radial and transverse "
            "views, with the circular waveguide boundary."
        ),
    )


def make_photon_projection_figure(
    parameters: WaveguideParameters,
    mode: ModeSolution,
    photon: PhotonProjection,
    output_path: Path,
) -> None:
    image, draw = _new_canvas(
        IMAGE_SIZE,
        "Prepared photon projected onto the allowed mode",
        (
            f"sigma = {parameters.source_sigma_um:.2f} um, "
            f"c_0 = {photon.coefficient_real:.6f}, "
            f"|c_0|^2 = {photon.guided_probability:.6f}"
        ),
    )
    shown = mode.r_um <= 4.0 * parameters.radius_um
    radial_coordinate = mode.r_um[shown]
    mode_display = mode.field[shown] / mode.field[0]
    source_display = photon.source_field[shown] / photon.source_field[0]
    map_x, map_y = _draw_axes(
        draw,
        (95, 205, 820, 750),
        (0.0, 4.0 * parameters.radius_um),
        (-0.03, 1.05),
        "radial position r (um)",
        "normalized amplitude",
        "Spatial profiles",
    )
    _draw_line(draw, radial_coordinate, mode_display, map_x, map_y, BLUE)
    _draw_line(draw, radial_coordinate, source_display, map_x, map_y, ORANGE)
    _draw_vertical_reference(
        draw,
        parameters.radius_um,
        map_x,
        205,
        750,
        "r = a",
    )
    draw.line((505, 250, 555, 250), fill=BLUE, width=6)
    draw.text(
        (568, 235),
        f"scalar envelope {SCALAR_MODE_SYMBOL}",
        font=FONT_SMALL,
        fill=INK,
    )
    draw.line((505, 285, 555, 285), fill=ORANGE, width=6)
    draw.text((568, 270), "prepared source g", font=FONT_SMALL, fill=INK)

    box = (965, 205, 1490, 750)
    left, top, right, bottom = box
    draw.rectangle(box, fill=(255, 255, 255), outline=FRAME, width=2)
    draw.text((left, top - 47), "Probability accounting", font=FONT_SUBTITLE, fill=INK)
    probabilities = [
        ("guided LP01", photon.guided_probability, GREEN),
        (
            "radiation / other",
            photon.radiation_or_unrepresented_probability,
            MUTED,
        ),
    ]
    bar_width = 145
    centers = [left + 150, left + 375]
    for (label, value, color), center in zip(probabilities, centers):
        bar_top = bottom - value * 430
        draw.rectangle(
            (center - bar_width // 2, bar_top, center + bar_width // 2, bottom),
            fill=color,
        )
        value_text = f"{value:.4f}"
        value_box = draw.textbbox((0, 0), value_text, font=FONT_AXIS)
        draw.text(
            (center - 0.5 * (value_box[2] - value_box[0]), bar_top - 38),
            value_text,
            font=FONT_AXIS,
            fill=INK,
        )
        label_box = draw.multiline_textbbox((0, 0), label, font=FONT_SMALL)
        draw.multiline_text(
            (
                center - 0.5 * (label_box[2] - label_box[0]),
                bottom + 15,
            ),
            label,
            font=FONT_SMALL,
            fill=INK,
            align="center",
        )
    draw.text((left + 10, top + 10), "probability", font=FONT_AXIS, fill=INK)
    _save(image, output_path)


def make_spatial_amplitude_figure(
    parameters: WaveguideParameters,
    mode: ModeSolution,
    photon: PhotonProjection,
    output_path: Path,
) -> None:
    """Plot the narrowband guided amplitude in an x-z slice at t=0."""
    axial_length = photon.axial_amplitude_length_um
    if not math.isfinite(axial_length) or axial_length <= 0.0:
        raise ValueError("Wavepacket metrics must be attached before plotting.")

    image, draw = _new_canvas(
        IMAGE_SIZE,
        "Guided-photon amplitude distribution in space",
        (
            "x-z slice at y = 0 and t = 0; "
            f"n_g = {photon.group_index:.7f}, "
            f"L_A = v_g / sigma_omega = {axial_length:.2f} um"
        ),
    )

    z_limit = 3.0 * axial_length
    x_limit = 2.5 * parameters.radius_um
    z_values = np.linspace(-z_limit, z_limit, 760)
    x_values = np.linspace(-x_limit, x_limit, 500)
    transverse = np.abs(
        _field_on_radius(np.abs(x_values), parameters, mode) / mode.field[0]
    )
    axial = np.exp(-((z_values / axial_length) ** 2))
    amplitude = transverse[:, None] * axial[None, :]

    heat_box = (105, 200, 1075, 780)
    left, top, right, bottom = heat_box
    heatmap = Image.fromarray(_heat_colors(amplitude), mode="RGB").resize(
        (right - left, bottom - top), Image.Resampling.BICUBIC
    )
    image.paste(heatmap, (left, top))

    for index in range(5):
        fraction = index / 4.0
        pixel_x = left + fraction * (right - left)
        z_value = -z_limit + 2.0 * fraction * z_limit
        draw.line((pixel_x, top, pixel_x, bottom), fill=(255, 255, 255), width=1)
        label = _format_tick(z_value, 2.0 * z_limit)
        label_box = draw.textbbox((0, 0), label, font=FONT_SMALL)
        draw.text(
            (pixel_x - 0.5 * (label_box[2] - label_box[0]), bottom + 10),
            label,
            font=FONT_SMALL,
            fill=MUTED,
        )
    for index in range(5):
        fraction = index / 4.0
        pixel_y = bottom - fraction * (bottom - top)
        x_value = -x_limit + 2.0 * fraction * x_limit
        draw.line((left, pixel_y, right, pixel_y), fill=(255, 255, 255), width=1)
        label = _format_tick(x_value, 2.0 * x_limit)
        label_box = draw.textbbox((0, 0), label, font=FONT_SMALL)
        draw.text(
            (left - (label_box[2] - label_box[0]) - 12, pixel_y - 12),
            label,
            font=FONT_SMALL,
            fill=MUTED,
        )

    def map_transverse(value: float) -> float:
        return bottom - (value + x_limit) * (bottom - top) / (2.0 * x_limit)

    for boundary, label in (
        (parameters.radius_um, "x = +a"),
        (-parameters.radius_um, "x = -a"),
    ):
        pixel_y = map_transverse(boundary)
        draw.line((left, pixel_y, right, pixel_y), fill=INK, width=3)
        draw.text((left + 12, pixel_y + 5), label, font=FONT_SMALL, fill=INK)

    draw.rectangle(heat_box, outline=FRAME, width=2)
    draw.text(
        (left, top - 47),
        "|Psi_guided(x, z, 0)| / max",
        font=FONT_SUBTITLE,
        fill=INK,
    )
    z_label = "longitudinal position z (um)"
    z_box = draw.textbbox((0, 0), z_label, font=FONT_AXIS)
    draw.text(
        (
            0.5 * (left + right) - 0.5 * (z_box[2] - z_box[0]),
            bottom + 48,
        ),
        z_label,
        font=FONT_AXIS,
        fill=INK,
    )
    draw.text(
        (right - 230, top - 42),
        "transverse x (um)",
        font=FONT_AXIS,
        fill=INK,
    )

    color_left, color_right = 1100, 1130
    gradient_values = np.linspace(1.0, 0.0, bottom - top)[:, None]
    gradient = Image.fromarray(_heat_colors(gradient_values), mode="RGB").resize(
        (color_right - color_left, bottom - top)
    )
    image.paste(gradient, (color_left, top))
    draw.rectangle((color_left, top, color_right, bottom), outline=FRAME, width=2)
    draw.text((color_right + 8, top - 5), "1", font=FONT_SMALL, fill=INK)
    draw.text((color_right + 8, bottom - 24), "0", font=FONT_SMALL, fill=INK)

    map_z, map_amplitude = _draw_axes(
        draw,
        (1220, 230, 1510, 735),
        (-z_limit, z_limit),
        (0.0, 1.05),
        "z (um)",
        "|Psi| / max",
        "Axial cut",
        x_ticks=3,
        y_ticks=5,
    )
    _draw_line(
        draw,
        z_values,
        axial,
        map_z,
        map_amplitude,
        BLUE,
        width=5,
    )
    _draw_vertical_reference(
        draw,
        axial_length,
        map_z,
        230,
        735,
        "L_A",
    )

    _save(
        image,
        output_path,
        description=(
            "Normalized guided-photon amplitude magnitude in an x-z "
            "longitudinal slice at t=0, with core boundaries and on-axis cut."
        ),
    )


def _parameter_sets(
    baseline: WaveguideParameters,
) -> list[tuple[str, str, np.ndarray, Callable[[float], WaveguideParameters]]]:
    return [
        (
            "Core radius a",
            "a (um)",
            np.linspace(2.7, 6.0, 17),
            lambda value: WaveguideParameters(
                radius_um=float(value),
                n_core=baseline.n_core,
                n_clad=baseline.n_clad,
                wavelength_um=baseline.wavelength_um,
                source_sigma_um=baseline.source_sigma_um,
            ),
        ),
        (
            "Core index",
            "n_core",
            np.linspace(1.446, 1.456, 17),
            lambda value: WaveguideParameters(
                radius_um=baseline.radius_um,
                n_core=float(value),
                n_clad=baseline.n_clad,
                wavelength_um=baseline.wavelength_um,
                source_sigma_um=baseline.source_sigma_um,
            ),
        ),
        (
            "Cladding index",
            "n_clad",
            np.linspace(1.438, 1.448, 17),
            lambda value: WaveguideParameters(
                radius_um=baseline.radius_um,
                n_core=baseline.n_core,
                n_clad=float(value),
                wavelength_um=baseline.wavelength_um,
                source_sigma_um=baseline.source_sigma_um,
            ),
        ),
        (
            "Vacuum wavelength",
            "lambda0 (um)",
            np.linspace(1.25, 1.85, 17),
            lambda value: WaveguideParameters(
                radius_um=baseline.radius_um,
                n_core=baseline.n_core,
                n_clad=baseline.n_clad,
                wavelength_um=float(value),
                source_sigma_um=baseline.source_sigma_um,
            ),
        ),
    ]


def calculate_parameter_sweeps(
    baseline: WaveguideParameters,
) -> dict[str, dict[str, list[float] | str]]:
    results: dict[str, dict[str, list[float] | str]] = {}
    for title, label, values, builder in _parameter_sets(baseline):
        effective_indices: list[float] = []
        overlaps: list[float] = []
        for value in values:
            parameters = builder(float(value))
            mode = solve_lp01(parameters)
            photon = project_photon(parameters, mode)
            effective_indices.append(mode.n_eff)
            overlaps.append(photon.guided_probability)
        results[title] = {
            "x_label": label,
            "x": values.tolist(),
            "n_eff": effective_indices,
            "overlap_probability": overlaps,
        }
    return results


def make_sweep_figure(
    sweeps: dict[str, dict[str, list[float] | str]],
    quantity_key: str,
    y_label: str,
    title: str,
    output_path: Path,
) -> None:
    image, draw = _new_canvas(
        SWEEP_IMAGE_SIZE,
        title,
        "Each panel changes one parameter and holds the other baseline values fixed.",
    )
    panel_boxes = [
        (105, 210, 775, 550),
        (950, 210, 1620, 550),
        (105, 700, 775, 1040),
        (950, 700, 1620, 1040),
    ]
    colors = [BLUE, ORANGE, GREEN, RED]
    for (panel_title, sweep), box, color in zip(
        sweeps.items(), panel_boxes, colors
    ):
        x = np.asarray(sweep["x"], dtype=float)
        y = np.asarray(sweep[quantity_key], dtype=float)
        x_limits = _nice_limits(x, fraction=0.03)
        if quantity_key == "overlap_probability":
            span = max(float(np.ptp(y)), 0.01)
            y_limits = (max(0.0, float(np.min(y)) - 0.08 * span), 1.0)
        else:
            y_limits = _nice_limits(y, fraction=0.12)
        map_x, map_y = _draw_axes(
            draw,
            box,
            x_limits,
            y_limits,
            str(sweep["x_label"]),
            y_label,
            panel_title,
            x_ticks=5,
            y_ticks=5,
        )
        _draw_line(draw, x, y, map_x, map_y, color, width=5)
        for x_value, y_value in zip(map_x(x), map_y(y)):
            draw.ellipse(
                (
                    x_value - 4,
                    y_value - 4,
                    x_value + 4,
                    y_value + 4,
                ),
                fill=color,
            )
    _save(image, output_path)


def _serializable_results(
    parameters: WaveguideParameters,
    mode: ModeSolution,
    photon: PhotonProjection,
    sweeps: dict[str, dict[str, list[float] | str]],
) -> dict:
    return {
        "model": "weak-guidance scalar LP01",
        "parameters": asdict(parameters),
        "mode": {
            "V": mode.V,
            "u": mode.u,
            "w": mode.w,
            "beta_per_um": mode.beta_per_um,
            "n_eff": mode.n_eff,
            "root_residual": mode.root_residual,
            "normalization": mode.normalization,
        },
        "photon": {
            "coefficient_real": photon.coefficient_real,
            "coefficient_imag": photon.coefficient_imag,
            "coefficient_phase_rad": photon.coefficient_phase_rad,
            "guided_probability": photon.guided_probability,
            "radiation_or_unrepresented_probability": (
                photon.radiation_or_unrepresented_probability
            ),
            "source_normalization": photon.source_normalization,
            "group_index": photon.group_index,
            "axial_amplitude_length_um": photon.axial_amplitude_length_um,
            "relative_spectral_bandwidth": photon.relative_spectral_bandwidth,
        },
        "sweeps": sweeps,
    }


def default_output_directory() -> Path:
    note_root = Path(__file__).resolve().parents[3]
    return note_root / "assets" / "experiments" / "ch01" / "circular"


def generate_all(output_directory: Path) -> dict:
    output_directory.mkdir(parents=True, exist_ok=True)
    parameters = WaveguideParameters()
    mode = solve_lp01(parameters)
    photon = project_photon(parameters, mode)
    attach_wavepacket_metrics(parameters, photon)
    sweeps = calculate_parameter_sweeps(parameters)

    make_geometry_figure(parameters, output_directory / "1a_geometry.png")
    make_allowed_mode_figure(
        parameters, mode, output_directory / "1a_allowed_mode.png"
    )
    make_sweep_figure(
        sweeps,
        "n_eff",
        "n_eff",
        "Fundamental-mode effective-index sweeps",
        output_directory / "1a_mode_parameter_sweeps.png",
    )
    make_photon_projection_figure(
        parameters,
        mode,
        photon,
        output_directory / "1a_photon_projection.png",
    )
    make_spatial_amplitude_figure(
        parameters,
        mode,
        photon,
        output_directory / "1a_spatial_amplitude.png",
    )
    make_sweep_figure(
        sweeps,
        "overlap_probability",
        "|c_0|^2",
        "Prepared-photon overlap sweeps",
        output_directory / "1a_overlap_parameter_sweeps.png",
    )

    results = _serializable_results(parameters, mode, photon, sweeps)
    (output_directory / "1a_results.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate all scalar Experiment 1A figures and results."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=default_output_directory(),
        help="Directory for PNG figures and 1a_results.json.",
    )
    arguments = parser.parse_args()
    results = generate_all(arguments.output_dir.resolve())
    mode = results["mode"]
    photon = results["photon"]
    print(f"output_dir={arguments.output_dir.resolve()}")
    print(
        "mode: "
        f"V={mode['V']:.8f}, "
        f"u={mode['u']:.8f}, "
        f"w={mode['w']:.8f}, "
        f"n_eff={mode['n_eff']:.8f}"
    )
    print(
        "photon: "
        f"c0={photon['coefficient_real']:.8f}, "
        f"|c0|^2={photon['guided_probability']:.8f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
