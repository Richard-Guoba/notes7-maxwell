from __future__ import annotations

import json
from pathlib import Path


def test_artifact_run_preserves_input_fields_metrics_log_and_fingerprint(
    tmp_path: Path, rectangular_case_record: dict
) -> None:
    import numpy as np

    from experiments.maxwell_modes.artifacts import publish_run
    from experiments.maxwell_modes.schema import validate_case

    case = validate_case(rectangular_case_record)
    run = publish_run(
        case,
        output_root=tmp_path,
        result={"status": "accepted", "modes": [{"effective_index": 1.5}]},
        fields={"mode_0_Ex": np.asarray([1 + 2j])},
        environment={"python": "3.12", "femwell": "0.1.12"},
        solver_log="synthetic solve\n",
    )

    names = {path.name for path in run.iterdir()}
    assert names == {"environment.json", "fields.npz", "input.json", "manifest.json", "result.json", "solver.log"}
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert run.name == manifest["fingerprint"]
    assert set(manifest["files"]) == names - {"manifest.json"}
    assert json.loads((run / "input.json").read_text(encoding="utf-8")) == case.materialized_record()
