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


@pytest.mark.parametrize(
    ("status", "finder"),
    [
        ("accepted", "find_cached_result"),
        ("smoke-test", "find_cached_smoke"),
    ],
)
def test_cache_rejects_whole_directory_replacement_after_path_resolution(
    tmp_path: Path, monkeypatch, status: str, finder: str
) -> None:
    """Catch a stale lexical cache path resolving to a replacement directory."""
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
    displaced = tmp_path / f"displaced-{status}"
    real_actual_path = publication._actual_path
    replaced = False

    def replace_after_path_resolution(directory):
        nonlocal replaced
        actual = real_actual_path(directory)
        if directory.path == destination and not replaced:
            replaced = True
            destination.rename(displaced)
            destination.mkdir()
            (destination / "invalid.txt").write_text(
                "replacement", encoding="utf-8"
            )
        return actual

    monkeypatch.setattr(publication, "_actual_path", replace_after_path_resolution)

    assert getattr(publication, finder)(root, "case-1", "fingerprint") is None
    assert (destination / "invalid.txt").read_text(encoding="utf-8") == "replacement"
    assert (displaced / "manifest.json").is_file()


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


@pytest.mark.parametrize("entry_type", ["regular", "directory"])
def test_recursive_cleanup_preserves_entry_swapped_after_observation(
    tmp_path: Path, monkeypatch, entry_type: str
) -> None:
    """Catch stat-then-path cleanup deleting a replacement inode."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="recursive cleanup root",
    ) as root:
        owned = root.child("cleanup", create=True, cleanup_on_close=True)
        if entry_type == "regular":
            (owned.path / "victim").write_text("original", encoding="utf-8")
        else:
            (owned.path / "victim").mkdir()
            (owned.path / "victim" / "original.txt").write_text(
                "original", encoding="utf-8"
            )
        real_stat = path_safety.os.stat
        swapped = False

        def swap_after_observation(path, *args, **kwargs):
            nonlocal swapped
            metadata = real_stat(path, *args, **kwargs)
            if (
                path == "victim"
                and kwargs.get("dir_fd") == owned.fd
                and not swapped
            ):
                swapped = True
                os.rename(
                    "victim",
                    "observed-original",
                    src_dir_fd=owned.fd,
                    dst_dir_fd=owned.fd,
                )
                if entry_type == "regular":
                    descriptor = os.open(
                        "victim",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=owned.fd,
                    )
                    try:
                        os.write(descriptor, b"replacement")
                    finally:
                        os.close(descriptor)
                else:
                    os.mkdir("victim", dir_fd=owned.fd)
                    replacement_fd = os.open(
                        "victim",
                        os.O_RDONLY | os.O_DIRECTORY,
                        dir_fd=owned.fd,
                    )
                    try:
                        marker_fd = os.open(
                            "replacement.txt",
                            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                            0o600,
                            dir_fd=replacement_fd,
                        )
                        os.close(marker_fd)
                    finally:
                        os.close(replacement_fd)
            return metadata

        monkeypatch.setattr(path_safety.os, "stat", swap_after_observation)

        with pytest.raises(RuntimeError, match="changed during recursive cleanup"):
            owned.close()

    if entry_type == "regular":
        assert (tmp_path / "cleanup" / "victim").read_text(encoding="utf-8") == (
            "replacement"
        )
        assert (
            tmp_path / "cleanup" / "observed-original"
        ).read_text(encoding="utf-8") == "original"
    else:
        assert (tmp_path / "cleanup" / "victim" / "replacement.txt").is_file()
        assert (
            tmp_path / "cleanup" / "observed-original" / "original.txt"
        ).is_file()
    assert not any(
        path.name.startswith(".cleanup-") or path.name.startswith(".rejected-")
        for path in (tmp_path / "cleanup").iterdir()
    )


@pytest.mark.parametrize(
    "instability",
    ["later-entry-swap", "entry-added", "entry-removed", "directory-metadata"],
)
def test_recursive_cleanup_observes_a_stable_inventory_before_any_deletion(
    tmp_path: Path, monkeypatch, instability: str
) -> None:
    """Reject a changing scan before deleting any completely observed entry."""
    from experiments.maxwell_solver.artifacts import path_safety

    cleanup = tmp_path / "cleanup"
    cleanup.mkdir()
    first = cleanup / "a.txt"
    later = cleanup / "b.txt"
    first.write_text("first", encoding="utf-8")
    later.write_text("later", encoding="utf-8")
    displaced = tmp_path / "displaced-b.txt"

    with path_safety.open_owned_directory(
        cleanup,
        trusted_root=tmp_path,
        label="stable recursive snapshot",
    ) as owned:
        real_named_entry = path_safety._named_entry
        real_listdir = path_safety.os.listdir
        injected = False

        def inject_during_observation(parent_fd, name):
            nonlocal injected
            observed = real_named_entry(parent_fd, name)
            if not injected and parent_fd == owned.fd and name == "a.txt":
                injected = True
                if instability == "later-entry-swap":
                    later.rename(displaced)
                    later.write_text("replacement", encoding="utf-8")
                elif instability == "entry-added":
                    (cleanup / "c.txt").write_text("added", encoding="utf-8")
                elif instability == "entry-removed":
                    later.rename(displaced)
            return observed

        def inject_directory_change(descriptor):
            names = real_listdir(descriptor)
            if descriptor == owned.fd and instability == "directory-metadata":
                os.chmod(cleanup, 0o750)
            return names

        monkeypatch.setattr(path_safety, "_named_entry", inject_during_observation)
        monkeypatch.setattr(path_safety.os, "listdir", inject_directory_change)

        with pytest.raises(RuntimeError, match="stable snapshot"):
            path_safety._remove_contents(owned.fd)

    assert first.read_text(encoding="utf-8") == "first"
    if instability == "later-entry-swap":
        assert later.read_text(encoding="utf-8") == "replacement"
        assert displaced.read_text(encoding="utf-8") == "later"
    elif instability == "entry-added":
        assert later.read_text(encoding="utf-8") == "later"
        assert (cleanup / "c.txt").read_text(encoding="utf-8") == "added"
    elif instability == "entry-removed":
        assert displaced.read_text(encoding="utf-8") == "later"
    else:
        assert later.read_text(encoding="utf-8") == "later"
    assert not any(path.name.startswith(".cleanup-") for path in cleanup.iterdir())


@pytest.mark.parametrize(
    ("entry_type", "mutation"),
    [("regular", "write"), ("regular", "chmod"), ("directory", "chmod")],
)
def test_recursive_cleanup_rejects_in_place_later_entry_mutation_during_scan(
    tmp_path: Path, monkeypatch, entry_type: str, mutation: str
) -> None:
    """A stable inode/type is insufficient when content or mode changes."""
    from experiments.maxwell_solver.artifacts import path_safety

    cleanup = tmp_path / "cleanup"
    cleanup.mkdir()
    first = cleanup / "a.txt"
    first.write_text("first", encoding="utf-8")
    later = cleanup / "b-entry"
    if entry_type == "directory":
        later.mkdir()
        (later / "marker.txt").write_text("preserve", encoding="utf-8")
    else:
        later.write_text("later", encoding="utf-8")

    with path_safety.open_owned_directory(
        cleanup,
        trusted_root=tmp_path,
        label="in-place scan mutation root",
    ) as owned:
        real_named_entry = path_safety._named_entry
        injected = False

        def mutate_after_later_was_observed(parent_fd, name):
            nonlocal injected
            observed = real_named_entry(parent_fd, name)
            if not injected and parent_fd == owned.fd and name == "a.txt":
                injected = True
                if mutation == "write":
                    later.write_text("mutated-longer-content", encoding="utf-8")
                else:
                    os.chmod(later, 0o700)
            return observed

        monkeypatch.setattr(
            path_safety, "_named_entry", mutate_after_later_was_observed
        )

        with pytest.raises(RuntimeError, match="stable snapshot"):
            path_safety._remove_contents(owned.fd)

    assert first.read_text(encoding="utf-8") == "first"
    if entry_type == "directory":
        assert (later / "marker.txt").read_text(encoding="utf-8") == "preserve"
    else:
        assert later.is_file()
    assert not any(path.name.startswith(".cleanup-") for path in cleanup.iterdir())


def test_recursive_cleanup_removes_symlink_and_special_without_following(
    tmp_path: Path,
) -> None:
    """Protect link targets while cleaning link and FIFO directory entries."""
    from experiments.maxwell_solver.artifacts import path_safety

    external = tmp_path / "external.txt"
    external.write_text("preserve", encoding="utf-8")
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="recursive cleanup root",
    ) as root:
        owned = root.child("cleanup", create=True, cleanup_on_close=True)
        (owned.path / "link").symlink_to(external)
        os.mkfifo(owned.path / "fifo")
        owned.close()

    assert external.read_text(encoding="utf-8") == "preserve"
    assert not (tmp_path / "cleanup").exists()


@pytest.mark.parametrize("failure", ["open", "fstat", "recursive"])
def test_rejected_directory_cleanup_failure_restores_original_name(
    tmp_path: Path, monkeypatch, failure: str
) -> None:
    """Catch a quarantined directory stranded by inspection failure."""
    from experiments.maxwell_solver.artifacts import path_safety

    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "marker.txt").write_text("preserve", encoding="utf-8")
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="rejected cleanup parent",
    ) as parent:
        observed = os.stat("victim", dir_fd=parent.fd, follow_symlinks=False)
        real_open = path_safety.os.open
        real_fstat = path_safety.os.fstat
        real_listdir = path_safety.os.listdir
        quarantine_fds: set[int] = set()

        def injected_open(path, *args, **kwargs):
            if (
                failure == "open"
                and isinstance(path, str)
                and path.startswith(".rejected-")
            ):
                raise OSError("injected quarantine open failure")
            descriptor = real_open(path, *args, **kwargs)
            if isinstance(path, str) and path.startswith(".rejected-"):
                quarantine_fds.add(descriptor)
            return descriptor

        def injected_fstat(descriptor):
            if failure == "fstat" and descriptor in quarantine_fds:
                raise OSError("injected quarantine fstat failure")
            return real_fstat(descriptor)

        def injected_listdir(path):
            if failure == "recursive" and path in quarantine_fds:
                raise OSError("injected recursive inspection failure")
            return real_listdir(path)

        monkeypatch.setattr(path_safety.os, "open", injected_open)
        monkeypatch.setattr(path_safety.os, "fstat", injected_fstat)
        monkeypatch.setattr(path_safety.os, "listdir", injected_listdir)

        with pytest.raises(OSError, match="injected"):
            path_safety._remove_observed_named_entry(
                parent.fd,
                "victim",
                observed,
            )

    assert (victim / "marker.txt").read_text(encoding="utf-8") == "preserve"
    assert not any(path.name.startswith(".rejected-") for path in tmp_path.iterdir())


@pytest.mark.parametrize("entry_type", ["regular", "directory"])
@pytest.mark.parametrize("inspection", ["missing", "raised"])
@pytest.mark.parametrize("stage", ["first", "final"])
def test_post_quarantine_identity_failure_restores_visible_original_name(
    tmp_path: Path,
    monkeypatch,
    entry_type: str,
    inspection: str,
    stage: str,
) -> None:
    """Never silently strand an entry when quarantine metadata is unreadable."""
    from experiments.maxwell_solver.artifacts import path_safety

    victim = tmp_path / "victim"
    if entry_type == "directory":
        victim.mkdir()
        (victim / "marker.txt").write_text("preserve", encoding="utf-8")
    else:
        victim.write_text("preserve", encoding="utf-8")

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="post-quarantine inspection parent",
    ) as parent:
        observed = os.stat("victim", dir_fd=parent.fd, follow_symlinks=False)
        real_named_entry = path_safety._named_entry
        quarantine_reads = 0
        target_read = 1 if stage == "first" else 2

        def fail_selected_quarantine_read(parent_fd, name):
            nonlocal quarantine_reads
            if isinstance(name, str) and name.startswith(".rejected-"):
                quarantine_reads += 1
                if quarantine_reads == target_read:
                    if inspection == "missing":
                        return None
                    raise OSError(
                        f"injected {stage} quarantine metadata failure"
                    )
            return real_named_entry(parent_fd, name)

        monkeypatch.setattr(
            path_safety, "_named_entry", fail_selected_quarantine_read
        )
        expected = RuntimeError if inspection == "missing" else OSError
        message = "identity inspection" if inspection == "missing" else "metadata failure"
        with pytest.raises(expected, match=message):
            path_safety._remove_observed_named_entry(
                parent.fd,
                "victim",
                observed,
            )

    if entry_type == "regular":
        assert victim.read_text(encoding="utf-8") == "preserve"
    else:
        assert victim.is_dir()
        if stage == "first":
            assert (victim / "marker.txt").read_text(encoding="utf-8") == "preserve"
    assert not any(path.name.startswith(".rejected-") for path in tmp_path.iterdir())


@pytest.mark.parametrize(
    ("entry_type", "mutation"),
    [("regular", "write"), ("regular", "chmod"), ("directory", "chmod")],
)
def test_post_quarantine_in_place_mutation_aborts_and_restores_visibility(
    tmp_path: Path, monkeypatch, entry_type: str, mutation: str
) -> None:
    """Recheck the full stable observation before deletion or recursion."""
    from experiments.maxwell_solver.artifacts import path_safety

    cleanup = tmp_path / "cleanup"
    cleanup.mkdir()
    victim = cleanup / "victim"
    if entry_type == "directory":
        victim.mkdir()
        (victim / "marker.txt").write_text("preserve", encoding="utf-8")
    else:
        victim.write_text("preserve", encoding="utf-8")

    with path_safety.open_owned_directory(
        cleanup,
        trusted_root=tmp_path,
        label="post-quarantine mutation root",
    ) as owned:
        real_rename_noreplace = path_safety._rename_noreplace
        injected = False

        def mutate_after_quarantine(
            source_fd, source_name, destination_fd, destination_name
        ):
            nonlocal injected
            real_rename_noreplace(
                source_fd,
                source_name,
                destination_fd,
                destination_name,
            )
            if not injected and source_name == "victim":
                injected = True
                if mutation == "write":
                    descriptor = os.open(
                        destination_name,
                        os.O_WRONLY | os.O_TRUNC,
                        dir_fd=destination_fd,
                    )
                    try:
                        os.write(descriptor, b"mutated-longer-content")
                    finally:
                        os.close(descriptor)
                else:
                    os.chmod(destination_name, 0o700, dir_fd=destination_fd)

        monkeypatch.setattr(
            path_safety, "_rename_noreplace", mutate_after_quarantine
        )

        with pytest.raises(RuntimeError, match="changed during recursive cleanup"):
            path_safety._remove_contents(owned.fd)

    assert victim.exists()
    if entry_type == "directory":
        assert (victim / "marker.txt").read_text(encoding="utf-8") == "preserve"
    elif mutation == "write":
        assert victim.read_text(encoding="utf-8") == "mutated-longer-content"
    assert not any(path.name.startswith(".cleanup-") for path in cleanup.iterdir())


@pytest.mark.parametrize("entry_type", ["regular", "directory"])
def test_quarantined_remove_failure_restores_original_name(
    tmp_path: Path, monkeypatch, entry_type: str
) -> None:
    """Verify failed unlink/rmdir cannot strand an owned quarantine name."""
    from experiments.maxwell_solver.artifacts import path_safety

    victim = tmp_path / "victim"
    if entry_type == "regular":
        victim.write_text("preserve", encoding="utf-8")
    else:
        victim.mkdir()
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="remove failure parent",
    ) as parent:
        observed = os.stat("victim", dir_fd=parent.fd, follow_symlinks=False)
        real_unlink = path_safety.os.unlink
        real_rmdir = path_safety.os.rmdir

        def fail_quarantine_unlink(path, *args, **kwargs):
            if isinstance(path, str) and path.startswith(".rejected-"):
                raise OSError("injected quarantine unlink failure")
            return real_unlink(path, *args, **kwargs)

        def fail_quarantine_rmdir(path, *args, **kwargs):
            if isinstance(path, str) and path.startswith(".rejected-"):
                raise OSError("injected quarantine rmdir failure")
            return real_rmdir(path, *args, **kwargs)

        monkeypatch.setattr(path_safety.os, "unlink", fail_quarantine_unlink)
        monkeypatch.setattr(path_safety.os, "rmdir", fail_quarantine_rmdir)

        with pytest.raises(OSError, match=f"quarantine {entry_type == 'regular' and 'unlink' or 'rmdir'}"):
            path_safety._remove_observed_named_entry(
                parent.fd,
                "victim",
                observed,
            )

    assert victim.is_file() if entry_type == "regular" else victim.is_dir()
    if entry_type == "regular":
        assert victim.read_text(encoding="utf-8") == "preserve"
    assert not any(path.name.startswith(".rejected-") for path in tmp_path.iterdir())


def test_quarantine_rename_failure_leaves_original_entry_untouched(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify isolation failure cannot mutate the observed entry."""
    from experiments.maxwell_solver.artifacts import path_safety

    victim = tmp_path / "victim"
    victim.write_text("preserve", encoding="utf-8")
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="rename failure parent",
    ) as parent:
        observed = os.stat("victim", dir_fd=parent.fd, follow_symlinks=False)
        monkeypatch.setattr(
            path_safety,
            "_rename_noreplace",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                OSError("injected quarantine rename failure")
            ),
        )

        with pytest.raises(OSError, match="quarantine rename"):
            path_safety._remove_observed_named_entry(
                parent.fd,
                "victim",
                observed,
            )

    assert victim.read_text(encoding="utf-8") == "preserve"
    assert tuple(path.name for path in tmp_path.iterdir()) == ("victim",)


