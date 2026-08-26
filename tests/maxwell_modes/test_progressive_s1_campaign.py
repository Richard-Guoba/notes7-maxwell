from __future__ import annotations

from dataclasses import dataclass
import csv
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import re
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
CAMPAIGN_RUNTIME_COMMIT = "c30b8dc9e560776220dcae15aee65e5f9b783d6c"
DERIVED_RUNTIME_COMMIT = "9f5fa1365756fdaef54b41d8e36ccd7adc5b7920"
REPORT_RUNTIME_COMMIT = "11d173701e513faf5d1a58b8e5db1ac163c9ef0f"


def _git_checkout(root: Path, commit: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), "checkout", "--detach", commit],
        check=True,
        capture_output=True,
        text=True,
    )


def _isolated_runtime_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = tmp_path / "runtime-repository"
    subprocess.run(
        ["git", "clone", "--no-hardlinks", str(PROJECT_ROOT), str(runtime_root)],
        check=True,
        capture_output=True,
        text=True,
    )
    _git_checkout(runtime_root, CAMPAIGN_RUNTIME_COMMIT)
    monkeypatch.setattr(campaign, "IMPLEMENTATION_ROOT", runtime_root)
    monkeypatch.setattr(campaign, "PROJECT_ROOT", runtime_root)
    monkeypatch.setattr(
        campaign.sys,
        "executable",
        str(runtime_root / ".environments/maxwell-2d/bin/python"),
    )
    return runtime_root


def _commit_checkout_change(root: Path, relative_path: str) -> str:
    path = root / relative_path
    path.write_bytes(path.read_bytes() + b"\n# later checkout bytes\n")
    subprocess.run(
        ["git", "-C", str(root), "add", "--", relative_path],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=S1 provenance test",
            "-c",
            "user.email=s1-provenance@example.invalid",
            "commit",
            "-m",
            "later checkout source change",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _set_runtime_dirty(root: Path, relative_path: str, state: str) -> None:
    path = root / relative_path
    if state == "staged-only":
        path.write_bytes(path.read_bytes() + b"\n# staged-only bytes\n")
        subprocess.run(
            ["git", "-C", str(root), "add", "--", relative_path],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", str(root), "restore", "--source=HEAD", "--worktree", "--", relative_path],
            check=True,
            capture_output=True,
            text=True,
        )
    elif state == "unstaged":
        path.write_bytes(path.read_bytes() + b"\n# unstaged bytes\n")
    elif state == "untracked":
        subprocess.run(
            ["git", "-C", str(root), "rm", "--cached", "--", relative_path],
            check=True,
            capture_output=True,
            text=True,
        )
    elif state == "mode-change":
        subprocess.run(
            ["git", "-C", str(root), "config", "core.filemode", "true"],
            check=True,
            capture_output=True,
            text=True,
        )
        path.chmod(path.stat().st_mode | 0o100)
    else:
        raise AssertionError(f"unknown dirty runtime state: {state}")


def _blocked_campaign_for_derived_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    runner = _FakeRunner(missing_geometry="multi_region", real_status=True)
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    assert _load(preflight_root / "preflight-report.json")["status"] == "blocked"
    return runtime_root, campaign_root, preflight_root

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

_SEEDED_LEDGER_CACHE: dict[str, list[dict[str, dict[str, object]]]] = {}
_ADAPTIVE_FIXTURE_CASES = frozenset(
    {"s1-circle-equal-area", "s1-ellipse-equal-area-ar2p2"}
)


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
        real_status: bool = False,
    ) -> None:
        self.missing_geometry = missing_geometry
        self.missing_output = missing_output
        self.forbidden_output = forbidden_output
        self.dirty = dirty
        self.real_status = real_status
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_: object) -> _Completed:
        args = [str(part) for part in argv]
        self.calls.append(args)
        if args[-2:] == ["rev-parse", "HEAD"]:
            result = subprocess.run(args, capture_output=True, text=True, check=False)
            return _Completed(args, result.returncode, result.stdout, result.stderr)
        if "status" in args and "--porcelain" in args:
            if self.real_status:
                result = subprocess.run(args, capture_output=True, text=True, check=False)
                return _Completed(args, result.returncode, result.stdout, result.stderr)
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


class _NeverPopen:
    """Producer double used to prove that a gate fails before process creation."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def __call__(self, *args: object, **kwargs: object) -> object:
        self.calls.append((args, kwargs))
        raise AssertionError("producer must not be started")


class _FakeProcess:
    def __init__(self, returncode: int, stdout: str, stderr: str, on_communicate: object = None) -> None:
        self.returncode = returncode
        self.stdout_text = stdout
        self.stderr_text = stderr
        self.pid = 4242
        self.on_communicate = on_communicate

    def communicate(self) -> tuple[str, str]:
        if callable(self.on_communicate):
            self.on_communicate()
        return self.stdout_text, self.stderr_text


class _FakePopen:
    def __init__(self, factory: object) -> None:
        self.factory = factory
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(self, command: list[str], **kwargs: object) -> object:
        args = [str(value) for value in command]
        self.calls.append((args, kwargs))
        if callable(self.factory):
            return self.factory(args, kwargs)
        return self.factory


def _hold_campaign_lock_in_child(lock_path: str, connection: object) -> None:
    """Process target proving that the campaign flock is kernel-visible across processes."""
    import fcntl

    with Path(lock_path).open("a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        connection.send("locked")
        connection.recv()
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _invoke_campaign_command_in_child(operation: object, connection: object) -> None:
    """Run an inherited fake-only campaign command and return its exact outcome."""
    try:
        result = operation()  # type: ignore[operator]
    except BaseException as error:
        connection.send(("error", type(error).__name__, str(error)))
    else:
        connection.send(("ok", str(result)))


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


def _rehash_preflight_authority(campaign_root: Path) -> Path:
    """Rebuild the public hash chain around an intentionally mutated report."""
    from scripts import run_progressive_s1_cross_sections as campaign

    root = campaign_root / "preflight/authoritative"
    report_path = root / "preflight-report.json"
    report = _load(report_path)
    seed = {key: value for key, value in report.items() if key != "preflight_id"}
    report["preflight_id"] = (
        "s1p-"
        + campaign._compact_utc(str(report["created_at_utc"]))
        + "-"
        + hashlib.sha256(campaign.canonical_json_bytes(seed)).hexdigest()
    )
    report_path.write_bytes(campaign.canonical_json_bytes(report))
    authority_path = root / "preflight-authority.json"
    authority = _load(authority_path)
    authority["preflight_id"] = report["preflight_id"]
    authority["preflight_report"] = campaign.file_ref(campaign_root, report_path)
    payload = {key: value for key, value in authority.items() if key != "authority_id"}
    authority["authority_id"] = "s1pa-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    authority_path.write_bytes(campaign.canonical_json_bytes(authority))
    return root


def _authorize_anchor(
    campaign_root: Path, preflight_root: Path, tmp_path: Path
) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    message = tmp_path / "anchor-authorization.txt"
    message.write_text("Approve S1 rectangle anchor, at most 4 claims.\n", encoding="utf-8")
    return campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)


def _write_producer_bundle(
    campaign_root: Path,
    input_path: Path,
    output_root: Path,
    *,
    producer_status: str = "accepted",
    distinct_fields: bool = False,
    principal_neff: float = 1.5,
    principal_effective_area_um2: float = 0.2,
    principal_field_shift_um: float = 0.0,
) -> Path:
    """Write a complete fake producer bundle; no solver code is imported or invoked."""
    from experiments.maxwell_modes.schema import validate_case
    from scripts import run_progressive_s1_cross_sections as campaign

    input_record = _load(input_path)
    fingerprint = campaign.case_fingerprint(validate_case(input_record))
    bundle = output_root / fingerprint
    bundle.mkdir(parents=True)
    (bundle / "input.json").write_bytes(campaign.canonical_json_bytes(input_record))
    expected_environment = _load(campaign_root / "campaign-manifest.json")["lineage_expected"][
        "producer_environment"
    ]
    (bundle / "environment.json").write_bytes(campaign.canonical_json_bytes(expected_environment))
    (bundle / "mesh.msh").write_bytes(b"$MeshFormat\n4.1 0 8\n$EndMeshFormat\n")
    (bundle / "solver.log").write_text("fake producer only\n", encoding="utf-8")
    solver = input_record["solver"]
    count = int(solver["field_grid_points"])
    width = float(solver["domain_width"]["value"])
    height = float(solver["domain_height"]["value"])
    x_um = np.linspace(-0.499 * width, 0.499 * width, count)
    y_um = np.linspace(-0.499 * height, 0.499 * height, count)
    shape = (count, count)
    fields: dict[str, np.ndarray] = {"x_um": x_um, "y_um": y_um}
    producer_powers: list[float] = []
    xx_um, yy_um = np.meshgrid(x_um, y_um)
    for mode_index in range(8):
        if distinct_fields:
            angle = 2.0 * np.pi * mode_index / 8.0
            center_x = 0.85 * np.cos(angle)
            center_y = 0.85 * np.sin(angle)
            if mode_index == 0:
                center_x += principal_field_shift_um
            pattern = np.exp(
                -((xx_um - center_x) ** 2 + (yy_um - center_y) ** 2) / 0.22
            ).astype(np.complex128)
        else:
            pattern = np.ones(shape, dtype=np.complex128)
        fields[f"mode_{mode_index}_Ex_v_per_m"] = pattern
        fields[f"mode_{mode_index}_Ey_v_per_m"] = np.zeros(shape, dtype=np.complex128)
        fields[f"mode_{mode_index}_Ez_v_per_m"] = (0.25 + 0.5j) * pattern
        fields[f"mode_{mode_index}_Hx_a_per_m"] = np.zeros(shape, dtype=np.complex128)
        fields[f"mode_{mode_index}_Hy_a_per_m"] = 2.0 * pattern
        fields[f"mode_{mode_index}_Hz_a_per_m"] = (-0.5 + 0.25j) * pattern
        sampled_density = np.abs(pattern) ** 2
        producer_powers.append(
            float(
                np.trapezoid(
                    np.trapezoid(sampled_density, x=x_um * 1e-6, axis=1),
                    x=y_um * 1e-6,
                    axis=0,
                )
            )
        )
    np.savez_compressed(bundle / "fields.npz", **fields)
    modes = []
    for mode_index in range(8):
        bound = mode_index == 0
        modes.append(
            {
                "mode_index": mode_index,
                "effective_index": principal_neff if bound else 1.43 - 0.01 * mode_index,
                "effective_index_imaginary": 0.0,
                "propagation_constant_per_um": 6.0 - 0.1 * mode_index,
                "propagation_constant_imaginary_per_um": 0.0,
                "confinement_factor": 0.8,
                "effective_area_um2": (
                    principal_effective_area_um2 if mode_index == 0 else 0.2
                ),
                "polarization_fraction_te": 0.7,
                "polarization_label": "TE",
                "bound": bound,
                "power_w": producer_powers[mode_index],
                "power_error": 1e-12,
                "eigenpair_residual": 1e-12,
                "terminology": {
                    "e_m": f"mode_{mode_index} electric field arrays in fields.npz",
                    "h_m": f"mode_{mode_index} magnetic field arrays in fields.npz",
                    "Psi": "not produced; requires a source-weighted normalized modal reconstruction",
                },
            }
        )
    result = {
        "schema_version": 1,
        "case_id": input_record["case_id"],
        "status": producer_status,
        "backend": "femwell",
        "wavelength_um": 1.55,
        "mesh": {
            "triangle_count": 10,
            "material_cells": {"core": 4, "cladding": 6},
            "bounds_um": [-width / 2, width / 2, -height / 2, height / 2],
        },
        "modes": modes,
        "capability_limitations": ["fake producer fixture"],
    }
    (bundle / "result.json").write_bytes(campaign.canonical_json_bytes(result))
    files = {}
    for name in sorted(
        {"input.json", "environment.json", "mesh.msh", "fields.npz", "result.json", "solver.log"}
    ):
        data = (bundle / name).read_bytes()
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    producer_manifest = {
        "schema_version": 1,
        "case_id": input_record["case_id"],
        "fingerprint": fingerprint,
        "files": files,
    }
    (bundle / "manifest.json").write_bytes(
        json.dumps(producer_manifest, indent=2, sort_keys=True, allow_nan=False).encode("utf-8")
        + b"\n"
    )
    return bundle


def _analysis_fixture_seed(
    campaign_root: Path,
    scope: str,
    case_id: str | None,
    source_refs: list[dict[str, object]],
    *,
    suffix: str = "",
) -> tuple[str, dict[str, object]]:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_manifest = _load(campaign_root / "campaign-manifest.json")
    discriminator = f"{scope}:{case_id}:{suffix}".encode()
    micros = int(hashlib.sha256(discriminator).hexdigest()[:8], 16) % 1_000_000
    created_at = f"2026-08-23T12:34:56.{micros:06d}Z"
    campaign_ref = campaign.file_ref(campaign_root, campaign_root / "campaign-manifest.json")
    inventory: list[dict[str, object]] = []
    seen: set[bytes] = set()
    for reference in [campaign_ref, *source_refs]:
        identity = campaign.canonical_json_bytes(reference)
        if identity not in seen:
            inventory.append(reference)
            seen.add(identity)
    inventory.sort(key=lambda reference: str(reference["relative_path"]).encode("utf-8"))
    seed = {
        "schema_version": 1,
        "kind": "progressive-s1-analysis-seed",
        "campaign_id": campaign_manifest["campaign_id"],
        "created_at_utc": created_at,
        "scope": {"kind": scope, "case_id": case_id},
        "parent_analysis_manifest": None,
        "termination_request": None,
        "analysis_code_inventory": json.loads(
            json.dumps(campaign_manifest["campaign_seed"]["campaign_code_inventory"])
        ),
        "source_inventory": inventory,
    }
    analysis_id = (
        "s1a-"
        + campaign._compact_utc(created_at)
        + "-"
        + hashlib.sha256(campaign.canonical_json_bytes(seed)).hexdigest()
    )
    return analysis_id, seed


def _write_anchor_analysis(campaign_root: Path, *, suffix: str = "") -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign

    analysis_id, seed = _analysis_fixture_seed(
        campaign_root, "anchor", None, [], suffix=suffix
    )
    root = campaign_root / "analyses" / analysis_id
    root.mkdir(parents=True)
    decision_payload = {
        "schema_version": 1,
        "kind": "progressive-s1-anchor-decision",
        "campaign_id": _load(campaign_root / "campaign-manifest.json")["campaign_id"],
        "analysis_id": analysis_id,
        "case_id": "s1-rectangle-anchor",
        "conclusion": "accepted",
        "reason_code": "all-anchor-gates-passed",
        "gate_record_refs": [],
        "old_1c_comparison": {
            "reference_principal_real": 1.5129597347474169,
            "fine_principal_real": 1.5129597347474169,
            "absolute_difference": 0.0,
            "operator": "<=",
            "threshold": 0.003,
            "passed": True,
            "reason_code": "cross-producer-anchor-disagreement",
        },
        "claims_used": 4,
        "main_enabled": True,
    }
    decision = {
        **decision_payload,
        "decision_id": "s1ad-" + hashlib.sha256(campaign.canonical_json_bytes(decision_payload)).hexdigest(),
    }
    (root / "anchor-decision.json").write_bytes(campaign.canonical_json_bytes(decision))
    manifest = {
        "schema_version": 1,
        "kind": "progressive-s1-analysis-manifest",
        "campaign_id": decision_payload["campaign_id"],
        "analysis_id": analysis_id,
        "analysis_seed": seed,
        "output_inventory": [campaign.file_ref(campaign_root, root / "anchor-decision.json")],
    }
    (root / "analysis-manifest.json").write_bytes(campaign.canonical_json_bytes(manifest))
    return root


def _seed_finished_claim(
    campaign_root: Path,
    authorization: Path,
    phase: str,
    entry: Mapping[str, object],
    phase_parents: Mapping[str, object],
    *,
    accepted: bool,
    failure_bundle_status: str = "failed",
    failure_reason: str = "producer-bundle-incomplete",
    failure_outcome: str = "failed",
    failure_exit_code: int | None = 2,
    principal_effective_area_um2: float = 0.2,
    ledger: list[dict[str, dict[str, object]]] | None = None,
) -> dict[str, dict[str, object]]:
    from scripts import run_progressive_s1_cross_sections as campaign

    manifest = _load(campaign_root / "campaign-manifest.json")
    authorization_record = _load(authorization)
    if ledger is None:
        cache_key = str(campaign_root)
        cached = _SEEDED_LEDGER_CACHE.get(cache_key)
        event_count = len(list((campaign_root / "ledger/events").glob("*.json")))
        if cached is not None and event_count == sum(len(slot) for slot in cached):
            current_ledger = cached
        else:
            current_ledger = campaign._validated_ledger(campaign_root)
    else:
        cache_key = None
        current_ledger = ledger
    exact_phase_parents = phase_parents
    if phase == "main" and ledger is None:
        plan = _load(campaign_root / "invocation-plan.json")
        required = campaign._required_main_case_ids(current_ledger, plan)
        roots = _write_case_analysis_roots(
            campaign_root,
            suffix=f"-auto-main-parent-{len(current_ledger) + 1}",
            case_ids=frozenset(required),
            ledger=current_ledger,
        )
        anchor_reference = phase_parents["anchor_analysis_manifest"]
        anchor_root = campaign.validate_file_ref(
            campaign_root, anchor_reference
        ).parent
        exact_phase_parents = campaign._main_phase_parents(
            campaign_root,
            authorization,
            authorization_record,
            anchor_root,
            roots,
            current_ledger,
            plan,
        )
    claim, _ = campaign._reserve_claim(
        campaign_root,
        manifest,
        authorization_record,
        authorization,
        phase,
        entry,
        current_ledger,
        exact_phase_parents,
    )
    attempt_root = campaign_root / "attempts" / claim["attempt_id"]
    attempt_root.mkdir(parents=True, exist_ok=True)
    spawn_path = campaign._append_event(
        campaign_root,
        {
            "schema_version": 1,
            "kind": "spawn",
            "campaign_id": claim["campaign_id"],
            "ordinal": claim["ordinal"],
            "attempt_id": claim["attempt_id"],
            "claim_event_id": claim["event_id"],
            "claim_event_ref": campaign._event_ref(campaign_root, claim),
            "pid": 5000 + int(claim["ordinal"]),
            "spawned_at_utc": "2026-08-23T12:34:56.123456Z",
        },
    )
    spawn = _load(spawn_path)
    published = None
    if accepted:
        input_path = campaign.validate_file_ref(campaign_root, entry["input"])
        bundle = _write_producer_bundle(
            campaign_root,
            input_path,
            campaign_root / "bundles",
            distinct_fields=True,
            principal_neff=1.5129597347474169,
            principal_effective_area_um2=principal_effective_area_um2,
        )
        published = {
            "directory": {"relative_path": bundle.relative_to(campaign_root).as_posix()},
            "manifest": campaign.file_ref(campaign_root, bundle / "manifest.json"),
        }
    reason_code = None if accepted else failure_reason
    if accepted and entry["planned_id"] == "s1-rectangle-anchor--m1-coarse":
        audit_path = attempt_root / "anchor-seed-audit.json"
        audit_path.write_bytes(
            campaign.canonical_json_bytes(
                {
                    "schema_version": 1,
                    "kind": "progressive-s1-anchor-seed-contract",
                    "case_id": "s1-rectangle-anchor",
                    "level_id": entry["level_id"],
                    "manifest_sha256": published["manifest"]["sha256"],
                    "phi_rad": 0.731,
                    "common_window_um": [-1.9, 1.9, -1.9, 1.9],
                    "common_grid_points": [161, 81],
                    "modes": [{"raw_mode_index": index} for index in range(8)],
                    "passed": True,
                    "status": "accepted",
                    "reason_codes": [],
                }
            )
        )
        reason_code = campaign._encode_anchor_audit_reason(
            "passed", campaign.file_ref(campaign_root, audit_path)
        )
    finish = campaign._finish_payload(
        campaign_root,
        claim,
        spawn,
        started_at=campaign.time.monotonic(),
        outcome="completed" if accepted else failure_outcome,
        process_started=True,
        exit_code=0 if accepted else failure_exit_code,
        stdout="{}" if accepted else "",
        stderr="",
        producer_status="accepted" if accepted else None,
        bundle_status="accepted" if accepted else failure_bundle_status,
        published_bundle=published,
        quarantine_path=None,
        reason_code=reason_code,
    )
    finish_path = campaign._append_event(campaign_root, finish)
    slot = {"claim": claim, "spawn": spawn, "finish": _load(finish_path)}
    if cache_key is not None:
        _SEEDED_LEDGER_CACHE[cache_key] = [*current_ledger, slot]
    return slot


def _write_case_analysis_roots(
    campaign_root: Path,
    *,
    suffix: str = "",
    common_cases: frozenset[str] = frozenset(),
    case_ids: frozenset[str] | None = None,
    ledger: list[dict[str, dict[str, object]]] | None = None,
) -> list[Path]:
    from scripts import run_progressive_s1_cross_sections as campaign

    current_ledger = campaign._validated_ledger(campaign_root) if ledger is None else ledger
    manifest = _load(campaign_root / "campaign-manifest.json")
    roots: list[Path] = []
    selected_cases = (
        case_ids
        if case_ids is not None
        else frozenset(case for case in campaign.CASE_IDS if case != "s1-rectangle-anchor")
    )
    for case_id in sorted(selected_cases):
        source_inventory = [
            campaign._event_ref(campaign_root, slot["finish"])
            for slot in current_ledger
            if slot["claim"]["planned_id"].startswith(case_id + "--")
        ]
        analysis_id, seed = _analysis_fixture_seed(
            campaign_root,
            "case",
            case_id,
            source_inventory,
            suffix=suffix,
        )
        root = campaign_root / "analyses" / analysis_id
        root.mkdir(parents=True)
        common_records = []
        if case_id in common_cases:
            common_records.append(
                {
                    "case_id": case_id,
                    "common_failure_key": "artifact:file-set:v1",
                    "triggering_reason_codes": ["artifact-file-set-contract"],
                    "source_refs": [source_inventory[0]],
                }
            )
        qualification = {"case_id": case_id, "common_failure_evidence": common_records}
        (root / "qualification-evidence.json").write_bytes(campaign.canonical_json_bytes(qualification))
        record = {
            "schema_version": 1,
            "kind": "progressive-s1-analysis-manifest",
            "campaign_id": manifest["campaign_id"],
            "analysis_id": analysis_id,
            "analysis_seed": seed,
            "output_inventory": [campaign.file_ref(campaign_root, root / "qualification-evidence.json")],
        }
        (root / "analysis-manifest.json").write_bytes(campaign.canonical_json_bytes(record))
        roots.append(root)
    return roots


def _write_fixed_selection(
    campaign_root: Path,
    case_roots: list[Path],
    monkeypatch: pytest.MonkeyPatch,
    *,
    selected_count: int = 1,
    suffix: str = "",
) -> Path:
    from scripts import run_progressive_s1_cross_sections as campaign
    ledger = campaign._validated_ledger(campaign_root)
    anchor_refs = {
        campaign.canonical_json_bytes(
            slot["claim"]["phase_parent_refs"]["anchor_analysis_manifest"]
        ): slot["claim"]["phase_parent_refs"]["anchor_analysis_manifest"]
        for slot in ledger
        if slot["claim"].get("phase") == "main"
    }
    assert len(anchor_refs) == 1
    anchor_ref = next(iter(anchor_refs.values()))
    anchor_root = campaign.validate_file_ref(campaign_root, anchor_ref).parent
    discriminator = int(
        hashlib.sha256(("real-fixed:" + suffix).encode()).hexdigest()[:8], 16
    ) % 1_000_000
    monkeypatch.setattr(
        campaign,
        "_utc_now",
        lambda: f"2026-08-23T12:34:57.{discriminator:06d}Z",
    )
    root = campaign.analyse_campaign(
        campaign_root,
        campaign_root / "preflight/authoritative",
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    selection_path = root / "adaptive-selection.json"
    assert len(_load(selection_path)["selected"]) == selected_count
    return selection_path


def _seed_main_first_pass(
    campaign_root: Path,
    authorization: Path,
    anchor_analysis: Path,
    *,
    accepted: bool,
    adaptive_case_ids: frozenset[str] = frozenset(),
) -> list[Path]:
    """Replay main with the exact fresh completed-case roots at every claim."""
    from scripts import run_progressive_s1_cross_sections as campaign

    plan = _load(campaign_root / "invocation-plan.json")
    authorization_record = _load(authorization)
    roots: list[Path] = []
    ledger = campaign._validated_ledger(campaign_root)
    for index, entry in enumerate(
        [item for item in plan["mandatory"] if item["phase"] == "main"], start=1
    ):
        required = tuple(campaign._required_main_case_ids(ledger, plan))
        if required:
            roots = _write_case_analysis_roots(
                campaign_root,
                suffix=f"-main-parent-{index}",
                case_ids=frozenset(required),
                ledger=ledger,
            )
        else:
            roots = []
        parents = campaign._main_phase_parents(
            campaign_root,
            authorization,
            authorization_record,
            anchor_analysis,
            roots,
            ledger,
            plan,
        )
        sensitive_rank = (
            sorted(adaptive_case_ids).index(str(entry["case_id"])) + 1
            if str(entry["case_id"]) in adaptive_case_ids
            else None
        )
        ledger.append(_seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            parents,
            accepted=accepted,
            principal_effective_area_um2=(
                0.22 + 0.01 * sensitive_rank
                if sensitive_rank is not None
                and entry["level_id"] in {"m1-fine", "d6-fine"}
                else 0.2
            ),
            ledger=ledger,
        ))
    return _write_case_analysis_roots(
        campaign_root,
        suffix="-main-final",
        case_ids=frozenset(set(campaign.CASE_IDS) - {"s1-rectangle-anchor"}),
        ledger=ledger,
    )


def _seed_retry_ready_main_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path, list[Path]]:
    campaign_root, main_authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    roots = _seed_main_first_pass(
        campaign_root,
        main_authorization,
        anchor_analysis,
        accepted=False,
    )
    return campaign_root, main_authorization, anchor_analysis, roots


def _seed_main_ready_campaign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    anchor_authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    plan = _load(campaign_root / "invocation-plan.json")
    anchor_record = _load(anchor_authorization)
    anchor_parents = campaign._anchor_phase_parents(
        campaign_root, anchor_authorization, anchor_record
    )
    for entry in [item for item in plan["mandatory"] if item["phase"] == "anchor"]:
        _seed_finished_claim(
            campaign_root,
            anchor_authorization,
            "anchor",
            entry,
            anchor_parents,
            accepted=True,
        )
    anchor_analysis = campaign.analyse_campaign(
        campaign_root, preflight_root, "anchor"
    )
    message = tmp_path / "main-authorization.txt"
    message.write_text("Approve main/adaptive S1, at most 30 more claims.\n", encoding="utf-8")
    main_authorization = campaign.authorize_campaign(
        campaign_root,
        preflight_root,
        "main",
        message,
        30,
        anchor_analysis,
    )
    return campaign_root, main_authorization, anchor_analysis


def _seed_complete_main_campaign(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    adaptive_case_ids: frozenset[str] = frozenset(),
) -> tuple[Path, Path, Path, list[Path]]:
    """Seed immutable accepted events only; this helper never invokes the producer."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    roots = _seed_main_first_pass(
        campaign_root,
        authorization,
        anchor_analysis,
        accepted=True,
        adaptive_case_ids=adaptive_case_ids,
    )
    return campaign_root, authorization, anchor_analysis, roots


