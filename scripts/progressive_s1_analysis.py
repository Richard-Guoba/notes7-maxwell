"""Canonical S1 evidence encodings and authenticated reference primitives.

This module deliberately contains no campaign orchestration.  It is part of the
three-file runtime identity shared by campaign, analysis, and reporting stages.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
from types import MappingProxyType
from typing import Mapping, Sequence
import zipfile

import numpy as np

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.schema import validate_case
from scripts.progressive_s1_contract import InvocationSpec, planned_input_contract


FILE_REF_KEYS = frozenset({"relative_path", "bytes", "sha256"})
SOURCE_REF_KEYS = frozenset({"base_role", "path", "bytes", "sha256", "source_commit"})
ARRAY_REF_KEYS = frozenset({"file", "dtype", "shape"})
SOURCE_ROLES = frozenset({"implementation-worktree", "project-root", "results-root"})
FIXED_RESULTS_ROOT = Path("/home/guoba/projects/summer-research/maxwell-results")
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")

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
    return {
        "base_role": base_role,
        "path": stored_path,
        "bytes": len(data),
        "sha256": _sha256(data),
        "source_commit": source_commit,
    }


def validate_source_ref(record: object, bases: Mapping[str, Path]) -> Path:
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
    else:
        relative = _checked_relative_path(stored)
        if not isinstance(commit, str) or _COMMIT_RE.fullmatch(commit) is None:
            raise ValueError("repository SourceRef requires a 40-hex commit")
        candidate = root.joinpath(*relative.parts)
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


def file_ref_from_bytes(relative_path: str, data: bytes) -> dict[str, object]:
    """Build a FileRef for bytes staged at a known final campaign-relative path."""
    relative = _checked_relative_path(relative_path)
    return {"relative_path": relative.as_posix(), "bytes": len(data), "sha256": _sha256(data)}


def encode_array_ref(root: Path, value: object) -> dict[str, object]:
    """Publish a finite numeric array as content-addressed canonical NPY bytes."""
    array = np.asarray(value)
    dtype = "<c16" if np.iscomplexobj(array) else "<f8"
    canonical = np.ascontiguousarray(array, dtype=np.dtype(dtype))
    if not np.all(np.isfinite(canonical)):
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


def decode_array_ref(root: Path, record: object) -> np.ndarray:
    """Authenticate and decode an ArrayRef without pickle or implicit casting."""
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
    if not np.all(np.isfinite(array)):
        raise ValueError("ArrayRef payload contains a non-finite value")
    return array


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


def validate_bundle(
    path: Path,
    expected: InvocationSpec,
    expected_producer_environment: Mapping[str, object],
) -> BundleEvidence:
    """Authenticate one complete producer bundle without modifying its bytes."""
    if not isinstance(expected, InvocationSpec):
        raise TypeError("expected must be an InvocationSpec")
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
    )


def _relative_difference(left: float, right: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    value = abs(left - right) / abs(denominator)
    return float(value) if math.isfinite(value) else None


def sampled_poynting_evidence(bundle: BundleEvidence) -> Mapping[int, object]:
    """Recompute native and nested longitudinal sampled power in SI units."""
    if not isinstance(bundle, BundleEvidence):
        raise TypeError("bundle must be validated BundleEvidence")
    x_m = np.asarray(bundle.x_um, dtype=float) * 1e-6
    y_m = np.asarray(bundle.y_um, dtype=float) * 1e-6
    bound_indices = {mode.raw_mode_index for mode in bundle.modes if mode.bound}
    if bound_indices:
        conclusion_indices = bound_indices
    else:
        cutoff = max(bundle.modes, key=lambda mode: (mode.n_eff.real, -mode.raw_mode_index))
        conclusion_indices = {cutoff.raw_mode_index}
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
