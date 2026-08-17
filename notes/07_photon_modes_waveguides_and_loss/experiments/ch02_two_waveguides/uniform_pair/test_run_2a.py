from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest import TestCase, mock

import numpy as np
from PIL import Image

from experiments.common.convergence import ConvergenceError
from experiments.common.experiment_artifacts import validate_artifact_inventory
from experiments.common.fem_modes import ModeSolve
from experiments.common.modal_analysis import TrackingAssignment
from experiments.ch02_two_waveguides.uniform_pair import run_2a


NOTES_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = NOTES_ROOT.parents[1]
PAIR_DIRECTORY = Path(__file__).resolve().parent
PARAMETERS_PATH = PAIR_DIRECTORY / "baseline_parameters.json"
REAL_ASSET_DIRECTORY = NOTES_ROOT / "assets" / "experiments" / "ch02" / "uniform_pair"


class DirectEntryBootstrapTest(TestCase):
    def test_clean_pythonpath_direct_cli_help(self):
        # Break caught: the exact file-path command reaching its first project
        # import without the validated Notes 7 root on sys.path.
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        result = subprocess.run(
            [sys.executable, str((PAIR_DIRECTORY / "run_2a.py").resolve()), "--help"],
            cwd=WORKSPACE_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--profile", result.stdout)

    def test_direct_entry_promotes_deduplicated_root_ahead_of_shadow_package(self):
        # Break caught: a caller shadow package winning before duplicated or
        # differently-spelled copies of the validated Notes root.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task9-entry-shadow-"
        ) as directory:
            shadow_root = Path(directory)
            shadow_package = shadow_root / "experiments"
            shadow_package.mkdir()
            (shadow_package / "__init__.py").write_text(
                'raise RuntimeError("shadow experiments package imported")\n',
                encoding="utf-8",
            )
            environment = os.environ.copy()
            environment["PYTHONPATH"] = os.pathsep.join(
                (
                    str(shadow_root),
                    str(NOTES_ROOT) + os.sep + ".",
                    "relative-shadow-root",
                    str(NOTES_ROOT.parent),
                    str(NOTES_ROOT),
                    str(NOTES_ROOT).upper(),
                )
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str((PAIR_DIRECTORY / "run_2a.py").resolve()),
                    "--help",
                ],
                cwd=shadow_root,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--profile", result.stdout)
            self.assertNotIn("shadow experiments package imported", result.stderr)

    def test_package_import_is_noop_and_direct_bootstrap_validates_full_ancestry(self):
        # Break caught: package imports mutating sys.path, or direct execution
        # trusting a relocated driver or missing ch02/leaf package markers.
        original_path = list(sys.path)
        run_2a._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        with (
            mock.patch.object(run_2a, "__package__", ""),
            mock.patch.object(run_2a, "__file__", str(NOTES_ROOT / "run_2a.py")),
            self.assertRaisesRegex(RuntimeError, "unexpected Notes 7 ancestry"),
        ):
            run_2a._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        with (
            mock.patch.object(run_2a, "__package__", ""),
            mock.patch.object(Path, "is_file", return_value=False),
            self.assertRaisesRegex(RuntimeError, "package marker"),
        ):
            run_2a._bootstrap_direct_execution_imports()
        self.assertEqual(sys.path, original_path)

        relative_unvalidated = "relative-shadow-root"
        unrelated_absolute = str(NOTES_ROOT.parent)
        equivalent_entries = [
            relative_unvalidated,
            str(NOTES_ROOT) + os.sep + ".",
            unrelated_absolute,
            str(NOTES_ROOT),
            str(NOTES_ROOT).upper(),
        ]
        with (
            mock.patch.object(run_2a, "__package__", ""),
            mock.patch.object(sys, "path", equivalent_entries),
        ):
            run_2a._bootstrap_direct_execution_imports()
            self.assertEqual(
                sys.path,
                [str(NOTES_ROOT), relative_unvalidated, unrelated_absolute],
            )


