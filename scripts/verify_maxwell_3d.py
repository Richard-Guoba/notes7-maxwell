#!/usr/bin/env python3
"""Verify the native MPICH, complex-scalar DOLFINx Maxwell environment."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import signal
import stat
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
LOCK_FILE = PROJECT_ROOT / "environments" / "maxwell-3d-explicit.lock.txt"
DIRECT_IMPORTS = (
    "dolfinx",
    "petsc4py",
    "slepc4py",
    "mpi4py",
    "gmsh",
    "meshio",
    "numpy",
    "scipy",
    "pyvista",
)


def _module_paths() -> dict[str, str]:
    paths: dict[str, str] = {}
    for name in DIRECT_IMPORTS:
        module = importlib.import_module(name)
        module_file = getattr(module, "__file__", None)
        if module_file is None:
            raise RuntimeError(f"Dependency has no inspectable path: {name}")
        paths[name] = str(Path(module_file).resolve())
    return paths


def _assert_isolated(module_paths: dict[str, str]) -> None:
    environment_root = Path(sys.prefix).resolve()
    for name, raw_path in module_paths.items():
        path = Path(raw_path).resolve()
        if not path.is_relative_to(environment_root):
            raise RuntimeError(f"Dependency escaped isolated environment: {name}={path}")


def _project_provenance() -> str:
    import experiments.maxwell_solver

    module_file = getattr(experiments.maxwell_solver, "__file__", None)
    if module_file is None:
        raise RuntimeError("Installed experiments.maxwell_solver has no inspectable path")
    path = Path(module_file).resolve()
    if not path.is_relative_to(PROJECT_ROOT.resolve()):
        raise RuntimeError(f"Local project escaped project root: {path}")
    return str(path)


def _conda_executable() -> str:
    configured = os.environ.get("CONDA_EXE")
    if configured and os.access(configured, os.X_OK):
        return configured
    discovered = shutil.which("conda")
    if discovered:
        return discovered
    raise RuntimeError("Conda executable not found; set CONDA_EXE or add conda to PATH")


def _conda_inventory(environment_root: Path) -> list[dict[str, str]]:
    conda = _conda_executable()
    completed = subprocess.run(
        [conda, "list", "--prefix", str(environment_root), "--json"],
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"conda list failed: {completed.stderr.strip()}")
    packages = json.loads(completed.stdout)
    return sorted(packages, key=lambda package: package["name"])


def _parse_explicit_inventory(text: str) -> tuple[str, ...]:
    """Parse one explicit Conda inventory, excluding unstable comments."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if "@EXPLICIT" not in lines:
        raise RuntimeError("explicit inventory is missing @EXPLICIT marker")
    marker_index = lines.index("@EXPLICIT")
    entries = tuple(line for line in lines[marker_index + 1 :] if not line.startswith("#"))
    if not entries:
        raise RuntimeError("explicit inventory contains no packages")
    if any(not entry.startswith(("https://", "http://", "file://")) for entry in entries):
        raise RuntimeError("explicit inventory contains a malformed package URL")
    if len(entries) != len(set(entries)):
        raise RuntimeError("explicit inventory contains duplicate packages")
    return entries


