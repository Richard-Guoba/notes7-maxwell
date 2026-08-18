from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import ModuleType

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
    environment = json.loads(
        (result_path.parent / "environment.json").read_text(encoding="utf-8")
    )
    identity = result["generator_source_identity"]
    assert identity["aggregate_sha256"] == environment[
        "generator_source_identity"
    ]["aggregate_sha256"]
    assert identity["aggregate_sha256"] == manifest[
        "generator_source_identity"
    ]["aggregate_sha256"]
    for artifact in manifest["artifacts"]:
        data = (result_path.parent / artifact["path"]).read_bytes()
        assert len(data) == artifact["size"]
        assert hashlib.sha256(data).hexdigest() == artifact["sha256"]


def test_cli_staging_remains_bound_when_output_root_is_swapped(
    tmp_path: Path, monkeypatch
) -> None:
    from contextlib import contextmanager
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    output = tmp_path / "output"
    output.mkdir()
    retained_name = tmp_path / "retained-output"
    real_open = cli.open_owned_directory
    swapped = False

    @contextmanager
    def swap_after_open(path, *args, **kwargs):
        nonlocal swapped
        with real_open(path, *args, **kwargs) as owned:
            if Path(path) == output and not swapped:
                output.rename(retained_name)
                output.mkdir()
                swapped = True
            yield owned

    monkeypatch.setattr(cli, "open_owned_directory", swap_after_open)
    case = load_case(PROJECT / "cases" / "1a_circular_analytic.json")

    assert cli._solve_2d(case, output, profile="production", workflow="solve") == 0
    assert swapped
    assert tuple(output.iterdir()) == ()
    published = list((retained_name / case.case_id).glob("*/result.json"))
    assert len(published) == 1


def test_cli_rejects_frozen_notes_output_without_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver import cli

    frozen = tmp_path / "frozen-notes"
    frozen.mkdir()
    marker = frozen / "marker.txt"
    marker.write_text("immutable\n", encoding="utf-8")
    before = _tree_snapshot(frozen)
    monkeypatch.setattr(cli, "NOTES_ROOT", frozen)
    monkeypatch.setattr(
        cli,
        "_solve_2d",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("frozen output must be rejected before solving")
        ),
    )

    status = cli.main(
        [
            "solve",
            str(PROJECT / "cases" / "1a_circular_analytic.json"),
            "--output",
            str(frozen / "forbidden-output"),
        ]
    )

    assert status == 2
    assert _tree_snapshot(frozen) == before


def test_cli_output_creation_does_not_follow_an_ancestor_swapped_to_a_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver import cli

    ancestor = tmp_path / "requested-parent"
    ancestor.mkdir()
    preserved = tmp_path / "preserved-parent"
    victim = tmp_path / "victim"
    victim.mkdir()
    output = ancestor / "run"
    real_validate = cli._validated_output_path

    def swap_after_validation(path):
        validated = real_validate(path)
        ancestor.rename(preserved)
        ancestor.symlink_to(victim, target_is_directory=True)
        return validated

    monkeypatch.setattr(cli, "_validated_output_path", swap_after_validation)

    with pytest.raises(ValueError, match="link"):
        cli._safe_output_root(output)

    assert tuple(victim.iterdir()) == ()


def test_cli_rechecks_source_identity_before_3d_cache_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver import cli

    qualifier = ModuleType("scripts.qualify_maxwell_3d")
    qualifier._LOCK = PROJECT / "environments" / "maxwell-3d-explicit.lock.txt"
    qualifier._sha256 = lambda path: "1" * 64
    qualifier._validate_output_root = lambda *args, **kwargs: None
    qualifier.current_backend_versions = lambda: {"python": "test"}
    qualifier.current_generator_source_identity = lambda: {
        "algorithm": "sha256",
        "aggregate_sha256": "2" * 64,
        "files": [{"path": "generator.py", "sha256": "3" * 64}],
    }
    qualifier.publish_cavity_evidence = lambda *args, **kwargs: None
    backend = ModuleType("experiments.maxwell_solver.backends.dolfinx_3d")
    backend.converge_cavity = lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("a verified cache must precede the 3D solve")
    )
    monkeypatch.setitem(sys.modules, "scripts.qualify_maxwell_3d", qualifier)
    monkeypatch.setitem(
        sys.modules,
        "experiments.maxwell_solver.backends.dolfinx_3d",
        backend,
    )
    monkeypatch.setattr(cli, "_running_in_environment", lambda name: True)
    monkeypatch.setattr(
        cli,
        "_verified_workflow_cache",
        lambda *args, **kwargs: tmp_path / "cache",
    )
    monkeypatch.setattr(
        cli,
        "verify_generator_source_identity",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            RuntimeError("3D generator source changed before cache return")
        ),
    )

    with pytest.raises(RuntimeError, match="before cache return"):
        cli._solve_3d(
            PROJECT / "cases" / "3d_pec_cavity_te101.json",
            tmp_path,
            workflow="converge",
        )