@pytest.mark.parametrize(
    "mutation",
    ("duplicate-check", "forged-geometry", "forged-lineage-gate", "nested-extra-key"),
)
def test_authorization_rejects_rehashed_semantically_forged_accepted_preflight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    """Content hashes cannot turn duplicate or semantically false nested evidence into authority."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    report_path = preflight_root / "preflight-report.json"
    report = _load(report_path)
    if mutation == "duplicate-check":
        report["checks"][1] = json.loads(json.dumps(report["checks"][0]))
    elif mutation == "forged-geometry":
        report["geometry_audit"][0]["realized_area_um2"] += 0.01
    elif mutation == "forged-lineage-gate":
        report["lineage_audit"]["gates"][0]["expected"] = "forged"
    else:
        report["checks"][0]["alternate"] = None
    report_path.write_bytes(campaign.canonical_json_bytes(report))
    _rehash_preflight_authority(campaign_root)
    message = tmp_path / "authorization.txt"
    message.write_text("Approve S1 rectangle anchor, at most 4 claims.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="preflight|check|geometry|lineage"):
        campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)


@pytest.mark.parametrize("mutation", ("duplicate-check", "forged-geometry", "status"))
def test_blocked_preflight_still_rejects_rehashed_nested_semantic_forgery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    """Blocked authority preserves exact nested evidence; it is not a schema escape hatch."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runner = _FakeRunner(missing_output="effective_area")
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report_path = preflight_root / "preflight-report.json"
    report = _load(report_path)
    assert report["status"] == "blocked"
    if mutation == "duplicate-check":
        report["checks"][1] = json.loads(json.dumps(report["checks"][0]))
    elif mutation == "forged-geometry":
        report["geometry_audit"][0]["realized_area_um2"] += 0.01
    else:
        report["blocker_reason"] = "invented-blocker"
    seed = {key: value for key, value in report.items() if key != "preflight_id"}
    report["preflight_id"] = (
        "s1p-"
        + campaign._compact_utc(report["created_at_utc"])
        + "-"
        + hashlib.sha256(campaign.canonical_json_bytes(seed)).hexdigest()
    )
    report_path.write_bytes(campaign.canonical_json_bytes(report))
    _rehash_preflight_authority(campaign_root)

    with pytest.raises(ValueError, match="preflight|check|geometry|blocker"):
        campaign._validate_preflight(
            campaign_root, preflight_root, require_accepted=False
        )


def test_blocked_audit_exception_rejects_rehashed_observed_lineage_forgery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Audit-exception evidence has one exact null observed-lineage record."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)

    def fail_lineage(*_: object) -> object:
        raise RuntimeError("synthetic lineage audit failure")

    monkeypatch.setattr(campaign, "_lineage_audit", fail_lineage)
    preflight_root = _preflight(campaign_root, monkeypatch)
    report_path = preflight_root / "preflight-report.json"
    report = _load(report_path)
    assert report["status"] == "blocked"
    assert report["lineage_audit"]["gates"][0]["name"] == "audit-exception"
    report["lineage_audit"]["observed"]["head_commit"] = "0" * 40
    seed = {key: value for key, value in report.items() if key != "preflight_id"}
    report["preflight_id"] = (
        "s1p-"
        + campaign._compact_utc(report["created_at_utc"])
        + "-"
        + hashlib.sha256(campaign.canonical_json_bytes(seed)).hexdigest()
    )
    report_path.write_bytes(campaign.canonical_json_bytes(report))
    _rehash_preflight_authority(campaign_root)

    with pytest.raises(ValueError, match="audit exception|lineage"):
        campaign._validate_preflight(
            campaign_root, preflight_root, require_accepted=False
        )


@pytest.mark.parametrize("field", ("claimed_at_utc", "spawned_at_utc", "finished_at_utc"))
def test_historical_ledger_rejects_noncanonical_event_timestamps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    """Immutable event timestamps use the one canonical UTC wire format."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    plan = _load(campaign_root / "invocation-plan.json")
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, _load(authorization)
    )
    _seed_finished_claim(
        campaign_root,
        authorization,
        "anchor",
        next(item for item in plan["mandatory"] if item["phase"] == "anchor"),
        parents,
        accepted=False,
    )
    event_kind = {
        "claimed_at_utc": "claim",
        "spawned_at_utc": "spawn",
        "finished_at_utc": "finish",
    }[field]
    event_path = next(
        path
        for path in (campaign_root / "ledger/events").iterdir()
        if _load(path)["kind"] == event_kind
    )
    event = _load(event_path)
    event[field] = "2026-08-23 12:34:56Z"
    event["event_id"] = campaign._event_payload_id(event)
    replacement = event_path.with_name(event["event_id"] + ".json")
    event_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(event))
    with pytest.raises(ValueError, match="timestamp"):
        campaign._validated_ledger(campaign_root)


def test_authorization_schema_binds_the_exact_accepted_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing the accepted preflight or an authorization limit cannot authorize a claim."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "authorization.txt"
    message.write_text("Approve S1 rectangle anchor, at most 4 claims.\n", encoding="utf-8")
    path = campaign.authorize_campaign(
        campaign_root,
        preflight_root,
        "anchor",
        message,
        4,
    )
    record = _load(path)
    assert set(record) == {
        "schema_version",
        "kind",
        "campaign_id",
        "campaign_root",
        "stage",
        "allowed_actions",
        "preflight_id",
        "preflight_report",
        "anchor_analysis_manifest",
        "anchor_decision",
        "claim_count_before",
        "max_new_claims",
        "campaign_claim_ceiling",
        "authorization_message_utf8",
        "authorization_message_sha256",
        "authorized_at_utc",
        "authorization_id",
    }
    assert record["stage"] == "anchor"
    assert record["allowed_actions"] == ["run-next:anchor"]
    assert record["claim_count_before"] == 0
    assert record["max_new_claims"] == 4
    assert record["campaign_claim_ceiling"] == 4
    assert record["anchor_analysis_manifest"] is None
    assert record["anchor_decision"] is None
    assert record["preflight_report"] == campaign.file_ref(
        campaign_root, preflight_root / "preflight-report.json"
    )
    payload = {key: value for key, value in record.items() if key != "authorization_id"}
    assert record["authorization_id"] == "s1auth-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    with pytest.raises(ValueError, match="max_new_claims"):
        campaign.authorize_campaign(campaign_root, preflight_root, "main", message, 29)


def test_authorization_rejects_rehashed_noncanonical_utc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid content ID cannot bless a noncanonical authorization timestamp."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    path = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    record = _load(path)
    record["authorized_at_utc"] = "2026-08-23 12:34:56Z"
    payload = {key: value for key, value in record.items() if key != "authorization_id"}
    record["authorization_id"] = "s1auth-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    path.write_bytes(campaign.canonical_json_bytes(record))

    with pytest.raises(ValueError, match="authorization timestamp"):
        campaign._validate_authorization(campaign_root, path, "anchor")


def test_termination_schema_freezes_zero_claim_tail_and_blocks_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A published stop request has a null zero-claim tail and permanently closes authorization."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "stop.txt"
    message.write_text("Stop this campaign now.\n", encoding="utf-8")
    path = campaign.terminate_campaign(campaign_root, preflight_root, message)
    record = _load(path)
    assert set(record) == {
        "schema_version",
        "kind",
        "campaign_id",
        "preflight_report",
        "ledger_tail",
        "phase_at_request",
        "claims_at_request",
        "termination_message_utf8",
        "termination_message_sha256",
        "requested_at_utc",
        "termination_id",
    }
    assert record["ledger_tail"] is None
    assert record["claims_at_request"] == 0
    assert record["phase_at_request"] == "anchor"
    with pytest.raises(ValueError, match="termination"):
        campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)


def test_termination_rejects_rehashed_noncanonical_utc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid content ID cannot bless a noncanonical termination timestamp."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "stop-noncanonical.txt"
    message.write_text("Stop this campaign now.\n", encoding="utf-8")
    path = campaign.terminate_campaign(campaign_root, preflight_root, message)
    record = _load(path)
    record["requested_at_utc"] = "2026-08-23T12:34:56Z"
    payload = {key: value for key, value in record.items() if key != "termination_id"}
    record["termination_id"] = "s1term-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    path.write_bytes(campaign.canonical_json_bytes(record))

    with pytest.raises(ValueError, match="termination request timestamp"):
        campaign._validated_termination_request(
            campaign_root,
            campaign.file_ref(campaign_root, preflight_root / "preflight-report.json"),
            [],
        )


def test_phase_gate_rejects_missing_authorization_before_popen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A phase cannot reserve a claim without its exact immutable authorization."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    _preflight(campaign_root, monkeypatch)
    popen = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", popen)
    with pytest.raises((FileNotFoundError, ValueError), match="authorization"):
        campaign.run_next(campaign_root, "anchor", campaign_root / "missing.json")
    assert popen.calls == []


def test_authorization_rejects_blocked_alternate_and_unbound_phase_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the fixed accepted preflight and authorization-bound analysis can release Popen."""
    from scripts import run_progressive_s1_cross_sections as campaign

    blocked_runner = _FakeRunner(missing_geometry="circular")
    blocked_root = _materialize(tmp_path / "blocked", monkeypatch, runner=blocked_runner)
    blocked_preflight = _preflight(blocked_root, monkeypatch, blocked_runner)
    message = tmp_path / "blocked-authorization.txt"
    message.write_text("This must not authorize blocked evidence.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="blocked"):
        campaign.authorize_campaign(blocked_root, blocked_preflight, "anchor", message, 4)

    accepted_root = _materialize(tmp_path / "alternate", monkeypatch)
    accepted_preflight = _preflight(accepted_root, monkeypatch)
    alternate = tmp_path / "alternate-preflight-copy"
    shutil.copytree(accepted_preflight, alternate)
    with pytest.raises(ValueError, match="fixed authority"):
        campaign.authorize_campaign(accepted_root, alternate, "anchor", message, 4)

    campaign_root, authorization, bound_anchor = _seed_main_ready_campaign(
        tmp_path / "parents", monkeypatch
    )
    monkeypatch.setattr(
        campaign, "_utc_now", lambda: "2026-08-23T12:34:57.123456Z"
    )
    alternate_anchor = campaign.analyse_campaign(
        campaign_root,
        campaign_root / "preflight/authoritative",
        "anchor",
    )
    assert alternate_anchor != bound_anchor
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="alternate anchor analysis"):
        campaign.run_next(
            campaign_root,
            "main",
            authorization,
            alternate_anchor,
        )
    assert never.calls == []


def test_nonzero_termination_binds_exact_current_finish_and_blocks_new_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stop after work freezes the last finish rather than a mutable count or bare event ID."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "failed")))
    finish_path = campaign.run_next(campaign_root, "anchor", authorization)
    finish = _load(finish_path)
    message = tmp_path / "stop-after-one.txt"
    message.write_text("Stop after the first terminal attempt.\n", encoding="utf-8")
    termination = _load(campaign.terminate_campaign(campaign_root, preflight_root, message))
    assert termination["claims_at_request"] == 1
    assert termination["phase_at_request"] == "anchor"
    assert termination["ledger_tail"] == campaign._event_ref(campaign_root, finish)
    campaign.validate_file_ref(campaign_root, termination["ledger_tail"])
    payload = {key: value for key, value in termination.items() if key != "termination_id"}
    assert termination["termination_id"] == "s1term-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="termination"):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert never.calls == []


@pytest.mark.parametrize("boundary", ["before-link", "after-link"])
def test_termination_publication_crash_boundaries_are_atomic_and_no_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    """Either side of the hard-link point exposes exactly zero or one complete stop record."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "atomic-termination.txt"
    message.write_text("Stop atomically.\n", encoding="utf-8")
    target = campaign_root / "frozen-inputs/termination-request.json"
    real_link = campaign.os.link
    real_fsync_directory = campaign._fsync_directory

    def crash_after_link(path: Path) -> None:
        if Path(path) == target.parent:
            raise RuntimeError("injected after termination link")
        real_fsync_directory(path)

    if boundary == "before-link":
        monkeypatch.setattr(
            campaign.os,
            "link",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                RuntimeError("injected before termination link")
            ),
        )
    else:
        monkeypatch.setattr(campaign, "_fsync_directory", crash_after_link)
    with pytest.raises(RuntimeError, match=f"{boundary.replace('-', ' termination ')}"):
        campaign.terminate_campaign(campaign_root, preflight_root, message)
    if boundary == "before-link":
        assert not target.exists()
        monkeypatch.setattr(campaign.os, "link", real_link)
        assert campaign.terminate_campaign(campaign_root, preflight_root, message) == target
        assert set(_load(target)) == campaign.TERMINATION_KEYS
        return
    record = _load(target)
    assert set(record) == campaign.TERMINATION_KEYS
    before = target.read_bytes()
    monkeypatch.setattr(campaign, "_fsync_directory", real_fsync_directory)
    with pytest.raises(FileExistsError):
        campaign.terminate_campaign(campaign_root, preflight_root, message)
    assert target.read_bytes() == before


def test_claim_precedes_spawn_and_spawn_precedes_communicate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Moving either append after its external side effect would make crash recovery dishonest."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def spawn(args: list[str], kwargs: dict[str, object]) -> _FakeProcess:
        claims = list((campaign_root / "ledger/events").glob("*claim*.json"))
        assert len(claims) == 1
        assert kwargs["start_new_session"] is True
        assert len(kwargs["pass_fds"]) == 1

        def communicated() -> None:
            assert len(list((campaign_root / "ledger/events").glob("*spawn*.json"))) == 1

        return _FakeProcess(2, "", "input validation failed", communicated)

    popen = _FakePopen(spawn)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    finish_path = campaign.run_next(campaign_root, "anchor", authorization)
    events = [_load(path) for path in (campaign_root / "ledger/events").glob("*.json")]
    claim = next(event for event in events if event["kind"] == "claim")
    spawn_event = next(event for event in events if event["kind"] == "spawn")
    finish = _load(finish_path)
    assert set(claim) == campaign.CLAIM_EVENT_KEYS
    assert set(spawn_event) == campaign.SPAWN_EVENT_KEYS
    assert set(finish) == campaign.FINISH_EVENT_KEYS
    assert claim["ledger_tail"] is None
    assert claim["attempt_number"] == 1
    assert claim["retry_parent"] is None
    assert claim["command"] == popen.calls[0][0]
    assert finish["process_started"] is True
    assert finish["exit_code"] == 2
    assert finish["outcome"] == "failed"
    assert finish["bundle_status"] == "failed"


def test_term_is_forwarded_to_the_child_process_group_and_recorded_as_interrupted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The parent preserves campaign recovery semantics while forwarding user interruption."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    forwarded: list[tuple[int, int]] = []
    monkeypatch.setattr(
        campaign.os,
        "killpg",
        lambda pid, signum: forwarded.append((int(pid), int(signum))),
    )
    process = _FakeProcess(
        2,
        "",
        "interrupted",
        lambda: os.kill(os.getpid(), campaign.signal.SIGTERM),
    )
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(process))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert forwarded == [(process.pid, int(campaign.signal.SIGTERM))]
    assert finish["outcome"] == "interrupted"
    assert finish["process_started"] is True
    assert finish["reason_code"] == f"forwarded-signal-{int(campaign.signal.SIGTERM)}"


def test_recover_closes_an_unfinished_claim_without_rerunning_producer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash after reservation consumes the claim and recovery never calls the producer again."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def crash_after_claim(_: list[str], __: dict[str, object]) -> object:
        raise SystemExit("injected parent crash")

    popen = _FakePopen(crash_after_claim)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    with pytest.raises(SystemExit, match="injected"):
        campaign.run_next(campaign_root, "anchor", authorization)
    claim = _load(next((campaign_root / "ledger/events").glob("*claim*.json")))
    assert not list((campaign_root / "ledger/events").glob("*finish*.json"))
    no_spawn = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", no_spawn)
    with pytest.raises(ValueError, match="recovery-required"):
        campaign.run_next(campaign_root, "anchor", authorization)
    finish_path = campaign.recover_attempt(campaign_root, claim["attempt_id"])
    finish = _load(finish_path)
    assert finish["outcome"] == "interrupted"
    assert finish["process_started"] is None
    assert finish["exit_code"] is None
    assert no_spawn.calls == []


@pytest.mark.parametrize(
    ("crash_boundary", "expected_counts", "expected_started"),
    [
        (
            "before-spawn-event",
            {
                "claims": 1,
                "confirmed_process_starts": 0,
                "indeterminate_process_starts": 1,
                "retries": 0,
            },
            None,
        ),
        (
            "after-spawn-event",
            {
                "claims": 1,
                "confirmed_process_starts": 1,
                "indeterminate_process_starts": 0,
                "retries": 0,
            },
            True,
        ),
    ],
)
def test_spawn_event_crash_boundaries_keep_start_counts_honest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crash_boundary: str,
    expected_counts: dict[str, int],
    expected_started: bool | None,
) -> None:
    """The ledger reports proof, not a guessed exact process count, on either crash boundary."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    if crash_boundary == "before-spawn-event":
        real_append = campaign._append_event

        def crash_on_spawn(root: Path, payload: Mapping[str, object]) -> Path:
            if payload.get("kind") == "spawn":
                raise SystemExit("crash before spawn event")
            return real_append(root, payload)

        monkeypatch.setattr(campaign, "_append_event", crash_on_spawn)
        process = _FakeProcess(2, "", "not observed")
    else:
        process = _FakeProcess(
            2,
            "",
            "not observed",
            lambda: (_ for _ in ()).throw(SystemExit("crash after spawn event")),
        )
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(process))
    with pytest.raises(SystemExit, match="spawn event"):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert campaign.execution_counts(campaign_root) == expected_counts
    attempt_id = campaign._validated_ledger(campaign_root)[0]["claim"]["attempt_id"]
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    finish = _load(campaign.recover_attempt(campaign_root, attempt_id))
    assert finish["process_started"] is expected_started
    assert finish["exit_code"] is None
    assert finish["outcome"] == "interrupted"
    assert never.calls == []


def test_popen_failure_is_confirmed_pre_spawn_and_does_not_become_indeterminate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ordinary Popen exception is a known non-start, while its claim remains charged."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def fail_popen(_: list[str], __: dict[str, object]) -> object:
        raise OSError("exec failed")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(fail_popen))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["process_started"] is False
    assert finish["spawn_event_ref"] is None
    assert finish["exit_code"] is None
    assert finish["reason_code"] == "spawn-failed"
    assert campaign.execution_counts(campaign_root) == {
        "claims": 1,
        "confirmed_process_starts": 0,
        "indeterminate_process_starts": 0,
        "retries": 0,
    }


