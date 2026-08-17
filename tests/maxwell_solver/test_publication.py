from __future__ import annotations

import json
import os
from pathlib import Path
import stat

import pytest


def _artifacts():
    from experiments.maxwell_solver.artifacts import publication, records

    return publication, records


def create_staging(parent: Path, status: str = "accepted") -> Path:
    staging = parent / "staging"
    staging.mkdir()
    (staging / "result.json").write_text(
        json.dumps({"schema_version": 1, "status": status}) + "\n",
        encoding="utf-8",
    )
    _, records = _artifacts()
    manifest = records.build_manifest(
        staging,
        "fingerprint",
        descriptions={
            "result.json": {
                "physical_meaning": "validated result",
                "units": "mixed",
            }
        },
    )
    records.write_json_record(manifest, staging / "manifest.json")
    return staging


def test_publish_accepted_moves_complete_staging_atomically(tmp_path: Path) -> None:
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path)

    destination = publication.publish_accepted(
        staging, root, "case-1", "fingerprint"
    )

    assert destination == root / "case-1" / "fingerprint"
    assert not staging.exists()
    assert json.loads((destination / "result.json").read_text())["status"] == "accepted"
    assert (destination / "manifest.json").is_file()


def test_failed_validation_preserves_existing_acceptance(tmp_path: Path) -> None:
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    existing = root / "case-1" / "fingerprint"
    existing.mkdir(parents=True)
    (existing / "result.json").write_text(
        '{"schema_version":1,"status":"accepted"}\n', encoding="utf-8"
    )
    staging = create_staging(tmp_path, status="failed")

    with pytest.raises(publication.PublicationError, match="not publishable"):
        publication.publish_accepted(staging, root, "case-1", "fingerprint")

    assert json.loads((existing / "result.json").read_text())["status"] == "accepted"
    assert staging.exists()


def test_existing_destination_is_never_replaced(tmp_path: Path) -> None:
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    existing = root / "case-1" / "fingerprint"
    existing.mkdir(parents=True)
    sentinel = existing / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")
    staging = create_staging(tmp_path)

    with pytest.raises(FileExistsError, match="already exists"):
        publication.publish_accepted(staging, root, "case-1", "fingerprint")

    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert staging.exists()


def test_destination_created_during_commit_is_never_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publication, _ = _artifacts()
    from experiments.maxwell_solver.artifacts import path_safety

    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path)
    real_exists = path_safety.OwnedDirectory.exists
    injected_inode: int | None = None

    def create_destination_after_precheck(self, name: str) -> bool:
        nonlocal injected_inode
        exists = real_exists(self, name)
        if name == "fingerprint" and not exists and injected_inode is None:
            os.mkdir(name, dir_fd=self.fd)
            injected_inode = os.stat(name, dir_fd=self.fd).st_ino
        return exists

    monkeypatch.setattr(
        path_safety.OwnedDirectory, "exists", create_destination_after_precheck
    )

    with pytest.raises(FileExistsError):
        publication.publish_accepted(staging, root, "case-1", "fingerprint")

    destination = root / "case-1" / "fingerprint"
    assert destination.stat().st_ino == injected_inode
    assert staging.exists()


def test_publication_rejects_links(tmp_path: Path) -> None:
    publication, records = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path)
    external = tmp_path / "external.txt"
    external.write_text("outside", encoding="utf-8")
    (staging / "linked.txt").symlink_to(external)

    with pytest.raises(publication.PublicationError, match="link"):
        publication.publish_accepted(staging, root, "case-1", "fingerprint")


def test_publication_rejects_hard_linked_artifact(tmp_path: Path) -> None:
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path)
    external = tmp_path / "external.txt"
    external.write_text("outside", encoding="utf-8")
    (staging / "linked.txt").hardlink_to(external)

    with pytest.raises(publication.PublicationError, match="hard link"):
        publication.publish_accepted(staging, root, "case-1", "fingerprint")


def test_publication_rejects_case_path_escape(tmp_path: Path) -> None:
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path)

    with pytest.raises(ValueError, match="case_id"):
        publication.publish_accepted(staging, root, "../escape", "fingerprint")


