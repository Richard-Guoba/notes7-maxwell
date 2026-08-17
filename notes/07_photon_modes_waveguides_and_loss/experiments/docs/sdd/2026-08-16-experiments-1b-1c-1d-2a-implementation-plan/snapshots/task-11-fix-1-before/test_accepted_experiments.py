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
        "pre_sha": "fd23bb77710f0e856b7e57362275ca7b3d1648e7b276a14f96b35ddbe8435bf5",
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
        "pre_sha": "50ef3ddf902dff53f1ee638bc6dcdb4983842f10e4d21041b32c985e17cdd23d",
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
        "pre_sha": "6ba5dc428ce6b50df6be6b2db3e2fde97a1bbed4c80251c847e6aa8afd67448d",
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
        "pre_sha": "d13cc250c5cf48cab9f6783f9331cae907d89f65ab46b621654e35f3b972603e",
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
                    result["input_parameter_file_sha256"], case["pre_sha"]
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

                for name in case["inventory"]:
                    artifact = asset_dir / result["artifacts"][name]
                    _assert_contained_without_reparse(self, artifact)
                    self.assertGreater(artifact.stat().st_size, 0)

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