def _inventory_sha256(entries: tuple[str, ...]) -> str:
    encoded = json.dumps(entries, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _explicit_lock_record(lock_text: str, actual_text: str) -> dict[str, object]:
    """Require the actual prefix inventory to equal the committed explicit lock."""
    locked = _parse_explicit_inventory(lock_text)
    actual = _parse_explicit_inventory(actual_text)
    if locked != actual:
        locked_set = set(locked)
        actual_set = set(actual)
        raise RuntimeError(
            "explicit lock inventory drift: "
            f"missing={sorted(locked_set - actual_set)}, "
            f"unexpected={sorted(actual_set - locked_set)}, "
            f"order_changed={locked_set == actual_set}"
        )
    return {
        "status": "matched",
        "lock": "environments/maxwell-3d-explicit.lock.txt",
        "lock_sha256": hashlib.sha256(lock_text.encode("utf-8")).hexdigest(),
        "lock_inventory_sha256": _inventory_sha256(locked),
        "inventory_sha256": _inventory_sha256(actual),
        "package_count": len(actual),
    }


def _ready_marker_matches(
    marker: object, *, lock_sha256: str, inventory_sha256: str
) -> bool:
    return bool(
        isinstance(marker, dict)
        and marker.get("lock_sha256") == lock_sha256
        and marker.get("inventory_sha256") == inventory_sha256
    )


def _conda_explicit_inventory(environment_root: Path) -> str:
    completed = subprocess.run(
        [
            _conda_executable(),
            "list",
            "--explicit",
            "--prefix",
            str(environment_root),
        ],
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"conda list --explicit failed: {completed.stderr.strip()}")
    return completed.stdout


def _portable_role_path(path: str | Path, environment_root: Path) -> str:
    resolved = Path(path).resolve(strict=True)
    environment = environment_root.resolve(strict=True)
    project = PROJECT_ROOT.resolve(strict=True)
    if resolved.is_relative_to(environment):
        return f"environment:{resolved.relative_to(environment).as_posix()}"
    if resolved.is_relative_to(project):
        return f"project:{resolved.relative_to(project).as_posix()}"
    raise RuntimeError(f"path has no portable release role: {resolved}")


def _validate_mpi_probe(report: dict[str, object], *, size: int, ranks: list[int]) -> None:
    if size != 2 or ranks != [0, 1]:
        raise RuntimeError(f"MPI probe requires exactly two ranks [0, 1], got size={size}, ranks={ranks}")
    petsc = report["petsc"]
    slepc = report["slepc"]
    if not str(petsc["scalar_type"]).startswith("complex"):
        raise RuntimeError(f"PETSc must use complex scalars, found {petsc['scalar_type']}")
    if petsc["version"][:2] != slepc["version"][:2]:
        raise RuntimeError(
            f"PETSc/SLEPc feature versions differ: {petsc['version']} vs {slepc['version']}"
        )
    module_paths = report["module_paths"]
    if not all(
        isinstance(path, str) and path.startswith("environment:")
        for path in module_paths.values()
    ):
        _assert_isolated(module_paths)
    serialized = json.dumps(report["mpi_packages"]).lower()
    if "openmpi" in serialized:
        raise RuntimeError("Open MPI package found in MPI probe")
    if "mpich" not in serialized:
        raise RuntimeError("MPICH evidence is missing from MPI probe")


def _parse_two_rank_probe_output(stdout: str) -> dict[str, object]:
    """Require exactly one well-formed record proving ranks zero and one."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("two-rank probe record is missing")
    records: list[dict[str, object]] = []
    for line in lines:
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            raise RuntimeError("two-rank probe emitted malformed JSON") from error
        if not isinstance(value, dict):
            raise RuntimeError("two-rank probe emitted malformed JSON record")
        records.append(value)
    if len(records) != 1:
        raise RuntimeError(
            f"two-rank probe must emit exactly one record, found {len(records)}"
        )
    record = records[0]
    if record.get("size") != 2 or record.get("gathered_ranks") != [0, 1]:
        raise RuntimeError(
            "two-rank probe requires exactly two ranks [0, 1], "
            f"got size={record.get('size')}, ranks={record.get('gathered_ranks')}"
        )
    return record


def _terminate_process_group(process: subprocess.Popen[str]) -> None:
    """Bound cleanup of the exact process group created for an MPI probe."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        if process.poll() is None:
            process.wait(timeout=5)
        return
    try:
        if process.poll() is None:
            process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, 0)
    except ProcessLookupError:
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    if process.poll() is None:
        process.wait(timeout=5)


def _launch_two_rank_probe(environment_root: Path) -> dict[str, object]:
    command = [
        str(environment_root / "bin" / "mpiexec"),
        "-n",
        "2",
        str(Path(sys.executable).resolve()),
        str(Path(__file__).resolve()),
        "--mpi-probe",
    ]
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=180)
    except subprocess.TimeoutExpired as error:
        _terminate_process_group(process)
        raise RuntimeError("exact two-rank MPI probe timed out after 180 seconds") from error
    except BaseException:
        _terminate_process_group(process)
        raise
    if process.returncode != 0:
        _terminate_process_group(process)
        raise RuntimeError(
            "exact two-rank MPI probe failed: "
            f"exit={process.returncode}; stdout={stdout.strip()!r}; "
            f"stderr={stderr.strip()!r}"
        )
    try:
        record = _parse_two_rank_probe_output(stdout)
    except BaseException:
        _terminate_process_group(process)
        raise
    _terminate_process_group(process)
    return record


