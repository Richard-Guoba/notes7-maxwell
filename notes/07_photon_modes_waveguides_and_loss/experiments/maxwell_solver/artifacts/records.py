"""Canonical records, fingerprints, and artifact manifests."""

from __future__ import annotations

import ast
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import stat
from typing import Any, Iterator, Mapping

from .path_safety import OwnedDirectory


_CAVITY_GENERATOR_ENTRYPOINTS = (
    "scripts/qualify_maxwell_3d.py",
)
_ANALYTIC_2D_GENERATOR_ENTRYPOINTS = (
    "scripts/qualify_maxwell_2d.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py",
)
_NOTES_ROOT = Path("notes/07_photon_modes_waveguides_and_loss")
_LOCAL_PACKAGE = "experiments"


def json_ready(value: Any) -> Any:
    """Convert supported scientific values to strict JSON-compatible objects."""
    if isinstance(value, complex):
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, Path):
        return value.as_posix()
    if is_dataclass(value):
        return json_ready(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): json_ready(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(child) for child in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("JSON numeric values must be finite")
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    to_list = getattr(value, "tolist", None)
    if callable(to_list):
        return json_ready(to_list())
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Encode a value identically across key insertion orders."""
    return json.dumps(
        json_ready(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _local_module_source(root: Path, module: str) -> Path | None:
    if module != _LOCAL_PACKAGE and not module.startswith(f"{_LOCAL_PACKAGE}."):
        return None
    relative = Path(*module.split("."))
    notes_root = root / _NOTES_ROOT
    module_file = notes_root / relative.with_suffix(".py")
    package_file = notes_root / relative / "__init__.py"
    if module_file.is_file():
        return module_file
    if package_file.is_file():
        return package_file
    return None


def _module_context(root: Path, source: Path) -> tuple[str, str] | None:
    package_root = root / _NOTES_ROOT / _LOCAL_PACKAGE
    if not source.is_relative_to(package_root):
        return None
    relative = source.relative_to(root / _NOTES_ROOT)
    relative = relative.parent if source.name == "__init__.py" else relative.with_suffix("")
    module = ".".join(relative.parts)
    package = module if source.name == "__init__.py" else module.rpartition(".")[0]
    return module, package


def _relative_import(package: str, level: int, module: str | None) -> str:
    parts = package.split(".")
    keep = len(parts) - level + 1
    if keep < 1:
        raise ValueError(f"local relative import escapes package: {package}")
    resolved = parts[:keep]
    if module:
        resolved.extend(module.split("."))
    return ".".join(resolved)


def discover_local_generator_sources(
    project_root: Path,
    *,
    entrypoints: tuple[str, ...],
) -> tuple[str, ...]:
    """Mechanically discover the complete local Python import/source closure."""
    root = Path(project_root).resolve(strict=True)
    package_root = root / _NOTES_ROOT / _LOCAL_PACKAGE
    discovered: set[Path] = set()
    pending: list[Path] = []

    def add(source: Path) -> None:
        resolved = source.resolve(strict=True)
        if resolved not in discovered:
            discovered.add(resolved)
            pending.append(resolved)

    def add_initializers(source: Path) -> None:
        if not source.is_relative_to(package_root):
            return
        current = source.parent
        while current.is_relative_to(package_root.parent):
            initializer = current / "__init__.py"
            if initializer.is_file():
                add(initializer)
            if current == package_root:
                break
            current = current.parent

    for relative in entrypoints:
        add(root / relative)
    while pending:
        source = pending.pop()
        add_initializers(source)
        context = _module_context(root, source)
        package = context[1] if context is not None else ""
        try:
            tree = ast.parse(source.read_bytes(), filename=str(source))
        except (OSError, SyntaxError) as error:
            raise ValueError(f"cannot discover generator imports in {source}") from error
        targets: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                targets.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = _relative_import(package, node.level, node.module)
                elif node.module:
                    base = node.module
                else:
                    continue
                targets.append(base)
                targets.extend(
                    f"{base}.{alias.name}"
                    for alias in node.names
                    if alias.name != "*"
                )
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and (
                    node.value == _LOCAL_PACKAGE
                    or node.value.startswith(f"{_LOCAL_PACKAGE}.")
                )
            ):
                # Include literal dynamic-import tables such as FEM driver maps.
                targets.append(node.value)
        for target in targets:
            imported = _local_module_source(root, target)
            if imported is not None:
                add(imported)

    return tuple(
        sorted(path.relative_to(root).as_posix() for path in discovered)
    )


def cavity_generator_sources(project_root: Path) -> tuple[str, ...]:
    """Discover the complete local import closure of the 3D qualifier."""
    return discover_local_generator_sources(
        project_root, entrypoints=_CAVITY_GENERATOR_ENTRYPOINTS
    )


def analytic_2d_generator_sources(project_root: Path) -> tuple[str, ...]:
    """Discover every local source boundary that can generate 2D evidence."""
    return discover_local_generator_sources(
        project_root, entrypoints=_ANALYTIC_2D_GENERATOR_ENTRYPOINTS
    )


def _scan_generator_source_identity(
    project_root: Path,
    relative_paths: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Perform one complete scan of the local cavity generator source set."""
    root = Path(project_root).resolve(strict=True)
    if relative_paths is None:
        relative_paths = cavity_generator_sources(root)
    files: list[dict[str, str]] = []
    for relative in sorted(relative_paths):
        lexical = Path(relative)
        if lexical.is_absolute() or ".." in lexical.parts:
            raise ValueError(f"generator source path must be project-relative: {relative}")
        source = root / lexical
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"generator source is not a regular file: {relative}")
        resolved = source.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError(f"generator source escaped project root: {relative}")
        files.append(
            {
                "path": lexical.as_posix(),
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            }
        )
    aggregate = hashlib.sha256(canonical_json_bytes(files)).hexdigest()
    return {
        "algorithm": "sha256",
        "aggregate_sha256": aggregate,
        "files": files,
    }


