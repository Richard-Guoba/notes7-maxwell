"""Retained-dirfd path safety for native-Linux solver evidence writes."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import errno
import os
from pathlib import Path
import secrets
import stat


_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
if hasattr(os, "O_NOFOLLOW"):
    _DIRECTORY_FLAGS |= os.O_NOFOLLOW
_NON_NATIVE_FILESYSTEMS = frozenset(
    {"9p", "cifs", "drvfs", "fuseblk", "ntfs", "ntfs3", "smb3"}
)
_RENAME_NOREPLACE = 1
_LIBC = ctypes.CDLL(None, use_errno=True)
_RENAMEAT2 = getattr(_LIBC, "renameat2", None)
if _RENAMEAT2 is not None:
    _RENAMEAT2.argtypes = (
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    )
    _RENAMEAT2.restype = ctypes.c_int


def _lexical_absolute(path: Path) -> Path:
    raw = Path(path)
    if ".." in raw.parts:
        raise ValueError(f"path must not contain '..': {raw}")
    return raw if raw.is_absolute() else Path.cwd() / raw


def _decode_mount_path(value: str) -> str:
    return (
        value.replace("\\040", " ")
        .replace("\\011", "\t")
        .replace("\\012", "\n")
        .replace("\\134", "\\")
    )


def _filesystem_type(descriptor: int, path: Path) -> str:
    device = os.fstat(descriptor).st_dev
    candidates: list[tuple[int, str]] = []
    try:
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ValueError("cannot verify native Linux mount policy") from error
    for line in lines:
        fields = line.split()
        try:
            separator = fields.index("-")
            major, minor = (int(part) for part in fields[2].split(":"))
            mountpoint = Path(_decode_mount_path(fields[4]))
            filesystem = fields[separator + 1]
        except (IndexError, ValueError):
            continue
        if os.makedev(major, minor) != device:
            continue
        if path == mountpoint or path.is_relative_to(mountpoint):
            candidates.append((len(mountpoint.parts), filesystem))
    if not candidates:
        raise ValueError(f"cannot identify filesystem for native path: {path}")
    return max(candidates)[1]


def _validate_native_mount(descriptor: int, path: Path, *, label: str) -> None:
    filesystem = _filesystem_type(descriptor, path)
    if path == Path("/mnt") or Path("/mnt") in path.parents:
        raise ValueError(f"{label} must not be under /mnt: {path}")
    if filesystem.lower() in _NON_NATIVE_FILESYSTEMS:
        raise ValueError(
            f"{label} is on non-native filesystem {filesystem}: {path}"
        )


def _open_absolute_directory(path: Path, *, label: str) -> int:
    descriptor = os.open(Path("/"), _DIRECTORY_FLAGS)
    try:
        for component in path.parts[1:]:
            try:
                child = os.open(component, _DIRECTORY_FLAGS, dir_fd=descriptor)
            except OSError as error:
                if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                    raise ValueError(
                        f"{label} contains a link or non-directory component: {path}"
                    ) from error
                if error.errno == errno.ENOENT:
                    raise ValueError(
                        f"{label} ancestor does not exist: {path}"
                    ) from error
                raise
            os.close(descriptor)
            descriptor = child
        _validate_native_mount(descriptor, path, label=label)
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _safe_name(name: str, *, label: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
    ):
        raise ValueError(f"{label} is not one safe path component: {name}")
    return name


def _rename_noreplace(
    source_fd: int,
    source_name: str,
    destination_fd: int,
    destination_name: str,
) -> None:
    """Atomically rename one Linux directory entry without replacement."""
    if _RENAMEAT2 is None:
        raise RuntimeError("native Linux renameat2 support is required")
    result = _RENAMEAT2(
        source_fd,
        os.fsencode(source_name),
        destination_fd,
        os.fsencode(destination_name),
        _RENAME_NOREPLACE,
    )
    if result != 0:
        error_number = ctypes.get_errno()
        if error_number == errno.EEXIST:
            raise FileExistsError(
                error_number,
                "publication destination already exists",
                destination_name,
            )
        raise OSError(error_number, os.strerror(error_number), destination_name)


def _remove_contents(descriptor: int) -> None:
    for name in os.listdir(descriptor):
        metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        if stat.S_ISDIR(metadata.st_mode):
            child = os.open(name, _DIRECTORY_FLAGS, dir_fd=descriptor)
            try:
                _remove_contents(child)
            finally:
                os.close(child)
            os.rmdir(name, dir_fd=descriptor)
        else:
            os.unlink(name, dir_fd=descriptor)


@dataclass
class OwnedDirectory:
    """An opened native directory anchored to its retained parent descriptor."""

    path: Path
    fd: int
    parent_fd: int | None
    name: str | None
    cleanup_on_close: bool = False
    _closed: bool = False
    _moved: bool = False

    def __enter__(self) -> OwnedDirectory:
        if self._closed:
            raise RuntimeError("owned directory is already closed")
        return self

    def __exit__(self, *unused: object) -> None:
        self.close()

    @property
    def kernel_path(self) -> Path:
        if self._closed:
            raise RuntimeError("owned directory is closed")
        return Path(f"/proc/self/fd/{self.fd}")

    def entry_path(self, name: str) -> Path:
        return self.kernel_path / _safe_name(name, label="directory entry")

    def child(
        self,
        name: str,
        *,
        create: bool = False,
        mode: int = 0o700,
        cleanup_on_close: bool = False,
    ) -> OwnedDirectory:
        component = _safe_name(name, label="directory name")
        if create:
            try:
                os.mkdir(component, mode=mode, dir_fd=self.fd)
            except FileExistsError:
                pass
        try:
            child_fd = os.open(component, _DIRECTORY_FLAGS, dir_fd=self.fd)
        except OSError as error:
            if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                raise ValueError(f"directory child contains a link: {component}") from error
            raise
        return OwnedDirectory(
            path=self.path / component,
            fd=child_fd,
            parent_fd=os.dup(self.fd),
            name=component,
            cleanup_on_close=cleanup_on_close,
        )

    def temporary(self, *, prefix: str) -> OwnedDirectory:
        _safe_name(prefix, label="temporary prefix")
        for _ in range(128):
            name = f".{prefix}{secrets.token_hex(8)}"
            try:
                os.mkdir(name, mode=0o700, dir_fd=self.fd)
            except FileExistsError:
                continue
            return self.child(name, cleanup_on_close=True)
        raise FileExistsError("could not allocate a unique staging directory")

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(os.listdir(self.fd)))

    def lstat(self, name: str) -> os.stat_result:
        return os.stat(
            _safe_name(name, label="directory entry"),
            dir_fd=self.fd,
            follow_symlinks=False,
        )

    def exists(self, name: str) -> bool:
        try:
            self.lstat(name)
        except FileNotFoundError:
            return False
        return True

    def write_new_atomic(self, name: str, data: bytes) -> None:
        destination = _safe_name(name, label="new file")
        temporary = f".tmp-{secrets.token_hex(12)}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(temporary, flags, 0o600, dir_fd=self.fd)
        try:
            view = memoryview(data)
            while view:
                written = os.write(descriptor, view)
                view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        try:
            os.link(
                temporary,
                destination,
                src_dir_fd=self.fd,
                dst_dir_fd=self.fd,
                follow_symlinks=False,
            )
            os.fsync(self.fd)
        finally:
            try:
                os.unlink(temporary, dir_fd=self.fd)
            except FileNotFoundError:
                pass

    def hardlink_from(self, source: OwnedDirectory, name: str) -> None:
        component = _safe_name(name, label="artifact name")
        os.link(
            component,
            component,
            src_dir_fd=source.fd,
            dst_dir_fd=self.fd,
            follow_symlinks=False,
        )

    def unlink(self, name: str) -> None:
        os.unlink(_safe_name(name, label="directory entry"), dir_fd=self.fd)

    def rename_to(self, destination: OwnedDirectory, name: str) -> Path:
        if self.parent_fd is None or self.name is None:
            raise ValueError("owned directory has no retained parent for rename")
        destination_name = _safe_name(name, label="destination directory")
        _rename_noreplace(
            self.parent_fd,
            self.name,
            destination.fd,
            destination_name,
        )
        self._moved = True
        self.cleanup_on_close = False
        return destination.path / destination_name

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.cleanup_on_close and not self._moved:
                _remove_contents(self.fd)
                if self.parent_fd is not None and self.name is not None:
                    os.rmdir(self.name, dir_fd=self.parent_fd)
        finally:
            os.close(self.fd)
            if self.parent_fd is not None:
                os.close(self.parent_fd)
            self._closed = True


def open_owned_directory(
    path: Path,
    *,
    trusted_root: Path,
    label: str,
    create: bool = False,
) -> OwnedDirectory:
    """Open a target below a trusted native root, retaining every final dirfd."""
    target = _lexical_absolute(path)
    root = _lexical_absolute(trusted_root)
    try:
        relative = target.relative_to(root)
    except ValueError as error:
        raise ValueError(
            f"{label} must remain under trusted native root {root}: {target}"
        ) from error
    root_fd = _open_absolute_directory(root, label="trusted native root")
    if not relative.parts:
        return OwnedDirectory(root, root_fd, None, None)
    current_fd = root_fd
    try:
        for index, component in enumerate(relative.parts):
            final = index == len(relative.parts) - 1
            if final and create:
                try:
                    os.mkdir(component, mode=0o700, dir_fd=current_fd)
                except FileExistsError:
                    pass
            try:
                child_fd = os.open(component, _DIRECTORY_FLAGS, dir_fd=current_fd)
            except OSError as error:
                if error.errno == errno.ENOENT:
                    raise ValueError(
                        f"{label} ancestor does not exist: {target}"
                    ) from error
                if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                    raise ValueError(f"{label} contains a link: {target}") from error
                raise
            if final:
                _validate_native_mount(child_fd, target, label=label)
                return OwnedDirectory(
                    target,
                    child_fd,
                    current_fd,
                    component,
                )
            os.close(current_fd)
            current_fd = child_fd
    except BaseException:
        os.close(current_fd)
        raise
    raise AssertionError("unreachable directory traversal")


def validate_native_directory(path: Path, *, label: str) -> Path:
    """Compatibility validator; writers must retain `open_owned_directory`."""
    absolute = _lexical_absolute(path)
    with open_owned_directory(
        absolute, trusted_root=Path("/"), label=label
    ):
        return absolute


def validate_new_native_file(path: Path, *, label: str) -> tuple[Path, Path]:
    """Compatibility validator for a nonexistent leaf under an existing parent."""
    destination = _lexical_absolute(path)
    with open_owned_directory(
        destination.parent,
        trusted_root=Path("/"),
        label=f"{label} parent",
    ) as parent:
        if parent.exists(destination.name):
            raise FileExistsError(f"refusing to overwrite {label}: {destination}")
    return destination, destination.parent
