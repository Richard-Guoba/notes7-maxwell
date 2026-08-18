"""Command-line orchestration for the Notes 7 Maxwell solver."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

from .artifacts.publication import (
    PublicationError,
    _actual_path,
    _validated_cache_path,
    publish_accepted,
    publish_directory_no_replace,
    publish_smoke,
)
from .artifacts.path_safety import (
    OwnedDirectory,
    _validate_native_mount,
    open_owned_directory,
)
from .artifacts.records import (
    _read_owned_file,
    analytic_2d_generator_sources,
    build_manifest,
    case_fingerprint,
    generator_source_identity,
    verify_generator_source_identity,
    write_json_record,
)
from .backend_registry import (
    BackendSpec,
    backend_for,
    list_backends,
    validate_backend_case,
)
from .model import BackendResult, CaseValidationError, MaxwellCase
from .schema import SUPPORTED_ANALYSIS_TYPES, load_case, validate_case
from .validation.convergence import (
    AcceptanceError,
    AcceptanceReport,
    evaluate_locked_gates,
)


PROJECT_ROOT = Path(__file__).resolve().parents[4]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
DEFAULT_OUTPUT = PROJECT_ROOT / "assets" / "experiments" / "wsl_validation"
FORBIDDEN_OUTPUT_ROOT = Path("/mnt")
_ENVIRONMENTS = ("maxwell-2d", "maxwell-3d")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="notes7-maxwell",
        description="Validate, solve, converge, and plot Notes 7 Maxwell cases.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="validate a case without solving")
    check.add_argument("case", type=Path)

    solve = commands.add_parser("solve", help="solve and validate a case")
    solve.add_argument("case", type=Path)
    solve.add_argument("--output", type=Path)
    solve.add_argument("--profile", choices=("test", "production"))

    converge = commands.add_parser(
        "converge", help="run the declared convergence study"
    )
    converge.add_argument("case", type=Path)
    converge.add_argument("--output", type=Path)
    converge.add_argument("--profile", choices=("test", "production"))

    plot = commands.add_parser("plot", help="regenerate plots from a result")
    plot.add_argument("result_directory", type=Path)
    plot.add_argument("--output", type=Path)

    verify = commands.add_parser(
        "verify-environment", help="verify one or both solver environments"
    )
    selection = verify.add_mutually_exclusive_group()
    selection.add_argument(
        "--analysis-type",
        choices=tuple(sorted(SUPPORTED_ANALYSIS_TYPES)),
    )
    selection.add_argument("--environment", choices=_ENVIRONMENTS)

    listing = commands.add_parser(
        "list-backends", help="show deterministic backend capabilities"
    )
    listing.add_argument("--json", action="store_true", dest="as_json")
    return parser


def _error_record(stage: str, error: BaseException) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "failed",
        "stage": stage,
        "error_type": type(error).__name__,
        "message": str(error),
        "case_id": getattr(error, "case_id", None),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _emit_error(stage: str, error: BaseException) -> None:
    print(
        json.dumps(_error_record(stage, error), sort_keys=True, allow_nan=False),
        file=sys.stderr,
    )


def _check(path: Path) -> int:
    case = load_case(path)
    backend = validate_backend_case(case, project_root=PROJECT_ROOT)
    print(
        json.dumps(
            {
                "schema_version": 1,
                "status": "valid",
                "case_id": case.case_id,
                "analysis_type": case.analysis_type,
                "backend": backend.name,
                "environment": backend.environment,
                "case": case.materialized_record(),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


def _list_backends(as_json: bool) -> int:
    backends = list_backends()
    if as_json:
        print(
            json.dumps(
                [backend.as_record() for backend in backends],
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
        )
        return 0
    for backend in backends:
        analyses = ", ".join(backend.analysis_types)
        qualification = "research" if backend.research_capable else "smoke-test"
        print(
            f"{backend.name}\t{backend.environment}\t{qualification}\t{analyses}"
        )
    return 0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _environment_lock(backend: BackendSpec) -> tuple[str, str]:
    relative = (
        Path("environments/maxwell-3d-explicit.lock.txt")
        if backend.environment == "maxwell-3d"
        else Path("environments/requirements-linux-2d.lock")
    )
    return relative.as_posix(), _sha256(PROJECT_ROOT / relative)


def _validated_output_path(path: Path | None) -> Path:
    output = (DEFAULT_OUTPUT if path is None else Path(path)).absolute()
    resolved = output.resolve(strict=False)
    forbidden = FORBIDDEN_OUTPUT_ROOT.resolve(strict=False)
    if resolved == forbidden or forbidden in resolved.parents:
        raise ValueError(
            f"output root must not resolve under {FORBIDDEN_OUTPUT_ROOT}: {output}"
        )
    notes = NOTES_ROOT.resolve(strict=False)
    if resolved == notes or notes in resolved.parents:
        raise ValueError(
            f"output root must not resolve under frozen Notes tree {NOTES_ROOT}: "
            f"{output}"
        )
    current = output
    while True:
        if current.is_symlink():
            raise ValueError(f"output root contains a link: {current}")
        if current.parent == current:
            break
        current = current.parent
    return output


def _safe_output_root(path: Path | None) -> Path:
    """Create one output root through retained no-follow directory descriptors."""
    output = _validated_output_path(path)
    with ExitStack() as stack:
        owned = stack.enter_context(
            open_owned_directory(
                Path("/"),
                trusted_root=Path("/"),
                label="output root filesystem",
            )
        )
        for component in output.parts[1:]:
            owned = stack.enter_context(owned.child(component, create=True))
        retained = os.fstat(owned.fd)
        actual = owned.kernel_path.resolve(strict=True)
        _validate_native_mount(owned.fd, actual, label="output root")
        notes = NOTES_ROOT.resolve(strict=False)
        forbidden = FORBIDDEN_OUTPUT_ROOT.resolve(strict=False)
        if actual == notes or notes in actual.parents:
            raise ValueError(
                f"output root must not resolve under frozen Notes tree "
                f"{NOTES_ROOT}: {actual}"
            )
        if actual == forbidden or forbidden in actual.parents:
            raise ValueError(
                f"output root must not resolve under {FORBIDDEN_OUTPUT_ROOT}: "
                f"{actual}"
            )
        visible = os.stat(output, follow_symlinks=False)
        if not stat.S_ISDIR(visible.st_mode) or (
            visible.st_dev,
            visible.st_ino,
        ) != (retained.st_dev, retained.st_ino):
            raise ValueError(f"output root changed during creation: {output}")
        return actual


def _workflow_fingerprint(
    case: MaxwellCase,
    versions: Mapping[str, str],
    lock_sha256: str,
    workflow: str,
    source_identity: Mapping[str, Any],
) -> str:
    fingerprint_input = {
        "materialized_case": case.materialized_record(),
        "workflow": workflow,
    }
    return case_fingerprint(
        fingerprint_input,
        versions,
        environment_lock_sha256=lock_sha256,
        generator_source_identity=source_identity,
    )


def _convergence_record(
    result: BackendResult, report: AcceptanceReport
) -> dict[str, Any]:
    declared = result.metadata.get("accepted_result", {}).get("convergence")
    if isinstance(declared, list) and declared:
        level_source = "backend-declared"
        levels = declared
    else:
        level_source = "analytic-exact"
        levels = [
            {
                "level": "analytic-exact",
                "backend": result.backend_name,
                "metrics": dict(result.metrics),
            }
        ]
    comparisons = {
        decision.name: {
            "observed": decision.value,
            "operator": decision.operator,
            "limit": decision.limit,
            "passed": decision.passed,
        }
        for decision in report.decisions
    }
    return {
        "schema_version": 1,
        "level_source": level_source,
        "levels": levels,
        "comparisons": comparisons,
    }


def _effective_case(case: MaxwellCase, profile: str | None) -> MaxwellCase:
    if profile is None:
        return case
    return replace(case, solver={**case.solver, "profile": profile})


def _render_line_result(
    result: BackendResult, output: Path
) -> tuple[Any, ...]:
    """Render deterministic line-field plots for analytic and slab results."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    from .visualization.fields_2d import ArtifactRecord

    coordinate = None
    for name in ("coordinate_um", "x_um", "coordinate_x_um"):
        if name in result.arrays:
            candidate = np.asarray(result.arrays[name]).reshape(-1)
            if candidate.size:
                coordinate = np.real(candidate)
                break
    if coordinate is None:
        raise ValueError("line result is missing a coordinate array")
    field = None
    for name in ("field", "te0_profile", "principal_Ex", "principal_Ey"):
        if name in result.arrays:
            candidate = np.asarray(result.arrays[name]).squeeze()
            if candidate.size == coordinate.size:
                field = candidate.reshape(-1)
                break
    if field is None:
        raise ValueError("line result is missing a sampled field")
    source = np.asarray(result.arrays.get("source_field", field)).squeeze()
    if source.size != coordinate.size:
        source = field

    inventory = {
        "geometry.png": ("one-dimensional material and mode profile", "um"),
        "electric_field.png": ("signed complex electric field", "normalized"),
        "intensity.png": ("electric-field magnitude squared", "normalized"),
        "phase.png": ("electric-field complex phase", "rad"),
        "source_projection.png": ("source and accepted mode profiles", "normalized"),
        "convergence.png": ("acceptance metrics and thresholds", "mixed"),
    }
    for name in inventory:
        if (output / name).exists():
            raise FileExistsError(f"refusing to overwrite plot: {output / name}")

    def save(name: str, draw: Any) -> None:
        figure, axis = plt.subplots(figsize=(8.0, 5.2), constrained_layout=True)
        try:
            draw(axis)
            axis.set_title(f"{result.case_id}: {inventory[name][0]}")
            axis.grid(alpha=0.2)
            figure.savefig(output / name, format="png", dpi=140)
        finally:
            plt.close(figure)

    save(
        "geometry.png",
        lambda axis: (
            axis.plot(coordinate, np.abs(field), label="|mode|"),
            axis.set_xlabel("coordinate (um)"),
            axis.legend(),
        ),
    )
    save(
        "electric_field.png",
        lambda axis: (
            axis.plot(coordinate, np.real(field), label="Re(E)"),
            axis.plot(coordinate, np.imag(field), label="Im(E)"),
            axis.set_xlabel("coordinate (um)"),
            axis.legend(),
        ),
    )
    save(
        "intensity.png",
        lambda axis: (
            axis.plot(coordinate, np.abs(field) ** 2),
            axis.set_xlabel("coordinate (um)"),
        ),
    )
    save(
        "phase.png",
        lambda axis: (
            axis.plot(coordinate, np.angle(field)),
            axis.set_xlabel("coordinate (um)"),
            axis.set_ylim(-np.pi, np.pi),
        ),
    )
    save(
        "source_projection.png",
        lambda axis: (
            axis.plot(coordinate, np.abs(source), label="source"),
            axis.plot(coordinate, np.abs(field), label="mode"),
            axis.set_xlabel("coordinate (um)"),
            axis.legend(),
        ),
    )

    names = [name for name in result.metrics if np.isscalar(result.metrics[name])][:8]
    values = [float(result.metrics[name]) for name in names]
    save(
        "convergence.png",
        lambda axis: (
            axis.bar(range(len(names)), values),
            axis.set_xticks(range(len(names)), names, rotation=25, ha="right"),
        ),
    )
    return tuple(
        ArtifactRecord(output / name, meaning, units)
        for name, (meaning, units) in inventory.items()
    )