def generator_source_identity(
    project_root: Path,
    relative_paths: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Return an identity only when two consecutive complete scans agree."""
    first = _scan_generator_source_identity(project_root, relative_paths)
    second = _scan_generator_source_identity(project_root, relative_paths)
    if canonical_json_bytes(first) != canonical_json_bytes(second):
        raise RuntimeError("generator source identity is unstable across double scan")
    return first


def verify_generator_source_identity(
    project_root: Path,
    expected: Mapping[str, Any],
    *,
    relative_paths: tuple[str, ...] | None = None,
    phase: str,
) -> None:
    """Require the current stable source identity to equal an earlier snapshot."""
    current = generator_source_identity(project_root, relative_paths)
    if canonical_json_bytes(current) != canonical_json_bytes(expected):
        raise RuntimeError(f"generator source changed {phase}")


@contextmanager
def verified_generator_snapshot(
    project_root: Path,
    expected: Mapping[str, Any],
    *,
    relative_paths: tuple[str, ...] | None = None,
) -> Iterator[None]:
    """Verify the same stable source snapshot immediately around guarded work."""
    verify_generator_source_identity(
        project_root,
        expected,
        relative_paths=relative_paths,
        phase="before guarded work",
    )
    yield
    verify_generator_source_identity(
        project_root,
        expected,
        relative_paths=relative_paths,
        phase="during guarded work",
    )


def case_fingerprint(
    case: Any,
    backend_versions: Mapping[str, str],
    *,
    environment_lock_sha256: str | None = None,
    generator_source_identity: Mapping[str, Any] | None = None,
) -> str:
    """Hash every materialized case input and its execution identity."""
    materialize = getattr(case, "materialized_record", None)
    case_record = materialize() if callable(materialize) else case
    payload = {
        "case": case_record,
        "backend_versions": dict(backend_versions),
    }
    if environment_lock_sha256 is not None:
        payload["environment_lock_sha256"] = environment_lock_sha256
    if generator_source_identity is not None:
        payload["generator_source_identity"] = generator_source_identity
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def write_json_record(value: Any, path: Path) -> None:
    """Write indented strict JSON terminated by one newline."""
    encoded = json.dumps(
        json_ready(value),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )
    path.write_text(encoded + "\n", encoding="utf-8")


def _read_owned_file(directory: OwnedDirectory, name: str) -> bytes:
    """Read one unchanged regular entry relative to a retained directory fd."""
    metadata = os.stat(name, dir_fd=directory.fd, follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"artifact must be a regular file: {name}")
    flags = os.O_RDONLY | os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(name, flags, dir_fd=directory.fd)
    try:
        opened = os.fstat(descriptor)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino)
            != (metadata.st_dev, metadata.st_ino)
        ):
            raise ValueError(f"artifact changed during manifest read: {name}")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    finally:
        os.close(descriptor)


def _manifest_inventory(
    run_dir: Path | OwnedDirectory,
) -> tuple[tuple[str, bytes], ...]:
    if isinstance(run_dir, OwnedDirectory):
        if not stat.S_ISDIR(os.fstat(run_dir.fd).st_mode):
            raise ValueError(f"run directory is invalid: {run_dir.path}")
        return tuple(
            (name, _read_owned_file(run_dir, name))
            for name in sorted(os.listdir(run_dir.fd))
            if name != "manifest.json"
        )

    directory = Path(run_dir)
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f"run directory is invalid: {directory}")
    inventory: list[tuple[str, bytes]] = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if path.name == "manifest.json":
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"artifact must be a regular file: {path.name}")
        inventory.append((path.name, path.read_bytes()))
    return tuple(inventory)


def build_manifest(
    run_dir: Path | OwnedDirectory,
    fingerprint: str,
    *,
    descriptions: Mapping[str, Mapping[str, str]],
    generator_source_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Hash a flat run inventory and attach physical metadata."""
    artifacts: list[dict[str, Any]] = []
    for name, data in _manifest_inventory(run_dir):
        description = descriptions.get(name)
        if description is None:
            raise ValueError(f"missing artifact description: {name}")
        physical_meaning = description.get("physical_meaning")
        units = description.get("units")
        if not physical_meaning or not units:
            raise ValueError(f"incomplete artifact description: {name}")
        artifacts.append(
            {
                "path": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "format": Path(name).suffix.lower().lstrip(".") or "binary",
                "physical_meaning": physical_meaning,
                "units": units,
                "case_fingerprint": fingerprint,
            }
        )
    manifest = {
        "schema_version": 1,
        "case_fingerprint": fingerprint,
        "artifacts": artifacts,
    }
    if generator_source_identity is not None:
        manifest["generator_source_identity"] = json_ready(
            generator_source_identity
        )
    return manifest
