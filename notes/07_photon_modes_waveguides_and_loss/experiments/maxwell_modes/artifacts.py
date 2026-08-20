"""Immutable, content-addressed mode-solve artifact publication."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from typing import Any, Mapping

import numpy as np

from .schema import ModeCase


def _json_bytes(record: Any) -> bytes:
    return (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def case_fingerprint(case: ModeCase) -> str:
    canonical = json.dumps(case.materialized_record(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def publish_run(
    case: ModeCase,
    *,
    output_root: Path,
    result: Mapping[str, Any],
    fields: Mapping[str, np.ndarray],
    environment: Mapping[str, Any],
    solver_log: str,
    extra_files: Mapping[str, Path] | None = None,
) -> Path:
    fingerprint = case_fingerprint(case)
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    run = root / fingerprint
    if run.exists():
        raise FileExistsError(f"artifact run already exists: {run}")
    run.mkdir()
    (run / "input.json").write_bytes(_json_bytes(case.materialized_record()))
    (run / "environment.json").write_bytes(_json_bytes(dict(environment)))
    (run / "result.json").write_bytes(_json_bytes(dict(result)))
    (run / "solver.log").write_text(solver_log, encoding="utf-8")
    np.savez_compressed(run / "fields.npz", **fields)
    for name, source in (extra_files or {}).items():
        if Path(name).name != name or name in {"manifest.json", "input.json", "result.json"}:
            raise ValueError(f"unsafe or reserved artifact name: {name!r}")
        shutil.copy2(Path(source), run / name)
    inventory = {}
    for path in sorted(run.iterdir(), key=lambda item: item.name):
        inventory[path.name] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        }
    manifest = {
        "schema_version": 1,
        "case_id": case.case_id,
        "fingerprint": fingerprint,
        "files": inventory,
    }
    (run / "manifest.json").write_bytes(_json_bytes(manifest))
    return run