def _solve_backend(
    case: MaxwellCase,
    backend: BackendSpec,
    staging: Path | OwnedDirectory,
    *,
    profile: str,
) -> tuple[BackendResult, tuple[Any, ...]]:
    staging_path = (
        staging.kernel_path if isinstance(staging, OwnedDirectory) else staging
    )
    if backend.name == "scipy-analytic":
        import numpy as np

        from .backends.analytic import solve

        result = solve(case)
        np.savez(staging_path / "fields.npz", **result.arrays)
        rendered = _render_line_result(result, staging_path)
        return result, rendered
    if backend.name == "femwell-2d":
        from .backends.femwell_2d import solve

        result = solve(case, staging, profile=profile)
        sample = result.arrays.get("principal_Ex")
        if sample is None:
            rendered = _render_line_result(result, staging_path)
        else:
            import numpy as np

            if np.asarray(sample).ndim < 2:
                rendered = _render_line_result(result, staging_path)
            else:
                from .visualization.owned_2d import render_2d_owned

                rendered = render_2d_owned(result, staging)
        return result, rendered
    raise RuntimeError("the 3D backend must execute in maxwell-3d")


def _artifact_descriptions(
    staging: Path, rendered: Sequence[Any]
) -> dict[str, dict[str, str]]:
    descriptions = {
        item.path.name: {
            "physical_meaning": item.physical_meaning,
            "units": item.units,
        }
        for item in rendered
    }
    canonical = {
        "input.json": ("materialized Maxwell case", "mixed"),
        "result.json": ("backend result and workflow status", "mixed"),
        "validation.json": ("metric-by-metric acceptance decisions", "mixed"),
        "environment.json": ("backend and environment identity", "mixed"),
        "solver.log": ("workflow execution log", "text"),
    }
    descriptions.update(
        {
            name: {"physical_meaning": meaning, "units": units}
            for name, (meaning, units) in canonical.items()
        }
    )
    for path in staging.iterdir():
        if path.name == "manifest.json" or path.name in descriptions:
            continue
        if path.suffix == ".npz":
            meaning, units = "portable sampled complex field arrays", "mixed"
        elif path.suffix == ".msh":
            meaning, units = "finite-element mesh", "um"
        elif path.suffix == ".png":
            meaning, units = "solver visualization", "mixed"
        elif path.suffix == ".json":
            meaning, units = "backend result record", "mixed"
        else:
            meaning, units = "solver artifact", "mixed"
        descriptions[path.name] = {"physical_meaning": meaning, "units": units}
    return descriptions


