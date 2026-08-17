from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest


def _import_snapshot():
    return importlib.import_module("tools.import_notes7_snapshot").import_snapshot


def _snapshot_module():
    return importlib.import_module("tools.import_notes7_snapshot")


def test_snapshot_excludes_runtime_state(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "experiments" / "environment" / ".venv").mkdir(parents=True)
    (source / "experiments" / "environment" / ".venv" / "ignored").write_text(
        "runtime", encoding="utf-8"
    )
    (source / "experiments" / "environment" / "logs").mkdir(parents=True)
    (source / "experiments" / "environment" / "logs" / "ignored.log").write_text(
        "runtime", encoding="utf-8"
    )
    (source / "experiments" / "common").mkdir(parents=True)
    (source / "experiments" / "common" / "model.py").write_text(
        "kept", encoding="utf-8"
    )
    destination = tmp_path / "destination"

    manifest = _import_snapshot()(source, destination)

    assert (
        destination / "experiments" / "common" / "model.py"
    ).read_text(encoding="utf-8") == "kept"
    assert not (destination / "experiments" / "environment" / ".venv").exists()
    assert not (destination / "experiments" / "environment" / "logs").exists()
    assert [entry["path"] for entry in manifest["entries"]] == [
        "experiments/common/model.py"
    ]


def test_snapshot_does_not_change_source_metadata(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    artifact = source / "accepted.json"
    artifact.write_text('{"status":"accepted"}', encoding="utf-8")
    before = (
        artifact.stat().st_mode,
        artifact.stat().st_mtime_ns,
        artifact.read_bytes(),
    )

    _import_snapshot()(source, tmp_path / "destination")

    after = (
        artifact.stat().st_mode,
        artifact.stat().st_mtime_ns,
        artifact.read_bytes(),
    )
    assert after == before


def test_snapshot_refuses_nonempty_destination(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "accepted.json").write_text("accepted", encoding="utf-8")
    destination = tmp_path / "destination"
    destination.mkdir()
    sentinel = destination / "keep.txt"
    sentinel.write_text("do not overwrite", encoding="utf-8")

    with pytest.raises(FileExistsError, match="not empty"):
        _import_snapshot()(source, destination)

    assert sentinel.read_text(encoding="utf-8") == "do not overwrite"


def test_snapshot_rejects_link_before_copying_any_file(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "a-good.txt").write_text("good", encoding="utf-8")
    external = tmp_path / "outside.txt"
    external.write_text("outside", encoding="utf-8")
    (source / "z-link.txt").symlink_to(external)
    destination = tmp_path / "destination"

    with pytest.raises(RuntimeError, match="source link is not allowed"):
        _import_snapshot()(source, destination)

    assert not destination.exists()


def test_dry_run_writes_nothing_and_reports_entries(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "accepted.json").write_text("accepted", encoding="utf-8")
    destination = tmp_path / "destination"
    manifest_path = tmp_path / "manifest.json"

    exit_code = _snapshot_module().main(
        [
            "--source",
            str(source),
            "--destination",
            str(destination),
            "--manifest",
            str(manifest_path),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    assert not destination.exists()
    assert not manifest_path.exists()


def test_cli_writes_verified_canonical_manifest(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "accepted.json").write_text("accepted", encoding="utf-8")
    destination = tmp_path / "destination"
    manifest_path = tmp_path / "manifest.json"

    exit_code = _snapshot_module().main(
        [
            "--source",
            str(source),
            "--destination",
            str(destination),
            "--manifest",
            str(manifest_path),
        ]
    )

    assert exit_code == 0
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["entries"][0]["path"] == "accepted.json"
    assert manifest["entries"][0]["sha256"] == (
        "070c160a6299c5438070b1aa737b14fc2992ed49579c14264884886a5876f971"
    )
    assert manifest_path.read_text(encoding="utf-8").endswith("\n")
