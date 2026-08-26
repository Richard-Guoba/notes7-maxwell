from __future__ import annotations

import importlib
import math

import pytest


def _geometry_import():
    return importlib.import_module("experiments.maxwell_device.geometry_import")


@pytest.fixture
def gds_layout(tmp_path):
    import gdstk

    path = tmp_path / "fixture.gds"
    library = gdstk.Library()
    top = library.new_cell("TOP")
    top.add(gdstk.rectangle((1, 2), (3, 4), layer=1, datatype=2))
    top.add(gdstk.Polygon(((10, 0), (11, 0), (10, 1)), layer=1, datatype=7))
    top.add(gdstk.rectangle((-2, -1), (-1, 1), layer=9, datatype=2))
    library.new_cell("EMPTY")
    library.write_gds(path)
    return path


def test_import_gds_selects_cell_filters_layer_datatype_and_scales(gds_layout):
    importer = _geometry_import()

    selected = importer.import_gds_polygons(
        gds_layout, cell_name="TOP", layer=1, datatype=2, scale=2
    )
    layer_only = importer.import_gds_polygons(
        gds_layout, cell_name="TOP", layer=1
    )
    datatype_only = importer.import_gds_polygons(
        gds_layout, cell_name="TOP", datatype=2
    )

    assert len(selected) == 1
    assert selected[0].name == "TOP_0000"
    assert selected[0].vertices == (
        (2.0, 4.0),
        (6.0, 4.0),
        (6.0, 8.0),
        (2.0, 8.0),
    )
    assert [polygon.name for polygon in layer_only] == ["TOP_0000", "TOP_0001"]
    assert [polygon.name for polygon in datatype_only] == ["TOP_0000", "TOP_0001"]
    assert {polygon.vertices[0] for polygon in layer_only} == {
        (1.0, 2.0),
        (10.0, 0.0),
    }
    assert {polygon.vertices[0] for polygon in datatype_only} == {
        (-2.0, -1.0),
        (1.0, 2.0),
    }


def test_import_gds_reports_missing_file_cell_and_no_matching_polygons(
    gds_layout, tmp_path
):
    importer = _geometry_import()

    with pytest.raises(FileNotFoundError, match="GDS file does not exist"):
        importer.import_gds_polygons(tmp_path / "missing.gds", cell_name="TOP")
    with pytest.raises(ValueError, match="GDS cell 'MISSING' was not found"):
        importer.import_gds_polygons(gds_layout, cell_name="MISSING")
    with pytest.raises(ValueError, match="contains no matching polygons"):
        importer.import_gds_polygons(gds_layout, cell_name="EMPTY")
    with pytest.raises(ValueError, match="contains no matching polygons"):
        importer.import_gds_polygons(
            gds_layout, cell_name="TOP", layer=123, datatype=456
        )


@pytest.mark.parametrize("scale", [0, -1, math.nan, math.inf])
def test_import_gds_rejects_nonpositive_or_nonfinite_scale(gds_layout, scale):
    with pytest.raises(ValueError, match="scale must be positive and finite"):
        _geometry_import().import_gds_polygons(
            gds_layout, cell_name="TOP", scale=scale
        )


@pytest.mark.parametrize("filters", [{"layer": -1}, {"datatype": -1}, {"layer": 1.5}])
def test_import_gds_rejects_invalid_filters(gds_layout, filters):
    with pytest.raises(ValueError, match="nonnegative integer"):
        _geometry_import().import_gds_polygons(
            gds_layout, cell_name="TOP", **filters
        )
