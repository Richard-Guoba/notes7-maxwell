"""Canonical S1 evidence encodings and authenticated reference primitives.

This module deliberately contains no campaign orchestration.  It is part of the
three-file runtime identity shared by campaign, analysis, and reporting stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
import hashlib
from itertools import permutations
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from types import MappingProxyType
from typing import Mapping, Sequence
import zipfile

import numpy as np
from scipy import linalg as scipy_linalg
from scipy.interpolate import RegularGridInterpolator
from scipy.optimize import linear_sum_assignment
from shapely import intersects_xy
from shapely.ops import unary_union

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.geometry import build_regions
from experiments.maxwell_modes.schema import validate_case
from scripts.progressive_s1_contract import InvocationSpec, adaptive_spec, planned_input_contract


FILE_REF_KEYS = frozenset({"relative_path", "bytes", "sha256"})
SOURCE_REF_KEYS = frozenset({"base_role", "path", "bytes", "sha256", "source_commit"})
ARRAY_REF_KEYS = frozenset({"file", "dtype", "shape"})
SOURCE_ROLES = frozenset({"implementation-worktree", "project-root", "results-root"})
FIXED_RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
_FINISH_EVENT_REF_RE = re.compile(
    r"ledger/events/s1e-(?P<ordinal>[0-9]+)-finish-[0-9a-f]{64}\.json\Z"
)
_REPOSITORY_BLOB_CACHE: dict[tuple[Path, str, PurePosixPath], bytes] = {}

_BUNDLE_FILES = frozenset(
    {
        "input.json",
        "environment.json",
        "mesh.msh",
        "fields.npz",
        "result.json",
        "solver.log",
        "manifest.json",
    }
)
_PAYLOAD_FILES = _BUNDLE_FILES - {"manifest.json"}
_MANIFEST_KEYS = frozenset({"schema_version", "case_id", "fingerprint", "files"})
_MANIFEST_FILE_KEYS = frozenset({"sha256", "bytes"})
_PRODUCER_ENVIRONMENT_KEYS = frozenset({"python", "platform", "packages", "backend"})
_PRODUCER_PACKAGE_VERSIONS = {
    "femwell": "0.1.12",
    "scikit-fem": "12.0.2",
    "gmsh": "4.15.2",
    "meshio": "5.3.5",
    "numpy": "2.5.2",
    "shapely": "2.1.2",
}
_PRODUCER_BACKEND = "FEMWELL full-vector cross-section eigenmode solve"
_INPUT_KEYS = frozenset(
    {
        "schema_version",
        "case_id",
        "geometry",
        "materials",
        "wavelength",
        "solver",
        "outputs",
        "reference",
        "terminology",
    }
)
_SOLVER_KEYS = frozenset(
    {
        "backend",
        "profile",
        "mode_count",
        "mesh_order",
        "mesh_size",
        "cladding_mesh_size",
        "domain_width",
        "domain_height",
        "effective_index_guess",
        "field_grid_points",
    }
)
_RESULT_KEYS = frozenset(
    {
        "schema_version",
        "case_id",
        "status",
        "backend",
        "wavelength_um",
        "mesh",
        "modes",
        "capability_limitations",
    }
)
_MESH_KEYS = frozenset({"triangle_count", "material_cells", "bounds_um"})
_MODE_KEYS = frozenset(
    {
        "mode_index",
        "effective_index",
        "effective_index_imaginary",
        "propagation_constant_per_um",
        "propagation_constant_imaginary_per_um",
        "confinement_factor",
        "effective_area_um2",
        "polarization_fraction_te",
        "polarization_label",
        "bound",
        "power_w",
        "power_error",
        "eigenpair_residual",
        "terminology",
    }
)
_FIELD_COMPONENTS = (
    ("Ex", "Ex_v_per_m"),
    ("Ey", "Ey_v_per_m"),
    ("Ez", "Ez_v_per_m"),
    ("Hx", "Hx_a_per_m"),
    ("Hy", "Hy_a_per_m"),
    ("Hz", "Hz_a_per_m"),
)


@dataclass(frozen=True)
class ModeEvidence:
    raw_mode_index: int
    n_eff: complex
    beta_per_um: complex
    bound: bool
    effective_area_um2: float
    confinement: float
    te_fraction: float
    power_w: float
    power_error: float
    eigenpair_residual: float


@dataclass(frozen=True)
class BundleEvidence:
    case_id: str
    level_id: str
    bundle_path: Path
    case_fingerprint: str
    manifest_sha256: str
    input_record: Mapping[str, object]
    environment_record: Mapping[str, object]
    producer_status: str
    modes: Sequence[ModeEvidence]
    x_um: np.ndarray
    y_um: np.ndarray
    fields: Mapping[tuple[int, str], np.ndarray]
    bundle_status: str
    reason_codes: Sequence[str]
    manifest_files: Mapping[str, Mapping[str, object]] = field(
        default_factory=lambda: MappingProxyType({})
    )


@dataclass(frozen=True)
class GateRecord:
    case_id: str
    track_id: str
    comparison_kind: str
    left_level: str
    right_level: str
    metric: str
    observed: float | None
    operator: str
    threshold: float
    passed: bool
    reason_code: str


@dataclass(frozen=True)
class CommonFailureEvidence:
    case_id: str
    common_failure_key: str
    triggering_reason_codes: Sequence[str]
    source_refs: Sequence[Mapping[str, object]]


def canonical_json_bytes(value: object) -> bytes:
    """Return the sole JSON encoding used for S1 identities."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite JSON number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def encode_complex(value: complex) -> dict[str, float]:
    """Encode one finite complex scalar using the exact canonical key set."""
    number = complex(value)
    real = _finite_number(number.real, "complex.real")
    imag = _finite_number(number.imag, "complex.imag")
    return {"real": real, "imag": imag}


