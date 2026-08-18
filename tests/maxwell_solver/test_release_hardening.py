"""Release-hardening regressions for locked policy, identity, and portability."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASES = PROJECT_ROOT / "cases"


def _load_case(name: str):
    from experiments.maxwell_solver.schema import load_case

    return load_case(CASES / name)


def _passing_metrics(case_name: str) -> dict[str, float]:
    if case_name == "1a_circular_analytic.json":
        return {
            "normalization_error": 0.0,
            "overlap_amplitude": 1.0,
            "probability_closure_error": 0.0,
            "root_residual": 0.0,
            "source_normalization_error": 0.0,
        }
    if case_name == "1c_rectangular.json":
        return {
            "domain_neff_drift": 0.0,
            "eigenpair_residual": 0.0,
            "mesh_neff_drift": 0.0,
            "power_error": 0.0,
            "probability_closure_error": 0.0,
            "tracked_overlap": 1.0,
        }
    raise AssertionError(case_name)


@pytest.mark.parametrize(
    "case_name",
    ["1a_circular_analytic.json", "1c_rectangular.json"],
)
def test_empty_locked_acceptance_cannot_be_accepted(case_name: str) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = replace(_load_case(case_name), acceptance={})
    report = evaluate_locked_gates(case, _passing_metrics(case_name))

    assert not report.accepted
    assert any("missing locked acceptance gate" in item for item in report.failures)


@pytest.mark.parametrize(
    ("case_name", "omitted"),
    [
        ("1a_circular_analytic.json", "root_residual"),
        ("1c_rectangular.json", "power_error"),
    ],
)
def test_omitted_locked_gate_cannot_be_accepted(
    case_name: str, omitted: str
) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = _load_case(case_name)
    declared = dict(case.acceptance)
    declared.pop(omitted)
    report = evaluate_locked_gates(
        replace(case, acceptance=declared), _passing_metrics(case_name)
    )

    assert not report.accepted
    assert any(omitted in item and "missing" in item for item in report.failures)


@pytest.mark.parametrize(
    ("case_name", "gate", "weaker"),
    [
        (
            "1a_circular_analytic.json",
            "root_residual",
            {"operator": "lt", "limit": 1e-8},
        ),
        (
            "1c_rectangular.json",
            "tracked_overlap",
            {"operator": "ge", "limit": 0.5},
        ),
    ],
)
def test_weakened_locked_gate_remains_computed_unaccepted_policy(
    case_name: str, gate: str, weaker: dict[str, object]
) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = _load_case(case_name)
    declared = dict(case.acceptance)
    declared[gate] = weaker
    report = evaluate_locked_gates(
        replace(case, acceptance=declared), _passing_metrics(case_name)
    )

    assert not report.accepted
    assert any(gate in item and "weaker" in item for item in report.failures)


@pytest.mark.parametrize(
    "case_name",
    ["1a_circular_analytic.json", "1c_rectangular.json"],
)
def test_equal_locked_limits_are_accepted(case_name: str) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = _load_case(case_name)
    report = evaluate_locked_gates(case, _passing_metrics(case_name))

    assert report.accepted, report.failures


@pytest.mark.parametrize(
    ("case_name", "gate", "stricter"),
    [
        (
            "1a_circular_analytic.json",
            "root_residual",
            {"operator": "lt", "limit": 1e-13},
        ),
        (
            "1c_rectangular.json",
            "tracked_overlap",
            {"operator": "ge", "limit": 0.9},
        ),
    ],
)
def test_stricter_user_limit_replaces_locked_limit(
    case_name: str, gate: str, stricter: dict[str, object]
) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = _load_case(case_name)
    declared = dict(case.acceptance)
    declared[gate] = stricter
    report = evaluate_locked_gates(
        replace(case, acceptance=declared), _passing_metrics(case_name)
    )

    assert report.accepted, report.failures
    assert report.limits[gate] == stricter


@pytest.mark.parametrize(
    ("case_name", "gate", "stricter"),
    [
        (
            "1a_circular_analytic.json",
            "root_residual",
            {"operator": "le", "limit": 5e-13},
        ),
        (
            "1c_rectangular.json",
            "tracked_overlap",
            {"operator": "gt", "limit": 0.8},
        ),
    ],
)
def test_semantically_stricter_cross_operator_limit_is_allowed(
    case_name: str, gate: str, stricter: dict[str, object]
) -> None:
    from experiments.maxwell_solver.validation.convergence import (
        evaluate_locked_gates,
    )

    case = _load_case(case_name)
    declared = dict(case.acceptance)
    declared[gate] = stricter
    report = evaluate_locked_gates(
        replace(case, acceptance=declared), _passing_metrics(case_name)
    )

    assert report.accepted, report.failures
    assert report.limits[gate] == stricter


def test_generic_empty_gate_set_is_not_accepted() -> None:
    from experiments.maxwell_solver.validation.convergence import evaluate_gates

    report = evaluate_gates({}, {})

    assert not report.accepted
    assert report.failures == ("no acceptance gates were evaluated",)


@pytest.mark.parametrize(
    "case_name",
    [
        "1a_circular_analytic.json",
        "1b_slab_analytic.json",
        "1b_slab_fem.json",
        "1c_rectangular.json",
        "1d_triangular.json",
        "2a_uniform_pair.json",
        "3d_pec_cavity_te101.json",
    ],
)
def test_every_checked_in_case_satisfies_backend_semantics(case_name: str) -> None:
    case = _load_case(case_name)

    assert case.case_id == Path(case_name).stem


def test_triangular_orientation_degree_unit_is_supported() -> None:
    case = _load_case("1d_triangular.json")

    assert case.geometry["orientation_angle"] == {"value": 0.0, "unit": "deg"}


@pytest.mark.parametrize(
    ("case_name", "section", "mutation", "message"),
    [
        (
            "1a_circular_analytic.json",
            "geometry",
            lambda section: section.update({"ignored_radius": {"value": 1, "unit": "um"}}),
            "geometry.ignored_radius",
        ),
        (
            "1c_rectangular.json",
            "source",
            lambda section: section.update({"ignored_port": {"value": "A", "unit": "label"}}),
            "source.ignored_port",
        ),
        (
            "1c_rectangular.json",
            "outputs",
            lambda section: section.update({"scattering_matrix": True}),
            "outputs.scattering_matrix",
        ),
    ],
)
def test_backend_semantics_reject_ignored_nested_keys(
    case_name: str,
    section: str,
    mutation,
    message: str,
) -> None:
    from experiments.maxwell_solver.model import CaseValidationError
    from experiments.maxwell_solver.schema import validate_case

    record = _load_case(case_name).materialized_record()
    mutation(record[section])

    with pytest.raises(CaseValidationError, match=message):
        validate_case(record)


@pytest.mark.parametrize(
    ("case_name", "path", "value", "message"),
    [
        (
            "1a_circular_analytic.json",
            ("boundary_conditions", "radial"),
            "pec",
            "boundary_conditions.radial",
        ),
        (
            "1c_rectangular.json",
            ("boundary_conditions", "outer"),
            "periodic",
            "boundary_conditions.outer",
        ),
        (
            "1d_triangular.json",
            ("geometry", "orientation_angle", "unit"),
            "rad",
            "geometry.orientation_angle.unit",
        ),
    ],
)
def test_backend_semantics_reject_wrong_boundary_values_and_units(
    case_name: str,
    path: tuple[str, ...],
    value: object,
    message: str,
) -> None:
    from experiments.maxwell_solver.model import CaseValidationError
    from experiments.maxwell_solver.schema import validate_case

    record = _load_case(case_name).materialized_record()
    target = record
    for component in path[:-1]:
        target = target[component]
    target[path[-1]] = value

    with pytest.raises(CaseValidationError, match=message):
        validate_case(record)


@pytest.mark.parametrize(
    ("case_name", "path", "value"),
    [
        (
            "1b_slab_analytic.json",
            ("source", "gaussian_width", "value"),
            "not-a-number",
        ),
        (
            "1b_slab_analytic.json",
            ("solver", "root_tolerance", "value"),
            "not-a-number",
        ),
        ("1b_slab_analytic.json", ("outputs", "fields"), 1),
        ("3d_pec_cavity_te101.json", ("solver", "element_order"), True),
        (
            "3d_pec_cavity_te101.json",
            ("source", "target_mode", "indices"),
            [True, 0, 1],
        ),
    ],
)
def test_backend_semantics_reject_wrong_value_types(
    case_name: str,
    path: tuple[str, ...],
    value: object,
) -> None:
    from experiments.maxwell_solver.model import CaseValidationError
    from experiments.maxwell_solver.schema import validate_case

    record = _load_case(case_name).materialized_record()
    target = record
    for component in path[:-1]:
        target = target[component]
    target[path[-1]] = value

    with pytest.raises(CaseValidationError, match="|".join(path)):
        validate_case(record)


def test_check_applies_backend_semantics_without_solving(tmp_path: Path, capsys) -> None:
    from experiments.maxwell_solver.cli import main

    record = _load_case("1a_circular_analytic.json").materialized_record()
    record["boundary_conditions"]["radial"] = "ignored"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(record), encoding="utf-8")

    assert main(["check", str(path)]) == 2
    assert "boundary_conditions.radial" in capsys.readouterr().err


def test_analytic_2d_source_closure_contains_every_generating_boundary() -> None:
    from experiments.maxwell_solver.artifacts.records import (
        analytic_2d_generator_sources,
    )

    sources = set(analytic_2d_generator_sources(PROJECT_ROOT))

    assert {
        "scripts/qualify_maxwell_2d.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/schema.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/analytic.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/backends/femwell_2d.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/validation/regression_2d.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_2d.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/ch01_single_waveguide/circular/generate_1a_figures.py",
        "notes/07_photon_modes_waveguides_and_loss/experiments/ch02_two_waveguides/uniform_pair/run_2a.py",
    } <= sources


def test_local_source_identity_changes_when_an_imported_source_changes(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.artifacts.records import (
        discover_local_generator_sources,
        generator_source_identity,
    )

    package = tmp_path / "notes/07_photon_modes_waveguides_and_loss/experiments/demo"
    package.mkdir(parents=True)
    (package.parent / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("from .worker import VALUE\n", encoding="utf-8")
    worker = package / "worker.py"
    worker.write_text("VALUE = 1\n", encoding="utf-8")
    script = tmp_path / "scripts/generate.py"
    script.parent.mkdir()
    script.write_text("from experiments.demo import VALUE\n", encoding="utf-8")
    paths = discover_local_generator_sources(
        tmp_path, entrypoints=("scripts/generate.py",)
    )
    before = generator_source_identity(tmp_path, paths)

    worker.write_text("VALUE = 2\n", encoding="utf-8")
    after = generator_source_identity(tmp_path, paths)

    assert before["aggregate_sha256"] != after["aggregate_sha256"]


def test_release_verification_script_names_exact_environment_selections() -> None:
    script = PROJECT_ROOT / "scripts" / "verify_release.sh"

    assert script.is_file()
    completed = subprocess.run(
        ["bash", "-n", str(script)], text=True, capture_output=True, check=False
    )
    assert completed.returncode == 0, completed.stderr
    text = script.read_text(encoding="utf-8")
    assert "tests/maxwell_solver/test_environment_3d.py" in text
    for name in (
        "test_cavity_acceptance.py",
        "test_cavity_mesh.py",
        "test_cavity_reference.py",
        "test_dolfinx_3d.py",
        "test_visualization_3d.py",
    ):
        assert f"tests/maxwell_solver/{name}" in text
    assert "tests/test_import_notes7_snapshot.py" in text
    assert "snapshots" in text


def test_public_support_contract_is_exact_and_workflow_claim_is_scoped() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    release = (PROJECT_ROOT / "docs/reports/release-verification.md").read_text(
        encoding="utf-8"
    )
    combined = readme + release

    for phrase in (
        "Ubuntu 24.04",
        "WSL2",
        "x86-64-v3",
        "/usr/bin/python3.12",
    ):
        assert phrase in combined
    assert "3D smoke fingerprints are workflow-neutral" in readme


def test_operation_manual_covers_the_stable_beginner_workflow() -> None:
    manual = (PROJECT_ROOT / "docs/operation-manual.md").read_text(encoding="utf-8")

    for heading in (
        "Prerequisites",
        "Bootstrap and verify",
        "Daily workflow",
        "Case JSON",
        "Analytic recipe",
        "Single 2D waveguide recipe",
        "Coupled 2D pair recipe",
        "Smoke-only 3D cavity recipe",
        "Convergence",
        "Outputs, status, cache, and immutability",
        "Plot and export files",
        "Runtime and resources",
        "Common errors and recovery",
        "Adding a future problem type",
    ):
        assert f"## {heading}" in manual
    for case_name in (
        "1a_circular_analytic.json",
        "1b_slab_analytic.json",
        "1b_slab_fem.json",
        "1c_rectangular.json",
        "1d_triangular.json",
        "2a_uniform_pair.json",
        "3d_pec_cavity_te101.json",
    ):
        assert f"cases/{case_name}" in manual
    for command in (
        "check",
        "solve",
        "converge",
        "plot",
        "verify-environment",
        "list-backends",
    ):
        assert f"bin/notes7-maxwell {command}" in manual
    assert "never use `/mnt`" in manual
    assert "docs/adding-a-backend.md" in manual


@pytest.mark.parametrize(
    "case_name",
    [
        "1a_circular_analytic.json",
        "1b_slab_analytic.json",
        "1b_slab_fem.json",
        "1c_rectangular.json",
        "1d_triangular.json",
        "2a_uniform_pair.json",
        "3d_pec_cavity_te101.json",
    ],
)
def test_operation_manual_template_check_commands_are_executable(
    case_name: str,
) -> None:
    completed = subprocess.run(
        ["bin/notes7-maxwell", "check", f"cases/{case_name}"],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize(
    "relative",
    [
        "environments/linux-2d-audit.json",
        "environments/linux-3d-audit.json",
        "environments/linux-3d-native-failure.json",
    ],
)
def test_public_release_json_contains_only_portable_paths(relative: str) -> None:
    text = (PROJECT_ROOT / relative).read_text(encoding="utf-8")
    lowered = text.lower()

    for forbidden in ("/home/", "/tmp/", "/mnt/", "guoba", "password", "credential"):
        assert forbidden not in lowered


def _plain_staging(parent: Path, name: str = "staging") -> Path:
    staging = parent / name
    staging.mkdir()
    (staging / "marker.txt").write_text("owned\n", encoding="utf-8")
    return staging


def test_auxiliary_directory_publication_is_atomic_and_no_replace(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.artifacts.publication import (
        publish_directory_no_replace,
    )

    root = tmp_path / "root"
    root.mkdir()
    staging = _plain_staging(tmp_path)

    destination = publish_directory_no_replace(
        staging, root, "result", label="test publication"
    )

    assert destination == root / "result"
    assert not staging.exists()
    assert (destination / "marker.txt").read_text(encoding="utf-8") == "owned\n"


def test_auxiliary_directory_publication_never_overwrites_existing(
    tmp_path: Path,
) -> None:
    from experiments.maxwell_solver.artifacts.publication import (
        publish_directory_no_replace,
    )

    root = tmp_path / "root"
    destination = root / "result"
    destination.mkdir(parents=True)
    (destination / "sentinel.txt").write_text("preserve", encoding="utf-8")
    staging = _plain_staging(tmp_path)

    with pytest.raises(FileExistsError, match="already exists"):
        publish_directory_no_replace(staging, root, "result", label="test publication")

    assert (destination / "sentinel.txt").read_text(encoding="utf-8") == "preserve"
    assert staging.is_dir()


def test_auxiliary_publication_closes_destination_creation_race(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.artifacts import path_safety
    from experiments.maxwell_solver.artifacts.publication import (
        publish_directory_no_replace,
    )

    root = tmp_path / "root"
    root.mkdir()
    staging = _plain_staging(tmp_path)
    real_exists = path_safety.OwnedDirectory.exists

    def race(self, name: str) -> bool:
        exists = real_exists(self, name)
        if name == "result" and not exists:
            os.mkdir(name, dir_fd=self.fd)
        return exists

    monkeypatch.setattr(path_safety.OwnedDirectory, "exists", race)

    with pytest.raises(FileExistsError):
        publish_directory_no_replace(staging, root, "result", label="test publication")

    assert (root / "result").is_dir()
    assert not (root / "result" / "marker.txt").exists()
    assert staging.is_dir()


def test_auxiliary_publication_uses_retained_root_after_ancestor_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.artifacts import publication

    root = tmp_path / "root"
    root.mkdir()
    displaced = tmp_path / "retained-root"
    escape = tmp_path / "escape"
    escape.mkdir()
    staging = _plain_staging(tmp_path)
    real_open = publication.open_owned_directory
    opened_root = False

    def swap_after_open(path, **kwargs):
        nonlocal opened_root
        owned = real_open(path, **kwargs)
        if Path(path) == root and not opened_root:
            opened_root = True
            root.rename(displaced)
            root.symlink_to(escape, target_is_directory=True)
        return owned

    monkeypatch.setattr(publication, "open_owned_directory", swap_after_open)

    destination = publication.publish_directory_no_replace(
        staging, root, "result", label="test publication"
    )

    assert destination == displaced / "result"
    assert (displaced / "result" / "marker.txt").is_file()
    assert tuple(escape.iterdir()) == ()


def test_auxiliary_publication_rolls_back_post_rename_inode_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.artifacts import path_safety
    from experiments.maxwell_solver.artifacts.publication import (
        publish_directory_no_replace,
    )

    root = tmp_path / "root"
    root.mkdir()
    staging = _plain_staging(tmp_path)
    displaced = tmp_path / "validated-staging"
    real_rename = path_safety._rename_noreplace

    def replace_during_rename(source_fd, source_name, destination_fd, destination_name):
        if destination_name == "result":
            os.rename(
                source_name,
                displaced.name,
                src_dir_fd=source_fd,
                dst_dir_fd=source_fd,
            )
            os.mkdir(source_name, dir_fd=source_fd)
        return real_rename(source_fd, source_name, destination_fd, destination_name)

    monkeypatch.setattr(path_safety, "_rename_noreplace", replace_during_rename)

    with pytest.raises(RuntimeError, match="does not match retained"):
        publish_directory_no_replace(staging, root, "result", label="test publication")

    assert not (root / "result").exists()
    assert (displaced / "marker.txt").is_file()


def test_2d_rejection_and_plot_paths_do_not_use_path_replace() -> None:
    paths = (
        PROJECT_ROOT / "scripts/qualify_maxwell_2d.py",
        PROJECT_ROOT
        / "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/cli.py",
        PROJECT_ROOT
        / "notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_solver/visualization/fields_2d.py",
    )

    for path in paths:
        assert ".replace(destination)" not in path.read_text(encoding="utf-8")
