from __future__ import annotations

import math
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from experiments.maxwell_device import artifacts
from experiments.maxwell_device.types import BendResult
from scripts import run_wp08d_directional_coupler as campaign


def _source_identity() -> dict[str, object]:
    files = {"solver.py": "a" * 64, campaign.WP08D_RUNNER_SOURCE: "b" * 64}
    return {
        "producer_schema_version": 2,
        "git_commit": "c" * 40,
        "git_clean": True,
        "solver_source_files": files,
        "solver_source_digest": artifacts._fingerprint(files),
    }


def _metrics(*, transmission: float = 0.99, residual: float = 0.01) -> dict[str, object]:
    bar = transmission / 2.0
    cross = transmission - bar
    passive = 1.0 - residual - transmission
    return {
        "accepted": True,
        "incident_flux_power": 1.0,
        "physical_port_fluxes": {
            "active_left": 0.0,
            "passive_left": passive,
            "bar_right": bar,
            "cross_right": cross,
        },
        "power_balance_residual": residual,
        "total_transmission": transmission,
        "total_outgoing_power": 1.0 - residual,
        "power_overshoot": 0.0,
        "field_decay_accepted": True,
        "reference_equivalence_audit": {"accepted": True},
        "output_mode_purities": {"bar_right": 0.97, "cross_right": 0.98},
        "output_mode_purity_usable": {"bar_right": True, "cross_right": True},
        "output_modal_ledgers": {
            "bar_right": {
                "search_complete": True,
                "coverage_consistent": True,
                "purity": 0.97,
                "modal_coverage_fraction": 0.99,
            },
            "cross_right": {
                "search_complete": True,
                "coverage_consistent": True,
                "purity": 0.98,
                "modal_coverage_fraction": 0.99,
            },
        },
        "aggregate_modal_ledger": {
            "purity": 0.975,
            "purity_usable": True,
            "search_complete": True,
            "coverage_consistent": True,
        },
        "left_port_modal_diagnostics": {
            "active_left": {"search_complete": False, "purity": None},
            "passive_left": {"search_complete": False, "purity": None},
        },
    }


def _finalist(case, source: dict[str, object]) -> dict[str, object]:
    screening_case = case.model_copy(
        update={"solver": case.solver.model_copy(update={"resolution": 10})}
    )
    factors = campaign.coupler_geometry_audit(screening_case)["factor_record"]
    geometry = campaign.coupler_geometry_audit(screening_case)
    return {
        "condition": "round2-finalist",
        "round": "round2",
        "factors": factors,
        "resolution": 10,
        "source_identity": source,
        "geometry_audit": geometry,
        "metrics": _metrics(),
        "fingerprint": campaign.screening_fingerprint(screening_case, factors, source, geometry),
    }


def _screening(case, source: dict[str, object]) -> dict[str, object]:
    finalist = _finalist(case, source)
    assert campaign.coupler_record_audit(finalist)["accepted"] is True
    return {
        "classification": "screening_candidate_selected",
        "finalist_selection": {"accepted": True, "finalist": finalist},
        "finalist": finalist,
    }