@pytest.mark.parametrize("tampered_field", ["relative_path", "bytes", "sha256"])
def test_hash_bound_claim_ref_tamper_blocks_downstream_before_popen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tampered_field: str
) -> None:
    """Path, byte-count, and digest are all authentication fields, not informational metadata."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "failed")))
    campaign.run_next(campaign_root, "anchor", authorization)
    spawn_path = next((campaign_root / "ledger/events").glob("*spawn*.json"))
    spawn = _load(spawn_path)
    if tampered_field == "relative_path":
        spawn["claim_event_ref"][tampered_field] = "campaign-manifest.json"
    elif tampered_field == "bytes":
        spawn["claim_event_ref"][tampered_field] += 1
    else:
        spawn["claim_event_ref"][tampered_field] = "0" * 64
    spawn["event_id"] = campaign._event_payload_id(spawn)
    replacement = spawn_path.with_name(spawn["event_id"] + ".json")
    spawn_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(spawn))
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert never.calls == []


@pytest.mark.parametrize("reference_name", ["claim_event_ref", "spawn_event_ref"])
@pytest.mark.parametrize("tampered_field", ["relative_path", "bytes", "sha256"])
def test_finish_reauthenticates_complete_claim_and_spawn_file_refs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reference_name: str,
    tampered_field: str,
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "failed")))
    finish_path = campaign.run_next(campaign_root, "anchor", authorization)
    finish = _load(finish_path)
    reference = finish[reference_name]
    assert isinstance(reference, dict)
    if tampered_field == "relative_path":
        reference[tampered_field] = "campaign-manifest.json"
    elif tampered_field == "bytes":
        reference[tampered_field] += 1
    else:
        reference[tampered_field] = "0" * 64
    finish["event_id"] = campaign._event_payload_id(finish)
    replacement = finish_path.with_name(finish["event_id"] + ".json")
    finish_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(finish))

    with pytest.raises(ValueError):
        campaign._validated_ledger(campaign_root)


def test_retry_parent_refs_fail_closed_for_identity_path_bytes_and_hash_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every RetryParentRefs field remains authenticated before any replacement spawn."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots = _seed_retry_ready_main_campaign(
        tmp_path, monkeypatch
    )
    planned_id = next(
        entry["planned_id"]
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    )

    def crash_after_retry_claim(_: list[str], __: dict[str, object]) -> object:
        raise SystemExit("retry claim frozen")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(crash_after_retry_claim))
    with pytest.raises(SystemExit, match="retry claim frozen"):
        campaign.retry_attempt(
            campaign_root, planned_id, authorization, anchor_analysis, roots
        )
    original_path = max(
        (campaign_root / "ledger/events").glob("*claim*.json"),
        key=lambda path: int(_load(path)["ordinal"]),
    )
    original_bytes = original_path.read_bytes()
    mutations = [
        ("attempt_id", None),
        ("claim_event", "relative_path"),
        ("claim_event", "bytes"),
        ("claim_event", "sha256"),
        ("finish_event", "relative_path"),
        ("finish_event", "bytes"),
        ("finish_event", "sha256"),
    ]
    for parent_field, reference_field in mutations:
        claim = json.loads(original_bytes)
        if reference_field is None:
            claim["retry_parent"][parent_field] += "-alternate"
        elif reference_field == "relative_path":
            claim["retry_parent"][parent_field][reference_field] = "campaign-manifest.json"
        elif reference_field == "bytes":
            claim["retry_parent"][parent_field][reference_field] += 1
        else:
            claim["retry_parent"][parent_field][reference_field] = "0" * 64
        claim["event_id"] = campaign._event_payload_id(claim)
        replacement = original_path.with_name(claim["event_id"] + ".json")
        original_path.unlink()
        replacement.write_bytes(campaign.canonical_json_bytes(claim))
        with pytest.raises(ValueError):
            campaign._validated_ledger(campaign_root)
        replacement.unlink()
        original_path.write_bytes(original_bytes)


def test_self_consistent_older_finish_and_noncontinuous_ordinal_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-hashing old content cannot detach the next claim tail or invent an ordinal."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    record = _load(authorization)
    parents = campaign._anchor_phase_parents(campaign_root, authorization, record)
    entries = [
        entry
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "anchor"
    ]
    for entry in entries[:2]:
        _seed_finished_claim(
            campaign_root, authorization, "anchor", entry, parents, accepted=True
        )
    ledger = campaign._validated_ledger(campaign_root)
    old_finish = ledger[0]["finish"]
    old_path = campaign_root / "ledger/events" / f"{old_finish['event_id']}.json"
    altered = dict(old_finish)
    altered["duration_s"] = float(altered["duration_s"]) + 1.0
    altered["event_id"] = campaign._event_payload_id(altered)
    replacement = old_path.with_name(altered["event_id"] + ".json")
    original_bytes = old_path.read_bytes()
    old_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(altered))
    with pytest.raises(ValueError, match="tail|FileRef"):
        campaign._validated_ledger(campaign_root)

    replacement.unlink()
    old_path.write_bytes(original_bytes)
    ledger = campaign._validated_ledger(campaign_root)
    rogue = dict(ledger[-1]["finish"])
    rogue["ordinal"] = 99
    rogue["event_id"] = campaign._event_payload_id(rogue)
    rogue_path = campaign_root / "ledger/events" / f"{rogue['event_id']}.json"
    rogue_path.write_bytes(campaign.canonical_json_bytes(rogue))
    with pytest.raises(ValueError, match="ordinal"):
        campaign._validated_ledger(campaign_root)


def test_lock_contention_fails_closed_before_termination_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing flock to blocking or advisory-only would allow two campaign mutations to overlap."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "stop-while-active.txt"
    message.write_text("Stop.\n", encoding="utf-8")
    lock = (campaign_root / "ledger/run.lock").open("a+b")
    try:
        import fcntl

        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RuntimeError, match="lock is busy"):
            campaign.terminate_campaign(campaign_root, preflight_root, message)
    finally:
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        lock.close()
    assert not (campaign_root / "frozen-inputs/termination-request.json").exists()


def test_nonblocking_campaign_flock_has_exactly_one_cross_process_winner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A separately running command owns the same kernel lock and makes this command fail fast."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "cross-process-stop.txt"
    message.write_text("Stop only if the lock is free.\n", encoding="utf-8")
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()
    process = context.Process(
        target=_hold_campaign_lock_in_child,
        args=(str(campaign_root / "ledger/run.lock"), child_connection),
    )
    process.start()
    try:
        assert parent_connection.poll(5.0)
        assert parent_connection.recv() == "locked"
        with pytest.raises(RuntimeError, match="lock is busy"):
            campaign.terminate_campaign(campaign_root, preflight_root, message)
    finally:
        parent_connection.send("release")
        process.join(timeout=5.0)
    assert process.exitcode == 0
    assert not (campaign_root / "frozen-inputs/termination-request.json").exists()


@pytest.mark.parametrize("winner", ["authorize", "terminate"])
def test_actual_authorize_terminate_race_has_exactly_one_lock_winner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, winner: str
) -> None:
    """The two real command paths cannot both cross their state prechecks."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization_message = tmp_path / "race-authorize.txt"
    authorization_message.write_text("Authorize the anchor race winner.\n", encoding="utf-8")
    termination_message = tmp_path / "race-terminate.txt"
    termination_message.write_text("Terminate the race winner.\n", encoding="utf-8")
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()
    real_publish = campaign._publish_new_file

    def blocking_publish(target: Path, data: bytes) -> None:
        child_connection.send(("publishing", Path(target).name))
        assert child_connection.recv() == "release"
        real_publish(target, data)

    monkeypatch.setattr(campaign, "_publish_new_file", blocking_publish)
    authorize = lambda: campaign.authorize_campaign(
        campaign_root, preflight_root, "anchor", authorization_message, 4
    )
    terminate = lambda: campaign.terminate_campaign(
        campaign_root, preflight_root, termination_message
    )
    operation = authorize if winner == "authorize" else terminate
    loser = terminate if winner == "authorize" else authorize
    process = context.Process(
        target=_invoke_campaign_command_in_child,
        args=(operation, child_connection),
    )
    process.start()
    assert parent_connection.poll(5.0)
    assert parent_connection.recv() == (
        "publishing",
        "authorization-anchor.json" if winner == "authorize" else "termination-request.json",
    )
    with pytest.raises(RuntimeError, match="lock is busy"):
        loser()
    parent_connection.send("release")
    assert parent_connection.poll(5.0)
    assert parent_connection.recv()[0] == "ok"
    process.join(timeout=5.0)
    assert process.exitcode == 0
    authorization_target = campaign_root / "frozen-inputs/authorization-anchor.json"
    termination_target = campaign_root / "frozen-inputs/termination-request.json"
    assert authorization_target.exists() is (winner == "authorize")
    assert termination_target.exists() is (winner == "terminate")


@pytest.mark.parametrize("active_command", ["run-next", "retry"])
def test_actual_preflight_race_with_execution_has_one_nonblocking_winner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    active_command: str,
) -> None:
    """Preflight cannot overlap either initial execution or the deterministic retry path."""
    from scripts import run_progressive_s1_cross_sections as campaign

    if active_command == "run-next":
        campaign_root = _materialize(tmp_path, monkeypatch)
        preflight_root = _preflight(campaign_root, monkeypatch)
        authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
        operation = lambda: campaign.run_next(campaign_root, "anchor", authorization)
    else:
        campaign_root, authorization, anchor_analysis, roots = _seed_retry_ready_main_campaign(
            tmp_path, monkeypatch
        )
        planned_id = next(
            entry["planned_id"]
            for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
            if entry["phase"] == "main"
        )
        operation = lambda: campaign.retry_attempt(
            campaign_root, planned_id, authorization, anchor_analysis, roots
        )
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()

    def wait_during_communicate() -> None:
        child_connection.send("producer-started")
        assert child_connection.recv() == "release"

    monkeypatch.setattr(
        campaign,
        "_POPEN",
        _FakePopen(_FakeProcess(2, "", "fake failure", wait_during_communicate)),
    )
    process = context.Process(
        target=_invoke_campaign_command_in_child,
        args=(operation, child_connection),
    )
    process.start()
    assert parent_connection.poll(10.0)
    assert parent_connection.recv() == "producer-started"
    with pytest.raises(RuntimeError, match="lock is busy"):
        campaign.run_preflight(campaign_root)
    parent_connection.send("release")
    assert parent_connection.poll(10.0)
    assert parent_connection.recv()[0] == "ok"
    process.join(timeout=10.0)
    assert process.exitcode == 0
    assert len(campaign._validated_ledger(campaign_root)) == (
        1 if active_command == "run-next" else 31
    )


def test_run_next_validates_a_complete_bundle_and_publishes_it_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publishing before strict validation or the real anchor audit would expose untrusted evidence."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    audit_calls: list[float] = []
    real_audit = campaign.audit_anchor_seed_contract

    def audited(bundle: object, phi: float = 0.731) -> dict[str, object]:
        audit_calls.append(phi)
        return real_audit(bundle, phi=phi)

    monkeypatch.setattr(campaign, "audit_anchor_seed_contract", audited)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        assert args[0] == "bin/notes7-modes"
        assert args[1] == "solve"
        assert args[3] == "--output"
        bundle = _write_producer_bundle(
            campaign_root,
            Path(args[2]),
            Path(args[4]),
        )
        stdout = json.dumps(
            {
                "status": "accepted",
                "case_id": "s1-rectangle-anchor",
                "artifact_directory": str(bundle),
                "reference": None,
                "capability_limitations": ["fake producer fixture"],
            }
        )
        return _FakeProcess(0, stdout, "")

    popen = _FakePopen(produce)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    fingerprint = finish["published_bundle"]["directory"]["relative_path"].split("/")[-1]
    final_bundle = campaign_root / "bundles" / fingerprint
    assert audit_calls == [0.731]
    assert finish["outcome"] == "completed"
    assert finish["producer_status"] == "accepted"
    assert finish["bundle_status"] == "accepted"
    assert set(finish["published_bundle"]) == {"directory", "manifest"}
    assert finish["quarantine_path"] is None
    assert final_bundle.is_dir()
    assert set(path.name for path in final_bundle.iterdir()) == {
        "input.json",
        "environment.json",
        "mesh.msh",
        "fields.npz",
        "result.json",
        "solver.log",
        "manifest.json",
    }
    stdout_path = campaign.validate_file_ref(campaign_root, finish["stdout"])
    stderr_path = campaign.validate_file_ref(campaign_root, finish["stderr"])
    assert final_bundle not in stdout_path.parents
    assert final_bundle not in stderr_path.parents
    assert not Path(json.loads(stdout_path.read_text(encoding="utf-8"))["artifact_directory"]).exists()
    reason_prefix, encoded_ref = str(finish["reason_code"]).split(
        "|anchor-audit-file-ref=", 1
    )
    assert reason_prefix == "anchor-seed-contract-passed"
    audit_ref = json.loads(encoded_ref)
    assert set(audit_ref) == {"relative_path", "bytes", "sha256"}
    audit_path = campaign.validate_file_ref(campaign_root, audit_ref)
    audit = _load(audit_path)
    assert audit["passed"] is True
    assert len(audit["modes"]) == 8
    assert hashlib.sha256(audit_path.read_bytes()).hexdigest() == audit_ref["sha256"]


def test_historical_ledger_reauthenticates_anchor_audit_file_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deleting immutable Task 6 evidence invalidates the historical finish that cites it."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    audit_path = campaign_root / "attempts" / finish["attempt_id"] / "anchor-seed-audit.json"
    audit_path.unlink()
    with pytest.raises((FileNotFoundError, ValueError), match="anchor audit|FileRef|missing"):
        campaign._validated_ledger(campaign_root)


def test_new_claim_rejects_rehashed_tampered_historical_bundle_before_popen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid manifest hash is insufficient when a published member violates BundleEvidence."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    plan = _load(campaign_root / "invocation-plan.json")
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, _load(authorization)
    )
    first = next(item for item in plan["mandatory"] if item["phase"] == "anchor")
    _seed_finished_claim(
        campaign_root, authorization, "anchor", first, parents, accepted=True
    )
    slot = campaign._validated_ledger(campaign_root)[0]
    finish = slot["finish"]
    bundle_root = campaign_root / finish["published_bundle"]["directory"]["relative_path"]
    result_path = bundle_root / "result.json"
    result = _load(result_path)
    result["case_id"] = "s1-circle-equal-area"
    result_path.write_bytes(campaign.canonical_json_bytes(result))
    bundle_manifest_path = bundle_root / "manifest.json"
    bundle_manifest = _load(bundle_manifest_path)
    bundle_manifest["files"]["result.json"] = {
        "sha256": hashlib.sha256(result_path.read_bytes()).hexdigest(),
        "bytes": result_path.stat().st_size,
    }
    bundle_manifest_path.write_bytes(campaign.canonical_json_bytes(bundle_manifest))
    finish_path = campaign_root / "ledger/events" / f"{finish['event_id']}.json"
    finish["published_bundle"]["manifest"] = campaign.file_ref(
        campaign_root, bundle_manifest_path
    )
    finish["event_id"] = campaign._event_payload_id(finish)
    replacement = finish_path.with_name(finish["event_id"] + ".json")
    finish_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(finish))
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="bundle|mode|effective|result"):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert never.calls == []


@pytest.mark.parametrize("defect", ["path", "bytes", "sha256", "content"])
def test_anchor_audit_complete_file_ref_tamper_fails_historical_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    """Every FileRef authentication field remains live when the ledger is reloaded."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish_path = campaign.run_next(campaign_root, "anchor", authorization)
    finish = _load(finish_path)
    prefix, encoded = str(finish["reason_code"]).split(campaign.ANCHOR_AUDIT_MARKER, 1)
    reference = json.loads(encoded)
    audit_path = campaign_root / reference["relative_path"]
    if defect == "content":
        audit = _load(audit_path)
        audit["reason_codes"] = ["tampered"]
        audit_path.write_bytes(campaign.canonical_json_bytes(audit))
    else:
        if defect == "path":
            reference = campaign.file_ref(campaign_root, campaign_root / "campaign-manifest.json")
        elif defect == "bytes":
            reference["bytes"] += 1
        else:
            reference["sha256"] = "0" * 64
        finish["reason_code"] = (
            prefix
            + campaign.ANCHOR_AUDIT_MARKER
            + campaign.canonical_json_bytes(reference).decode("utf-8")
        )
        finish["event_id"] = campaign._event_payload_id(finish)
        replacement = finish_path.with_name(finish["event_id"] + ".json")
        finish_path.unlink()
        replacement.write_bytes(campaign.canonical_json_bytes(finish))
    with pytest.raises(ValueError, match="anchor audit"):
        campaign._validated_ledger(campaign_root)


def test_execution_task5_environment_comes_from_claim_bound_accepted_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later manifest/host observation cannot replace the environment authenticated by preflight."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    original_preflight = campaign._validate_preflight(campaign_root, preflight_root)
    expected_environment = original_preflight[1]["lineage_audit"]["expected"][
        "producer_environment"
    ]
    observed_environments: list[object] = []
    real_validate_bundle = campaign.validate_bundle

    def validate_with_source(
        path: Path, spec: object, producer_environment: Mapping[str, object]
    ) -> object:
        observed_environments.append(producer_environment)
        if producer_environment != expected_environment:
            raise AssertionError("Task 5 received a non-preflight producer environment")
        return real_validate_bundle(path, spec, producer_environment)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        altered_manifest = json.loads(json.dumps(original_preflight[0]))
        altered_manifest["lineage_expected"]["producer_environment"]["python"] = "9.9.9"
        monkeypatch.setattr(campaign, "_validated_manifest", lambda _root: altered_manifest)
        monkeypatch.setattr(
            campaign,
            "_validate_preflight",
            lambda _root, _preflight_root=None, require_accepted=True: original_preflight,
        )
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    monkeypatch.setattr(campaign, "validate_bundle", validate_with_source)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["bundle_status"] == "accepted"
    assert observed_environments == [expected_environment]


def test_recovery_task5_environment_follows_claim_preflight_ref_and_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recovery authenticates the claim's preflight lineage instead of consulting mutable context."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    original_preflight = campaign._validate_preflight(campaign_root, preflight_root)
    expected_environment = original_preflight[1]["lineage_audit"]["expected"][
        "producer_environment"
    ]

    def produce_then_crash(args: list[str], _: dict[str, object]) -> object:
        _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        raise SystemExit("recover from complete fake staging")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce_then_crash))
    with pytest.raises(SystemExit, match="complete fake staging"):
        campaign.run_next(campaign_root, "anchor", authorization)
    claim = campaign._validated_ledger(campaign_root)[0]["claim"]
    altered_manifest = json.loads(json.dumps(original_preflight[0]))
    altered_manifest["lineage_expected"]["producer_environment"]["python"] = "9.9.9"
    monkeypatch.setattr(campaign, "_validated_manifest", lambda _root: altered_manifest)
    monkeypatch.setattr(
        campaign,
        "_validate_preflight",
        lambda _root, _preflight_root=None, require_accepted=True: original_preflight,
    )
    observed_environments: list[object] = []
    real_validate_bundle = campaign.validate_bundle

    def validate_with_source(
        path: Path, spec: object, producer_environment: Mapping[str, object]
    ) -> object:
        observed_environments.append(producer_environment)
        if producer_environment != expected_environment:
            raise AssertionError("recovery used a non-preflight producer environment")
        return real_validate_bundle(path, spec, producer_environment)

    monkeypatch.setattr(campaign, "validate_bundle", validate_with_source)
    monkeypatch.setattr(campaign, "_POPEN", _NeverPopen())
    finish = _load(campaign.recover_attempt(campaign_root, claim["attempt_id"]))
    assert finish["outcome"] == "recovered-complete"
    assert observed_environments == [expected_environment]


def test_partial_staging_bundle_is_quarantined_and_stops_anchor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial producer directory must never become a bundle or permit another anchor spawn."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce_partial(args: list[str], _: dict[str, object]) -> _FakeProcess:
        fingerprint = _load(campaign_root / "invocation-plan.json")["mandatory"][0]["case_fingerprint"]
        bundle = Path(args[4]) / fingerprint
        bundle.mkdir(parents=True)
        shutil.copyfile(args[2], bundle / "input.json")
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": [],
                }
            ),
            "",
        )

    popen = _FakePopen(produce_partial)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["outcome"] == "failed"
    assert finish["bundle_status"] == "failed"
    assert finish["published_bundle"] is None
    quarantine = campaign_root / finish["quarantine_path"]["relative_path"]
    assert (quarantine / "input.json").is_file()
    assert not (campaign_root / "bundles").exists()
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="anchor.*terminal"):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert never.calls == []


@pytest.mark.parametrize("failed_index", [1, 2, 3], ids=("medium", "fine", "d6"))
def test_later_anchor_failure_is_terminal_before_every_subsequent_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed_index: int
) -> None:
    """The early-stop predicate applies identically after any accepted anchor prefix."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    anchor_entries = [
        entry
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "anchor"
    ]
    authorization_record = _load(authorization)
    parents = campaign._anchor_phase_parents(
        campaign_root,
        authorization,
        authorization_record,
    )
    for entry in anchor_entries[:failed_index]:
        _seed_finished_claim(
            campaign_root,
            authorization,
            "anchor",
            entry,
            parents,
            accepted=True,
        )
    popen = _FakePopen(_FakeProcess(127, "", "launcher failed"))
    monkeypatch.setattr(campaign, "_POPEN", popen)
    failed = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert failed["bundle_status"] == "failed"
    assert len(popen.calls) == 1
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="anchor.*terminal"):
        campaign.run_next(campaign_root, "anchor", authorization)
    assert never.calls == []


def test_complete_producer_rejected_anchor_is_validated_but_never_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid seven-file rejection is evidence, but cannot become usable anchor evidence."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    validation_calls: list[Path] = []
    real_validate = campaign.validate_bundle

    def validated(path: Path, *args: object, **kwargs: object) -> object:
        validation_calls.append(Path(path))
        return real_validate(path, *args, **kwargs)

    def reject(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(
            campaign_root,
            Path(args[2]),
            Path(args[4]),
            producer_status="rejected",
        )
        return _FakeProcess(
            1,
            json.dumps(
                {
                    "status": "rejected",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "producer rejected the anchor",
        )

    monkeypatch.setattr(campaign, "validate_bundle", validated)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(reject))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert len(validation_calls) == 1
    assert finish["outcome"] == "failed"
    assert finish["producer_status"] == "rejected"
    assert finish["bundle_status"] == "accepted"
    assert finish["published_bundle"] is None
    assert finish["quarantine_path"] is not None
    assert str(finish["reason_code"]).startswith(
        "producer-rejected:anchor-seed-contract-passed|anchor-audit-file-ref="
    )
    assert not (campaign_root / "bundles").exists()


@pytest.mark.parametrize("exit_code", [0, 1, 2, 127])
def test_absent_bundle_exit_matrix_fails_closed_and_preserves_process_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int
) -> None:
    """Neither a nominal exit nor a known launcher failure can substitute for seven files."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    stdout = json.dumps(
        {
            "status": "accepted" if exit_code == 0 else "rejected",
            "case_id": "s1-rectangle-anchor",
            "artifact_directory": "does-not-exist",
            "reference": None,
            "capability_limitations": [],
        }
    )
    monkeypatch.setattr(
        campaign,
        "_POPEN",
        _FakePopen(_FakeProcess(exit_code, stdout, f"exit {exit_code}")),
    )
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["outcome"] == "failed"
    assert finish["process_started"] is True
    assert finish["exit_code"] == exit_code
    assert finish["bundle_status"] == "failed"
    assert finish["published_bundle"] is None
    assert finish["reason_code"] == "producer-bundle-incomplete"
    assert campaign.validate_file_ref(campaign_root, finish["stderr"]).read_text(
        encoding="utf-8"
    ) == f"exit {exit_code}"


@pytest.mark.parametrize("stdout", ["", "{"])
def test_complete_bundle_with_missing_or_malformed_stdout_is_not_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdout: str
) -> None:
    """A complete artifact cannot authenticate missing or malformed producer provenance."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    audit_calls: list[float] = []
    real_audit = campaign.audit_anchor_seed_contract

    def audited(bundle: object, phi: float = 0.731) -> dict[str, object]:
        audit_calls.append(phi)
        return real_audit(bundle, phi=phi)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        return _FakeProcess(0, stdout, "")

    monkeypatch.setattr(campaign, "audit_anchor_seed_contract", audited)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["outcome"] == "failed"
    assert finish["bundle_status"] == "measurement-invalid"
    assert finish["published_bundle"] is None
    assert finish["quarantine_path"] is not None
    assert audit_calls == [0.731]
    assert str(finish["reason_code"]).startswith(
        "producer-output-invalid:anchor-seed-contract-passed|anchor-audit-file-ref="
    )


@pytest.mark.parametrize(
    ("reference", "limitations"),
    [
        ({}, ["fake producer fixture"]),
        (None, "fake producer fixture"),
        (None, [1]),
        (None, ["bogus but well typed"]),
    ],
    ids=("reference-object", "limitations-string", "limitations-item", "limitations-mismatch"),
)
def test_key_complete_stdout_must_match_validated_input_and_result_facts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reference: object,
    limitations: object,
) -> None:
    """Key completeness cannot authenticate false reference or capability facts."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": reference,
                    "capability_limitations": limitations,
                }
            ),
            "",
        )

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["outcome"] == "failed"
    assert finish["bundle_status"] == "measurement-invalid"
    assert finish["published_bundle"] is None
    assert finish["quarantine_path"] is not None
    assert str(finish["reason_code"]).startswith("producer-output-invalid:")


@pytest.mark.parametrize(
    "mutation",
    ("manifest-extra", "seed-extra", "parent-wrong-type", "unlisted-output"),
)
def test_consumed_analysis_parent_rejects_unknown_shapes_and_unbound_inventory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    """Runner parents use the fixed manifest/seed schema and exact output inventory."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    root = _write_anchor_analysis(campaign_root)
    path = root / "analysis-manifest.json"
    record = _load(path)
    if mutation == "manifest-extra":
        record["alternate_shape"] = None
    elif mutation == "seed-extra":
        record["analysis_seed"]["alternate_shape"] = None
    elif mutation == "parent-wrong-type":
        record["analysis_seed"]["parent_analysis_manifest"] = {}
    else:
        (root / "unlisted.json").write_bytes(campaign.canonical_json_bytes({"unexpected": True}))
    if mutation != "unlisted-output":
        path.write_bytes(campaign.canonical_json_bytes(record))

    with pytest.raises(ValueError):
        campaign._validate_analysis_manifest(campaign_root, root, "anchor")


