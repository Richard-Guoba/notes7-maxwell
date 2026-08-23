from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from typing import Mapping

import numpy as np
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = (
    PROJECT_ROOT.parent
    / "maxwell-solver"
    / "docs/superpowers/specs/2026-08-22-maxwell-progressive-stability-research-design.md"
)
PLAN_PATH = (
    PROJECT_ROOT.parent
    / "maxwell-solver"
    / "docs/superpowers/plans/2026-08-22-s1-cross-section-stability-implementation-plan.md"
)

GEOMETRY_KINDS = {
    "rectangular",
    "circular",
    "elliptical",
    "polygonal",
    "slot",
    "ridge",
    "multi_region",
}
ADVERTISED_OUTPUTS = {
    "effective_index",
    "propagation_constant",
    "mode_fields",
    "confinement_factor",
    "effective_area",
    "polarization_fraction",
}


@dataclass
class _Completed:
    args: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""


class _FakeRunner:
    def __init__(
        self,
        *,
        missing_geometry: str | None = None,
        missing_output: str | None = None,
        forbidden_output: str | None = None,
        dirty: bool = False,
    ) -> None:
        self.missing_geometry = missing_geometry
        self.missing_output = missing_output
        self.forbidden_output = forbidden_output
        self.dirty = dirty
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_: object) -> _Completed:
        args = [str(part) for part in argv]
        self.calls.append(args)
        if args[-2:] == ["rev-parse", "HEAD"]:
            result = subprocess.run(args, capture_output=True, text=True, check=False)
            return _Completed(args, result.returncode, result.stdout, result.stderr)
        if "status" in args and "--porcelain" in args:
            return _Completed(args, 0, " M scripts/progressive_s1_analysis.py\n" if self.dirty else "")
        if "diff" in args and "--quiet" in args:
            return _Completed(args, 0)
        if args[-1] == "capabilities":
            kinds = GEOMETRY_KINDS - ({self.missing_geometry} if self.missing_geometry else set())
            outputs = ADVERTISED_OUTPUTS - ({self.missing_output} if self.missing_output else set())
            parsed = {
                "schema_version": 1,
                "backend": "femwell",
                "backend_requirement": "femwell 0.1.12 through the maxwell-2d environment",
                "geometries": {
                    kind: {"supported": True, "representation": f"fake {kind}"}
                    for kind in sorted(kinds)
                },
                "outputs": {kind: {"supported": True} for kind in sorted(outputs)},
                "limitations": [
                    "isotropic, nondispersive scalar refractive indices only",
                    "multi-region polygons must not overlap",
                    "open boundaries are approximated by a finite Dirichlet cladding box",
                    "circular and elliptical boundaries are polygonalized before meshing",
                    "Psi is not produced; it requires a separate source-weighted normalized reconstruction",
                    "no anisotropic, dispersive, absorbing, leaky, or PML-normalized mode contract",
                ],
            }
            if self.forbidden_output:
                parsed["outputs"][self.forbidden_output] = {"supported": True}
            return _Completed(args, 0, json.dumps(parsed))
        if "check" in args:
            record = json.loads(Path(args[-1]).read_text(encoding="utf-8"))
            geometry = record["geometry"]
            kind = geometry["kind"]
            if kind == "slot":
                regions = ["rail_left", "rail_right"]
            elif kind == "multi_region":
                regions = [region["name"] for region in geometry["regions"]]
            else:
                regions = ["core"]
            parsed = {
                "status": "valid",
                "case_id": record["case_id"],
                "backend": record["solver"]["backend"],
                "geometry_kind": kind,
                "geometry_regions": regions,
                "case": record,
                "capability_limitations": [
                    "isotropic, nondispersive scalar refractive indices only",
                    "multi-region polygons must not overlap",
                    "open boundaries are approxim by a finite Dirichlet cladding box",
                    "circular and elliptical boundaries are polygonalized before meshing",
                    "Psi is not produced; it requires a separate source-weighted normalized reconstruction",
                    "no anisotropic, dispersive, absorbing, leaky, or PML-normalized mode contract",
                ],
            }
            return _Completed(args, 0, json.dumps(parsed))
        raise AssertionError(f"unexpected subprocess: {args}")


def _load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def _reseed_frozen_json(
    campaign_root: Path,
    relative_path: str,
    mutate: object,
) -> Path:
    """Test helper: publish a self-consistent seed around one deliberately changed frozen JSON file."""
    from scripts.progressive_s1_analysis import canonical_json_bytes, file_ref

    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    payload_path = campaign_root / relative_path
    payload = _load(payload_path)
    assert callable(mutate)
    mutate(payload)
    payload_path.write_bytes(canonical_json_bytes(payload))
    replacement = file_ref(campaign_root, payload_path)
    frozen = manifest["campaign_seed"]["frozen_input_inventory"]
    index = next(index for index, item in enumerate(frozen) if item["relative_path"] == relative_path)
    frozen[index] = replacement
    if relative_path == "invocation-plan.json":
        manifest["invocation_plan"] = replacement
    new_id = "s1c-" + hashlib.sha256(canonical_json_bytes(manifest["campaign_seed"])).hexdigest()
    new_root = campaign_root.parent / new_id
    manifest["campaign_id"] = new_id
    manifest["campaign_root"] = str(new_root)
    manifest_path.write_bytes(canonical_json_bytes(manifest))
    os.rename(campaign_root, new_root)
    return new_root


