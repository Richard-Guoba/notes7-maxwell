from __future__ import annotations

import json
from pathlib import Path


def test_solve_reproduces_notes7_rectangular_reference(
    tmp_path: Path, rectangular_case_record: dict
) -> None:
    from experiments.maxwell_modes.schema import validate_case
    from experiments.maxwell_modes.workflow import solve_case

    case = validate_case(rectangular_case_record)
    outcome = solve_case(case, tmp_path)

    assert outcome["status"] == "accepted"
    assert outcome["reference"]["accepted"] is True
    assert outcome["reference"]["absolute_error"] <= 0.03
    run = Path(outcome["artifact_directory"])
    result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    principal = result["modes"][0]
    assert result["capability_limitations"]
    assert principal["terminology"]["Psi"].startswith("not produced")
    assert 1.44 < principal["effective_index"] < 2.0
    assert principal["propagation_constant_per_um"] > 0
    assert 0 <= principal["confinement_factor"] <= 1
    assert principal["effective_area_um2"] > 0
    assert 0 <= principal["polarization_fraction_te"] <= 1
    assert (run / "fields.npz").stat().st_size > 0
    assert (run / "mesh.msh").stat().st_size > 0


def test_converge_records_each_level_and_effective_index_drift(
    tmp_path: Path, rectangular_case_record: dict, monkeypatch
) -> None:
    from experiments.maxwell_modes import workflow
    from experiments.maxwell_modes.schema import validate_case

    values = iter((1.50, 1.505))

    def solve_level(case, run_root, *, label):
        value = next(values)
        return {
            "status": "accepted",
            "artifact_directory": str(run_root / label),
            "result": {"modes": [{"effective_index": value}]},
        }

    monkeypatch.setattr(workflow, "_solve_level", solve_level)
    case = validate_case(rectangular_case_record)

    outcome = workflow.converge_case(case, tmp_path)

    assert outcome["status"] == "accepted"
    assert outcome["effective_index_drift"] == 0.005
    assert outcome["capability_limitations"]
    assert [point["mesh_size_um"] for point in outcome["points"]] == [0.16, 0.12]
    assert json.loads((tmp_path / "convergence.json").read_text(encoding="utf-8")) == outcome
