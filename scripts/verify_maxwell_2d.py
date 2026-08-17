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
        name: str((runtime_library_directory / name).resolve(strict=True))
        for name in ("libOpenGL.so.0", "libGLU.so.1")
    }
    return {
        "schema_version": 1,
        "status": "accepted",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "python": {
            "executable": str(Path(sys.executable).absolute()),
            "version": platform.python_version(),
            "version_info": list(sys.version_info[:3]),
            "prefix": str(Path(sys.prefix).resolve()),
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "dependencies": versions,
        "module_paths": module_paths,
        "blas_lapack": _numpy_configuration(),
        "runtime_libraries": runtime_libraries,
        "smoke": smoke,
        "command_history": {
            "verification": [sys.executable, *sys.argv],
            "working_directory": str(Path.cwd()),
            "bootstrap_logs": [str(path) for path in bootstrap_logs],
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        report = verify_environment()
    except Exception as error:
        print(f"2D environment verification failed: {error}", file=sys.stderr)
        return 1
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = arguments.output.with_suffix(arguments.output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(arguments.output)
    print(arguments.output)
    print(
        "2D environment accepted: "
        f"{report['smoke']['triangle_count']} triangles, "
        f"n_eff={report['smoke']['effective_index']:.6f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
