"""Deterministic experiment serialization and rollback-safe publication."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any, Iterator, Mapping, Sequence

import numpy as np

from experiments.common.paths import ASSETS_ROOT, NOTES_ROOT, require_within_notes


RESULT_SCHEMA_VERSION = 1
RESULT_STATUSES = frozenset({"accepted", "test"})
RESULT_MEMBERS = frozenset(
    {
        "schema_version",
        "experiment_id",
        "status",
        "generated_at_utc",
        "command",
        "input_parameter_file_sha256",
        "scientific_parameter_sha256",
        "versions",
        "inputs",
        "modes",
        "source",
        "projections",
        "sweeps",
        "convergence",
        "acceptance",
        "limitations",
        "artifacts",
    }
)
_ARTIFACT_SUFFIXES = frozenset({".json", ".npz", ".png", ".msh"})
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_REPARSE_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class ArtifactValidationError(ValueError):
    """Report a malformed, unsafe, or incomplete artifact inventory."""


def _has_reparse_attribute(path: Path) -> bool:
    try:
        attributes = path.stat(follow_symlinks=False).st_file_attributes
    except (AttributeError, FileNotFoundError):
        return False
    return bool(attributes & _REPARSE_ATTRIBUTE)


def _assert_not_reparse(path: Path) -> None:
    if (
        path.is_symlink()
        or getattr(path, "is_junction", lambda: False)()
        or _has_reparse_attribute(path)
    ):
        raise ValueError(f"Artifact path contains a reparse point: {path}")


def _validated_notes_path(path: Path) -> Path:
    raw = Path(path)
    if not raw.is_absolute():
        raw = Path.cwd() / raw
    raw = raw.absolute()
    notes_root = NOTES_ROOT.resolve()
    current = raw
    while True:
        _assert_not_reparse(current)
        if current == notes_root:
            break
        parent = current.parent
        if parent == current:
            break
        current = parent
    return require_within_notes(raw)


def _validated_output_path(path: Path, suffix: str) -> Path:
    output = _validated_notes_path(path)
    if output.suffix.lower() != suffix:
        raise ValueError(f"Output path must end in {suffix}: {output}")
    if not output.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {output.parent}")
    return output


def complex_json(value: complex) -> dict[str, float]:
    """Encode one finite complex scalar using the approved JSON shape."""
    scalar = complex(value)
    if not math.isfinite(scalar.real) or not math.isfinite(scalar.imag):
        raise ValueError("complex JSON values must be finite")
    return {"real": float(scalar.real), "imag": float(scalar.imag)}


def _json_ready(value: Any) -> Any:
    if isinstance(value, np.generic):
        return _json_ready(value.item())
    if isinstance(value, np.ndarray):
        return _json_ready(value.tolist())
    if isinstance(value, complex):
        return complex_json(value)
    if isinstance(value, Mapping):
        normalized = {}
        for key, member in value.items():
            if not isinstance(key, str):
                raise TypeError("JSON mapping keys must be strings")
            normalized[key] = _json_ready(member)
        return normalized
    if isinstance(value, (list, tuple)):
        return [_json_ready(member) for member in value]
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("JSON numeric values must be finite")
        return value
    raise TypeError(f"Unsupported JSON value type: {type(value).__name__}")


def canonical_scientific_parameter_hash(record: Mapping[str, Any]) -> str:
    """Hash canonical parameter JSON while excluding only top-level ``status``."""
    if not isinstance(record, Mapping):
        raise TypeError("scientific parameter record must be a mapping")
    scientific = _json_ready({key: value for key, value in record.items() if key != "status"})
    canonical = json.dumps(
        scientific,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _require_utc_timestamp(value: Any) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError("generated_at_utc must be a nonempty ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
    except ValueError as error:
        raise ValueError("generated_at_utc must be a valid ISO-8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("generated_at_utc must include the UTC offset")


def _validate_versions(value: Any) -> None:
    if not isinstance(value, Mapping) or not value:
        raise ValueError("versions must be a nonempty mapping")
    for name, version in value.items():
        if not isinstance(name, str) or not name:
            raise ValueError("version names must be nonempty strings")
        if isinstance(version, Mapping):
            _validate_versions(version)
        elif not isinstance(version, str) or not version:
            raise ValueError("dependency versions must be nonempty strings")


def _validate_result_record(
    record: Mapping[str, Any], *, require_accepted: bool = False
) -> None:
    actual = set(record)
    if actual != RESULT_MEMBERS:
        missing = sorted(RESULT_MEMBERS - actual)
        extra = sorted(actual - RESULT_MEMBERS)
        raise ValueError(f"results JSON members differ: missing={missing}, extra={extra}")
    if (
        type(record["schema_version"]) is not int
        or record["schema_version"] != RESULT_SCHEMA_VERSION
    ):
        raise ValueError(f"schema_version must be {RESULT_SCHEMA_VERSION}")
    if record["status"] not in RESULT_STATUSES:
        raise ValueError(f"result status must be one of {sorted(RESULT_STATUSES)}")
    if require_accepted and record["status"] != "accepted":
        raise ValueError("published result status must be 'accepted'")
    if not isinstance(record["experiment_id"], str) or not record["experiment_id"]:
        raise ValueError("experiment_id must be a nonempty string")
    _require_utc_timestamp(record["generated_at_utc"])
    command = record["command"]
    if isinstance(command, str):
        valid_command = bool(command)
    else:
        valid_command = (
            isinstance(command, list)
            and bool(command)
            and all(isinstance(part, str) and part for part in command)
        )
    if not valid_command:
        raise ValueError("command must be a nonempty string or list of nonempty strings")
    for name in ("input_parameter_file_sha256", "scientific_parameter_sha256"):
        if not isinstance(record[name], str) or _SHA256.fullmatch(record[name]) is None:
            raise ValueError(f"{name} must be a SHA-256 hexadecimal digest")
    _validate_versions(record["versions"])
    for name in ("inputs", "source", "sweeps", "artifacts"):
        if not isinstance(record[name], Mapping):
            raise ValueError(f"{name} must be a mapping")
    for name in ("modes", "projections", "convergence", "acceptance", "limitations"):
        if not isinstance(record[name], list):
            raise ValueError(f"{name} must be a list")


def write_results_json(record: Mapping[str, Any], output_path: Path) -> None:
    """Validate and write deterministic UTF-8 results JSON."""
    if not isinstance(record, Mapping):
        raise TypeError("results record must be a mapping")
    normalized = _json_ready(record)
    _validate_result_record(normalized)
    output = _validated_output_path(output_path, ".json")
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ) + "\n"
    output.write_text(encoded, encoding="utf-8", newline="\n")


def write_complex_npz(arrays: Mapping[str, np.ndarray], output_path: Path) -> None:
    """Write each finite array as an explicit named real/imaginary pair."""
    if not isinstance(arrays, Mapping) or not arrays:
        raise ValueError("arrays must be a nonempty mapping")
    payload: dict[str, np.ndarray] = {}
    for name, values in arrays.items():
        if (
            not isinstance(name, str)
            or not name
            or name.endswith("_real")
            or name.endswith("_imag")
        ):
            raise ValueError("array names must be nonempty and must not end in _real or _imag")
        array = np.asarray(values)
        if array.dtype.kind not in "biufc":
            raise ValueError(f"array {name!r} must be numeric")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"array {name!r} must contain only finite values")
        payload[f"{name}_real"] = np.asarray(array.real)
        payload[f"{name}_imag"] = np.asarray(array.imag)
    output = _validated_output_path(output_path, ".npz")
    np.savez(output, **payload)


def _strict_json_load(path: Path) -> Any:
    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant: {value}")

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, parse_constant=reject_constant)


def _validate_json(path: Path, *, require_accepted: bool = False) -> None:
    record = _strict_json_load(path)
    if not isinstance(record, Mapping):
        raise ValueError("results JSON must contain an object")
    normalized = _json_ready(record)
    _validate_result_record(normalized, require_accepted=require_accepted)


def _validate_npz(path: Path) -> None:
    with np.load(path, allow_pickle=False) as archive:
        names = set(archive.files)
        if not names:
            raise ValueError("NPZ archive must not be empty")
        bases: set[str] = set()
        for name in names:
            if name.endswith("_real"):
                bases.add(name[: -len("_real")])
            elif name.endswith("_imag"):
                bases.add(name[: -len("_imag")])
            else:
                raise ValueError(f"NPZ member lacks _real/_imag suffix: {name}")
        if not bases or any(
            not base or {f"{base}_real", f"{base}_imag"} - names for base in bases
        ):
            raise ValueError("NPZ archive must contain complete named real/imaginary pairs")
        for base in bases:
            real = archive[f"{base}_real"]
            imaginary = archive[f"{base}_imag"]
            if real.shape != imaginary.shape:
                raise ValueError(f"NPZ pair {base!r} has mismatched shapes")
            if real.dtype.kind not in "biufc" or imaginary.dtype.kind not in "biufc":
                raise ValueError(f"NPZ pair {base!r} must be numeric")
            if not np.all(np.isfinite(real)) or not np.all(np.isfinite(imaginary)):
                raise ValueError(f"NPZ pair {base!r} must be finite")


def _validate_png(path: Path) -> None:
    from PIL import Image

    with Image.open(path) as image:
        image.verify()
    with Image.open(path) as image:
        image.load()
        if image.format != "PNG" or image.width <= 0 or image.height <= 0:
            raise ValueError("PNG must have nonzero dimensions")
        description = image.info.get("Description")
        if not isinstance(description, str) or not description:
            raise ValueError("PNG must contain nonempty Description metadata")


def _validate_msh(path: Path) -> None:
    from contextlib import redirect_stderr, redirect_stdout
    import io
    import meshio

    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            mesh = meshio.read(path)
    except SystemExit as error:
        raise ValueError("meshio could not reopen the MSH file") from error
    if len(mesh.points) == 0 or not mesh.cells or not any(len(block.data) for block in mesh.cells):
        raise ValueError("MSH must contain points and cells")
    if not np.all(np.isfinite(mesh.points)):
        raise ValueError("MSH points must be finite")


def _validated_required_names(required_names: Sequence[str]) -> tuple[str, ...]:
    names = tuple(required_names)
    if not names:
        raise ValueError("required_names must not be empty")
    if len(set(names)) != len(names):
        raise ValueError("required_names must be unique")
    for name in names:
        candidate = Path(name)
        if (
            not isinstance(name, str)
            or not name
            or candidate.name != name
            or candidate.is_absolute()
            or name in {".", ".."}
            or candidate.suffix.lower() not in _ARTIFACT_SUFFIXES
        ):
            raise ValueError(f"invalid required artifact name: {name!r}")
    return names


def validate_artifact_inventory(
    directory: Path,
    required_names: Sequence[str],
    *,
    _require_accepted: bool = False,
) -> None:
    """Require the exact named material artifacts and reopen every real format."""
    root = _validated_notes_path(directory)
    if not root.is_dir():
        raise ArtifactValidationError(f"Artifact directory does not exist: {root}")
    require_accepted = (
        _require_accepted or root.is_relative_to(ASSETS_ROOT.resolve())
    )
    names = _validated_required_names(required_names)
    required = set(names)
    unexpected_artifacts = []
    for entry in root.iterdir():
        _assert_not_reparse(entry)
        if entry.is_file() and entry.suffix.lower() in _ARTIFACT_SUFFIXES and entry.name not in required:
            unexpected_artifacts.append(entry.name)
    if unexpected_artifacts:
        raise ArtifactValidationError(
            f"Unexpected material artifacts: {sorted(unexpected_artifacts)}"
        )

    validators = {
        ".npz": _validate_npz,
        ".png": _validate_png,
        ".msh": _validate_msh,
    }
    for name in names:
        artifact = _validated_notes_path(root / name)
        if not artifact.is_file():
            raise ArtifactValidationError(f"Missing required artifact: {name}")
        if artifact.stat().st_size == 0:
            raise ArtifactValidationError(f"Required artifact is zero bytes: {name}")
        try:
            if artifact.suffix.lower() == ".json":
                _validate_json(artifact, require_accepted=require_accepted)
            else:
                validators[artifact.suffix.lower()](artifact)
        except ArtifactValidationError:
            raise
        except Exception as error:
            raise ArtifactValidationError(f"Invalid {artifact.suffix} artifact {name}: {error}") from error


def _validated_internal_directory(directory: Path, target: Path, prefix: str) -> Path:
    validated = _validated_notes_path(directory)
    if validated.parent != target or not validated.name.startswith(prefix):
        raise RuntimeError(f"Refusing cleanup outside validated {prefix} directory: {validated}")
    _assert_not_reparse(validated)
    return validated


def _remove_flat_internal_directory(directory: Path, target: Path, prefix: str) -> None:
    internal = _validated_internal_directory(directory, target, prefix)
    if not internal.exists():
        return
    entries = sorted(internal.iterdir(), key=lambda entry: entry.name)
    for entry in entries:
        _assert_not_reparse(entry)
        if not entry.is_file():
            raise RuntimeError(f"Refusing to traverse non-file staging entry: {entry}")
    for entry in entries:
        entry.unlink()
    internal.rmdir()


def _rollback_publication(
    *,
    target: Path,
    staging: Path,
    backup: Path | None,
    promoted: Sequence[str],
    backed_up: Sequence[str],
) -> tuple[str, ...]:
    failures: list[str] = []
    for name in reversed(tuple(promoted)):
        try:
            published = _validated_notes_path(target / name)
            staged = _validated_notes_path(staging / name)
            if published.exists():
                _assert_not_reparse(published)
                os.replace(published, staged)
        except BaseException as error:
            failures.append(
                f"return promoted {name!r} to staging: "
                f"{type(error).__name__}: {error}"
            )
    if backup is not None:
        pending = list(reversed(tuple(backed_up)))
        for attempt in (1, 2):
            still_pending = []
            for name in pending:
                try:
                    saved = _validated_notes_path(backup / name)
                    destination = _validated_notes_path(target / name)
                    if not saved.exists():
                        raise FileNotFoundError(f"backup entry disappeared: {saved}")
                    _assert_not_reparse(saved)
                    os.replace(saved, destination)
                except BaseException as error:
                    failures.append(
                        f"restore backup {name!r} attempt {attempt}: "
                        f"{type(error).__name__}: {error}"
                    )
                    still_pending.append(name)
            pending = still_pending
            if not pending:
                break
    return tuple(failures)


def _directory_has_entries(directory: Path) -> bool:
    internal = _validated_notes_path(directory)
    _assert_not_reparse(internal)
    return next(internal.iterdir(), None) is not None


@contextmanager
def staged_publication(
    target_dir: Path, required_names: Sequence[str]
) -> Iterator[Path]:
    """Publish a verified flat inventory and restore prior bytes on failure."""
    target = _validated_notes_path(target_dir)
    if not target.is_dir():
        raise ValueError(f"Publication target does not exist: {target}")
    names = _validated_required_names(required_names)
    require_accepted = target.is_relative_to(ASSETS_ROOT.resolve())
    staging = _validated_notes_path(Path(tempfile.mkdtemp(dir=target, prefix=".staging-")))
    backup: Path | None = None
    backed_up: list[str] = []
    promoted: list[str] = []
    committed = False
    try:
        yield staging
        validate_artifact_inventory(
            staging, names, _require_accepted=require_accepted
        )
        for name in names:
            destination = _validated_notes_path(target / name)
            if destination.exists():
                _assert_not_reparse(destination)
                if not destination.is_file():
                    raise ArtifactValidationError(
                        f"Existing artifact destination is not a file: {destination}"
                    )
        backup = _validated_notes_path(Path(tempfile.mkdtemp(dir=target, prefix=".backup-")))
        for name in names:
            existing = target / name
            if existing.exists():
                os.replace(existing, backup / name)
                backed_up.append(name)
        for name in names:
            os.replace(staging / name, target / name)
            promoted.append(name)
        validate_artifact_inventory(
            target, names, _require_accepted=require_accepted
        )
        committed = True
    except BaseException as primary_error:
        recovery_failures: list[str] = []
        if not committed:
            try:
                recovery_failures.extend(
                    _rollback_publication(
                        target=target,
                        staging=staging,
                        backup=backup,
                        promoted=promoted,
                        backed_up=backed_up,
                    )
                )
            except BaseException as error:
                recovery_failures.append(
                    "rollback orchestration: "
                    f"{type(error).__name__}: {error}"
                )
        if staging.exists():
            try:
                _remove_flat_internal_directory(staging, target, ".staging-")
            except BaseException as error:
                recovery_failures.append(
                    f"clean staging {staging}: {type(error).__name__}: {error}"
                )
        if backup is not None and backup.exists():
            try:
                backup_has_entries = _directory_has_entries(backup)
            except BaseException as error:
                backup_has_entries = True
                recovery_failures.append(
                    f"inspect backup {backup}: {type(error).__name__}: {error}"
                )
            if backup_has_entries:
                recovery_failures.append(
                    f"recovery backup preserved at {backup}"
                )
            else:
                try:
                    _remove_flat_internal_directory(backup, target, ".backup-")
                except BaseException as error:
                    recovery_failures.append(
                        f"remove empty backup {backup}: {type(error).__name__}: {error}"
                    )
        if recovery_failures:
            primary_error.add_note(
                "Publication recovery encountered additional failures:\n- "
                + "\n- ".join(recovery_failures)
            )
        raise
    else:
        _remove_flat_internal_directory(staging, target, ".staging-")
        if backup is not None:
            _remove_flat_internal_directory(backup, target, ".backup-")
