"""Safe cache lookup and atomic accepted-result publication."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any


_SAFE_COMPONENT = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_PUBLISHABLE_STATUSES = frozenset({"accepted", "smoke-test"})


class PublicationError(RuntimeError):
    """Raised when staging cannot be safely promoted."""


def _safe_component(value: str, label: str) -> str:
    if not isinstance(value, str) or _SAFE_COMPONENT.fullmatch(value) is None:
        raise ValueError(f"{label} is not a safe path component: {value}")
    return value


def _flat_regular_files(directory: Path) -> tuple[Path, ...]:
    files: list[Path] = []
    for entry in sorted(directory.iterdir(), key=lambda item: item.name):
        if entry.is_symlink():
            raise PublicationError(f"artifact link is not allowed: {entry.name}")
        if not entry.is_file():
            raise PublicationError(
                f"artifact must be a flat regular file: {entry.name}"
            )
        if entry.stat(follow_symlinks=False).st_nlink != 1:
            raise PublicationError(f"artifact hard link is not allowed: {entry.name}")
        files.append(entry)
    return tuple(files)


def _strict_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=lambda token: (_ for _ in ()).throw(
                ValueError(f"non-standard JSON constant: {token}")
            ),
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise PublicationError(f"invalid JSON artifact {path.name}: {error}") from error
    if not isinstance(value, dict):
        raise PublicationError(f"JSON artifact must contain an object: {path.name}")
    return value


def _verify_manifest(directory: Path, fingerprint: str) -> None:
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise PublicationError("manifest.json is missing or invalid")
    manifest = _strict_json(manifest_path)
    if manifest.get("case_fingerprint") != fingerprint:
        raise PublicationError("manifest case fingerprint does not match")
    declared = manifest.get("artifacts")
    if not isinstance(declared, list):
        raise PublicationError("manifest artifacts must be a list")

    actual_names = {
        path.name for path in _flat_regular_files(directory) if path.name != "manifest.json"
    }
    declared_names: set[str] = set()
    for record in declared:
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            raise PublicationError("manifest contains an invalid artifact record")
        name = record["path"]
        _safe_component(name.replace(".", "_"), "artifact path")
        if "/" in name or "\\" in name or name in declared_names:
            raise PublicationError(f"manifest artifact path is invalid: {name}")
        declared_names.add(name)
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise PublicationError(f"manifest artifact is missing: {name}")
        data = path.read_bytes()
        if record.get("size") != len(data):
            raise PublicationError(f"manifest size mismatch: {name}")
        if record.get("sha256") != hashlib.sha256(data).hexdigest():
            raise PublicationError(f"manifest hash mismatch: {name}")
        if record.get("case_fingerprint") != fingerprint:
            raise PublicationError(f"artifact fingerprint mismatch: {name}")
    if actual_names != declared_names:
        extra = sorted(actual_names - declared_names)
        missing = sorted(declared_names - actual_names)
        raise PublicationError(
            f"manifest inventory mismatch; extra={extra}, missing={missing}"
        )


def _validate_staging(staging: Path, fingerprint: str, *, status: str) -> None:
    if staging.is_symlink() or not staging.is_dir():
        raise PublicationError(f"staging directory is invalid: {staging}")
    _flat_regular_files(staging)
    result_path = staging / "result.json"
    if not result_path.is_file() or result_path.is_symlink():
        raise PublicationError("result.json is missing or invalid")
    result = _strict_json(result_path)
    if status not in _PUBLISHABLE_STATUSES:
        raise ValueError(f"status is not publishable: {status}")
    if result.get("status") != status:
        raise PublicationError(
            f"result status is not publishable as {status}: {result.get('status')}"
        )
    _verify_manifest(staging, fingerprint)


def publish_accepted(
    staging: Path,
    root: Path,
    case_id: str,
    fingerprint: str,
) -> Path:
    """Atomically promote a verified staging directory without replacement."""
    case_id = _safe_component(case_id, "case_id")
    fingerprint = _safe_component(fingerprint, "fingerprint")
    if root.is_symlink() or not root.is_dir():
        raise PublicationError(f"publication root is invalid: {root}")
    _validate_staging(staging, fingerprint, status="accepted")

    root = root.resolve(strict=True)
    case_directory = root / case_id
    case_directory.mkdir(exist_ok=True)
    if case_directory.is_symlink() or case_directory.resolve().parent != root:
        raise PublicationError("case publication directory escaped the root")
    destination = case_directory / fingerprint
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"accepted destination already exists: {destination}")
    if os.stat(staging).st_dev != os.stat(case_directory).st_dev:
        raise PublicationError("staging and publication root are on different filesystems")

    os.replace(staging, destination)
    return destination


def publish_smoke(
    staging: Path,
    root: Path,
    case_id: str,
    fingerprint: str,
) -> Path:
    """Atomically publish smoke-only evidence outside the accepted cache."""
    case_id = _safe_component(case_id, "case_id")
    fingerprint = _safe_component(fingerprint, "fingerprint")
    if root.is_symlink() or not root.is_dir():
        raise PublicationError(f"publication root is invalid: {root}")
    _validate_staging(staging, fingerprint, status="smoke-test")

    root = root.resolve(strict=True)
    smoke_root = root / "_smoke"
    smoke_root.mkdir(exist_ok=True)
    if smoke_root.is_symlink() or smoke_root.resolve().parent != root:
        raise PublicationError("smoke publication directory escaped the root")
    case_directory = smoke_root / case_id
    case_directory.mkdir(exist_ok=True)
    if case_directory.is_symlink() or case_directory.resolve().parent != smoke_root:
        raise PublicationError("smoke case directory escaped the root")
    destination = case_directory / fingerprint
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"smoke destination already exists or is unsafe: {destination}")
    if os.stat(staging).st_dev != os.stat(case_directory).st_dev:
        raise PublicationError("staging and publication root are on different filesystems")

    os.replace(staging, destination)
    return destination


def find_cached_result(
    root: Path, case_id: str, fingerprint: str
) -> Path | None:
    """Return a cache hit only when status, inventory, and hashes all verify."""
    try:
        case_id = _safe_component(case_id, "case_id")
        fingerprint = _safe_component(fingerprint, "fingerprint")
        root = root.resolve(strict=True)
        destination = root / case_id / fingerprint
        if destination.is_symlink() or not destination.is_dir():
            return None
        _validate_staging(destination, fingerprint, status="accepted")
    except (OSError, ValueError, PublicationError):
        return None
    return destination


def find_cached_smoke(
    root: Path, case_id: str, fingerprint: str
) -> Path | None:
    """Return an immutable smoke cache hit only after full hash verification."""
    try:
        case_id = _safe_component(case_id, "case_id")
        fingerprint = _safe_component(fingerprint, "fingerprint")
        root = root.resolve(strict=True)
        destination = root / "_smoke" / case_id / fingerprint
        if destination.is_symlink() or not destination.is_dir():
            return None
        _validate_staging(destination, fingerprint, status="smoke-test")
    except (OSError, ValueError, PublicationError):
        return None
    return destination
