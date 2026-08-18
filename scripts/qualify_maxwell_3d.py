#!/usr/bin/env python3
"""Create immutable, manifest-verified PEC-cavity smoke evidence."""

from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import json
import math
from pathlib import Path
import platform
import sys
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
    canonical_json_bytes,
    case_fingerprint,
    generator_source_identity,
    verify_generator_source_identity,
    write_json_record,
)
from experiments.maxwell_solver.artifacts.path_safety import (  # noqa: E402
    OwnedDirectory,
    open_owned_directory,
)
from experiments.maxwell_solver.backends.dolfinx_3d import (  # noqa: E402
    CavityConvergence,
    CavityResult,
    _convergence_metrics,
    _evaluate_cavity_gates,
    _require_singleton_world,
    _validate_mpi_probe_record,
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
    import basix
    import dolfinx
    import matplotlib
    import meshio
    import numpy
    import petsc4py
    from petsc4py import PETSc
    import pyvista
    import slepc4py
    from slepc4py import SLEPc
    import ufl

    return {
        "python": platform.python_version(),
        "basix": basix.__version__,
        "dolfinx": dolfinx.__version__,
        "ufl": ufl.__version__,
        "petsc": ".".join(str(part) for part in PETSc.Sys.getVersion()),
        "petsc4py": petsc4py.__version__,
        "slepc": ".".join(str(part) for part in SLEPc.Sys.getVersion()),
        "slepc4py": slepc4py.__version__,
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


def current_generator_source_identity() -> dict[str, Any]:
    """Return the local generator-source identity bound into this run."""
    return generator_source_identity(PROJECT_ROOT)


def _validate_output_root(
    path: Path,
    *,
    trusted_root: Path = PROJECT_ROOT,
) -> OwnedDirectory:
    output = Path(path) if Path(path).is_absolute() else Path.cwd() / Path(path)
    return open_owned_directory(
        output,
        trusted_root=trusted_root,
        label="3D evidence output root",
        create=True,
    )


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
    output_root: Path | OwnedDirectory,
    *,
    expected_generator_source_identity: Mapping[str, Any],
    trusted_root: Path = PROJECT_ROOT,
) -> Path:
    """Render, hash, and atomically publish one immutable smoke record."""
    source_identity = json.loads(
        canonical_json_bytes(expected_generator_source_identity)
    )
    verify_generator_source_identity(
        PROJECT_ROOT, source_identity, phase="before publication work"
    )
    if isinstance(output_root, OwnedDirectory):
        return _publish_cavity_evidence_owned(
            case, convergence, output_root, source_identity
        )
    with _validate_output_root(output_root, trusted_root=trusted_root) as output:
        return _publish_cavity_evidence_owned(
            case, convergence, output, source_identity
        )


def _publish_cavity_evidence_owned(
    case: Any,
    convergence: CavityConvergence,
    output: OwnedDirectory,
    source_identity: Mapping[str, Any],
) -> Path:
    versions = current_backend_versions()
    current_case_json = canonical_json_bytes(case.materialized_record()).decode(
        "utf-8"
    )
    if convergence.materialized_case_json != current_case_json:
        raise ValueError("convergence materialized case identity does not match")
    expected_files = tuple(
        (entry["path"], entry["sha256"]) for entry in source_identity["files"]
    )
    if (
        convergence.generator_source_sha256
        != source_identity["aggregate_sha256"]
        or convergence.generator_source_files != expected_files
    ):
        raise ValueError("convergence generator source identity is stale")

    mpi_audit = _validate_mpi_probe_record(
        convergence.mpi_audit,
        expected_size=2,
        mesh_level="fine",
        case_id=case.case_id,
        mpi_library=versions["mpi_library"],
        petsc_version=versions["petsc"],
        slepc_version=versions["slepc"],
        expected_generator_source_identity=source_identity,
    )
    mpi_frequency = float(mpi_audit["result"]["eigenfrequency_hz"])
    recomputed_difference = abs(
        convergence.fine.eigenfrequency_hz - mpi_frequency
    ) / abs(convergence.fine.eigenfrequency_hz)
    if not math.isclose(
        convergence.serial_mpi_relative_difference,
        recomputed_difference,
        rel_tol=1e-13,
        abs_tol=1e-18,
    ):
        raise ValueError("stored serial/MPI relative difference does not match raw frequencies")
    metrics = _convergence_metrics(
        convergence.coarse,
        convergence.fine,
        recomputed_difference,
        mpi_audit,
    )
    report = _evaluate_cavity_gates(metrics)
    if dict(convergence.metrics) != metrics:
        raise ValueError("stored convergence metrics do not match raw results")
    if (
        dict(convergence.decisions) != report.decisions
        or tuple(convergence.failures) != report.failures
        or convergence.accepted is not report.accepted
    ):
        raise ValueError("stored convergence gate audit does not match raw results")
    if not report.accepted:
        raise RuntimeError(
            "cavity smoke gates failed: " + ", ".join(report.failures)
        )

    lock_sha256 = _sha256(_LOCK)
    fingerprint = case_fingerprint(
        case,
        versions,
        environment_lock_sha256=lock_sha256,
        generator_source_identity=source_identity,
    )
    cached = find_cached_smoke(output, case.case_id, fingerprint)
    if cached is not None:
        verify_generator_source_identity(
            PROJECT_ROOT, source_identity, phase="before cache return"
        )
        cached = find_cached_smoke(output, case.case_id, fingerprint)
        if cached is not None:
            return cached

    with output.temporary(prefix=f"{case.case_id}-") as staging:
        staging_path = staging.kernel_path
        rendered = export_3d(
            convergence.fine,
            staging,
            convergence=convergence,
        )
        write_json_record(case.materialized_record(), staging_path / "input.json")
        write_json_record(
            {
                "schema_version": 1,
                "case_id": case.case_id,
                "analysis_type": case.analysis_type,
                "status": "smoke-test",
                "research_experiment": False,
                "case_fingerprint": fingerprint,
                "generator_source_identity": source_identity,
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
            staging_path / "result.json",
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
            staging_path / "validation.json",
        )
        write_json_record(
            {
                "schema_version": 1,
                "environment": "maxwell-3d",
                "lock": "environments/maxwell-3d-explicit.lock.txt",
                "lock_sha256": lock_sha256,
                "backend_versions": versions,
                "generator_source_identity": source_identity,
            },
            staging_path / "environment.json",
        )
        (staging_path / "solver.log").write_text(
            _solver_log(convergence, fingerprint), encoding="utf-8"
        )
        manifest = build_manifest(
            staging,
            fingerprint,
            descriptions=_artifact_descriptions(rendered),
        )
        write_json_record(manifest, staging_path / "manifest.json")
        verify_generator_source_identity(
            PROJECT_ROOT, source_identity, phase="before immutable publication"
        )
        return publish_smoke(
            staging, output, case.case_id, fingerprint
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=_CASE)
    parser.add_argument("--output-root", type=Path, default=_DEFAULT_OUTPUT)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    trusted_root: Path = PROJECT_ROOT,
) -> int:
    arguments = _parser().parse_args(argv)
    _require_singleton_world("3D cavity qualification")
    case = load_case(arguments.case)
    source_identity = current_generator_source_identity()
    with _validate_output_root(
        arguments.output_root, trusted_root=trusted_root
    ) as output:
        versions = current_backend_versions()
        fingerprint = case_fingerprint(
            case,
            versions,
            environment_lock_sha256=_sha256(_LOCK),
            generator_source_identity=source_identity,
        )
        cached = find_cached_smoke(output, case.case_id, fingerprint)
        if cached is not None:
            verify_generator_source_identity(
                PROJECT_ROOT, source_identity, phase="before cache return"
            )
            cached = find_cached_smoke(output, case.case_id, fingerprint)
            if cached is not None:
                print(
                    cached.relative_to(PROJECT_ROOT)
                    if cached.is_relative_to(PROJECT_ROOT)
                    else cached
                )
                return 0
        convergence = converge_cavity(
            case, expected_generator_source_identity=source_identity
        )
        destination = publish_cavity_evidence(
            case,
            convergence,
            output,
            expected_generator_source_identity=source_identity,
        )
    print(destination.relative_to(PROJECT_ROOT) if destination.is_relative_to(PROJECT_ROOT) else destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
