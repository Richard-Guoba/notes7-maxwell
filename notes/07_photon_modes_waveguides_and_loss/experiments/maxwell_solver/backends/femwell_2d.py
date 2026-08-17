"""Adapters for the frozen Notes 7 FEMWELL and scikit-fem drivers."""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
from types import ModuleType
from typing import Any, Mapping

import numpy as np

from ..model import BackendResult, CaseValidationError, MaxwellCase


BACKEND_NAME = "femwell-2d"
NOTES_ROOT = Path(__file__).resolve().parents[3]

_DRIVER_MODULES = {
    "1b_slab_fem": "experiments.ch01_single_waveguide.slab.run_1b",
    "1c_rectangular": "experiments.ch01_single_waveguide.rectangular.run_1c",
    "1d_triangular": "experiments.ch01_single_waveguide.triangular.run_1d",
    "2a_uniform_pair": "experiments.ch02_two_waveguides.uniform_pair.run_2a",
}
_BASELINES = {
    "1b_slab_fem": (
        NOTES_ROOT
        / "experiments"
        / "ch01_single_waveguide"
        / "slab"
        / "baseline_parameters.json"
    ),
    "1c_rectangular": (
        NOTES_ROOT
        / "experiments"
        / "ch01_single_waveguide"
        / "rectangular"
        / "baseline_parameters.json"
    ),
    "1d_triangular": (
        NOTES_ROOT
        / "experiments"
        / "ch01_single_waveguide"
        / "triangular"
        / "baseline_parameters.json"
    ),
    "2a_uniform_pair": (
        NOTES_ROOT
        / "experiments"
        / "ch02_two_waveguides"
        / "uniform_pair"
        / "baseline_parameters.json"
    ),
}
_EXPECTED_EXPERIMENTS = {
    "1b_slab_fem": "1B",
    "1c_rectangular": "1C",
    "1d_triangular": "1D",
    "2a_uniform_pair": "2A",
}
_GUIDE_BASELINE = (
    NOTES_ROOT
    / "experiments"
    / "ch01_single_waveguide"
    / "rectangular"
    / "baseline_parameters.json"
)


def driver_for_case(case_id: str) -> ModuleType:
    """Return the immutable accepted-driver mapping for a locked case ID."""
    try:
        module_name = _DRIVER_MODULES[case_id]
    except KeyError as error:
        raise CaseValidationError(f"unsupported FEMWELL case_id: {case_id}") from error
    return importlib.import_module(module_name)