class TwoStateAlgebraTest(TestCase):
    @staticmethod
    def operator_inputs(betas: np.ndarray) -> dict[str, np.ndarray]:
        return {
            "fem_A": np.diag(np.asarray(betas, dtype=complex) ** 2),
            "fem_B": np.eye(2, dtype=complex),
            "scaled_global_vectors": np.eye(2, dtype=complex),
        }

    def test_exact_symmetric_and_detuned_formulas_are_derived_from_beta_matrix(self):
        # Break caught: treating a chosen length as an input, losing the signed
        # coupling, or omitting delta/Omega in the detuned two-state problem.
        z = np.linspace(0.0, 20.0, 101)
        symmetric = run_2a.two_state_transfer(
            np.asarray([[10.0, 0.2], [0.2, 10.0]], dtype=complex),
            (1.0 + 0.0j, 0.0 + 0.0j),
            z,
        )
        self.assertAlmostEqual(symmetric["beta_A_per_um"], 10.0, places=14)
        self.assertAlmostEqual(symmetric["beta_B_per_um"], 10.0, places=14)
        self.assertAlmostEqual(symmetric["kappa_per_um"], 0.2, places=14)
        self.assertAlmostEqual(symmetric["delta_per_um"], 0.0, places=14)
        self.assertAlmostEqual(symmetric["Omega_per_um"], 0.2, places=14)
        self.assertAlmostEqual(symmetric["maximum_transferable_power"], 1.0, places=14)
        self.assertAlmostEqual(symmetric["length_50_50_um"], math.pi / 0.8, places=14)
        self.assertAlmostEqual(symmetric["length_full_transfer_um"], math.pi / 0.4, places=14)
        np.testing.assert_allclose(
            symmetric["power_A"] + symmetric["power_B"],
            np.ones_like(z),
            rtol=0.0,
            atol=1e-12,
        )

        detuned = run_2a.two_state_transfer(
            np.asarray([[10.1, 0.2], [0.2, 9.9]], dtype=complex),
            (1.0 + 0.0j, 0.0 + 0.0j),
            z,
        )
        omega = math.sqrt(0.1**2 + 0.2**2)
        self.assertAlmostEqual(detuned["delta_per_um"], 0.1, places=14)
        self.assertAlmostEqual(detuned["Omega_per_um"], omega, places=14)
        self.assertAlmostEqual(detuned["maximum_transferable_power"], 0.8, places=14)
        self.assertAlmostEqual(
            detuned["length_50_50_um"],
            math.asin(math.sqrt(0.5 / 0.8)) / omega,
            places=14,
        )
        self.assertIsNone(detuned["length_full_transfer_um"])

    def test_perturbed_localized_gram_is_rejected_before_transfer_claims(self):
        # Break caught: silently treating a nonorthonormal localized basis as
        # the identity and publishing ideal transfer formulas.
        target_overlaps = np.asarray(
            [[1.0, 1.0], [1.0, -1.0]], dtype=complex
        ) / math.sqrt(2.0)
        with self.assertRaisesRegex(ValueError, "Gram deviation"):
            run_2a.localized_matrix_analysis(
                np.asarray([[1.002, 0.0], [0.0, 1.0]], dtype=complex),
                target_overlaps,
                np.ones(2),
                np.asarray([10.2, 9.8], dtype=complex),
                isolated_betas=np.asarray([10.0, 10.0], dtype=complex),
                initial_amplitudes=(1.0 + 0.0j, 0.0 + 0.0j),
                **self.operator_inputs(np.asarray([10.2, 9.8])),
            )

    def test_irreducible_target_diagnostics_do_not_gate_but_operator_and_evolution_perturbations_do(self):
        # Break caught: treating a representability diagnostic as an impossible
        # acceptance gate, or retaining algebraic-identity operator/evolution gates.
        target_overlaps = np.asarray(
            [[1.0, 1.0], [1.0, -1.0]], dtype=complex
        ) / math.sqrt(2.0)
        betas = np.asarray([10.2, 9.8], dtype=complex)
        common = {
            "global_gram": np.eye(2, dtype=complex),
            "target_overlaps": target_overlaps,
            "betas_per_um": betas,
            "isolated_betas": np.asarray([10.0, 10.0], dtype=complex),
            "initial_amplitudes": (1.0 + 0.0j, 0.0 + 0.0j),
            **self.operator_inputs(betas),
        }

        diagnostic = run_2a.localized_matrix_analysis(
            common["global_gram"],
            common["target_overlaps"],
            np.asarray([1.0025, 1.0]),
            common["betas_per_um"],
            isolated_betas=common["isolated_betas"],
            initial_amplitudes=common["initial_amplitudes"],
            fem_A=common["fem_A"],
            fem_B=common["fem_B"],
            scaled_global_vectors=common["scaled_global_vectors"],
        )
        self.assertGreater(diagnostic["physical_target_basis_residual"], 1e-3)
        self.assertTrue(all(gate.passed for gate in run_2a.require_localized_gates(diagnostic)))

        operator = run_2a.localized_matrix_analysis(
            common["global_gram"],
            common["target_overlaps"],
            np.ones(2),
            common["betas_per_um"],
            isolated_betas=common["isolated_betas"],
            initial_amplitudes=common["initial_amplitudes"],
            fem_A=common["fem_A"],
            fem_B=common["fem_B"],
            scaled_global_vectors=common["scaled_global_vectors"],
            operator_matrix_perturbation=np.asarray(
                [[1.0, 0.0], [0.0, -1.0]], dtype=complex
            ),
        )
        self.assertGreater(operator["two_state_basis_residual"], 1e-3)
        with self.assertRaisesRegex(ConvergenceError, "two_state_basis_residual"):
            run_2a.require_localized_gates(operator)

        evolution = run_2a.localized_matrix_analysis(
            common["global_gram"],
            common["target_overlaps"],
            np.ones(2),
            common["betas_per_um"],
            isolated_betas=common["isolated_betas"],
            initial_amplitudes=common["initial_amplitudes"],
            fem_A=common["fem_A"],
            fem_B=common["fem_B"],
            scaled_global_vectors=common["scaled_global_vectors"],
            reduced_matrix_perturbation=np.asarray(
                [[0.01, 0.0], [0.0, -0.01]], dtype=complex
            ),
        )
        self.assertGreater(evolution["full_global_vs_reduced_discrepancy"], 1e-3)
        with self.assertRaisesRegex(
            ConvergenceError, "full_global_vs_reduced_discrepancy"
        ):
            run_2a.require_localized_gates(evolution)

    def test_symmetric_lowdin_is_order_independent_covariant_and_recovers_hadamard(self):
        # Break caught: order-biased Gram-Schmidt, a forced Hadamard for
        # asymmetric cases, or localization tied to global eigenvalue order.
        betas = np.asarray([10.2, 9.8], dtype=complex)
        target_overlaps = np.asarray(
            [[0.73, 0.69], [0.66, -0.72]], dtype=complex
        )
        common = {
            "global_gram": np.eye(2, dtype=complex),
            "target_self_powers": np.ones(2),
            "isolated_betas": np.asarray([10.0, 10.0], dtype=complex),
            "initial_amplitudes": (1.0 + 0.0j, 0.0 + 0.0j),
            "symmetric": True,
            "parity_signs": np.asarray([1.0, -1.0]),
        }
        baseline = run_2a.localized_matrix_analysis(
            common["global_gram"],
            target_overlaps,
            common["target_self_powers"],
            betas,
            isolated_betas=common["isolated_betas"],
            initial_amplitudes=common["initial_amplitudes"],
            symmetric=common["symmetric"],
            parity_signs=common["parity_signs"],
            **self.operator_inputs(betas),
        )
        hadamard = np.asarray([[1.0, 1.0], [1.0, -1.0]]) / math.sqrt(2.0)
        np.testing.assert_allclose(
            baseline["localized_transform"], hadamard, rtol=0.0, atol=1e-12
        )

        permutation = np.asarray([1, 0])
        permuted = run_2a.localized_matrix_analysis(
            common["global_gram"][np.ix_(permutation, permutation)],
            target_overlaps[permutation],
            common["target_self_powers"],
            betas[permutation],
            isolated_betas=common["isolated_betas"],
            initial_amplitudes=common["initial_amplitudes"],
            symmetric=True,
            parity_signs=common["parity_signs"][permutation],
            fem_A=np.diag(betas**2),
            fem_B=np.eye(2, dtype=complex),
            scaled_global_vectors=np.eye(2, dtype=complex)[:, permutation],
        )
        np.testing.assert_allclose(
            permuted["scaled_localized_vectors"],
            baseline["scaled_localized_vectors"],
            rtol=0.0,
            atol=1e-12,
        )
        np.testing.assert_allclose(
            permuted["B_local_per_um"],
            baseline["B_local_per_um"],
            rtol=0.0,
            atol=1e-12,
        )

        swapped = run_2a.localized_matrix_analysis(
            common["global_gram"],
            target_overlaps[:, [1, 0]],
            common["target_self_powers"][[1, 0]],
            betas,
            isolated_betas=common["isolated_betas"][[1, 0]],
            initial_amplitudes=common["initial_amplitudes"],
            symmetric=True,
            parity_signs=common["parity_signs"],
            **self.operator_inputs(betas),
        )
        np.testing.assert_allclose(
            swapped["scaled_localized_vectors"],
            baseline["scaled_localized_vectors"][:, [1, 0]],
            rtol=0.0,
            atol=1e-12,
        )
        np.testing.assert_allclose(
            swapped["B_local_per_um"],
            baseline["B_local_per_um"][np.ix_([1, 0], [1, 0])],
            rtol=0.0,
            atol=1e-12,
        )


