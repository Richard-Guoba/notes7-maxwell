from __future__ import annotations

import json
from pathlib import Path

import pytest


CASE_ID = "case-1"
LEGACY_FINGERPRINT = "legacy-fingerprint"
LOCK_AWARE_FINGERPRINT = "lock-aware-fingerprint"


def _modules():
    from experiments.maxwell_solver.artifacts import publication, records
    from scripts import migrate_maxwell_2d_lock_identity as migration

    return migration, publication, records


def _write_legacy_cache(root: Path, monkeypatch: pytest.MonkeyPatch):
    migration, publication, records = _modules()
    monkeypatch.setattr(
        migration, "_CASES", {CASE_ID: {"case": Path("unused-case.json")}}
    )
    monkeypatch.setattr(migration, "load_case", lambda _path: {"case": CASE_ID})
    monkeypatch.setattr(
        migration,
        "_current_backend_versions",
        lambda _case_id: {"backend": "1.0"},
    )
    monkeypatch.setattr(
        migration, "_current_environment_lock_sha256", lambda: "lock-sha256"
    )
    monkeypatch.setattr(
        migration,
        "case_fingerprint",
        lambda _case, _versions, *, environment_lock_sha256: (
            LOCK_AWARE_FINGERPRINT
        ),
    )

    source = root / CASE_ID / LEGACY_FINGERPRINT
    source.mkdir(parents=True)
    records.write_json_record(
        {
            "schema_version": 1,
            "status": "accepted",
            "case_fingerprint": LEGACY_FINGERPRINT,
        },
        source / "result.json",
    )
    records.write_json_record(
        {
            "schema_version": 1,
            "case_fingerprint": LEGACY_FINGERPRINT,
            "artifact_directory": f"{CASE_ID}/{LEGACY_FINGERPRINT}",
        },
        source / "regression.json",
    )
    (source / "solver.log").write_text(
        f"case_fingerprint={LEGACY_FINGERPRINT}\n", encoding="utf-8"
    )
    (source / "field.npz").write_bytes(b"frozen-field-bytes")
    (source / "mesh.msh").write_bytes(b"frozen-mesh-bytes")
    (source / "plot.png").write_bytes(b"frozen-plot-bytes")
    (source / "windows_results.json").write_text(
        json.dumps({"frozen": True}) + "\n", encoding="utf-8"
    )
    descriptions = {
        path.name: {
            "physical_meaning": f"fixture {path.name}",
            "units": "mixed",
        }
        for path in source.iterdir()
    }
    records.write_json_record(
        records.build_manifest(
            source, LEGACY_FINGERPRINT, descriptions=descriptions
        ),
        source / "manifest.json",
    )
    assert (
        publication.find_cached_result(root, CASE_ID, LEGACY_FINGERPRINT)
        == source
    )
    return migration, publication, source


def _tree_bytes(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _fail(message: str):
    def fail(*_args, **_kwargs):
        raise OSError(message)

    return fail


@pytest.mark.parametrize(
    "failure_point",
    ("copy", "provenance-write", "manifest-build", "manifest-write"),
)
def test_prepublication_failure_never_creates_canonical_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure_point: str,
) -> None:
    root = tmp_path / "wsl_validation"
    migration, _, source = _write_legacy_cache(root, monkeypatch)
    destination = root / CASE_ID / LOCK_AWARE_FINGERPRINT
    source_before = _tree_bytes(source)

    if failure_point == "copy":
        monkeypatch.setattr(migration.shutil, "copy2", _fail("injected copy failure"))
    elif failure_point == "provenance-write":
        real_write = migration.write_json_record

        def fail_provenance_write(value, path):
            if path.name == "regression.json":
                raise OSError("injected provenance rewrite failure")
            return real_write(value, path)

        monkeypatch.setattr(migration, "write_json_record", fail_provenance_write)
    elif failure_point == "manifest-build":
        monkeypatch.setattr(
            migration, "build_manifest", _fail("injected manifest build failure")
        )
    else:
        real_write = migration.write_json_record

        def fail_manifest_write(value, path):
            if path.name == "manifest.json":
                raise OSError("injected manifest write failure")
            return real_write(value, path)

        monkeypatch.setattr(migration, "write_json_record", fail_manifest_write)

    with pytest.raises(OSError, match="injected"):
        migration._copy_lock_aware_identity(root, CASE_ID)

    assert not destination.exists()
    assert _tree_bytes(source) == source_before


