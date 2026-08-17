"""Canonical records, fingerprints, and artifact manifests."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping


CAVITY_GENERATOR_SOURCES = (
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/model.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/schema.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_reference.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/cavity_mesh.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/dolfinx_3d.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/records.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/publication.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/artifacts/path_safety.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_3d.py",
    "scripts/qualify_maxwell_3d.py",
)


def json_ready(value: Any) -> Any:
    """Convert supported scientific values to strict JSON-compatible objects."""
    if isinstance(value, complex):
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, Path):
        return value.as_posix()
    if is_dataclass(value):
        return json_ready(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): json_ready(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(child) for child in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("JSON numeric values must be finite")
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    to_list = getattr(value, "tolist", None)
    if callable(to_list):
        return json_ready(to_list())
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Encode a value identically across key insertion orders."""
    return json.dumps(
        json_ready(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def generator_source_identity(
    project_root: Path,
    relative_paths: tuple[str, ...] = CAVITY_GENERATOR_SOURCES,
) -> dict[str, Any]:
    """Hash the complete local source set that can generate cavity evidence."""
    root = Path(project_root).resolve(strict=True)
    files: list[dict[str, str]] = []
    for relative in sorted(relative_paths):
        lexical = Path(relative)
        if lexical.is_absolute() or ".." in lexical.parts:
            raise ValueError(f"generator source path must be project-relative: {relative}")
        source = root / lexical
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"generator source is not a regular file: {relative}")
        resolved = source.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError(f"generator source escaped project root: {relative}")
        files.append(
            {
                "path": lexical.as_posix(),
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            }
        )
    aggregate = hashlib.sha256(canonical_json_bytes(files)).hexdigest()
    return {
        "algorithm": "sha256",
        "aggregate_sha256": aggregate,
        "files": files,
    }


def case_fingerprint(
    case: Any,
    backend_versions: Mapping[str, str],
    *,
    environment_lock_sha256: str | None = None,
    generator_source_identity: Mapping[str, Any] | None = None,
) -> str:
    """Hash every materialized case input and its execution identity."""
    materialize = getattr(case, "materialized_record", None)
    case_record = materialize() if callable(materialize) else case
    payload = {
        "case": case_record,
        "backend_versions": dict(backend_versions),
    }
    if environment_lock_sha256 is not None:
        payload["environment_lock_sha256"] = environment_lock_sha256
    if generator_source_identity is not None:
        payload["generator_source_identity"] = generator_source_identity
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def write_json_record(value: Any, path: Path) -> None:
    """Write indented strict JSON terminated by one newline."""
    encoded = json.dumps(
        json_ready(value),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )
    path.write_text(encoded + "\n", encoding="utf-8")


def build_manifest(
    run_dir: Path,
    fingerprint: str,
    *,
    descriptions: Mapping[str, Mapping[str, str]],
) -> dict[str, Any]:
    """Hash a flat run inventory and attach physical metadata."""
    if not run_dir.is_dir() or run_dir.is_symlink():
        raise ValueError(f"run directory is invalid: {run_dir}")
    artifacts: list[dict[str, Any]] = []
    for path in sorted(run_dir.iterdir(), key=lambda item: item.name):
        if path.name == "manifest.json":
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"artifact must be a regular file: {path.name}")
        description = descriptions.get(path.name)
        if description is None:
            raise ValueError(f"missing artifact description: {path.name}")
        physical_meaning = description.get("physical_meaning")
        units = description.get("units")
        if not physical_meaning or not units:
            raise ValueError(f"incomplete artifact description: {path.name}")
        data = path.read_bytes()
        artifacts.append(
            {
                "path": path.name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "format": path.suffix.lower().lstrip(".") or "binary",
                "physical_meaning": physical_meaning,
                "units": units,
                "case_fingerprint": fingerprint,
            }
        )
    return {
        "schema_version": 1,
        "case_fingerprint": fingerprint,
        "artifacts": artifacts,
    }