def test_consumed_analysis_parent_recomputes_seed_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    root = _write_anchor_analysis(campaign_root)
    path = root / "analysis-manifest.json"
    record = _load(path)
    record["analysis_seed"]["created_at_utc"] = "2026-08-23T12:34:57.123456Z"
    path.write_bytes(campaign.canonical_json_bytes(record))

    with pytest.raises(ValueError, match="identity"):
        campaign._validate_analysis_manifest(campaign_root, root, "anchor")


def test_anchor_decision_rejects_self_consistent_alternate_id_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    root = _write_anchor_analysis(campaign_root)
    decision_path = root / "anchor-decision.json"
    decision = _load(decision_path)
    digest = hashlib.sha256(
        campaign.canonical_json_bytes(
            {key: value for key, value in decision.items() if key != "decision_id"}
        )
    ).hexdigest()
    decision["decision_id"] = "alternate-prefix-" + digest
    decision_path.write_bytes(campaign.canonical_json_bytes(decision))
    manifest_path = root / "analysis-manifest.json"
    manifest = _load(manifest_path)
    manifest["output_inventory"] = [campaign.file_ref(campaign_root, decision_path)]
    manifest_path.write_bytes(campaign.canonical_json_bytes(manifest))

    with pytest.raises(ValueError, match="decision ID"):
        campaign._validate_anchor_analysis(campaign_root, root)


def test_historical_claim_revalidates_exact_case_analysis_parent_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A re-hashed claim cannot turn an alternate-shape case analysis into history."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    plan = _load(campaign_root / "invocation-plan.json")
    entries = [entry for entry in plan["mandatory"] if entry["phase"] == "main"]
    first_case = entries[0]["case_id"]
    record = _load(authorization)
    parents = {
        "preflight_report": record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": record["anchor_analysis_manifest"],
        "anchor_decision": record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    for entry in [item for item in entries if item["case_id"] == first_case]:
        _seed_finished_claim(
            campaign_root, authorization, "main", entry, parents, accepted=False
        )
    case_root = _write_case_analysis_roots(
        campaign_root,
        suffix="-historical-shape",
        case_ids=frozenset({str(first_case)}),
    )[0]
    ledger = campaign._validated_ledger(campaign_root)
    exact_parents = campaign._main_phase_parents(
        campaign_root,
        authorization,
        record,
        anchor_analysis,
        [case_root],
        ledger,
        plan,
    )
    next_entry = campaign._first_unclaimed_entry(plan, ledger, "main")
    claim, _ = campaign._reserve_claim(
        campaign_root,
        _load(campaign_root / "campaign-manifest.json"),
        record,
        authorization,
        "main",
        next_entry,
        ledger,
        exact_parents,
    )
    claim_path = campaign_root / "ledger/events" / f"{claim['event_id']}.json"

    manifest_path = case_root / "analysis-manifest.json"
    alternate = _load(manifest_path)
    alternate["alternate_shape"] = None
    manifest_path.write_bytes(campaign.canonical_json_bytes(alternate))
    claim["phase_parent_refs"]["case_analysis_manifests"] = [
        campaign.file_ref(campaign_root, manifest_path)
    ]
    claim["event_id"] = campaign._event_payload_id(claim)
    replacement = claim_path.with_name(claim["event_id"] + ".json")
    claim_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(claim))

    with pytest.raises(ValueError, match="analysis manifest"):
        campaign._validated_ledger(campaign_root)


def test_historical_ledger_replays_exact_first_unclaimed_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rehashed claim cannot skip the first frozen main entry in immutable history."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, _ = _seed_main_ready_campaign(tmp_path, monkeypatch)
    plan = _load(campaign_root / "invocation-plan.json")
    entries = [item for item in plan["mandatory"] if item["phase"] == "main"]
    record = _load(authorization)
    parents = {
        "preflight_report": record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": record["anchor_analysis_manifest"],
        "anchor_decision": record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    _seed_finished_claim(
        campaign_root,
        authorization,
        "main",
        entries[1],
        parents,
        accepted=False,
    )
    with pytest.raises(ValueError, match="first unclaimed|order|planned"):
        campaign._validated_ledger(campaign_root)


def test_retry_accepts_only_the_first_eligible_main_id_and_binds_exact_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retry order or parent substitution would make the bounded sweep nondeterministic."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, case_roots = _seed_retry_ready_main_campaign(
        tmp_path, monkeypatch
    )
    plan = _load(campaign_root / "invocation-plan.json")
    main_ids = [entry["planned_id"] for entry in plan["mandatory"] if entry["phase"] == "main"]
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="first eligible"):
        campaign.retry_attempt(
            campaign_root,
            main_ids[1],
            authorization,
            anchor_analysis,
            case_roots,
        )
    assert never.calls == []
    popen = _FakePopen(_FakeProcess(2, "", "retry failed"))
    monkeypatch.setattr(campaign, "_POPEN", popen)
    finish_path = campaign.retry_attempt(
        campaign_root,
        main_ids[0],
        authorization,
        anchor_analysis,
        case_roots,
    )
    finish = _load(finish_path)
    ledger = campaign._validated_ledger(campaign_root)
    retry_claim = ledger[-1]["claim"]
    prior = next(slot for slot in ledger if slot["claim"]["planned_id"] == main_ids[0])
    assert retry_claim["attempt_number"] == 2
    assert set(retry_claim["retry_parent"]) == campaign.RETRY_PARENT_KEYS
    assert retry_claim["retry_parent"] == {
        "attempt_id": prior["claim"]["attempt_id"],
        "claim_event": campaign._event_ref(campaign_root, prior["claim"]),
        "finish_event": campaign._event_ref(campaign_root, prior["finish"]),
    }
    assert retry_claim["input_sha256"] == prior["claim"]["input_sha256"]
    assert retry_claim["case_fingerprint"] == prior["claim"]["case_fingerprint"]
    assert finish["bundle_status"] == "failed"
    assert len(popen.calls) == 1
    stale_guard = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", stale_guard)
    with pytest.raises(ValueError, match="stale"):
        campaign.retry_attempt(
            campaign_root,
            main_ids[1],
            authorization,
            anchor_analysis,
            case_roots,
        )
    assert stale_guard.calls == []


def test_main_first_pass_advances_after_failure_and_retry_waits_for_all_26(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only run-next advances the frozen first pass; retry cannot interrupt that sweep."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    ordered = [
        entry["planned_id"]
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    ]
    popen = _FakePopen(_FakeProcess(2, "", "first-pass failure"))
    monkeypatch.setattr(campaign, "_POPEN", popen)
    campaign.run_next(campaign_root, "main", authorization, anchor_analysis)
    campaign.run_next(campaign_root, "main", authorization, anchor_analysis)
    ledger = campaign._validated_ledger(campaign_root)
    main_claims = [slot["claim"] for slot in ledger if slot["claim"]["phase"] == "main"]
    assert [claim["planned_id"] for claim in main_claims] == ordered[:2]
    assert all(claim["attempt_number"] == 1 for claim in main_claims)
    assert len(popen.calls) == 2
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="first-pass terminal"):
        campaign.retry_attempt(
            campaign_root,
            ordered[0],
            authorization,
            anchor_analysis,
        )
    with pytest.raises(ValueError, match="anchor retry"):
        anchor_id = next(
            entry["planned_id"]
            for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
            if entry["phase"] == "anchor"
        )
        campaign.retry_attempt(campaign_root, anchor_id, authorization)
    assert never.calls == []


def test_complete_measurement_invalid_main_attempt_is_never_retry_eligible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The retry sweep skips complete invalid evidence and selects the next incomplete failure."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    plan = _load(campaign_root / "invocation-plan.json")
    main_entries = [entry for entry in plan["mandatory"] if entry["phase"] == "main"]
    authorization_record = _load(authorization)
    parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    for index, entry in enumerate(main_entries):
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            parents,
            accepted=False,
            failure_bundle_status="measurement-invalid" if index == 0 else "failed",
            failure_reason="artifact-manifest-contract" if index == 0 else "producer-bundle-incomplete",
        )
    roots = _write_case_analysis_roots(campaign_root, suffix="-measurement-invalid")
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="first eligible"):
        campaign.retry_attempt(
            campaign_root,
            main_entries[0]["planned_id"],
            authorization,
            anchor_analysis,
            roots,
        )
    assert never.calls == []
    popen = _FakePopen(_FakeProcess(2, "", "eligible retry"))
    monkeypatch.setattr(campaign, "_POPEN", popen)
    campaign.retry_attempt(
        campaign_root,
        main_entries[1]["planned_id"],
        authorization,
        anchor_analysis,
        roots,
    )
    assert len(popen.calls) == 1


def test_staging_rejects_duplicate_key_stdout_even_with_a_valid_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JSON last-key-wins parsing must not authenticate ambiguous producer provenance."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        stdout = (
            '{"status":"rejected","status":"accepted",'
            '"case_id":"s1-rectangle-anchor","artifact_directory":'
            + json.dumps(str(bundle))
            + "}"
        )
        return _FakeProcess(0, stdout, "")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    finish = _load(campaign.run_next(campaign_root, "anchor", authorization))
    assert finish["outcome"] == "failed"
    assert finish["bundle_status"] == "measurement-invalid"
    assert str(finish["reason_code"]).startswith(
        "producer-output-invalid:anchor-seed-contract-passed|anchor-audit-file-ref="
    )
    assert finish["published_bundle"] is None


def test_ledger_rejects_self_consistent_integer_process_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JSON integer 1 cannot masquerade as the exact boolean process_started type."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "failed")))
    finish_path = campaign.run_next(campaign_root, "anchor", authorization)
    finish = _load(finish_path)
    finish["process_started"] = 1
    finish["event_id"] = campaign._event_payload_id(finish)
    replacement = finish_path.with_name(finish["event_id"] + ".json")
    finish_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(finish))
    with pytest.raises(ValueError):
        campaign._validated_ledger(campaign_root)


@pytest.mark.parametrize(
    "mutation",
    ("completed-without-spawn", "recovered-with-exit", "failed-with-publication"),
)
def test_ledger_rejects_rehashed_illegal_finish_state_transition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    """Outcome, spawn proof, publication, exit and status fields form one closed table."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    entry = next(
        item
        for item in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if item["phase"] == "anchor"
    )
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, _load(authorization)
    )
    _seed_finished_claim(
        campaign_root, authorization, "anchor", entry, parents, accepted=True
    )
    events_root = campaign_root / "ledger/events"
    finish_path = next(path for path in events_root.iterdir() if _load(path)["kind"] == "finish")
    finish = _load(finish_path)
    if mutation == "completed-without-spawn":
        spawn_path = next(path for path in events_root.iterdir() if _load(path)["kind"] == "spawn")
        spawn_path.unlink()
        finish["spawn_event_ref"] = None
    elif mutation == "recovered-with-exit":
        finish["outcome"] = "recovered-complete"
    else:
        finish["outcome"] = "failed"
    finish["event_id"] = campaign._event_payload_id(finish)
    replacement = finish_path.with_name(finish["event_id"] + ".json")
    finish_path.unlink()
    replacement.write_bytes(campaign.canonical_json_bytes(finish))

    with pytest.raises(ValueError, match="finish|transition|publication|spawn|recovered"):
        campaign._validated_ledger(campaign_root)


def test_adaptive_phase_requires_fixed_selection_and_closed_main_retry_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adaptive work cannot begin from an alternate or pre-retry fixed snapshot."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots0 = _seed_retry_ready_main_campaign(
        tmp_path, monkeypatch
    )
    main_ids = [
        entry["planned_id"]
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    ]
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="retry sweep"):
        campaign.analyse_campaign(
            campaign_root,
            campaign_root / "preflight/authoritative",
            "fixed",
            parent_analysis_root=anchor_analysis,
            case_analysis_roots=roots0,
        )
    assert never.calls == []

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "retry 1")))
    campaign.retry_attempt(
        campaign_root, main_ids[0], authorization, anchor_analysis, roots0
    )
    roots1 = _write_case_analysis_roots(campaign_root, suffix="-retry1")
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "retry 2")))
    campaign.retry_attempt(
        campaign_root, main_ids[1], authorization, anchor_analysis, roots1
    )
    roots2 = _write_case_analysis_roots(campaign_root, suffix="-retry2")
    closed_root, closed_authorization, closed_anchor, closed_roots = (
        _seed_complete_main_campaign(
            tmp_path / "closed",
            monkeypatch,
            adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES,
        )
    )
    selection = _write_fixed_selection(
        closed_root,
        closed_roots,
        monkeypatch,
        selected_count=2,
        suffix="-post-retry",
    )
    popen = _FakePopen(_FakeProcess(2, "", "adaptive failed"))
    monkeypatch.setattr(campaign, "_POPEN", popen)
    finish = _load(
        campaign.run_next(
            closed_root,
            "adaptive",
            closed_authorization,
            closed_anchor,
            selection_path=selection,
        )
    )
    claim = campaign._validated_ledger(closed_root)[-1]["claim"]
    assert claim["phase"] == "adaptive"
    assert claim["phase_parent_refs"]["fixed_analysis_manifest"] == campaign.file_ref(
        closed_root, selection.parent / "analysis-manifest.json"
    )
    assert claim["phase_parent_refs"]["adaptive_selection"] == campaign.file_ref(
        closed_root, selection
    )
    assert claim["phase_parent_refs"]["case_analysis_manifests"] == []
    assert finish["bundle_status"] == "failed"
    assert len(popen.calls) == 1


def test_adaptive_selection_rejects_self_consistent_alternate_candidate_ranking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A content-valid selection cannot rewrite the frozen score that justified its chosen spec."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots = _seed_complete_main_campaign(
        tmp_path, monkeypatch, adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES
    )
    selection_path = _write_fixed_selection(
        campaign_root,
        roots,
        monkeypatch,
        selected_count=2,
        suffix="-candidate-tamper",
    )
    selection = _load(selection_path)
    selection["candidate_scores"][0]["kind"] = (
        "domain" if selection["selected"][0]["kind"] == "mesh" else "mesh"
    )
    payload = {key: value for key, value in selection.items() if key != "selection_id"}
    selection["selection_id"] = "s1sel-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    selection_path.write_bytes(campaign.canonical_json_bytes(selection))
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="candidate"):
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection_path,
        )
    assert never.calls == []


def test_adaptive_selection_recomputes_scores_from_fixed_qualification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Structurally valid top-two bytes cannot replace the Task7 result frozen by qualification."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots = _seed_complete_main_campaign(
        tmp_path, monkeypatch, adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES
    )
    selection_path = _write_fixed_selection(
        campaign_root,
        roots,
        monkeypatch,
        selected_count=2,
        suffix="-fixed-evidence-score-tamper",
    )
    selection = _load(selection_path)
    selection["candidate_scores"][0]["mesh_score"] += 1.0
    selection["candidate_scores"][0]["score"] += 1.0
    payload = {key: value for key, value in selection.items() if key != "selection_id"}
    selection["selection_id"] = "s1sel-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    selection_path.write_bytes(campaign.canonical_json_bytes(selection))
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="fixed qualification|candidate scores"):
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection_path,
        )
    assert never.calls == []


def test_adaptive_selection_rejects_rehashed_incomplete_fixed_qualification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fixed qualification must remain the full seven-case engine projection."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_analysis, roots = _seed_complete_main_campaign(
        tmp_path, monkeypatch
    )
    fixed_root = campaign.analyse_campaign(
        campaign_root,
        campaign_root / "preflight/authoritative",
        "fixed",
        parent_analysis_root=anchor_analysis,
        case_analysis_roots=roots,
    )
    campaign._validate_adaptive_selection(
        campaign_root,
        fixed_root / "adaptive-selection.json",
        campaign._validated_ledger(campaign_root),
        _load(campaign_root / "invocation-plan.json"),
    )
    qualification_path = fixed_root / "qualification-evidence.json"
    qualification = _load(qualification_path)
    assert len(qualification["case_records"]) == 7
    qualification["case_records"].pop()
    qualification_path.write_bytes(campaign.canonical_json_bytes(qualification))
    manifest_path = fixed_root / "analysis-manifest.json"
    manifest = _load(manifest_path)
    manifest["output_inventory"] = [
        campaign.file_ref(campaign_root, qualification_path)
        if ref["relative_path"].endswith("/qualification-evidence.json")
        else ref
        for ref in manifest["output_inventory"]
    ]
    manifest_path.write_bytes(campaign.canonical_json_bytes(manifest))
    selection_path = fixed_root / "adaptive-selection.json"
    selection = _load(selection_path)
    selection["source_analysis_manifest"] = campaign.file_ref(
        campaign_root, manifest_path
    )
    payload = {key: value for key, value in selection.items() if key != "selection_id"}
    selection["selection_id"] = "s1sel-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    selection_path.write_bytes(campaign.canonical_json_bytes(selection))

    with pytest.raises(ValueError, match="fixed qualification|seven|recomputed|output"):
        campaign._validate_adaptive_selection(
            campaign_root,
            selection_path,
            campaign._validated_ledger(campaign_root),
            _load(campaign_root / "invocation-plan.json"),
        )


def test_adaptive_retry_waits_for_selected_first_pass_and_enforces_both_caps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two selected failures consume the only two deterministic retry slots and the 34-claim budget."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots = _seed_complete_main_campaign(
        tmp_path, monkeypatch, adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES
    )
    selection = _write_fixed_selection(
        campaign_root,
        roots,
        monkeypatch,
        selected_count=2,
        suffix="-adaptive-retry",
    )
    selected_ids = [record["planned_id"] for record in _load(selection)["selected"]]
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "adaptive failure")))
    campaign.run_next(
        campaign_root,
        "adaptive",
        authorization,
        anchor_analysis,
        selection_path=selection,
    )
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="first adaptive claim"):
        campaign.run_next(
            campaign_root,
            "main",
            authorization,
            anchor_analysis,
            roots,
        )
    with pytest.raises(ValueError, match="first-pass terminal"):
        campaign.retry_attempt(
            campaign_root,
            selected_ids[0],
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    assert never.calls == []
    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(_FakeProcess(2, "", "adaptive failure")))
    campaign.run_next(
        campaign_root,
        "adaptive",
        authorization,
        anchor_analysis,
        selection_path=selection,
    )
    campaign.retry_attempt(
        campaign_root,
        selected_ids[0],
        authorization,
        anchor_analysis,
        selection_path=selection,
    )
    campaign.retry_attempt(
        campaign_root,
        selected_ids[1],
        authorization,
        anchor_analysis,
        selection_path=selection,
    )
    assert campaign.execution_counts(campaign_root) == {
        "claims": 34,
        "confirmed_process_starts": 34,
        "indeterminate_process_starts": 0,
        "retries": 2,
    }
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="cap"):
        campaign.retry_attempt(
            campaign_root,
            selected_ids[1],
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    assert never.calls == []


def test_historical_adaptive_cache_binds_fixed_manifest_and_selection_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repeated selection cannot cache-bypass a substituted valid fixed parent."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots = _seed_complete_main_campaign(
        tmp_path, monkeypatch, adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES
    )
    selection = _write_fixed_selection(
        campaign_root,
        roots,
        monkeypatch,
        selected_count=2,
        suffix="-cache-bound-selection",
    )
    alternate_selection = _write_fixed_selection(
        campaign_root,
        roots,
        monkeypatch,
        selected_count=2,
        suffix="-cache-alternate-fixed",
    )
    selected_ids = [record["planned_id"] for record in _load(selection)["selected"]]
    monkeypatch.setattr(
        campaign,
        "_POPEN",
        _FakePopen(_FakeProcess(2, "", "adaptive failure")),
    )
    for _ in range(2):
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection,
        )

    second = campaign._validated_ledger(campaign_root)[-1]
    claim = second["claim"]
    spawn = second["spawn"]
    finish = second["finish"]
    events_root = campaign_root / "ledger/events"
    claim_path = events_root / f"{claim['event_id']}.json"
    spawn_path = events_root / f"{spawn['event_id']}.json"
    finish_path = events_root / f"{finish['event_id']}.json"
    claim["phase_parent_refs"]["fixed_analysis_manifest"] = campaign.file_ref(
        campaign_root, alternate_selection.parent / "analysis-manifest.json"
    )
    claim["event_id"] = campaign._event_payload_id(claim)
    replacement_claim = events_root / f"{claim['event_id']}.json"
    claim_path.unlink()
    replacement_claim.write_bytes(campaign.canonical_json_bytes(claim))
    spawn["claim_event_id"] = claim["event_id"]
    spawn["claim_event_ref"] = campaign.file_ref(campaign_root, replacement_claim)
    spawn["event_id"] = campaign._event_payload_id(spawn)
    replacement_spawn = events_root / f"{spawn['event_id']}.json"
    spawn_path.unlink()
    replacement_spawn.write_bytes(campaign.canonical_json_bytes(spawn))
    finish["claim_event_id"] = claim["event_id"]
    finish["claim_event_ref"] = campaign.file_ref(campaign_root, replacement_claim)
    finish["spawn_event_ref"] = campaign.file_ref(campaign_root, replacement_spawn)
    finish["event_id"] = campaign._event_payload_id(finish)
    replacement_finish = events_root / f"{finish['event_id']}.json"
    finish_path.unlink()
    replacement_finish.write_bytes(campaign.canonical_json_bytes(finish))

    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="fixed analysis/selection parents"):
        campaign.retry_attempt(
            campaign_root,
            selected_ids[0],
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    assert never.calls == []


def test_recover_publishes_complete_staging_without_rerun_and_updates_honest_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bundle evidence can confirm an indeterminate reserved process without invoking it twice."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce_then_crash(args: list[str], _: dict[str, object]) -> object:
        _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        raise SystemExit("crash after producer created a complete bundle")

    popen = _FakePopen(produce_then_crash)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    with pytest.raises(SystemExit, match="complete bundle"):
        campaign.run_next(campaign_root, "anchor", authorization)
    before = campaign.execution_counts(campaign_root)
    assert before == {
        "claims": 1,
        "confirmed_process_starts": 0,
        "indeterminate_process_starts": 1,
        "retries": 0,
    }
    attempt_id = campaign._validated_ledger(campaign_root)[0]["claim"]["attempt_id"]
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    finish = _load(campaign.recover_attempt(campaign_root, attempt_id))
    assert finish["outcome"] == "recovered-complete"
    assert finish["process_started"] is True
    assert finish["exit_code"] is None
    assert finish["published_bundle"] is not None
    assert finish["quarantine_path"] is None
    assert campaign.execution_counts(campaign_root) == {
        "claims": 1,
        "confirmed_process_starts": 1,
        "indeterminate_process_starts": 0,
        "retries": 0,
    }
    assert never.calls == []


def test_anchor_qualification_budget_reuses_recovered_complete_execution_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Qualification cannot undercount a recovered published process with no spawn event."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    offsets = {
        "m1-coarse": 0.0,
        "m1-medium": 2.0e-5,
        "m1-fine": 5.0e-5,
        "d6-fine": 7.0e-5,
    }

    def write_synthetic_bundle(command: list[str]) -> Path:
        input_path = Path(command[2])
        level_id = input_path.stem.rsplit("--", 1)[1]
        return _write_producer_bundle(
            campaign_root,
            input_path,
            Path(command[4]),
            distinct_fields=True,
            principal_neff=1.5129597347474169 + offsets[level_id],
        )

    def produce_then_crash(command: list[str], _: object) -> object:
        write_synthetic_bundle(command)
        raise SystemExit("recover complete anchor evidence")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce_then_crash))
    with pytest.raises(SystemExit, match="recover complete"):
        campaign.run_next(campaign_root, "anchor", authorization)
    claim = campaign._validated_ledger(campaign_root)[0]["claim"]
    recovered = _load(campaign.recover_attempt(campaign_root, claim["attempt_id"]))
    assert recovered["outcome"] == "recovered-complete"
    assert recovered["process_started"] is True
    assert "spawn" not in campaign._validated_ledger(campaign_root)[0]

    def produce(command: list[str], _: object) -> object:
        bundle = write_synthetic_bundle(command)
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": _load(Path(command[2]))["case_id"],
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    for _ in range(3):
        campaign.run_next(campaign_root, "anchor", authorization)
    counts = campaign.execution_counts(campaign_root)
    assert counts == {
        "claims": 4,
        "confirmed_process_starts": 4,
        "indeterminate_process_starts": 0,
        "retries": 0,
    }
    analysis_root = campaign.analyse_campaign(
        campaign_root, preflight_root, "anchor"
    )
    qualification = _load(analysis_root / "qualification-evidence.json")
    assert qualification["budget"] == {
        **counts,
        "adaptive": 0,
        "remaining": 30,
    }


def test_recover_confirms_already_published_bundle_after_pre_finish_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash after atomic bundle rename is closed by evidence validation, never a second solve."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)

    def produce(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": "s1-rectangle-anchor",
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    real_append = campaign._append_event
    crash_once = {"armed": True}

    def crash_before_finish(root: Path, payload: Mapping[str, object]) -> Path:
        if payload.get("kind") == "finish" and crash_once["armed"]:
            crash_once["armed"] = False
            raise RuntimeError("injected before finish append")
        return real_append(root, payload)

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(produce))
    monkeypatch.setattr(campaign, "_append_event", crash_before_finish)
    with pytest.raises(RuntimeError, match="before finish append"):
        campaign.run_next(campaign_root, "anchor", authorization)
    slot = campaign._validated_ledger(campaign_root)[0]
    assert "spawn" in slot and "finish" not in slot
    fingerprint = slot["claim"]["case_fingerprint"]
    assert (campaign_root / "bundles" / fingerprint).is_dir()
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    finish = _load(campaign.recover_attempt(campaign_root, slot["claim"]["attempt_id"]))
    assert finish["outcome"] == "recovered-complete"
    assert finish["process_started"] is True
    assert finish["published_bundle"] is not None
    assert never.calls == []


def test_main_phase_recomputes_common_blocker_from_two_fresh_case_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two independent cases with one frozen definition key stop before a retry process."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, _ = _seed_retry_ready_main_campaign(
        tmp_path, monkeypatch
    )
    cases = frozenset(
        {
            "s1-circle-equal-area",
            "s1-ellipse-equal-area-ar2p2",
        }
    )
    roots = _write_case_analysis_roots(
        campaign_root, suffix="-common", common_cases=cases
    )
    first_main = next(
        entry["planned_id"]
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    )
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(
        ValueError,
        match="common-evidence-definition-failure:artifact:file-set:v1",
    ):
        campaign.retry_attempt(
            campaign_root,
            first_main,
            authorization,
            anchor_analysis,
            roots,
        )
    assert never.calls == []


@pytest.mark.parametrize(
    ("scenario", "must_block"),
    [("root-plus-partial", True), ("two-partials", True), ("one-root-only", False)],
)
def test_main_common_blocker_merges_fresh_roots_with_partial_finish_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    must_block: bool,
) -> None:
    """The same reducer sees rooted and not-yet-analyzed cases without double-counting one case."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    entries = [
        entry
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    ]
    ordered_cases = list(dict.fromkeys(str(entry["case_id"]) for entry in entries))
    first_case, second_case = ordered_cases[:2]
    authorization_record = _load(authorization)
    parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }

    def seed(entry: Mapping[str, object]) -> None:
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            parents,
            accepted=False,
            failure_bundle_status="measurement-invalid",
            failure_reason="artifact-file-set-contract",
        )

    if scenario == "two-partials":
        seed(next(entry for entry in entries if entry["case_id"] == first_case))
        seed(next(entry for entry in entries if entry["case_id"] == second_case))
        roots: list[Path] = []
    else:
        for entry in entries:
            if entry["case_id"] == first_case:
                seed(entry)
        roots = _write_case_analysis_roots(
            campaign_root,
            suffix="-partial-merge-" + scenario,
            common_cases=frozenset({first_case}),
            case_ids=frozenset({first_case}),
        )
        if scenario == "root-plus-partial":
            seed(next(entry for entry in entries if entry["case_id"] == second_case))
    if must_block:
        never = _NeverPopen()
        monkeypatch.setattr(campaign, "_POPEN", never)
        with pytest.raises(
            ValueError,
            match=(
                "first unclaimed"
                if scenario == "two-partials"
                else "common-evidence-definition-failure:artifact:file-set:v1"
            ),
        ):
            campaign.run_next(
                campaign_root,
                "main",
                authorization,
                anchor_analysis,
                roots,
            )
        assert never.calls == []
    else:
        popen = _FakePopen(_FakeProcess(2, "", "independent case may proceed"))
        monkeypatch.setattr(campaign, "_POPEN", popen)
        campaign.run_next(
            campaign_root,
            "main",
            authorization,
            anchor_analysis,
            roots,
        )
        assert len(popen.calls) == 1
        assert campaign._validated_ledger(campaign_root)[-1]["claim"]["planned_id"].startswith(
            second_case + "--"
        )


