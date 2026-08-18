from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest


PROJECT = Path(__file__).resolve().parents[2]
LAUNCHER = PROJECT / "bin" / "notes7-maxwell"


def run_cli(*arguments: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(LAUNCHER), *(str(argument) for argument in arguments)],
        cwd=PROJECT,
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.fixture
def weak_case(tmp_path: Path) -> Path:
    original = json.loads(
        (PROJECT / "cases" / "1a_circular_analytic.json").read_text(
            encoding="utf-8"
        )
    )
    record = deepcopy(original)
    record["case_id"] = "weak_gate_case"
    record["acceptance"]["overlap_amplitude"] = {
        "operator": "ge",
        "limit": 0.999999,
    }
    path = tmp_path / "weak-case.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def _single_result(root: Path) -> Path:
    matches = list(root.rglob("result.json"))
    assert len(matches) == 1, matches
    return matches[0]


def test_analytic_end_to_end_publishes_a_manifest_verified_result(
    tmp_path: Path,
) -> None:
    completed = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        tmp_path,
    )

    assert completed.returncode == 0, completed.stderr
    result_path = _single_result(tmp_path)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["status"] == "accepted"
    assert result["backend"]["name"] == "scipy-analytic"
    names = {path.name for path in result_path.parent.iterdir()}
    assert {
        "input.json",
        "result.json",
        "validation.json",
        "environment.json",
        "manifest.json",
        "solver.log",
        "fields.npz",
        "electric_field.png",
    } <= names
    manifest = json.loads(
        (result_path.parent / "manifest.json").read_text(encoding="utf-8")
    )
    for artifact in manifest["artifacts"]:
        data = (result_path.parent / artifact["path"]).read_bytes()
        assert len(data) == artifact["size"]
        assert hashlib.sha256(data).hexdigest() == artifact["sha256"]


def test_failed_gate_is_preserved_but_not_published(
    weak_case: Path, tmp_path: Path
) -> None:
    output = tmp_path / "outputs"

    completed = run_cli("solve", weak_case, "--output", output)

    assert completed.returncode != 0
    assert not (output / "weak_gate_case").exists()
    result_path = _single_result(output / "_unaccepted")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    validation = json.loads(
        (result_path.parent / "validation.json").read_text(encoding="utf-8")
    )
    assert result["status"] == "computed-unaccepted"
    assert not validation["accepted"]
    assert any("overlap_amplitude" in failure for failure in validation["failures"])


def test_converge_runs_the_declared_analytic_acceptance_comparison(
    tmp_path: Path,
) -> None:
    completed = run_cli(
        "converge",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        tmp_path,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(_single_result(tmp_path).read_text(encoding="utf-8"))
    assert result["status"] == "accepted"
    assert result["workflow"] == "converge"


def test_plot_validates_a_result_and_writes_only_new_plots(tmp_path: Path) -> None:
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        tmp_path,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(tmp_path).parent
    before = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in result_directory.iterdir()
    }

    plotted = run_cli("plot", result_directory)

    assert plotted.returncode == 0, plotted.stderr
    record = json.loads(plotted.stdout)
    output = Path(record["output_directory"])
    assert output.parent == result_directory.parent
    assert output != result_directory
    assert {path.suffix for path in output.iterdir()} == {".png"}
    assert len(list(output.iterdir())) >= 4
    after = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in result_directory.iterdir()
    }
    assert after == before


def test_verify_environment_selects_the_explicit_analysis_environment() -> None:
    completed = run_cli(
        "verify-environment", "--analysis-type", "analytic_mode"
    )

    assert completed.returncode == 0, completed.stderr
    record = json.loads(completed.stdout)
    assert record["status"] == "accepted"
    assert list(record["environments"]) == ["maxwell-2d"]
    assert record["environments"]["maxwell-2d"]["status"] == "accepted"
