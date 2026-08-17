"""Qualification publication-policy tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("profile", "accepted", "expected"),
    [
        ("production", True, "accepted"),
        ("production", False, "computed-unaccepted"),
        ("test", True, "smoke-test"),
        ("test", False, "computed-unaccepted"),
    ],
)
def test_profile_cannot_promote_reduced_evidence(profile, accepted, expected):
    from scripts.qualify_maxwell_2d import qualification_status

    assert qualification_status(profile, accepted) == expected


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (["accepted", "accepted"], "accepted"),
        (["smoke-test", "smoke-test"], "smoke-test"),
        (["smoke-test", "computed-unaccepted"], "computed-unaccepted"),
    ],
)
def test_summary_preserves_the_weakest_qualification(statuses, expected):
    from scripts.qualify_maxwell_2d import qualification_summary_status

    assert qualification_summary_status(statuses) == expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("accepted", 0),
        ("smoke-test", 0),
        ("computed-unaccepted", 1),
    ],
)
def test_qualification_exit_code_accepts_smoke_evidence(status, expected):
    from scripts.qualify_maxwell_2d import qualification_exit_code

    assert qualification_exit_code(status) == expected


def test_test_profile_publishes_a_manifest_verified_smoke_result(tmp_path):
    from experiments.maxwell_solver.artifacts.publication import find_cached_result
    from scripts.qualify_maxwell_2d import main

    assert main(
        [
            "--profile",
            "test",
            "--case",
            "1b_slab_fem",
            "--output-root",
            str(tmp_path),
        ]
    ) == 0

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    case_record = summary["cases"][0]
    destination = tmp_path / case_record["artifact_directory"]
    assert find_cached_result(
        tmp_path, case_record["case_id"], case_record["case_fingerprint"]
    ) == destination
    assert {
        "input.json",
        "result.json",
        "validation.json",
        "environment.json",
        "solver.log",
        "manifest.json",
    } <= {path.name for path in destination.iterdir()}


def test_unaccepted_qualification_never_occupies_the_accepted_path(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.validation.convergence import AcceptanceReport
    from scripts import qualify_maxwell_2d

    rejected = AcceptanceReport(
        accepted=False,
        decisions=(),
        metrics={"forced_failure": 1.0},
        limits={"forced_failure": {"operator": "lt", "limit": 0.0}},
        failures=("forced_failure: deliberate test rejection",),
    )
    monkeypatch.setattr(
        qualify_maxwell_2d, "compare_reference", lambda *args, **kwargs: rejected
    )

    record = qualify_maxwell_2d.qualify_case(
        "1b_slab_fem", tmp_path, profile="production"
    )

    accepted = tmp_path / "1b_slab_fem" / record["case_fingerprint"]
    rejected_path = tmp_path / record["artifact_directory"]
    assert not accepted.exists()
    assert rejected_path.parts[-3] == "_unaccepted"
    assert json.loads((rejected_path / "result.json").read_text())["status"] == (
        "computed-unaccepted"
    )


def test_output_root_rejects_a_symlinked_ancestor(tmp_path):
    from scripts.qualify_maxwell_2d import validate_output_root

    actual = tmp_path / "actual"
    actual.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(actual, target_is_directory=True)

    with pytest.raises(ValueError, match="link"):
        validate_output_root(linked / "qualification", profile="test")


def test_production_output_is_constrained_to_project_validation_root(tmp_path):
    from scripts.qualify_maxwell_2d import validate_output_root

    wrong = tmp_path / "elsewhere"
    expected = tmp_path / "assets" / "experiments" / "wsl_validation"

    with pytest.raises(ValueError, match="production output root"):
        validate_output_root(wrong, profile="production", project_root=tmp_path)

    assert (
        validate_output_root(expected, profile="production", project_root=tmp_path)
        == expected
    )