def _assert_mpich_only(packages: list[dict[str, str]]) -> list[dict[str, str]]:
    mpi_packages = [
        package
        for package in packages
        if "mpi" in package["name"].lower()
        or "mpi" in package.get("build_string", "").lower()
    ]
    serialized = json.dumps(mpi_packages).lower()
    if "openmpi" in serialized:
        raise RuntimeError("Open MPI package found in a strictly MPICH environment")
    if not any(package["name"] == "mpich" for package in packages):
        raise RuntimeError("MPICH package is missing")
    if not any("mpich" in json.dumps(package).lower() for package in mpi_packages):
        raise RuntimeError("No package build is bound to MPICH")
    return mpi_packages


def _assert_complex_core(packages: list[dict[str, str]]) -> dict[str, str]:
    builds: dict[str, str] = {}
    for name in ("petsc", "slepc"):
        matches = [package for package in packages if package["name"] == name]
        if len(matches) != 1:
            raise RuntimeError(f"Expected exactly one {name} package, found {matches}")
        build = matches[0].get("build_string", "")
        if "complex" not in build.lower():
            raise RuntimeError(f"{name} is not a complex build: {build}")
        builds[name] = build
    return builds


def _serial_assembly() -> dict[str, int]:
    import ufl
    from mpi4py import MPI
    from dolfinx import fem, mesh
    from dolfinx.fem import petsc as fem_petsc

    domain = mesh.create_unit_square(MPI.COMM_SELF, 2, 2)
    space = fem.functionspace(domain, ("Lagrange", 1))
    trial = ufl.TrialFunction(space)
    test = ufl.TestFunction(space)
    form = fem.form(
        ufl.inner(ufl.grad(trial), ufl.grad(test)) * ufl.dx
        + ufl.inner(trial, test) * ufl.dx
    )
    matrix = fem_petsc.assemble_matrix(form)
    matrix.assemble()
    rows, columns = matrix.getSize()
    if rows < 1 or columns < 1:
        raise RuntimeError("DOLFINx serial assembly produced an empty matrix")
    return {"rows": rows, "columns": columns}


