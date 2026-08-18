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


def _tree_snapshot(root: Path) -> dict[str, tuple[str, str | None]]:
    snapshot: dict[str, tuple[str, str | None]] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_file():
            snapshot[relative] = (
                "file",
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        elif path.is_dir():
            snapshot[relative] = ("directory", None)
        else:
            snapshot[relative] = ("other", None)
    return snapshot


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


@pytest.mark.parametrize(
    "command_order",
    [("solve", "converge"), ("converge", "solve")],
    ids=("solve-then-converge", "converge-then-solve"),
)
def test_solve_and_converge_have_distinct_workflow_evidence_in_either_order(
    command_order: tuple[str, str], tmp_path: Path
) -> None:
    case_path = PROJECT / "cases" / "1a_circular_analytic.json"
    for command in command_order:
        completed = run_cli(command, case_path, "--output", tmp_path)
        assert completed.returncode == 0, completed.stderr

    result_paths = sorted(tmp_path.rglob("result.json"))
    records = [
        json.loads(path.read_text(encoding="utf-8")) for path in result_paths
    ]
    assert len(records) == 2
    for path, record in zip(result_paths, records, strict=True):
        manifest = json.loads(
            (path.parent / "manifest.json").read_text(encoding="utf-8")
        )
        assert path.parent.name == record["case_fingerprint"]
        assert manifest["case_fingerprint"] == record["case_fingerprint"]
        assert all(
            artifact["case_fingerprint"] == record["case_fingerprint"]
            for artifact in manifest["artifacts"]
        )
    by_workflow = {record["workflow"]: record for record in records}
    assert set(by_workflow) == {"solve", "converge"}
    assert (
        by_workflow["solve"]["case_fingerprint"]
        != by_workflow["converge"]["case_fingerprint"]
    )

    convergence = by_workflow["converge"]["convergence"]
    assert convergence["level_source"] == "analytic-exact"
    assert convergence["levels"] == [
        {
            "level": "analytic-exact",
            "backend": "scipy-analytic",
            "metrics": by_workflow["converge"]["metrics"],
        }
    ]
    comparisons = convergence["comparisons"]
    assert set(comparisons) == {
        "root_residual",
        "normalization_error",
        "source_normalization_error",
        "probability_closure_error",
        "overlap_amplitude",
    }
    assert comparisons["overlap_amplitude"] == {
        "observed": by_workflow["converge"]["metrics"]["overlap_amplitude"],
        "operator": "ge",
        "limit": 0.9,
        "passed": True,
    }
    assert all(item["passed"] for item in comparisons.values())


def test_converge_preserves_backend_declared_fem_levels_and_gate_comparisons(
    tmp_path: Path,
) -> None:
    completed = run_cli(
        "converge",
        PROJECT / "cases" / "1c_rectangular.json",
        "--profile",
        "test",
        "--output",
        tmp_path,
    )

    assert completed.returncode == 0, completed.stderr
    result_path = _single_result(tmp_path)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    driver_paths = list(result_path.parent.glob("*_results.json"))
    assert len(driver_paths) == 1
    driver = json.loads(driver_paths[0].read_text(encoding="utf-8"))
    convergence = result["convergence"]
    assert convergence["level_source"] == "backend-declared"
    assert convergence["levels"] == driver["convergence"]
    assert [family["family"] for family in convergence["levels"]] == [
        "mesh_scale",
        "domain_scale",
        "order",
    ]
    assert all(family["points"] for family in convergence["levels"])
    assert set(convergence["comparisons"]) == {
        "mesh_neff_drift",
        "domain_neff_drift",
        "power_error",
        "eigenpair_residual",
        "tracked_overlap",
        "probability_closure_error",
    }
    for name, comparison in convergence["comparisons"].items():
        assert comparison["observed"] == result["metrics"][name]
        assert comparison["passed"] is True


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


@pytest.mark.parametrize(
    "nested", [False, True], ids=("equal-source", "nested-source")
)
def test_plot_rejects_source_or_descendant_output_without_mutating_source(
    nested: bool, tmp_path: Path
) -> None:
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        tmp_path,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(tmp_path).parent
    output = result_directory / "nested-plots" if nested else result_directory
    before = _tree_snapshot(result_directory)

    plotted = run_cli("plot", result_directory, "--output", output)

    assert plotted.returncode == 2
    assert "source result directory or its descendant" in plotted.stderr
    assert _tree_snapshot(result_directory) == before


def test_default_plot_output_applies_mount_guard_before_creating_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    simulated_mount = tmp_path / "mnt"
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        simulated_mount,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(simulated_mount).parent
    before = _tree_snapshot(simulated_mount)

    from experiments.maxwell_solver import cli

    monkeypatch.setattr(cli, "FORBIDDEN_OUTPUT_ROOT", simulated_mount, raising=False)
    exit_code = cli.main(["plot", str(result_directory)])

    assert exit_code == 2
    error = json.loads(capsys.readouterr().err)
    assert "must not resolve under" in error["message"]
    assert _tree_snapshot(simulated_mount) == before


def test_verify_environment_selects_the_explicit_analysis_environment() -> None:
    completed = run_cli(
        "verify-environment", "--analysis-type", "analytic_mode"
    )

    assert completed.returncode == 0, completed.stderr
    record = json.loads(completed.stdout)
    assert record["status"] == "accepted"
    assert list(record["environments"]) == ["maxwell-2d"]
    assert record["environments"]["maxwell-2d"]["status"] == "accepted"