def _report_record(report: AcceptanceReport, status: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": status,
        "accepted": report.accepted,
        "metrics": report.metrics,
        "limits": report.limits,
        "decisions": report.decisions,
        "failures": report.failures,
    }


def _emit_workflow_result(status: str, destination: Path) -> None:
    print(
        json.dumps(
            {
                "schema_version": 1,
                "status": status,
                "artifact_directory": str(destination),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )


def _solve_2d(
    case: MaxwellCase,
    output_root: Path,
    *,
    profile: str,
    workflow: str,
) -> int:
    output_path = Path(output_root)
    with open_owned_directory(
        output_path,
        trusted_root=output_path.parent,
        label="2D output root",
    ) as owned_output:
        return _solve_2d_owned(
            case,
            owned_output,
            profile=profile,
            workflow=workflow,
        )


def _solve_2d_owned(
    case: MaxwellCase,
    output_root: OwnedDirectory,
    *,
    profile: str,
    workflow: str,
) -> int:
    backend = backend_for(case)
    lock_name, lock_sha256 = _environment_lock(backend)
    source_paths = analytic_2d_generator_sources(PROJECT_ROOT)
    source_identity = generator_source_identity(PROJECT_ROOT, source_paths)
    verify_generator_source_identity(
        PROJECT_ROOT,
        source_identity,
        relative_paths=source_paths,
        phase="before 2D solve",
    )
    with output_root.temporary(prefix=f"{case.case_id}-") as owned_staging:
        staging = owned_staging.kernel_path
        result, rendered = _solve_backend(
            case, backend, owned_staging, profile=profile
        )
        versions = dict(result.metadata.get("backend_versions", {}))
        if not versions:
            raise RuntimeError("backend returned no version identity")
        fingerprint = _workflow_fingerprint(
            case, versions, lock_sha256, workflow, source_identity
        )
        report = evaluate_locked_gates(case, result.metrics)
        status = (
            "computed-unaccepted"
            if not report.accepted
            else "accepted"
            if profile == "production"
            else "smoke-test"
        )
        write_json_record(case.materialized_record(), staging / "input.json")
        result_record = {
            "schema_version": 1,
            "status": status,
            "workflow": workflow,
            "case_id": case.case_id,
            "analysis_type": case.analysis_type,
            "case_fingerprint": fingerprint,
            "backend": {"name": result.backend_name, "versions": versions},
            "generator_source_identity": source_identity,
            "metrics": result.metrics,
        }
        if workflow == "converge":
            result_record["convergence"] = _convergence_record(result, report)
        write_json_record(result_record, staging / "result.json")
        write_json_record(
            _report_record(report, status), staging / "validation.json"
        )
        write_json_record(
            {
                "schema_version": 1,
                "environment": backend.environment,
                "lock": lock_name,
                "lock_sha256": lock_sha256,
                "backend_versions": versions,
                "generator_source_identity": source_identity,
                "python": platform.python_version(),
            },
            staging / "environment.json",
        )
        (staging / "solver.log").write_text(
            f"case_id={case.case_id}\nworkflow={workflow}\nprofile={profile}\n"
            f"status={status}\nbackend={result.backend_name}\n"
            f"fingerprint={fingerprint}\n"
            f"generator_source_sha256={source_identity['aggregate_sha256']}\n",
            encoding="utf-8",
        )
        manifest = build_manifest(
            owned_staging,
            fingerprint,
            descriptions=_artifact_descriptions(staging, rendered),
            generator_source_identity=source_identity,
        )
        write_json_record(manifest, staging / "manifest.json")
        verify_generator_source_identity(
            PROJECT_ROOT,
            source_identity,
            relative_paths=source_paths,
            phase="during 2D evidence generation",
        )

        if status == "accepted":
            destination = _verified_workflow_cache(
                output_root,
                case.case_id,
                fingerprint,
                case_record=case.materialized_record(),
                backend_name=backend.name,
                environment_name=backend.environment,
                status="accepted",
                source_identity=source_identity,
                lock_sha256=lock_sha256,
                backend_versions=versions,
                workflow=workflow,
                require_manifest_identity=True,
            )
            if destination is None:
                destination = publish_accepted(
                    owned_staging, output_root, case.case_id, fingerprint
                )
        elif status == "smoke-test":
            destination = _verified_workflow_cache(
                output_root,
                case.case_id,
                fingerprint,
                case_record=case.materialized_record(),
                backend_name=backend.name,
                environment_name=backend.environment,
                status="smoke-test",
                source_identity=source_identity,
                lock_sha256=lock_sha256,
                backend_versions=versions,
                workflow=workflow,
                require_manifest_identity=True,
            )
            if destination is None:
                destination = publish_smoke(
                    owned_staging, output_root, case.case_id, fingerprint
                )
        else:
            with output_root.child("_unaccepted", create=True) as rejected:
                with rejected.child(case.case_id, create=True) as rejected_case:
                    destination = publish_directory_no_replace(
                        owned_staging,
                        rejected_case,
                        fingerprint,
                        label="unaccepted",
                    )

        _emit_workflow_result(status, destination)
        if not report.accepted:
            _emit_error(
                "acceptance",
                AcceptanceError(
                    "numerical acceptance failed: " + "; ".join(report.failures)
                ),
            )
            return 4
        return 0


def _verified_workflow_cache(
    root: Path | OwnedDirectory,
    case_id: str,
    fingerprint: str,
    *,
    case_record: Mapping[str, Any],
    backend_name: str,
    environment_name: str,
    status: str,
    source_identity: Mapping[str, Any],
    lock_sha256: str,
    backend_versions: Mapping[str, str],
    workflow: str | None,
    require_manifest_identity: bool,
) -> Path | None:
    """Return one cache path only when its bound records match expectations."""
    with ExitStack() as stack:
        if isinstance(root, OwnedDirectory):
            owned_root = root
        else:
            root_path = Path(root)
            owned_root = stack.enter_context(
                open_owned_directory(
                    root_path,
                    trusted_root=root_path.parent,
                    label="workflow cache root",
                )
            )
        try:
            cache_root = (
                stack.enter_context(owned_root.child("_smoke"))
                if status == "smoke-test"
                else owned_root
            )
            case_root = stack.enter_context(cache_root.child(case_id))
            destination = stack.enter_context(case_root.child(fingerprint))
        except FileNotFoundError:
            return None
        try:
            _validated_cache_path(destination, fingerprint, status=status)
            result, _cached_case, payloads = _validated_result_directory(destination)

            def captured_record(name: str) -> dict[str, Any]:
                value = json.loads(
                    payloads[name].decode("utf-8"),
                    parse_constant=lambda token: (_ for _ in ()).throw(
                        ValueError(f"non-standard JSON constant: {token}")
                    ),
                )
                if not isinstance(value, dict):
                    raise ValueError(f"cached {name} must contain an object")
                return value

            environment = captured_record("environment.json")
            cached_input = captured_record("input.json")
            validation = captured_record("validation.json")
            manifest = captured_record("manifest.json")
            expected_source = dict(source_identity)
            expected_versions = dict(backend_versions)
            consistent = (
                result.get("status") == status
                and result.get("case_id") == case_id
                and result.get("case_fingerprint") == fingerprint
                and result.get("analysis_type") == case_record.get("analysis_type")
                and result.get("generator_source_identity") == expected_source
                and environment.get("generator_source_identity") == expected_source
                and environment.get("environment") == environment_name
                and environment.get("lock_sha256") == lock_sha256
                and environment.get("backend_versions") == expected_versions
                and cached_input == dict(case_record)
                and validation.get("status") == status
                and validation.get("accepted") is True
                and validation.get("failures") in ([], ())
            )
            result_backend = result.get("backend")
            if workflow is not None:
                consistent = (
                    consistent
                    and result.get("workflow") == workflow
                    and isinstance(result_backend, Mapping)
                    and result_backend.get("name") == backend_name
                    and result_backend.get("versions") == expected_versions
                )
            elif result_backend is not None:
                consistent = (
                    consistent
                    and isinstance(result_backend, Mapping)
                    and result_backend.get("name") == backend_name
                    and result_backend.get("versions") == expected_versions
                )
            manifest_source = manifest.get("generator_source_identity")
            if require_manifest_identity:
                consistent = consistent and manifest_source == expected_source
            elif manifest_source is not None:
                consistent = consistent and manifest_source == expected_source
            if not consistent:
                raise RuntimeError(
                    "existing workflow cache metadata does not match current identity"
                )
            _validated_cache_path(destination, fingerprint, status=status)
            _final_result, _final_case, final_payloads = (
                _validated_result_directory(destination)
            )
            if final_payloads != payloads:
                raise RuntimeError(
                    "existing workflow cache changed during retained verification"
                )
            return _actual_path(destination)
        except RuntimeError:
            raise
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError, PublicationError) as error:
            raise RuntimeError(
                "existing workflow cache metadata failed retained verification"
            ) from error


def _sanitized_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONPATH"] = str(
        PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
    )
    environment["MPLBACKEND"] = "Agg"
    environment["LC_ALL"] = "C.UTF-8"
    return environment


