from __future__ import annotations

from dataclasses import replace
from math import erf, sqrt
import unittest

import numpy as np
from scipy.constants import physical_constants

from experiments.common.photon_sources import (
    normalize_forward_power,
    slab_gaussian,
    vector_gaussian,
)


Z0 = physical_constants["characteristic impedance of vacuum"][0]


class PhotonSourceTest(unittest.TestCase):
    def test_slab_gaussian_is_even_at_zero_offset_and_retains_phase(self):
        x = np.array([-0.30, 0.30])
        values = slab_gaussian(x, sigma_um=0.40, offset_um=0.0, phase_rad=0.37)

        self.assertAlmostEqual(values[0], values[1])
        self.assertAlmostEqual(
            slab_gaussian(np.array([0.0]), sigma_um=0.40, offset_um=0.0, phase_rad=0.37)[0],
            np.exp(1j * 0.37),
        )

    def test_vector_source_preserves_two_dimensional_jones_polarization(self):
        source = vector_gaussian(
            sigma_x_um=0.45,
            sigma_y_um=0.30,
            offset_um=(0.10, -0.05),
            jones=(1.0 + 0.0j, 0.0 + 1.0j),
            phase_rad=0.20,
            background_index=1.44,
            integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
        )
        field = source.electric_xy(np.array([[0.10], [-0.05]]))

        self.assertEqual(field.shape, (2, 1))
        self.assertAlmostEqual(field[1, 0] / field[0, 0], 1j)

    def test_magnetic_field_obeys_forward_silica_impedance_relation(self):
        source = vector_gaussian(
            sigma_x_um=0.45,
            sigma_y_um=0.30,
            offset_um=(0.0, 0.0),
            jones=(1.0 + 0.0j, 0.25 - 0.5j),
            phase_rad=0.20,
            background_index=1.44,
            integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
        )
        coordinates = np.array([[0.15, -0.10], [0.20, 0.05]])
        electric = source.electric_xy(coordinates)
        magnetic = source.magnetic_xy(coordinates)

        np.testing.assert_allclose(magnetic[0], -(1.44 / Z0) * electric[1])
        np.testing.assert_allclose(magnetic[1], (1.44 / Z0) * electric[0])

    def test_finite_bound_forward_power_is_positive_and_normalizes_to_one_watt(self):
        source = vector_gaussian(
            sigma_x_um=0.45,
            sigma_y_um=0.30,
            offset_um=(0.10, -0.05),
            jones=(1.0 + 0.0j, 0.25 - 0.5j),
            phase_rad=0.20,
            background_index=1.44,
            integration_bounds_um=(-1.5, 1.5, -1.0, 1.0),
        )
        normalized = normalize_forward_power(source)

        self.assertGreater(source.power_w.real, 0.0)
        self.assertLess(abs(normalized.power_w - 1.0), 1e-12)

    def test_normalization_recomputes_power_when_cached_metadata_is_stale(self):
        source = vector_gaussian(
            sigma_x_um=0.45,
            sigma_y_um=0.30,
            offset_um=(0.10, -0.05),
            jones=(1.0 + 0.0j, 0.25 - 0.5j),
            phase_rad=0.20,
            background_index=1.44,
            integration_bounds_um=(-1.5, 1.5, -1.0, 1.0),
        )
        stale = replace(source, electric_scale=2.5 - 0.5j)
        normalized = normalize_forward_power(stale)

        xmin, xmax, ymin, ymax = normalized.integration_bounds_um
        integral_x = sqrt(np.pi) * normalized.sigma_x_um / 2 * (
            erf((xmax - normalized.offset_um[0]) / normalized.sigma_x_um)
            - erf((xmin - normalized.offset_um[0]) / normalized.sigma_x_um)
        )
        integral_y = sqrt(np.pi) * normalized.sigma_y_um / 2 * (
            erf((ymax - normalized.offset_um[1]) / normalized.sigma_y_um)
            - erf((ymin - normalized.offset_um[1]) / normalized.sigma_y_um)
        )
        independently_derived_power = (
            normalized.background_index
            / (2 * Z0)
            * sum(abs(component) ** 2 for component in normalized.jones)
            * abs(normalized.electric_scale) ** 2
            * integral_x
            * integral_y
            * 1e-12
        )
        self.assertLess(abs(independently_derived_power - 1.0), 1e-12)
        self.assertLess(abs(normalized.power_w - independently_derived_power), 1e-12)

    def test_zero_jones_vector_is_rejected(self):
        with self.assertRaises(ValueError):
            vector_gaussian(
                sigma_x_um=0.45,
                sigma_y_um=0.30,
                offset_um=(0.0, 0.0),
                jones=(0.0j, 0.0j),
                phase_rad=0.0,
                background_index=1.44,
                integration_bounds_um=(-2.0, 2.0, -2.0, 2.0),
            )


if __name__ == "__main__":
    unittest.main()