@pytest.mark.parametrize(
    "record_name", ["result.json", "environment.json", "manifest.json"]
)
def test_cli_rejects_manifest_valid_cache_with_inconsistent_source_identity(
    tmp_path: Path, record_name: str
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    output = tmp_path / "output"
    output.mkdir()
    case = load_case(PROJECT / "cases" / "1a_circular_analytic.json")
    assert cli._solve_2d(
        case, output, profile="production", workflow="solve"
    ) == 0
    result_directory = _single_result(output).parent
    target = result_directory / record_name
    record = json.loads(target.read_text(encoding="utf-8"))
    record.setdefault("generator_source_identity", {})["aggregate_sha256"] = "0" * 64
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if record_name != "manifest.json":
        manifest_path = result_directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifact = next(
            item for item in manifest["artifacts"] if item["path"] == record_name
        )
        data = target.read_bytes()
        artifact["size"] = len(data)
        artifact["sha256"] = hashlib.sha256(data).hexdigest()
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

    with pytest.raises(RuntimeError, match="cache metadata"):
        cli._solve_2d(case, output, profile="production", workflow="solve")


@pytest.mark.parametrize("record_name", ["input.json", "validation.json"])
def test_cli_rejects_manifest_valid_cache_with_inconsistent_acceptance_records(
    tmp_path: Path, record_name: str
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    output = tmp_path / "output"
    output.mkdir()
    case = load_case(PROJECT / "cases" / "1a_circular_analytic.json")
    assert cli._solve_2d(
        case, output, profile="production", workflow="solve"
    ) == 0
    result_directory = _single_result(output).parent
    target = result_directory / record_name
    record = json.loads(target.read_text(encoding="utf-8"))
    if record_name == "input.json":
        record["case_id"] = "manifest_valid_but_wrong_case"
    else:
        record["accepted"] = False
        record["failures"] = ["forged acceptance failure"]
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    manifest_path = result_directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifact = next(
        item for item in manifest["artifacts"] if item["path"] == record_name
    )
    data = target.read_bytes()
    artifact["size"] = len(data)
    artifact["sha256"] = hashlib.sha256(data).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    with pytest.raises(RuntimeError, match="cache metadata"):
        cli._solve_2d(case, output, profile="production", workflow="solve")


def test_cli_rejects_manifest_valid_cache_with_missing_backend_record(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    output = tmp_path / "output"
    output.mkdir()
    case = load_case(PROJECT / "cases" / "1a_circular_analytic.json")
    assert cli._solve_2d(
        case, output, profile="production", workflow="solve"
    ) == 0
    result_directory = _single_result(output).parent
    result_path = result_directory / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result["backend"] = None
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    manifest_path = result_directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifact = next(
        item for item in manifest["artifacts"] if item["path"] == "result.json"
    )
    data = result_path.read_bytes()
    artifact["size"] = len(data)
    artifact["sha256"] = hashlib.sha256(data).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    with pytest.raises(RuntimeError, match="cache metadata"):
        cli._solve_2d(case, output, profile="production", workflow="solve")


def test_cli_cache_revalidates_captured_records_after_transient_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    output = tmp_path / "output"
    output.mkdir()
    case = load_case(PROJECT / "cases" / "1a_circular_analytic.json")
    assert cli._solve_2d(
        case, output, profile="production", workflow="solve"
    ) == 0
    result_directory = _single_result(output).parent
    environment_path = result_directory / "environment.json"
    manifest_path = result_directory / "manifest.json"
    valid_environment = environment_path.read_bytes()
    valid_manifest = manifest_path.read_bytes()
    environment = json.loads(valid_environment)
    environment["generator_source_identity"]["aggregate_sha256"] = "0" * 64
    forged_environment = (json.dumps(environment, indent=2) + "\n").encode()
    environment_path.write_bytes(forged_environment)
    manifest = json.loads(valid_manifest)
    artifact = next(
        item for item in manifest["artifacts"] if item["path"] == "environment.json"
    )
    artifact["size"] = len(forged_environment)
    artifact["sha256"] = hashlib.sha256(forged_environment).hexdigest()
    forged_manifest = (json.dumps(manifest, indent=2) + "\n").encode()
    manifest_path.write_bytes(forged_manifest)
    real_validate = cli._validated_cache_path
    validations = 0

    def swap_between_validations(*args, **kwargs):
        nonlocal validations
        value = real_validate(*args, **kwargs)
        validations += 1
        if validations == 1:
            environment_path.write_bytes(valid_environment)
            manifest_path.write_bytes(valid_manifest)
        elif validations == 2:
            environment_path.write_bytes(forged_environment)
            manifest_path.write_bytes(forged_manifest)
        return value

    monkeypatch.setattr(cli, "_validated_cache_path", swap_between_validations)

    with pytest.raises(RuntimeError, match="cache"):
        cli._solve_2d(case, output, profile="production", workflow="solve")
    assert validations == 2
    assert environment_path.read_bytes() == forged_environment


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


@pytest.mark.parametrize("mutation", ["empty", "omitted", "weaker"])
def test_cli_never_accepts_weakened_locked_policy(
    tmp_path: Path, mutation: str
) -> None:
    record = json.loads(
        (PROJECT / "cases" / "1a_circular_analytic.json").read_text(
            encoding="utf-8"
        )
    )
    if mutation == "empty":
        record["acceptance"] = {}
    elif mutation == "omitted":
        record["acceptance"].pop("root_residual")
    else:
        record["acceptance"]["root_residual"] = {
            "operator": "lt",
            "limit": 1e-8,
        }
    path = tmp_path / f"{mutation}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    output = tmp_path / "output"

    completed = run_cli("solve", path, "--output", output)

    assert completed.returncode == 4, completed.stderr
    result_path = _single_result(output / "_unaccepted")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    validation = json.loads(
        (result_path.parent / "validation.json").read_text(encoding="utf-8")
    )
    assert result["status"] == "computed-unaccepted"
    assert validation["accepted"] is False
    assert any(
        word in " ".join(validation["failures"])
        for word in ("missing", "weaker")
    )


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


def test_plot_staging_remains_bound_when_output_parent_is_swapped(
    tmp_path: Path, monkeypatch
) -> None:
    from contextlib import contextmanager
    from experiments.maxwell_solver import cli

    source_root = tmp_path / "source"
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        source_root,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(source_root).parent
    output = tmp_path / "plots"
    output.mkdir()
    retained_name = tmp_path / "retained-plots"
    real_open = cli.open_owned_directory
    swapped = False

    @contextmanager
    def swap_after_open(path, *args, **kwargs):
        nonlocal swapped
        with real_open(path, *args, **kwargs) as owned:
            if Path(path) == output and not swapped:
                output.rename(retained_name)
                output.mkdir()
                swapped = True
            yield owned

    monkeypatch.setattr(cli, "open_owned_directory", swap_after_open)

    assert cli._plot(result_directory, output) == 0
    assert swapped
    assert tuple(output.iterdir()) == ()
    published = list(retained_name.glob("1a_circular_analytic-plots-*"))
    assert len(published) == 1
    assert all(path.suffix == ".png" for path in published[0].iterdir())


def test_plot_source_remains_bound_when_validated_directory_is_swapped(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver import cli

    source_root = tmp_path / "source"
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        source_root,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(source_root).parent
    attacker = tmp_path / "attacker"
    shutil.copytree(result_directory, attacker)
    (attacker / "fields.npz").write_bytes(b"not a valid NumPy archive")
    preserved = tmp_path / "preserved-source"
    output = tmp_path / "plots"
    output.mkdir()
    real_validate = cli._validated_result_directory
    swapped = False

    def swap_after_validation(directory):
        nonlocal swapped
        result = real_validate(directory)
        if not swapped:
            result_directory.rename(preserved)
            attacker.rename(result_directory)
            swapped = True
        return result

    monkeypatch.setattr(cli, "_validated_result_directory", swap_after_validation)

    assert cli._plot(result_directory, output) == 0
    assert swapped
    assert (result_directory / "fields.npz").read_bytes().startswith(b"not a valid")
    published = list(output.glob("1a_circular_analytic-plots-*"))
    assert len(published) == 1
    assert all(path.suffix == ".png" for path in published[0].iterdir())


def test_plot_uses_manifest_validated_field_snapshot_during_transient_mutation(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver import cli

    source_root = tmp_path / "source"
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        source_root,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(source_root).parent
    fields = result_directory / "fields.npz"
    original = fields.read_bytes()
    output = tmp_path / "plots"
    output.mkdir()
    real_validate = cli._validated_result_directory
    validations = 0

    def mutate_between_validations(directory):
        nonlocal validations
        validations += 1
        if validations == 2:
            fields.write_bytes(original)
        result = real_validate(directory)
        if validations == 1:
            fields.write_bytes(b"transient unmanifested field bytes")
        return result

    monkeypatch.setattr(
        cli, "_validated_result_directory", mutate_between_validations
    )

    assert cli._plot(result_directory, output) == 0
    assert validations == 2
    assert fields.read_bytes() == original


def test_plot_rejects_manifest_valid_conflicting_source_identity(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver import cli

    source_root = tmp_path / "source"
    solved = run_cli(
        "solve",
        PROJECT / "cases" / "1a_circular_analytic.json",
        "--output",
        source_root,
    )
    assert solved.returncode == 0, solved.stderr
    result_directory = _single_result(source_root).parent
    environment_path = result_directory / "environment.json"
    environment = json.loads(environment_path.read_text(encoding="utf-8"))
    environment["generator_source_identity"]["aggregate_sha256"] = "0" * 64
    environment_path.write_text(
        json.dumps(environment, indent=2) + "\n", encoding="utf-8"
    )
    manifest_path = result_directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    artifact = next(
        item for item in manifest["artifacts"] if item["path"] == "environment.json"
    )
    data = environment_path.read_bytes()
    artifact["size"] = len(data)
    artifact["sha256"] = hashlib.sha256(data).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="source identity"):
        cli._plot(result_directory, tmp_path / "plots")


def test_cross_environment_plot_dispatch_inherits_the_validated_source_fd(
    tmp_path: Path, monkeypatch
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.schema import load_case

    source = tmp_path / "source"
    source.mkdir()
    (source / "sentinel").write_text("validated", encoding="utf-8")
    attacker = tmp_path / "attacker"
    attacker.mkdir()
    (attacker / "sentinel").write_text("attacker", encoding="utf-8")
    preserved = tmp_path / "preserved"
    output = Path("plots")
    monkeypatch.chdir(tmp_path)
    case = load_case(PROJECT / "cases" / "3d_pec_cavity_te101.json")
    observed = {}

    monkeypatch.setattr(
        cli, "_validated_result_directory", lambda directory: ({}, case, {})
    )
    monkeypatch.setattr(cli, "_running_in_environment", lambda name: False)

    def dispatch(arguments, *, pass_fds=()):
        source.rename(preserved)
        attacker.rename(source)
        inherited = Path(arguments[1])
        observed["contents"] = (inherited / "sentinel").read_text(encoding="utf-8")
        observed["fd"] = int(inherited.name)
        observed["pass_fds"] = tuple(pass_fds)
        observed["output"] = Path(arguments[3])
        return 0

    monkeypatch.setattr(cli, "_run_cli_in_3d", dispatch)

    assert cli._plot(source, output) == 0
    assert observed["contents"] == "validated"
    assert observed["fd"] in observed["pass_fds"]
    assert observed["output"] == tmp_path / "plots"


@pytest.mark.parametrize("nested", [False, True], ids=("equal", "nested"))
def test_inherited_plot_source_rejects_equal_or_nested_output_before_dispatch(
    tmp_path: Path, monkeypatch, nested: bool
) -> None:
    from experiments.maxwell_solver import cli
    from experiments.maxwell_solver.artifacts.path_safety import open_owned_directory
    from experiments.maxwell_solver.schema import load_case

    source = tmp_path / "source"
    source.mkdir()
    case = load_case(PROJECT / "cases" / "3d_pec_cavity_te101.json")
    monkeypatch.setattr(
        cli, "_validated_result_directory", lambda directory: ({}, case, {})
    )
    monkeypatch.setattr(cli, "_running_in_environment", lambda name: False)
    monkeypatch.setattr(
        cli,
        "_run_cli_in_3d",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("unsafe output must be rejected before dispatch")
        ),
    )
    output = source / "nested" if nested else source

    with open_owned_directory(
        source, trusted_root=tmp_path, label="test inherited source"
    ) as owned:
        with pytest.raises(ValueError, match="source result directory"):
            cli._plot(owned.kernel_path, output)
    assert not (source / "nested").exists()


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
