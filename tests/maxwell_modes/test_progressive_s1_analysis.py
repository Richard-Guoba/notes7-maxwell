from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import platform
from typing import Callable
import warnings
import zipfile

import numpy as np
import pytest

from experiments.maxwell_modes.artifacts import case_fingerprint
from experiments.maxwell_modes.schema import load_case, validate_case
from scripts.progressive_s1_contract import InvocationSpec, M1_COARSE, materialize_case


EXPECTED_PRODUCER_ENVIRONMENT = {
    "python": "3.12.3",
    "platform": "P1",
    "packages": {
        "femwell": "0.1.12",
        "scikit-fem": "12.0.2",
        "gmsh": "4.15.2",
        "meshio": "5.3.5",
        "numpy": "2.5.2",
        "shapely": "2.1.2",
    },
    "backend": "FEMWELL full-vector cross-section eigenmode solve",
}
PAYLOAD_NAMES = {
    "input.json",
    "environment.json",
    "mesh.msh",
    "fields.npz",
    "result.json",
    "solver.log",
}
ALL_NAMES = PAYLOAD_NAMES | {"manifest.json"}
COMPONENT_KEYS = (
    "Ex_v_per_m",
    "Ey_v_per_m",
    "Ez_v_per_m",
    "Hx_a_per_m",
    "Hy_a_per_m",
    "Hz_a_per_m",
)


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def _write_json(path: Path, value: object) -> None:
    path.write_bytes(_json_bytes(value))


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _refresh_manifest(bundle: Path, *, fingerprint: str | None = None) -> None:
    previous = _read_json(bundle / "manifest.json") if (bundle / "manifest.json").exists() else {}
    files = {}
    for name in sorted(PAYLOAD_NAMES):
        data = (bundle / name).read_bytes()
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    _write_json(
        bundle / "manifest.json",
        {
            "schema_version": 1,
            "case_id": previous.get("case_id", "s1-rectangle-anchor"),
            "fingerprint": fingerprint or previous["fingerprint"],
            "files": files,
        },
    )


@dataclass(frozen=True)
class SyntheticBundle:
    path: Path
    expected: InvocationSpec
    expected_environment: dict[str, object]
    producer_power_w: float


