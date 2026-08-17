#!/usr/bin/env python3
"""Create immutable, manifest-verified PEC-cavity smoke evidence."""

from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
from pathlib import Path
import platform
import sys
import tempfile
from typing import Any, Mapping, Sequence

from mpi4py import MPI


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.maxwell_solver.artifacts.publication import (  # noqa: E402
    find_cached_smoke,
    publish_smoke,
)
from experiments.maxwell_solver.artifacts.records import (  # noqa: E402
    build_manifest,
    case_fingerprint,
    write_json_record,
)
from experiments.maxwell_solver.backends.dolfinx_3d import (  # noqa: E402
    CavityConvergence,
    CavityResult,
    _convergence_metrics,
    _evaluate_cavity_gates,
    converge_cavity,
)
from experiments.maxwell_solver.schema import load_case  # noqa: E402
from experiments.maxwell_solver.visualization.fields_3d import (  # noqa: E402
    export_3d,
)


_LOCK = PROJECT_ROOT / "environments" / "maxwell-3d-explicit.lock.txt"
_CASE = PROJECT_ROOT / "cases" / "3d_pec_cavity_te101.json"
_DEFAULT_OUTPUT = PROJECT_ROOT / "assets" / "experiments" / "wsl_validation"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError as error:
        raise RuntimeError(f"locked 3D dependency is missing: {name}") from error


def current_backend_versions() -> dict[str, str]:
    """Resolve every numerical and rendering dependency bound to evidence."""
    import dolfinx
    import matplotlib
    import meshio
    import numpy
    from petsc4py import PETSc
    import pyvista
    from slepc4py import SLEPc

    return {
        "python": platform.python_version(),
        "dolfinx": dolfinx.__version__,
        "petsc": ".".join(str(part) for part in PETSc.Sys.getVersion()),
        "slepc": ".".join(str(part) for part in SLEPc.Sys.getVersion()),
        "mpi4py": _package_version("mpi4py"),
        "mpi_library": MPI.Get_library_version().splitlines()[0],
        "numpy": numpy.__version__,
        "scipy": _package_version("scipy"),
        "gmsh": _package_version("gmsh"),
        "meshio": meshio.__version__,
        "pyvista": pyvista.__version__,
        "vtk": _package_version("vtk"),
        "matplotlib": matplotlib.__version__,
        "pillow": _package_version("pillow"),
        "h5py": _package_version("h5py"),
    }


def _validate_output_root(path: Path) -> Path:
    output = Path(path).absolute()
    current = output
    while True:
        if current.is_symlink():
            raise ValueError(f"output root contains a link: {current}")
        if current.parent == current:
            break
        current = current.parent
    resolved = output.resolve(strict=False)
    if resolved == Path("/mnt") or Path("/mnt") in resolved.parents:
        raise ValueError("3D evidence output must not resolve under /mnt")
    output.mkdir(parents=True, exist_ok=True)
    if output.is_symlink() or not output.is_dir():
        raise ValueError(f"output root must be a regular directory: {output}")
    return output


def _level_record(result: CavityResult) -> dict[str, Any]:
    return {
        "mesh_level": result.mesh_metadata["level"],
        "eigenfrequency_hz": result.eigenfrequency_hz,
        "analytic_frequency_hz": result.analytic_frequency_hz,
        "relative_error": result.relative_error,
        "eigenvalue": result.eigenvalue,
        "independent_algebraic_residual": result.residual,
        "global_dof_count": result.dof_count,
        "field_b_energy": result.field_energy,
        "analytic_te101_mass_overlap": result.analytic_mode_overlap,
        "component_energy_fractions": dict(result.component_energy_fractions),
        "phase_reference": result.phase_reference,
        "phase_reference_global_dof": result.phase_reference_global_dof,
        "mesh": dict(result.mesh_metadata),
        "solver": dict(result.solver_metadata),
    }


def _artifact_descriptions(rendered: Sequence[Any]) -> dict[str, dict[str, str]]:
    descriptions = {
        record.path.name: {
            "physical_meaning": record.physical_meaning,
            "units": record.units,
        }
        for record in rendered
    }
    descriptions.update(
        {
            "input.json": {
                "physical_meaning": "materialized locked PEC-cavity case",
                "units": "mixed; declared per quantity",
            },
            "result.json": {
                "physical_meaning": "three-level cavity result and MPI equivalence",
                "units": "mixed; declared per field",
            },
            "validation.json": {
                "physical_meaning": "metric-by-metric smoke acceptance decisions",
                "units": "mixed; declared per metric",
            },
            "environment.json": {
                "physical_meaning": "locked numerical and rendering environment identity",
                "units": "version identifiers and SHA-256",
            },
            "solver.log": {
                "physical_meaning": "portable execution commands and measured timings",
                "units": "text; seconds where stated",
            },
        }
    )
    return descriptions


