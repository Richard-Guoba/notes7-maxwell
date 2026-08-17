"""Shared real Task 14 cavity fixtures.

The session-scoped convergence fixture is intentionally shared by the
acceptance and visualization modules so the fine serial and two-rank solves
are not repeated within one pytest invocation.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from experiments.maxwell_solver.schema import load_case


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def task14_cavity_case():
    return load_case(PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json")


@pytest.fixture(scope="session")
def converged_cavity(task14_cavity_case):
    from experiments.maxwell_solver.backends.dolfinx_3d import converge_cavity

    return converge_cavity(task14_cavity_case)


@pytest.fixture(scope="session")
def fine_cavity_result(converged_cavity):
    return converged_cavity.fine


@pytest.fixture(scope="session")
def cavity_export(tmp_path_factory, fine_cavity_result, converged_cavity):
    from experiments.maxwell_solver.visualization.fields_3d import export_3d

    output = tmp_path_factory.mktemp("task14-cavity-export")
    records = export_3d(
        fine_cavity_result,
        output,
        convergence=converged_cavity,
    )
    return output, records
