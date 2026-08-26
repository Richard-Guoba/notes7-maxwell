from __future__ import annotations

import ast
from copy import deepcopy
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest
from PIL import Image

from experiments.maxwell_device.case import DeviceCase
from scripts.assemble_wp08d_directional_coupler_report import assemble_wp08d, write_outputs


PRODUCER = "b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9"
ANCESTOR = "b087b60d25f7b03df32a5f01bf76b634d4147372"


def _fingerprint(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _source_identity() -> dict[str, object]:
    artifacts = subprocess.run(
        ["git", "show", f"{PRODUCER}:notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    tree = ast.parse(artifacts)
    assignment = next(
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "SOLVER_SOURCE_FILES" for target in node.targets)
    )
    relative_paths = ast.literal_eval(assignment.value)
    files = {}
    for relative in relative_paths:
        source = subprocess.run(
            ["git", "show", f"{PRODUCER}:{relative}"],
            check=True,
            capture_output=True,
        ).stdout
        files[relative] = hashlib.sha256(source).hexdigest()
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


def _execution(
    root: Path,
    source: dict[str, object],
    stage: str,
    *,
    condition: str | None = None,
    candidate: str | None = None,
    resolution: int | None = None,
    nonce: str = "",
) -> dict[str, object]:
    command_stage = "converge" if stage == "convergence" else stage
    argv = ["scripts/run_wp08d_directional_coupler.py", command_stage, "--output", str(root)]
    if stage == "preflight":
        inputs = root.parent / f"{root.name}-inputs"
        argv.extend([
            "--focused-test-record", str(inputs / "focused-test-record.json"),
            "--focused-test-log", str(inputs / "focused-tests.raw.log"),
            "--prior-evidence-inventory", str(inputs / "prior-evidence-inventory.json"),
        ])
    record: dict[str, object] = {
        "argv": argv,
        "created_ns": int(hashlib.sha256(f"{stage}:{condition}:{nonce}".encode()).hexdigest()[:12], 16),
        "cwd": "/tmp/wp08d-v6-producer",
        "interpreter": "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python3.11",
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "stage": stage,
    }
    if condition is not None:
        record.update(
            case_id="wp08d-directional-coupler",
            condition=condition,
            candidate_fingerprint=candidate,
            resolution=resolution,
        )
    execution_id = _fingerprint(record)[:20]
    history = root / "execution-history" / f"{execution_id}.json"
    record.update(execution_id=execution_id, execution_history_path=str(history))
    _write_json(history, record)
    return record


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
        summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
        execution = summary["execution"]
        history = Path(execution["execution_history_path"])
        record.update(
            execution=execution,
            aggregation_execution_id=execution["execution_id"],
            execution_history_sha256=hashlib.sha256(history.read_bytes()).hexdigest(),
        )
    else:
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        previous = json.loads((directory / "manifest.json").read_text(encoding="utf-8")) if (directory / "manifest.json").exists() else {}
        record.update(
            fingerprint=directory.name,
            source_identity=result["source_identity"],
            source_identity_sha256=_fingerprint(result["source_identity"]),
            case_id=result["case_id"],
            resolution=result["resolution"],
            stage=result.get("stage", previous.get("stage")),
            condition=result.get("condition", previous.get("condition")),
            candidate_fingerprint=result.get("candidate_fingerprint", previous.get("candidate_fingerprint")),
            study_id=result["study_id"],
            parent_case=result["parent_case"],
            execution=result["execution"],
            execution_history_sha256=result["execution_history_sha256"],
        )
    _write_json(directory / ("manifest.json" if stage is None else "campaign-manifest.json"), record)


def _ledger(port: str, flux: float) -> dict[str, object]:
    forward = flux * 0.99
    backward = flux * 0.001
    return {
        "port_name": port,
        "configured_bands": [1],
        "desired_band": 1,
        "band_classifications": {"1": "propagating"},
        "propagating_bands": [1],
        "evanescent_bands": [],
        "band_records": [{
            "band_index": 1,
            "classification": "propagating",
            "forward_amplitude": {"real": forward ** 0.5, "imag": 0.0},
            "backward_amplitude": {"real": backward ** 0.5, "imag": 0.0},
            "group_velocity": 1.0,
            "kpoint": [1.0, 0.0, 0.0],
            "dominant_kpoint": [1.0, 0.0, 0.0],
            "incoming_direction_index": 1,
            "outgoing_direction_index": 0,
            "forward_power": forward,
            "backward_power": backward,
        }],
        "forward_modal_total": flux * 0.99,
        "backward_modal_total": flux * 0.001,
        "desired_forward_modal_power": flux * 0.99,
        "signed_monitor_flux": flux,
        "modal_net_flux": flux * 0.989,
        "modal_coverage_fraction": 0.989,
        "unrepresented_signed_monitor_flux": flux * 0.011,
        "purity": 1.0,
        "legacy_forward_mode_over_signed_flux_ratio": forward / flux,
        "minimum_purity": 0.95,
        "invalidity_reasons": [],
        "purity_usable": True,
        "purity_accepted": True,
        "search_complete": True,
        "coverage_consistent": True,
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
                {"port_name": "active_left", "width_um": 0.66, "transverse_center_um": -2.53, "core_epsilon": 4.0, "geometry_type": "Block"},
                {"port_name": "passive_left", "width_um": 0.66, "transverse_center_um": 2.53, "core_epsilon": 4.0, "geometry_type": "Block"},
            ],
            "device_input_cross_sections": [
                {"port_name": "active_left", "width_um": 0.66, "transverse_center_um": -2.53, "core_epsilon": 4.0, "geometry_type": "Block"},
                {"port_name": "passive_left", "width_um": 0.66, "transverse_center_um": 2.53, "core_epsilon": 4.0, "geometry_type": "Block"},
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


def _geometry_audit(factors: dict[str, float]) -> dict[str, object]:
    return {
        "accepted": False,
        "case_id": "wp08d-directional-coupler",
        "factor_record": dict(factors),
        "guide_width_um": 0.66,
        "height_modelled": False,
        "minimum_sampled_radius_um": 12.1,
        "maximum_join_error_um": 0.0,
        "fixed_cell_accepted": False,
        "ports_accepted": False,
    }


@lru_cache(maxsize=None)
def _canonical_case(
    gap_um: float,
    coupling_length_um: float,
    transition_length_um: float,
    resolution: int,
):
    case = json.loads(
        (Path(__file__).parents[2] / "cases/device/wp08d-directional-coupler.json").read_text(
            encoding="utf-8"
        )
    )
    case["solver"]["resolution"] = resolution
    case["solver"].setdefault("monitor_displacements_um", {})
    half = coupling_length_um / 2.0
    coupled_y = (0.66 + gap_um) / 2.0
    left = -half - transition_length_um
    right = half + transition_length_um
    by_name = {item["name"]: item for item in case["geometry"]["paths"]}
    lead_samples = int(round(4.0 * (27.0 + left))) + 1
    coupling_samples = int(round(2.0 * coupling_length_um)) + 1
    by_name["active_left_lead"].update(end=[left, -2.53], samples=lead_samples)
    by_name["active_approach"].update(start=[left, -2.53], length_um=transition_length_um, offset_um=2.53 - coupled_y)
    by_name["bar_coupling"].update(start=[-half, -coupled_y], end=[half, -coupled_y], samples=coupling_samples)
    by_name["active_departure"].update(start=[half, -coupled_y], length_um=transition_length_um, offset_um=-(2.53 - coupled_y))
    by_name["bar_right_lead"].update(start=[right, -2.53], samples=lead_samples)
    by_name["passive_left_lead"].update(start=[left, 2.53], samples=lead_samples)
    by_name["passive_approach"].update(start=[left, 2.53], length_um=transition_length_um, offset_um=-(2.53 - coupled_y))
    by_name["cross_coupling"].update(start=[-half, coupled_y], end=[half, coupled_y], samples=coupling_samples)
    by_name["passive_departure"].update(start=[half, coupled_y], length_um=transition_length_um, offset_um=2.53 - coupled_y)
    by_name["cross_right_lead"].update(start=[right, 2.53], samples=lead_samples)
    for port in case["ports"]:
        path = by_name[port["path_name"]]
        fraction = (port["position_um"][0] - path["start"][0]) / (
            path["end"][0] - path["start"][0]
        )
        port["sample_index"] = round(fraction * (path["samples"] - 1))
    return DeviceCase.model_validate(case).canonical_record()


def _bundle(root: Path, name: str, source: dict[str, object], *, stage: str, condition: str, candidate: str, resolution: int, factors: dict[str, float], metrics: dict[str, object] | None = None, input_override: dict[str, object] | None = None, parent_case_override: str | None = None) -> tuple[Path, dict[str, object]]:
    case = _canonical_case(
        factors["gap_um"],
        factors["coupling_length_um"],
        factors["transition_length_um"],
        resolution,
    )
    input_record = deepcopy(input_override if input_override is not None else case)
    versions = {"meep": "1.34.0", "mpich": "4.3.2", "numpy": "2.4.6", "python": "3.11.15"}
    if stage.startswith("screen-"):
        parent_case = None
    elif stage == "convergence":
        convergence_parent = deepcopy(input_record)
        del convergence_parent["solver"]["resolution"]
        parent_case = _fingerprint({"parent_case": convergence_parent, "source_identity": source})
    elif parent_case_override is not None:
        parent_case = parent_case_override
    else:
        parent_case = _fingerprint({
            "stage": stage,
            "candidate": candidate,
            "condition": condition if stage == "sensitivity" else None,
        })
    fingerprint = _fingerprint({
        "generator_version": 2,
        "input": input_record,
        "resolution": resolution,
        "solver_versions": versions,
        "source_identity": source,
        "study_id": "wp08d-directional-coupler",
        "parent_case": parent_case,
    })
    directory = root / "wp08d-directional-coupler" / fingerprint
    execution = _execution(
        root, source, stage, condition=condition, candidate=candidate, resolution=resolution
    )
    execution_history_sha256 = hashlib.sha256(
        Path(execution["execution_history_path"]).read_bytes()
    ).hexdigest()
    actual_metrics = deepcopy(metrics if metrics is not None else _metrics())
    reference = actual_metrics["reference_equivalence_audit"]
    boundaries = input_record["boundaries"]
    reference_boundaries = {
        "pml_um": boundaries["pml_um"],
        "padding_um": boundaries["padding_um"],
    }
    offsets = input_record["solver"].get("monitor_displacements_um", {})
    left_monitors = {
        "active_left": [-25.5 + offsets.get("active_left", 0.0), -2.53],
        "passive_left": [-25.5 + offsets.get("passive_left", 0.0), 2.53],
    }
    reference.update(
        reference_boundaries=deepcopy(reference_boundaries),
        device_boundaries=deepcopy(reference_boundaries),
        reference_cell_size_um=deepcopy(boundaries["cell_size_um"]),
        device_cell_size_um=deepcopy(boundaries["cell_size_um"]),
        reference_monitor_planes_um=deepcopy(left_monitors),
        device_monitor_planes_um=deepcopy(left_monitors),
    )
    result = {
        "case_id": "wp08d-directional-coupler",
        "resolution": resolution,
        "metrics": actual_metrics,
        "runtime_seconds": 1.0,
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "solver_versions": versions,
        "study_id": "wp08d-directional-coupler",
        "parent_case": parent_case,
        "stage": stage,
        "condition": condition,
        "candidate_fingerprint": candidate,
        "geometry_audit": _geometry_audit(factors),
        "geometry": {"canonical_geometry": input_record["canonical_geometry"]},
        "execution": execution,
        "execution_history_sha256": execution_history_sha256,
    }
    _write_json(directory / "result.json", result)
    _write_json(directory / "input.json", input_record)
    boundaries = input_record["boundaries"]
    spans = [value - 2.0 * boundaries["pml_um"] for value in boundaries["cell_size_um"]]
    x = np.linspace(-spans[0] / 2.0, spans[0] / 2.0, round(spans[0] * resolution) + 2)
    y = np.linspace(-spans[1] / 2.0, spans[1] / 2.0, round(spans[1] * resolution) + 2)
    epsilon = np.full((x.size, y.size), input_record["materials"]["cladding_epsilon"])
    epsilon[x.size // 3:2 * x.size // 3, y.size // 2 - 1:y.size // 2 + 1] = input_record["materials"]["core_epsilon"]
    ez = np.exp(-((x[:, None] / 12.0) ** 2 + (y[None, :] / 2.0) ** 2)).astype(np.complex128)
    np.savez_compressed(
        directory / "fields.npz",
        x=x,
        y=y,
        epsilon=epsilon,
        ez=ez,
    )
    png_buffer = io.BytesIO()
    Image.new("RGB", (4, 3), "white").save(png_buffer, format="PNG")
    png = png_buffer.getvalue()
    (directory / "permittivity.png").write_bytes(png)
    (directory / "field_ez_magnitude.png").write_bytes(png)
    cell = input_record["boundaries"]["cell_size_um"]
    (directory / "solver.log").write_text(
        f"Computational cell is {cell[0]:g} x {cell[1]:g} x 0 with resolution "
        f"{resolution}\nrun 0 finished at t = 1 (20 timesteps)\n"
        f"Computational cell is {cell[0]:g} x {cell[1]:g} x 0 with resolution "
        f"{resolution}\nrun 0 finished at t = 2 (40 timesteps)\n"
        "MPB solved for frequency_1(1,0,0) = 0.5 after 2 iters\n"
        "Dominant planewave for band 1: (1,0,0)\n",
        encoding="utf-8",
    )
    (directory / "run-metadata.log").write_text(
        "\n".join((
            "case_id=wp08d-directional-coupler",
            "research_experiment=false",
            f"resolution={resolution}",
            "runtime_seconds=1.000000000",
            f"fingerprint={fingerprint}",
            f"execution_id={execution['execution_id']}",
            "",
        )),
        encoding="utf-8",
    )
    _manifest(directory)
    return directory, result


def _record(root: Path, source: dict[str, object], *, stage: str, condition: str, factors: dict[str, float], resolution: int, metrics: dict[str, object] | None = None, candidate: str | None = None, input_override: dict[str, object] | None = None, parent_case_override: str | None = None) -> dict[str, object]:
    if candidate is None and stage.startswith("screen-"):
        case = deepcopy(_canonical_case(
            factors["gap_um"], factors["coupling_length_um"],
            factors["transition_length_um"], resolution,
        ))
        candidate = _fingerprint({
            "stage": "wp08d-r10-screening",
            "case": case,
            "resolution": resolution,
            "factors": factors,
            "source_identity": source,
            "geometry_audit": _geometry_audit(factors),
        })
    candidate = candidate or hashlib.sha256(condition.encode()).hexdigest()
    directory, result = _bundle(root, "unused", source, stage=stage, condition=condition, candidate=candidate, resolution=resolution, factors=factors, metrics=metrics, input_override=input_override, parent_case_override=parent_case_override)
    return {
        "stage": stage,
        "condition": condition,
        "factors": factors,
        "resolution": resolution,
        "candidate_fingerprint": candidate,
        "result_fingerprint": directory.name,
        "result_path": str(directory),
        "source_identity": source,
        "producer_execution": result["execution"],
        "geometry_audit": _geometry_audit(factors),
        "fingerprint": candidate,
        "round": "round1" if stage == "screen-round1" else "round2" if stage == "screen-round2" else None,
        "failure_class": None,
        **({"run_fingerprint": _fingerprint({
            "case": deepcopy(_canonical_case(
                factors["gap_um"], factors["coupling_length_um"],
                factors["transition_length_um"], resolution,
            )),
            "source_identity": source,
        })} if stage == "convergence" else {}),
    }


def _round1_factors() -> list[dict[str, float]]:
    return [
        {"gap_um": gap, "coupling_length_um": length, "transition_length_um": 12.0}
        for gap in (0.2, 0.4, 0.6)
        for length in (2.0, 4.0, 6.0, 8.0, 10.0)
    ]


def _factor_key_for_test(factors: dict[str, float]) -> tuple[float, float, float]:
    return (
        factors["gap_um"],
        factors["coupling_length_um"],
        factors["transition_length_um"],
    )


def _candidate_audit_for_test(record: dict[str, object]) -> dict[str, object]:
    result = json.loads((Path(record["result_path"]) / "result.json").read_text())
    metrics = result["metrics"]
    incident = metrics["incident_flux_power"]
    fluxes = metrics["physical_port_fluxes"]
    normalized = {name: value / incident for name, value in fluxes.items()}
    total = sum(fluxes.values()) / incident
    forward = (fluxes["bar_right"] + fluxes["cross_right"]) / incident
    imbalance = abs(fluxes["bar_right"] - fluxes["cross_right"]) / (
        fluxes["bar_right"] + fluxes["cross_right"]
    )
    residual = 1.0 - total
    failures = []
    if abs(residual) > 0.02:
        failures.append("power residual exceeds 0.02")
    if max(0.0, total - 1.0, forward - 1.0) > 0.0:
        failures.append("outgoing power overshoot")
    if imbalance > 0.02:
        failures.append("right-output imbalance exceeds 0.02")
    factors = record["factors"]
    return {
        "accepted": not failures,
        "exclusion_reasons": failures,
        "factors": factors,
        "left_port_modal_diagnostics": metrics["left_port_modal_diagnostics"],
        "normalized_physical_port_fluxes": normalized,
        "physical_port_fluxes": fluxes,
        "physical_signed_residual": residual,
        "signed_residual": residual,
        "signed_split_error": normalized["bar_right"] - normalized["cross_right"],
        "score_operands": {
            "absolute_signed_residual": abs(residual),
            "aggregate_purity": 1.0,
            "coupling_length_um": factors["coupling_length_um"],
            "forward_transmission": forward,
            "gap_um": factors["gap_um"],
            "imbalance": imbalance,
            "minimum_right_purity": 1.0,
            "transition_length_um": factors["transition_length_um"],
        },
    }


def _candidate_score_for_test(audit: dict[str, object]) -> list[float]:
    score = audit["score_operands"]
    return [
        score["imbalance"], score["absolute_signed_residual"],
        -score["minimum_right_purity"], -score["aggregate_purity"],
        -score["forward_transmission"], score["transition_length_um"],
        score["coupling_length_um"], -score["gap_um"],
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
    summary["producer_execution"] = _execution(root, source, name, nonce="producer")
    execution = _execution(root, source, name)
    directory = root / name / str(execution["execution_id"])
    wrapper = {
        "schema_version": 1,
        "stage": name,
        "classification": summary["classification"],
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "summary": summary,
        "execution": execution,
        "aggregation_execution_id": execution["execution_id"],
        "execution_history_sha256": hashlib.sha256(
            Path(execution["execution_history_path"]).read_bytes()
        ).hexdigest(),
    }
    if predecessor is not None:
        predecessor_path = predecessor / "summary.json"
        predecessor_wrapper = json.loads(predecessor_path.read_text(encoding="utf-8"))
        predecessor_execution = predecessor_wrapper["execution"]
        history = Path(predecessor_execution["execution_history_path"])
        wrapper["predecessor_summary"] = {
            "stage": predecessor_wrapper["stage"],
            "path": str(predecessor_path),
            "sha256": hashlib.sha256(predecessor_path.read_bytes()).hexdigest(),
            "aggregation_execution_id": predecessor_execution["execution_id"],
            "history_path": str(history),
            "history_sha256": hashlib.sha256(history.read_bytes()).hexdigest(),
        }
    _write_json(directory / "summary.json", wrapper)
    _manifest(directory, stage=name, source=source)
    return directory


def evidence_fixture(tmp_path: Path, *, qualifying: bool = True) -> Path:
    root = tmp_path / "recovery-lineage-v6"
    source = _source_identity()
    layouts = (
        ("original-captured", "captured-solver-output"),
        ("original-executions", "execution-history"),
        ("original-preflight", "preflight"),
        ("original-results", "wp08d-directional-coupler"),
        ("original-round1", "screen-round1"),
        ("original-round2", "screen-round2"),
        ("recovery-v2", "recovery-native-epsilon-v2"),
        ("recovery-v3", "recovery-basin-selector-v3"),
    )
    roots = []
    files = []
    for name, relative in layouts:
        prior_root = tmp_path / relative
        prior_file = prior_root / "evidence.json"
        _write_json(prior_file, {"root": name})
        roots.append({"name": name, "path": str(prior_root)})
        files.append({"root": name, "path": "evidence.json", "bytes": prior_file.stat().st_size, "sha256": hashlib.sha256(prior_file.read_bytes()).hexdigest()})
    preflight_execution = _execution(root, source, "preflight")
    preflight = root / "preflight" / str(preflight_execution["execution_id"])
    raw_log = b"278 passed in 1.23s\n\nElapsed run time = 1.0000 s\n"
    (preflight / "focused-tests.raw.log").parent.mkdir(parents=True, exist_ok=True)
    (preflight / "focused-tests.raw.log").write_bytes(raw_log)
    focused_files = [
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
    focused_python = "/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python"
    focused_argv = [focused_python, "-m", "pytest", "-p", "no:cacheprovider", *focused_files, "-q"]
    focused_env = {
        "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MPLCONFIGDIR": "/tmp/wp08d-preflight-mpl",
    }
    _write_json(preflight / "focused-test-record.json", {
        "schema_version": 2,
        "evidence_kind": "wp08d-focused-test-result",
        "exit_code": 0,
        "outcome": {"passed": 278, "failed": 0, "errors": 0, "warnings": 0},
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "argv": focused_argv,
        "environment": focused_env,
        "working_directory": "/tmp/wp08d-v6-producer",
        "selected_test_files": focused_files,
        "raw_log": {"path": "focused-tests.raw.log", "bytes": len(raw_log), "sha256": hashlib.sha256(raw_log).hexdigest()},
    })
    _write_json(preflight / "prior-evidence-inventory.json", {
        "schema_version": 1,
        "evidence_kind": "wp08d-prior-evidence-inventory",
        "roots": roots,
        "files": files,
        "aggregate_sha256": _fingerprint({"roots": roots, "files": files}),
    })
    def evidence_meta(name: str) -> dict[str, object]:
        data = (preflight / name).read_bytes()
        return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    preflight_summary = {
        "classification": "preflight_ready",
        "solver_invocation_count": 0,
        "geometry_audit": {"guide_width_um": 0.66, "height_modelled": False, "minimum_sampled_radius_um": 12.1, "maximum_join_error_um": 0.0},
        "reference_audit": deepcopy(_metrics()["reference_equivalence_audit"]),
        "focused_test_log": evidence_meta("focused-tests.raw.log"),
        "focused_test_record": evidence_meta("focused-test-record.json"),
        "prior_evidence_inventory": evidence_meta("prior-evidence-inventory.json"),
    }
    wrapper = {
        "schema_version": 1,
        "stage": "preflight",
        "classification": "preflight_ready",
        "source_identity": source,
        "source_identity_sha256": _fingerprint(source),
        "summary": preflight_summary,
        "execution": preflight_execution,
        "aggregation_execution_id": preflight_execution["execution_id"],
        "execution_history_sha256": hashlib.sha256(
            Path(preflight_execution["execution_history_path"]).read_bytes()
        ).hexdigest(),
    }
    _write_json(preflight / "summary.json", wrapper)
    _manifest(preflight, stage="preflight", source=source)

    round1 = []
    for index, factors in enumerate(_round1_factors()):
        bar, cross = 54.0, 44.0
        if factors["gap_um"] == 0.4 and factors["coupling_length_um"] == 10.0:
            bar, cross = 44.0, 54.0
        round1.append(_record(
            root, source, stage="screen-round1", condition=f"r1-{index}",
            factors=factors, resolution=10, metrics=_metrics(bar=bar, cross=cross),
        ))
    for record in round1:
        record["candidate_audit"] = _candidate_audit_for_test(record)
    def round_summary(records, round_name):
        keys = [list(_factor_key_for_test(item["factors"])) for item in records]
        return {
            "classification": "completed",
            "round": round_name,
            "solver_invocation_count": len(records),
            "records": records,
            "invocation_ledger": [
                {
                    "condition": item["condition"],
                    "factor_key": key,
                    "invocation": index,
                    "failure_class": None,
                    "physical_result_present": True,
                }
                for index, (item, key) in enumerate(zip(records, keys), 1)
            ],
            "completed_factor_keys": sorted(keys),
            "unresolved_factor_keys": [],
            "candidate_audits": [item["candidate_audit"] for item in records],
        }
    round1_stage = _stage(root, source, "screen-round1", round_summary(round1, "round1"), preflight)

    round2 = [
        _record(root, source, stage="screen-round2", condition=f"r2-{index}", factors=factors, resolution=10, metrics=_metrics() if factors == {"gap_um": 0.4, "coupling_length_um": 8.5, "transition_length_um": 14.0} else _metrics(bar=49.5, cross=48.5))
        for index, factors in enumerate(_round2_factors())
    ]
    for record in round2:
        record["candidate_audit"] = _candidate_audit_for_test(record)
    finalist = next(item for item in round2 if item["factors"] == {"gap_um": 0.4, "coupling_length_um": 8.5, "transition_length_um": 14.0})
    finalist_fingerprint = finalist["candidate_fingerprint"]
    round2_summary = round_summary(round2, "round2")
    basin_imbalance = 10.0 / 98.0
    round2_summary.update({
        "classification": "screening_candidate_selected",
        "crossing_basin": {
            "factors": {"gap_um": 0.4, "coupling_length_um": 8.0},
            "left_factors": {"gap_um": 0.4, "coupling_length_um": 8.0, "transition_length_um": 12.0},
            "right_factors": {"gap_um": 0.4, "coupling_length_um": 10.0, "transition_length_um": 12.0},
            "interpolated_crossing_length_um": 9.0,
            "ranking_score": [basin_imbalance, 0.0, -1.0, -1.0, -0.98, 0.4, 8.0],
        },
        "finalist": finalist,
        "candidate_audits": [item["candidate_audit"] for item in round2],
        "finalist_selection": {
            "accepted": True,
            "classification": "screening_candidate_selected",
            "finalist": finalist,
            "tie_break_order": [
                "imbalance", "absolute_signed_residual", "minimum_right_purity_desc",
                "aggregate_purity_desc", "forward_transmission_desc",
                "transition_length", "coupling_length", "gap_desc",
            ],
            "tie_break_evidence": [
                {"fingerprint": item["candidate_fingerprint"], "score": _candidate_score_for_test(item["candidate_audit"])}
                for item in sorted(
                    (item for item in round2 if item["candidate_audit"]["accepted"]),
                    key=lambda item: _candidate_score_for_test(item["candidate_audit"]),
                )
            ],
            "candidate_audits": [
                {
                    "fingerprint": item["candidate_fingerprint"],
                    "factors": item["factors"],
                    "audit": item["candidate_audit"],
                }
                for item in round2
            ],
        },
    })
    round2_stage = _stage(root, source, "screen-round2", round2_summary, round1_stage)

    convergence = []
    for resolution in (10, 14, 18):
        metrics = _metrics()
        if not qualifying and resolution in (14, 18):
            metrics = _metrics(bar=54.0 if resolution == 14 else 55.0, cross=44.0 if resolution == 14 else 43.0)
        convergence.append(_record(root, source, stage="convergence", condition=f"convergence-r{resolution}", factors=finalist["factors"], resolution=resolution, metrics=metrics, candidate=finalist_fingerprint))
    convergence_cases = [deepcopy(_canonical_case(
        finalist["factors"]["gap_um"], finalist["factors"]["coupling_length_um"],
        finalist["factors"]["transition_length_um"], resolution,
    )) for resolution in (10, 14, 18)]
    convergence_parent = deepcopy(convergence_cases[0])
    del convergence_parent["solver"]["resolution"]
    convergence_parent_fingerprint = _fingerprint({"parent_case": convergence_parent, "source_identity": source})
    convergence_identity = {
        "case_id": "wp08d-directional-coupler",
        "resolutions": [10, 14, 18],
        "changed_paths": ["solver.resolution"],
        "parent_fingerprint": convergence_parent_fingerprint,
        "parent_record": convergence_parent,
        "runs": [
            {
                "resolution": resolution,
                "run_fingerprint": _fingerprint({"case": case, "source_identity": source}),
                "parent_fingerprint": convergence_parent_fingerprint,
                "source_identity": json.dumps(source, sort_keys=True, separators=(",", ":")),
            }
            for resolution, case in zip((10, 14, 18), convergence_cases)
        ],
    }
    convergence_stage = _stage(root, source, "convergence", {
        "classification": "completed" if qualifying else "rejected_convergence",
        "screening_finalist_fingerprint": finalist_fingerprint,
        "records": convergence,
        "convergence_identity": convergence_identity,
        "r14_to_r18_transmission_drift": 0.0,
        "eligible_for_sensitivity": qualifying,
        "failures": [] if qualifying else [
            "R14: right-output imbalance exceeds 0.02",
            "R18: right-output imbalance exceeds 0.02",
        ],
    }, round2_stage)

    sensitivities = []
    if qualifying:
        parent_input = deepcopy(convergence_cases[-1])
        sensitivity_parent_fingerprint = _fingerprint({"case": parent_input, "source_identity": source})
        variants = (
            ("pml_low", "pml", "pml_um", 1.0, 0.75),
            ("pml_high", "pml", "pml_um", 1.0, 1.25),
            ("padding_low", "padding", "padding_um", 1.5, 1.25),
            ("padding_high", "padding", "padding_um", 1.5, 1.75),
            ("ports_toward_0.25um", "port", "monitor_displacement_um", 0.0, 0.25),
            ("ports_away_0.25um", "port", "monitor_displacement_um", 0.0, -0.25),
        )
        delta_names = (
            "forward_transmission", "total_outgoing_power", "signed_residual",
            "active_reflection", "passive_left_return", "bar_right_normalized_power",
            "cross_right_normalized_power", "bar_right_split_fraction",
            "cross_right_split_fraction", "imbalance", "bar_right_purity",
            "cross_right_purity", "aggregate_purity",
            "bar_right_modal_coverage_fraction", "cross_right_modal_coverage_fraction",
        )
        for condition, factor, field, parent_value, variant_value in variants:
            variant_input = deepcopy(parent_input)
            if factor in {"pml", "padding"}:
                delta = variant_value - parent_value
                variant_input["boundaries"][field] = variant_value
                variant_input["boundaries"]["cell_size_um"] = [60.0 + 2.0 * delta, 12.0 + 2.0 * delta]
            else:
                offsets = {name: variant_value for name in ("active_left", "passive_left", "bar_right", "cross_right")}
                variant_input["solver"]["monitor_displacements_um"] = offsets
            changed_paths = []
            def collect(first, second, prefix=""):
                if isinstance(first, dict) and isinstance(second, dict):
                    for key in sorted(set(first) | set(second)):
                        path = f"{prefix}.{key}" if prefix else key
                        if key not in first or key not in second:
                            changed_paths.append(path)
                        else:
                            collect(first[key], second[key], path)
                elif isinstance(first, list) and isinstance(second, list):
                    for index, (left, right) in enumerate(zip(first, second)):
                        collect(left, right, f"{prefix}[{index}]")
                elif first != second:
                    changed_paths.append(prefix)
            collect(parent_input, variant_input)
            run_fingerprint = _fingerprint({"case": variant_input, "source_identity": source})
            inner = _record(
                root, source, stage="sensitivity", condition=condition,
                factors=finalist["factors"], resolution=18,
                candidate=finalist_fingerprint, input_override=variant_input,
                parent_case_override=sensitivity_parent_fingerprint,
            )
            inner["run_fingerprint"] = run_fingerprint
            lineage = {
                "unchanged_parent_case_id": "wp08d-directional-coupler",
                "parent_fingerprint": sensitivity_parent_fingerprint,
                "run_fingerprint": run_fingerprint,
                "changed_parameter": factor,
                "parent_value": parent_input["solver"].get("monitor_displacements_um", {}) if factor == "port" else parent_value,
                "variant_value": variant_input["solver"]["monitor_displacements_um"] if factor == "port" else variant_value,
                "changed_paths": changed_paths,
                "source_identity": source,
                "source_identity_unchanged": False,
            }
            sensitivities.append({
                "condition": condition,
                "factor": factor,
                "lineage": lineage,
                "result": inner,
                "comparison": {"deltas": {name: 0.0 for name in delta_names}, "failures": [], "accepted": True},
            })
    _stage(root, source, "sensitivity", {
        "classification": "qualified" if qualifying else "not_run_parent_rejected",
        "records": sensitivities,
        "parent_failures": [] if qualifying else ["right-output imbalance exceeds 0.02"],
        "solver_invocation_count": len(sensitivities),
        **({
            "physical_parent_fingerprint": sensitivity_parent_fingerprint,
            "r18_parent_run_fingerprint": convergence_identity["runs"][-1]["run_fingerprint"],
            "failures": [],
        } if qualifying else {}),
    }, convergence_stage)
    return root


def early_screening_fixture(tmp_path: Path) -> Path:
    root = evidence_fixture(tmp_path)
    round1_path = next((root / "screen-round1").glob("*/summary.json"))
    round1_records = json.loads(round1_path.read_text(encoding="utf-8"))["summary"]["records"]
    record = next(
        item for item in round1_records
        if item["factors"]["gap_um"] == 0.4 and item["factors"]["coupling_length_um"] == 10.0
    )
    _rewrite_bundle(record, lambda result: result.update(metrics=_metrics(bar=54.0, cross=44.0)))
    _refresh_round_candidate_audits(root, "screen-round1")
    def reset_summary(wrapper, values):
        producer = wrapper["summary"]["producer_execution"]
        wrapper["summary"].clear()
        wrapper["summary"].update(producer_execution=producer, **values)
    _rewrite_stage(root, "screen-round2", lambda wrapper: reset_summary(wrapper, {
        "classification": "not_run_no_valid_broad_bracket",
        "round": "round2",
        "records": [],
        "invocation_ledger": [],
        "solver_invocation_count": 0,
        "completed_factor_keys": [],
        "unresolved_factor_keys": [],
        "crossing_basin": None,
        "finalist": None,
        "finalist_selection": {"accepted": False},
    }))
    _rewrite_stage(root, "convergence", lambda wrapper: reset_summary(wrapper, {
        "classification": "not_run_screen_rejected",
        "records": [],
        "failures": ["screening does not contain one selected authenticated finalist"],
        "solver_invocation_count": 0,
    }))
    _rewrite_stage(root, "sensitivity", lambda wrapper: reset_summary(wrapper, {
        "classification": "not_run_parent_rejected",
        "records": [],
        "parent_failures": ["convergence has no verified R18 parent"],
        "solver_invocation_count": 0,
    }))
    _prune_unreferenced_campaign(root)
    return root


def completed_no_passing_round2_fixture(tmp_path: Path) -> Path:
    root = evidence_fixture(tmp_path)
    summary_path = next((root / "screen-round2").glob("*/summary.json"))
    wrapper = json.loads(summary_path.read_text(encoding="utf-8"))
    for record in wrapper["summary"]["records"]:
        _rewrite_bundle(record, lambda result: result.update(metrics=_metrics(bar=54.0, cross=44.0)))
        record["candidate_audit"] = _candidate_audit_for_test(record)
    summary = wrapper["summary"]
    summary["candidate_audits"] = [item["candidate_audit"] for item in summary["records"]]
    summary.update(classification="rejected_no_passing_candidate", finalist=None)
    summary["finalist_selection"] = {
        "accepted": False, "classification": "rejected_no_passing_candidate",
        "finalist": None, "tie_break_evidence": [],
        "candidate_audits": [
            {"fingerprint": item["candidate_fingerprint"], "factors": item["factors"], "audit": item["candidate_audit"]}
            for item in summary["records"]
        ],
    }
    _write_json(summary_path, wrapper)
    _manifest(summary_path.parent, stage="screen-round2", source=wrapper["source_identity"])
    _rewrite_stage(root, "screen-round2", lambda value: None)
    reason = "completed Round 2 has no passing candidate"
    def reset(stage, values):
        def mutate(item):
            producer = item["summary"]["producer_execution"]
            item["summary"].clear()
            item["summary"].update(producer_execution=producer, **values)
        _rewrite_stage(root, stage, mutate)
    reset("convergence", {"classification": "not_run_screen_rejected", "records": [], "failures": [reason], "solver_invocation_count": 0})
    reset("sensitivity", {"classification": "not_run_parent_rejected", "records": [], "parent_failures": [reason], "solver_invocation_count": 0})
    _prune_unreferenced_campaign(root)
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


def _rewrite_input(record: dict[str, object], mutate) -> None:
    directory = Path(str(record["result_path"]))
    path = directory / "input.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    _write_json(path, value)
    _manifest(directory)


def _rewrite_bundle_execution(record: dict[str, object], mutate) -> None:
    directory = Path(str(record["result_path"]))
    result_path = directory / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    execution = result["execution"]
    mutate(execution)
    identity = {
        key: value
        for key, value in execution.items()
        if key not in {"execution_id", "execution_history_path"}
    }
    execution_id = _fingerprint(identity)[:20]
    history = Path(execution["execution_history_path"]).parent / f"{execution_id}.json"
    execution.update(execution_id=execution_id, execution_history_path=str(history))
    _write_json(history, execution)
    result["execution_history_sha256"] = hashlib.sha256(history.read_bytes()).hexdigest()
    _write_json(result_path, result)
    metadata = (directory / "run-metadata.log").read_text(encoding="utf-8")
    metadata = "\n".join(
        f"execution_id={execution_id}" if line.startswith("execution_id=") else line
        for line in metadata.splitlines()
    ) + "\n"
    (directory / "run-metadata.log").write_text(metadata, encoding="utf-8")
    _manifest(directory)


def _prune_unreferenced_campaign(root: Path) -> None:
    referenced_paths: set[Path] = set()
    execution_ids: set[str] = set()
    for summary_path in root.glob("*/*/summary.json"):
        wrapper = json.loads(summary_path.read_text(encoding="utf-8"))
        execution_ids.add(wrapper["execution"]["execution_id"])
        summary = wrapper.get("summary", {})
        if isinstance(summary.get("producer_execution"), dict):
            execution_ids.add(summary["producer_execution"]["execution_id"])
        for item in summary.get("records", []):
            record = item.get("result") if isinstance(item, dict) and isinstance(item.get("result"), dict) else item
            if isinstance(record, dict) and isinstance(record.get("result_path"), str):
                referenced_paths.add(Path(record["result_path"]).resolve())
    bundle_root = root / "wp08d-directional-coupler"
    for directory in list(bundle_root.iterdir()):
        if directory.resolve() not in referenced_paths:
            shutil.rmtree(directory)
        else:
            result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            execution_ids.add(result["execution"]["execution_id"])
    for history in list((root / "execution-history").glob("*.json")):
        if history.stem not in execution_ids:
            history.unlink()


def _coherently_mutate_all_convergence_parents(root: Path) -> None:
    summary_path = next((root / "convergence").glob("*/summary.json"))
    wrapper = json.loads(summary_path.read_text(encoding="utf-8"))
    records = wrapper["summary"]["records"]
    source = wrapper["source_identity"]
    cases = []
    for record in records:
        directory = Path(record["result_path"])
        case = json.loads((directory / "input.json").read_text(encoding="utf-8"))
        case["limitations"] = [*case["limitations"], "coherent forged parent"]
        cases.append(case)
    parent = deepcopy(cases[0])
    del parent["solver"]["resolution"]
    parent_fingerprint = _fingerprint({"parent_case": parent, "source_identity": source})
    runs = []
    for record, case in zip(records, cases):
        old = Path(record["result_path"])
        result = json.loads((old / "result.json").read_text(encoding="utf-8"))
        result["parent_case"] = parent_fingerprint
        fingerprint = _fingerprint({
            "generator_version": 2, "input": case,
            "resolution": result["resolution"], "solver_versions": result["solver_versions"],
            "source_identity": source, "study_id": result["study_id"],
            "parent_case": parent_fingerprint,
        })
        _write_json(old / "input.json", case)
        _write_json(old / "result.json", result)
        new = old.with_name(fingerprint)
        old.rename(new)
        record.update(result_path=str(new), result_fingerprint=fingerprint)
        run_fingerprint = _fingerprint({"case": case, "source_identity": source})
        record["run_fingerprint"] = run_fingerprint
        _manifest(new)
        runs.append({
            "resolution": record["resolution"], "run_fingerprint": run_fingerprint,
            "parent_fingerprint": parent_fingerprint,
            "source_identity": json.dumps(source, sort_keys=True, separators=(",", ":")),
        })
    wrapper["summary"]["convergence_identity"].update(
        parent_fingerprint=parent_fingerprint, parent_record=parent, runs=runs,
    )
    _write_json(summary_path, wrapper)
    _manifest(summary_path.parent, stage="convergence", source=source)
    _rewrite_stage(root, "convergence", lambda value: None)


def _rehash_bundle_with_case(
    record: dict[str, object],
    source: dict[str, object],
    case: dict[str, object],
    *,
    candidate: str,
    parent_case: str | None,
) -> None:
    old = Path(str(record["result_path"]))
    result_path = old / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    execution = result["execution"]
    old_history = Path(execution["execution_history_path"])
    execution["candidate_fingerprint"] = candidate
    identity = {
        key: value for key, value in execution.items()
        if key not in {"execution_id", "execution_history_path"}
    }
    execution_id = _fingerprint(identity)[:20]
    history = old_history.with_name(f"{execution_id}.json")
    execution.update(execution_id=execution_id, execution_history_path=str(history))
    _write_json(history, execution)
    if history != old_history:
        old_history.unlink()
    result.update(
        candidate_fingerprint=candidate,
        parent_case=parent_case,
        geometry={"canonical_geometry": deepcopy(case["canonical_geometry"])},
        execution=execution,
        execution_history_sha256=hashlib.sha256(history.read_bytes()).hexdigest(),
    )
    fingerprint = _fingerprint({
        "generator_version": 2,
        "input": case,
        "resolution": result["resolution"],
        "solver_versions": result["solver_versions"],
        "source_identity": source,
        "study_id": result["study_id"],
        "parent_case": parent_case,
    })
    _write_json(old / "input.json", case)
    _write_json(result_path, result)
    metadata = (old / "run-metadata.log").read_text(encoding="utf-8")
    metadata = "\n".join(
        f"fingerprint={fingerprint}" if line.startswith("fingerprint=")
        else f"execution_id={execution_id}" if line.startswith("execution_id=")
        else line
        for line in metadata.splitlines()
    ) + "\n"
    (old / "run-metadata.log").write_text(metadata, encoding="utf-8")
    new = old.with_name(fingerprint)
    old.rename(new)
    _manifest(new)
    record.update(
        candidate_fingerprint=candidate,
        fingerprint=candidate,
        result_fingerprint=fingerprint,
        result_path=str(new),
        producer_execution=execution,
    )
    if record.get("stage") == "convergence":
        record["run_fingerprint"] = _fingerprint({"case": case, "source_identity": source})


def _coherently_rewrite_selected_parent_and_convergence(root: Path, mutate) -> None:
    round2_path = next((root / "screen-round2").glob("*/summary.json"))
    round2_wrapper = json.loads(round2_path.read_text(encoding="utf-8"))
    round2 = round2_wrapper["summary"]
    source = round2_wrapper["source_identity"]
    selected = next(
        record for record in round2["records"]
        if record["candidate_fingerprint"] == round2["finalist"]["candidate_fingerprint"]
    )
    selected_case = json.loads((Path(selected["result_path"]) / "input.json").read_text())
    mutate(selected_case)
    candidate = _fingerprint({
        "stage": "wp08d-r10-screening",
        "case": selected_case,
        "resolution": selected["resolution"],
        "factors": selected["factors"],
        "source_identity": source,
        "geometry_audit": selected["geometry_audit"],
    })
    old_candidate = selected["candidate_fingerprint"]
    _rehash_bundle_with_case(
        selected, source, selected_case, candidate=candidate, parent_case=None
    )
    round2["finalist"] = deepcopy(selected)
    selection = round2["finalist_selection"]
    selection["finalist"] = deepcopy(selected)
    for item in selection["tie_break_evidence"]:
        if item["fingerprint"] == old_candidate:
            item["fingerprint"] = candidate
    for item in selection["candidate_audits"]:
        if item["fingerprint"] == old_candidate:
            item["fingerprint"] = candidate

    convergence_path = next((root / "convergence").glob("*/summary.json"))
    convergence_wrapper = json.loads(convergence_path.read_text(encoding="utf-8"))
    convergence = convergence_wrapper["summary"]
    cases = []
    for record in convergence["records"]:
        case = json.loads((Path(record["result_path"]) / "input.json").read_text())
        mutate(case)
        cases.append(case)
    parent = deepcopy(cases[0])
    del parent["solver"]["resolution"]
    parent_fingerprint = _fingerprint({"parent_case": parent, "source_identity": source})
    runs = []
    for record, case in zip(convergence["records"], cases):
        _rehash_bundle_with_case(
            record, source, case, candidate=candidate,
            parent_case=parent_fingerprint,
        )
        runs.append({
            "resolution": record["resolution"],
            "run_fingerprint": record["run_fingerprint"],
            "parent_fingerprint": parent_fingerprint,
            "source_identity": json.dumps(source, sort_keys=True, separators=(",", ":")),
        })
    convergence.update(screening_finalist_fingerprint=candidate)
    convergence["convergence_identity"].update(
        parent_fingerprint=parent_fingerprint,
        parent_record=parent,
        runs=runs,
    )
    _write_json(round2_path, round2_wrapper)
    _manifest(round2_path.parent, stage="screen-round2", source=source)
    _write_json(convergence_path, convergence_wrapper)
    _manifest(convergence_path.parent, stage="convergence", source=source)
    _rewrite_stage(root, "screen-round2", lambda value: None)


def _stage_record(root: Path, stage: str, index: int = 0) -> dict[str, object]:
    path = next((root / stage).glob("*/summary.json"))
    record = json.loads(path.read_text(encoding="utf-8"))["summary"]["records"][index]
    return record["result"] if stage == "sensitivity" and isinstance(record.get("result"), dict) else record


def _rewrite_preflight_evidence(root: Path, filename: str, mutate) -> None:
    directory = next((root / "preflight").iterdir())
    evidence = directory / filename
    value = json.loads(evidence.read_text(encoding="utf-8"))
    mutate(value)
    _write_json(evidence, value)
    summary_path = directory / "summary.json"
    wrapper = json.loads(summary_path.read_text(encoding="utf-8"))
    field = {
        "focused-test-record.json": "focused_test_record",
        "prior-evidence-inventory.json": "prior_evidence_inventory",
    }[filename]
    data = evidence.read_bytes()
    wrapper["summary"][field] = {
        "path": filename,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    _write_json(summary_path, wrapper)
    _manifest(directory, stage="preflight", source=wrapper["source_identity"])
    _rewrite_stage(root, "preflight", lambda value: None)


def _refresh_round_candidate_audits(root: Path, stage: str) -> None:
    summary_path = next((root / stage).glob("*/summary.json"))
    wrapper = json.loads(summary_path.read_text(encoding="utf-8"))
    records = wrapper["summary"]["records"]
    for record in records:
        record["candidate_audit"] = _candidate_audit_for_test(record)
    wrapper["summary"]["candidate_audits"] = [
        record["candidate_audit"] for record in records
    ]
    _write_json(summary_path, wrapper)
    _manifest(summary_path.parent, stage=stage, source=wrapper["source_identity"])
    _rewrite_stage(root, stage, lambda value: None)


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


@pytest.mark.parametrize("mutation", ["omit", "add"])
def test_assembler_rejects_coherently_rehashed_wrong_source_file_set(
    tmp_path: Path, mutation: str
) -> None:
    root = evidence_fixture(tmp_path)
    for path in root.glob("*/*/summary.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        files = record["source_identity"]["solver_source_files"]
        if mutation == "omit":
            files.pop(next(iter(files)))
        else:
            files["README.md"] = hashlib.sha256(
                subprocess.run(
                    ["git", "show", f"{PRODUCER}:README.md"],
                    check=True,
                    capture_output=True,
                ).stdout
            ).hexdigest()
        record["source_identity"]["solver_source_digest"] = _fingerprint(files)
        record["source_identity_sha256"] = _fingerprint(record["source_identity"])
        _write_json(path, record)
        _manifest(path.parent, stage=record["stage"], source=record["source_identity"])
    with pytest.raises(ValueError, match="source file set"):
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


@pytest.mark.parametrize(
    "mutation",
    [
        lambda summary: summary["invocation_ledger"][1].update(invocation=1),
        lambda summary: summary["invocation_ledger"][0].update(physical_result_present="yes"),
        lambda summary: summary.update(solver_invocation_count=True),
        lambda summary: summary["completed_factor_keys"].pop(),
    ],
)
def test_assembler_rejects_invalid_round2_invocation_ledger(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda wrapper: mutation(wrapper["summary"]))
    with pytest.raises(ValueError, match="Round 2 invocation ledger"):
        assemble_wp08d(root)


def test_assembler_recomputes_round1_crossing_basin_from_raw_records(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = next(
        item for item in json.loads(next((root / "screen-round1").glob("*/summary.json")).read_text())["summary"]["records"]
        if item["factors"]["gap_um"] == 0.4 and item["factors"]["coupling_length_um"] == 10.0
    )
    _rewrite_bundle(record, lambda result: result.update(metrics=_metrics(bar=54.0, cross=44.0)))
    _refresh_round_candidate_audits(root, "screen-round1")
    with pytest.raises(ValueError, match="crossing basin"):
        assemble_wp08d(root)


def test_assembler_selects_finalist_from_round2_only(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = next(
        item for item in json.loads(next((root / "screen-round1").glob("*/summary.json")).read_text())["summary"]["records"]
        if item["factors"]["gap_um"] == 0.2 and item["factors"]["coupling_length_um"] == 2.0
    )
    _rewrite_bundle(record, lambda result: result.update(metrics=_metrics()))
    _refresh_round_candidate_audits(root, "screen-round1")
    report = assemble_wp08d(root)
    assert report["selected_factors"] == {
        "gap_um": 0.4,
        "coupling_length_um": 8.5,
        "transition_length_um": 14.0,
    }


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


@pytest.mark.parametrize(
    "mutation",
    [
        lambda ledger: ledger["band_records"][0].pop("group_velocity"),
        lambda ledger: ledger["band_records"][0].update(classification="invented"),
        lambda ledger: ledger["band_records"][0].update(forward_power=-1.0),
        lambda ledger: ledger.update(configured_bands=[1, 1]),
        lambda ledger: ledger.update(purity=1.01),
    ],
)
def test_assembler_rejects_coherently_rehashed_invalid_modal_ledger(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)
    def mutate_result(result):
        mutation(result["metrics"]["output_modal_ledgers"]["bar_right"])
    _rewrite_bundle(_stage_record(root, "convergence"), mutate_result)
    with pytest.raises(ValueError, match="right modal coverage"):
        assemble_wp08d(root)


def test_assembler_accepts_canonical_evanescent_records_with_none_operands(
    tmp_path: Path,
) -> None:
    root = evidence_fixture(tmp_path)

    def add_evanescent(result):
        for ledger in result["metrics"]["output_modal_ledgers"].values():
            ledger["configured_bands"] = [1, 2]
            ledger["band_classifications"] = {"1": "propagating", "2": "evanescent"}
            ledger["propagating_bands"] = [1]
            ledger["evanescent_bands"] = [2]
            ledger["band_records"].append({
                "band_index": 2,
                "classification": "evanescent",
                "forward_amplitude": None,
                "backward_amplitude": None,
                "forward_power": None,
                "backward_power": None,
                "group_velocity": None,
                "kpoint": None,
                "dominant_kpoint": None,
                "outgoing_direction_index": 0,
                "incoming_direction_index": 1,
            })

    _rewrite_bundle(_stage_record(root, "convergence"), add_evanescent)
    assert assemble_wp08d(root)["classification"] == "qualified"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda record: record.update(classification="propagating"),
        lambda record: record.update(forward_power=0.0),
    ],
)
def test_assembler_rejects_invalid_evanescent_classification_or_operands(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)

    def add_invalid(result):
        ledger = result["metrics"]["output_modal_ledgers"]["bar_right"]
        record = {
            "band_index": 2, "classification": "evanescent",
            "forward_amplitude": None, "backward_amplitude": None,
            "forward_power": None, "backward_power": None,
            "group_velocity": None, "kpoint": None, "dominant_kpoint": None,
            "outgoing_direction_index": 0, "incoming_direction_index": 1,
        }
        mutation(record)
        ledger.update(
            configured_bands=[1, 2],
            band_classifications={"1": "propagating", "2": record["classification"]},
            propagating_bands=[1] if record["classification"] == "evanescent" else [1, 2],
            evanescent_bands=[2] if record["classification"] == "evanescent" else [],
        )
        ledger["band_records"].append(record)

    _rewrite_bundle(_stage_record(root, "convergence"), add_invalid)
    with pytest.raises(ValueError, match="right modal coverage"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda ledger: ledger.update(port_name="cross_right"),
        lambda ledger: ledger["band_records"][0].update(outgoing_direction_index=1),
        lambda ledger: ledger["band_records"][0]["forward_amplitude"].update(real=0.0),
        lambda ledger: ledger.update(legacy_forward_mode_over_signed_flux_ratio=0.0),
        lambda ledger: ledger.update(minimum_purity=0.5),
        lambda ledger: ledger.update(invalidity_reasons=["hidden failure"]),
        lambda ledger: ledger.update(purity_usable=False),
    ],
)
def test_assembler_authenticates_every_right_modal_identity_and_operand(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(
        _stage_record(root, "convergence"),
        lambda result: mutation(result["metrics"]["output_modal_ledgers"]["bar_right"]),
    )
    with pytest.raises(ValueError, match="right modal coverage"):
        assemble_wp08d(root)


@pytest.mark.parametrize("field", ["stage", "condition", "candidate_fingerprint", "source_identity_sha256"])
def test_assembler_rejects_omitted_declared_raw_identity(tmp_path: Path, field: str) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(_stage_record(root, "convergence"), lambda result: result.pop(field))
    with pytest.raises(ValueError, match="identity|source|mismatch"):
        assemble_wp08d(root)


def test_assembler_rejects_negative_runtime_or_decay(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(
        _stage_record(root, "convergence"),
        lambda result: result.update(runtime_seconds=-1.0),
    )
    with pytest.raises(ValueError, match="runtime"):
        assemble_wp08d(root)

    root = evidence_fixture(tmp_path / "decay")
    _rewrite_bundle(
        _stage_record(root, "convergence"),
        lambda result: result["metrics"].update(field_decay_ratio=-1.0),
    )
    with pytest.raises(ValueError, match="decay"):
        assemble_wp08d(root)


def test_assembler_rejects_metadata_execution_id_mismatch(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    metadata = (directory / "run-metadata.log").read_text(encoding="utf-8")
    (directory / "run-metadata.log").write_text(
        metadata.replace("execution_id=", "execution_id=wrong-"), encoding="utf-8"
    )
    _manifest(directory)
    with pytest.raises(ValueError, match="metadata identity"):
        assemble_wp08d(root)


def test_assembler_rejects_decodable_but_wrong_grid_archive(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    np.savez_compressed(
        directory / "fields.npz", x=np.arange(2.0), y=np.arange(2.0),
        epsilon=np.ones((2, 2)), ez=np.ones((2, 2)),
    )
    _manifest(directory)
    with pytest.raises(ValueError, match="field archive grid"):
        assemble_wp08d(root)


@pytest.mark.parametrize("mutation", ["nonuniform_grid", "constant_epsilon", "zero_ez"])
def test_assembler_rejects_same_shape_semantically_empty_field_archives(
    tmp_path: Path, mutation: str
) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    with np.load(directory / "fields.npz", allow_pickle=False) as archive:
        fields = {name: np.asarray(archive[name]) for name in archive.files}
    if mutation == "nonuniform_grid":
        fields["x"][1] += 0.01
    elif mutation == "constant_epsilon":
        fields["epsilon"][:] = 2.0736
    else:
        fields["ez"][:] = 0.0
    np.savez_compressed(directory / "fields.npz", **fields)
    _manifest(directory)
    with pytest.raises(ValueError, match="field archive"):
        assemble_wp08d(root)


def test_assembler_rejects_fatal_text_after_solver_completion(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    with (directory / "solver.log").open("a", encoding="utf-8") as handle:
        handle.write("FATAL: post-completion mode extraction failed\n")
    _manifest(directory)
    with pytest.raises(ValueError, match="solver completion"):
        assemble_wp08d(root)


def test_assembler_reports_raw_overshoot_as_numerical_rejection(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle(_stage_record(root, "convergence"), lambda result: result.update(metrics=_metrics(bar=51.0, cross=49.0)))
    _rewrite_stage(root, "convergence", lambda record: record["summary"].update(
        classification="rejected_convergence", eligible_for_sensitivity=False,
        failures=["R10: power residual exceeds 0.02", "R10: outgoing power overshoot"],
        r14_to_r18_transmission_drift=0.0,
    ))
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"].update(
        classification="not_run_parent_rejected", records=[],
        parent_failures=["power residual exceeds 0.02", "outgoing power overshoot"],
        solver_invocation_count=0,
    ))
    _prune_unreferenced_campaign(root)
    report = assemble_wp08d(root)
    assert report["qualified"] is False
    assert "R10: outgoing power overshoot" in report["rejection_reasons"]


def test_assembler_rejects_missing_official_grid(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "convergence", lambda record: record["summary"]["records"].pop())
    with pytest.raises(ValueError, match="exact R10/R14/R18"):
        assemble_wp08d(root)


def test_assembler_rejects_coherently_rehashed_convergence_lineage_tampering(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    def mutate(wrapper):
        identity = wrapper["summary"]["convergence_identity"]
        identity["runs"][2]["run_fingerprint"] = "0" * 64
        wrapper["summary"]["records"][2]["run_fingerprint"] = "0" * 64
    _rewrite_stage(root, "convergence", mutate)
    with pytest.raises(ValueError, match="convergence identity|run fingerprint"):
        assemble_wp08d(root)


def test_assembler_rejects_coherent_full_convergence_parent_mutation(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _coherently_mutate_all_convergence_parents(root)
    with pytest.raises(ValueError, match="selected R2 input"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda case: case["canonical_geometry"].update(schema_version=99),
        lambda case: case["canonical_geometry"]["paths"][0]["centerline"]["points"][1].__setitem__(1, 0.125),
        lambda case: case["canonical_geometry"]["paths"][0]["widths"].__setitem__(0, 0.7),
        lambda case: case["canonical_geometry"]["paths"][0]["polygon"][0].__setitem__(0, -99.0),
        lambda case: case["canonical_geometry"]["polygons"].append({"name": "forged", "vertices": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]}),
        lambda case: next(path for path in case["geometry"]["paths"] if path["name"] == "bar_coupling").update(samples=999),
        lambda case: next(path for path in case["geometry"]["paths"] if path["name"] == "active_approach").update(angle_rad=0.25),
    ],
)
def test_assembler_rejects_coherent_selected_r2_and_convergence_geometry_rewrite(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path, qualifying=False)
    _coherently_rewrite_selected_parent_and_convergence(root, mutation)
    with pytest.raises(ValueError, match="canonical.*geometry|geometry facts"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda audit: (audit["reference_source_plane_um"].__setitem__(0, -24.0), audit["device_source_plane_um"].__setitem__(0, -24.0)),
        lambda audit: (audit["reference_cross_sections"][0].update(width_um=0.7), audit["device_input_cross_sections"][0].update(width_um=0.7)),
        lambda audit: (audit["reference_material_context"].update(core_epsilon=5.0), audit["device_material_context"].update(core_epsilon=5.0)),
        lambda audit: (audit["reference_monitor_planes_um"]["active_left"].__setitem__(0, -24.0), audit["device_monitor_planes_um"]["active_left"].__setitem__(0, -24.0)),
        lambda audit: (audit["reference_boundaries"].update(pml_um=0.5), audit["device_boundaries"].update(pml_um=0.5)),
        lambda audit: (audit["reference_cell_size_um"].__setitem__(0, 58.0), audit["device_cell_size_um"].__setitem__(0, 58.0)),
    ],
)
def test_assembler_binds_reference_equivalence_to_canonical_case(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)

    def alter(result):
        mutation(result["metrics"]["reference_equivalence_audit"])

    _rewrite_bundle(_stage_record(root, "convergence"), alter)
    with pytest.raises(ValueError, match="reference equivalence"):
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
    _rewrite_stage(root, "convergence", lambda item: item["summary"].update(
        classification="rejected_convergence", eligible_for_sensitivity=False,
        failures=["R14-to-R18 forward-transmission drift exceeds 0.02"],
        r14_to_r18_transmission_drift=0.03,
    ))
    _rewrite_stage(root, "sensitivity", lambda record: record["summary"].update(classification="not_run_parent_rejected", records=[], parent_failures=["R14-to-R18 forward-transmission drift exceeds 0.02"], solver_invocation_count=0))
    _prune_unreferenced_campaign(root)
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


@pytest.mark.parametrize(
    "mutation",
    [
        lambda outer: outer["lineage"].update(run_fingerprint="0" * 64),
        lambda outer: outer["lineage"]["changed_paths"].append("materials.core_epsilon"),
        lambda outer: outer.update(factor="padding"),
    ],
)
def test_assembler_rejects_coherently_rehashed_sensitivity_lineage_tampering(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "sensitivity", lambda wrapper: mutation(wrapper["summary"]["records"][0]))
    with pytest.raises(ValueError, match="sensitivity"):
        assemble_wp08d(root)


def test_assembler_rejects_sensitivity_delta_above_limit(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = _stage_record(root, "sensitivity")
    def lower_transmission(result):
        metrics = _metrics(bar=46.0, cross=46.0)
        metrics["reference_equivalence_audit"] = deepcopy(
            result["metrics"]["reference_equivalence_audit"]
        )
        result.update(metrics=metrics)
    _rewrite_bundle(record, lower_transmission)
    def update_deltas(wrapper):
        summary = wrapper["summary"]
        outer = summary["records"][0]
        deltas = outer["comparison"]["deltas"]
        deltas.update(
            forward_transmission=0.06,
            total_outgoing_power=0.06,
            signed_residual=0.06,
            bar_right_normalized_power=0.03,
            cross_right_normalized_power=0.03,
        )
        delta_order = (
            "forward_transmission", "total_outgoing_power", "signed_residual",
            "active_reflection", "passive_left_return",
            "bar_right_normalized_power", "cross_right_normalized_power",
            "bar_right_split_fraction", "cross_right_split_fraction",
            "imbalance", "bar_right_purity", "cross_right_purity",
            "aggregate_purity", "bar_right_modal_coverage_fraction",
            "cross_right_modal_coverage_fraction",
        )
        failures = [
            f"sensitivity delta {name} exceeds 0.02"
            for name in delta_order if deltas[name] > 0.02
        ]
        failures.append("power residual exceeds 0.02")
        outer["comparison"].update(failures=failures, accepted=False)
        summary.update(
            classification="rejected_sensitivity",
            failures=[f"{outer['condition']}: {failure}" for failure in failures],
            parent_failures=[],
            solver_invocation_count=6,
        )
    _rewrite_stage(root, "sensitivity", update_deltas)
    report = assemble_wp08d(root)
    assert report["classification"] == "rejected_sensitivity"
    assert any("sensitivity delta" in reason for reason in report["rejection_reasons"])
    output = tmp_path / "assembled"
    markdown = tmp_path / "report.md"
    write_outputs(report, output, markdown)
    assert "Classification: `rejected_sensitivity`" in markdown.read_text(encoding="utf-8")
    assert "zero-call skip" not in markdown.read_text(encoding="utf-8")


def test_assembler_rejects_manifest_hash_mismatch(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    path = Path(str(_stage_record(root, "convergence")["result_path"])) / "result.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest hash mismatch"):
        assemble_wp08d(root)


def test_assembler_rejects_coherently_rehashed_input_tampering(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_input(
        _stage_record(root, "convergence"),
        lambda value: value["boundaries"].update(pml_um=1.125),
    )
    with pytest.raises(ValueError, match="result fingerprint|canonical case|convergence inputs"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    ("filename", "replacement", "message"),
    [
        ("solver.log", b"solver started but never completed\n", "solver completion"),
        ("fields.npz", b"coherently hashed but not an npz", "field archive"),
        ("permittivity.png", b"not a png", "PNG artifact"),
    ],
)
def test_assembler_rejects_coherently_rehashed_raw_artifact_tampering(
    tmp_path: Path, filename: str, replacement: bytes, message: str
) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    (directory / filename).write_bytes(replacement)
    _manifest(directory)
    with pytest.raises(ValueError, match=message):
        assemble_wp08d(root)


def test_assembler_rejects_coherently_rehashed_execution_tampering(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle_execution(
        _stage_record(root, "convergence"),
        lambda execution: execution.update(argv=["untrusted", "solver"]),
    )
    with pytest.raises(ValueError, match="execution argv"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cwd", "/tmp/relocated-wp08d-producer"),
        ("interpreter", "/opt/other/python3.11"),
    ],
)
def test_assembler_rejects_coherently_rehashed_execution_operand_relocation(
    tmp_path: Path, field: str, value: str
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_bundle_execution(
        _stage_record(root, "convergence"),
        lambda execution: execution.update({field: value}),
    )
    with pytest.raises(ValueError, match="execution operands"):
        assemble_wp08d(root)


def test_assembler_rejects_predecessor_summary_hash_mismatch(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "screen-round2", lambda record: record["predecessor_summary"].update(sha256="0" * 64))
    with pytest.raises(ValueError, match="predecessor summary hash mismatch"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    ("stage", "mutation", "message"),
    [
        ("convergence", lambda wrapper: wrapper.pop("aggregation_execution_id"), "identities"),
        ("convergence", lambda wrapper: wrapper.pop("source_identity_sha256"), "source identity"),
        ("convergence", lambda wrapper: wrapper["predecessor_summary"].pop("history_sha256"), "predecessor summary lineage"),
        ("convergence", lambda wrapper: wrapper["summary"].pop("producer_execution"), "producer execution identity"),
    ],
)
def test_assembler_rejects_omitted_authoritative_stage_identity_carriers(
    tmp_path: Path, stage: str, mutation, message: str
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, stage, mutation)
    with pytest.raises(ValueError, match=message):
        assemble_wp08d(root)


def test_assembler_rejects_incomplete_raw_artifact_bundle(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    directory = Path(str(_stage_record(root, "convergence")["result_path"]))
    (directory / "solver.log").unlink()
    _manifest(directory)
    with pytest.raises(ValueError, match="complete raw artifact bundle"):
        assemble_wp08d(root)


def test_assembler_rejects_coherently_rehashed_focused_argv_tampering(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_preflight_evidence(
        root, "focused-test-record.json",
        lambda record: record["argv"].append("tests/unapproved.py"),
    )
    with pytest.raises(ValueError, match="focused test evidence is not exact"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    "raw_log",
    [
        b"278 passed in 1.23s\n278 passed in 1.24s\n",
        b"278 passed in 1.23s\ntrailing untrusted text\n",
        b"prefix 278 passed in 1.23s suffix\n",
        b"278 passed in 1.23s\n\nElapsed run time = 1.0 s\nextra\n",
    ],
)
def test_assembler_requires_one_terminal_pytest_summary_and_canonical_footer(
    tmp_path: Path, raw_log: bytes
) -> None:
    root = evidence_fixture(tmp_path)
    directory = next((root / "preflight").iterdir())
    (directory / "focused-tests.raw.log").write_bytes(raw_log)
    record_path = directory / "focused-test-record.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["raw_log"] = {
        "path": "focused-tests.raw.log", "bytes": len(raw_log),
        "sha256": hashlib.sha256(raw_log).hexdigest(),
    }
    _write_json(record_path, record)
    wrapper_path = directory / "summary.json"
    wrapper = json.loads(wrapper_path.read_text(encoding="utf-8"))
    wrapper["summary"]["focused_test_log"] = record["raw_log"]
    data = record_path.read_bytes()
    wrapper["summary"]["focused_test_record"] = {
        "path": "focused-test-record.json", "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    _write_json(wrapper_path, wrapper)
    _manifest(directory, stage="preflight", source=wrapper["source_identity"])
    _rewrite_stage(root, "preflight", lambda value: None)
    with pytest.raises(ValueError, match="focused test raw log"):
        assemble_wp08d(root)


def test_assembler_rejects_tampered_candidate_audits_and_selection(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(
        root, "screen-round2",
        lambda wrapper: wrapper["summary"]["finalist_selection"].update(accepted=False),
    )
    with pytest.raises(ValueError, match="candidate audit|finalist selection"):
        assemble_wp08d(root)


@pytest.mark.parametrize("carrier", ["record", "summary"])
def test_assembler_authenticates_round1_candidate_audits(
    tmp_path: Path, carrier: str
) -> None:
    root = evidence_fixture(tmp_path)

    def mutate(wrapper):
        summary = wrapper["summary"]
        if carrier == "record":
            summary["records"][0]["candidate_audit"]["accepted"] = True
        else:
            summary["candidate_audits"][0]["accepted"] = True

    _rewrite_stage(root, "screen-round1", mutate)
    with pytest.raises(ValueError, match="Round 1 candidate audit"):
        assemble_wp08d(root)


def test_assembler_requires_exact_passing_round2_classification(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(
        root, "screen-round2",
        lambda wrapper: wrapper["summary"].update(classification="completed"),
    )
    with pytest.raises(ValueError, match="Round 2.*classification|finalist selection"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda summary: summary.update(classification="completed"),
        lambda summary: summary.update(solver_invocation_count=5),
        lambda summary: summary.update(failures=["invented"]),
        lambda summary: summary.update(parent_failures=["invented"]),
    ],
)
def test_assembler_authenticates_completed_sensitivity_summary(
    tmp_path: Path, mutation
) -> None:
    root = evidence_fixture(tmp_path)
    _rewrite_stage(root, "sensitivity", lambda wrapper: mutation(wrapper["summary"]))
    with pytest.raises(ValueError, match="sensitivity summary"):
        assemble_wp08d(root)


@pytest.mark.parametrize("entry_kind", ["bundle_file", "bundle_symlink", "history_file", "history_symlink"])
def test_assembler_rejects_unexpected_bundle_or_history_entries(
    tmp_path: Path, entry_kind: str
) -> None:
    root = evidence_fixture(tmp_path)
    if entry_kind.startswith("bundle"):
        directory = root / "wp08d-directional-coupler"
        target = directory / "unexpected"
        if entry_kind.endswith("symlink"):
            target.symlink_to(next(path for path in directory.iterdir() if path.is_dir()), target_is_directory=True)
        else:
            target.write_text("unexpected\n", encoding="utf-8")
    else:
        directory = root / "execution-history"
        target = directory / ("unexpected.json" if entry_kind.endswith("symlink") else "unexpected.txt")
        if entry_kind.endswith("symlink"):
            target.symlink_to(next(directory.glob("*.json")))
        else:
            target.write_text("not campaign JSON\n", encoding="utf-8")
    with pytest.raises(ValueError, match="orphan|unexpected|execution histories"):
        assemble_wp08d(root)


def test_assembler_excludes_physical_failure_from_finalist_selection(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    def mark_selected_physical(wrapper):
        summary = wrapper["summary"]
        selected = summary["finalist"]["candidate_fingerprint"]
        index = next(
            index for index, record in enumerate(summary["records"])
            if record["candidate_fingerprint"] == selected
        )
        record = summary["records"][index]
        record["failure_class"] = "physical"
        summary["invocation_ledger"][index]["failure_class"] = "physical"
        audit = record["candidate_audit"]
        audit.update(accepted=False, exclusion_reasons=["physical solver failure"])
        summary["candidate_audits"][index] = deepcopy(audit)
        summary["finalist_selection"]["candidate_audits"][index]["audit"] = deepcopy(audit)
    _rewrite_stage(
        root, "screen-round2", mark_selected_physical,
    )
    with pytest.raises(ValueError, match="candidate audit|finalist"):
        assemble_wp08d(root)


@pytest.mark.parametrize(
    ("condition", "wrong"),
    [("pml_low", 0.8), ("pml_high", 1.2), ("padding_low", 1.3), ("padding_high", 1.7)],
)
def test_assembler_requires_exact_declared_boundary_sensitivity_values(
    tmp_path: Path, condition: str, wrong: float
) -> None:
    root = evidence_fixture(tmp_path)
    summary = json.loads(next((root / "sensitivity").glob("*/summary.json")).read_text())
    outer = next(item for item in summary["summary"]["records"] if item["condition"] == condition)
    record = outer["result"]
    field = "pml_um" if condition.startswith("pml") else "padding_um"
    parent = 1.0 if field == "pml_um" else 1.5
    def mutation(case):
        case["boundaries"][field] = wrong
        delta = wrong - parent
        case["boundaries"]["cell_size_um"] = [60.0 + 2 * delta, 12.0 + 2 * delta]
    _rewrite_input(record, mutation)
    with pytest.raises(ValueError, match="sensitivity"):
        assemble_wp08d(root)


def test_assembler_requires_exact_recomputed_parent_failures(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path, qualifying=False)
    _rewrite_stage(
        root, "sensitivity",
        lambda wrapper: wrapper["summary"].update(parent_failures=["invented"]),
    )
    with pytest.raises(ValueError, match="parent failures"):
        assemble_wp08d(root)


def test_assembler_rejects_coherently_rehashed_prior_root_omission(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    def omit(record):
        removed = record["roots"].pop()
        record["files"] = [item for item in record["files"] if item["root"] != removed["name"]]
        record["aggregate_sha256"] = _fingerprint({"roots": record["roots"], "files": record["files"]})
    _rewrite_preflight_evidence(root, "prior-evidence-inventory.json", omit)
    with pytest.raises(ValueError, match="prior evidence inventory"):
        assemble_wp08d(root)


def test_assembler_reports_operand_derived_right_purity_failure(tmp_path: Path) -> None:
    root = evidence_fixture(tmp_path)
    record = _stage_record(root, "convergence")
    def lower_purity(result):
        metrics = _metrics()
        ledger = metrics["output_modal_ledgers"]["bar_right"]
        band1 = deepcopy(ledger["band_records"][0])
        band1.update(forward_power=45.0, backward_power=0.0)
        band1["forward_amplitude"] = {"real": 45.0 ** 0.5, "imag": 0.0}
        band1["backward_amplitude"] = {"real": 0.0, "imag": 0.0}
        band2 = deepcopy(band1)
        band2.update(band_index=2, forward_power=4.0)
        band2["forward_amplitude"] = {"real": 2.0, "imag": 0.0}
        ledger.update(
            configured_bands=[1, 2],
            band_classifications={"1": "propagating", "2": "propagating"},
            propagating_bands=[1, 2],
            evanescent_bands=[],
            band_records=[band1, band2],
            forward_modal_total=49.0,
            backward_modal_total=0.0,
            desired_forward_modal_power=45.0,
            signed_monitor_flux=49.0,
            modal_net_flux=49.0,
            modal_coverage_fraction=1.0,
            unrepresented_signed_monitor_flux=0.0,
            purity=45.0 / 49.0,
            legacy_forward_mode_over_signed_flux_ratio=45.0 / 49.0,
            purity_accepted=False,
        )
        result.update(metrics=metrics)
    _rewrite_bundle(record, lower_purity)
    _rewrite_stage(root, "convergence", lambda item: item["summary"].update(
        classification="rejected_convergence", eligible_for_sensitivity=False,
        failures=["R10: right-output purity below 0.95"],
        r14_to_r18_transmission_drift=0.0,
    ))
    _rewrite_stage(root, "sensitivity", lambda item: item["summary"].update(classification="not_run_parent_rejected", records=[], parent_failures=["right-output purity below 0.95"], solver_invocation_count=0))
    _prune_unreferenced_campaign(root)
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


def test_assembler_accepts_honest_early_screening_rejection(tmp_path: Path) -> None:
    report = assemble_wp08d(early_screening_fixture(tmp_path))
    assert report["classification"] == "rejected_screening"
    assert report["qualified"] is False
    assert report["screening"]["round1_solver_invocations"] == 15
    assert report["screening"]["round2_solver_invocations"] == 0
    assert report["convergence"]["solver_invocation_count"] == 0
    assert report["sensitivity"]["solver_invocation_count"] == 0


def test_assembler_accepts_honest_completed_round2_no_passing_rejection(tmp_path: Path) -> None:
    report = assemble_wp08d(completed_no_passing_round2_fixture(tmp_path))
    assert report["classification"] == "rejected_screening"
    assert report["rejection_reasons"] == ["completed Round 2 has no passing candidate"]
    assert report["screening"]["round2_solver_invocations"] == 19
    assert report["convergence"]["solver_invocation_count"] == 0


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