@pytest.mark.parametrize("recursive_failure", [False, True])
def test_quarantine_close_failure_restores_name_and_preserves_primary_error(
    tmp_path: Path, monkeypatch, recursive_failure: bool
) -> None:
    """Catch quarantine-fd close replacing inspection error or stranding the name."""
    from experiments.maxwell_solver.artifacts import path_safety

    victim = tmp_path / "victim"
    victim.mkdir()
    marker = victim / "marker.txt"
    marker.write_text("preserve", encoding="utf-8")
    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="quarantine close parent",
    ) as parent:
        observed = os.stat("victim", dir_fd=parent.fd, follow_symlinks=False)
        real_open = path_safety.os.open
        real_close = path_safety.os.close
        real_listdir = path_safety.os.listdir
        quarantine_fd: int | None = None
        close_failed = False

        def track_quarantine_open(path, *args, **kwargs):
            nonlocal quarantine_fd
            descriptor = real_open(path, *args, **kwargs)
            if isinstance(path, str) and path.startswith(".rejected-"):
                quarantine_fd = descriptor
            return descriptor

        def injected_listdir(path):
            if recursive_failure and path == quarantine_fd:
                raise RuntimeError("primary recursive inspection failure")
            return real_listdir(path)

        def close_then_report_failure(descriptor):
            nonlocal close_failed
            real_close(descriptor)
            if descriptor == quarantine_fd and not close_failed:
                close_failed = True
                raise OSError("quarantine descriptor close failure")

        monkeypatch.setattr(path_safety.os, "open", track_quarantine_open)
        monkeypatch.setattr(path_safety.os, "listdir", injected_listdir)
        monkeypatch.setattr(path_safety.os, "close", close_then_report_failure)

        expected = RuntimeError if recursive_failure else OSError
        message = "recursive inspection" if recursive_failure else "descriptor close"
        with pytest.raises(expected, match=message) as captured:
            path_safety._remove_observed_named_entry(
                parent.fd,
                "victim",
                observed,
            )

    assert victim.is_dir()
    if recursive_failure:
        assert marker.read_text(encoding="utf-8") == "preserve"
        assert any("descriptor close" in note for note in captured.value.__notes__)
    assert not any(path.name.startswith(".rejected-") for path in tmp_path.iterdir())


