from __future__ import annotations

import json
from pathlib import Path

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
