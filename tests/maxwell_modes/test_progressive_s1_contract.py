from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest
from shapely.geometry import box
from shapely.ops import unary_union


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_ROOT = PROJECT_ROOT / "cases" / "research" / "progressive_s1"

EXPECTED_SOLVER = {
    "backend": "femwell",
    "profile": "production",
    "mode_count": 8,
    "mesh_order": 1,
    "mesh_size": {"value": 0.10, "unit": "um"},
    "cladding_mesh_size": {"value": 0.20, "unit": "um"},
    "domain_width": {"value": 4.0, "unit": "um"},
    "domain_height": {"value": 4.0, "unit": "um"},
    "effective_index_guess": 1.7,
    "field_grid_points": 161,
}

EXPECTED_CASES = {
    "s1-rectangle-anchor": {
        "filename": "rectangle-anchor.json",
        "fingerprint": "02faa393d89f36218792d5268668dcdabbf0f9349a0355c8eab871c493698fd3",
        "geometry": {
            "kind": "rectangular",
            "width": {"value": 0.66, "unit": "um"},
            "height": {"value": 0.30, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-circle-equal-area": {
        "filename": "circle-equal-area.json",
        "fingerprint": "900539e7388434e58b1243cf19b3d0692341a3bd2ec1af316ce89f79595dc40c",
        "geometry": {"kind": "circular", "radius": {"value": 0.251048516156520, "unit": "um"}},
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-ellipse-equal-area-ar2p2": {
        "filename": "ellipse-equal-area-ar2p2.json",
        "fingerprint": "65607a4f9715dcef23b5714d3fed2a4ffd6bd22d68346df8a82b2f9ce96f76d6",
        "geometry": {
            "kind": "elliptical",
            "radius_x": {"value": 0.372365125141519, "unit": "um"},
            "radius_y": {"value": 0.169256875064327, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-trapezoid-equal-area": {
        "filename": "trapezoid-equal-area.json",
        "fingerprint": "ae10dfb74d5249a3c1825a0f7cf9ba5d6015455f4117bc4fb04b487a7c15cf01",
        "geometry": {
            "kind": "polygonal",
            "vertex_unit": "um",
            "vertices": [[-0.40, -0.15], [0.40, -0.15], [0.26, 0.15], [-0.26, 0.15]],
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-slot-g0p10": {
        "filename": "slot-g0p10.json",
        "fingerprint": "ed739cefe01a7825ecbd98ac95ab9151062ebbd90cdfef6a66712ac348259cc2",
        "geometry": {
            "kind": "slot",
            "rail_width": {"value": 0.33, "unit": "um"},
            "height": {"value": 0.30, "unit": "um"},
            "gap": {"value": 0.10, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-ridge-equal-area": {
        "filename": "ridge-equal-area.json",
        "fingerprint": "ca9450617c0f763bb8f20c3ac903d1268ef823ec1759f2e4d04952a6aded2897",
        "geometry": {
            "kind": "ridge",
            "base_width": {"value": 0.90, "unit": "um"},
            "base_height": {"value": 0.10, "unit": "um"},
            "ridge_width": {"value": 0.54, "unit": "um"},
            "ridge_height": {"value": 0.20, "unit": "um"},
        },
        "materials": {"core_refractive_index": 2.0, "cladding_refractive_index": 1.44},
    },
    "s1-hybrid-disconnected-g0p10": {
        "filename": "hybrid-disconnected-g0p10.json",
        "fingerprint": "5d0e1a6b499210f64374e00b580453ef4e846660085c3e21bb53c129946c038a",
        "geometry": {
            "kind": "multi_region",
            "regions": [
                {
                    "name": "rectangle_core",
                    "refractive_index": 2.0,
                    "offset": [-0.154980976127541, 0.0],
                    "shape": {
                        "kind": "rectangular",
                        "width": {"value": 0.44, "unit": "um"},
                        "height": {"value": 0.30, "unit": "um"},
                    },
                },
                {
                    "name": "circle_core",
                    "refractive_index": 2.0,
                    "offset": [0.309961952255082, 0.0],
                    "shape": {"kind": "circular", "radius": {"value": 0.144942928382623, "unit": "um"}},
                },
            ],
        },
        "materials": {"cladding_refractive_index": 1.44},
    },
}


@pytest.mark.parametrize("case_id", EXPECTED_CASES, ids=EXPECTED_CASES)
def test_progressive_s1_case_contract(case_id: str) -> None:
    """Preregistered S1 producer cases preserve the frozen coarse-level inputs."""
    from experiments.maxwell_modes.artifacts import case_fingerprint
    from experiments.maxwell_modes.schema import load_case

    expected = EXPECTED_CASES[case_id]
    case = load_case(CASE_ROOT / expected["filename"])

    assert case.case_id == case_id
    assert case.geometry == expected["geometry"]
    assert case.materials == expected["materials"]
    assert case.wavelength == {"value": 1.55, "unit": "um"}
    assert case.solver == EXPECTED_SOLVER
    assert case.outputs == {"fields": True, "mesh": True}
    assert case.reference is None
    assert case_fingerprint(case) == expected["fingerprint"]


@pytest.mark.parametrize("case_id", EXPECTED_CASES, ids=EXPECTED_CASES)
def test_progressive_s1_producer_geometry(case_id: str) -> None:
    """Each producer input materializes a contained, near-equal-area core geometry."""
    from experiments.maxwell_modes.geometry import build_regions
    from experiments.maxwell_modes.schema import load_case

    expected = EXPECTED_CASES[case_id]
    case = load_case(CASE_ROOT / expected["filename"])
    regions = build_regions(case)
    domain = box(-2.0, -2.0, 2.0, 2.0)

    assert abs(sum(p.area for p in regions.polygons.values()) - 0.198) / 0.198 <= 0.001
    assert domain.contains(unary_union(tuple(regions.polygons.values())))
    if case_id == "s1-hybrid-disconnected-g0p10":
        assert abs(regions.polygons["rectangle_core"].distance(regions.polygons["circle_core"]) - 0.10) <= 1e-12
    if case_id == "s1-slot-g0p10":
        assert abs(regions.polygons["rail_left"].distance(regions.polygons["rail_right"]) - 0.10) <= 1e-12


EXPECTED_INVOCATION_FINGERPRINTS = {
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


EXPECTED_SOLVER_SOURCE_FILES = {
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
}


def _base_record(case_id: str) -> dict[str, object]:
    filename = EXPECTED_CASES[case_id]["filename"]
    return json.loads((CASE_ROOT / filename).read_text(encoding="utf-8"))


def _without_numerical_variation(record: dict[str, object]) -> str:
    stripped = deepcopy(record)
    solver = stripped["solver"]
    assert isinstance(solver, dict)
    for name in (
        "mesh_size",
        "cladding_mesh_size",
        "domain_width",
        "domain_height",
        "mesh_order",
        "field_grid_points",
    ):
        del solver[name]
    return json.dumps(stripped, sort_keys=True, separators=(",", ":"), allow_nan=False)


def test_progressive_s1_matrix_freezes_declared_order_and_fingerprints() -> None:
    """Changing a planned level, ordering, or input fingerprint breaks the frozen campaign matrix."""
    from experiments.maxwell_modes.artifacts import case_fingerprint
    from experiments.maxwell_modes.schema import validate_case
    from scripts.progressive_s1_contract import (
        D6_FINE,
        M1_COARSE,
        M1_FINE,
        M1_MEDIUM,
        mandatory_plan,
        materialize_case,
    )

    plan = mandatory_plan(PROJECT_ROOT)
    assert len(plan) == 30
    assert [spec.planned_id for spec in plan[:4]] == [
        "s1-rectangle-anchor--m1-coarse",
        "s1-rectangle-anchor--m1-medium",
        "s1-rectangle-anchor--m1-fine",
        "s1-rectangle-anchor--d6-fine",
    ]
    assert [spec.level for spec in plan[:4]] == [M1_COARSE, M1_MEDIUM, M1_FINE, D6_FINE]
    assert [spec.planned_id for spec in plan[-2:]] == [
        "s1-slot-g0p10--o2-fine",
        "s1-ridge-equal-area--o2-fine",
    ]
    fingerprints = {
        spec.planned_id: case_fingerprint(
            validate_case(materialize_case(_base_record(spec.case_id), spec.level))
        )
        for spec in plan
    }
    assert len(set(fingerprints.values())) == 30
    assert fingerprints == EXPECTED_INVOCATION_FINGERPRINTS


def test_progressive_s1_budget_freezes_30_plus_2_plus_2() -> None:
    """Changing the mandatory, adaptive, retry, or hard limits invalidates the stated invocation budget."""
    from scripts.progressive_s1_contract import ADAPTIVE_LIMIT, HARD_LIMIT, MANDATORY_LIMIT, RETRY_LIMIT

    assert (MANDATORY_LIMIT, ADAPTIVE_LIMIT, RETRY_LIMIT, HARD_LIMIT) == (30, 2, 2, 34)
    assert MANDATORY_LIMIT + ADAPTIVE_LIMIT + RETRY_LIMIT == HARD_LIMIT


def test_progressive_s1_fingerprint_templates_have_no_hidden_case_variation() -> None:
    """Changing a material or physical field between numerical levels must be rejected by this matrix contract."""
    from scripts.progressive_s1_contract import adaptive_spec, mandatory_plan, materialize_case

    plan = (*mandatory_plan(PROJECT_ROOT), *(adaptive_spec(case_id, kind) for case_id in EXPECTED_CASES for kind in ("mesh", "domain")))
    records_by_case: dict[str, list[dict[str, object]]] = {case_id: [] for case_id in EXPECTED_CASES}
    for spec in plan:
        record = materialize_case(_base_record(spec.case_id), spec.level)
        solver = record["solver"]
        assert isinstance(solver, dict)
        domain = solver["domain_width"]
        assert isinstance(domain, dict)
        assert solver["field_grid_points"] == 40 * domain["value"] + 1
        records_by_case[spec.case_id].append(record)
    for records in records_by_case.values():
        assert {_without_numerical_variation(record) for record in records} == {
            _without_numerical_variation(records[0])
        }


def test_progressive_s1_adaptive_specs_are_fixed_templates() -> None:
    """Swapping adaptive mesh/domain levels or phases changes the bounded rescue inputs."""
    from scripts.progressive_s1_contract import D8_FINE, M1_ULTRAFINE, adaptive_spec

    for case_id in EXPECTED_CASES:
        assert adaptive_spec(case_id, "mesh").phase == "adaptive"
        assert adaptive_spec(case_id, "mesh").planned_id == f"{case_id}--m1-ultrafine"
        assert adaptive_spec(case_id, "mesh").level == M1_ULTRAFINE
        assert adaptive_spec(case_id, "domain").phase == "adaptive"
        assert adaptive_spec(case_id, "domain").planned_id == f"{case_id}--d8-fine"
        assert adaptive_spec(case_id, "domain").level == D8_FINE


def test_progressive_s1_fingerprint_solver_source_identity_freezes_the_closure() -> None:
    """Dropping a stable solver import or changing its bytes invalidates the pinned source identity."""
    from scripts.progressive_s1_contract import SOLVER_SOURCE_DIGEST, solver_source_identity

    identity = solver_source_identity(PROJECT_ROOT)
    assert identity["algorithm"] == "sha256"
    assert identity["aggregate_sha256"] == SOLVER_SOURCE_DIGEST
    assert {entry["path"] for entry in identity["files"]} == EXPECTED_SOLVER_SOURCE_FILES
