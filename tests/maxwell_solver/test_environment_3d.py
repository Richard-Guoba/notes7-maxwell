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


def test_audit_writer_does_not_follow_a_planted_predictable_temp_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import verify_maxwell_3d

    output = tmp_path / "audit.json"
    victim = tmp_path / "victim.json"
    victim.write_text("preserve victim\n", encoding="utf-8")
    output.with_suffix(".json.tmp").symlink_to(victim)
    report = {"schema_version": 1, "status": "accepted"}
    monkeypatch.setattr(
        verify_maxwell_3d, "verify_environment", lambda *, serial: dict(report)
    )
    monkeypatch.setattr(
        verify_maxwell_3d,
        "_launch_two_rank_probe",
        lambda _environment: {"size": 2},
    )

    assert verify_maxwell_3d.main(["--output", str(output)]) == 0
    assert victim.read_text(encoding="utf-8") == "preserve victim\n"
    assert not output.is_symlink()
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "accepted"


def test_audit_writer_never_creates_parents_through_an_ancestor_symlink(
    tmp_path: Path,
) -> None:
    from scripts import verify_maxwell_3d

    victim = tmp_path / "victim"
    victim.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(victim, target_is_directory=True)
    output = linked / "new-parent" / "audit.json"

    with pytest.raises(ValueError, match="link"):
        verify_maxwell_3d._write_audit(
            output, {"schema_version": 1, "status": "accepted"}
        )

    assert tuple(victim.iterdir()) == ()


def test_audit_writer_rejects_frozen_notes_output_without_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import verify_maxwell_3d

    frozen = tmp_path / "frozen-notes"
    frozen.mkdir()
    marker = frozen / "marker.txt"
    marker.write_text("immutable\n", encoding="utf-8")
    monkeypatch.setattr(verify_maxwell_3d, "NOTES_ROOT", frozen, raising=False)

    with pytest.raises(ValueError, match="frozen Notes"):
        verify_maxwell_3d._write_audit(
            frozen / "audit.json",
            {"schema_version": 1, "status": "accepted"},
        )

    assert tuple(path.name for path in frozen.iterdir()) == ("marker.txt",)
    assert marker.read_text(encoding="utf-8") == "immutable\n"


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
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    completed = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
            "TMPDIR": str(temporary),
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
    assert evidence["command"][0] == "external:conda"
    assert evidence["command"][1:4] == ["create", "--yes", "--prefix"]
    assert evidence["command"][4] == ".environments/maxwell-3d"
    assert evidence["command"][-1] == "environments/maxwell-3d-explicit.lock.txt"
    assert evidence["conda_executable"] == "external:conda"
    assert evidence["exit_status"] == 17
    assert evidence["stdout"] == "fake stdout\n"
    assert evidence["stderr"] == "fake stderr\n"
    assert tuple(temporary.iterdir()) == ()


def test_bootstrap_failure_writer_does_not_follow_predictable_temp_symlink(
    tmp_path: Path,
) -> None:
    script = _bootstrap_fixture(tmp_path)
    fake_conda, record = _fake_conda(tmp_path, exit_status=17)
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    evidence = (
        tmp_path / "environments" / "linux-3d-native-failure-latest.json"
    )
    planted = evidence.with_suffix(".json.tmp")
    victim = tmp_path / "victim.json"
    victim.write_text("preserve victim\n", encoding="utf-8")
    planted.symlink_to(victim)

    completed = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
            "TMPDIR": str(temporary),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )

    assert completed.returncode == 17
    assert victim.read_text(encoding="utf-8") == "preserve victim\n"
    assert planted.is_symlink()
    assert json.loads(evidence.read_text(encoding="utf-8"))["exit_status"] == 17


def test_refresh_solver_failure_is_recorded_without_overwriting_prior_evidence(tmp_path):
    script = _bootstrap_fixture(tmp_path)
    prefix = tmp_path / ".environments" / "maxwell-3d"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(Path(sys.executable))
    (prefix / ".notes7-maxwell-ready").write_text("ready\n", encoding="utf-8")
    prior = tmp_path / "environments" / "linux-3d-native-failure.json"
    prior.write_text('{"attempt":"prior"}\n', encoding="utf-8")
    fake_conda, record = _fake_conda(tmp_path, exit_status=23)
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    completed = subprocess.run(
        ["bash", str(script), "--refresh-lock"],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
            "TMPDIR": str(temporary),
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
    assert evidence["command"][0] == "external:conda"
    assert evidence["command"][1] == "install"
    assert evidence["command"][4] == ".environments/maxwell-3d"
    assert evidence["conda_executable"] == "external:conda"
    assert recorded[0] == "install"
    assert tuple(temporary.iterdir()) == ()


def test_failure_path_redaction_consumes_the_complete_absolute_path(tmp_path):
    script = _bootstrap_fixture(tmp_path)
    fake_conda, record = _fake_conda(tmp_path, exit_status=17)
    fake_conda.write_text(
        fake_conda.read_text(encoding="utf-8").replace(
            "print('fake stdout')",
            "print('failure at /home/alpha/secret-marker')",
        ),
        encoding="utf-8",
    )
    temporary = tmp_path / "temporary"
    temporary.mkdir()

    completed = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
            "TMPDIR": str(temporary),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )

    assert completed.returncode == 17
    evidence = json.loads(
        (tmp_path / "environments" / "linux-3d-native-failure-latest.json").read_text()
    )
    assert evidence["stdout"] == "failure at <absolute-path>\n"


