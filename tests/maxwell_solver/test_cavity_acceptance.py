"""Real convergence, MPI equivalence, and smoke-publication tests."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

from dolfinx import fem
from mpi4py import MPI
import numpy as np
import pytest
import ufl

from experiments.maxwell_solver.artifacts.publication import find_cached_smoke
from experiments.maxwell_solver.backends.dolfinx_3d import (
    _convergence_metrics,
    _evaluate_cavity_gates,
    _validate_mpi_probe_record,
    _write_rank_zero_probe,
)
from scripts.qualify_maxwell_3d import publish_cavity_evidence
from scripts import qualify_maxwell_3d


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


def _fake_rejected_convergence(case, source_identity):
    def level(name: str, frequency: float):
        return SimpleNamespace(
            eigenfrequency_hz=frequency,
            analytic_frequency_hz=15.8e9,
            relative_error=0.2,
            eigenvalue=complex(1.0, 0.0),
            residual=1.0e-4,
            dof_count=100,
            field_energy=1.0,
            analytic_mode_overlap=0.5,
            component_energy_fractions={"x": 0.0, "y": 1.0, "z": 0.0},
            phase_reference=complex(1.0, 0.0),
            phase_reference_global_dof=1,
            mesh_metadata={"level": name},
            solver_metadata={"fixture": "injected-rejection"},
        )

    levels = tuple(
        level(name, frequency)
        for name, frequency in (
            ("coarse", 12.0e9),
            ("medium", 12.2e9),
            ("fine", 12.4e9),
        )
    )
    failure = "fine_frequency_relative_error: observed 0.2 must be < 0.02"
    return SimpleNamespace(
        coarse=levels[0],
        medium=levels[1],
        fine=levels[2],
        levels=levels,
        serial_mpi_relative_difference=0.1,
        serial_timings_seconds={"coarse": 1.0, "medium": 2.0, "fine": 3.0},
        mpi_wall_time_seconds=4.0,
        mpi_audit={
            "command": ["mpiexec", "-n", "2", "fixture"],
            "result": {"eigenfrequency_hz": 11.16e9},
        },
        metrics={"fine_frequency_relative_error": 0.2},
        decisions={
            "fine_frequency_relative_error": {
                "observed": 0.2,
                "operator": "lt",
                "limit": 0.02,
                "passed": False,
            }
        },
        failures=(failure,),
        accepted=False,
        materialized_case_json=json.dumps(
            case.materialized_record(), sort_keys=True, separators=(",", ":")
        ),
        generator_source_sha256=source_identity["aggregate_sha256"],
        generator_source_files=tuple(
            (entry["path"], entry["sha256"])
            for entry in source_identity["files"]
        ),
        generator_source_identity=source_identity,
    )


def _bundle_snapshot(directory: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.iterdir()
    }


def test_cli_preserves_injected_rejected_convergence_as_manifest_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.backends import dolfinx_3d
    from experiments.maxwell_solver.schema import load_case

    case_path = Path("cases/3d_pec_cavity_te101.json")
    case = load_case(case_path)
    source_identity = qualify_maxwell_3d.current_generator_source_identity()
    rejected = _fake_rejected_convergence(case, source_identity)
    monkeypatch.setattr(dolfinx_3d, "converge_cavity", lambda *args, **kwargs: rejected)
    monkeypatch.setattr(
        qualify_maxwell_3d,
        "_validate_mpi_probe_record",
        lambda record, **kwargs: record,
    )
    monkeypatch.setattr(
        qualify_maxwell_3d,
        "_convergence_metrics",
        lambda *args, **kwargs: dict(rejected.metrics),
    )
    monkeypatch.setattr(
        qualify_maxwell_3d,
        "_evaluate_cavity_gates",
        lambda metrics: SimpleNamespace(
            accepted=False,
            metrics=dict(rejected.metrics),
            decisions=dict(rejected.decisions),
            failures=tuple(rejected.failures),
        ),
    )

    exit_code = cli._solve_3d(case_path, tmp_path, workflow="converge")

    assert exit_code == 4
    emitted = json.loads(capsys.readouterr().out)
    destination = Path(emitted["artifact_directory"])
    assert destination.parent.parent == tmp_path / "_unaccepted"
    assert destination.is_dir()
    result = json.loads((destination / "result.json").read_text(encoding="utf-8"))
    validation = json.loads(
        (destination / "validation.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (destination / "manifest.json").read_text(encoding="utf-8")
    )
    assert result["status"] == "computed-unaccepted"
    assert "workflow" not in result
    assert [level["mesh_level"] for level in result["levels"]] == [
        "coarse",
        "medium",
        "fine",
    ]
    assert validation["accepted"] is False
    assert validation["failures"] == list(rejected.failures)
    assert {artifact["path"] for artifact in manifest["artifacts"]} == {
        "input.json",
        "result.json",
        "validation.json",
        "environment.json",
        "solver.log",
    }
    for artifact in manifest["artifacts"]:
        data = (destination / artifact["path"]).read_bytes()
        assert artifact["size"] == len(data)
        assert artifact["sha256"] == hashlib.sha256(data).hexdigest()
    before = _bundle_snapshot(destination)

    with pytest.raises(FileExistsError, match="unaccepted destination already exists"):
        cli._solve_3d(case_path, tmp_path, workflow="converge")
    assert _bundle_snapshot(destination) == before


def _valid_mpi_record(case_id: str = "3d_pec_cavity_te101") -> dict[str, object]:
    source_identity = {
        "algorithm": "sha256",
        "aggregate_sha256": "a" * 64,
        "files": [{"path": "generator.py", "sha256": "b" * 64}],
    }
    return {
        "schema_version": 1,
        "probe": "maxwell-cavity-mpi",
        "case_id": case_id,
        "mesh_level": "fine",
        "size": 2,
        "ranks": [0, 1],
        "rank_consistent": True,
        "mpi_library": "MPICH 4.3.2",
        "petsc_version": "3.24.5",
        "slepc_version": "3.24.3",
        "generator_source_identity": source_identity,
        "result": {
            "eigenfrequency_hz": 15.795e9,
            "analytic_frequency_hz": 15.800e9,
            "relative_error": 3.2e-4,
            "eigenvalue_real": 1.1e5,
            "eigenvalue_imag": 0.0,
            "residual": 1.0e-12,
            "global_dof_count": 152_366,
            "global_cell_count": 122_222,
            "constrained_dof_count": 21_042,
            "field_energy": 1.0,
            "analytic_mode_overlap": 0.998,
            "phase_reference_global_dof": 42,
            "component_energy_fractions": {
                "x": 0.001,
                "y": 0.998,
                "z": 0.001,
            },
        },
    }


def _validate_test_mpi_record(record: dict[str, object]) -> dict[str, object]:
    return _validate_mpi_probe_record(
        record,
        expected_size=2,
        mesh_level="fine",
        case_id="3d_pec_cavity_te101",
        mpi_library="MPICH 4.3.2",
        petsc_version="3.24.5",
        slepc_version="3.24.3",
        expected_generator_source_identity=_valid_mpi_record()[
            "generator_source_identity"
        ],
    )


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
    assert json.loads(convergence.materialized_case_json)["case_id"] == (
        "3d_pec_cavity_te101"
    )
    assert len(convergence.generator_source_sha256) == 64
    assert len(convergence.generator_source_files) >= 9
    assert all(len(path_hash) == 2 for path_hash in convergence.generator_source_files)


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
    assert audit["orchestration"]["timeout_seconds"] == 1200.0
    assert audit["orchestration"]["start_new_session"] is True
    assert audit["orchestration"]["python_no_user_site"] is True
    assert audit["orchestration"]["pythonpath"] == (
        "notes/07_photon_modes_waveguides_and_loss"
    )
    assert "TERM exact process group" in audit["orchestration"]["termination"]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("fine_frequency_relative_error", float("nan")),
        ("fine_frequency_relative_error", -1.0e-6),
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


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema_version", 2, "schema_version"),
        ("probe", "other", "probe name"),
        ("case_id", "other_case", "case_id"),
        ("mesh_level", "medium", "mesh level"),
        ("size", 1, "rank count"),
        ("ranks", [0, 0], "rank inventory"),
        ("rank_consistent", False, "rank consistency"),
        ("mpi_library", "Open MPI", "MPI library identity"),
        ("petsc_version", "0.0.0", "PETSc identity"),
        ("slepc_version", "0.0.0", "SLEPc identity"),
        (
            "generator_source_identity",
            {
                "algorithm": "sha256",
                "aggregate_sha256": "0" * 64,
                "files": [],
            },
            "generator source identity",
        ),
    ],
)
def test_valid_mpi_record_rejects_each_tampered_audit_field(
    field: str, value: object, message: str
) -> None:
    record = _valid_mpi_record()
    record[field] = value

    with pytest.raises(ValueError, match=message):
        _validate_test_mpi_record(record)


def test_fully_valid_mpi_record_is_accepted() -> None:
    assert _validate_test_mpi_record(_valid_mpi_record())["rank_consistent"] is True


def test_backend_identity_includes_active_finite_element_wrappers() -> None:
    versions = qualify_maxwell_3d.current_backend_versions()

    assert all(
        versions[name]
        for name in ("basix", "ufl", "petsc4py", "slepc4py")
    )
    assert versions["petsc"]
    assert versions["slepc"]
    assert versions["mpi_library"]


def test_convergence_requires_the_callers_stable_source_identity() -> None:
    from experiments.maxwell_solver.backends.dolfinx_3d import converge_cavity

    with pytest.raises(TypeError, match="expected_generator_source_identity"):
        converge_cavity(None)


def test_mpi_subprocess_timeout_terminates_its_exact_process_tree(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    child_pid = tmp_path / "child.pid"
    script = (
        "import pathlib, subprocess, sys, time; "
        "child=subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
        f"pathlib.Path({str(child_pid)!r}).write_text(str(child.pid)); "
        "time.sleep(60)"
    )
    with pytest.raises(RuntimeError, match="timed out"):
        dolfinx_3d._run_mpi_subprocess(
            [sys.executable, "-c", script], cwd=tmp_path, timeout_seconds=0.5
        )

    pid = int(child_pid.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 5.0
    while Path(f"/proc/{pid}").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not Path(f"/proc/{pid}").exists()


@pytest.mark.parametrize("timeout_seconds", [0.0, -1.0, float("nan"), float("inf")])
def test_mpi_subprocess_rejects_invalid_timeout_before_launch(
    tmp_path: Path, timeout_seconds: float
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    marker = tmp_path / "launched"
    command = [
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({str(marker)!r}).write_text('yes')",
    ]

    with pytest.raises(ValueError, match="finite and positive"):
        dolfinx_3d._run_mpi_subprocess(
            command, cwd=tmp_path, timeout_seconds=timeout_seconds
        )

    assert not marker.exists()


def test_keyboard_interrupt_cleans_owned_process_group_and_is_reraised(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    parent_pid = tmp_path / "parent.pid"
    child_pid = tmp_path / "child.pid"
    child_script = (
        "import os, pathlib, sys, time; "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
    )
    parent_script = (
        "import os, pathlib, subprocess, sys, time; "
        f"pathlib.Path({str(parent_pid)!r}).write_text(str(os.getpid())); "
        f"subprocess.Popen([sys.executable, '-c', {child_script!r}, {str(child_pid)!r}]); "
        "time.sleep(60)"
    )
    real_popen = subprocess.Popen

    class InterruptingProcess:
        def __init__(self, process):
            self._process = process
            self._interrupt = True

        def __getattr__(self, name):
            return getattr(self._process, name)

        def communicate(self, *args, **kwargs):
            if self._interrupt:
                self._interrupt = False
                deadline = time.monotonic() + 5.0
                while not child_pid.is_file() and time.monotonic() < deadline:
                    time.sleep(0.01)
                raise KeyboardInterrupt
            return self._process.communicate(*args, **kwargs)

    def interrupting_popen(*args, **kwargs):
        return InterruptingProcess(real_popen(*args, **kwargs))

    monkeypatch.setattr(dolfinx_3d.subprocess, "Popen", interrupting_popen)

    with pytest.raises(KeyboardInterrupt):
        dolfinx_3d._run_mpi_subprocess(
            [sys.executable, "-c", parent_script],
            cwd=tmp_path,
            timeout_seconds=30.0,
        )

    pids = [int(path.read_text(encoding="utf-8")) for path in (parent_pid, child_pid)]
    assert all(not Path(f"/proc/{pid}").exists() for pid in pids)


def test_timeout_kills_term_resistant_closed_pipe_descendant(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    child_pid = tmp_path / "resistant.pid"
    child_script = (
        "import os, pathlib, signal, sys, time; "
        "sink=os.open('/dev/null', os.O_WRONLY); os.dup2(sink, 1); os.dup2(sink, 2); "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
    )
    parent_script = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child_script!r}, {str(child_pid)!r}]); "
        "time.sleep(60)"
    )

    with pytest.raises(RuntimeError, match="timed out"):
        dolfinx_3d._run_mpi_subprocess(
            [sys.executable, "-c", parent_script],
            cwd=tmp_path,
            timeout_seconds=0.5,
        )

    pid = int(child_pid.read_text(encoding="utf-8"))
    assert not Path(f"/proc/{pid}").exists()


def test_early_exiting_session_leader_still_cleans_owned_descendant(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch loss of the owned PGID when its session leader exits before Popen returns."""
    from experiments.maxwell_solver.backends import dolfinx_3d

    child_pid = tmp_path / "early-leader-child.pid"
    child_script = (
        "import os, pathlib, signal, sys, time; "
        "sink=os.open('/dev/null', os.O_WRONLY); os.dup2(sink, 1); os.dup2(sink, 2); "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
    )
    leader_script = "\n".join(
        (
            "import pathlib, subprocess, sys, time",
            f"marker = pathlib.Path({str(child_pid)!r})",
            f"subprocess.Popen([sys.executable, '-c', {child_script!r}, str(marker)])",
            "deadline = time.monotonic() + 5",
            "while not marker.exists() and time.monotonic() < deadline:",
            "    time.sleep(.01)",
        )
    )
    real_popen = subprocess.Popen

    def delayed_popen(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        process.wait(timeout=10.0)
        assert child_pid.is_file()
        return process

    monkeypatch.setattr(dolfinx_3d.subprocess, "Popen", delayed_popen)

    try:
        with pytest.raises(RuntimeError, match="launcher exited"):
            dolfinx_3d._run_mpi_subprocess(
                [sys.executable, "-c", leader_script],
                cwd=tmp_path,
                timeout_seconds=5.0,
            )
        pid = int(child_pid.read_text(encoding="utf-8"))
        assert not Path(f"/proc/{pid}").exists()
    finally:
        if child_pid.is_file():
            pid = int(child_pid.read_text(encoding="utf-8"))
            if Path(f"/proc/{pid}").exists():
                os.kill(pid, signal.SIGKILL)


def test_unowned_process_group_is_never_group_signalled(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    real_popen = subprocess.Popen
    launched: list[int] = []

    def recording_popen(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        launched.append(process.pid)
        return process

    monkeypatch.setattr(dolfinx_3d.subprocess, "Popen", recording_popen)
    monkeypatch.setattr(
        dolfinx_3d.os, "getpgid", lambda pid: pid + 1
    )

    def forbidden_group_signal(*args, **kwargs):
        raise AssertionError("attempted to signal an unowned process group")

    monkeypatch.setattr(dolfinx_3d.os, "killpg", forbidden_group_signal)

    with pytest.raises(RuntimeError, match="own.*session.*process group"):
        dolfinx_3d._run_mpi_subprocess(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            cwd=tmp_path,
            timeout_seconds=0.1,
        )

    assert len(launched) == 1
    assert not Path(f"/proc/{launched[0]}").exists()


def test_real_mpiexec_timeout_leaves_no_running_rank_processes(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    script = (
        "from mpi4py import MPI; import os, pathlib, sys, time; "
        "pathlib.Path(sys.argv[1], f'rank-{MPI.COMM_WORLD.rank}.pid').write_text(str(os.getpid())); "
        "MPI.COMM_WORLD.Barrier(); time.sleep(60)"
    )
    command = [
        str(Path(sys.executable).parent / "mpiexec"),
        "-n",
        "2",
        sys.executable,
        "-c",
        script,
        str(tmp_path),
    ]
    with pytest.raises(RuntimeError, match="timed out"):
        dolfinx_3d._run_mpi_subprocess(
            command, cwd=tmp_path, timeout_seconds=3.0
        )

    pid_files = sorted(tmp_path.glob("rank-*.pid"))
    assert [path.name for path in pid_files] == ["rank-0.pid", "rank-1.pid"]
    rank_pids = [int(path.read_text(encoding="utf-8")) for path in pid_files]
    deadline = time.monotonic() + 5.0
    while any(Path(f"/proc/{pid}").exists() for pid in rank_pids) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert all(not Path(f"/proc/{pid}").exists() for pid in rank_pids)


def test_two_rank_world_is_rejected_before_qualification_work() -> None:
    command = [
        str(Path(sys.executable).parent / "mpiexec"),
        "-n",
        "2",
        sys.executable,
        "-c",
        (
            "from experiments.maxwell_solver.backends.dolfinx_3d import "
            "_require_singleton_world; "
            "_require_singleton_world('cavity convergence')"
        ),
    ]
    completed = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parents[2],
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    assert completed.returncode != 0
    assert "cavity convergence requires MPI.COMM_WORLD size 1" in (
        completed.stdout + completed.stderr
    )


def test_rank_zero_probe_rejects_linked_ancestor_and_mnt_policy(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target"
    child = target / "child"
    child.mkdir(parents=True)
    linked = tmp_path / "linked"
    linked.symlink_to(target, target_is_directory=True)

    with pytest.raises(ValueError, match="link"):
        _write_rank_zero_probe(
            linked / "child" / "probe.json",
            {"ok": True},
            trusted_root=tmp_path,
        )
    with pytest.raises(ValueError, match="/mnt"):
        _write_rank_zero_probe(Path("/mnt/task14/probe.json"), {"ok": True})

    assert not (child / "probe.json").exists()


def test_standalone_probe_cli_writes_to_verified_native_tmp_parent(
    tmp_path: Path,
) -> None:
    project_root = Path(__file__).resolve().parents[2]
    output = tmp_path / "cavity-mpi.json"
    command = [
        sys.executable,
        "-m",
        "experiments.maxwell_solver.backends.dolfinx_3d",
        "--case",
        str(project_root / "cases" / "3d_pec_cavity_te101.json"),
        "--mesh-level",
        "coarse",
        "--json-output",
        str(output),
    ]

    completed = subprocess.run(
        command,
        cwd=project_root,
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["case_id"] == "3d_pec_cavity_te101"
    assert record["size"] == 1
    assert record["ranks"] == [0]


def test_probe_cli_rejects_source_mutation_after_solve_before_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.artifacts import records
    from experiments.maxwell_solver.backends import dolfinx_3d

    source = tmp_path / "generator.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    relative_paths = ("generator.py",)

    monkeypatch.setattr(
        dolfinx_3d,
        "generator_source_identity",
        lambda _root: records.generator_source_identity(
            tmp_path, relative_paths
        ),
    )
    monkeypatch.setattr(
        dolfinx_3d,
        "verified_generator_snapshot",
        lambda _root, expected: records.verified_generator_snapshot(
            tmp_path, expected, relative_paths=relative_paths
        ),
    )
    monkeypatch.setattr(
        dolfinx_3d,
        "verify_generator_source_identity",
        lambda _root, expected, *, phase: records.verify_generator_source_identity(
            tmp_path,
            expected,
            relative_paths=relative_paths,
            phase=phase,
        ),
    )

    class Case:
        case_id = "3d_pec_cavity_te101"

    monkeypatch.setattr(dolfinx_3d, "load_case", lambda _path: Case())
    monkeypatch.setattr(
        dolfinx_3d, "solve_case", lambda _case, _level, _communicator: object()
    )
    probe_result = dict(_valid_mpi_record()["result"])

    def mutate_after_solve(_result, rank: int):
        source.write_text("VALUE = 2\n", encoding="utf-8")
        return {"rank": rank, **probe_result}

    monkeypatch.setattr(dolfinx_3d, "_probe_result", mutate_after_solve)
    output = tmp_path / "probe.json"

    with pytest.raises(RuntimeError, match="changed before MPI probe output"):
        dolfinx_3d.main(
            [
                "--case",
                str(tmp_path / "case.json"),
                "--mesh-level",
                "coarse",
                "--json-output",
                str(output),
            ]
        )

    assert not output.exists()


def test_mpi_environment_is_sanitized_without_dropping_mpi_state(monkeypatch) -> None:
    from experiments.maxwell_solver.backends import dolfinx_3d

    monkeypatch.setenv("PYTHONHOME", "/unsafe")
    monkeypatch.setenv("PYTHONPATH", "/unsafe")
    monkeypatch.setenv("PYTHONSTARTUP", "/unsafe/start.py")
    monkeypatch.setenv("HYDRA_IFACE", "lo")
    environment = dolfinx_3d._sanitized_mpi_environment()

    assert "PYTHONHOME" not in environment
    assert "PYTHONSTARTUP" not in environment
    assert environment["PYTHONNOUSERSITE"] == "1"
    assert environment["PYTHONPATH"].endswith(
        "notes/07_photon_modes_waveguides_and_loss"
    )
    assert environment["HYDRA_IFACE"] == "lo"


def test_rank_zero_probe_refuses_overwrite_and_links(tmp_path: Path) -> None:
    existing = tmp_path / "existing.json"
    existing.write_text("keep", encoding="utf-8")
    linked = tmp_path / "linked.json"
    linked.symlink_to(existing)

    with pytest.raises(FileExistsError, match="overwrite"):
        _write_rank_zero_probe(
            existing, {"status": "new"}, trusted_root=tmp_path
        )
    with pytest.raises(FileExistsError, match="overwrite"):
        _write_rank_zero_probe(
            linked, {"status": "new"}, trusted_root=tmp_path
        )

    assert existing.read_text(encoding="utf-8") == "keep"


def test_rank_zero_probe_cannot_escape_after_ancestor_swap(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver.artifacts import path_safety
    from experiments.maxwell_solver.backends import dolfinx_3d

    safe = tmp_path / "safe"
    parent = safe / "parent"
    parent.mkdir(parents=True)
    escape = tmp_path / "escape"
    (escape / "parent").mkdir(parents=True)
    displaced = tmp_path / "displaced"
    real_open = path_safety.open_owned_directory
    swapped = False

    def swap_after_open(path, *args, **kwargs):
        nonlocal swapped
        owned = real_open(path, *args, **kwargs)
        if Path(path) == parent and not swapped:
            swapped = True
            safe.rename(displaced)
            safe.symlink_to(escape, target_is_directory=True)
        return owned

    monkeypatch.setattr(dolfinx_3d, "open_owned_directory", swap_after_open)

    dolfinx_3d._write_rank_zero_probe(
        parent / "probe.json",
        {"status": "safe"},
        trusted_root=tmp_path,
    )

    assert json.loads(
        (displaced / "parent" / "probe.json").read_text(encoding="utf-8")
    ) == {"status": "safe"}
    assert not (escape / "parent" / "probe.json").exists()


def test_smoke_evidence_is_complete_hash_bound_and_reused_immutably(
    task14_cavity_case,
    converged_cavity,
    published_cavity_evidence,
) -> None:
    root = qualify_maxwell_3d._DEFAULT_OUTPUT

    first = published_cavity_evidence
    before = {
        path.name: path.read_bytes()
        for path in first.iterdir()
        if path.is_file()
    }
    second = publish_cavity_evidence(
        task14_cavity_case,
        converged_cavity,
        root,
        expected_generator_source_identity=converged_cavity.generator_source_identity,
    )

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
    source_identity = environment["generator_source_identity"]
    assert len(source_identity["aggregate_sha256"]) == 64
    assert len(source_identity["files"]) >= 9
    assert result["generator_source_identity"] == source_identity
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
        "field_metadata.json",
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
    metrics = _convergence_metrics(
        converged_cavity.coarse,
        failed_fine,
        converged_cavity.serial_mpi_relative_difference,
        converged_cavity.mpi_audit,
    )
    report = _evaluate_cavity_gates(metrics)
    failed = replace(
        converged_cavity,
        fine=failed_fine,
        metrics=report.metrics,
        decisions=report.decisions,
        failures=report.failures,
        accepted=report.accepted,
    )
    root = tmp_path / "wsl_validation"
    root.mkdir()

    with pytest.raises(RuntimeError, match="cavity smoke gates"):
        publish_cavity_evidence(
            task14_cavity_case,
            failed,
            root,
            expected_generator_source_identity=failed.generator_source_identity,
            trusted_root=tmp_path,
        )

    assert not (root / "_smoke").exists()


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("case", "materialized case identity"),
        ("source", "generator source identity"),
        ("difference", "serial/MPI relative difference"),
        ("mpi_frequency", "serial/MPI relative difference"),
        ("mpi_version", "PETSc identity"),
        ("metrics", "stored convergence metrics"),
    ],
)
def test_publication_rejects_mismatched_or_tampered_convergence(
    tmp_path: Path,
    task14_cavity_case,
    converged_cavity,
    mutation: str,
    message: str,
) -> None:
    case = task14_cavity_case
    convergence = converged_cavity
    expected_source_identity = converged_cavity.generator_source_identity
    if mutation == "case":
        case = replace(case, case_id="mismatched_case")
    elif mutation == "source":
        convergence = replace(convergence, generator_source_sha256="0" * 64)
    elif mutation == "difference":
        convergence = replace(convergence, serial_mpi_relative_difference=0.5)
    elif mutation == "mpi_frequency":
        audit = dict(convergence.mpi_audit)
        audit["result"] = dict(audit["result"])
        audit["result"]["eigenfrequency_hz"] *= 1.01
        convergence = replace(convergence, mpi_audit=audit)
    elif mutation == "mpi_version":
        audit = dict(convergence.mpi_audit)
        audit["petsc_version"] = "0.0.0"
        convergence = replace(convergence, mpi_audit=audit)
    elif mutation == "metrics":
        metrics = dict(convergence.metrics)
        metrics["fine_frequency_relative_error"] = 0.019
        convergence = replace(convergence, metrics=metrics)

    root = tmp_path / "wsl_validation"
    root.mkdir()
    with pytest.raises((RuntimeError, ValueError), match=message):
        publish_cavity_evidence(
            case,
            convergence,
            root,
            expected_generator_source_identity=expected_source_identity,
            trusted_root=tmp_path,
        )

    assert not (root / "_smoke").exists()


def test_qualifier_cache_hit_precedes_convergence_and_rendering(
    tmp_path: Path, task14_cavity_case, monkeypatch, capsys
) -> None:
    from experiments.maxwell_solver.artifacts.records import (
        build_manifest,
        case_fingerprint,
        write_json_record,
    )

    root = tmp_path / "wsl_validation"
    destination_parent = root / "_smoke" / task14_cavity_case.case_id
    destination_parent.mkdir(parents=True)
    versions = qualify_maxwell_3d.current_backend_versions()
    source_identity = qualify_maxwell_3d.current_generator_source_identity()
    fingerprint = case_fingerprint(
        task14_cavity_case,
        versions,
        environment_lock_sha256=qualify_maxwell_3d._sha256(qualify_maxwell_3d._LOCK),
        generator_source_identity=source_identity,
    )
    destination = destination_parent / fingerprint
    destination.mkdir()
    write_json_record(
        {
            "schema_version": 1,
            "status": "smoke-test",
            "case_fingerprint": fingerprint,
        },
        destination / "result.json",
    )
    manifest = build_manifest(
        destination,
        fingerprint,
        descriptions={
            "result.json": {"physical_meaning": "cache sentinel", "units": "mixed"}
        },
    )
    write_json_record(manifest, destination / "manifest.json")

    def forbidden(*args, **kwargs):
        raise AssertionError("cache hit reached numerical or rendering work")

    monkeypatch.setattr(qualify_maxwell_3d, "converge_cavity", forbidden)
    monkeypatch.setattr(qualify_maxwell_3d, "publish_cavity_evidence", forbidden)

    def stale_source(*args, **kwargs):
        raise RuntimeError("generator source changed before cache return")

    with monkeypatch.context() as context:
        context.setattr(
            qualify_maxwell_3d,
            "verify_generator_source_identity",
            stale_source,
        )
        with pytest.raises(RuntimeError, match="before cache return"):
            qualify_maxwell_3d.main(
                ["--output-root", str(root)], trusted_root=tmp_path
            )

    assert (
        qualify_maxwell_3d.main(
            ["--output-root", str(root)], trusted_root=tmp_path
        )
        == 0
    )
    assert str(destination) in capsys.readouterr().out


def test_qualifier_revalidates_cache_after_source_check(
    tmp_path: Path, task14_cavity_case, monkeypatch, capsys
) -> None:
    """Catch a whole-cache replacement during the final source verification."""
    from experiments.maxwell_solver.artifacts.records import (
        build_manifest,
        case_fingerprint,
        write_json_record,
    )

    root = tmp_path / "wsl_validation"
    destination_parent = root / "_smoke" / task14_cavity_case.case_id
    destination_parent.mkdir(parents=True)
    versions = qualify_maxwell_3d.current_backend_versions()
    source_identity = qualify_maxwell_3d.current_generator_source_identity()
    fingerprint = case_fingerprint(
        task14_cavity_case,
        versions,
        environment_lock_sha256=qualify_maxwell_3d._sha256(
            qualify_maxwell_3d._LOCK
        ),
        generator_source_identity=source_identity,
    )
    destination = destination_parent / fingerprint
    destination.mkdir()
    write_json_record(
        {
            "schema_version": 1,
            "status": "smoke-test",
            "case_fingerprint": fingerprint,
        },
        destination / "result.json",
    )
    manifest = build_manifest(
        destination,
        fingerprint,
        descriptions={
            "result.json": {"physical_meaning": "cache sentinel", "units": "mixed"}
        },
    )
    write_json_record(manifest, destination / "manifest.json")
    displaced = tmp_path / "source-checked-cache"
    real_verify = qualify_maxwell_3d.verify_generator_source_identity

    def replace_during_source_check(*args, **kwargs):
        result = real_verify(*args, **kwargs)
        if kwargs.get("phase") == "before cache return":
            destination.rename(displaced)
            destination.mkdir()
            (destination / "invalid.txt").write_text(
                "replacement", encoding="utf-8"
            )
        return result

    def forbidden_convergence(*args, **kwargs):
        raise AssertionError("cache replacement reached numerical work")

    monkeypatch.setattr(
        qualify_maxwell_3d,
        "verify_generator_source_identity",
        replace_during_source_check,
    )
    monkeypatch.setattr(
        qualify_maxwell_3d, "converge_cavity", forbidden_convergence
    )

    with pytest.raises(AssertionError, match="reached numerical work"):
        qualify_maxwell_3d.main(
            ["--output-root", str(root)], trusted_root=tmp_path
        )

    assert capsys.readouterr().out == ""
    assert (destination / "invalid.txt").read_text(encoding="utf-8") == "replacement"
    assert (displaced / "manifest.json").is_file()


def test_qualifier_requires_existing_link_free_native_parent(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ancestor does not exist"):
        qualify_maxwell_3d._validate_output_root(
            tmp_path / "missing-parent" / "wsl_validation",
            trusted_root=tmp_path,
        )
    with pytest.raises(ValueError, match="/mnt"):
        qualify_maxwell_3d._validate_output_root(Path("/mnt/task14-output"))


def test_qualifier_rejects_production_output_outside_validated_project_root(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="trusted native root"):
        qualify_maxwell_3d._validate_output_root(
            tmp_path / "outside",
            trusted_root=qualify_maxwell_3d.PROJECT_ROOT,
        )