def _rehash_bundle_manifest(root: Path) -> None:
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = [
        {
            "path": path.name,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(root.iterdir())
        if path.is_file() and path != manifest_path
    ]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _write_valid_bundle(
    output: Path,
    case,
    source: dict[str, object],
    versions: dict[str, str],
    *,
    stage: str,
    condition: str,
    candidate_fingerprint: str,
    parent_case: str | None = None,
) -> Path:
    fingerprint = campaign.result_fingerprint(
        case=case,
        resolution=case.solver.resolution,
        solver_versions=versions,
        source_identity=source,
        study_id=campaign.STUDY_ID,
        parent_case=parent_case,
    )
    root = output / case.case_id / fingerprint
    root.mkdir(parents=True)
    execution_core = {
        "stage": stage,
        "created_ns": 1,
        "interpreter": "/python",
        "cwd": "/workspace",
        "argv": ["campaign"],
        "source_identity": source,
        "source_identity_sha256": campaign._fingerprint(source),
        "condition": condition,
        "case_id": case.case_id,
        "candidate_fingerprint": candidate_fingerprint,
        "resolution": case.solver.resolution,
    }
    execution_id = campaign._fingerprint(execution_core)[:20]
    history = output / "execution-history" / f"{execution_id}.json"
    execution = {
        **execution_core,
        "execution_id": execution_id,
        "execution_history_path": str(history),
    }
    history.parent.mkdir(parents=True, exist_ok=True)
    history.write_text(json.dumps(execution), encoding="utf-8")
    history_sha256 = hashlib.sha256(history.read_bytes()).hexdigest()
    (root / "input.json").write_text(json.dumps(case.canonical_record()), encoding="utf-8")
    result = {
        "case_id": case.case_id,
        "resolution": case.solver.resolution,
        "metrics": _metrics(),
        "source_identity": source,
        "source_identity_sha256": campaign._fingerprint(source),
        "execution": execution,
        "execution_history_sha256": history_sha256,
        "stage": stage,
        "condition": condition,
        "candidate_fingerprint": candidate_fingerprint,
        "ranking": {
            "stage": stage,
            "candidate_fingerprint": candidate_fingerprint,
        },
        "incident_power": 1.0,
        "reflected_power": 0.0,
        "total_transmitted_power": 0.99,
        "desired_mode_power": 0.97,
        "study_id": campaign.STUDY_ID,
        "parent_case": parent_case,
        "solver_versions": versions,
    }
    (root / "result.json").write_text(json.dumps(result), encoding="utf-8")
    for name in (
        "fields.npz",
        "permittivity.png",
        "field_ez_magnitude.png",
        "solver.log",
        "run-metadata.log",
    ):
        (root / name).write_bytes(b"evidence")
    manifest = {
        "fingerprint": fingerprint,
        "case_id": case.case_id,
        "resolution": case.solver.resolution,
        "source_identity": source,
        "source_identity_sha256": campaign._fingerprint(source),
        "study_id": campaign.STUDY_ID,
        "parent_case": parent_case,
        "execution": execution,
        "execution_history_sha256": history_sha256,
        "stage": stage,
        "condition": condition,
        "candidate_fingerprint": candidate_fingerprint,
        "ranking": {
            "stage": stage,
            "candidate_fingerprint": candidate_fingerprint,
        },
        "files": [],
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    _rehash_bundle_manifest(root)
    return root


def _rehash_stage_manifest(summary_path: Path) -> None:
    root = summary_path.parent
    manifest_path = root / "campaign-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = [
        {
            "path": str(path.relative_to(root)),
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(root.rglob("*"))
        if path.is_file() and path != manifest_path
    ]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _publish_stage_chain(output: Path, source: dict[str, object], final_stage: str) -> Path:
    predecessor = None
    published = None
    for stage in ("preflight", "screen-round1", "screen-round2", "convergence", "sensitivity"):
        published = campaign._publish_stage(
            output,
            stage,
            source,
            {"classification": "completed", "records": []},
            predecessor=predecessor,
        )
        if stage == final_stage:
            return published
        _, _, predecessor = campaign._read_stage_summary(output, stage, source)
    raise AssertionError(f"unknown final stage: {final_stage}")


EXPECTED_FOCUSED_TEST_FILES = [
    "tests/maxwell_device/test_wp08d_case.py",
    "tests/maxwell_device/test_wp08d_four_port.py",
    "tests/maxwell_device/test_wp08d_screening.py",
    "tests/maxwell_device/test_wp08d_campaign.py",
    "tests/maxwell_device/test_wp08b_identity.py",
    "tests/maxwell_device/test_wp08b_campaign.py",
    "tests/maxwell_device/test_wp08c_campaign.py",
    "tests/maxwell_device/test_wp08_power_accounting.py",
    "tests/maxwell_device/test_artifacts.py",
]
EXPECTED_FOCUSED_TEST_COMMAND = [
    sys.executable,
    "-m",
    "pytest",
    "-p",
    "no:cacheprovider",
    *EXPECTED_FOCUSED_TEST_FILES,
    "-q",
]
EXPECTED_FOCUSED_TEST_ENVIRONMENT = {
    "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss",
    "PYTHONDONTWRITEBYTECODE": "1",
    "MPLCONFIGDIR": "/tmp/wp08d-preflight-mpl",
}
EXPECTED_PRIOR_ROOT_LAYOUT = [
    ("original-captured", "captured-solver-output"),
    ("original-executions", "execution-history"),
    ("original-preflight", "preflight"),
    ("original-results", "wp08d-directional-coupler"),
    ("original-round1", "screen-round1"),
    ("original-round2", "screen-round2"),
    ("recovery-v2", "recovery-native-epsilon-v2"),
    ("recovery-v3", "recovery-basin-selector-v3"),
]


def _json_bytes(record: object) -> bytes:
    return (
        json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")


def _authoritative_inventory_fixture(
    output: Path,
) -> tuple[list[dict[str, str]], list[dict[str, object]]]:
    roots: list[dict[str, str]] = []
    files: list[dict[str, object]] = []
    for name, relative in EXPECTED_PRIOR_ROOT_LAYOUT:
        root = output.parent / relative
        root.mkdir(parents=True)
        contents = f"{name} evidence\n".encode("utf-8")
        evidence = root / "evidence.json"
        evidence.write_bytes(contents)
        roots.append({"name": name, "path": str(root.resolve())})
        files.append(
            {
                "root": name,
                "path": "evidence.json",
                "bytes": len(contents),
                "sha256": hashlib.sha256(contents).hexdigest(),
            }
        )
    return roots, files


def _write_preflight_inputs(
    tmp_path: Path,
) -> tuple[Path, Path, Path, bytes, bytes, bytes]:
    source = _source_identity()
    raw_log_bytes = b"238 passed in 797.12s (0:13:17)\n"
    focused_record_bytes = _json_bytes(
        {
            "schema_version": 2,
            "evidence_kind": "wp08d-focused-test-result",
            "source_identity": source,
            "source_identity_sha256": artifacts._fingerprint(source),
            "argv": EXPECTED_FOCUSED_TEST_COMMAND,
            "environment": EXPECTED_FOCUSED_TEST_ENVIRONMENT,
            "working_directory": str(campaign.PROJECT_ROOT),
            "selected_test_files": EXPECTED_FOCUSED_TEST_FILES,
            "exit_code": 0,
            "outcome": {"passed": 238, "failed": 0, "errors": 0, "warnings": 0},
            "raw_log": {
                "path": "focused-tests.raw.log",
                "bytes": len(raw_log_bytes),
                "sha256": hashlib.sha256(raw_log_bytes).hexdigest(),
            },
        }
    )
    roots, files = _authoritative_inventory_fixture(tmp_path / "campaign")
    inventory_bytes = _json_bytes(
        {
            "schema_version": 1,
            "evidence_kind": "wp08d-prior-evidence-inventory",
            "roots": roots,
            "files": files,
            "aggregate_sha256": artifacts._fingerprint(
                {"roots": roots, "files": files}
            ),
        }
    )
    evidence_input = tmp_path / "inputs"
    evidence_input.mkdir()
    focused_record = evidence_input / "focused-test-record.json"
    raw_log = evidence_input / "focused-tests.raw.log"
    inventory = evidence_input / "prior-evidence-inventory.json"
    focused_record.write_bytes(focused_record_bytes)
    raw_log.write_bytes(raw_log_bytes)
    inventory.write_bytes(inventory_bytes)
    return (
        focused_record,
        raw_log,
        inventory,
        focused_record_bytes,
        raw_log_bytes,
        inventory_bytes,
    )


def _preflight_argv(
    output: Path, focused_record: Path, raw_log: Path, inventory: Path
) -> list[str]:
    return [
        "preflight",
        "--output",
        str(output),
        "--focused-test-record",
        str(focused_record),
        "--focused-test-log",
        str(raw_log),
        "--prior-evidence-inventory",
        str(inventory),
    ]


def test_prepare_preflight_evidence_packages_source_bound_log_and_prior_roots(
    tmp_path: Path, monkeypatch
) -> None:
    """Preparation must run the pinned matrix and derive every authoritative root."""
    source = _source_identity()
    raw_log_bytes = (
        b"266 passed in 811.43s (0:13:31)\n\n"
        b"Elapsed run time = 713.7601 s\n"
    )
    output = tmp_path / "recovery-complete-preflight-v5"
    expected_roots, expected_files = _authoritative_inventory_fixture(output)
    package = tmp_path / "prepared"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)

    def run_pinned(argv, **kwargs):
        assert list(argv) == EXPECTED_FOCUSED_TEST_COMMAND
        assert kwargs["cwd"] == campaign.PROJECT_ROOT
        assert kwargs["env"] == EXPECTED_FOCUSED_TEST_ENVIRONMENT
        assert kwargs["stderr"] is subprocess.STDOUT
        kwargs["stdout"].write(raw_log_bytes)
        kwargs["stdout"].flush()
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(campaign.subprocess, "run", run_pinned)

    assert campaign.main(
        [
            "prepare-preflight-evidence",
            "--output",
            str(output),
            "--evidence-output",
            str(package),
        ]
    ) == 0

    assert (package / "focused-tests.raw.log").read_bytes() == raw_log_bytes
    focused = json.loads(
        (package / "focused-test-record.json").read_text(encoding="utf-8")
    )
    assert focused == {
        "schema_version": 2,
        "evidence_kind": "wp08d-focused-test-result",
        "source_identity": source,
        "source_identity_sha256": artifacts._fingerprint(source),
        "argv": EXPECTED_FOCUSED_TEST_COMMAND,
        "environment": EXPECTED_FOCUSED_TEST_ENVIRONMENT,
        "working_directory": str(campaign.PROJECT_ROOT),
        "selected_test_files": EXPECTED_FOCUSED_TEST_FILES,
        "exit_code": 0,
        "outcome": {"passed": 266, "failed": 0, "errors": 0, "warnings": 0},
        "raw_log": {
            "path": "focused-tests.raw.log",
            "bytes": len(raw_log_bytes),
            "sha256": hashlib.sha256(raw_log_bytes).hexdigest(),
        },
    }
    inventory = json.loads(
        (package / "prior-evidence-inventory.json").read_text(encoding="utf-8")
    )
    assert inventory["roots"] == expected_roots
    assert inventory["files"] == expected_files
    assert inventory["aggregate_sha256"] == artifacts._fingerprint(
        {"roots": inventory["roots"], "files": inventory["files"]}
    )


@pytest.mark.parametrize(
    "raw_log_bytes",
    [
        b"1 passed in 1.00s\n",
        b"1 passed in 1.00s\nElapsed run time = 1.0 s\n",
        b"1 passed in 1.00s\n\nElapsed run time = 1.0 s\n",
    ],
)
def test_pytest_outcome_accepts_only_the_three_terminal_forms(
    raw_log_bytes: bytes,
) -> None:
    """The footer contract permits no footer, adjacency, or one empty separator."""
    assert campaign._pytest_outcome(raw_log_bytes) == {
        "passed": 1,
        "failed": 0,
        "errors": 0,
        "warnings": 0,
    }


@pytest.mark.parametrize(
    ("raw_log_bytes", "exit_code", "match"),
    [
        (b"", 0, "nonempty"),
        (b"1 passed\n", 0, "terminal pytest summary"),
        (b"\xff\xfe", 0, "UTF-8"),
        (b"1 failed, 1 passed in 1.00s\n", 1, "successful"),
        (b"1 error, 1 passed in 1.00s\n", 1, "successful"),
        (b"1 passed, 1 warning in 1.00s\n", 0, "successful"),
        (b"1 passed in 1.00s\narbitrary trailing output\n", 0, "terminal"),
        (
            b"1 passed in 1.00s\nElapsed run time = 1.0 s\n"
            b"Elapsed run time = 2.0 s\n",
            0,
            "terminal",
        ),
        (b"1 passed in 1.00s\nElapsed run time = NaN s\n", 0, "terminal"),
        (b"1 passed in 1.00s\nElapsed run time = inf s\n", 0, "terminal"),
        (b"1 passed in 1.00s\nElapsed run time = -1.0 s\n", 0, "terminal"),
        (b"1 passed in 1.00s\nElapsed run time = 1.0 seconds\n", 0, "terminal"),
        (b"1 passed in 1.00s\n\n\nElapsed run time = 1.0 s\n", 0, "terminal"),
        (b"1 passed in 1.00s\n \nElapsed run time = 1.0 s\n", 0, "terminal"),
        (
            b"1 passed in 1.00s\nintervening content\n"
            b"Elapsed run time = 1.0 s\n",
            0,
            "terminal",
        ),
    ],
)
def test_prepare_preflight_evidence_rejects_unusable_test_results(
    tmp_path: Path,
    monkeypatch,
    raw_log_bytes: bytes,
    exit_code: int,
    match: str,
) -> None:
    """Preparation cannot turn an unusable run into accepted evidence."""
    output = tmp_path / "recovery-complete-preflight-v5"
    _authoritative_inventory_fixture(output)
    monkeypatch.setattr(
        campaign, "producer_identity", lambda **_: _source_identity()
    )

    def run_pinned(argv, **kwargs):
        kwargs["stdout"].write(raw_log_bytes)
        kwargs["stdout"].flush()
        return subprocess.CompletedProcess(argv, exit_code)

    monkeypatch.setattr(campaign.subprocess, "run", run_pinned)

    with pytest.raises(ValueError, match=match):
        campaign.main(
            [
                "prepare-preflight-evidence",
                "--output",
                str(output),
                "--evidence-output",
                str(tmp_path / "prepared"),
            ]
        )
    assert (tmp_path / "prepared" / "focused-tests.raw.log").read_bytes() == raw_log_bytes


@pytest.mark.parametrize("nested_kind", ["campaign-output", "evidence-output"])
def test_prepare_preflight_evidence_rejects_prior_root_overlap(
    tmp_path: Path, monkeypatch, nested_kind: str
) -> None:
    """Neither new campaign state nor its input package may enter prior evidence."""
    canonical_output = tmp_path / "recovery-complete-preflight-v5"
    _authoritative_inventory_fixture(canonical_output)
    output = canonical_output
    package = tmp_path / "prepared"
    if nested_kind == "campaign-output":
        output = tmp_path / "preflight" / "recovery-complete-preflight-v5"
    else:
        package = tmp_path / "preflight" / "prepared"
    monkeypatch.setattr(
        campaign, "producer_identity", lambda **_: _source_identity()
    )
    monkeypatch.setattr(
        campaign.subprocess,
        "run",
        lambda *_args, **_kwargs: pytest.fail("overlap must fail before pytest"),
    )

    with pytest.raises(ValueError, match="outside prior roots"):
        campaign.main(
            [
                "prepare-preflight-evidence",
                "--output",
                str(output),
                "--evidence-output",
                str(package),
            ]
        )
    assert not package.exists()


def test_prepare_preflight_cli_rejects_caller_supplied_test_or_root_evidence(
    tmp_path: Path, monkeypatch
) -> None:
    """The preparation interface must expose no caller-controlled trust input."""
    output = tmp_path / "recovery-complete-preflight-v5"
    roots, _ = _authoritative_inventory_fixture(output)
    raw_log = tmp_path / "caller.log"
    raw_log.write_text("1 passed in 0.01s\n", encoding="utf-8")
    monkeypatch.setattr(
        campaign, "producer_identity", lambda **_: _source_identity()
    )
    with pytest.raises(SystemExit) as error:
        campaign.main(
            [
                "prepare-preflight-evidence",
                "--output",
                str(output),
                "--evidence-output",
                str(tmp_path / "prepared"),
                "--raw-test-log",
                str(raw_log),
                "--test-exit-code",
                "0",
                *[
                    item
                    for root in roots
                    for item in ("--prior-root", f"{root['name']}={root['path']}")
                ],
            ]
        )

    assert error.value.code == 2
    assert not (tmp_path / "prepared").exists()


def test_preflight_seals_complete_reference_and_supplied_evidence_without_solving(
    tmp_path: Path, monkeypatch
) -> None:
    """Ready preflight requires both audits and immutable caller-supplied evidence."""
    source = _source_identity()
    focused_record, raw_log, inventory, record_bytes, log_bytes, inventory_bytes = (
        _write_preflight_inputs(tmp_path)
    )
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(
        campaign,
        "solve_device",
        lambda *_args, **_kwargs: pytest.fail("preflight must not solve"),
    )

    assert campaign.main(
        _preflight_argv(output, focused_record, raw_log, inventory)
    ) == 0

    summary_path = next((output / "preflight").glob("*/summary.json"))
    stage_root = summary_path.parent
    record = json.loads(summary_path.read_text(encoding="utf-8"))
    summary = record["summary"]
    assert summary["classification"] == "preflight_ready"
    assert summary["geometry_audit"]["accepted"] is True
    assert summary["reference_audit"]["accepted"] is True
    assert summary["reference_audit"]["structural_equivalent"] is True
    assert summary["reference_audit"]["passive_reference_excitation_accepted"] is None
    expected_artifacts = {
        "focused_test_record": ("focused-test-record.json", record_bytes),
        "focused_test_log": ("focused-tests.raw.log", log_bytes),
        "prior_evidence_inventory": (
            "prior-evidence-inventory.json",
            inventory_bytes,
        ),
    }
    manifest = json.loads(
        (stage_root / "campaign-manifest.json").read_text(encoding="utf-8")
    )
    manifest_by_path = {item["path"]: item for item in manifest["files"]}
    for key, (relative, exact_bytes) in expected_artifacts.items():
        sealed = stage_root / relative
        assert sealed.read_bytes() == exact_bytes
        assert summary[key] == {
            "path": relative,
            "bytes": len(exact_bytes),
            "sha256": hashlib.sha256(exact_bytes).hexdigest(),
        }
        assert manifest_by_path[relative] == {
            "path": relative,
            "bytes": len(exact_bytes),
            "sha256": hashlib.sha256(exact_bytes).hexdigest(),
        }


@pytest.mark.parametrize(
    ("mutation", "match"),
    [
        ("empty-log", "nonempty"),
        ("arbitrary-log", "terminal pytest summary"),
        ("nonutf8-log", "UTF-8"),
        ("failed-run", "successful"),
        ("mismatched-source", "source identity"),
        ("mismatched-files", "selected test files"),
        ("mismatched-command", "test argv"),
        ("mismatched-environment", "test environment"),
        ("mismatched-outcome", "outcome"),
        ("tampered-log", "raw log"),
    ],
)
def test_preflight_rejects_unbound_or_unusable_focused_test_evidence(
    tmp_path: Path, monkeypatch, mutation: str, match: str
) -> None:
    """Only the exact successful source-bound nine-file run can pass preflight."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    record = json.loads(focused_record.read_text(encoding="utf-8"))
    if mutation == "empty-log":
        raw_log.write_bytes(b"")
        record["raw_log"] = {
            "path": "focused-tests.raw.log",
            "bytes": 0,
            "sha256": hashlib.sha256(b"").hexdigest(),
        }
    elif mutation == "arbitrary-log":
        arbitrary = b"arbitrary text\n"
        raw_log.write_bytes(arbitrary)
        record["raw_log"]["bytes"] = len(arbitrary)
        record["raw_log"]["sha256"] = hashlib.sha256(arbitrary).hexdigest()
    elif mutation == "nonutf8-log":
        invalid = b"\xff\xfe"
        raw_log.write_bytes(invalid)
        record["raw_log"]["bytes"] = len(invalid)
        record["raw_log"]["sha256"] = hashlib.sha256(invalid).hexdigest()
    elif mutation == "failed-run":
        failed = b"1 passed, 1 failed in 1.00s\n"
        raw_log.write_bytes(failed)
        record["raw_log"]["bytes"] = len(failed)
        record["raw_log"]["sha256"] = hashlib.sha256(failed).hexdigest()
        record["exit_code"] = 1
        record["outcome"] = {
            "passed": 1,
            "failed": 1,
            "errors": 0,
            "warnings": 0,
        }
    elif mutation == "mismatched-source":
        record["source_identity"] = {
            **record["source_identity"],
            "git_commit": "f" * 40,
        }
        record["source_identity_sha256"] = artifacts._fingerprint(
            record["source_identity"]
        )
    elif mutation == "mismatched-files":
        record["selected_test_files"] = EXPECTED_FOCUSED_TEST_FILES[:-1]
    elif mutation == "mismatched-command":
        record["argv"] = [*EXPECTED_FOCUSED_TEST_COMMAND[:-1], "-x", "-q"]
    elif mutation == "mismatched-environment":
        record["environment"]["PYTHONPATH"] = "untrusted"
    elif mutation == "mismatched-outcome":
        record["outcome"]["passed"] = 239
    elif mutation == "tampered-log":
        raw_log.write_bytes(raw_log.read_bytes() + b"tampered\n")
    else:
        raise AssertionError(f"unexpected mutation: {mutation}")
    focused_record.write_bytes(_json_bytes(record))

    with pytest.raises(ValueError, match=match):
        campaign.main(_preflight_argv(output, focused_record, raw_log, inventory))
    assert not (output / "preflight").exists()


def test_preflight_rejects_a_failed_structural_reference_audit(
    tmp_path: Path, monkeypatch
) -> None:
    """A geometry-only success may not publish a ready classification."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(
        campaign,
        "path_reference_structural_audit",
        lambda _case: {"structural_equivalent": False, "accepted": False},
    )
    monkeypatch.setattr(
        campaign,
        "solve_device",
        lambda *_args, **_kwargs: pytest.fail("rejected preflight must not solve"),
    )

    assert campaign.main(
        _preflight_argv(output, focused_record, raw_log, inventory)
    ) == 1
    summary_path = next((output / "preflight").glob("*/summary.json"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]
    assert summary["classification"] == "preflight_rejected"
    assert "reference structural audit failed" in summary["exclusions"]


def test_preflight_rejects_a_null_structural_reference_audit(
    tmp_path: Path, monkeypatch
) -> None:
    """A missing backend audit must fail closed instead of becoming ready."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(
        campaign, "path_reference_structural_audit", lambda _case: None
    )

    assert campaign.main(
        _preflight_argv(output, focused_record, raw_log, inventory)
    ) == 1
    summary_path = next((output / "preflight").glob("*/summary.json"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]
    assert summary["classification"] == "preflight_rejected"
    assert summary["reference_audit"] is None
    assert "reference structural audit failed" in summary["exclusions"]


def test_preflight_rejects_a_null_geometry_audit(tmp_path: Path, monkeypatch) -> None:
    """A missing geometry audit must also fail closed instead of crashing."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(campaign, "coupler_geometry_audit", lambda _case: None)
    monkeypatch.setattr(
        campaign,
        "path_reference_structural_audit",
        lambda _case: {"structural_equivalent": True, "accepted": True},
    )

    assert campaign.main(
        _preflight_argv(output, focused_record, raw_log, inventory)
    ) == 1
    summary_path = next((output / "preflight").glob("*/summary.json"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]
    assert summary["classification"] == "preflight_rejected"
    assert summary["geometry_audit"] is None
    assert "geometry audit failed" in summary["exclusions"]


def test_preflight_cli_requires_all_external_evidence_paths(tmp_path: Path) -> None:
    """A campaign cannot silently omit any permanent preflight artifact."""
    with pytest.raises(SystemExit) as error:
        campaign.main(["preflight", "--output", str(tmp_path / "campaign")])

    assert error.value.code == 2
    assert not (tmp_path / "campaign" / "preflight").exists()


@pytest.mark.parametrize(
    ("input_kind", "match"),
    [
        ("missing-log", "focused test log"),
        ("directory-log", "focused test log"),
        ("symlink-log", "focused test log"),
        ("missing-inventory", "prior evidence inventory"),
        ("nonfinite-inventory", "finite JSON"),
        ("invalid-inventory", "inventory"),
        ("missing-roots", "roots"),
        ("omitted-root", "authoritative roots"),
        ("extra-root", "authoritative roots"),
        ("substituted-root", "authoritative roots"),
        ("bad-aggregate", "aggregate"),
        ("changed-prior-root", "prior evidence inventory file"),
    ],
)
def test_preflight_rejects_unsealable_or_invalid_required_evidence(
    tmp_path: Path, monkeypatch, input_kind: str, match: str
) -> None:
    """External evidence must be regular, unlinked, finite, valid, and explicit."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    if input_kind == "missing-log":
        raw_log = tmp_path / "absent.log"
    elif input_kind == "directory-log":
        raw_log = tmp_path / "log-directory"
        raw_log.mkdir()
    elif input_kind == "symlink-log":
        link = tmp_path / "linked.log"
        link.symlink_to(raw_log)
        raw_log = link
    elif input_kind == "missing-inventory":
        inventory = tmp_path / "absent.json"
    elif input_kind == "nonfinite-inventory":
        inventory.write_text('{"files": [], "aggregate": NaN}', encoding="utf-8")
    elif input_kind == "invalid-inventory":
        inventory.write_text('{"files": "not-an-inventory"}', encoding="utf-8")
    elif input_kind == "missing-roots":
        record = json.loads(inventory.read_text(encoding="utf-8"))
        record.pop("roots")
        inventory.write_bytes(_json_bytes(record))
    elif input_kind == "omitted-root":
        record = json.loads(inventory.read_text(encoding="utf-8"))
        omitted = record["roots"].pop()["name"]
        record["files"] = [
            item for item in record["files"] if item["root"] != omitted
        ]
        record["aggregate_sha256"] = artifacts._fingerprint(
            {"roots": record["roots"], "files": record["files"]}
        )
        inventory.write_bytes(_json_bytes(record))
    elif input_kind == "extra-root":
        record = json.loads(inventory.read_text(encoding="utf-8"))
        extra = tmp_path / "extra-prior"
        extra.mkdir()
        contents = b"extra evidence\n"
        (extra / "evidence.json").write_bytes(contents)
        record["roots"].append(
            {"name": "unapproved-extra", "path": str(extra.resolve())}
        )
        record["files"].append(
            {
                "root": "unapproved-extra",
                "path": "evidence.json",
                "bytes": len(contents),
                "sha256": hashlib.sha256(contents).hexdigest(),
            }
        )
        record["aggregate_sha256"] = artifacts._fingerprint(
            {"roots": record["roots"], "files": record["files"]}
        )
        inventory.write_bytes(_json_bytes(record))
    elif input_kind == "substituted-root":
        record = json.loads(inventory.read_text(encoding="utf-8"))
        substitute = tmp_path / "substituted-preflight"
        substitute.mkdir()
        contents = b"original-preflight evidence\n"
        (substitute / "evidence.json").write_bytes(contents)
        target = next(
            root for root in record["roots"] if root["name"] == "original-preflight"
        )
        target["path"] = str(substitute.resolve())
        record["aggregate_sha256"] = artifacts._fingerprint(
            {"roots": record["roots"], "files": record["files"]}
        )
        inventory.write_bytes(_json_bytes(record))
    elif input_kind == "bad-aggregate":
        record = json.loads(inventory.read_text(encoding="utf-8"))
        record["aggregate_sha256"] = "0" * 64
        inventory.write_bytes(_json_bytes(record))
    elif input_kind == "changed-prior-root":
        prior_file = tmp_path / "preflight" / "evidence.json"
        prior_file.write_bytes(b"changed prior evidence\n")
    else:
        raise AssertionError(f"unexpected input kind: {input_kind}")

    with pytest.raises(ValueError, match=match):
        campaign.main(_preflight_argv(output, focused_record, raw_log, inventory))
    assert not (output / "preflight").exists()


@pytest.mark.parametrize("nested_kind", ["campaign-output", "evidence-input"])
def test_preflight_rejects_prior_root_overlap(
    tmp_path: Path, monkeypatch, nested_kind: str
) -> None:
    """Preflight must independently reject new state placed under prior evidence."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    if nested_kind == "campaign-output":
        output = tmp_path / "preflight" / "campaign"
    else:
        nested = tmp_path / "preflight" / "inputs"
        nested.mkdir()
        moved = []
        for evidence in (focused_record, raw_log, inventory):
            target = nested / evidence.name
            evidence.rename(target)
            moved.append(target)
        focused_record, raw_log, inventory = moved
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)

    with pytest.raises(ValueError, match="outside prior roots"):
        campaign.main(_preflight_argv(output, focused_record, raw_log, inventory))
    assert not (output / "preflight").exists()


def test_preflight_reader_rejects_tampered_retained_evidence(
    tmp_path: Path, monkeypatch
) -> None:
    """A retained log changed after sealing must invalidate the stage chain."""
    source = _source_identity()
    focused_record, raw_log, inventory, _, _, _ = _write_preflight_inputs(tmp_path)
    output = tmp_path / "campaign"
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    assert campaign.main(
        _preflight_argv(output, focused_record, raw_log, inventory)
    ) == 0
    summary_path = next((output / "preflight").glob("*/summary.json"))
    (summary_path.parent / "focused-tests.raw.log").write_text(
        "tampered\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="manifest hash mismatch"):
        campaign._read_stage_summary(output, "preflight", source)


def test_convergence_stops_without_one_selected_passing_finalist() -> None:
    """Replacing a rejected screen with an official grid run must be impossible."""
    calls: list[int] = []
    case = campaign.load_parent()

    summary = campaign.run_convergence(
        case,
        {"classification": "not_run_screen_rejected", "finalist": None},
        _source_identity(),
        lambda level: calls.append(level.solver.resolution),
    )

    assert calls == []
    assert summary["classification"] == "not_run_screen_rejected"
    assert summary["eligible_for_sensitivity"] is False


def test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse(tmp_path) -> None:
    """Existing evidence must be validated in place, never overwritten or trusted by path."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    root = _write_valid_bundle(
        tmp_path,
        case,
        source,
        versions,
        stage="screen-round1",
        condition="round1-point",
        candidate_fingerprint="candidate-1",
    )
    kwargs = {
        "parent_case": None,
        "candidate_fingerprint": "candidate-1",
        "expected_stage": "screen-round1",
        "expected_condition": "round1-point",
        "expected_case_id": case.case_id,
    }

    validated = campaign._validate_bundle(root, case, versions, source, **kwargs)
    assert validated["producer_execution"]["condition"] == "round1-point"
    assert validated["result_fingerprint"] == root.name

    (root / "solver.log").write_text("corrupt", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        campaign._validate_bundle(root, case, versions, source, **kwargs)


@pytest.mark.parametrize(
    ("field", "replacement", "message"),
    (
        ("stage", "screen-round1", "stage"),
        ("condition", "other-condition", "condition"),
        ("case_id", "other-case", "case"),
        ("candidate_fingerprint", "other-candidate", "candidate"),
    ),
)
def test_bundle_identity_fields_are_independently_bound(
    tmp_path: Path, field: str, replacement: object, message: str
) -> None:
    """Changing one first-class identity field must invalidate an otherwise hashed bundle."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    root = _write_valid_bundle(
        tmp_path,
        case,
        source,
        versions,
        stage="screen-round2",
        condition="round2-finalist",
        candidate_fingerprint="candidate-1",
    )
    result_path = root / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    result[field] = replacement
    result_path.write_text(json.dumps(result), encoding="utf-8")
    _rehash_bundle_manifest(root)

    with pytest.raises(ValueError, match=message):
        campaign._validate_bundle(
            root,
            case,
            versions,
            source,
            parent_case=None,
            candidate_fingerprint="candidate-1",
            expected_stage="screen-round2",
            expected_condition="round2-finalist",
            expected_case_id=case.case_id,
        )


def test_bundle_rejects_symlink_root_and_symlink_ancestor(tmp_path: Path) -> None:
    """Validation may not resolve through a linked bundle root or any linked ancestor."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    real_output = tmp_path / "real-output"
    root = _write_valid_bundle(
        real_output,
        case,
        source,
        versions,
        stage="screen-round2",
        condition="round2-finalist",
        candidate_fingerprint="candidate-1",
    )
    linked_root = root.parent / "linked-root"
    linked_root.symlink_to(root, target_is_directory=True)
    linked_output = tmp_path / "linked-output"
    linked_output.symlink_to(real_output, target_is_directory=True)
    kwargs = {
        "parent_case": None,
        "candidate_fingerprint": "candidate-1",
        "expected_stage": "screen-round2",
        "expected_condition": "round2-finalist",
        "expected_case_id": case.case_id,
    }

    with pytest.raises(ValueError, match="symlink"):
        campaign._validate_bundle(linked_root, case, versions, source, **kwargs)
    with pytest.raises(ValueError, match="symlink"):
        campaign._validate_bundle(
            linked_output / case.case_id / root.name,
            case,
            versions,
            source,
            **kwargs,
        )


def test_bundle_loader_rejects_symlink_dotdot_split_path(tmp_path: Path) -> None:
    """Validation and metrics loading must never resolve one lexical path differently."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    trusted = tmp_path / "trusted"
    root = _write_valid_bundle(
        trusted,
        case,
        source,
        versions,
        stage="convergence",
        condition="convergence-r10",
        candidate_fingerprint="candidate-1",
        parent_case="parent-1",
    )
    attacker_parent = tmp_path / "attacker" / "pivot"
    attacker_root = tmp_path / "attacker" / case.case_id / root.name
    attacker_root.mkdir(parents=True)
    trusted_result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    trusted_result["metrics"] = {"attacker_controlled": True}
    (attacker_root / "result.json").write_text(json.dumps(trusted_result), encoding="utf-8")
    attacker_parent.mkdir()
    pivot = trusted / "pivot"
    pivot.symlink_to(attacker_parent, target_is_directory=True)
    split_path = trusted / "pivot" / ".." / case.case_id / root.name

    with pytest.raises(ValueError, match="canonical|symlink"):
        campaign._load_validated_bundle(
            split_path,
            case,
            versions,
            source,
            parent_case="parent-1",
            candidate_fingerprint="candidate-1",
            expected_stage="convergence",
            expected_condition="convergence-r10",
            expected_case_id=case.case_id,
        )
    dotted_path = f"{root.parent}/./{root.name}"
    with pytest.raises(ValueError, match="canonical"):
        campaign._load_validated_bundle(
            dotted_path,
            case,
            versions,
            source,
            parent_case="parent-1",
            candidate_fingerprint="candidate-1",
            expected_stage="convergence",
            expected_condition="convergence-r10",
            expected_case_id=case.case_id,
        )


@pytest.mark.parametrize("tamper", ("external_history", "execution_id", "manifest_path"))
def test_bundle_rejects_noncanonical_history_execution_and_manifest_paths(
    tmp_path: Path, tamper: str
) -> None:
    """History location/ID and manifest paths remain independently authenticated."""
    case = campaign.load_parent()
    source = _source_identity()
    versions = {"meep": "1.0"}
    root = _write_valid_bundle(
        tmp_path / "output",
        case,
        source,
        versions,
        stage="convergence",
        condition="r10",
        candidate_fingerprint="candidate-1",
        parent_case="parent-1",
    )
    result_path = root / "result.json"
    manifest_path = root / "manifest.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if tamper == "manifest_path":
        solver = next(item for item in manifest["files"] if item["path"] == "solver.log")
        solver["path"] = "./solver.log"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    else:
        execution = dict(result["execution"])
        old_history = Path(execution["execution_history_path"])
        if tamper == "external_history":
            history = tmp_path / "external" / old_history.name
            history.parent.mkdir()
            execution["execution_history_path"] = str(history)
        else:
            history = old_history
            execution["created_ns"] = 2
        history.write_text(json.dumps(execution), encoding="utf-8")
        history_hash = hashlib.sha256(history.read_bytes()).hexdigest()
        result["execution"] = execution
        result["execution_history_sha256"] = history_hash
        manifest["execution"] = execution
        manifest["execution_history_sha256"] = history_hash
        result_path.write_text(json.dumps(result), encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        _rehash_bundle_manifest(root)

    with pytest.raises(ValueError, match="history|execution|manifest path"):
        campaign._validate_bundle(
            root,
            case,
            versions,
            source,
            parent_case="parent-1",
            candidate_fingerprint="candidate-1",
            expected_stage="convergence",
            expected_condition="r10",
            expected_case_id=case.case_id,
        )


@pytest.mark.parametrize(
    ("field", "replacement"),
    (
        ("path", "/wrong/summary.json"),
        ("sha256", "0" * 64),
        ("stage", "screen-round1"),
        ("aggregation_execution_id", "wrong-id"),
        ("history_path", "/wrong/history.json"),
        ("history_sha256", "1" * 64),
    ),
)
def test_recursive_predecessor_chain_rejects_each_tampered_binding(
    tmp_path: Path, field: str, replacement: str
) -> None:
    """Every predecessor edge must bind the actual canonical summary and history."""
    source = _source_identity()
    summary_path = _publish_stage_chain(tmp_path, source, "convergence")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["predecessor_summary"][field] = replacement
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    _rehash_stage_manifest(summary_path)

    with pytest.raises(ValueError, match="predecessor"):
        campaign._read_stage_summary(tmp_path, "convergence", source)


def test_recursive_predecessor_chain_rejects_cycle_and_wrong_directory_id(
    tmp_path: Path,
) -> None:
    """Lineage must terminate at preflight and aggregation directories must equal their IDs."""
    source = _source_identity()
    summary_path = _publish_stage_chain(tmp_path, source, "convergence")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["predecessor_summary"]["path"] = str(summary_path)
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    _rehash_stage_manifest(summary_path)
    with pytest.raises(ValueError, match="cycle|predecessor"):
        campaign._read_stage_summary(tmp_path, "convergence", source)

    other = tmp_path / "other"
    source = _source_identity()
    preflight = _publish_stage_chain(other, source, "preflight")
    renamed = preflight.parent.with_name("wrong-directory-id")
    preflight.parent.rename(renamed)
    with pytest.raises(ValueError, match="directory|execution"):
        campaign._read_stage_summary(other, "preflight", source)


def test_stage_summary_rejects_symlinked_campaign_manifest(tmp_path: Path) -> None:
    """A stage manifest symlink must be rejected before its target is read."""
    source = _source_identity()
    summary_path = _publish_stage_chain(tmp_path, source, "preflight")
    manifest = summary_path.parent / "campaign-manifest.json"
    external = tmp_path / "external-campaign-manifest.json"
    manifest.rename(external)
    manifest.symlink_to(external)

    with pytest.raises(ValueError, match="symlink"):
        campaign._read_stage_summary(tmp_path, "preflight", source)


def test_sensitivity_stage_rejects_extra_convergence_record_before_dispatch(
    tmp_path: Path, monkeypatch
) -> None:
    """The CLI may not truncate an extra official record through zip."""
    source = _source_identity()
    records = [
        {"resolution": resolution, "factors": {"gap_um": 0.4, "coupling_length_um": 5.0, "transition_length_um": 14.0}}
        for resolution in (10, 14, 18, 22)
    ]
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(
        campaign,
        "_read_stage_summary",
        lambda *_: (tmp_path / "summary.json", {"records": records}, {}),
    )
    dispatched: list[object] = []
    monkeypatch.setattr(campaign, "_stage_execution", lambda *_: dispatched.append(True))

    with pytest.raises(ValueError, match="exactly three"):
        campaign._run_sensitivity_stage(tmp_path)
    assert dispatched == []


def test_sensitivity_stage_publishes_not_run_for_authenticated_empty_convergence(
    tmp_path: Path, monkeypatch
) -> None:
    """A rejected/no-finalist convergence chain remains an honest zero-call outcome."""
    source = _source_identity()
    predecessor = {"path": "/convergence/summary.json"}
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    monkeypatch.setattr(
        campaign,
        "_read_stage_summary",
        lambda *_: (
            tmp_path / "summary.json",
            {"classification": "not_run_screen_rejected", "records": []},
            predecessor,
        ),
    )
    published: list[tuple[object, object]] = []
    monkeypatch.setattr(
        campaign,
        "_publish_stage",
        lambda _output, _stage, _source, summary, *, predecessor: published.append(
            (summary, predecessor)
        ),
    )
    dispatched: list[object] = []
    monkeypatch.setattr(campaign, "_stage_execution", lambda *_: dispatched.append(True))

    assert campaign._run_sensitivity_stage(tmp_path) == 0
    assert dispatched == []
    assert published == [(
        {
            "classification": "not_run_parent_rejected",
            "records": [],
            "parent_failures": ["convergence has no verified R18 parent"],
        },
        predecessor,
    )]


def test_five_argument_run_round_authenticates_source_identity() -> None:
    """The published five-argument interface must run with source-pinned records."""
    parent = campaign.load_parent()
    source = _source_identity()
    condition, factors, case = campaign.round1_candidates(parent)[0]
    calls: list[str] = []

    def runner(current_condition, current_case):
        calls.append(current_condition)
        return {
            "source_identity": source,
            "metrics": _metrics(),
            "condition": current_condition,
            "case_id": current_case.case_id,
        }

    summary = campaign.run_round(
        parent,
        "round1",
        ((condition, factors, case),),
        source,
        runner,
    )
    assert calls == [condition]
    assert summary["solver_invocation_count"] == 1
    assert summary["records"][0]["source_identity"] == source


def test_bundle_runner_real_publish_then_verified_reuse(tmp_path: Path, monkeypatch) -> None:
    """A solve is published once and the second identical request is strictly revalidated."""
    source = _source_identity()
    versions = {"meep": "test"}
    case = campaign.round1_candidates(campaign.load_parent())[0][2]
    aggregation = campaign._execution(tmp_path, "screen-round1", source)
    solve_calls: list[int] = []

    def fake_solve(current_case, resolution):
        solve_calls.append(resolution)
        return BendResult(
            resolution=resolution,
            incident_power=1.0,
            reflected_power=0.0,
            total_transmitted_power=0.99,
            desired_mode_power=0.97,
            metrics=_metrics(),
            epsilon=np.ones((2, 2)),
            ez=np.ones((2, 2), dtype=np.complex128),
            x=np.array([-1.0, 1.0]),
            y=np.array([-1.0, 1.0]),
            geometry={"kind": current_case.geometry.kind},
            runtime_seconds=0.01,
        )

    monkeypatch.setattr(campaign, "solve_device", fake_solve)
    runner = campaign._bundle_runner(
        output=tmp_path,
        execution=aggregation,
        versions=versions,
        source=source,
        stage="screen-round1",
    )
    first = runner("round1-point", case)
    second = runner("round1-point", case)

    assert solve_calls == [10]
    assert first["result_path"] == second["result_path"]
    assert first["bundle_verified"] is second["bundle_verified"] is True


def test_cli_stage_order_fails_closed_without_a_verified_predecessor(tmp_path, monkeypatch) -> None:
    """The usable stage commands may not start a solve when their ancestor is absent."""
    source = _source_identity()
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: source)
    calls = []
    monkeypatch.setattr(campaign, "solve_device", lambda *args: calls.append(args))

    with pytest.raises(ValueError, match="preflight requires exactly one immutable prior summary"):
        campaign.main(["screen-round1", "--output", str(tmp_path)])
    assert calls == []


def test_raw_drift_above_fixed_boundary_rejects_without_tolerance_coercion() -> None:
    """A literal 0.0200001 raw convergence drift cannot be rounded into acceptance."""
    parent = campaign.candidate_case(campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0)
    source = _source_identity()
    summary = campaign.run_convergence(
        parent, _screening(parent, source), source,
        lambda level: {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: 0.9900001}[level.solver.resolution])},
    )
    assert summary["eligible_for_sensitivity"] is False
    assert any("drift exceeds" in failure for failure in summary["failures"])


