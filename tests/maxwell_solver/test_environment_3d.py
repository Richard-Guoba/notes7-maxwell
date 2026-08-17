"""Integration contract for the isolated complex DOLFINx environment."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENVIRONMENT_ROOT = PROJECT_ROOT / ".environments" / "maxwell-3d"
ENVIRONMENT_PYTHON = ENVIRONMENT_ROOT / "bin" / "python"
ENVIRONMENT_MPIEXEC = ENVIRONMENT_ROOT / "bin" / "mpiexec"
VERIFIER = PROJECT_ROOT / "scripts" / "verify_maxwell_3d.py"


def _fake_conda(project_root: Path, exit_status: int) -> tuple[Path, Path]:
    """Create a controlled Conda executable that records one solver command."""
    record = project_root / "fake-conda-argv.json"
    executable = project_root / "fake-conda"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "record = Path(os.environ['FAKE_CONDA_RECORD'])\n"
        "if sys.argv[1:] == ['--version']:\n"
        "    print('conda fake 1.0')\n"
        "    raise SystemExit(0)\n"
        "record.write_text(json.dumps(sys.argv[1:]))\n"
        "print('fake stdout')\n"
        "print('fake stderr', file=sys.stderr)\n"
        f"raise SystemExit({exit_status})\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    return executable, record


def _bootstrap_fixture(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "environments").mkdir()
    shutil.copy2(PROJECT_ROOT / "scripts" / "bootstrap_maxwell_3d.sh", tmp_path / "scripts")
    (tmp_path / "environments" / "maxwell-3d-explicit.lock.txt").write_text(
        "@EXPLICIT\nhttps://example.invalid/python.conda\n", encoding="utf-8"
    )
    return tmp_path / "scripts" / "bootstrap_maxwell_3d.sh"


def test_default_bootstrap_consumes_exact_lock_and_records_create_failure(tmp_path):
    script = _bootstrap_fixture(tmp_path)
    fake_conda, record = _fake_conda(tmp_path, exit_status=17)
    completed = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert completed.returncode == 17
    argv = json.loads(record.read_text(encoding="utf-8"))
    assert argv[:3] == ["create", "--yes", "--prefix"]
    assert "--file" in argv
    assert argv[argv.index("--file") + 1].endswith("maxwell-3d-explicit.lock.txt")
    evidence = json.loads(
        (tmp_path / "environments" / "linux-3d-native-failure-latest.json").read_text(
            encoding="utf-8"
        )
    )
    assert evidence["command"] == [str(fake_conda), *argv]
    assert evidence["exit_status"] == 17
    assert evidence["stdout"] == "fake stdout\n"
    assert evidence["stderr"] == "fake stderr\n"


def test_refresh_solver_failure_is_recorded_without_overwriting_prior_evidence(tmp_path):
    script = _bootstrap_fixture(tmp_path)
    prefix = tmp_path / ".environments" / "maxwell-3d"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(Path(sys.executable))
    (prefix / ".notes7-maxwell-ready").write_text("ready\n", encoding="utf-8")
    prior = tmp_path / "environments" / "linux-3d-native-failure.json"
    prior.write_text('{"attempt":"prior"}\n', encoding="utf-8")
    fake_conda, record = _fake_conda(tmp_path, exit_status=23)
    completed = subprocess.run(
        ["bash", str(script), "--refresh-lock"],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert completed.returncode == 23
    assert json.loads(prior.read_text(encoding="utf-8")) == {"attempt": "prior"}
    evidence = json.loads(
        (tmp_path / "environments" / "linux-3d-native-failure-latest.json").read_text(
            encoding="utf-8"
        )
    )
    recorded = json.loads(record.read_text(encoding="utf-8"))
    assert evidence["command"] == [str(fake_conda), *recorded]
    assert recorded[0] == "install"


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
    petsc_version = environment_audit["petsc"]["version"]
    slepc_version = environment_audit["slepc"]["version"]
    assert petsc_version[:2] == slepc_version[:2]
    assert environment_audit["dolfinx"]["has_petsc4py"] is True


def test_probe_validation_accepts_equal_full_petsc_and_slepc_versions():
    from scripts import verify_maxwell_3d

    report = {
        "petsc": {"version": [3, 25, 4], "scalar_type": "complex128"},
        "slepc": {"version": [3, 25, 4]},
        "module_paths": {"petsc4py": str(ENVIRONMENT_ROOT / "site-packages/petsc4py.py")},
        "mpi_packages": [{"name": "mpich", "build_string": "h6f9170e_1"}],
        "python": {"prefix": str(ENVIRONMENT_ROOT.resolve())},
    }
    verify_maxwell_3d._validate_mpi_probe(report, size=2, ranks=[0, 1])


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
    assert records[0]["petsc_version"][:2] == records[0]["slepc_version"][:2]


def test_isolation_rejects_project_root_dependency_paths():
    from scripts import verify_maxwell_3d

    with pytest.raises(RuntimeError, match="escaped isolated environment"):
        verify_maxwell_3d._assert_isolated({"petsc4py": str(PROJECT_ROOT / "petsc4py.py")})


def test_one_rank_probe_is_rejected():
    completed = subprocess.run(
        [
            str(ENVIRONMENT_MPIEXEC),
            "-n",
            "1",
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
    assert completed.returncode != 0
    assert "exactly two ranks" in completed.stderr


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda report: report["petsc"].update({"scalar_type": "float64"}), "complex"),
        (
            lambda report: report["slepc"].update({"version": [3, 24, 9]}),
            "feature versions differ",
        ),
        (
            lambda report: report["module_paths"].update({"petsc4py": "/tmp/petsc4py.py"}),
            "escaped isolated environment",
        ),
        (
            lambda report: report["mpi_packages"].append({"name": "openmpi"}),
            "Open MPI",
        ),
    ],
)
def test_probe_validation_rejects_invalid_runtime_evidence(change, message):
    from scripts import verify_maxwell_3d

    report = {
        "petsc": {"version": [3, 25, 4], "scalar_type": "complex128"},
        "slepc": {"version": [3, 25, 1]},
        "module_paths": {"petsc4py": str(ENVIRONMENT_ROOT / "site-packages/petsc4py.py")},
        "mpi_packages": [{"name": "mpich", "build_string": "h6f9170e_1"}],
        "python": {"prefix": str(ENVIRONMENT_ROOT.resolve())},
    }
    change(report)
    with pytest.raises(RuntimeError, match=message):
        verify_maxwell_3d._validate_mpi_probe(report, size=2, ranks=[0, 1])
