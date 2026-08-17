"""Reopen and independently validate the four accepted production experiments."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import unittest

import meshio
import numpy as np
from PIL import Image

from experiments.common.experiment_artifacts import (
    canonical_scientific_parameter_hash,
    validate_artifact_inventory,
)


NOTES_ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
ASSETS_ROOT = NOTES_ROOT / "assets" / "experiments"

STAGES = (
    "### Stage 1 — Present the complete equation and conditions",
    "### Stage 2 — Solve and calculate the allowed modes",
    "### Stage 3 — Define the photon and calculate its amplitudes",
    "### Stage 4 — Generate the required pictures",
    "### Stage 5 — Study parameters and determine function",
)

CASES = {
    "1B": {
        "source": "ch01_single_waveguide/slab",
        "asset": "ch01/slab",
        "prefix": "1b",
        "input_sha": "fd23bb77710f0e856b7e57362275ca7b3d1648e7b276a14f96b35ddbe8435bf5",
        "baseline_sha": "5bf0cfbbdc4ed5ff57c221ce8cbf7c687df5ec72a050d9b21d42954075828a7a",
        "inventory": (
            "1b_geometry.png",
            "1b_allowed_modes.png",
            "1b_photon_projection.png",
            "1b_spatial_amplitude.png",
            "1b_parameter_sweeps.png",
            "1b_convergence.png",
            "1b_results.json",
            "1b_fields.npz",
        ),
        "mesh_groups": None,
        "notes_heading": "## 1.3 Experiment 1B — symmetric slab validation",
        "next_notes_heading": "## 1.4 Experiment 1C — rectangular dielectric waveguide",
    },
    "1C": {
        "source": "ch01_single_waveguide/rectangular",
        "asset": "ch01/rectangular",
        "prefix": "1c",
        "input_sha": "3e2fc8483d7919fb7cb9617e743b3f55fc6d0b9f656d5416db68cf842ce2dc10",
        "baseline_sha": "3e2fc8483d7919fb7cb9617e743b3f55fc6d0b9f656d5416db68cf842ce2dc10",
        "inventory": (
            "1c_geometry.png",
            "1c_mode_components.png",
            "1c_intensity_poynting.png",
            "1c_photon_projection.png",
            "1c_parameter_sweeps.png",
            "1c_convergence.png",
            "1c_results.json",
            "1c_fields.npz",
            "1c_mesh.msh",
        ),
        "mesh_groups": {"core", "cladding", "core___cladding"},
        "notes_heading": "## 1.4 Experiment 1C — rectangular dielectric waveguide",
        "next_notes_heading": "## 1.5 Experiment 1D — triangular dielectric waveguide",
    },
    "1D": {
        "source": "ch01_single_waveguide/triangular",
        "asset": "ch01/triangular",
        "prefix": "1d",
        "input_sha": "7ab5802aab680764be5775bbd648f8c244cf62b41e49334fadcfe961109f4014",
        "baseline_sha": "7ab5802aab680764be5775bbd648f8c244cf62b41e49334fadcfe961109f4014",
        "inventory": (
            "1d_geometry.png",
            "1d_mode_components.png",
            "1d_intensity_poynting.png",
            "1d_photon_projection.png",
            "1d_corner_parameter_sweeps.png",
            "1d_convergence.png",
            "1d_results.json",
            "1d_fields.npz",
            "1d_mesh.msh",
        ),
        "mesh_groups": {"core", "cladding", "core___cladding"},
        "notes_heading": "## 1.5 Experiment 1D — triangular dielectric waveguide",
        "next_notes_heading": "## 1.6 One-waveguide comparison",
    },
    "2A": {
        "source": "ch02_two_waveguides/uniform_pair",
        "asset": "ch02/uniform_pair",
        "prefix": "2a",
        "input_sha": "553ac3f3edd16a5521bd444b361cca6ceed46878184f5bc730e010e437a48cff",
        "baseline_sha": "553ac3f3edd16a5521bd444b361cca6ceed46878184f5bc730e010e437a48cff",
        "inventory": (
            "2a_geometry.png",
            "2a_global_supermodes.png",
            "2a_localized_basis.png",
            "2a_transfer.png",
            "2a_gap_wavelength_sweeps.png",
            "2a_convergence.png",
            "2a_results.json",
            "2a_fields.npz",
            "2a_mesh.msh",
        ),
        "mesh_groups": {
            "core_a",
            "core_b",
            "cladding",
            "core_a___cladding",
            "core_b___cladding",
        },
        "notes_heading": "## 2.1 Experiment 2A — uniform pair of straight waveguides",
        "next_notes_heading": "## 2.2 Experiment 2B — finite straight directional coupler",
    },
}

EXPECTED_ARTIFACT_FILES = {
    "1B": {
        "1b_allowed_modes.png": (47267, "765434b635fd9c3681ad0c2034fe72040a196a13d9ecf172dc8e42b0882f9447"),
        "1b_convergence.png": (38695, "7c8cab29fc011c574dc8268cf9ddf09989e0e910d411d0b4c83669944319aaab"),
        "1b_fields.npz": (674254, "afa85532e8b656a773247829ed8f1316f712fa12120cb977335efa039e6865b0"),
        "1b_geometry.png": (23605, "d561432022a380fb74d52c38d984046398ad204cdefd479a2559a2e89e12b915"),
        "1b_parameter_sweeps.png": (94432, "9a4f8f2311ebf44da34a36ba10f0c84f88bccde40c49fa88ede7fd1762253e9d"),
        "1b_photon_projection.png": (56601, "22d56238f90087d1b604f996844d74dcd64562a5ec4425142a12e7b5c2a2abd6"),
        "1b_results.json": (36254, "8557bb81a1f4f8038c3b93be5e0d704b52eccf805ab6ef2c2e9750306f86ac81"),
        "1b_spatial_amplitude.png": (60069, "9d76d728c7c5b8c614b9c218e328aa2d550ece24bf0738d5e17e93e51415a963"),
    },
    "1C": {
        "1c_convergence.png": (65432, "4dc7efa97ba527d64e80c54113f8794324a73ba10fa842ada21ce5a61aa7ffc2"),
        "1c_fields.npz": (1062882, "6a7def0c45a50f3e17ed304bd7f6599174274760db12e8376d36c439159e7645"),
        "1c_geometry.png": (33148, "ed007a4b49765e229a3b24d3d00e9d433b91098fa8a766c0f6f526c7a3877832"),
        "1c_intensity_poynting.png": (51606, "67766253825589d0f21ea100c5a5699d6368db0f9745dfaa6620199cd4a0733b"),
        "1c_mesh.msh": (325965, "edaad5198b2846413d36c0adc202b1db3f58ef8eaa895838bdef2b024c511012"),
        "1c_mode_components.png": (192744, "c97046a9f92a393316bff819a84872820948bf51f72d0fc5c61faeedc489a5da"),
        "1c_parameter_sweeps.png": (102639, "b8c301743dfef650b0454046c1ce19552dc34c5d746c7b37bc284a5429a4b447"),
        "1c_photon_projection.png": (55968, "b2213f49ec968c917cdc142c2f10037bfc45f590a6c1b4466172eab26633d373"),
        "1c_results.json": (28385, "eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11"),
    },
    "1D": {
        "1d_convergence.png": (67258, "ea6bfd1b35f6f5e3a628518fed323ab3c05d99255d02b55719fc82fc83931fd9"),
        "1d_corner_parameter_sweeps.png": (90058, "5c365d7b497af429069a96d4ea4236eff2d91170e354909f87e9eacc4086ff43"),
        "1d_fields.npz": (1276358, "75a1d5ea72f67b1371af98d78d2f5570f0cb4ca037ea687d503173c2785455b8"),
        "1d_geometry.png": (33545, "58ee65bda5c8651e8e958286a5d6d284bd599c36d41259d78917cf0c48e3a2ea"),
        "1d_intensity_poynting.png": (51467, "fbc73c589ead63a7e210465b852108720e8d9304b87e2d206692012863a6c8b2"),
        "1d_mesh.msh": (180483, "11b2000f09c4a78c07e427b768d9e0a9cc60a9d834291695f90b2430d7946a4e"),
        "1d_mode_components.png": (143805, "88a46cb0d5584178477025d8b2427bc2107f852d165a1971d51dfb2b434a5539"),
        "1d_photon_projection.png": (52719, "9235db123d4e050741f3ca5dc1ea0f2e4d38973264ac4b80373d737cceb6fccf"),
        "1d_results.json": (44393, "f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01"),
    },
    "2A": {
        "2a_convergence.png": (110926, "a2293c876c4d0a23af414e498c6d1198e2768c5de521a2231de5fc5c360feb19"),
        "2a_fields.npz": (2573678, "5be52b222f62db9302bb52df9f43155d6761438c65d1fe8c25927f2b901d4774"),
        "2a_gap_wavelength_sweeps.png": (64410, "92230d2306eb1dfd9d93605e4a05a79d0f0e478e4ccdf6425a9307d131fd196c"),
        "2a_geometry.png": (31002, "153d0913384a363687ec8de67d1d73b7c7d092fc16843dec33670a96e5902ef7"),
        "2a_global_supermodes.png": (195612, "b927350592054aefd43c48902227c00fd2835598bda67e84535e8a06c14b431b"),
        "2a_localized_basis.png": (197613, "1028a94181cd98818384f4940abd98849e14641d526b10f43e14433d4c5cc328"),
        "2a_mesh.msh": (274460, "fa1b1608f79eddb4fc65165b8816fb783d2ee4616776506bb540043be6ef8699"),
        "2a_results.json": (132159, "b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66"),
        "2a_transfer.png": (53359, "08a05d84922102922ecf5262d98c47d5b938af344b53c552c6b959a765e0e109"),
    },
}

EXPECTED_CONVERGENCE_PUBLICATIONS = {
    "1C": {
        "description": "Experiment 1C convergence — dimensionless delta n_eff with strict mesh/domain/order thresholds",
        "levels": ("level 0", "level 1", "level 2"),
        "series": (
            "mesh delta n_eff (dimensionless)",
            "domain delta n_eff (dimensionless)",
            "order 1-to-2 delta n_eff at medium/nominal (dimensionless)",
        ),
    },
    "1D": {
        "description": "Experiment 1D convergence — final mesh, domain, and order n_eff drift (dimensionless); strict threshold 1e-3",
        "levels": ("comparison case", "family reference"),
        "series": (
            "mesh Δn_eff [1]",
            "domain Δn_eff [1]",
            "order Δn_eff [1]",
        ),
    },
    "2A": {
        "description": "Experiment 2A convergence — accepted final mesh, domain, order n_eff drift; global Gram, FEM two-state, and full-vs-reduced diagnostics (dimensionless); strict threshold 1e-3",
        "levels": ("accepted metric", "ideal zero"),
        "series": (
            "mesh Δn_eff [1]",
            "domain Δn_eff [1]",
            "order Δn_eff [1]",
            "global Gram ||G-I||_F [1]",
            "FEM two-state residual [1]",
            "full/reduced max ||Δa||_2 [1]",
        ),
    },
}

EXPECTED_VERSIONS = {
    "1B": {
        "matplotlib": "3.11.1",
        "numpy": "2.5.2",
        "python": "3.12.13",
        "scikit-fem": "12.0.2",
        "scipy": "1.18.0",
    },
    **{
        experiment_id: {
            "femwell": "0.1.12",
            "gmsh": "4.15.2",
            "matplotlib": "3.11.1",
            "numpy": "2.5.2",
            "python": "3.12.13",
            "scikit-fem": "12.0.2",
            "scipy": "1.18.0",
        }
        for experiment_id in ("1C", "1D", "2A")
    },
}

REQUIRED_ACCEPTED_STAGE_TOKENS = {
    "1C": {
        3: (
            "0.9649105305820311+0j",
            "1.5402094977435963e-05+0j",
            "0.9310523320280968",
            "2.372245296939581e-10",
            "0.9310523322653209",
            "0.06894766773467909",
            "closure error is zero",
        ),
    },
    "1D": {
        2: (
            "6.10280160137022",
            "1.5055011144291677",
            "7.59773003697319e-14",
            "power error",
        ),
        3: (
            "0.9398660717859384+0j",
            "-0.0008642937795172979+0j",
            "0.8833482328943307",
            "7.470037373122954e-07",
            "1.0000000000000004 W",
            "0.883348979898068",
            "0.116651020101932",
            "closure error is zero",
        ),
    },
    "2A": {
        2: (
            "5.984752307624888+0j",
            "6.254454570914932+0j",
            "1+0j W",
            "6.061903213817046e-14",
            "5.360729906485363e-14",
        ),
        3: (
            "1+0j",
            "0+0j",
            "0.707107114265717+0j",
            "-0.707106448107636+0j",
            "0.7071069895815031+0j",
            "0.7071065727919454+0j",
            "desired-guide power `1.0`",
            "unwanted-guided power `0.0`",
            "leaky-or-radiative probability `0.0`",
            "absorption `0.0`",
            "numerical residual `0.0`",
            "closure `1.0`",
        ),
    },
}

REQUIRED_README_STAGE1_TOKENS = {
    "1B": (
        "d^2F/dx^2 + (k_0^2 n(x)^2 - beta^2)F = 0",
        "exp(+i beta z)",
        "decay as |x| -> infinity",
        "no PML",
        "positive at x=0",
        "unit-L2",
        "not electromagnetic power",
    ),
    **{
        experiment_id: (
            "curl(mu_r^-1 curl(E)) - k_0^2 epsilon_r E = 0",
            "E(x,y,z) = e(x,y) exp(+i beta z)",
            "tangential E and H are continuous",
            "natural finite-domain boundary",
            "no PML",
            "P = 0.5 Re integral (E x H*) dot zhat dA = +1 W",
            "phase-reference integral is positive real",
            "beta > 0",
        )
        for experiment_id in ("1C", "1D", "2A")
    },
}

EXPECTED_SWEEP_GRIDS = {
    "1C": {
        "height_um": (0.25, 0.3, 0.35),
        "source_offset_x_um": (-0.25, 0.0, 0.25),
        "source_polarization": ("x", "45-deg", "y"),
        "wavelength_um": (1.5, 1.55, 1.6),
        "width_um": (0.6, 0.66, 0.72),
    },
    "1D": {
        "base_width_um": (0.7, 0.8, 0.9),
        "corner_radius_um": (0.0, 0.02, 0.05),
        "height_um": (0.4, 0.5, 0.6),
        "orientation_deg": (-10.0, 0.0, 10.0),
        "source_offset_x_um": (-0.25, 0.0, 0.25),
    },
    "2A": {
        "edge_gap_um": (0.25, 0.3, 0.4, 0.6, 0.8),
        "relative_phase_rad": (0.0, math.pi / 2, math.pi),
        "wavelength_um": (1.5, 1.55, 1.6),
        "width_mismatch_um": (-0.04, 0.0, 0.04),
    },
}

EXPECTED_CONVERGENCE_CONTROLS = {
    "mesh_scale": (
        (1.5, 1.0, 1),
        (1.0, 1.0, 1),
        (0.75, 1.0, 1),
    ),
    "domain_scale": (
        (0.75, 0.8, 1),
        (0.75, 1.0, 1),
        (0.75, 1.25, 1),
    ),
    "order": (
        (1.0, 1.0, 1),
        (1.0, 1.0, 2),
    ),
}

SPECTRAL_OFFSETS = (
    -0.0005,
    -0.000375,
    -0.00025,
    -0.000125,
    0.0,
    0.000125,
    0.00025,
    0.000375,
    0.0005,
)


def _load_json(path: Path):
    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant {value}")

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, parse_constant=reject_constant)


def _assert_finite_json(test: unittest.TestCase, value, *, path="root") -> int:
    """Return the number of explicit complex encodings encountered."""
    if isinstance(value, dict):
        complex_count = 0
        if set(value) == {"real", "imag"}:
            test.assertIs(type(value["real"]), float, path)
            test.assertIs(type(value["imag"]), float, path)
            test.assertTrue(math.isfinite(value["real"]), path)
            test.assertTrue(math.isfinite(value["imag"]), path)
            complex_count += 1
        for key, member in value.items():
            complex_count += _assert_finite_json(test, member, path=f"{path}.{key}")
        return complex_count
    if isinstance(value, list):
        return sum(
            _assert_finite_json(test, member, path=f"{path}[{index}]")
            for index, member in enumerate(value)
        )
    if isinstance(value, float):
        test.assertTrue(math.isfinite(value), path)
    return 0


def _assert_contained_without_reparse(test: unittest.TestCase, path: Path) -> None:
    root = NOTES_ROOT.resolve()
    unresolved = path.absolute()
    test.assertTrue(unresolved.is_relative_to(NOTES_ROOT.absolute()), unresolved)
    cursor = unresolved
    while cursor != NOTES_ROOT.absolute():
        attributes = getattr(os.lstat(cursor), "st_file_attributes", 0)
        test.assertFalse(
            attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0), cursor
        )
        test.assertFalse(cursor.is_symlink(), cursor)
        cursor = cursor.parent
    resolved = path.resolve(strict=True)
    test.assertTrue(resolved.is_relative_to(root), resolved)


def _complex_array(archive, name: str) -> np.ndarray:
    return archive[f"{name}_real"] + 1j * archive[f"{name}_imag"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_complex_array(value) -> np.ndarray:
    if isinstance(value, dict):
        if set(value) != {"real", "imag"}:
            raise AssertionError(f"not a complex encoding: {set(value)}")
        return np.asarray(complex(**value))
    if isinstance(value, list):
        return np.asarray([_json_complex_array(member) for member in value])
    return np.asarray(value, dtype=complex)


def _decision(test: unittest.TestCase, result: dict, name: str) -> dict:
    matches = [item for item in result["acceptance"] if item["name"] == name]
    test.assertEqual(len(matches), 1, name)
    return matches[0]


def _assert_exact_sweep_grids(
    test: unittest.TestCase, experiment_id: str, result: dict
) -> None:
    expected = EXPECTED_SWEEP_GRIDS[experiment_id]
    test.assertEqual(set(result["sweeps"]), set(expected))
    for family, expected_values in expected.items():
        sweep = result["sweeps"][family]
        test.assertEqual(tuple(sweep["values"]), expected_values, family)
        test.assertEqual(
            tuple(point["value"] for point in sweep["points"]),
            expected_values,
            family,
        )
        test.assertEqual(len(sweep["points"]), len(expected_values), family)


def _assert_convergence_evidence(
    test: unittest.TestCase, experiment_id: str, result: dict
) -> None:
    convergence = {item["family"]: item for item in result["convergence"]}
    test.assertEqual(set(convergence), set(EXPECTED_CONVERGENCE_CONTROLS))
    neff_key = "even_n_eff" if experiment_id == "2A" else "n_eff"

    for family, expected_controls in EXPECTED_CONVERGENCE_CONTROLS.items():
        points = convergence[family]["points"]
        controls = tuple(
            (point["mesh_scale"], point["domain_scale"], point["order"])
            for point in points
        )
        test.assertEqual(controls, expected_controls, family)
        for point in points:
            neff = point[neff_key]
            test.assertEqual(neff["imag"], 0.0, family)
            test.assertLess(point.get("power_error", point.get("maximum_power_error")), 1e-6)

    derived = {
        "mesh_neff_drift": abs(
            convergence["mesh_scale"]["points"][2][neff_key]["real"]
            - convergence["mesh_scale"]["points"][1][neff_key]["real"]
        ),
        "domain_neff_drift": abs(
            convergence["domain_scale"]["points"][2][neff_key]["real"]
            - convergence["domain_scale"]["points"][1][neff_key]["real"]
        ),
        "order_spot_neff_drift": abs(
            convergence["order"]["points"][1][neff_key]["real"]
            - convergence["order"]["points"][0][neff_key]["real"]
        ),
    }
    for name, value in derived.items():
        gate = _decision(test, result, name)
        test.assertEqual(gate["operator"], "<", name)
        test.assertAlmostEqual(gate["threshold"], 1e-3, places=15, msg=name)
        test.assertAlmostEqual(gate["value"], value, places=15, msg=name)
        test.assertLess(value, gate["threshold"], name)


def _assert_convergence_publication(
    test: unittest.TestCase, experiment_id: str, result: dict
) -> None:
    """Pin the exact accepted figure metadata and independently derive its series."""
    spec = EXPECTED_CONVERGENCE_PUBLICATIONS[experiment_id]
    convergence = {item["family"]: item for item in result["convergence"]}
    neff_key = "even_n_eff" if experiment_id == "2A" else "n_eff"
    values = {
        family: np.asarray(
            [complex(**point[neff_key]) for point in convergence[family]["points"]]
        )
        for family in ("mesh_scale", "domain_scale", "order")
    }

    if experiment_id == "1C":
        order_drift = abs(values["order"][-1] - values["order"][0])
        series = {
            spec["series"][0]: np.abs(values["mesh_scale"] - values["mesh_scale"][-1]),
            spec["series"][1]: np.abs(values["domain_scale"] - values["domain_scale"][-1]),
            spec["series"][2]: np.full(3, order_drift),
        }
    else:
        series = {
            spec["series"][0]: np.asarray(
                (abs(values["mesh_scale"][-2] - values["mesh_scale"][-1]), 0.0)
            ),
            spec["series"][1]: np.asarray(
                (abs(values["domain_scale"][-2] - values["domain_scale"][-1]), 0.0)
            ),
            spec["series"][2]: np.asarray((abs(values["order"][-2] - values["order"][-1]), 0.0)),
        }
        if experiment_id == "2A":
            order_points = convergence["order"]["points"]
            odd_order_drift = abs(
                complex(**order_points[-2]["odd_n_eff"])
                - complex(**order_points[-1]["odd_n_eff"])
            )
            series[spec["series"][2]] = np.asarray(
                (max(series[spec["series"][2]][0], odd_order_drift), 0.0)
            )
            localized = result["source"]["localized_basis"]
            series.update(
                {
                    spec["series"][3]: np.asarray(
                        (localized["gram_deviation"], 0.0)
                    ),
                    spec["series"][4]: np.asarray(
                        (localized["two_state_basis_residual"], 0.0)
                    ),
                    spec["series"][5]: np.asarray(
                        (localized["full_global_vs_reduced_discrepancy"], 0.0)
                    ),
                }
            )

    test.assertEqual(tuple(series), spec["series"])
    test.assertTrue(all(len(metric) == len(spec["levels"]) for metric in series.values()))
    for name, metric in series.items():
        test.assertTrue(np.all(np.isfinite(metric)), name)
        test.assertTrue(np.all(metric >= 0.0), name)
        test.assertLess(float(np.max(metric)), 1e-3, name)

    asset = ASSETS_ROOT / CASES[experiment_id]["asset"]
    with Image.open(asset / f"{CASES[experiment_id]['prefix']}_convergence.png") as image:
        image.load()
        test.assertEqual(image.info.get("Description"), spec["description"])


def _assert_1c_si_field_publication(
    test: unittest.TestCase, result: dict, archive
) -> None:
    expected_units = {
        "beta_per_um": "rad/um",
        "effective_area": "um^2",
        "electric_field": "V/m",
        "electric_intensity": "(V/m)^2",
        "geometry": "um",
        "longitudinal_poynting": "W/um^2",
        "magnetic_field": "A/m",
        "power": "W",
        "spectral_angular_frequency": "rad/s",
        "wavelength": "um",
    }
    test.assertEqual(result["inputs"]["units"], expected_units)

    fields = {
        name: _complex_array(archive, name)
        for name in (
            "source_Ex",
            "principal_Ex",
            "principal_Ey",
            "principal_Ez",
            "principal_Hx",
            "principal_Hy",
            "principal_Hz",
            "electric_intensity",
            "poynting_z",
        )
    }
    shapes = {field.shape for field in fields.values()}
    test.assertEqual(shapes, {(81, 81)})
    for name, field in fields.items():
        test.assertTrue(np.all(np.isfinite(field)), name)

    # The analytic source and modal E arrays now occupy the same SI scale; H is
    # likewise physical rather than the former order-one FEM coefficient scale.
    source_peak = float(np.max(np.abs(fields["source_Ex"])))
    modal_e_peak = float(np.max(np.abs(fields["principal_Ex"])))
    modal_h_peak = float(np.max(np.abs(fields["principal_Hy"])))
    test.assertGreater(source_peak, 1e7)
    test.assertGreater(modal_e_peak, 1e7)
    test.assertLess(modal_e_peak, 1e9)
    test.assertGreater(modal_h_peak, 1e4)
    test.assertLess(modal_h_peak, 1e7)
    test.assertLess(abs(modal_e_peak / source_peak - 1.0), 0.1)

    derived_intensity = sum(
        np.abs(fields[name]) ** 2
        for name in ("principal_Ex", "principal_Ey", "principal_Ez")
    )
    np.testing.assert_allclose(
        fields["electric_intensity"].real,
        derived_intensity,
        rtol=2e-15,
        atol=1e-6,
    )
    test.assertEqual(float(np.max(np.abs(fields["electric_intensity"].imag))), 0.0)

    # E x H is W/m^2 in SI. Multiplication by 1e-12 converts it to the stored
    # signed longitudinal W/um^2 density without relabelling it as W/m^2.
    derived_poynting_w_per_um2 = 0.5 * np.real(
        fields["principal_Ex"] * np.conj(fields["principal_Hy"])
        - fields["principal_Ey"] * np.conj(fields["principal_Hx"])
    ) * 1e-12
    np.testing.assert_allclose(
        fields["poynting_z"].real,
        derived_poynting_w_per_um2,
        rtol=2e-15,
        atol=1e-15,
    )
    test.assertEqual(float(np.max(np.abs(fields["poynting_z"].imag))), 0.0)
    test.assertGreater(float(np.min(fields["poynting_z"].real)), 0.0)

    asset = ASSETS_ROOT / CASES["1C"]["asset"]
    descriptions = {
        "1c_mode_components.png": "Experiment 1C mode components — signed complex phase-fixed E (V/m) and H (A/m)",
        "1c_intensity_poynting.png": "Experiment 1C intensity (V/m)^2 and longitudinal Poynting flux W/um^2 — full-vector principal mode",
    }
    for name, expected in descriptions.items():
        with Image.open(asset / name) as image:
            image.load()
            test.assertEqual(image.info.get("Description"), expected)


def _flatten_tracking(test: unittest.TestCase, result: dict):
    assignments = []
    pending = list(_named_members(result, "tracking"))
    while pending:
        path, candidate = pending.pop()
        if isinstance(candidate, dict):
            assignments.append((path, candidate))
            continue
        test.assertIs(type(candidate), list, path)
        for index, member in enumerate(candidate):
            member_path = f"{path}[{index}]"
            if isinstance(member, dict):
                assignments.append((member_path, member))
            else:
                pending.append((member_path, member))
    test.assertTrue(assignments)
    return assignments


def _assert_tracking_evidence(test: unittest.TestCase, result: dict) -> None:
    gate = _decision(test, result, "tracked_overlap")
    test.assertEqual(gate["operator"], ">=")
    overlaps = []
    for path, assignment in _flatten_tracking(test, result):
        test.assertEqual(
            set(assignment),
            {"accepted", "current_index", "overlap", "previous_index", "reason"},
            path,
        )
        test.assertIs(type(assignment["accepted"]), bool, path)
        test.assertTrue(assignment["accepted"], path)
        test.assertIsNone(assignment["reason"], path)
        test.assertIs(type(assignment["current_index"]), int, path)
        test.assertIs(type(assignment["previous_index"]), int, path)
        overlap = assignment["overlap"]
        test.assertIs(type(overlap), float, path)
        test.assertTrue(math.isfinite(overlap), path)
        test.assertGreaterEqual(overlap, gate["threshold"], path)
        overlaps.append(overlap)
    test.assertAlmostEqual(min(overlaps), gate["value"], places=14)


def _assert_single_guide_ledgers(test: unittest.TestCase, result: dict) -> None:
    ledgers = list(_named_members(result, "retained_bound_mode_probability_ledger"))
    test.assertTrue(ledgers)
    errors = []
    for path, ledger in ledgers:
        test.assertEqual(
            set(ledger),
            {
                "guided_power",
                "guided_probability",
                "numerical_closure_error",
                "radiation_or_unrepresented_probability",
                "source_power",
            },
            path,
        )
        probability_sum = (
            ledger["guided_probability"]
            + ledger["radiation_or_unrepresented_probability"]
        )
        closure_error = abs(probability_sum - 1.0)
        test.assertAlmostEqual(
            ledger["guided_probability"],
            ledger["guided_power"] / ledger["source_power"],
            places=14,
            msg=path,
        )
        test.assertAlmostEqual(
            ledger["numerical_closure_error"], closure_error, places=14, msg=path
        )
        errors.append(closure_error)

    amplitudes = [
        complex(**entry) for entry in result["source"]["complex_bound_mode_amplitudes"]
    ]
    baseline = result["source"]["retained_bound_mode_probability_ledger"]
    test.assertAlmostEqual(
        sum(abs(amplitude) ** 2 for amplitude in amplitudes),
        baseline["guided_probability"],
        places=14,
    )
    gate = _decision(test, result, "probability_closure_error")
    test.assertEqual(gate["operator"], "<")
    test.assertAlmostEqual(max(errors), gate["value"], places=14)
    test.assertLess(max(errors), gate["threshold"])


def _assert_central_carrier_reuse(
    test: unittest.TestCase, experiment_id: str, result: dict
) -> None:
    spectrum = result["source"]["spectral_response"]
    test.assertEqual(tuple(spectrum["relative_frequency_offsets"]), SPECTRAL_OFFSETS)
    centre = SPECTRAL_OFFSETS.index(0.0)
    reuse_policy = {
        "1D": "accepted_modal_basis_reused",
        "2A": "accepted_global_and_localized_basis_reused",
    }[experiment_id]
    expected_policies = ["mesh_and_modes_rebuilt"] * len(SPECTRAL_OFFSETS)
    expected_policies[centre] = reuse_policy
    test.assertEqual(spectrum["basis_policies"], expected_policies)
    expected_tokens = [f"spectral-{index}" for index in range(len(SPECTRAL_OFFSETS))]
    expected_tokens[centre] = "accepted"
    test.assertEqual(spectrum["solve_tokens"], expected_tokens)
    test.assertEqual(len(spectrum["tracking"]), 8)
    derived_rebuild_count = sum(
        policy == "mesh_and_modes_rebuilt" for policy in spectrum["basis_policies"]
    )
    test.assertEqual(derived_rebuild_count, 8)
    test.assertEqual(spectrum["rebuilt_case_count"], derived_rebuild_count)
    if experiment_id == "1D":
        projection_quality = spectrum["projection_quality"]
        test.assertEqual(len(projection_quality), len(SPECTRAL_OFFSETS))
        test.assertIsNone(projection_quality[centre])
        test.assertTrue(
            all(
                quality is not None
                for index, quality in enumerate(projection_quality)
                if index != centre
            )
        )


def _assert_npz_json_consistency(
    test: unittest.TestCase, experiment_id: str, result: dict, archive
) -> None:
    spectral = result["source"]["spectral_response"]
    if experiment_id == "1B":
        comparisons = {
            "spectral_relative_frequency_offsets": spectral["relative_frequency_offsets"],
            "source_spectral_envelope": spectral["source_spectral_envelope"],
            "source_spectral_amplitude": spectral["source_spectral_amplitude"],
            "modal_spectral_amplitude": spectral["modal_spectral_amplitude"],
        }
    elif experiment_id in {"1C", "1D"}:
        comparisons = {
            "complex_bound_mode_amplitudes": result["source"][
                "complex_bound_mode_amplitudes"
            ],
            "relative_frequency_offsets": spectral["relative_frequency_offsets"],
            "omega_rad_s": spectral["omega_rad_s"],
            "spectral_beta_per_um": spectral["beta_per_um"],
            "source_spectral_amplitude": spectral["source_spectral_amplitude"],
            "modal_spectral_amplitude": spectral["modal_spectral_amplitude"],
        }
        if experiment_id == "1D":
            corners = result["sweeps"]["corner_radius_um"]
            comparisons.update(
                {
                    "corner_radius_um": corners["values"],
                    "corner_realized_area_um2": [
                        point["realized_area_um2"] for point in corners["points"]
                    ],
                    "corner_complex_ex_v_per_m": [
                        point["complex_corner_ex_v_per_m"]
                        for point in corners["points"]
                    ],
                    "corner_abs_e_max_v_per_m": [
                        point["corner_abs_e_max_v_per_m"]
                        for point in corners["points"]
                    ],
                }
            )
    else:
        localized = result["source"]["localized_basis"]
        comparisons = {
            "localized_transform": localized["localized_transform"],
            "global_gram": localized["global_gram"],
            "localized_gram": localized["localized_gram"],
            "B_local_per_um": localized["B_local_per_um"],
            "relative_frequency_offsets": spectral["relative_frequency_offsets"],
            "omega_rad_s": spectral["omega_rad_s"],
            "spectral_global_beta_per_um": spectral["global_beta_per_um"],
            "source_spectral_amplitude": spectral["source_spectral_amplitude"],
        }
    for name, json_value in comparisons.items():
        np.testing.assert_allclose(
            _complex_array(archive, name),
            _json_complex_array(json_value),
            rtol=0.0,
            atol=1e-14,
            err_msg=f"{experiment_id} JSON/NPZ mismatch: {name}",
        )


def _named_members(value, target: str, *, path: str = "root"):
    if isinstance(value, dict):
        for name, member in value.items():
            member_path = f"{path}.{name}"
            if name == target:
                yield member_path, member
            yield from _named_members(member, target, path=member_path)
    elif isinstance(value, list):
        for index, member in enumerate(value):
            yield from _named_members(member, target, path=f"{path}[{index}]")


def _assert_2a_tracking_and_channel_evidence(
    test: unittest.TestCase, result: dict
) -> None:
    decisions = {item["name"]: item for item in result["acceptance"]}
    test.assertEqual(len(decisions), len(result["acceptance"]))

    tracking_gate = decisions["tracked_overlap"]
    test.assertEqual(tracking_gate["operator"], ">=")
    tracking_groups = list(_named_members(result, "tracking"))
    test.assertTrue(tracking_groups)
    overlaps = []
    assignment_groups = []
    pending_groups = list(tracking_groups)
    while pending_groups:
        path, candidate = pending_groups.pop()
        test.assertIs(type(candidate), list, path)
        if candidate and all(isinstance(item, list) for item in candidate):
            pending_groups.extend(
                (f"{path}[{index}]", item) for index, item in enumerate(candidate)
            )
            continue
        assignment_groups.append((path, candidate))
    for path, assignments in assignment_groups:
        test.assertEqual(len(assignments), 2, path)
        test.assertTrue(all(isinstance(item, dict) for item in assignments), path)
        test.assertEqual(
            {item["previous_index"] for item in assignments}, {0, 1}, path
        )
        test.assertEqual(
            {item["current_index"] for item in assignments}, {0, 1}, path
        )
        for assignment in assignments:
            test.assertIs(type(assignment["accepted"]), bool, path)
            test.assertTrue(assignment["accepted"], path)
            test.assertIsNone(assignment["reason"], path)
            overlap = assignment["overlap"]
            test.assertIs(type(overlap), float, path)
            test.assertTrue(math.isfinite(overlap), path)
            test.assertGreaterEqual(overlap, tracking_gate["threshold"], path)
            overlaps.append(overlap)
    test.assertAlmostEqual(min(overlaps), tracking_gate["value"], places=14)

    closure_gate = decisions["probability_closure_error"]
    test.assertEqual(closure_gate["operator"], "<")
    ledgers = list(_named_members(result, "channel_ledger"))
    test.assertTrue(ledgers)
    closure_errors = []
    channels = {
        "desired_guide_power",
        "unwanted_guided_power",
        "leaky_or_radiative_probability",
        "absorption",
        "numerical_residual",
    }
    for path, ledger in ledgers:
        test.assertEqual(set(ledger), {"closure", *channels}, path)
        for name, value in ledger.items():
            test.assertIs(type(value), float, f"{path}.{name}")
            test.assertTrue(math.isfinite(value), f"{path}.{name}")
            test.assertGreaterEqual(value, 0.0, f"{path}.{name}")
        channel_sum = sum(ledger[name] for name in channels)
        test.assertAlmostEqual(channel_sum, ledger["closure"], places=14, msg=path)
        closure_errors.append(abs(ledger["closure"] - 1.0))
    test.assertAlmostEqual(max(closure_errors), closure_gate["value"], places=14)
    test.assertLess(max(closure_errors), closure_gate["threshold"])


class AcceptedArtifactContractTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.records = {}
        cls.parameters = {}
        for experiment_id, case in CASES.items():
            source_dir = EXPERIMENTS_ROOT / case["source"]
            asset_dir = ASSETS_ROOT / case["asset"]
            cls.parameters[experiment_id] = _load_json(
                source_dir / "baseline_parameters.json"
            )
            cls.records[experiment_id] = _load_json(
                asset_dir / f"{case['prefix']}_results.json"
            )

    def test_exact_inventories_hashes_versions_and_real_formats(self):
        for experiment_id, case in CASES.items():
            with self.subTest(experiment=experiment_id):
                source_dir = EXPERIMENTS_ROOT / case["source"]
                asset_dir = ASSETS_ROOT / case["asset"]
                parameter = self.parameters[experiment_id]
                result = self.records[experiment_id]

                self.assertEqual(parameter["status"], "implemented")
                self.assertEqual(result["status"], "accepted")
                self.assertEqual(result["experiment_id"], experiment_id)
                self.assertEqual(
                    _sha256(source_dir / "baseline_parameters.json"),
                    case["baseline_sha"],
                )
                self.assertEqual(
                    result["input_parameter_file_sha256"], case["input_sha"]
                )
                self.assertEqual(
                    result["scientific_parameter_sha256"],
                    canonical_scientific_parameter_hash(parameter),
                )
                expected_versions = EXPECTED_VERSIONS[experiment_id]
                self.assertEqual(result["versions"], expected_versions)
                self.assertEqual(
                    {
                        name: expected_versions[name]
                        for name in parameter["solver"]["version"]
                    },
                    parameter["solver"]["version"],
                )
                self.assertEqual(
                    result["artifacts"],
                    {name: name for name in case["inventory"]},
                )
                self.assertEqual(
                    {path.name for path in asset_dir.iterdir()},
                    {"README.md", *case["inventory"]},
                )
                self.assertFalse(
                    [path for path in asset_dir.rglob("*") if path.is_dir()],
                    asset_dir,
                )
                validate_artifact_inventory(asset_dir, case["inventory"])
                self.assertEqual(
                    set(EXPECTED_ARTIFACT_FILES[experiment_id]),
                    set(case["inventory"]),
                )

                for name in case["inventory"]:
                    artifact = asset_dir / result["artifacts"][name]
                    _assert_contained_without_reparse(self, artifact)
                    expected_size, expected_sha = EXPECTED_ARTIFACT_FILES[
                        experiment_id
                    ][name]
                    self.assertEqual(artifact.stat().st_size, expected_size, name)
                    self.assertEqual(_sha256(artifact), expected_sha, name)

                complex_count = _assert_finite_json(self, result)
                self.assertGreater(complex_count, 0)

                with np.load(
                    asset_dir / f"{case['prefix']}_fields.npz", allow_pickle=False
                ) as archive:
                    names = set(archive.files)
                    bases = {name[:-5] for name in names if name.endswith("_real")}
                    self.assertTrue(bases)
                    self.assertEqual(
                        names,
                        {
                            member
                            for base in bases
                            for member in (f"{base}_real", f"{base}_imag")
                        },
                    )
                    for name in names:
                        self.assertTrue(np.all(np.isfinite(archive[name])), name)
                    _assert_npz_json_consistency(
                        self, experiment_id, result, archive
                    )

                for name in case["inventory"]:
                    if not name.endswith(".png"):
                        continue
                    with Image.open(asset_dir / name) as image:
                        image.load()
                        self.assertGreater(image.width, 0)
                        self.assertGreater(image.height, 0)
                        self.assertIn(
                            f"Experiment {experiment_id}",
                            image.info.get("Description", ""),
                        )

                mesh_groups = case["mesh_groups"]
                if mesh_groups:
                    mesh = meshio.read(asset_dir / f"{case['prefix']}_mesh.msh")
                    self.assertTrue(mesh_groups.issubset(mesh.field_data))

        residue = [
            path
            for path in NOTES_ROOT.rglob("*")
            if path.is_dir()
            and (
                path.name.startswith((".work-", ".staging-", ".backup-"))
                or path.name.startswith("task10-")
            )
        ]
        self.assertFalse(residue, residue)

    def test_si_fields_and_exact_convergence_publication_semantics(self):
        asset_1c = ASSETS_ROOT / CASES["1C"]["asset"]
        with np.load(asset_1c / "1c_fields.npz", allow_pickle=False) as archive:
            _assert_1c_si_field_publication(self, self.records["1C"], archive)

        for experiment_id in ("1C", "1D", "2A"):
            with self.subTest(experiment=experiment_id):
                _assert_convergence_publication(
                    self, experiment_id, self.records[experiment_id]
                )

    def test_all_acceptance_and_scientific_evidence(self):
        for experiment_id, result in self.records.items():
            with self.subTest(experiment=experiment_id):
                self.assertTrue(result["acceptance"])
                self.assertTrue(all(item["passed"] for item in result["acceptance"]))

        result_1b = self.records["1B"]
        te0 = result_1b["modes"][0]
        projection = result_1b["projections"][0]
        amplitude = complex(**projection["complex_amplitude"])
        self.assertLess(abs(result_1b["inputs"]["normalized_frequency_V"] - 1.406570), 1e-5)
        self.assertLess(abs(te0["u"] - 0.887759), 1e-5)
        self.assertLess(abs(te0["w"] - 1.091019), 1e-5)
        self.assertLess(abs(te0["n_eff"] - 1.797947), 1e-5)
        self.assertLess(abs(amplitude - 0.971998), 1e-5)
        self.assertLess(abs(abs(amplitude) ** 2 - 0.944780), 1e-5)
        self.assertEqual(
            [len(result_1b["sweeps"][key]["values"]) for key in result_1b["sweeps"]],
            [3] * 6,
        )

        for experiment_id in ("1C", "1D"):
            result = self.records[experiment_id]
            _assert_exact_sweep_grids(self, experiment_id, result)
            _assert_convergence_evidence(self, experiment_id, result)
            _assert_tracking_evidence(self, result)
            _assert_single_guide_ledgers(self, result)
            principal = result["modes"][0]
            ledger = result["source"]["retained_bound_mode_probability_ledger"]
            self.assertLess(1.44, principal["n_eff"]["real"])
            self.assertLess(principal["n_eff"]["real"], 2.0)
            self.assertLess(principal["power_error"], 1e-6)
            self.assertLess(principal["algebraic_residual"], 1e-8)
            self.assertAlmostEqual(principal.get("integrated_longitudinal_power_w", 1.0), 1.0, places=8)
            self.assertLess(ledger["numerical_closure_error"], 1e-3)
            self.assertAlmostEqual(
                ledger["guided_probability"]
                + ledger["radiation_or_unrepresented_probability"],
                1.0,
                places=12,
            )
            convergence = {item["family"]: item for item in result["convergence"]}
            self.assertEqual(set(convergence), {"mesh_scale", "domain_scale", "order"})
            self.assertEqual(len(convergence["mesh_scale"]["points"]), 3)
            self.assertEqual(len(convergence["domain_scale"]["points"]), 3)
            self.assertEqual(len(convergence["order"]["points"]), 2)
            self.assertNotIn("propagation_loss", json.dumps(result))

        result_1d = self.records["1D"]
        _assert_central_carrier_reuse(self, "1D", result_1d)
        corners = result_1d["sweeps"]["corner_radius_um"]
        self.assertEqual(corners["values"], [0.0, 0.02, 0.05])
        self.assertEqual(corners["pointwise_convergence_status"], "not_claimed")
        self.assertEqual(
            len({round(point["realized_area_um2"], 12) for point in corners["points"]}),
            3,
        )

        result_2a = self.records["2A"]
        _assert_exact_sweep_grids(self, "2A", result_2a)
        _assert_convergence_evidence(self, "2A", result_2a)
        _assert_central_carrier_reuse(self, "2A", result_2a)
        _assert_2a_tracking_and_channel_evidence(self, result_2a)
        even, odd = result_2a["modes"]
        self.assertGreater(even["full_vector_mirror_overlap"]["real"], 0.8)
        self.assertLess(odd["full_vector_mirror_overlap"]["real"], -0.8)
        isolated = result_2a["inputs"]["isolated_guides"]
        isolated_neff = isolated["guide_A"]["n_eff"]["real"]
        self.assertLess(
            abs(isolated_neff - isolated["guide_B"]["n_eff"]["real"]), 1e-3
        )
        self.assertLess(
            abs(isolated_neff - self.records["1C"]["modes"][0]["n_eff"]["real"]),
            1e-3,
        )
        localized = result_2a["source"]["localized_basis"]
        self.assertLess(localized["gram_deviation"], 1e-3)
        self.assertLess(localized["two_state_basis_residual"], 1e-3)
        self.assertLess(localized["full_global_vs_reduced_discrepancy"], 1e-3)
        self.assertAlmostEqual(
            localized["length_50_50_um"],
            math.pi / (4 * abs(localized["kappa_per_um"])),
            places=10,
        )
        self.assertAlmostEqual(
            localized["length_full_transfer_um"],
            math.pi / (2 * abs(localized["kappa_per_um"])),
            places=10,
        )
        for point in (
            result_2a["sweeps"]["width_mismatch_um"]["points"][0],
            result_2a["sweeps"]["width_mismatch_um"]["points"][2],
        ):
            self.assertGreater(abs(point["delta_per_um"]), 1e-3)
            self.assertLess(point["maximum_transferable_power"], 1.0)
            self.assertIsNone(point["length_full_transfer_um"])
            self.assertAlmostEqual(
                point["maximum_transferable_power"],
                (point["kappa_per_um"] / point["Omega_per_um"]) ** 2,
                places=12,
            )
            self.assertTrue(all(gate["passed"] for gate in point["localized_gates"]))

        for family in ("edge_gap_um", "width_mismatch_um", "wavelength_um"):
            for point in result_2a["sweeps"][family]["points"]:
                self.assertEqual(len(point["localized_gates"]), 3)
                self.assertTrue(all(gate["passed"] for gate in point["localized_gates"]))
        spectrum = result_2a["source"]["spectral_response"]
        self.assertEqual(len(spectrum["relative_frequency_offsets"]), 9)
        self.assertEqual(spectrum["rebuilt_case_count"], 8)
        self.assertTrue(
            all(
                gate["passed"]
                for point_gates in spectrum["localized_gates"]
                for gate in point_gates
            )
        )
        with np.load(
            ASSETS_ROOT / CASES["2A"]["asset"] / "2a_fields.npz",
            allow_pickle=False,
        ) as archive:
            gram = _complex_array(archive, "global_gram")
            full = _complex_array(archive, "global_to_local_amplitudes")
            reduced = _complex_array(archive, "reduced_local_amplitudes")
            self.assertLess(np.linalg.norm(gram - np.eye(2)), 1e-3)
            self.assertLess(float(np.max(np.abs(full - reduced))), 1e-3)

    def test_readmes_and_notes_link_only_accepted_results(self):
        notes = (NOTES_ROOT / "notes_experiment.md").read_text(encoding="utf-8")
        for experiment_id, case in CASES.items():
            with self.subTest(experiment=experiment_id):
                readme = (
                    EXPERIMENTS_ROOT / case["source"] / "README.md"
                ).read_text(encoding="utf-8")
                self.assertIn("Status: implemented", readme)
                self.assertIn("accepted", readme.lower())
                self.assertNotIn("Status: planned", readme)
                self.assertNotIn("No experiment result is claimed by this scaffold", readme)
                positions = [readme.index(stage) for stage in STAGES]
                self.assertEqual(positions, sorted(positions))
                self.assertEqual([readme.count(stage) for stage in STAGES], [1] * 5)
                self.assertIn(f"run_{case['prefix']}.py", readme)
                for name in case["inventory"]:
                    expected = f"../../../assets/experiments/{case['asset']}/{name}"
                    self.assertIn(f"]({expected})", readme)

                readme_stage_1 = readme[
                    readme.index(STAGES[0]) : readme.index(STAGES[1])
                ]
                normalized_readme_stage_1 = " ".join(readme_stage_1.split())
                for token in REQUIRED_README_STAGE1_TOKENS[experiment_id]:
                    self.assertIn(token.lower(), normalized_readme_stage_1.lower())

                start = notes.index(case["notes_heading"])
                end = notes.index(case["next_notes_heading"], start)
                section = notes[start:end]
                self.assertIn("Status: implemented", section)
                self.assertIn("accepted", section.lower())
                positions = [section.index(stage) for stage in STAGES]
                self.assertEqual(positions, sorted(positions))
                self.assertEqual([section.count(stage) for stage in STAGES], [1] * 5)
                self.assertIn("Still planned / non-goals", section)
                for required_limit in (
                    "PML leakage",
                    "material loss",
                    "interface reflection",
                    "2B scattering",
                ):
                    self.assertIn(required_limit, section)
                for name in case["inventory"]:
                    expected = f"assets/experiments/{case['asset']}/{name}"
                    self.assertIn(f"]({expected})", section)

                for document in (readme, section):
                    for stage_number, tokens in REQUIRED_ACCEPTED_STAGE_TOKENS.get(
                        experiment_id, {}
                    ).items():
                        start_marker = STAGES[stage_number - 1]
                        end_marker = STAGES[stage_number]
                        stage = document[
                            document.index(start_marker) : document.index(end_marker)
                        ]
                        normalized_stage = " ".join(stage.split())
                        for token in tokens:
                            self.assertIn(" ".join(token.split()), normalized_stage)

        result_2a = self.records["2A"]
        localized = result_2a["source"]["localized_basis"]
        transform = np.asarray(
            [
                [complex(**entry) for entry in row]
                for row in localized["localized_transform"]
            ]
        )
        with np.load(
            ASSETS_ROOT / CASES["2A"]["asset"] / "2a_fields.npz",
            allow_pickle=False,
        ) as archive:
            self.assertTrue(
                np.allclose(transform, _complex_array(archive, "localized_transform"))
            )
        self.assertTrue(np.allclose(np.abs(transform), 1 / math.sqrt(2), atol=1e-5))
        beta = np.diag(
            [complex(**mode["beta_per_um"]) for mode in result_2a["modes"]]
        )
        derived_local = transform.conj().T @ beta @ transform
        self.assertAlmostEqual(
            derived_local[0, 1].real,
            localized["kappa_per_um"],
            delta=1e-12,
        )
        self.assertGreater(derived_local[0, 1].real, 0.0)

        labels = ("e_even", "e_odd")
        signatures = []
        for column in transform.T:
            terms = "".join(
                ("+" if coefficient.real > 0 else "-") + label
                for coefficient, label in zip(column, labels, strict=True)
            )
            signatures.append(f"({terms})/sqrt(2)")
        expected_signature = f"u_A≈{signatures[0]}; u_B≈{signatures[1]}"
        notes_2a_start = notes.index(CASES["2A"]["notes_heading"])
        notes_2a_end = notes.index(CASES["2A"]["next_notes_heading"], notes_2a_start)
        notes_2a = " ".join(notes[notes_2a_start:notes_2a_end].split())
        self.assertIn(expected_signature, notes_2a)

        mutations = []

        swapped_artifacts = copy.deepcopy(self.records)
        mapping = swapped_artifacts["1C"]["artifacts"]
        mapping["1c_geometry.png"], mapping["1c_mode_components.png"] = (
            mapping["1c_mode_components.png"],
            mapping["1c_geometry.png"],
        )
        mutations.append(
            (
                "swapped 1C artifact mapping",
                swapped_artifacts,
                "test_exact_inventories_hashes_versions_and_real_formats",
            )
        )

        changed_grid = copy.deepcopy(self.records)
        changed_grid["1C"]["sweeps"]["width_um"]["values"][0] = 0.61
        mutations.append(
            (
                "1C width grid 0.60 to 0.61",
                changed_grid,
                "test_all_acceptance_and_scientific_evidence",
            )
        )

        failed_tracking = copy.deepcopy(self.records)
        failed_tracking["1C"]["sweeps"]["height_um"]["points"][0][
            "tracking"
        ].update(accepted=False, overlap=0.0)
        mutations.append(
            (
                "1C rejected zero-overlap tracking",
                failed_tracking,
                "test_all_acceptance_and_scientific_evidence",
            )
        )

        wrong_rebuild_count = copy.deepcopy(self.records)
        wrong_rebuild_count["1D"]["source"]["spectral_response"][
            "rebuilt_case_count"
        ] = 9
        mutations.append(
            (
                "1D central carrier rebuilt",
                wrong_rebuild_count,
                "test_all_acceptance_and_scientific_evidence",
            )
        )

        inconsistent_amplitude = copy.deepcopy(self.records)
        inconsistent_amplitude["1C"]["source"]["complex_bound_mode_amplitudes"][
            0
        ]["real"] += 0.1
        mutations.append(
            (
                "1C JSON amplitude disagrees with NPZ",
                inconsistent_amplitude,
                "test_exact_inventories_hashes_versions_and_real_formats",
            )
        )

        for name, records, method_name in mutations:
            probe = type(self)(methodName=method_name)
            probe.records = records
            probe.parameters = self.parameters
            with self.subTest(mutation=name), self.assertRaises(AssertionError):
                getattr(probe, method_name)()


if __name__ == "__main__":
    unittest.main()
