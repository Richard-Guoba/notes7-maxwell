"""Real convergence, MPI equivalence, and smoke-publication tests."""

from __future__ import annotations

from dataclasses import replace
import json
import math
from pathlib import Path

from dolfinx import fem
from mpi4py import MPI
import numpy as np
import pytest
import ufl

from experiments.maxwell_solver.artifacts.publication import find_cached_smoke
from experiments.maxwell_solver.backends.dolfinx_3d import (
    _evaluate_cavity_gates,
    _validate_mpi_probe_record,
    _write_rank_zero_probe,
)
from scripts.qualify_maxwell_3d import publish_cavity_evidence


pytestmark = pytest.mark.maxwell_3d


def _independent_te101_overlap(result) -> float:
    mesh = result.mesh.mesh
    length_x, _, length_z = result.mesh.geometry.lengths_m
    coordinate = ufl.SpatialCoordinate(mesh)
    analytic = ufl.as_vector(
        (
            0.0,
            ufl.sin(math.pi * coordinate[0] / length_x)
            * ufl.sin(math.pi * coordinate[2] / length_z),
            0.0,
        )
    )
    product_local = fem.assemble_scalar(
        fem.form(ufl.inner(result.field, analytic) * ufl.dx)
    )
    analytic_energy_local = fem.assemble_scalar(
        fem.form(ufl.inner(analytic, analytic) * ufl.dx)
    )
    product = mesh.comm.allreduce(product_local, op=MPI.SUM)
    analytic_energy = mesh.comm.allreduce(
        analytic_energy_local, op=MPI.SUM
    ).real
    return float(abs(product) / math.sqrt(result.field_energy * analytic_energy))


def _passing_metrics() -> dict[str, object]:
    return {
        "coarse_frequency_relative_error": 5.0e-3,
        "fine_frequency_relative_error": 4.0e-4,
        "fine_algebraic_residual": 1.0e-12,
        "fine_b_energy": 1.0,
        "fine_te101_overlap": 0.99,
        "fine_global_dof_count": 152_366,
        "serial_mpi_relative_difference": 1.0e-13,
        "mpi_size": 2,
        "mpi_ranks": [0, 1],
        "mpi_rank_consistent": True,
    }


def test_cavity_acceptance_uses_real_three_level_and_two_rank_solves(
    converged_cavity,
) -> None:
    convergence = converged_cavity

    assert tuple(result.mesh_metadata["level"] for result in convergence.levels) == (
        "coarse",
        "medium",
        "fine",
    )
    assert np.isfinite(convergence.fine.relative_error)
    assert convergence.fine.relative_error < 0.02
    assert convergence.fine.relative_error < convergence.coarse.relative_error
    assert convergence.fine.residual < 1e-8
    assert convergence.fine.field_energy == pytest.approx(
        1.0, rel=1e-10, abs=1e-12
    )
    assert convergence.fine.dof_count <= 250_000
    assert convergence.serial_mpi_relative_difference < 1e-8
    assert set(convergence.serial_timings_seconds) == {"coarse", "medium", "fine"}
    assert all(value > 0.0 for value in convergence.serial_timings_seconds.values())
    assert convergence.mpi_wall_time_seconds > 0.0
    assert convergence.accepted
    assert not convergence.failures


def test_fine_field_independently_matches_analytic_te101(converged_cavity) -> None:
    independent = _independent_te101_overlap(converged_cavity.fine)

    assert independent > 0.95
    assert converged_cavity.fine.analytic_mode_overlap == pytest.approx(
        independent, rel=1e-11, abs=1e-12
    )


def test_mpi_audit_records_rank_consistent_fine_scalars(converged_cavity) -> None:
    audit = converged_cavity.mpi_audit

    assert audit["mesh_level"] == "fine"
    assert audit["size"] == 2
    assert audit["ranks"] == [0, 1]
    assert audit["rank_consistent"] is True
    assert audit["result"]["global_dof_count"] == converged_cavity.fine.dof_count
    assert audit["result"]["analytic_mode_overlap"] > 0.95
    assert audit["result"]["field_energy"] == pytest.approx(1.0, rel=1e-10)
    assert audit["result"]["residual"] < 1e-8
    assert audit["command"][:3] == [
        ".environments/maxwell-3d/bin/mpiexec",
        "-n",
        "2",
    ]
    assert all("/tmp" not in argument and "/home/guoba" not in argument for argument in audit["command"])


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("fine_frequency_relative_error", float("nan")),
        ("fine_algebraic_residual", float("inf")),
        ("fine_b_energy", 0.0),
        ("fine_te101_overlap", 0.95),
        ("fine_global_dof_count", 250_001),
        ("serial_mpi_relative_difference", 1e-8),
        ("mpi_rank_consistent", False),
    ],
)
def test_cavity_gates_reject_nonfinite_and_boundary_failures(name, value) -> None:
    metrics = _passing_metrics()
    metrics[name] = value

    report = _evaluate_cavity_gates(metrics)

    assert not report.accepted
    assert name in report.failures