@pytest.mark.parametrize("factory", ["child", "temporary"])
@pytest.mark.parametrize("failure", ["dup", "open", "fstat"])
def test_child_acquisition_failure_has_stable_fds_and_no_residue(
    tmp_path: Path, monkeypatch, factory: str, failure: str
) -> None:
    """Catch created-directory and descriptor leaks on child acquisition failure."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="child acquisition root",
    ) as root:
        real_dup = path_safety.os.dup
        real_open = path_safety.os.open
        real_fstat = path_safety.os.fstat
        acquired_child_fds: set[int] = set()

        def injected_dup(descriptor):
            if failure == "dup" and descriptor == root.fd:
                raise OSError("injected child dup failure")
            return real_dup(descriptor)

        def injected_open(path, *args, **kwargs):
            if (
                failure == "open"
                and kwargs.get("dir_fd") == root.fd
                and isinstance(path, str)
                and not path.startswith(".cleanup-")
            ):
                raise OSError("injected child open failure")
            descriptor = real_open(path, *args, **kwargs)
            if (
                kwargs.get("dir_fd") == root.fd
                and isinstance(path, str)
                and not path.startswith(".cleanup-")
            ):
                acquired_child_fds.add(descriptor)
            return descriptor

        def injected_fstat(descriptor):
            if failure == "fstat" and descriptor in acquired_child_fds:
                acquired_child_fds.remove(descriptor)
                raise OSError("injected child fstat failure")
            return real_fstat(descriptor)

        monkeypatch.setattr(path_safety.os, "dup", injected_dup)
        monkeypatch.setattr(path_safety.os, "open", injected_open)
        monkeypatch.setattr(path_safety.os, "fstat", injected_fstat)
        before = len(os.listdir("/proc/self/fd"))

        for _ in range(16):
            try:
                if factory == "child":
                    acquired = root.child(
                        "created",
                        create=True,
                        cleanup_on_close=True,
                    )
                else:
                    acquired = root.temporary(prefix="acquire-")
            except OSError as error:
                assert "injected child" in str(error)
            else:
                acquired.close()
                pytest.fail(f"{failure} injection did not fail {factory} acquisition")

        assert len(os.listdir("/proc/self/fd")) == before
        assert root.names() == ()


@pytest.mark.parametrize("factory", ["child", "temporary"])
@pytest.mark.parametrize("identity_failure", ["missing", "raised"])
def test_first_post_mkdir_identity_failure_recovers_exact_cleanup_identity(
    tmp_path: Path, monkeypatch, factory: str, identity_failure: str
) -> None:
    """Clean the created inode when its first named identity read cannot validate."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="first identity failure root",
    ) as root:
        real_named_entry = path_safety._named_entry
        injected = False

        def fail_first_created_identity(parent_fd, name):
            nonlocal injected
            if (
                not injected
                and parent_fd == root.fd
                and isinstance(name, str)
                and not name.startswith(".cleanup-")
            ):
                injected = True
                if identity_failure == "missing":
                    return None
                raise OSError("injected first post-mkdir identity failure")
            return real_named_entry(parent_fd, name)

        monkeypatch.setattr(
            path_safety, "_named_entry", fail_first_created_identity
        )
        before = len(os.listdir("/proc/self/fd"))
        expected = RuntimeError if identity_failure == "missing" else OSError

        with pytest.raises(expected, match="identity"):
            if factory == "child":
                root.child("created", create=True, cleanup_on_close=True)
            else:
                root.temporary(prefix="identity-")

        assert len(os.listdir("/proc/self/fd")) == before
        assert root.names() == ()