class FrozenContractTest(TestCase):
    def test_exact_planned_and_implemented_records_share_the_scientific_contract(self):
        # Break caught: freezing lifecycle status into the scientific record
        # rejects documented reproduction after a valid production transition.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for status in ("planned", "implemented"):
            with self.subTest(status=status):
                record = deepcopy(baseline)
                record["status"] = status
                run_2a._validate_frozen_external_record(record)

    def test_invalid_status_and_every_nonstatus_leaf_reject_before_any_work(self):
        # Break caught: broad lifecycle relaxation or status normalization that
        # accidentally permits any drift in the remaining immutable contract.
        baseline = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        mutations = []

        for status in ("test", "accepted", "", 1, None):
            record = deepcopy(baseline)
            record["status"] = status
            mutations.append((f"status {status!r}", record))
        missing_status = deepcopy(baseline)
        del missing_status["status"]
        mutations.append(("missing status", missing_status))

        def leaf_paths(value, prefix=()):
            if isinstance(value, dict):
                for key, child in value.items():
                    yield from leaf_paths(child, prefix + (key,))
            else:
                yield prefix

        def changed_leaf(value):
            if isinstance(value, bool):
                return not value
            if isinstance(value, str):
                return value + "-drift"
            if isinstance(value, int):
                return value + 1
            if isinstance(value, float):
                return value + 0.125
            if isinstance(value, list):
                return [*value, "drift"]
            if value is None:
                return "drift"
            raise AssertionError(f"unsupported frozen leaf type: {type(value)!r}")

        def equality_equivalent_type_values(value):
            if isinstance(value, bool):
                return (int(value), float(value))
            if isinstance(value, int):
                alternatives = [float(value)]
                if value in {0, 1}:
                    alternatives.append(bool(value))
                return tuple(alternatives)
            if isinstance(value, float) and value.is_integer():
                alternatives = [int(value)]
                if value in {0.0, 1.0}:
                    alternatives.append(bool(value))
                return tuple(alternatives)
            return ()

        nonstatus_paths = [
            path for path in leaf_paths(baseline) if path != ("status",)
        ]
        self.assertGreater(len(nonstatus_paths), 50)
        for path in nonstatus_paths:
            record = deepcopy(baseline)
            target = record
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = changed_leaf(target[path[-1]])
            mutations.append(("non-status " + ".".join(path), record))
            original_value = baseline
            for key in path:
                original_value = original_value[key]
            for replacement in equality_equivalent_type_values(original_value):
                type_record = deepcopy(baseline)
                type_target = type_record
                for key in path[:-1]:
                    type_target = type_target[key]
                type_target[path[-1]] = replacement
                mutations.append(
                    (
                        "non-status type "
                        + ".".join(path)
                        + f" -> {type(replacement).__name__}",
                        type_record,
                    )
                )

        for label, record in mutations:
            with self.subTest(label=label), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT, prefix="task9-2a-invalid-"
            ) as directory:
                root = Path(directory)
                parameters = root / "parameters.json"
                parameters.write_text(json.dumps(record), encoding="utf-8")
                output = root / "output"
                output.mkdir()
                with mock.patch.object(
                    run_2a.tempfile,
                    "TemporaryDirectory",
                    side_effect=AssertionError("temporary work was reached"),
                ), mock.patch.object(
                    run_2a,
                    "build_2a_case",
                    side_effect=AssertionError("case building was reached"),
                ), mock.patch.object(
                    run_2a,
                    "solve_modes",
                    side_effect=AssertionError("solver was reached"),
                ):
                    with self.assertRaises(ValueError):
                        run_2a.run(parameters, output, profile="test")
                self.assertEqual(list(output.iterdir()), [])

    def test_direct_build_order_requires_an_exact_integer_before_meshing(self):
        # Break caught: bool/float equality with integers changes the finite-
        # element order accepted by the public build API.
        record = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        for invalid in (True, False, 1.0, 2.0):
            with self.subTest(order=invalid), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT, prefix="task9-2a-order-"
            ) as directory, mock.patch.object(
                run_2a,
                "build_waveguide_mesh",
                side_effect=AssertionError("meshing was reached"),
            ):
                with self.assertRaisesRegex(ValueError, "order.*exact integer"):
                    run_2a.build_2a_case(
                        record,
                        mesh_scale=2.0,
                        domain_scale=0.8,
                        order=invalid,
                        work_dir=Path(directory),
                    )

    def test_absent_supermode_pair_is_rejected_without_eigenvalue_fallback(self):
        # Break caught: inventing an even/odd pair from an empty or incomplete
        # candidate list by relying only on expected eigenvalue order.
        empty = ModeSolve(
            modes=(),
            wavelength_um=1.55,
            mesh_order=1,
            solver_name="femwell",
            solver_version="0.1.12",
        )
        with self.assertRaisesRegex(ConvergenceError, "even/odd|supermode"):
            run_2a.select_supermode_pair(empty)