def test_cavity_gates_reject_missing_metric() -> None:
    metrics = _passing_metrics()
    del metrics["fine_te101_overlap"]

    report = _evaluate_cavity_gates(metrics)

    assert not report.accepted
    assert "fine_te101_overlap" in report.failures


@pytest.mark.parametrize(
    "record",
    [
        {"schema_version": 1, "probe": "maxwell-cavity-mpi", "size": 1},
        {
            "schema_version": 1,
            "probe": "maxwell-cavity-mpi",
            "size": 2,
            "ranks": [0, 0],
            "rank_consistent": True,
            "result": {},
        },
        {
            "schema_version": 1,
            "probe": "maxwell-cavity-mpi",
            "size": 2,
            "ranks": [0, 1],
            "rank_consistent": False,
            "result": {},
        },
    ],
)
def test_invalid_mpi_output_or_rank_count_is_rejected(record) -> None:
    with pytest.raises(ValueError, match="MPI probe"):
        _validate_mpi_probe_record(record, expected_size=2, mesh_level="fine")


def test_rank_zero_probe_refuses_overwrite_and_links(tmp_path: Path) -> None:
    existing = tmp_path / "existing.json"
    existing.write_text("keep", encoding="utf-8")
    linked = tmp_path / "linked.json"
    linked.symlink_to(existing)

    with pytest.raises(FileExistsError, match="overwrite"):
        _write_rank_zero_probe(existing, {"status": "new"})
    with pytest.raises(FileExistsError, match="overwrite"):
        _write_rank_zero_probe(linked, {"status": "new"})

    assert existing.read_text(encoding="utf-8") == "keep"


def test_smoke_evidence_is_complete_hash_bound_and_reused_immutably(
    tmp_path: Path,
    task14_cavity_case,
    converged_cavity,
) -> None:
    root = tmp_path / "wsl_validation"
    root.mkdir()

    first = publish_cavity_evidence(task14_cavity_case, converged_cavity, root)
    before = {
        path.name: path.read_bytes()
        for path in first.iterdir()
        if path.is_file()
    }
    second = publish_cavity_evidence(task14_cavity_case, converged_cavity, root)

    assert second == first
    assert before == {
        path.name: path.read_bytes()
        for path in second.iterdir()
        if path.is_file()
    }
    result = json.loads((first / "result.json").read_text(encoding="utf-8"))
    environment = json.loads(
        (first / "environment.json").read_text(encoding="utf-8")
    )
    manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    names = {entry["path"] for entry in manifest["artifacts"]}
    assert result["status"] == "smoke-test"
    assert result["research_experiment"] is False
    assert environment["lock"] == "environments/maxwell-3d-explicit.lock.txt"
    assert len(environment["lock_sha256"]) == 64
    assert environment["backend_versions"]["dolfinx"]
    assert environment["backend_versions"]["pyvista"]
    assert {
        "input.json",
        "result.json",
        "validation.json",
        "environment.json",
        "solver.log",
        "geometry.png",
        "mesh.png",
        "electric_field.png",
        "phase.png",
        "field_vectors.png",
        "field_isosurface.png",
        "convergence.png",
        "fields.xdmf",
        "fields.h5",
    } <= names
    assert find_cached_smoke(
        root, task14_cavity_case.case_id, result["case_fingerprint"]
    ) == first


def test_failed_convergence_never_enters_smoke_cache(
    tmp_path: Path,
    task14_cavity_case,
    converged_cavity,
) -> None:
    failed_fine = replace(converged_cavity.fine, relative_error=0.02)
    failed = replace(converged_cavity, fine=failed_fine)
    root = tmp_path / "wsl_validation"
    root.mkdir()

    with pytest.raises(RuntimeError, match="cavity smoke gates"):
        publish_cavity_evidence(task14_cavity_case, failed, root)

    assert not (root / "_smoke").exists()
