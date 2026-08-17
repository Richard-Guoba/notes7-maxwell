"""Qualification publication-policy tests."""

from __future__ import annotations

from dataclasses import replace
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

    assert not (tmp_path / "summary.json").exists()
    summaries = sorted((tmp_path / "_summaries").glob("*.json"))
    assert len(summaries) == 1
    summary = json.loads(summaries[0].read_text(encoding="utf-8"))
    case_record = summary["cases"][0]
    destination = tmp_path / case_record["artifact_directory"]
    assert destination == (
        tmp_path
        / "_smoke"
        / case_record["case_id"]
        / case_record["case_fingerprint"]
    )
    assert (
        find_cached_result(
            tmp_path, case_record["case_id"], case_record["case_fingerprint"]
        )
        is None
    )
    assert {
        "input.json",
        "result.json",
        "validation.json",
        "environment.json",
        "solver.log",
        "manifest.json",
    } <= {path.name for path in destination.iterdir()}


def test_production_main_reuses_a_verified_cache_in_a_populated_root(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.artifacts.publication import find_cached_result
    from scripts import qualify_maxwell_2d

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: tmp_path,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(tmp_path),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    summaries = sorted((tmp_path / "_summaries").glob("*.json"))
    assert len(summaries) == 1
    first_summary = json.loads(summaries[0].read_text())
    first_case = first_summary["cases"][0]
    accepted = tmp_path / first_case["artifact_directory"]
    result_before = (accepted / "result.json").read_bytes()
    assert find_cached_result(
        tmp_path, first_case["case_id"], first_case["case_fingerprint"]
    ) == accepted

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "solve",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("a verified accepted cache must be reused")
        ),
    )

    assert qualify_maxwell_2d.main(arguments) == 0
    assert sorted((tmp_path / "_summaries").glob("*.json")) == summaries
    second_case = json.loads(summaries[0].read_text())["cases"][0]
    assert second_case == first_case
    assert (accepted / "result.json").read_bytes() == result_before


def test_partial_production_run_preserves_canonical_summary_and_cache(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.artifacts.publication import find_cached_result
    from scripts import qualify_maxwell_2d

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: tmp_path,
    )
    canonical = tmp_path / "summary.json"
    canonical_bytes = b'{"profile":"production","status":"accepted"}\n'
    canonical.write_bytes(canonical_bytes)

    assert qualify_maxwell_2d.main(
        [
            "--profile",
            "production",
            "--case",
            "1b_slab_fem",
            "--output-root",
            str(tmp_path),
        ]
    ) == 0

    assert canonical.read_bytes() == canonical_bytes
    invocation = next((tmp_path / "_summaries").glob("*.json"))
    case = json.loads(invocation.read_text())["cases"][0]
    assert find_cached_result(
        tmp_path, case["case_id"], case["case_fingerprint"]
    ) == (tmp_path / case["artifact_directory"])


def test_full_identical_production_run_does_not_write_existing_canonical_summary(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: tmp_path,
    )
    records = [
        {
            "case_id": case_id,
            "status": "accepted",
            "case_fingerprint": f"{index:064x}",
            "artifact_directory": f"{case_id}/{index:064x}",
            "failures": [],
        }
        for index, case_id in enumerate(qualify_maxwell_2d._CASES, start=1)
    ]
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "qualify_case",
        lambda case_id, output_root, **kwargs: next(
            record for record in records if record["case_id"] == case_id
        ),
    )
    canonical = tmp_path / "summary.json"
    canonical.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profile": "production",
                "status": "accepted",
                "cases": records,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    canonical.chmod(0o444)
    try:
        assert qualify_maxwell_2d.main(
            ["--profile", "production", "--output-root", str(tmp_path)]
        ) == 0
    finally:
        canonical.chmod(0o644)


def test_version_only_stale_cache_publishes_a_distinct_current_identity(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: tmp_path,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(tmp_path),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0

    first = json.loads(
        next((tmp_path / "_summaries").glob("*.json")).read_text()
    )["cases"][0]
    old_destination = tmp_path / first["artifact_directory"]
    changed_versions = dict(
        qualify_maxwell_2d._current_backend_versions("1b_slab_fem")
    )
    changed_versions["python"] = "different"
    original_solve = qualify_maxwell_2d.solve

    def solve_with_changed_versions(*args, **kwargs):
        result = original_solve(*args, **kwargs)
        return replace(
            result,
            metadata={**result.metadata, "backend_versions": changed_versions},
        )

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "_current_backend_versions",
        lambda case_id: changed_versions,
        raising=False,
    )
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "solve",
        solve_with_changed_versions,
    )

    current = qualify_maxwell_2d.qualify_case(
        "1b_slab_fem", tmp_path, profile="production"
    )

    assert current["case_fingerprint"] != first["case_fingerprint"]
    assert old_destination.is_dir()
    assert (tmp_path / current["artifact_directory"]).is_dir()


def test_lock_only_stale_cache_publishes_a_distinct_current_identity(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: tmp_path,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(tmp_path),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    first = json.loads(
        next((tmp_path / "_summaries").glob("*.json")).read_text()
    )["cases"][0]
    old_destination = tmp_path / first["artifact_directory"]

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "_current_environment_lock_sha256",
        lambda: "b" * 64,
        raising=False,
    )
    current = qualify_maxwell_2d.qualify_case(
        "1b_slab_fem", tmp_path, profile="production"
    )

    assert current["case_fingerprint"] != first["case_fingerprint"]
    assert old_destination.is_dir()
    assert (tmp_path / current["artifact_directory"]).is_dir()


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
