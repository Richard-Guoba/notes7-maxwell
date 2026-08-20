from __future__ import annotations

import importlib

import numpy as np
import pytest


def _geometry_module():
    try:
        return importlib.import_module("experiments.maxwell_device.geometry")
    except ModuleNotFoundError:
        pytest.fail("experiments.maxwell_device.geometry is not implemented")


def test_quarter_annulus_has_tangent_endpoints_and_declared_radii():
    vertices = _geometry_module().quarter_annulus_vertices(
        radius=3.0, width=1.0, segments=32
    )

    assert vertices.shape == (66, 2)
    outer = vertices[:33]
    inner = vertices[33:]
    assert np.allclose(np.linalg.norm(outer, axis=1), 3.5)
    assert np.allclose(np.linalg.norm(inner, axis=1), 2.5)
    assert np.allclose(outer[0], [0.0, -3.5], atol=1e-12)
    assert np.allclose(outer[-1], [3.5, 0.0], atol=1e-12)
    assert np.allclose(inner[0], [2.5, 0.0], atol=1e-12)
    assert np.allclose(inner[-1], [0.0, -2.5], atol=1e-12)
