"""Canonical records, fingerprints, and artifact manifests."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping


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


def case_fingerprint(
    case: Any,
    backend_versions: Mapping[str, str],
    *,
    environment_lock_sha256: str | None = None,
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
