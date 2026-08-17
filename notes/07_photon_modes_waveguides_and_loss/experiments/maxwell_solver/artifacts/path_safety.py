"""Native-Linux, link-free path validation for solver evidence writes."""

from __future__ import annotations

import os
from pathlib import Path
import stat


def _lexical_absolute(path: Path) -> Path:
    raw = Path(path)
    if ".." in raw.parts:
        raise ValueError(f"path must not contain '..': {raw}")
    return raw if raw.is_absolute() else Path.cwd() / raw


def _reject_mnt(path: Path) -> None:
    if path == Path("/mnt") or Path("/mnt") in path.parents:
        raise ValueError(f"native Linux evidence path must not be under /mnt: {path}")


def validate_native_directory(path: Path, *, label: str) -> Path:
    """Resolve an existing directory only after checking every lexical ancestor."""
    absolute = _lexical_absolute(path)
    _reject_mnt(absolute)
    chain = tuple(reversed(absolute.parents)) + (absolute,)
    for ancestor in chain:
        try:
            metadata = os.lstat(ancestor)
        except OSError as error:
            raise ValueError(f"{label} ancestor does not exist: {ancestor}") from error
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError(f"{label} contains a link: {ancestor}")
        if not stat.S_ISDIR(metadata.st_mode):
            raise ValueError(f"{label} ancestor is not a directory: {ancestor}")

    resolved = absolute.resolve(strict=True)
    _reject_mnt(resolved)
    if resolved != absolute:
        raise ValueError(f"{label} changed during strict resolution: {absolute}")

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(absolute, flags)
    try:
        opened = os.fstat(descriptor)
        current = os.lstat(absolute)
        if (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
            raise ValueError(f"{label} changed during validation: {absolute}")
    finally:
        os.close(descriptor)
    return absolute


def validate_new_native_file(path: Path, *, label: str) -> tuple[Path, Path]:
    """Validate a nonexistent leaf and its existing link-free native parent."""
    destination = _lexical_absolute(path)
    _reject_mnt(destination)
    parent = validate_native_directory(destination.parent, label=f"{label} parent")
    try:
        os.lstat(destination)
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError(f"refusing to overwrite {label}: {destination}")
    return destination, parent
