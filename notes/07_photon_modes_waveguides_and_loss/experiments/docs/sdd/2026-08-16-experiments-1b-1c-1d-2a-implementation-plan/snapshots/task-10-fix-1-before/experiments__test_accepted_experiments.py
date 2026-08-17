"""Reopen and independently validate the four accepted production experiments."""

from __future__ import annotations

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
            "desired-guide power `1.0`",
            "unwanted-guided power `0.0`",
            "leaky-or-radiative probability `0.0`",
            "absorption `0.0`",
            "numerical residual `0.0`",
            "closure `1.0`",
        ),
    },
}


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
                    set(result["artifacts"]), set(case["inventory"])
                )
                self.assertEqual(
                    set(result["artifacts"].values()), set(case["inventory"])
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
        corners = result_1d["sweeps"]["corner_radius_um"]
        self.assertEqual(corners["values"], [0.0, 0.02, 0.05])
        self.assertEqual(corners["pointwise_convergence_status"], "not_claimed")
        self.assertEqual(
            len({round(point["realized_area_um2"], 12) for point in corners["points"]}),
            3,
        )

        result_2a = self.records["2A"]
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


if __name__ == "__main__":
    unittest.main()
