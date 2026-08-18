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


class _OwnedChildExists(FileExistsError):
    """Internal signal that an exclusive child name was already occupied."""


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
    before = _directory_snapshot(os.fstat(descriptor))
    names = tuple(sorted(os.listdir(descriptor)))
    observations: list[tuple[str, os.stat_result]] = []
    # Opposite scan orders ensure a one-shot change to a later lexical entry
    # cannot occur before that entry's identity is observed in both passes.
    for name in reversed(names):
        observed = _named_entry(descriptor, name)
        if observed is None:
            raise RuntimeError(
                "entry changed during recursive cleanup; directory inventory "
                f"has no stable snapshot: {name}"
            )
        observations.append((name, observed))
    observations.sort(key=lambda item: item[0])
    verified_names = tuple(sorted(os.listdir(descriptor)))
    verified_observations: list[tuple[str, os.stat_result]] = []
    for name in verified_names:
        observed = _named_entry(descriptor, name)
        if observed is None:
            raise RuntimeError(
                "entry changed during recursive cleanup; directory inventory "
                f"has no stable snapshot: {name}"
            )
        verified_observations.append((name, observed))
    after = _directory_snapshot(os.fstat(descriptor))
    identities_match = len(observations) == len(verified_observations) and all(
        first_name == second_name and _same_immutable_entry(first, second)
        for (first_name, first), (second_name, second) in zip(
            observations, verified_observations, strict=True
        )
    )
    if names != verified_names or not identities_match or before != after:
        raise RuntimeError(
            "entry changed during recursive cleanup; directory inventory did "
            "not retain a stable snapshot"
        )
    for name, observed in observations:
        if not _remove_observed_named_entry(
            descriptor,
            name,
            observed,
            quarantine_prefix=".cleanup-child-",
        ):
            raise RuntimeError(
                f"entry changed during recursive cleanup: {name}"
            )


def _directory_snapshot(metadata: os.stat_result) -> tuple[int, ...]:
    return _immutable_stat_snapshot(metadata)


def _immutable_stat_snapshot(metadata: os.stat_result) -> tuple[int, ...]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_mode,
        metadata.st_nlink,
        metadata.st_uid,
        metadata.st_gid,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _same_entry(first: os.stat_result, second: os.stat_result) -> bool:
    return _same_inode(first, second) and stat.S_IFMT(first.st_mode) == stat.S_IFMT(
        second.st_mode
    )


def _same_immutable_entry(
    first: os.stat_result, second: os.stat_result
) -> bool:
    return _immutable_stat_snapshot(first) == _immutable_stat_snapshot(second)


def _same_entry_across_quarantine_rename(
    first: os.stat_result, second: os.stat_result
) -> bool:
    """Compare every stable field while allowing rename's required ctime update."""
    first_snapshot = _immutable_stat_snapshot(first)
    second_snapshot = _immutable_stat_snapshot(second)
    return first_snapshot[:-1] == second_snapshot[:-1]


def _same_entry_after_owned_link_removal(
    first: os.stat_result, second: os.stat_result
) -> bool:
    """Accept only the link-count/ctime transition caused by our prior unlink."""
    first_snapshot = _immutable_stat_snapshot(first)
    second_snapshot = _immutable_stat_snapshot(second)
    return (
        first_snapshot[:3] == second_snapshot[:3]
        and first_snapshot[4:8] == second_snapshot[4:8]
        and second.st_nlink == first.st_nlink - 1
    )


def _named_entry(parent_fd: int, name: str) -> os.stat_result | None:
    try:
        return os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _restore_quarantined_entry(
    parent_fd: int,
    quarantine: str,
    original_name: str,
    expected: os.stat_result | None,
) -> bool:
    """Restore without replacement when the quarantined entry is still known."""
    try:
        _rename_noreplace(parent_fd, quarantine, parent_fd, original_name)
    except (FileExistsError, FileNotFoundError):
        return False
    restored = _named_entry(parent_fd, original_name)
    if restored is None:
        return False
    return expected is None or _same_entry(expected, restored)


def _restore_after_failure(
    error: BaseException,
    parent_fd: int,
    quarantine: str,
    original_name: str,
    expected: os.stat_result | None,
) -> None:
    try:
        restored = _restore_quarantined_entry(
            parent_fd,
            quarantine,
            original_name,
            expected,
        )
    except BaseException as restore_error:
        error.add_note(f"quarantine restoration failed: {restore_error}")
    else:
        if not restored:
            error.add_note("quarantined entry could not be safely restored")