def test_cache_returns_only_hash_verified_accepted_result(tmp_path: Path) -> None:
    publication, records = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    destination = publication.publish_accepted(
        create_staging(tmp_path), root, "case-1", "fingerprint"
    )

    assert (
        publication.find_cached_result(root, "case-1", "fingerprint")
        == destination
    )

    (destination / "result.json").write_text('{"status":"tampered"}\n', encoding="utf-8")
    assert publication.find_cached_result(root, "case-1", "fingerprint") is None


@pytest.mark.parametrize(
    ("status", "finder"),
    [
        ("accepted", "find_cached_result"),
        ("smoke-test", "find_cached_smoke"),
    ],
)
def test_cache_rejects_same_content_inode_replacement_during_handoff(
    tmp_path: Path, monkeypatch, status: str, finder: str
) -> None:
    """Catch a hash-valid file replacement between validation and cache return."""
    publication, _ = _artifacts()
    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path, status=status)
    if status == "accepted":
        destination = publication.publish_accepted(
            staging, root, "case-1", "fingerprint"
        )
    else:
        destination = publication.publish_smoke(
            staging, root, "case-1", "fingerprint"
        )
    result_path = destination / "result.json"
    original_inode = result_path.stat().st_ino
    real_validate = publication._validate_staging
    validations = 0

    def replace_after_first_validation(*args, **kwargs):
        nonlocal validations
        result = real_validate(*args, **kwargs)
        validations += 1
        if validations == 1:
            payload = result_path.read_bytes()
            replacement = destination / ".replacement-result"
            replacement.write_bytes(payload)
            os.replace(replacement, result_path)
            assert result_path.stat().st_ino != original_inode
        return result

    monkeypatch.setattr(publication, "_validate_staging", replace_after_first_validation)

    assert getattr(publication, finder)(root, "case-1", "fingerprint") is None


def test_smoke_publication_cannot_escape_after_root_ancestor_swap(
    tmp_path: Path, monkeypatch
) -> None:
    publication, _ = _artifacts()
    from experiments.maxwell_solver.artifacts import path_safety

    safe = tmp_path / "safe"
    root = safe / "wsl_validation"
    root.mkdir(parents=True)
    escape = tmp_path / "escape"
    (escape / "wsl_validation").mkdir(parents=True)
    displaced = tmp_path / "displaced"
    staging = create_staging(tmp_path, status="smoke-test")
    real_open = path_safety.open_owned_directory
    swapped = False

    def swap_after_open(path, *args, **kwargs):
        nonlocal swapped
        owned = real_open(path, *args, **kwargs)
        if Path(path) == root and not swapped:
            swapped = True
            safe.rename(displaced)
            safe.symlink_to(escape, target_is_directory=True)
        return owned

    monkeypatch.setattr(publication, "open_owned_directory", swap_after_open)

    publication.publish_smoke(staging, root, "case-1", "fingerprint")

    published = (
        displaced
        / "wsl_validation"
        / "_smoke"
        / "case-1"
        / "fingerprint"
    )
    assert json.loads((published / "result.json").read_text())["status"] == (
        "smoke-test"
    )
    assert not list((escape / "wsl_validation").iterdir())