def test_solver_temporaries_are_cleaned_when_failure_evidence_writer_fails(tmp_path):
    script = _bootstrap_fixture(tmp_path)
    prefix = tmp_path / ".environments" / "maxwell-3d"
    (prefix / "bin").mkdir(parents=True)
    environment_python = prefix / "bin" / "python"
    environment_python.write_text("#!/usr/bin/env bash\nexit 99\n", encoding="utf-8")
    environment_python.chmod(0o755)
    fake_conda, record = _fake_conda(tmp_path, exit_status=23)
    temporary = tmp_path / "temporary"
    temporary.mkdir()

    completed = subprocess.run(
        ["bash", str(script), "--refresh-lock"],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(record),
            "TMPDIR": str(temporary),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )

    assert completed.returncode == 99
    assert tuple(temporary.iterdir()) == ()


@pytest.mark.parametrize(
    ("lock_status", "expected_install"),
    [(0, False), (3, False), (4, True)],
    ids=("matched-ready", "stale-marker", "inventory-drift"),
)
def test_existing_environment_bootstrap_executes_lock_reconciliation_branches(
    tmp_path, lock_status, expected_install
):
    script = _bootstrap_fixture(tmp_path)
    prefix = tmp_path / ".environments" / "maxwell-3d"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").symlink_to(Path(sys.executable))
    (prefix / ".notes7-maxwell-ready").write_text(
        '{"lock_sha256":"marker","inventory_sha256":"marker"}\n',
        encoding="utf-8",
    )
    verifier_record = tmp_path / "verifier-argv.json"
    verifier = tmp_path / "scripts" / "verify_maxwell_3d.py"
    verifier.write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['FAKE_VERIFIER_RECORD']).write_text(json.dumps(sys.argv[1:]))\n"
        "raise SystemExit(int(os.environ['FAKE_LOCK_STATUS']))\n",
        encoding="utf-8",
    )
    conda_record = tmp_path / "conda-calls.jsonl"
    fake_conda = tmp_path / "fake-conda"
    fake_conda.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "record = Path(os.environ['FAKE_CONDA_RECORD'])\n"
        "with record.open('a') as stream: stream.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if sys.argv[1:] == ['--version']:\n"
        "    print('conda fake 1.0'); raise SystemExit(0)\n"
        "if sys.argv[1] == 'list' and '--explicit' in sys.argv:\n"
        "    print('@EXPLICIT\\nhttps://example.invalid/python.conda'); raise SystemExit(0)\n"
        "if sys.argv[1] == 'list' and '--json' in sys.argv:\n"
        "    raise SystemExit(31)\n"
        "if sys.argv[1] == 'install':\n"
        "    raise SystemExit(29)\n"
        "raise SystemExit(97)\n",
        encoding="utf-8",
    )
    fake_conda.chmod(0o755)
    temporary = tmp_path / "temporary"
    temporary.mkdir()

    completed = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={
            **os.environ,
            "CONDA_EXE": str(fake_conda),
            "FAKE_CONDA_RECORD": str(conda_record),
            "FAKE_VERIFIER_RECORD": str(verifier_record),
            "FAKE_LOCK_STATUS": str(lock_status),
            "TMPDIR": str(temporary),
        },
        text=True,
        capture_output=True,
        check=False,
        timeout=20,
    )

    assert completed.returncode == (29 if expected_install else 1)
    calls = [json.loads(line) for line in conda_record.read_text().splitlines()]
    assert any(call[:2] == ["list", "--explicit"] for call in calls)
    assert any(call[0] == "install" for call in calls) is expected_install
    verifier_arguments = json.loads(verifier_record.read_text())
    assert "--lock-status" in verifier_arguments
    assert "--ready-marker" in verifier_arguments
    assert tuple(temporary.iterdir()) == ()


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