def _materialize(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, runner: _FakeRunner | None = None) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    monkeypatch.setattr(campaign, "_RUN", runner or _FakeRunner())
    return campaign.materialize_campaign(tmp_path / "campaigns", SPEC_PATH, PLAN_PATH)


def _preflight(campaign_root: Path, monkeypatch: pytest.MonkeyPatch, runner: _FakeRunner | None = None) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    monkeypatch.setattr(campaign, "_RUN", runner or _FakeRunner())
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T12:34:56.123456Z")
    return campaign.run_preflight(campaign_root)


def test_analysis_primitives_round_trip_canonical_complex_and_hash_bound_arrays(tmp_path: Path) -> None:
    """Malformed complex/ArrayRef payloads or altered array bytes cannot enter later evidence."""
    from scripts.progressive_s1_analysis import (
        decode_array_ref,
        decode_complex,
        encode_array_ref,
        encode_complex,
    )

    assert encode_complex(complex(1.25, -0.5)) == {"real": 1.25, "imag": -0.5}
    assert decode_complex({"imag": -0.5, "real": 1.25}) == complex(1.25, -0.5)
    with pytest.raises(ValueError):
        decode_complex({"real": 1.0, "imag": float("inf")})
    with pytest.raises(ValueError):
        decode_complex({"real": 1.0, "imag": 0.0, "units": "none"})

    root = tmp_path / "evidence"
    root.mkdir()
    source = np.asarray([[1 + 2j, 3 - 4j]], dtype=np.complex128)
    ref = encode_array_ref(root, source)
    assert set(ref) == {"file", "dtype", "shape"}
    assert ref["dtype"] == "<c16"
    assert ref["shape"] == [1, 2]
    assert np.array_equal(decode_array_ref(root, ref), source)
    array_path = root / ref["file"]["relative_path"]
    array_path.write_bytes(array_path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="sha256|bytes"):
        decode_array_ref(root, ref)


def test_reference_validation_enforces_exact_roles_and_campaign_boundaries(tmp_path: Path) -> None:
    """FileRefs cannot escape the campaign and SourceRefs cannot disguise internal files."""
    from scripts.progressive_s1_analysis import file_ref, source_ref, validate_file_ref, validate_source_ref

    campaign_root = tmp_path / "campaign"
    campaign_root.mkdir()
    internal = campaign_root / "input.json"
    internal.write_text("{}", encoding="utf-8")
    internal_ref = file_ref(campaign_root, internal)
    assert validate_file_ref(campaign_root, internal_ref) == internal
    with pytest.raises(ValueError):
        validate_file_ref(campaign_root, {**internal_ref, "relative_path": "../input.json"})
    with pytest.raises(ValueError):
        validate_file_ref(campaign_root, {**internal_ref, "unexpected": True})

    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    link = campaign_root / "link.json"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        file_ref(campaign_root, link)

    implementation = tmp_path / "implementation"
    project = tmp_path / "project"
    results = tmp_path / "results"
    for base in (implementation, project, results):
        base.mkdir()
    source = project / "source.txt"
    source.write_text("stable", encoding="utf-8")
    ref = source_ref("project-root", project, source, "a" * 40)
    bases = {
        "implementation-worktree": implementation,
        "project-root": project,
        "results-root": results,
    }
    assert validate_source_ref(ref, bases) == source
    with pytest.raises(ValueError):
        validate_source_ref({**ref, "base_role": "results-root"}, bases)


def test_results_source_ref_boundary_is_fixed_not_caller_selected(tmp_path: Path) -> None:
    """A caller cannot redefine results-root to authenticate an arbitrary absolute file."""
    from scripts.progressive_s1_analysis import source_ref

    fake_results = tmp_path / "results"
    fake_results.mkdir()
    payload = fake_results / "result.json"
    payload.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="fixed results root"):
        source_ref("results-root", fake_results, payload, None)