@pytest.fixture
def synthetic_bundle(tmp_path: Path) -> SyntheticBundle:
    project_root = Path(__file__).resolve().parents[2]
    raw_case = load_case(project_root / "cases/research/progressive_s1/rectangle-anchor.json").materialized_record()
    input_record = materialize_case(raw_case, M1_COARSE)
    expected = InvocationSpec(
        "s1-rectangle-anchor--m1-coarse", "s1-rectangle-anchor", "anchor", M1_COARSE
    )
    fingerprint = case_fingerprint(validate_case(input_record))
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    _write_json(bundle / "input.json", input_record)
    _write_json(bundle / "environment.json", EXPECTED_PRODUCER_ENVIRONMENT)
    (bundle / "mesh.msh").write_bytes(b"$MeshFormat\n4.1 0 8\n$EndMeshFormat\n")
    (bundle / "solver.log").write_text("synthetic solve\n", encoding="utf-8")

    count = M1_COARSE.field_grid_points
    x_um = np.linspace(-0.499 * M1_COARSE.domain_um, 0.499 * M1_COARSE.domain_um, count)
    y_um = x_um.copy()
    fields: dict[str, np.ndarray] = {"x_um": x_um, "y_um": y_um}
    shape = (count, count)
    for mode_index in range(8):
        fields[f"mode_{mode_index}_Ex_v_per_m"] = np.full(shape, 1.0 + 0.0j)
        fields[f"mode_{mode_index}_Ey_v_per_m"] = np.full(shape, 0.0 + 0.0j)
        fields[f"mode_{mode_index}_Ez_v_per_m"] = np.full(shape, 0.25 + 0.5j)
        fields[f"mode_{mode_index}_Hx_a_per_m"] = np.full(shape, 0.0 + 0.0j)
        fields[f"mode_{mode_index}_Hy_a_per_m"] = np.full(shape, 2.0 + 0.0j)
        fields[f"mode_{mode_index}_Hz_a_per_m"] = np.full(shape, -0.5 + 0.25j)
    np.savez_compressed(bundle / "fields.npz", **fields)

    producer_power_w = (x_um[-1] - x_um[0]) * (y_um[-1] - y_um[0]) * 1e-12
    modes = []
    for mode_index in range(8):
        bound = mode_index == 0
        effective_index = 1.5 if bound else 1.43 - 0.01 * mode_index
        modes.append(
            {
                "mode_index": mode_index,
                "effective_index": effective_index,
                "effective_index_imaginary": 0.0,
                "propagation_constant_per_um": 6.0 - 0.1 * mode_index,
                "propagation_constant_imaginary_per_um": 0.0,
                "confinement_factor": 0.8,
                "effective_area_um2": 0.2,
                "polarization_fraction_te": 0.7,
                "polarization_label": "TE",
                "bound": bound,
                "power_w": producer_power_w if bound else producer_power_w * 10.0,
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
        "case_id": expected.case_id,
        "status": "accepted",
        "backend": "femwell",
        "wavelength_um": 1.55,
        "mesh": {
            "triangle_count": 10,
            "material_cells": {"core": 4, "cladding": 6},
            "bounds_um": [-2.0, 2.0, -2.0, 2.0],
        },
        "modes": modes,
        "capability_limitations": ["synthetic fixture"],
    }
    _write_json(bundle / "result.json", result)
    _write_json(
        bundle / "manifest.json",
        {
            "schema_version": 1,
            "case_id": expected.case_id,
            "fingerprint": fingerprint,
            "files": {},
        },
    )
    _refresh_manifest(bundle)
    return SyntheticBundle(bundle, expected, deepcopy(EXPECTED_PRODUCER_ENVIRONMENT), producer_power_w)


def _rewrite_npz(bundle: Path, mutate: Callable[[dict[str, np.ndarray]], None]) -> None:
    with np.load(bundle / "fields.npz", allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    mutate(arrays)
    np.savez_compressed(bundle / "fields.npz", **arrays)
    _refresh_manifest(bundle)


def test_bundle_and_poynting_interfaces_are_importable() -> None:
    from scripts.progressive_s1_analysis import (
        BundleEvidence,
        sampled_poynting_evidence,
        validate_bundle,
    )

    assert BundleEvidence is not None
    assert callable(validate_bundle)
    assert callable(sampled_poynting_evidence)


def test_bundle_uses_explicit_preflight_environment_not_validator_host(
    synthetic_bundle: SyntheticBundle, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    before = {name: (synthetic_bundle.path / name).read_bytes() for name in ALL_NAMES}
    monkeypatch.setattr(platform, "platform", lambda: "P2")
    evidence = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )

    assert evidence.case_id == "s1-rectangle-anchor"
    assert evidence.level_id == "m1-coarse"
    assert evidence.bundle_status == "accepted"
    assert evidence.producer_status == "accepted"
    assert evidence.reason_codes == ()
    assert len(evidence.modes) == 8
    assert evidence.x_um.shape == (161,)
    assert evidence.y_um.shape == (161,)
    assert evidence.fields[(0, "Ex")].shape == (161, 161)
    assert {name: (synthetic_bundle.path / name).read_bytes() for name in ALL_NAMES} == before

    wrong = deepcopy(synthetic_bundle.expected_environment)
    wrong["platform"] = "P2"
    with pytest.raises(ValueError, match="environment"):
        validate_bundle(synthetic_bundle.path, synthetic_bundle.expected, wrong)


def test_bundle_evidence_is_deeply_immutable(synthetic_bundle: SyntheticBundle) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    evidence = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )

    with pytest.raises(TypeError):
        evidence.input_record["case_id"] = "forged"
    with pytest.raises(TypeError):
        evidence.input_record["solver"]["mode_count"] = 7
    with pytest.raises(TypeError):
        evidence.environment_record["packages"]["numpy"] = "forged"
    with pytest.raises(TypeError):
        evidence.fields[(0, "Ex")] = np.zeros((161, 161), dtype=complex)
    with pytest.raises(ValueError, match="WRITEABLE|writeable"):
        evidence.x_um.setflags(write=True)
    with pytest.raises(ValueError, match="WRITEABLE|writeable"):
        evidence.y_um.setflags(write=True)
    with pytest.raises(ValueError, match="WRITEABLE|writeable"):
        evidence.fields[(0, "Ex")].setflags(write=True)


@pytest.mark.parametrize(
    "mutation", ["missing", "extra", "payload-symlink", "bundle-symlink", "parent-symlink"]
)
def test_bundle_rejects_nonexact_or_symlinked_file_sets(
    synthetic_bundle: SyntheticBundle, tmp_path: Path, mutation: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    bundle = synthetic_bundle.path
    candidate = bundle
    if mutation == "missing":
        (bundle / "solver.log").unlink()
    elif mutation == "extra":
        (bundle / "extra.txt").write_text("unlisted", encoding="utf-8")
    elif mutation == "payload-symlink":
        target = tmp_path / "real.log"
        target.write_text("synthetic solve\n", encoding="utf-8")
        (bundle / "solver.log").unlink()
        (bundle / "solver.log").symlink_to(target)
    elif mutation == "bundle-symlink":
        candidate = tmp_path / "bundle-link"
        candidate.symlink_to(bundle, target_is_directory=True)
    else:
        alias = tmp_path / "parent-link"
        alias.symlink_to(tmp_path, target_is_directory=True)
        candidate = alias / bundle.name

    with pytest.raises(ValueError, match="file set|symlink"):
        validate_bundle(candidate, synthetic_bundle.expected, synthetic_bundle.expected_environment)


def test_bundle_rejects_manifest_hash_size_fingerprint_and_self_inventory(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    bundle = synthetic_bundle.path
    original_manifest = (bundle / "manifest.json").read_bytes()

    (bundle / "solver.log").write_text("altered bytes\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bytes|sha256|manifest"):
        validate_bundle(bundle, synthetic_bundle.expected, synthetic_bundle.expected_environment)
    (bundle / "solver.log").write_text("synthetic solve\n", encoding="utf-8")

    manifest = json.loads(original_manifest)
    manifest["files"]["solver.log"]["bytes"] += 1
    _write_json(bundle / "manifest.json", manifest)
    with pytest.raises(ValueError, match="bytes"):
        validate_bundle(bundle, synthetic_bundle.expected, synthetic_bundle.expected_environment)

    manifest = json.loads(original_manifest)
    manifest["fingerprint"] = "0" * 64
    _write_json(bundle / "manifest.json", manifest)
    with pytest.raises(ValueError, match="fingerprint"):
        validate_bundle(bundle, synthetic_bundle.expected, synthetic_bundle.expected_environment)

    manifest = json.loads(original_manifest)
    manifest["files"]["manifest.json"] = {"bytes": 0, "sha256": "0" * 64}
    _write_json(bundle / "manifest.json", manifest)
    with pytest.raises(ValueError, match="manifest|inventory"):
        validate_bundle(bundle, synthetic_bundle.expected, synthetic_bundle.expected_environment)


@pytest.mark.parametrize("mutation", ["noncanonical", "case-id", "mode-count", "numerical-level"])
def test_bundle_rejects_input_contract_drift(
    synthetic_bundle: SyntheticBundle, mutation: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    path = synthetic_bundle.path / "input.json"
    record = _read_json(path)
    if mutation == "noncanonical":
        record["unknown"] = "not in the materialized schema"
    elif mutation == "case-id":
        record["case_id"] = "wrong-case"
    elif mutation == "mode-count":
        record["solver"]["mode_count"] = 7
    else:
        record["solver"]["mesh_size"]["value"] = 0.11
    _write_json(path, record)
    fingerprint = case_fingerprint(validate_case(record))
    _refresh_manifest(synthetic_bundle.path, fingerprint=fingerprint)

    with pytest.raises(ValueError, match="input|case_id|mode_count|numerical"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


@pytest.mark.parametrize("mutation", ["geometry", "material", "wavelength"])
def test_bundle_rejects_canonical_mutation_of_frozen_planned_input(
    synthetic_bundle: SyntheticBundle, mutation: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    input_record = _read_json(synthetic_bundle.path / "input.json")
    result = _read_json(synthetic_bundle.path / "result.json")
    if mutation == "geometry":
        input_record["geometry"]["width"]["value"] = 0.67
    elif mutation == "material":
        input_record["materials"]["core_refractive_index"] = 2.1
    else:
        input_record["wavelength"]["value"] = 1.56
        result["wavelength_um"] = 1.56
        _write_json(synthetic_bundle.path / "result.json", result)
    _write_json(synthetic_bundle.path / "input.json", input_record)
    fingerprint = case_fingerprint(validate_case(input_record))
    _refresh_manifest(synthetic_bundle.path, fingerprint=fingerprint)

    with pytest.raises(ValueError, match="planned|frozen|fingerprint"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


@pytest.mark.parametrize("field", ["planned_id", "phase"])
def test_bundle_rejects_invocation_spec_that_disagrees_with_frozen_plan(
    synthetic_bundle: SyntheticBundle, field: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    expected = replace(synthetic_bundle.expected, **{field: "forged"})
    with pytest.raises(ValueError, match="planned|InvocationSpec|phase"):
        validate_bundle(
            synthetic_bundle.path,
            expected,
            synthetic_bundle.expected_environment,
        )


@pytest.mark.parametrize(
    ("mutation", "value"),
    [
        ("extra-key", "x"),
        ("python", "3.12.4"),
        ("platform", "P2"),
        ("package-key", "x"),
        ("package-version", "0.1.13"),
        ("backend", "approximate backend"),
    ],
)
def test_bundle_rejects_any_producer_environment_drift(
    synthetic_bundle: SyntheticBundle, mutation: str, value: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    record = _read_json(synthetic_bundle.path / "environment.json")
    if mutation == "extra-key":
        record["extra"] = value
    elif mutation == "package-key":
        record["packages"]["extra"] = value
    elif mutation == "package-version":
        record["packages"]["femwell"] = value
    else:
        record[mutation] = value
    _write_json(synthetic_bundle.path / "environment.json", record)
    _refresh_manifest(synthetic_bundle.path)

    with pytest.raises(ValueError, match="environment"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


@pytest.mark.parametrize(
    "mutation",
    ["seven-modes", "duplicate-index", "nonpositive-triangles", "nonpositive-material", "nan-result"],
)
def test_bundle_rejects_result_mode_mesh_and_finite_contracts(
    synthetic_bundle: SyntheticBundle, mutation: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    result = _read_json(synthetic_bundle.path / "result.json")
    if mutation == "seven-modes":
        result["modes"].pop()
    elif mutation == "duplicate-index":
        result["modes"][7]["mode_index"] = 6
    elif mutation == "nonpositive-triangles":
        result["mesh"]["triangle_count"] = 0
    elif mutation == "nonpositive-material":
        result["mesh"]["material_cells"]["core"] = 0
    else:
        result["modes"][0]["power_error"] = float("nan")
        (synthetic_bundle.path / "result.json").write_text(
            json.dumps(result, allow_nan=True), encoding="utf-8"
        )
        _refresh_manifest(synthetic_bundle.path)
        with pytest.raises(ValueError, match="finite|JSON|result"):
            validate_bundle(
                synthetic_bundle.path,
                synthetic_bundle.expected,
                synthetic_bundle.expected_environment,
            )
        return
    _write_json(synthetic_bundle.path / "result.json", result)
    _refresh_manifest(synthetic_bundle.path)

    with pytest.raises(ValueError, match="mode|mesh|material"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


def test_bundle_preserves_rejected_producer_status_without_invalidating_artifacts(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    result = _read_json(synthetic_bundle.path / "result.json")
    result["status"] = "rejected"
    _write_json(synthetic_bundle.path / "result.json", result)
    _refresh_manifest(synthetic_bundle.path)

    evidence = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    assert evidence.producer_status == "rejected"
    assert evidence.bundle_status == "accepted"
    assert evidence.reason_codes == ()


@pytest.mark.parametrize(
    "mutation",
    ["missing-component", "noncomplex", "wrong-shape", "nonfinite", "wrong-axis", "integer-axis"],
)
def test_bundle_rejects_field_array_and_axis_contracts(
    synthetic_bundle: SyntheticBundle, mutation: str
) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    def mutate(arrays: dict[str, np.ndarray]) -> None:
        key = "mode_3_Ez_v_per_m"
        if mutation == "missing-component":
            arrays.pop(key)
        elif mutation == "noncomplex":
            arrays[key] = arrays[key].real
        elif mutation == "wrong-shape":
            arrays[key] = arrays[key][:-1]
        elif mutation == "nonfinite":
            arrays[key] = arrays[key].copy()
            arrays[key][0, 0] = complex(float("inf"), 0.0)
        elif mutation == "wrong-axis":
            arrays["x_um"] = arrays["x_um"].copy()
            arrays["x_um"][1] += 1e-10
        else:
            arrays["y_um"] = np.arange(arrays["y_um"].size)

    _rewrite_npz(synthetic_bundle.path, mutate)
    with pytest.raises(ValueError, match="field|axis|x_um|y_um|NPZ"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


def test_bundle_rejects_grid_that_does_not_cover_common_window(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import _validate_fields
    from scripts.progressive_s1_contract import NumericLevel

    too_small = NumericLevel("small", 0.1, 0.2, 3.0, 121, 1)
    expected = InvocationSpec("small", synthetic_bundle.expected.case_id, "main", too_small)
    input_record = _read_json(synthetic_bundle.path / "input.json")
    input_record["solver"]["domain_width"]["value"] = 3.0
    input_record["solver"]["domain_height"]["value"] = 3.0
    input_record["solver"]["field_grid_points"] = 121
    _write_json(synthetic_bundle.path / "input.json", input_record)
    fingerprint = case_fingerprint(validate_case(input_record))
    _refresh_manifest(synthetic_bundle.path, fingerprint=fingerprint)

    def mutate(arrays: dict[str, np.ndarray]) -> None:
        arrays["x_um"] = np.linspace(-1.497, 1.497, 121)
        arrays["y_um"] = np.linspace(-1.497, 1.497, 121)
        for name in tuple(arrays):
            if name not in {"x_um", "y_um"}:
                arrays[name] = arrays[name][:121, :121]

    _rewrite_npz(synthetic_bundle.path, mutate)
    with pytest.raises(ValueError, match="cover|1.9|axis"):
        _validate_fields(synthetic_bundle.path / "fields.npz", expected)


def test_bundle_rejects_duplicate_npz_member(synthetic_bundle: SyntheticBundle) -> None:
    from scripts.progressive_s1_analysis import validate_bundle

    fields_path = synthetic_bundle.path / "fields.npz"
    with zipfile.ZipFile(fields_path, "a") as archive:
        payload = archive.read("x_um.npy")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            archive.writestr("x_um.npy", payload)
    _refresh_manifest(synthetic_bundle.path)

    with pytest.raises(ValueError, match="duplicate|multiplicity|NPZ"):
        validate_bundle(
            synthetic_bundle.path,
            synthetic_bundle.expected,
            synthetic_bundle.expected_environment,
        )


def test_sampled_poynting_applies_gates_only_to_bound_modes(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    records = sampled_poynting_evidence(bundle)

    assert set(records) == set(range(8))
    bound = records[0]
    assert bound["native_power_w"] == pytest.approx(synthetic_bundle.producer_power_w, rel=1e-14)
    assert bound["nested_power_w"] == pytest.approx(synthetic_bundle.producer_power_w, rel=1e-14)
    assert bound["producer_power_w"] == synthetic_bundle.producer_power_w
    assert bound["producer_power_error"] == 1e-12
    assert bound["producer_relative_difference"] == pytest.approx(0.0, abs=1e-14)
    assert bound["nested_relative_difference"] == pytest.approx(0.0, abs=1e-14)
    assert bound["gates_applied"] is True
    assert bound["passed"] is True
    assert bound["reason_codes"] == ()

    radiation = records[1]
    assert radiation["producer_relative_difference"] == pytest.approx(0.9)
    assert radiation["gates_applied"] is False
    assert radiation["passed"] is None
    assert radiation["reason_codes"] == ()


def test_sampled_poynting_gates_no_bound_cutoff_candidate_only(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    result = _read_json(synthetic_bundle.path / "result.json")
    for mode in result["modes"]:
        mode["bound"] = False
    result["modes"][0]["effective_index"] = 1.439
    result["modes"][0]["power_w"] *= 2.0
    _write_json(synthetic_bundle.path / "result.json", result)
    _refresh_manifest(synthetic_bundle.path)
    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    records = sampled_poynting_evidence(bundle)

    assert records[0]["gates_applied"] is True
    assert records[0]["passed"] is False
    assert records[0]["reason_codes"] == ("sampled-power-producer-reconciliation",)
    assert all(records[index]["gates_applied"] is False for index in range(1, 8))
    assert all(records[index]["passed"] is None for index in range(1, 8))


def _with_overflowing_mode(bundle: object, mode_index: int) -> object:
    shape = bundle.fields[(mode_index, "Ex")].shape
    huge = np.full(shape, complex(np.finfo(np.float64).max, 0.0))
    fields = dict(bundle.fields)
    fields[(mode_index, "Ex")] = huge
    fields[(mode_index, "Hy")] = huge
    return replace(bundle, fields=fields)


def test_sampled_poynting_preserves_nonfinite_radiation_diagnostic(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    records = sampled_poynting_evidence(_with_overflowing_mode(bundle, 1))

    assert records[0]["passed"] is True
    assert records[1]["native_power_w"] is None
    assert records[1]["nested_power_w"] is None
    assert records[1]["producer_relative_difference"] is None
    assert records[1]["nested_relative_difference"] is None
    assert records[1]["gates_applied"] is False
    assert records[1]["passed"] is None
    assert records[1]["reason_codes"] == ("sampled-power-nonfinite",)


def test_sampled_poynting_fails_only_nonfinite_conclusion_mode(
    synthetic_bundle: SyntheticBundle,
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    records = sampled_poynting_evidence(_with_overflowing_mode(bundle, 0))

    assert records[0]["native_power_w"] is None
    assert records[0]["nested_power_w"] is None
    assert records[0]["gates_applied"] is True
    assert records[0]["passed"] is False
    assert records[0]["reason_codes"] == ("sampled-power-nonfinite",)
    assert records[1]["gates_applied"] is False
    assert records[1]["passed"] is None


@pytest.mark.parametrize("above_limit", [False, True])
def test_sampled_poynting_producer_gate_is_inclusive_at_two_percent(
    synthetic_bundle: SyntheticBundle, above_limit: bool
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    producer_power = synthetic_bundle.producer_power_w / 0.98
    if above_limit:
        producer_power = np.nextafter(producer_power, np.inf)
    modes = (replace(bundle.modes[0], power_w=producer_power), *bundle.modes[1:])
    record = sampled_poynting_evidence(replace(bundle, modes=modes))[0]

    assert record["producer_relative_difference"] == pytest.approx(0.02, rel=1e-13)
    assert record["passed"] is (not above_limit)


@pytest.mark.parametrize("above_limit", [False, True])
def test_sampled_poynting_nested_gate_is_inclusive_at_one_percent(
    synthetic_bundle: SyntheticBundle, above_limit: bool
) -> None:
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    odd_scale = (1.0 + 0.01) / (1.0 - 0.01)
    if above_limit:
        odd_scale += 1e-10
    hy = np.array(bundle.fields[(0, "Hy")], copy=True)
    hy[:, 1::2] *= odd_scale
    fields = dict(bundle.fields)
    fields[(0, "Hy")] = hy
    changed = replace(bundle, fields=fields)
    first = sampled_poynting_evidence(changed)[0]
    modes = (replace(bundle.modes[0], power_w=first["native_power_w"]), *bundle.modes[1:])
    record = sampled_poynting_evidence(replace(changed, modes=modes))[0]

    assert record["nested_relative_difference"] == pytest.approx(0.01, rel=1e-7)
    assert record["passed"] is (not above_limit)
