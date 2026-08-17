"""Real discontinuous 3D field conversion and portable export tests."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import meshio
import numpy as np
from PIL import Image
import pytest

from experiments.maxwell_solver.visualization import fields_3d
from experiments.maxwell_solver.visualization.fields_3d import (
    export_3d,
    to_discontinuous_field,
    validate_portable_export,
)


pytestmark = pytest.mark.maxwell_3d


_REQUIRED_PNGS = {
    "geometry.png",
    "mesh.png",
    "electric_field.png",
    "phase.png",
    "field_vectors.png",
    "field_isosurface.png",
    "convergence.png",
}


def _signed_tetra_volumes(points: np.ndarray, cells: np.ndarray) -> np.ndarray:
    vertices = points[cells]
    return np.linalg.det(
        np.stack(
            (
                vertices[:, 1] - vertices[:, 0],
                vertices[:, 2] - vertices[:, 0],
                vertices[:, 3] - vertices[:, 0],
            ),
            axis=2,
        )
    ) / 6.0


def test_portable_complex_arrays_have_exact_magnitude_and_phase() -> None:
    values = np.asarray(
        [
            [1.0 + 1.0j, -2.0j, -3.0 + 0.0j],
            [0.0 + 0.0j, 2.0 - 2.0j, 4.0j],
        ]
    )

    data = fields_3d._portable_point_data(values)

    reconstructed = data["E_real"] + 1j * data["E_imag"]
    assert np.array_equal(reconstructed, values)
    assert np.allclose(data["E_magnitude"], np.linalg.norm(values, axis=1))
    assert np.allclose(data["E_phase"], np.angle(values))
    assert float(data["E_real"].min()) < 0.0 < float(data["E_real"].max())
    assert float(data["E_imag"].min()) < 0.0 < float(data["E_imag"].max())


def test_vector_glyph_data_masks_noise_and_keeps_readable_unit_directions() -> None:
    vectors = np.asarray(
        [[0.0, 1.0, 0.0], [0.0, 0.04, 0.0], [3.0, 4.0, 0.0], [0.0, 0.0, 0.0]]
    )

    keep, directions, scales = fields_3d._vector_glyph_data(vectors)

    assert np.array_equal(keep, [True, False, True, False])
    assert np.allclose(np.linalg.norm(directions, axis=1), 1.0)
    assert np.all((0.0 < scales) & (scales <= 1.0))
    assert scales[1] == pytest.approx(1.0)


def test_tetrahedra_are_bounds_checked_and_oriented_positively() -> None:
    points = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    negatively_oriented = np.asarray([[0, 2, 1, 3]], dtype=np.int64)

    oriented = fields_3d._orient_tetrahedra(points, negatively_oriented)

    assert np.all(_signed_tetra_volumes(points, oriented) > 0.0)
    with pytest.raises(ValueError, match="bounds"):
        fields_3d._orient_tetrahedra(points, np.asarray([[0, 1, 2, 4]]))


@pytest.mark.filterwarnings("ignore:Setting the shape.*:DeprecationWarning")
def test_plot_grid_merges_exact_coordinates_and_averages_dg_values() -> None:
    first = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    second = np.asarray(
        [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]]
    )
    points = np.vstack((first, second))
    cells = np.asarray([[0, 1, 2, 3], [4, 5, 6, 7]], dtype=np.int64)
    values = np.vstack(
        (
            np.tile([0.0, 1.0 + 0.0j, 0.0], (4, 1)),
            np.tile([0.0, 3.0 + 0.0j, 0.0], (4, 1)),
        )
    )

    merged_points, merged_cells, merged_values = fields_3d._continuous_plot_arrays(
        points, cells, values
    )

    assert len(merged_points) == 5
    assert len(np.unique(merged_cells)) == 5
    shared = np.where(np.all(merged_points == [1.0, 0.0, 0.0], axis=1))[0][0]
    assert merged_values[shared, 1] == pytest.approx(2.0 + 0.0j)
    grid = fields_3d._pyvista_grid(merged_points, merged_cells)
    regions = np.asarray(grid.connectivity()["RegionId"])
    assert set(regions.tolist()) == {0}


def test_plot_grid_merges_cell_vertex_roundoff_deterministically() -> None:
    tetrahedron = np.asarray(
        [[0.0, 0.0, 0.0], [1.0e-3, 0.0, 0.0], [0.0, 1.0e-3, 0.0], [0.0, 0.0, 1.0e-3]]
    )
    points = np.vstack((tetrahedron, tetrahedron + 4.0e-16))
    cells = np.asarray([[0, 1, 2, 3], [4, 5, 6, 7]], dtype=np.int64)
    values = np.ones((8, 3), dtype=np.complex128)

    merged_points, merged_cells, _ = fields_3d._continuous_plot_arrays(
        points, cells, values
    )

    assert len(merged_points) == 4
    assert np.array_equal(merged_cells[0], merged_cells[1])


def test_independent_round_trip_rejects_inconsistent_derived_arrays(
    tmp_path: Path,
) -> None:
    points = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    cells = np.asarray([[0, 1, 2, 3]], dtype=np.int64)
    values = np.asarray(
        [[1.0 + 1.0j, 0.0, 0.0], [0.0, 2.0j, 0.0], [0.0, 0.0, 3.0], [1.0, 2.0, 3.0]]
    )
    path = tmp_path / "fields.xdmf"
    point_data = fields_3d._portable_point_data(values)
    point_data["E_magnitude"] = point_data["E_magnitude"] + 1.0
    meshio.write(
        path,
        meshio.Mesh(points=points, cells=[("tetra", cells)], point_data=point_data),
        file_format="xdmf",
        data_format="HDF",
    )

    with pytest.raises(ValueError, match="magnitude"):
        validate_portable_export(path)


def test_independent_round_trip_rejects_nonpositive_tetra_orientation(
    tmp_path: Path,
) -> None:
    points = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    cells = np.asarray([[0, 2, 1, 3]], dtype=np.int64)
    values = np.ones((4, 3), dtype=np.complex128)
    path = tmp_path / "fields.xdmf"
    meshio.write(
        path,
        meshio.Mesh(
            points=points,
            cells=[("tetra", cells)],
            point_data=fields_3d._portable_point_data(values),
        ),
        file_format="xdmf",
        data_format="HDF",
    )

    with pytest.raises(ValueError, match="orientation"):
        validate_portable_export(path)


def test_nedelec_field_is_converted_to_discontinuous_vector_space(
    fine_cavity_result,
) -> None:
    converted = to_discontinuous_field(fine_cavity_result)
    element = converted.function_space.element.basix_element

    assert fine_cavity_result.field.function_space.element.basix_element.family.name == "N1E"
    assert element.discontinuous
    assert converted.function_space.ufl_element().reference_value_shape == (3,)
    assert converted.function_space.dofmap.index_map_bs == 3
    assert np.all(np.isfinite(converted.x.array))


def test_3d_export_inventory_and_metadata(cavity_export) -> None:
    output, records = cavity_export
    by_name = {record.path.name: record for record in records}

    assert _REQUIRED_PNGS | {"fields.xdmf", "fields.h5", "field_metadata.json"} <= set(by_name)
    assert all(record.path.parent == output for record in records)
    assert by_name["fields.xdmf"].units == "mixed"
    assert by_name["fields.h5"].units == "mixed"
    assert by_name["phase.png"].units == "rad"
    assert by_name["field_vectors.png"].units == "normalized B-energy amplitude"


def test_pngs_are_readable_nonblank_and_physically_distinct(cavity_export) -> None:
    output, _ = cavity_export
    images: dict[str, np.ndarray] = {}
    for name in sorted(_REQUIRED_PNGS):
        path = output / name
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        with Image.open(path) as image:
            assert image.width >= 640
            assert image.height >= 480
            array = np.asarray(image.convert("RGB"), dtype=float)
        assert np.all(np.isfinite(array))
        assert float(array.std()) > 2.0
        images[name] = array
    signatures = {
        (round(float(array.mean()), 4), round(float(array.std()), 4))
        for array in images.values()
    }
    assert len(signatures) == len(_REQUIRED_PNGS)


def test_xdmf_companion_round_trips_in_independent_reader(cavity_export) -> None:
    output, _ = cavity_export
    summary = validate_portable_export(output / "fields.xdmf")
    independent = meshio.read(output / "fields.xdmf")
    tetrahedra = independent.get_cells_type("tetra")

    assert summary["cell_type"] == "tetra"
    assert summary["cell_count"] == len(tetrahedra)
    assert summary["point_count"] == len(independent.points)
    assert len(independent.points) == 4 * len(tetrahedra)
    assert len(np.unique(tetrahedra)) == len(independent.points)
    assert independent.point_data["E_real"].shape == (len(independent.points), 3)
    assert independent.point_data["E_imag"].shape == (len(independent.points), 3)
    assert independent.point_data["E_phase"].shape == (len(independent.points), 3)
    assert independent.point_data["E_magnitude"].shape == (len(independent.points),)
    assert all(np.all(np.isfinite(values)) for values in independent.point_data.values())
    complex_values = (
        independent.point_data["E_real"]
        + 1j * independent.point_data["E_imag"]
    )
    assert np.allclose(
        independent.point_data["E_magnitude"],
        np.linalg.norm(complex_values, axis=1),
    )
    assert np.allclose(independent.point_data["E_phase"], np.angle(complex_values))
    assert tetrahedra.min() >= 0
    assert tetrahedra.max() < len(independent.points)
    assert np.all(_signed_tetra_volumes(independent.points, tetrahedra) > 0.0)


def test_manifest_bound_field_metadata_declares_units_and_coherent_plot_topology(
    cavity_export,
) -> None:
    output, _ = cavity_export
    metadata = json.loads(
        (output / "field_metadata.json").read_text(encoding="utf-8")
    )

    assert metadata["container_units"] == "mixed"
    assert metadata["arrays"] == {
        "E_imag": {
            "physical_meaning": "imaginary Cartesian electric-field components",
            "units": "normalized B-energy amplitude",
        },
        "E_magnitude": {
            "physical_meaning": "Euclidean magnitude of the complex electric-field vector",
            "units": "normalized B-energy amplitude",
        },
        "E_phase": {
            "physical_meaning": "component-wise complex electric-field phase",
            "units": "rad",
        },
        "E_real": {
            "physical_meaning": "real Cartesian electric-field components",
            "units": "normalized B-energy amplitude",
        },
    }
    plot = metadata["plotting_only_continuous_grid"]
    assert plot["method"] == (
        "1e-15 m coordinate-key merge with deterministic arithmetic averaging of DG1 values"
    )
    assert plot["point_count"] * 3 < metadata["portable_dg1_grid"]["point_count"]
    assert plot["connected_components"] == 1
    assert plot["te101_absolute_correlation"] > 0.95
    assert plot["signed_component_ranges"]["y"][0] < plot["signed_component_ranges"]["y"][1]
    contour = metadata["isosurface"]
    assert contour["rendered_connected_components"] == 1
    assert contour["raw_connected_components"] <= 8
    assert contour["dominant_cell_fraction"] >= 0.9


def test_partial_or_corrupted_xdmf_companion_is_rejected(
    tmp_path: Path, cavity_export
) -> None:
    output, _ = cavity_export
    copied_xdmf = tmp_path / "fields.xdmf"
    shutil.copy2(output / "fields.xdmf", copied_xdmf)

    with pytest.raises(ValueError, match="companion"):
        validate_portable_export(copied_xdmf)


def test_corrupted_xdmf_companion_is_rejected(tmp_path: Path, cavity_export) -> None:
    output, _ = cavity_export
    copied_xdmf = tmp_path / "fields.xdmf"
    copied_h5 = tmp_path / "fields.h5"
    shutil.copy2(output / "fields.xdmf", copied_xdmf)
    copied_h5.write_bytes(b"not an HDF5 companion")

    with pytest.raises(ValueError, match="round-trip"):
        validate_portable_export(copied_xdmf)


def test_export_refuses_overwrite_before_writing_anything(
    tmp_path: Path, fine_cavity_result, converged_cavity
) -> None:
    output = tmp_path / "output"
    output.mkdir()
    sentinel = output / "geometry.png"
    sentinel.write_bytes(b"keep")

    with pytest.raises(FileExistsError, match="overwrite"):
        export_3d(
            fine_cavity_result,
            output,
            convergence=converged_cavity,
            trusted_root=tmp_path,
        )

    assert list(output.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"keep"


def test_export_refuses_linked_output_directory(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(target, target_is_directory=True)

    with pytest.raises(ValueError, match="contains a link"):
        export_3d(None, linked, trusted_root=tmp_path)

    assert not list(target.iterdir())


def test_export_rejects_linked_ancestor_and_mnt_before_touching_result(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target"
    output = target / "output"
    output.mkdir(parents=True)
    linked = tmp_path / "linked"
    linked.symlink_to(target, target_is_directory=True)

    with pytest.raises(ValueError, match="link"):
        export_3d(None, linked / "output", trusted_root=tmp_path)
    with pytest.raises(ValueError, match="/mnt"):
        export_3d(None, Path("/mnt/task14-output"))

    assert not list(output.iterdir())


def test_nth_hard_link_failure_rolls_back_every_committed_artifact(
    tmp_path: Path, monkeypatch
) -> None:
    staging = tmp_path / "staging"
    output = tmp_path / "output"
    staging.mkdir()
    output.mkdir()
    for name in fields_3d._INVENTORY:
        (staging / name).write_bytes(name.encode("utf-8"))
    real_link = os.link
    attempts = 0

    def fail_third_link(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 3:
            raise OSError("injected third hard-link failure")
        return real_link(*args, **kwargs)

    monkeypatch.setattr(fields_3d.os, "link", fail_third_link)

    with pytest.raises(OSError, match="third hard-link"):
        fields_3d._commit_inventory(staging, output, trusted_root=tmp_path)

    assert not list(output.iterdir())


def test_inventory_commit_cannot_escape_after_output_ancestor_swap(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver.artifacts import path_safety

    staging = tmp_path / "staging"
    staging.mkdir()
    for name in fields_3d._INVENTORY:
        (staging / name).write_bytes(name.encode("utf-8"))
    safe = tmp_path / "safe"
    output = safe / "output"
    output.mkdir(parents=True)
    escape = tmp_path / "escape"
    (escape / "output").mkdir(parents=True)
    displaced = tmp_path / "displaced"
    real_open = path_safety.open_owned_directory
    swapped = False

    def swap_after_open(path, *args, **kwargs):
        nonlocal swapped
        owned = real_open(path, *args, **kwargs)
        if Path(path) == output and not swapped:
            swapped = True
            safe.rename(displaced)
            safe.symlink_to(escape, target_is_directory=True)
        return owned

    monkeypatch.setattr(fields_3d, "open_owned_directory", swap_after_open)

    fields_3d._commit_inventory(
        staging,
        output,
        trusted_root=tmp_path,
    )

    assert {path.name for path in (displaced / "output").iterdir()} == set(
        fields_3d._INVENTORY
    )
    assert not list((escape / "output").iterdir())


def test_renderer_failure_cleans_staging_and_leaves_no_partial_inventory(
    tmp_path: Path, monkeypatch, fine_cavity_result, converged_cavity
) -> None:
    output = tmp_path / "output"
    output.mkdir()

    def fail_after_one_image(*args, **kwargs):
        staging = args[1]
        (staging / "geometry.png").write_bytes(b"partial")
        raise RuntimeError("injected renderer failure")

    monkeypatch.setattr(fields_3d, "_render_images", fail_after_one_image)

    with pytest.raises(RuntimeError, match="injected renderer failure"):
        export_3d(
            fine_cavity_result,
            output,
            convergence=converged_cavity,
            trusted_root=tmp_path,
        )

    assert not list(output.iterdir())


def test_portable_writer_failure_cleans_staging_and_leaves_no_partial_inventory(
    tmp_path: Path, monkeypatch, fine_cavity_result, converged_cavity
) -> None:
    output = tmp_path / "output"
    output.mkdir()

    def fail_portable_writer(*args, **kwargs):
        args[0].write_text("partial", encoding="utf-8")
        raise RuntimeError("injected portable writer failure")

    monkeypatch.setattr(fields_3d, "_write_portable_field", fail_portable_writer)

    with pytest.raises(RuntimeError, match="injected portable writer failure"):
        export_3d(
            fine_cavity_result,
            output,
            convergence=converged_cavity,
            trusted_root=tmp_path,
        )

    assert not list(output.iterdir())
