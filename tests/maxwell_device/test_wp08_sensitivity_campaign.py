from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts import run_wp08_sensitivity_campaign as campaign


VERSIONS = {"meep": "test", "python": "test"}
SOURCE = {"producer_schema_version": 2, "git_commit": "a" * 40, "git_clean": True,
          "solver_source_files": {"solver.py": "b" * 64}, "solver_source_digest": "a7b6457aea2fba53203a3f1b087e2f08f4fba9a4570f987d7b6807b55693f11c"}


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _refresh_manifest_entry(root: Path, name: str) -> None:
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["files"] if item["path"] == name)
    artifact = root / name
    entry.update(bytes=artifact.stat().st_size, sha256=hashlib.sha256(artifact.read_bytes()).hexdigest())
    _write_json(manifest_path, manifest)


def _write_valid_bundle(
    output: Path,
    case,
    *,
    resolution: int = 18,
    execution_id: str = "producer-run",
    transmission: float = 0.8,
) -> Path:
    exact_case = case.model_copy(update={"solver": case.solver.model_copy(update={"resolution": resolution})})
    fingerprint = campaign._bundle_fingerprint(exact_case, resolution, VERSIONS, SOURCE)
    root = output / exact_case.case_id / fingerprint
    root.mkdir(parents=True)
    history_path = output / "execution-history" / f"{execution_id}.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    execution = {
        "execution_id": execution_id,
        "execution_history_path": str(history_path),
        "interpreter": "/test/python",
    }
    _write_json(history_path, execution)
    _write_json(root / "input.json", exact_case.canonical_record())
    _write_json(
        root / "result.json",
        {
            "case_id": exact_case.case_id,
            "resolution": resolution,
            "solver_versions": VERSIONS,
            "source_identity": SOURCE,
            "execution": execution,
            "runtime_seconds": 1.25,
            "metrics": {
                "total_transmission": transmission,
                "power_balance_residual": 0.1,
                "mode_purity": 0.9,
                "field_decay_ratio": 0.0005,
            },
            "multiport_metrics": {},
        },
    )
    (root / "fields.npz").write_bytes(b"array evidence")
    (root / "permittivity.png").write_bytes(b"permittivity plot")
    (root / "field_ez_magnitude.png").write_bytes(b"field plot")
    (root / "solver.log").write_text("producer solver output\n", encoding="utf-8")
    (root / "run-metadata.log").write_text(
        "\n".join(
            (
                f"case_id={exact_case.case_id}",
                f"resolution={resolution}",
                f"fingerprint={fingerprint}",
                f"execution_id={execution_id}",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    files = []
    for artifact in sorted(root.iterdir()):
        files.append(
            {
                "path": artifact.name,
                "bytes": artifact.stat().st_size,
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
            }
        )
    _write_json(
        root / "manifest.json",
        {"fingerprint": fingerprint, "execution": execution, "source_identity": SOURCE, "files": files},
    )
    return root


def _baseline_case():
    return campaign.build_campaign_cases()["wp08-straight-screening"]["baseline"]


def test_fixed_design_is_exactly_five_by_eight_at_r18() -> None:
    assert [item.name for item in campaign.CONDITIONS] == [
        "baseline", "pml_low", "pml_high", "padding_low", "padding_high",
        "decay_stricter", "toward_device_0.5um", "away_from_device_0.5um",
    ]
    cases = campaign.build_campaign_cases()
    assert len(cases) == 5
    assert set(cases) == set(campaign.CANDIDATE_CASES)
    assert sum(len(records) for records in cases.values()) == 40
    assert all(len(records) == 8 for records in cases.values())
    assert all(record.solver.resolution == 18 for records in cases.values() for record in records.values())


def test_port_variants_move_every_port_on_exact_path_anchor() -> None:
    records = campaign.build_campaign_cases()["wp08-directional-coupler-conventional-v2-candidate"]
    baseline = {port.name: port for port in records["baseline"].ports}
    toward = {port.name: port for port in records["toward_device_0.5um"].ports}
    away = {port.name: port for port in records["away_from_device_0.5um"].ports}
    assert toward["in"].position_um == (-11.25, -3.0)
    assert toward["bar"].position_um == (11.625, -3.0)
    assert toward["passive_left"].position_um == (-11.25, 3.0)
    assert away["in"].position_um == (-12.25, -3.0)
    assert away["bar"].position_um == (12.625, -3.0)
    assert baseline["in"].position_um == (-11.75, -3.0)
    for case in records.values():
        campaign.validate_port_anchors(case)


def test_sensitivity_stability_includes_imbalance_and_each_named_split_delta() -> None:
    baseline = {
        "classification": "rejected",
        "metrics": {"total_transmission": 0.8, "power_balance_residual": 0.1, "mode_purity": 0.9},
        "forward_modal_imbalance": 0.01,
        "forward_split_ratios": {"upper": 0.50, "lower": 0.50},
    }
    variant = {
        "classification": "rejected",
        "metrics": {"total_transmission": 0.81, "power_balance_residual": 0.11, "mode_purity": 0.91},
        "forward_modal_imbalance": 0.02,
        "forward_split_ratios": {"upper": 0.51, "lower": 0.49},
    }
    comparison = campaign.compare_variant(baseline, variant)
    assert comparison["accepted"] is True
    assert comparison["deltas"] == {
        "total_transmission": pytest.approx(0.01),
        "power_balance_residual": pytest.approx(0.01),
        "mode_purity": pytest.approx(0.01),
        "forward_modal_imbalance": pytest.approx(0.01),
        "forward_split_ratio.upper": pytest.approx(0.01),
        "forward_split_ratio.lower": pytest.approx(0.01),
    }
    variant["forward_split_ratios"]["upper"] = 0.53
    assert campaign.compare_variant(baseline, variant)["accepted"] is False


def test_classification_uses_configured_stricter_1e_minus_4_decay_threshold() -> None:
    metrics = {"total_transmission": 0.8, "power_balance_residual": 0.0, "mode_purity": 0.99, "field_decay_ratio": 0.0005}
    assert campaign.classify(metrics, None, configured_decay_by=0.001) == "accepted_screening_not_qualified"
    assert campaign.classify(metrics, None, configured_decay_by=0.0001) == "rejected"


@pytest.mark.parametrize(
    ("mutation", "dimension"),
    (
        ("input", "canonical_input"),
        ("fingerprint", "fingerprint"),
        ("missing_manifest_entry", "manifest_entries"),
        ("size", "manifest_size"),
        ("hash", "manifest_hash"),
        ("result_identity", "result_identity"),
        ("missing_source_identity", "source_identity"),
        ("result_producer", "producer_provenance"),
        ("manifest_producer", "producer_provenance"),
        ("metadata_producer", "producer_provenance"),
        ("missing_history", "execution_history"),
        ("history_producer", "execution_history"),
        ("missing_solver_log", "producer_logs"),
    ),
)
def test_strict_bundle_validator_rejects_each_corruption_dimension(
    tmp_path: Path, mutation: str, dimension: str
) -> None:
    case = _baseline_case()
    root = _write_valid_bundle(tmp_path, case)
    if mutation == "input":
        _write_json(root / "input.json", {"case_id": "different"})
    elif mutation == "fingerprint":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["fingerprint"] = "0" * 64
        _write_json(root / "manifest.json", manifest)
    elif mutation == "missing_manifest_entry":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["files"] = [item for item in manifest["files"] if item["path"] != "fields.npz"]
        _write_json(root / "manifest.json", manifest)
    elif mutation == "size":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        next(item for item in manifest["files"] if item["path"] == "fields.npz")["bytes"] += 1
        _write_json(root / "manifest.json", manifest)
    elif mutation == "hash":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        next(item for item in manifest["files"] if item["path"] == "fields.npz")["sha256"] = "0" * 64
        _write_json(root / "manifest.json", manifest)
    elif mutation == "result_identity":
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        result["case_id"] = "different"
        _write_json(root / "result.json", result)
        _refresh_manifest_entry(root, "result.json")
    elif mutation == "missing_source_identity":
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        result.pop("source_identity")
        _write_json(root / "result.json", result)
        _refresh_manifest_entry(root, "result.json")
    elif mutation == "result_producer":
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        result["execution"]["execution_id"] = "different"
        _write_json(root / "result.json", result)
        _refresh_manifest_entry(root, "result.json")
    elif mutation == "manifest_producer":
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["execution"]["execution_id"] = "different"
        _write_json(root / "manifest.json", manifest)
    elif mutation == "metadata_producer":
        metadata = (root / "run-metadata.log").read_text(encoding="utf-8")
        (root / "run-metadata.log").write_text(metadata.replace("producer-run", "different"), encoding="utf-8")
        _refresh_manifest_entry(root, "run-metadata.log")
    elif mutation == "missing_history":
        (tmp_path / "execution-history" / "producer-run.json").unlink()
    elif mutation == "history_producer":
        _write_json(tmp_path / "execution-history" / "producer-run.json", {"execution_id": "different"})
    elif mutation == "missing_solver_log":
        (root / "solver.log").unlink()
    with pytest.raises(campaign.BundleValidationError) as caught:
        campaign._validate_bundle(root, case, 18, VERSIONS)
    assert caught.value.dimension == dimension


def test_strict_bundle_validator_accepts_complete_exact_bundle(tmp_path: Path) -> None:
    case = _baseline_case()
    root = _write_valid_bundle(tmp_path, case)
    validated = campaign._validate_bundle(root, case, 18, VERSIONS)
    assert validated["fingerprint"] == root.name
    assert validated["producer_execution_id"] == "producer-run"
    assert validated["producer_solver_log"] == str(root / "solver.log")


def test_corrupt_expected_bundle_stops_before_solve_publish_or_result_reload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _baseline_case()
    root = _write_valid_bundle(tmp_path, case)
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: SOURCE)
    (root / "fields.npz").write_bytes(b"corrupt")
    calls: list[str] = []
    monkeypatch.setattr(campaign, "solve_device", lambda *_: calls.append("solve"))
    monkeypatch.setattr(campaign, "publish_result", lambda **_: calls.append("publish"))
    monkeypatch.setattr(campaign, "_read_result_payload", lambda *_: calls.append("reload"))
    with pytest.raises(campaign.CorruptExpectedBundleError):
        campaign._run_record(
            output=tmp_path,
            case_id=case.case_id,
            case=case,
            condition="baseline",
            execution={"execution_id": "aggregation-run"},
            versions=VERSIONS,
        )
    assert calls == []


def test_deduplicated_record_keeps_producer_identity_separate_from_aggregation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _baseline_case()
    root = _write_valid_bundle(tmp_path, case, execution_id="original-producer")
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: SOURCE)
    monkeypatch.setattr(campaign, "solve_device", lambda *_: pytest.fail("deduplication must not solve"))
    record = campaign._run_record(
        output=tmp_path,
        case_id=case.case_id,
        case=case,
        condition="baseline",
        execution={"execution_id": "aggregation-run"},
        versions=VERSIONS,
    )
    assert record["deduplicated_existing_bundle"] is True
    assert record["aggregation_execution_id"] == "aggregation-run"
    assert record["producer_execution_id"] == "original-producer"
    assert record["producer_execution_id"] != record["aggregation_execution_id"]
    assert record["producer_solver_log"] == str(root / "solver.log")
    assert record["producer_run_metadata_log"] == str(root / "run-metadata.log")
    assert record["producer_execution_history"] == str(tmp_path / "execution-history" / "original-producer.json")


def test_failed_family_is_unevaluated_and_makes_campaign_exit_nonzero() -> None:
    records = [
        {"condition": "baseline", "classification": "rejected"},
        {"condition": "pml_low", "classification": "failed"},
    ]
    classification = campaign._candidate_classification(
        records,
        comparisons={},
        lineage={"drift_accepted": False},
        partial=False,
    )
    candidates = [{"classification": classification, "records": records}]
    assert classification == "unevaluated_due_to_failures"
    assert campaign._campaign_exit_code(candidates) != 0


@pytest.mark.parametrize("case_selected,condition_selected", [(True, False), (False, True), (True, True)])
def test_any_scoped_execution_has_partial_nonconclusion_semantics(
    case_selected: bool, condition_selected: bool
) -> None:
    assert campaign._is_partial_execution(case_selected=case_selected, condition_selected=condition_selected) is True
    assert campaign._candidate_classification(
        [{"condition": "baseline", "classification": "rejected"}],
        comparisons={},
        lineage={"drift_accepted": True},
        partial=True,
    ) == "partial_execution_not_a_sensitivity_conclusion"


def test_absolute_and_delta_plot_series_cover_all_applicable_metrics(tmp_path: Path) -> None:
    records = [
        {
            "condition": "baseline",
            "aggregation_execution_id": "plot-run",
            "configured_decay_by": 0.001,
            "metrics": {"total_transmission": 0.8, "power_balance_residual": -0.01, "mode_purity": 0.96, "field_decay_ratio": 0.0005},
            "forward_modal_imbalance": 0.01,
            "forward_split_ratios": {"upper": 0.50, "lower": 0.50},
        },
        {
            "condition": "pml_low",
            "aggregation_execution_id": "plot-run",
            "configured_decay_by": 0.001,
            "metrics": {"total_transmission": 0.81, "power_balance_residual": 0.01, "mode_purity": 0.95, "field_decay_ratio": 0.0006},
            "forward_modal_imbalance": 0.02,
            "forward_split_ratios": {"upper": 0.51, "lower": 0.49},
            "comparison": {
                "deltas": {
                    "total_transmission": 0.01,
                    "power_balance_residual": 0.02,
                    "mode_purity": 0.01,
                    "forward_modal_imbalance": 0.01,
                    "forward_split_ratio.upper": 0.01,
                    "forward_split_ratio.lower": 0.01,
                }
            },
        },
    ]
    absolute = campaign._absolute_plot_series(records)
    delta = campaign._delta_plot_series(records)
    assert set(absolute) == {
        "total_transmission",
        "signed_power_residual",
        "desired_mode_purity",
        "observed_decay",
        "configured_decay",
        "forward_modal_imbalance",
        "forward_split_ratio.upper",
        "forward_split_ratio.lower",
    }
    assert set(delta) == {
        "delta.total_transmission",
        "delta.power_balance_residual",
        "delta.mode_purity",
        "delta.forward_modal_imbalance",
        "delta.forward_split_ratio.upper",
        "delta.forward_split_ratio.lower",
    }
    outputs = campaign._write_plot(tmp_path, "wp08-symmetric-y-candidate", records)
    assert len(outputs) == 2
    assert len({path.name for path in outputs}) == 2
    assert all("plot-run" in path.name and path.is_file() for path in outputs)


def test_purity_plot_marks_accepted_band_upper_cap_and_unusable_points() -> None:
    figure, axis = campaign.plt.subplots()
    campaign._decorate_purity_axis(
        axis,
        ["baseline", "pml_low", "pml_high"],
        [1.03, 0.98, -0.01],
        [False, True, False],
    )
    labels = axis.get_legend_handles_labels()[1]
    assert "accepted purity [0.95, 1.0]" in labels
    assert "purity upper cap 1.0" in labels
    assert "unusable purity (<0 or >1)" in labels
    unusable = next(
        collection
        for collection in axis.collections
        if collection.get_label() == "unusable purity (<0 or >1)"
    )
    assert unusable.get_offsets().tolist() == [[0.0, 1.03], [2.0, -0.01]]
    campaign.plt.close(figure)


def test_prior_lineage_uses_strict_validation_and_fails_closed_for_legacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _baseline_case()
    for resolution, transmission in ((10, 0.78), (14, 0.79), (18, 0.80)):
        _write_valid_bundle(tmp_path, case, resolution=resolution, execution_id=f"producer-{resolution}", transmission=transmission)
    monkeypatch.setitem(campaign.PRIOR_ROOTS, case.case_id, str(tmp_path))
    valid = campaign._prior_lineage(case.case_id, case)
    assert [item["status"] for item in valid["records"]] == ["validated_exact_lineage"] * 3
    assert valid["drift_accepted"] is True

    (tmp_path / "execution-history" / "producer-14.json").unlink()
    legacy = campaign._prior_lineage(case.case_id, case)
    assert legacy["drift_accepted"] is False
    rejected = next(item for item in legacy["records"] if item["resolution"] == 14)
    assert rejected["status"] == "unverified_exact_lineage"
    assert rejected["missing_dimensions"] == ["execution_history"]
    assert None not in rejected["missing_dimensions"]


def _write_comparison_fixture(root: Path) -> None:
    for relative in campaign.WINDOWS_COMPARISON_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"evidence for {relative}\n", encoding="utf-8")


