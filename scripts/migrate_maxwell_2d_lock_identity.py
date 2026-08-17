#!/usr/bin/env python3
"""Copy accepted 2D evidence to lock-aware immutable identities.

This migration intentionally retains legacy accepted directories.  It rewrites
only case-fingerprint provenance and the manifests that attest to it; sampled
fields, meshes, frozen driver output, and rendered images are copied byte for
byte and checked before the new identity is made available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.maxwell_solver.artifacts.records import (  # noqa: E402
    build_manifest,
    case_fingerprint,
    write_json_record,
)
from experiments.maxwell_solver.artifacts.publication import (  # noqa: E402
    find_cached_result,
    publish_accepted,
)
from experiments.maxwell_solver.schema import load_case  # noqa: E402
from scripts.qualify_maxwell_2d import (  # noqa: E402
    _CASES,
    _current_backend_versions,
    _current_environment_lock_sha256,
)


_NUMERICAL_SUFFIXES = frozenset({".msh", ".npz", ".png"})


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _legacy_directory(root: Path, case_id: str, fingerprint: str) -> Path:
    directories = [
        path
        for path in (root / case_id).iterdir()
        if path.is_dir() and not path.is_symlink() and path.name != fingerprint
    ]
    if len(directories) != 1:
        raise RuntimeError(
            f"{case_id} requires exactly one legacy accepted directory; "
            f"found {[path.name for path in directories]}"
        )
    return directories[0]


def _copy_lock_aware_identity(root: Path, case_id: str) -> Path:
    declaration = _CASES[case_id]
    case = load_case(declaration["case"])
    versions = _current_backend_versions(case_id)
    lock_sha256 = _current_environment_lock_sha256()
    fingerprint = case_fingerprint(
        case, versions, environment_lock_sha256=lock_sha256
    )
    destination = root / case_id / fingerprint
    cached = find_cached_result(root, case_id, fingerprint)
    if cached == destination:
        return cached
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"lock-aware destination already exists: {destination}")
    source = _legacy_directory(root, case_id, fingerprint)
    if find_cached_result(root, case_id, source.name) != source:
        raise RuntimeError(f"manifest-verified legacy cache is required: {source}")
    source_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    descriptions = {
        item["path"]: {
            "physical_meaning": item["physical_meaning"],
            "units": item["units"],
        }
        for item in source_manifest["artifacts"]
    }

    with tempfile.TemporaryDirectory(
        prefix=f".{fingerprint}.migration-", dir=destination.parent
    ) as staging_name:
        staging = Path(staging_name)
        for path in sorted(source.iterdir(), key=lambda item: item.name):
            if path.is_symlink() or not path.is_file():
                raise RuntimeError(f"legacy artifact is not a regular file: {path}")
            if path.name != "manifest.json":
                shutil.copy2(path, staging / path.name)

        for name in ("regression.json", "result.json"):
            path = staging / name
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("case_fingerprint") != source.name:
                raise RuntimeError(f"legacy {name} does not attest to its directory")
            record["case_fingerprint"] = fingerprint
            if name == "regression.json":
                record["artifact_directory"] = (
                    Path(case_id) / fingerprint
                ).as_posix()
            write_json_record(record, path)

        log_path = staging / "solver.log"
        log = log_path.read_text(encoding="utf-8")
        if log.count(source.name) != 1:
            raise RuntimeError("legacy solver.log must contain exactly one fingerprint")
        log_path.write_text(log.replace(source.name, fingerprint), encoding="utf-8")
        write_json_record(
            build_manifest(staging, fingerprint, descriptions=descriptions),
            staging / "manifest.json",
        )

        for source_path in source.iterdir():
            if (
                source_path.suffix not in _NUMERICAL_SUFFIXES
                and not source_path.name.endswith("_results.json")
            ):
                continue
            copied = staging / source_path.name
            if _sha256(source_path) != _sha256(copied):
                raise RuntimeError(
                    f"non-provenance artifact changed: {source_path.name}"
                )
        return publish_accepted(staging, root, case_id, fingerprint)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=PROJECT_ROOT / "assets" / "experiments" / "wsl_validation",
    )
    arguments = parser.parse_args(argv)
    root = arguments.output_root.resolve(strict=True)
    for case_id in _CASES:
        print(_copy_lock_aware_identity(root, case_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
