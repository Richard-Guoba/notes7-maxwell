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
def task14_generator_source_identity():
    from scripts.qualify_maxwell_3d import current_generator_source_identity

    return current_generator_source_identity()


@pytest.fixture(scope="session")
def converged_cavity(task14_cavity_case, task14_generator_source_identity):
    from experiments.maxwell_solver.backends.dolfinx_3d import converge_cavity

    return converge_cavity(
        task14_cavity_case,
        expected_generator_source_identity=task14_generator_source_identity,
    )


@pytest.fixture(scope="session")
def fine_cavity_result(converged_cavity):
    return converged_cavity.fine


@pytest.fixture(scope="session")
def published_cavity_evidence(
    task14_cavity_case,
    converged_cavity,
    task14_generator_source_identity,
):
    from scripts.qualify_maxwell_3d import _DEFAULT_OUTPUT, publish_cavity_evidence

    return publish_cavity_evidence(
        task14_cavity_case,
        converged_cavity,
        _DEFAULT_OUTPUT,
        expected_generator_source_identity=task14_generator_source_identity,
    )


@pytest.fixture(scope="session")
def cavity_export(published_cavity_evidence):
    from experiments.maxwell_solver.visualization.fields_2d import ArtifactRecord
    from experiments.maxwell_solver.visualization.fields_3d import _INVENTORY

    records = tuple(
        ArtifactRecord(
            published_cavity_evidence / name,
            physical_meaning,
            units,
        )
        for name, (physical_meaning, units) in _INVENTORY.items()
    )
    return published_cavity_evidence, records