def _run_cli_in_3d(
    arguments: Sequence[str], *, pass_fds: Sequence[int] = ()
) -> int:
    python = PROJECT_ROOT / ".environments" / "maxwell-3d" / "bin" / "python"
    if not python.is_file():
        raise FileNotFoundError(f"environment Python is missing: {python}")
    completed = subprocess.run(
        [
            str(python),
            "-m",
            "experiments.maxwell_solver.cli",
            *arguments,
        ],
        cwd=PROJECT_ROOT,
        env=_sanitized_environment(),
        text=True,
        capture_output=True,
        check=False,
        pass_fds=tuple(pass_fds),
    )
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    return completed.returncode


def _running_in_environment(name: str) -> bool:
    expected = PROJECT_ROOT / ".environments" / name
    try:
        return Path(sys.prefix).resolve() == expected.resolve(strict=True)
    except OSError:
        return False


def _preserve_rejected_3d_evidence(
    case: MaxwellCase,
    convergence: Any,
    output: Any,
    *,
    fingerprint: str,
    lock_path: Path,
    lock_sha256: str,
    versions: Mapping[str, str],
    source_identity: Mapping[str, Any],
) -> Path:
    """Atomically retain a gate-rejected 3D computation outside smoke cache."""
    from scripts.qualify_maxwell_3d import _level_record

    from .artifacts.records import verify_generator_source_identity

    verify_generator_source_identity(
        PROJECT_ROOT,
        source_identity,
        phase="before rejected-evidence preservation",
    )
    with output.child("_unaccepted", create=True) as rejected_root:
        with rejected_root.child(case.case_id, create=True) as case_root:
            if case_root.exists(fingerprint):
                raise FileExistsError(
                    "unaccepted destination already exists: "
                    f"{case_root.path / fingerprint}"
                )
            with output.temporary(prefix=f"{case.case_id}-rejected-") as staging:
                staging_path = staging.kernel_path
                write_json_record(
                    case.materialized_record(), staging_path / "input.json"
                )
                write_json_record(
                    {
                        "schema_version": 1,
                        "case_id": case.case_id,
                        "analysis_type": case.analysis_type,
                        "status": "computed-unaccepted",
                        "research_experiment": False,
                        "case_fingerprint": fingerprint,
                        "generator_source_identity": source_identity,
                        "levels": [
                            _level_record(level) for level in convergence.levels
                        ],
                        "serial_mpi_relative_difference": (
                            convergence.serial_mpi_relative_difference
                        ),
                        "mpi_audit": dict(convergence.mpi_audit),
                        "limitations": [
                            "rejected by one or more 3D cavity smoke gates",
                            "not an accepted Notes 7 research result",
                        ],
                    },
                    staging_path / "result.json",
                )
                write_json_record(
                    {
                        "schema_version": 1,
                        "status": "computed-unaccepted",
                        "accepted": False,
                        "metrics": dict(convergence.metrics),
                        "decisions": dict(convergence.decisions),
                        "failures": tuple(convergence.failures),
                    },
                    staging_path / "validation.json",
                )
                write_json_record(
                    {
                        "schema_version": 1,
                        "environment": "maxwell-3d",
                        "lock": lock_path.relative_to(PROJECT_ROOT).as_posix(),
                        "lock_sha256": lock_sha256,
                        "backend_versions": dict(versions),
                        "generator_source_identity": source_identity,
                    },
                    staging_path / "environment.json",
                )
                timings = convergence.serial_timings_seconds
                mpi_command = " ".join(
                    str(part) for part in convergence.mpi_audit.get("command", ())
                )
                (staging_path / "solver.log").write_text(
                    f"case_id={case.case_id}\n"
                    "status=computed-unaccepted\n"
                    "research_experiment=false\n"
                    f"case_fingerprint={fingerprint}\n"
                    f"mpi_command={mpi_command}\n"
                    f"coarse_wall_seconds={float(timings['coarse']):.9f}\n"
                    f"medium_wall_seconds={float(timings['medium']):.9f}\n"
                    f"fine_wall_seconds={float(timings['fine']):.9f}\n"
                    "mpi_fine_wall_seconds="
                    f"{float(convergence.mpi_wall_time_seconds):.9f}\n",
                    encoding="utf-8",
                )
                descriptions = {
                    "input.json": {
                        "physical_meaning": "materialized locked PEC-cavity case",
                        "units": "mixed; declared per quantity",
                    },
                    "result.json": {
                        "physical_meaning": (
                            "rejected three-level cavity result and MPI equivalence"
                        ),
                        "units": "mixed; declared per field",
                    },
                    "validation.json": {
                        "physical_meaning": (
                            "metric-by-metric rejected smoke decisions"
                        ),
                        "units": "mixed; declared per metric",
                    },
                    "environment.json": {
                        "physical_meaning": (
                            "locked numerical environment and source identity"
                        ),
                        "units": "version identifiers and SHA-256",
                    },
                    "solver.log": {
                        "physical_meaning": (
                            "portable execution identity and measured timings"
                        ),
                        "units": "text; seconds where stated",
                    },
                }
                manifest = build_manifest(
                    staging, fingerprint, descriptions=descriptions
                )
                write_json_record(manifest, staging_path / "manifest.json")
                verify_generator_source_identity(
                    PROJECT_ROOT,
                    source_identity,
                    phase="before rejected-evidence publication",
                )
                return staging.rename_to(case_root, fingerprint)


