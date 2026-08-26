from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import platform
import re
from types import MappingProxyType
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
EXPECTED_ADAPTIVE_FINGERPRINTS = {
    "s1-rectangle-anchor--m1-ultrafine": "de7044e2742075f437d3b0d038067342a96c3a0f38552c02cb2a3c0ff0367e74",
    "s1-rectangle-anchor--d8-fine": "d2475deef38fc255bebad13dc501e3d5fc84a01202d106c3554ba3f136224f60",
    "s1-circle-equal-area--m1-ultrafine": "500c9973082f09418ab555c118b4f11dd5411be9056660da80bfeb8e2c822ad9",
    "s1-circle-equal-area--d8-fine": "37bb59a09674ec2423480dd83cf3ae1ad7f6066235e9e82b98f975459f7e1ca8",
    "s1-ellipse-equal-area-ar2p2--m1-ultrafine": "205cfab30f0833a7111010ab6f89d09e8c5b3555cf0031818339684f10b26090",
    "s1-ellipse-equal-area-ar2p2--d8-fine": "0a201bc3071b67e484b67c9bf1a5c5406a914ad29b34e61ae914aec7ccda0c80",
    "s1-trapezoid-equal-area--m1-ultrafine": "a27cf7809701d2152a637a1ff12f663d1b5de30093bfb255743356471ec505c9",
    "s1-trapezoid-equal-area--d8-fine": "0ec341887bcc67bdfdba67256bd81502a8c2e1cccd19071b0194dfc3c6c00c9b",
    "s1-slot-g0p10--m1-ultrafine": "bbd1b1f11c692b5d50491e814f5f5ddf04209c00c86afacf110ff2402c81681c",
    "s1-slot-g0p10--d8-fine": "e5a7138736881ebb8f66aaf3061c139981eb6fbc76fb6426210eca8ab7cb93f9",
    "s1-ridge-equal-area--m1-ultrafine": "12ded104cb14d3285978f7c79f3e97061df2ff95d9055078f3d3a7a53fab3ffe",
    "s1-ridge-equal-area--d8-fine": "2c3dd2fd585fcb76f8cde016c2d4436c5d2e8b5b55bf0117c1a50583df7ca706",
    "s1-hybrid-disconnected-g0p10--m1-ultrafine": "9d08c1a111c2d2621be960b03e488efb79c3987bb2caf9afdede7279eb8cdcb9",
    "s1-hybrid-disconnected-g0p10--d8-fine": "7db904b225675e3c52431b3aea51654fe0b25cd446b7b28b95e65f5567d85f53",
}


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


def test_bundle_contract_freezes_all_fourteen_adaptive_fingerprints() -> None:
    from scripts.progressive_s1_contract import ADAPTIVE_CASE_FINGERPRINTS

    assert ADAPTIVE_CASE_FINGERPRINTS == EXPECTED_ADAPTIVE_FINGERPRINTS


def _mutate_first_geometry_measurement(value: object) -> bool:
    if isinstance(value, dict):
        if set(value) == {"value", "unit"} and isinstance(value["value"], (int, float)):
            value["value"] += 0.001
            return True
        return any(_mutate_first_geometry_measurement(item) for item in value.values())
    if isinstance(value, list):
        return any(_mutate_first_geometry_measurement(item) for item in value)
    return False


@pytest.mark.parametrize("planned_id", sorted(EXPECTED_ADAPTIVE_FINGERPRINTS))
@pytest.mark.parametrize("mutation", ["geometry", "material", "wavelength"])
def test_bundle_adaptive_fingerprint_rejects_self_consistent_base_mutation(
    tmp_path: Path, planned_id: str, mutation: str
) -> None:
    from scripts.progressive_s1_contract import (
        BASE_CASE_FILES,
        CASE_IDS,
        adaptive_spec,
        planned_input_contract,
    )

    expected = next(
        spec
        for case_id in CASE_IDS
        for kind in ("mesh", "domain")
        if (spec := adaptive_spec(case_id, kind)).planned_id == planned_id
    )
    source = Path(__file__).resolve().parents[2] / "cases/research/progressive_s1" / BASE_CASE_FILES[expected.case_id]
    record = _read_json(source)
    if mutation == "geometry":
        if not _mutate_first_geometry_measurement(record["geometry"]):
            record["geometry"]["vertices"][0][0] += 0.001
    elif mutation == "material":
        record["materials"]["cladding_refractive_index"] = 1.43
    else:
        record["wavelength"]["value"] = 1.56
    target = tmp_path / "cases/research/progressive_s1" / BASE_CASE_FILES[expected.case_id]
    target.parent.mkdir(parents=True)
    _write_json(target, record)

    with pytest.raises(ValueError, match="fingerprint.*drift|frozen"):
        planned_input_contract(tmp_path, expected)


@pytest.mark.parametrize("kind", ["mesh", "domain"])
@pytest.mark.parametrize("field", ["planned_id", "phase"])
def test_bundle_adaptive_invocation_rejects_planned_id_or_phase_drift(
    kind: str, field: str
) -> None:
    from scripts.progressive_s1_contract import adaptive_spec, planned_input_contract

    expected = replace(adaptive_spec("s1-rectangle-anchor", kind), **{field: "forged"})
    with pytest.raises(ValueError, match="planned_id|phase"):
        planned_input_contract(Path(__file__).resolve().parents[2], expected)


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


def test_sampled_poynting_gates_an_unbound_endpoint_used_by_a_bound_track(
    synthetic_bundle: SyntheticBundle,
) -> None:
    """Cross-level conclusion membership, not local bound flags, controls sampled-power gates."""
    from scripts.progressive_s1_analysis import sampled_poynting_evidence, validate_bundle

    bundle = validate_bundle(
        synthetic_bundle.path,
        synthetic_bundle.expected,
        synthetic_bundle.expected_environment,
    )
    records = sampled_poynting_evidence(bundle, conclusion_raw_mode_indices={0, 1})

    assert records[1]["gates_applied"] is True
    assert type(records[1]["passed"]) is bool
    assert records[1]["reason_codes"] == ("sampled-power-producer-reconciliation",)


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


def _tracking_mode_fields(
    domain_um: float,
    count: int,
    physical_mode: int,
) -> dict[str, np.ndarray]:
    extent = 0.499 * domain_um
    x_um = np.linspace(-extent, extent, count)
    y_um = np.linspace(-extent, extent, count)
    x_grid, y_grid = np.meshgrid(x_um, y_um, indexing="xy")
    center_x = -1.35 + 0.38 * physical_mode
    center_y = 0.55 * np.sin(0.7 * physical_mode)
    envelope = np.exp(
        -((x_grid - center_x) ** 2) / (0.18 + 0.01 * physical_mode)
        -((y_grid - center_y) ** 2) / (0.31 + 0.015 * physical_mode)
    )
    asymmetric = envelope * (
        1.0
        + 0.07 * x_grid
        + 0.13 * y_grid
        + 0.025 * x_grid * y_grid
        + 1j * (0.09 * x_grid - 0.04 * y_grid)
    )
    if physical_mode % 2 == 0:
        ex = asymmetric
        ey = 0.12 * asymmetric * (1.0 + 0.2j)
    else:
        ex = 0.15 * asymmetric * (1.0 - 0.1j)
        ey = asymmetric
    return {
        "Ex": ex,
        "Ey": ey,
        "Ez": 0.2 * asymmetric,
        "Hx": -2.0 * ey,
        "Hy": 2.0 * ex,
        "Hz": -0.1j * asymmetric,
    }


def _tracking_bundle(
    *,
    domain_um: float = 4.0,
    count: int = 41,
    level_id: str = "left",
    physical_for_raw: tuple[int, ...] = tuple(range(8)),
    phase_by_raw: tuple[float, ...] = (0.0,) * 8,
    clustered: int = 0,
) -> object:
    from scripts.progressive_s1_analysis import BundleEvidence, ModeEvidence

    project_root = Path(__file__).resolve().parents[2]
    input_record = load_case(
        project_root / "cases/research/progressive_s1/rectangle-anchor.json"
    ).materialized_record()
    extent = 0.499 * domain_um
    x_um = np.linspace(-extent, extent, count)
    y_um = np.linspace(-extent, extent, count)
    fields: dict[tuple[int, str], np.ndarray] = {}
    modes = []
    for raw_index, physical_mode in enumerate(physical_for_raw):
        phase = np.exp(1j * phase_by_raw[raw_index])
        for component, field in _tracking_mode_fields(domain_um, count, physical_mode).items():
            fields[(raw_index, component)] = np.ascontiguousarray(field * phase)
        if physical_mode < clustered:
            real_neff = 1.61 - 5e-5 * physical_mode
        else:
            real_neff = 1.58 - 0.01 * physical_mode
        modes.append(
            ModeEvidence(
                raw_mode_index=raw_index,
                n_eff=complex(real_neff, 1e-12 * physical_mode),
                beta_per_um=complex(6.0 - 0.1 * physical_mode, 0.0),
                bound=physical_mode < 2,
                effective_area_um2=0.2 + 0.01 * physical_mode,
                confinement=0.8 - 0.01 * physical_mode,
                te_fraction=0.7 if physical_mode % 2 == 0 else 0.3,
                power_w=1.0,
                power_error=1e-12,
                eigenpair_residual=1e-12,
            )
        )
    return BundleEvidence(
        case_id="synthetic-tracking",
        level_id=level_id,
        bundle_path=Path(f"/synthetic/{level_id}"),
        case_fingerprint="1" * 64,
        manifest_sha256=("2" if level_id == "left" else "3") * 64,
        input_record=MappingProxyType(input_record),
        environment_record=MappingProxyType({}),
        producer_status="accepted",
        modes=tuple(modes),
        x_um=x_um,
        y_um=y_um,
        fields=MappingProxyType(fields),
        bundle_status="accepted",
        reason_codes=(),
    )


def _replace_tracking_fields(bundle: object, transform: Callable[[np.ndarray], np.ndarray]) -> object:
    return replace(
        bundle,
        fields=MappingProxyType(
            {key: np.ascontiguousarray(transform(value)) for key, value in bundle.fields.items()}
        ),
    )


@pytest.mark.parametrize("grid_points", [161, 81])
def test_power_overlap_is_phase_invariant_and_recovers_rotation(grid_points: int) -> None:
    from scripts.progressive_s1_analysis import power_overlap

    original = _tracking_bundle(domain_um=4.0, count=41)
    phased = _tracking_bundle(
        domain_um=4.0,
        count=41,
        level_id="right",
        phase_by_raw=(0.731,) + (0.0,) * 7,
    )

    self_record = power_overlap(original, 0, original, 0, grid_points)
    record = power_overlap(original, 0, phased, 0, grid_points)

    assert self_record["raw_overlap"] == pytest.approx(1.0, abs=1e-12)
    assert self_record["overlap"] == pytest.approx(1.0, abs=1e-12)
    assert record["raw_overlap"] == pytest.approx(1.0, abs=1e-12)
    assert record["overlap"] == pytest.approx(1.0, abs=1e-12)
    rotation = complex(record["phase_rotation"]["real"], record["phase_rotation"]["imag"])
    assert np.angle(rotation) == pytest.approx(-0.731, abs=1e-10)
    assert record["reason_codes"] == ()