def baseline_for_case(case_id: str) -> Path:
    """Return the frozen accepted parameter record assigned to a case ID."""
    try:
        return _BASELINES[case_id]
    except KeyError as error:
        raise CaseValidationError(f"unsupported FEMWELL case_id: {case_id}") from error


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_parameter_pins(case: MaxwellCase, baseline: Path) -> None:
    expected = case.solver.get("accepted_parameter_sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise CaseValidationError("solver.accepted_parameter_sha256 is required")
    observed = _sha256(baseline)
    if observed != expected:
        raise CaseValidationError(
            f"accepted parameter hash mismatch: expected {expected}, observed {observed}"
        )
    if case.case_id == "2a_uniform_pair":
        guide_expected = case.solver.get("accepted_guide_parameter_sha256")
        guide_observed = _sha256(_GUIDE_BASELINE)
        if guide_expected != guide_observed:
            raise CaseValidationError(
                "accepted 1C guide parameter hash mismatch: "
                f"expected {guide_expected}, observed {guide_observed}"
            )


def _complex_text(value: Mapping[str, Any], path: str) -> str:
    try:
        scalar = complex(float(value["real"]), float(value["imag"]))
    except (KeyError, TypeError, ValueError) as error:
        raise CaseValidationError(f"{path} must be an explicit complex value") from error
    return f"{scalar.real:g}{scalar.imag:+g}j"


def _overlay_section(
    target: dict[str, Any], source: Mapping[str, Any], section_name: str
) -> None:
    for name, supplied in source.items():
        if name == "kind":
            continue
        if name not in target:
            raise CaseValidationError(
                f"{section_name}.{name} is not accepted by the frozen driver"
            )
        accepted = target[name]
        if not isinstance(accepted, dict):
            raise CaseValidationError(
                f"frozen parameter {section_name}.{name} is malformed"
            )
        if isinstance(supplied, Mapping) and {"real", "imag"} <= set(supplied):
            accepted["value"] = _complex_text(
                supplied, f"{section_name}.{name}"
            )
            continue
        if not isinstance(supplied, Mapping) or not {"value", "unit"} <= set(
            supplied
        ):
            raise CaseValidationError(
                f"{section_name}.{name} must be a quantity or complex value"
            )
        if supplied["unit"] != accepted.get("unit"):
            raise CaseValidationError(
                f"{section_name}.{name}.unit must remain {accepted.get('unit')}"
            )
        accepted["value"] = deepcopy(supplied["value"])


def materialize_parameters(case: MaxwellCase) -> dict[str, Any]:
    """Overlay case values onto a verified deep copy of the frozen baseline."""
    baseline = baseline_for_case(case.case_id)
    _verify_parameter_pins(case, baseline)
    record = json.loads(baseline.read_text(encoding="utf-8"))
    for section_name, values in (
        ("geometry", case.geometry),
        ("materials", case.materials),
        ("wavelength", case.wavelength),
        ("source", case.source),
    ):
        _overlay_section(record[section_name], values, section_name)

    numerical = case.solver.get("numerical", {})
    if not isinstance(numerical, Mapping):
        raise CaseValidationError("solver.numerical must be an object")
    _overlay_section(record["numerical"], numerical, "solver.numerical")
    if "requested_mode_count" in record["numerical"]:
        record["numerical"]["requested_mode_count"]["value"] = int(
            case.solver.get(
                "target_modes",
                record["numerical"]["requested_mode_count"]["value"],
            )
        )
    return record


def _validated_external_staging(staging_dir: Path) -> Path:
    raw = Path(staging_dir).absolute()
    if raw.parts[:2] == ("/", "mnt"):
        raise ValueError(f"read-only reference path is not writable: {raw}")
    resolved = raw.resolve(strict=False)
    if resolved == NOTES_ROOT or resolved.is_relative_to(NOTES_ROOT):
        raise ValueError(f"read-only reference tree is not writable: {raw}")
    if raw.is_symlink() or not raw.is_dir():
        raise ValueError(f"staging_dir must be an existing regular directory: {raw}")
    if next(raw.iterdir(), None) is not None:
        raise ValueError(f"staging_dir must be empty: {raw}")
    return raw


def _copy_driver_artifacts(source: Path, destination: Path) -> tuple[str, ...]:
    entries = tuple(sorted(source.iterdir(), key=lambda path: path.name))
    if not entries:
        raise RuntimeError("accepted driver produced no artifacts")
    for entry in entries:
        if entry.is_symlink() or not entry.is_file():
            raise RuntimeError(f"accepted artifact is not a regular file: {entry}")
        target = destination / entry.name
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"artifact destination already exists: {target}")
        shutil.copy2(entry, target, follow_symlinks=False)
    return tuple(entry.name for entry in entries)


def _portable_output_path_within_notes(output_path: Path) -> Path:
    """Linux-safe equivalent of the frozen Windows reparse-point guard."""
    from experiments.common.paths import NOTES_ROOT as ACCEPTED_NOTES_ROOT
    from experiments.common.paths import require_within_notes

    raw_path = Path(output_path)
    if not raw_path.is_absolute():
        raw_path = Path.cwd() / raw_path
    raw_path = raw_path.absolute()
    notes_root = ACCEPTED_NOTES_ROOT.resolve()
    current = raw_path
    while True:
        is_junction = getattr(current, "is_junction", lambda: False)()
        try:
            status = current.stat(follow_symlinks=False)
        except FileNotFoundError:
            attributes = 0
        else:
            attributes = getattr(status, "st_file_attributes", 0)
        reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if current.is_symlink() or is_junction or attributes & reparse_attribute:
            raise ValueError(f"Output path contains a reparse point: {current}")
        if current == notes_root:
            break
        parent = current.parent
        if parent == current:
            break
        current = parent
    resolved = require_within_notes(raw_path)
    if not resolved.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {resolved.parent}")
    return resolved


@contextmanager
def _linux_geometry_path_compatibility():
    """Scope the Linux stat compatibility patch to one accepted driver call."""
    from experiments.common import fem_geometry

    if hasattr(os.stat(NOTES_ROOT), "st_file_attributes"):
        yield
        return
    original = fem_geometry._output_path_within_notes
    fem_geometry._output_path_within_notes = _portable_output_path_within_notes
    try:
        yield
    finally:
        fem_geometry._output_path_within_notes = original


def _complex_component(value: Any) -> complex:
    if isinstance(value, Mapping) and {"real", "imag"} <= set(value):
        return complex(float(value["real"]), float(value["imag"]))
    return complex(value)