def _solver_log(convergence: CavityConvergence, fingerprint: str) -> str:
    serial = convergence.serial_timings_seconds
    mpi_command = " ".join(convergence.mpi_audit["command"])
    return (
        "case_id=3d_pec_cavity_te101\n"
        "status=smoke-test\n"
        "research_experiment=false\n"
        f"case_fingerprint={fingerprint}\n"
        "serial_command=.environments/maxwell-3d/bin/python "
        "-m scripts.qualify_maxwell_3d\n"
        f"mpi_command={mpi_command}\n"
        f"coarse_wall_seconds={serial['coarse']:.9f}\n"
        f"medium_wall_seconds={serial['medium']:.9f}\n"
        f"fine_wall_seconds={serial['fine']:.9f}\n"
        f"mpi_fine_wall_seconds={convergence.mpi_wall_time_seconds:.9f}\n"
    )


def publish_cavity_evidence(
    case: Any,
    convergence: CavityConvergence,
    output_root: Path,
) -> Path:
    """Render, hash, and atomically publish one immutable smoke record."""
    output = _validate_output_root(output_root)
    metrics = _convergence_metrics(
        convergence.coarse,
        convergence.fine,
        convergence.serial_mpi_relative_difference,
        convergence.mpi_audit,
    )
    report = _evaluate_cavity_gates(metrics)
    if not report.accepted:
        raise RuntimeError(
            "cavity smoke gates failed: " + ", ".join(report.failures)
        )

    versions = current_backend_versions()
    lock_sha256 = _sha256(_LOCK)
    fingerprint = case_fingerprint(
        case,
        versions,
        environment_lock_sha256=lock_sha256,
    )
    cached = find_cached_smoke(output, case.case_id, fingerprint)
    if cached is not None:
        return cached

    with tempfile.TemporaryDirectory(
        dir=output, prefix=f".{case.case_id}-"
    ) as temporary:
        staging = Path(temporary)
        rendered = export_3d(
            convergence.fine,
            staging,
            convergence=convergence,
        )
        write_json_record(case.materialized_record(), staging / "input.json")
        write_json_record(
            {
                "schema_version": 1,
                "case_id": case.case_id,
                "analysis_type": case.analysis_type,
                "status": "smoke-test",
                "research_experiment": False,
                "case_fingerprint": fingerprint,
                "levels": [_level_record(result) for result in convergence.levels],
                "serial_mpi_relative_difference": (
                    convergence.serial_mpi_relative_difference
                ),
                "mpi_audit": dict(convergence.mpi_audit),
                "limitations": [
                    "analytically verifiable PEC cavity benchmark only",
                    "no ports, PML, radiation loss, or finite-device scattering",
                    "not an accepted Notes 7 research result",
                ],
            },
            staging / "result.json",
        )
        write_json_record(
            {
                "schema_version": 1,
                "status": "smoke-test",
                "accepted": report.accepted,
                "metrics": report.metrics,
                "decisions": report.decisions,
                "failures": report.failures,
            },
            staging / "validation.json",
        )
        write_json_record(
            {
                "schema_version": 1,
                "environment": "maxwell-3d",
                "lock": "environments/maxwell-3d-explicit.lock.txt",
                "lock_sha256": lock_sha256,
                "backend_versions": versions,
            },
            staging / "environment.json",
        )
        (staging / "solver.log").write_text(
            _solver_log(convergence, fingerprint), encoding="utf-8"
        )
        manifest = build_manifest(
            staging,
            fingerprint,
            descriptions=_artifact_descriptions(rendered),
        )
        write_json_record(manifest, staging / "manifest.json")
        return publish_smoke(
            staging, output, case.case_id, fingerprint
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=_CASE)
    parser.add_argument("--output-root", type=Path, default=_DEFAULT_OUTPUT)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    case = load_case(arguments.case)
    convergence = converge_cavity(case)
    destination = publish_cavity_evidence(case, convergence, arguments.output_root)
    print(destination.relative_to(PROJECT_ROOT) if destination.is_relative_to(PROJECT_ROOT) else destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
