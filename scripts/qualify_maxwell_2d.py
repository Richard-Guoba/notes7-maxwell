#!/usr/bin/env python3
"""Run reproducible Linux 2D solves against accepted Windows invariants."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
from typing import Any, Mapping, Sequence

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.maxwell_solver.artifacts.records import (  # noqa: E402
    _read_owned_file,
    analytic_2d_generator_sources,
    build_manifest,
    canonical_json_bytes,
    case_fingerprint,
    generator_source_identity,
    write_json_record,
)
from experiments.maxwell_solver.artifacts.publication import (  # noqa: E402
    PublicationError,
    _actual_path,
    _require_retained_directory_binding,
    _validated_cache_path,
    find_cached_result,
    publish_accepted,
    publish_directory_no_replace,
    publish_smoke,
)
from experiments.maxwell_solver.artifacts.path_safety import (  # noqa: E402
    OwnedDirectory,
    open_owned_directory,
)
from experiments.maxwell_solver.backends.femwell_2d import (  # noqa: E402
    materialize_parameters,
    solve,
)
from experiments.maxwell_solver.cli import (  # noqa: E402
    _safe_output_root,
    _validated_result_directory,
)
from experiments.maxwell_solver.schema import load_case  # noqa: E402
from experiments.maxwell_solver.validation.regression_2d import (  # noqa: E402
    accepted_result_reference,
    compare_reference,
    load_complex_npz,
    resample_rectilinear_field,
)
from experiments.maxwell_solver.validation.convergence import (  # noqa: E402
    AcceptanceReport,
    evaluate_locked_gates,
)
from experiments.maxwell_solver.visualization.owned_2d import (  # noqa: E402
    render_2d_owned,
)


_CASES = {
    "1b_slab_fem": {
        "case": PROJECT_ROOT / "cases" / "1b_slab_fem.json",
        "reference": NOTES_ROOT / "assets" / "experiments" / "ch01" / "slab",
        "prefix": "1b",
        "fields": ("te0_profile",),
        "render": False,
    },
    "1c_rectangular": {
        "case": PROJECT_ROOT / "cases" / "1c_rectangular.json",
        "reference": (
            NOTES_ROOT / "assets" / "experiments" / "ch01" / "rectangular"
        ),
        "prefix": "1c",
        "fields": tuple(
            f"principal_{field}{component}"
            for field in ("E", "H")
            for component in ("x", "y", "z")
        ),
        "render": True,
    },
    "1d_triangular": {
        "case": PROJECT_ROOT / "cases" / "1d_triangular.json",
        "reference": (
            NOTES_ROOT / "assets" / "experiments" / "ch01" / "triangular"
        ),
        "prefix": "1d",
        "fields": tuple(
            f"principal_{field}{component}"
            for field in ("E", "H")
            for component in ("x", "y", "z")
        ),
        "render": True,
    },
    "2a_uniform_pair": {
        "case": PROJECT_ROOT / "cases" / "2a_uniform_pair.json",
        "reference": (
            NOTES_ROOT / "assets" / "experiments" / "ch02" / "uniform_pair"
        ),
        "prefix": "2a",
        "fields": tuple(
            f"global_{parity}_{field}{component}"
            for parity in ("even", "odd")
            for field in ("E", "H")
            for component in ("x", "y", "z")
        ),
        "render": True,
    },
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _current_backend_versions(case_id: str) -> dict[str, str]:
    """Resolve the active dependencies independently of cached evidence."""
    import matplotlib
    import scipy
    import skfem

    versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "scikit-fem": skfem.__version__,
        "matplotlib": matplotlib.__version__,
    }
    if case_id != "1b_slab_fem":
        versions.update(
            femwell=metadata.version("femwell"),
            gmsh=metadata.version("gmsh"),
        )
    return versions


def _current_environment_lock_sha256() -> str:
    """Return the active Linux environment lock identity."""
    return _sha256(PROJECT_ROOT / "environments" / "requirements-linux-2d.lock")


def _current_generator_source_identity() -> dict[str, Any]:
    """Resolve the stable local source closure used by every 2D generator."""
    paths = analytic_2d_generator_sources(PROJECT_ROOT)
    return generator_source_identity(PROJECT_ROOT, paths)


def _qualification_reference_payload(
    case_id: str,
) -> dict[str, dict[str, Any]]:
    """Capture each frozen Windows reference once through one retained dirfd."""
    declaration = _CASES[case_id]
    reference_root = Path(declaration["reference"])
    prefix = str(declaration["prefix"])
    names = {
        "result": f"{prefix}_results.json",
        "fields": f"{prefix}_fields.npz",
    }
    with open_owned_directory(
        reference_root,
        trusted_root=reference_root.parent,
        label=f"{case_id} frozen Windows reference",
    ) as owned_reference:
        return {
            role: {"name": name, "data": _read_owned_file(owned_reference, name)}
            for role, name in names.items()
        }


def _qualification_input_identity(
    case_id: str,
    case: Any,
    *,
    reference_payload: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Hash every immutable non-Python input consulted by qualification."""
    payload = (
        _qualification_reference_payload(case_id)
        if reference_payload is None
        else reference_payload
    )
    records: dict[str, dict[str, str]] = {}
    for role in ("result", "fields"):
        item = payload[role]
        name = item.get("name")
        data = item.get("data")
        if not isinstance(name, str) or not isinstance(data, bytes):
            raise TypeError(f"qualification reference payload is invalid: {role}")
        records[role] = {
            "name": name,
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    # This verifies the actual frozen FEM baseline bytes against the hashes in
    # the case before a cache hit can bypass adapter materialization.  The case
    # record already binds those expected hashes into the fingerprint.
    materialize_parameters(case)
    baseline_pins = {
        name: str(case.solver[name])
        for name in (
            "accepted_parameter_sha256",
            "accepted_guide_parameter_sha256",
        )
        if name in case.solver
    }
    return {
        "windows_reference": records,
        "fem_baseline_pins": baseline_pins,
    }


def _current_qualification_identity(
    case_id: str,
    case: Any,
    *,
    reference_payload: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Combine the Python closure with immutable qualification inputs."""
    return {
        **_current_generator_source_identity(),
        "qualification_inputs": _qualification_input_identity(
            case_id, case, reference_payload=reference_payload
        ),
    }


def qualification_status(profile: str, accepted: bool) -> str:
    """Keep reduced test-profile evidence from acquiring accepted status."""
    if profile not in {"test", "production"}:
        raise ValueError(f"unsupported qualification profile: {profile}")
    if not accepted:
        return "computed-unaccepted"
    return "accepted" if profile == "production" else "smoke-test"


def qualification_summary_status(statuses: Sequence[str]) -> str:
    """Return the weakest status across one non-empty qualification batch."""
    values = tuple(statuses)
    if not values:
        raise ValueError("qualification summary requires at least one case")
    if "computed-unaccepted" in values:
        return "computed-unaccepted"
    if all(value == "accepted" for value in values):
        return "accepted"
    if all(value == "smoke-test" for value in values):
        return "smoke-test"
    raise ValueError(f"incompatible qualification statuses: {values}")


def qualification_exit_code(status: str) -> int:
    """Treat accepted production and completed smoke evidence as successful."""
    return 0 if status in {"accepted", "smoke-test"} else 1


def validate_output_root(
    path: Path, *, profile: str, project_root: Path = PROJECT_ROOT
) -> Path:
    """Create a native output root after rejecting linked ancestors and /mnt."""
    if profile not in {"test", "production"}:
        raise ValueError(f"unsupported qualification profile: {profile}")
    output = Path(path).absolute()
    current = output
    while True:
        if current.is_symlink():
            raise ValueError(f"output root contains a link: {current}")
        parent = current.parent
        if parent == current:
            break
        current = parent
    resolved_without_creation = output.resolve(strict=False)
    mount_root = Path("/mnt")
    if (
        resolved_without_creation == mount_root
        or mount_root in resolved_without_creation.parents
    ):
        raise ValueError(f"output root must not resolve under /mnt: {output}")
    notes_root = Path(NOTES_ROOT).resolve(strict=False)
    if (
        resolved_without_creation == notes_root
        or notes_root in resolved_without_creation.parents
    ):
        raise ValueError(
            f"output root must not resolve under frozen Notes tree "
            f"{NOTES_ROOT}: {output}"
        )
    if profile == "production":
        project = Path(project_root).resolve(strict=True)
        expected = (
            project / "assets" / "experiments" / "wsl_validation"
        ).resolve(strict=False)
        if resolved_without_creation != expected:
            raise ValueError(f"production output root must be {expected}")
    return _safe_output_root(output)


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
        "result.json": ("backend result and qualification status", "mixed"),
        "validation.json": ("metric-by-metric acceptance decisions", "mixed"),
        "environment.json": ("resolved backend and environment identity", "mixed"),
        "regression.json": ("cross-platform regression record", "mixed"),
        "solver.log": ("qualification execution log", "text"),
    }
    for name, (meaning, units) in canonical.items():
        descriptions[name] = {"physical_meaning": meaning, "units": units}
    for path in staging.iterdir():
        if path.name in descriptions or path.name == "manifest.json":
            continue
        if path.suffix == ".npz":
            meaning, units = "portable sampled complex field arrays", "mixed"
        elif path.suffix == ".msh":
            meaning, units = "finite-element mesh", "um"
        elif path.suffix == ".json":
            meaning, units = "accepted frozen-driver result", "mixed"
        elif path.suffix == ".png":
            meaning, units = "accepted frozen-driver visualization", "mixed"
        else:
            meaning, units = "solver artifact", "mixed"
        descriptions[path.name] = {"physical_meaning": meaning, "units": units}
    return descriptions


def _preserve_unaccepted(
    staging: Path | OwnedDirectory,
    output_root: Path | OwnedDirectory,
    case_id: str,
    fingerprint: str,
) -> Path:
    with ExitStack() as stack:
        if isinstance(output_root, OwnedDirectory):
            owned_output = output_root
        else:
            output_path = Path(output_root)
            owned_output = stack.enter_context(
                open_owned_directory(
                    output_path,
                    trusted_root=output_path.parent,
                    label="2D qualification output root",
                )
            )
        with owned_output.child("_unaccepted", create=True) as rejected:
            with rejected.child(case_id, create=True) as rejected_case:
                return publish_directory_no_replace(
                    staging,
                    rejected_case,
                    fingerprint,
                    label="unaccepted qualification",
                )


def _cached_accepted_record(
    case_id: str,
    case: Any,
    output_root: Path | OwnedDirectory,
    *,
    backend_versions: Mapping[str, str],
    environment_lock_sha256: str,
    source_identity: Mapping[str, Any],
) -> dict | None:
    """Read a verified cache record while retaining its directory descriptor."""
    fingerprint = case_fingerprint(
        case,
        backend_versions,
        environment_lock_sha256=environment_lock_sha256,
        generator_source_identity=source_identity,
    )
    with ExitStack() as stack:
        if isinstance(output_root, OwnedDirectory):
            owned_root = output_root
        else:
            output_path = Path(output_root)
            owned_root = stack.enter_context(
                open_owned_directory(
                    output_path,
                    trusted_root=output_path.parent,
                    label="2D accepted cache root",
                )
            )
        try:
            case_directory = stack.enter_context(owned_root.child(case_id))
            destination = stack.enter_context(case_directory.child(fingerprint))
        except FileNotFoundError:
            return None
        try:
            _validated_cache_path(destination, fingerprint, status="accepted")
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
            record = captured_record("regression.json")
            cached_input = captured_record("input.json")
            validation = captured_record("validation.json")
            manifest = captured_record("manifest.json")
            # Revalidate through the same retained fd after consuming records,
            # closing both the validation/read and read/return handoff windows.
            _validated_cache_path(destination, fingerprint, status="accepted")
            _final_result, _final_case, final_payloads = (
                _validated_result_directory(destination)
            )
            if final_payloads != payloads:
                raise RuntimeError(
                    "existing 2D accepted cache changed during verification"
                )
            expected_source = dict(source_identity)
            expected_versions = dict(backend_versions)
            result_backend = result.get("backend")
            consistent = (
                cached_input == case.materialized_record()
                and result.get("status") == "accepted"
                and result.get("case_id") == case_id
                and result.get("analysis_type") == case.analysis_type
                and result.get("case_fingerprint") == fingerprint
                and isinstance(result_backend, Mapping)
                and result_backend.get("name") == "femwell-2d"
                and result_backend.get("versions") == expected_versions
                and result.get("generator_source_identity") == expected_source
                and environment.get("environment") == "maxwell-2d"
                and environment.get("lock_sha256") == environment_lock_sha256
                and environment.get("backend_versions") == expected_versions
                and environment.get("generator_source_identity") == expected_source
                and manifest.get("case_fingerprint") == fingerprint
                and manifest.get("generator_source_identity") == expected_source
                and validation.get("status") == "accepted"
                and validation.get("accepted") is True
                and validation.get("failures") in ([], ())
                and record.get("status") == "accepted"
                and record.get("case_id") == case_id
                and record.get("case_fingerprint") == fingerprint
                and record.get("generator_source_identity") == expected_source
                and record.get("artifact_directory")
                == (Path(case_id) / fingerprint).as_posix()
            )
            if not consistent:
                raise RuntimeError(
                    "existing 2D accepted cache metadata does not match current identity"
                )
            try:
                for retained in (owned_root, case_directory, destination):
                    _require_retained_directory_binding(retained)
            except PublicationError as error:
                raise RuntimeError(
                    "existing 2D accepted cache directory binding changed"
                ) from error
            return record
        except RuntimeError:
            raise
        except (
            OSError,
            UnicodeError,
            ValueError,
            json.JSONDecodeError,
            PublicationError,
        ) as error:
            raise RuntimeError(
                "existing 2D accepted cache failed retained verification"
            ) from error


def qualify_case(case_id: str, output_root: Path, *, profile: str) -> dict:
    """Qualify one case beneath a retained native output-root descriptor."""
    output_path = Path(output_root)
    with open_owned_directory(
        output_path,
        trusted_root=output_path.parent,
        label="2D qualification output root",
    ) as owned_output:
        return _qualify_case_owned(case_id, owned_output, profile=profile)


def _qualify_case_owned(
    case_id: str, output_root: OwnedDirectory, *, profile: str
) -> dict:
    """Resolve identities and use a verified cache or retained staging area."""
    declaration = _CASES[case_id]
    case = load_case(declaration["case"])
    backend_versions = _current_backend_versions(case_id)
    environment_lock_sha256 = _current_environment_lock_sha256()
    reference_payload = _qualification_reference_payload(case_id)
    source_identity = _current_qualification_identity(
        case_id, case, reference_payload=reference_payload
    )
    if profile == "production":
        cached = _cached_accepted_record(
            case_id,
            case,
            output_root,
            backend_versions=backend_versions,
            environment_lock_sha256=environment_lock_sha256,
            source_identity=source_identity,
        )
        if cached is not None:
            current_identity = _current_qualification_identity(case_id, case)
            if canonical_json_bytes(current_identity) != canonical_json_bytes(
                source_identity
            ):
                raise RuntimeError(
                    "generator source or qualification input changed during "
                    "2D cache verification"
                )
            return cached
    with output_root.temporary(prefix=f"{case_id}-") as owned_staging:
        return _generate_qualification(
            case_id,
            case,
            declaration,
            output_root,
            owned_staging,
            profile=profile,
            backend_versions=backend_versions,
            environment_lock_sha256=environment_lock_sha256,
            source_identity=source_identity,
            reference_payload=reference_payload,
        )


def _generate_qualification(
    case_id: str,
    case: Any,
    declaration: Mapping[str, Any],
    output_root: OwnedDirectory,
    owned_staging: OwnedDirectory,
    *,
    profile: str,
    backend_versions: Mapping[str, str],
    environment_lock_sha256: str,
    source_identity: Mapping[str, Any],
    reference_payload: Mapping[str, Mapping[str, Any]],
) -> dict:
    """Generate and publish one qualification from retained descriptors."""
    output = owned_staging.kernel_path
    result = solve(case, owned_staging, profile=profile)
    reference_root = declaration["reference"]
    prefix = declaration["prefix"]
    reference = accepted_result_reference(reference_payload["result"]["data"])
    reference_arrays = load_complex_npz(reference_payload["fields"]["data"])
    selected_fields = {}
    for name in declaration["fields"]:
        field = reference_arrays[name]
        observed = result.arrays[name]
        reference_x = np.real(reference_arrays["x_um"])
        observed_x = np.real(result.arrays["x_um"])
        reference_y = np.real(reference_arrays.get("y_um", np.asarray([])))
        observed_y = np.real(result.arrays.get("y_um", np.asarray([])))
        grids_differ = (
            field.ndim == 2
            and (
                reference_x.shape != observed_x.shape
                or reference_y.shape != observed_y.shape
                or not np.allclose(reference_x, observed_x, rtol=0.0, atol=1e-12)
                or not np.allclose(reference_y, observed_y, rtol=0.0, atol=1e-12)
            )
        )
        if grids_differ:
            field = resample_rectilinear_field(
                field,
                reference_x,
                reference_y,
                observed_x,
                observed_y,
            )
        selected_fields[name] = field
    comparison = compare_reference(
        result,
        reference,
        selected_fields,
        scalar_relative_tolerance=1e-3,
        field_overlap_tolerance=0.80,
        phase_aligned_error_tolerance=1.0,
    )
    locked = evaluate_locked_gates(case, result.metrics)
    if not locked.accepted:
        comparison = AcceptanceReport(
            accepted=False,
            decisions=comparison.decisions + locked.decisions,
            metrics={**comparison.metrics, **locked.metrics},
            limits={**comparison.limits, **locked.limits},
            failures=comparison.failures + locked.failures,
        )
    rendered = render_2d_owned(result, owned_staging) if declaration["render"] else ()
    if result.metadata["backend_versions"] != backend_versions:
        raise RuntimeError("driver backend versions differ from the active environment")
    fingerprint = case_fingerprint(
        case,
        backend_versions,
        environment_lock_sha256=environment_lock_sha256,
        generator_source_identity=source_identity,
    )
    status = qualification_status(profile, comparison.accepted)
    relative_artifact_directory = (
        Path(case_id) / fingerprint
        if status == "accepted"
        else Path("_smoke") / case_id / fingerprint
        if status == "smoke-test"
        else Path("_unaccepted") / case_id / fingerprint
    )
    reference_result = reference_root / f"{prefix}_results.json"
    reference_fields = reference_root / f"{prefix}_fields.npz"
    qualification_inputs = source_identity["qualification_inputs"][
        "windows_reference"
    ]

    def portable_reference(path: Path) -> str:
        try:
            return path.relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            return path.name

    record = {
        "schema_version": 1,
        "case_id": case_id,
        "profile": profile,
        "status": status,
        "case_fingerprint": fingerprint,
        "artifact_directory": relative_artifact_directory.as_posix(),
        "windows_reference": {
            "result": portable_reference(reference_result),
            "result_sha256": qualification_inputs["result"]["sha256"],
            "fields": portable_reference(reference_fields),
            "fields_sha256": qualification_inputs["fields"]["sha256"],
        },
        "linux_environment_lock_sha256": environment_lock_sha256,
        "backend_versions": backend_versions,
        "generator_source_identity": source_identity,
        "metrics": comparison.metrics,
        "limits": comparison.limits,
        "decisions": comparison.decisions,
        "failures": comparison.failures,
        "driver_artifacts": result.metadata["artifact_names"],
        "common_plots": [item.path.name for item in rendered],
    }
    write_json_record(record, output / "regression.json")
    write_json_record(case.materialized_record(), output / "input.json")
    write_json_record(
        {
            "schema_version": 1,
            "status": status,
            "case_id": case_id,
            "analysis_type": case.analysis_type,
            "case_fingerprint": fingerprint,
            "backend": {
                "name": result.backend_name,
                "versions": backend_versions,
            },
            "generator_source_identity": source_identity,
            "metrics": result.metrics,
        },
        output / "result.json",
    )
    write_json_record(
        {
            "schema_version": 1,
            "status": status,
            "accepted": comparison.accepted,
            "metrics": comparison.metrics,
            "limits": comparison.limits,
            "decisions": comparison.decisions,
            "failures": comparison.failures,
        },
        output / "validation.json",
    )
    write_json_record(
        {
            "schema_version": 1,
            "environment": "maxwell-2d",
            "lock": "environments/requirements-linux-2d.lock",
            "lock_sha256": record["linux_environment_lock_sha256"],
            "backend_versions": backend_versions,
            "generator_source_identity": source_identity,
        },
        output / "environment.json",
    )
    (output / "solver.log").write_text(
        f"case_id={case_id}\nprofile={profile}\nstatus={status}\n"
        f"backend={result.backend_name}\nfingerprint={fingerprint}\n",
        encoding="utf-8",
    )
    manifest = build_manifest(
        owned_staging,
        fingerprint,
        descriptions=_artifact_descriptions(output, rendered),
        generator_source_identity=source_identity,
    )
    write_json_record(manifest, output / "manifest.json")
    if canonical_json_bytes(
        _current_qualification_identity(case_id, case)
    ) != canonical_json_bytes(source_identity):
        raise RuntimeError(
            "generator source or qualification input changed during 2D qualification"
        )
    if status == "accepted":
        publish_accepted(owned_staging, output_root, case_id, fingerprint)
    elif status == "smoke-test":
        publish_smoke(owned_staging, output_root, case_id, fingerprint)
    else:
        _preserve_unaccepted(owned_staging, output_root, case_id, fingerprint)
    return record
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--profile", choices=("test", "production"), default="test")
    parser.add_argument(
        "--case",
        action="append",
        choices=tuple(_CASES),
        dest="cases",
        help="case to run; repeat to select multiple (default: all)",
    )
    return parser


def _summary_bytes(summary: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _write_once_summary(path: Path, summary: Mapping[str, Any]) -> bool:
    """Atomically write a summary only when its destination is absent."""
    encoded = _summary_bytes(summary)
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"summary path is not a regular file: {path}")
        return path.read_bytes() == encoded
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise ValueError(f"summary directory is invalid: {path.parent}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(encoded)
        temporary_path = Path(temporary.name)
    try:
        os.link(temporary_path, path)
    except FileExistsError:
        return path.is_file() and not path.is_symlink() and path.read_bytes() == encoded
    finally:
        temporary_path.unlink(missing_ok=True)
    return True


def _publish_summary(
    output_root: Path | OwnedDirectory,
    summary: Mapping[str, Any],
    *,
    full_production: bool,
) -> Path:
    """Preserve canonical acceptance summary; isolate every other invocation."""
    encoded = _summary_bytes(summary)

    def write_once(directory: OwnedDirectory, name: str) -> bool:
        if directory.exists(name):
            return _read_owned_file(directory, name) == encoded
        try:
            directory.write_new_atomic(name, encoded)
        except FileExistsError:
            return _read_owned_file(directory, name) == encoded
        return True

    with ExitStack() as stack:
        if isinstance(output_root, OwnedDirectory):
            owned_root = output_root
        else:
            output_path = Path(output_root)
            owned_root = stack.enter_context(
                open_owned_directory(
                    output_path,
                    trusted_root=output_path.parent,
                    label="2D summary output root",
                )
            )
        if full_production and write_once(owned_root, "summary.json"):
            return _actual_path(owned_root) / "summary.json"
        digest = hashlib.sha256(encoded).hexdigest()
        name = f"{digest}.json"
        summaries = stack.enter_context(owned_root.child("_summaries", create=True))
        write_once(summaries, name)
        return _actual_path(summaries) / name


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    output_root = validate_output_root(
        arguments.output_root, profile=arguments.profile
    )
    case_ids = arguments.cases or list(_CASES)
    with open_owned_directory(
        output_root,
        trusted_root=output_root.parent,
        label="2D qualification batch output root",
    ) as owned_output:
        records = [
            _qualify_case_owned(case_id, owned_output, profile=arguments.profile)
            for case_id in case_ids
        ]
        summary = {
            "schema_version": 1,
            "profile": arguments.profile,
            "status": qualification_summary_status(
                [record["status"] for record in records]
            ),
            "cases": [
                {
                    "case_id": record["case_id"],
                    "status": record["status"],
                    "case_fingerprint": record["case_fingerprint"],
                    "artifact_directory": record["artifact_directory"],
                    "failures": record["failures"],
                }
                for record in records
            ],
        }
        summary_path = _publish_summary(
            owned_output,
            summary,
            full_production=(
                arguments.profile == "production"
                and tuple(case_ids) == tuple(_CASES)
                and summary["status"] == "accepted"
            ),
        )
    print(summary_path)
    return qualification_exit_code(summary["status"])


if __name__ == "__main__":
    raise SystemExit(main())
