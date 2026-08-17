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
        for name in ("core_confinement", "effective_area_um2", "power_w"):
            if name in principal:
                metrics[name] = _complex_component(principal[name]).real
    projections = result.get("projections", [])
    if projections:
        principal_projection = projections[0]
        if "complex_amplitude" in principal_projection:
            metrics["overlap_amplitude"] = abs(
                _complex_component(principal_projection["complex_amplitude"])
            )
        if "probability" in principal_projection:
            metrics["guided_probability"] = float(
                principal_projection["probability"]
            )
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


def _driver_acceptance_limits(result: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    operators = {"<": "lt", "<=": "le", ">": "gt", ">=": "ge", "==": "eq"}
    limits: dict[str, dict[str, Any]] = {}
    for decision in result["acceptance"]:
        try:
            operator = operators[str(decision["operator"])]
        except KeyError as error:
            raise RuntimeError(
                f"unsupported accepted-driver operator: {decision.get('operator')}"
            ) from error
        limits[str(decision["name"])] = {
            "operator": operator,
            "limit": float(decision["threshold"]),
        }
    return limits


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
    meshes = sorted(output.glob("*.msh"))
    if len(meshes) == 1:
        import meshio

        mesh = meshio.read(meshes[0])
        triangles = mesh.cells_dict.get("triangle")
        if triangles is not None and len(triangles):
            arrays["mesh_points_um"] = np.asarray(mesh.points[:, :2], dtype=float)
            arrays["mesh_triangles"] = np.asarray(triangles, dtype=int)
    return arrays


def _geometry_outlines(result: Mapping[str, Any]) -> list[dict[str, Any]]:
    experiment_id = result["experiment_id"]
    inputs = result["inputs"]
    if experiment_id == "1C":
        width = float(inputs["width_um"])
        height = float(inputs["height_um"])
        return [
            {
                "label": "core",
                "x_um": [-width / 2, width / 2, width / 2, -width / 2, -width / 2],
                "y_um": [
                    -height / 2,
                    -height / 2,
                    height / 2,
                    height / 2,
                    -height / 2,
                ],
            }
        ]
    if experiment_id == "1D":
        vertices = inputs["geometry"]["exact_sharp_vertices_um"]
        closed = [*vertices, vertices[0]]
        return [
            {
                "label": "core",
                "x_um": [point[0] for point in closed],
                "y_um": [point[1] for point in closed],
            }
        ]
    if experiment_id == "2A":
        geometry = inputs["geometry"]
        width = float(geometry["guide_width_um"])
        height = float(geometry["guide_height_um"])
        gap = float(geometry["measured_edge_gap_um"])
        centers = (-(gap + width) / 2.0, (gap + width) / 2.0)
        outlines = []
        for label, center in zip(("core_a", "core_b"), centers):
            outlines.append(
                {
                    "label": label,
                    "x_um": [
                        center - width / 2,
                        center + width / 2,
                        center + width / 2,
                        center - width / 2,
                        center - width / 2,
                    ],
                    "y_um": [
                        -height / 2,
                        -height / 2,
                        height / 2,
                        height / 2,
                        -height / 2,
                    ],
                }
            )
        return outlines
    return []


def _publish_portable_driver_provenance(
    result: Mapping[str, Any], *, parameter_path: Path, output: Path
) -> dict[str, Any]:
    """Replace transient adapter paths in the copied accepted-driver record."""
    portable = deepcopy(result)
    command = portable.get("command")
    if not isinstance(command, list) or not all(
        isinstance(part, str) for part in command
    ):
        raise RuntimeError("accepted driver command must be a list of strings")
    replacements = {
        str(parameter_path): "<adapter-staging>/materialized-parameters.json",
        str(output): "<adapter-staging>/driver-output",
    }
    if not set(replacements).issubset(command):
        raise RuntimeError("accepted driver command omits transient adapter paths")
    portable["command"] = [replacements.get(part, part) for part in command]

    artifacts = portable.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise RuntimeError("accepted driver artifact inventory is malformed")
    result_names = [
        name
        for name in artifacts.values()
        if isinstance(name, str) and name.endswith("_results.json")
    ]
    if len(result_names) != 1:
        raise RuntimeError("accepted driver must declare one results JSON artifact")

    from experiments.common.experiment_artifacts import write_results_json

    write_results_json(portable, output / result_names[0])
    return portable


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
        result = _publish_portable_driver_provenance(
            result, parameter_path=parameter_path, output=output
        )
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
            "geometry_outlines": _geometry_outlines(result),
            "acceptance_limits": dict(case.acceptance),
            "driver_acceptance_limits": _driver_acceptance_limits(result),
            "compatibility_staging": (
                "frozen drivers run in a transient directory under Notes 7; "
                "only validated flat artifacts are copied to external staging"
            ),
        },
    )