@pytest.mark.parametrize("factory", ["child", "temporary"])
@pytest.mark.parametrize("identity_failure", ["missing", "raised"])
def test_first_identity_recovery_never_infers_and_deletes_a_replacement(
    tmp_path: Path, monkeypatch, factory: str, identity_failure: str
) -> None:
    """A changed parent snapshot makes fallback identity unsafe for cleanup."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="identity replacement root",
    ) as root:
        real_named_entry = path_safety._named_entry
        injected = False
        created_name: str | None = None

        def replace_during_first_identity(parent_fd, name):
            nonlocal created_name, injected
            if not injected and parent_fd == root.fd and isinstance(name, str):
                injected = True
                created_name = name
                os.rename(
                    name,
                    "displaced-created",
                    src_dir_fd=root.fd,
                    dst_dir_fd=root.fd,
                )
                os.mkdir(name, dir_fd=root.fd)
                replacement_fd = os.open(
                    name,
                    os.O_RDONLY | os.O_DIRECTORY,
                    dir_fd=root.fd,
                )
                try:
                    marker_fd = os.open(
                        "replacement.txt",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=replacement_fd,
                    )
                    os.close(marker_fd)
                finally:
                    os.close(replacement_fd)
                if identity_failure == "missing":
                    return None
                raise OSError("injected replaced first identity failure")
            return real_named_entry(parent_fd, name)

        monkeypatch.setattr(
            path_safety, "_named_entry", replace_during_first_identity
        )
        before = len(os.listdir("/proc/self/fd"))
        expected = RuntimeError if identity_failure == "missing" else OSError

        with pytest.raises(expected, match="identity"):
            if factory == "child":
                root.child("created", create=True, cleanup_on_close=True)
            else:
                root.temporary(prefix="identity-")

        assert len(os.listdir("/proc/self/fd")) == before
        assert created_name is not None
        assert (root.path / created_name / "replacement.txt").is_file()
        assert (root.path / "displaced-created").is_dir()
        assert not any(path.name.startswith(".cleanup-") for path in root.path.iterdir())


@pytest.mark.parametrize("factory", ["child", "temporary"])
def test_post_mkdir_parent_snapshot_failure_still_cleans_exact_created_inode(
    tmp_path: Path, monkeypatch, factory: str
) -> None:
    """Do not introduce a new residue path before the first named identity read."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="parent snapshot failure root",
    ) as root:
        real_fstat = path_safety.os.fstat
        injected = False

        def fail_first_parent_snapshot(descriptor):
            nonlocal injected
            if descriptor == root.fd and not injected:
                injected = True
                raise OSError("injected post-mkdir parent snapshot failure")
            return real_fstat(descriptor)

        monkeypatch.setattr(path_safety.os, "fstat", fail_first_parent_snapshot)
        before = len(os.listdir("/proc/self/fd"))

        with pytest.raises(OSError, match="parent snapshot"):
            if factory == "child":
                root.child("created", create=True, cleanup_on_close=True)
            else:
                root.temporary(prefix="identity-")

        assert len(os.listdir("/proc/self/fd")) == before
        assert root.names() == ()