def test_common_reducer_merges_two_unrooted_cases_from_a_legal_ledger_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The common reducer sees two case finish streams from an exact case-major prefix."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    plan = _load(campaign_root / "invocation-plan.json")
    entries = [entry for entry in plan["mandatory"] if entry["phase"] == "main"]
    ordered_cases = list(dict.fromkeys(str(entry["case_id"]) for entry in entries))
    first_case, second_case = ordered_cases[:2]
    authorization_record = _load(authorization)
    initial_parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    for entry in [
        *[item for item in entries if item["case_id"] == first_case],
        next(item for item in entries if item["case_id"] == second_case),
    ]:
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            initial_parents,
            accepted=False,
            failure_bundle_status="measurement-invalid",
            failure_reason="artifact-file-set-contract",
        )
    ledger = campaign._validated_ledger(campaign_root)
    assert [
        campaign._case_id_for_claim(plan, slot["claim"])
        for slot in ledger
        if slot["claim"]["phase"] == "main"
    ] == [first_case] * 4 + [second_case]
    assert campaign._phase_common_blocker(
        campaign_root,
        ledger,
        plan,
        [],
        frozenset(),
        partial_phase="main",
    ) == "common-evidence-definition-failure:artifact:file-set:v1"


@pytest.mark.parametrize("defect", ["missing", "extra", "duplicate", "stale"])
def test_main_phase_rejects_nonexact_case_analysis_root_sets_before_popen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    """The d6 freshness gate accepts exactly one latest root for each currently completed case."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    entries = [
        entry
        for entry in _load(campaign_root / "invocation-plan.json")["mandatory"]
        if entry["phase"] == "main"
    ]
    ordered_cases = list(dict.fromkeys(str(entry["case_id"]) for entry in entries))
    first_case, second_case = ordered_cases[:2]
    first_entries = [entry for entry in entries if entry["case_id"] == first_case]
    authorization_record = _load(authorization)
    parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    for entry in first_entries[:-1] if defect == "stale" else first_entries:
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            parents,
            accepted=False,
        )
    exact_root = _write_case_analysis_roots(
        campaign_root,
        suffix="-root-set-" + defect,
        case_ids=frozenset({first_case}),
    )[0]
    if defect == "stale":
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            first_entries[-1],
            parents,
            accepted=False,
        )
        supplied = [exact_root]
    elif defect == "missing":
        supplied = []
    elif defect == "duplicate":
        supplied = [exact_root, exact_root]
    else:
        supplied = _write_case_analysis_roots(
            campaign_root,
            suffix="-root-set-extra-all",
            case_ids=frozenset({first_case, second_case}),
        )
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(ValueError, match="stale|missing|extra|unique"):
        campaign.run_next(
            campaign_root,
            "main",
            authorization,
            anchor_analysis,
            supplied,
        )
    assert never.calls == []


def test_adaptive_common_blocker_recomputed_before_hard_cap_or_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two selected cases with the same artifact-definition failure block at the next gate."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_analysis, roots2 = _seed_complete_main_campaign(
        tmp_path, monkeypatch, adaptive_case_ids=_ADAPTIVE_FIXTURE_CASES
    )
    selection = _write_fixed_selection(
        campaign_root,
        roots2,
        monkeypatch,
        selected_count=2,
        suffix="-adaptive-common",
    )

    def invalid_complete(args: list[str], _: dict[str, object]) -> _FakeProcess:
        bundle = _write_producer_bundle(campaign_root, Path(args[2]), Path(args[4]))
        (bundle / "manifest.json").write_text("{}", encoding="utf-8")
        return _FakeProcess(
            0,
            json.dumps(
                {
                    "status": "accepted",
                    "case_id": _load(Path(args[2]))["case_id"],
                    "artifact_directory": str(bundle),
                    "reference": None,
                    "capability_limitations": ["fake producer fixture"],
                }
            ),
            "",
        )

    popen = _FakePopen(invalid_complete)
    monkeypatch.setattr(campaign, "_POPEN", popen)
    first = _load(
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    )
    second = _load(
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    )
    assert first["reason_code"] == second["reason_code"] == "artifact-manifest-contract"
    assert len(popen.calls) == 2
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    with pytest.raises(
        ValueError,
        match="common-evidence-definition-failure:artifact:manifest:v1",
    ):
        campaign.run_next(
            campaign_root,
            "adaptive",
            authorization,
            anchor_analysis,
            selection_path=selection,
        )
    assert never.calls == []


@pytest.mark.parametrize("boundary", ["before-link", "after-link"])
def test_authorization_fixed_file_crashes_are_atomic_and_no_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    """A crash exposes either no authorization or one complete immutable authorization, never half."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "atomic-authorization.txt"
    message.write_text("Approve exactly four anchor claims.\n", encoding="utf-8")
    target = campaign_root / "frozen-inputs/authorization-anchor.json"
    real_link = campaign.os.link
    real_fsync_directory = campaign._fsync_directory

    def crash_before_link(*_: object, **__: object) -> None:
        raise RuntimeError("injected before publication")

    def crash_after_link(path: Path) -> None:
        if Path(path) == target.parent:
            raise RuntimeError("injected after publication")
        real_fsync_directory(path)

    if boundary == "before-link":
        monkeypatch.setattr(campaign.os, "link", crash_before_link)
    else:
        monkeypatch.setattr(campaign, "_fsync_directory", crash_after_link)
    with pytest.raises(RuntimeError, match=f"{boundary.split('-')[0]} publication"):
        campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)
    if boundary == "before-link":
        assert not target.exists()
        monkeypatch.setattr(campaign.os, "link", real_link)
        assert campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4) == target
    else:
        assert set(_load(target)) == campaign.AUTHORIZATION_KEYS
        monkeypatch.setattr(campaign, "_fsync_directory", real_fsync_directory)
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)
    assert target.read_bytes() == before


def test_fixed_terminal_authority_gate_precedes_authorize_terminate_and_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a terminal-directory appearance closes every mutating Task 8 command."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    message = tmp_path / "terminal-stop.txt"
    message.write_text("Stop after terminal publication.\n", encoding="utf-8")
    (campaign_root / "reports/authoritative").mkdir(parents=True)
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    for operation in (
        lambda: campaign.run_preflight(campaign_root),
        lambda: campaign.authorize_campaign(
            campaign_root, preflight_root, "anchor", message, 4
        ),
        lambda: campaign.terminate_campaign(campaign_root, preflight_root, message),
        lambda: campaign.run_next(campaign_root, "anchor", authorization),
        lambda: campaign.recover_attempt(campaign_root, "missing-attempt"),
    ):
        with pytest.raises(ValueError, match="terminal authority"):
            operation()
    assert never.calls == []


@pytest.mark.parametrize(
    "command",
    ["authorize", "terminate", "run-next", "retry", "recover"],
)
def test_campaign_mutations_reject_runtime_newer_than_campaign_before_side_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    message = tmp_path / "runtime-gate-message.txt"
    message.write_text("This command must stop at the runtime gate.\n", encoding="utf-8")
    before = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
    }
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    operations = {
        "authorize": lambda: campaign.authorize_campaign(
            campaign_root, preflight_root, "anchor", message, 4
        ),
        "terminate": lambda: campaign.terminate_campaign(
            campaign_root, preflight_root, message
        ),
        "run-next": lambda: campaign.run_next(
            campaign_root, "anchor", authorization
        ),
        "retry": lambda: campaign.retry_attempt(
            campaign_root, "s1-rectangle-anchor--m1-coarse", authorization
        ),
        "recover": lambda: campaign.recover_attempt(
            campaign_root, "missing-attempt"
        ),
    }

    with pytest.raises(ValueError, match="live campaign runtime"):
        operations[command]()
    after = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert never.calls == []


def test_old_campaign_reaches_early_terminal_report_under_new_derived_runtime_without_solver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    _seed_anchor_attempts(campaign_root, authorization, count=3, accepted=True)
    ledger = campaign._validated_ledger(campaign_root)
    plan = _load(campaign_root / "invocation-plan.json")
    fourth = [item for item in plan["mandatory"] if item["phase"] == "anchor"][3]
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, _load(authorization)
    )
    _seed_finished_claim(
        campaign_root,
        authorization,
        "anchor",
        fourth,
        parents,
        accepted=False,
        failure_bundle_status="failed",
        failure_reason="forwarded-signal-15",
        failure_outcome="interrupted",
        failure_exit_code=-9,
        ledger=ledger,
    )
    before_claims = len(list((campaign_root / "ledger/events").glob("*-claim-*.json")))
    before_stable_files = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
        and path.relative_to(campaign_root).parts[0] not in {"analyses", "reports"}
    }
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)

    anchor = campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
    anchor_decision = _load(anchor / "anchor-decision.json")
    assert anchor_decision["claims_used"] == 4
    assert anchor_decision["main_enabled"] is False
    complete = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=anchor,
    )
    _git_checkout(runtime_root, REPORT_RUNTIME_COMMIT)
    report = campaign.finalize_campaign(campaign_root, complete)
    assert campaign.verify_campaign(campaign_root, report) == report
    assert len(list((campaign_root / "ledger/events").glob("*-claim-*.json"))) == before_claims == 4
    after_stable_files = {
        path.relative_to(campaign_root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in campaign_root.rglob("*")
        if path.is_file()
        and not path.relative_to(campaign_root).parts[0] in {"analyses", "reports"}
    }
    assert after_stable_files == before_stable_files
    assert never.calls == []

    anchor_manifest = _load(anchor / "analysis-manifest.json")
    assert {
        item["source_commit"]
        for item in anchor_manifest["analysis_seed"]["analysis_code_inventory"]
    } == {DERIVED_RUNTIME_COMMIT}
    report_manifest = _load(report / "report-manifest.json")
    assert {
        item["source_commit"]
        for item in report_manifest["report_seed"]["report_code_inventory"]
    } == {REPORT_RUNTIME_COMMIT}

    _git_checkout(runtime_root, CAMPAIGN_RUNTIME_COMMIT)
    assert campaign._validate_analysis_manifest(
        campaign_root, anchor, "anchor"
    )[0] == anchor_manifest
    with pytest.raises(ValueError, match="report live campaign runtime"):
        campaign.verify_campaign(campaign_root, report)
    _git_checkout(runtime_root, REPORT_RUNTIME_COMMIT)
    assert campaign.verify_campaign(campaign_root, report) == report

    monkeypatch.setattr(campaign, "_RUN", _FakeRunner(dirty=True))
    with pytest.raises(ValueError, match="report live campaign runtime is dirty"):
        campaign.verify_campaign(campaign_root, report)
    monkeypatch.setattr(campaign, "_RUN", _FakeRunner())
    assert campaign.verify_campaign(campaign_root, report) == report


@pytest.mark.parametrize(
    "relative_path",
    [
        "bin/notes7-modes",
        "assets/experiments/wsl_validation/summary.json",
    ],
    ids=("solver-source", "background-source"),
)
def test_historical_campaign_analysis_ignores_later_solver_or_background_checkout_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    relative_path: str,
) -> None:
    """Frozen inventories authenticate commit A after clean checkout B changes source bytes."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root, campaign_root, preflight_root = _blocked_campaign_for_derived_artifacts(
        tmp_path, monkeypatch
    )
    original_campaign_commit = _load(campaign_root / "campaign-manifest.json")[
        "campaign_seed"
    ]["campaign_code_commit"]
    later_commit = _commit_checkout_change(runtime_root, relative_path)
    assert later_commit != original_campaign_commit

    analysis_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
    )

    assert (analysis_root / "analysis-manifest.json").is_file()
    assert not list((campaign_root / "ledger/events").glob("*-spawn-*.json"))


@pytest.mark.parametrize(
    "runtime_state",
    ("newer-head", "staged-only", "unstaged", "untracked", "mode-change"),
)
def test_preflight_runtime_blockers_spawn_no_capability_or_check_subprocess(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runtime_state: str,
) -> None:
    """A failed live-runtime gate publishes unexecuted command evidence before producer spawn."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    runner = _FakeRunner(real_status=True)
    campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
    runner.calls.clear()
    if runtime_state == "newer-head":
        _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    else:
        _set_runtime_dirty(runtime_root, campaign.RUNTIME_FILES[0], runtime_state)

    preflight_root = _preflight(campaign_root, monkeypatch, runner)
    report = _load(preflight_root / "preflight-report.json")

    assert report["status"] == "blocked"
    assert report["capabilities"]["exit_code"] == -1
    assert report["capabilities"]["parsed"] is None
    assert all(evidence["exit_code"] == -1 for evidence in report["checks"])
    launcher_calls = [
        args for args in runner.calls if args and args[0].endswith("bin/notes7-modes")
    ]
    assert launcher_calls == []
    _, validated_report, _ = campaign._validate_preflight(
        campaign_root, preflight_root, require_accepted=False
    )
    assert validated_report == report


@pytest.mark.parametrize(
    "runtime_state",
    ("staged-only", "unstaged", "untracked", "mode-change"),
)
def test_clean_runtime_snapshot_rejects_each_relevant_git_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runtime_state: str,
) -> None:
    """The shared snapshot rejects index, worktree, untracked, and mode-only runtime dirtiness."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    _set_runtime_dirty(runtime_root, campaign.RUNTIME_FILES[0], runtime_state)

    with pytest.raises(ValueError, match="runtime.*dirty"):
        campaign._clean_runtime_snapshot("test")


def test_clean_runtime_snapshot_ignores_unrelated_dirty_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the fixed runtime pathspec participates in the clean snapshot gate."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    (runtime_root / "unrelated.txt").write_text("unrelated dirtiness\n", encoding="utf-8")

    commit, inventory = campaign._clean_runtime_snapshot("test")

    assert commit == CAMPAIGN_RUNTIME_COMMIT
    assert [record["path"] for record in inventory] == list(campaign.RUNTIME_FILES)


def test_materialize_rejects_index_only_runtime_dirtiness_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Materialization cannot publish a clean-commit identity from a dirty index."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    _set_runtime_dirty(runtime_root, campaign.RUNTIME_FILES[0], "staged-only")

    with pytest.raises(ValueError, match="runtime.*dirty"):
        _materialize(tmp_path, monkeypatch, runner=_FakeRunner(real_status=True))
    assert not list((tmp_path / "campaigns").glob("s1c-*"))


def test_analyse_rejects_mode_only_runtime_dirtiness_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Analysis records no derived identity when a runtime mode differs from HEAD."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root, campaign_root, preflight_root = _blocked_campaign_for_derived_artifacts(
        tmp_path, monkeypatch
    )
    _set_runtime_dirty(runtime_root, campaign.RUNTIME_FILES[0], "mode-change")

    with pytest.raises(ValueError, match="runtime.*dirty"):
        campaign.analyse_campaign(campaign_root, preflight_root, "complete")
    assert not (campaign_root / "analyses").exists()


def test_finalize_rejects_mode_only_runtime_dirtiness_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Finalization records no report identity when a runtime mode differs from HEAD."""
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root, campaign_root, preflight_root = _blocked_campaign_for_derived_artifacts(
        tmp_path, monkeypatch
    )
    analysis_root = campaign.analyse_campaign(
        campaign_root, preflight_root, "complete"
    )
    _set_runtime_dirty(runtime_root, campaign.RUNTIME_FILES[0], "mode-change")

    with pytest.raises(ValueError, match="runtime.*dirty"):
        campaign.finalize_campaign(campaign_root, analysis_root)
    assert not (campaign_root / "reports").exists()


