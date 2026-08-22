from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from scripts.assemble_wp08d_directional_coupler_report import assemble_wp08d, write_outputs


PRODUCER = "b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9"
ANCESTOR = "b087b60d25f7b03df32a5f01bf76b634d4147372"
FINALIST = "5987986e97f888a1368724066b3ff744bb82e315ff9a1cc74b39916f30a590df"


def _fingerprint(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _source_identity() -> dict[str, object]:
    relative = "scripts/run_wp08d_directional_coupler.py"
    source = subprocess.run(
        ["git", "show", f"{PRODUCER}:{relative}"],
        check=True,
        capture_output=True,
    ).stdout
    files = {relative: hashlib.sha256(source).hexdigest()}
    return {
        "producer_schema_version": 2,
        "git_commit": PRODUCER,
        "git_clean": True,
        "solver_source_files": files,
        "solver_source_digest": _fingerprint(files),
    }


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _manifest(directory: Path, *, stage: str | None = None, source: dict[str, object] | None = None) -> None:
    files = []
    for path in sorted(directory.iterdir()):
        if path.name in {"manifest.json", "campaign-manifest.json"} or not path.is_file():
            continue
        files.append({
            "path": path.name,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    record: dict[str, object] = {"schema_version": 3 if stage is None else 1, "files": files}
    if stage is not None:
        record.update(stage=stage, source_identity=source, source_identity_sha256=_fingerprint(source))
    _write_json(directory / ("manifest.json" if stage is None else "campaign-manifest.json"), record)


def _ledger(port: str, flux: float) -> dict[str, object]:
    return {
        "port_name": port,
        "configured_bands": [1],
        "desired_band": 1,
        "band_records": [{
            "band_index": 1,
            "classification": "propagating",
            "forward_power": flux * 0.99,
            "backward_power": flux * 0.001,
        }],
        "forward_modal_total": flux * 0.99,
        "backward_modal_total": flux * 0.001,
        "desired_forward_modal_power": flux * 0.99,
        "signed_monitor_flux": flux,
        "modal_net_flux": flux * 0.989,
        "modal_coverage_fraction": 0.989,
        "unrepresented_signed_monitor_flux": flux * 0.011,
        "purity": 1.0,
        # Deliberately false: assembly must derive validity from operands.
        "purity_usable": False,
        "purity_accepted": False,
        "search_complete": False,
        "coverage_consistent": False,
    }


def _metrics(*, bar: float = 49.0, cross: float = 49.0) -> dict[str, object]:
    fluxes = {
        "active_left": 1.0,
        "passive_left": 1.0,
        "bar_right": bar,
        "cross_right": cross,
    }
    return {
        "incident_flux_power": 100.0,
        "physical_port_fluxes": fluxes,
        "output_modal_ledgers": {
            "bar_right": _ledger("bar_right", bar),
            "cross_right": _ledger("cross_right", cross),
        },
        "left_port_modal_diagnostics": {
            "active_left": {"invalidity_reasons": ["diagnostic incomplete"]},
            "passive_left": {"invalidity_reasons": ["diagnostic incomplete"]},
        },
        "reference_equivalence_audit": {
            "reference_port_names": ["active_left", "passive_left"],
            "device_access_port_names": ["active_left", "passive_left"],
            "reference_cross_sections": [
                {"port_name": "active_left", "width_um": 0.66, "transverse_center_um": -2.53, "core_epsilon": 4.0},
                {"port_name": "passive_left", "width_um": 0.66, "transverse_center_um": 2.53, "core_epsilon": 4.0},
            ],
            "device_input_cross_sections": [
                {"port_name": "active_left", "width_um": 0.66, "transverse_center_um": -2.53, "core_epsilon": 4.0},
                {"port_name": "passive_left", "width_um": 0.66, "transverse_center_um": 2.53, "core_epsilon": 4.0},
            ],
            "reference_material_context": {"core_epsilon": 4.0, "cladding_epsilon": 2.0736},
            "device_material_context": {"core_epsilon": 4.0, "cladding_epsilon": 2.0736},
            "reference_source_plane_um": [-26.0, -2.53],
            "device_source_plane_um": [-26.0, -2.53],
            "reference_monitor_planes_um": {"active_left": [-25.5, -2.53], "passive_left": [-25.5, 2.53]},
            "device_monitor_planes_um": {"active_left": [-25.5, -2.53], "passive_left": [-25.5, 2.53]},
            "reference_boundaries": {"pml_um": 1.0, "padding_um": 1.5},
            "device_boundaries": {"pml_um": 1.0, "padding_um": 1.5},
            "reference_cell_size_um": [60.0, 12.0],
            "device_cell_size_um": [60.0, 12.0],
            "passive_reference_excitation_ratios": {"passive_left": 0.001},
            "accepted": False,
        },
        "field_decay_ratio": 0.0005,
        # Deliberately bogus upstream values.
        "accepted": False,
        "power_balance_residual": 999.0,
        "forward_output_imbalance": 999.0,
        "power_overshoot": 999.0,
    }


def _bundle(root: Path, name: str, source: dict[str, object], *, stage: str, condition: str, candidate: str, resolution: int, factors: dict[str, float], metrics: dict[str, object] | None = None) -> tuple[Path, dict[str, object]]:
    directory = root / "wp08d-directional-coupler" / name
    result = {
        "case_id": "wp08d-directional-coupler",
        "resolution": resolution,
        "metrics": metrics or _metrics(),
        "source_identity": source,
        "solver_versions": {"meep": "1.31.0", "python": "3.11"},
        "stage": stage,
        "condition": condition,
        "candidate_fingerprint": candidate,
    }
    _write_json(directory / "result.json", result)
    _write_json(directory / "input.json", {"factors": factors, "solver": {"resolution": resolution}})
    for filename in ("fields.npz", "permittivity.png", "field_ez_magnitude.png", "solver.log", "run-metadata.log"):
        (directory / filename).write_bytes(filename.encode("utf-8"))
    _manifest(directory)
    return directory, result


def _record(root: Path, source: dict[str, object], *, stage: str, condition: str, factors: dict[str, float], resolution: int, metrics: dict[str, object] | None = None, candidate: str | None = None) -> dict[str, object]:
    name = hashlib.sha256(f"{stage}:{condition}:{resolution}".encode()).hexdigest()
    candidate = candidate or hashlib.sha256(condition.encode()).hexdigest()
    directory, _ = _bundle(root, name, source, stage=stage, condition=condition, candidate=candidate, resolution=resolution, factors=factors, metrics=metrics)
    return {
        "stage": stage,
        "condition": condition,
        "factors": factors,
        "resolution": resolution,
        "candidate_fingerprint": candidate,
        "result_fingerprint": name,
        "result_path": str(directory),
        "source_identity": source,
    }


def _round1_factors() -> list[dict[str, float]]:
    return [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.2, 0.4, 0.6)
        for length in (2.0, 4.0, 6.0, 8.0, 10.0)
    ]


def _round2_factors() -> list[dict[str, float]]:
    result = [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.3, 0.4, 0.5)
        for length in (8.5, 9.0, 9.5)
    ]
    for transition in (14.0, 16.0):
        result.extend(
            {"gap_um": gap, "coupling_length_um": length, "transition_length_um": transition}
            for gap, length in ((0.4, 9.0), (0.3, 9.0), (0.5, 9.0), (0.4, 8.5), (0.4, 9.5))
        )
    return result


def _stage(root: Path, source: dict[str, object], name: str, summary: dict[str, object], predecessor: Path | None = None) -> Path:
    directory = root / name / hashlib.sha256(name.encode()).hexdigest()[:20]
    wrapper = {
        "schema_version": 1,
        "stage": name,
        "classification": summary["classification"],
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "summary": summary,
    }
    if predecessor is not None:
        predecessor_path = predecessor / "summary.json"
        wrapper["predecessor_summary"] = {
            "stage": json.loads(predecessor_path.read_text(encoding="utf-8"))["stage"],
            "path": str(predecessor_path),
            "sha256": hashlib.sha256(predecessor_path.read_bytes()).hexdigest(),
        }
    _write_json(directory / "summary.json", wrapper)
    _manifest(directory, stage=name, source=source)
    return directory


def evidence_fixture(tmp_path: Path, *, qualifying: bool = True) -> Path:
    root = tmp_path / "recovery-lineage-v6"
    source = _source_identity()
    prior_root = tmp_path / "preserved-earlier"
    prior_root.mkdir()
    prior_file = prior_root / "evidence.json"
    prior_file.write_text("{}\n", encoding="utf-8")
    roots = [{"name": "earlier", "path": str(prior_root)}]
    files = [{"root": "earlier", "path": "evidence.json", "bytes": prior_file.stat().st_size, "sha256": hashlib.sha256(prior_file.read_bytes()).hexdigest()}]
    preflight = root / "preflight" / hashlib.sha256(b"preflight").hexdigest()[:20]
    _write_json(preflight / "focused-tests.raw.log", {"passed": 278})
    _write_json(preflight / "focused-test-record.json", {
        "exit_code": 0,
        "outcome": {"passed": 278, "failed": 0, "errors": 0, "warnings": 0},
        "source_identity": source,
    })
    _write_json(preflight / "prior-evidence-inventory.json", {
        "schema_version": 1,
        "roots": roots,
        "files": files,
        "aggregate_sha256": _fingerprint({"roots": roots, "files": files}),
    })
    preflight_summary = {
        "classification": "preflight_ready",
        "solver_invocation_count": 0,
        "geometry_audit": {"guide_width_um": 0.66, "height_modelled": False, "minimum_sampled_radius_um": 12.1, "maximum_join_error_um": 0.0},
        "reference_audit": deepcopy(_metrics()["reference_equivalence_audit"]),
        "focused_test_log": {"path": "focused-tests.raw.log"},
        "focused_test_record": {"path": "focused-test-record.json"},
        "prior_evidence_inventory": {"path": "prior-evidence-inventory.json"},
    }
    wrapper = {"schema_version": 1, "stage": "preflight", "classification": "preflight_ready", "source_identity": source, "source_identity_sha256": _fingerprint(source), "summary": preflight_summary}
    _write_json(preflight / "summary.json", wrapper)
    _manifest(preflight, stage="preflight", source=source)

    round1 = [
        _record(root, source, stage="screen-round1", condition=f"r1-{index}", factors=factors, resolution=10, metrics=_metrics(bar=54.0, cross=44.0))
        for index, factors in enumerate(_round1_factors())
    ]
    round1_stage = _stage(root, source, "screen-round1", {"classification": "completed", "round": "round1", "solver_invocation_count": 15, "records": round1, "unresolved_factor_keys": []}, preflight)

    round2 = [
        _record(root, source, stage="screen-round2", condition=f"r2-{index}", factors=factors, resolution=10, metrics=_metrics() if factors == {"gap_um": 0.4, "coupling_length_um": 8.5, "transition_length_um": 14.0} else _metrics(bar=49.5, cross=48.5), candidate=FINALIST if factors == {"gap_um": 0.4, "coupling_length_um": 8.5, "transition_length_um": 14.0} else None)
        for index, factors in enumerate(_round2_factors())
    ]
    finalist = next(item for item in round2 if item["candidate_fingerprint"] == FINALIST)
    round2_stage = _stage(root, source, "screen-round2", {
        "classification": "screening_candidate_selected",
        "round": "round2",
        "solver_invocation_count": 19,
        "records": round2,
        "unresolved_factor_keys": [],
        "crossing_basin": {"factors": {"gap_um": 0.4, "coupling_length_um": 8.0}, "interpolated_crossing_length_um": 9.087797224145802},
        "finalist": finalist,
        "finalist_selection": {"finalist": finalist},
    }, round1_stage)

    convergence = []
    for resolution in (10, 14, 18):
        metrics = _metrics()
        if not qualifying and resolution in (14, 18):
            metrics = _metrics(bar=54.0 if resolution == 14 else 55.0, cross=44.0 if resolution == 14 else 43.0)
        convergence.append(_record(root, source, stage="convergence", condition=f"convergence-r{resolution}", factors=finalist["factors"], resolution=resolution, metrics=metrics, candidate=FINALIST))
    convergence_stage = _stage(root, source, "convergence", {
        "classification": "completed" if qualifying else "rejected_convergence",
        "screening_finalist_fingerprint": FINALIST,
        "records": convergence,
        "r14_to_r18_transmission_drift": 999.0,
        "failures": [] if qualifying else ["upstream text is not authoritative"],
    }, round2_stage)

    sensitivities = []
    if qualifying:
        for index, (factor, parent, variant) in enumerate((("pml_um", 1.0, 0.75), ("pml_um", 1.0, 1.25), ("padding_um", 1.5, 1.25), ("padding_um", 1.5, 1.75), ("monitor_displacement_um", 0.0, 0.25), ("monitor_displacement_um", 0.0, -0.25))):
            item = _record(root, source, stage="sensitivity", condition=f"sensitivity-{index}", factors=finalist["factors"], resolution=18, candidate=FINALIST)
            item.update(factor=factor, parent_value=parent, variant_value=variant, parent_candidate_fingerprint=FINALIST)
            sensitivities.append(item)
    _stage(root, source, "sensitivity", {
        "classification": "completed" if qualifying else "not_run_parent_rejected",
        "records": sensitivities,
        "parent_failures": [] if qualifying else ["right-output imbalance exceeds 0.02"],
    }, convergence_stage)
    return root


def _rewrite_stage(root: Path, stage: str, mutate) -> None:
    directory = next((root / stage).iterdir())
    path = directory / "summary.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    mutate(record)
    _write_json(path, record)
    _manifest(directory, stage=stage, source=record["source_identity"])
    order = ["preflight", "screen-round1", "screen-round2", "convergence", "sensitivity"]
    previous_path = path
    for child_stage in order[order.index(stage) + 1:]:
        child_path = next((root / child_stage).glob("*/summary.json"))
        child = json.loads(child_path.read_text(encoding="utf-8"))
        link = child.get("predecessor_summary")
        if not isinstance(link, dict) or link.get("path") != str(previous_path):
            break
        link["sha256"] = hashlib.sha256(previous_path.read_bytes()).hexdigest()
        _write_json(child_path, child)
        _manifest(child_path.parent, stage=child_stage, source=child["source_identity"])
        previous_path = child_path


def _rewrite_bundle(record: dict[str, object], mutate) -> None:
    directory = Path(str(record["result_path"]))
    path = directory / "result.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    mutate(result)
    _write_json(path, result)
    _manifest(directory)


def _stage_record(root: Path, stage: str, index: int = 0) -> dict[str, object]:
    path = next((root / stage).glob("*/summary.json"))
    return json.loads(path.read_text(encoding="utf-8"))["summary"]["records"][index]


def test_assembler_recomputes_qualification_without_trusting_booleans(tmp_path: Path) -> None:
    report = assemble_wp08d(evidence_fixture(tmp_path))
    assert report["qualified"] is True
    assert report["classification"] == "qualified"
    assert report["screening"]["round1_solver_invocations"] == 15
    assert report["screening"]["round2_solver_invocations"] == 19
    assert report["left_port_modal_diagnostics_complete"] is False


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda source: source.update(git_clean=False), "clean source"),
        (lambda source: source.update(git_commit="0" * 40), "requested ancestor"),
        (lambda source: source.update(solver_source_digest="0" * 64), "source digest"),
    ],
)
def test_assembler_rejects_invalid_source_identity(tmp_path: Path, mutation, message: str) -> None:
    root = evidence_fixture(tmp_path)
    for path in root.glob("*/*/summary.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        mutation(record["source_identity"])
        record["source_identity_sha256"] = _fingerprint(record["source_identity"])
        _write_json(path, record)
        _manifest(path.parent, stage=record["stage"], source=record["source_identity"])
    with pytest.raises(ValueError, match=message):
        assemble_wp08d(root)


def test_assembler_rejects_missing_round1_point(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round1", lambda record: record["summary"]["records"].pop())
    with pytest.raises(ValueError, match="exact 15-point Round 1"):
        assemble_wp08d(root)


def test_assembler_rejects_more_than_two_screening_rounds(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    (root / "screen-round3" / "unexpected").mkdir(parents=True)
    with pytest.raises(ValueError, match="exactly two screening rounds"):
        assemble_wp08d(root)


def test_assembler_rejects_round2_above_invocation_cap(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda record: record["summary"].update(solver_invocation_count=26))
    with pytest.raises(ValueError, match="25 additional R10"):
        assemble_wp08d(root)


def test_assembler_rejects_unapproved_round2_factor(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda record: record["summary"]["records"][0]["factors"].update(gap_um=0.2))
    with pytest.raises(ValueError, match="approved Round 2 design"):
        assemble_wp08d(root)


def test_assembler_rejects_multiple_summary_finalists(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda record: record["summary"].update(finalists=[record["summary"]["finalist"], record["summary"]["records"][0]]))
    with pytest.raises(ValueError, match="exactly one finalist"):
        assemble_wp08d(root)


@pytest.mark.parametrize(("mutation", "message"), [
    (lambda result: result["metrics"]["physical_port_fluxes"].pop("passive_left"), "four signed physical ports"),
    (lambda result: result["metrics"]["output_modal_ledgers"]["bar_right"]["band_records"].clear(), "right modal coverage"),
])
def test_assembler_rejects_raw_four_port_or_modal_gate_failure(tmp_path: Path, mutation, message: str) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(_stage_record(root, "convergence"), mutation)
    with pytest.raises(ValueError, match=message):
        assemble_wp08d(root)


def test_assembler_reports_raw_overshoot_as_numerical_rejection(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(_stage_record(root, "convergence"), lambda result: result.update(metrics=_metrics(bar=51.0, cross=49.0)))
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"].update(classification="not_run_parent_rejected", records=[], parent_failures=["outgoing power overshoot"]))
    report = assemble_wp08d(root)
    assert report["qualified"] is False
    assert "R10: outgoing power overshoot" in report["rejection_reasons"]


def test_assembler_rejects_missing_official_grid(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "convergence", lambda record: record["summary"]["records"].pop())
    with pytest.raises(ValueError, match="exact R10/R14/R18"):
        assemble_wp08d(root)


def test_assembler_rejects_transmission_drift_above_limit(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(_stage_record(root, "convergence", 1), lambda result: result.update(metrics=_metrics(bar=48.5, cross=48.5)))
    record = _stage_record(root, "convergence", 2)
    def r18_metrics(result):
        metrics = _metrics(bar=50.0, cross=50.0)
        metrics["physical_port_fluxes"].update(active_left=0.0, passive_left=0.0)
        result.update(metrics=metrics)
    _rewrite_bundle(record, r18_metrics)
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"].update(classification="not_run_parent_rejected", records=[], parent_failures=["R14-to-R18 forward-transmission drift exceeds 0.02"]))
    report = assemble_wp08d(root)
    assert "R14-to-R18 forward-transmission drift exceeds 0.02" in report["rejection_reasons"]


def test_assembler_rejects_sensitivity_without_accepted_convergence(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path, qualifying=False)
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"].update(classification="completed", records=[{"unexpected": True}]))
    with pytest.raises(ValueError, match="sensitivity requires accepted convergence"):
        assemble_wp08d(root)


def test_assembler_rejects_missing_required_sensitivity(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"]["records"].pop())
    with pytest.raises(ValueError, match="exact six sensitivity"):
        assemble_wp08d(root)


def test_assembler_rejects_sensitivity_delta_above_limit(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = _stage_record(root, "sensitivity")
    _rewrite_bundle(record, lambda result: result.update(metrics=_metrics(bar=46.0, cross=46.0)))
    with pytest.raises(ValueError, match="sensitivity change exceeds 0.02"):
        assemble_wp08d(root)


def test_assembler_rejects_manifest_hash_mismatch(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    path = Path(str(_stage_record(root, "convergence")["result_path"])) / "result.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest hash mismatch"):
        assemble_wp08d(root)


def test_assembler_rejects_predecessor_summary_hash_mismatch(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda record: record["predecessor_summary"].update(sha256="0" * 64))
    with pytest.raises(ValueError, match="predecessor summary hash mismatch"):
        assemble_wp08d(root)


def test_assembler_rejects_incomplete_raw_artifact_bundle(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    (directory / "solver.log").unlink()
    _manifest(directory)
    with pytest.raises(ValueError, match="complete raw artifact bundle"):
        assemble_wp08d(root)


def test_assembler_reports_operand_derived_right_purity_failure(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = _stage_record(root, "convergence")
    def lower_purity(result):
        metrics = _metrics()
        ledger = metrics["output_modal_ledgers"]["bar_right"]
        ledger.update(
            configured_bands=[1, 2],
            band_records=[
                {"band_index": 1, "classification": "propagating", "forward_power": 45.0, "backward_power": 0.0},
                {"band_index": 2, "classification": "propagating", "forward_power": 4.0, "backward_power": 0.0},
            ],
            forward_modal_total=49.0,
            backward_modal_total=0.0,
            desired_forward_modal_power=45.0,
            signed_monitor_flux=49.0,
            modal_net_flux=49.0,
            modal_coverage_fraction=1.0,
            unrepresented_signed_monitor_flux=0.0,
            purity=45.0 / 49.0,
        )
        result.update(metrics=metrics)
    _rewrite_bundle(record, lower_purity)
    _rewrite_stage(root, "sensitivity", lambda item: item["summary"].update(classification="not_run_parent_rejected", records=[], parent_failures=["right-output purity below 0.95"]))
    report = assemble_wp08d(root)
    assert "R10: right-output purity below 0.95" in report["rejection_reasons"]


def test_assembler_accepts_honest_convergence_rejection_and_zero_call_sensitivity(tmp_path: Path) -> None:
    report = assemble_wp08d(evidence_fixture(tmp_path, qualifying=False))
    assert report["qualified"] is False
    assert report["classification"] == "rejected_convergence"
    assert report["rejection_reasons"] == [
        "R14: right-output imbalance exceeds 0.02",
        "R18: right-output imbalance exceeds 0.02",
    ]
    assert report["convergence"]["r14_to_r18_forward_transmission_drift"] == 0.0
    assert report["sensitivity"]["classification"] == "not_run_parent_rejected"
    assert report["sensitivity"]["solver_invocation_count"] == 0


def test_report_csv_inventories_use_lf_line_endings(tmp_path: Path) -> None:
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    report = assemble_wp08d(evidence_fixture(evidence_root, qualifying=False))
    output = tmp_path / "assembled"
    write_outputs(report, output, tmp_path / "report.md")

    for name in ("result-inventory.csv", "plot-inventory.csv"):
        contents = (output / name).read_bytes()
        assert b"\r\n" not in contents
        assert contents.endswith(b"\n")
