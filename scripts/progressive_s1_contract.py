"""Frozen S1 case materialization, invocation plan, and solver lineage inputs."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Literal, Mapping, Sequence

from experiments.maxwell_modes.schema import validate_case


SOLVER_BASELINE_COMMIT = "ae5606ad4bdc2be508ae649107e0a501627cafa8"
LOCK_SHA256 = "5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a"
SOLVER_SOURCE_DIGEST = "54c126f547966b4a5b407849c54ad070e6ce3f863786771c252e981aa9a34926"
MANDATORY_LIMIT = 30
ADAPTIVE_LIMIT = 2
RETRY_LIMIT = 2
HARD_LIMIT = 34

CASE_IDS = (
    "s1-rectangle-anchor",
    "s1-circle-equal-area",
    "s1-ellipse-equal-area-ar2p2",
    "s1-trapezoid-equal-area",
    "s1-slot-g0p10",
    "s1-ridge-equal-area",
    "s1-hybrid-disconnected-g0p10",
)

SOLVER_SOURCE_FILES = (
    "bin/notes7-modes",
    "notes/07_photon_modes_waveguides_and_loss/experiments/__init__.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/__init__.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_geometry.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/fem_modes.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/modal_analysis.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/paths.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/common/photon_sources.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/__init__.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/__main__.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/artifacts.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/capabilities.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/cli.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/geometry.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/schema.py",
    "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_modes/workflow.py",
)


@dataclass(frozen=True)
class NumericLevel:
    level_id: str
    core_mesh_um: float
    cladding_mesh_um: float
    domain_um: float
    field_grid_points: int
    mesh_order: int


@dataclass(frozen=True)
class InvocationSpec:
    planned_id: str
    case_id: str
    phase: str
    level: NumericLevel


M1_COARSE = NumericLevel("m1-coarse", 0.10, 0.20, 4.0, 161, 1)
M1_MEDIUM = NumericLevel("m1-medium", 0.075, 0.15, 4.0, 161, 1)
M1_FINE = NumericLevel("m1-fine", 0.05, 0.10, 4.0, 161, 1)
D6_FINE = NumericLevel("d6-fine", 0.05, 0.10, 6.0, 241, 1)
O2_FINE = NumericLevel("o2-fine", 0.05, 0.10, 4.0, 161, 2)
M1_ULTRAFINE = NumericLevel("m1-ultrafine", 0.0375, 0.075, 4.0, 161, 1)
D8_FINE = NumericLevel("d8-fine", 0.05, 0.10, 8.0, 321, 1)


def materialize_case(base_record: Mapping[str, object], level: NumericLevel) -> dict[str, object]:
    """Return the stable schema's canonical record for one frozen numerical level."""
    record = deepcopy(dict(base_record))
    solver = record["solver"]
    if not isinstance(solver, dict):
        raise TypeError("base case solver must be an object")
    solver.update(
        {
            "mesh_size": {"value": level.core_mesh_um, "unit": "um"},
            "cladding_mesh_size": {"value": level.cladding_mesh_um, "unit": "um"},
            "domain_width": {"value": level.domain_um, "unit": "um"},
            "domain_height": {"value": level.domain_um, "unit": "um"},
            "field_grid_points": level.field_grid_points,
            "mesh_order": level.mesh_order,
        }
    )
    return validate_case(record).materialized_record()


def mandatory_plan(project_root: Path) -> Sequence[InvocationSpec]:
    """Return the pre-registered 30-invocation plan in execution order."""
    del project_root
    plan = [
        InvocationSpec(
            f"{case_id}--{level.level_id}",
            case_id,
            "anchor" if case_id == CASE_IDS[0] else "main",
            level,
        )
        for case_id in CASE_IDS
        for level in (M1_COARSE, M1_MEDIUM, M1_FINE, D6_FINE)
    ]
    plan.extend(
        (
            InvocationSpec("s1-slot-g0p10--o2-fine", "s1-slot-g0p10", "main", O2_FINE),
            InvocationSpec("s1-ridge-equal-area--o2-fine", "s1-ridge-equal-area", "main", O2_FINE),
        )
    )
    return tuple(plan)


def adaptive_spec(case_id: str, kind: Literal["mesh", "domain"]) -> InvocationSpec:
    """Return the sole allowable rescue template for one selected case and direction."""
    level = M1_ULTRAFINE if kind == "mesh" else D8_FINE
    return InvocationSpec(f"{case_id}--{level.level_id}", case_id, "adaptive", level)


def solver_source_identity(project_root: Path) -> dict[str, object]:
    """Hash the fixed stable solver closure using the S1 line-oriented aggregate."""
    root = Path(project_root).resolve(strict=True)
    files = [
        {
            "path": relative_path,
            "sha256": hashlib.sha256((root / relative_path).read_bytes()).hexdigest(),
        }
        for relative_path in sorted(SOLVER_SOURCE_FILES)
    ]
    aggregate_bytes = "".join(f"{entry['sha256']}  {entry['path']}\n" for entry in files).encode("utf-8")
    return {
        "algorithm": "sha256",
        "aggregate_sha256": hashlib.sha256(aggregate_bytes).hexdigest(),
        "files": files,
    }
