"""Create a frozen, provenance-recorded copy of the Windows Notes 7 tree."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import stat
from typing import Any, Sequence


EXCLUDED_PARTS = frozenset(
    {".venv", "__pycache__", ".pytest_cache", ".tmp", "tmp", "_temporary"}
)


@dataclass(frozen=True)
class _ScannedFile:
    relative: Path
    data: bytes
    source_mode: int


def included(relative: Path) -> bool:
    """Return whether a source-relative path belongs in the frozen snapshot."""
    if any(
        part in EXCLUDED_PARTS or part.startswith("task9-2a-")
        for part in relative.parts
    ):
        return False
    return relative.parts[:3] != ("experiments", "environment", "logs")


def _scan(source: Path) -> tuple[dict[str, Any], tuple[_ScannedFile, ...]]:
    source = source.resolve(strict=True)
    entries: list[dict[str, Any]] = []
    scanned: list[_ScannedFile] = []

    for item in sorted(
        source.rglob("*"), key=lambda path: path.relative_to(source).as_posix()
    ):
        relative = item.relative_to(source)
        if not included(relative):
            continue
        if item.is_symlink():
            raise RuntimeError(f"source link is not allowed: {relative.as_posix()}")
        if not item.is_file():
            continue
        data = item.read_bytes()
        source_mode = stat.S_IMODE(item.stat().st_mode)
        scanned.append(
            _ScannedFile(relative=relative, data=data, source_mode=source_mode)
        )
        entries.append(
            {
                "path": relative.as_posix(),
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "source_mode": source_mode,
            }
        )

    manifest = {
        "schema_version": 1,
        "source_root": str(source),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "exclusions": sorted(EXCLUDED_PARTS),
        "entries": entries,
    }
    return manifest, tuple(scanned)


def scan_snapshot(source: Path) -> dict[str, Any]:
    """Read and hash every included source file without writing anything."""
    manifest, _ = _scan(source)
    return manifest


def import_snapshot(source: Path, destination: Path) -> dict[str, Any]:
    """Copy included regular files without changing any source metadata."""
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"snapshot destination is not empty: {destination}")

    manifest, scanned = _scan(source)
    for item in scanned:
        target = destination / item.relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(item.data)

    verify_snapshot(destination, manifest)
    return manifest


def verify_snapshot(destination: Path, manifest: dict[str, Any]) -> None:
    """Verify copied bytes against a source manifest."""
    for entry in manifest["entries"]:
        path = destination / entry["path"]
        data = path.read_bytes()
        if len(data) != entry["size"]:
            raise RuntimeError(f"snapshot size mismatch: {entry['path']}")
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise RuntimeError(f"snapshot hash mismatch: {entry['path']}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.dry_run:
        manifest = scan_snapshot(args.source)
        print(f"dry-run: {len(manifest['entries'])} files")
        return 0

    if args.manifest.exists():
        raise FileExistsError(f"manifest already exists: {args.manifest}")
    manifest = import_snapshot(args.source, args.destination)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