def test_active_c30_campaign_manifest_and_ledger_validate_read_only() -> None:
    """The real immutable c30 campaign remains readable by the repair parser."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = Path(
        "/home/guoba/projects/summer-research/maxwell-results/"
        "progressive-s1-cross-sections/"
        "s1c-70579acaf736d89dee0aa0b114a06e86fb35e9be0e889f5e36a3d7ce97652e1f"
    )
    if not campaign_root.is_dir():
        pytest.skip("the immutable active c30 campaign is not available")
    manifest_bytes = (campaign_root / "campaign-manifest.json").read_bytes()
    ledger_bytes = {
        path.name: path.read_bytes()
        for path in sorted((campaign_root / "ledger/events").glob("*.json"))
    }

    manifest = campaign._validated_manifest(campaign_root)
    ledger = campaign._validated_ledger(campaign_root)

    assert manifest["campaign_seed"]["campaign_code_commit"] == CAMPAIGN_RUNTIME_COMMIT
    assert len(ledger) == 4
    assert (campaign_root / "campaign-manifest.json").read_bytes() == manifest_bytes
    assert {
        path.name: path.read_bytes()
        for path in sorted((campaign_root / "ledger/events").glob("*.json"))
    } == ledger_bytes


def test_recorded_runtime_inventory_requires_one_historical_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    manifest = _load(campaign_root / "campaign-manifest.json")
    inventory = json.loads(
        json.dumps(manifest["campaign_seed"]["campaign_code_inventory"])
    )
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    first_path = runtime_root / campaign.RUNTIME_FILES[0]
    inventory[0] = campaign.source_ref(
        "implementation-worktree",
        runtime_root,
        first_path,
        DERIVED_RUNTIME_COMMIT,
    )
    bases = {
        key: Path(value) for key, value in manifest["source_bases"].items()
    }

    with pytest.raises(ValueError, match="single commit"):
        campaign._validate_recorded_runtime_inventory(
            inventory, bases, "analysis"
        )


def test_preflight_records_blocked_lineage_under_newer_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    runtime_root = _isolated_runtime_checkout(tmp_path, monkeypatch)
    campaign_root = _materialize(tmp_path, monkeypatch)
    _git_checkout(runtime_root, DERIVED_RUNTIME_COMMIT)
    report = _load(_preflight(campaign_root, monkeypatch) / "preflight-report.json")
    assert report["status"] == "blocked"
    head_gate = next(
        gate
        for gate in report["lineage_audit"]["gates"]
        if gate["name"] == "campaign-head"
    )
    assert head_gate["passed"] is False


@pytest.mark.parametrize(
    "status_output",
    [
        " M scripts/progressive_s1_analysis.py\n",
        "M  scripts/progressive_s1_analysis.py\n",
        "?? scripts/progressive_s1_analysis.py\n",
    ],
)
def test_live_campaign_runtime_rejects_dirty_runtime_inventory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status_output: str,
) -> None:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "dirty-runtime-message.txt"
    message.write_text("Dirty runtime must not authorize work.\n", encoding="utf-8")
    clean_completed = campaign._completed

    def dirty_status(argv: object) -> object:
        arguments = [str(value) for value in argv]
        if "status" in arguments and "--porcelain" in arguments:
            return _Completed(arguments, 0, status_output)
        return clean_completed(arguments)

    monkeypatch.setattr(campaign, "_completed", dirty_status)

    with pytest.raises(ValueError, match="live campaign runtime.*dirty"):
        campaign.authorize_campaign(
            campaign_root, preflight_root, "anchor", message, 4
        )
    assert not campaign._fixed_authorization_path(campaign_root, "anchor").exists()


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
    subprocess.run(["git", "-C", str(project), "init"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(project), "config", "user.name", "S1 reference test"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(project), "config", "user.email", "s1-ref@example.invalid"],
        check=True,
    )
    source = project / "source.txt"
    source.write_text("stable", encoding="utf-8")
    subprocess.run(["git", "-C", str(project), "add", "source.txt"], check=True)
    subprocess.run(
        ["git", "-C", str(project), "commit", "-m", "stable source"], check=True
    )
    commit = subprocess.run(
        ["git", "-C", str(project), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    ref = source_ref("project-root", project, source, commit)
    bases = {
        "implementation-worktree": implementation,
        "project-root": project,
        "results-root": results,
    }
    assert validate_source_ref(ref, bases) is None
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
    campaign_root = _materialize(tmp_path, monkeypatch, runner=_FakeRunner())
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


def _seed_anchor_attempts(
    campaign_root: Path,
    authorization: Path,
    *,
    count: int,
    accepted: bool = True,
) -> None:
    """Seed exact immutable anchor events without starting a solver process."""
    from scripts import run_progressive_s1_cross_sections as campaign

    plan = _load(campaign_root / "invocation-plan.json")
    authorization_record = _load(authorization)
    parents = campaign._anchor_phase_parents(
        campaign_root, authorization, authorization_record
    )
    entries = [item for item in plan["mandatory"] if item["phase"] == "anchor"]
    for entry in entries[:count]:
        _seed_finished_claim(
            campaign_root,
            authorization,
            "anchor",
            entry,
            parents,
            accepted=accepted,
        )


def test_analysis_seed_is_content_addressed_and_freezes_exact_explicit_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing a source byte or implicit latest candidate cannot preserve an analysis ID."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    message = tmp_path / "analysis-stop.txt"
    message.write_text("Stop before the first claim.\n", encoding="utf-8")
    termination_path = campaign.terminate_campaign(campaign_root, preflight_root, message)
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T13:00:00.123456Z")

    analysis_root = campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
    manifest = _load(analysis_root / "analysis-manifest.json")
    seed = manifest["analysis_seed"]
    assert set(seed) == {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "scope",
        "parent_analysis_manifest",
        "termination_request",
        "analysis_code_inventory",
        "source_inventory",
    }
    assert seed["scope"] == {"kind": "anchor", "case_id": None}
    assert seed["parent_analysis_manifest"] is None
    assert seed["termination_request"] == campaign.file_ref(campaign_root, termination_path)
    assert [item["path"] for item in seed["analysis_code_inventory"]] == list(campaign.RUNTIME_FILES)
    assert all(
        set(item) == {"base_role", "path", "bytes", "sha256", "source_commit"}
        and item["base_role"] == "implementation-worktree"
        for item in seed["analysis_code_inventory"]
    )
    assert all(
        set(item) == {"relative_path", "bytes", "sha256"}
        for item in seed["source_inventory"]
    )
    assert seed["termination_request"] in seed["source_inventory"]
    assert manifest["analysis_id"] == "s1a-20260823T130000123456Z-" + hashlib.sha256(
        campaign.canonical_json_bytes(seed)
    ).hexdigest()
    assert analysis_root.name == manifest["analysis_id"]
    assert campaign._validate_analysis_manifest(campaign_root, analysis_root, "anchor")[0] == manifest

    decoy = campaign_root / "analyses/s1a-20990101T000000000000Z-decoy"
    decoy.mkdir()
    (decoy / "analysis-manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError, match="immutable|exist"):
        campaign.analyse_campaign(campaign_root, preflight_root, "anchor")


def test_analysis_seed_rejects_nonterminal_partial_anchor_and_case_argument_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One ordinary coarse success is not terminal, and case scope is iff-bound to case_id."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    _seed_anchor_attempts(campaign_root, authorization, count=1)
    with pytest.raises(ValueError, match="anchor.*terminal"):
        campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
    with pytest.raises(ValueError, match="case_id"):
        campaign.analyse_campaign(campaign_root, preflight_root, "case")
    with pytest.raises(ValueError, match="case_id"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "complete",
            case_id="s1-circle-equal-area",
        )


def test_explicit_parent_anchor_analysis_revalidates_early_terminal_at_complete_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial-anchor complete analysis accepts only its exact terminal anchor parent."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    _seed_anchor_attempts(campaign_root, authorization, count=1, accepted=False)
    anchor_root = campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
    anchor_decision = _load(anchor_root / "anchor-decision.json")
    assert anchor_decision["conclusion"] == "failed"
    assert anchor_decision["main_enabled"] is False
    with pytest.raises(ValueError, match="parent"):
        campaign.analyse_campaign(campaign_root, preflight_root, "complete")
    complete_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=anchor_root,
    )
    complete_seed = _load(complete_root / "analysis-manifest.json")["analysis_seed"]
    assert complete_seed["parent_analysis_manifest"] == campaign.file_ref(
        campaign_root, anchor_root / "analysis-manifest.json"
    )
    assert complete_seed["termination_request"] is None
    assert complete_seed["parent_analysis_manifest"] in complete_seed["source_inventory"]


def test_explicit_parent_case_snapshots_are_fresh_and_fixed_selection_is_one_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fixed analysis binds exact fresh d6 case roots and selection cannot hash back into it."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_root, _ = _seed_complete_main_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    case_roots = [
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "case",
            case_id=case_id,
        )
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    ]
    with pytest.raises(ValueError, match="missing, extra, or stale"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "fixed",
            parent_analysis_root=anchor_root,
            case_analysis_roots=case_roots[:-1],
        )
    with pytest.raises(ValueError, match="rectangle|extra"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "fixed",
            parent_analysis_root=anchor_root,
            case_analysis_roots=[anchor_root, *case_roots],
        )

    fixed_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    manifest = _load(fixed_root / "analysis-manifest.json")
    selection = _load(fixed_root / "adaptive-selection.json")
    manifest_ref = campaign.file_ref(campaign_root, fixed_root / "analysis-manifest.json")
    assert selection["source_analysis_manifest"] == manifest_ref
    assert all(
        not item["relative_path"].endswith("adaptive-selection.json")
        for item in manifest["output_inventory"]
    )
    inventory_paths = {
        Path(item["relative_path"]).relative_to(f"analyses/{fixed_root.name}").as_posix()
        for item in manifest["output_inventory"]
    }
    actual_files = {
        path.relative_to(fixed_root).as_posix()
        for path in fixed_root.rglob("*")
        if path.is_file()
    }
    assert actual_files - inventory_paths == {
        "analysis-manifest.json",
        "adaptive-selection.json",
    }

    complete_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )
    complete_seed = _load(complete_root / "analysis-manifest.json")["analysis_seed"]
    assert complete_seed["parent_analysis_manifest"] == manifest_ref
    assert complete_seed["termination_request"] is None


def test_qualification_json_is_authoritative_unrounded_and_covers_closed_statuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CSV is only a projection: the JSON retains nulls, exact gates, and all seven statuses."""
    from scripts import run_progressive_s1_cross_sections as campaign

    statuses = [
        "accepted",
        "rejected-physics",
        "grid-sensitive",
        "sensitivity-failed",
        "measurement-invalid",
        "failed",
        "unsupported",
    ]
    case_records = [
        {
            "case_id": case_id,
            "conclusion": status,
            "reason": (
                "future-independent-physical-gate"
                if status == "rejected-physics"
                else "spectral-coverage-insufficient-for-no-bound"
                if status == "unsupported"
                else f"synthetic-{status}"
            ),
            "evidence_level": None if status == "failed" else "numerically-qualified",
            "common_failure_evidence": [],
        }
        for case_id, status in zip(sorted(campaign.CASE_IDS), statuses, strict=True)
    ]
    precise = 0.00010000000000000003
    evidence = {
        "schema_version": 1,
        "kind": "progressive-s1-qualification-evidence",
        "campaign_id": "s1c-synthetic",
        "analysis_id": "s1a-synthetic",
        "scope": {"kind": "complete", "case_id": None},
        "status_vocabulary": campaign.STATUS_DEFINITIONS,
        "case_records": case_records,
        "attempts": [
            {
                "ordinal": 1,
                "attempt_id": "s1t-0001-01-synthetic",
                "planned_id": "synthetic",
                "retry_parent": None,
                "case_id": case_records[0]["case_id"],
                "level_id": "m1-fine",
                "evidence_role": "mesh",
                "evidence_level": "numerically-qualified",
                "input_sha256": "1" * 64,
                "case_fingerprint": "2" * 64,
                "raw_manifest_sha256": "3" * 64,
                "producer_status": "accepted",
                "attempt_state": "completed",
                "bundle_status": "accepted",
                "case_conclusion": "accepted",
                "exit_code": 0,
                "duration_s": precise,
                "bundle_path": "bundles/synthetic",
            }
        ],
        "mode_metrics": [
            {
                "case_id": case_records[0]["case_id"],
                "level_id": "m1-fine",
                "track_id": "track-principal",
                "cluster_id": "cluster-000",
                "raw_mode_index": 0,
                "bound": True,
                "re_neff": 1.5000000000000002,
                "im_neff": 0.0,
                "re_beta_per_um": 6.000000000000001,
                "im_beta_per_um": 0.0,
                "effective_area_um2": None,
                "confinement": None,
                "te_fraction": None,
                "metric_basis": "canonical-unidentifiable",
                "power_w": 1.0,
                "power_error": 1e-12,
                "eigenpair_residual": 1e-12,
                "fields_sha256": "4" * 64,
            }
        ],
        "convergence_rows": [
            {
                "case_id": case_records[0]["case_id"],
                "track_id": "track-principal",
                "left_level": "m1-medium",
                "right_level": "m1-fine",
                "delta_neff": precise,
                "field_overlap": 0.9999999999999999,
                "phase_rotation_rad": -0.731,
                "effective_area_relative_drift": None,
                "confinement_drift": None,
                "te_fraction_drift": None,
                "gate_pass": True,
            }
        ],
        "sensitivity_rows": [],
        "rejection_rows": [],
        "gate_records": [
            {
                "case_id": case_records[0]["case_id"],
                "track_id": "track-principal",
                "comparison_kind": "mesh",
                "left_level": "m1-medium",
                "right_level": "m1-fine",
                "metric": "delta-neff",
                "observed": precise,
                "operator": "<=",
                "threshold": precise,
                "passed": True,
                "reason_code": "neff-drift",
            }
        ],
        "mode_assignments": [
            {
                "case_id": case_records[0]["case_id"],
                "overlap_grids": {"161": {"overlap": 1.0}, "81": {"overlap": 1.0}},
            }
        ],
        "canonical_metrics": [
            {
                "cluster_id": "cluster-000",
                "canonical_index": 0,
                "unique": False,
                "tau_raw": None,
                "generalized_residual": None,
                "effective_area_um2": None,
                "confinement": None,
                "te_fraction": None,
                "reason_code": "canonical-individual-metrics-unidentifiable",
            }
        ],
        "area_audit": [],
        "equal_area_eligibility": [],
        "hypotheses": [
            {"hypothesis": name, "outcome": "inconclusive"}
            for name in ("H-anchor", "H-new-stable", "H-shape-resolved", "H-window-topology")
        ],
        "old_1c_comparison": {"absolute_difference": None},
        "common_failure_evidence": [],
        "common_blocker": None,
        "budget": {
            "claims": 1,
            "confirmed_process_starts": 1,
            "indeterminate_process_starts": 0,
            "retries": 0,
            "adaptive": 0,
            "remaining": 33,
        },
        "lineage": {},
        "background_evidence": [],
    }
    encoded = campaign.canonical_json_bytes(evidence)
    restored = json.loads(encoded)
    assert restored["gate_records"][0]["observed"] == precise
    assert restored["mode_metrics"][0]["effective_area_um2"] is None
    assert [record["conclusion"] for record in restored["case_records"]] == statuses
    assert restored["status_vocabulary"]["rejected-physics"]["availability"] == "schema-only"
    assert restored["status_vocabulary"]["unsupported"]["no_bound_reason"] == (
        "spectral-coverage-insufficient-for-no-bound"
    )

    projections = campaign.render_csv_projections(restored)
    rows = list(csv.DictReader(projections["convergence-summary.csv"].decode().splitlines()))
    assert rows[0]["delta_neff"] == repr(precise)
    mode_rows = list(csv.DictReader(projections["mode-metrics.csv"].decode().splitlines()))
    assert mode_rows[0]["effective_area_um2"] == ""


def test_csv_and_background_contracts_are_exact_in_real_complete_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real analyse emits every exact projection column and the frozen background usage limits."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_root, _ = _seed_complete_main_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    case_roots = [
        campaign.analyse_campaign(campaign_root, preflight_root, "case", case_id=case_id)
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    ]
    fixed_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    complete_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )
    qualification = _load(complete_root / "qualification-evidence.json")
    assert qualification["budget"] == {
        "claims": 30,
        "confirmed_process_starts": 30,
        "indeterminate_process_starts": 0,
        "retries": 0,
        "adaptive": 0,
        "remaining": 4,
    }
    assert [item["hypothesis"] for item in qualification["hypotheses"]] == [
        "H-anchor",
        "H-new-stable",
        "H-shape-resolved",
        "H-window-topology",
    ]
    assert len(qualification["attempts"]) == 30
    for filename, columns in campaign.REPORT_CSV_COLUMNS.items():
        path = complete_root / filename
        assert path.is_file()
        with path.open(newline="", encoding="utf-8") as handle:
            assert next(csv.reader(handle)) == list(columns)
    background = list(
        csv.DictReader((complete_root / "background-evidence.csv").read_text(encoding="utf-8").splitlines())
    )
    roles = {row["role"] for row in background}
    assert {
        "triangle-background",
        "uniform-pair-background",
        "s0-generation-manifest",
        "s0-results-index",
        "s0-convergence-summary",
        "s0-final-literature-comparison",
    } <= roles
    assert all(row["usage_limit"] for row in background)


def test_plot_and_field_atlas_outputs_are_evidence_derived_and_resolvable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every plot states its axes/scope and every atlas image is an internal immutable file."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_root, _ = _seed_complete_main_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    case_roots = [
        campaign.analyse_campaign(campaign_root, preflight_root, "case", case_id=case_id)
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    ]
    fixed_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    never = _NeverPopen()
    monkeypatch.setattr(campaign, "_POPEN", never)
    complete_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )
    expected_plots = {
        "plots/convergence.svg": ("observed comparison", "|Δn_eff|"),
        "plots/domain-sensitivity.svg": ("observed domain comparison", "|Δn_eff|"),
        "plots/order-sensitivity.svg": ("observed order comparison", "|Δn_eff|"),
        "plots/adaptive-sensitivity.svg": ("observed adaptive comparison", "|Δn_eff|"),
    }
    for relative, labels in expected_plots.items():
        payload = (complete_root / relative).read_text(encoding="utf-8")
        assert payload.startswith("<svg")
        assert all(label in payload for label in labels)
        assert "<metadata>" in payload
        assert "observed comparisons" in payload

    atlas_path = complete_root / "field-atlas.md"
    atlas = atlas_path.read_text(encoding="utf-8")
    for case_id in sorted(campaign.CASE_IDS):
        assert case_id in atlas
        assert f"{case_id}: accepted / numerically-qualified" in atlas
    links = re.findall(r"!\[[^]]*\]\(([^)]+)\)", atlas)
    assert len(links) == len(campaign.CASE_IDS)
    assert any("principal" in link for link in links)
    for link in links:
        target = (atlas_path.parent / link).resolve(strict=True)
        target.relative_to(complete_root.resolve())
        payload = target.read_text(encoding="utf-8")
        assert "x (µm)" in payload and "y (µm)" in payload
        assert "normalized_electric_intensity" in payload
        assert "synthetic evidence panel" not in payload
    assert never.calls == []


def test_chinese_stage_report_has_required_order_scope_and_case_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The physical narrative answers the frozen questions in order without device claims."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_root, _ = _seed_complete_main_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    case_roots = [
        campaign.analyse_campaign(campaign_root, preflight_root, "case", case_id=case_id)
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    ]
    fixed_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    complete_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )
    report = (complete_root / "stage-report-zh.md").read_text(encoding="utf-8")
    ordered = [
        "方程条件是什么",
        "8-mode 搜索窗与可靠轨道",
        "n_eff、A_eff、confinement、TE 怎样变",
        "经验 sensitivity envelope",
        "polygonalized geometry",
        "失败证据的类别",
        "requested-eight no-bound",
        "S0 只读结论与文献比较",
        "Psi not reconstructed",
        "raw FEM coefficient vectors unavailable",
    ]
    positions = [report.index(item) for item in ordered]
    assert positions == sorted(positions)
    assert "不是严格误差上界" in report
    assert "全谱 coverage 不足" in report
    assert "不能称为稳定负物理结论" in report
    assert "final-summary 的历史副本" in report
    assert "当前树中原 literature matrix 不可用" in report
    assert "future independent physical gate" in report
    assert all(word not in report for word in ("reflection", "transmission", "loss"))
    qualification = _load(complete_root / "qualification-evidence.json")
    for hypothesis in qualification["hypotheses"]:
        assert f"{hypothesis['hypothesis']}: {hypothesis['outcome']}" in report
    for record in qualification["case_records"]:
        assert (
            f"{record['case_id']} | {record['conclusion']} | {record['reason']} | "
            f"{record['evidence_level']}"
        ) in report
    assert not (complete_root / "next-stage-decision.json").exists()


def test_decision_payload_schema_is_exact_sorted_and_content_addressed() -> None:
    """The finalizer's decision is a recommendation-only seven-case payload with no authority backref."""
    from scripts import run_progressive_s1_cross_sections as campaign

    ordered_case_ids = sorted(campaign.CASE_IDS)
    accepted_new_case = next(
        case_id for case_id in ordered_case_ids if case_id != "s1-rectangle-anchor"
    )
    case_records = [
        {
            "case_id": case_id,
            "conclusion": (
                "accepted"
                if case_id in {"s1-rectangle-anchor", accepted_new_case}
                else "grid-sensitive"
            ),
            "reason": (
                "all-applicable-gates-passed"
                if case_id in {"s1-rectangle-anchor", accepted_new_case}
                else "neff-drift"
            ),
            "evidence_level": (
                "numerically-qualified"
                if case_id in {"s1-rectangle-anchor", accepted_new_case}
                else "screening"
            ),
            "reliable_returned_bound_track": case_id == accepted_new_case,
            "common_failure_evidence": [],
        }
        for case_id in reversed(ordered_case_ids)
    ]
    qualification = {
        "campaign_id": "s1c-synthetic",
        "analysis_id": "s1a-synthetic",
        "scope": {"kind": "complete", "case_id": None},
        "case_records": case_records,
        "common_blocker": None,
        "termination_requested": False,
        "preflight_status": "accepted",
        "stage_state": "complete-enabled",
        "anchor_accepted": True,
        "evidence_complete": True,
        "final_audit_complete": True,
        "hypotheses": [
            {"hypothesis": "H-anchor", "outcome": "supported"},
            {"hypothesis": "H-new-stable", "outcome": "supported"},
            {"hypothesis": "H-shape-resolved", "outcome": "refuted"},
            {"hypothesis": "H-window-topology", "outcome": "inconclusive"},
        ],
        "budget": {
            "claims": 30,
            "confirmed_process_starts": 30,
            "indeterminate_process_starts": 0,
            "retries": 0,
            "adaptive": 0,
            "remaining": 4,
        },
        "lineage": {"status": "passed"},
    }
    decision = campaign.build_next_stage_decision(
        qualification,
        "s1r-20260823T140000123456Z-" + "a" * 64,
        "2026-08-23T14:00:00.123456Z",
    )
    assert set(decision) == {
        "schema_version",
        "kind",
        "campaign_id",
        "report_id",
        "analysis_id",
        "created_at_utc",
        "decision",
        "blocker_reason",
        "case_conclusions",
        "budget",
        "evidence",
        "recommendation_only",
        "s2_authorized",
        "decision_id",
    }
    assert decision["decision"] == "advance"
    assert decision["recommendation_only"] is True
    assert decision["s2_authorized"] is False
    assert [item["case_id"] for item in decision["case_conclusions"]] == sorted(
        campaign.CASE_IDS
    )
    assert all(
        set(item) == {"case_id", "conclusion", "reason", "evidence_level"}
        for item in decision["case_conclusions"]
    )
    payload = {key: value for key, value in decision.items() if key != "decision_id"}
    assert decision["decision_id"] == "s1dec-" + hashlib.sha256(
        campaign.canonical_json_bytes(payload)
    ).hexdigest()
    assert "report_manifest" not in campaign.canonical_json_bytes(decision).decode()


def _real_complete_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, _, anchor_root, _ = _seed_complete_main_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    case_roots = [
        campaign.analyse_campaign(campaign_root, preflight_root, "case", case_id=case_id)
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    ]
    fixed_root = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "fixed",
        parent_analysis_root=anchor_root,
        case_analysis_roots=case_roots,
    )
    return campaign_root, campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )


def test_finalize_report_dag_is_acyclic_complete_and_terminal_authoritative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Final publication follows payload→inventories→manifests→one-way authority exactly."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    monkeypatch.setattr(campaign, "_utc_now", lambda: "2026-08-23T14:00:00.123456Z")
    report_root = campaign.finalize_campaign(campaign_root, analysis_root)
    assert report_root == campaign_root / "reports/authoritative"
    decision = _load(report_root / "next-stage-decision.json")
    campaign_files = _load(report_root / "campaign-file-manifest.json")
    report_manifest = _load(report_root / "report-manifest.json")
    authority = _load(report_root / "terminal-authority.json")

    seed = report_manifest["report_seed"]
    assert set(seed) == {
        "schema_version",
        "kind",
        "campaign_id",
        "created_at_utc",
        "analysis_id",
        "analysis_manifest",
        "report_code_inventory",
    }
    assert [item["path"] for item in seed["report_code_inventory"]] == list(campaign.RUNTIME_FILES)
    assert report_manifest["report_id"] == "s1r-20260823T140000123456Z-" + hashlib.sha256(
        campaign.canonical_json_bytes(seed)
    ).hexdigest()
    assert decision["report_id"] == report_manifest["report_id"]

    artifact_rows = list(
        csv.DictReader((report_root / "artifact-inventory.csv").read_text(encoding="utf-8").splitlines())
    )
    artifact_paths = {row["relative_path"] for row in artifact_rows}
    assert "next-stage-decision.json" in artifact_paths
    assert not artifact_paths & {
        "artifact-inventory.csv",
        "campaign-file-manifest.json",
        "report-manifest.json",
        "terminal-authority.json",
    }
    campaign_paths = {item["relative_path"] for item in campaign_files["file_inventory"]}
    assert "reports/authoritative/artifact-inventory.csv" in campaign_paths
    assert not any(path.endswith("campaign-file-manifest.json") for path in campaign_paths)
    assert not any(path.endswith("report-manifest.json") for path in campaign_paths)
    assert not any(path.endswith("terminal-authority.json") for path in campaign_paths)
    assert {item["relative_path"] for item in _load(campaign_root / "campaign-manifest.json")["campaign_seed"]["frozen_input_inventory"]} <= campaign_paths
    assert all(
        campaign._event_ref(campaign_root, event)["relative_path"] in campaign_paths
        for slot in campaign._validated_ledger(campaign_root)
        for event in slot.values()
    )
    assert campaign.file_ref(campaign_root, analysis_root / "analysis-manifest.json") in campaign_files[
        "file_inventory"
    ]

    report_paths = {item["relative_path"] for item in report_manifest["file_inventory"]}
    actual_paths = {
        path.relative_to(campaign_root).as_posix()
        for path in report_root.rglob("*")
        if path.is_file()
    }
    assert actual_paths - report_paths == {
        "reports/authoritative/report-manifest.json",
        "reports/authoritative/terminal-authority.json",
    }
    assert not any(path.endswith("terminal-authority.json") for path in report_paths)
    assert set(authority) == {
        "schema_version",
        "kind",
        "campaign_id",
        "analysis_id",
        "analysis_manifest",
        "report_id",
        "report_manifest",
        "decision",
        "created_at_utc",
        "authority_id",
    }
    authority_payload = {key: value for key, value in authority.items() if key != "authority_id"}
    assert authority["authority_id"] == "s1ta-" + hashlib.sha256(
        campaign.canonical_json_bytes(authority_payload)
    ).hexdigest()
    assert authority["report_manifest"] == campaign.file_ref(
        campaign_root, report_root / "report-manifest.json"
    )
    assert authority["decision"] == campaign.file_ref(
        campaign_root, report_root / "next-stage-decision.json"
    )
    assert b"terminal-authority" not in (report_root / "report-manifest.json").read_bytes()
    assert b"report-manifest" not in (report_root / "next-stage-decision.json").read_bytes()
    assert campaign.verify_campaign(campaign_root, report_root) == report_root