@pytest.mark.parametrize("factory", ["child", "temporary"])
def test_child_acquisition_cleanup_preserves_name_replacement(
    tmp_path: Path, monkeypatch, factory: str
) -> None:
    """Catch failure cleanup unlinking a directory that replaced the created inode."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="child replacement root",
    ) as root:
        real_open = path_safety.os.open
        replaced_name: str | None = None

        def replace_before_open_failure(path, *args, **kwargs):
            nonlocal replaced_name
            if (
                replaced_name is None
                and kwargs.get("dir_fd") == root.fd
                and isinstance(path, str)
                and not path.startswith(".cleanup-")
            ):
                replaced_name = path
                os.rename(
                    path,
                    "displaced-created",
                    src_dir_fd=root.fd,
                    dst_dir_fd=root.fd,
                )
                os.mkdir(path, dir_fd=root.fd)
                replacement_fd = real_open(
                    path,
                    os.O_RDONLY | os.O_DIRECTORY,
                    dir_fd=root.fd,
                )
                try:
                    marker_fd = os.open(
                        "replacement.txt",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=replacement_fd,
                    )
                    os.close(marker_fd)
                finally:
                    os.close(replacement_fd)
                raise OSError("injected replacement open failure")
            return real_open(path, *args, **kwargs)

        monkeypatch.setattr(path_safety.os, "open", replace_before_open_failure)

        with pytest.raises(OSError, match="replacement open failure"):
            if factory == "child":
                root.child("created", create=True, cleanup_on_close=True)
            else:
                root.temporary(prefix="acquire-")

        assert replaced_name is not None
        assert (root.path / replaced_name / "replacement.txt").is_file()
        assert (root.path / "displaced-created").is_dir()
        assert not any(path.name.startswith(".cleanup-") for path in root.path.iterdir())


def test_child_acquisition_preserves_primary_error_when_cleanup_itself_fails(
    tmp_path: Path, monkeypatch
) -> None:
    """Catch secondary cleanup replacing the child acquisition failure."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="child cleanup error root",
    ) as root:
        real_open = path_safety.os.open

        def fail_child_open(path, *args, **kwargs):
            if path == "created" and kwargs.get("dir_fd") == root.fd:
                raise OSError("primary child open failure")
            return real_open(path, *args, **kwargs)

        monkeypatch.setattr(path_safety.os, "open", fail_child_open)
        monkeypatch.setattr(
            path_safety,
            "_remove_owned_named_entry",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                RuntimeError("secondary child cleanup failure")
            ),
        )
        before = len(os.listdir("/proc/self/fd"))

        with pytest.raises(OSError, match="primary child open") as captured:
            root.child("created", create=True, cleanup_on_close=True)

        assert len(os.listdir("/proc/self/fd")) == before
        assert any("secondary child cleanup" in note for note in captured.value.__notes__)


