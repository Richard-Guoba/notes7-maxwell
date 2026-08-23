"""Canonical S1 evidence encodings and authenticated reference primitives.

This module deliberately contains no campaign orchestration.  It is part of the
three-file runtime identity shared by campaign, analysis, and reporting stages.
"""

from __future__ import annotations

from io import BytesIO
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
from typing import Mapping

import numpy as np


FILE_REF_KEYS = frozenset({"relative_path", "bytes", "sha256"})
SOURCE_REF_KEYS = frozenset({"base_role", "path", "bytes", "sha256", "source_commit"})
ARRAY_REF_KEYS = frozenset({"file", "dtype", "shape"})
SOURCE_ROLES = frozenset({"implementation-worktree", "project-root", "results-root"})
FIXED_RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")


def canonical_json_bytes(value: object) -> bytes:
    """Return the sole JSON encoding used for S1 identities."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite JSON number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def encode_complex(value: complex) -> dict[str, float]:
    """Encode one finite complex scalar using the exact canonical key set."""
    number = complex(value)
    real = _finite_number(number.real, "complex.real")
    imag = _finite_number(number.imag, "complex.imag")
    return {"real": real, "imag": imag}


def decode_complex(record: object) -> complex:
    """Validate and decode a canonical complex scalar."""
    if not isinstance(record, Mapping) or set(record) != {"real", "imag"}:
        raise ValueError("complex scalar must have exact keys real,imag")
    return complex(
        _finite_number(record["real"], "complex.real"),
        _finite_number(record["imag"], "complex.imag"),
    )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked_relative_path(value: object) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("relative_path must be a non-empty POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("relative_path must not be absolute or contain dot components")
    if path.as_posix() != value:
        raise ValueError("relative_path is not canonical POSIX form")
    return path


def _reject_symlink_components(base: Path, relative: PurePosixPath) -> Path:
    current = base
    for component in relative.parts:
        current = current / component
        if current.is_symlink():
            raise ValueError(f"reference contains symlink component: {current}")
    return current


def _checked_base(base: Path) -> Path:
    base_path = Path(base)
    if base_path.is_symlink():
        raise ValueError(f"reference base is a symlink: {base_path}")
    return base_path.resolve(strict=True)


def _validate_size_hash(record: Mapping[str, object], data: bytes) -> None:
    size = record["bytes"]
    digest = record["sha256"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("reference bytes must be a non-negative integer")
    if not isinstance(digest, str) or _SHA256_RE.fullmatch(digest) is None:
        raise ValueError("reference sha256 must be 64 lowercase hexadecimal characters")
    if len(data) != size:
        raise ValueError(f"reference bytes mismatch: expected {size}, observed {len(data)}")
    observed = _sha256(data)
    if observed != digest:
        raise ValueError(f"reference sha256 mismatch: expected {digest}, observed {observed}")


def file_ref(campaign_root: Path, path: Path) -> dict[str, object]:
    """Create a FileRef for a regular, non-symlink file inside campaign_root."""
    root = _checked_base(Path(campaign_root))
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        lexical_relative = candidate.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef target is outside campaign root") from error
    relative = _checked_relative_path(lexical_relative.as_posix())
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef target resolves outside campaign root") from error
    if not resolved.is_file():
        raise ValueError("FileRef target must be a regular file")
    data = resolved.read_bytes()
    return {"relative_path": relative.as_posix(), "bytes": len(data), "sha256": _sha256(data)}


def validate_file_ref(campaign_root: Path, record: object) -> Path:
    """Authenticate an exact FileRef and return its checked path."""
    if not isinstance(record, Mapping) or set(record) != FILE_REF_KEYS:
        raise ValueError("FileRef has an unknown or missing key")
    root = _checked_base(Path(campaign_root))
    relative = _checked_relative_path(record["relative_path"])
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef resolves outside campaign root") from error
    if not resolved.is_file():
        raise ValueError("FileRef target must be a regular file")
    _validate_size_hash(record, resolved.read_bytes())
    return resolved


def source_ref(
    base_role: str,
    base: Path,
    path: Path,
    source_commit: str | None,
) -> dict[str, object]:
    """Create a role-separated SourceRef for an external immutable source."""
    if base_role not in SOURCE_ROLES:
        raise ValueError(f"unknown SourceRef base_role: {base_role!r}")
    root = _checked_base(Path(base))
    if base_role == "results-root" and root != _checked_base(FIXED_RESULTS_ROOT):
        raise ValueError("results-root base does not match the fixed results root")
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        lexical_relative = candidate.relative_to(root)
    except ValueError as error:
        raise ValueError("SourceRef target is outside its recorded base") from error
    relative = _checked_relative_path(lexical_relative.as_posix())
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("SourceRef target resolves outside its recorded base") from error
    if not resolved.is_file():
        raise ValueError("SourceRef target must be a regular file")
    if base_role == "results-root":
        if source_commit is not None:
            raise ValueError("results-root SourceRef source_commit must be null")
        stored_path = str(resolved)
    else:
        if not isinstance(source_commit, str) or _COMMIT_RE.fullmatch(source_commit) is None:
            raise ValueError("repository SourceRef source_commit must be 40 lowercase hex")
        stored_path = relative.as_posix()
    data = resolved.read_bytes()
    return {
        "base_role": base_role,
        "path": stored_path,
        "bytes": len(data),
        "sha256": _sha256(data),
        "source_commit": source_commit,
    }


def validate_source_ref(record: object, bases: Mapping[str, Path]) -> Path:
    """Authenticate a SourceRef against the three explicitly recorded bases."""
    if not isinstance(record, Mapping) or set(record) != SOURCE_REF_KEYS:
        raise ValueError("SourceRef has an unknown or missing key")
    role = record["base_role"]
    if not isinstance(role, str) or role not in SOURCE_ROLES or set(bases) != SOURCE_ROLES:
        raise ValueError("SourceRef base roles do not match the closed vocabulary")
    root = _checked_base(Path(bases[role]))
    stored = record["path"]
    commit = record["source_commit"]
    if role == "results-root":
        fixed_results_root = _checked_base(FIXED_RESULTS_ROOT)
        if root != fixed_results_root:
            raise ValueError("results-root base does not match the fixed results root")
        if not isinstance(stored, str) or not Path(stored).is_absolute() or commit is not None:
            raise ValueError("results-root SourceRef requires an absolute path and null commit")
        candidate = Path(stored)
        try:
            lexical = candidate.relative_to(root)
        except ValueError as error:
            raise ValueError("results-root SourceRef is outside the fixed results root") from error
        relative = _checked_relative_path(lexical.as_posix())
    else:
        relative = _checked_relative_path(stored)
        if not isinstance(commit, str) or _COMMIT_RE.fullmatch(commit) is None:
            raise ValueError("repository SourceRef requires a 40-hex commit")
        candidate = root.joinpath(*relative.parts)
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("SourceRef resolves outside its recorded base") from error
    if resolved != candidate.resolve(strict=True) or not resolved.is_file():
        raise ValueError("SourceRef target must be one regular file")
    _validate_size_hash(record, resolved.read_bytes())
    return resolved


def file_ref_from_bytes(relative_path: str, data: bytes) -> dict[str, object]:
    """Build a FileRef for bytes staged at a known final campaign-relative path."""
    relative = _checked_relative_path(relative_path)
    return {"relative_path": relative.as_posix(), "bytes": len(data), "sha256": _sha256(data)}


def encode_array_ref(root: Path, value: object) -> dict[str, object]:
    """Publish a finite numeric array as content-addressed canonical NPY bytes."""
    array = np.asarray(value)
    dtype = "<c16" if np.iscomplexobj(array) else "<f8"
    canonical = np.ascontiguousarray(array, dtype=np.dtype(dtype))
    if not np.all(np.isfinite(canonical)):
        raise ValueError("canonical array must contain only finite values")
    stream = BytesIO()
    np.save(stream, canonical, allow_pickle=False)
    data = stream.getvalue()
    digest = _sha256(data)
    evidence_root = Path(root)
    evidence_root.mkdir(parents=True, exist_ok=True)
    arrays = evidence_root / "arrays"
    arrays.mkdir(exist_ok=True)
    target = arrays / f"{digest}.npy"
    if target.exists():
        if target.is_symlink() or target.read_bytes() != data:
            raise ValueError("content-addressed array target already exists with different bytes")
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(target, flags, 0o644)
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            os.close(descriptor)
    return {"file": file_ref(evidence_root, target), "dtype": dtype, "shape": list(canonical.shape)}


def decode_array_ref(root: Path, record: object) -> np.ndarray:
    """Authenticate and decode an ArrayRef without pickle or implicit casting."""
    if not isinstance(record, Mapping) or set(record) != ARRAY_REF_KEYS:
        raise ValueError("ArrayRef has an unknown or missing key")
    dtype = record["dtype"]
    shape = record["shape"]
    if dtype not in {"<c16", "<f8"}:
        raise ValueError("ArrayRef dtype must be <c16 or <f8")
    if not isinstance(shape, list) or any(
        isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in shape
    ):
        raise ValueError("ArrayRef shape must be a list of non-negative integers")
    path = validate_file_ref(Path(root), record["file"])
    try:
        array = np.load(path, allow_pickle=False)
    except Exception as error:
        raise ValueError("ArrayRef file is not a valid non-pickle NPY array") from error
    if array.dtype.str != dtype or list(array.shape) != shape or not array.flags.c_contiguous:
        raise ValueError("ArrayRef dtype, shape, or contiguity does not match its payload")
    if not np.all(np.isfinite(array)):
        raise ValueError("ArrayRef payload contains a non-finite value")
    return array


# Explicit aliases make the encoding vocabulary discoverable to later stages.
encode_complex_scalar = encode_complex
decode_complex_scalar = decode_complex
write_array_ref = encode_array_ref
read_array_ref = decode_array_ref
