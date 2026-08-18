#!/usr/bin/env python3
"""Audit the isolated Linux FEMWELL environment with real smoke operations."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import importlib
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import secrets
import stat
import sys
import tempfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
for import_root in (PROJECT_ROOT, NOTES_ROOT):
    if str(import_root) not in sys.path:
        sys.path.insert(0, str(import_root))

from experiments.environment.verify_environment import (  # noqa: E402
    DIRECT_IMPORTS,
    run_mesh_and_mode_smoke,
    verify_imports,
)
from experiments.maxwell_solver.artifacts.path_safety import (  # noqa: E402
    _remove_owned_named_entry,
    open_owned_directory,
)
from experiments.maxwell_solver.artifacts.records import (  # noqa: E402
    _read_owned_file,
)


def _module_paths() -> dict[str, str]:
    paths: dict[str, str] = {}
    for module_name in DIRECT_IMPORTS:
        module = importlib.import_module(module_name)
        module_file = getattr(module, "__file__", None)
        if module_file is None:
            raise RuntimeError(f"Dependency has no inspectable path: {module_name}")
        paths[module_name] = str(Path(module_file).resolve())
    return paths


def _numpy_configuration() -> str:
    import numpy

    stream = io.StringIO()
    with redirect_stdout(stream):
        numpy.show_config()
    return stream.getvalue()


def _assert_isolated(module_paths: dict[str, str]) -> None:
    environment_root = Path(sys.prefix).resolve()
    project_root = PROJECT_ROOT.resolve()
    for module_name, raw_path in module_paths.items():
        module_path = Path(raw_path)
        if not (
            module_path.is_relative_to(environment_root)
            or module_path.is_relative_to(project_root)
        ):
            raise RuntimeError(
                f"Dependency escaped isolated environment: {module_name}={module_path}"
            )


def _portable_role_path(path: str | Path) -> str:
    resolved = Path(path).resolve(strict=True)
    environment = Path(sys.prefix).resolve(strict=True)
    project = PROJECT_ROOT.resolve(strict=True)
    if resolved.is_relative_to(environment):
        return f"environment:{resolved.relative_to(environment).as_posix()}"
    if resolved.is_relative_to(project):
        return f"project:{resolved.relative_to(project).as_posix()}"
    if resolved == Path("/usr/bin/python3.12"):
        return "system:usr/bin/python3.12"
    raise RuntimeError(f"path has no portable release role: {resolved}")


def _portable_configuration(text: str) -> str:
    return re.sub(
        r"(?<!:)(?:/home|/tmp|/mnt)/[^\s'\"]+",
        "<build-path>",
        text,
    )


def verify_environment() -> dict[str, object]:
    """Return a machine-readable audit, raising on any failed acceptance gate."""
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(f"Python 3.12 is required, found {platform.python_version()}")

    versions = verify_imports()
    if versions["femwell"] != "0.1.12":
        raise RuntimeError(f"FEMWELL 0.1.12 is required, found {versions['femwell']}")

    module_paths = _module_paths()
    _assert_isolated(module_paths)
    with tempfile.TemporaryDirectory(prefix="notes7-maxwell-2d-") as temporary:
        smoke = run_mesh_and_mode_smoke(Path(temporary))
    smoke["mesh_path"] = "temporary:smoke_mesh.msh"
    if smoke["triangle_count"] < 1:
        raise RuntimeError("Gmsh smoke produced no triangular cells")
    if not math.isfinite(smoke["effective_index"]):
        raise RuntimeError("FEMWELL smoke produced a non-finite effective index")

    log_directory = PROJECT_ROOT / "environments" / "logs"
    bootstrap_logs = sorted(log_directory.glob("bootstrap-maxwell-2d-*.log"))
    runtime_library_directory = (
        Path(sys.prefix) / ".runtime" / "usr" / "lib" / "x86_64-linux-gnu"
    )
    runtime_libraries = {
        name: _portable_role_path(runtime_library_directory / name)
        for name in ("libOpenGL.so.0", "libGLU.so.1")
    }
    return {
        "schema_version": 1,
        "status": "accepted",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "python": {
            "executable": _portable_role_path(sys.executable),
            "version": platform.python_version(),
            "version_info": list(sys.version_info[:3]),
            "prefix": "environment:maxwell-2d",
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "dependencies": versions,
        "module_paths": {
            name: _portable_role_path(path) for name, path in module_paths.items()
        },
        "blas_lapack": _portable_configuration(_numpy_configuration()),
        "runtime_libraries": runtime_libraries,
        "smoke": smoke,
        "command_history": {
            "verification": [
                "environment:bin/python",
                "scripts/verify_maxwell_2d.py",
                "--output",
                "environments/linux-2d-audit.json",
            ],
            "working_directory": "project:.",
            "bootstrap_logs": [
                f"project:{path.relative_to(PROJECT_ROOT).as_posix()}"
                for path in bootstrap_logs
            ],
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def _write_audit(path: Path, report: dict[str, object]) -> None:
    """Atomically replace one regular audit beneath a retained parent dirfd."""
    output = Path(path).absolute()
    resolved = output.resolve(strict=False)
    notes = Path(NOTES_ROOT).resolve(strict=False)
    if resolved == notes or notes in resolved.parents:
        raise ValueError(
            f"2D audit output must not be under frozen Notes tree: {output}"
        )
    encoded = (json.dumps(report, indent=2) + "\n").encode("utf-8")
    with open_owned_directory(
        output.parent,
        trusted_root=output.parent.parent,
        label="2D audit output parent",
    ) as parent:
        name = output.name
        if parent.exists(name) and not stat.S_ISREG(parent.lstat(name).st_mode):
            raise ValueError("2D audit output must be a regular file")
        temporary_name = f".{name}.tmp-{secrets.token_hex(12)}"
        parent.write_new_atomic(temporary_name, encoded)
        temporary_identity = parent.lstat(temporary_name)
        try:
            if parent.exists(name) and not stat.S_ISREG(parent.lstat(name).st_mode):
                raise ValueError("2D audit output must be a regular file")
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
            raise RuntimeError("2D audit changed during publication")


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        report = verify_environment()
    except Exception as error:
        print(f"2D environment verification failed: {error}", file=sys.stderr)
        return 1
    _write_audit(arguments.output, report)
    print(arguments.output)
    print(
        "2D environment accepted: "
        f"{report['smoke']['triangle_count']} triangles, "
        f"n_eff={report['smoke']['effective_index']:.6f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