def _solve_3d(
    case_path: Path, output_root: Path, *, workflow: str
) -> int:
    if not _running_in_environment("maxwell-3d"):
        return _run_cli_in_3d(
            [workflow, str(case_path), "--output", str(output_root)]
        )
    from scripts.qualify_maxwell_3d import (
        _LOCK,
        _sha256 as lock_sha256,
        _validate_output_root,
        current_backend_versions,
        current_generator_source_identity,
        publish_cavity_evidence,
    )
    from .artifacts.records import generator_source_identity
    from .backends.dolfinx_3d import converge_cavity

    case = load_case(case_path)
    versions = current_backend_versions()
    source_identity = current_generator_source_identity()
    fingerprint = case_fingerprint(
        case,
        versions,
        environment_lock_sha256=lock_sha256(_LOCK),
        generator_source_identity=source_identity,
    )
    cached = _verified_workflow_cache(
        output_root,
        case.case_id,
        fingerprint,
        case_record=case.materialized_record(),
        backend_name=backend_for(case).name,
        environment_name="maxwell-3d",
        status="smoke-test",
        source_identity=source_identity,
        lock_sha256=lock_sha256(_LOCK),
        backend_versions=versions,
        workflow=None,
        require_manifest_identity=False,
    )
    if cached is not None:
        verify_generator_source_identity(
            PROJECT_ROOT,
            source_identity,
            phase="before 3D cache return",
        )
        _emit_workflow_result("smoke-test", cached)
        return 0
    # Repeat the identity scan at the solve boundary rather than trusting the
    # metadata lookup performed above.
    if generator_source_identity(PROJECT_ROOT) != source_identity:
        raise RuntimeError("3D generator source identity changed before solve")
    convergence = converge_cavity(
        case, expected_generator_source_identity=source_identity
    )
    with _validate_output_root(output_root, trusted_root=output_root.parent) as owned:
        try:
            destination = publish_cavity_evidence(
                case,
                convergence,
                owned,
                expected_generator_source_identity=source_identity,
            )
        except RuntimeError as error:
            if convergence.accepted or not str(error).startswith(
                "cavity smoke gates failed:"
            ):
                raise
            destination = _preserve_rejected_3d_evidence(
                case,
                convergence,
                owned,
                fingerprint=fingerprint,
                lock_path=_LOCK,
                lock_sha256=lock_sha256(_LOCK),
                versions=versions,
                source_identity=source_identity,
            )
            _emit_workflow_result("computed-unaccepted", destination)
            _emit_error("acceptance", AcceptanceError(str(error)))
            return 4
    _emit_workflow_result("smoke-test", destination)
    return 0


