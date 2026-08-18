"""Complex-field plot inventory tests for common 2D rendering."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from experiments.maxwell_solver.model import BackendResult


def _synthetic_result() -> BackendResult:
    x = np.linspace(-2.0, 2.0, 41)
    y = np.linspace(-2.0, 2.0, 41)
    xx, yy = np.meshgrid(x, y, indexing="xy")
    envelope = np.exp(-((xx / 0.7) ** 2 + (yy / 0.45) ** 2))
    phase = np.exp(1j * (0.8 * xx - 0.3 * yy))
    ex = envelope * phase
    ey = 0.35j * envelope * phase
    ez = 0.08 * envelope * phase
    hx = -0.25 * ey
    hy = 0.25 * ex
    hz = 0.04j * envelope * phase
    intensity = np.abs(ex) ** 2 + np.abs(ey) ** 2 + np.abs(ez) ** 2
    poynting = 0.5 * np.real(ex * np.conjugate(hy) - ey * np.conjugate(hx))
    points = np.column_stack((xx.reshape(-1), yy.reshape(-1)))
    triangles = []
    width = len(x)
    for row in range(width - 1):
        for column in range(width - 1):
            lower = row * width + column
            triangles.append((lower, lower + 1, lower + width))
            triangles.append((lower + 1, lower + width + 1, lower + width))
    return BackendResult(
        case_id="synthetic_1c",
        analysis_type="waveguide_mode_2d",
        backend_name="femwell-2d",
        metrics={
            "mesh_neff_drift": 2e-4,
            "domain_neff_drift": 4e-5,
            "tracked_overlap": 0.99,
            "overlap_amplitude": 0.8,
            "guided_probability": 0.64,
        },
        arrays={
            "x_um": x.astype(complex),
            "y_um": y.astype(complex),
            "principal_Ex": ex,
            "principal_Ey": ey,
            "principal_Ez": ez,
            "principal_Hx": hx,
            "principal_Hy": hy,
            "principal_Hz": hz,
            "electric_intensity": intensity.astype(complex),
            "poynting_z": poynting.astype(complex),
            "source_Ex": envelope.astype(complex),
            "source_Ey": np.zeros_like(envelope, dtype=complex),
            "mesh_points_um": points,
            "mesh_triangles": np.asarray(triangles, dtype=int),
        },
        metadata={
            "geometry_outlines": [
                {
                    "label": "core",
                    "x_um": [-0.33, 0.33, 0.33, -0.33, -0.33],
                    "y_um": [-0.15, -0.15, 0.15, 0.15, -0.15],
                }
            ],
            "acceptance_limits": {
                "mesh_neff_drift": {"operator": "lt", "limit": 1e-3},
                "domain_neff_drift": {"operator": "lt", "limit": 1e-3},
                "tracked_overlap": {"operator": "ge", "limit": 0.8},
            },
        },
    )


def test_2d_plot_inventory_contains_signed_and_phase_sensitive_views(tmp_path):
    from experiments.maxwell_solver.visualization.fields_2d import render_2d

    records = render_2d(_synthetic_result(), tmp_path)
    names = {item.path.name for item in records}

    assert {
        "geometry.png",
        "mesh.png",
        "electric_field.png",
        "magnetic_field.png",
        "intensity.png",
        "phase.png",
        "poynting_vector.png",
        "source_projection.png",
        "convergence.png",
    } <= names
    for record in records:
        assert record.path.parent == tmp_path
        assert record.path.stat().st_size > 5_000
        assert record.physical_meaning
        assert record.units
        with Image.open(record.path) as image:
            image.verify()


def test_renderer_refuses_to_overwrite_existing_plot(tmp_path):
    from experiments.maxwell_solver.visualization.fields_2d import render_2d

    (tmp_path / "phase.png").write_bytes(b"existing")

    try:
        render_2d(_synthetic_result(), tmp_path)
    except FileExistsError as error:
        assert Path(error.filename or "phase.png").name == "phase.png" or "phase.png" in str(error)
    else:
        raise AssertionError("renderer overwrote an existing artifact")


def test_renderer_derives_poynting_flux_when_archive_does_not_store_it(tmp_path):
    from experiments.maxwell_solver.visualization.fields_2d import render_2d

    result = _synthetic_result()
    arrays = dict(result.arrays)
    arrays.pop("poynting_z")

    records = render_2d(replace(result, arrays=arrays), tmp_path)

    poynting = next(item.path for item in records if item.path.name == "poynting_vector.png")
    assert poynting.stat().st_size > 5_000


def test_source_projection_figure_contains_channel_values():
    import matplotlib.pyplot as plt

    from experiments.maxwell_solver.visualization.fields_2d import _source_figure

    result = _synthetic_result()
    metrics = dict(result.metrics)
    metrics.update(overlap_amplitude=0.8, guided_probability=0.64)
    figure = _source_figure(
        replace(result, metrics=metrics), (-2.0, 2.0, -2.0, 2.0)
    )
    try:
        heights = [patch.get_height() for patch in figure.axes[2].patches]
        np.testing.assert_allclose(heights, [0.8, 0.64, 0.36])
    finally:
        plt.close(figure)


def test_owned_renderer_remains_bound_during_output_root_swap(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.artifacts.path_safety import open_owned_directory
    from experiments.maxwell_solver.visualization import owned_2d

    output = tmp_path / "output"
    output.mkdir()
    preserved = tmp_path / "preserved-output"
    replacement = output
    real_figures = owned_2d._figures
    swapped = False

    def swapping_figures(result):
        factories = dict(real_figures(result))
        name = next(iter(factories))
        real_factory = factories[name]

        def swap_then_render():
            nonlocal swapped
            output.rename(preserved)
            replacement.mkdir()
            swapped = True
            return real_factory()

        factories[name] = swap_then_render
        return factories

    monkeypatch.setattr(owned_2d, "_figures", swapping_figures)
    with open_owned_directory(
        output, trusted_root=tmp_path, label="test render output"
    ) as owned:
        records = owned_2d.render_2d_owned(_synthetic_result(), owned)

    assert swapped
    assert tuple(replacement.iterdir()) == ()
    assert {record.path.name for record in records} == {
        path.name for path in preserved.iterdir()
    }


def test_convergence_figure_normalizes_mixed_scale_acceptance_metrics():
    import matplotlib.pyplot as plt

    from experiments.maxwell_solver.visualization.fields_2d import (
        _convergence_figure,
    )

    result = _synthetic_result()
    figure = _convergence_figure(result)
    try:
        axis = figure.axes[0]
        heights = [patch.get_height() for patch in axis.patches]
        np.testing.assert_allclose(heights, [0.2, 0.04, 0.8 / 0.99], rtol=1e-9)
        assert axis.get_ylabel() == "observed / acceptance boundary"
        assert len(axis.lines) == 1
        np.testing.assert_allclose(axis.lines[0].get_ydata(), [1.0, 1.0])
    finally:
        plt.close(figure)


def test_source_projection_rejects_missing_explicit_source_fields():
    from experiments.maxwell_solver.visualization.fields_2d import _source_figure

    result = _synthetic_result()
    arrays = dict(result.arrays)
    arrays.pop("source_Ex")
    arrays.pop("source_Ey")

    with pytest.raises(ValueError, match="source"):
        _source_figure(replace(result, arrays=arrays), (-2.0, 2.0, -2.0, 2.0))


def test_source_projection_rejects_localized_fields_for_a_single_guide_case():
    from experiments.maxwell_solver.visualization.fields_2d import _source_figure

    result = _synthetic_result()
    arrays = dict(result.arrays)
    arrays.pop("source_Ex")
    arrays.pop("source_Ey")
    arrays["localized_A_Ex"] = 0.25 * arrays["principal_Ex"]
    arrays["localized_A_Ey"] = 0.25 * arrays["principal_Ey"]

    with pytest.raises(ValueError, match="source"):
        _source_figure(replace(result, arrays=arrays), (-2.0, 2.0, -2.0, 2.0))


@pytest.mark.parametrize(
    ("metrics", "match"),
    [
        ({"guided_probability": 0.64}, "overlap_amplitude"),
        ({"overlap_amplitude": 0.8}, "guided_probability"),
        ({"overlap_amplitude": 1.01, "guided_probability": 0.64}, "overlap"),
        ({"overlap_amplitude": 0.8, "guided_probability": 1.01}, "probability"),
    ],
)
def test_source_projection_rejects_missing_or_out_of_range_channels(metrics, match):
    from experiments.maxwell_solver.visualization.fields_2d import _source_figure

    result = _synthetic_result()
    with pytest.raises(ValueError, match=match):
        _source_figure(
            replace(result, metrics=metrics), (-2.0, 2.0, -2.0, 2.0)
        )


def test_source_projection_uses_localized_a_for_the_two_guide_launch_state():
    import matplotlib.pyplot as plt

    from experiments.maxwell_solver.visualization.fields_2d import _source_figure

    result = _synthetic_result()
    arrays = dict(result.arrays)
    arrays.pop("source_Ex")
    arrays.pop("source_Ey")
    arrays["localized_A_Ex"] = 0.25 * arrays["principal_Ex"]
    arrays["localized_A_Ey"] = 0.25 * arrays["principal_Ey"]
    two_guide = replace(
        result,
        case_id="2a_uniform_pair",
        analysis_type="coupled_waveguide_mode_2d",
        arrays=arrays,
    )

    figure = _source_figure(two_guide, (-2.0, 2.0, -2.0, 2.0))
    try:
        np.testing.assert_allclose(
            figure.axes[0].images[0].get_array(),
            np.abs(arrays["localized_A_Ex"]) ** 2
            + np.abs(arrays["localized_A_Ey"]) ** 2,
        )
    finally:
        plt.close(figure)