def _translate_metrics(result: Mapping[str, Any]) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        decision["name"]: float(decision["value"])
        for decision in result["acceptance"]
    }
    modes = result.get("modes", [])
    metrics["mode_count"] = len(modes)
    if modes:
        principal = modes[0]
        if "n_eff" in principal:
            metrics["n_eff"] = _complex_component(principal["n_eff"]).real
        if "beta_per_um" in principal:
            metrics["beta_per_um"] = _complex_component(
                principal["beta_per_um"]
            ).real
        for name in ("u", "w", "characteristic_residual"):
            if name in principal:
                metrics[name] = float(principal[name])
    localized = result.get("source", {}).get("localized_basis")
    if isinstance(localized, Mapping):
        for name in (
            "kappa_per_um",
            "Omega_per_um",
            "length_50_50_um",
            "length_full_transfer_um",
            "maximum_transferable_power",
            "gram_deviation",
            "two_state_basis_residual",
            "full_global_vs_reduced_discrepancy",
        ):
            if name in localized:
                metrics[name] = float(localized[name])
    return metrics


def _load_arrays(output: Path) -> dict[str, np.ndarray]:
    archives = sorted(output.glob("*_fields.npz"))
    if len(archives) != 1:
        raise RuntimeError(
            f"expected one accepted field archive, found {len(archives)}"
        )
    arrays: dict[str, np.ndarray] = {}
    with np.load(archives[0], allow_pickle=False) as archive:
        for name in archive.files:
            arrays[name] = np.asarray(archive[name]).copy()
        for name in archive.files:
            if not name.endswith("_real"):
                continue
            base = name[: -len("_real")]
            imaginary = f"{base}_imag"
            if imaginary in archive.files:
                arrays[base] = (
                    np.asarray(archive[name], dtype=float)
                    + 1j * np.asarray(archive[imaginary], dtype=float)
                )
    return arrays


def solve(
    case: MaxwellCase,
    staging_dir: Path,
    *,
    profile: str | None = None,
) -> BackendResult:
    """Run one frozen driver and copy its accepted flat inventory to staging."""
    if case.analysis_type not in {
        "waveguide_mode_2d",
        "coupled_waveguide_mode_2d",
    }:
        raise CaseValidationError(
            f"FEMWELL backend does not support {case.analysis_type}"
        )
    staging = _validated_external_staging(staging_dir)
    selected_profile = profile or str(case.solver.get("profile", "production"))
    if selected_profile not in {"test", "production"}:
        raise CaseValidationError("profile must be 'test' or 'production'")
    record = materialize_parameters(case)
    driver = driver_for_case(case.case_id)
    expected_experiment = _EXPECTED_EXPERIMENTS[case.case_id]

    with tempfile.TemporaryDirectory(
        dir=NOTES_ROOT, prefix=".maxwell-adapter-"
    ) as internal_name:
        internal = Path(internal_name)
        parameter_path = internal / "materialized-parameters.json"
        output = internal / "driver-output"
        output.mkdir()
        parameter_path.write_text(
            json.dumps(record, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        with _linux_geometry_path_compatibility():
            result = driver.run(parameter_path, output, profile=selected_profile)
        if result.get("experiment_id") != expected_experiment:
            raise RuntimeError(
                f"driver returned experiment_id={result.get('experiment_id')}, "
                f"expected {expected_experiment}"
            )
        expected_status = "test" if selected_profile == "test" else "accepted"
        if result.get("status") != expected_status:
            raise RuntimeError(
                f"driver returned status={result.get('status')}, "
                f"expected {expected_status}"
            )
        declared_names = set(result.get("artifacts", {}).values())
        actual_names = {path.name for path in output.iterdir()}
        if declared_names != actual_names:
            raise RuntimeError(
                "accepted driver artifact inventory mismatch: "
                f"declared={sorted(declared_names)}, actual={sorted(actual_names)}"
            )
        artifact_names = _copy_driver_artifacts(output, staging)

    arrays = _load_arrays(staging)
    metrics = _translate_metrics(result)
    return BackendResult(
        case_id=case.case_id,
        analysis_type=case.analysis_type,
        backend_name=BACKEND_NAME,
        metrics=metrics,
        arrays=arrays,
        metadata={
            "experiment_id": expected_experiment,
            "driver_status": expected_status,
            "driver_module": driver.__name__,
            "backend_versions": dict(result["versions"]),
            "artifact_names": list(artifact_names),
            "accepted_parameter_sha256": case.solver[
                "accepted_parameter_sha256"
            ],
            "accepted_result": result,
            "compatibility_staging": (
                "frozen drivers run in a transient directory under Notes 7; "
                "only validated flat artifacts are copied to external staging"
            ),
        },
    )