def test_comparison_transcript_executes_find_and_sha256_with_source_files(
    tmp_path: Path,
) -> None:
    mounted = tmp_path / "mounted tree"
    project = tmp_path / "project"
    output = tmp_path / "output"
    output.mkdir()
    _write_comparison_fixture(mounted)
    local_sources = [
        Path("docs/literature/benchmark-data/benchmarks.json"),
        Path("docs/literature/waveguide-benchmark-matrix.md"),
    ]
    for relative in local_sources:
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"local evidence for {relative}\n", encoding="utf-8")
    comparison_path, transcript_path = campaign._comparison_evidence(
        output,
        "comparison-run",
        mounted=mounted,
        project_root=project,
    )
    comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    transcript = transcript_path.read_text(encoding="utf-8")
    assert comparison["execution_id"] == "comparison-run"
    assert "execution_id=comparison-run" in transcript
    assert [entry["tool"] for entry in comparison["commands"]] == ["find", "sha256sum"]
    assert all(entry["exit_code"] == 0 and entry["stdout"].strip() for entry in comparison["commands"])
    assert "command=find " in transcript and "command=sha256sum " in transcript
    assert "stdout:\n" in transcript and "stderr:\n" in transcript and "exit_code=0" in transcript
    names = {Path(item["path"]).name for item in comparison["files"]}
    assert {"run_1b.py", "run_1c.py", "run_1d.py", "run_2a.py"} <= names
    assert {"1b_results.json", "1c_results.json", "1d_results.json", "2a_results.json"} <= names
    roles = [item["role"] for item in comparison["files"]]
    assert roles.count("mounted_source") == 4
    assert roles.count("mounted_baseline") == 4
    assert roles.count("mounted_result") == 4
    assert roles.count("wp05_source") == 2
    assert all(len(item["sha256"]) == 64 for item in comparison["files"])


