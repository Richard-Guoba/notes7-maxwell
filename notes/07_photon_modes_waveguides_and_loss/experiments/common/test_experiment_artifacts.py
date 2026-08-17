from __future__ import annotations

import hashlib
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import meshio
import numpy as np
from PIL import Image, PngImagePlugin

from experiments.common import experiment_artifacts
from experiments.common.convergence import ConvergenceError
from experiments.common.experiment_artifacts import (
    ArtifactValidationError,
    canonical_scientific_parameter_hash,
    complex_json,
    staged_publication,
    validate_artifact_inventory,
    write_complex_npz,
    write_results_json,
)
from experiments.common.paths import ASSETS_ROOT, NOTES_ROOT


RESULT_MEMBERS = {
    "schema_version",
    "experiment_id",
    "status",
    "generated_at_utc",
    "command",
    "input_parameter_file_sha256",
    "scientific_parameter_sha256",
    "versions",
    "inputs",
    "modes",
    "source",
    "projections",
    "sweeps",
    "convergence",
    "acceptance",
    "limitations",
    "artifacts",
}


def accepted_record(*, experiment_id="1C", label="café Δφ", status="accepted"):
    return {
        "schema_version": 1,
        "experiment_id": experiment_id,
        "status": status,
        "generated_at_utc": "2026-08-16T19:20:30.123456+00:00",
        "command": ["python", "run_1c.py", "--profile", "production"],
        "input_parameter_file_sha256": "1" * 64,
        "scientific_parameter_sha256": "2" * 64,
        "versions": {"python": "3.12.13", "numpy": "2.5.2", "femwell": "0.1.12"},
        "inputs": {"label": label, "parameter_status": "planned"},
        "modes": [{"n_eff": complex_json(1.7 + 2e-9j)}],
        "source": {"amplitude": complex_json(0.75 - 0.25j)},
        "projections": [],
        "sweeps": {},
        "convergence": [],
        "acceptance": [],
        "limitations": ["finite test fixture"],
        "artifacts": {},
    }