@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_owned_directory_close_attempts_every_fd_and_preserves_primary_error(
    tmp_path: Path, monkeypatch, cleanup_failure: bool
) -> None:
    """Catch child-close failure skipping parent close or replacing cleanup failure."""
    from experiments.maxwell_solver.artifacts import path_safety

    with path_safety.open_owned_directory(
        tmp_path,
        trusted_root=tmp_path,
        label="close exception root",
    ) as root:
        owned = root.child(
            "owned",
            create=True,
            cleanup_on_close=cleanup_failure,
        )
        child_fd = owned.fd
        assert owned.parent_fd is not None
        parent_fd = owned.parent_fd
        real_close = path_safety.os.close
        child_close_failed = False

        def close_then_report_failure(descriptor):
            nonlocal child_close_failed
            real_close(descriptor)
            if descriptor == child_fd and not child_close_failed:
                child_close_failed = True
                raise OSError("injected child descriptor close failure")

        monkeypatch.setattr(path_safety.os, "close", close_then_report_failure)
        if cleanup_failure:
            monkeypatch.setattr(
                path_safety,
                "_remove_contents",
                lambda descriptor: (_ for _ in ()).throw(
                    RuntimeError("injected recursive cleanup failure")
                ),
            )

        expected = RuntimeError if cleanup_failure else OSError
        message = "recursive cleanup" if cleanup_failure else "descriptor close"
        with pytest.raises(expected, match=message) as captured:
            owned.close()

        assert owned._closed
        assert not Path(f"/proc/self/fd/{child_fd}").exists()
        assert not Path(f"/proc/self/fd/{parent_fd}").exists()
        if cleanup_failure:
            assert any("descriptor close" in note for note in captured.value.__notes__)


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