def test_complete_campaign_summary_comparison_transcript_and_manifest_share_execution_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_comparison(output: Path, execution_id: str):
        comparison = output / f"comparison-inputs-{execution_id}.json"
        transcript = output / f"comparison-audit-{execution_id}.txt"
        _write_json(comparison, {"execution_id": execution_id, "commands": [{"stdout": "found evidence"}]})
        transcript.write_text(f"execution_id={execution_id}\nstdout:\nfound evidence\n", encoding="utf-8")
        return comparison, transcript

    def fake_record(*, output, case_id, case, condition, execution, versions):
        item = campaign._record_header(case, condition, str(execution["execution_id"]))
        item.update(
            classification="rejected",
            metrics={"total_transmission": 0.8, "power_balance_residual": 0.1, "mode_purity": 0.9, "field_decay_ratio": 0.0005},
            forward_modal_imbalance=None,
            forward_split_ratios={},
        )
        return item

    def fake_geometry(output: Path, execution_id: str, case, condition: str):
        path = output / f"geometry-{case.case_id}-{condition}-{execution_id}.png"
        path.write_bytes(b"geometry")
        return {"condition": condition, "plot": str(path)}

    def fake_plots(output: Path, case_id: str, records):
        paths = [
            output / f"sensitivity-metrics-{case_id}-{records[0]['aggregation_execution_id']}.png",
            output / f"sensitivity-deltas-{case_id}-{records[0]['aggregation_execution_id']}.png",
        ]
        for path in paths:
            path.write_bytes(b"plot")
        return paths

    monkeypatch.setattr(campaign.sys, "argv", ["run_wp08_sensitivity_campaign.py", "--output", str(tmp_path)])
    monkeypatch.setattr(campaign, "solver_versions", lambda: VERSIONS)
    monkeypatch.setattr(campaign, "producer_identity", lambda **_: SOURCE)
    monkeypatch.setattr(campaign, "_comparison_evidence", fake_comparison)
    monkeypatch.setattr(campaign, "_run_record", fake_record)
    monkeypatch.setattr(campaign, "_geometry_audit", fake_geometry)
    monkeypatch.setattr(campaign, "_write_plot", fake_plots)
    monkeypatch.setattr(
        campaign,
        "_prior_lineage",
        lambda *_: {"records": [], "r14_to_r18_drift": None, "drift_accepted": False},
    )
    assert campaign.main() == 0

    summary_path = next(tmp_path.glob("campaign-summary-*.json"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    execution_id = summary["execution"]["execution_id"]
    comparison = json.loads(Path(summary["comparison_input_path"]).read_text(encoding="utf-8"))
    transcript = Path(summary["comparison_transcript_path"]).read_text(encoding="utf-8")
    manifest = json.loads(Path(summary["campaign_manifest_path"]).read_text(encoding="utf-8"))
    records = [record for candidate in summary["candidates"] for record in candidate["records"]]
    assert comparison["execution_id"] == manifest["execution_id"] == execution_id
    assert transcript.startswith(f"execution_id={execution_id}\n")
    assert len(records) == 40
    assert all(record["aggregation_execution_id"] == execution_id for record in records)
    covered = {item["path"] for item in manifest["files"]}
    assert summary_path.name in covered
    assert Path(summary["comparison_input_path"]).name in covered
    assert Path(summary["comparison_transcript_path"]).name in covered


def test_campaign_manifest_covers_current_execution_artifacts(tmp_path: Path) -> None:
    execution_id = "manifest-run"
    required = {
        f"variant-inputs-{execution_id}.json",
        f"campaign-summary-{execution_id}.json",
        f"campaign-summary-{execution_id}.csv",
        f"comparison-inputs-{execution_id}.json",
        f"comparison-audit-{execution_id}.txt",
        f"sensitivity-metrics-case-{execution_id}.png",
        f"sensitivity-deltas-case-{execution_id}.png",
        f"geometry-case-baseline-{execution_id}.png",
    }
    for name in required:
        (tmp_path / name).write_text(name, encoding="utf-8")
    manifest_path = campaign._campaign_manifest(tmp_path, execution_id)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    covered = {item["path"] for item in manifest["files"]}
    assert manifest["execution_id"] == execution_id
    assert required <= covered
    assert all(item["bytes"] > 0 and len(item["sha256"]) == 64 for item in manifest["files"])