def _run_workflow(
    case_path: Path,
    output: Path | None,
    *,
    profile: str | None,
    workflow: str,
) -> int:
    case = _effective_case(load_case(case_path), profile)
    backend = validate_backend_case(case, project_root=PROJECT_ROOT)
    output_root = _safe_output_root(output)
    if backend.environment == "maxwell-3d":
        if profile == "test":
            raise ValueError("the locked 3D smoke workflow has no reduced test profile")
        return _solve_3d(case_path.resolve(strict=True), output_root, workflow=workflow)
    selected_profile = str(case.solver.get("profile", "production"))
    return _solve_2d(
        case,
        output_root,
        profile=selected_profile,
        workflow=workflow,
    )


def _validated_result_directory(
    path: Path | OwnedDirectory,
) -> tuple[dict[str, Any], MaxwellCase, dict[str, bytes]]:
    if isinstance(path, OwnedDirectory):
        directory = path
        payloads: dict[str, bytes] = {}
        for name in directory.names():
            if not stat.S_ISREG(directory.lstat(name).st_mode):
                raise ValueError("result directory must contain only flat regular files")
            payloads[name] = _read_owned_file(directory, name)
        display_path = directory.path
    else:
        display_path = Path(path).resolve(strict=True)
        if display_path.is_symlink() or not display_path.is_dir():
            raise ValueError(f"result directory is invalid: {display_path}")
        entries = tuple(display_path.iterdir())
        if any(entry.is_symlink() or not entry.is_file() for entry in entries):
            raise ValueError("result directory must contain only flat regular files")
        payloads = {entry.name: entry.read_bytes() for entry in entries}
    def parse_record(name: str) -> dict[str, Any]:
        try:
            value = json.loads(
                payloads[name].decode("utf-8"),
                parse_constant=lambda token: (_ for _ in ()).throw(
                    ValueError(f"non-standard JSON constant: {token}")
                ),
            )
        except (KeyError, UnicodeError, json.JSONDecodeError) as error:
            raise ValueError(f"result record is invalid: {name}") from error
        if not isinstance(value, dict):
            raise ValueError(f"result record must contain an object: {name}")
        return value

    try:
        manifest = parse_record("manifest.json")
    except ValueError as error:
        raise ValueError(f"result manifest is invalid: {display_path}") from error
    declared = manifest.get("artifacts")
    if not isinstance(declared, list):
        raise ValueError("manifest artifacts must be a list")
    actual = set(payloads) - {"manifest.json"}
    names: set[str] = set()
    for artifact_record in declared:
        name = artifact_record.get("path")
        if not isinstance(name, str) or Path(name).name != name or name in names:
            raise ValueError("manifest contains an invalid artifact path")
        names.add(name)
        try:
            data = payloads[name]
        except KeyError as error:
            raise ValueError(f"manifest artifact is missing: {name}") from error
        if artifact_record.get("size") != len(data) or artifact_record.get("sha256") != hashlib.sha256(
            data
        ).hexdigest():
            raise ValueError(f"manifest verification failed: {name}")
        if artifact_record.get("case_fingerprint") != manifest.get("case_fingerprint"):
            raise ValueError(f"manifest fingerprint mismatch: {name}")
    if names != actual:
        raise ValueError("manifest inventory does not match result directory")
    try:
        result = parse_record("result.json")
        case_record = parse_record("input.json")
        validation = parse_record("validation.json")
        environment = parse_record("environment.json")
    except ValueError as error:
        raise ValueError(f"result records are invalid: {display_path}") from error
    case = validate_case(case_record)
    if result.get("case_id") != case.case_id:
        raise ValueError("result case_id does not match input")
    fingerprint = manifest.get("case_fingerprint")
    if result.get("case_fingerprint") != fingerprint:
        raise ValueError("result fingerprint does not match manifest")
    if result.get("analysis_type") != case.analysis_type:
        raise ValueError("result analysis_type does not match input")
    status = result.get("status")
    if validation.get("status") != status:
        raise ValueError("result status does not match validation")
    if status in {"accepted", "smoke-test"} and (
        validation.get("accepted") is not True
        or validation.get("failures") not in ([], ())
    ):
        raise ValueError("accepted result has failing validation")

    result_source = result.get("generator_source_identity")
    environment_source = environment.get("generator_source_identity")
    manifest_source = manifest.get("generator_source_identity")
    if result_source is None and environment_source is None:
        if manifest_source is not None:
            raise ValueError("manifest source identity has no matching records")
    elif (
        result_source is None
        or environment_source is None
        or result_source != environment_source
        or (manifest_source is not None and manifest_source != result_source)
    ):
        raise ValueError("result records contain conflicting source identity")
    return result, case, payloads