def test_explicit_inventory_requires_marker_and_normalizes_comments() -> None:
    from scripts import verify_maxwell_3d

    first = verify_maxwell_3d._parse_explicit_inventory(
        "# generated at A\n@EXPLICIT\nhttps://conda.example/a.conda\nhttps://conda.example/b.conda\n"
    )
    second = verify_maxwell_3d._parse_explicit_inventory(
        "# generated at B\n@EXPLICIT\nhttps://conda.example/a.conda\nhttps://conda.example/b.conda\n"
    )

    assert first == second == (
        "https://conda.example/a.conda",
        "https://conda.example/b.conda",
    )
    with pytest.raises(RuntimeError, match="@EXPLICIT"):
        verify_maxwell_3d._parse_explicit_inventory("https://conda.example/a.conda\n")


def test_explicit_inventory_comparison_rejects_drift() -> None:
    from scripts import verify_maxwell_3d

    lock = "@EXPLICIT\nhttps://conda.example/a.conda\n"
    actual = "@EXPLICIT\nhttps://conda.example/b.conda\n"

    with pytest.raises(RuntimeError, match="explicit lock inventory drift"):
        verify_maxwell_3d._explicit_lock_record(lock, actual)


def test_explicit_inventory_record_binds_lock_and_actual_inventory() -> None:
    from scripts import verify_maxwell_3d

    lock = "# lock comment\n@EXPLICIT\nhttps://conda.example/a.conda\n"
    actual = "# actual comment\n@EXPLICIT\nhttps://conda.example/a.conda\n"

    record = verify_maxwell_3d._explicit_lock_record(lock, actual)

    assert record["status"] == "matched"
    assert record["package_count"] == 1
    assert len(record["lock_sha256"]) == 64
    assert record["inventory_sha256"] == record["lock_inventory_sha256"]


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ({"lock_sha256": "a", "inventory_sha256": "b"}, True),
        ({"lock_sha256": "stale", "inventory_sha256": "b"}, False),
        ({"lock_sha256": "a", "inventory_sha256": "drift"}, False),
        ("20260818T000000Z", False),
    ],
)
def test_ready_marker_is_bound_to_lock_and_inventory(marker, expected) -> None:
    from scripts import verify_maxwell_3d

    assert (
        verify_maxwell_3d._ready_marker_matches(
            marker, lock_sha256="a", inventory_sha256="b"
        )
        is expected
    )


@pytest.mark.parametrize(
    ("stdout", "message"),
    [
        ("not-json\n", "malformed"),
        ('{"size": 1, "gathered_ranks": [0]}\n', "exactly two"),
        ('{"size": 2, "gathered_ranks": [0, 1]}\n{}\n', "exactly one"),
        ("", "missing"),
    ],
)
def test_two_rank_probe_parser_rejects_broken_singleton_or_ambiguous_output(
    stdout: str, message: str
) -> None:
    from scripts import verify_maxwell_3d

    with pytest.raises(RuntimeError, match=message):
        verify_maxwell_3d._parse_two_rank_probe_output(stdout)


def test_two_rank_probe_parser_accepts_one_exact_record() -> None:
    from scripts import verify_maxwell_3d

    record = verify_maxwell_3d._parse_two_rank_probe_output(
        '{"size": 2, "gathered_ranks": [0, 1], "scalar_type": "complex128"}\n'
    )

    assert record["size"] == 2
    assert record["gathered_ranks"] == [0, 1]


def test_two_rank_probe_cleans_process_group_on_unexpected_communicate_error(
    tmp_path, monkeypatch
) -> None:
    from scripts import verify_maxwell_3d

    class BrokenProcess:
        pid = 12345
        returncode = None

        def communicate(self, *, timeout):
            raise OSError("lost probe pipe")

    process = BrokenProcess()
    cleaned = []
    monkeypatch.setattr(
        verify_maxwell_3d.subprocess,
        "Popen",
        lambda *args, **kwargs: process,
    )
    monkeypatch.setattr(
        verify_maxwell_3d,
        "_terminate_process_group",
        lambda candidate: cleaned.append(candidate),
    )

    with pytest.raises(OSError, match="lost probe pipe"):
        verify_maxwell_3d._launch_two_rank_probe(tmp_path)
    assert cleaned == [process]


