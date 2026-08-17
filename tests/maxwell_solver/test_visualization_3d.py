"""Real discontinuous 3D field conversion and portable export tests."""

from __future__ import annotations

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

    assert _REQUIRED_PNGS | {"fields.xdmf", "fields.h5"} <= set(by_name)
    assert all(record.path.parent == output for record in records)
    assert by_name["fields.xdmf"].units == "normalized B-energy amplitude"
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
        export_3d(fine_cavity_result, output, convergence=converged_cavity)

    assert list(output.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"keep"


def test_export_refuses_linked_output_directory(
    tmp_path: Path, fine_cavity_result, converged_cavity
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(target, target_is_directory=True)

    with pytest.raises(ValueError, match="regular directory"):
        export_3d(fine_cavity_result, linked, convergence=converged_cavity)

    assert not list(target.iterdir())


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
        export_3d(fine_cavity_result, output, convergence=converged_cavity)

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
        export_3d(fine_cavity_result, output, convergence=converged_cavity)

    assert not list(output.iterdir())