def test_pretty_producer_manifest_supports_analysis_metrics_and_terminal_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stable producer JSON remains authenticated through analysis and finalization."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    qualification = _load(analysis_root / "qualification-evidence.json")
    bundle_manifests = sorted(campaign_root.glob("bundles/*/manifest.json"))
    assert bundle_manifests
    assert all(manifest.read_bytes().startswith(b"{\n  ") for manifest in bundle_manifests)
    expected_fields_sha256 = {
        _load(manifest)["files"]["fields.npz"]["sha256"] for manifest in bundle_manifests
    }
    assert {row["fields_sha256"] for row in qualification["mode_metrics"]} == expected_fields_sha256

    report_root = campaign.finalize_campaign(campaign_root, analysis_root)
    inventory_paths = {
        entry["relative_path"]
        for entry in _load(report_root / "campaign-file-manifest.json")["file_inventory"]
    }
    assert {
        manifest.parent.relative_to(campaign_root).as_posix() + "/fields.npz"
        for manifest in bundle_manifests
    } <= inventory_paths


def test_campaign_file_inventory_rechecks_member_hashes_without_reloading_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Terminal inventory hashes producer members without a second full bundle validation."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _run_real_synthetic_anchor_analysis(tmp_path, monkeypatch)
    ledger = campaign._validated_ledger(campaign_root)
    analysis_manifest_ref = campaign.file_ref(campaign_root, analysis_root / "analysis-manifest.json")
    monkeypatch.setattr(campaign, "_validated_ledger", lambda _: ledger)

    def fail_full_bundle_validation(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("campaign file inventory must not reload producer field arrays")

    monkeypatch.setattr(campaign, "validate_bundle", fail_full_bundle_validation)
    files, _ = campaign._campaign_file_inventories(
        campaign_root, analysis_manifest_ref, (), ()
    )
    inventory_paths = {entry["relative_path"] for entry in files}
    fields_path = next(campaign_root.glob("bundles/*/fields.npz"))
    assert fields_path.relative_to(campaign_root).as_posix() in inventory_paths

    original = fields_path.read_bytes()
    fields_path.write_bytes(original + b"tamper")
    with pytest.raises(ValueError, match="sha256|bytes"):
        campaign._campaign_file_inventories(campaign_root, analysis_manifest_ref, (), ())


def test_verify_independently_rejects_payload_external_and_symlink_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stored totals and manifests cannot conceal report, ledger, or path-boundary mutation."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    report_root = campaign.finalize_campaign(campaign_root, analysis_root)
    alternate_report_root = tmp_path / "alternate-report-root"
    shutil.copytree(report_root, alternate_report_root)
    with pytest.raises(ValueError, match="fixed authoritative root"):
        campaign.verify_campaign(campaign_root, alternate_report_root)

    report_path = report_root / "stage-report-zh.md"
    original = report_path.read_bytes()
    report_path.write_bytes(original + b"tamper")
    with pytest.raises(ValueError, match="sha256|bytes|manifest"):
        campaign.verify_campaign(campaign_root, report_root)
    report_path.write_bytes(original)

    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    link = report_root / "escape-link"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink|unlisted|extra"):
        campaign.verify_campaign(campaign_root, report_root)
    link.unlink()

    authority_path = report_root / "terminal-authority.json"
    authority_bytes = authority_path.read_bytes()
    authority = json.loads(authority_bytes)
    authority["created_at_utc"] = "2026-08-23 23:59:59Z"
    authority_payload = {
        key: value for key, value in authority.items() if key != "authority_id"
    }
    authority["authority_id"] = "s1ta-" + hashlib.sha256(
        campaign.canonical_json_bytes(authority_payload)
    ).hexdigest()
    authority_path.write_bytes(campaign.canonical_json_bytes(authority))
    with pytest.raises(ValueError, match="identity|timestamp|created"):
        campaign.verify_campaign(campaign_root, report_root)
    authority_path.write_bytes(authority_bytes)

    report_manifest_path = report_root / "report-manifest.json"
    report_manifest_bytes = report_manifest_path.read_bytes()
    report_manifest = json.loads(report_manifest_bytes)
    report_manifest["file_inventory"].append(report_manifest["file_inventory"][0])
    report_manifest_path.write_bytes(campaign.canonical_json_bytes(report_manifest))
    authority = json.loads(authority_bytes)
    authority["report_manifest"] = campaign.file_ref(
        campaign_root, report_manifest_path
    )
    authority_payload = {
        key: value for key, value in authority.items() if key != "authority_id"
    }
    authority["authority_id"] = "s1ta-" + hashlib.sha256(
        campaign.canonical_json_bytes(authority_payload)
    ).hexdigest()
    authority_path.write_bytes(campaign.canonical_json_bytes(authority))
    with pytest.raises(ValueError, match="canonical|duplicate|inventory"):
        campaign.verify_campaign(campaign_root, report_root)
    report_manifest_path.write_bytes(report_manifest_bytes)
    authority_path.write_bytes(authority_bytes)

    first_event_path = next((campaign_root / "ledger/events").iterdir())
    first_event_path.write_bytes(first_event_path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="JSON|event|sha256|bytes"):
        campaign.verify_campaign(campaign_root, report_root)


def _rehash_self_consistent_report_payload(
    campaign_root: Path,
    report_root: Path,
    relative: str,
    data: bytes,
) -> None:
    """Test-only adversary: rehash every downstream node after changing one payload."""
    from scripts import run_progressive_s1_cross_sections as campaign

    payload_path = report_root / relative
    payload_path.write_bytes(data)
    artifact_path = report_root / "artifact-inventory.csv"
    if relative != "artifact-inventory.csv":
        artifact_rows = list(
            csv.DictReader(artifact_path.read_text(encoding="utf-8").splitlines())
        )
        row = next(item for item in artifact_rows if item["relative_path"] == relative)
        row["bytes"] = str(len(data))
        row["sha256"] = hashlib.sha256(data).hexdigest()
        artifact_bytes = campaign._csv_projection(
            campaign.REPORT_CSV_COLUMNS["artifact-inventory.csv"], artifact_rows
        )
        artifact_path.write_bytes(artifact_bytes)

    def replace_ref(inventory: list[dict[str, object]], name: str, path: Path) -> None:
        expected = f"reports/authoritative/{name}"
        index = next(
            index
            for index, reference in enumerate(inventory)
            if reference["relative_path"] == expected
        )
        inventory[index] = campaign.file_ref(campaign_root, path)

    campaign_file_path = report_root / "campaign-file-manifest.json"
    campaign_files = _load(campaign_file_path)
    replace_ref(campaign_files["file_inventory"], relative, payload_path)
    replace_ref(
        campaign_files["file_inventory"], "artifact-inventory.csv", artifact_path
    )
    campaign_file_path.write_bytes(campaign.canonical_json_bytes(campaign_files))

    report_manifest_path = report_root / "report-manifest.json"
    report_manifest = _load(report_manifest_path)
    replace_ref(report_manifest["file_inventory"], relative, payload_path)
    replace_ref(
        report_manifest["file_inventory"], "artifact-inventory.csv", artifact_path
    )
    replace_ref(
        report_manifest["file_inventory"],
        "campaign-file-manifest.json",
        campaign_file_path,
    )
    report_manifest_path.write_bytes(campaign.canonical_json_bytes(report_manifest))

    authority_path = report_root / "terminal-authority.json"
    authority = _load(authority_path)
    authority["report_manifest"] = campaign.file_ref(
        campaign_root, report_manifest_path
    )
    if relative == "next-stage-decision.json":
        authority["decision"] = campaign.file_ref(campaign_root, payload_path)
    authority_payload = {
        key: value for key, value in authority.items() if key != "authority_id"
    }
    authority["authority_id"] = "s1ta-" + hashlib.sha256(
        campaign.canonical_json_bytes(authority_payload)
    ).hexdigest()
    authority_path.write_bytes(campaign.canonical_json_bytes(authority))


def test_verify_recomputes_every_payload_after_self_consistent_downstream_rehash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rehashing payload→inventories→manifests→authority cannot legalize changed semantics."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    recomputed: list[object] = []
    real_complete = campaign._complete_analysis_evidence

    def capture_complete(*args: object, **kwargs: object) -> object:
        result = real_complete(*args, **kwargs)
        recomputed.append(result)
        return result

    monkeypatch.setattr(campaign, "_complete_analysis_evidence", capture_complete)
    report_root = campaign.finalize_campaign(campaign_root, analysis_root)
    assert len(recomputed) == 1
    monkeypatch.setattr(
        campaign, "_complete_analysis_evidence", lambda *_args, **_kwargs: recomputed[0]
    )
    pristine = {
        path.relative_to(report_root).as_posix(): path.read_bytes()
        for path in report_root.rglob("*")
        if path.is_file()
    }
    array_relative = next(name for name in pristine if name.startswith("arrays/"))
    field_relative = next(
        name for name in pristine if name.startswith("plots/fields/")
    )
    targets = [
        "qualification-evidence.json",
        "results-index.csv",
        "mode-metrics.csv",
        "convergence-summary.csv",
        "sensitivity-summary.csv",
        "rejection-ledger.csv",
        "background-evidence.csv",
        "artifact-inventory.csv",
        "plots/convergence.svg",
        "plots/domain-sensitivity.svg",
        "plots/order-sensitivity.svg",
        "plots/adaptive-sensitivity.svg",
        field_relative,
        "field-atlas.md",
        "stage-report-zh.md",
        array_relative,
        "next-stage-decision.json",
    ]
    for relative in targets:
        for name, payload in pristine.items():
            (report_root / name).write_bytes(payload)
        original = pristine[relative]
        if relative == "qualification-evidence.json":
            changed = json.loads(original)
            changed["stage_state"] = "tampered-but-rehashed"
            mutation = campaign.canonical_json_bytes(changed)
        elif relative == "next-stage-decision.json":
            changed = json.loads(original)
            changed["blocker_reason"] = "tampered-but-rehashed"
            decision_payload = {
                key: value for key, value in changed.items() if key != "decision_id"
            }
            changed["decision_id"] = "s1dec-" + hashlib.sha256(
                campaign.canonical_json_bytes(decision_payload)
            ).hexdigest()
            mutation = campaign.canonical_json_bytes(changed)
        elif relative == "artifact-inventory.csv":
            lines = original.splitlines(keepends=True)
            mutation = b"".join([*lines, lines[1]])
        elif relative == array_relative:
            mutation = original[:-1] + bytes([original[-1] ^ 1])
        else:
            mutation = original + b"\n# self-consistent semantic tamper\n"
        _rehash_self_consistent_report_payload(
            campaign_root, report_root, relative, mutation
        )
        with pytest.raises(
            ValueError, match="recomput|projection|payload|decision|duplicate|unique"
        ):
            campaign.verify_campaign(campaign_root, report_root)

    for mutation_kind in ("physical-role", "row-order"):
        for name, payload in pristine.items():
            (report_root / name).write_bytes(payload)
        artifact_rows = list(
            csv.DictReader(
                pristine["artifact-inventory.csv"].decode("utf-8").splitlines()
            )
        )
        if mutation_kind == "physical-role":
            artifact_rows[0]["physical_role"] = "self-consistent-forged-role"
        else:
            artifact_rows.reverse()
        mutation = campaign._csv_projection(
            campaign.REPORT_CSV_COLUMNS["artifact-inventory.csv"], artifact_rows
        )
        _rehash_self_consistent_report_payload(
            campaign_root, report_root, "artifact-inventory.csv", mutation
        )
        with pytest.raises(ValueError, match="artifact inventory|recomput|canonical"):
            campaign.verify_campaign(campaign_root, report_root)


def test_finalize_rejects_stale_null_termination_parent_until_reanalysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A termination published after complete analysis forces a fresh exact termination-bound parent."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    assert _load(analysis_root / "analysis-manifest.json")["analysis_seed"]["termination_request"] is None
    message = tmp_path / "late-stop.txt"
    message.write_text("Stop after analysis but before finalization.\n", encoding="utf-8")
    preflight_root = campaign_root / "preflight/authoritative"
    termination = campaign.terminate_campaign(campaign_root, preflight_root, message)
    with pytest.raises(ValueError, match="termination"):
        campaign.finalize_campaign(campaign_root, analysis_root)
    fixed_ref = _load(analysis_root / "analysis-manifest.json")["analysis_seed"][
        "parent_analysis_manifest"
    ]
    fixed_root = campaign.validate_file_ref(campaign_root, fixed_ref).parent
    refreshed = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=fixed_root,
    )
    assert _load(refreshed / "analysis-manifest.json")["analysis_seed"][
        "termination_request"
    ] == campaign.file_ref(campaign_root, termination)
    report_root = campaign.finalize_campaign(campaign_root, refreshed)
    assert campaign.verify_campaign(campaign_root, report_root) == report_root


def test_actual_authorize_finalize_race_has_one_shared_lock_winner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real finalizer excludes authorization and leaves no post-terminal authorization state."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    message = tmp_path / "late-authorize.txt"
    message.write_text("This authorization must lose to finalization.\n", encoding="utf-8")
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()
    real_rename = campaign._rename_directory_noreplace

    def blocking_report_rename(source: object, target: object) -> None:
        if Path(target) == campaign_root / "reports/authoritative":
            child_connection.send("finalize-publishing")
            assert child_connection.recv() == "release"
        real_rename(source, target)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", blocking_report_rename)
    process = context.Process(
        target=_invoke_campaign_command_in_child,
        args=(lambda: campaign.finalize_campaign(campaign_root, analysis_root), child_connection),
    )
    process.start()
    assert parent_connection.poll(60.0)
    assert parent_connection.recv() == "finalize-publishing"
    with pytest.raises(RuntimeError, match="lock is busy"):
        campaign.authorize_campaign(campaign_root, preflight_root, "anchor", message, 4)
    parent_connection.send("release")
    assert parent_connection.poll(10.0)
    assert parent_connection.recv()[0] == "ok"
    process.join(timeout=10.0)
    assert process.exitcode == 0
    assert not (campaign_root / "frozen-inputs/authorization-anchor-race.json").exists()
    with pytest.raises(ValueError, match="terminal authority"):
        campaign.analyse_campaign(campaign_root, preflight_root, "complete")


@pytest.mark.parametrize(
    ("branch", "expected_decision"),
    [
        ("preflight-blocked", "blocked"),
        ("partial-anchor", "stop-complete"),
        ("partial-main", "stop-complete"),
    ],
)
def test_finalize_verify_all_non_normal_terminal_parent_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    branch: str,
    expected_decision: str,
) -> None:
    """Blocked preflight, early anchor, and partial main each retain their exact closed parent set."""
    from scripts import run_progressive_s1_cross_sections as campaign

    if branch == "preflight-blocked":
        runner = _FakeRunner(missing_geometry="circular")
        campaign_root = _materialize(tmp_path, monkeypatch, runner=runner)
        preflight_root = _preflight(campaign_root, monkeypatch, runner)
        complete_root = campaign.analyse_campaign(
            campaign_root, preflight_root, "complete"
        )
        seed = _load(complete_root / "analysis-manifest.json")["analysis_seed"]
        assert seed["parent_analysis_manifest"] is None
        assert [item["relative_path"] for item in seed["source_inventory"]] == [
            "campaign-manifest.json",
            "preflight/authoritative/preflight-authority.json",
            "preflight/authoritative/preflight-report.json",
        ]
    elif branch == "partial-anchor":
        campaign_root = _materialize(tmp_path, monkeypatch)
        preflight_root = _preflight(campaign_root, monkeypatch)
        authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
        _seed_anchor_attempts(campaign_root, authorization, count=1, accepted=False)
        anchor_root = campaign.analyse_campaign(campaign_root, preflight_root, "anchor")
        complete_root = campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "complete",
            parent_analysis_root=anchor_root,
        )
    else:
        campaign_root, _, anchor_root = _seed_main_ready_campaign(tmp_path, monkeypatch)
        preflight_root = campaign_root / "preflight/authoritative"
        main_authorization = campaign_root / "frozen-inputs/authorization-main.json"
        authorization_record = _load(main_authorization)
        plan = _load(campaign_root / "invocation-plan.json")
        parents = {
            "preflight_report": authorization_record["preflight_report"],
            "authorization": campaign.file_ref(campaign_root, main_authorization),
            "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
            "anchor_decision": authorization_record["anchor_decision"],
            "fixed_analysis_manifest": None,
            "adaptive_selection": None,
            "case_analysis_manifests": [],
        }
        first_main = next(item for item in plan["mandatory"] if item["phase"] == "main")
        _seed_finished_claim(
            campaign_root,
            main_authorization,
            "main",
            first_main,
            parents,
            accepted=True,
        )
        message = tmp_path / "partial-main-stop.txt"
        message.write_text("Stop after one main coarse attempt.\n", encoding="utf-8")
        termination = campaign.terminate_campaign(campaign_root, preflight_root, message)
        complete_root = campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "complete",
            parent_analysis_root=anchor_root,
        )
        seed = _load(complete_root / "analysis-manifest.json")["analysis_seed"]
        assert seed["termination_request"] == campaign.file_ref(campaign_root, termination)
        assert not any(
            str(item["relative_path"]).endswith("/analysis-manifest.json")
            and item != seed["parent_analysis_manifest"]
            for item in seed["source_inventory"]
        )

    report_root = campaign.finalize_campaign(campaign_root, complete_root)
    assert _load(report_root / "next-stage-decision.json")["decision"] == expected_decision
    assert campaign.verify_campaign(campaign_root, report_root) == report_root


@pytest.mark.parametrize("active_command", ["run-next", "retry"])
@pytest.mark.parametrize("competing_command", ["analyse", "finalize", "verify"])
def test_actual_analysis_audit_commands_lose_to_active_execution_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    active_command: str,
    competing_command: str,
) -> None:
    """Every real analysis/audit entrypoint shares the nonblocking execution flock."""
    from scripts import run_progressive_s1_cross_sections as campaign

    if active_command == "run-next":
        campaign_root = _materialize(tmp_path, monkeypatch)
        preflight_root = _preflight(campaign_root, monkeypatch)
        authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
        operation = lambda: campaign.run_next(campaign_root, "anchor", authorization)
    else:
        campaign_root, authorization, anchor_root, roots = _seed_retry_ready_main_campaign(
            tmp_path, monkeypatch
        )
        preflight_root = campaign_root / "preflight/authoritative"
        planned_id = next(
            item["planned_id"]
            for item in _load(campaign_root / "invocation-plan.json")["mandatory"]
            if item["phase"] == "main"
        )
        operation = lambda: campaign.retry_attempt(
            campaign_root, planned_id, authorization, anchor_root, roots
        )
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()

    def wait_during_communicate() -> None:
        child_connection.send("execution-holds-lock")
        assert child_connection.recv() == "release"

    monkeypatch.setattr(
        campaign,
        "_POPEN",
        _FakePopen(_FakeProcess(2, "", "synthetic failure", wait_during_communicate)),
    )
    process = context.Process(
        target=_invoke_campaign_command_in_child,
        args=(operation, child_connection),
    )
    process.start()
    assert parent_connection.poll(10.0)
    assert parent_connection.recv() == "execution-holds-lock"
    competitor = {
        "analyse": lambda: campaign.analyse_campaign(
            campaign_root, preflight_root, "anchor"
        ),
        "finalize": lambda: campaign.finalize_campaign(
            campaign_root, campaign_root / "missing-analysis"
        ),
        "verify": lambda: campaign.verify_campaign(
            campaign_root, campaign_root / "reports/authoritative"
        ),
    }[competing_command]
    with pytest.raises(RuntimeError, match="lock is busy"):
        competitor()
    parent_connection.send("release")
    assert parent_connection.poll(10.0)
    assert parent_connection.recv()[0] == "ok"
    process.join(timeout=10.0)
    assert process.exitcode == 0
    assert not (campaign_root / "reports/authoritative").exists()


@pytest.mark.parametrize("loser", ["run-next", "retry"])
def test_actual_finalize_excludes_execution_and_leaves_no_post_terminal_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, loser: str
) -> None:
    """Once finalization owns the flock, execution loses; after publication it cannot claim."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _real_complete_analysis(tmp_path, monkeypatch)
    ledger_before = len(campaign._validated_ledger(campaign_root))
    context = multiprocessing.get_context("fork")
    parent_connection, child_connection = context.Pipe()
    real_rename = campaign._rename_directory_noreplace

    def blocking_report_rename(source: object, target: object) -> None:
        if Path(target) == campaign_root / "reports/authoritative":
            child_connection.send("finalize-holds-lock")
            assert child_connection.recv() == "release"
        real_rename(source, target)

    monkeypatch.setattr(campaign, "_rename_directory_noreplace", blocking_report_rename)
    process = context.Process(
        target=_invoke_campaign_command_in_child,
        args=(lambda: campaign.finalize_campaign(campaign_root, analysis_root), child_connection),
    )
    process.start()
    assert parent_connection.poll(60.0)
    assert parent_connection.recv() == "finalize-holds-lock"
    authorization = campaign_root / "frozen-inputs/authorization-main.json"
    if loser == "run-next":
        operation = lambda: campaign.run_next(campaign_root, "main", authorization)
    else:
        planned_id = next(
            item["planned_id"]
            for item in _load(campaign_root / "invocation-plan.json")["mandatory"]
            if item["phase"] == "main"
        )
        operation = lambda: campaign.retry_attempt(campaign_root, planned_id, authorization)
    with pytest.raises(RuntimeError, match="lock is busy"):
        operation()
    parent_connection.send("release")
    assert parent_connection.poll(10.0)
    assert parent_connection.recv()[0] == "ok"
    process.join(timeout=10.0)
    assert process.exitcode == 0
    assert len(campaign._validated_ledger(campaign_root)) == ledger_before
    with pytest.raises(ValueError, match="terminal authority"):
        operation()


def test_fixed_analysis_refuses_common_definition_failure_on_last_mandatory_finish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second common key on mandatory finish 26 routes to partial-main complete, never selection."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_root = _seed_main_ready_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    plan = _load(campaign_root / "invocation-plan.json")
    record = _load(authorization)
    parents = {
        "preflight_report": record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": record["anchor_analysis_manifest"],
        "anchor_decision": record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    entries = [item for item in plan["mandatory"] if item["phase"] == "main"]
    first_failure_case = entries[0]["case_id"]
    last_failure_case = entries[-1]["case_id"]
    assert first_failure_case != last_failure_case
    for index, entry in enumerate(entries):
        common_failure = index in {0, len(entries) - 1}
        _seed_finished_claim(
            campaign_root,
            authorization,
            "main",
            entry,
            parents,
            accepted=not common_failure,
            failure_reason="artifact-file-set-contract",
        )
    case_root_by_id = {
        case_id: campaign.analyse_campaign(
            campaign_root, preflight_root, "case", case_id=case_id
        )
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    }
    roots = list(case_root_by_id.values())
    with pytest.raises(ValueError, match="common blocker"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "fixed",
            parent_analysis_root=anchor_root,
            case_analysis_roots=roots,
        )
    complete = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=anchor_root,
        case_analysis_roots=roots,
    )
    assert not (complete / "adaptive-selection.json").exists()


def test_fixed_analysis_refuses_common_definition_failure_created_by_last_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last retry can create the second common key and must still prevent fixed publication."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_root = _seed_main_ready_campaign(tmp_path, monkeypatch)
    preflight_root = campaign_root / "preflight/authoritative"
    plan = _load(campaign_root / "invocation-plan.json")
    record = _load(authorization)
    parents = {
        "preflight_report": record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": record["anchor_analysis_manifest"],
        "anchor_decision": record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    entries = [item for item in plan["mandatory"] if item["phase"] == "main"]
    first_case = entries[0]["case_id"]
    retry_entry = next(item for item in entries if item["case_id"] != first_case)
    for entry in entries:
        if entry is entries[0]:
            _seed_finished_claim(
                campaign_root,
                authorization,
                "main",
                entry,
                parents,
                accepted=False,
                failure_reason="artifact-manifest-contract",
            )
        elif entry["planned_id"] == retry_entry["planned_id"]:
            _seed_finished_claim(
                campaign_root,
                authorization,
                "main",
                entry,
                parents,
                accepted=False,
                failure_reason="producer-bundle-incomplete",
            )
        else:
            _seed_finished_claim(
                campaign_root, authorization, "main", entry, parents, accepted=True
            )
    case_root_by_id = {
        case_id: campaign.analyse_campaign(
            campaign_root, preflight_root, "case", case_id=case_id
        )
        for case_id in sorted(campaign.CASE_IDS)
        if case_id != "s1-rectangle-anchor"
    }
    roots = list(case_root_by_id.values())

    def malformed_bundle_process(command: list[str], _: object) -> object:
        input_path = Path(command[2])
        producer_root = Path(command[4])
        bundle = _write_producer_bundle(campaign_root, input_path, producer_root)
        producer_manifest = _load(bundle / "manifest.json")
        producer_manifest["files"]["result.json"]["sha256"] = "f" * 64
        (bundle / "manifest.json").write_bytes(campaign.canonical_json_bytes(producer_manifest))
        stdout = json.dumps(
            {
                "status": "accepted",
                "case_id": _load(input_path)["case_id"],
                "artifact_directory": str(bundle),
                "reference": None,
                "capability_limitations": ["synthetic retry fixture"],
            }
        )
        return _FakeProcess(0, stdout, "")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(malformed_bundle_process))
    campaign.retry_attempt(
        campaign_root,
        retry_entry["planned_id"],
        authorization,
        anchor_root,
        roots,
    )
    retried_case = str(retry_entry["case_id"])
    case_root_by_id[retried_case] = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "case",
        case_id=retried_case,
    )
    fresh_roots = list(case_root_by_id.values())
    with pytest.raises(ValueError, match="common blocker"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "fixed",
            parent_analysis_root=anchor_root,
            case_analysis_roots=fresh_roots,
        )


def _run_real_synthetic_anchor_analysis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    fine_field_shift_um: float = 0.0,
    coarse_principal_effective_area_um2: float | None = None,
) -> tuple[Path, Path]:
    """Run real staging and analysis paths against seven-file synthetic bundles."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root = _materialize(tmp_path, monkeypatch)
    preflight_root = _preflight(campaign_root, monkeypatch)
    authorization = _authorize_anchor(campaign_root, preflight_root, tmp_path)
    offsets = {
        "m1-coarse": 0.0,
        "m1-medium": 2.0e-5,
        "m1-fine": 5.0e-5,
        "d6-fine": 7.0e-5,
    }

    def synthetic_process(command: list[str], _: object) -> object:
        input_path = Path(command[2])
        producer_root = Path(command[4])
        level_id = input_path.stem.rsplit("--", 1)[1]
        bundle = _write_producer_bundle(
            campaign_root,
            input_path,
            producer_root,
            distinct_fields=True,
            principal_neff=1.5129597347474169 + offsets[level_id],
            principal_effective_area_um2=(
                coarse_principal_effective_area_um2
                if level_id == "m1-coarse"
                and coarse_principal_effective_area_um2 is not None
                else 0.2
            ),
            principal_field_shift_um=(
                fine_field_shift_um if level_id == "m1-fine" else 0.0
            ),
        )
        stdout = json.dumps(
            {
                "status": "accepted",
                "case_id": _load(input_path)["case_id"],
                "artifact_directory": str(bundle),
                "reference": None,
                "capability_limitations": ["fake producer fixture"],
            }
        )
        return _FakeProcess(0, stdout, "")

    monkeypatch.setattr(campaign, "_POPEN", _FakePopen(synthetic_process))
    for _ in range(4):
        campaign.run_next(campaign_root, "anchor", authorization)
    return campaign_root, campaign.analyse_campaign(
        campaign_root, preflight_root, "anchor"
    )