def verify_environment(serial: bool) -> dict[str, object]:
    """Return the accepted environment audit; raise when any invariant fails."""
    import dolfinx
    import numpy as np
    from petsc4py import PETSc
    from slepc4py import SLEPc

    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(f"Python 3.12 is required, found {platform.python_version()}")
    if dolfinx.__version__ not in {"0.11.0", "0.11.0.post0"}:
        raise RuntimeError(f"DOLFINx 0.11.0 is required, found {dolfinx.__version__}")
    if not dolfinx.has_petsc4py:
        raise RuntimeError("DOLFINx was not built with petsc4py")
    if not np.issubdtype(PETSc.ScalarType, np.complexfloating):
        raise RuntimeError(f"PETSc must use complex scalars, found {PETSc.ScalarType}")
    petsc_version = PETSc.Sys.getVersion()
    slepc_version = SLEPc.Sys.getVersion()
    if petsc_version[:2] != slepc_version[:2]:
        raise RuntimeError(
            f"PETSc/SLEPc feature versions differ: {petsc_version} vs {slepc_version}"
        )

    module_paths = _module_paths()
    _assert_isolated(module_paths)
    project_module_path = _project_provenance()
    environment_root = Path(sys.prefix).resolve()
    lock_text = LOCK_FILE.read_text(encoding="utf-8")
    actual_explicit = _conda_explicit_inventory(environment_root)
    explicit_lock = _explicit_lock_record(lock_text, actual_explicit)
    packages = _conda_inventory(environment_root)
    mpi_packages = _assert_mpich_only(packages)
    complex_builds = _assert_complex_core(packages)
    smoke = _serial_assembly() if serial else None
    return {
        "schema_version": 1,
        "status": "accepted",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "python": {
            "executable": _portable_role_path(sys.executable, environment_root),
            "version": platform.python_version(),
            "version_info": list(sys.version_info[:3]),
            "prefix": "environment:maxwell-3d",
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
        "dependencies": {
            "dolfinx": dolfinx.__version__,
            "numpy": np.__version__,
        },
        "dolfinx": {"has_petsc4py": bool(dolfinx.has_petsc4py)},
        "petsc": {
            "version": list(petsc_version),
            "scalar_type": np.dtype(PETSc.ScalarType).name,
        },
        "slepc": {
            "version": list(slepc_version),
            "petsc_version": list(petsc_version),
        },
        "module_paths": {
            name: _portable_role_path(path, environment_root)
            for name, path in module_paths.items()
        },
        "project_provenance": _portable_role_path(
            project_module_path, environment_root
        ),
        "packages": packages,
        "mpi_packages": mpi_packages,
        "complex_core_builds": complex_builds,
        "serial_assembly": smoke,
        "explicit_lock": explicit_lock,
        "command_history": {
            "bootstrap": ["bash", "scripts/bootstrap_maxwell_3d.sh", "--refresh-lock"],
            "verification": [
                "environment:bin/python",
                "scripts/verify_maxwell_3d.py",
                "--output",
                "environments/linux-3d-audit.json",
            ],
            "mpi_probe": [
                "environment:bin/mpiexec",
                "-n",
                "2",
                "environment:bin/python",
                "scripts/verify_maxwell_3d.py",
                "--mpi-probe",
            ],
            "conda_executable": "external:conda",
        },
    }


def _run_mpi_probe() -> int:
    from mpi4py import MPI

    report = verify_environment(serial=False)
    communicator = MPI.COMM_WORLD
    ranks = communicator.gather(communicator.rank, root=0)
    if communicator.rank == 0:
        _validate_mpi_probe(report, size=communicator.size, ranks=ranks)
        print(
            json.dumps(
                {
                    "size": communicator.size,
                    "petsc_version": report["petsc"]["version"],
                    "slepc_version": report["slepc"]["version"],
                    "scalar_type": report["petsc"]["scalar_type"],
                    "gathered_ranks": ranks,
                },
                sort_keys=True,
            )
        )
    return 0


def _lock_status(
    lock_file: Path,
    actual_file: Path,
    ready_marker: Path | None,
    *,
    write_marker: bool,
) -> int:
    from experiments.maxwell_solver.artifacts.path_safety import (
        _remove_owned_named_entry,
        open_owned_directory,
    )
    from experiments.maxwell_solver.artifacts.records import _read_owned_file

    try:
        record = _explicit_lock_record(
            lock_file.read_text(encoding="utf-8"),
            actual_file.read_text(encoding="utf-8"),
        )
    except Exception as error:
        print(f"3D explicit lock verification failed: {error}", file=sys.stderr)
        return 4
    try:
        with ExitStack() as stack:
            marker_parent = None
            marker_name = None
            marker: object = None
            if ready_marker is not None:
                marker_path = Path(ready_marker).absolute()
                marker_name = marker_path.name
                marker_parent = stack.enter_context(
                    open_owned_directory(
                        marker_path.parent,
                        trusted_root=marker_path.parent.parent,
                        label="3D ready-marker parent",
                    )
                )
                if marker_parent.exists(marker_name):
                    if not stat.S_ISREG(marker_parent.lstat(marker_name).st_mode):
                        raise ValueError("3D ready marker must be a regular file")
                    try:
                        marker = json.loads(
                            _read_owned_file(marker_parent, marker_name).decode("utf-8")
                        )
                    except (UnicodeError, json.JSONDecodeError):
                        marker = None
            matched = _ready_marker_matches(
                marker,
                lock_sha256=str(record["lock_sha256"]),
                inventory_sha256=str(record["inventory_sha256"]),
            )
            record["ready_marker"] = "matched" if matched else "stale-or-missing"
            if write_marker:
                if marker_parent is None or marker_name is None:
                    raise RuntimeError("--write-ready-marker requires --ready-marker")
                if marker_parent.exists(marker_name) and not stat.S_ISREG(
                    marker_parent.lstat(marker_name).st_mode
                ):
                    raise ValueError("3D ready marker must be a regular file")
                payload = {
                    "schema_version": 1,
                    "status": "ready",
                    "verified_at": datetime.now(timezone.utc).isoformat(),
                    "lock_sha256": record["lock_sha256"],
                    "inventory_sha256": record["inventory_sha256"],
                    "package_count": record["package_count"],
                }
                encoded = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
                temporary_name = (
                    f".{marker_name}.tmp-{secrets.token_hex(12)}"
                )
                marker_parent.write_new_atomic(temporary_name, encoded)
                temporary_identity = marker_parent.lstat(temporary_name)
                try:
                    os.replace(
                        temporary_name,
                        marker_name,
                        src_dir_fd=marker_parent.fd,
                        dst_dir_fd=marker_parent.fd,
                    )
                    os.fsync(marker_parent.fd)
                except BaseException:
                    _remove_owned_named_entry(
                        marker_parent.fd,
                        temporary_name,
                        temporary_identity,
                        directory=False,
                    )
                    raise
                if _read_owned_file(marker_parent, marker_name) != encoded:
                    raise RuntimeError("3D ready marker changed during publication")
                record["ready_marker"] = "written"
                matched = True
    except (OSError, RuntimeError, ValueError) as error:
        print(f"3D ready-marker verification failed: {error}", file=sys.stderr)
        return 4
    print(json.dumps(record, sort_keys=True))
    return 0 if matched else 3


def _write_audit(path: Path, report: dict[str, object]) -> None:
    """Atomically replace one regular audit beneath a retained parent dirfd."""
    from experiments.maxwell_solver.artifacts.path_safety import (
        _remove_owned_named_entry,
        open_owned_directory,
    )
    from experiments.maxwell_solver.artifacts.records import _read_owned_file

    output = Path(path).absolute()
    resolved = output.resolve(strict=False)
    notes = Path(NOTES_ROOT).resolve(strict=False)
    if resolved == notes or notes in resolved.parents:
        raise ValueError(
            f"3D audit output must not be under frozen Notes tree: {output}"
        )
    encoded = (json.dumps(report, indent=2) + "\n").encode("utf-8")
    with open_owned_directory(
        output.parent,
        trusted_root=output.parent.parent,
        label="3D audit output parent",
    ) as parent:
        name = output.name
        if parent.exists(name) and not stat.S_ISREG(parent.lstat(name).st_mode):
            raise ValueError("3D audit output must be a regular file")
        temporary_name = f".{name}.tmp-{secrets.token_hex(12)}"
        parent.write_new_atomic(temporary_name, encoded)
        temporary_identity = parent.lstat(temporary_name)
        try:
            if parent.exists(name) and not stat.S_ISREG(parent.lstat(name).st_mode):
                raise ValueError("3D audit output must be a regular file")
            os.replace(
                temporary_name,
                name,
                src_dir_fd=parent.fd,
                dst_dir_fd=parent.fd,
            )
            os.fsync(parent.fd)
        except BaseException:
            _remove_owned_named_entry(
                parent.fd,
                temporary_name,
                temporary_identity,
                directory=False,
            )
            raise
        if _read_owned_file(parent, name) != encoded:
            raise RuntimeError("3D audit changed during publication")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--mpi-probe", action="store_true")
    parser.add_argument("--lock-status", action="store_true")
    parser.add_argument("--lock-file", type=Path)
    parser.add_argument("--actual-explicit", type=Path)
    parser.add_argument("--ready-marker", type=Path)
    parser.add_argument("--write-ready-marker", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.lock_status:
        if arguments.lock_file is None or arguments.actual_explicit is None:
            parser.error("--lock-status requires --lock-file and --actual-explicit")
        return _lock_status(
            arguments.lock_file,
            arguments.actual_explicit,
            arguments.ready_marker,
            write_marker=arguments.write_ready_marker,
        )
    if arguments.mpi_probe:
        try:
            return _run_mpi_probe()
        except Exception as error:
            print(f"3D MPI probe failed: {error}", file=sys.stderr)
            return 1
    if arguments.output is None:
        parser.error("--output is required unless --mpi-probe is selected")
    try:
        report = verify_environment(serial=True)
        report["two_rank_probe"] = _launch_two_rank_probe(Path(sys.prefix).resolve())
    except Exception as error:
        print(f"3D environment verification failed: {error}", file=sys.stderr)
        return 1
    _write_audit(arguments.output, report)
    print(arguments.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
