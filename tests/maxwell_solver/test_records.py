from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest


def _records():
    from experiments.maxwell_solver.artifacts import records

    return records


def case_record() -> dict:
    return {
        "schema_version": 1,
        "case_id": "fingerprint_case",
        "analysis_type": "analytic_mode",
        "geometry": {"radius": {"value": 4.1, "unit": "um"}},
        "materials": {
            "core_refractive_index": {"value": 1.45, "unit": "1"}
        },
        "wavelength": {"vacuum": {"value": 1.55, "unit": "um"}},
        "boundary_conditions": {"radial": "decay_at_infinity"},
        "source": {},
        "solver": {"backend": "auto", "profile": "production"},
        "outputs": {},
        "acceptance": {},
    }


def test_case_fingerprint_ignores_mapping_key_order() -> None:
    case = case_record()
    reversed_case = dict(reversed(list(case.items())))

    first = _records().case_fingerprint(case, {"numpy": "2.5.2"})
    second = _records().case_fingerprint(reversed_case, {"numpy": "2.5.2"})

    assert first == second
    assert len(first) == 64


def test_case_fingerprint_invalidates_physical_and_backend_changes() -> None:
    case = case_record()
    original = _records().case_fingerprint(case, {"femwell": "0.1.12"})
    changed = deepcopy(case)
    changed["wavelength"]["vacuum"]["value"] = 1.56

    assert (
        _records().case_fingerprint(changed, {"femwell": "0.1.12"})
        != original
    )
    assert (
        _records().case_fingerprint(case, {"femwell": "0.1.13"})
        != original
    )


def test_case_fingerprint_invalidates_environment_lock_changes() -> None:
    case = case_record()
    versions = {"femwell": "0.1.12"}

    original = _records().case_fingerprint(
        case, versions, environment_lock_sha256="a" * 64
    )

    assert (
        _records().case_fingerprint(
            case, versions, environment_lock_sha256="b" * 64
        )
        != original
    )


def test_json_record_serializes_complex_values_explicitly(tmp_path: Path) -> None:
    path = tmp_path / "result.json"

    _records().write_json_record(
        {"amplitude": 1.25 - 0.5j, "path": Path("fields.npz")},
        path,
    )

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "amplitude": {"imag": -0.5, "real": 1.25},
        "path": "fields.npz",
    }


def test_json_record_rejects_nonfinite_numbers(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="finite"):
        _records().write_json_record({"residual": float("nan")}, tmp_path / "x.json")


def test_build_manifest_hashes_declared_artifacts(tmp_path: Path) -> None:
    (tmp_path / "result.json").write_text('{"status":"accepted"}\n', encoding="utf-8")
    (tmp_path / "fields.npz").write_bytes(b"portable-field-data")
    descriptions = {
        "result.json": {
            "physical_meaning": "validated scalar result record",
            "units": "mixed; declared per field",
        },
        "fields.npz": {
            "physical_meaning": "complex electric and magnetic fields",
            "units": "SI; declared per array",
        },
    }

    manifest = _records().build_manifest(
        tmp_path, "a" * 64, descriptions=descriptions
    )

    by_path = {item["path"]: item for item in manifest["artifacts"]}
    assert by_path["fields.npz"] == {
        "path": "fields.npz",
        "sha256": hashlib.sha256(b"portable-field-data").hexdigest(),
        "size": len(b"portable-field-data"),
        "format": "npz",
        "physical_meaning": "complex electric and magnetic fields",
        "units": "SI; declared per array",
        "case_fingerprint": "a" * 64,
    }


def test_build_manifest_requires_metadata_for_every_file(tmp_path: Path) -> None:
    (tmp_path / "result.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="missing artifact description"):
        _records().build_manifest(tmp_path, "a" * 64, descriptions={})