def decode_complex(record: object) -> complex:
    """Validate and decode a canonical complex scalar."""
    if not isinstance(record, Mapping) or set(record) != {"real", "imag"}:
        raise ValueError("complex scalar must have exact keys real,imag")
    return complex(
        _finite_number(record["real"], "complex.real"),
        _finite_number(record["imag"], "complex.imag"),
    )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked_relative_path(value: object) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("relative_path must be a non-empty POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("relative_path must not be absolute or contain dot components")
    if path.as_posix() != value:
        raise ValueError("relative_path is not canonical POSIX form")
    return path


def _reject_symlink_components(base: Path, relative: PurePosixPath) -> Path:
    current = base
    for component in relative.parts:
        current = current / component
        if current.is_symlink():
            raise ValueError(f"reference contains symlink component: {current}")
    return current


def _checked_base(base: Path) -> Path:
    base_path = Path(base)
    if base_path.is_symlink():
        raise ValueError(f"reference base is a symlink: {base_path}")
    return base_path.resolve(strict=True)


def _validate_size_hash(record: Mapping[str, object], data: bytes) -> None:
    size = record["bytes"]
    digest = record["sha256"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("reference bytes must be a non-negative integer")
    if not isinstance(digest, str) or _SHA256_RE.fullmatch(digest) is None:
        raise ValueError("reference sha256 must be 64 lowercase hexadecimal characters")
    if len(data) != size:
        raise ValueError(f"reference bytes mismatch: expected {size}, observed {len(data)}")
    observed = _sha256(data)
    if observed != digest:
        raise ValueError(f"reference sha256 mismatch: expected {digest}, observed {observed}")


def file_ref(campaign_root: Path, path: Path) -> dict[str, object]:
    """Create a FileRef for a regular, non-symlink file inside campaign_root."""
    root = _checked_base(Path(campaign_root))
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        lexical_relative = candidate.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef target is outside campaign root") from error
    relative = _checked_relative_path(lexical_relative.as_posix())
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef target resolves outside campaign root") from error
    if not resolved.is_file():
        raise ValueError("FileRef target must be a regular file")
    data = resolved.read_bytes()
    return {"relative_path": relative.as_posix(), "bytes": len(data), "sha256": _sha256(data)}


def validate_file_ref(campaign_root: Path, record: object) -> Path:
    """Authenticate an exact FileRef and return its checked path."""
    if not isinstance(record, Mapping) or set(record) != FILE_REF_KEYS:
        raise ValueError("FileRef has an unknown or missing key")
    root = _checked_base(Path(campaign_root))
    relative = _checked_relative_path(record["relative_path"])
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("FileRef resolves outside campaign root") from error
    if not resolved.is_file():
        raise ValueError("FileRef target must be a regular file")
    _validate_size_hash(record, resolved.read_bytes())
    return resolved


def _git_bytes(base: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", "--no-replace-objects", "-C", str(base), *arguments],
        check=False,
        capture_output=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"repository SourceRef Git lookup failed: {message}")
    return completed.stdout


def _repository_blob_at_commit(
    base: Path, commit: str, relative: PurePosixPath
) -> bytes:
    base = _checked_base(base)
    relative = _checked_relative_path(relative.as_posix())
    if _COMMIT_RE.fullmatch(commit) is None:
        raise ValueError("repository SourceRef requires a 40-hex commit")
    cache_key = (base, commit, relative)
    cached = _REPOSITORY_BLOB_CACHE.get(cache_key)
    if cached is not None:
        return cached
    top = Path(
        _git_bytes(base, "rev-parse", "--show-toplevel")
        .decode("utf-8", errors="strict")
        .strip()
    ).resolve(strict=True)
    if top != base:
        raise ValueError("repository SourceRef base is not the Git worktree root")
    if _git_bytes(base, "cat-file", "-t", commit) != b"commit\n":
        raise ValueError("repository SourceRef object is not a commit")
    listing = _git_bytes(base, "ls-tree", "-z", commit, "--", relative.as_posix())
    records = [record for record in listing.split(b"\0") if record]
    if len(records) != 1 or b"\t" not in records[0]:
        raise ValueError("repository SourceRef path has no exact tree entry")
    identity, raw_path = records[0].split(b"\t", 1)
    fields = identity.split(b" ")
    if len(fields) != 3 or raw_path != os.fsencode(relative.as_posix()):
        raise ValueError("repository SourceRef path has no exact tree entry")
    mode, kind, object_id = fields
    if mode not in {b"100644", b"100755"} or kind != b"blob" or not re.fullmatch(
        rb"[0-9a-f]{40}|[0-9a-f]{64}", object_id
    ):
        raise ValueError("repository SourceRef tree entry is not an ordinary blob")
    blob = _git_bytes(base, "cat-file", "blob", object_id.decode("ascii"))
    _REPOSITORY_BLOB_CACHE[cache_key] = blob
    return blob


def source_ref(
    base_role: str,
    base: Path,
    path: Path,
    source_commit: str | None,
) -> dict[str, object]:
    """Create a role-separated SourceRef for an external immutable source."""
    if base_role not in SOURCE_ROLES:
        raise ValueError(f"unknown SourceRef base_role: {base_role!r}")
    root = _checked_base(Path(base))
    if base_role == "results-root" and root != _checked_base(FIXED_RESULTS_ROOT):
        raise ValueError("results-root base does not match the fixed results root")
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        lexical_relative = candidate.relative_to(root)
    except ValueError as error:
        raise ValueError("SourceRef target is outside its recorded base") from error
    relative = _checked_relative_path(lexical_relative.as_posix())
    checked = _reject_symlink_components(root, relative)
    resolved = checked.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError("SourceRef target resolves outside its recorded base") from error
    if not resolved.is_file():
        raise ValueError("SourceRef target must be a regular file")
    if base_role == "results-root":
        if source_commit is not None:
            raise ValueError("results-root SourceRef source_commit must be null")
        stored_path = str(resolved)
    else:
        if not isinstance(source_commit, str) or _COMMIT_RE.fullmatch(source_commit) is None:
            raise ValueError("repository SourceRef source_commit must be 40 lowercase hex")
        stored_path = relative.as_posix()
    data = resolved.read_bytes()
    if base_role != "results-root":
        blob = _repository_blob_at_commit(root, source_commit, relative)
        if data != blob:
            raise ValueError("repository SourceRef working tree bytes differ from recorded commit")
    return {
        "base_role": base_role,
        "path": stored_path,
        "bytes": len(data),
        "sha256": _sha256(data),
        "source_commit": source_commit,
    }


def validate_source_ref(record: object, bases: Mapping[str, Path]) -> Path | None:
    """Authenticate a SourceRef against the three explicitly recorded bases."""
    if not isinstance(record, Mapping) or set(record) != SOURCE_REF_KEYS:
        raise ValueError("SourceRef has an unknown or missing key")
    role = record["base_role"]
    if not isinstance(role, str) or role not in SOURCE_ROLES or set(bases) != SOURCE_ROLES:
        raise ValueError("SourceRef base roles do not match the closed vocabulary")
    root = _checked_base(Path(bases[role]))
    stored = record["path"]
    commit = record["source_commit"]
    if role == "results-root":
        fixed_results_root = _checked_base(FIXED_RESULTS_ROOT)
        if root != fixed_results_root:
            raise ValueError("results-root base does not match the fixed results root")
        if not isinstance(stored, str) or not Path(stored).is_absolute() or commit is not None:
            raise ValueError("results-root SourceRef requires an absolute path and null commit")
        candidate = Path(stored)
        try:
            lexical = candidate.relative_to(root)
        except ValueError as error:
            raise ValueError("results-root SourceRef is outside the fixed results root") from error
        relative = _checked_relative_path(lexical.as_posix())
        checked = _reject_symlink_components(root, relative)
        resolved = checked.resolve(strict=True)
        try:
            resolved.relative_to(root)
        except ValueError as error:
            raise ValueError("SourceRef resolves outside its recorded base") from error
        if resolved != candidate.resolve(strict=True) or not resolved.is_file():
            raise ValueError("SourceRef target must be one regular file")
        _validate_size_hash(record, resolved.read_bytes())
        return resolved
    relative = _checked_relative_path(stored)
    if not isinstance(commit, str) or _COMMIT_RE.fullmatch(commit) is None:
        raise ValueError("repository SourceRef requires a 40-hex commit")
    blob = _repository_blob_at_commit(root, commit, relative)
    _validate_size_hash(record, blob)
    return None


def file_ref_from_bytes(relative_path: str, data: bytes) -> dict[str, object]:
    """Build a FileRef for bytes staged at a known final campaign-relative path."""
    relative = _checked_relative_path(relative_path)
    return {"relative_path": relative.as_posix(), "bytes": len(data), "sha256": _sha256(data)}


def _encode_array_ref(
    root: Path,
    value: object,
    *,
    allow_nonfinite: bool,
) -> dict[str, object]:
    array = np.asarray(value)
    dtype = "<c16" if np.iscomplexobj(array) else "<f8"
    canonical = np.ascontiguousarray(array, dtype=np.dtype(dtype))
    if not allow_nonfinite and not np.all(np.isfinite(canonical)):
        raise ValueError("canonical array must contain only finite values")
    stream = BytesIO()
    np.save(stream, canonical, allow_pickle=False)
    data = stream.getvalue()
    digest = _sha256(data)
    evidence_root = Path(root)
    evidence_root.mkdir(parents=True, exist_ok=True)
    arrays = evidence_root / "arrays"
    arrays.mkdir(exist_ok=True)
    target = arrays / f"{digest}.npy"
    if target.exists():
        if target.is_symlink() or target.read_bytes() != data:
            raise ValueError("content-addressed array target already exists with different bytes")
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(target, flags, 0o644)
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            os.close(descriptor)
    return {"file": file_ref(evidence_root, target), "dtype": dtype, "shape": list(canonical.shape)}


def encode_array_ref(root: Path, value: object) -> dict[str, object]:
    """Publish a finite numeric array as content-addressed canonical NPY bytes."""
    return _encode_array_ref(root, value, allow_nonfinite=False)


def encode_raw_diagnostic_array_ref(root: Path, value: object) -> dict[str, object]:
    """Publish exact raw diagnostic bytes, including non-finite numeric payloads."""
    return _encode_array_ref(root, value, allow_nonfinite=True)


def _decode_array_ref(
    root: Path,
    record: object,
    *,
    allow_nonfinite: bool,
) -> np.ndarray:
    if not isinstance(record, Mapping) or set(record) != ARRAY_REF_KEYS:
        raise ValueError("ArrayRef has an unknown or missing key")
    dtype = record["dtype"]
    shape = record["shape"]
    if dtype not in {"<c16", "<f8"}:
        raise ValueError("ArrayRef dtype must be <c16 or <f8")
    if not isinstance(shape, list) or any(
        isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in shape
    ):
        raise ValueError("ArrayRef shape must be a list of non-negative integers")
    path = validate_file_ref(Path(root), record["file"])
    try:
        array = np.load(path, allow_pickle=False)
    except Exception as error:
        raise ValueError("ArrayRef file is not a valid non-pickle NPY array") from error
    if array.dtype.str != dtype or list(array.shape) != shape or not array.flags.c_contiguous:
        raise ValueError("ArrayRef dtype, shape, or contiguity does not match its payload")
    if not allow_nonfinite and not np.all(np.isfinite(array)):
        raise ValueError("ArrayRef payload contains a non-finite value")
    return array


def decode_array_ref(root: Path, record: object) -> np.ndarray:
    """Authenticate and decode a finite ArrayRef without pickle or implicit casting."""
    return _decode_array_ref(root, record, allow_nonfinite=False)


def decode_raw_diagnostic_array_ref(root: Path, record: object) -> np.ndarray:
    """Authenticate an exact raw diagnostic ArrayRef, retaining non-finite bytes."""
    return _decode_array_ref(root, record, allow_nonfinite=True)


# Explicit aliases make the encoding vocabulary discoverable to later stages.
encode_complex_scalar = encode_complex
decode_complex_scalar = decode_complex
write_array_ref = encode_array_ref
read_array_ref = decode_array_ref


def _reject_json_constant(value: str) -> object:
    raise ValueError(f"non-finite JSON constant is forbidden: {value}")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key is forbidden: {key}")
        result[key] = value
    return result


def _load_json_object(path: Path, label: str) -> dict[str, object]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=_reject_json_constant,
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"{label} is not strict finite JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _require_exact_keys(record: object, keys: frozenset[str], label: str) -> Mapping[str, object]:
    if not isinstance(record, Mapping) or set(record) != keys:
        raise ValueError(f"{label} has an unknown or missing key")
    return record


def _positive_integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value


def _deep_freeze(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_deep_freeze(item) for item in value)
    return value


def _deep_thaw(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _deep_thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_deep_thaw(item) for item in value]
    return value


def _immutable_array(value: np.ndarray) -> np.ndarray:
    contiguous = np.ascontiguousarray(value)
    immutable_bytes = contiguous.tobytes(order="C")
    return np.frombuffer(immutable_bytes, dtype=contiguous.dtype).reshape(contiguous.shape)


def _validate_expected_producer_environment(expected: Mapping[str, object]) -> dict[str, object]:
    record = dict(_require_exact_keys(expected, _PRODUCER_ENVIRONMENT_KEYS, "producer environment"))
    packages = record["packages"]
    if not isinstance(packages, Mapping) or dict(packages) != _PRODUCER_PACKAGE_VERSIONS:
        raise ValueError("producer environment packages do not match the frozen package set")
    if record["python"] != "3.12.3":
        raise ValueError("producer environment python does not match the frozen version")
    if not isinstance(record["platform"], str):
        raise ValueError("producer environment platform must be the frozen preflight bytes")
    if record["backend"] != _PRODUCER_BACKEND:
        raise ValueError("producer environment backend does not match the frozen backend")
    record["packages"] = dict(packages)
    return record


def _validate_manifest(bundle: Path, manifest: Mapping[str, object]) -> str:
    _require_exact_keys(manifest, _MANIFEST_KEYS, "manifest")
    if manifest["schema_version"] != 1:
        raise ValueError("manifest schema_version must be 1")
    fingerprint = manifest["fingerprint"]
    if not isinstance(fingerprint, str) or _SHA256_RE.fullmatch(fingerprint) is None:
        raise ValueError("manifest fingerprint must be a 64-character lowercase sha256")
    files = manifest["files"]
    if not isinstance(files, Mapping) or set(files) != _PAYLOAD_FILES:
        raise ValueError("manifest inventory must contain exactly the six payload files")
    for name in sorted(_PAYLOAD_FILES):
        item = _require_exact_keys(files[name], _MANIFEST_FILE_KEYS, f"manifest inventory {name}")
        data = (bundle / name).read_bytes()
        _validate_size_hash(item, data)
    return fingerprint


def _quantity_value(record: object, expected_value: float, label: str) -> None:
    if not isinstance(record, Mapping) or set(record) != {"value", "unit"}:
        raise ValueError(f"input {label} must be an exact quantity")
    if record["unit"] != "um" or _finite_number(record["value"], label) != expected_value:
        raise ValueError(f"input numerical level does not match expected {label}")


def _validate_input(record: dict[str, object], expected: InvocationSpec) -> str:
    _require_exact_keys(record, _INPUT_KEYS, "input")
    try:
        case = validate_case(record)
    except ValueError as error:
        raise ValueError("input is not a valid canonical mode case") from error
    materialized = case.materialized_record()
    if record != materialized:
        raise ValueError("input is not the canonical materialized case")
    if case.case_id != expected.case_id:
        raise ValueError("input case_id does not match the InvocationSpec")
    solver = _require_exact_keys(record["solver"], _SOLVER_KEYS, "input solver")
    level = expected.level
    if solver["backend"] != "femwell" or solver["profile"] != "production":
        raise ValueError("input solver backend/profile is not the frozen producer contract")
    if solver["mode_count"] != 8:
        raise ValueError("input solver mode_count must be exactly 8")
    if solver["effective_index_guess"] != 1.7:
        raise ValueError("input effective_index_guess must be exactly 1.7")
    if solver["mesh_order"] != level.mesh_order or solver["field_grid_points"] != level.field_grid_points:
        raise ValueError("input numerical level does not match the InvocationSpec")
    _quantity_value(solver["mesh_size"], level.core_mesh_um, "mesh_size")
    _quantity_value(solver["cladding_mesh_size"], level.cladding_mesh_um, "cladding_mesh_size")
    _quantity_value(solver["domain_width"], level.domain_um, "domain_width")
    _quantity_value(solver["domain_height"], level.domain_um, "domain_height")
    if record["outputs"] != {"fields": True, "mesh": True} or record["reference"] is not None:
        raise ValueError("input output/reference contract does not match S1")
    return case_fingerprint(case)


def _validate_mode_record(record: object, expected_index: int) -> ModeEvidence:
    mode = _require_exact_keys(record, _MODE_KEYS, f"result mode {expected_index}")
    if mode["mode_index"] != expected_index:
        raise ValueError("result mode indices must be exactly 0 through 7 in order")
    real_neff = _finite_number(mode["effective_index"], "mode effective_index")
    imag_neff = _finite_number(mode["effective_index_imaginary"], "mode effective_index_imaginary")
    real_beta = _finite_number(mode["propagation_constant_per_um"], "mode propagation_constant")
    imag_beta = _finite_number(
        mode["propagation_constant_imaginary_per_um"], "mode propagation_constant imaginary"
    )
    confinement = _finite_number(mode["confinement_factor"], "mode confinement_factor")
    effective_area = _finite_number(mode["effective_area_um2"], "mode effective_area_um2")
    te_fraction = _finite_number(mode["polarization_fraction_te"], "mode polarization_fraction_te")
    power = _finite_number(mode["power_w"], "mode power_w")
    power_error = _finite_number(mode["power_error"], "mode power_error")
    residual = _finite_number(mode["eigenpair_residual"], "mode eigenpair_residual")
    if effective_area <= 0 or not 0 <= confinement <= 1 or not 0 <= te_fraction <= 1:
        raise ValueError("result mode scalar metrics are outside their finite physical ranges")
    if power_error < 0 or residual < 0:
        raise ValueError("result mode error metrics must be nonnegative")
    if mode["polarization_label"] not in {"TE", "TM"}:
        raise ValueError("result mode polarization_label is invalid")
    if mode["polarization_label"] != ("TE" if te_fraction >= 0.5 else "TM"):
        raise ValueError("result mode polarization_label disagrees with its TE fraction")
    if not isinstance(mode["bound"], bool):
        raise ValueError("result mode bound must be boolean")
    recomputed_bound = 1.44 < real_neff < 2.0 and power > 0
    if mode["bound"] != recomputed_bound:
        raise ValueError("result mode bound classification disagrees with the frozen condition")
    terminology = mode["terminology"]
    expected_terminology = {
        "e_m": f"mode_{expected_index} electric field arrays in fields.npz",
        "h_m": f"mode_{expected_index} magnetic field arrays in fields.npz",
        "Psi": "not produced; requires a source-weighted normalized modal reconstruction",
    }
    if terminology != expected_terminology:
        raise ValueError("result mode terminology does not match its field index")
    return ModeEvidence(
        raw_mode_index=expected_index,
        n_eff=complex(real_neff, imag_neff),
        beta_per_um=complex(real_beta, imag_beta),
        bound=mode["bound"],
        effective_area_um2=effective_area,
        confinement=confinement,
        te_fraction=te_fraction,
        power_w=power,
        power_error=power_error,
        eigenpair_residual=residual,
    )


def _validate_result(
    record: dict[str, object],
    input_record: Mapping[str, object],
    expected: InvocationSpec,
) -> tuple[str, tuple[ModeEvidence, ...]]:
    _require_exact_keys(record, _RESULT_KEYS, "result")
    if record["schema_version"] != 1 or record["case_id"] != expected.case_id:
        raise ValueError("result case/schema does not match the InvocationSpec")
    if record["status"] not in {"accepted", "rejected"}:
        raise ValueError("result producer status must be accepted or rejected")
    if record["backend"] != "femwell":
        raise ValueError("result producer backend does not match the S1 contract")
    wavelength = input_record["wavelength"]
    if not isinstance(wavelength, Mapping):
        raise ValueError("input wavelength is malformed")
    if _finite_number(record["wavelength_um"], "result wavelength_um") != _finite_number(
        wavelength["value"], "input wavelength"
    ):
        raise ValueError("result wavelength does not match input")
    mesh = _require_exact_keys(record["mesh"], _MESH_KEYS, "result mesh")
    _positive_integer(mesh["triangle_count"], "result mesh triangle_count")
    material_cells = mesh["material_cells"]
    if not isinstance(material_cells, Mapping) or not material_cells:
        raise ValueError("result mesh material_cells must be a non-empty object")
    for name, count in material_cells.items():
        if not isinstance(name, str) or not name:
            raise ValueError("result mesh material cell names must be non-empty strings")
        _positive_integer(count, f"result mesh material_cells[{name!r}]")
    bounds = mesh["bounds_um"]
    if not isinstance(bounds, list) or len(bounds) != 4:
        raise ValueError("result mesh bounds_um must contain four finite values")
    for value in bounds:
        _finite_number(value, "result mesh bounds_um")
    limitations = record["capability_limitations"]
    if not isinstance(limitations, list) or any(not isinstance(item, str) for item in limitations):
        raise ValueError("result capability_limitations must be a list of strings")
    modes = record["modes"]
    if not isinstance(modes, list) or len(modes) != 8:
        raise ValueError("result must contain exactly 8 modes")
    return str(record["status"]), tuple(
        _validate_mode_record(mode, index) for index, mode in enumerate(modes)
    )


def _validate_fields(
    path: Path,
    expected: InvocationSpec,
) -> tuple[np.ndarray, np.ndarray, dict[tuple[int, str], np.ndarray]]:
    expected_names = {"x_um", "y_um"}
    for mode_index in range(8):
        expected_names.update(
            f"mode_{mode_index}_{archive_name}" for _, archive_name in _FIELD_COMPONENTS
        )
    expected_members = {f"{name}.npy" for name in expected_names}
    try:
        with zipfile.ZipFile(path, "r") as archive_file:
            members = [member.filename for member in archive_file.infolist()]
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as error:
        raise ValueError("fields NPZ is not a valid ZIP archive") from error
    if (
        len(members) != len(expected_members)
        or len(set(members)) != len(members)
        or set(members) != expected_members
    ):
        raise ValueError("fields NPZ member names/multiplicity must be exact and duplicate-free")
    try:
        with np.load(path, allow_pickle=False) as archive:
            if set(archive.files) != expected_names:
                raise ValueError("fields NPZ does not have the exact component key set")
            arrays = {name: np.array(archive[name], copy=True) for name in archive.files}
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("fields NPZ is not a valid non-pickle archive") from error
    count = expected.level.field_grid_points
    axes: list[np.ndarray] = []
    for name in ("x_um", "y_um"):
        axis = arrays[name]
        if axis.ndim != 1 or axis.shape != (count,) or not np.issubdtype(axis.dtype, np.floating):
            raise ValueError(f"field axis {name} must be a one-dimensional float array")
        if not np.all(np.isfinite(axis)):
            raise ValueError(f"field axis {name} contains non-finite values")
        expected_axis = np.linspace(
            -0.499 * expected.level.domain_um,
            0.499 * expected.level.domain_um,
            count,
        )
        if not np.allclose(axis, expected_axis, rtol=0.0, atol=1e-14):
            raise ValueError(f"field axis {name} does not match the frozen linspace")
        if axis[0] > -1.9 or axis[-1] < 1.9:
            raise ValueError(f"field axis {name} does not cover [-1.9,1.9]")
        axes.append(_immutable_array(axis))
    fields: dict[tuple[int, str], np.ndarray] = {}
    for mode_index in range(8):
        for component, archive_name in _FIELD_COMPONENTS:
            field = arrays[f"mode_{mode_index}_{archive_name}"]
            if field.shape != (count, count) or not np.issubdtype(field.dtype, np.complexfloating):
                raise ValueError(
                    f"field mode_{mode_index}_{archive_name} must be complex with axis0=y_um, axis1=x_um"
                )
            if not np.all(np.isfinite(field)):
                raise ValueError(f"field mode_{mode_index}_{archive_name} contains non-finite values")
            fields[(mode_index, component)] = _immutable_array(field)
    return axes[0], axes[1], fields


def _validate_bundle_directory(path: Path) -> Path:
    bundle = Path(path)
    lexical_bundle = bundle.absolute()
    if any(component.is_symlink() for component in (lexical_bundle, *lexical_bundle.parents)):
        raise ValueError("bundle path must not contain a symlink component")
    if not bundle.is_dir():
        raise ValueError("bundle path must be an existing directory")
    entries = list(bundle.iterdir())
    if {entry.name for entry in entries} != _BUNDLE_FILES or any(
        entry.is_symlink() or not entry.is_file() for entry in entries
    ):
        raise ValueError("bundle file set must be exactly seven regular non-symlink files")
    return bundle


def validate_bundle_file_inventory(path: Path) -> Mapping[str, Mapping[str, object]]:
    """Authenticate immutable producer manifest members without loading field arrays."""
    bundle = _validate_bundle_directory(path)
    manifest = _load_json_object(bundle / "manifest.json", "manifest")
    _validate_manifest(bundle, manifest)
    files = _deep_freeze(manifest["files"])
    if not isinstance(files, Mapping):
        raise ValueError("manifest inventory is not an object")
    return files


def validate_bundle(
    path: Path,
    expected: InvocationSpec,
    expected_producer_environment: Mapping[str, object],
) -> BundleEvidence:
    """Authenticate one complete producer bundle without modifying its bytes."""
    if not isinstance(expected, InvocationSpec):
        raise TypeError("expected must be an InvocationSpec")
    bundle = _validate_bundle_directory(path)

    manifest_path = bundle / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = _load_json_object(manifest_path, "manifest")
    manifest_fingerprint = _validate_manifest(bundle, manifest)
    input_record = _load_json_object(bundle / "input.json", "input")
    input_fingerprint = _validate_input(input_record, expected)
    planned_record, planned_fingerprint = planned_input_contract(
        Path(__file__).resolve().parents[1],
        expected,
    )
    if input_record != planned_record or input_fingerprint != planned_fingerprint:
        raise ValueError("input does not match the frozen planned input/fingerprint")
    if manifest["case_id"] != expected.case_id:
        raise ValueError("manifest case_id does not match the InvocationSpec")
    if manifest_fingerprint != input_fingerprint:
        raise ValueError("manifest fingerprint does not match the canonical input fingerprint")

    expected_environment = _validate_expected_producer_environment(expected_producer_environment)
    environment_record = _load_json_object(bundle / "environment.json", "environment")
    if environment_record != expected_environment:
        raise ValueError("producer environment does not equal the accepted preflight environment")

    result_record = _load_json_object(bundle / "result.json", "result")
    producer_status, modes = _validate_result(result_record, input_record, expected)
    x_um, y_um, fields = _validate_fields(bundle / "fields.npz", expected)
    return BundleEvidence(
        case_id=expected.case_id,
        level_id=expected.level.level_id,
        bundle_path=bundle.resolve(strict=True),
        case_fingerprint=input_fingerprint,
        manifest_sha256=_sha256(manifest_bytes),
        input_record=_deep_freeze(input_record),
        environment_record=_deep_freeze(environment_record),
        producer_status=producer_status,
        modes=modes,
        x_um=x_um,
        y_um=y_um,
        fields=MappingProxyType(fields),
        bundle_status="accepted",
        reason_codes=(),
        manifest_files=_deep_freeze(manifest["files"]),
    )


def _relative_difference(left: float, right: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    value = abs(left - right) / abs(denominator)
    return float(value) if math.isfinite(value) else None


def sampled_poynting_evidence(
    bundle: BundleEvidence,
    *,
    conclusion_raw_mode_indices: object | None = None,
) -> Mapping[int, object]:
    """Recompute native and nested longitudinal sampled power in SI units."""
    if not isinstance(bundle, BundleEvidence):
        raise TypeError("bundle must be validated BundleEvidence")
    x_m = np.asarray(bundle.x_um, dtype=float) * 1e-6
    y_m = np.asarray(bundle.y_um, dtype=float) * 1e-6
    available_indices = {mode.raw_mode_index for mode in bundle.modes}
    if conclusion_raw_mode_indices is None:
        bound_indices = {mode.raw_mode_index for mode in bundle.modes if mode.bound}
        if bound_indices:
            conclusion_indices = bound_indices
        else:
            cutoff = max(bundle.modes, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index))
            conclusion_indices = {cutoff.raw_mode_index}
    else:
        if (
            not isinstance(conclusion_raw_mode_indices, (set, frozenset, tuple, list))
            or any(type(index) is not int for index in conclusion_raw_mode_indices)
        ):
            raise TypeError("conclusion raw mode indices must be explicit integers")
        conclusion_indices = set(conclusion_raw_mode_indices)
        if not conclusion_indices <= available_indices:
            raise ValueError("conclusion raw mode indices are outside the returned window")
    result: dict[int, object] = {}
    for mode in bundle.modes:
        index = mode.raw_mode_index
        ex = bundle.fields[(index, "Ex")]
        ey = bundle.fields[(index, "Ey")]
        hx = bundle.fields[(index, "Hx")]
        hy = bundle.fields[(index, "Hy")]
        with np.errstate(over="ignore", invalid="ignore"):
            sz_w_per_m2 = 0.5 * np.real(ex * np.conj(hy) - ey * np.conj(hx))
            native_power = float(
                np.trapezoid(np.trapezoid(sz_w_per_m2, x=x_m, axis=1), x=y_m, axis=0)
            )
            nested_sz = sz_w_per_m2[::2, ::2]
            nested_power = float(
                np.trapezoid(
                    np.trapezoid(nested_sz, x=x_m[::2], axis=1),
                    x=y_m[::2],
                    axis=0,
                )
            )
        gates_applied = index in conclusion_indices
        if not math.isfinite(native_power) or not math.isfinite(nested_power):
            result[index] = {
                "raw_mode_index": index,
                "native_power_w": None,
                "nested_power_w": None,
                "producer_power_w": mode.power_w,
                "producer_power_error": mode.power_error,
                "producer_relative_difference": None,
                "nested_relative_difference": None,
                "gates_applied": gates_applied,
                "passed": False if gates_applied else None,
                "reason_codes": ("sampled-power-nonfinite",),
            }
            continue
        producer_difference = _relative_difference(native_power, mode.power_w, mode.power_w)
        nested_difference = _relative_difference(native_power, nested_power, native_power)
        reasons: list[str] = []
        if gates_applied:
            if native_power <= 0:
                reasons.append("sampled-power-nonpositive")
            if producer_difference is None or producer_difference > 0.02:
                reasons.append("sampled-power-producer-reconciliation")
            if nested_difference is None or nested_difference > 0.01:
                reasons.append("sampled-power-nested-quadrature")
        result[index] = {
            "raw_mode_index": index,
            "native_power_w": native_power,
            "nested_power_w": nested_power,
            "producer_power_w": mode.power_w,
            "producer_power_error": mode.power_error,
            "producer_relative_difference": producer_difference,
            "nested_relative_difference": nested_difference,
            "gates_applied": gates_applied,
            "passed": not reasons if gates_applied else None,
            "reason_codes": tuple(reasons),
        }
    return result


_COMMON_WINDOW_UM = (-1.9, 1.9)
_COMMON_GRID_POINTS = (161, 81)
_MODE_COUNT = 8
_OVERLAP_OVERSHOOT_TOLERANCE = 1e-6
_OVERLAP_STABILITY_THRESHOLD = 0.98
_REAL_EDGE_THRESHOLD = 0.5
_ASSIGNMENT_TIE_TOLERANCE = 1e-12
_IDENTITY_MARGIN = 1e-3
_CLUSTER_WIDTH = 1e-4
_GRAM_CONDITION_LIMIT = 1e8
_CANONICAL_GAP = 0.02
_CANONICAL_RESIDUAL_LIMIT = 1e-8


def _require_bundle(bundle: BundleEvidence, label: str) -> None:
    if not isinstance(bundle, BundleEvidence):
        raise TypeError(f"{label} must be validated BundleEvidence")
    if bundle.bundle_status != "accepted":
        raise ValueError(f"{label} is not accepted immutable bundle evidence")
    if len(bundle.modes) != _MODE_COUNT:
        raise ValueError(f"{label} must contain all {_MODE_COUNT} returned modes")


def _common_axes(grid_points: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if grid_points not in _COMMON_GRID_POINTS:
        raise ValueError("common grid must contain exactly 161 or 81 points per axis")
    axis = np.linspace(_COMMON_WINDOW_UM[0], _COMMON_WINDOW_UM[1], grid_points)
    x_grid, y_grid = np.meshgrid(axis, axis, indexing="xy")
    points_yx = np.column_stack((y_grid.ravel(order="C"), x_grid.ravel(order="C")))
    return axis, axis.copy(), points_yx


def _sample_fields(
    bundle: BundleEvidence,
    mode_indices: Sequence[int],
    grid_points: int,
) -> tuple[np.ndarray, np.ndarray, dict[tuple[int, str], np.ndarray]]:
    _require_bundle(bundle, "bundle")
    x_common, y_common, points_yx = _common_axes(grid_points)
    available = {mode.raw_mode_index for mode in bundle.modes}
    sampled: dict[tuple[int, str], np.ndarray] = {}
    for mode_index in mode_indices:
        if mode_index not in available:
            raise ValueError(f"raw mode index {mode_index} is absent from bundle")
        for component, _ in _FIELD_COMPONENTS:
            source = np.asarray(bundle.fields[(mode_index, component)])
            real_interpolator = RegularGridInterpolator(
                (bundle.y_um, bundle.x_um),
                source.real,
                method="linear",
                bounds_error=True,
            )
            imaginary_interpolator = RegularGridInterpolator(
                (bundle.y_um, bundle.x_um),
                source.imag,
                method="linear",
                bounds_error=True,
            )
            with np.errstate(over="ignore", invalid="ignore"):
                values = real_interpolator(points_yx) + 1j * imaginary_interpolator(points_yx)
            sampled[(mode_index, component)] = np.ascontiguousarray(
                values.reshape((grid_points, grid_points), order="C"),
                dtype=np.dtype("<c16"),
            )
    return x_common, y_common, sampled


def _integrate_2d(value: np.ndarray, x_um: np.ndarray, y_um: np.ndarray) -> complex:
    with np.errstate(over="ignore", invalid="ignore"):
        return complex(
            np.trapezoid(
                np.trapezoid(value, x=x_um, axis=1),
                x=y_um,
                axis=0,
            )
        )


def _power_product(
    left_fields: Mapping[str, np.ndarray],
    right_fields: Mapping[str, np.ndarray],
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> complex:
    with np.errstate(over="ignore", invalid="ignore"):
        integrand = 0.5 * (
            np.conj(left_fields["Ex"]) * right_fields["Hy"]
            - np.conj(left_fields["Ey"]) * right_fields["Hx"]
            + right_fields["Ex"] * np.conj(left_fields["Hy"])
            - right_fields["Ey"] * np.conj(left_fields["Hx"])
        )
    return _integrate_2d(integrand, x_um, y_um)


def _mode_field_view(
    sampled: Mapping[tuple[int, str], np.ndarray], mode_index: int
) -> dict[str, np.ndarray]:
    return {component: sampled[(mode_index, component)] for component, _ in _FIELD_COMPONENTS}


def _overlap_from_products(cross: complex, left_self: complex, right_self: complex) -> dict[str, object]:
    reasons: list[str] = []
    self_values = (left_self, right_self)
    if any(not (math.isfinite(value.real) and math.isfinite(value.imag)) for value in self_values):
        reasons.append("power-overlap-self-nonfinite")
    if any(value.real <= 0.0 for value in self_values if math.isfinite(value.real)):
        reasons.append("power-overlap-self-nonpositive")
    if not (math.isfinite(cross.real) and math.isfinite(cross.imag)):
        reasons.append("power-overlap-cross-nonfinite")
    raw_overlap: float | None = None
    overlap: float | None = None
    phase_rotation: dict[str, float] | None = None
    if not reasons:
        denominator = math.sqrt(abs(left_self * right_self))
        if not math.isfinite(denominator) or denominator <= 0.0:
            reasons.append("power-overlap-self-nonpositive")
        else:
            raw_overlap = float(abs(cross) / denominator)
            if not math.isfinite(raw_overlap):
                reasons.append("power-overlap-nonfinite")
                raw_overlap = None
            elif raw_overlap > 1.0 + _OVERLAP_OVERSHOOT_TOLERANCE:
                reasons.append("power-overlap-overshoot")
                overlap = None
            else:
                overlap = min(raw_overlap, 1.0)
            phase_rotation = encode_complex(np.exp(-1j * np.angle(cross)))
    stable = not reasons and overlap is not None and overlap >= _OVERLAP_STABILITY_THRESHOLD
    return {
        "cross_product": encode_complex(cross) if math.isfinite(cross.real) and math.isfinite(cross.imag) else None,
        "left_self_product": (
            encode_complex(left_self)
            if math.isfinite(left_self.real) and math.isfinite(left_self.imag)
            else None
        ),
        "right_self_product": (
            encode_complex(right_self)
            if math.isfinite(right_self.real) and math.isfinite(right_self.imag)
            else None
        ),
        "raw_overlap": raw_overlap,
        "overlap": overlap,
        "phase_rotation": phase_rotation,
        "stable": stable,
        "reason_codes": tuple(reasons),
    }


def _power_overlap_from_sampled(
    left_fields: Mapping[str, np.ndarray],
    right_fields: Mapping[str, np.ndarray],
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> dict[str, object]:
    left_self = _power_product(left_fields, left_fields, x_um, y_um)
    right_self = _power_product(right_fields, right_fields, x_um, y_um)
    cross = _power_product(left_fields, right_fields, x_um, y_um)
    return _overlap_from_products(cross, left_self, right_self)


def power_overlap(
    left: BundleEvidence,
    left_mode_index: int,
    right: BundleEvidence,
    right_mode_index: int,
    grid_points: int = 161,
) -> dict[str, object]:
    """Compute the frozen phase-fixed transverse power overlap on one common grid."""
    _require_bundle(left, "left")
    _require_bundle(right, "right")
    x_um, y_um, left_sampled = _sample_fields(left, (left_mode_index,), grid_points)
    _, _, right_sampled = _sample_fields(right, (right_mode_index,), grid_points)
    record = _power_overlap_from_sampled(
        _mode_field_view(left_sampled, left_mode_index),
        _mode_field_view(right_sampled, right_mode_index),
        x_um,
        y_um,
    )
    return {
        "left_raw_mode_index": left_mode_index,
        "right_raw_mode_index": right_mode_index,
        "grid_points": grid_points,
        "window_um": [-1.9, 1.9, -1.9, 1.9],
        **record,
    }


def audit_anchor_seed_contract(
    bundle: BundleEvidence,
    phi: float = 0.731,
) -> dict[str, object]:
    """Audit the first coarse anchor's eight producer fields under a fixed phase copy."""
    _require_bundle(bundle, "bundle")
    if bundle.case_id != "s1-rectangle-anchor" or bundle.level_id != "m1-coarse":
        raise ValueError("anchor seed contract requires the m1-coarse rectangle anchor bundle")
    phase_value = float(phi)
    if not math.isfinite(phase_value):
        raise ValueError("anchor seed phase must be finite")
    phase_factor = np.exp(1j * phase_value)
    mode_records: list[dict[str, object]] = []
    aggregate_reasons: list[str] = []
    for mode_index in sorted(mode.raw_mode_index for mode in bundle.modes):
        grid_records: dict[str, dict[str, object]] = {}
        mode_reasons: list[str] = []
        for grid_points in _COMMON_GRID_POINTS:
            x_um, y_um, sampled = _sample_fields(bundle, (mode_index,), grid_points)
            original = _mode_field_view(sampled, mode_index)
            phased = {
                component: np.ascontiguousarray(value * phase_factor)
                for component, value in original.items()
            }
            overlap = _power_overlap_from_sampled(original, phased, x_um, y_um)
            left_self_record = overlap["left_self_product"]
            right_self_record = overlap["right_self_product"]
            self_products_finite_positive = False
            if left_self_record is not None and right_self_record is not None:
                left_self = decode_complex(left_self_record)
                right_self = decode_complex(right_self_record)
                self_products_finite_positive = bool(
                    math.isfinite(left_self.real)
                    and math.isfinite(left_self.imag)
                    and math.isfinite(right_self.real)
                    and math.isfinite(right_self.imag)
                    and left_self.real > 0.0
                    and right_self.real > 0.0
                )
            phase_rotation_record = overlap["phase_rotation"]
            wrapped_phase_error: float | None = None
            if phase_rotation_record is not None:
                recovered = np.angle(decode_complex(phase_rotation_record))
                wrapped_phase_error = abs(
                    math.remainder(float(recovered) + phase_value, 2.0 * math.pi)
                )
            reasons = list(str(reason) for reason in overlap["reason_codes"])
            raw_overlap = overlap["raw_overlap"]
            if raw_overlap is None or abs(float(raw_overlap) - 1.0) > 1e-10:
                reasons.append("anchor-seed-self-overlap")
            if wrapped_phase_error is None or wrapped_phase_error > 1e-10:
                reasons.append("anchor-seed-phase-recovery")
            if not self_products_finite_positive:
                reasons.append("anchor-seed-self-product")
            reasons = list(dict.fromkeys(reasons))
            mode_reasons.extend(reasons)
            grid_records[str(grid_points)] = {
                "grid_points": grid_points,
                "cross_product": overlap["cross_product"],
                "left_self_product": left_self_record,
                "right_self_product": right_self_record,
                "raw_overlap": raw_overlap,
                "overlap": overlap["overlap"],
                "phase_rotation": phase_rotation_record,
                "wrapped_phase_error_rad": wrapped_phase_error,
                "self_products_finite_positive": self_products_finite_positive,
                "passed": not reasons,
                "reason_codes": tuple(reasons),
            }
        mode_reasons = list(dict.fromkeys(mode_reasons))
        aggregate_reasons.extend(mode_reasons)
        mode_records.append(
            {
                "raw_mode_index": mode_index,
                "grids": grid_records,
                "passed": not mode_reasons,
                "reason_codes": tuple(mode_reasons),
            }
        )
    aggregate_reasons = list(dict.fromkeys(aggregate_reasons))
    passed = not aggregate_reasons and len(mode_records) == _MODE_COUNT
    return {
        "schema_version": 1,
        "kind": "progressive-s1-anchor-seed-contract",
        "case_id": bundle.case_id,
        "level_id": bundle.level_id,
        "manifest_sha256": bundle.manifest_sha256,
        "phi_rad": phase_value,
        "common_window_um": [-1.9, 1.9, -1.9, 1.9],
        "common_grid_points": _COMMON_GRID_POINTS,
        "modes": tuple(mode_records),
        "passed": passed,
        "status": "accepted" if passed else "measurement-invalid",
        "reason_codes": tuple(aggregate_reasons),
    }


def _mode_clusters(modes: Sequence[ModeEvidence]) -> tuple[tuple[int, ...], ...]:
    """Apply the frozen descending-neff, left-to-right longest-prefix partition."""
    ordered = sorted(modes, key=lambda mode: (-mode.n_eff.real, mode.raw_mode_index))
    clusters: list[tuple[int, ...]] = []
    offset = 0
    while offset < len(ordered):
        first = ordered[offset]
        end = offset + 1
        while end < len(ordered):
            prefix = ordered[offset : end + 1]
            values = [mode.n_eff.real for mode in prefix]
            if max(values) - min(values) > _CLUSTER_WIDTH:
                break
            end += 1
        clusters.append(tuple(mode.raw_mode_index for mode in ordered[offset:end]))
        offset = end
    return tuple(clusters)


def _singular_value_gate(singular_values: object) -> dict[str, object]:
    raw = np.ascontiguousarray(singular_values, dtype=np.dtype("<f8"))
    reasons: list[str] = []
    if raw.ndim != 1 or raw.size == 0 or not np.all(np.isfinite(raw)):
        reasons.append("subspace-singular-values-invalid")
    elif np.max(raw) > 1.0 + _OVERLAP_OVERSHOOT_TOLERANCE:
        reasons.append("subspace-overlap-overshoot")
    display = np.minimum(raw, 1.0)
    return {
        "raw": raw,
        "display": display,
        "passed": not reasons,
        "stable": not reasons and bool(np.min(raw) >= _OVERLAP_STABILITY_THRESHOLD),
        "reason_codes": tuple(reasons),
    }


def _subspace_from_product_matrices(
    left_gram: object,
    right_gram: object,
    cross: object,
) -> dict[str, object]:
    left_raw = np.asarray(left_gram, dtype=complex)
    right_raw = np.asarray(right_gram, dtype=complex)
    cross_matrix = np.asarray(cross, dtype=complex)
    left = (left_raw + left_raw.conj().T) / 2.0 if left_raw.ndim == 2 else left_raw
    right = (right_raw + right_raw.conj().T) / 2.0 if right_raw.ndim == 2 else right_raw
    record: dict[str, object] = {
        "left_gram": left,
        "right_gram": right,
        "cross": cross_matrix,
        "left_condition": None,
        "right_condition": None,
        "whitened_cross": np.empty((0, 0), dtype=complex),
        "U": np.empty((0, 0), dtype=complex),
        "sigma_raw": np.empty((0,), dtype=float),
        "sigma_display": np.empty((0,), dtype=float),
        "Vh": np.empty((0, 0), dtype=complex),
        "passed": False,
        "stable": False,
        "reason_codes": (),
    }
    if (
        left.ndim != 2
        or right.ndim != 2
        or left.shape[0] != left.shape[1]
        or right.shape[0] != right.shape[1]
        or cross_matrix.shape != (left.shape[0], right.shape[0])
        or left.shape[0] != right.shape[0]
    ):
        record["reason_codes"] = ("cluster-dimension-mismatch",)
        return record
    if not (
        np.all(np.isfinite(left))
        and np.all(np.isfinite(right))
        and np.all(np.isfinite(cross_matrix))
    ):
        record["reason_codes"] = ("subspace-product-nonfinite",)
        return record
    inverse_roots: list[np.ndarray] = []
    reasons: list[str] = []
    for label, gram in (("left", left), ("right", right)):
        eigenvalues, eigenvectors = np.linalg.eigh(gram)
        if np.any(eigenvalues <= 0.0):
            condition = math.inf
        else:
            condition = float(eigenvalues[-1] / eigenvalues[0])
        record[f"{label}_condition"] = condition
        if not math.isfinite(condition) or condition > _GRAM_CONDITION_LIMIT:
            reasons.append(f"{label}-gram-not-spd-or-conditioned")
            inverse_roots.append(np.empty_like(gram))
        else:
            inverse_roots.append(
                (eigenvectors * (1.0 / np.sqrt(eigenvalues))[None, :]) @ eigenvectors.conj().T
            )
    if reasons:
        record["reason_codes"] = tuple(reasons)
        return record
    whitened = inverse_roots[0] @ cross_matrix @ inverse_roots[1]
    u_matrix, sigma, vh_matrix = np.linalg.svd(whitened, full_matrices=False)
    gate = _singular_value_gate(sigma)
    record.update(
        {
            "whitened_cross": whitened,
            "U": u_matrix,
            "sigma_raw": gate["raw"],
            "sigma_display": gate["display"],
            "Vh": vh_matrix,
            "passed": gate["passed"],
            "stable": gate["stable"],
            "reason_codes": gate["reason_codes"],
        }
    )
    return record


def _cluster_product_matrices(
    left_indices: Sequence[int],
    right_indices: Sequence[int],
    left_sampled: Mapping[tuple[int, str], np.ndarray],
    right_sampled: Mapping[tuple[int, str], np.ndarray],
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    left_gram = np.empty((len(left_indices), len(left_indices)), dtype=complex)
    right_gram = np.empty((len(right_indices), len(right_indices)), dtype=complex)
    cross = np.empty((len(left_indices), len(right_indices)), dtype=complex)
    for row, first in enumerate(left_indices):
        for column, second in enumerate(left_indices):
            left_gram[row, column] = _power_product(
                _mode_field_view(left_sampled, first),
                _mode_field_view(left_sampled, second),
                x_um,
                y_um,
            )
    for row, first in enumerate(right_indices):
        for column, second in enumerate(right_indices):
            right_gram[row, column] = _power_product(
                _mode_field_view(right_sampled, first),
                _mode_field_view(right_sampled, second),
                x_um,
                y_um,
            )
    for row, first in enumerate(left_indices):
        for column, second in enumerate(right_indices):
            cross[row, column] = _power_product(
                _mode_field_view(left_sampled, first),
                _mode_field_view(right_sampled, second),
                x_um,
                y_um,
            )
    return left_gram, right_gram, cross


def _eligible_raw_overlap_scores(
    raw_overlap_161: object,
    raw_overlap_81: object,
    valid_161: object,
    valid_81: object,
) -> np.ndarray:
    """Return two-grid singleton scores from admissible raw overlaps only."""
    raw_first = np.asarray(raw_overlap_161, dtype=float)
    raw_second = np.asarray(raw_overlap_81, dtype=float)
    valid_first = np.asarray(valid_161, dtype=bool)
    valid_second = np.asarray(valid_81, dtype=bool)
    if not (raw_first.shape == raw_second.shape == valid_first.shape == valid_second.shape):
        raise ValueError("raw overlap and admissibility matrices must have identical shapes")
    admissible = valid_first & valid_second & np.isfinite(raw_first) & np.isfinite(raw_second)
    return np.where(admissible, np.minimum(raw_first, raw_second), np.nan)


def _maximum_weight_cluster_assignment(
    left_clusters: Sequence[Sequence[int]],
    right_clusters: Sequence[Sequence[int]],
    scores: object,
) -> tuple[dict[str, object], ...]:
    """Assign eligible real edges plus one private 0.5 dummy per left cluster."""
    left = tuple(tuple(cluster) for cluster in left_clusters)
    right = tuple(tuple(cluster) for cluster in right_clusters)
    score_matrix = np.asarray(scores, dtype=float)
    if score_matrix.shape != (len(left), len(right)):
        raise ValueError("cluster score matrix shape does not match the cluster sets")
    row_count = len(left)
    column_count = len(right) + row_count
    unavailable = -1e100
    weights = np.full((row_count, column_count), unavailable, dtype=float)
    for row in range(row_count):
        for column in range(len(right)):
            score = score_matrix[row, column]
            if math.isfinite(score) and score > _REAL_EDGE_THRESHOLD:
                weights[row, column] = score
        weights[row, len(right) + row] = _REAL_EDGE_THRESHOLD

    def optimum(rows: Sequence[int], columns: Sequence[int]) -> float:
        if not rows:
            return 0.0
        matrix = weights[np.ix_(rows, columns)]
        chosen_rows, chosen_columns = linear_sum_assignment(matrix, maximize=True)
        selected = matrix[chosen_rows, chosen_columns]
        if np.any(selected <= unavailable / 2):
            return unavailable
        return float(np.sum(selected))

    available_columns = list(range(column_count))
    target = optimum(tuple(range(row_count)), available_columns)
    fixed_score = 0.0
    selected_columns: list[int] = []
    for row in range(row_count):
        candidates = [
            column
            for column in available_columns
            if weights[row, column] > unavailable / 2
        ]

        def assignment_key(column: int) -> tuple[int, ...]:
            return right[column] if column < len(right) else (_MODE_COUNT,)

        for column in sorted(candidates, key=assignment_key):
            remaining_rows = tuple(range(row + 1, row_count))
            remaining_columns = tuple(item for item in available_columns if item != column)
            suffix = optimum(remaining_rows, remaining_columns)
            total = fixed_score + weights[row, column] + suffix
            if abs(total - target) <= _ASSIGNMENT_TIE_TOLERANCE:
                selected_columns.append(column)
                fixed_score += weights[row, column]
                available_columns.remove(column)
                break
        else:  # pragma: no cover - every row always has its private dummy
            raise RuntimeError("no feasible deterministic cluster assignment")
    records: list[dict[str, object]] = []
    for row, column in enumerate(selected_columns):
        dummy = column >= len(right)
        records.append(
            {
                "left_cluster_index": row,
                "left_raw_mode_indices": left[row],
                "right_cluster_index": None if dummy else column,
                "right_raw_mode_indices": None if dummy else right[column],
                "dummy": dummy,
                "dummy_sentinel": _MODE_COUNT if dummy else None,
                "weight": float(weights[row, column]),
            }
        )
    return tuple(records)


def _identity_ambiguities(
    left_clusters: Sequence[Sequence[int]],
    right_clusters: Sequence[Sequence[int]],
    individual_scores: object,
    *,
    side: str = "left",
) -> tuple[dict[str, object], ...]:
    """Return unresolved best/second individual edges not covered by equal clusters."""
    left = tuple(tuple(cluster) for cluster in left_clusters)
    right = tuple(tuple(cluster) for cluster in right_clusters)
    left_order = tuple(index for cluster in left for index in cluster)
    right_order = tuple(index for cluster in right for index in cluster)
    scores = np.asarray(individual_scores, dtype=float)
    if scores.shape != (len(left_order), len(right_order)):
        raise ValueError("individual overlap score shape does not match flattened clusters")
    records: list[dict[str, object]] = []
    row_by_raw = {raw: position for position, raw in enumerate(left_order)}
    for cluster in left:
        if len(cluster) != 1:
            continue
        raw_index = cluster[0]
        candidates = [
            (float(scores[row_by_raw[raw_index], column]), right_raw)
            for column, right_raw in enumerate(right_order)
            if math.isfinite(float(scores[row_by_raw[raw_index], column]))
            and float(scores[row_by_raw[raw_index], column]) > _REAL_EDGE_THRESHOLD
        ]
        candidates.sort(key=lambda item: (-item[0], item[1]))
        if len(candidates) < 2:
            continue
        best, second = candidates[:2]
        if second[0] >= best[0] - _IDENTITY_MARGIN:
            records.append(
                {
                    "side": side,
                    "raw_mode_index": raw_index,
                    "best_raw_mode_index": best[1],
                    "second_raw_mode_index": second[1],
                    "best_score": best[0],
                    "second_score": second[0],
                    "margin": best[0] - second[0],
                    "reason": "mode-identity-ambiguous",
                }
            )
    return tuple(records)


def _bottleneck_assignment(
    left_indices: Sequence[int],
    right_indices: Sequence[int],
    left_modes: Mapping[int, ModeEvidence],
    right_modes: Mapping[int, ModeEvidence],
) -> dict[str, object]:
    if len(left_indices) != len(right_indices):
        return {
            "pairs": (),
            "pair_records": (),
            "maximum_n_eff_difference": None,
            "passed": False,
            "reason_codes": ("cluster-dimension-mismatch",),
        }
    best_maximum = math.inf
    best_pairs: tuple[tuple[int, int], ...] | None = None
    for candidate in permutations(tuple(right_indices)):
        pairs = tuple(zip(tuple(left_indices), candidate, strict=True))
        maximum = max(
            (abs(left_modes[left].n_eff - right_modes[right].n_eff) for left, right in pairs),
            default=0.0,
        )
        if maximum < best_maximum - _ASSIGNMENT_TIE_TOLERANCE or (
            abs(maximum - best_maximum) <= _ASSIGNMENT_TIE_TOLERANCE
            and (best_pairs is None or pairs < best_pairs)
        ):
            best_maximum = float(maximum)
            best_pairs = pairs
    passed = best_maximum <= _CLUSTER_WIDTH
    pair_records = tuple(
        {
            "left_raw_mode_index": left_index,
            "right_raw_mode_index": right_index,
            "left_n_eff": encode_complex(left_modes[left_index].n_eff),
            "right_n_eff": encode_complex(right_modes[right_index].n_eff),
            "delta_n_eff": encode_complex(
                right_modes[right_index].n_eff - left_modes[left_index].n_eff
            ),
            "absolute_n_eff_difference": float(
                abs(right_modes[right_index].n_eff - left_modes[left_index].n_eff)
            ),
        }
        for left_index, right_index in (best_pairs or ())
    )
    return {
        "pairs": best_pairs or (),
        "pair_records": pair_records,
        "maximum_n_eff_difference": best_maximum,
        "passed": passed,
        "reason_codes": () if passed else ("cluster-bottleneck-n-eff-drift",),
    }


def _normalized_generalized_residual(numerator: float, denominator: float) -> dict[str, object]:
    if not (math.isfinite(numerator) and math.isfinite(denominator)) or numerator < 0 or denominator < 0:
        return {"residual": None, "reason": "canonical-residual-nonfinite"}
    if denominator > 0.0:
        return {"residual": float(numerator / denominator), "reason": None}
    if numerator == 0.0:
        return {"residual": 0.0, "reason": None}
    return {"residual": None, "reason": "canonical-residual-zero-denominator"}


def _finite_or_none(value: object) -> float | None:
    if isinstance(value, (int, float, np.integer, np.floating)):
        result = float(value)
        return result if math.isfinite(result) else None
    return None


def _finite_complex_or_none(value: object) -> dict[str, float] | None:
    result = complex(value)
    if not (math.isfinite(result.real) and math.isfinite(result.imag)):
        return None
    return encode_complex(result)


def _canonicalize_eigenpairs(
    tau_raw: object,
    coefficients: object,
    d_matrix: object,
    raw_mode_indices: Sequence[int],
) -> dict[str, object]:
    tau = np.asarray(tau_raw, dtype=float)
    vectors = np.asarray(coefficients, dtype=complex)
    d_value = np.asarray(d_matrix, dtype=complex)
    raw_indices = tuple(raw_mode_indices)
    dimension = len(raw_indices)
    if tau.shape != (dimension,) or vectors.shape != (dimension, dimension) or d_value.shape != (
        dimension,
        dimension,
    ):
        raise ValueError("canonical eigenpair dimensions do not match the raw cluster")
    columns: list[tuple[float, int, np.ndarray, int]] = []
    for original_column in range(dimension):
        vector = np.array(vectors[:, original_column], copy=True)
        norm_squared = complex(np.vdot(vector, d_value @ vector))
        if not (math.isfinite(norm_squared.real) and math.isfinite(norm_squared.imag)) or norm_squared.real <= 0:
            raise ValueError("canonical eigenvector has non-positive D norm")
        vector /= math.sqrt(norm_squared.real)
        magnitudes = np.abs(vector)
        maximum = float(np.max(magnitudes))
        candidates = np.flatnonzero(magnitudes >= maximum - _ASSIGNMENT_TIE_TOLERANCE)
        anchor_local = min((int(index) for index in candidates), key=lambda index: raw_indices[index])
        vector *= np.exp(-1j * np.angle(vector[anchor_local]))
        if vector[anchor_local].real < 0.0:
            vector *= -1.0
        columns.append((float(tau[original_column]), original_column, vector, raw_indices[anchor_local]))
    columns.sort(key=lambda item: (-item[0], item[1]))
    return {
        "tau_raw": np.ascontiguousarray([item[0] for item in columns], dtype=np.dtype("<f8")),
        "coefficients": np.ascontiguousarray(
            np.column_stack([item[2] for item in columns]), dtype=np.dtype("<c16")
        ),
        "original_eigensolver_columns": tuple(item[1] for item in columns),
        "phase_anchor_raw_mode_indices": tuple(item[3] for item in columns),
        "canonical_indices": tuple(range(dimension)),
    }


def _canonical_te_basis(
    t_matrix: object,
    d_matrix: object,
    raw_mode_indices: Sequence[int],
) -> dict[str, object]:
    t_raw = np.asarray(t_matrix, dtype=complex)
    d_raw = np.asarray(d_matrix, dtype=complex)
    t_value = (t_raw + t_raw.conj().T) / 2.0 if t_raw.ndim == 2 else t_raw
    d_value = (d_raw + d_raw.conj().T) / 2.0 if d_raw.ndim == 2 else d_raw
    raw_indices = tuple(raw_mode_indices)
    dimension = len(raw_indices)
    base: dict[str, object] = {
        "T": t_value,
        "D": d_value,
        "D_condition": None,
        "tau_raw": np.empty((0,), dtype=float),
        "tau_display": np.empty((0,), dtype=float),
        "coefficients": np.empty((dimension, 0), dtype=complex),
        "residuals": np.empty((0,), dtype=float),
        "residual_records": (),
        "gaps": np.empty((0,), dtype=float),
        "original_eigensolver_columns": (),
        "phase_anchor_raw_mode_indices": (),
        "canonical_indices": (),
        "passed": False,
        "reason_codes": (),
    }
    if (
        t_value.shape != (dimension, dimension)
        or d_value.shape != (dimension, dimension)
        or not np.all(np.isfinite(t_value))
        or not np.all(np.isfinite(d_value))
    ):
        base["reason_codes"] = ("canonical-matrix-invalid",)
        return base
    d_eigenvalues = np.linalg.eigvalsh(d_value)
    if np.any(d_eigenvalues <= 0.0):
        condition = math.inf
    else:
        condition = float(d_eigenvalues[-1] / d_eigenvalues[0])
    base["D_condition"] = condition
    if not math.isfinite(condition) or condition > _GRAM_CONDITION_LIMIT:
        base["reason_codes"] = ("canonical-D-not-spd-or-conditioned",)
        return base
    try:
        tau, coefficients = scipy_linalg.eigh(t_value, d_value, check_finite=True)
        canonical = _canonicalize_eigenpairs(tau, coefficients, d_value, raw_indices)
    except (ValueError, scipy_linalg.LinAlgError) as error:
        base["reason_codes"] = (f"canonical-eigensolve-failed:{type(error).__name__}",)
        return base
    tau_sorted = np.asarray(canonical["tau_raw"])
    vectors = np.asarray(canonical["coefficients"])
    residual_values: list[float] = []
    residual_records: list[dict[str, object]] = []
    reasons: list[str] = []
    for column, tau_value in enumerate(tau_sorted):
        vector = vectors[:, column]
        numerator = float(np.linalg.norm(t_value @ vector - tau_value * (d_value @ vector), 2))
        denominator = float(
            (np.linalg.norm(t_value, 2) + abs(tau_value) * np.linalg.norm(d_value, 2))
            * np.linalg.norm(vector, 2)
        )
        residual = _normalized_generalized_residual(numerator, denominator)
        residual_records.append(
            {
                "canonical_index": column,
                "numerator": _finite_or_none(numerator),
                "denominator": _finite_or_none(denominator),
                "residual": residual["residual"],
                "reason": residual["reason"],
            }
        )
        if residual["reason"] is not None:
            reasons.append(str(residual["reason"]))
            residual_values.append(0.0)
        else:
            residual_value = float(residual["residual"])
            residual_values.append(residual_value)
            if residual_value > _CANONICAL_RESIDUAL_LIMIT:
                reasons.append("canonical-residual-too-large")
        if not math.isfinite(float(tau_value)) or not (-1e-12 <= tau_value <= 1.0 + 1e-12):
            reasons.append("canonical-tau-out-of-range")
    gaps = np.diff(tau_sorted) * -1.0
    for upper, lower in zip(tau_sorted[:-1], tau_sorted[1:], strict=True):
        if lower >= upper - _CANONICAL_GAP:
            reasons.append("canonical-tau-gap-not-unique")
            break
    base.update(
        {
            "tau_raw": tau_sorted,
            "tau_display": np.clip(tau_sorted, 0.0, 1.0),
            "coefficients": vectors,
            "residuals": np.ascontiguousarray(residual_values, dtype=np.dtype("<f8")),
            "residual_records": tuple(residual_records),
            "gaps": np.ascontiguousarray(gaps, dtype=np.dtype("<f8")),
            "original_eigensolver_columns": canonical["original_eigensolver_columns"],
            "phase_anchor_raw_mode_indices": canonical["phase_anchor_raw_mode_indices"],
            "canonical_indices": canonical["canonical_indices"],
            "passed": not reasons,
            "reason_codes": tuple(dict.fromkeys(reasons)),
        }
    )
    return base


def _te_product_matrices(
    sampled: Mapping[tuple[int, str], np.ndarray],
    mode_indices: Sequence[int],
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    dimension = len(mode_indices)
    t_matrix = np.empty((dimension, dimension), dtype=complex)
    d_matrix = np.empty((dimension, dimension), dtype=complex)
    for row, first in enumerate(mode_indices):
        for column, second in enumerate(mode_indices):
            ex_product = np.conj(sampled[(first, "Ex")]) * sampled[(second, "Ex")]
            ey_product = np.conj(sampled[(first, "Ey")]) * sampled[(second, "Ey")]
            t_matrix[row, column] = _integrate_2d(ex_product, x_um, y_um)
            d_matrix[row, column] = _integrate_2d(ex_product + ey_product, x_um, y_um)
    return t_matrix, d_matrix


def _combined_fields(
    sampled: Mapping[tuple[int, str], np.ndarray],
    mode_indices: Sequence[int],
    coefficients: np.ndarray,
    canonical_index: int,
) -> dict[str, np.ndarray]:
    return {
        component: np.einsum(
            "i,iyx->yx",
            coefficients[:, canonical_index],
            np.stack([sampled[(index, component)] for index in mode_indices]),
        )
        for component, _ in _FIELD_COMPONENTS
    }


def _realized_core_mask_and_epsilon(
    bundle: BundleEvidence,
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Realize the validated case's material regions on one explicit (y,x) grid."""
    _require_bundle(bundle, "bundle")
    input_record = _deep_thaw(bundle.input_record)
    if not isinstance(input_record, dict):
        raise ValueError("bundle input record cannot be reconstructed for canonical metrics")
    case = validate_case(input_record)
    regions = build_regions(case)
    x_grid, y_grid = np.meshgrid(x_um, y_um, indexing="xy")
    cladding_index = float(case.materials["cladding_refractive_index"])
    epsilon = np.full(x_grid.shape, cladding_index**2, dtype=float)
    core_mask = np.zeros(x_grid.shape, dtype=bool)
    for name, polygon in regions.polygons.items():
        mask = np.asarray(intersects_xy(polygon, x_grid, y_grid), dtype=bool)
        core_mask |= mask
        epsilon[mask] = float(regions.indices[name]) ** 2
    realized = unary_union(tuple(regions.polygons.values()))
    if realized.is_empty or not realized.is_valid:
        raise ValueError("realized canonical core polygon is invalid")
    return epsilon, core_mask


def _validate_sampled_canonical_metric_values(
    effective_area: float,
    confinement: float,
    te_fraction: float,
) -> None:
    values = (effective_area, confinement, te_fraction)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("canonical sampled metric is non-finite")
    if effective_area <= 0.0 or not (0.0 <= confinement <= 1.0) or not (
        0.0 <= te_fraction <= 1.0
    ):
        raise ValueError("canonical sampled metric is outside its physical range")


def _sampled_canonical_metrics(
    bundle: BundleEvidence,
    fields: Mapping[str, np.ndarray],
    x_um: np.ndarray,
    y_um: np.ndarray,
) -> dict[str, float]:
    """Recompute the frozen sampled scalar formulas for one canonical field."""
    epsilon, core_mask = _realized_core_mask_and_epsilon(bundle, x_um, y_um)
    transverse_intensity = np.abs(fields["Ex"]) ** 2 + np.abs(fields["Ey"]) ** 2
    total_electric_intensity = transverse_intensity + np.abs(fields["Ez"]) ** 2
    transverse_integral = _integrate_2d(transverse_intensity, x_um, y_um).real
    fourth_integral = _integrate_2d(transverse_intensity**2, x_um, y_um).real
    ex_integral = _integrate_2d(np.abs(fields["Ex"]) ** 2, x_um, y_um).real
    weighted_total = _integrate_2d(epsilon * total_electric_intensity, x_um, y_um).real
    weighted_core = _integrate_2d(
        np.where(core_mask, epsilon * total_electric_intensity, 0.0),
        x_um,
        y_um,
    ).real
    if min(transverse_integral, fourth_integral, weighted_total) <= 0.0:
        raise ValueError("canonical sampled metric denominator is non-positive")
    effective_area = transverse_integral**2 / fourth_integral
    confinement = weighted_core / weighted_total
    te_fraction = ex_integral / transverse_integral
    _validate_sampled_canonical_metric_values(effective_area, confinement, te_fraction)
    return {
        "effective_area_um2": float(effective_area),
        "confinement": float(confinement),
        "te_fraction": float(te_fraction),
    }


def _canonical_overlap_records(
    left: BundleEvidence,
    left_indices: Sequence[int],
    left_coefficients: object,
    right: BundleEvidence,
    right_indices: Sequence[int],
    right_coefficients: object,
    grid_points: int,
) -> tuple[dict[str, object], ...]:
    left_indices = tuple(left_indices)
    right_indices = tuple(right_indices)
    left_coefficients = np.asarray(left_coefficients, dtype=complex)
    right_coefficients = np.asarray(right_coefficients, dtype=complex)
    if len(left_indices) != len(right_indices) or left_coefficients.shape != right_coefficients.shape:
        raise ValueError("canonical coefficient dimensions must match")
    dimension = len(left_indices)
    if left_coefficients.shape != (dimension, dimension):
        raise ValueError("canonical coefficient matrix must be square")
    x_um, y_um, left_sampled = _sample_fields(left, left_indices, grid_points)
    _, _, right_sampled = _sample_fields(right, right_indices, grid_points)
    records: list[dict[str, object]] = []
    for canonical_index in range(dimension):
        overlap = _power_overlap_from_sampled(
            _combined_fields(left_sampled, left_indices, left_coefficients, canonical_index),
            _combined_fields(right_sampled, right_indices, right_coefficients, canonical_index),
            x_um,
            y_um,
        )
        records.append(
            {
                "canonical_index": canonical_index,
                "grid_points": grid_points,
                "cross_product": overlap["cross_product"],
                "left_self_product": overlap["left_self_product"],
                "right_self_product": overlap["right_self_product"],
                "raw_overlap": overlap["raw_overlap"],
                "overlap": overlap["overlap"],
                "phase_rotation": overlap["phase_rotation"],
                "passed": overlap["stable"],
                "reason_codes": overlap["reason_codes"],
                "canonical_metrics": {},
                "subspace_status": "stable-subspace",
            }
        )
    if not all(record["passed"] for record in records):
        for record in records:
            record["canonical_metrics"] = None
    return tuple(records)


def _persist_subspace(root: Path, record: Mapping[str, object]) -> dict[str, object]:
    array_names = (
        "left_gram",
        "right_gram",
        "cross",
        "whitened_cross",
        "U",
        "sigma_raw",
        "sigma_display",
        "Vh",
    )
    arrays = {name: np.asarray(record[name]) for name in array_names}
    return {
        **{
            name: encode_raw_diagnostic_array_ref(root, arrays[name])
            for name in array_names
        },
        "arrays_valid": all(np.all(np.isfinite(array)) for array in arrays.values()),
        "left_condition": _finite_or_none(record["left_condition"]),
        "right_condition": _finite_or_none(record["right_condition"]),
        "passed": record["passed"],
        "field_stable": record["stable"],
        "stable": False,
        "reason_codes": record["reason_codes"],
    }


def _persist_canonical(root: Path, record: Mapping[str, object]) -> dict[str, object]:
    array_names = (
        "T",
        "D",
        "tau_raw",
        "tau_display",
        "coefficients",
        "residuals",
        "gaps",
    )
    arrays = {name: np.asarray(record[name]) for name in array_names}
    return {
        **{
            name: encode_raw_diagnostic_array_ref(root, arrays[name])
            for name in array_names
        },
        "arrays_valid": all(np.all(np.isfinite(array)) for array in arrays.values()),
        "D_condition": _finite_or_none(record["D_condition"]),
        "residual_records": record["residual_records"],
        "original_eigensolver_columns": record["original_eigensolver_columns"],
        "phase_anchor_raw_mode_indices": record["phase_anchor_raw_mode_indices"],
        "canonical_indices": record["canonical_indices"],
        "passed": record["passed"],
        "reason_codes": record["reason_codes"],
    }


def _full_overlap_grid(
    left: BundleEvidence,
    right: BundleEvidence,
    grid_points: int,
) -> tuple[dict[str, object], dict[tuple[int, str], np.ndarray], dict[tuple[int, str], np.ndarray]]:
    indices = tuple(range(_MODE_COUNT))
    x_um, y_um, left_sampled = _sample_fields(left, indices, grid_points)
    _, _, right_sampled = _sample_fields(right, indices, grid_points)
    raw_overlap = np.full((_MODE_COUNT, _MODE_COUNT), np.nan, dtype=float)
    clipped_overlap = np.full_like(raw_overlap, np.nan)
    valid = np.zeros_like(raw_overlap)
    cross = np.full((_MODE_COUNT, _MODE_COUNT), complex(np.nan, np.nan), dtype=complex)
    phase = np.full((_MODE_COUNT, _MODE_COUNT), complex(np.nan, np.nan), dtype=complex)
    left_self_raw = np.empty((_MODE_COUNT,), dtype=complex)
    right_self_raw = np.empty((_MODE_COUNT,), dtype=complex)
    reason_records: list[dict[str, object]] = []
    for index in indices:
        fields = _mode_field_view(left_sampled, index)
        left_self_raw[index] = _power_product(fields, fields, x_um, y_um)
        fields = _mode_field_view(right_sampled, index)
        right_self_raw[index] = _power_product(fields, fields, x_um, y_um)
    for left_index in indices:
        for right_index in indices:
            cross_value = _power_product(
                _mode_field_view(left_sampled, left_index),
                _mode_field_view(right_sampled, right_index),
                x_um,
                y_um,
            )
            record = _overlap_from_products(
                cross_value,
                left_self_raw[left_index],
                right_self_raw[right_index],
            )
            cross[left_index, right_index] = cross_value
            if record["raw_overlap"] is not None:
                raw_overlap[left_index, right_index] = record["raw_overlap"]
            if record["overlap"] is not None and not record["reason_codes"]:
                clipped_overlap[left_index, right_index] = record["overlap"]
                valid[left_index, right_index] = 1.0
            if record["phase_rotation"] is not None:
                phase_record = record["phase_rotation"]
                phase[left_index, right_index] = complex(phase_record["real"], phase_record["imag"])
            if record["reason_codes"]:
                reason_records.append(
                    {
                        "left_raw_mode_index": left_index,
                        "right_raw_mode_index": right_index,
                        "reason_codes": record["reason_codes"],
                    }
                )
    left_self_valid = np.isfinite(left_self_raw.real) & np.isfinite(left_self_raw.imag)
    right_self_valid = np.isfinite(right_self_raw.real) & np.isfinite(right_self_raw.imag)
    return (
        {
            "grid_points": grid_points,
            "window_um": [-1.9, 1.9, -1.9, 1.9],
            "raw_overlap_array": raw_overlap,
            "overlap_array": clipped_overlap,
            "valid_array": valid,
            "cross_product_array": cross,
            "phase_rotation_array": phase,
            "left_self_product_array": left_self_raw,
            "right_self_product_array": right_self_raw,
            "left_self_valid_array": left_self_valid.astype(float),
            "right_self_valid_array": right_self_valid.astype(float),
            "invalid_pairs": tuple(reason_records),
        },
        left_sampled,
        right_sampled,
    )


def _persist_overlap_grid(root: Path, record: Mapping[str, object]) -> dict[str, object]:
    return {
        "grid_points": record["grid_points"],
        "window_um": record["window_um"],
        "raw_overlap": encode_raw_diagnostic_array_ref(root, record["raw_overlap_array"]),
        "overlap": encode_raw_diagnostic_array_ref(root, record["overlap_array"]),
        "valid": encode_array_ref(root, record["valid_array"]),
        "cross_product": encode_raw_diagnostic_array_ref(root, record["cross_product_array"]),
        "phase_rotation": encode_raw_diagnostic_array_ref(root, record["phase_rotation_array"]),
        "left_self_product": encode_raw_diagnostic_array_ref(
            root, record["left_self_product_array"]
        ),
        "right_self_product": encode_raw_diagnostic_array_ref(
            root, record["right_self_product_array"]
        ),
        "left_self_valid": encode_array_ref(root, record["left_self_valid_array"]),
        "right_self_valid": encode_array_ref(root, record["right_self_valid_array"]),
        "invalid_pairs": record["invalid_pairs"],
    }


def _canonical_cluster_evidence(
    root: Path,
    left: BundleEvidence,
    right: BundleEvidence,
    left_indices: Sequence[int],
    right_indices: Sequence[int],
    sampled_by_grid: Mapping[int, tuple[Mapping[tuple[int, str], np.ndarray], Mapping[tuple[int, str], np.ndarray]]],
) -> dict[str, object]:
    bases: dict[str, dict[str, dict[str, object]]] = {"left": {}, "right": {}}
    raw_bases: dict[tuple[str, int], dict[str, object]] = {}
    reasons: list[str] = []
    for grid_points in _COMMON_GRID_POINTS:
        axis, _, _ = _common_axes(grid_points)
        left_sampled, right_sampled = sampled_by_grid[grid_points]
        for side, sampled, indices in (
            ("left", left_sampled, left_indices),
            ("right", right_sampled, right_indices),
        ):
            t_matrix, d_matrix = _te_product_matrices(sampled, indices, axis, axis)
            basis = _canonical_te_basis(t_matrix, d_matrix, indices)
            raw_bases[(side, grid_points)] = basis
            bases[side][str(grid_points)] = _persist_canonical(root, basis)
            reasons.extend(str(reason) for reason in basis["reason_codes"])
    endpoint_pairings: dict[str, tuple[dict[str, object], ...]] = {}
    cross_level_pairings: dict[str, tuple[dict[str, object], ...]] = {}
    for side, bundle, indices in (("left", left, left_indices), ("right", right, right_indices)):
        first = raw_bases[(side, 161)]
        second = raw_bases[(side, 81)]
        if first["passed"] and second["passed"]:
            records = _canonical_overlap_records(
                bundle,
                indices,
                first["coefficients"],
                bundle,
                indices,
                second["coefficients"],
                81,
            )
        else:
            records = ()
        endpoint_pairings[side] = records
        if records and not all(record["passed"] for record in records):
            reasons.append("canonical-endpoint-cross-grid-overlap")
    for grid_points in _COMMON_GRID_POINTS:
        first = raw_bases[("left", grid_points)]
        second = raw_bases[("right", grid_points)]
        if first["passed"] and second["passed"]:
            records = _canonical_overlap_records(
                left,
                left_indices,
                first["coefficients"],
                right,
                right_indices,
                second["coefficients"],
                grid_points,
            )
        else:
            records = ()
        cross_level_pairings[str(grid_points)] = records
        if records and not all(record["passed"] for record in records):
            reasons.append("canonical-cross-level-overlap")
    passed = not reasons and all(
        raw_bases[(side, grid_points)]["passed"]
        for side in ("left", "right")
        for grid_points in _COMMON_GRID_POINTS
    )
    canonical_metrics: dict[str, dict[str, tuple[dict[str, object], ...]]] | None = None
    if passed:
        canonical_metrics = {"left": {}, "right": {}}
        try:
            for side, bundle, indices in (
                ("left", left, left_indices),
                ("right", right, right_indices),
            ):
                for grid_points in _COMMON_GRID_POINTS:
                    axis, _, _ = _common_axes(grid_points)
                    sampled = sampled_by_grid[grid_points][0 if side == "left" else 1]
                    coefficients = np.asarray(raw_bases[(side, grid_points)]["coefficients"])
                    canonical_metrics[side][str(grid_points)] = tuple(
                        {
                            "canonical_index": canonical_index,
                            **_sampled_canonical_metrics(
                                bundle,
                                _combined_fields(
                                    sampled,
                                    indices,
                                    coefficients,
                                    canonical_index,
                                ),
                                axis,
                                axis,
                            ),
                        }
                        for canonical_index in range(len(indices))
                    )
        except (TypeError, ValueError, OverflowError):
            reasons.append("canonical-metrics-invalid")
            canonical_metrics = None
            passed = False
    return {
        "left_raw_mode_indices": tuple(left_indices),
        "right_raw_mode_indices": tuple(right_indices),
        "bases": bases,
        "endpoint_cross_grid_pairings": endpoint_pairings,
        "cross_level_pairings": cross_level_pairings,
        "stable_subspace": True,
        "canonical_individuals_stable": passed,
        "canonical_metrics": canonical_metrics,
        "passed": passed,
        "reason_codes": tuple(dict.fromkeys(reasons)),
    }


def track_adjacent_modes(
    left: BundleEvidence,
    right: BundleEvidence,
    evidence_root: Path,
) -> dict[str, object]:
    """Track all eight returned modes between adjacent validated bundles."""
    _require_bundle(left, "left")
    _require_bundle(right, "right")
    if left.case_id != right.case_id:
        raise ValueError("adjacent mode tracking requires the same case_id")
    root = Path(evidence_root)
    root.mkdir(parents=True, exist_ok=True)
    left_clusters = _mode_clusters(left.modes)
    right_clusters = _mode_clusters(right.modes)
    overlap_raw: dict[int, dict[str, object]] = {}
    sampled_by_grid: dict[
        int,
        tuple[Mapping[tuple[int, str], np.ndarray], Mapping[tuple[int, str], np.ndarray]],
    ] = {}
    overlap_grids: dict[str, dict[str, object]] = {}
    measurement_reasons: list[str] = []
    for grid_points in _COMMON_GRID_POINTS:
        grid_record, left_sampled, right_sampled = _full_overlap_grid(left, right, grid_points)
        overlap_raw[grid_points] = grid_record
        sampled_by_grid[grid_points] = (left_sampled, right_sampled)
        overlap_grids[str(grid_points)] = _persist_overlap_grid(root, grid_record)
        if grid_record["invalid_pairs"]:
            measurement_reasons.append("power-overlap-invalid")
    individual_scores = _eligible_raw_overlap_scores(
        overlap_raw[161]["raw_overlap_array"],
        overlap_raw[81]["raw_overlap_array"],
        overlap_raw[161]["valid_array"],
        overlap_raw[81]["valid_array"],
    )
    left_order = tuple(index for cluster in left_clusters for index in cluster)
    right_order = tuple(index for cluster in right_clusters for index in cluster)
    ordered_individual_scores = individual_scores[np.ix_(left_order, right_order)]
    ambiguities = list(_identity_ambiguities(left_clusters, right_clusters, ordered_individual_scores))
    reverse = _identity_ambiguities(
        right_clusters,
        left_clusters,
        ordered_individual_scores.T,
        side="right",
    )
    ambiguities.extend(reverse)
    conclusion_left = {
        mode.raw_mode_index for mode in left.modes if mode.bound
    } or {
        max(left.modes, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index)).raw_mode_index
    }
    conclusion_right = {
        mode.raw_mode_index for mode in right.modes if mode.bound
    } or {
        max(right.modes, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index)).raw_mode_index
    }
    for ambiguity in ambiguities:
        relevant_indices = conclusion_left if ambiguity["side"] == "left" else conclusion_right
        ambiguity["conclusion_relevant"] = ambiguity["raw_mode_index"] in relevant_indices

    cluster_edges: list[dict[str, object]] = []
    edge_lookup: dict[tuple[int, int], dict[str, object]] = {}
    scores = np.full((len(left_clusters), len(right_clusters)), np.nan, dtype=float)
    for left_cluster_index, left_indices in enumerate(left_clusters):
        for right_cluster_index, right_indices in enumerate(right_clusters):
            edge: dict[str, object] = {
                "left_cluster_index": left_cluster_index,
                "right_cluster_index": right_cluster_index,
                "left_raw_mode_indices": left_indices,
                "right_raw_mode_indices": right_indices,
                "dimension": len(left_indices),
                "q": None,
                "eligible": False,
                "field_stable": False,
                "stable": False,
                "grids": {},
                "reason_codes": (),
            }
            if len(left_indices) != len(right_indices):
                edge["reason_codes"] = ("cluster-dimension-mismatch",)
            elif len(left_indices) == 1:
                left_index = left_indices[0]
                right_index = right_indices[0]
                q = float(individual_scores[left_index, right_index])
                if math.isfinite(q):
                    edge["q"] = q
                    edge["eligible"] = q > _REAL_EDGE_THRESHOLD
                    edge["field_stable"] = q >= _OVERLAP_STABILITY_THRESHOLD
                else:
                    edge["reason_codes"] = ("power-overlap-invalid",)
                edge["grids"] = {
                    str(grid_points): {
                        "raw_overlap": _finite_or_none(
                            overlap_raw[grid_points]["raw_overlap_array"][left_index, right_index]
                        ),
                        "overlap": _finite_or_none(
                            overlap_raw[grid_points]["overlap_array"][left_index, right_index]
                        ),
                        "phase_rotation": _finite_complex_or_none(
                            overlap_raw[grid_points]["phase_rotation_array"][left_index, right_index]
                        ),
                    }
                    for grid_points in _COMMON_GRID_POINTS
                }
            else:
                grid_records: dict[str, dict[str, object]] = {}
                raw_grid_records: list[dict[str, object]] = []
                for grid_points in _COMMON_GRID_POINTS:
                    axis, _, _ = _common_axes(grid_points)
                    left_sampled, right_sampled = sampled_by_grid[grid_points]
                    matrices = _cluster_product_matrices(
                        left_indices,
                        right_indices,
                        left_sampled,
                        right_sampled,
                        axis,
                        axis,
                    )
                    subspace = _subspace_from_product_matrices(*matrices)
                    raw_grid_records.append(subspace)
                    grid_records[str(grid_points)] = _persist_subspace(root, subspace)
                edge["grids"] = grid_records
                reasons = tuple(
                    dict.fromkeys(
                        reason
                        for record in raw_grid_records
                        for reason in record["reason_codes"]
                    )
                )
                edge["reason_codes"] = reasons
                if all(record["passed"] for record in raw_grid_records):
                    q = float(min(np.min(record["sigma_raw"]) for record in raw_grid_records))
                    edge["q"] = q
                    edge["eligible"] = q > _REAL_EDGE_THRESHOLD
                    edge["field_stable"] = q >= _OVERLAP_STABILITY_THRESHOLD
                elif reasons:
                    measurement_reasons.extend(reasons)
            if edge["q"] is not None:
                scores[left_cluster_index, right_cluster_index] = edge["q"]
            cluster_edges.append(edge)
            edge_lookup[(left_cluster_index, right_cluster_index)] = edge

    assignments = list(_maximum_weight_cluster_assignment(left_clusters, right_clusters, scores))
    left_modes = {mode.raw_mode_index: mode for mode in left.modes}
    right_modes = {mode.raw_mode_index: mode for mode in right.modes}
    canonical_clusters: list[dict[str, object]] = []
    for assignment in assignments:
        assignment["track_id"] = None
        if assignment["dummy"]:
            assignment["bottleneck"] = None
            assignment["phase_rotations"] = None
            assignment["stable"] = False
            assignment["identity_resolved"] = False
            continue
        left_indices = assignment["left_raw_mode_indices"]
        right_indices = assignment["right_raw_mode_indices"]
        bottleneck = _bottleneck_assignment(left_indices, right_indices, left_modes, right_modes)
        assignment["bottleneck"] = bottleneck
        assignment["phase_rotations"] = {
            str(grid_points): tuple(
                {
                    "left_raw_mode_index": left_index,
                    "right_raw_mode_index": right_index,
                    "phase_rotation": encode_complex(
                        overlap_raw[grid_points]["phase_rotation_array"][left_index, right_index]
                    ),
                }
                for left_index, right_index in bottleneck["pairs"]
            )
            for grid_points in _COMMON_GRID_POINTS
        }
        edge = edge_lookup[(assignment["left_cluster_index"], assignment["right_cluster_index"])]
        has_ambiguity = any(
            (
                ambiguity["side"] == "left"
                and ambiguity["raw_mode_index"] in left_indices
            )
            or (
                ambiguity["side"] == "right"
                and ambiguity["raw_mode_index"] in right_indices
            )
            for ambiguity in ambiguities
        )
        assignment["identity_resolved"] = bool(bottleneck["passed"] and not has_ambiguity)
        assignment["stable"] = bool(edge["field_stable"] and bottleneck["passed"])
        edge["stable"] = assignment["stable"]
        if len(left_indices) > 1:
            for grid_record in edge["grids"].values():
                grid_record["stable"] = bool(
                    grid_record["field_stable"] and bottleneck["passed"]
                )
        if len(left_indices) > 1 and assignment["stable"]:
            canonical = _canonical_cluster_evidence(
                root,
                left,
                right,
                left_indices,
                right_indices,
                sampled_by_grid,
            )
            canonical_clusters.append(canonical)
            if not canonical["passed"]:
                measurement_reasons.extend(canonical["reason_codes"])
                assignment["stable"] = False

    matched_left = {
        index
        for assignment in assignments
        if assignment["identity_resolved"]
        for index in assignment["left_raw_mode_indices"]
    }
    matched_right = {
        index
        for assignment in assignments
        if assignment["identity_resolved"]
        for index in assignment["right_raw_mode_indices"]
    }
    unresolved_left = tuple(sorted(conclusion_left - matched_left))
    unresolved_right = tuple(sorted(conclusion_right - matched_right))
    conclusion_ambiguities = tuple(
        ambiguity for ambiguity in ambiguities if ambiguity["conclusion_relevant"]
    )
    identity_resolved = not conclusion_ambiguities and not unresolved_left and not unresolved_right
    tracking_reasons: list[str] = []
    if conclusion_ambiguities:
        tracking_reasons.append("mode-identity-ambiguous")
    if unresolved_left or unresolved_right:
        tracking_reasons.append("mode-identity-unresolved")
    measurement_reasons = list(dict.fromkeys(measurement_reasons))
    return {
        "schema_version": 1,
        "kind": "progressive-s1-adjacent-mode-tracking",
        "left": {
            "case_id": left.case_id,
            "level_id": left.level_id,
            "manifest_sha256": left.manifest_sha256,
        },
        "right": {
            "case_id": right.case_id,
            "level_id": right.level_id,
            "manifest_sha256": right.manifest_sha256,
        },
        "common_window_um": [-1.9, 1.9, -1.9, 1.9],
        "common_grid_points": (161, 81),
        "left_clusters": left_clusters,
        "right_clusters": right_clusters,
        "overlap_grids": overlap_grids,
        "cluster_edges": tuple(cluster_edges),
        "assignments": tuple(assignments),
        "ambiguities": tuple(ambiguities),
        "unresolved_conclusion_left": unresolved_left,
        "unresolved_conclusion_right": unresolved_right,
        "identity_resolved": identity_resolved,
        "tracking_status": "resolved" if identity_resolved else "identity-unresolved",
        "tracking_reason_codes": tuple(tracking_reasons),
        "canonical_clusters": tuple(canonical_clusters),
        "measurement_status": "measurement-invalid" if measurement_reasons else "accepted",
        "measurement_reason_codes": tuple(measurement_reasons),
        "modal_coverage": "search-window-limited",
    }


def build_mode_tracks(
    bundles: Sequence[BundleEvidence],
    evidence_root: Path,
    *,
    initial_track_ids: Mapping[tuple[int, ...], str] | None = None,
    next_track_index: int = 0,
) -> dict[str, object]:
    """Build global deterministic track IDs from adjacent cluster assignments."""
    ordered = tuple(bundles)
    if not ordered:
        raise ValueError("at least one validated bundle is required")
    for bundle in ordered:
        _require_bundle(bundle, "bundle")
    if len({bundle.case_id for bundle in ordered}) != 1:
        raise ValueError("global mode tracks cannot mix case IDs")
    tracks: dict[str, dict[str, object]] = {}
    active_by_cluster: dict[tuple[int, ...], str] = {}
    if type(next_track_index) is not int or next_track_index < 0:
        raise ValueError("next track index must be a non-negative integer")
    next_track = next_track_index
    used_track_ids: set[str] = set()

    def new_track_id() -> str:
        nonlocal next_track
        while True:
            track_id = f"track-{next_track:03d}"
            next_track += 1
            if track_id not in used_track_ids:
                used_track_ids.add(track_id)
                return track_id

    def endpoint(bundle: BundleEvidence, cluster: Sequence[int], track_id: str) -> dict[str, object]:
        modes = {mode.raw_mode_index: mode for mode in bundle.modes}
        return {
            "track_id": track_id,
            "level_id": bundle.level_id,
            "manifest_sha256": bundle.manifest_sha256,
            "bundle_status": bundle.bundle_status,
            "reason_codes": tuple(bundle.reason_codes),
            "raw_mode_indices": tuple(cluster),
            "members": tuple(
                {
                    "raw_mode_index": raw_mode_index,
                    "n_eff": encode_complex(modes[raw_mode_index].n_eff),
                    "bound": modes[raw_mode_index].bound,
                    "effective_area_um2": modes[raw_mode_index].effective_area_um2,
                    "confinement": modes[raw_mode_index].confinement,
                    "te_fraction": modes[raw_mode_index].te_fraction,
                    "power_w": modes[raw_mode_index].power_w,
                    "power_error": modes[raw_mode_index].power_error,
                    "eigenpair_residual": modes[raw_mode_index].eigenpair_residual,
                }
                for raw_mode_index in cluster
            ),
        }

    first_clusters = _mode_clusters(ordered[0].modes)
    inherited = {} if initial_track_ids is None else dict(initial_track_ids)
    if inherited and set(inherited) != set(first_clusters):
        raise ValueError("initial track IDs must exactly cover the first endpoint clusters")
    if (
        any(not isinstance(track_id, str) or not track_id for track_id in inherited.values())
        or len(set(inherited.values())) != len(inherited)
    ):
        raise ValueError("initial track IDs must be unique non-empty strings")
    used_track_ids.update(inherited.values())
    for cluster in first_clusters:
        track_id = inherited[cluster] if cluster in inherited else new_track_id()
        first_endpoint = endpoint(ordered[0], cluster, track_id)
        tracks[track_id] = {"track_id": track_id, "endpoints": [first_endpoint]}
        active_by_cluster[cluster] = track_id
    seed_bound_modes = tuple(mode for mode in ordered[0].modes if mode.bound)
    seed_candidates = seed_bound_modes or tuple(ordered[0].modes)
    seed_mode = max(seed_candidates, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index))
    seed_cluster = next(cluster for cluster in first_clusters if seed_mode.raw_mode_index in cluster)
    seed_identity = {
        "track_id": active_by_cluster[seed_cluster],
        "raw_mode_index": seed_mode.raw_mode_index,
        "n_eff": encode_complex(seed_mode.n_eff),
        "role": "bound-principal" if seed_bound_modes else "cutoff-candidate",
        "spectral_scope": "returned-eight-mode-shift-invert-window",
    }
    comparisons: list[dict[str, object]] = []
    root = Path(evidence_root)
    for left, right in zip(ordered[:-1], ordered[1:], strict=True):
        comparison = track_adjacent_modes(left, right, root)
        comparisons.append(comparison)
        next_active: dict[tuple[int, ...], str] = {}
        matched_right: set[tuple[int, ...]] = set()
        for assignment in comparison["assignments"]:
            if not assignment["identity_resolved"]:
                continue
            left_cluster = tuple(assignment["left_raw_mode_indices"])
            right_cluster = tuple(assignment["right_raw_mode_indices"])
            track_id = active_by_cluster[left_cluster]
            assignment["track_id"] = track_id
            right_endpoint = endpoint(right, right_cluster, track_id)
            tracks[track_id]["endpoints"].append(right_endpoint)
            next_active[right_cluster] = track_id
            matched_right.add(right_cluster)
        for right_cluster in comparison["right_clusters"]:
            right_cluster = tuple(right_cluster)
            if right_cluster in matched_right:
                continue
            track_id = new_track_id()
            right_endpoint = endpoint(right, right_cluster, track_id)
            tracks[track_id] = {"track_id": track_id, "endpoints": [right_endpoint]}
            next_active[right_cluster] = track_id
        active_by_cluster = next_active
    return {
        "schema_version": 1,
        "kind": "progressive-s1-global-mode-tracks",
        "case_id": ordered[0].case_id,
        "modal_coverage": "search-window-limited",
        "bundle_levels": tuple(bundle.level_id for bundle in ordered),
        "seed_identity": seed_identity,
        "comparisons": tuple(comparisons),
        "tracks": tuple(tracks[track_id] for track_id in sorted(tracks)),
        "returned_bound_track_ids": tuple(
            track_id
            for track_id in sorted(tracks)
            if any(
                member["bound"]
                for endpoint_record in tracks[track_id]["endpoints"]
                for member in endpoint_record["members"]
            )
        ),
    }


_COMPARISON_PAIRS = MappingProxyType(
    {
        "identity": frozenset({("m1-coarse", "m1-medium")}),
        "mesh": frozenset(
            {
                ("m1-medium", "m1-fine"),
                ("m1-fine", "m1-ultrafine"),
            }
        ),
        "domain": frozenset(
            {
                ("m1-fine", "d6-fine"),
                ("d6-fine", "d8-fine"),
            }
        ),
        "order": frozenset({("m1-fine", "o2-fine")}),
    }
)
_UPPER_GATE_LIMITS = MappingProxyType(
    {
        "imaginary-neff": 1e-8,
        "eigen-residual": 1e-8,
        "power-normalization": 1e-6,
        "delta-neff": 1e-4,
        "effective-area-drift": 0.01,
        "confinement-drift": 0.01,
        "te-fraction-drift": 0.01,
    }
)
_UPPER_GATE_REASONS = MappingProxyType(
    {
        "imaginary-neff": "imaginary-neff-quality",
        "eigen-residual": "eigen-residual-quality",
        "power-normalization": "power-normalization-quality",
        "delta-neff": "neff-drift",
        "effective-area-drift": "effective-area-drift",
        "confinement-drift": "confinement-drift",
        "te-fraction-drift": "te-fraction-drift",
    }
)
_QUALITY_REASON_CODES = frozenset(
    {
        "imaginary-neff-quality",
        "eigen-residual-quality",
        "power-normalization-quality",
        "bundle-measurement-invalid",
        "power-overlap-invalid",
        "mode-identity-ambiguous",
        "mode-identity-unresolved",
        "canonical-individual-metrics-unidentifiable",
    }
)
_CANONICAL_FAILURE_FRAGMENTS = (
    "canonical",
    "gram",
    "subspace",
    "tau",
    "generalized-residual",
)
_COMMON_FAILURE_KEYS = MappingProxyType(
    {
        "artifact-file-set-contract": "artifact:file-set:v1",
        "artifact-manifest-contract": "artifact:manifest:v1",
        "artifact-input-contract": "artifact:canonical-input:v1",
        "artifact-fingerprint-contract": "artifact:fingerprint:v1",
        "artifact-environment-contract": "artifact:producer-environment:v1",
        "artifact-field-array-contract": "artifact:field-array:v1",
        "artifact-mode-index-contract": "artifact:mode-index:v1",
        "measurement-field-axis-contract": "measurement:field-axis:v1",
        "measurement-poynting-definition-contract": "measurement:poynting-definition:v1",
        "measurement-overlap-definition-contract": "measurement:overlap-definition:v1",
        "measurement-core-mask-definition-contract": "measurement:core-mask-definition:v1",
    }
)
_CLOSED_CASE_STATUSES = frozenset(
    {
        "accepted",
        "rejected-physics",
        "grid-sensitive",
        "sensitivity-failed",
        "measurement-invalid",
        "failed",
        "unsupported",
    }
)
_SCORE_CAP = 1e12


def _mapping_value(record: object, name: str, default: object = None) -> object:
    if isinstance(record, Mapping):
        return record.get(name, default)
    return getattr(record, name, default)


def _comparison_for_pair(
    tracks: Mapping[str, object], left_level: str, right_level: str
) -> Mapping[str, object] | None:
    for comparison in tracks.get("comparisons", ()):
        if not isinstance(comparison, Mapping):
            continue
        left = comparison.get("left", {})
        right = comparison.get("right", {})
        if (
            isinstance(left, Mapping)
            and isinstance(right, Mapping)
            and left.get("level_id") == left_level
            and right.get("level_id") == right_level
        ):
            return comparison
    return None


def _endpoint_by_level(track: Mapping[str, object], level_id: str) -> Mapping[str, object] | None:
    for endpoint in track.get("endpoints", ()):
        if isinstance(endpoint, Mapping) and endpoint.get("level_id") == level_id:
            return endpoint
    return None


def _member_by_raw(endpoint: Mapping[str, object], raw_index: int) -> Mapping[str, object]:
    for member in endpoint.get("members", ()):
        if isinstance(member, Mapping) and member.get("raw_mode_index") == raw_index:
            return member
    raise ValueError(f"track endpoint is missing raw mode index {raw_index}")


def _gate(
    case_id: str,
    track_id: str,
    kind: str,
    left_level: str,
    right_level: str,
    metric: str,
    observed: float | None,
    operator: str,
    threshold: float,
    passed: bool,
    reason_code: str,
) -> GateRecord:
    if observed is not None and not math.isfinite(observed):
        raise ValueError("GateRecord observed values must be finite or null")
    return GateRecord(
        case_id,
        track_id,
        kind,
        left_level,
        right_level,
        metric,
        observed,
        operator,
        threshold,
        bool(passed),
        reason_code,
    )


def _upper_gate(
    case_id: str,
    track_id: str,
    kind: str,
    left_level: str,
    right_level: str,
    metric: str,
    observed: float,
) -> GateRecord:
    value = float(observed)
    limit = _UPPER_GATE_LIMITS[metric]
    return _gate(
        case_id,
        track_id,
        kind,
        left_level,
        right_level,
        metric,
        value,
        "<=",
        limit,
        math.isfinite(value) and value <= limit,
        _UPPER_GATE_REASONS[metric],
    )


def _relative_metric_drift(left: float, right: float) -> float:
    if right == 0.0:
        return 0.0 if left == 0.0 else _SCORE_CAP
    return min(_SCORE_CAP, abs(left - right) / abs(right))


def _edge_for_assignment(
    comparison: Mapping[str, object], assignment: Mapping[str, object]
) -> Mapping[str, object] | None:
    left_indices = tuple(assignment.get("left_raw_mode_indices", ()))
    right_indices = tuple(assignment.get("right_raw_mode_indices", ()))
    for edge in comparison.get("cluster_edges", ()):
        if (
            isinstance(edge, Mapping)
            and tuple(edge.get("left_raw_mode_indices", ())) == left_indices
            and tuple(edge.get("right_raw_mode_indices", ())) == right_indices
        ):
            return edge
    return None


def _assignment_for_track(
    comparison: Mapping[str, object], track_id: str
) -> Mapping[str, object] | None:
    for assignment in comparison.get("assignments", ()):
        if isinstance(assignment, Mapping) and assignment.get("track_id") == track_id:
            return assignment
    return None


def _canonical_cluster_for_assignment(
    comparison: Mapping[str, object], assignment: Mapping[str, object]
) -> Mapping[str, object] | None:
    left_indices = tuple(assignment.get("left_raw_mode_indices", ()))
    right_indices = tuple(assignment.get("right_raw_mode_indices", ()))
    for cluster in comparison.get("canonical_clusters", ()):
        if (
            isinstance(cluster, Mapping)
            and tuple(cluster.get("left_raw_mode_indices", ())) == left_indices
            and tuple(cluster.get("right_raw_mode_indices", ())) == right_indices
        ):
            return cluster
    return None


def _canonical_scalar_gates(
    case_id: str,
    track_id: str,
    kind: str,
    left_level: str,
    right_level: str,
    cluster: Mapping[str, object],
) -> tuple[GateRecord, ...]:
    metrics = cluster.get("canonical_metrics")
    if not cluster.get("canonical_individuals_stable") or not isinstance(metrics, Mapping):
        return (
            _gate(
                case_id,
                track_id,
                kind,
                left_level,
                right_level,
                "canonical-individual-identifiability",
                None,
                "==",
                1.0,
                False,
                "canonical-individual-metrics-unidentifiable",
            ),
        )
    try:
        left_grids = metrics["left"]
        right_grids = metrics["right"]
        left_161 = tuple(left_grids["161"])
        left_81 = tuple(left_grids["81"])
        right_161 = tuple(right_grids["161"])
        right_81 = tuple(right_grids["81"])
    except (KeyError, TypeError):
        return (
            _gate(
                case_id,
                track_id,
                kind,
                left_level,
                right_level,
                "canonical-individual-identifiability",
                None,
                "==",
                1.0,
                False,
                "canonical-individual-metrics-unidentifiable",
            ),
        )
    records: list[GateRecord] = []
    if not (len(left_161) == len(left_81) == len(right_161) == len(right_81)):
        return (
            _gate(
                case_id,
                track_id,
                kind,
                left_level,
                right_level,
                "canonical-individual-identifiability",
                None,
                "==",
                1.0,
                False,
                "canonical-individual-metrics-unidentifiable",
            ),
        )
    for index, (l161, l81, r161, r81) in enumerate(
        zip(left_161, left_81, right_161, right_81, strict=True)
    ):
        canonical_track = f"{track_id}/canonical-{index}"
        for metric, key in (
            ("effective-area-drift", "effective_area_um2"),
            ("confinement-drift", "confinement"),
            ("te-fraction-drift", "te_fraction"),
        ):
            values = tuple(float(record[key]) for record in (l161, l81, r161, r81))
            if metric == "effective-area-drift":
                observed = (
                    _relative_metric_drift(values[0], values[2])
                    + _relative_metric_drift(values[1], values[0])
                    + _relative_metric_drift(values[3], values[2])
                )
            else:
                observed = (
                    abs(values[0] - values[2])
                    + abs(values[1] - values[0])
                    + abs(values[3] - values[2])
                )
            records.append(
                _upper_gate(
                    case_id,
                    canonical_track,
                    kind,
                    left_level,
                    right_level,
                    metric,
                    observed,
                )
            )
    return tuple(records)


def compare_tracks(
    tracks: object,
    comparison_kind: str,
    left_level: str,
    right_level: str,
) -> Sequence[GateRecord]:
    """Apply the frozen quality, identity, drift, overlap, and cutoff gates."""
    if not isinstance(tracks, Mapping):
        raise TypeError("tracks must be a mapping produced by build_mode_tracks")
    if comparison_kind not in _COMPARISON_PAIRS:
        raise ValueError(f"unknown comparison kind: {comparison_kind!r}")
    if (left_level, right_level) not in _COMPARISON_PAIRS[comparison_kind]:
        raise ValueError("comparison levels are not a frozen formal or rescue pair")
    case_id = tracks.get("case_id")
    if not isinstance(case_id, str) or not case_id:
        raise ValueError("tracks must carry a non-empty case_id")
    comparison = _comparison_for_pair(tracks, left_level, right_level)
    paired_tracks: list[tuple[Mapping[str, object], Mapping[str, object], Mapping[str, object]]] = []
    for track in tracks.get("tracks", ()):
        if not isinstance(track, Mapping):
            continue
        left = _endpoint_by_level(track, left_level)
        right = _endpoint_by_level(track, right_level)
        if left is not None and right is not None:
            paired_tracks.append((track, left, right))
    bound_pairs = [
        item
        for item in paired_tracks
        if any(bool(member.get("bound")) for endpoint in item[1:] for member in endpoint.get("members", ()))
    ]
    if bound_pairs:
        applicable = bound_pairs
    else:
        seed = tracks.get("seed_identity")
        seed_track_id = seed.get("track_id") if isinstance(seed, Mapping) else None
        if seed_track_id is None and paired_tracks:
            seed_track_id = max(
                paired_tracks,
                key=lambda item: max(
                    decode_complex(member["n_eff"]).real
                    for endpoint in item[1:]
                    for member in endpoint.get("members", ())
                ),
            )[0].get("track_id")
        applicable = [item for item in paired_tracks if item[0].get("track_id") == seed_track_id]
    records: list[GateRecord] = []
    for track, left, right in applicable:
        track_id = str(track.get("track_id"))
        assignment = _assignment_for_track(comparison, track_id) if comparison is not None else None
        if comparison is None or assignment is None or not assignment.get("identity_resolved"):
            records.append(
                _gate(
                    case_id,
                    track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    "mode-identity",
                    None,
                    "==",
                    1.0,
                    False,
                    "mode-identity-unresolved",
                )
            )
            continue
        left_indices = tuple(int(value) for value in assignment.get("left_raw_mode_indices", ()))
        right_indices = tuple(int(value) for value in assignment.get("right_raw_mode_indices", ()))
        bottleneck = assignment.get("bottleneck")
        raw_pairs = bottleneck.get("pairs", ()) if isinstance(bottleneck, Mapping) else ()
        pairs = tuple((int(a), int(b)) for a, b in raw_pairs)
        if not pairs and len(left_indices) == len(right_indices):
            pairs = tuple(zip(left_indices, right_indices, strict=True))
        paired_members = tuple(
            (_member_by_raw(left, left_raw), _member_by_raw(right, right_raw))
            for left_raw, right_raw in pairs
        )
        if not paired_members:
            records.append(
                _gate(
                    case_id,
                    track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    "mode-identity",
                    None,
                    "==",
                    1.0,
                    False,
                    "mode-identity-unresolved",
                )
            )
            continue
        for metric, observed in (
            (
                "imaginary-neff",
                max(abs(decode_complex(member["n_eff"]).imag) for pair in paired_members for member in pair),
            ),
            (
                "eigen-residual",
                max(float(member["eigenpair_residual"]) for pair in paired_members for member in pair),
            ),
            (
                "power-normalization",
                max(abs(float(member["power_error"])) for pair in paired_members for member in pair),
            ),
            (
                "delta-neff",
                max(
                    abs(decode_complex(right_member["n_eff"]) - decode_complex(left_member["n_eff"]))
                    for left_member, right_member in paired_members
                ),
            ),
        ):
            records.append(
                _upper_gate(
                    case_id,
                    track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    metric,
                    observed,
                )
            )
        for left_member, right_member in paired_members:
            left_bound = bool(left_member["bound"])
            right_bound = bool(right_member["bound"])
            member_track_id = (
                f"{track_id}/member-{int(left_member['raw_mode_index'])}"
                f"-{int(right_member['raw_mode_index'])}"
            )
            records.append(
                _gate(
                    case_id,
                    member_track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    "bound-classification",
                    0.0 if left_bound == right_bound else 1.0,
                    "==",
                    0.0,
                    left_bound == right_bound,
                    "bound-classification-crossing",
                )
            )
            if left_bound != right_bound or not left_bound:
                delta_neff = abs(
                    decode_complex(right_member["n_eff"])
                    - decode_complex(left_member["n_eff"])
                )
                cutoff_distance = min(
                    abs(decode_complex(member["n_eff"]).real - 1.44)
                    for member in (left_member, right_member)
                )
                cutoff_use = (
                    _SCORE_CAP
                    if cutoff_distance <= 1e-12
                    else min(_SCORE_CAP, max(1e-4, delta_neff) / cutoff_distance)
                )
                records.append(
                    _gate(
                        case_id,
                        member_track_id,
                        comparison_kind,
                        left_level,
                        right_level,
                        "cutoff-use",
                        cutoff_use,
                        "<",
                        1.0,
                        cutoff_use < 1.0,
                        "cutoff-sensitive",
                    )
                )
        edge = _edge_for_assignment(comparison, assignment)
        for grid_points in (161, 81):
            overlap: float | None = None
            if edge is not None:
                grids = edge.get("grids")
                grid = grids.get(str(grid_points)) if isinstance(grids, Mapping) else None
                if isinstance(grid, Mapping):
                    candidate = grid.get("overlap")
                    if candidate is None:
                        candidate = edge.get("q")
                    if candidate is not None:
                        overlap = float(candidate)
            records.append(
                _gate(
                    case_id,
                    track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    f"overlap-{grid_points}",
                    overlap,
                    ">=",
                    0.98,
                    overlap is not None and math.isfinite(overlap) and overlap >= 0.98,
                    "power-overlap-stability" if overlap is not None else "power-overlap-invalid",
                )
            )
        if len(paired_members) == 1:
            left_member, right_member = paired_members[0]
            scalar_observations = (
                (
                    "effective-area-drift",
                    _relative_metric_drift(
                        float(left_member["effective_area_um2"]),
                        float(right_member["effective_area_um2"]),
                    ),
                ),
                (
                    "confinement-drift",
                    abs(float(left_member["confinement"]) - float(right_member["confinement"])),
                ),
                (
                    "te-fraction-drift",
                    abs(float(left_member["te_fraction"]) - float(right_member["te_fraction"])),
                ),
            )
            records.extend(
                _upper_gate(
                    case_id,
                    track_id,
                    comparison_kind,
                    left_level,
                    right_level,
                    metric,
                    observed,
                )
                for metric, observed in scalar_observations
            )
        else:
            canonical = _canonical_cluster_for_assignment(comparison, assignment)
            if canonical is None:
                records.append(
                    _gate(
                        case_id,
                        track_id,
                        comparison_kind,
                        left_level,
                        right_level,
                        "canonical-individual-identifiability",
                        None,
                        "==",
                        1.0,
                        False,
                        "canonical-individual-metrics-unidentifiable",
                    )
                )
            else:
                records.extend(
                    _canonical_scalar_gates(
                        case_id,
                        track_id,
                        comparison_kind,
                        left_level,
                        right_level,
                        canonical,
                    )
                )
    if applicable and not bound_pairs:
        relevant = [record for record in records if record.metric == "cutoff-use"]
        far_from_cutoff = bool(relevant) and all(record.passed for record in relevant)
        records.append(
            _gate(
                case_id,
                str(applicable[0][0].get("track_id")),
                comparison_kind,
                left_level,
                right_level,
                "requested-bound-track",
                0.0,
                ">=",
                1.0,
                not far_from_cutoff,
                "no-bound-found-in-requested-eight",
            )
        )
    if comparison is not None and comparison.get("measurement_status") == "measurement-invalid":
        reasons = tuple(str(reason) for reason in comparison.get("measurement_reason_codes", ()))
        reason = (
            "canonical-individual-metrics-unidentifiable"
            if any(any(fragment in item for fragment in _CANONICAL_FAILURE_FRAGMENTS) for item in reasons)
            else (reasons[0] if reasons else "bundle-measurement-invalid")
        )
        records.append(
            _gate(
                case_id,
                "comparison",
                comparison_kind,
                left_level,
                right_level,
                "measurement-contract",
                None,
                "==",
                1.0,
                False,
                reason,
            )
        )
    if comparison is not None and not comparison.get("identity_resolved", False):
        tracking_reasons = tuple(
            str(reason) for reason in comparison.get("tracking_reason_codes", ())
        )
        records.append(
            _gate(
                case_id,
                "comparison",
                comparison_kind,
                left_level,
                right_level,
                "mode-identity",
                None,
                "==",
                1.0,
                False,
                tracking_reasons[0] if tracking_reasons else "mode-identity-unresolved",
            )
        )
    return tuple(records)


def _final_pair_for_kind(kind: str, bundle_states: Mapping[str, str]) -> tuple[str, str]:
    if kind == "mesh":
        return (
            ("m1-fine", "m1-ultrafine")
            if "m1-ultrafine" in bundle_states
            else ("m1-medium", "m1-fine")
        )
    if kind == "domain":
        return (
            ("d6-fine", "d8-fine")
            if "d8-fine" in bundle_states
            else ("m1-fine", "d6-fine")
        )
    return ("m1-fine", "o2-fine")


def classify_case(
    case_id: str,
    gates: Sequence[GateRecord],
    bundle_states: Mapping[str, str],
) -> tuple[str | None, str, str | None]:
    """Reduce complete gate evidence using the frozen seven-status precedence."""
    if not isinstance(case_id, str) or not case_id:
        raise ValueError("case_id must be non-empty")
    if not isinstance(bundle_states, Mapping):
        raise TypeError("bundle_states must be a mapping")
    records = tuple(gates)
    if any(not isinstance(record, GateRecord) or record.case_id != case_id for record in records):
        raise ValueError("every gate must be a GateRecord for the requested case")
    values = tuple(bundle_states.values())
    if not bundle_states or any(value in {None, "reserved", "spawned"} for value in values):
        return None, "evidence-incomplete", None
    if bundle_states.get("workflow") == "unsupported" or "unsupported-workflow" in values:
        return "unsupported", "unsupported-geometry-or-physics", None
    if any(value == "failed" for value in values):
        return "failed", "producer-bundle-incomplete", None
    if any(value == "measurement-invalid" for value in values):
        return "measurement-invalid", "bundle-measurement-invalid", "screening"
    required_pairs = tuple(
        (kind, left_level, right_level)
        for kind, pairs in _COMPARISON_PAIRS.items()
        for left_level, right_level in pairs
        if left_level in bundle_states and right_level in bundle_states
    )
    if any(
        not any(
            record.comparison_kind == kind
            and record.left_level == left_level
            and record.right_level == right_level
            for record in records
        )
        for kind, left_level, right_level in required_pairs
    ):
        return None, "evidence-incomplete", None
    quality_failures = [
        record
        for record in records
        if not record.passed
        and (
            record.reason_code in _QUALITY_REASON_CODES
            or record.metric
            in {
                "imaginary-neff",
                "eigen-residual",
                "power-normalization",
                "mode-identity",
                "canonical-individual-identifiability",
                "measurement-contract",
            }
        )
    ]
    if quality_failures:
        return "measurement-invalid", quality_failures[0].reason_code, "screening"
    anchor_failures = [
        record
        for record in records
        if not record.passed and record.reason_code == "cross-producer-anchor-disagreement"
    ]
    if anchor_failures:
        return "sensitivity-failed", "cross-producer-anchor-disagreement", "converged"
    directional: dict[str, list[GateRecord]] = {"mesh": [], "domain": [], "order": []}
    for kind in directional:
        final_pair = _final_pair_for_kind(kind, bundle_states)
        directional[kind] = [
            record
            for record in records
            if record.comparison_kind == kind
            and (record.left_level, record.right_level) == final_pair
            and not record.passed
            and record.reason_code != "no-bound-found-in-requested-eight"
        ]
        crossings = [
            record
            for record in directional[kind]
            if record.reason_code == "bound-classification-crossing"
        ]
        if crossings:
            directional[kind] = crossings + [
                record for record in directional[kind] if record not in crossings
            ]
    if directional["domain"]:
        return "sensitivity-failed", directional["domain"][0].reason_code, "converged"
    if directional["order"]:
        return "sensitivity-failed", directional["order"][0].reason_code, "converged"
    if directional["mesh"]:
        return "grid-sensitive", directional["mesh"][0].reason_code, "screening"
    no_bound = [
        record
        for record in records
        if not record.passed
        and record.reason_code == "no-bound-found-in-requested-eight"
        and record.comparison_kind in {"mesh", "domain", "order"}
        and (record.left_level, record.right_level)
        == _final_pair_for_kind(record.comparison_kind, bundle_states)
    ]
    if no_bound:
        return (
            "unsupported",
            "spectral-coverage-insufficient-for-no-bound",
            "numerically-qualified",
        )
    if bundle_states.get("independent-physical-gate") == "rejected-physics":
        return "rejected-physics", "independent-physical-gate", "numerically-qualified"
    return "accepted", "all-applicable-gates-passed", "numerically-qualified"


def _finish_event_ordinal(reference: Mapping[str, object]) -> int:
    if not isinstance(reference, Mapping) or set(reference) != FILE_REF_KEYS:
        raise ValueError("common failure source_refs must be exact FileRefs")
    relative_path = reference["relative_path"]
    if not isinstance(relative_path, str):
        raise ValueError("common failure source_refs must identify finish events")
    _checked_relative_path(relative_path)
    match = _FINISH_EVENT_REF_RE.fullmatch(relative_path)
    if match is None:
        raise ValueError("common failure source_refs must identify finish events")
    size = reference["bytes"]
    digest = reference["sha256"]
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("common failure source_refs require valid FileRef sizes")
    if not isinstance(digest, str) or _SHA256_RE.fullmatch(digest) is None:
        raise ValueError("common failure source_refs require valid FileRef hashes")
    return int(match.group("ordinal"))


def common_failure_evidence(
    case_id: str,
    reason_records: Sequence[Mapping[str, object]],
) -> Sequence[CommonFailureEvidence]:
    """Map only the frozen definition failures and collapse attempts per case/key."""
    if not isinstance(case_id, str) or not case_id:
        raise ValueError("case_id must be non-empty")
    grouped: dict[str, dict[str, object]] = {}
    for record in reason_records:
        if not isinstance(record, Mapping):
            raise TypeError("reason records must be mappings")
        raw_reasons = record.get("reason_codes")
        if raw_reasons is None:
            raw_reasons = (record.get("reason_code"),)
        if isinstance(raw_reasons, str):
            raw_reasons = (raw_reasons,)
        mapped_reasons = tuple(
            (reason, _COMMON_FAILURE_KEYS[reason])
            for reason in raw_reasons
            if reason in _COMMON_FAILURE_KEYS
        )
        if not mapped_reasons:
            continue
        refs = record.get("source_refs")
        if not isinstance(refs, Sequence) or isinstance(refs, (str, bytes)) or not refs:
            raise ValueError("mapped reason evidence requires at least one finish-event FileRef")
        validated_refs = tuple((reference, _finish_event_ordinal(reference)) for reference in refs)
        for reason, key in mapped_reasons:
            group = grouped.setdefault(
                key,
                {"reasons": set(), "refs": {}},
            )
            group["reasons"].add(reason)
            for reference, ordinal in validated_refs:
                frozen = dict(reference)
                group["refs"][canonical_json_bytes(frozen)] = (frozen, ordinal)
    evidence: list[CommonFailureEvidence] = []
    for key, group in grouped.items():
        references = tuple(
            group["refs"][identity][0] for identity in sorted(group["refs"])
        )
        evidence.append(
            CommonFailureEvidence(
                case_id,
                key,
                tuple(sorted(group["reasons"])),
                references,
            )
        )
    return tuple(
        sorted(
            evidence,
            key=lambda item: (
                min(_finish_event_ordinal(reference) for reference in item.source_refs),
                item.common_failure_key,
            ),
        )
    )


def reduce_common_blocker(records: Sequence[CommonFailureEvidence]) -> str | None:
    """Return the frozen blocker reason when two independent cases share a key."""
    by_key: dict[str, dict[str, float]] = {}
    for record in records:
        if not isinstance(record, CommonFailureEvidence):
            raise TypeError("common blocker records must be CommonFailureEvidence")
        if not record.source_refs:
            raise ValueError("common blocker evidence requires a finish-event FileRef")
        ordinal = float(
            min(_finish_event_ordinal(reference) for reference in record.source_refs)
        )
        cases = by_key.setdefault(record.common_failure_key, {})
        cases[record.case_id] = min(cases.get(record.case_id, math.inf), ordinal)
    candidates: list[tuple[float, str]] = []
    for key, cases in by_key.items():
        if len(cases) >= 2:
            second_ordinal = sorted(cases.values())[1]
            candidates.append((second_ordinal, key))
    if not candidates:
        return None
    _, selected_key = min(candidates)
    return f"common-evidence-definition-failure:{selected_key}"


def _score_from_gates(gates: Sequence[GateRecord], kind: str) -> float | None:
    relevant = [
        gate
        for gate in gates
        if gate.comparison_kind == kind
        and (gate.left_level, gate.right_level) == _final_pair_for_kind(kind, {})
    ]
    if not relevant:
        return None
    components: list[float] = []
    for gate in relevant:
        if gate.observed is None:
            continue
        if not math.isfinite(gate.observed):
            return None
        if gate.metric == "cutoff-use":
            component = max(0.0, gate.observed)
        elif gate.metric in {"overlap-161", "overlap-81"}:
            component = max(0.0, (1.0 - gate.observed) / 0.02)
        elif gate.operator == "<=" and gate.threshold > 0.0:
            component = max(0.0, gate.observed / gate.threshold)
        else:
            continue
        components.append(min(_SCORE_CAP, component))
    if not components:
        return None
    return min(_SCORE_CAP, max(components))


def _candidate_scores(record: Mapping[str, object]) -> tuple[float | None, float | None]:
    gates = record.get("gates", ())
    if not isinstance(gates, Sequence) or any(not isinstance(gate, GateRecord) for gate in gates):
        return None, None
    return _score_from_gates(gates, "mesh"), _score_from_gates(gates, "domain")


def _unrescuable(record: Mapping[str, object]) -> bool:
    if record.get("artifact_valid") is not True:
        return True
    if record.get("mesh_comparison_available") is not True:
        return True
    if record.get("domain_comparison_available") is not True:
        return True
    if record.get("quality_rescuable") is not True or record.get("rescuable") is not True:
        return True
    if record.get("comparisons_available") is False:
        return True
    if record.get("order_failed") is not False or record.get("per_bundle_quality_terminal"):
        return True
    if record.get("conclusion") in {
        "failed",
        "measurement-invalid",
        "unsupported",
        "rejected-physics",
    }:
        return True
    gates = record.get("gates", ())
    if isinstance(gates, Sequence):
        for gate in gates:
            if not isinstance(gate, GateRecord) or gate.passed:
                continue
            if gate.comparison_kind == "order" or gate.reason_code in _QUALITY_REASON_CODES:
                return True
    return False


def select_adaptive_specs(case_records: Sequence[Mapping[str, object]]) -> object:
    """Select and materialize at most two frozen adaptive specs deterministically."""
    candidates: list[dict[str, object]] = []
    for record in case_records:
        if not isinstance(record, Mapping):
            raise TypeError("case records must be mappings")
        case_id = record.get("case_id")
        if not isinstance(case_id, str) or not case_id or _unrescuable(record):
            continue
        mesh_score, domain_score = _candidate_scores(record)
        if mesh_score is None or domain_score is None:
            continue
        if mesh_score > domain_score or abs(mesh_score - domain_score) <= 1e-12:
            kind = "mesh"
            score = float(mesh_score)
        else:
            kind = "domain"
            score = float(domain_score)
        candidates.append(
            {
                "case_id": case_id,
                "mesh_score": mesh_score,
                "domain_score": domain_score,
                "score": min(_SCORE_CAP, score),
                "kind": kind,
            }
        )
    candidates.sort(key=lambda item: (-item["score"], item["case_id"]))
    ranked = tuple({**item, "rank": rank} for rank, item in enumerate(candidates, start=1))
    selected: list[dict[str, object]] = []
    project_root = Path(__file__).resolve().parents[1]
    for item in ranked[:2]:
        spec = adaptive_spec(item["case_id"], item["kind"])
        input_record, fingerprint = planned_input_contract(project_root, spec)
        selected.append(
            {
                "rank": item["rank"],
                "case_id": item["case_id"],
                "kind": item["kind"],
                "planned_id": spec.planned_id,
                "level_id": spec.level.level_id,
                "input_sha256": _sha256(canonical_json_bytes(input_record)),
                "case_fingerprint": fingerprint,
            }
        )
    return {"candidate_scores": ranked, "selected": tuple(selected)}


def evaluate_h_anchor(anchor_record: Mapping[str, object]) -> dict[str, object]:
    valid = anchor_record.get("numerical_identity_valid") is True
    observed: float | None = None
    if anchor_record.get("fine_principal_real") is not None:
        fine_principal = _finite_number(
            anchor_record["fine_principal_real"], "fine_principal_real"
        )
        observed = abs(fine_principal - 1.5129597347474169)
        anchor_passed: bool | None = observed <= 0.003
    elif isinstance(anchor_record.get("old_1c_gate_passed"), bool):
        anchor_passed = anchor_record["old_1c_gate_passed"]
    else:
        anchor_passed = None
    outcome = (
        "supported"
        if valid and anchor_passed is True
        else "refuted"
        if valid and anchor_passed is False
        else "inconclusive"
    )
    return {
        "hypothesis": "H-anchor",
        "outcome": outcome,
        "old_1c_comparison": {
            "reference_principal_real": 1.5129597347474169,
            "fine_principal_real": anchor_record.get("fine_principal_real"),
            "absolute_difference": observed,
            "operator": "<=",
            "threshold": 0.003,
            "passed": anchor_passed,
            "reason_code": "cross-producer-anchor-disagreement",
        },
    }


def evaluate_h_new_stable(case_records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    supported = any(
        record.get("conclusion") == "accepted"
        and bool(record.get("reliable_returned_bound_track"))
        for record in case_records
    )
    complete_refutation = len(case_records) == 6 and all(
        bool(record.get("complete"))
        and bool(record.get("returned_window_evidence_valid"))
        and not bool(record.get("reliable_returned_bound_track"))
        for record in case_records
    )
    outcome = "supported" if supported else "refuted" if complete_refutation else "inconclusive"
    return {"hypothesis": "H-new-stable", "outcome": outcome}


_ORDER_CASE_IDS = frozenset({"s1-slot-g0p10", "s1-ridge-equal-area"})


def _expected_shape_drift_pairs(
    record: Mapping[str, object],
) -> frozenset[tuple[str, str, str]] | None:
    if "adaptive_kind" not in record or record["adaptive_kind"] not in {
        None,
        "mesh",
        "domain",
    }:
        return None
    pairs = {
        ("mesh", "m1-medium", "m1-fine"),
        ("domain", "m1-fine", "d6-fine"),
    }
    if record.get("case_id") in _ORDER_CASE_IDS:
        pairs.add(("order", "m1-fine", "o2-fine"))
    if record["adaptive_kind"] == "mesh":
        pairs.add(("mesh", "m1-fine", "m1-ultrafine"))
    elif record["adaptive_kind"] == "domain":
        pairs.add(("domain", "d6-fine", "d8-fine"))
    return frozenset(pairs)


def _complete_shape_drift_values(record: Mapping[str, object]) -> tuple[float, ...] | None:
    principal_track_id = record.get("principal_track_id")
    expected = _expected_shape_drift_pairs(record)
    raw_drifts = record.get("comparison_drifts")
    if (
        not isinstance(principal_track_id, str)
        or not principal_track_id
        or expected is None
        or not isinstance(raw_drifts, Sequence)
        or isinstance(raw_drifts, (str, bytes))
    ):
        return None
    observed: dict[tuple[str, str, str], float] = {}
    for item in raw_drifts:
        if not isinstance(item, Mapping) or item.get("track_id") != principal_track_id:
            return None
        label = (
            item.get("comparison_kind"),
            item.get("left_level"),
            item.get("right_level"),
        )
        if label not in expected or label in observed:
            return None
        try:
            observed[label] = abs(
                _finite_number(item.get("delta_n_eff"), "comparison delta_n_eff")
            )
        except ValueError:
            return None
    if frozenset(observed) != expected:
        return None
    return tuple(observed[label] for label in sorted(observed))


def evaluate_h_shape_resolved(case_records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    eligible = [
        record
        for record in case_records
        if record.get("conclusion") == "accepted"
        and bool(record.get("equal_area_eligible"))
        and bool(record.get("principal_track_stable"))
        and record.get("d6_principal_real") is not None
    ]
    eligible.sort(key=lambda record: record["case_id"])
    drift_values = {
        str(record["case_id"]): _complete_shape_drift_values(record) for record in eligible
    }
    incomplete_case_ids = tuple(
        case_id for case_id, values in drift_values.items() if values is None
    )
    envelopes = {
        case_id: max((1e-4, *values))
        for case_id, values in drift_values.items()
        if values is not None
    }
    pairs: list[dict[str, object]] = []
    if not incomplete_case_ids:
        for index, left in enumerate(eligible):
            for right in eligible[index + 1 :]:
                left_id = str(left["case_id"])
                right_id = str(right["case_id"])
                separation = abs(
                    _finite_number(left["d6_principal_real"], "d6_principal_real")
                    - _finite_number(right["d6_principal_real"], "d6_principal_real")
                )
                threshold = envelopes[left_id] + envelopes[right_id]
                pairs.append(
                    {
                        "left_case_id": left_id,
                        "right_case_id": right_id,
                        "d6_separation": separation,
                        "envelope_sum": threshold,
                        "resolved": separation > threshold,
                    }
                )
    outcome = (
        "inconclusive"
        if len(eligible) < 2 or incomplete_case_ids
        else "supported"
        if any(pair["resolved"] for pair in pairs)
        else "refuted"
    )
    return {
        "hypothesis": "H-shape-resolved",
        "outcome": outcome,
        "eligible_case_ids": tuple(str(record["case_id"]) for record in eligible),
        "incomplete_case_ids": incomplete_case_ids,
        "envelopes": envelopes,
        "pairs": tuple(pairs),
    }


def evaluate_h_window_topology(case_records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    eligible = [
        record
        for record in case_records
        if record.get("conclusion") == "accepted"
        and bool(record.get("d6_bound_tracks_stable"))
        and record.get("geometry_connectivity") in {"connected", "disconnected"}
        and isinstance(record.get("d6_returned_bound_track_count"), int)
    ]
    eligible.sort(key=lambda record: record["case_id"])
    pairs: list[dict[str, object]] = []
    for left in eligible:
        for right in eligible:
            if left["geometry_connectivity"] != "connected" or right["geometry_connectivity"] != "disconnected":
                continue
            left_count = int(left["d6_returned_bound_track_count"])
            right_count = int(right["d6_returned_bound_track_count"])
            pairs.append(
                {
                    "connected_case_id": left["case_id"],
                    "disconnected_case_id": right["case_id"],
                    "connected_count": left_count,
                    "disconnected_count": right_count,
                    "different": left_count != right_count,
                }
            )
    return {
        "hypothesis": "H-window-topology",
        "outcome": "supported" if any(pair["different"] for pair in pairs) else "inconclusive",
        "pairs": tuple(pairs),
    }


def count_claim_events(events: Sequence[Mapping[str, object]]) -> int:
    return sum(_mapping_value(event, "kind") == "claim" for event in events)


def count_retry_claims(events: Sequence[Mapping[str, object]]) -> int:
    return sum(
        _mapping_value(event, "kind") == "claim"
        and (
            _mapping_value(event, "retry_parent") is not None
            or int(_mapping_value(event, "attempt_number", 1)) > 1
        )
        for event in events
    )


def decide_stage(
    case_records: Sequence[Mapping[str, object]],
    audit_valid: bool,
) -> object:
    """Apply the frozen blocked/stop/advance priority without authorizing S2."""
    records = tuple(case_records)
    if not audit_valid:
        return {
            "decision": "blocked",
            "blocker_reason": "preflight-or-audit-invalid",
            "recommendation_only": False,
            "s2_authorized": False,
        }
    common_records = tuple(
        evidence
        for record in records
        for evidence in record.get("common_failure_evidence", ())
    )
    common_blocker = reduce_common_blocker(common_records)
    if common_blocker is not None:
        return {
            "decision": "blocked",
            "blocker_reason": common_blocker,
            "recommendation_only": False,
            "s2_authorized": False,
        }
    summaries = tuple(record for record in records if "stage_state" in record)
    summary = summaries[0] if len(summaries) == 1 else None
    claims_used = summary.get("claims_used") if summary is not None else None
    claims_valid = (
        isinstance(claims_used, int)
        and not isinstance(claims_used, bool)
        and 0 <= claims_used <= 34
    )
    termination_requested = any(
        record.get("termination_requested") is True for record in records
    )
    incomplete_hard_cap = (
        summary is not None
        and claims_valid
        and claims_used >= 34
        and summary.get("evidence_complete") is not True
    )
    anchor_mismatch = any(
        record.get("anchor_mismatch") is True for record in records
    )
    usable_new_shape = any(
        record.get("case_id") != "s1-rectangle-anchor"
        and record.get("conclusion") == "accepted"
        and record.get("reliable_returned_bound_track") is True
        for record in records
    )
    can_advance = (
        summary is not None
        and summary.get("stage_state") == "complete-enabled"
        and summary.get("anchor_accepted") is True
        and summary.get("evidence_complete") is True
        and summary.get("final_audit_complete") is True
        and claims_valid
        and usable_new_shape
        and not termination_requested
        and not incomplete_hard_cap
        and not anchor_mismatch
    )
    if not can_advance:
        return {
            "decision": "stop-complete",
            "blocker_reason": None,
            "recommendation_only": False,
            "s2_authorized": False,
        }
    return {
        "decision": "advance",
        "blocker_reason": None,
        "recommendation_only": True,
        "s2_authorized": False,
    }