def test_materialize_freezes_exact_inventory_lineage_budget_and_timestamp_free_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A campaign ID commits only the exact §0.9 seed and every frozen input/source identity."""
    from scripts.progressive_s1_analysis import canonical_json_bytes

    campaign_root = _materialize(tmp_path, monkeypatch)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    seed = manifest["campaign_seed"]
    assert set(seed) == {
        "schema_version",
        "kind",
        "output_root",
        "solver_baseline_commit",
        "solver_source_sha256",
        "lock_relative_path",
        "lock_sha256",
        "campaign_code_commit",
        "campaign_code_inventory",
        "frozen_input_inventory",
        "budget",
    }
    assert seed["budget"] == {"mandatory": 30, "adaptive": 2, "retries": 2, "hard_limit": 34}
    assert seed["solver_baseline_commit"] == "ae5606ad4bdc2be508ae649107e0a501627cafa8"
    assert seed["solver_source_sha256"] == "54c126f547966b4a5b407849c54ad070e6ce3f863786771c252e981aa9a34926"
    assert seed["lock_relative_path"] == "environments/requirements-linux-2d.lock"
    assert seed["lock_sha256"] == "5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a"
    digest = hashlib.sha256(canonical_json_bytes(seed)).hexdigest()
    assert manifest["campaign_id"] == f"s1c-{digest}"
    assert campaign_root.name == manifest["campaign_id"]
    assert manifest["campaign_root"] == str(campaign_root)
    assert "created_at_utc" not in seed
    assert "campaign_id" not in seed
    assert "campaign_root" not in seed
    assert len(seed["campaign_code_inventory"]) == 3
    assert [item["path"] for item in seed["campaign_code_inventory"]] == [
        "scripts/progressive_s1_analysis.py",
        "scripts/progressive_s1_contract.py",
        "scripts/run_progressive_s1_cross_sections.py",
    ]

    inventory = seed["frozen_input_inventory"]
    assert all(set(item) == {"relative_path", "bytes", "sha256"} for item in inventory)
    assert len(list((campaign_root / "frozen-inputs/mandatory").glob("*.json"))) == 30
    assert len(list((campaign_root / "frozen-inputs/adaptive").glob("*.json"))) == 14
    assert _load(campaign_root / "solver-source-inventory.json")["aggregate_sha256"] == seed["solver_source_sha256"]
    backgrounds = _load(campaign_root / "background-source-inventory.json")["sources"]
    expected_hashes = {
        "a23dde558cf60ff0ac4527578016616a2081ff1a7afb9fd9a50003d29ad8c003",
        "02762145f18895b666adb66a4565b9729ca2656d8eb3fce7a178aad0af08aeda",
        "b0bc6cc1029ffeca08aa5984a215dc6755b79373114598998dae6446d7d00cd2",
        "7a3b232dcc337a5ca7a027d7fad15bf5b28a6f899c2cd374a1d0469fc817c9f8",
        "eb52046d74956c1b11a83c2524b857ffd4a3f0306f65437d166147f3380bfd11",
        "f0b9f0f6b6b54a87dfff1002929cbad1bfeaac48e6140421852ef7b0c11e2c01",
        "b29865a25fc90c1440c2ec96c34c5f09f8d0cee53588d3053bb5ce2705b29f66",
        "26feee524c71a642934240b8ff6971f79cc9c11c66e230d4222d2af7710d7b1d",
        "fcb25b5c9583934f3b4864ba1f28220fcfd4c083151e6467f5f27bf442f06253",
        "eccf71dc4fedf0dd32e82205ed86492f0ec593e57101fc6f04197708ab897974",
        "b1af4c2818527c80534c98211f49d7bb2d5d0b56d0c441a999a156d58b840563",
        "6ce62427bd6ff5204c276077183a5a73c2fcc9a38c32d37dbdb1f53e1bfaabc2",
    }
    assert {item["sha256"] for item in backgrounds} == expected_hashes
    assert {item["base_role"] for item in backgrounds} == {"project-root", "results-root"}
    assert manifest["frozen_spec"]["sha256"] == "a37aea0708c2fe996a133f9bd1b5aa0ef2f74c91c11fcb2e7d8b8e871ae7ccaa"
    assert set(manifest["hypotheses"]) == {"H-anchor", "H-new-stable", "H-shape-resolved", "H-window-topology"}
    assert manifest["state_vocabulary"] == ["supported", "refuted", "inconclusive"]

    manifest_bytes = manifest_path.read_bytes()
    with pytest.raises(FileExistsError):
        _materialize(tmp_path, monkeypatch)
    assert manifest_path.read_bytes() == manifest_bytes


def test_materialize_id_is_independent_of_creation_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Changing only publication time cannot change a frozen campaign oracle."""
    from scripts import run_progressive_s1_cross_sections as campaign

    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T00:00:00.000000Z")
    first = campaign.materialize_campaign(tmp_path / "campaigns", SPEC_PATH, PLAN_PATH)
    first_id = first.name
    shutil.rmtree(first)
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2099-12-31T23:59:59.999999Z")
    second = campaign.materialize_campaign(tmp_path / "campaigns", SPEC_PATH, PLAN_PATH)
    assert second.name == first_id


def test_materialize_authenticates_pinned_lock_before_claiming_seed_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CampaignSeed cannot claim a pinned lock digest while freezing different bytes."""
    from scripts import run_progressive_s1_cross_sections as campaign

    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    monkeypatch.setattr(campaign, "LOCK_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="lock.*hash|hash.*lock"):
        campaign.materialize_campaign(tmp_path / "campaigns", SPEC_PATH, PLAN_PATH)


def test_expected_python_identity_is_frozen_not_observed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Materialization always records the approved Python 3.12.3 expectation."""
    from scripts import run_progressive_s1_cross_sections as campaign

    class _Version:
        major = 3
        minor = 11
        micro = 9

    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    monkeypatch.setattr(
        campaign,
        "sys",
        SimpleNamespace(version_info=_Version(), executable=campaign.sys.executable),
    )
    root = campaign.materialize_campaign(tmp_path / "campaigns", SPEC_PATH, PLAN_PATH)
    expected = _load(root / "campaign-manifest.json")["lineage_expected"]
    assert expected["producer_environment"]["python"] == "3.12.3"
    assert expected["analysis_environment"]["python"] == "3.12.3"


def test_equal_area_mismatch_is_evidence_not_a_preflight_blocker(tmp_path: Path) -> None:
    """An otherwise valid contained geometry remains preflight-valid when ranking-ineligible by area."""
    from scripts.progressive_s1_analysis import canonical_json_bytes, file_ref
    from scripts.run_progressive_s1_cross_sections import _geometry_entry

    root = tmp_path / "campaign"
    root.mkdir()
    record = json.loads((PROJECT_ROOT / "cases/research/progressive_s1/rectangle-anchor.json").read_text())
    record["geometry"]["width"]["value"] = 0.70
    path = root / "changed-area.json"
    path.write_bytes(canonical_json_bytes(record))
    entry = _geometry_entry(root, file_ref(root, path))
    assert entry["relative_area_error"] > 0.001
    assert entry["status"] == "passed"
    assert entry["blocker_reason"] is None