def test_coarse_medium_identity_is_continuity_only_not_formal_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A large coarse trend cannot become a formal mesh/scalar/bound reliability gate."""
    _, analysis_root = _run_real_synthetic_anchor_analysis(
        tmp_path, monkeypatch, coarse_principal_effective_area_um2=0.4
    )
    qualification = _load(analysis_root / "qualification-evidence.json")
    rectangle = next(
        row
        for row in qualification["case_records"]
        if row["case_id"] == "s1-rectangle-anchor"
    )
    identity_gates = [
        gate
        for gate in qualification["gate_records"]
        if gate["comparison_kind"] == "identity"
    ]
    assert identity_gates
    assert {gate["metric"] for gate in identity_gates} == {"identity-continuity"}
    assert rectangle["conclusion"] == "accepted"
    assert rectangle["reliable_returned_bound_track"] is True


def test_real_analysis_consumes_validated_bundles_tracking_gates_and_poynting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Authoritative evidence comes from Task 5–7 engines, never raw-index placeholders."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _run_real_synthetic_anchor_analysis(
        tmp_path, monkeypatch
    )
    qualification = _load(analysis_root / "qualification-evidence.json")
    rectangle = next(
        record
        for record in qualification["case_records"]
        if record["case_id"] == "s1-rectangle-anchor"
    )
    assert rectangle["principal_track_id"].startswith("track-")
    assert rectangle["reliable_returned_bound_track"] is True
    assert qualification["sampled_poynting_records"]
    assert all(
        record["native_power_w"] > 0.0
        for record in qualification["sampled_poynting_records"]
        if record["gates_applied"]
    )
    metrics = {gate["metric"] for gate in qualification["gate_records"]}
    assert {
        "delta-neff",
        "overlap-161",
        "overlap-81",
        "sampled-poynting-reconciliation",
        "sampled-poynting-nested-quadrature",
        "sampled-poynting-positive",
    } <= metrics
    sampled_gates = [
        gate
        for gate in qualification["gate_records"]
        if gate["metric"].startswith("sampled-poynting-")
    ]
    assert sampled_gates
    assert all(
        gate["passed"]
        == (
            gate["observed"] > gate["threshold"]
            if gate["operator"] == ">"
            else gate["observed"] <= gate["threshold"]
        )
        for gate in sampled_gates
    )
    assert any(
        gate["comparison_kind"] == "identity"
        and gate["left_level"] == "m1-coarse"
        and gate["right_level"] == "m1-medium"
        for gate in qualification["gate_records"]
    )
    assert qualification["mode_assignments"]
    assert all(
        assignment["identity_resolved"] is True
        for assignment in qualification["mode_assignments"]
    )
    fine_delta = next(
        gate["observed"]
        for gate in qualification["gate_records"]
        if gate["metric"] == "delta-neff"
        and gate["left_level"] == "m1-medium"
        and gate["right_level"] == "m1-fine"
        and gate["track_id"] == rectangle["principal_track_id"]
    )
    assert fine_delta == pytest.approx(3.0e-5, abs=1e-15)
    assert qualification["old_1c_comparison"]["fine_principal_real"] == pytest.approx(
        1.5129597347474169 + 5.0e-5
    )
    source_inventory = _load(analysis_root / "analysis-manifest.json")["analysis_seed"][
        "source_inventory"
    ]
    assert all(campaign.validate_file_ref(campaign_root, item).is_file() for item in source_inventory)


def test_anchor_decision_uses_real_tracking_gates_not_only_bundle_acceptance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Four accepted bundles cannot enable main after a real anchor stability gate fails."""
    _, analysis_root = _run_real_synthetic_anchor_analysis(
        tmp_path, monkeypatch, fine_field_shift_um=0.5
    )
    qualification = _load(analysis_root / "qualification-evidence.json")
    rectangle = next(
        row
        for row in qualification["case_records"]
        if row["case_id"] == "s1-rectangle-anchor"
    )
    assert any(
        gate["passed"] is False
        for gate in qualification["gate_records"]
        if gate["case_id"] == "s1-rectangle-anchor"
    )
    decision = _load(analysis_root / "anchor-decision.json")
    assert decision["conclusion"] == rectangle["conclusion"]
    assert decision["reason_code"] == rectangle["reason"]
    assert decision["main_enabled"] is False


def test_main_authorization_rejects_rehashed_accepted_decision_over_failed_qualification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A forged accepted decision cannot override its authenticated failed gate evidence."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _run_real_synthetic_anchor_analysis(
        tmp_path, monkeypatch, fine_field_shift_um=0.5
    )
    qualification = _load(analysis_root / "qualification-evidence.json")
    assert qualification["anchor_accepted"] is False
    decision_path = analysis_root / "anchor-decision.json"
    decision = _load(decision_path)
    decision["conclusion"] = "accepted"
    decision["reason_code"] = "all-anchor-gates-passed"
    decision["main_enabled"] = True
    decision_payload = {
        key: value for key, value in decision.items() if key != "decision_id"
    }
    decision["decision_id"] = "s1ad-" + hashlib.sha256(
        campaign.canonical_json_bytes(decision_payload)
    ).hexdigest()
    decision_path.write_bytes(campaign.canonical_json_bytes(decision))
    manifest_path = analysis_root / "analysis-manifest.json"
    manifest = _load(manifest_path)
    manifest["output_inventory"] = [
        campaign.file_ref(
            campaign_root, campaign.validate_file_ref(campaign_root, reference)
        )
        if not str(reference["relative_path"]).endswith("/anchor-decision.json")
        else campaign.file_ref(campaign_root, decision_path)
        for reference in manifest["output_inventory"]
    ]
    manifest["output_inventory"].sort(key=lambda reference: reference["relative_path"])
    manifest_path.write_bytes(campaign.canonical_json_bytes(manifest))

    message = tmp_path / "forged-main-authorization.txt"
    message.write_text("This failed anchor must not authorize main.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="qualification|anchor"):
        campaign.authorize_campaign(
            campaign_root,
            campaign_root / "preflight/authoritative",
            "main",
            message,
            30,
            analysis_root,
        )
    assert not campaign._fixed_authorization_path(campaign_root, "main").exists()


@pytest.mark.parametrize(
    ("target", "invalid_version"),
    [
        ("qualification", True),
        ("qualification", 1.0),
        ("decision", True),
        ("decision", 1.0),
    ],
)
def test_main_authorization_rejects_rehashed_non_integer_anchor_schema_versions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    invalid_version: object,
) -> None:
    """JSON bool/float equality with 1 cannot satisfy an exact integer schema contract."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, analysis_root = _run_real_synthetic_anchor_analysis(
        tmp_path, monkeypatch
    )
    qualification_path = analysis_root / "qualification-evidence.json"
    decision_path = analysis_root / "anchor-decision.json"
    qualification = _load(qualification_path)
    decision = _load(decision_path)
    if target == "qualification":
        qualification["schema_version"] = invalid_version
        qualification_path.write_bytes(campaign.canonical_json_bytes(qualification))
    qualification_ref = campaign.file_ref(campaign_root, qualification_path)
    decision["gate_record_refs"] = [qualification_ref]
    if target == "decision":
        decision["schema_version"] = invalid_version
    decision_payload = {
        key: value for key, value in decision.items() if key != "decision_id"
    }
    decision["decision_id"] = "s1ad-" + hashlib.sha256(
        campaign.canonical_json_bytes(decision_payload)
    ).hexdigest()
    decision_path.write_bytes(campaign.canonical_json_bytes(decision))

    manifest_path = analysis_root / "analysis-manifest.json"
    manifest = _load(manifest_path)
    replacement_refs = {
        qualification_path.name: qualification_ref,
        decision_path.name: campaign.file_ref(campaign_root, decision_path),
    }
    manifest["output_inventory"] = [
        replacement_refs[Path(str(reference["relative_path"])).name]
        if Path(str(reference["relative_path"])).name in replacement_refs
        else campaign.file_ref(
            campaign_root, campaign.validate_file_ref(campaign_root, reference)
        )
        for reference in manifest["output_inventory"]
    ]
    manifest["output_inventory"].sort(key=lambda reference: reference["relative_path"])
    manifest_path.write_bytes(campaign.canonical_json_bytes(manifest))

    message = tmp_path / f"invalid-{target}-{invalid_version!r}.txt"
    message.write_text("A non-integer schema version must not authorize main.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="schema|qualification|anchor"):
        campaign.authorize_campaign(
            campaign_root,
            campaign_root / "preflight/authoritative",
            "main",
            message,
            30,
            analysis_root,
        )
    assert not campaign._fixed_authorization_path(campaign_root, "main").exists()


def test_partial_main_rejects_case_parent_created_before_current_termination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every case parent freezes the same fixed termination state as partial-main complete."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, anchor_root = _seed_main_ready_campaign(
        tmp_path, monkeypatch
    )
    preflight_root = campaign_root / "preflight/authoritative"
    plan = _load(campaign_root / "invocation-plan.json")
    authorization_record = _load(authorization)
    parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    first_case = next(
        entry["case_id"]
        for entry in plan["mandatory"]
        if entry["phase"] == "main"
    )
    for entry in plan["mandatory"]:
        if entry["phase"] == "main" and entry["case_id"] == first_case:
            _seed_finished_claim(
                campaign_root, authorization, "main", entry, parents, accepted=True
            )
    old_case_root = campaign.analyse_campaign(
        campaign_root, preflight_root, "case", case_id=first_case
    )
    assert _load(old_case_root / "analysis-manifest.json")["analysis_seed"][
        "termination_request"
    ] is None
    message = tmp_path / "partial-main-termination.txt"
    message.write_text("Stop after the first complete main case.\n", encoding="utf-8")
    termination = campaign.terminate_campaign(
        campaign_root, preflight_root, message
    )
    with pytest.raises(ValueError, match="termination|stale"):
        campaign.analyse_campaign(
            campaign_root,
            preflight_root,
            "complete",
            parent_analysis_root=anchor_root,
            case_analysis_roots=[old_case_root],
        )
    refreshed = campaign.analyse_campaign(
        campaign_root, preflight_root, "case", case_id=first_case
    )
    assert _load(refreshed / "analysis-manifest.json")["analysis_seed"][
        "termination_request"
    ] == campaign.file_ref(campaign_root, termination)
    complete = campaign.analyse_campaign(
        campaign_root,
        preflight_root,
        "complete",
        parent_analysis_root=anchor_root,
        case_analysis_roots=[refreshed],
    )
    assert complete.is_dir()


def test_case_analysis_reads_only_its_explicit_case_ledger_and_bundle_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A case parent must not manufacture or inspect evidence from sibling cases."""
    from scripts import run_progressive_s1_cross_sections as campaign

    campaign_root, authorization, _ = _seed_main_ready_campaign(tmp_path, monkeypatch)
    plan = _load(campaign_root / "invocation-plan.json")
    authorization_record = _load(authorization)
    parents = {
        "preflight_report": authorization_record["preflight_report"],
        "authorization": campaign.file_ref(campaign_root, authorization),
        "anchor_analysis_manifest": authorization_record["anchor_analysis_manifest"],
        "anchor_decision": authorization_record["anchor_decision"],
        "fixed_analysis_manifest": None,
        "adaptive_selection": None,
        "case_analysis_manifests": [],
    }
    main_entries = [entry for entry in plan["mandatory"] if entry["phase"] == "main"]
    target = str(main_entries[0]["case_id"])
    sibling = next(str(entry["case_id"]) for entry in main_entries if entry["case_id"] != target)
    for entry in main_entries:
        if entry["case_id"] in {target, sibling}:
            _seed_finished_claim(
                campaign_root, authorization, "main", entry, parents, accepted=True
            )
    observed: list[str] = []
    real = campaign._engine_case_evidence

    def observe(*args: object, **kwargs: object) -> object:
        observed.append(str(args[4]))
        return real(*args, **kwargs)

    monkeypatch.setattr(campaign, "_engine_case_evidence", observe)
    analysis = campaign.analyse_campaign(
        campaign_root,
        campaign_root / "preflight/authoritative",
        "case",
        case_id=target,
    )
    qualification = _load(analysis / "qualification-evidence.json")
    assert observed == [target]
    assert {row["case_id"] for row in qualification["attempts"]} == {target}
    sibling_record = next(
        row for row in qualification["case_records"] if row["case_id"] == sibling
    )
    assert sibling_record["conclusion"] is None
    assert sibling_record["reason"] == "outside-analysis-scope"


def test_visual_payload_bytes_follow_real_gate_and_sampled_field_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plots and atlas panels are deterministic projections of actual evidence values."""
    from scripts import run_progressive_s1_cross_sections as campaign

    _, baseline_root = _run_real_synthetic_anchor_analysis(
        tmp_path / "baseline", monkeypatch, fine_field_shift_um=0.0
    )
    _, shifted_root = _run_real_synthetic_anchor_analysis(
        tmp_path / "shifted", monkeypatch, fine_field_shift_um=0.09
    )
    baseline = _load(baseline_root / "qualification-evidence.json")
    shifted = _load(shifted_root / "qualification-evidence.json")
    baseline_overlap = next(
        gate["observed"]
        for gate in baseline["gate_records"]
        if gate["metric"] == "overlap-161"
        and gate["left_level"] == "m1-medium"
        and gate["right_level"] == "m1-fine"
        and gate["track_id"]
        == next(
            record["principal_track_id"]
            for record in baseline["case_records"]
            if record["case_id"] == "s1-rectangle-anchor"
        )
    )
    shifted_overlap = next(
        gate["observed"]
        for gate in shifted["gate_records"]
        if gate["metric"] == "overlap-161"
        and gate["left_level"] == "m1-medium"
        and gate["right_level"] == "m1-fine"
        and gate["track_id"]
        == next(
            record["principal_track_id"]
            for record in shifted["case_records"]
            if record["case_id"] == "s1-rectangle-anchor"
        )
    )
    assert shifted_overlap != baseline_overlap
    baseline_outputs = campaign._analysis_visual_payloads(baseline)
    shifted_outputs = campaign._analysis_visual_payloads(shifted)
    assert baseline_outputs["plots/convergence.svg"] != shifted_outputs[
        "plots/convergence.svg"
    ]
    principal = "plots/fields/s1-rectangle-anchor-principal.svg"
    assert baseline_outputs[principal] != shifted_outputs[principal]
    assert b"synthetic evidence panel" not in baseline_outputs[principal]
    assert b"radialGradient" not in baseline_outputs[principal]
    atlas = baseline_outputs["field-atlas.md"].decode("utf-8")
    for link in re.findall(r"!\[[^]]*\]\(([^)]+)\)", atlas):
        assert link in baseline_outputs


def test_chinese_report_names_real_tracks_metrics_gates_and_hypothesis_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The narrative carries the evidence itself instead of only pointing at JSON."""
    from scripts import run_progressive_s1_cross_sections as campaign

    _, analysis_root = _run_real_synthetic_anchor_analysis(tmp_path, monkeypatch)
    qualification = _load(analysis_root / "qualification-evidence.json")
    rectangle = next(
        row
        for row in qualification["case_records"]
        if row["case_id"] == "s1-rectangle-anchor"
    )
    convergence = next(
        row
        for row in qualification["convergence_rows"]
        if row["track_id"] == rectangle["principal_track_id"]
    )
    report = campaign._stage_report_zh(qualification).decode("utf-8")
    assert rectangle["principal_track_id"] in report
    assert repr(convergence["delta_neff"]) in report
    assert repr(convergence["field_overlap"]) in report
    assert "m1-medium→m1-fine" in report
    assert "all-applicable-gates-passed" in report
    assert "reference_principal_real" in report
    assert repr(qualification["old_1c_comparison"]["absolute_difference"]) in report


def test_chinese_report_uses_per_case_delta_neff_only_sensitivity_envelopes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each case gets its own original/rescue delta-neff envelope; other metrics cannot inflate it."""
    from scripts import run_progressive_s1_cross_sections as campaign

    _, analysis_root = _run_real_synthetic_anchor_analysis(tmp_path, monkeypatch)
    qualification = _load(analysis_root / "qualification-evidence.json")
    rows = [
        row
        for name in ("convergence_rows", "sensitivity_rows")
        for row in qualification[name]
        if row.get("comparison_kind", "mesh") in {"mesh", "domain", "order"}
    ]
    rows[0]["effective_area_relative_drift"] = 987654.0
    unrelated = json.loads(json.dumps(rows[0]))
    unrelated["track_id"] = "track-not-principal"
    unrelated["delta_neff"] = 999.0
    qualification["sensitivity_rows"].append(unrelated)
    report = campaign._stage_report_zh(qualification).decode("utf-8")
    for record in qualification["case_records"]:
        values = [
            abs(float(row["delta_neff"]))
            for row in rows
            if row["case_id"] == record["case_id"]
            and row.get("track_id") == record.get("principal_track_id")
            and row.get("delta_neff") is not None
        ]
        if (
            record.get("conclusion") == "accepted"
            and record.get("principal_track_stable") is True
            and values
        ):
            expected = max((1e-4, *values))
            assert f"{record['case_id']} 的经验 sensitivity envelope={expected!r}" in report
        else:
            assert f"{record['case_id']} 的经验 sensitivity envelope=unavailable" in report
    assert "sensitivity envelope 至少为 987654.0" not in report
    assert "sensitivity envelope=999.0" not in report


def test_h_shape_drift_evidence_excludes_identity_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Coarse identity is an identity gate, not a shape-sensitivity perturbation."""
    _, analysis_root = _run_real_synthetic_anchor_analysis(tmp_path, monkeypatch)
    qualification = _load(analysis_root / "qualification-evidence.json")
    rectangle = next(
        row
        for row in qualification["case_records"]
        if row["case_id"] == "s1-rectangle-anchor"
    )
    assert {
        row["comparison_kind"] for row in rectangle["comparison_drifts"]
    } <= {"mesh", "domain", "order"}


def test_degenerate_report_panels_require_stable_subspace_evidence() -> None:
    """Multiplicity alone cannot be reported as a reliable degenerate subspace."""
    from scripts.progressive_s1_analysis import GateRecord
    from scripts.run_progressive_s1_cross_sections import _stable_degenerate_track_ids

    endpoint_map = {
        ("m1-fine", "track-000"): {
            "raw_mode_indices": (0, 1),
        }
    }
    comparison = {
        "comparison_kind": "mesh",
        "left": {"level_id": "m1-medium"},
        "right": {"level_id": "m1-fine"},
        "assignments": [
            {
                "track_id": "track-000",
                "left_raw_mode_indices": (0, 1),
                "right_raw_mode_indices": (0, 1),
            }
        ],
        "cluster_edges": [
            {
                "left_raw_mode_indices": (0, 1),
                "right_raw_mode_indices": (0, 1),
                "stable": False,
            }
        ],
    }
    final_pairs = {"mesh": ("m1-medium", "m1-fine")}

    assert _stable_degenerate_track_ids(endpoint_map, [comparison], final_pairs) == set()
    comparison["cluster_edges"][0]["stable"] = True
    assert _stable_degenerate_track_ids(endpoint_map, [comparison], final_pairs) == {
        "track-000"
    }
    endpoint_map[("d6-fine", "track-000")] = {"raw_mode_indices": (0, 1)}
    missing_domain_assignment = {
        "comparison_kind": "domain",
        "left": {"level_id": "m1-fine"},
        "right": {"level_id": "d6-fine"},
        "assignments": [],
        "cluster_edges": [],
    }
    final_pairs["domain"] = ("m1-fine", "d6-fine")
    assert _stable_degenerate_track_ids(
        endpoint_map, [comparison, missing_domain_assignment], final_pairs
    ) == set()
    missing_domain_assignment["assignments"] = [
        {
            "track_id": "track-000",
            "left_raw_mode_indices": (0, 1),
            "right_raw_mode_indices": (0, 1),
        }
    ]
    missing_domain_assignment["cluster_edges"] = [
        {
            "left_raw_mode_indices": (0, 1),
            "right_raw_mode_indices": (0, 1),
            "stable": True,
        }
    ]
    canonical_unidentifiable = GateRecord(
        "case", "track-000", "mesh", "m1-medium", "m1-fine",
        "canonical-individual-identifiability", None, "==", 1.0, False,
        "canonical-individual-metrics-unidentifiable",
    )
    assert _stable_degenerate_track_ids(
        endpoint_map,
        [comparison, missing_domain_assignment],
        final_pairs,
        gates=[canonical_unidentifiable],
        accepted_levels={"m1-medium", "m1-fine", "d6-fine"},
        returned_track_ids={"track-000"},
    ) == {"track-000"}
    quality_failure = GateRecord(
        "case", "track-000", "domain", "m1-fine", "d6-fine",
        "eigen-residual", 2e-8, "<=", 1e-8, False, "eigen-residual-quality",
    )
    assert _stable_degenerate_track_ids(
        endpoint_map,
        [comparison, missing_domain_assignment],
        final_pairs,
        gates=[canonical_unidentifiable, quality_failure],
        accepted_levels={"m1-medium", "m1-fine", "d6-fine"},
        returned_track_ids={"track-000"},
    ) == set()
