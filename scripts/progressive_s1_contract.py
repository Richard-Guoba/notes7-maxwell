"""Frozen S1 case materialization, invocation plan, and solver lineage inputs."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
from pathlib import Path
from types import MappingProxyType
from typing import Literal, Mapping, Sequence

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.schema import load_case, validate_case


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

BASE_CASE_FILES: Mapping[str, str] = MappingProxyType(
    {
        "s1-rectangle-anchor": "rectangle-anchor.json",
        "s1-circle-equal-area": "circle-equal-area.json",
        "s1-ellipse-equal-area-ar2p2": "ellipse-equal-area-ar2p2.json",
        "s1-trapezoid-equal-area": "trapezoid-equal-area.json",
        "s1-slot-g0p10": "slot-g0p10.json",
        "s1-ridge-equal-area": "ridge-equal-area.json",
        "s1-hybrid-disconnected-g0p10": "hybrid-disconnected-g0p10.json",
    }
)

PLANNED_CASE_FINGERPRINTS: Mapping[str, str] = MappingProxyType(
    {
        "s1-rectangle-anchor--m1-coarse": "02faa393d89f36218792d5268668dcdabbf0f9349a0355c8eab871c493698fd3",
        "s1-rectangle-anchor--m1-medium": "169ec524ed7816f4c403f91849728c1d7502d75407f31099a8e4ec25b3688b2c",
        "s1-rectangle-anchor--m1-fine": "253e8a5da8e0fede7b969ae48c6bea06bb6e80e0a0e868e19bfcb0de311fb2d9",
        "s1-rectangle-anchor--d6-fine": "465d7146cb018e18888d2f23fff3cfffea5e254fcdad4fbc94c7c0c67883f96d",
        "s1-circle-equal-area--m1-coarse": "900539e7388434e58b1243cf19b3d0692341a3bd2ec1af316ce89f79595dc40c",
        "s1-circle-equal-area--m1-medium": "11ea89185982c0d1d2d3ad5ee9794e556cbff4fc3c0098a1aa888906313753dc",
        "s1-circle-equal-area--m1-fine": "143ca38e8dcac98d744e285397eaabb4f5da83e0f88bfc2c758f34904d26fcb5",
        "s1-circle-equal-area--d6-fine": "36014d4c168c22e72ad6dfb017c2c0a51d280a75fdcd12b5d95ac4a4194f08ee",
        "s1-ellipse-equal-area-ar2p2--m1-coarse": "65607a4f9715dcef23b5714d3fed2a4ffd6bd22d68346df8a82b2f9ce96f76d6",
        "s1-ellipse-equal-area-ar2p2--m1-medium": "1f138608558209f8a693d43529cc38ca428bda5767c089525e7dda219aac8917",
        "s1-ellipse-equal-area-ar2p2--m1-fine": "bff08952e41b61b52a68d6bf2ff134cbcf943d3ef158d9a97773293933e1d948",
        "s1-ellipse-equal-area-ar2p2--d6-fine": "de479045690d57f4bca4a9bfb24b6f011ef641ce567e5a7a9e46820200617d73",
        "s1-trapezoid-equal-area--m1-coarse": "ae10dfb74d5249a3c1825a0f7cf9ba5d6015455f4117bc4fb04b487a7c15cf01",
        "s1-trapezoid-equal-area--m1-medium": "5d470fd66d16a69321454550ab3e6f38c58bc5c9528bc5da5bd18292a074f61d",
        "s1-trapezoid-equal-area--m1-fine": "30d981af440d268a4393832805de7665251c37be99d7b50e56e1f6636de75ed3",
        "s1-trapezoid-equal-area--d6-fine": "d5357ac21c12c37f5b7ae7fb72ef5e212062cb9da3e18262366e7a7d4387f35c",
        "s1-slot-g0p10--m1-coarse": "ed739cefe01a7825ecbd98ac95ab9151062ebbd90cdfef6a66712ac348259cc2",
        "s1-slot-g0p10--m1-medium": "7da9c5d227f943db9283a154d392129d886df8dc582d22ef357b344897ea0dec",
        "s1-slot-g0p10--m1-fine": "baa989e385e7c9b25205ea10660c47b8b593d93f778ad62104f732d58a7e6c2a",
        "s1-slot-g0p10--d6-fine": "4e2cbf56eb0da41df4174b838355e6ca06b5097b1117735ffeea5d4ac9dabf68",
        "s1-slot-g0p10--o2-fine": "bffba171265eb7b759f78dd2cbad000793756cc71047c37fc97522e0b38e3f35",
        "s1-ridge-equal-area--m1-coarse": "ca9450617c0f763bb8f20c3ac903d1268ef823ec1759f2e4d04952a6aded2897",
        "s1-ridge-equal-area--m1-medium": "b85b188aa030ebc8b4a4455018d978115a840292d8293eb60c1669461fb2faac",
        "s1-ridge-equal-area--m1-fine": "f5043bbd5263f8a84fc19cd92cf52c50ca0f16c754bd82907e0ee354a33ac0d6",
        "s1-ridge-equal-area--d6-fine": "3a4e4424c35a9050b4aa516952133db59e68f6a389895d42d0d09042632a2b2b",
        "s1-ridge-equal-area--o2-fine": "22bbf96d9ffcad76c05b8bac54b3f8279702cd69c3ed5eb7543d28a7bbb7060e",
        "s1-hybrid-disconnected-g0p10--m1-coarse": "5d0e1a6b499210f64374e00b580453ef4e846660085c3e21bb53c129946c038a",
        "s1-hybrid-disconnected-g0p10--m1-medium": "9d04e56bc0e01ad7f59b348bd4c97d96648ea51e1334da74d3233dac2c02db29",
        "s1-hybrid-disconnected-g0p10--m1-fine": "31f4cd27ee84feec6288b8164cd10bdffd24812d7b1a5192f98d1ce2487a0997",
        "s1-hybrid-disconnected-g0p10--d6-fine": "0daac4ff3553145d60a40a54947eb79d86760dfa8ff8245a53139e2df11bdd58",
    }
)

ADAPTIVE_CASE_FINGERPRINTS: Mapping[str, str] = MappingProxyType(
    {
        "s1-rectangle-anchor--m1-ultrafine": "de7044e2742075f437d3b0d038067342a96c3a0f38552c02cb2a3c0ff0367e74",
        "s1-rectangle-anchor--d8-fine": "d2475deef38fc255bebad13dc501e3d5fc84a01202d106c3554ba3f136224f60",
        "s1-circle-equal-area--m1-ultrafine": "500c9973082f09418ab555c118b4f11dd5411be9056660da80bfeb8e2c822ad9",
        "s1-circle-equal-area--d8-fine": "37bb59a09674ec2423480dd83cf3ae1ad7f6066235e9e82b98f975459f7e1ca8",
        "s1-ellipse-equal-area-ar2p2--m1-ultrafine": (
            "205cfab30f0833a7111010ab6f89d09e8c5b3555cf0031818339684f10b26090"
        ),
        "s1-ellipse-equal-area-ar2p2--d8-fine": "0a201bc3071b67e484b67c9bf1a5c5406a914ad29b34e61ae914aec7ccda0c80",
        "s1-trapezoid-equal-area--m1-ultrafine": "a27cf7809701d2152a637a1ff12f663d1b5de30093bfb255743356471ec505c9",
        "s1-trapezoid-equal-area--d8-fine": "0ec341887bcc67bdfdba67256bd81502a8c2e1cccd19071b0194dfc3c6c00c9b",
        "s1-slot-g0p10--m1-ultrafine": "bbd1b1f11c692b5d50491e814f5f5ddf04209c00c86afacf110ff2402c81681c",
        "s1-slot-g0p10--d8-fine": "e5a7138736881ebb8f66aaf3061c139981eb6fbc76fb6426210eca8ab7cb93f9",
        "s1-ridge-equal-area--m1-ultrafine": "12ded104cb14d3285978f7c79f3e97061df2ff95d9055078f3d3a7a53fab3ffe",
        "s1-ridge-equal-area--d8-fine": "2c3dd2fd585fcb76f8cde016c2d4436c5d2e8b5b55bf0117c1a50583df7ca706",
        "s1-hybrid-disconnected-g0p10--m1-ultrafine": (
            "9d08c1a111c2d2621be960b03e488efb79c3987bb2caf9afdede7279eb8cdcb9"
        ),
        "s1-hybrid-disconnected-g0p10--d8-fine": "7db904b225675e3c52431b3aea51654fe0b25cd446b7b28b95e65f5567d85f53",
    }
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


def planned_input_contract(
    project_root: Path,
    expected: InvocationSpec,
) -> tuple[dict[str, object], str]:
    """Return the authoritative materialized input and fingerprint for an invocation."""
    if not isinstance(expected, InvocationSpec):
        raise TypeError("expected must be an InvocationSpec")
    invocations = (
        *mandatory_plan(project_root),
        *(
            adaptive_spec(case_id, kind)
            for case_id in CASE_IDS
            for kind in ("mesh", "domain")
        ),
    )
    by_planned_id = {invocation.planned_id: invocation for invocation in invocations}
    authoritative = by_planned_id.get(expected.planned_id)
    if authoritative is None or authoritative != expected:
        raise ValueError("InvocationSpec does not match the frozen planned_id/case/phase/level")
    case_path = (
        Path(project_root)
        / "cases"
        / "research"
        / "progressive_s1"
        / BASE_CASE_FILES[expected.case_id]
    )
    record = materialize_case(load_case(case_path).materialized_record(), expected.level)
    fingerprint = case_fingerprint(validate_case(record))
    frozen_fingerprint = PLANNED_CASE_FINGERPRINTS.get(
        expected.planned_id,
        ADAPTIVE_CASE_FINGERPRINTS.get(expected.planned_id),
    )
    if frozen_fingerprint is None:
        raise ValueError("valid invocation has no contract-owned frozen fingerprint")
    if fingerprint != frozen_fingerprint:
        raise ValueError("contract-owned planned input fingerprint has drifted")
    return record, fingerprint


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
