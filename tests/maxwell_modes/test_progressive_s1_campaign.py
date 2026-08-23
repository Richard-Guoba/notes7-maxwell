from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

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
    def __init__(self, *, missing_geometry: str | None = None, dirty: bool = False) -> None:
        self.missing_geometry = missing_geometry
        self.dirty = dirty

    def __call__(self, argv: list[str], **_: object) -> _Completed:
        args = [str(part) for part in argv]
        if args[-2:] == ["rev-parse", "HEAD"]:
            result = subprocess.run(args, capture_output=True, text=True, check=False)
            return _Completed(args, result.returncode, result.stdout, result.stderr)
        if "status" in args and "--porcelain" in args:
            return _Completed(args, 0, " M scripts/progressive_s1_analysis.py\n" if self.dirty else "")
        if "diff" in args and "--quiet" in args:
            return _Completed(args, 0)
        if args[-1] == "capabilities":
            kinds = GEOMETRY_KINDS - ({self.missing_geometry} if self.missing_geometry else set())
            parsed = {
                "schema_version": 1,
                "backend": "femwell",
                "backend_requirement": "femwell 0.1.12 through the maxwell-2d environment",
                "geometries": {
                    kind: {"supported": True, "representation": f"fake {kind}"}
                    for kind in sorted(kinds)
                },
                "outputs": {kind: {"supported": True} for kind in sorted(ADVERTISED_OUTPUTS)},
                "limitations": [
                    "isotropic, nondispersive scalar refractive indices only",
                    "multi-region polygons must not overlap",
                    "open boundaries are approximated by a finite Dirichlet cladding box",
                    "circular and elliptical boundaries are polygonalized before meshing",
                    "Psi is not produced; it requires a separate source-weighted normalized reconstruction",
                    "no anisotropic, dispersive, absorbing, leaky, or PML-normalized mode contract",
                ],
            }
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


def test_preflight_records_seven_non_solving_checks_and_all_geometry_templates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preflight cannot omit a capability, claim solver-only evidence, or skip a materialized template audit."""
    campaign_root = _materialize(tmp_path, monkeypatch)
    manifest_before = (campaign_root / "campaign-manifest.json").read_bytes()
    preflight_root = _preflight(campaign_root, monkeypatch)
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
    real_rename = os.rename
    injected = False

    def crash_preflight_rename(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        nonlocal injected
        if Path(target) == campaign_root / "preflight/authoritative":
            injected = True
            raise RuntimeError("injected pre-rename crash")
        real_rename(source, target)

    monkeypatch.setattr(campaign.os, "rename", crash_preflight_rename)
    with pytest.raises(RuntimeError, match="injected"):
        campaign.run_preflight(campaign_root)
    assert injected
    assert not (campaign_root / "preflight/authoritative").exists()
    quarantines = list(campaign_root.parent.glob(".s1-preflight-quarantine-*"))
    assert len(quarantines) == 1
    assert (quarantines[0] / "preflight-report.json").is_file()
    assert (quarantines[0] / "preflight-authority.json").is_file()

    monkeypatch.setattr(campaign.os, "rename", real_rename)
    assert campaign.run_preflight(campaign_root) == campaign_root / "preflight/authoritative"


def test_materialize_atomic_publication_never_exposes_half_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A campaign crash before rename leaves only external quarantine; after rename it is immutable."""
    from scripts import run_progressive_s1_cross_sections as campaign

    output_root = tmp_path / "campaigns"
    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    real_rename = os.rename

    def crash_before_rename(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        if Path(source).name.startswith(".s1-campaign-quarantine-"):
            raise RuntimeError("injected materialize crash")
        real_rename(source, target)

    monkeypatch.setattr(campaign.os, "rename", crash_before_rename)
    with pytest.raises(RuntimeError, match="injected"):
        campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    assert not list(output_root.glob("s1c-*"))
    quarantines = list(output_root.glob(".s1-campaign-quarantine-*"))
    assert len(quarantines) == 1
    assert (quarantines[0] / "campaign-manifest.json").is_file()

    monkeypatch.setattr(campaign.os, "rename", real_rename)
    published = campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
    assert published.is_dir()
    with pytest.raises(FileExistsError):
        campaign.materialize_campaign(output_root, SPEC_PATH, PLAN_PATH)