def _portable_backend_result(
    directory: Path | OwnedDirectory,
    record: Mapping[str, Any],
    case: MaxwellCase,
) -> BackendResult:
    import numpy as np

    source = directory.kernel_path if isinstance(directory, OwnedDirectory) else directory
    fields = source / "fields.npz"
    if fields.is_file():
        with np.load(fields, allow_pickle=False) as loaded:
            arrays = {name: loaded[name] for name in loaded.files}
    else:
        from .backends.femwell_2d import _load_arrays

        arrays = _load_arrays(source)
    backend = record.get("backend", {})
    return BackendResult(
        case_id=case.case_id,
        analysis_type=case.analysis_type,
        backend_name=str(backend.get("name", "unknown")),
        metrics=dict(record.get("metrics", {})),
        arrays=arrays,
        metadata={"acceptance_limits": dict(case.acceptance)},
    )


def _render_3d_from_portable(
    directory: Path | OwnedDirectory,
    record: Mapping[str, Any],
    output: Path,
) -> tuple[str, ...]:
    import meshio
    import numpy as np

    from .visualization import fields_3d

    source = directory.kernel_path if isinstance(directory, OwnedDirectory) else directory
    fields_3d.validate_portable_export(source / "fields.xdmf")
    loaded = meshio.read(source / "fields.xdmf")
    points = np.asarray(loaded.points, dtype=float)
    cells = np.asarray(loaded.get_cells_type("tetra"), dtype=np.int64)
    values = np.asarray(loaded.point_data["E_real"]) + 1j * np.asarray(
        loaded.point_data["E_imag"]
    )
    plot_points, plot_cells, plot_values = fields_3d._continuous_plot_arrays(
        points, cells, values
    )
    point_data = fields_3d._portable_point_data(plot_values)
    grid = fields_3d._pyvista_grid(plot_points, plot_cells, point_data)
    lengths = tuple(float(value) for value in np.ptp(plot_points, axis=0))
    level_records = tuple(record.get("levels", ()))
    fine = level_records[-1] if level_records else {}
    fine_mesh = fine.get("mesh", {})
    geometry = SimpleNamespace(
        lengths_m=lengths,
        characteristic_length_m=float(
            fine_mesh.get("characteristic_length_m", max(lengths) / 20.0)
        ),
    )
    result_mesh = SimpleNamespace(geometry=geometry)
    fake_result = SimpleNamespace(
        mesh=result_mesh,
        mesh_metadata={
            "level": fine.get("mesh_level", "fine"),
            "global_cell_count": len(cells),
            "characteristic_length_m": geometry.characteristic_length_m,
        },
        relative_error=float(fine.get("relative_error", 1.0)),
        residual=float(fine.get("independent_algebraic_residual", 1.0)),
    )
    fake_levels = tuple(
        SimpleNamespace(
            mesh_metadata={
                "level": item.get("mesh_level", "level"),
                "characteristic_length_m": item.get("mesh", {}).get(
                    "characteristic_length_m", geometry.characteristic_length_m
                ),
            },
            relative_error=float(item.get("relative_error", 1.0)),
            residual=float(item.get("independent_algebraic_residual", 1.0)),
        )
        for item in level_records
    )
    convergence = SimpleNamespace(levels=fake_levels or (fake_result,))
    fields_3d._render_geometry(fake_result, output / "geometry.png")
    surface = grid.extract_surface(algorithm="dataset_surface")
    plotter = fields_3d._new_plotter()
    plotter.add_mesh(surface, color="#d9e7f2", show_edges=True)
    plotter.add_title("Portable tetrahedral cavity mesh", font_size=14)
    fields_3d._save_plotter(plotter, output / "mesh.png")
    real_y = np.asarray(point_data["E_real"])[:, 1]
    phase_y = np.asarray(point_data["E_phase"])[:, 1]
    grid.point_data["E_real_y"] = real_y
    grid.point_data["E_phase_y"] = phase_y
    scale = max(float(np.max(np.abs(real_y))), 1e-30)
    fields_3d._render_slices(
        fake_result,
        grid,
        output / "electric_field.png",
        scalar="E_real_y",
        title="Signed Re(E_y) from portable fields",
        cmap="coolwarm",
        clim=(-scale, scale),
    )
    fields_3d._render_slices(
        fake_result,
        grid,
        output / "phase.png",
        scalar="E_phase_y",
        title="Phase(E_y) from portable fields",
        cmap="twilight",
        clim=(-np.pi, np.pi),
    )
    fields_3d._render_vectors(fake_result, grid, output / "field_vectors.png")
    fields_3d._render_isosurface(
        fake_result, grid, output / "field_isosurface.png"
    )
    fields_3d._render_convergence(
        fake_result, convergence, output / "convergence.png"
    )
    names = tuple(sorted(path.name for path in output.iterdir()))
    for name in names:
        fields_3d._validate_png(output / name)
    return names