class ArtifactSerializationTest(unittest.TestCase):
    def _temporary_notes_directory(self):
        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-artifacts-")

    def test_complex_json_round_trips_finite_scalar(self):
        encoded = complex_json(-1.25 + 3.5j)

        self.assertEqual(encoded, {"real": -1.25, "imag": 3.5})
        self.assertEqual(complex(encoded["real"], encoded["imag"]), -1.25 + 3.5j)
        for value in (complex(float("nan"), 0.0), complex(0.0, float("inf"))):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    complex_json(value)

    def test_canonical_parameter_hash_excludes_only_top_level_status(self):
        planned = {"experiment_id": "1C", "status": "planned", "nested": {"status": "physical"}}
        implemented = {**planned, "status": "implemented"}
        nested_change = {**implemented, "nested": {"status": "changed"}}

        planned_hash = canonical_scientific_parameter_hash(planned)
        self.assertEqual(planned_hash, canonical_scientific_parameter_hash(implemented))
        self.assertNotEqual(planned_hash, canonical_scientific_parameter_hash(nested_change))
        self.assertRegex(planned_hash, r"^[0-9a-f]{64}$")

    def test_results_json_has_exact_schema_sorted_utf8_and_complex_values(self):
        record = accepted_record()
        with self._temporary_notes_directory() as temporary_directory:
            output_path = Path(temporary_directory) / "1c_results.json"
            write_results_json(record, output_path)
            raw = output_path.read_bytes()
            decoded = json.loads(raw.decode("utf-8"))

        self.assertEqual(set(decoded), RESULT_MEMBERS)
        self.assertEqual(decoded["status"], "accepted")
        self.assertEqual(decoded["schema_version"], 1)
        self.assertEqual(decoded["inputs"]["label"], "café Δφ")
        self.assertEqual(decoded["source"]["amplitude"], {"imag": -0.25, "real": 0.75})
        self.assertTrue(raw.endswith(b"\n"))
        self.assertLess(raw.index(b'"acceptance"'), raw.index(b'"artifacts"'))

    def test_results_json_rejects_wrong_schema_status_nonfinite_and_bad_metadata(self):
        invalid_records = []
        for key, value in (
            ("schema_version", 2),
            ("status", "implemented"),
            ("generated_at_utc", "2026-08-16T19:20:30"),
            ("input_parameter_file_sha256", "not-a-sha"),
            ("versions", {}),
        ):
            invalid_records.append({**accepted_record(), key: value})
        missing = accepted_record()
        missing.pop("limitations")
        invalid_records.append(missing)
        extra = {**accepted_record(), "unexpected": True}
        invalid_records.append(extra)
        nonfinite = accepted_record()
        nonfinite["modes"] = [{"n_eff": {"real": float("nan"), "imag": 0.0}}]
        invalid_records.append(nonfinite)

        with self._temporary_notes_directory() as temporary_directory:
            for index, record in enumerate(invalid_records):
                with self.subTest(index=index):
                    with self.assertRaises((TypeError, ValueError)):
                        write_results_json(record, Path(temporary_directory) / f"invalid-{index}.json")

    def test_schema_version_requires_exact_integer_one(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            for index, schema_version in enumerate((True, 1.0)):
                with self.subTest(schema_version=schema_version):
                    record = {
                        **accepted_record(),
                        "schema_version": schema_version,
                    }
                    with self.assertRaises(ValueError):
                        write_results_json(
                            record,
                            root / f"invalid-schema-type-{index}.json",
                        )

    def test_nonproduction_results_use_test_status_and_remain_valid_artifacts(self):
        record = accepted_record(status="test")
        with self._temporary_notes_directory() as temporary_directory:
            output_path = Path(temporary_directory) / "test_results.json"

            write_results_json(record, output_path)
            validate_artifact_inventory(Path(temporary_directory), ("test_results.json",))

            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["status"], "test")

    def test_real_asset_publication_rejects_nonproduction_result_status(self):
        with tempfile.TemporaryDirectory(dir=ASSETS_ROOT, prefix="task5-real-publish-") as directory:
            target = Path(directory)

            with self.assertRaises(ArtifactValidationError):
                with staged_publication(target, ("test_results.json",)) as staging:
                    write_results_json(
                        accepted_record(status="test"),
                        staging / "test_results.json",
                    )

            self.assertFalse((target / "test_results.json").exists())

    def test_direct_real_asset_inventory_rejects_nonproduction_result_status(self):
        with tempfile.TemporaryDirectory(dir=ASSETS_ROOT, prefix="task5-real-inventory-") as directory:
            target = Path(directory)
            write_results_json(
                accepted_record(status="test"),
                target / "test_results.json",
            )

            with self.assertRaises(ArtifactValidationError):
                validate_artifact_inventory(target, ("test_results.json",))

    def test_complex_npz_round_trips_named_scalar_vector_and_matrix_arrays(self):
        arrays = {
            "scalar": np.asarray(1.0 - 2.0j),
            "vector": np.array((1.0 + 0.5j, -3.0j)),
            "matrix": np.array(((1.0, 2.0j), (3.0 - 4.0j, 5.0))),
        }
        with self._temporary_notes_directory() as temporary_directory:
            output_path = Path(temporary_directory) / "fields.npz"
            write_complex_npz(arrays, output_path)
            with np.load(output_path, allow_pickle=False) as archive:
                self.assertEqual(
                    set(archive.files),
                    {f"{name}_{part}" for name in arrays for part in ("real", "imag")},
                )
                for name, expected in arrays.items():
                    actual = archive[f"{name}_real"] + 1j * archive[f"{name}_imag"]
                    np.testing.assert_array_equal(actual, expected)

    def test_complex_npz_rejects_nonfinite_values_and_colliding_names(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            for arrays in (
                {"field": np.array((1.0 + 0j, np.nan + 0j))},
                {"field_real": np.array((1.0 + 0j,))},
                {"": np.array((1.0 + 0j,))},
            ):
                with self.subTest(names=tuple(arrays)):
                    with self.assertRaises(ValueError):
                        write_complex_npz(arrays, root / "invalid.npz")


class ArtifactInventoryAndPublicationTest(unittest.TestCase):
    REQUIRED = ("accepted.json", "fields.npz", "figure.png", "mesh.msh")

    def _temporary_notes_directory(self):
        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-publish-")

    def _write_valid_set(self, directory: Path, *, marker: float):
        record = accepted_record(label=f"set {marker}")
        record["artifacts"] = {name: name for name in self.REQUIRED}
        write_results_json(record, directory / "accepted.json")
        write_complex_npz({"field": np.array((marker + 1j * marker,))}, directory / "fields.npz")
        image = Image.new("RGB", (3, 2), color=(int(marker) % 255, 20, 30))
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Description", f"accepted set {marker}")
        image.save(directory / "figure.png", format="PNG", pnginfo=metadata)
        meshio.write(
            directory / "mesh.msh",
            meshio.Mesh(
                points=np.array(((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))),
                cells=(("triangle", np.array(((0, 1, 2),), dtype=int)),),
                cell_data={
                    "gmsh:physical": [np.array((1,), dtype=int)],
                    "gmsh:geometrical": [np.array((1,), dtype=int)],
                },
            ),
            file_format="gmsh22",
            binary=False,
        )

    @staticmethod
    def _sha_set(directory: Path, names):
        return {
            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in names
        }

    def test_inventory_reopens_every_real_format_and_allows_nonartifact_readme(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            self._write_valid_set(root, marker=7.0)
            (root / "README.md").write_text("reproduction guide", encoding="utf-8")

            validate_artifact_inventory(root, self.REQUIRED)

    def test_inventory_rejects_missing_zero_byte_and_each_invalid_format(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            cases = {
                "missing": None,
                "zero-byte": b"",
                "invalid-json": b"{not-json",
                "invalid-npz": b"not-a-zip",
                "invalid-png": b"not-a-png",
                "invalid-msh": b"not-a-mesh",
            }
            for case, replacement in cases.items():
                case_root = root / case
                case_root.mkdir()
                self._write_valid_set(case_root, marker=float(len(case)))
                if case == "missing":
                    (case_root / "fields.npz").unlink()
                elif case == "zero-byte":
                    (case_root / "figure.png").write_bytes(replacement)
                else:
                    suffix = case.removeprefix("invalid-")
                    name = {
                        "json": "accepted.json",
                        "npz": "fields.npz",
                        "png": "figure.png",
                        "msh": "mesh.msh",
                    }[suffix]
                    (case_root / name).write_bytes(replacement)
                with self.subTest(case=case):
                    stdout = io.StringIO()
                    stderr = io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        with self.assertRaises(ArtifactValidationError):
                            validate_artifact_inventory(case_root, self.REQUIRED)
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertEqual(stderr.getvalue(), "")

    def test_inventory_rejects_parseable_msh_with_out_of_range_connectivity(self):
        with self._temporary_notes_directory() as temporary_directory:
            root = Path(temporary_directory)
            self._write_valid_set(root, marker=9.0)
            meshio.write(
                root / "mesh.msh",
                meshio.Mesh(
                    points=np.array(
                        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
                    ),
                    cells=(("triangle", np.array(((0, 1, 3),), dtype=int)),),
                    cell_data={
                        "gmsh:physical": [np.array((1,), dtype=int)],
                        "gmsh:geometrical": [np.array((1,), dtype=int)],
                    },
                ),
                file_format="gmsh22",
                binary=False,
            )

            with self.assertRaises(ArtifactValidationError):
                validate_artifact_inventory(root, self.REQUIRED)

    def test_inventory_rejects_path_escape_and_reparse_target(self):
        with self.assertRaises(ValueError):
            validate_artifact_inventory(NOTES_ROOT.parent, self.REQUIRED)

        with self._temporary_notes_directory() as temporary_directory:
            parent = Path(temporary_directory)
            destination = parent / "destination"
            destination.mkdir()
            link = parent / "reparse"
            try:
                os.symlink(destination, link, target_is_directory=True)
            except OSError as error:
                junction = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link), str(destination)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if junction.returncode:
                    self.skipTest(f"creating a directory reparse point is unavailable: {error}")
            try:
                with self.assertRaises(ValueError):
                    validate_artifact_inventory(link, self.REQUIRED)
            finally:
                link.rmdir()

    def test_successful_publication_replaces_existing_set_and_removes_internal_directories(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=1.0)
            before = self._sha_set(target, self.REQUIRED)

            with staged_publication(target, self.REQUIRED) as staging:
                self._write_valid_set(staging, marker=2.0)

            after = self._sha_set(target, self.REQUIRED)
            self.assertNotEqual(before, after)
            validate_artifact_inventory(target, self.REQUIRED)
            self.assertEqual(
                [entry.name for entry in target.iterdir() if entry.name.startswith((".staging-", ".backup-"))],
                [],
            )

    def test_gate_failure_preserves_existing_set_sha256_byte_for_byte(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=3.0)
            before = self._sha_set(target, self.REQUIRED)

            with self.assertRaises(ConvergenceError):
                with staged_publication(target, self.REQUIRED) as staging:
                    self._write_valid_set(staging, marker=4.0)
                    raise ConvergenceError("deliberate acceptance-gate failure")

            self.assertEqual(before, self._sha_set(target, self.REQUIRED))
            validate_artifact_inventory(target, self.REQUIRED)

    def test_mid_promotion_failure_restores_every_existing_byte(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=5.0)
            before = self._sha_set(target, self.REQUIRED)
            real_replace = os.replace
            promotion_count = 0

            def fail_second_promotion(source, destination):
                nonlocal promotion_count
                source_path = Path(source)
                destination_path = Path(destination)
                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
                    promotion_count += 1
                    if promotion_count == 2:
                        raise OSError("deliberate promotion failure")
                return real_replace(source, destination)

            with mock.patch("experiments.common.experiment_artifacts.os.replace", side_effect=fail_second_promotion):
                with self.assertRaisesRegex(OSError, "deliberate promotion failure"):
                    with staged_publication(target, self.REQUIRED) as staging:
                        self._write_valid_set(staging, marker=6.0)

            self.assertEqual(before, self._sha_set(target, self.REQUIRED))
            validate_artifact_inventory(target, self.REQUIRED)
            self.assertEqual(
                [entry.name for entry in target.iterdir() if entry.name.startswith((".staging-", ".backup-"))],
                [],
            )

    def test_rollback_retries_transient_restore_and_restores_every_existing_byte(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=10.0)
            before = self._sha_set(target, self.REQUIRED)
            real_replace = os.replace
            promotion_count = 0
            restore_failed = False

            def fail_promotion_and_one_restore(source, destination):
                nonlocal promotion_count, restore_failed
                source_path = Path(source)
                destination_path = Path(destination)
                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
                    promotion_count += 1
                    if promotion_count == 2:
                        raise OSError("deliberate primary promotion failure")
                if (
                    source_path.parent.name.startswith(".backup-")
                    and source_path.name == "mesh.msh"
                    and destination_path.parent == target
                    and not restore_failed
                ):
                    restore_failed = True
                    raise OSError("deliberate mesh restore failure")
                return real_replace(source, destination)

            with mock.patch(
                "experiments.common.experiment_artifacts.os.replace",
                side_effect=fail_promotion_and_one_restore,
            ):
                with self.assertRaisesRegex(
                    OSError, "deliberate primary promotion failure"
                ) as raised:
                    with staged_publication(target, self.REQUIRED) as staging:
                        self._write_valid_set(staging, marker=11.0)

            self.assertTrue(restore_failed)
            self.assertTrue(
                all((target / name).is_file() for name in self.REQUIRED),
                "transient restore failure must be retried before returning",
            )
            self.assertEqual(self._sha_set(target, self.REQUIRED), before)
            validate_artifact_inventory(target, self.REQUIRED)
            self.assertFalse(
                any(
                    entry.name.startswith((".staging-", ".backup-"))
                    for entry in target.iterdir()
                )
            )
            self.assertIn(
                "deliberate mesh restore failure",
                "\n".join(getattr(raised.exception, "__notes__", ())),
            )

    def test_rollback_bounds_permanent_restore_retry_and_preserves_backup(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=14.0)
            before = self._sha_set(target, self.REQUIRED)
            real_replace = os.replace
            promotion_count = 0
            restore_attempts = 0

            def fail_promotion_and_mesh_restores(source, destination):
                nonlocal promotion_count, restore_attempts
                source_path = Path(source)
                destination_path = Path(destination)
                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
                    promotion_count += 1
                    if promotion_count == 2:
                        raise OSError("deliberate primary promotion failure")
                if (
                    source_path.parent.name.startswith(".backup-")
                    and source_path.name == "mesh.msh"
                    and destination_path.parent == target
                ):
                    restore_attempts += 1
                    raise OSError("permanent mesh restore failure")
                return real_replace(source, destination)

            with mock.patch(
                "experiments.common.experiment_artifacts.os.replace",
                side_effect=fail_promotion_and_mesh_restores,
            ):
                with self.assertRaisesRegex(
                    OSError, "deliberate primary promotion failure"
                ) as raised:
                    with staged_publication(target, self.REQUIRED) as staging:
                        self._write_valid_set(staging, marker=15.0)

            self.assertEqual(restore_attempts, 2)
            for name in self.REQUIRED[:-1]:
                self.assertEqual(
                    hashlib.sha256((target / name).read_bytes()).hexdigest(),
                    before[name],
                )
            self.assertFalse((target / "mesh.msh").exists())
            backups = tuple(
                entry
                for entry in target.iterdir()
                if entry.name.startswith(".backup-")
            )
            self.assertEqual(len(backups), 1)
            self.assertEqual(
                hashlib.sha256((backups[0] / "mesh.msh").read_bytes()).hexdigest(),
                before["mesh.msh"],
            )
            self.assertFalse(
                any(entry.name.startswith(".staging-") for entry in target.iterdir())
            )
            notes = "\n".join(getattr(raised.exception, "__notes__", ()))
            self.assertIn("permanent mesh restore failure", notes)
            self.assertIn(str(backups[0]), notes)

    def test_rollback_contains_reparse_validation_failure_and_continues_recovery(self):
        with self._temporary_notes_directory() as temporary_directory:
            target = Path(temporary_directory)
            self._write_valid_set(target, marker=12.0)
            before = self._sha_set(target, self.REQUIRED)
            real_replace = os.replace
            real_validate = experiment_artifacts._validated_notes_path
            promotion_count = 0
            promotion_failed = False
            validation_failed = False

            def fail_second_promotion(source, destination):
                nonlocal promotion_count, promotion_failed
                source_path = Path(source)
                destination_path = Path(destination)
                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
                    promotion_count += 1
                    if promotion_count == 2:
                        promotion_failed = True
                        raise OSError("deliberate primary promotion failure")
                return real_replace(source, destination)

            def reject_one_backup_as_reparse(path):
                nonlocal validation_failed
                candidate = Path(path)
                if (
                    promotion_failed
                    and candidate.parent.name.startswith(".backup-")
                    and candidate.name == "mesh.msh"
                    and not validation_failed
                ):
                    validation_failed = True
                    raise ValueError("deliberate reparse validation failure")
                return real_validate(path)

            with mock.patch(
                "experiments.common.experiment_artifacts.os.replace",
                side_effect=fail_second_promotion,
            ), mock.patch(
                "experiments.common.experiment_artifacts._validated_notes_path",
                side_effect=reject_one_backup_as_reparse,
            ):
                with self.assertRaisesRegex(
                    OSError, "deliberate primary promotion failure"
                ) as raised:
                    with staged_publication(target, self.REQUIRED) as staging:
                        self._write_valid_set(staging, marker=13.0)

            self.assertTrue(validation_failed)
            self.assertTrue(
                all((target / name).is_file() for name in self.REQUIRED),
                "transient path-validation failure must be retried before returning",
            )
            self.assertEqual(self._sha_set(target, self.REQUIRED), before)
            validate_artifact_inventory(target, self.REQUIRED)
            self.assertFalse(
                any(
                    entry.name.startswith((".staging-", ".backup-"))
                    for entry in target.iterdir()
                )
            )
            self.assertIn(
                "deliberate reparse validation failure",
                "\n".join(getattr(raised.exception, "__notes__", ())),
            )


if __name__ == "__main__":
    unittest.main()
