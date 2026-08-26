from __future__ import annotations

import hashlib
import multiprocessing
import os
from pathlib import Path
import subprocess

import pytest


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _repository(tmp_path: Path) -> tuple[Path, str, str]:
    root = tmp_path / "repository"
    root.mkdir(parents=True)
    _git(root, "init")
    _git(root, "config", "user.name", "S1 provenance test")
    _git(root, "config", "user.email", "s1-provenance@example.invalid")
    source = root / "runtime.py"
    source.write_text("version = 'A'\n", encoding="utf-8")
    _git(root, "add", "runtime.py")
    _git(root, "commit", "-m", "runtime A")
    commit_a = _git(root, "rev-parse", "HEAD")
    source.write_text("version = 'B'\n", encoding="utf-8")
    _git(root, "add", "runtime.py")
    _git(root, "commit", "-m", "runtime B")
    commit_b = _git(root, "rev-parse", "HEAD")
    return root, commit_a, commit_b


def _bases(repository: Path) -> dict[str, Path]:
    return {
        "implementation-worktree": repository,
        "project-root": repository,
        "results-root": repository,
    }


def _validate_source_ref_in_fork_without_git(
    reference: dict[str, object], bases: dict[str, Path], connection: object
) -> None:
    from scripts import progressive_s1_analysis as provenance

    def unexpected_git_lookup(_: Path, *__: str) -> bytes:
        raise AssertionError("forked SourceRef validation started Git")

    provenance._git_bytes = unexpected_git_lookup
    try:
        result = provenance.validate_source_ref(reference, bases)
    except BaseException as error:
        connection.send(("error", type(error).__name__, str(error)))
    else:
        connection.send(("ok", result))


def test_repository_source_ref_authenticates_recorded_blob_after_checkout_advances(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, commit_a, commit_b = _repository(tmp_path)
    _git(root, "checkout", "--detach", commit_a)
    reference = source_ref("project-root", root, root / "runtime.py", commit_a)
    _git(root, "checkout", "--detach", commit_b)

    assert (root / "runtime.py").read_text(encoding="utf-8") == "version = 'B'\n"
    assert validate_source_ref(reference, _bases(root)) is None


def test_repository_source_ref_creation_rejects_dirty_bytes_for_clean_commit(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref

    root, _, commit_b = _repository(tmp_path)
    (root / "runtime.py").write_text("version = 'dirty'\n", encoding="utf-8")

    with pytest.raises(ValueError, match="working tree bytes|recorded commit"):
        source_ref("project-root", root, root / "runtime.py", commit_b)


def test_repository_source_ref_reuses_authenticated_blob_in_forked_validation(
    tmp_path: Path,
) -> None:
    """A child validates an already authenticated immutable blob without starting Git."""
    from scripts.progressive_s1_analysis import source_ref

    root, _, commit_b = _repository(tmp_path)
    reference = source_ref("project-root", root, root / "runtime.py", commit_b)
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()
    process = context.Process(
        target=_validate_source_ref_in_fork_without_git,
        args=(reference, _bases(root), child_connection),
    )
    process.start()
    try:
        assert parent_connection.poll(5.0)
        assert parent_connection.recv() == ("ok", None)
    finally:
        process.join(timeout=5.0)
    assert process.exitcode == 0


def test_repository_source_ref_rejects_wrong_digest_missing_commit_and_wrong_repository(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, _, commit_b = _repository(tmp_path / "first")
    other = tmp_path / "second-repository"
    other.mkdir()
    _git(other, "init")
    reference = source_ref("project-root", root, root / "runtime.py", commit_b)

    with pytest.raises(ValueError, match="sha256"):
        validate_source_ref({**reference, "sha256": "0" * 64}, _bases(root))
    with pytest.raises(ValueError, match="bytes"):
        validate_source_ref({**reference, "bytes": reference["bytes"] + 1}, _bases(root))
    with pytest.raises(ValueError, match="Git lookup|commit"):
        validate_source_ref({**reference, "source_commit": "f" * 40}, _bases(root))
    with pytest.raises(ValueError, match="Git lookup|commit"):
        validate_source_ref(reference, _bases(other))


@pytest.mark.parametrize(
    ("path", "mode"),
    [("linked.py", "120000"), ("nested", "040000"), ("vendor", "160000")],
)
def test_repository_source_ref_rejects_non_regular_tree_entries(
    tmp_path: Path, path: str, mode: str
) -> None:
    from scripts.progressive_s1_analysis import validate_source_ref

    root, _, commit_b = _repository(tmp_path)
    if mode == "120000":
        (root / path).symlink_to("runtime.py")
        _git(root, "add", path)
    elif mode == "040000":
        (root / path).mkdir()
        (root / path / "member.txt").write_text("member\n", encoding="utf-8")
        _git(root, "add", f"{path}/member.txt")
    else:
        _git(root, "update-index", "--add", "--cacheinfo", f"160000,{commit_b},{path}")
    _git(root, "commit", "-m", f"add mode {mode}")
    commit = _git(root, "rev-parse", "HEAD")
    reference = {
        "base_role": "project-root",
        "path": path,
        "bytes": 0,
        "sha256": hashlib.sha256(b"").hexdigest(),
        "source_commit": commit,
    }

    with pytest.raises(ValueError, match="ordinary blob|tree entry"):
        validate_source_ref(reference, _bases(root))


def test_repository_source_ref_rejects_missing_and_traversal_paths(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import source_ref, validate_source_ref

    root, _, commit_b = _repository(tmp_path)
    reference = source_ref("project-root", root, root / "runtime.py", commit_b)
    with pytest.raises(ValueError, match="tree entry|missing"):
        validate_source_ref({**reference, "path": "missing.py"}, _bases(root))
    with pytest.raises(ValueError, match="relative|parent"):
        validate_source_ref({**reference, "path": "../runtime.py"}, _bases(root))


def test_repository_source_ref_ignores_replace_objects(tmp_path: Path) -> None:
    """A local replace ref cannot substitute different bytes for the recorded commit."""
    from scripts.progressive_s1_analysis import validate_source_ref

    root, commit_a, commit_b = _repository(tmp_path)
    replacement_bytes = (root / "runtime.py").read_bytes()
    _git(root, "replace", commit_a, commit_b)
    reference = {
        "base_role": "project-root",
        "path": "runtime.py",
        "bytes": len(replacement_bytes),
        "sha256": hashlib.sha256(replacement_bytes).hexdigest(),
        "source_commit": commit_a,
    }

    with pytest.raises(ValueError, match="sha256|bytes"):
        validate_source_ref(reference, _bases(root))