def _plot_output_parent(directory: Path, requested_output: Path | None) -> Path:
    candidate = directory.parent if requested_output is None else requested_output
    validated = _validated_output_path(candidate)
    resolved = validated.resolve(strict=False)
    if resolved == directory or resolved.is_relative_to(directory):
        raise ValueError(
            "plot output must not be the source result directory or its descendant: "
            f"{validated}"
        )
    return _safe_output_root(validated)


def _open_plot_source(path: Path) -> OwnedDirectory:
    """Open a lexical source or duplicate an explicitly inherited proc fd."""
    directory = Path(path).absolute()
    parts = directory.parts
    if len(parts) == 5 and parts[:4] == ("/", "proc", "self", "fd"):
        try:
            inherited = int(parts[4])
        except ValueError:
            pass
        else:
            descriptor = os.dup(inherited)
            try:
                if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
                    raise ValueError("inherited plot source fd is not a directory")
            except BaseException:
                os.close(descriptor)
                raise
            return OwnedDirectory(directory, descriptor, None, None)
    return open_owned_directory(
        directory,
        trusted_root=directory.parent,
        label="plot source result",
    )


def _plot(path: Path, requested_output: Path | None) -> int:
    directory = Path(path).absolute()
    with _open_plot_source(directory) as owned_directory:
        record, case, payloads = _validated_result_directory(owned_directory)
        source_path = owned_directory.kernel_path.resolve(strict=True)
        parent = _plot_output_parent(source_path, requested_output)
        if case.analysis_type == "cavity_eigenmode_3d" and not _running_in_environment(
            "maxwell-3d"
        ):
            arguments = [
                "plot",
                str(owned_directory.kernel_path),
                "--output",
                str(parent),
            ]
            return _run_cli_in_3d(arguments, pass_fds=(owned_directory.fd,))
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S%fz")
        destination_name = f"{case.case_id}-plots-{timestamp}"
        with open_owned_directory(
            parent,
            trusted_root=parent.parent,
            label="plot output parent",
        ) as owned_parent:
            if owned_parent.exists(destination_name):
                raise FileExistsError(
                    f"plot destination exists: {parent / destination_name}"
                )
            with owned_parent.temporary(prefix="plot-source-snapshot-") as snapshot:
                for name, data in payloads.items():
                    snapshot.write_new_atomic(name, data)
                with owned_parent.temporary(
                    prefix=f"{case.case_id}-plots-"
                ) as owned_staging:
                    staging = owned_staging.kernel_path
                    if case.analysis_type == "cavity_eigenmode_3d":
                        names = _render_3d_from_portable(snapshot, record, staging)
                    else:
                        result = _portable_backend_result(snapshot, record, case)
                        sample = result.arrays.get("principal_Ex")
                        if sample is None:
                            rendered = _render_line_result(result, staging)
                        else:
                            import numpy as np

                            if np.asarray(sample).ndim < 2:
                                rendered = _render_line_result(result, staging)
                            else:
                                from .visualization.owned_2d import render_2d_owned

                                rendered = render_2d_owned(result, owned_staging)
                        names = tuple(item.path.name for item in rendered)
                    if any(path.suffix != ".png" for path in staging.iterdir()):
                        raise RuntimeError("plot staging contains a non-PNG artifact")
                    _validated_result_directory(owned_directory)
                    destination = publish_directory_no_replace(
                        owned_staging,
                        owned_parent,
                        destination_name,
                        label="plot",
                    )
    print(
        json.dumps(
            {
                "schema_version": 1,
                "status": "plotted",
                "source_directory": str(source_path),
                "output_directory": str(destination),
                "plots": sorted(names),
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


def _verify_environment(
    analysis_type: str | None, environment: str | None
) -> int:
    if environment is not None:
        selected = (environment,)
    elif analysis_type is not None:
        selected = (backend_for(_verification_case(analysis_type)).environment,)
    else:
        selected = _ENVIRONMENTS
    reports: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="notes7-maxwell-environment-") as temporary:
        root = Path(temporary)
        for name in selected:
            python = PROJECT_ROOT / ".environments" / name / "bin" / "python"
            script = PROJECT_ROOT / "scripts" / f"verify_{name.replace('-', '_')}.py"
            output = root / f"{name}.json"
            if not python.is_file():
                raise FileNotFoundError(f"environment Python is missing: {python}")
            completed = subprocess.run(
                [str(python), str(script), "--output", str(output)],
                cwd=PROJECT_ROOT,
                env=_sanitized_environment(),
                text=True,
                capture_output=True,
                check=False,
            )
            if completed.returncode != 0:
                message = completed.stderr.strip() or completed.stdout.strip()
                raise RuntimeError(f"{name} verification failed: {message}")
            reports[name] = json.loads(output.read_text(encoding="utf-8"))
    print(
        json.dumps(
            {
                "schema_version": 1,
                "status": "accepted",
                "environments": reports,
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


def _verification_case(analysis_type: str) -> MaxwellCase:
    filenames = {
        "analytic_mode": "1a_circular_analytic.json",
        "waveguide_mode_2d": "1c_rectangular.json",
        "coupled_waveguide_mode_2d": "2a_uniform_pair.json",
        "cavity_eigenmode_3d": "3d_pec_cavity_te101.json",
    }
    return load_case(PROJECT_ROOT / "cases" / filenames[analysis_type])


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            return _check(args.case)
        if args.command == "list-backends":
            return _list_backends(args.as_json)
        if args.command in {"solve", "converge"}:
            return _run_workflow(
                args.case,
                args.output,
                profile=args.profile,
                workflow=args.command,
            )
        if args.command == "plot":
            return _plot(args.result_directory, args.output)
        if args.command == "verify-environment":
            return _verify_environment(args.analysis_type, args.environment)
        raise RuntimeError(f"unsupported command: {args.command}")
    except (CaseValidationError, ValueError, OSError) as error:
        _emit_error("input-validation", error)
        return 2
    except Exception as error:
        _emit_error("execution", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