def test_staging_validation_failure_never_creates_canonical_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "wsl_validation"
    migration, publication, source = _write_legacy_cache(root, monkeypatch)
    destination = root / CASE_ID / LOCK_AWARE_FINGERPRINT
    source_before = _tree_bytes(source)
    real_build_manifest = migration.build_manifest

    def build_invalid_manifest(run_dir, fingerprint, *, descriptions):
        manifest = real_build_manifest(
            run_dir, fingerprint, descriptions=descriptions
        )
        manifest["artifacts"][0]["sha256"] = "0" * 64
        return manifest

    monkeypatch.setattr(migration, "build_manifest", build_invalid_manifest)

    with pytest.raises(publication.PublicationError, match="manifest hash mismatch"):
        migration._copy_lock_aware_identity(root, CASE_ID)

    assert not destination.exists()
    assert _tree_bytes(source) == source_before


def test_publication_failure_never_creates_canonical_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "wsl_validation"
    migration, _, source = _write_legacy_cache(root, monkeypatch)
    destination = root / CASE_ID / LOCK_AWARE_FINGERPRINT
    source_before = _tree_bytes(source)
    monkeypatch.setattr(
        migration,
        "publish_accepted",
        _fail("injected publication failure"),
        raising=False,
    )

    with pytest.raises(OSError, match="injected publication failure"):
        migration._copy_lock_aware_identity(root, CASE_ID)

    assert not destination.exists()
    assert _tree_bytes(source) == source_before


def test_corrupted_legacy_cache_is_rejected_before_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "wsl_validation"
    migration, _, source = _write_legacy_cache(root, monkeypatch)
    (source / "field.npz").write_bytes(b"corrupted-field-bytes")
    source_before = _tree_bytes(source)
    copied = False

    def reject_copy(*_args, **_kwargs):
        nonlocal copied
        copied = True
        raise AssertionError("copy attempted before legacy cache validation")

    monkeypatch.setattr(migration.shutil, "copy2", reject_copy)

    with pytest.raises(RuntimeError, match="manifest-verified legacy"):
        migration._copy_lock_aware_identity(root, CASE_ID)

    assert not copied
    assert not (root / CASE_ID / LOCK_AWARE_FINGERPRINT).exists()
    assert _tree_bytes(source) == source_before


def test_successful_migration_prepares_hidden_sibling_then_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "wsl_validation"
    migration, publication, source = _write_legacy_cache(root, monkeypatch)
    destination = root / CASE_ID / LOCK_AWARE_FINGERPRINT
    source_before = _tree_bytes(source)
    real_build_manifest = migration.build_manifest

    def observe_staging(run_dir, fingerprint, *, descriptions):
        assert run_dir.parent == destination.parent
        assert run_dir.name.startswith(f".{LOCK_AWARE_FINGERPRINT}.migration-")
        assert not destination.exists()
        return real_build_manifest(
            run_dir, fingerprint, descriptions=descriptions
        )

    monkeypatch.setattr(migration, "build_manifest", observe_staging)

    migrated = migration._copy_lock_aware_identity(root, CASE_ID)

    assert migrated == destination
    assert publication.find_cached_result(
        root, CASE_ID, LOCK_AWARE_FINGERPRINT
    ) == destination
    assert _tree_bytes(source) == source_before
    assert not tuple(destination.parent.glob(".*.migration-*"))
    for name in ("field.npz", "mesh.msh", "plot.png", "windows_results.json"):
        assert (destination / name).read_bytes() == (source / name).read_bytes()


def test_complete_target_is_verified_and_returned_without_recopy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "wsl_validation"
    migration, _, source = _write_legacy_cache(root, monkeypatch)
    destination = migration._copy_lock_aware_identity(root, CASE_ID)
    destination_before = _tree_bytes(destination)
    source_before = _tree_bytes(source)
    monkeypatch.setattr(
        migration.shutil, "copy2", _fail("complete target must not be recopied")
    )

    existing = migration._copy_lock_aware_identity(root, CASE_ID)

    assert existing == destination
    assert _tree_bytes(destination) == destination_before
    assert _tree_bytes(source) == source_before
