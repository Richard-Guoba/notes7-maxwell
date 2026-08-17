# Task 5 Fix Round 1 Review Package

Fix base: controller initial-review files
Head: current after fix round 1

```diff
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-5-fix-1-before\experiment_artifacts.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\experiment_artifacts.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\experiment_artifacts.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\experiment_artifacts.py"
index a56f987..466ee05 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\experiment_artifacts.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\experiment_artifacts.py"	
@@ -167,21 +167,24 @@ def _validate_versions(value: Any) -> None:
 
 
 def _validate_result_record(
     record: Mapping[str, Any], *, require_accepted: bool = False
 ) -> None:
     actual = set(record)
     if actual != RESULT_MEMBERS:
         missing = sorted(RESULT_MEMBERS - actual)
         extra = sorted(actual - RESULT_MEMBERS)
         raise ValueError(f"results JSON members differ: missing={missing}, extra={extra}")
-    if record["schema_version"] != RESULT_SCHEMA_VERSION:
+    if (
+        type(record["schema_version"]) is not int
+        or record["schema_version"] != RESULT_SCHEMA_VERSION
+    ):
         raise ValueError(f"schema_version must be {RESULT_SCHEMA_VERSION}")
     if record["status"] not in RESULT_STATUSES:
         raise ValueError(f"result status must be one of {sorted(RESULT_STATUSES)}")
     if require_accepted and record["status"] != "accepted":
         raise ValueError("published result status must be 'accepted'")
     if not isinstance(record["experiment_id"], str) or not record["experiment_id"]:
         raise ValueError("experiment_id must be a nonempty string")
     _require_utc_timestamp(record["generated_at_utc"])
     command = record["command"]
     if isinstance(command, str):
@@ -425,32 +428,40 @@ def _rollback_publication(
             staged = _validated_notes_path(staging / name)
             if published.exists():
                 _assert_not_reparse(published)
                 os.replace(published, staged)
         except BaseException as error:
             failures.append(
                 f"return promoted {name!r} to staging: "
                 f"{type(error).__name__}: {error}"
             )
     if backup is not None:
-        for name in reversed(tuple(backed_up)):
-            try:
-                saved = _validated_notes_path(backup / name)
-                destination = _validated_notes_path(target / name)
-                if not saved.exists():
-                    raise FileNotFoundError(f"backup entry disappeared: {saved}")
-                _assert_not_reparse(saved)
-                os.replace(saved, destination)
-            except BaseException as error:
-                failures.append(
-                    f"restore backup {name!r}: {type(error).__name__}: {error}"
-                )
+        pending = list(reversed(tuple(backed_up)))
+        for attempt in (1, 2):
+            still_pending = []
+            for name in pending:
+                try:
+                    saved = _validated_notes_path(backup / name)
+                    destination = _validated_notes_path(target / name)
+                    if not saved.exists():
+                        raise FileNotFoundError(f"backup entry disappeared: {saved}")
+                    _assert_not_reparse(saved)
+                    os.replace(saved, destination)
+                except BaseException as error:
+                    failures.append(
+                        f"restore backup {name!r} attempt {attempt}: "
+                        f"{type(error).__name__}: {error}"
+                    )
+                    still_pending.append(name)
+            pending = still_pending
+            if not pending:
+                break
     return tuple(failures)
 
 
 def _directory_has_entries(directory: Path) -> bool:
     internal = _validated_notes_path(directory)
     _assert_not_reparse(internal)
     return next(internal.iterdir(), None) is not None
 
 
 @contextmanager
@@ -541,11 +552,10 @@ def staged_publication(
         if recovery_failures:
             primary_error.add_note(
                 "Publication recovery encountered additional failures:\n- "
                 + "\n- ".join(recovery_failures)
             )
         raise
     else:
         _remove_flat_internal_directory(staging, target, ".staging-")
         if backup is not None:
             _remove_flat_internal_directory(backup, target, ".backup-")
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-5-fix-1-before\test_experiment_artifacts.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\common\test_experiment_artifacts.py', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\test_experiment_artifacts.py" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_experiment_artifacts.py"
index ce92e7a..416f70c 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\test_experiment_artifacts.py"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\common\\test_experiment_artifacts.py"	
@@ -130,20 +130,35 @@ class ArtifactSerializationTest(unittest.TestCase):
         nonfinite = accepted_record()
         nonfinite["modes"] = [{"n_eff": {"real": float("nan"), "imag": 0.0}}]
         invalid_records.append(nonfinite)
 
         with self._temporary_notes_directory() as temporary_directory:
             for index, record in enumerate(invalid_records):
                 with self.subTest(index=index):
                     with self.assertRaises((TypeError, ValueError)):
                         write_results_json(record, Path(temporary_directory) / f"invalid-{index}.json")
 
+    def test_schema_version_requires_exact_integer_one(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            for index, schema_version in enumerate((True, 1.0)):
+                with self.subTest(schema_version=schema_version):
+                    record = {
+                        **accepted_record(),
+                        "schema_version": schema_version,
+                    }
+                    with self.assertRaises(ValueError):
+                        write_results_json(
+                            record,
+                            root / f"invalid-schema-type-{index}.json",
+                        )
+
     def test_nonproduction_results_use_test_status_and_remain_valid_artifacts(self):
         record = accepted_record(status="test")
         with self._temporary_notes_directory() as temporary_directory:
             output_path = Path(temporary_directory) / "test_results.json"
 
             write_results_json(record, output_path)
             validate_artifact_inventory(Path(temporary_directory), ("test_results.json",))
 
             self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["status"], "test")
 
@@ -386,21 +401,21 @@ class ArtifactInventoryAndPublicationTest(unittest.TestCase):
                     with staged_publication(target, self.REQUIRED) as staging:
                         self._write_valid_set(staging, marker=6.0)
 
             self.assertEqual(before, self._sha_set(target, self.REQUIRED))
             validate_artifact_inventory(target, self.REQUIRED)
             self.assertEqual(
                 [entry.name for entry in target.iterdir() if entry.name.startswith((".staging-", ".backup-"))],
                 [],
             )
 
-    def test_rollback_attempts_every_restore_and_preserves_unrestored_backup(self):
+    def test_rollback_retries_transient_restore_and_restores_every_existing_byte(self):
         with self._temporary_notes_directory() as temporary_directory:
             target = Path(temporary_directory)
             self._write_valid_set(target, marker=10.0)
             before = self._sha_set(target, self.REQUIRED)
             real_replace = os.replace
             promotion_count = 0
             restore_failed = False
 
             def fail_promotion_and_one_restore(source, destination):
                 nonlocal promotion_count, restore_failed
@@ -423,43 +438,97 @@ class ArtifactInventoryAndPublicationTest(unittest.TestCase):
             with mock.patch(
                 "experiments.common.experiment_artifacts.os.replace",
                 side_effect=fail_promotion_and_one_restore,
             ):
                 with self.assertRaisesRegex(
                     OSError, "deliberate primary promotion failure"
                 ) as raised:
                     with staged_publication(target, self.REQUIRED) as staging:
                         self._write_valid_set(staging, marker=11.0)
 
+            self.assertTrue(restore_failed)
+            self.assertTrue(
+                all((target / name).is_file() for name in self.REQUIRED),
+                "transient restore failure must be retried before returning",
+            )
+            self.assertEqual(self._sha_set(target, self.REQUIRED), before)
+            validate_artifact_inventory(target, self.REQUIRED)
+            self.assertFalse(
+                any(
+                    entry.name.startswith((".staging-", ".backup-"))
+                    for entry in target.iterdir()
+                )
+            )
+            self.assertIn(
+                "deliberate mesh restore failure",
+                "\n".join(getattr(raised.exception, "__notes__", ())),
+            )
+
+    def test_rollback_bounds_permanent_restore_retry_and_preserves_backup(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=14.0)
+            before = self._sha_set(target, self.REQUIRED)
+            real_replace = os.replace
+            promotion_count = 0
+            restore_attempts = 0
+
+            def fail_promotion_and_mesh_restores(source, destination):
+                nonlocal promotion_count, restore_attempts
+                source_path = Path(source)
+                destination_path = Path(destination)
+                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
+                    promotion_count += 1
+                    if promotion_count == 2:
+                        raise OSError("deliberate primary promotion failure")
+                if (
+                    source_path.parent.name.startswith(".backup-")
+                    and source_path.name == "mesh.msh"
+                    and destination_path.parent == target
+                ):
+                    restore_attempts += 1
+                    raise OSError("permanent mesh restore failure")
+                return real_replace(source, destination)
+
+            with mock.patch(
+                "experiments.common.experiment_artifacts.os.replace",
+                side_effect=fail_promotion_and_mesh_restores,
+            ):
+                with self.assertRaisesRegex(
+                    OSError, "deliberate primary promotion failure"
+                ) as raised:
+                    with staged_publication(target, self.REQUIRED) as staging:
+                        self._write_valid_set(staging, marker=15.0)
+
+            self.assertEqual(restore_attempts, 2)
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
-            self.assertIn(
-                "deliberate mesh restore failure",
-                "\n".join(getattr(raised.exception, "__notes__", ())),
-            )
+            notes = "\n".join(getattr(raised.exception, "__notes__", ()))
+            self.assertIn("permanent mesh restore failure", notes)
+            self.assertIn(str(backups[0]), notes)
 
     def test_rollback_contains_reparse_validation_failure_and_continues_recovery(self):
         with self._temporary_notes_directory() as temporary_directory:
             target = Path(temporary_directory)
             self._write_valid_set(target, marker=12.0)
             before = self._sha_set(target, self.REQUIRED)
             real_replace = os.replace
             real_validate = experiment_artifacts._validated_notes_path
             promotion_count = 0
             promotion_failed = False
@@ -495,37 +564,31 @@ class ArtifactInventoryAndPublicationTest(unittest.TestCase):
             ), mock.patch(
                 "experiments.common.experiment_artifacts._validated_notes_path",
                 side_effect=reject_one_backup_as_reparse,
             ):
                 with self.assertRaisesRegex(
                     OSError, "deliberate primary promotion failure"
                 ) as raised:
                     with staged_publication(target, self.REQUIRED) as staging:
                         self._write_valid_set(staging, marker=13.0)
 
-            for name in self.REQUIRED[:-1]:
-                self.assertEqual(
-                    hashlib.sha256((target / name).read_bytes()).hexdigest(),
-                    before[name],
-                )
-            backups = tuple(
-                entry
-                for entry in target.iterdir()
-                if entry.name.startswith(".backup-")
-            )
-            self.assertEqual(len(backups), 1)
-            self.assertEqual(
-                hashlib.sha256((backups[0] / "mesh.msh").read_bytes()).hexdigest(),
-                before["mesh.msh"],
+            self.assertTrue(validation_failed)
+            self.assertTrue(
+                all((target / name).is_file() for name in self.REQUIRED),
+                "transient path-validation failure must be retried before returning",
             )
+            self.assertEqual(self._sha_set(target, self.REQUIRED), before)
+            validate_artifact_inventory(target, self.REQUIRED)
             self.assertFalse(
-                any(entry.name.startswith(".staging-") for entry in target.iterdir())
+                any(
+                    entry.name.startswith((".staging-", ".backup-"))
+                    for entry in target.iterdir()
+                )
             )
             self.assertIn(
                 "deliberate reparse validation failure",
                 "\n".join(getattr(raised.exception, "__notes__", ())),
             )
 
 
 if __name__ == "__main__":
     unittest.main()
-

warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\snapshots\task-5-fix-1-before\task-5-report.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\docs\sdd\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\task-5-report.md', LF will be replaced by CRLF the next time Git touches it
diff --git "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\task-5-report.md" "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-5-report.md"
index 417ef4a..7f277ab 100644
--- "a/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\snapshots\\task-5-fix-1-before\\task-5-report.md"	
+++ "b/D:\\Desktop\\summer research\\notes\\07_photon_modes_waveguides_and_loss\\experiments\\docs\\sdd\\2026-08-16-experiments-1b-1c-1d-2a-implementation-plan\\task-5-report.md"	
@@ -283,10 +283,176 @@ re-review verdict was `Approve`, with no new Critical or Important issue.
 
 No Task 5 code/test blocker remains.  The concurrent root `notes.md` hash
 change above requires ownership/reconciliation by its external editor or the
 coordinator; Task 5 deliberately preserved it.  Separately, if the operating
 system itself refuses one
 backup restore, it is impossible to claim an automatically complete rollback;
 the implementation therefore attempts all remaining restores, preserves the
 unrestored original in the validated backup directory, annotates the primary
 exception with its exact recovery path, and never deletes that recovery copy.
 
+## Controller Fix Round 1
+
+### Findings fixed and files changed
+
+The controller's two blocking findings were reproduced with behavioral tests
+before production changes:
+
+- result-schema validation now requires
+  `type(schema_version) is int` and the value exactly `1`, so Python's equality
+  aliases `true` and `1.0` cannot pass as schema version 1;
+- publication rollback now makes a bounded second pass over only the backup
+  entries whose first restoration attempt failed.  Each pass continues through
+  every pending name, performs the same validation/reparse checks, and uses the
+  same existing atomic `os.replace` primitive.  A permanently failing entry is
+  attempted exactly twice, reported with both attempt numbers, and retained in
+  its validated backup directory.
+
+Files changed in this round:
+
+```text
+experiments/common/experiment_artifacts.py
+experiments/common/test_experiment_artifacts.py
+experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-5-report.md
+```
+
+The deferred plotting minor was not changed.
+
+### Covering tests
+
+```text
+ArtifactSerializationTest.test_schema_version_requires_exact_integer_one
+ArtifactSerializationTest.test_results_json_schema_and_special_types
+ArtifactInventoryAndPublicationTest.test_rollback_retries_transient_restore_and_restores_every_existing_byte
+ArtifactInventoryAndPublicationTest.test_rollback_bounds_permanent_restore_retry_and_preserves_backup
+ArtifactInventoryAndPublicationTest.test_rollback_contains_reparse_validation_failure_and_continues_recovery
+```
+
+### Witnessed RED
+
+Strict schema-type RED command:
+
+```powershell
+& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest experiments.common.test_experiment_artifacts.ArtifactSerializationTest.test_schema_version_requires_exact_integer_one -v
+```
+
+Witnessed output:
+
+```text
+test_schema_version_requires_exact_integer_one ...
+  (schema_version=True) ... FAIL
+  (schema_version=1.0) ... FAIL
+AssertionError: ValueError not raised
+Ran 1 test
+FAILED (failures=2)
+CONTROLLER_FIX1_SCHEMA_RED_EXIT_CODE=1
+```
+
+Rollback RED command:
+
+```powershell
+& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_retries_transient_restore_and_restores_every_existing_byte experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_bounds_permanent_restore_retry_and_preserves_backup experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_contains_reparse_validation_failure_and_continues_recovery -v
+```
+
+Witnessed output before the retry implementation:
+
+```text
+test_rollback_retries_transient_restore_and_restores_every_existing_byte ... FAIL
+test_rollback_bounds_permanent_restore_retry_and_preserves_backup ... FAIL
+test_rollback_contains_reparse_validation_failure_and_continues_recovery ... FAIL
+transient restore failure must be retried before returning
+AssertionError: 1 != 2
+transient path-validation failure must be retried before returning
+Ran 3 tests in 0.097s
+FAILED (failures=3)
+CONTROLLER_FIX1_ROLLBACK_RED_EXIT_CODE=1
+```
+
+### Witnessed GREEN and restoration evidence
+
+The strict-type GREEN reran the new boundary test together with the existing
+valid version-1 schema round trip:
+
+```text
+Ran 2 tests in 0.005s
+OK
+CONTROLLER_FIX1_SCHEMA_GREEN_EXIT_CODE=0
+```
+
+The focused rollback GREEN used the same three-test command as RED:
+
+```text
+Ran 3 tests in 0.099s
+OK
+CONTROLLER_FIX1_ROLLBACK_GREEN_EXIT_CODE=0
+```
+
+The transient restore regression injects one failed mesh-backup replacement,
+then requires all four accepted target files to exist, requires the complete
+before/after SHA-256 mapping to be equal, reopens and validates the accepted
+inventory, and requires no `.staging-` or `.backup-` residue.  The analogous
+one-shot path/reparse-validation failure has the same full-SHA and reopen
+requirements.  Both retain the first failure in the primary exception's
+recovery notes.
+
+The permanent-failure regression injects every mesh restore failure and proves
+the attempt counter is exactly two.  It requires every other target SHA-256 to
+equal its prior value, the original mesh SHA-256 to match in the sole retained
+backup directory, no staging directory to remain, and both the permanent
+failure and exact recovery path to appear in the primary exception notes.
+
+Focused real-artifact suite command:
+
+```powershell
+& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_experiment_artifacts.py' -v
+```
+
+```text
+Ran 20 tests in 0.407s
+OK
+CONTROLLER_FIX1_ARTIFACT_FOCUSED_EXIT_CODE=0
+```
+
+Full Notes 7 discovery command:
+
+```powershell
+& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py' -v
+```
+
+```text
+Ran 90 tests in 2.090s
+OK
+CONTROLLER_FIX1_FULL_EXIT_CODE=0
+```
+
+### Round 1 self-review and safety
+
+The second pass is deliberately finite and does not restart successful
+restores.  Removing the second pass reproduces all three rollback failures;
+making it unbounded is caught by the permanent-failure test's exact attempt
+count.  Per-item exception containment means one failure cannot prevent later
+pending entries from being tried.  No cleanup target, traversal rule, reparse
+check, or deletion primitive changed, and no broader cleanup was introduced.
+
+The shared root `notes.md` was not edited in this round.  Its concurrently
+owned state was preserved for the final hash/timestamp check below.
+
+Final post-round verification, after the report update, was also green:
+
+```text
+artifact focused: Ran 20 tests in 0.375s; OK
+full Notes 7:     Ran 90 tests in 2.038s; OK
+py_compile:       exit code 0
+internal dirs:    TASK5_TEMP_OR_INTERNAL_DIRECTORY_COUNT=0
+```
+
+The final protected-file check preserved the concurrent root-notes state
+exactly and reconfirmed the other protected hashes:
+
+```text
+notes.md               55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
+notes.md length        19489 bytes
+notes.md last write    2026-08-16T21:16:56.6985386Z
+notes_experiment.md    AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
+generate_1a_figures.py 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
+1a_results.json        C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
+```

```