class ConvergenceFigureContractTest(TestCase):
    @staticmethod
    def _figure_inputs():
        field = np.zeros((2, 2), dtype=complex)
        accepted = {
            "values": {"n_core": 2.0},
            "cores": {"core_a": object(), "core_b": object()},
            "domain": object(),
        }
        sampled = {
            "x": np.asarray((0.0, 1.0)),
            "y": np.asarray((0.0, 1.0)),
            "fields": {
                "global_even_Ex": field,
                "global_odd_Ex": field,
                "global_even_Hy": field,
                "global_odd_Hy": field,
                "localized_A_Ex": field,
                "localized_B_Ex": field,
                "localized_A_Hy": field,
                "localized_B_Hy": field,
            },
        }
        algebra = {
            "z_um": np.asarray((0.0, 1.0)),
            "power_A": np.asarray((1.0, 0.0)),
            "power_B": np.asarray((0.0, 1.0)),
            "gram_deviation": 2.5e-4,
            "two_state_basis_residual": 4.0e-5,
            "full_global_vs_reduced_discrepancy": 6.0e-6,
        }
        sweeps = {
            "edge_gap_um": {
                "points": [{"value": 0.3, "kappa_per_um": 0.1}],
            },
            "wavelength_um": {
                "points": [
                    {"value": 1.55, "maximum_transferable_power": 1.0}
                ],
            },
        }
        convergence = (
            {
                "family": "mesh_scale",
                "points": [
                    {"even_n_eff": 1.10 + 0.0j},
                    {"even_n_eff": 1.20 + 0.0j},
                    {"even_n_eff": 1.23 + 0.0j},
                ],
            },
            {
                "family": "domain_scale",
                "points": [
                    {"even_n_eff": 1.00 + 0.0j},
                    {"even_n_eff": 1.10 + 0.0j},
                    {"even_n_eff": 1.15 + 0.0j},
                ],
            },
            {
                "family": "order",
                "points": [
                    {
                        "even_n_eff": 1.40 + 0.0j,
                        "odd_n_eff": 1.30 + 0.0j,
                    },
                    {
                        "even_n_eff": 1.4004 + 0.0j,
                        "odd_n_eff": 1.3008 + 0.0j,
                    },
                ],
            },
        )
        return accepted, sampled, algebra, sweeps, convergence

    def test_plot_receives_every_claimed_dimensionless_convergence_and_localized_gate(self):
        # Break caught: a convergence caption can claim order and localized
        # validation while the plotting call passes only mesh/domain series.
        accepted, sampled, algebra, sweeps, convergence = self._figure_inputs()
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task11-2a-convergence-args-"
        ) as directory, mock.patch.object(run_2a, "plot_geometry"), mock.patch.object(
            run_2a, "plot_mode_components"
        ), mock.patch.object(run_2a, "plot_sweep"), mock.patch.object(
            run_2a, "_save_pair_figure"
        ), mock.patch.object(run_2a, "plot_convergence") as plot:
            run_2a._write_figures(
                Path(directory),
                accepted=accepted,
                sampled=sampled,
                algebra=algebra,
                sweeps=sweeps,
                convergence=convergence,
            )

        levels, metrics, thresholds = plot.call_args.args[:3]
        self.assertEqual(tuple(levels), ("accepted metric", "ideal zero"))
        self.assertEqual(
            tuple(metrics),
            (
                "mesh Δn_eff [1]",
                "domain Δn_eff [1]",
                "order Δn_eff [1]",
                "global Gram ||G-I||_F [1]",
                "FEM two-state residual [1]",
                "full/reduced max ||Δa||_2 [1]",
            ),
        )
        expected = {
            "mesh Δn_eff [1]": (0.03, 0.0),
            "domain Δn_eff [1]": (0.05, 0.0),
            # The order gate is max(even drift, odd drift); the fixture makes
            # the odd 8e-4 branch larger than the even 4e-4 branch.
            "order Δn_eff [1]": (0.0008, 0.0),
            "global Gram ||G-I||_F [1]": (2.5e-4, 0.0),
            "FEM two-state residual [1]": (4.0e-5, 0.0),
            "full/reduced max ||Δa||_2 [1]": (6.0e-6, 0.0),
        }
        for name, values in expected.items():
            np.testing.assert_allclose(metrics[name], values, rtol=0.0, atol=1e-12)
        self.assertEqual(thresholds, {name: 1e-3 for name in expected})

    def test_rendered_convergence_metadata_names_every_series_units_and_threshold(self):
        # Break caught: the accepted PNG can visually contain a generic curve
        # while its metadata still overclaims unnamed order/localized evidence.
        accepted, sampled, algebra, sweeps, convergence = self._figure_inputs()
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task11-2a-convergence-content-"
        ) as directory, mock.patch.object(run_2a, "plot_geometry"), mock.patch.object(
            run_2a, "plot_mode_components"
        ), mock.patch.object(run_2a, "plot_sweep"), mock.patch.object(
            run_2a,
            "_save_pair_figure",
            side_effect=lambda figure, *_: run_2a.plt.close(figure),
        ):
            root = Path(directory)
            run_2a._write_figures(
                root,
                accepted=accepted,
                sampled=sampled,
                algebra=algebra,
                sweeps=sweeps,
                convergence=convergence,
            )
            with Image.open(root / "2a_convergence.png") as image:
                image.load()
                description = image.info["Description"]
                self.assertIn("mesh, domain, order", description)
                self.assertIn("global Gram", description)
                self.assertIn("FEM two-state", description)
                self.assertIn("full-vs-reduced", description)
                self.assertIn("dimensionless", description)
                self.assertIn("strict threshold 1e-3", description)
                self.assertNotEqual(image.getextrema()[0], (255, 255))

    def test_single_order_point_does_not_invent_order_evidence_in_test_profile(self):
        # Break caught: the reduced real-solver profile has one order point,
        # so plotting a zero order drift would manufacture an unrun comparison.
        accepted, sampled, algebra, sweeps, convergence = self._figure_inputs()
        convergence = (*convergence[:2], {**convergence[2], "points": convergence[2]["points"][:1]})
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task11-2a-convergence-test-profile-"
        ) as directory, mock.patch.object(run_2a, "plot_geometry"), mock.patch.object(
            run_2a, "plot_mode_components"
        ), mock.patch.object(run_2a, "plot_sweep"), mock.patch.object(
            run_2a, "_save_pair_figure"
        ), mock.patch.object(run_2a, "plot_convergence") as plot:
            run_2a._write_figures(
                Path(directory),
                accepted=accepted,
                sampled=sampled,
                algebra=algebra,
                sweeps=sweeps,
                convergence=convergence,
            )

        metrics = plot.call_args.args[1]
        caption = plot.call_args.args[4]
        self.assertNotIn("order Δn_eff [1]", metrics)
        self.assertIn("order spot check not run in test profile", caption)