def test_stage_summary_reader_requires_summary_hash_and_aggregation_history(tmp_path) -> None:
    """A predecessor may not be selected by directory name without its own immutable evidence."""
    source = _source_identity()
    root = tmp_path / "screen-round1" / "execution"
    root.mkdir(parents=True)
    execution = {"execution_id": "execution", "execution_history_path": str(tmp_path / "history.json")}
    (tmp_path / "history.json").write_text(json.dumps(execution), encoding="utf-8")
    summary = {"stage": "screen-round1", "source_identity": source, "execution": execution, "summary": {"classification": "completed"}}
    (root / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (root / "campaign-manifest.json").write_text(json.dumps({
        "stage": "screen-round1",
        "source_identity": source,
        "source_identity_sha256": campaign._fingerprint(source),
        "files": [],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="summary.json"):
        campaign._read_stage_summary(tmp_path, "screen-round1", source)


def test_partial_sensitivity_vector_is_a_finite_structured_rejection() -> None:
    """Absent physical-port operands must not crash arithmetic or create NaN evidence."""
    record = {"metrics": {**_metrics(), "physical_port_fluxes": {"active_left": 0.0}}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_vector(record)


def test_sensitivity_recomputes_rejection_despite_forged_eligible_flag() -> None:
    """A caller cannot promote a bad R18 record by changing cached audit booleans."""
    parent = campaign.candidate_case(campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0)
    source = _source_identity()
    convergence = campaign.run_convergence(parent, _screening(parent, source), source, lambda level: {"metrics": _metrics(transmission={10: .97, 14: .97, 18: math.nextafter(.99, 0.0)}[level.solver.resolution])})
    convergence["records"][-1]["metrics"]["physical_port_fluxes"]["bar_right"] = -0.01
    convergence["records"][-1]["candidate_audit"] = {"accepted": True}
    convergence["eligible_for_sensitivity"] = True
    result = campaign.run_sensitivity(parent, convergence, source, lambda _: {"metrics": _metrics(transmission=.97)})
    assert result["classification"] == "not_run_parent_rejected"
    assert any("negative" in reason for reason in result["parent_failures"])


def test_convergence_freezes_the_selected_parent_and_checks_raw_r14_r18_drift() -> None:
    """Only R10/R14/R18 of one serialized finalist may establish convergence."""
    parent = campaign.load_parent()
    selected = campaign.candidate_case(
        parent, gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0
    )
    source = _source_identity()
    calls: list[int] = []

    def runner(level):
        calls.append(level.solver.resolution)
        return {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: math.nextafter(0.99, 0.0)}[level.solver.resolution])}

    summary = campaign.run_convergence(selected, _screening(selected, source), source, runner)

    assert calls == [10, 14, 18]
    assert summary["r14_to_r18_transmission_drift"] == pytest.approx(0.02)
    assert summary["eligible_for_sensitivity"] is True
    assert summary["convergence_identity"]["changed_paths"] == ["solver.resolution"]
    assert all(record["candidate_audit"]["accepted"] is True for record in summary["records"])


def test_sensitivity_variants_are_exactly_six_ofat_changes() -> None:
    """A sensitivity variant must not alter geometry, material, source, or more than one factor."""
    parent = campaign.load_parent().model_copy(
        update={"solver": campaign.load_parent().solver.model_copy(update={"resolution": 18})}
    )
    variants = campaign.sensitivity_variants(parent)

    assert [(condition, factor) for condition, factor, _ in variants] == [
        ("pml_low", "pml"), ("pml_high", "pml"),
        ("padding_low", "padding"), ("padding_high", "padding"),
        ("ports_toward_0.25um", "port"), ("ports_away_0.25um", "port"),
    ]
    for _, factor, variant in variants:
        lineage = campaign.validate_sensitivity_variant(parent, variant, factor, _source_identity())
        assert variant.geometry == parent.geometry
        assert variant.materials == parent.materials
        assert variant.source == parent.source
        if factor == "port":
            assert set(variant.solver.monitor_displacements_um.values()) in ({0.25}, {-0.25})
        assert lineage["changed_paths"]


def test_sensitivity_declares_every_raw_delta_and_rejects_missing_or_nonfinite_values() -> None:
    """A sensitivity comparison may not silently omit an unfavorable raw metric."""
    parent = campaign.candidate_case(
        campaign.load_parent(), gap_um=0.4, coupling_length_um=5.0, transition_length_um=14.0
    )
    source = _source_identity()
    convergence = campaign.run_convergence(
        parent,
        _screening(parent, source),
        source,
        lambda level: {"metrics": _metrics(transmission={10: 0.97, 14: 0.97, 18: math.nextafter(0.99, 0.0)}[level.solver.resolution])},
    )

    result = campaign.run_sensitivity(
        parent,
        convergence,
        source,
        lambda variant: {"metrics": _metrics(transmission=0.97)},
    )

    assert len(result["records"]) == 6
    assert result["classification"] == "qualified"
    deltas = result["records"][0]["comparison"]["deltas"]
    assert set(deltas) == set(campaign.SENSITIVITY_METRICS)
    assert all(value <= 0.02 for value in deltas.values())
    assert "left_port_modal_diagnostics" in result["records"][0]["result"]["metrics"]

    baseline = convergence["records"][-1]
    missing = {"metrics": {key: value for key, value in _metrics(transmission=0.97).items() if key != "physical_port_fluxes"}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_deltas(baseline, missing)

    nonfinite = {"metrics": {**_metrics(transmission=0.97), "total_transmission": math.nan}}
    with pytest.raises(ValueError, match="unavailable"):
        campaign._sensitivity_deltas(baseline, nonfinite)
