"""Safe cache lookup and atomic accepted-result publication."""

from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any

from .path_safety import OwnedDirectory, open_owned_directory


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


def _owned_path(directory: Path | OwnedDirectory) -> Path:
    return (
        directory.kernel_path
        if isinstance(directory, OwnedDirectory)
        else Path(directory)
    )


def _validate_staging(
    staging: Path | OwnedDirectory, fingerprint: str, *, status: str
) -> None:
    staging_path = _owned_path(staging)
    invalid = (
        not stat.S_ISDIR(os.fstat(staging.fd).st_mode)
        if isinstance(staging, OwnedDirectory)
        else staging_path.is_symlink() or not staging_path.is_dir()
    )
    if invalid:
        raise PublicationError(f"staging directory is invalid: {staging_path}")
    _flat_regular_files(staging_path)
    result_path = staging_path / "result.json"
    if not result_path.is_file() or result_path.is_symlink():
        raise PublicationError("result.json is missing or invalid")
    result = _strict_json(result_path)
    if status not in _PUBLISHABLE_STATUSES:
        raise ValueError(f"status is not publishable: {status}")
    if result.get("status") != status:
        raise PublicationError(
            f"result status is not publishable as {status}: {result.get('status')}"
        )
    _verify_manifest(staging_path, fingerprint)


def _open_for_operation(
    value: Path | OwnedDirectory,
    *,
    label: str,
    stack: ExitStack,
) -> OwnedDirectory:
    if isinstance(value, OwnedDirectory):
        return value
    path = Path(value) if Path(value).is_absolute() else Path.cwd() / Path(value)
    return stack.enter_context(
        open_owned_directory(
            path,
            trusted_root=path.parent,
            label=label,
        )
    )


def _actual_path(directory: OwnedDirectory) -> Path:
    return directory.kernel_path.resolve(strict=True)


def _stat_snapshot(metadata: os.stat_result) -> tuple[int, ...]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_mode,
        metadata.st_nlink,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _owned_directory_snapshot(
    directory: OwnedDirectory,
) -> tuple[tuple[int, ...], tuple[tuple[str, tuple[int, ...]], ...]]:
    names = sorted(os.listdir(directory.fd))
    entries = tuple(
        (
            name,
            _stat_snapshot(
                os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
            ),
        )
        for name in names
    )
    return _stat_snapshot(os.fstat(directory.fd)), entries


def _require_retained_directory_binding(
    directory: OwnedDirectory,
) -> os.stat_result:
    """Prove the retained fd is still named by its retained parent entry."""
    if directory.parent_fd is None or directory.name is None:
        raise PublicationError("cache directory has no retained parent binding")
    retained = os.fstat(directory.fd)
    try:
        named = os.stat(
            directory.name,
            dir_fd=directory.parent_fd,
            follow_symlinks=False,
        )
    except FileNotFoundError as error:
        raise PublicationError("cache directory binding disappeared") from error
    if not stat.S_ISDIR(named.st_mode) or (
        retained.st_dev,
        retained.st_ino,
    ) != (named.st_dev, named.st_ino):
        raise PublicationError("cache directory binding changed")
    return retained


def _require_path_matches_retained_directory(
    path: Path,
    retained: os.stat_result,
) -> None:
    try:
        visible = os.stat(path, follow_symlinks=False)
    except FileNotFoundError as error:
        raise PublicationError("validated cache path disappeared") from error
    if not stat.S_ISDIR(visible.st_mode) or (
        retained.st_dev,
        retained.st_ino,
    ) != (visible.st_dev, visible.st_ino):
        raise PublicationError("validated cache path changed")


def _validated_cache_path(
    destination: OwnedDirectory,
    fingerprint: str,
    *,
    status: str,
) -> Path:
    """Close the validation-to-return handoff window on a retained directory."""
    retained = _require_retained_directory_binding(destination)
    before = _owned_directory_snapshot(destination)
    _validate_staging(destination, fingerprint, status=status)
    _require_retained_directory_binding(destination)
    between = _owned_directory_snapshot(destination)
    _validate_staging(destination, fingerprint, status=status)
    _require_retained_directory_binding(destination)
    after = _owned_directory_snapshot(destination)
    if before != between or between != after:
        raise PublicationError("cache changed during validation handoff")
    _require_retained_directory_binding(destination)
    actual = _actual_path(destination)
    _require_retained_directory_binding(destination)
    _require_path_matches_retained_directory(actual, retained)
    if _owned_directory_snapshot(destination) != after:
        raise PublicationError("cache changed before validated path return")
    _require_retained_directory_binding(destination)
    _require_path_matches_retained_directory(actual, retained)
    return actual