class RealUniformPairTest(TestCase):
    REQUIRED = (
        "2a_geometry.png",
        "2a_global_supermodes.png",
        "2a_localized_basis.png",
        "2a_transfer.png",
        "2a_gap_wavelength_sweeps.png",
        "2a_convergence.png",
        "2a_results.json",
        "2a_fields.npz",
        "2a_mesh.msh",
    )

    @classmethod
    def setUpClass(cls):
        cls.real_inventory = tuple(
            sorted(path.name for path in REAL_ASSET_DIRECTORY.iterdir() if path.is_file())
        )
        cls.asset_hashes_before = cls.hashes(REAL_ASSET_DIRECTORY, cls.real_inventory)
        cls.temporary = tempfile.TemporaryDirectory(
            dir=NOTES_ROOT,
            prefix="task9-2a-real-",
        )
        cls.output = Path(cls.temporary.name)
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        cls.cli_result = subprocess.run(
            [
                sys.executable,
                str((PAIR_DIRECTORY / "run_2a.py").resolve()),
                "--parameters",
                str(PARAMETERS_PATH),
                "--output-dir",
                str(cls.output),
                "--profile",
                "test",
            ],
            cwd=WORKSPACE_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if cls.cli_result.returncode != 0:
            raise AssertionError(cls.cli_result.stderr)
        cls.result = json.loads(
            (cls.output / "2a_results.json").read_text(encoding="utf-8")
        )
        cls.asset_hashes_after = cls.hashes(REAL_ASSET_DIRECTORY, cls.real_inventory)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @staticmethod
    def hashes(root: Path, names) -> dict[str, str]:
        return {
            name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in names
        }

    def test_exact_inventory_reopens_and_test_status_is_never_accepted(self):
        # Break caught: incomplete artifacts, corrupt outputs, or a reduced
        # real-solver profile being promoted as accepted production evidence.
        self.assertEqual({path.name for path in self.output.iterdir()}, set(self.REQUIRED))
        validate_artifact_inventory(self.output, self.REQUIRED)
        self.assertEqual(self.cli_result.returncode, 0, self.cli_result.stderr)
        self.assertEqual(self.result["status"], "test")
        self.assertEqual(self.result["inputs"]["parameter_status"], "implemented")
        self.assertEqual(self.result["experiment_id"], "2A")
        self.assertEqual(set(self.result["artifacts"]), set(self.REQUIRED))
        for name in self.REQUIRED[:6]:
            with Image.open(self.output / name) as image:
                self.assertGreater(image.width, 100)
                self.assertGreater(image.height, 100)
                self.assertIn("Experiment 2A", image.info.get("Description", ""))

    def test_real_isolated_guides_and_symmetric_pair_match_physical_contract(self):
        # Break caught: cloning result metadata instead of independently solving
        # both isolated 1C guides, or building overlapping/mis-gapped pair cores.
        isolated = self.result["inputs"]["isolated_guides"]
        self.assertEqual(set(isolated), {"guide_A", "guide_B"})
        self.assertLess(
            abs(isolated["guide_A"]["n_eff"]["real"] - isolated["guide_B"]["n_eff"]["real"]),
            1e-3,
        )
        for guide in isolated.values():
            self.assertAlmostEqual(guide["width_um"], 0.66, places=14)
            self.assertAlmostEqual(guide["height_um"], 0.30, places=14)
            self.assertGreater(guide["triangle_count"], 0)
            self.assertGreater(guide["material_cells"]["core"], 0)
            self.assertGreater(guide["material_cells"]["cladding"], 0)
            self.assertLess(guide["power_error"], 1e-6)
            self.assertLess(guide["algebraic_residual"], 1e-8)
            self.assertEqual(guide["source_convention"], "1C centred unit-power quasi-TE Gaussian")

        geometry = self.result["inputs"]["geometry"]
        self.assertAlmostEqual(geometry["measured_edge_gap_um"], 0.30, places=12)
        self.assertFalse(geometry["cores_overlap"])
        self.assertEqual(geometry["named_cores"], ["core_a", "core_b"])
        mesh = self.result["inputs"]["mesh"]
        self.assertGreater(mesh["triangle_count"], 0)
        self.assertGreater(mesh["material_cells"]["core_a"], 0)
        self.assertGreater(mesh["material_cells"]["core_b"], 0)
        self.assertGreater(mesh["material_cells"]["cladding"], 0)
        self.assertTrue(mesh["observed_mesh_size_statistics"])

    def test_global_pair_is_selected_by_full_vector_parity_and_has_real_fem_gates(self):
        # Break caught: selecting by beta ordering alone, discarding signed
        # parity, or reporting fields without power/residual/phase evidence.
        modes = self.result["modes"]
        self.assertEqual([mode["parity"] for mode in modes], ["even", "odd"])
        self.assertEqual([mode["classification"]["polarization"] for mode in modes], ["TE", "TE"])
        self.assertTrue(all(mode["classification"]["bound"] for mode in modes))
        self.assertGreater(modes[0]["full_vector_mirror_overlap"]["real"], 0.80)
        self.assertLess(modes[1]["full_vector_mirror_overlap"]["real"], -0.80)
        for mode in modes:
            self.assertLess(mode["power_error"], 1e-6)
            self.assertLess(mode["algebraic_residual"], 1e-8)
            self.assertGreater(mode["integrated_longitudinal_power_w"], 0.0)
            self.assertGreater(mode["phase_reference_integral"]["real"], 0.0)
            self.assertAlmostEqual(mode["phase_reference_integral"]["imag"], 0.0, places=8)

    def test_localized_basis_exports_complete_complex_algebra_and_closes(self):
        # Break caught: exporting only beta splitting, omitting E/H localized
        # fields, or relabelling numerical/unrepresented probability as loss.
        algebra = self.result["source"]["localized_basis"]
        self.assertLess(algebra["gram_deviation"], 1e-3)
        self.assertLess(algebra["two_state_basis_residual"], 1e-3)
        self.assertGreater(algebra["physical_target_basis_residual"], 1e-3)
        self.assertGreaterEqual(min(algebra["target_span_captured_powers"]), 0.80)
        self.assertAlmostEqual(
            min(algebra["target_span_captured_powers"]), 0.986, places=3
        )
        self.assertLess(algebra["full_global_vs_reduced_discrepancy"], 1e-3)
        self.assertGreaterEqual(algebra["Omega_per_um"], 0.0)
        self.assertTrue(math.isfinite(algebra["kappa_per_um"]))
        self.assertTrue(math.isfinite(algebra["delta_per_um"]))
        self.assertGreater(algebra["length_50_50_um"], 0.0)
        self.assertGreater(algebra["length_full_transfer_um"], 0.0)
        self.assertAlmostEqual(algebra["maximum_transferable_power"], 1.0, places=3)
        self.assertLess(algebra["isolated_to_onsite_discrepancy"], 0.1)
        self.assertLess(
            abs(
                algebra["delta_beta_per_um"]["real"]
                - (
                    algebra["beta_plus_per_um"]["real"]
                    - algebra["beta_minus_per_um"]["real"]
                )
            ),
            1e-12,
        )
        for matrix_name in ("global_gram", "localized_transform", "localized_gram", "B_local_per_um"):
            matrix = algebra[matrix_name]
            self.assertEqual(len(matrix), 2)
            self.assertEqual(len(matrix[0]), 2)

        ledger = self.result["source"]["channel_ledger"]
        self.assertAlmostEqual(ledger["desired_guide_power"], 1.0, places=12)
        self.assertAlmostEqual(ledger["unwanted_guided_power"], 0.0, places=12)
        self.assertAlmostEqual(ledger["leaky_or_radiative_probability"], 0.0, places=12)
        self.assertAlmostEqual(ledger["absorption"], 0.0, places=12)
        self.assertLess(ledger["numerical_residual"], 1e-3)
        self.assertAlmostEqual(ledger["closure"], 1.0, places=12)
        self.assertNotIn("propagation_loss", self.result["source"])

        with np.load(self.output / "2a_fields.npz", allow_pickle=False) as fields:
            for base in (
                "global_even_Ex",
                "global_even_Hy",
                "global_odd_Ex",
                "global_odd_Hy",
                "localized_A_Ex",
                "localized_A_Hy",
                "localized_B_Ex",
                "localized_B_Hy",
                "localized_transform",
                "global_gram",
                "B_local_per_um",
                "global_to_local_amplitudes",
                "reduced_local_amplitudes",
            ):
                self.assertIn(f"{base}_real", fields.files)
                self.assertIn(f"{base}_imag", fields.files)
                self.assertTrue(np.all(np.isfinite(fields[f"{base}_real"])))
                self.assertTrue(np.all(np.isfinite(fields[f"{base}_imag"])))
            self.assertGreater(np.max(np.abs(fields["localized_A_Ex_real"])), 1e6)
            signed = fields["global_even_Ex_real"]
            self.assertLess(np.min(signed), 0.0)
            self.assertGreater(np.max(signed), 0.0)

    def test_test_profile_sweeps_rebuild_device_points_and_reuse_phase_and_carrier(self):
        # Break caught: changing exact grids, reusing modes for device sweeps,
        # rebuilding source-only phase points, or using fewer/more carrier rules.
        np.testing.assert_array_equal(
            run_2a.PRODUCTION_RELATIVE_FREQUENCIES,
            np.asarray([-5, -3.75, -2.5, -1.25, 0, 1.25, 2.5, 3.75, 5]) * 1e-4,
        )
        self.assertEqual(run_2a.PRODUCTION_SWEEPS["edge_gap_um"], (0.25, 0.30, 0.40, 0.60, 0.80))
        self.assertEqual(run_2a.PRODUCTION_SWEEPS["width_mismatch_um"], (-0.04, 0.0, 0.04))
        self.assertEqual(run_2a.PRODUCTION_SWEEPS["wavelength_um"], (1.50, 1.55, 1.60))
        self.assertEqual(run_2a.PRODUCTION_SWEEPS["relative_phase_rad"], (0.0, math.pi / 2, math.pi))
        self.assertEqual(run_2a.PRODUCTION_MESH_SCALES, (1.50, 1.00, 0.75))
        self.assertEqual(run_2a.PRODUCTION_DOMAIN_SCALES, (0.80, 1.00, 1.25))

        sweeps = self.result["sweeps"]
        self.assertEqual(set(sweeps), {"edge_gap_um", "width_mismatch_um", "wavelength_um", "relative_phase_rad"})
        for name in ("edge_gap_um", "width_mismatch_um", "wavelength_um"):
            sweep = sweeps[name]
            self.assertEqual(sweep["basis_policy"], "mesh_and_modes_rebuilt")
            self.assertEqual(len(sweep["points"]), 2)
            self.assertTrue(all(point["solve_token"] != "accepted" for point in sweep["points"]))
            for point in sweep["points"]:
                self.assertEqual(len(point["tracking"]), 2)
                self.assertGreaterEqual(min(item["overlap"] for item in point["tracking"]), 0.80)
                self.assertGreaterEqual(point["projection_quality"]["minimum_retained_power"], 0.80)
                self.assertIn("maximum_transferable_power", point)
                gates = {gate["name"]: gate for gate in point["localized_gates"]}
                self.assertEqual(
                    set(gates),
                    {
                        "localized_gram_deviation",
                        "two_state_basis_residual",
                        "full_global_vs_reduced_discrepancy",
                    },
                )
                self.assertTrue(all(gate["passed"] for gate in gates.values()))

        mismatched = next(
            point
            for point in sweeps["width_mismatch_um"]["points"]
            if math.isclose(point["value"], 0.04, rel_tol=0.0, abs_tol=0.0)
        )
        self.assertAlmostEqual(
            mismatched["isolated_guides"]["guide_A"]["width_um"], 0.66, places=14
        )
        self.assertAlmostEqual(
            mismatched["isolated_guides"]["guide_B"]["width_um"], 0.70, places=14
        )
        self.assertGreater(abs(mismatched["delta_per_um"]), 1e-6)
        self.assertLess(mismatched["maximum_transferable_power"], 1.0 - 1e-6)
        self.assertIsNone(mismatched["length_full_transfer_um"])

        phase = sweeps["relative_phase_rad"]
        self.assertEqual(phase["basis_policy"], "accepted_global_and_localized_basis_reused")
        self.assertEqual(len(phase["points"]), 2)
        self.assertTrue(all(point["solve_token"] == "accepted" for point in phase["points"]))
        for point in phase["points"]:
            amplitudes = point["initial_amplitudes"]
            total = sum(value["real"] ** 2 + value["imag"] ** 2 for value in amplitudes)
            self.assertAlmostEqual(total, 1.0, places=12)

        spectrum = self.result["source"]["spectral_response"]
        self.assertEqual(spectrum["solve_tokens"], ["accepted"])
        self.assertEqual(spectrum["rebuilt_case_count"], 0)
        self.assertEqual(spectrum["reported_full_relative_span"], 1e-3)
        self.assertEqual(len(spectrum["localized_gates"]), 1)
        self.assertTrue(
            all(gate["passed"] for gate in spectrum["localized_gates"][0])
        )

    def test_convergence_and_specialized_localized_gates_all_pass(self):
        # Break caught: omitting the Gram/basis/evolution gates or comparing
        # the wrong convergence levels under the reduced real-solver profile.
        self.assertEqual([item["family"] for item in self.result["convergence"]], ["mesh_scale", "domain_scale", "order"])
        for family in self.result["convergence"]:
            for point in family["points"]:
                gates = {gate["name"]: gate for gate in point["localized_gates"]}
                self.assertEqual(
                    set(gates),
                    {
                        "localized_gram_deviation",
                        "two_state_basis_residual",
                        "full_global_vs_reduced_discrepancy",
                    },
                )
                self.assertTrue(all(gate["passed"] for gate in gates.values()))
        decisions = {item["name"]: item for item in self.result["acceptance"]}
        for name in (
            "mesh_neff_drift",
            "domain_neff_drift",
            "power_error",
            "eigenpair_residual",
            "tracked_overlap",
            "probability_closure_error",
            "localized_gram_deviation",
            "two_state_basis_residual",
            "full_global_vs_reduced_discrepancy",
        ):
            self.assertIn(name, decisions)
            self.assertTrue(decisions[name]["passed"], name)

    def test_point_seven_nine_tracking_preserves_prior_inventory_and_cleans_residue(self):
        # Break caught: accepting stale/low overlap metadata or replacing an
        # existing exact inventory before all numerical gates pass.
        with tempfile.TemporaryDirectory(
            dir=NOTES_ROOT, prefix="task9-2a-prior-"
        ) as directory:
            output = Path(directory)
            for name in self.REQUIRED:
                shutil.copy2(self.output / name, output / name)
            before = self.hashes(output, self.REQUIRED)
            injected = (
                TrackingAssignment(0, 0, 0.79, True, None),
                TrackingAssignment(1, 1, 0.99, True, None),
            )
            with mock.patch.object(run_2a, "track_modes", return_value=injected):
                with self.assertRaisesRegex(ConvergenceError, "tracked_overlap.*0.79"):
                    run_2a.run(PARAMETERS_PATH, output, profile="test")
            self.assertEqual(before, self.hashes(output, self.REQUIRED))
            self.assertEqual({path.name for path in output.iterdir()}, set(self.REQUIRED))
            validate_artifact_inventory(output, self.REQUIRED)

    def test_each_injected_rebuilt_localized_gate_preserves_prior_inventory(self):
        # Break caught: computing accepted-case localized gates only lets a
        # physically invalid rebuilt mismatch point replace prior valid bytes.
        real_analysis = run_2a._localized_analysis
        for analysis_key, failure_name in (
            ("gram_deviation", "localized_gram_deviation"),
            ("two_state_basis_residual", "two_state_basis_residual"),
            (
                "full_global_vs_reduced_discrepancy",
                "full_global_vs_reduced_discrepancy",
            ),
        ):
            with self.subTest(gate=failure_name), tempfile.TemporaryDirectory(
                dir=NOTES_ROOT, prefix="task9-2a-localized-prior-"
            ) as directory:
                output = Path(directory)
                for name in self.REQUIRED:
                    shutil.copy2(self.output / name, output / name)
                before = self.hashes(output, self.REQUIRED)

                def injected(*args, **kwargs):
                    analysis = real_analysis(*args, **kwargs)
                    if math.isclose(
                        float(analysis.get("guide_B_width_um", -1.0)),
                        0.70,
                        rel_tol=0.0,
                        abs_tol=1e-12,
                    ):
                        analysis = dict(analysis)
                        analysis[analysis_key] = 2e-3
                    return analysis

                with mock.patch.object(run_2a, "_localized_analysis", side_effect=injected):
                    with self.assertRaisesRegex(ConvergenceError, failure_name):
                        run_2a.run(PARAMETERS_PATH, output, profile="test")
                self.assertEqual(before, self.hashes(output, self.REQUIRED))
                self.assertEqual(
                    {path.name for path in output.iterdir()}, set(self.REQUIRED)
                )
                validate_artifact_inventory(output, self.REQUIRED)

    def test_result_semantics_assets_and_frozen_record_remain_untouched(self):
        # Break caught: naming uniform-guide numerical residual as physical
        # propagation loss or modifying the implemented baseline/asset tree.
        invalid = deepcopy(self.result)
        invalid["source"]["propagation_loss"] = 0.0
        with self.assertRaisesRegex(ValueError, "not propagation loss"):
            run_2a.validate_2a_result_semantics(invalid)
        run_2a.validate_2a_result_semantics(self.result)
        self.assertEqual(self.asset_hashes_before, self.asset_hashes_after)
        self.assertEqual(set(self.asset_hashes_after), {"README.md", *self.REQUIRED})
        parameters = json.loads(PARAMETERS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(parameters["status"], "implemented")


if __name__ == "__main__":
    import unittest

    unittest.main()
