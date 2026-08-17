from __future__ import annotations

import math
import unittest

from experiments.common.convergence import (
    ConvergenceError,
    GateDecision,
    evaluate_convergence,
    require_all_gates,
)


class ConvergenceDecisionTest(unittest.TestCase):
    def _evaluate(self, **overrides):
        values = {
            "mesh_neff": (1.7000 + 1e-8j, 1.7005 + 1e-8j),
            "domain_neff": (1.7000 + 1e-8j, 1.7005 + 1e-8j),
            "power_errors": (5e-7, 9e-7),
            "residuals": (5e-9, 9e-9),
            "tracked_overlaps": (0.95, 0.81),
            "closure_errors": (5e-4, 9e-4),
        }
        values.update(overrides)
        return tuple(evaluate_convergence(**values))

    def test_passing_vectors_return_one_named_decision_for_every_shared_gate(self):
        decisions = self._evaluate()

        self.assertEqual(
            [decision.name for decision in decisions],
            [
                "mesh_neff_drift",
                "domain_neff_drift",
                "power_error",
                "eigenpair_residual",
                "tracked_overlap",
                "probability_closure_error",
            ],
        )
        self.assertTrue(all(decision.passed for decision in decisions))
        self.assertEqual(
            [(decision.operator, decision.threshold) for decision in decisions],
            [
                ("<", 1e-3),
                ("<", 1e-3),
                ("<", 1e-6),
                ("<", 1e-8),
                (">=", 0.80),
                ("<", 1e-3),
            ],
        )
        require_all_gates(decisions)

    def test_exact_strict_boundaries_fail_and_overlap_boundary_passes(self):
        decisions = self._evaluate(
            mesh_neff=(0.0 + 0j, 1e-3 + 0j),
            domain_neff=(0.0 + 0j, -1e-3 + 0j),
            power_errors=(1e-6,),
            residuals=(1e-8,),
            tracked_overlaps=(0.80,),
            closure_errors=(1e-3,),
        )
        by_name = {decision.name: decision for decision in decisions}

        self.assertFalse(by_name["mesh_neff_drift"].passed)
        self.assertFalse(by_name["domain_neff_drift"].passed)
        self.assertFalse(by_name["power_error"].passed)
        self.assertFalse(by_name["eigenpair_residual"].passed)
        self.assertTrue(by_name["tracked_overlap"].passed)
        self.assertFalse(by_name["probability_closure_error"].passed)

    def test_one_float_below_every_strict_threshold_passes(self):
        decisions = self._evaluate(
            mesh_neff=(0.0 + 0j, math.nextafter(1e-3, 0.0) + 0j),
            domain_neff=(0.0 + 0j, -math.nextafter(1e-3, 0.0) + 0j),
            power_errors=(math.nextafter(1e-6, 0.0),),
            residuals=(math.nextafter(1e-8, 0.0),),
            closure_errors=(math.nextafter(1e-3, 0.0),),
        )

        self.assertTrue(all(decision.passed for decision in decisions))

    def test_complex_neff_drift_uses_magnitude_not_only_real_part(self):
        decisions = self._evaluate(
            mesh_neff=(1.7 + 0j, 1.7 + 0.001j),
            domain_neff=(1.7 + 0j, 1.7 - 0.001j),
        )

        self.assertFalse(decisions[0].passed)
        self.assertFalse(decisions[1].passed)
        self.assertAlmostEqual(decisions[0].value, 1e-3, places=15)
        self.assertAlmostEqual(decisions[1].value, 1e-3, places=15)

    def test_require_all_gates_lists_every_failure(self):
        decisions = self._evaluate(
            power_errors=(2e-6,),
            residuals=(2e-8,),
            tracked_overlaps=(0.79,),
            closure_errors=(2e-3,),
        )

        with self.assertRaises(ConvergenceError) as raised:
            require_all_gates(decisions)

        message = str(raised.exception)
        for name in (
            "power_error",
            "eigenpair_residual",
            "tracked_overlap",
            "probability_closure_error",
        ):
            self.assertIn(name, message)

    def test_require_all_gates_accepts_driver_specific_decisions_at_exact_boundary(self):
        extra = (
            GateDecision("gram_deviation", 1e-3, "<", 1e-3, False),
            GateDecision("basis_residual", 1e-3, "<", 1e-3, False),
            GateDecision("full_reduced_discrepancy", 1e-3, "<", 1e-3, False),
        )

        with self.assertRaises(ConvergenceError) as raised:
            require_all_gates((*self._evaluate(), *extra))

        for decision in extra:
            self.assertIn(decision.name, str(raised.exception))

    def test_rejects_empty_nonfinite_or_out_of_range_vectors(self):
        invalid_cases = (
            {"mesh_neff": (1.7 + 0j,)},
            {"domain_neff": ()},
            {"power_errors": ()},
            {"residuals": (float("nan"),)},
            {"tracked_overlaps": (1.01,)},
            {"closure_errors": (-1e-4,)},
        )

        for overrides in invalid_cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    self._evaluate(**overrides)


if __name__ == "__main__":
    unittest.main()