def test_preflight_records_seven_non_solving_checks_and_all_geometry_templates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preflight cannot omit a capability, claim solver-only evidence, or skip a materialized template audit."""
    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_before = (campaign_root / "campaign-manifest.json").read_bytes()
    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report = _load(preflight_root / "preflight-report.json")

    assert report["status"] == "accepted"
    assert report["blocker_reason"] is None
    assert report["solver_invocations"] == 0
    assert set(report["capabilities"]) == {"argv", "exit_code", "stdout_utf8", "stderr_utf8", "parsed"}
    parsed = report["capabilities"]["parsed"]
    assert set(parsed["geometries"]) == GEOMETRY_KINDS
    assert set(parsed["outputs"]) == ADVERTISED_OUTPUTS
    assert {"mesh", "power_error", "eigenpair_residual"}.isdisjoint(parsed["outputs"])
    assert len(report["checks"]) == 7
    assert all("check" in evidence["argv"] and "solve" not in evidence["argv"] for evidence in report["checks"])
    assert [evidence["parsed"]["case_id"] for evidence in report["checks"]] == [
        "s1-rectangle-anchor",
        "s1-circle-equal-area",
        "s1-ellipse-equal-area-ar2p2",
        "s1-trapezoid-equal-area",
        "s1-slot-g0p10",
        "s1-ridge-equal-area",
        "s1-hybrid-disconnected-g0p10",
    ]
    audits = report["geometry_audit"]
    assert len(audits) == 44
    assert all(entry["status"] == "passed" and entry["blocker_reason"] is None for entry in audits)
    assert all(entry["strictly_contained"] is True for entry in audits)
    assert all(entry["relative_area_error"] <= 0.001 for entry in audits)
    assert {entry["geometry_connectivity"] for entry in audits} == {"connected", "disconnected"}
    # Slot has five mandatory plus two adaptive templates; hybrid has four plus two.
    assert sum(entry["minimum_gap_um"] is not None for entry in audits) == 13
    assert (campaign_root / "campaign-manifest.json").read_bytes() == manifest_before

    authority = _load(preflight_root / "preflight-authority.json")
    assert set(authority) == {
        "schema_version",
        "kind",
        "campaign_id",
        "preflight_id",
        "preflight_report",
        "status",
        "created_at_utc",
        "authority_id",
    }
    assert authority["preflight_id"] == report["preflight_id"]
    assert authority["status"] == "accepted"
    launcher_calls = [args for args in runner.calls if args and args[0].endswith("bin/notes7-modes")]
    assert sum(args[-1] == "capabilities" for args in launcher_calls) == 1
    assert sum("check" in args for args in launcher_calls) == 7


@pytest.mark.parametrize(
    "runner",
    [
        _FakeRunner(missing_geometry="multi_region"),
        _FakeRunner(missing_output="effective_area"),
        _FakeRunner(forbidden_output="mesh"),
        _FakeRunner(forbidden_output="power_error"),
        _FakeRunner(forbidden_output="eigenpair_residual"),
    ],
    ids=("missing-geometry", "missing-output", "mesh-claim", "power-claim", "residual-claim"),
)
def test_preflight_rejects_missing_or_forbidden_capability_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: _FakeRunner
) -> None:
    """Only the required seven geometries and six advertised outputs can support preflight."""
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    report = _load(_preflight(campaign_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert report["blocker_reason"].startswith("capabilities-")
    assert report["solver_invocations"] == 0


def test_manifest_pointer_tamper_is_strictly_rejected_and_publishes_blocked_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Manifest pointers cannot redirect audits away from the seed-authenticated 30+14 plan."""
    from scripts import run_progressive_s1_cross_sections as campaign
    from scripts.progressive_s1_analysis import canonical_json_bytes

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    manifest["invocation_plan"] = manifest["case_matrix"]
    manifest_path.write_bytes(canonical_json_bytes(manifest))

    with pytest.raises(ValueError, match="invocation.plan|identity DAG"):
        campaign._validated_manifest(campaign_root)
    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report = _load(preflight_root / "preflight-report.json")
    assert report["status"] == "blocked"
    assert "manifest-identity" in report["blocker_reason"]
    assert len(report["geometry_audit"]) == 44


