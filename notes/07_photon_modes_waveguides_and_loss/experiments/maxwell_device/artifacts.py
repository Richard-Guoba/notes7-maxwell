"""Fingerprint and publish standard finite-device result bundles."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np

from .case import DeviceCase
from .metrics import ConvergenceReport
from .types import BendResult


GENERATOR_VERSION = 1


def _json_bytes(record: object) -> bytes:
    return (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_json(path: Path, record: object) -> None:
    path.write_bytes(_json_bytes(record))


def _fingerprint(record: object) -> str:
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _manifest(
    staging: Path,
    fingerprint: str,
    *,
    metadata: Mapping[str, object] | None = None,
) -> dict[str, object]:
    files = []
    for path in sorted(staging.iterdir()):
        if not path.is_file() or path.name == "manifest.json":
            continue
        files.append(
            {
                "path": path.name,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    return {"schema_version": 2, "fingerprint": fingerprint, **dict(metadata or {}), "files": files}


def _plot_array(
    path: Path,
    values: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    *,
    title: str,
    colorbar_label: str,
    cmap: str,
) -> None:
    figure, axis = plt.subplots(figsize=(7.2, 5.4), constrained_layout=True)
    image = axis.imshow(
        np.asarray(values).T,
        origin="lower",
        extent=(float(x[0]), float(x[-1]), float(y[0]), float(y[-1])),
        aspect="equal",
        interpolation="nearest",
        cmap=cmap,
    )
    axis.set(xlabel="x (um)", ylabel="y (um)", title=title)
    figure.colorbar(image, ax=axis, label=colorbar_label)
    figure.savefig(path, dpi=160)
    plt.close(figure)


def publish_result(
    *,
    case: DeviceCase,
    result: BendResult,
    output_root: Path,
    solver_versions: Mapping[str, str],
    study_id: str | None = None,
    parent_case: str | None = None,
    ranking: Mapping[str, object] | None = None,
    solver_output_log: str | None = None,
    execution_metadata: Mapping[str, object] | None = None,
) -> Path:
    identity = {
        "generator_version": GENERATOR_VERSION,
        "input": case.canonical_record(),
        "resolution": result.resolution,
        "solver_versions": dict(solver_versions),
        "study_id": study_id,
        "parent_case": parent_case,
    }
    fingerprint = _fingerprint(identity)
    case_root = Path(output_root) / case.case_id
    destination = case_root / fingerprint
    if destination.is_dir():
        return destination
    case_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=case_root))
    try:
        _write_json(staging / "input.json", case.canonical_record())
        _write_json(
            staging / "result.json",
            {
                "schema_version": 1,
                "case_id": case.case_id,
                "analysis_type": case.analysis_type,
                "research_experiment": case.research_experiment,
                "resolution": result.resolution,
                "incident_power": result.incident_power,
                "reflected_power": result.reflected_power,
                "total_transmitted_power": result.total_transmitted_power,
                "desired_mode_power": result.desired_mode_power,
                "metrics": dict(result.metrics),
                "geometry": dict(result.geometry),
                "runtime_seconds": result.runtime_seconds,
                "solver_versions": dict(solver_versions),
                "limitations": case.limitations,
                "dimensional_model": case.dimensional_model,
                "field_semantics": "classical driven finite-device Meep scattering field",
                "ports": [port.model_dump(mode="json") for port in case.ports],
                "source_excitation": dict(result.source_excitation),
                "s_parameters": dict(result.s_parameters),
                "multiport_metrics": dict(result.multiport_metrics),
                "power_checks": dict(result.power_checks),
                "study_id": study_id,
                "parent_case": parent_case,
                "ranking": dict(ranking or {}),
                "execution": dict(execution_metadata or {}),
            },
        )
        np.savez_compressed(
            staging / "fields.npz",
            epsilon=result.epsilon,
            ez=result.ez,
            x=result.x,
            y=result.y,
        )
        _plot_array(
            staging / "permittivity.png",
            result.epsilon,
            result.x,
            result.y,
            title="Relative permittivity",
            colorbar_label="epsilon_r",
            cmap="cividis",
        )
        _plot_array(
            staging / "field_ez_magnitude.png",
            np.abs(result.ez),
            result.x,
            result.y,
            title="Frequency-domain |Ez|",
            colorbar_label="|Ez| (arbitrary units)",
            cmap="magma",
        )
        metadata_log = "\n".join(
            (
                f"case_id={case.case_id}",
                f"research_experiment={str(case.research_experiment).lower()}",
                f"resolution={result.resolution}",
                f"runtime_seconds={result.runtime_seconds:.9f}",
                f"fingerprint={fingerprint}",
                f"execution_id={dict(execution_metadata or {}).get('execution_id', 'unknown')}",
            )
        ) + "\n"
        if solver_output_log is None:
            (staging / "solver.log").write_text(metadata_log, encoding="utf-8")
        else:
            (staging / "solver.log").write_text(solver_output_log, encoding="utf-8")
            (staging / "run-metadata.log").write_text(metadata_log, encoding="utf-8")
        metadata = {
            "study_id": study_id,
            "parent_case": parent_case,
            "geometry_family": case.geometry.kind,
            "dimensional_model": case.dimensional_model,
            "polarization": case.source.polarization,
            "ports": [port.model_dump(mode="json") for port in case.ports],
            "source_excitation": dict(result.source_excitation),
            "s_parameters": dict(result.s_parameters),
            "multiport_metrics": dict(result.multiport_metrics),
            "power_checks": dict(result.power_checks),
            "ranking": dict(ranking or {}),
            "execution": dict(execution_metadata or {}),
        }
        _write_json(staging / "manifest.json", _manifest(staging, fingerprint, metadata=metadata))
        try:
            os.replace(staging, destination)
        except OSError:
            if not destination.is_dir():
                raise
        return destination
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def publish_convergence(
    *,
    case: DeviceCase,
    levels: Sequence[Mapping[str, object]],
    report: ConvergenceReport,
    output_root: Path,
    solver_versions: Mapping[str, str],
) -> Path:
    identity = {
        "generator_version": GENERATOR_VERSION,
        "input": case.canonical_record(),
        "resolutions": [level["resolution"] for level in levels],
        "solver_versions": dict(solver_versions),
        "kind": "convergence",
    }
    fingerprint = _fingerprint(identity)
    destination = Path(output_root) / case.case_id / "convergence" / fingerprint
    if destination.is_dir():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=destination.parent))
    try:
        _write_json(staging / "input.json", case.canonical_record())
        _write_json(
            staging / "convergence.json",
            {
                "schema_version": 1,
                "case_id": case.case_id,
                "research_experiment": case.research_experiment,
                "levels": list(levels),
                "report": report.to_record(),
                "solver_versions": dict(solver_versions),
                "limitations": case.limitations,
            },
        )
        resolutions = [int(level["resolution"]) for level in levels]
        transmissions = [float(level["total_transmission"]) for level in levels]
        figure, axis = plt.subplots(figsize=(6.4, 4.5), constrained_layout=True)
        axis.plot(resolutions, transmissions, "o-", color="#006d77")
        axis.set(
            xlabel="resolution (pixels/um)",
            ylabel="total transmission",
            title=f"{case.geometry.kind} resolution convergence",
        )
        axis.grid(alpha=0.25)
        figure.savefig(staging / "convergence.png", dpi=160)
        plt.close(figure)
        _write_json(
            staging / "manifest.json",
            _manifest(
                staging,
                fingerprint,
                metadata={
                    "geometry_family": case.geometry.kind,
                    "dimensional_model": case.dimensional_model,
                    "polarization": case.source.polarization,
                    "ports": [port.model_dump(mode="json") for port in case.ports],
                    "power_checks": {"convergence": report.to_record()},
                },
            ),
        )
        try:
            os.replace(staging, destination)
        except OSError:
            if not destination.is_dir():
                raise
        return destination
    finally:
        if staging.exists():
            shutil.rmtree(staging)