def publish_accepted(
    staging: Path | OwnedDirectory,
    root: Path | OwnedDirectory,
    case_id: str,
    fingerprint: str,
) -> Path:
    """Atomically promote a verified staging directory without replacement."""
    case_id = _safe_component(case_id, "case_id")
    fingerprint = _safe_component(fingerprint, "fingerprint")
    with ExitStack() as stack:
        owned_staging = _open_for_operation(
            staging, label="accepted staging", stack=stack
        )
        owned_root = _open_for_operation(
            root, label="accepted publication root", stack=stack
        )
        _validate_staging(owned_staging, fingerprint, status="accepted")
        with owned_root.child(case_id, create=True) as case_directory:
            if case_directory.exists(fingerprint):
                raise FileExistsError(
                    "accepted destination already exists: "
                    f"{_actual_path(case_directory) / fingerprint}"
                )
            if os.fstat(owned_staging.fd).st_dev != os.fstat(case_directory.fd).st_dev:
                raise PublicationError(
                    "staging and publication root are on different filesystems"
                )
            owned_staging.rename_to(case_directory, fingerprint)
            return _actual_path(case_directory) / fingerprint


def publish_smoke(
    staging: Path | OwnedDirectory,
    root: Path | OwnedDirectory,
    case_id: str,
    fingerprint: str,
) -> Path:
    """Atomically publish smoke-only evidence outside the accepted cache."""
    case_id = _safe_component(case_id, "case_id")
    fingerprint = _safe_component(fingerprint, "fingerprint")
    with ExitStack() as stack:
        owned_staging = _open_for_operation(
            staging, label="smoke staging", stack=stack
        )
        owned_root = _open_for_operation(
            root, label="smoke publication root", stack=stack
        )
        _validate_staging(owned_staging, fingerprint, status="smoke-test")
        with owned_root.child("_smoke", create=True) as smoke_root:
            with smoke_root.child(case_id, create=True) as case_directory:
                if case_directory.exists(fingerprint):
                    raise FileExistsError(
                        "smoke destination already exists or is unsafe: "
                        f"{_actual_path(case_directory) / fingerprint}"
                    )
                if os.fstat(owned_staging.fd).st_dev != os.fstat(
                    case_directory.fd
                ).st_dev:
                    raise PublicationError(
                        "staging and publication root are on different filesystems"
                    )
                owned_staging.rename_to(case_directory, fingerprint)
                return _actual_path(case_directory) / fingerprint


def publish_directory_no_replace(
    staging: Path | OwnedDirectory,
    root: Path | OwnedDirectory,
    destination_name: str,
    *,
    label: str,
) -> Path:
    """Promote an owned auxiliary directory through rename-no-replace."""
    destination_name = _safe_component(destination_name, "destination_name")
    with ExitStack() as stack:
        owned_staging = _open_for_operation(
            staging, label=f"{label} staging", stack=stack
        )
        owned_root = _open_for_operation(root, label=f"{label} root", stack=stack)
        if not stat.S_ISDIR(os.fstat(owned_staging.fd).st_mode):
            raise PublicationError(f"{label} staging is not a directory")
        if owned_root.exists(destination_name):
            raise FileExistsError(
                f"{label} destination already exists: "
                f"{_actual_path(owned_root) / destination_name}"
            )
        if os.fstat(owned_staging.fd).st_dev != os.fstat(owned_root.fd).st_dev:
            raise PublicationError(
                f"{label} staging and publication root are on different filesystems"
            )
        owned_staging.rename_to(owned_root, destination_name)
        return _actual_path(owned_root) / destination_name


def find_cached_result(
    root: Path | OwnedDirectory, case_id: str, fingerprint: str
) -> Path | None:
    """Return a cache hit only when status, inventory, and hashes all verify."""
    try:
        case_id = _safe_component(case_id, "case_id")
        fingerprint = _safe_component(fingerprint, "fingerprint")
        with ExitStack() as stack:
            owned_root = _open_for_operation(
                root, label="accepted cache root", stack=stack
            )
            case_directory = stack.enter_context(owned_root.child(case_id))
            destination = stack.enter_context(case_directory.child(fingerprint))
            actual = _validated_cache_path(
                destination, fingerprint, status="accepted"
            )
            retained = _require_retained_directory_binding(destination)
            _require_path_matches_retained_directory(actual, retained)
    except (OSError, ValueError, PublicationError):
        return None
    return actual


def find_cached_smoke(
    root: Path | OwnedDirectory, case_id: str, fingerprint: str
) -> Path | None:
    """Return an immutable smoke cache hit only after full hash verification."""
    try:
        case_id = _safe_component(case_id, "case_id")
        fingerprint = _safe_component(fingerprint, "fingerprint")
        with ExitStack() as stack:
            owned_root = _open_for_operation(
                root, label="smoke cache root", stack=stack
            )
            smoke_root = stack.enter_context(owned_root.child("_smoke"))
            case_directory = stack.enter_context(smoke_root.child(case_id))
            destination = stack.enter_context(case_directory.child(fingerprint))
            actual = _validated_cache_path(
                destination, fingerprint, status="smoke-test"
            )
            retained = _require_retained_directory_binding(destination)
            _require_path_matches_retained_directory(actual, retained)
    except (OSError, ValueError, PublicationError):
        return None
    return actual
