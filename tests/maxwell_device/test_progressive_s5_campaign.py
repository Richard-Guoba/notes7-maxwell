from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts/run_progressive_s5_qualification.py"


def _module():
    spec = importlib.util.spec_from_file_location("run_progressive_s5", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_selection_freezes_exact_central_candidates_scope_and_budget():
    s5 = _module()
    selection = s5.build_qualification_selection()

    assert selection["candidates"]["s2-single-waveguide"]["case_id"] == "s2-symmetric-taper"
    assert selection["candidates"]["s2-single-waveguide"]["intended_input"] == "in"
    assert selection["candidates"]["s2-single-waveguide"]["function_target"] == "stable-single-channel-transmission"
    assert selection["candidates"]["s3-2x2"]["case_id"] == "s3-varying-gap-coupler"
    assert selection["candidates"]["s3-2x2"]["intended_input"] == "a_in"
    assert selection["candidates"]["s3-2x2"]["function_target"] is None
    assert selection["omitted_families"] == {"s3-1x2": "no eligible object"}
    assert selection["planned_initial_solves"] == 4
    assert selection["maximum_third_grid_checks"] == 2
    assert selection["maximum_identical_retries"] == 2
    assert selection["hard_invocation_limit"] == 24


def test_reuse_ledger_pins_existing_files_and_bundle_hashes():
    s5 = _module()
    selection = s5.build_qualification_selection()
    audit = s5.verify_reuse_ledger(selection)

    assert audit["passed"] is True
    assert audit["stable_source_commit"] == "ae5606ad4bdc2be508ae649107e0a501627cafa8"
    assert audit["s2_taper_grid_resolutions"] == [18, 22]
    assert audit["s3_intended_grid_resolutions"] == [14, 18, 22]
    assert audit["s3_screening_columns"] == ["b_in", "a_out", "b_out"]
    assert all(len(item["sha256"]) == 64 for item in selection["reuse_ledger"])


def test_reuse_ledger_includes_every_selected_candidate_ofat_bundle():
    s5 = _module()
    selection = s5.build_qualification_selection()
    ofat = [
        entry
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat"
    ]

    assert {
        entry["condition"]
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat" and entry["case_id"] == "s2-symmetric-taper"
    } == {
        "pml-low", "pml-high", "padding-low", "padding-high", "monitor-minus",
        "monitor-plus", "decay-strict", "sampling-129", "sampling-513",
    }
    assert {
        entry["condition"]
        for entry in selection["reuse_ledger"]
        if entry["role"] == "ofat" and entry["case_id"] == "s3-varying-gap-coupler"
    } == {
        "pml-low", "pml-high", "padding-low", "padding-high", "monitor-near",
        "monitor-far", "decay-strict", "sampling-193", "sampling-769",
    }
    assert all(len(entry["sha256"]) == 64 for entry in ofat)


def test_reuse_ledger_detects_changed_declared_bundle_member(tmp_path):
    s5 = _module()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    member = bundle / "result.json"
    member.write_text('{"value": 1}\n', encoding="utf-8")
    manifest = bundle / "manifest.json"
    manifest.write_text(json.dumps({
        "fingerprint": "synthetic-fingerprint",
        "files": [{"path": "result.json", "sha256": s5.sha256_file(member)}],
    }), encoding="utf-8")
    entry = s5._bundle_entry("synthetic", "ofat", {
        "case_id": "synthetic", "condition": "test", "resolution": 1,
        "result_directory": str(bundle),
    })
    member.write_text('{"value": 2}\n', encoding="utf-8")

    audit = s5.verify_reuse_ledger({"reuse_ledger": [entry]})

    assert audit["passed"] is False
    assert any("bundle member hash changed" in error for error in audit["errors"])


@pytest.mark.parametrize("field", ["eligible", "geometry_representation_stable"])
def test_stage_entry_validator_rejects_ineligible_or_unstable_candidates(field):
    s5 = _module()
    stage_selection = s5.read_json(s5.S4_SELECTION)
    invalid = json.loads(json.dumps(stage_selection))
    invalid["selected_families"]["s2-single-waveguide"][field] = False

    with pytest.raises(RuntimeError, match=field):
        s5.validate_stage_entry_selection(invalid)


def test_freeze_selection_rejects_a_different_second_write(tmp_path):
    s5 = _module()
    path = tmp_path / "selection.json"
    selection = s5.build_qualification_selection()

    s5.freeze_selection(path, selection)
    s5.freeze_selection(path, selection)

    changed = dict(selection)
    changed["hard_invocation_limit"] = 25
    try:
        s5.freeze_selection(path, changed)
    except RuntimeError as error:
        assert str(error) == "qualification selection is immutable"
    else:
        raise AssertionError("changed selection must be rejected")