def _read_quarantined_identity(
    parent_fd: int,
    quarantine: str,
    original_name: str,
    expected: os.stat_result,
    *,
    stage: str,
) -> os.stat_result:
    """Read quarantined metadata or atomically restore visibility before failing."""
    try:
        metadata = _named_entry(parent_fd, quarantine)
    except BaseException as error:
        _restore_after_failure(
            error,
            parent_fd,
            quarantine,
            original_name,
            expected,
        )
        raise
    if metadata is None:
        error = RuntimeError(
            f"quarantined entry identity inspection failed during {stage}"
        )
        _restore_after_failure(
            error,
            parent_fd,
            quarantine,
            original_name,
            expected,
        )
        raise error
    return metadata


def _remove_owned_named_entry(
    parent_fd: int,
    name: str,
    retained: os.stat_result,
    *,
    directory: bool,
) -> bool:
    """Remove only an entry still bound to the retained inode."""
    entry = _named_entry(parent_fd, name)
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        entry is None
        or not expected_type(entry.st_mode)
        or not _same_inode(retained, entry)
    ):
        return False
    return _remove_observed_named_entry(
        parent_fd,
        name,
        retained,
        quarantine_prefix=".cleanup-owned-",
    )


def _remove_observed_named_entry(
    parent_fd: int,
    name: str,
    observed: os.stat_result,
    *,
    quarantine_prefix: str = ".rejected-",
) -> bool:
    """Remove the exact observed entry after isolating it under a random name."""
    quarantine = f"{quarantine_prefix}{secrets.token_hex(12)}"
    try:
        _rename_noreplace(parent_fd, name, parent_fd, quarantine)
    except FileNotFoundError:
        return False
    isolated = _read_quarantined_identity(
        parent_fd,
        quarantine,
        name,
        observed,
        stage="initial inspection",
    )
    if not _same_entry_across_quarantine_rename(observed, isolated):
        _restore_quarantined_entry(
            parent_fd,
            quarantine,
            name,
            isolated,
        )
        return False
    if stat.S_ISDIR(isolated.st_mode):
        descriptor: int | None = None
        inspection_failure: BaseException | None = None
        descriptor_matches = False
        try:
            descriptor = os.open(quarantine, _DIRECTORY_FLAGS, dir_fd=parent_fd)
            descriptor_matches = _same_immutable_entry(
                isolated, os.fstat(descriptor)
            )
            if descriptor_matches:
                _remove_contents(descriptor)
        except BaseException as error:
            inspection_failure = error
        if descriptor is not None:
            try:
                os.close(descriptor)
            except BaseException as close_error:
                if inspection_failure is None:
                    inspection_failure = close_error
                else:
                    inspection_failure.add_note(
                        f"quarantine descriptor close failed: {close_error}"
                    )
        if inspection_failure is not None:
            _restore_after_failure(
                inspection_failure,
                parent_fd,
                quarantine,
                name,
                isolated,
            )
            raise inspection_failure
        if not descriptor_matches:
            _restore_quarantined_entry(
                parent_fd,
                quarantine,
                name,
                isolated,
            )
            return False
        final = _read_quarantined_identity(
            parent_fd,
            quarantine,
            name,
            observed,
            stage="final inspection",
        )
        if not _same_entry(observed, final):
            _restore_quarantined_entry(
                parent_fd,
                quarantine,
                name,
                final,
            )
            return False
        try:
            os.rmdir(quarantine, dir_fd=parent_fd)
        except BaseException as error:
            _restore_after_failure(
                error,
                parent_fd,
                quarantine,
                name,
                final,
            )
            raise
    else:
        final = _read_quarantined_identity(
            parent_fd,
            quarantine,
            name,
            observed,
            stage="final inspection",
        )
        if not _same_immutable_entry(isolated, final):
            _restore_quarantined_entry(
                parent_fd,
                quarantine,
                name,
                final,
            )
            return False
        try:
            os.unlink(quarantine, dir_fd=parent_fd)
        except BaseException as error:
            _restore_after_failure(
                error,
                parent_fd,
                quarantine,
                name,
                final,
            )
            raise
    return True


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
        return self._acquire_child(
            component,
            create=create,
            exclusive_create=False,
            mode=mode,
            cleanup_on_close=cleanup_on_close,
        )

    def _acquire_child(
        self,
        component: str,
        *,
        create: bool,
        exclusive_create: bool,
        mode: int,
        cleanup_on_close: bool,
    ) -> OwnedDirectory:
        parent_fd: int | None = None
        child_fd: int | None = None
        created: os.stat_result | None = None
        failure: BaseException | None = None
        try:
            parent_fd = os.dup(self.fd)
            if create:
                try:
                    os.mkdir(component, mode=mode, dir_fd=self.fd)
                except FileExistsError:
                    if exclusive_create:
                        raise _OwnedChildExists(component)
                else:
                    try:
                        parent_after_mkdir = _directory_snapshot(
                            os.fstat(self.fd)
                        )
                    except BaseException as parent_snapshot_error:
                        try:
                            immediate = _named_entry(self.fd, component)
                        except BaseException as identity_error:
                            parent_snapshot_error.add_note(
                                "created directory identity read also failed: "
                                f"{identity_error}"
                            )
                        else:
                            if immediate is not None and stat.S_ISDIR(
                                immediate.st_mode
                            ):
                                created = immediate
                            else:
                                parent_snapshot_error.add_note(
                                    "created directory identity is unavailable"
                                )
                        raise parent_snapshot_error
                    identity_failure: BaseException | None = None
                    try:
                        created = _named_entry(self.fd, component)
                    except BaseException as error:
                        identity_failure = error
                    else:
                        if created is None or not stat.S_ISDIR(created.st_mode):
                            identity_failure = RuntimeError(
                                "created directory identity is unavailable: "
                                f"{component}"
                            )
                    if identity_failure is not None:
                        recovery_fd: int | None = None
                        try:
                            recovery_fd = os.open(
                                component,
                                _DIRECTORY_FLAGS,
                                dir_fd=self.fd,
                            )
                            recovered = os.fstat(recovery_fd)
                            rebound = _named_entry(self.fd, component)
                            parent_after_recovery = _directory_snapshot(
                                os.fstat(self.fd)
                            )
                            if (
                                stat.S_ISDIR(recovered.st_mode)
                                and rebound is not None
                                and _same_entry(recovered, rebound)
                                and parent_after_mkdir == parent_after_recovery
                            ):
                                created = recovered
                            else:
                                identity_failure.add_note(
                                    "created directory changed during identity recovery"
                                )
                        except BaseException as recovery_error:
                            identity_failure.add_note(
                                "created directory identity recovery failed: "
                                f"{recovery_error}"
                            )
                        finally:
                            if recovery_fd is not None:
                                try:
                                    os.close(recovery_fd)
                                except BaseException as close_error:
                                    identity_failure.add_note(
                                        "identity recovery descriptor close failed: "
                                        f"{close_error}"
                                    )
                        raise identity_failure
            try:
                child_fd = os.open(component, _DIRECTORY_FLAGS, dir_fd=self.fd)
            except OSError as error:
                if error.errno in {errno.ELOOP, errno.ENOTDIR}:
                    raise ValueError(
                        f"directory child contains a link: {component}"
                    ) from error
                raise
            opened = os.fstat(child_fd)
            named = _named_entry(self.fd, component)
            if (
                named is None
                or not stat.S_ISDIR(named.st_mode)
                or not _same_entry(opened, named)
                or (created is not None and not _same_entry(created, opened))
            ):
                raise ValueError(
                    f"directory child changed during acquisition: {component}"
                )
            owned = OwnedDirectory(
                path=self.path / component,
                fd=child_fd,
                parent_fd=parent_fd,
                name=component,
                cleanup_on_close=cleanup_on_close,
            )
            child_fd = None
            parent_fd = None
            return owned
        except BaseException as error:
            failure = error
            raise
        finally:
            for descriptor, label in (
                (child_fd, "child"),
                (parent_fd, "parent"),
            ):
                if descriptor is not None:
                    try:
                        os.close(descriptor)
                    except OSError as cleanup_error:
                        if failure is not None:
                            failure.add_note(
                                f"{label} descriptor close failed: {cleanup_error}"
                            )
                        else:
                            raise
            if failure is not None and created is not None:
                try:
                    removed = _remove_owned_named_entry(
                        self.fd,
                        component,
                        created,
                        directory=True,
                    )
                except BaseException as cleanup_error:
                    failure.add_note(
                        f"created child cleanup failed: {cleanup_error}"
                    )
                else:
                    if not removed:
                        failure.add_note(
                            "created child changed before failure cleanup"
                        )

    def temporary(self, *, prefix: str) -> OwnedDirectory:
        _safe_name(prefix, label="temporary prefix")
        for _ in range(128):
            name = f".{prefix}{secrets.token_hex(8)}"
            try:
                return self._acquire_child(
                    name,
                    create=True,
                    exclusive_create=True,
                    mode=0o700,
                    cleanup_on_close=True,
                )
            except _OwnedChildExists:
                continue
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
        descriptor: int | None = os.open(
            temporary, flags, 0o600, dir_fd=self.fd
        )
        retained: os.stat_result | None = None
        destination_linked = False
        try:
            retained = os.fstat(descriptor)
            view = memoryview(data)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise OSError("atomic file write made no progress")
                view = view[written:]
            os.fsync(descriptor)
            retained = os.fstat(descriptor)
            os.link(
                temporary,
                destination,
                src_dir_fd=self.fd,
                dst_dir_fd=self.fd,
                follow_symlinks=False,
            )
            destination_linked = True
            os.fsync(self.fd)
            retained = os.fstat(descriptor)
            os.close(descriptor)
            descriptor = None
            if not _remove_owned_named_entry(
                self.fd, temporary, retained, directory=False
            ):
                raise RuntimeError("atomic temporary entry changed during commit")
        except BaseException as error:
            if descriptor is not None:
                try:
                    current = os.fstat(descriptor)
                except OSError as cleanup_error:
                    if retained is None:
                        try:
                            retained = os.stat(f"/proc/self/fd/{descriptor}")
                        except OSError as identity_error:
                            error.add_note(
                                "could not identify temporary inode for safe "
                                f"cleanup: {identity_error}"
                            )
                    else:
                        error.add_note(
                            "could not refresh temporary inode for safe cleanup: "
                            f"{cleanup_error}"
                        )
                else:
                    if retained is None or _same_inode(retained, current):
                        retained = current
                    else:
                        error.add_note(
                            "temporary descriptor identity changed before cleanup"
                        )
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as cleanup_error:
                    error.add_note(f"temporary descriptor close failed: {cleanup_error}")
            if retained is not None:
                cleanup_names = (
                    (destination,) if destination_linked else ()
                ) + (temporary,)
                for index, cleanup_name in enumerate(cleanup_names):
                    try:
                        removed = _remove_owned_named_entry(
                            self.fd,
                            cleanup_name,
                            retained,
                            directory=False,
                        )
                    except OSError as cleanup_error:
                        error.add_note(
                            "atomic cleanup failed for "
                            f"{cleanup_name}: {cleanup_error}"
                        )
                    else:
                        if removed and index + 1 < len(cleanup_names):
                            try:
                                remaining = _named_entry(
                                    self.fd, cleanup_names[index + 1]
                                )
                            except BaseException as cleanup_error:
                                error.add_note(
                                    "remaining atomic link identity refresh "
                                    f"failed: {cleanup_error}"
                                )
                            else:
                                if remaining is not None and (
                                    _same_entry_after_owned_link_removal(
                                        retained, remaining
                                    )
                                ):
                                    retained = remaining
            raise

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
        retained = os.fstat(self.fd)
        source_entry = _named_entry(self.parent_fd, self.name)
        if (
            source_entry is None
            or not stat.S_ISDIR(source_entry.st_mode)
            or not _same_inode(retained, source_entry)
        ):
            raise ValueError(
                f"owned directory entry changed before rename: {self.path}"
            )
        _rename_noreplace(
            self.parent_fd,
            self.name,
            destination.fd,
            destination_name,
        )
        promoted = _named_entry(destination.fd, destination_name)
        if (
            promoted is None
            or not stat.S_ISDIR(promoted.st_mode)
            or not _same_inode(retained, promoted)
        ):
            mismatch = RuntimeError(
                "promoted directory entry does not match retained source inode"
            )
            if promoted is not None:
                try:
                    _remove_observed_named_entry(
                        destination.fd, destination_name, promoted
                    )
                except OSError as cleanup_error:
                    mismatch.add_note(
                        f"rejected destination cleanup failed: {cleanup_error}"
                    )
            raise mismatch
        self._moved = True
        self.cleanup_on_close = False
        return destination.path / destination_name

    def _remove_owned_entry(self) -> None:
        if self.parent_fd is None or self.name is None:
            return
        retained = os.fstat(self.fd)
        _remove_owned_named_entry(
            self.parent_fd,
            self.name,
            retained,
            directory=True,
        )

    def close(self) -> None:
        if self._closed:
            return
        failure: BaseException | None = None
        try:
            if self.cleanup_on_close and not self._moved:
                _remove_contents(self.fd)
                self._remove_owned_entry()
        except BaseException as error:
            failure = error
        for descriptor, label in (
            (self.fd, "owned directory"),
            (self.parent_fd, "owned parent"),
        ):
            if descriptor is None:
                continue
            try:
                os.close(descriptor)
            except BaseException as close_error:
                if failure is None:
                    failure = close_error
                else:
                    failure.add_note(f"{label} close failed: {close_error}")
        self._closed = True
        if failure is not None:
            raise failure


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
                try:
                    _validate_native_mount(child_fd, target, label=label)
                except BaseException:
                    os.close(child_fd)
                    raise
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