def test_smoke_publication_rejects_replaced_staging_entry_after_validation(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch promotion by stale parent/name after validating a retained inode."""
    publication, _ = _artifacts()

    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path, status="smoke-test")
    displaced = tmp_path / "validated-staging"
    replacement_marker = "replacement-must-not-publish"
    real_validate = publication._validate_staging
    swapped = False

    def replace_after_validation(*args, **kwargs):
        nonlocal swapped
        result = real_validate(*args, **kwargs)
        if not swapped:
            swapped = True
            staging.rename(displaced)
            staging.mkdir()
            (staging / "marker.txt").write_text(
                replacement_marker, encoding="utf-8"
            )
        return result

    monkeypatch.setattr(publication, "_validate_staging", replace_after_validation)

    with pytest.raises(ValueError, match="entry changed"):
        publication.publish_smoke(staging, root, "case-1", "fingerprint")

    destination = root / "_smoke" / "case-1" / "fingerprint"
    assert not destination.exists()
    assert (staging / "marker.txt").read_text(encoding="utf-8") == replacement_marker
    assert (displaced / "result.json").is_file()


@pytest.mark.parametrize("replacement_type", ["directory", "file", "symlink"])
def test_post_rename_inode_mismatch_removes_only_promoted_replacement(
    tmp_path: Path, monkeypatch, replacement_type: str
) -> None:
    """Catch a replacement moved after the source precheck but before rename."""
    publication, _ = _artifacts()
    from experiments.maxwell_solver.artifacts import path_safety

    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = create_staging(tmp_path, status="smoke-test")
    displaced = tmp_path / "validated-staging"
    external = tmp_path / "external-target"
    external.write_text("preserve", encoding="utf-8")
    real_rename = path_safety._rename_noreplace
    injected = False

    def replace_during_rename(
        source_fd, source_name, destination_fd, destination_name
    ):
        nonlocal injected
        if destination_name == "fingerprint" and not injected:
            injected = True
            os.rename(
                source_name,
                displaced.name,
                src_dir_fd=source_fd,
                dst_dir_fd=source_fd,
            )
            if replacement_type == "directory":
                os.mkdir(source_name, dir_fd=source_fd)
                directory_fd = os.open(
                    source_name,
                    os.O_RDONLY | os.O_DIRECTORY,
                    dir_fd=source_fd,
                )
                try:
                    marker_fd = os.open(
                        "marker.txt",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=directory_fd,
                    )
                    os.close(marker_fd)
                finally:
                    os.close(directory_fd)
            elif replacement_type == "file":
                file_fd = os.open(
                    source_name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                    dir_fd=source_fd,
                )
                os.close(file_fd)
            else:
                os.symlink(external, source_name, dir_fd=source_fd)
        return real_rename(
            source_fd, source_name, destination_fd, destination_name
        )

    monkeypatch.setattr(path_safety, "_rename_noreplace", replace_during_rename)

    with pytest.raises(RuntimeError, match="does not match retained"):
        publication.publish_smoke(staging, root, "case-1", "fingerprint")

    destination = root / "_smoke" / "case-1" / "fingerprint"
    assert not destination.exists()
    assert (displaced / "result.json").is_file()
    assert external.read_text(encoding="utf-8") == "preserve"


def test_owned_temporary_cleanup_never_removes_replacement_entry(
    tmp_path: Path,
) -> None:
    """Catch name-based cleanup deleting a directory that replaced the owned inode."""
    from experiments.maxwell_solver.artifacts.path_safety import (
        open_owned_directory,
    )

    with open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="test root",
    ) as root:
        owned = root.temporary(prefix="cleanup-")
        original = owned.path
        displaced = tmp_path / "displaced-owned-temporary"
        original.rename(displaced)
        original.mkdir()

        owned.close()

    assert original.is_dir()
    assert displaced.is_dir()


def test_final_mount_validation_failure_does_not_leak_directory_descriptors(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch loss of the final child fd when native-mount validation raises."""
    from experiments.maxwell_solver.artifacts import path_safety

    root = tmp_path / "root"
    target = root / "target"
    target.mkdir(parents=True)
    real_validate = path_safety._validate_native_mount

    def fail_target(descriptor, path, *, label):
        if Path(path) == target:
            raise ValueError("injected final mount validation failure")
        return real_validate(descriptor, path, label=label)

    monkeypatch.setattr(path_safety, "_validate_native_mount", fail_target)
    before = len(os.listdir("/proc/self/fd"))

    for _ in range(32):
        with pytest.raises(ValueError, match="injected final mount"):
            path_safety.open_owned_directory(
                target,
                trusted_root=root,
                label="failing target",
            )

    assert len(os.listdir("/proc/self/fd")) == before


@pytest.mark.parametrize("operation", ["write", "file-fsync"])
def test_atomic_new_file_failure_removes_temporary_entry(
    tmp_path: Path, monkeypatch, operation: str
) -> None:
    """Catch a temporary inode left behind by write or file-fsync failure."""
    from experiments.maxwell_solver.artifacts import path_safety

    real_write = path_safety.os.write
    real_fsync = path_safety.os.fsync

    def injected_write(descriptor, data):
        if operation == "write":
            raise OSError("injected write failure")
        return real_write(descriptor, data)

    def injected_fsync(descriptor):
        if operation == "file-fsync" and stat.S_ISREG(
            os.fstat(descriptor).st_mode
        ):
            raise OSError("injected file fsync failure")
        return real_fsync(descriptor)

    monkeypatch.setattr(path_safety.os, "write", injected_write)
    monkeypatch.setattr(path_safety.os, "fsync", injected_fsync)

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="atomic output",
    ) as output:
        with pytest.raises(OSError, match="injected"):
            output.write_new_atomic("result.json", b"payload")
        assert output.names() == ()


