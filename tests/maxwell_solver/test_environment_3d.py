"""Integration contract for the isolated complex DOLFINx environment."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import numpy as np
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENVIRONMENT_ROOT = PROJECT_ROOT / ".environments" / "maxwell-3d"
ENVIRONMENT_PYTHON = ENVIRONMENT_ROOT / "bin" / "python"
ENVIRONMENT_MPIEXEC = ENVIRONMENT_ROOT / "bin" / "mpiexec"
VERIFIER = PROJECT_ROOT / "scripts" / "verify_maxwell_3d.py"


@pytest.fixture(scope="module")
def environment_audit(tmp_path_factory):
    assert ENVIRONMENT_PYTHON.is_file(), (
        f"missing isolated interpreter: {ENVIRONMENT_PYTHON}; "
        "run scripts/bootstrap_maxwell_3d.sh"
    )
    output = tmp_path_factory.mktemp("maxwell-3d-audit") / "audit.json"
    completed = subprocess.run(
        [str(ENVIRONMENT_PYTHON), str(VERIFIER), "--output", str(output)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return json.loads(output.read_text(encoding="utf-8"))


def test_environment_uses_python_312_and_dolfinx_011(environment_audit):
    assert environment_audit["status"] == "accepted"
    assert environment_audit["python"]["version_info"][:2] == [3, 12]
    assert environment_audit["dependencies"]["dolfinx"] in {"0.11.0", "0.11.0.post0"}


def test_petsc_is_complex(environment_audit):
    scalar_type = np.dtype(environment_audit["petsc"]["scalar_type"])
    assert np.issubdtype(scalar_type, np.complexfloating)


def test_dolfinx_and_slepc_share_petsc(environment_audit):
    assert environment_audit["petsc"]["version"][:2] == environment_audit["slepc"]["petsc_version"][:2]
    assert environment_audit["dolfinx"]["has_petsc4py"] is True


def test_two_rank_mpich_probe_reports_each_rank():
    assert ENVIRONMENT_MPIEXEC.is_file(), f"missing MPICH launcher: {ENVIRONMENT_MPIEXEC}"
    completed = subprocess.run(
        [
            str(ENVIRONMENT_MPIEXEC),
            "-n",
            "2",
            str(ENVIRONMENT_PYTHON),
            str(VERIFIER),
            "--mpi-probe",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    records = [json.loads(line) for line in completed.stdout.splitlines() if line.startswith("{")]
    assert len(records) == 1
    assert records[0]["size"] == 2
    assert records[0]["gathered_ranks"] == [0, 1]
    assert records[0]["scalar_type"] in {"complex64", "complex128"}
