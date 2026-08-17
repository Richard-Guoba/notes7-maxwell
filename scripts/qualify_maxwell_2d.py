#!/usr/bin/env python3
"""Run reproducible Linux 2D solves against accepted Windows invariants."""

from __future__ import annotations

import argparse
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
    build_manifest,
    case_fingerprint,
    write_json_record,
)
from experiments.maxwell_solver.artifacts.publication import (  # noqa: E402
    find_cached_result,
    publish_accepted,
    publish_smoke,
)
from experiments.maxwell_solver.backends.femwell_2d import solve  # noqa: E402
from experiments.maxwell_solver.schema import load_case  # noqa: E402
from experiments.maxwell_solver.validation.regression_2d import (  # noqa: E402
    accepted_result_reference,
    compare_reference,
    load_complex_npz,
    resample_rectilinear_field,
)
from experiments.maxwell_solver.visualization.fields_2d import render_2d  # noqa: E402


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
    if profile == "production":
        project = Path(project_root).resolve(strict=True)
        expected = (
            project / "assets" / "experiments" / "wsl_validation"
        ).resolve(strict=False)
        if resolved_without_creation != expected:
            raise ValueError(f"production output root must be {expected}")
    output.mkdir(parents=True, exist_ok=True)
    if output.is_symlink() or not output.is_dir():
        raise ValueError(f"output root must be a regular directory: {output}")
    return output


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
    staging: Path, output_root: Path, case_id: str, fingerprint: str
) -> Path:
    destination = output_root / "_unaccepted" / case_id / fingerprint
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.parent.is_symlink() or destination.exists() or destination.is_symlink():
        raise FileExistsError(f"unaccepted destination exists or is unsafe: {destination}")
    staging.replace(destination)
    return destination


def _cached_accepted_record(
    case_id: str,
    case: Any,
    output_root: Path,
    *,
    backend_versions: Mapping[str, str],
    environment_lock_sha256: str,
) -> dict | None:
    """Return a manifest-verified accepted record for this exact case input."""
    fingerprint = case_fingerprint(
        case,
        backend_versions,
        environment_lock_sha256=environment_lock_sha256,
    )
    candidate = find_cached_result(output_root, case_id, fingerprint)
    if candidate is None:
        return None
    try:
        result = json.loads((candidate / "result.json").read_text(encoding="utf-8"))
        environment = json.loads(
            (candidate / "environment.json").read_text(encoding="utf-8")
        )
        record = json.loads(
            (candidate / "regression.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return None
    if (
        result.get("backend", {}).get("versions") != dict(backend_versions)
        or environment.get("lock_sha256") != environment_lock_sha256
    ):
        return None
    if (
        record.get("status") == "accepted"
        and record.get("case_id") == case_id
        and record.get("case_fingerprint") == fingerprint
        and record.get("artifact_directory")
        == (Path(case_id) / fingerprint).as_posix()
    ):
        return record
    return None


def qualify_case(case_id: str, output_root: Path, *, profile: str) -> dict:
    """Solve, render, compare, and persist one case qualification record."""
    declaration = _CASES[case_id]
    case = load_case(declaration["case"])
    backend_versions = _current_backend_versions(case_id)
    environment_lock_sha256 = _current_environment_lock_sha256()
    if profile == "production":
        cached = _cached_accepted_record(
            case_id,
            case,
            output_root,
            backend_versions=backend_versions,
            environment_lock_sha256=environment_lock_sha256,
        )
        if cached is not None:
            return cached
    output = Path(tempfile.mkdtemp(dir=output_root, prefix=f".{case_id}-"))
    result = solve(case, output, profile=profile)
    reference_root = declaration["reference"]
    prefix = declaration["prefix"]
    reference = accepted_result_reference(reference_root / f"{prefix}_results.json")
    reference_arrays = load_complex_npz(reference_root / f"{prefix}_fields.npz")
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
    rendered = render_2d(result, output) if declaration["render"] else ()
    if result.metadata["backend_versions"] != backend_versions:
        raise RuntimeError("driver backend versions differ from the active environment")
    fingerprint = case_fingerprint(
        case,
        backend_versions,
        environment_lock_sha256=environment_lock_sha256,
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
    record = {
        "schema_version": 1,
        "case_id": case_id,
        "profile": profile,
        "status": status,
        "case_fingerprint": fingerprint,
        "artifact_directory": relative_artifact_directory.as_posix(),
        "windows_reference": {
            "result": reference_result.relative_to(PROJECT_ROOT).as_posix(),
            "result_sha256": _sha256(reference_result),
            "fields": reference_fields.relative_to(PROJECT_ROOT).as_posix(),
            "fields_sha256": _sha256(reference_fields),
        },
        "linux_environment_lock_sha256": environment_lock_sha256,
        "backend_versions": backend_versions,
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
        },
        output / "environment.json",
    )
    (output / "solver.log").write_text(
        f"case_id={case_id}\nprofile={profile}\nstatus={status}\n"
        f"backend={result.backend_name}\nfingerprint={fingerprint}\n",
        encoding="utf-8",
    )
    manifest = build_manifest(
        output,
        fingerprint,
        descriptions=_artifact_descriptions(output, rendered),
    )
    write_json_record(manifest, output / "manifest.json")
    if status == "accepted":
        publish_accepted(output, output_root, case_id, fingerprint)
    elif status == "smoke-test":
        publish_smoke(output, output_root, case_id, fingerprint)
    else:
        _preserve_unaccepted(output, output_root, case_id, fingerprint)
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
    output_root: Path,
    summary: Mapping[str, Any],
    *,
    full_production: bool,
) -> Path:
    """Preserve canonical acceptance summary; isolate every other invocation."""
    canonical = output_root / "summary.json"
    if full_production and _write_once_summary(canonical, summary):
        return canonical
    digest = hashlib.sha256(_summary_bytes(summary)).hexdigest()
    invocation = output_root / "_summaries" / f"{digest}.json"
    _write_once_summary(invocation, summary)
    return invocation


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    output_root = validate_output_root(
        arguments.output_root, profile=arguments.profile
    )
    case_ids = arguments.cases or list(_CASES)
    records = [
        qualify_case(case_id, output_root, profile=arguments.profile)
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
        output_root,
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