def test_atomic_new_file_fstat_failure_closes_fd_and_removes_temporary(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch the temp fd/inode leak when initial fstat fails after open."""
    from experiments.maxwell_solver.artifacts import path_safety

    real_fstat = path_safety.os.fstat
    failed_descriptor: int | None = None

    def fail_new_regular_file(descriptor):
        nonlocal failed_descriptor
        metadata = real_fstat(descriptor)
        if failed_descriptor is None and stat.S_ISREG(metadata.st_mode):
            failed_descriptor = descriptor
            raise OSError("injected temporary fstat failure")
        return metadata

    monkeypatch.setattr(path_safety.os, "fstat", fail_new_regular_file)

    leaked_names: tuple[str, ...] = ()
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="atomic output",
    ) as output:
        descriptors_before = len(os.listdir("/proc/self/fd"))
        with pytest.raises(OSError, match="temporary fstat"):
            output.write_new_atomic("result.json", b"payload")
        leaked_names = output.names()
        descriptors_after = len(os.listdir("/proc/self/fd"))

        # RED cleanup keeps the test process itself free of the intentionally
        # leaked descriptor and entry after capturing the observable failure.
        if (
            failed_descriptor is not None
            and descriptors_after != descriptors_before
        ):
            os.close(failed_descriptor)
        for leaked_name in leaked_names:
            os.unlink(leaked_name, dir_fd=output.fd)

    assert descriptors_after == descriptors_before
    assert leaked_names == ()


def test_directory_fsync_failure_rolls_back_new_link_and_temporary(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch a visible destination left after durability confirmation fails."""
    from experiments.maxwell_solver.artifacts import path_safety

    real_fsync = path_safety.os.fsync

    def fail_directory_fsync(descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError("injected directory fsync failure")
        return real_fsync(descriptor)

    monkeypatch.setattr(path_safety.os, "fsync", fail_directory_fsync)

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="atomic output",
    ) as output:
        with pytest.raises(OSError, match="directory fsync"):
            output.write_new_atomic("result.json", b"payload")
        assert output.names() == ()


def test_retained_manifest_staging_flows_through_smoke_publication(
    tmp_path: Path,
) -> None:
    publication, records = _artifacts()
    from experiments.maxwell_solver.artifacts.path_safety import (
        open_owned_directory,
    )

    root = tmp_path / "wsl_validation"
    root.mkdir()
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "result.json").write_text(
        '{"schema_version":1,"status":"smoke-test"}\n',
        encoding="utf-8",
    )

    with open_owned_directory(
        staging,
        trusted_root=tmp_path,
        label="smoke staging",
    ) as owned:
        manifest = records.build_manifest(
            owned,
            "fingerprint",
            descriptions={
                "result.json": {
                    "physical_meaning": "validated result",
                    "units": "mixed",
                }
            },
        )
        records.write_json_record(manifest, owned.entry_path("manifest.json"))
        destination = publication.publish_smoke(
            owned, root, "case-1", "fingerprint"
        )

    assert destination == root / "_smoke" / "case-1" / "fingerprint"
    assert json.loads((destination / "result.json").read_text())["status"] == (
        "smoke-test"
    )