def test_two_rank_probe_cleans_process_group_when_success_output_is_malformed(
    tmp_path, monkeypatch
) -> None:
    from scripts import verify_maxwell_3d

    class MalformedProcess:
        pid = 22334
        returncode = 0

        @staticmethod
        def communicate(*, timeout):
            return "not-json\n", ""

    process = MalformedProcess()
    cleaned = []
    monkeypatch.setattr(
        verify_maxwell_3d.subprocess,
        "Popen",
        lambda *args, **kwargs: process,
    )
    monkeypatch.setattr(
        verify_maxwell_3d,
        "_terminate_process_group",
        lambda candidate: cleaned.append(candidate),
    )

    with pytest.raises(RuntimeError, match="malformed"):
        verify_maxwell_3d._launch_two_rank_probe(tmp_path)
    assert cleaned == [process]


def test_two_rank_probe_checks_process_group_after_valid_success(
    tmp_path, monkeypatch
) -> None:
    from scripts import verify_maxwell_3d

    class SuccessfulProcess:
        pid = 33445
        returncode = 0

        @staticmethod
        def communicate(*, timeout):
            return '{"size": 2, "gathered_ranks": [0, 1]}\n', ""

    process = SuccessfulProcess()
    cleaned = []
    monkeypatch.setattr(
        verify_maxwell_3d.subprocess,
        "Popen",
        lambda *args, **kwargs: process,
    )
    monkeypatch.setattr(
        verify_maxwell_3d,
        "_terminate_process_group",
        lambda candidate: cleaned.append(candidate),
    )

    assert verify_maxwell_3d._launch_two_rank_probe(tmp_path)["size"] == 2
    assert cleaned == [process]


def test_ready_marker_rejects_a_symlink_without_replacing_it(
    tmp_path,
) -> None:
    from scripts import verify_maxwell_3d

    inventory = "@EXPLICIT\nhttps://conda.example/a.conda\n"
    lock = tmp_path / "lock.txt"
    actual = tmp_path / "actual.txt"
    lock.write_text(inventory, encoding="utf-8")
    actual.write_text(inventory, encoding="utf-8")
    victim = tmp_path / "victim.json"
    victim.write_text("victim\n", encoding="utf-8")
    marker = tmp_path / "ready.json"
    marker.symlink_to(victim)

    assert verify_maxwell_3d._lock_status(lock, actual, marker, write_marker=True) == 4
    assert marker.is_symlink()
    assert victim.read_text(encoding="utf-8") == "victim\n"


def test_ready_marker_ignores_predictable_temp_symlink_without_touching_target(
    tmp_path,
) -> None:
    from scripts import verify_maxwell_3d

    inventory = "@EXPLICIT\nhttps://conda.example/a.conda\n"
    lock = tmp_path / "lock.txt"
    actual = tmp_path / "actual.txt"
    lock.write_text(inventory, encoding="utf-8")
    actual.write_text(inventory, encoding="utf-8")
    victim = tmp_path / "victim.json"
    victim.write_text("victim\n", encoding="utf-8")
    planted = tmp_path / "ready.json.tmp"
    planted.symlink_to(victim)
    marker = tmp_path / "ready.json"

    assert verify_maxwell_3d._lock_status(lock, actual, marker, write_marker=True) == 0
    assert marker.is_file() and not marker.is_symlink()
    assert planted.is_symlink()
    assert victim.read_text(encoding="utf-8") == "victim\n"


def test_process_group_cleanup_signals_descendants_after_launcher_exit(
    monkeypatch,
) -> None:
    from scripts import verify_maxwell_3d

    class ExitedLauncher:
        pid = 23456

        @staticmethod
        def poll():
            return 0

        @staticmethod
        def wait(*, timeout):
            return 0

    signals = []

    def killpg(process_group, signal_number):
        signals.append((process_group, signal_number))
        if signal_number == 0:
            raise ProcessLookupError

    monkeypatch.setattr(verify_maxwell_3d.os, "killpg", killpg)

    verify_maxwell_3d._terminate_process_group(ExitedLauncher())
    assert signals[0] == (23456, verify_maxwell_3d.signal.SIGTERM)


def test_unified_environment_audit_contains_serial_and_exact_two_rank_evidence(
    environment_audit,
) -> None:
    assert environment_audit["serial_assembly"]["rows"] > 0
    assert environment_audit["two_rank_probe"]["size"] == 2
    assert environment_audit["two_rank_probe"]["gathered_ranks"] == [0, 1]
    assert environment_audit["explicit_lock"]["status"] == "matched"


def test_bootstrap_reconciles_ready_environment_against_explicit_lock() -> None:
    script = (PROJECT_ROOT / "scripts/bootstrap_maxwell_3d.sh").read_text(
        encoding="utf-8"
    )

    assert "list --explicit --prefix" in script
    assert "lock_sha256" in script
    assert "inventory_sha256" in script
    assert "READY_MARKER" in script
