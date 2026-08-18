"""Qualification publication-policy tests."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil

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


def test_batch_qualification_keeps_cases_and_summary_under_one_retained_root(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.artifacts.path_safety import OwnedDirectory
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    preserved = tmp_path / "preserved-output"
    case_ids = ("1b_slab_fem", "1c_rectangular")
    calls = 0

    def fake_qualify(case_id, root, *, profile):
        nonlocal calls
        base = root.kernel_path if isinstance(root, OwnedDirectory) else Path(root)
        fingerprint = ("a" if case_id == case_ids[0] else "b") * 64
        relative = Path("_smoke") / case_id / fingerprint
        destination = base / relative
        destination.mkdir(parents=True)
        (destination / "marker").write_text(case_id, encoding="utf-8")
        calls += 1
        if calls == 1:
            output.rename(preserved)
            output.mkdir()
        return {
            "case_id": case_id,
            "status": "smoke-test",
            "case_fingerprint": fingerprint,
            "artifact_directory": relative.as_posix(),
            "failures": [],
        }

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    monkeypatch.setattr(qualify_maxwell_2d, "qualify_case", fake_qualify)
    monkeypatch.setattr(qualify_maxwell_2d, "_qualify_case_owned", fake_qualify)

    assert (
        qualify_maxwell_2d.main(
            [
                "--profile",
                "test",
                "--case",
                case_ids[0],
                "--case",
                case_ids[1],
                "--output-root",
                str(output),
            ]
        )
        == 0
    )

    assert calls == 2
    assert tuple(output.iterdir()) == ()
    for case_id in case_ids:
        assert len(list((preserved / "_smoke" / case_id).glob("*/marker"))) == 1
    assert len(list((preserved / "_summaries").glob("*.json"))) == 1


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


@pytest.mark.parametrize("record_name", ["input.json", "validation.json"])
def test_qualifier_rejects_occupied_cache_with_inconsistent_acceptance_records(
    tmp_path, monkeypatch, record_name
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
    summary = json.loads(next((tmp_path / "_summaries").glob("*.json")).read_text())
    accepted = tmp_path / summary["cases"][0]["artifact_directory"]
    target = accepted / record_name
    record = json.loads(target.read_text(encoding="utf-8"))
    if record_name == "input.json":
        record["case_id"] = "manifest_valid_but_wrong_case"
    else:
        record["accepted"] = False
        record["failures"] = ["forged acceptance failure"]
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    manifest_path = accepted / "manifest.json"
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
    case = qualify_maxwell_2d.load_case(
        qualify_maxwell_2d._CASES["1b_slab_fem"]["case"]
    )
    source_identity = json.loads((accepted / "result.json").read_text())[
        "generator_source_identity"
    ]

    with pytest.raises(RuntimeError, match="cache"):
        qualify_maxwell_2d._cached_accepted_record(
            "1b_slab_fem",
            case,
            tmp_path,
            backend_versions=qualify_maxwell_2d._current_backend_versions(
                "1b_slab_fem"
            ),
            environment_lock_sha256=(
                qualify_maxwell_2d._current_environment_lock_sha256()
            ),
            source_identity=source_identity,
        )


def test_qualification_compares_the_exact_reference_bytes_bound_into_identity(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.artifacts.path_safety import open_owned_directory
    from scripts import qualify_maxwell_2d

    case_id = "1b_slab_fem"
    declaration = dict(qualify_maxwell_2d._CASES[case_id])
    source_root = declaration["reference"]
    reference_root = tmp_path / "reference"
    reference_root.mkdir()
    for suffix in ("results.json", "fields.npz"):
        name = f"{declaration['prefix']}_{suffix}"
        shutil.copyfile(source_root / name, reference_root / name)
    declaration["reference"] = reference_root
    monkeypatch.setitem(qualify_maxwell_2d._CASES, case_id, declaration)
    case = qualify_maxwell_2d.load_case(declaration["case"])
    reference_payload = qualify_maxwell_2d._qualification_reference_payload(case_id)
    source_identity = qualify_maxwell_2d._current_qualification_identity(
        case_id,
        case,
        reference_payload=reference_payload,
    )
    result_path = reference_root / "1b_results.json"
    fields_path = reference_root / "1b_fields.npz"
    result_bytes = result_path.read_bytes()
    fields_bytes = fields_path.read_bytes()
    result_path.write_bytes(b"not JSON consulted by this qualification")
    fields_path.write_bytes(b"not NPZ consulted by this qualification")
    real_compare = qualify_maxwell_2d.compare_reference

    def compare_then_restore(*args, **kwargs):
        report = real_compare(*args, **kwargs)
        result_path.write_bytes(result_bytes)
        fields_path.write_bytes(fields_bytes)
        return report

    monkeypatch.setattr(
        qualify_maxwell_2d, "compare_reference", compare_then_restore
    )
    output = tmp_path / "output"
    output.mkdir()
    with open_owned_directory(
        output, trusted_root=tmp_path, label="test qualification output"
    ) as owned_output:
        with owned_output.temporary(prefix="qualification-") as staging:
            record = qualify_maxwell_2d._generate_qualification(
                case_id,
                case,
                declaration,
                owned_output,
                staging,
                profile="test",
                backend_versions=qualify_maxwell_2d._current_backend_versions(case_id),
                environment_lock_sha256=(
                    qualify_maxwell_2d._current_environment_lock_sha256()
                ),
                source_identity=source_identity,
                reference_payload=reference_payload,
            )

    assert record["status"] == "smoke-test"
    assert result_path.read_bytes() == result_bytes
    assert fields_path.read_bytes() == fields_bytes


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
    fake_qualify = lambda case_id, output_root, **kwargs: next(
        record for record in records if record["case_id"] == case_id
    )
    monkeypatch.setattr(qualify_maxwell_2d, "qualify_case", fake_qualify)
    monkeypatch.setattr(qualify_maxwell_2d, "_qualify_case_owned", fake_qualify)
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


def test_source_only_stale_cache_publishes_a_distinct_current_identity(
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
    identity = qualify_maxwell_2d._current_generator_source_identity()
    changed = {**identity, "aggregate_sha256": "c" * 64}
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "_current_generator_source_identity",
        lambda: changed,
    )

    current = qualify_maxwell_2d.qualify_case(
        "1b_slab_fem", tmp_path, profile="production"
    )

    assert current["case_fingerprint"] != first["case_fingerprint"]
    assert old_destination.is_dir()
    destination = tmp_path / current["artifact_directory"]
    assert destination.is_dir()
    result = json.loads((destination / "result.json").read_text())
    environment = json.loads((destination / "environment.json").read_text())
    manifest = json.loads((destination / "manifest.json").read_text())
    expected_identity = current["generator_source_identity"]
    assert expected_identity["aggregate_sha256"] == "c" * 64
    assert "qualification_inputs" in expected_identity
    for record in (current, result, environment, manifest):
        assert record["generator_source_identity"] == expected_identity


@pytest.mark.parametrize("reference_name", ["1b_results.json", "1b_fields.npz"])
def test_reference_mutation_cannot_reuse_an_accepted_cache(
    tmp_path, monkeypatch, reference_name
):
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(output),
    ]
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    assert qualify_maxwell_2d.main(arguments) == 0

    reference = tmp_path / "reference"
    shutil.copytree(
        qualify_maxwell_2d._CASES["1b_slab_fem"]["reference"], reference
    )
    declaration = dict(qualify_maxwell_2d._CASES["1b_slab_fem"])
    declaration["reference"] = reference
    monkeypatch.setitem(
        qualify_maxwell_2d._CASES, "1b_slab_fem", declaration
    )
    changed = reference / reference_name
    with changed.open("ab") as stream:
        stream.write(b"\nreference changed\n")
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "solve",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("changed reference must not reuse an accepted cache")
        ),
    )

    with pytest.raises(AssertionError, match="changed reference"):
        qualify_maxwell_2d.qualify_case(
            "1b_slab_fem", output, profile="production"
        )


def test_baseline_mismatch_is_checked_before_an_accepted_cache_hit(
    tmp_path, monkeypatch
):
    from experiments.maxwell_solver.backends import femwell_2d
    from experiments.maxwell_solver.model import CaseValidationError
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(output),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0

    baseline = tmp_path / "baseline_parameters.json"
    baseline.write_bytes(
        femwell_2d.baseline_for_case("1b_slab_fem").read_bytes()
        + b"\nbaseline changed\n"
    )
    monkeypatch.setitem(femwell_2d._BASELINES, "1b_slab_fem", baseline)
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "solve",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("baseline verification must precede solve")
        ),
    )

    with pytest.raises(CaseValidationError, match="accepted parameter hash mismatch"):
        qualify_maxwell_2d.qualify_case(
            "1b_slab_fem", output, profile="production"
        )


@pytest.mark.parametrize("scope", ("root", "case", "destination"))
def test_qualifier_rejects_a_cache_displaced_after_verification(
    tmp_path, monkeypatch, scope
):
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(output),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    summary = json.loads(next((output / "_summaries").glob("*.json")).read_text())
    case_record = summary["cases"][0]
    accepted = output / case_record["artifact_directory"]
    targets = {
        "root": output,
        "case": accepted.parent,
        "destination": accepted,
    }
    target = targets[scope]
    attacker = tmp_path / f"attacker-{scope}"
    shutil.copytree(target, attacker)
    attacker_record = {
        "root": attacker / case_record["artifact_directory"] / "regression.json",
        "case": attacker / accepted.name / "regression.json",
        "destination": attacker / "regression.json",
    }[scope]
    forged = json.loads(attacker_record.read_text())
    forged["tampered_after_verification"] = True
    attacker_record.write_text(json.dumps(forged), encoding="utf-8")
    source_identity = json.loads((accepted / "result.json").read_text())[
        "generator_source_identity"
    ]
    preserved = tmp_path / f"preserved-{scope}"
    real_validate = qualify_maxwell_2d._validated_cache_path
    validation_count = 0

    def swap_after_verification(*args, **kwargs):
        nonlocal validation_count
        candidate = real_validate(*args, **kwargs)
        validation_count += 1
        if validation_count == 2:
            target.rename(preserved)
            attacker.rename(target)
        return candidate

    monkeypatch.setattr(
        qualify_maxwell_2d, "_validated_cache_path", swap_after_verification
    )
    case = qualify_maxwell_2d.load_case(
        qualify_maxwell_2d._CASES["1b_slab_fem"]["case"]
    )
    with pytest.raises(RuntimeError, match="cache.*binding"):
        qualify_maxwell_2d._cached_accepted_record(
            "1b_slab_fem",
            case,
            output,
            backend_versions=qualify_maxwell_2d._current_backend_versions(
                "1b_slab_fem"
            ),
            environment_lock_sha256=(
                qualify_maxwell_2d._current_environment_lock_sha256()
            ),
            source_identity=source_identity,
        )

    assert validation_count == 2
    assert json.loads((accepted / "regression.json").read_text())[
        "tampered_after_verification"
    ] is True


def test_qualifier_rechecks_reference_identity_before_cache_return(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    case_id = "1b_slab_fem"
    declaration = dict(qualify_maxwell_2d._CASES[case_id])
    source_root = declaration["reference"]
    reference_root = tmp_path / "reference"
    reference_root.mkdir()
    for suffix in ("results.json", "fields.npz"):
        name = f"{declaration['prefix']}_{suffix}"
        shutil.copyfile(source_root / name, reference_root / name)
    declaration["reference"] = reference_root
    monkeypatch.setitem(qualify_maxwell_2d._CASES, case_id, declaration)
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        case_id,
        "--output-root",
        str(output),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    real_cache = qualify_maxwell_2d._cached_accepted_record
    reference_result = reference_root / "1b_results.json"

    def mutate_after_cache_verification(*args, **kwargs):
        record = real_cache(*args, **kwargs)
        reference_result.write_bytes(reference_result.read_bytes() + b"\n")
        return record

    monkeypatch.setattr(
        qualify_maxwell_2d,
        "_cached_accepted_record",
        mutate_after_cache_verification,
    )

    with pytest.raises(RuntimeError, match="changed.*cache"):
        qualify_maxwell_2d.qualify_case(case_id, output, profile="production")


def test_qualifier_never_publishes_a_summary_for_a_displaced_cache(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(output),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    summary = json.loads(next((output / "_summaries").glob("*.json")).read_text())
    accepted = output / summary["cases"][0]["artifact_directory"]
    shutil.rmtree(output / "_summaries")
    attacker = tmp_path / "attacker"
    shutil.copytree(accepted, attacker)
    preserved = tmp_path / "preserved"
    real_validate = qualify_maxwell_2d._validated_cache_path
    validation_count = 0

    def swap_after_verification(*args, **kwargs):
        nonlocal validation_count
        candidate = real_validate(*args, **kwargs)
        validation_count += 1
        if validation_count == 2:
            accepted.rename(preserved)
            attacker.rename(accepted)
        return candidate

    monkeypatch.setattr(
        qualify_maxwell_2d, "_validated_cache_path", swap_after_verification
    )

    with pytest.raises(RuntimeError, match="cache.*binding"):
        qualify_maxwell_2d.main(arguments)

    assert validation_count == 2
    assert not (output / "_summaries").exists()


def test_qualifier_cache_revalidates_captured_records_after_transient_swap(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        qualify_maxwell_2d,
        "validate_output_root",
        lambda path, **kwargs: output,
    )
    arguments = [
        "--profile",
        "production",
        "--case",
        "1b_slab_fem",
        "--output-root",
        str(output),
    ]
    assert qualify_maxwell_2d.main(arguments) == 0
    summary = json.loads(next((output / "_summaries").glob("*.json")).read_text())
    accepted = output / summary["cases"][0]["artifact_directory"]
    environment_path = accepted / "environment.json"
    manifest_path = accepted / "manifest.json"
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
    source_identity = json.loads((accepted / "result.json").read_text())[
        "generator_source_identity"
    ]
    case = qualify_maxwell_2d.load_case(
        qualify_maxwell_2d._CASES["1b_slab_fem"]["case"]
    )
    real_validate = qualify_maxwell_2d._validated_cache_path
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

    monkeypatch.setattr(
        qualify_maxwell_2d, "_validated_cache_path", swap_between_validations
    )

    with pytest.raises(RuntimeError, match="cache"):
        qualify_maxwell_2d._cached_accepted_record(
            "1b_slab_fem",
            case,
            output,
            backend_versions=qualify_maxwell_2d._current_backend_versions(
                "1b_slab_fem"
            ),
            environment_lock_sha256=(
                qualify_maxwell_2d._current_environment_lock_sha256()
            ),
            source_identity=source_identity,
        )
    assert validations == 2
    assert environment_path.read_bytes() == forged_environment


def test_qualifier_staging_remains_bound_when_output_root_is_swapped(
    tmp_path, monkeypatch
):
    from contextlib import contextmanager
    from scripts import qualify_maxwell_2d

    output = tmp_path / "output"
    output.mkdir()
    retained_name = tmp_path / "retained-output"
    real_open = qualify_maxwell_2d.open_owned_directory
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

    monkeypatch.setattr(
        qualify_maxwell_2d, "open_owned_directory", swap_after_open
    )

    record = qualify_maxwell_2d.qualify_case(
        "1b_slab_fem", output, profile="production"
    )

    assert swapped
    assert tuple(output.iterdir()) == ()
    assert (retained_name / record["artifact_directory"]).is_dir()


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


def test_test_profile_rejects_frozen_notes_output_without_mutation(
    tmp_path, monkeypatch
):
    from scripts import qualify_maxwell_2d

    frozen = tmp_path / "frozen-notes"
    frozen.mkdir()
    marker = frozen / "marker.txt"
    marker.write_text("immutable\n", encoding="utf-8")
    before = {
        path.relative_to(frozen).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in frozen.rglob("*")
        if path.is_file()
    }
    monkeypatch.setattr(qualify_maxwell_2d, "NOTES_ROOT", frozen)

    with pytest.raises(ValueError, match="frozen Notes"):
        qualify_maxwell_2d.validate_output_root(
            frozen / "qualification", profile="test"
        )

    after = {
        path.relative_to(frozen).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in frozen.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert not (frozen / "qualification").exists()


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