def test_anchor_seed_contract_audits_and_persists_all_eight_modes() -> None:
    from scripts.progressive_s1_analysis import (
        audit_anchor_seed_contract,
        canonical_json_bytes,
    )

    bundle = replace(
        _tracking_bundle(level_id="m1-coarse"),
        case_id="s1-rectangle-anchor",
    )

    record = audit_anchor_seed_contract(bundle)

    assert record["case_id"] == "s1-rectangle-anchor"
    assert record["level_id"] == "m1-coarse"
    assert record["phi_rad"] == 0.731
    assert record["common_grid_points"] == (161, 81)
    assert record["passed"] is True
    assert record["status"] == "accepted"
    assert [item["raw_mode_index"] for item in record["modes"]] == list(range(8))
    for mode in record["modes"]:
        assert set(mode["grids"]) == {"161", "81"}
        assert mode["passed"] is True
        for grid in mode["grids"].values():
            assert grid["raw_overlap"] == pytest.approx(1.0, abs=1e-10)
            assert grid["overlap"] == pytest.approx(1.0, abs=1e-10)
            assert grid["wrapped_phase_error_rad"] <= 1e-10
            assert grid["self_products_finite_positive"] is True
            assert set(grid["cross_product"]) == {"real", "imag"}
            assert set(grid["left_self_product"]) == {"real", "imag"}
            assert set(grid["right_self_product"]) == {"real", "imag"}
    persisted = json.loads(canonical_json_bytes(record))
    assert persisted["kind"] == "progressive-s1-anchor-seed-contract"
    assert len(persisted["modes"]) == 8


@pytest.mark.parametrize(("domain_um", "count"), [(4.0, 41), (6.0, 61), (8.0, 81)])
@pytest.mark.parametrize("grid_points", [161, 81])
def test_power_overlap_uses_only_fixed_common_window(
    domain_um: float, count: int, grid_points: int
) -> None:
    from scripts.progressive_s1_analysis import power_overlap

    left = _tracking_bundle(domain_um=domain_um, count=count)
    changed_fields = dict(left.fields)
    source_step = max(float(np.diff(left.x_um).max()), float(np.diff(left.y_um).max()))
    outside = (np.abs(left.y_um[:, None]) > 1.9 + source_step) | (
        np.abs(left.x_um[None, :]) > 1.9 + source_step
    )
    for component in ("Ex", "Ey", "Ez", "Hx", "Hy", "Hz"):
        field = np.array(changed_fields[(0, component)], copy=True)
        field[outside] += (700.0 - 300.0j)
        changed_fields[(0, component)] = field
    right = replace(left, level_id="right", fields=MappingProxyType(changed_fields))

    record = power_overlap(left, 0, right, 0, grid_points)

    assert record["window_um"] == [-1.9, 1.9, -1.9, 1.9]
    assert record["raw_overlap"] == pytest.approx(1.0, abs=2e-12)


def test_power_overlap_detects_deliberate_xy_transposition() -> None:
    from scripts.progressive_s1_analysis import power_overlap

    left = _tracking_bundle()
    transposed = _replace_tracking_fields(left, np.transpose)

    record = power_overlap(left, 0, transposed, 0, 161)

    assert record["overlap"] < 0.98


def test_power_overlap_raw_overshoot_boundary_keeps_raw_but_rejects_edge() -> None:
    from scripts.progressive_s1_analysis import _overlap_from_products

    boundary = 1.0 + 1e-6
    above = np.nextafter(boundary, np.inf)

    allowed = _overlap_from_products(complex(boundary), 1.0 + 0.0j, 1.0 + 0.0j)
    rejected = _overlap_from_products(complex(above), 1.0 + 0.0j, 1.0 + 0.0j)

    assert allowed["raw_overlap"] == boundary
    assert allowed["overlap"] == 1.0
    assert allowed["reason_codes"] == ()
    assert rejected["raw_overlap"] == above
    assert rejected["overlap"] is None
    assert rejected["stable"] is False
    assert rejected["reason_codes"] == ("power-overlap-overshoot",)