def test_self_consistent_seed_cannot_authenticate_false_nested_solver_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hashing a false inventory into a new seed cannot bypass its frozen inner aggregate/source closure."""
    from scripts import run_progressive_s1_cross_sections as campaign
    from scripts.progressive_s1_analysis import canonical_json_bytes, file_ref

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    inventory_path = campaign_root / "solver-source-inventory.json"
    inventory = _load(inventory_path)
    inventory["aggregate_sha256"] = "0" * 64
    inventory_path.write_bytes(canonical_json_bytes(inventory))
    replacement = file_ref(campaign_root, inventory_path)
    frozen = manifest["campaign_seed"]["frozen_input_inventory"]
    frozen[frozen.index(next(item for item in frozen if item["relative_path"] == "solver-source-inventory.json"))] = replacement
    new_id = "s1c-" + hashlib.sha256(canonical_json_bytes(manifest["campaign_seed"])).hexdigest()
    new_root = campaign_root.parent / new_id
    manifest["campaign_id"] = new_id
    manifest["campaign_root"] = str(new_root)
    manifest_path.write_bytes(canonical_json_bytes(manifest))
    os.rename(campaign_root, new_root)

    with pytest.raises(ValueError, match="solver.*inventory|identity DAG"):
        campaign._validated_manifest(new_root)
    report = _load(_preflight(new_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert "solver-inventory" in report["blocker_reason"]


@pytest.mark.parametrize(
    "tamper",
    (
        "phase",
        "case-id",
        "level-id",
        "adaptive-kind",
        "entry-unknown-key",
        "schema-version",
        "kind",
        "budget",
        "top-unknown-key",
    ),
)
def test_self_consistent_seed_rejects_every_nested_invocation_plan_tamper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tamper: str,
) -> None:
    """Every invocation-plan field and exact key set participates in the authenticated DAG."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)

    def mutate(plan: dict[str, object]) -> None:
        mandatory = plan["mandatory"]
        adaptive = plan["adaptive_templates"]
        if tamper == "phase":
            mandatory[0]["phase"] = "main"
        elif tamper == "case-id":
            mandatory[0]["case_id"] = "s1-circle-equal-area"
        elif tamper == "level-id":
            mandatory[0]["level_id"] = "m1-medium"
        elif tamper == "adaptive-kind":
            adaptive[0]["adaptive_kind"] = "domain"
        elif tamper == "entry-unknown-key":
            mandatory[0]["unexpected"] = True
        elif tamper == "schema-version":
            plan["schema_version"] = 2
        elif tamper == "kind":
            plan["kind"] = "redirected-plan"
        elif tamper == "budget":
            plan["budget"] = {"mandatory": 29, "adaptive": 2, "retries": 2, "hard_limit": 33}
        else:
            plan["unexpected"] = True

    tampered_root = _reseed_frozen_json(campaign_root, "invocation-plan.json", mutate)
    with pytest.raises(ValueError, match="invocation|identity DAG"):
        campaign._validated_manifest(tampered_root)
    report = _load(_preflight(tampered_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert "manifest-identity:invocation-plan" in report["blocker_reason"]


def test_preflight_schema_and_environments_are_exact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Producer and analysis environment drift must remain separately and exactly auditable."""
    campaign_root = _materialize(tmp_path, monkeypatch)
    report = _load(_preflight(campaign_root, monkeypatch) / "preflight-report.json")
    assert set(report) == {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "campaign_manifest",
        "preflight_code_inventory",
        "capabilities",
        "checks",
        "geometry_audit",
        "lineage_audit",
        "solver_invocations",
        "status",
        "blocker_reason",
        "preflight_id",
    }
    expected = report["lineage_audit"]["expected"]
    assert expected["producer_environment"]["packages"] == {
        "femwell": "0.1.12",
        "scikit-fem": "12.0.2",
        "gmsh": "4.15.2",
        "meshio": "5.3.5",
        "numpy": "2.5.2",
        "shapely": "2.1.2",
    }
    assert set(expected["producer_environment"]) == {"python", "platform", "packages", "backend"}
    assert set(expected["analysis_environment"]) == {"python", "platform", "scipy"}
    assert expected["analysis_environment"]["scipy"] == "1.18.0"
    assert "scipy" not in expected["producer_environment"]["packages"]
    assert report["lineage_audit"]["status"] == "passed"
    assert report["lineage_audit"]["blocker_reasons"] == []


def test_preflight_report_authority_identities_and_nested_schemas_recompute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every nested evidence object and both content identities use the exact frozen schemas."""
    from scripts.progressive_s1_analysis import canonical_json_bytes, validate_file_ref

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    report = _load(preflight_root / "preflight-report.json")
    authority = _load(preflight_root / "preflight-authority.json")
    preflight_id = report.pop("preflight_id")
    expected_preflight_id = (
        "s1p-20260823T123456123456Z-" + hashlib.sha256(canonical_json_bytes(report)).hexdigest()
    )
    assert preflight_id == expected_preflight_id
    authority_id = authority.pop("authority_id")
    assert authority_id == "s1pa-" + hashlib.sha256(canonical_json_bytes(authority)).hexdigest()
    authority["authority_id"] = authority_id
    report["preflight_id"] = preflight_id
    assert validate_file_ref(campaign_root, authority["preflight_report"]) == preflight_root / "preflight-report.json"

    lineage = report["lineage_audit"]
    assert set(lineage) == {"status", "blocker_reasons", "solver_source_inventory", "expected", "observed", "gates"}
    assert set(lineage["expected"]) == {
        "solver_baseline_commit",
        "solver_source_sha256",
        "lock",
        "producer_environment",
        "analysis_environment",
        "background_refs",
        "spec",
        "plan",
        "campaign_code_inventory",
    }
    assert set(lineage["observed"]) == {
        "head_commit",
        "solver_diff_clean",
        "solver_source_sha256",
        "lock",
        "producer_environment",
        "analysis_environment",
        "background_refs",
        "missing_background_paths",
        "spec",
        "plan",
        "campaign_code_inventory",
        "missing_campaign_code_paths",
    }
    geometry_keys = {
        "case_id",
        "input",
        "status",
        "blocker_reason",
        "nominal_area_um2",
        "realized_area_um2",
        "relative_area_error",
        "realized_centroid_um",
        "bounds_um",
        "domain_bounds_um",
        "strictly_contained",
        "minimum_gap_um",
        "geometry_connectivity",
    }
    assert all(set(entry) == geometry_keys for entry in report["geometry_audit"])
    assert all(
        validate_file_ref(campaign_root, entry["input"]).is_file()
        for entry in report["geometry_audit"]
    )
    assert all(set(entry) == {"argv", "exit_code", "stdout_utf8", "stderr_utf8", "parsed"} for entry in report["checks"])
    assert all(set(entry) == {"name", "passed", "expected", "observed", "reason"} for entry in lineage["gates"])
    assert all(set(entry) == {"base_role", "path", "bytes", "sha256", "source_commit"} for entry in report["preflight_code_inventory"])


@pytest.mark.parametrize(
    ("defect", "failed_gate"),
    [
        ("lock", "lock"),
        ("solver", "solver-source-sha256"),
        ("background", "background-refs"),
        ("spec", "spec"),
        ("plan", "plan"),
        ("environment", "producer-environment"),
    ],
)
def test_preflight_blocks_each_frozen_lineage_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    defect: str,
    failed_gate: str,
) -> None:
    """Lock, solver, background, copied docs, and environment are independent fail-closed gates."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    if defect == "lock":
        real_source_ref = campaign.source_ref

        def changed_lock_ref(base_role: str, base: Path, path: Path, commit: str | None) -> dict[str, object]:
            record = real_source_ref(base_role, base, path, commit)
            if Path(path).name == "requirements-linux-2d.lock":
                record["sha256"] = "0" * 64
            return record

        monkeypatch.setattr(campaign, "source_ref", changed_lock_ref)
    elif defect == "solver":
        monkeypatch.setattr(
            campaign,
            "solver_source_identity",
            lambda _root: {"aggregate_sha256": "0" * 64, "files": [], "algorithm": "sha256"},
        )
    elif defect == "background":
        real_validate = campaign.validate_source_ref

        def missing_background(record: object, bases: Mapping[str, Path]) -> Path:
            if isinstance(record, dict) and record.get("base_role") == "results-root":
                raise FileNotFoundError("injected missing background")
            return real_validate(record, bases)

        monkeypatch.setattr(campaign, "validate_source_ref", missing_background)
    elif defect in {"spec", "plan"}:
        manifest = _load(campaign_root / "campaign-manifest.json")
        key = "frozen_spec" if defect == "spec" else "frozen_plan"
        path = campaign_root / manifest[key]["relative_path"]
        path.write_bytes(path.read_bytes() + b"tamper")
    else:
        observed = campaign._observed_producer_environment()
        observed["packages"] = {**observed["packages"], "numpy": "0.0.0"}
        monkeypatch.setattr(campaign, "_observed_producer_environment", lambda: observed)

    report = _load(_preflight(campaign_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    gates = {gate["name"]: gate for gate in report["lineage_audit"]["gates"]}
    assert gates[failed_gate]["passed"] is False
    assert gates[failed_gate]["expected"] != gates[failed_gate]["observed"]


def test_blocked_preflight_preserves_partial_evidence_and_is_permanent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A capability or lineage failure publishes canonical blocked evidence and can never be rerun."""
    campaign_root = _materialize(tmp_path, monkeypatch)
    blocked_root = _preflight(
        campaign_root,
        monkeypatch,
        _FakeRunner(missing_geometry="multi_region", dirty=True),
    )
    report = _load(blocked_root / "preflight-report.json")
    assert report["status"] == "blocked"
    assert isinstance(report["blocker_reason"], str) and report["blocker_reason"]
    assert report["solver_invocations"] == 0
    assert len(report["checks"]) == 7
    assert len(report["geometry_audit"]) == 44
    lineage = report["lineage_audit"]
    assert lineage["status"] == "failed"
    assert lineage["expected"]["campaign_code_inventory"]
    assert lineage["observed"]["campaign_code_inventory"]
    assert lineage["observed"]["solver_diff_clean"] is True
    assert any(not gate["passed"] for gate in lineage["gates"])
    assert all(set(gate) == {"name", "passed", "expected", "observed", "reason"} for gate in lineage["gates"])
    assert _load(blocked_root / "preflight-authority.json")["status"] == "blocked"
    with pytest.raises(FileExistsError, match="authoritative|preflight"):
        _preflight(campaign_root, monkeypatch, _FakeRunner())


def test_preflight_blocks_semantically_valid_but_hash_changed_frozen_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A check-valid base case with bytes outside its FileRef cannot be accepted."""
    campaign_root = _materialize(tmp_path, monkeypatch)
    base_case = campaign_root / "frozen-inputs/base-cases/rectangle-anchor.json"
    base_case.write_bytes(base_case.read_bytes() + b" \n")

    report = _load(_preflight(campaign_root, monkeypatch) / "preflight-report.json")
    assert report["status"] == "blocked"
    frozen_gate = next(
        gate for gate in report["lineage_audit"]["gates"] if gate["name"] == "frozen-input-inventory"
    )
    assert frozen_gate["passed"] is False
    assert frozen_gate["expected"] != frozen_gate["observed"]


def test_preflight_atomic_publication_quarantines_pre_rename_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash before the one directory rename exposes neither report nor authority and permits retry."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T12:34:56.123456Z")
    real_rename = campaign._rename_directory_noreplace
    injected = False

    def crash_preflight_rename(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        nonlocal injected
        if Path(target) == campaign_root / "preflight/authoritative":
            injected = True
            raise RuntimeError("injected pre-rename crash")
        real_rename(source, target)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", crash_preflight_rename)
    with pytest.raises(RuntimeError, match="injected"):
        campaign.run_preflight(campaign_root)
    assert injected
    assert not (campaign_root / "preflight/authoritative").exists()
    quarantines = list(campaign_root.parent.glob(".s1-preflight-quarantine-*"))
    assert len(quarantines) == 1
    assert (quarantines[0] / "preflight-report.json").is_file()
    assert (quarantines[0] / "preflight-authority.json").is_file()

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", real_rename)
    assert campaign.run_preflight(campaign_root) == campaign_root / "preflight/authoritative"


def test_materialize_atomic_publication_never_exposes_half_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A campaign crash before rename leaves only external quarantine; after rename it is immutable."""
    from scripts import run_progressive_s1_cross_sections as campaign

    output_root = tmp_path / "campaigns"
    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    real_rename = campaign._rename_directory_noreplace

    def crash_before_rename(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        if Path(source).name.startswith(".s1-campaign-quarantine-"):
            raise RuntimeError("injected materialize crash")
        real_rename(source, target)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", crash_before_rename)
    with pytest.raises(RuntimeError, match="injected"):
        campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    assert not list(output_root.glob("s1c-*"))
    quarantines = list(output_root.glob(".s1-campaign-quarantine-*"))
    assert len(quarantines) == 1
    assert (quarantines[0] / "campaign-manifest.json").is_file()

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", real_rename)
    published = campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    assert published.is_dir()
    with pytest.raises(FileExistsError):
        campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)


def test_campaign_publication_does_not_replace_target_created_after_precheck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A racing empty campaign directory remains untouched by atomic no-replace publication."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runner = _FakeRunner()
    monkeypatch.setattr(campaign, "_RUN", runner)
    output_root = tmp_path / "campaigns"
    first = campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    expected_target = output_root / first.name
    shutil.rmtree(first)
    real_publish = campaign._rename_directory_noreplace

    def create_racing_target(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        Path(target).mkdir()
        real_publish(source, target)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", create_racing_target)
    with pytest.raises(FileExistsError):
        campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    assert expected_target.is_dir()
    assert list(expected_target.iterdir()) == []


def test_preflight_no_replace_race_and_post_rename_state_are_exclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Authority publication never replaces a racing target; post-rename failure is fully published."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    monkeypatch.setattr(campaign, "_RUN", runner)
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T12:34:56.123456Z")
    target = campaign_root / "preflight/authoritative"
    real_publish = campaign._rename_directory_noreplace

    def create_racing_target(source: str | os.PathLike[str], destination: str | os.PathLike[str]) -> None:
        Path(destination).mkdir()
        real_publish(source, destination)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", create_racing_target)
    with pytest.raises(FileExistsError):
        campaign.run_preflight(campaign_root)
    assert list(target.iterdir()) == []
    target.rmdir()

    def publish_then_crash(source: str | os.PathLike[str], destination: str | os.PathLike[str]) -> None:
        real_publish(source, destination)
        raise RuntimeError("injected post-rename crash")

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", publish_then_crash)
    with pytest.raises(RuntimeError, match="post-rename"):
        campaign.run_preflight(campaign_root)
    assert {path.name for path in target.iterdir()} == {"preflight-report.json", "preflight-authority.json"}
    monkeypatch.setattr(campaign, "_rename_directory_noreplace", real_publish)
    with pytest.raises(FileExistsError):
        campaign.run_preflight(campaign_root)


def test_git_audit_exception_publishes_canonical_blocked_partial_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An internal lineage command exception is evidence, not an aborted preflight."""
    class _AuditExceptionRunner(_FakeRunner):
        def __call__(self, argv: list[str], **kwargs: object) -> _Completed:
            args = [str(part) for part in argv]
            if "status" in args and "--porcelain" in args:
                raise OSError("injected git audit failure")
            return super().__call__(argv, **kwargs)

    runner = _AuditExceptionRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    report = _load(_preflight(campaign_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert report["solver_invocations"] == 0
    assert len(report["checks"]) == 7
    assert len(report["geometry_audit"]) == 44
    assert report["lineage_audit"]["status"] == "failed"
    assert "audit-exception" in ";".join(report["lineage_audit"]["blocker_reasons"])
    assert all(set(gate) == {"name", "passed", "expected", "observed", "reason"} for gate in report["lineage_audit"]["gates"])


def test_malformed_lineage_expected_still_publishes_exact_blocked_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Malformed expected lineage is never copied as though it were canonical blocked evidence."""
    from scripts.progressive_s1_analysis import canonical_json_bytes

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    del manifest["lineage_expected"]["plan"]
    manifest_path.write_bytes(canonical_json_bytes(manifest))

    report = _load(_preflight(campaign_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert set(report["lineage_audit"]["expected"]) == {
        "solver_baseline_commit",
        "solver_source_sha256",
        "lock",
        "producer_environment",
        "analysis_environment",
        "background_refs",
        "spec",
        "plan",
        "campaign_code_inventory",
    }
    assert "manifest-identity:lineage-expected-schema" in report["blocker_reason"]


def test_nonfinite_command_json_is_preserved_as_blocked_command_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """NaN from a subprocess cannot abort canonical report encoding or be treated as parsed evidence."""
    class _NonfiniteRunner(_FakeRunner):
        def __call__(self, argv: list[str], **kwargs: object) -> _Completed:
            args = [str(part) for part in argv]
            if args[-1] == "capabilities":
                self.calls.append(args)
                return _Completed(args, 0, '{"schema_version":1,"geometries":{},"outputs":{},"bad":NaN}')
            return super().__call__(argv, **kwargs)

    runner = _NonfiniteRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    report = _load(_preflight(campaign_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    assert report["capabilities"]["parsed"] is None
    assert report["capabilities"]["stdout_utf8"].endswith("NaN}")
    assert _load(campaign_root / "preflight/authoritative/preflight-authority.json")["status"] == "blocked"


def test_missing_template_ref_uses_real_file_ref_in_canonical_failure_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing seed ref is represented by the real untrusted campaign file, never input={}."""
    from scripts.progressive_s1_analysis import canonical_json_bytes, validate_file_ref

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    relative = "frozen-inputs/mandatory/s1-rectangle-anchor--m1-coarse.json"
    frozen = manifest["campaign_seed"]["frozen_input_inventory"]
    manifest["campaign_seed"]["frozen_input_inventory"] = [
        item for item in frozen if item["relative_path"] != relative
    ]
    new_id = "s1c-" + hashlib.sha256(canonical_json_bytes(manifest["campaign_seed"])).hexdigest()
    new_root = campaign_root.parent / new_id
    manifest["campaign_id"] = new_id
    manifest["campaign_root"] = str(new_root)
    manifest_path.write_bytes(canonical_json_bytes(manifest))
    os.rename(campaign_root, new_root)

    report = _load(_preflight(new_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    entry = report["geometry_audit"][0]
    assert set(entry["input"]) == {"relative_path", "bytes", "sha256"}
    assert validate_file_ref(new_root, entry["input"]) == new_root / relative
    assert entry["status"] == "failed"
    assert "missing-input-ref" in entry["blocker_reason"]


@pytest.mark.parametrize(
    "location",
    ("manifest-metadata", "manifest-campaign-commit", "lineage-lock", "lineage-background"),
)
def test_nonfinite_manifest_or_lineage_value_publishes_finite_blocked_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    location: str,
) -> None:
    """NaN in unauthenticated manifest fields is rejected and never copied into blocked evidence."""
    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    if location == "manifest-metadata":
        manifest["comparison_pairs"]["mesh"][0] = float("nan")
    elif location == "manifest-campaign-commit":
        manifest["campaign_code_commit"] = float("nan")
    elif location == "lineage-lock":
        manifest["lineage_expected"]["lock"]["bytes"] = float("nan")
    else:
        manifest["lineage_expected"]["background_refs"][0]["bytes"] = float("nan")
    manifest_path.write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=True),
        encoding="utf-8",
    )

    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report_bytes = (preflight_root / "preflight-report.json").read_bytes()
    assert b"NaN" not in report_bytes
    report = json.loads(report_bytes)
    assert report["status"] == "blocked"
    assert _load(preflight_root / "preflight-authority.json")["status"] == "blocked"


@pytest.mark.parametrize(
    ("location", "value"),
    [
        ("campaign-id", float("nan")),
        ("campaign-root", float("inf")),
        ("campaign-seed-commit", float("-inf")),
    ],
)
def test_nonfinite_manifest_foundation_publishes_finite_blocked_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    location: str,
    value: float,
) -> None:
    """Foundation rejection becomes canonical blocked evidence instead of aborting publication."""
    from scripts.progressive_s1_analysis import validate_file_ref

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    if location == "campaign-id":
        manifest["campaign_id"] = value
    elif location == "campaign-root":
        manifest["campaign_root"] = value
    else:
        manifest["campaign_seed"]["campaign_code_commit"] = value
    manifest_path.write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=True),
        encoding="utf-8",
    )

    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report_bytes = (preflight_root / "preflight-report.json").read_bytes()
    assert b"NaN" not in report_bytes
    assert b"Infinity" not in report_bytes
    report = json.loads(report_bytes)
    assert report["campaign_id"] == campaign_root.name
    assert report["status"] == "blocked"
    assert "manifest-foundation" in report["blocker_reason"]
    assert all(
        validate_file_ref(campaign_root, entry["input"]).is_file()
        for entry in report["geometry_audit"]
    )
    authority = _load(preflight_root / "preflight-authority.json")
    assert authority["campaign_id"] == campaign_root.name
    assert authority["status"] == "blocked"


def test_absent_template_uses_authenticated_invocation_plan_as_geometry_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An absent template is anchored by the valid plan ref, never its invalid missing FileRef."""
    from scripts.progressive_s1_analysis import canonical_json_bytes, validate_file_ref

    runner = _FakeRunner()
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    manifest_path = campaign_root / "campaign-manifest.json"
    manifest = _load(manifest_path)
    relative = "frozen-inputs/mandatory/s1-rectangle-anchor--m1-coarse.json"
    frozen = manifest["campaign_seed"]["frozen_input_inventory"]
    manifest["campaign_seed"]["frozen_input_inventory"] = [
        item for item in frozen if item["relative_path"] != relative
    ]
    (campaign_root / relative).unlink()
    new_id = "s1c-" + hashlib.sha256(canonical_json_bytes(manifest["campaign_seed"])).hexdigest()
    new_root = campaign_root.parent / new_id
    manifest["campaign_id"] = new_id
    manifest["campaign_root"] = str(new_root)
    manifest_path.write_bytes(canonical_json_bytes(manifest))
    os.rename(campaign_root, new_root)

    report = _load(_preflight(new_root, monkeypatch, runner) / "preflight-report.json")
    assert report["status"] == "blocked"
    entry = report["geometry_audit"][0]
    assert entry["input"] == manifest["invocation_plan"]
    assert validate_file_ref(new_root, entry["input"]) == new_root / "invocation-plan.json"
    assert entry["status"] == "failed"
    assert relative in entry["blocker_reason"]
    assert "missing-input" in entry["blocker_reason"]
    assert all(
        validate_file_ref(new_root, audit["input"]).is_file()
        for audit in report["geometry_audit"]
    )
