#!/usr/bin/env python3
"""Verify the native MPICH, complex-scalar DOLFINx Maxwell environment."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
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
    _assert_isolated(report["module_paths"])
    serialized = json.dumps(report["mpi_packages"]).lower()
    if "openmpi" in serialized:
        raise RuntimeError("Open MPI package found in MPI probe")
    if "mpich" not in serialized:
        raise RuntimeError("MPICH evidence is missing from MPI probe")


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
    packages = _conda_inventory(environment_root)
    mpi_packages = _assert_mpich_only(packages)
    complex_builds = _assert_complex_core(packages)
    smoke = _serial_assembly() if serial else None
    return {
        "schema_version": 1,
        "status": "accepted",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "python": {
            "executable": str(Path(sys.executable).resolve()),
            "version": platform.python_version(),
            "version_info": list(sys.version_info[:3]),
            "prefix": str(environment_root),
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
        "module_paths": module_paths,
        "project_provenance": project_module_path,
        "packages": packages,
        "mpi_packages": mpi_packages,
        "complex_core_builds": complex_builds,
        "serial_assembly": smoke,
        "command_history": {
            "bootstrap": ["bash", "scripts/bootstrap_maxwell_3d.sh", "--refresh-lock"],
            "verification": [sys.executable, *sys.argv],
            "mpi_probe": [
                str(environment_root / "bin" / "mpiexec"),
                "-n",
                "2",
                str(Path(sys.executable).resolve()),
                "scripts/verify_maxwell_3d.py",
                "--mpi-probe",
            ],
            "conda_executable": _conda_executable(),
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--mpi-probe", action="store_true")
    arguments = parser.parse_args(argv)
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
    except Exception as error:
        print(f"3D environment verification failed: {error}", file=sys.stderr)
        return 1
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = arguments.output.with_suffix(arguments.output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(arguments.output)
    print(arguments.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