def test_tracking_restores_permuted_nondegenerate_modes(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import build_mode_tracks, decode_array_ref

    left = _tracking_bundle()
    permutation = (3, 0, 7, 2, 1, 6, 5, 4)
    right = _tracking_bundle(
        level_id="right",
        physical_for_raw=permutation,
        phase_by_raw=tuple(0.17 * index for index in range(8)),
    )

    record = build_mode_tracks((left, right), tmp_path)
    comparison = record["comparisons"][0]
    overlap_161 = decode_array_ref(tmp_path, comparison["overlap_grids"]["161"]["raw_overlap"])

    expected_right_raw = {physical: raw for raw, physical in enumerate(permutation)}
    endpoints = {
        track["endpoints"][0]["raw_mode_indices"][0]: track["endpoints"][1]["raw_mode_indices"][0]
        for track in record["tracks"]
        if len(track["endpoints"]) == 2
    }
    assert endpoints == expected_right_raw
    assert np.argmax(overlap_161, axis=1).tolist() == [expected_right_raw[index] for index in range(8)]
    assert all(endpoint["track_id"].startswith("track-") for track in record["tracks"] for endpoint in track["endpoints"])
    assert all(
        assignment["track_id"].startswith("track-")
        for assignment in comparison["assignments"]
        if assignment["identity_resolved"]
    )
    first_member = record["tracks"][0]["endpoints"][0]["members"][0]
    assert set(first_member["n_eff"]) == {"real", "imag"}


def test_independent_track_build_inherits_physical_ids_without_string_collision(
    tmp_path: Path,
) -> None:
    """A branch beginning at an existing endpoint continues those IDs and allocates globally."""
    from scripts.progressive_s1_analysis import build_mode_tracks

    left = _tracking_bundle(level_id="m1-coarse")
    branch = _tracking_bundle(level_id="m1-fine")
    inherited = {tuple((index,)): f"track-{index + 20:03d}" for index in range(8)}
    record = build_mode_tracks(
        (left, branch),
        tmp_path,
        initial_track_ids=inherited,
        next_track_index=28,
    )

    first_ids = {
        tuple(track["endpoints"][0]["raw_mode_indices"]): track["track_id"]
        for track in record["tracks"]
        if track["endpoints"][0]["level_id"] == "m1-coarse"
    }
    assert first_ids == inherited
    assert record["seed_identity"]["track_id"] == inherited[(0,)]


@pytest.mark.parametrize(("has_bound", "role"), [(True, "bound-principal"), (False, "cutoff-candidate")])
def test_build_tracking_seed_uses_highest_real_neff_returned_mode(
    tmp_path: Path, has_bound: bool, role: str
) -> None:
    from scripts.progressive_s1_analysis import build_mode_tracks

    bundle = _tracking_bundle(physical_for_raw=(3, 1, 0, 2, 4, 5, 6, 7))
    if not has_bound:
        bundle = replace(
            bundle,
            modes=tuple(replace(mode, bound=False) for mode in bundle.modes),
        )

    record = build_mode_tracks((bundle,), tmp_path)

    assert record["seed_identity"]["raw_mode_index"] == 2
    assert record["seed_identity"]["role"] == role
    assert record["seed_identity"]["track_id"] == "track-000"


def test_tracking_real_edges_obey_strict_dummy_boundary() -> None:
    from scripts.progressive_s1_analysis import _maximum_weight_cluster_assignment

    left = ((0,),)
    right = ((0,), (1,), (2,))
    below = np.nextafter(0.5, -np.inf)
    above = np.nextafter(0.5, np.inf)

    assignment = _maximum_weight_cluster_assignment(
        left,
        right,
        np.array([[below, 0.5, above]], dtype=float),
    )
    boundary_only = _maximum_weight_cluster_assignment(
        left,
        right[:2],
        np.array([[below, 0.5]], dtype=float),
    )

    assert assignment[0]["right_cluster_index"] == 2
    assert assignment[0]["dummy"] is False
    assert boundary_only[0]["right_cluster_index"] is None
    assert boundary_only[0]["dummy"] is True
    assert boundary_only[0]["weight"] == 0.5


def test_tracking_maximum_weight_tie_uses_lexicographically_smallest_raw_tuple() -> None:
    from scripts.progressive_s1_analysis import _maximum_weight_cluster_assignment

    assignment = _maximum_weight_cluster_assignment(
        ((7,), (4,)),
        ((6,), (2,)),
        np.full((2, 2), 0.9),
    )

    assert [item["right_raw_mode_indices"] for item in assignment] == [(2,), (6,)]


def test_tracking_singleton_assignment_uses_admissible_raw_overlap_not_display_clip() -> None:
    from scripts.progressive_s1_analysis import (
        _eligible_raw_overlap_scores,
        _maximum_weight_cluster_assignment,
    )

    raw_161 = np.array([[1.0000001, 1.0000002]])
    raw_81 = np.array([[1.0000001, 1.0000002]])
    display_161 = np.clip(raw_161, 0.0, 1.0)
    display_81 = np.clip(raw_81, 0.0, 1.0)
    valid = np.ones((1, 2), dtype=bool)

    scores = _eligible_raw_overlap_scores(raw_161, raw_81, valid, valid)
    assignment = _maximum_weight_cluster_assignment(
        ((0,),),
        ((1,), (2,)),
        scores,
    )
    display_tie = _maximum_weight_cluster_assignment(
        ((0,),),
        ((1,), (2,)),
        np.minimum(display_161, display_81),
    )

    assert scores.tolist() == [[1.0000001, 1.0000002]]
    assert assignment[0]["right_raw_mode_indices"] == (2,)
    assert display_tie[0]["right_raw_mode_indices"] == (1,)


@pytest.mark.parametrize(("above_margin", "ambiguous"), [(False, True), (True, False)])
def test_tracking_best_second_margin_is_inclusive_at_one_thousandth(
    above_margin: bool, ambiguous: bool
) -> None:
    from scripts.progressive_s1_analysis import _identity_ambiguities

    second = 0.899
    if above_margin:
        second = np.nextafter(second, -np.inf)
    overlaps = np.array([[0.9, second]], dtype=float)

    records = _identity_ambiguities(((0,),), ((0,), (1,)), overlaps)

    assert bool(records) is ambiguous
    if records:
        assert records[0]["margin"] == pytest.approx(1e-3, abs=2e-16)


def test_tracking_clusters_use_longest_prefix_not_chain_merging() -> None:
    from scripts.progressive_s1_analysis import ModeEvidence, _mode_clusters

    values = (1.60010, 1.60004, 1.59998)
    modes = tuple(
        ModeEvidence(index, complex(value, 0.0), 0j, True, 1.0, 0.8, 0.5, 1.0, 0.0, 0.0)
        for index, value in enumerate(values)
    )

    assert _mode_clusters(modes) == ((0, 1), (2,))


def test_tracking_reports_ambiguity_without_equal_dimension_cluster() -> None:
    from scripts.progressive_s1_analysis import _identity_ambiguities

    records = _identity_ambiguities(
        ((0,),),
        ((2,), (5,)),
        np.array([[0.8000, 0.7992]], dtype=float),
    )

    assert records == (
        {
            "side": "left",
            "raw_mode_index": 0,
            "best_raw_mode_index": 2,
            "second_raw_mode_index": 5,
            "best_score": 0.8,
            "second_score": 0.7992,
            "margin": pytest.approx(0.0008),
            "reason": "mode-identity-ambiguous",
        },
    )


def test_tracking_equal_dimension_cluster_resolves_individual_ambiguity() -> None:
    from scripts.progressive_s1_analysis import _identity_ambiguities

    records = _identity_ambiguities(
        ((0, 1),),
        ((2, 5),),
        np.array([[0.8, 0.8], [0.8, 0.8]], dtype=float),
    )

    assert records == ()


def test_tracking_radiation_only_ambiguity_does_not_fail_conclusion_identity(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import track_adjacent_modes

    left = _tracking_bundle()
    fields = dict(left.fields)
    for component in ("Ex", "Ey", "Ez", "Hx", "Hy", "Hz"):
        fields[(7, component)] = np.array(left.fields[(6, component)], copy=True)
    right = replace(
        left,
        level_id="right",
        manifest_sha256="3" * 64,
        fields=MappingProxyType(fields),
    )

    record = track_adjacent_modes(left, right, tmp_path)

    assert any(
        ambiguity["raw_mode_index"] in {6, 7} for ambiguity in record["ambiguities"]
    )
    assert all(
        ambiguity["conclusion_relevant"] is False for ambiguity in record["ambiguities"]
    )
    assert record["identity_resolved"] is True
    assert record["tracking_status"] == "resolved"


def _unitary_rotated_cluster_bundles() -> tuple[object, object]:
    left = _tracking_bundle(clustered=2)
    theta = 0.43
    unitary = np.array(
        [
            [np.cos(theta), np.sin(theta) * np.exp(0.37j)],
            [-np.sin(theta) * np.exp(-0.37j), np.cos(theta)],
        ],
        dtype=complex,
    )
    fields = dict(left.fields)
    for component in ("Ex", "Ey", "Ez", "Hx", "Hy", "Hz"):
        source = np.stack((left.fields[(0, component)], left.fields[(1, component)]))
        mixed = np.einsum("ij,jyx->iyx", unitary, source)
        fields[(0, component)] = mixed[0]
        fields[(1, component)] = mixed[1]
    right_modes = list(left.modes)
    right_modes[0] = replace(right_modes[0], n_eff=left.modes[1].n_eff)
    right_modes[1] = replace(right_modes[1], n_eff=left.modes[0].n_eff)
    right = replace(
        left,
        level_id="right",
        manifest_sha256="3" * 64,
        modes=tuple(right_modes),
        fields=MappingProxyType(fields),
    )
    return left, right


def test_tracking_unitary_rotated_cluster_uses_subspace_sigma(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import decode_array_ref, track_adjacent_modes

    left, right = _unitary_rotated_cluster_bundles()

    record = track_adjacent_modes(left, right, tmp_path)
    edge = next(
        item
        for item in record["cluster_edges"]
        if item["left_raw_mode_indices"] == (0, 1)
        and item["right_raw_mode_indices"] == (1, 0)
    )
    sigma_161 = decode_array_ref(tmp_path, edge["grids"]["161"]["sigma_raw"])
    sigma_81 = decode_array_ref(tmp_path, edge["grids"]["81"]["sigma_raw"])

    assert np.min(sigma_161) == pytest.approx(1.0, abs=2e-10)
    assert np.min(sigma_81) == pytest.approx(1.0, abs=2e-10)
    assert edge["q"] == pytest.approx(1.0, abs=2e-10)
    assert edge["eligible"] is True
    assert not record["ambiguities"]


def test_tracking_failed_bottleneck_leaves_conclusion_identity_unresolved(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import track_adjacent_modes

    left = _tracking_bundle(clustered=2)
    right = replace(
        left,
        level_id="right",
        manifest_sha256="3" * 64,
        modes=tuple(
            replace(mode, n_eff=mode.n_eff - 0.001) if mode.raw_mode_index < 2 else mode
            for mode in left.modes
        ),
    )

    record = track_adjacent_modes(left, right, tmp_path)
    assignment = next(
        item for item in record["assignments"] if item["left_raw_mode_indices"] == (0, 1)
    )

    assert assignment["bottleneck"]["passed"] is False
    assert assignment["stable"] is False
    edge = next(
        item
        for item in record["cluster_edges"]
        if item["left_raw_mode_indices"] == (0, 1)
        and item["right_raw_mode_indices"] == (0, 1)
    )
    assert edge["field_stable"] is True
    assert edge["stable"] is False
    assert all(grid["field_stable"] is True for grid in edge["grids"].values())
    assert all(grid["stable"] is False for grid in edge["grids"].values())
    assert not any(
        cluster["left_raw_mode_indices"] == (0, 1)
        for cluster in record["canonical_clusters"]
    )
    assert all(
        set(pair["left_n_eff"]) == {"real", "imag"}
        and set(pair["right_n_eff"]) == {"real", "imag"}
        and set(pair["delta_n_eff"]) == {"real", "imag"}
        for pair in assignment["bottleneck"]["pair_records"]
    )
    assert record["identity_resolved"] is False
    assert record["unresolved_conclusion_left"] == (0, 1)
    assert record["unresolved_conclusion_right"] == (0, 1)
    assert "mode-identity-unresolved" in record["tracking_reason_codes"]


def test_build_tracking_never_propagates_failed_bottleneck_identity(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import build_mode_tracks

    left = _tracking_bundle(clustered=2)
    right = replace(
        left,
        level_id="right",
        manifest_sha256="3" * 64,
        modes=tuple(
            replace(mode, n_eff=mode.n_eff - 0.001) if mode.raw_mode_index < 2 else mode
            for mode in left.modes
        ),
    )

    record = build_mode_tracks((left, right), tmp_path)
    cluster_tracks = [
        track
        for track in record["tracks"]
        if any(endpoint["raw_mode_indices"] == (0, 1) for endpoint in track["endpoints"])
    ]

    assert len(cluster_tracks) == 2
    assert sorted(len(track["endpoints"]) for track in cluster_tracks) == [1, 1]
    assert all(
        assignment["track_id"] is None
        for assignment in record["comparisons"][0]["assignments"]
        if assignment["left_raw_mode_indices"] == (0, 1)
    )


def test_tracking_nonfinite_self_product_persists_invalid_evidence(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import (
        canonical_json_bytes,
        decode_array_ref,
        decode_raw_diagnostic_array_ref,
        track_adjacent_modes,
    )

    left = _tracking_bundle()
    fields = dict(left.fields)
    huge = np.full(fields[(0, "Ex")].shape, np.finfo(float).max + 0.0j)
    fields[(0, "Ex")] = huge
    fields[(0, "Hy")] = huge
    overflowed = replace(left, fields=MappingProxyType(fields))

    with np.errstate(over="raise", invalid="raise"):
        record = track_adjacent_modes(overflowed, left, tmp_path)

    grid = record["overlap_grids"]["161"]
    left_self_valid = decode_array_ref(tmp_path, grid["left_self_valid"])
    left_self_raw = decode_raw_diagnostic_array_ref(tmp_path, grid["left_self_product"])
    cross_raw = decode_raw_diagnostic_array_ref(tmp_path, grid["cross_product"])
    assert record["measurement_status"] == "measurement-invalid"
    assert left_self_valid[0] == 0.0
    assert not np.isfinite(left_self_raw[0])
    assert not np.all(np.isfinite(cross_raw[0]))
    assert grid["invalid_pairs"]
    assert json.loads(canonical_json_bytes(record))["measurement_status"] == "measurement-invalid"


def test_tracking_raw_sigma_overshoot_boundary_is_inclusive() -> None:
    from scripts.progressive_s1_analysis import _singular_value_gate

    boundary = 1.0 + 1e-6
    above = np.nextafter(boundary, np.inf)

    allowed = _singular_value_gate(np.array([boundary, 0.99]))
    rejected = _singular_value_gate(np.array([above, 0.99]))

    assert allowed["passed"] is True
    assert allowed["raw"][0] == boundary
    assert allowed["display"][0] == 1.0
    assert rejected["passed"] is False
    assert rejected["reason_codes"] == ("subspace-overlap-overshoot",)


def test_tracking_subspace_rejects_dimension_mismatch() -> None:
    from scripts.progressive_s1_analysis import _subspace_from_product_matrices

    record = _subspace_from_product_matrices(
        np.eye(2, dtype=complex),
        np.eye(3, dtype=complex),
        np.zeros((2, 3), dtype=complex),
    )

    assert record["passed"] is False
    assert record["reason_codes"] == ("cluster-dimension-mismatch",)


def test_tracking_subspace_rejects_ill_conditioned_gram() -> None:
    from scripts.progressive_s1_analysis import _subspace_from_product_matrices

    gram = np.diag([1.0, np.nextafter(1e-8, 0.0)]).astype(complex)
    record = _subspace_from_product_matrices(gram, np.eye(2), np.eye(2))

    assert record["passed"] is False
    assert record["left_condition"] > 1e8
    assert record["reason_codes"] == ("left-gram-not-spd-or-conditioned",)


def test_tracking_subspace_hermitianizes_roundoff_before_whitening() -> None:
    from scripts.progressive_s1_analysis import _subspace_from_product_matrices

    gram = np.array([[1.0, 0.2 + 1e-13j], [0.2 + 3e-13j, 1.0]], dtype=complex)
    hermitian = (gram + gram.conj().T) / 2.0
    record = _subspace_from_product_matrices(gram, gram, hermitian)

    assert record["passed"] is True
    assert np.asarray(record["left_gram"]) == pytest.approx(hermitian)
    assert np.asarray(record["right_gram"]) == pytest.approx(hermitian)
    assert np.asarray(record["sigma_raw"]) == pytest.approx(np.ones(2), abs=1e-12)


@pytest.mark.parametrize(
    ("d_matrix", "reason"),
    [
        (np.diag([1.0, 0.0]), "canonical-D-not-spd-or-conditioned"),
        (
            np.diag([1.0, np.nextafter(1e-8, 0.0)]),
            "canonical-D-not-spd-or-conditioned",
        ),
    ],
)
def test_tracking_canonical_te_rejects_non_spd_or_condition_overflow(
    d_matrix: np.ndarray, reason: str
) -> None:
    from scripts.progressive_s1_analysis import _canonical_te_basis

    record = _canonical_te_basis(np.diag([0.8, 0.2]), d_matrix, (3, 7))

    assert record["passed"] is False
    assert reason in record["reason_codes"]


def test_tracking_canonical_te_hermitianizes_roundoff_and_checks_tau_range() -> None:
    from scripts.progressive_s1_analysis import _canonical_te_basis

    t_roundoff = np.array([[0.8, 0.1 + 1e-13j], [0.1 + 3e-13j, 0.2]])
    d_roundoff = np.array([[1.0, 0.0 + 2e-13j], [0.0 + 4e-13j, 1.0]])
    accepted = _canonical_te_basis(t_roundoff, d_roundoff, (2, 4))
    rejected = _canonical_te_basis(np.diag([1.0 + 2e-12, 0.0]), np.eye(2), (2, 4))

    assert accepted["passed"] is True
    assert np.asarray(accepted["T"]) == pytest.approx((t_roundoff + t_roundoff.conj().T) / 2)
    assert np.asarray(accepted["D"]) == pytest.approx((d_roundoff + d_roundoff.conj().T) / 2)
    assert rejected["passed"] is False
    assert "canonical-tau-out-of-range" in rejected["reason_codes"]


def test_tracking_generalized_residual_zero_denominator_branches() -> None:
    from scripts.progressive_s1_analysis import _normalized_generalized_residual

    zero = _normalized_generalized_residual(0.0, 0.0)
    impossible = _normalized_generalized_residual(1.0, 0.0)

    assert zero == {"residual": 0.0, "reason": None}
    assert impossible == {
        "residual": None,
        "reason": "canonical-residual-zero-denominator",
    }


def test_tracking_canonical_te_rejects_nonunique_basis_at_strict_gap() -> None:
    from scripts.progressive_s1_analysis import _canonical_te_basis

    record = _canonical_te_basis(np.diag([0.52, 0.50]), np.eye(2), (0, 1))

    assert record["passed"] is False
    assert record["gaps"][0] == pytest.approx(0.02)
    assert "canonical-tau-gap-not-unique" in record["reason_codes"]


def test_tracking_canonical_columns_ignore_eigensolver_permutation_and_phase() -> None:
    from scripts.progressive_s1_analysis import _canonicalize_eigenpairs

    d_matrix = np.array([[2.0, 0.2j], [-0.2j, 1.0]], dtype=complex)
    raw_coefficients = np.array([[1.0 + 1.0j, 0.2], [0.1j, 1.0 - 0.3j]], dtype=complex)
    tau = np.array([0.2, 0.8])
    canonical = _canonicalize_eigenpairs(tau, raw_coefficients, d_matrix, (4, 1))
    permutation = (1, 0)
    phases = np.exp(1j * np.array([0.61, -1.17]))
    permuted = _canonicalize_eigenpairs(
        tau[list(permutation)],
        raw_coefficients[:, permutation] * phases,
        d_matrix,
        (4, 1),
    )

    assert canonical["tau_raw"] == pytest.approx(permuted["tau_raw"])
    assert np.asarray(canonical["coefficients"]) == pytest.approx(
        np.asarray(permuted["coefficients"]), abs=1e-12
    )
    for column in range(2):
        coefficients = np.asarray(canonical["coefficients"])[:, column]
        magnitudes = np.abs(coefficients)
        anchor_candidates = np.flatnonzero(magnitudes >= magnitudes.max() - 1e-12)
        anchor = min(anchor_candidates, key=lambda index: (4, 1)[index])
        assert coefficients[anchor].imag == pytest.approx(0.0, abs=1e-12)
        assert coefficients[anchor].real >= 0.0
        assert np.vdot(coefficients, d_matrix @ coefficients) == pytest.approx(1.0, abs=1e-12)


def test_tracking_endpoint_canonical_pairing_uses_nested_81_fields() -> None:
    from scripts.progressive_s1_analysis import _canonical_overlap_records, decode_complex

    bundle = _tracking_bundle(clustered=2)
    coefficients = np.eye(2, dtype=complex)

    records = _canonical_overlap_records(
        bundle,
        (0, 1),
        coefficients,
        bundle,
        (0, 1),
        coefficients * np.exp(0.731j),
        81,
    )

    assert [item["canonical_index"] for item in records] == [0, 1]
    assert all(item["overlap"] == pytest.approx(1.0, abs=1e-12) for item in records)
    assert all(item["passed"] is True for item in records)
    assert all(item["grid_points"] == 81 for item in records)
    for item in records:
        cross = decode_complex(item["cross_product"])
        left_self = decode_complex(item["left_self_product"])
        right_self = decode_complex(item["right_self_product"])
        phase = decode_complex(item["phase_rotation"])
        assert np.isfinite([cross.real, cross.imag, left_self.real, left_self.imag]).all()
        assert left_self.real > 0.0
        assert right_self == pytest.approx(left_self, abs=1e-12)
        assert cross == pytest.approx(left_self * np.exp(0.731j), rel=1e-12, abs=1e-12)
        assert np.angle(phase) == pytest.approx(-0.731, abs=1e-10)


def test_tracking_cross_level_canonical_individuals_are_stable() -> None:
    from scripts.progressive_s1_analysis import _canonical_overlap_records

    left = _tracking_bundle(clustered=2)
    right = replace(left, level_id="right", manifest_sha256="3" * 64)
    coefficients = np.eye(2, dtype=complex)

    for grid_points in (161, 81):
        records = _canonical_overlap_records(
            left,
            (0, 1),
            coefficients,
            right,
            (0, 1),
            coefficients,
            grid_points,
        )
        assert all(item["passed"] is True for item in records)


def test_tracking_successful_canonical_basis_persists_sampled_metrics(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import track_adjacent_modes

    left, right = _unitary_rotated_cluster_bundles()

    record = track_adjacent_modes(left, right, tmp_path)
    canonical = record["canonical_clusters"][0]

    assert canonical["passed"] is True
    assert set(canonical["canonical_metrics"]) == {"left", "right"}
    for side in ("left", "right"):
        assert set(canonical["canonical_metrics"][side]) == {"161", "81"}
        for grid_records in canonical["canonical_metrics"][side].values():
            assert [item["canonical_index"] for item in grid_records] == [0, 1]
            assert all(item["effective_area_um2"] > 0.0 for item in grid_records)
            assert all(0.0 <= item["confinement"] <= 1.0 for item in grid_records)
            assert all(0.0 <= item["te_fraction"] <= 1.0 for item in grid_records)


def test_sampled_canonical_metrics_match_independent_slot_mask_and_formulas() -> None:
    from scripts.progressive_s1_analysis import (
        _realized_core_mask_and_epsilon,
        _sampled_canonical_metrics,
    )

    project_root = Path(__file__).resolve().parents[2]
    slot_record = load_case(
        project_root / "cases/research/progressive_s1/slot-g0p10.json"
    ).materialized_record()
    bundle = replace(
        _tracking_bundle(),
        case_id="s1-slot-g0p10",
        input_record=MappingProxyType(slot_record),
    )
    axis = np.linspace(-1.9, 1.9, 81)
    x_grid, y_grid = np.meshgrid(axis, axis, indexing="xy")
    expected_mask = (
        (np.abs(y_grid) <= 0.15)
        & (
            ((x_grid >= -0.38) & (x_grid <= -0.05))
            | ((x_grid >= 0.05) & (x_grid <= 0.38))
        )
    )
    expected_epsilon = np.where(expected_mask, 2.0**2, 1.44**2)
    fields = {
        "Ex": np.full(x_grid.shape, 2.0 + 0.0j),
        "Ey": np.full(x_grid.shape, 1.0 + 0.0j),
        "Ez": np.full(x_grid.shape, 3.0 + 0.0j),
    }

    epsilon, core_mask = _realized_core_mask_and_epsilon(bundle, axis, axis)
    metrics = _sampled_canonical_metrics(bundle, fields, axis, axis)
    integrate = lambda value: np.trapezoid(np.trapezoid(value, x=axis, axis=1), x=axis)
    expected_confinement = integrate(expected_mask * expected_epsilon * 14.0) / integrate(
        expected_epsilon * 14.0
    )

    assert np.array_equal(core_mask, expected_mask)
    assert np.array_equal(epsilon, expected_epsilon)
    assert metrics["effective_area_um2"] == pytest.approx(3.8**2, abs=2e-14)
    assert metrics["confinement"] == pytest.approx(expected_confinement, abs=2e-15)
    assert metrics["te_fraction"] == pytest.approx(4.0 / 5.0, abs=2e-15)


def test_sampled_canonical_metric_range_is_exact_without_epsilon_clipping() -> None:
    from scripts.progressive_s1_analysis import _validate_sampled_canonical_metric_values

    _validate_sampled_canonical_metric_values(1.0, 0.0, 1.0)
    with pytest.raises(ValueError, match="physical range"):
        _validate_sampled_canonical_metric_values(1.0, np.nextafter(1.0, np.inf), 0.5)
    with pytest.raises(ValueError, match="physical range"):
        _validate_sampled_canonical_metric_values(1.0, 0.5, np.nextafter(0.0, -np.inf))


def test_tracking_preserves_stable_subspace_when_canonical_individual_fails() -> None:
    from scripts.progressive_s1_analysis import _canonical_overlap_records

    left = _tracking_bundle(clustered=2)
    coefficients = np.eye(2, dtype=complex)
    rotated = np.array([[np.cos(0.25), -np.sin(0.25)], [np.sin(0.25), np.cos(0.25)]])

    records = _canonical_overlap_records(
        left,
        (0, 1),
        coefficients,
        left,
        (0, 1),
        rotated,
        161,
    )

    assert any(item["overlap"] < 0.98 for item in records)
    assert any(item["passed"] is False for item in records)
    assert all(item["canonical_metrics"] is None for item in records)
    assert all(item["subspace_status"] == "stable-subspace" for item in records)


def test_tracking_complex_and_array_refs_round_trip_exact_bytes_and_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.progressive_s1_analysis import (
        decode_array_ref,
        decode_complex,
        encode_array_ref,
        encode_complex,
    )

    scalars = (
        complex(-0.0, 0.0),
        complex(np.nextafter(0.0, 1.0), -np.nextafter(0.0, 1.0)),
        complex(np.finfo(float).max, -np.finfo(float).tiny),
    )
    for value in scalars:
        decoded = decode_complex(encode_complex(value))
        assert np.float64(decoded.real).tobytes() == np.float64(value.real).tobytes()
        assert np.float64(decoded.imag).tobytes() == np.float64(value.imag).tobytes()

    arrays = (
        np.asfortranarray(np.array([[1.0, -0.0], [np.pi, np.nextafter(1.0, 2.0)]])),
        np.asfortranarray(np.array([[1.0 + 2.0j, -0.0 - 0.0j], [3.0j, -4.0]])),
    )
    original_load = np.load
    observed_allow_pickle: list[bool] = []

    def checked_load(*args: object, **kwargs: object) -> object:
        observed_allow_pickle.append(kwargs.get("allow_pickle"))
        return original_load(*args, **kwargs)

    monkeypatch.setattr(np, "load", checked_load)
    for value in arrays:
        reference = encode_array_ref(tmp_path, value)
        decoded = decode_array_ref(tmp_path, reference)
        expected_dtype = np.dtype("<c16" if np.iscomplexobj(value) else "<f8")
        expected = np.ascontiguousarray(value, dtype=expected_dtype)
        payload = (tmp_path / reference["file"]["relative_path"]).read_bytes()
        assert decoded.dtype == expected_dtype
        assert decoded.flags.c_contiguous
        assert decoded.tobytes(order="C") == expected.tobytes(order="C")
        assert reference["file"]["bytes"] == len(payload)
        assert reference["file"]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert observed_allow_pickle == [False, False]


def test_raw_diagnostic_array_ref_round_trips_nonfinite_bytes_without_weakening_array_ref(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import (
        canonical_json_bytes,
        decode_array_ref,
        decode_raw_diagnostic_array_ref,
        encode_raw_diagnostic_array_ref,
    )

    value = np.array(
        [[complex(np.nan, 1.0), complex(np.inf, -np.inf)], [complex(-0.0, np.nan), 2.0j]],
        dtype=np.dtype("<c16"),
    )
    expected = np.ascontiguousarray(value, dtype=np.dtype("<c16"))

    reference = encode_raw_diagnostic_array_ref(tmp_path, value)
    decoded = decode_raw_diagnostic_array_ref(tmp_path, reference)

    assert decoded.tobytes(order="C") == expected.tobytes(order="C")
    assert json.loads(canonical_json_bytes(reference))["dtype"] == "<c16"
    with pytest.raises(ValueError, match="non-finite"):
        decode_array_ref(tmp_path, reference)


def test_invalid_subspace_and_canonical_persistence_keeps_exact_raw_matrix_bytes(
    tmp_path: Path,
) -> None:
    from scripts.progressive_s1_analysis import (
        _canonical_te_basis,
        _persist_canonical,
        _persist_subspace,
        _subspace_from_product_matrices,
        decode_raw_diagnostic_array_ref,
    )

    gram = np.array([[complex(np.nan, 3.0)]], dtype=np.dtype("<c16"))
    subspace = _subspace_from_product_matrices(gram, np.eye(1), np.eye(1))
    canonical = _canonical_te_basis(gram, np.eye(1), (0,))

    stored_subspace = _persist_subspace(tmp_path, subspace)
    stored_canonical = _persist_canonical(tmp_path, canonical)

    persisted_gram = decode_raw_diagnostic_array_ref(tmp_path, stored_subspace["left_gram"])
    persisted_t = decode_raw_diagnostic_array_ref(tmp_path, stored_canonical["T"])
    assert persisted_gram.tobytes() == np.ascontiguousarray(subspace["left_gram"]).tobytes()
    assert persisted_t.tobytes() == np.ascontiguousarray(canonical["T"]).tobytes()
    assert stored_subspace["arrays_valid"] is False
    assert stored_canonical["arrays_valid"] is False


def _gate_tracks(
    *,
    case_id: str = "s1-circle-equal-area",
    kind: str = "mesh",
    left_level: str = "m1-medium",
    right_level: str = "m1-fine",
    left_neff: complex = 1.5 + 0.0j,
    right_neff: complex = 1.5 + 0.0j,
    left_bound: bool = True,
    right_bound: bool = True,
    left_area: float = 0.2,
    right_area: float = 0.2,
    left_confinement: float = 0.8,
    right_confinement: float = 0.8,
    left_te: float = 0.7,
    right_te: float = 0.7,
    left_power_error: float = 0.0,
    right_power_error: float = 0.0,
    left_residual: float = 0.0,
    right_residual: float = 0.0,
    overlap_161: float = 1.0,
    overlap_81: float = 1.0,
    identity_resolved: bool = True,
    measurement_status: str = "accepted",
    measurement_reasons: tuple[str, ...] = (),
) -> dict[str, object]:
    def member(
        neff: complex,
        bound: bool,
        area: float,
        confinement: float,
        te: float,
        power_error: float,
        residual: float,
    ) -> dict[str, object]:
        return {
            "raw_mode_index": 0,
            "n_eff": {"real": neff.real, "imag": neff.imag},
            "bound": bound,
            "effective_area_um2": area,
            "confinement": confinement,
            "te_fraction": te,
            "power_error": power_error,
            "eigenpair_residual": residual,
        }

    return {
        "case_id": case_id,
        "tracks": (
            {
                "track_id": "track-000",
                "endpoints": (
                    {
                        "level_id": left_level,
                        "bundle_status": "accepted",
                        "reason_codes": (),
                        "members": (
                            member(
                                left_neff,
                                left_bound,
                                left_area,
                                left_confinement,
                                left_te,
                                left_power_error,
                                left_residual,
                            ),
                        ),
                    },
                    {
                        "level_id": right_level,
                        "bundle_status": "accepted",
                        "reason_codes": (),
                        "members": (
                            member(
                                right_neff,
                                right_bound,
                                right_area,
                                right_confinement,
                                right_te,
                                right_power_error,
                                right_residual,
                            ),
                        ),
                    },
                ),
            },
        ),
        "comparisons": (
            {
                "left": {"level_id": left_level},
                "right": {"level_id": right_level},
                "identity_resolved": identity_resolved,
                "tracking_reason_codes": () if identity_resolved else ("mode-identity-unresolved",),
                "measurement_status": measurement_status,
                "measurement_reason_codes": measurement_reasons,
                "cluster_edges": (
                    {
                        "left_raw_mode_indices": (0,),
                        "right_raw_mode_indices": (0,),
                        "grids": {
                            "161": {"overlap": overlap_161},
                            "81": {"overlap": overlap_81},
                        },
                    },
                ),
                "assignments": (
                    {
                        "track_id": "track-000",
                        "dummy": False,
                        "identity_resolved": identity_resolved,
                        "stable": identity_resolved and overlap_161 >= 0.98 and overlap_81 >= 0.98,
                        "left_raw_mode_indices": (0,),
                        "right_raw_mode_indices": (0,),
                        "bottleneck": {
                            "pairs": ((0, 0),),
                            "maximum_delta_n_eff": abs(right_neff - left_neff),
                        },
                    },
                ),
                "canonical_clusters": (),
            },
        ),
        "comparison_kind": kind,
    }


@pytest.mark.parametrize(
    ("metric", "limit", "kwargs"),
    (
        ("imaginary-neff", 1e-8, {"right_neff": 1.5 + 1e-8j}),
        ("eigen-residual", 1e-8, {"right_residual": 1e-8}),
        ("power-normalization", 1e-6, {"right_power_error": 1e-6}),
        ("delta-neff", 1e-4, {"left_neff": 0.0, "right_neff": 1e-4}),
        (
            "effective-area-drift",
            0.01,
            {"left_area": 9.699316359596756, "right_area": 9.603283524353223},
        ),
        ("confinement-drift", 0.01, {"left_confinement": 0.01, "right_confinement": 0.0}),
        ("te-fraction-drift", 0.01, {"left_te": 0.01, "right_te": 0.0}),
    ),
)
def test_compare_tracks_upper_gates_pass_equality_and_fail_next_float(
    metric: str, limit: float, kwargs: dict[str, object]
) -> None:
    from scripts.progressive_s1_analysis import compare_tracks

    exact = compare_tracks(_gate_tracks(**kwargs), "mesh", "m1-medium", "m1-fine")
    gate = next(item for item in exact if item.metric == metric and item.track_id == "track-000")
    assert gate.observed == pytest.approx(limit)
    assert gate.passed is True

    violated = dict(kwargs)
    key = next(key for key in kwargs if key.startswith("right") or key.startswith("left"))
    value = kwargs[key]
    if metric == "imaginary-neff":
        violated["right_neff"] = complex(value.real, np.nextafter(limit, np.inf))
    elif metric == "delta-neff":
        right_neff = complex(kwargs["right_neff"])
        violated["right_neff"] = complex(np.nextafter(right_neff.real, np.inf), right_neff.imag)
    elif metric == "effective-area-drift":
        violated["left_area"] = np.nextafter(kwargs["left_area"], np.inf)
    else:
        base = {"right_residual": 0.0, "right_power_error": 0.0}.get(key)
        if base is not None:
            violated[key] = np.nextafter(limit, np.inf)
        elif key == "left_confinement":
            violated[key] = np.nextafter(limit, np.inf)
        else:
            violated[key] = np.nextafter(limit, np.inf)
    failed = compare_tracks(_gate_tracks(**violated), "mesh", "m1-medium", "m1-fine")
    failed_gate = next(item for item in failed if item.metric == metric and item.track_id == "track-000")
    assert failed_gate.passed is False


@pytest.mark.parametrize("grid", [161, 81])
def test_compare_tracks_overlap_gates_pass_equality_and_fail_next_float_below(grid: int) -> None:
    from scripts.progressive_s1_analysis import compare_tracks

    key = f"overlap_{grid}"
    exact = compare_tracks(
        _gate_tracks(**{key: 0.98}), "mesh", "m1-medium", "m1-fine"
    )
    assert next(item for item in exact if item.metric == key.replace("_", "-")).passed is True
    failed = compare_tracks(
        _gate_tracks(**{key: np.nextafter(0.98, -np.inf)}),
        "mesh",
        "m1-medium",
        "m1-fine",
    )
    assert next(item for item in failed if item.metric == key.replace("_", "-")).passed is False


@pytest.mark.parametrize(
    ("kind", "levels", "expected"),
    (
        ("mesh", ("m1-medium", "m1-fine"), "grid-sensitive"),
        ("mesh", ("m1-fine", "m1-ultrafine"), "grid-sensitive"),
        ("domain", ("m1-fine", "d6-fine"), "sensitivity-failed"),
        ("domain", ("d6-fine", "d8-fine"), "sensitivity-failed"),
        ("order", ("m1-fine", "o2-fine"), "sensitivity-failed"),
    ),
)
def test_final_formal_bound_crossings_have_exact_directional_status(
    kind: str, levels: tuple[str, str], expected: str
) -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    tracks = _gate_tracks(
        kind=kind,
        left_level=levels[0],
        right_level=levels[1],
        left_bound=True,
        right_bound=False,
        left_neff=1.44005,
        right_neff=1.43995,
    )
    gates = compare_tracks(tracks, kind, *levels)
    status, reason, _ = classify_case(
        tracks["case_id"], gates, {levels[0]: "accepted", levels[1]: "accepted"}
    )
    assert status == expected
    assert reason == "bound-classification-crossing"


def test_classifier_uses_rescue_pairs_but_preserves_original_failure_evidence() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    formal = compare_tracks(
        _gate_tracks(right_neff=1.5002), "mesh", "m1-medium", "m1-fine"
    )
    rescue = compare_tracks(
        _gate_tracks(left_level="m1-fine", right_level="m1-ultrafine"),
        "mesh",
        "m1-fine",
        "m1-ultrafine",
    )
    status, reason, level = classify_case(
        "s1-circle-equal-area",
        (*formal, *rescue),
        {"m1-medium": "accepted", "m1-fine": "accepted", "m1-ultrafine": "accepted"},
    )
    assert any(item.passed is False for item in formal)
    assert (status, reason, level) == ("accepted", "all-applicable-gates-passed", "numerically-qualified")


def test_all_returned_bound_tracks_must_pass_not_only_principal() -> None:
    from scripts.progressive_s1_analysis import GateRecord, classify_case

    gates = (
        GateRecord("c", "principal", "mesh", "m1-medium", "m1-fine", "delta-neff", 0.0, "<=", 1e-4, True, "neff-drift"),
        GateRecord("c", "secondary", "mesh", "m1-medium", "m1-fine", "delta-neff", 2e-4, "<=", 1e-4, False, "neff-drift"),
    )
    assert classify_case("c", gates, {"m1-medium": "accepted", "m1-fine": "accepted"})[:2] == (
        "grid-sensitive",
        "neff-drift",
    )


def test_no_bound_is_unsupported_only_after_valid_numerical_evidence() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    tracks = _gate_tracks(left_bound=False, right_bound=False, left_neff=1.42, right_neff=1.42001)
    gates = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    assert classify_case(
        tracks["case_id"], gates, {"m1-medium": "accepted", "m1-fine": "accepted"}
    ) == (
        "unsupported",
        "spectral-coverage-insufficient-for-no-bound",
        "numerically-qualified",
    )

    for kwargs, reason in (
        ({"right_residual": np.nextafter(1e-8, np.inf)}, "eigen-residual-quality"),
        ({"right_power_error": np.nextafter(1e-6, np.inf)}, "power-normalization-quality"),
        (
            {
                "measurement_status": "measurement-invalid",
                "measurement_reasons": ("power-overlap-invalid",),
            },
            "power-overlap-invalid",
        ),
    ):
        invalid_tracks = _gate_tracks(
            left_bound=False,
            right_bound=False,
            left_neff=1.42,
            right_neff=1.42001,
            **kwargs,
        )
        invalid = compare_tracks(invalid_tracks, "mesh", "m1-medium", "m1-fine")
        assert classify_case(
            invalid_tracks["case_id"],
            invalid,
            {"m1-medium": "accepted", "m1-fine": "accepted"},
        )[:2] == ("measurement-invalid", reason)


@pytest.mark.parametrize(
    ("measurement_reason", "expected_reason"),
    (
        ("gram-not-hermitian", "canonical-individual-metrics-unidentifiable"),
        ("gram-not-positive-definite", "canonical-individual-metrics-unidentifiable"),
        ("gram-condition-number", "canonical-individual-metrics-unidentifiable"),
        ("canonical-tau-range", "canonical-individual-metrics-unidentifiable"),
        ("canonical-generalized-residual", "canonical-individual-metrics-unidentifiable"),
        ("canonical-tau-gap", "canonical-individual-metrics-unidentifiable"),
        ("canonical-individual-identity-unstable", "canonical-individual-metrics-unidentifiable"),
    ),
)
def test_stable_degenerate_subspace_with_nonunique_individuals_is_measurement_invalid(
    measurement_reason: str, expected_reason: str
) -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    tracks = _gate_tracks(
        measurement_status="measurement-invalid", measurement_reasons=(measurement_reason,)
    )
    gates = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    assert classify_case(
        tracks["case_id"], gates, {"m1-medium": "accepted", "m1-fine": "accepted"}
    )[:2] == ("measurement-invalid", expected_reason)


def test_classifier_closed_statuses_and_frozen_priority() -> None:
    from scripts.progressive_s1_analysis import GateRecord, classify_case

    pass_gate = GateRecord("c", "t", "mesh", "m1-medium", "m1-fine", "delta-neff", 0.0, "<=", 1e-4, True, "neff-drift")
    fail_mesh = replace(pass_gate, observed=2e-4, passed=False)
    fail_domain = replace(fail_mesh, comparison_kind="domain", left_level="m1-fine", right_level="d6-fine")
    invalid = replace(fail_mesh, metric="eigen-residual", reason_code="eigen-residual-quality")
    no_bound = replace(fail_mesh, metric="requested-bound-track", reason_code="no-bound-found-in-requested-eight")
    table = (
        ({"workflow": "unsupported"}, ("unsupported", "unsupported-geometry-or-physics")),
        ({"m1-fine": "failed"}, ("failed", "producer-bundle-incomplete")),
        ({"m1-fine": "measurement-invalid"}, ("measurement-invalid", "bundle-measurement-invalid")),
        ({"m1-fine": "accepted", "d6-fine": "accepted"}, ("sensitivity-failed", "neff-drift"), fail_domain),
        ({"m1-medium": "accepted", "m1-fine": "accepted"}, ("grid-sensitive", "neff-drift"), fail_mesh),
        ({"m1-medium": "accepted", "m1-fine": "accepted"}, ("measurement-invalid", "eigen-residual-quality"), invalid),
        ({"m1-medium": "accepted", "m1-fine": "accepted"}, ("unsupported", "spectral-coverage-insufficient-for-no-bound"), no_bound),
        ({"m1-medium": "accepted", "m1-fine": "accepted", "independent-physical-gate": "rejected-physics"}, ("rejected-physics", "independent-physical-gate")),
        ({"m1-medium": "accepted", "m1-fine": "accepted"}, ("accepted", "all-applicable-gates-passed"), pass_gate),
    )
    for row in table:
        states, expected, *specific = row
        assert classify_case("c", specific or (pass_gate,), states)[:2] == expected


def _file_ref(name: str) -> dict[str, object]:
    ordinal_match = re.match(r"(\d+)", name)
    assert ordinal_match is not None
    ordinal = int(ordinal_match.group(1))
    event_hash = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return {
        "relative_path": f"ledger/events/s1e-{ordinal}-finish-{event_hash}.json",
        "bytes": 1,
        "sha256": "a" * 64,
    }


COMMON_REASON_MAP = {
    "artifact-file-set-contract": "artifact:file-set:v1",
    "artifact-manifest-contract": "artifact:manifest:v1",
    "artifact-input-contract": "artifact:canonical-input:v1",
    "artifact-fingerprint-contract": "artifact:fingerprint:v1",
    "artifact-environment-contract": "artifact:producer-environment:v1",
    "artifact-field-array-contract": "artifact:field-array:v1",
    "artifact-mode-index-contract": "artifact:mode-index:v1",
    "measurement-field-axis-contract": "measurement:field-axis:v1",
    "measurement-poynting-definition-contract": "measurement:poynting-definition:v1",
    "measurement-overlap-definition-contract": "measurement:overlap-definition:v1",
    "measurement-core-mask-definition-contract": "measurement:core-mask-definition:v1",
}


@pytest.mark.parametrize("reason,key", tuple(COMMON_REASON_MAP.items()))
def test_common_failure_whitelist_maps_each_reason_to_exact_key(reason: str, key: str) -> None:
    from scripts.progressive_s1_analysis import common_failure_evidence

    evidence = common_failure_evidence(
        "case-a", ({"reason_code": reason, "finish_ordinal": 7, "source_refs": [_file_ref("7-finish")]},)
    )
    assert len(evidence) == 1
    assert evidence[0].case_id == "case-a"
    assert evidence[0].common_failure_key == key
    assert evidence[0].triggering_reason_codes == (reason,)
    assert tuple(evidence[0].source_refs) == (_file_ref("7-finish"),)


@pytest.mark.parametrize(
    "reason",
    (
        "producer-bundle-incomplete",
        "process-exit-nonzero",
        "retry-exhausted",
        "imaginary-neff-quality",
        "eigen-residual-quality",
        "power-normalization-quality",
        "power-overlap-invalid",
        "gram-not-positive-definite",
        "canonical-individual-metrics-unidentifiable",
        "mode-identity-unresolved",
        "grid-sensitive",
        "sensitivity-failed",
        "bound-classification-crossing",
        "no-bound-found-in-requested-eight",
        "realized-area-mismatch",
        "cross-producer-anchor-disagreement",
        "rejected-physics",
        "performance-gate",
    ),
)
def test_common_failure_excludes_numerical_process_and_physics_reasons(reason: str) -> None:
    from scripts.progressive_s1_analysis import common_failure_evidence

    assert common_failure_evidence(
        "case-a", ({"reason_code": reason, "finish_ordinal": 1, "source_refs": [_file_ref("1-finish")]},)
    ) == ()


def test_common_failure_deduplicates_case_attempts_and_reducer_uses_frozen_tie_break() -> None:
    from scripts.progressive_s1_analysis import (
        CommonFailureEvidence,
        canonical_json_bytes,
        common_failure_evidence,
        reduce_common_blocker,
    )

    reason_a, key_a = next(iter(COMMON_REASON_MAP.items()))
    reason_b, key_b = tuple(COMMON_REASON_MAP.items())[1]
    first = common_failure_evidence(
        "case-a",
        (
            {"reason_code": reason_a, "finish_ordinal": 1, "source_refs": [_file_ref("1-finish")]},
            {"reason_code": reason_a, "finish_ordinal": 3, "source_refs": [_file_ref("3-finish")]},
            {"reason_code": reason_b, "finish_ordinal": 2, "source_refs": [_file_ref("2-finish")]},
        ),
    )
    second = common_failure_evidence(
        "case-b",
        (
            {"reason_code": reason_a, "finish_ordinal": 10, "source_refs": [_file_ref("10-finish")]},
            {"reason_code": reason_b, "finish_ordinal": 9, "source_refs": [_file_ref("9-finish")]},
        ),
    )
    assert len(first) == 2
    assert next(item for item in first if item.common_failure_key == key_a).source_refs == (
        _file_ref("1-finish"),
        _file_ref("3-finish"),
    )
    assert reduce_common_blocker((*first, *second)) == f"common-evidence-definition-failure:{key_b}"
    simultaneous = common_failure_evidence(
        "case-b",
        (
            {"reason_code": reason_a, "finish_ordinal": 10, "source_refs": [_file_ref("10a-finish")]},
            {"reason_code": reason_b, "finish_ordinal": 10, "source_refs": [_file_ref("10b-finish")]},
        ),
    )
    assert reduce_common_blocker((*first, *simultaneous)) == (
        f"common-evidence-definition-failure:{min(key_a, key_b)}"
    )
    serialized = canonical_json_bytes([asdict(item) for item in (*first, *second)])
    reloaded = tuple(
        CommonFailureEvidence(
            case_id=item["case_id"],
            common_failure_key=item["common_failure_key"],
            triggering_reason_codes=tuple(item["triggering_reason_codes"]),
            source_refs=tuple(item["source_refs"]),
        )
        for item in json.loads(serialized)
    )
    assert set(asdict(reloaded[0])) == {
        "case_id",
        "common_failure_key",
        "triggering_reason_codes",
        "source_refs",
    }
    assert reduce_common_blocker(reloaded) == f"common-evidence-definition-failure:{key_b}"
    assert reduce_common_blocker(first) is None


def _selection_case(
    case_id: str,
    *,
    mesh_score: float,
    domain_score: float,
    rescuable: bool = True,
) -> dict[str, object]:
    from scripts.progressive_s1_analysis import GateRecord

    def score_gate(kind: str, score: float) -> object:
        left_level, right_level = (
            ("m1-medium", "m1-fine")
            if kind == "mesh"
            else ("m1-fine", "d6-fine")
        )
        observed = min(1e8, score * 1e-4)
        return GateRecord(
            case_id,
            "track-000",
            kind,
            left_level,
            right_level,
            "delta-neff",
            observed,
            "<=",
            1e-4,
            observed <= 1e-4,
            "neff-drift",
        )

    return {
        "case_id": case_id,
        "artifact_valid": True,
        "mesh_comparison_available": True,
        "domain_comparison_available": True,
        "quality_rescuable": True,
        "rescuable": rescuable,
        "order_failed": False,
        "gates": (score_gate("mesh", mesh_score), score_gate("domain", domain_score)),
        "direction_scores": {"mesh": 0.0, "domain": 1e12},
    }


def test_adaptive_selection_caps_cutoff_scores_and_uses_frozen_ties() -> None:
    from scripts.progressive_s1_analysis import select_adaptive_specs

    records = (
        _selection_case("s1-circle-equal-area", mesh_score=1e12, domain_score=4.0),
        _selection_case("s1-ellipse-equal-area-ar2p2", mesh_score=1e12, domain_score=1e12),
        _selection_case("s1-hybrid-disconnected-g0p10", mesh_score=20.0, domain_score=30.0),
        _selection_case("s1-ridge-equal-area", mesh_score=40.0, domain_score=40.0, rescuable=False),
    )
    result = select_adaptive_specs(records)
    assert [item["case_id"] for item in result["selected"]] == [
        "s1-circle-equal-area",
        "s1-ellipse-equal-area-ar2p2",
    ]
    assert [item["kind"] for item in result["selected"]] == ["mesh", "mesh"]
    assert all(item["score"] <= 1e12 for item in result["candidate_scores"])
    assert len(result["selected"]) <= 2
    after_extra_result = tuple({**record, "adaptive_result": {"status": "accepted"}} for record in records)
    assert select_adaptive_specs(after_extra_result) == result


def test_compare_tracks_cutoff_score_is_finite_at_and_near_cutoff() -> None:
    from scripts.progressive_s1_analysis import compare_tracks, select_adaptive_specs

    exact_tracks = _gate_tracks(left_bound=True, right_bound=False, left_neff=1.44, right_neff=1.4399)
    exact_gates = compare_tracks(exact_tracks, "mesh", "m1-medium", "m1-fine")
    exact_cutoff = next(item for item in exact_gates if item.metric == "cutoff-use")
    assert exact_cutoff.observed == 1e12
    assert np.isfinite(exact_cutoff.observed)

    near_tracks = _gate_tracks(left_bound=True, right_bound=False, left_neff=1.440000000002, right_neff=-1.0)
    near_gates = compare_tracks(near_tracks, "mesh", "m1-medium", "m1-fine")
    near_cutoff = next(item for item in near_gates if item.metric == "cutoff-use")
    assert near_cutoff.observed == 1e12
    selected = select_adaptive_specs(
        (
            {
                **_selection_case(
                    exact_tracks["case_id"], mesh_score=0.0, domain_score=0.25
                ),
                "gates": (
                    *exact_gates,
                    *_selection_case(
                        exact_tracks["case_id"], mesh_score=0.0, domain_score=0.25
                    )["gates"][1:],
                ),
            },
        )
    )
    assert selected["selected"][0]["kind"] == "mesh"


def test_no_bound_cutoff_margin_is_strict_at_equality() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    equal_tracks = _gate_tracks(
        left_bound=False,
        right_bound=False,
        left_neff=1.42,
        right_neff=1.43,
    )
    equal = compare_tracks(equal_tracks, "mesh", "m1-medium", "m1-fine")
    equal_cutoff = next(item for item in equal if item.metric == "cutoff-use")
    assert equal_cutoff.observed == 1.0
    assert equal_cutoff.operator == "<"
    assert equal_cutoff.passed is False
    assert next(item for item in equal if item.metric == "requested-bound-track").passed is True

    outside_neff = np.nextafter(1.4399, -np.inf)
    outside_tracks = _gate_tracks(
        left_bound=False,
        right_bound=False,
        left_neff=outside_neff,
        right_neff=outside_neff,
    )
    outside = compare_tracks(outside_tracks, "mesh", "m1-medium", "m1-fine")
    assert next(item for item in outside if item.metric == "cutoff-use").passed is True
    assert classify_case(
        outside_tracks["case_id"], outside, {"m1-medium": "accepted", "m1-fine": "accepted"}
    )[:2] == ("unsupported", "spectral-coverage-insufficient-for-no-bound")


def test_unrescuable_order_artifact_and_quality_cases_are_excluded() -> None:
    from scripts.progressive_s1_analysis import select_adaptive_specs

    records = tuple(
        {
            **_selection_case(f"case-{index}", mesh_score=100.0 - index, domain_score=1.0),
            excluded_key: excluded_value,
        }
        for index, (excluded_key, excluded_value) in enumerate(
            (
                ("artifact_valid", False),
                ("order_failed", True),
                ("per_bundle_quality_terminal", True),
                ("comparisons_available", False),
            )
        )
    )
    assert select_adaptive_specs(records)["selected"] == ()


def test_adaptive_selection_fails_closed_on_sparse_or_caller_scored_records() -> None:
    from scripts.progressive_s1_analysis import select_adaptive_specs

    arbitrary = {
        "case_id": "s1-circle-equal-area",
        "direction_scores": {"mesh": 1e12, "domain": 0.0},
    }
    missing_quality = {
        **_selection_case("s1-ellipse-equal-area-ar2p2", mesh_score=20.0, domain_score=1.0),
    }
    missing_quality.pop("quality_rescuable")
    missing_comparison = {
        **_selection_case("s1-hybrid-disconnected-g0p10", mesh_score=30.0, domain_score=1.0),
    }
    missing_comparison.pop("domain_comparison_available")
    assert select_adaptive_specs((arbitrary, missing_quality, missing_comparison))["selected"] == ()


def test_hypothesis_truth_tables_and_common_d6_evidence() -> None:
    from scripts.progressive_s1_analysis import (
        evaluate_h_anchor,
        evaluate_h_new_stable,
        evaluate_h_shape_resolved,
        evaluate_h_window_topology,
    )

    assert evaluate_h_anchor({"numerical_identity_valid": True, "old_1c_gate_passed": True})["outcome"] == "supported"
    assert evaluate_h_anchor({"numerical_identity_valid": True, "old_1c_gate_passed": False})["outcome"] == "refuted"
    assert evaluate_h_anchor({"numerical_identity_valid": False, "old_1c_gate_passed": False})["outcome"] == "inconclusive"

    stable = {"case_id": "new", "conclusion": "accepted", "reliable_returned_bound_track": True, "complete": True, "returned_window_evidence_valid": True}
    assert evaluate_h_new_stable((stable,))["outcome"] == "supported"
    refuting = tuple({**stable, "case_id": f"new-{i}", "conclusion": "unsupported", "reliable_returned_bound_track": False} for i in range(6))
    assert evaluate_h_new_stable(refuting)["outcome"] == "refuted"
    assert evaluate_h_new_stable(refuting[:-1])["outcome"] == "inconclusive"

    def shape_drift(
        track_id: str,
        kind: str,
        left_level: str,
        right_level: str,
        delta: float,
    ) -> dict[str, object]:
        return {
            "track_id": track_id,
            "comparison_kind": kind,
            "left_level": left_level,
            "right_level": right_level,
            "delta_n_eff": delta,
        }

    shape_cases = (
        {
            "case_id": "a",
            "conclusion": "accepted",
            "equal_area_eligible": True,
            "principal_track_stable": True,
            "principal_track_id": "track-a",
            "adaptive_kind": "mesh",
            "d6_principal_real": 1.50,
            "comparison_drifts": [
                shape_drift("track-a", "mesh", "m1-medium", "m1-fine", 9e-3),
                shape_drift("track-a", "mesh", "m1-fine", "m1-ultrafine", 1e-3),
                shape_drift("track-a", "domain", "m1-fine", "d6-fine", 2e-3),
            ],
        },
        {
            "case_id": "b",
            "conclusion": "accepted",
            "equal_area_eligible": True,
            "principal_track_stable": True,
            "principal_track_id": "track-b",
            "adaptive_kind": None,
            "d6_principal_real": 1.52,
            "comparison_drifts": [
                shape_drift("track-b", "mesh", "m1-medium", "m1-fine", 3e-3),
                shape_drift("track-b", "domain", "m1-fine", "d6-fine", 1e-3),
            ],
        },
    )
    shape = evaluate_h_shape_resolved(shape_cases)
    assert shape["outcome"] == "supported"
    assert shape["envelopes"] == {"a": 9e-3, "b": 3e-3}
    equal_boundary = (
        {**shape_cases[0], "d6_principal_real": 0.0},
        {**shape_cases[1], "d6_principal_real": 0.012},
    )
    assert evaluate_h_shape_resolved(equal_boundary)["outcome"] == "refuted"
    assert evaluate_h_shape_resolved(shape_cases[:1])["outcome"] == "inconclusive"
    rescue_only = (
        {
            **shape_cases[0],
            "comparison_drifts": (
                shape_drift("track-a", "mesh", "m1-fine", "m1-ultrafine", 1e-3),
                shape_drift("track-a", "domain", "m1-fine", "d6-fine", 2e-3),
            ),
        },
        shape_cases[1],
    )
    incomplete = evaluate_h_shape_resolved(rescue_only)
    assert incomplete["outcome"] == "inconclusive"
    assert incomplete["incomplete_case_ids"] == ("a",)
    unlabelled = (
        shape_cases[0],
        {**shape_cases[1], "comparison_drifts": (3e-3, 1e-3)},
    )
    assert evaluate_h_shape_resolved(unlabelled)["outcome"] == "inconclusive"

    topology = (
        {"case_id": "connected", "conclusion": "accepted", "geometry_connectivity": "connected", "d6_bound_tracks_stable": True, "d6_returned_bound_track_count": 2},
        {"case_id": "disconnected", "conclusion": "accepted", "geometry_connectivity": "disconnected", "d6_bound_tracks_stable": True, "d6_returned_bound_track_count": 1},
    )
    assert evaluate_h_window_topology(topology)["outcome"] == "supported"
    assert evaluate_h_window_topology((topology[0], {**topology[1], "d6_returned_bound_track_count": 2}))["outcome"] == "inconclusive"
    assert evaluate_h_window_topology((topology[0], {**topology[1], "d6_bound_tracks_stable": False}))["outcome"] == "inconclusive"


def test_claim_and_retry_counts_and_anchor_retry_invariant() -> None:
    from scripts.progressive_s1_analysis import count_claim_events, count_retry_claims

    events = tuple(
        {"kind": "claim", "phase": "main" if index >= 4 else "anchor", "attempt_number": 1, "retry_parent": None}
        for index in range(32)
    ) + (
        {"kind": "claim", "phase": "main", "attempt_number": 2, "retry_parent": {"attempt_id": "a"}},
        {"kind": "claim", "phase": "adaptive", "attempt_number": 2, "retry_parent": {"attempt_id": "b"}},
        {"kind": "finish", "phase": "adaptive", "attempt_number": 2, "retry_parent": {"attempt_id": "b"}},
    )
    assert count_claim_events(events) <= 34
    assert count_claim_events(events) == 34
    assert count_retry_claims(events) <= 2
    anchor_events = tuple(event for event in events if event.get("phase") == "anchor")
    assert not any(event["attempt_number"] > 1 for event in anchor_events)


def test_stage_decision_priority_and_all_stop_states() -> None:
    from scripts.progressive_s1_analysis import common_failure_evidence, decide_stage

    reason = "artifact-file-set-contract"
    repeated = (
        {"case_id": "a", "common_failure_evidence": common_failure_evidence("a", ({"reason_code": reason, "finish_ordinal": 1, "source_refs": [_file_ref("1-finish")]},))},
        {"case_id": "b", "common_failure_evidence": common_failure_evidence("b", ({"reason_code": reason, "finish_ordinal": 2, "source_refs": [_file_ref("2-finish")]},))},
    )
    blocked = decide_stage(repeated, True)
    assert blocked["decision"] == "blocked"
    assert blocked["blocker_reason"] == "common-evidence-definition-failure:artifact:file-set:v1"

    base = {
        "case_id": "s1-rectangle-anchor",
        "conclusion": "accepted",
        "stage_state": "complete-enabled",
        "anchor_accepted": True,
        "final_audit_complete": True,
        "evidence_complete": True,
        "claims_used": 30,
    }
    usable_new = {
        "case_id": "s1-circle-equal-area",
        "conclusion": "accepted",
        "reliable_returned_bound_track": True,
    }
    assert decide_stage(
        ({**base, "anchor_accepted": False, "anchor_mismatch": True}, usable_new), True
    )["decision"] == "stop-complete"
    assert decide_stage((base,), True)["decision"] == "stop-complete"
    assert decide_stage(
        (
            {
                **base,
                "stage_state": "adaptive-enabled",
                "termination_requested": True,
                "selected_adaptive_terminal": False,
            },
            usable_new,
        ),
        True,
    )["decision"] == "stop-complete"
    assert decide_stage(
        ({**base, "claims_used": 34, "evidence_complete": False}, usable_new), True
    )["decision"] == "stop-complete"
    for missing in ("anchor_accepted", "evidence_complete", "stage_state"):
        sparse = dict(base)
        sparse.pop(missing)
        assert decide_stage((sparse, usable_new), True)["decision"] == "stop-complete"
    advance = decide_stage((base, usable_new), True)
    assert advance == {
        "decision": "advance",
        "blocker_reason": None,
        "recommendation_only": True,
        "s2_authorized": False,
    }


def test_two_null_or_different_common_keys_do_not_block() -> None:
    from scripts.progressive_s1_analysis import common_failure_evidence, decide_stage

    records = (
        {"case_id": "a", "common_failure_evidence": ()},
        {"case_id": "b", "common_failure_evidence": common_failure_evidence("b", ({"reason_code": "artifact-file-set-contract", "finish_ordinal": 2, "source_refs": [_file_ref("2-finish")]},))},
        {"case_id": "c", "common_failure_evidence": common_failure_evidence("c", ({"reason_code": "artifact-manifest-contract", "finish_ordinal": 3, "source_refs": [_file_ref("3-finish")]},))},
    )
    assert decide_stage(records, True)["decision"] != "blocked"


def test_classifier_returns_null_while_required_evidence_is_not_terminal() -> None:
    from scripts.progressive_s1_analysis import GateRecord, classify_case

    assert classify_case("c", (), {}) == (None, "evidence-incomplete", None)
    assert classify_case("c", (), {"m1-fine": "spawned"}) == (
        None,
        "evidence-incomplete",
        None,
    )
    mesh_gate = GateRecord(
        "c",
        "track-000",
        "mesh",
        "m1-medium",
        "m1-fine",
        "delta-neff",
        0.0,
        "<=",
        1e-4,
        True,
        "neff-drift",
    )
    assert classify_case(
        "c",
        (mesh_gate,),
        {"m1-medium": "accepted", "m1-fine": "accepted", "d6-fine": "accepted"},
    ) == (None, "evidence-incomplete", None)


def test_anchor_comparison_boundary_and_case_status_are_exact() -> None:
    from scripts.progressive_s1_analysis import GateRecord, classify_case, evaluate_h_anchor

    anchor = 1.5129597347474169
    exact = evaluate_h_anchor(
        {"numerical_identity_valid": True, "fine_principal_real": anchor + 0.003}
    )
    assert exact["outcome"] == "supported"
    assert exact["old_1c_comparison"]["passed"] is True
    violation = evaluate_h_anchor(
        {
            "numerical_identity_valid": True,
            "fine_principal_real": np.nextafter(anchor + 0.003, np.inf),
        }
    )
    assert violation["outcome"] == "refuted"
    assert violation["old_1c_comparison"]["passed"] is False
    missing = evaluate_h_anchor({"numerical_identity_valid": True})
    assert missing["outcome"] == "inconclusive"
    assert missing["old_1c_comparison"]["passed"] is None

    gate = GateRecord(
        "s1-rectangle-anchor",
        "track-000",
        "anchor",
        "old-1c",
        "m1-fine",
        "anchor-neff-drift",
        np.nextafter(0.003, np.inf),
        "<=",
        0.003,
        False,
        "cross-producer-anchor-disagreement",
    )
    assert classify_case(
        "s1-rectangle-anchor", (gate,), {"m1-fine": "accepted"}
    )[:2] == ("sensitivity-failed", "cross-producer-anchor-disagreement")


def test_compare_tracks_rejects_unmatched_returned_bound_track() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    tracks = _gate_tracks()
    unmatched_member = deepcopy(tracks["tracks"][0]["endpoints"][0]["members"][0])
    unmatched_member["raw_mode_index"] = 1
    unmatched = {
        "track_id": "track-unmatched",
        "endpoints": (
            {
                **tracks["tracks"][0]["endpoints"][0],
                "raw_mode_indices": (1,),
                "members": (unmatched_member,),
            },
        ),
    }
    tracks["tracks"] = (*tracks["tracks"], unmatched)
    tracks["comparisons"][0]["identity_resolved"] = False
    tracks["comparisons"][0]["tracking_reason_codes"] = ("mode-identity-unresolved",)
    gates = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    assert classify_case(
        tracks["case_id"], gates, {"m1-medium": "accepted", "m1-fine": "accepted"}
    )[:2] == ("measurement-invalid", "mode-identity-unresolved")


def test_classifier_ignores_superseded_no_bound_marker_after_successful_rescue() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    formal_tracks = _gate_tracks(left_bound=False, right_bound=False, left_neff=1.42, right_neff=1.42001)
    rescue_tracks = _gate_tracks(
        left_level="m1-fine",
        right_level="m1-ultrafine",
        left_bound=True,
        right_bound=True,
    )
    formal = compare_tracks(formal_tracks, "mesh", "m1-medium", "m1-fine")
    rescue = compare_tracks(rescue_tracks, "mesh", "m1-fine", "m1-ultrafine")
    assert classify_case(
        formal_tracks["case_id"],
        (*formal, *rescue),
        {"m1-medium": "accepted", "m1-fine": "accepted", "m1-ultrafine": "accepted"},
    )[:2] == ("accepted", "all-applicable-gates-passed")


def test_excluded_common_failure_reason_does_not_require_finish_evidence() -> None:
    from scripts.progressive_s1_analysis import common_failure_evidence

    assert common_failure_evidence("case-a", ({"reason_code": "eigen-residual-quality"},)) == ()


def test_build_tracks_endpoints_carry_task6_metrics_without_retracking(tmp_path: Path) -> None:
    from scripts.progressive_s1_analysis import build_mode_tracks

    left = _tracking_bundle(level_id="m1-medium")
    right = _tracking_bundle(level_id="m1-fine")
    tracks = build_mode_tracks((left, right), tmp_path)
    member = tracks["tracks"][0]["endpoints"][0]["members"][0]
    assert member["effective_area_um2"] == left.modes[0].effective_area_um2
    assert member["confinement"] == left.modes[0].confinement
    assert member["te_fraction"] == left.modes[0].te_fraction
    assert member["power_error"] == left.modes[0].power_error
    assert member["eigenpair_residual"] == left.modes[0].eigenpair_residual


def test_compare_tracks_uses_unique_canonical_metrics_for_degenerate_scalar_gates() -> None:
    from scripts.progressive_s1_analysis import compare_tracks

    tracks = _gate_tracks()
    endpoints = tracks["tracks"][0]["endpoints"]
    for endpoint in endpoints:
        second = deepcopy(endpoint["members"][0])
        second["raw_mode_index"] = 1
        endpoint["members"] = (*endpoint["members"], second)
        endpoint["raw_mode_indices"] = (0, 1)
    comparison = tracks["comparisons"][0]
    assignment = comparison["assignments"][0]
    assignment["left_raw_mode_indices"] = (0, 1)
    assignment["right_raw_mode_indices"] = (0, 1)
    assignment["bottleneck"] = {
        "pairs": ((0, 0), (1, 1)),
        "maximum_delta_n_eff": 0.0,
    }
    comparison["cluster_edges"] = (
        {
            "left_raw_mode_indices": (0, 1),
            "right_raw_mode_indices": (0, 1),
            "q": 1.0,
            "grids": {"161": {}, "81": {}},
        },
    )

    def metrics(area: float) -> tuple[dict[str, float], ...]:
        return tuple(
            {
                "canonical_index": index,
                "effective_area_um2": area,
                "confinement": 0.8,
                "te_fraction": 0.7,
            }
            for index in range(2)
        )

    left_area = 9.699316359596756
    right_area = 9.603283524353223
    cluster = {
        "left_raw_mode_indices": (0, 1),
        "right_raw_mode_indices": (0, 1),
        "stable_subspace": True,
        "canonical_individuals_stable": True,
        "canonical_metrics": {
            "left": {"161": metrics(left_area), "81": metrics(left_area)},
            "right": {"161": metrics(right_area), "81": metrics(right_area)},
        },
    }
    comparison["canonical_clusters"] = (cluster,)
    exact = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    area_gates = [item for item in exact if item.metric == "effective-area-drift"]
    assert len(area_gates) == 2
    assert all(item.observed == 0.01 and item.passed for item in area_gates)

    violated_area = np.nextafter(left_area, np.inf)
    cluster["canonical_metrics"]["left"] = {
        "161": metrics(violated_area),
        "81": metrics(violated_area),
    }
    violated = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    assert all(
        item.passed is False for item in violated if item.metric == "effective-area-drift"
    )


def test_compare_tracks_emits_bound_gate_per_member_of_mixed_degenerate_cluster() -> None:
    from scripts.progressive_s1_analysis import classify_case, compare_tracks

    tracks = _gate_tracks()
    endpoints = tracks["tracks"][0]["endpoints"]
    for endpoint_index, endpoint in enumerate(endpoints):
        second = deepcopy(endpoint["members"][0])
        second["raw_mode_index"] = 1
        second["bound"] = endpoint_index == 0
        second["n_eff"] = {"real": 1.44005 if endpoint_index == 0 else 1.43995, "imag": 0.0}
        endpoint["members"] = (*endpoint["members"], second)
        endpoint["raw_mode_indices"] = (0, 1)
    comparison = tracks["comparisons"][0]
    assignment = comparison["assignments"][0]
    assignment["left_raw_mode_indices"] = (0, 1)
    assignment["right_raw_mode_indices"] = (0, 1)
    assignment["bottleneck"] = {
        "pairs": ((0, 0), (1, 1)),
        "maximum_delta_n_eff": 1e-4,
    }
    comparison["cluster_edges"] = (
        {
            "left_raw_mode_indices": (0, 1),
            "right_raw_mode_indices": (0, 1),
            "q": 1.0,
            "grids": {"161": {}, "81": {}},
        },
    )
    canonical_metrics = tuple(
        {
            "canonical_index": index,
            "effective_area_um2": 1.0,
            "confinement": 0.8,
            "te_fraction": 0.7,
        }
        for index in range(2)
    )
    comparison["canonical_clusters"] = (
        {
            "left_raw_mode_indices": (0, 1),
            "right_raw_mode_indices": (0, 1),
            "stable_subspace": True,
            "canonical_individuals_stable": True,
            "canonical_metrics": {
                "left": {"161": canonical_metrics, "81": canonical_metrics},
                "right": {"161": canonical_metrics, "81": canonical_metrics},
            },
        },
    )
    gates = compare_tracks(tracks, "mesh", "m1-medium", "m1-fine")
    bound_gates = [item for item in gates if item.metric == "bound-classification"]
    assert len(bound_gates) == 2
    assert sum(item.passed is False for item in bound_gates) == 1
    assert classify_case(
        tracks["case_id"], gates, {"m1-medium": "accepted", "m1-fine": "accepted"}
    )[:2] == ("grid-sensitive", "bound-classification-crossing")
