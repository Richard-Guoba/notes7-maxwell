# Task 5 report — convergence, artifact schemas, plots, and rollback-safe publication

## Status and scope

Implemented the six Task 5 files beneath Notes 7:

- `experiments/common/convergence.py`
- `experiments/common/experiment_artifacts.py`
- `experiments/common/experiment_plots.py`
- `experiments/common/test_convergence.py`
- `experiments/common/test_experiment_artifacts.py`
- `experiments/common/test_experiment_plots.py`

No Git operation, installation, WSL command, Experiment 1A edit, root-notes edit,
or accepted Experiment 1B/1C/1D/2A publication was performed.  The local
environment was Python 3.12.13 with NumPy 2.5.2, Matplotlib 3.11.1, Pillow
12.3.0, and meshio 5.3.5.

## TDD evidence

### Initial RED

The required commands were run after creating the tests and before creating
any production Task 5 module:

```text
test_convergence.py:
ModuleNotFoundError: No module named 'experiments.common.convergence'
Ran 1 test
FAILED (errors=1)

test_experiment_*.py:
ModuleNotFoundError: No module named 'experiments.common.convergence'
ModuleNotFoundError: No module named 'experiments.common.experiment_plots'
Ran 2 tests
FAILED (errors=2)

RED_EXIT_CODES=1,1
```

### Focused debugging and review RED/GREEN cycles

- The first artifact GREEN run exposed that malformed MSH input makes meshio
  call `SystemExit(1)`.  The invalid-MSH test errored instead of receiving
  `ArtifactValidationError`.  `_validate_msh` now contains that dependency
  behavior and the same test passed.  A second RED required that meshio's
  diagnostic output not leak; after capturing it, the invalid-format test was
  cleanly GREEN.
- A boundary self-review test using `math.nextafter(threshold, 0)` failed
  because an initial `isclose` guard was stricter than the approved literal
  `<` operator.  Removing the guard made the new test and all exact-boundary
  tests GREEN.
- Independent review found that test-profile JSON could not use a
  non-accepted status.  Two RED tests demonstrated the conflict.  Results now
  accept the defined `test` status in controlled temporary inventories, while
  `staged_publication` requires `accepted` for any actual target below
  `ASSETS_ROOT`.
- An injected failure during backup restoration demonstrated that rollback
  stopped at the first restore error and masked the primary failure.  After
  the fix, rollback attempts every move, re-raises the primary publication
  error with recovery notes, cleans staging safely, and preserves a nonempty
  backup for manual recovery.
- A second review RED proved that direct validation of a real asset directory
  could still accept `test`; inventory validation now infers accepted-only
  status from its resolved location beneath `ASSETS_ROOT`.
- Another second review RED injected a reparse/path-validation failure inside
  rollback.  Complete per-item validation is now contained, rollback helper
  invocation is guarded, remaining restores and cleanup continue, and the
  primary publication error remains primary.
- A plot RED demonstrated NumPy's `ComplexWarning` and silent loss of the
  imaginary part in ledger/convergence metrics.  Those physically real
  metrics now reject a nonzero imaginary part.
- A real Gmsh characterization test established that meshio itself rejects a
  parseable mesh whose connectivity references a nonexistent point.  No
  production change was needed for that review concern.

### Final focused GREEN

```text
test_convergence.py: Ran 7 tests in 0.001s — OK
test_experiment_*.py: Ran 21 tests in 1.426s — OK
FINAL_FOCUSED_EXIT_CODES=0,0
```

### Final canonical regression

```text
python -m unittest discover -s notes\07_photon_modes_waveguides_and_loss -p test_*.py -v
Ran 88 tests in 2.009s
OK
FINAL_CANONICAL_EXIT_CODE=0
```

`py_compile` also returned exit code 0 for all three production modules.

## Convergence gates and exact boundary evidence

`evaluate_convergence` returns these named decisions in deterministic order.
Mesh and domain drift use the complex magnitude between the last two values;
the other aggregate values are worst-case maxima or the minimum overlap.

| Gate | Operator | Threshold | Exact-boundary result | One-float-below result |
| --- | --- | ---: | --- | --- |
| `mesh_neff_drift` | `<` | `0.001` | fail | `0.0009999999999999998`, pass |
| `domain_neff_drift` | `<` | `0.001` | fail | `0.0009999999999999998`, pass |
| `power_error` | `<` | `1e-6` | fail | `9.9999999999999974e-7`, pass |
| `eigenpair_residual` | `<` | `1e-8` | fail | `9.9999999999999986e-9`, pass |
| `tracked_overlap` | `>=` | `0.80` | pass | boundary remains pass |
| `probability_closure_error` | `<` | `0.001` | fail | `0.0009999999999999998`, pass |

The exact boundary command printed:

```text
BOUNDARY mesh_neff_drift value=0.001 operator=< threshold=0.001 passed=False
BOUNDARY domain_neff_drift value=0.001 operator=< threshold=0.001 passed=False
BOUNDARY power_error value=9.9999999999999995e-07 operator=< threshold=9.9999999999999995e-07 passed=False
BOUNDARY eigenpair_residual value=1e-08 operator=< threshold=1e-08 passed=False
BOUNDARY tracked_overlap value=0.80000000000000004 operator=>= threshold=0.80000000000000004 passed=True
BOUNDARY probability_closure_error value=0.001 operator=< threshold=0.001 passed=False
```

`require_all_gates` reported every failed boundary gate in one
`ConvergenceError`.  Separate test decisions also prove that the three 2A
driver-specific names (`gram_deviation`, `basis_residual`, and
`full_reduced_discrepancy`) are all retained in one aggregated failure.

## JSON schema, hashes, and complex round trips

The accepted JSON fixture reopens as UTF-8 and contains exactly:

```text
schema_version, experiment_id, status, generated_at_utc, command,
input_parameter_file_sha256, scientific_parameter_sha256, versions, inputs,
modes, source, projections, sweeps, convergence, acceptance, limitations,
artifacts
```

The writer requires schema version `1`, UTC offset metadata, a nonempty command
line and dependency-version mapping, two 64-digit SHA-256 strings, finite JSON
numbers, and result status `accepted` or `test`.  Both staged publication and
direct inventory validation under the Notes 7 asset root require `accepted`.
Parameter-file status remains a separate nested input value.

Canonical hash evidence:

```text
planned       c3a05172aefbdf44b673820ebd6d4b8018c52182e7bbd14638e70cbcafccb6f9
implemented   c3a05172aefbdf44b673820ebd6d4b8018c52182e7bbd14638e70cbcafccb6f9
nested change 474c62bbd1021730c278b76cd9a7a54ece738a965d91685fc4ca0ccec362d439
```

Thus only the top-level mutable `status` is excluded.  Nested `status` and all
other members remain scientific hash inputs.  Complex scalar evidence was
`-1.25+3.5j -> {"real": -1.25, "imag": 3.5} -> -1.25+3.5j`.

The NPZ real-format test round-tripped a complex scalar, vector, and matrix.
For input names `scalar`, `vector`, and `matrix`, the reopened member set was
exactly:

```text
scalar_real, scalar_imag, vector_real, vector_imag, matrix_real, matrix_imag
```

Every pair retained its original shape and exact numeric values with
`allow_pickle=False`.  Empty/colliding names and non-finite arrays are
rejected.

## PNG metadata and plotting

Matplotlib is switched to `Agg` before importing pyplot.  Each of the five
plotters generated a real PNG, reopened it with Pillow, and verified nonzero
dimensions plus this exact metadata value:

```text
Description = Task 5 signed-field Δφ metadata
```

The mode plot retains signed real components and complex phase panels;
projection plots retain probability and phase.  Non-finite plot data, escaped
output paths, and nonreal probability/error metrics are rejected.

## Inventory validation cases

All validators operate on real files in controlled temporary directories
beneath Notes 7.  The covered invalid cases are:

- path outside Notes 7;
- a real Windows directory symlink or junction target;
- missing required name;
- zero-byte required file;
- malformed JSON bytes;
- wrong/missing/extra JSON schema members, non-accepted/non-test status,
  non-UTC timestamp, malformed SHA, empty versions, and non-finite JSON;
- malformed NPZ bytes, non-finite source arrays, unsafe colliding suffixes,
  incomplete/non-numeric real/imaginary pairs;
- malformed PNG bytes and missing/nonempty-description requirements;
- malformed MSH bytes and out-of-range connectivity in a real Gmsh file;
- unexpected material artifacts and unsupported required names.

Valid JSON, paired NPZ, Pillow PNG, and Gmsh MSH artifacts all reopen.  A
non-artifact `README.md` may coexist with the exact material inventory, which
is required by the existing planned asset directories.

## Publication failure and SHA preservation

The deliberate acceptance-gate failure produced these before/after SHA-256
values:

```text
accepted.json 11f17accb3ed2d630e6685dae6faed5722a87a926cac79c23b15bab1c3a9a829
fields.npz    bb15a3c91e0aa6c41a364bc9ad024a68d4f47d210729b72c58542f37d70f5cdd
figure.png    1ea0733a735895204afcea2ad724cfc8a3138cdf68fb7023b3060fed5c576ffb
mesh.msh      a6ad09e6ee73280e75be78e012ee7eb194bec90cc212ce9877a661f6e8b05795
```

Every before hash equalled its after hash, the restored inventory reopened,
and `INTERNAL_LEFTOVERS []` was printed.  A separate injected failure on the
second promotion restored the entire prior set byte-for-byte.  A further
fault-injection test failed one backup restoration: all remaining restores
were still attempted, the primary error remained primary, and the one
unrestored original was retained in the named backup directory rather than
deleted.  The analogous injected path/reparse-validation failure produced the
same safe recovery behavior.

## Cleanup and path-safety evidence

- `tempfile.mkdtemp(dir=target, prefix='.staging-')` and a unique
  `.backup-` directory keep every rename on the target volume.
- Raw path ancestors, target entries, staging entries, and backup entries are
  checked for symlinks, junctions, and the generic Windows reparse attribute
  before use.
- Containment ultimately passes through
  `experiments.common.paths.require_within_notes`.
- Cleanup validates the exact internal directory parent and prefix, enumerates
  every entry, rejects reparse points and nested directories, unlinks only the
  enumerated regular files, and removes only the now-empty internal directory.
  There is no globbed or recursive production deletion.
- A post-test scan found
  `TASK5_TEMP_OR_INTERNAL_DIRECTORY_COUNT=0`.
- Each planned 1B/1C/1D/2A asset directory still contains exactly one file,
  `README.md`.

## Protected-file evidence

Task 5 did not edit any protected root/1A file.  An intermediate check during
Task 5 showed all four hashes matching the Task 1 record.  A final check then
found that shared root `notes.md` had changed concurrently, outside the Task 5
file set.  Per coordinator instruction, that user/external work was preserved
exactly and was not restored or edited.  Consequently Task 5 cannot claim a
stable pre/post preservation hash for `notes.md`.

Current concurrent `notes.md` state:

```text
SHA-256        55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
last write UTC 2026-08-16T21:16:56.6985386Z
length         19489 bytes
```

The other three protected files still exactly match the Task 1 record:

```text
notes_experiment.md   AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json       C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

## Self-review and concerns

Mutation review confirmed that wrong strict operators/thresholds, real-only
`n_eff` drift, first-only gate reporting, status-insensitive nested hashes,
complex-array loss, missing PNG descriptions, permissive format handling,
and partial promotion without restoration each have a behavioral test that
fails under the corresponding mutation.

An independent read-only review found no Critical issue.  Its status,
restoration-error, and complex-plot findings were reproduced with RED tests
and fixed.  Its connectivity concern was checked with a real malformed Gmsh
file and found to be rejected by meshio; the characterization is retained.
A second read-only review identified the direct-inventory and path-validation
variants described above; both were reproduced RED and fixed.  The final
re-review verdict was `Approve`, with no new Critical or Important issue.

No Task 5 code/test blocker remains.  The concurrent root `notes.md` hash
change above requires ownership/reconciliation by its external editor or the
coordinator; Task 5 deliberately preserved it.  Separately, if the operating
system itself refuses one
backup restore, it is impossible to claim an automatically complete rollback;
the implementation therefore attempts all remaining restores, preserves the
unrestored original in the validated backup directory, annotates the primary
exception with its exact recovery path, and never deletes that recovery copy.

## Controller Fix Round 1

### Findings fixed and files changed

The controller's two blocking findings were reproduced with behavioral tests
before production changes:

- result-schema validation now requires
  `type(schema_version) is int` and the value exactly `1`, so Python's equality
  aliases `true` and `1.0` cannot pass as schema version 1;
- publication rollback now makes a bounded second pass over only the backup
  entries whose first restoration attempt failed.  Each pass continues through
  every pending name, performs the same validation/reparse checks, and uses the
  same existing atomic `os.replace` primitive.  A permanently failing entry is
  attempted exactly twice, reported with both attempt numbers, and retained in
  its validated backup directory.

Files changed in this round:

```text
experiments/common/experiment_artifacts.py
experiments/common/test_experiment_artifacts.py
experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-5-report.md
```

The deferred plotting minor was not changed.

### Covering tests

```text
ArtifactSerializationTest.test_schema_version_requires_exact_integer_one
ArtifactSerializationTest.test_results_json_schema_and_special_types
ArtifactInventoryAndPublicationTest.test_rollback_retries_transient_restore_and_restores_every_existing_byte
ArtifactInventoryAndPublicationTest.test_rollback_bounds_permanent_restore_retry_and_preserves_backup
ArtifactInventoryAndPublicationTest.test_rollback_contains_reparse_validation_failure_and_continues_recovery
```

### Witnessed RED

Strict schema-type RED command:

```powershell
& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest experiments.common.test_experiment_artifacts.ArtifactSerializationTest.test_schema_version_requires_exact_integer_one -v
```

Witnessed output:

```text
test_schema_version_requires_exact_integer_one ...
  (schema_version=True) ... FAIL
  (schema_version=1.0) ... FAIL
AssertionError: ValueError not raised
Ran 1 test
FAILED (failures=2)
CONTROLLER_FIX1_SCHEMA_RED_EXIT_CODE=1
```

Rollback RED command:

```powershell
& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_retries_transient_restore_and_restores_every_existing_byte experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_bounds_permanent_restore_retry_and_preserves_backup experiments.common.test_experiment_artifacts.ArtifactInventoryAndPublicationTest.test_rollback_contains_reparse_validation_failure_and_continues_recovery -v
```

Witnessed output before the retry implementation:

```text
test_rollback_retries_transient_restore_and_restores_every_existing_byte ... FAIL
test_rollback_bounds_permanent_restore_retry_and_preserves_backup ... FAIL
test_rollback_contains_reparse_validation_failure_and_continues_recovery ... FAIL
transient restore failure must be retried before returning
AssertionError: 1 != 2
transient path-validation failure must be retried before returning
Ran 3 tests in 0.097s
FAILED (failures=3)
CONTROLLER_FIX1_ROLLBACK_RED_EXIT_CODE=1
```

### Witnessed GREEN and restoration evidence

The strict-type GREEN reran the new boundary test together with the existing
valid version-1 schema round trip:

```text
Ran 2 tests in 0.005s
OK
CONTROLLER_FIX1_SCHEMA_GREEN_EXIT_CODE=0
```

The focused rollback GREEN used the same three-test command as RED:

```text
Ran 3 tests in 0.099s
OK
CONTROLLER_FIX1_ROLLBACK_GREEN_EXIT_CODE=0
```

The transient restore regression injects one failed mesh-backup replacement,
then requires all four accepted target files to exist, requires the complete
before/after SHA-256 mapping to be equal, reopens and validates the accepted
inventory, and requires no `.staging-` or `.backup-` residue.  The analogous
one-shot path/reparse-validation failure has the same full-SHA and reopen
requirements.  Both retain the first failure in the primary exception's
recovery notes.

The permanent-failure regression injects every mesh restore failure and proves
the attempt counter is exactly two.  It requires every other target SHA-256 to
equal its prior value, the original mesh SHA-256 to match in the sole retained
backup directory, no staging directory to remain, and both the permanent
failure and exact recovery path to appear in the primary exception notes.

Focused real-artifact suite command:

```powershell
& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_experiment_artifacts.py' -v
```

```text
Ran 20 tests in 0.407s
OK
CONTROLLER_FIX1_ARTIFACT_FOCUSED_EXIT_CODE=0
```

Full Notes 7 discovery command:

```powershell
& '.\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py' -v
```

```text
Ran 90 tests in 2.090s
OK
CONTROLLER_FIX1_FULL_EXIT_CODE=0
```

### Round 1 self-review and safety

The second pass is deliberately finite and does not restart successful
restores.  Removing the second pass reproduces all three rollback failures;
making it unbounded is caught by the permanent-failure test's exact attempt
count.  Per-item exception containment means one failure cannot prevent later
pending entries from being tried.  No cleanup target, traversal rule, reparse
check, or deletion primitive changed, and no broader cleanup was introduced.

The shared root `notes.md` was not edited in this round.  Its concurrently
owned state was preserved for the final hash/timestamp check below.

Final post-round verification, after the report update, was also green:

```text
artifact focused: Ran 20 tests in 0.375s; OK
full Notes 7:     Ran 90 tests in 2.038s; OK
py_compile:       exit code 0
internal dirs:    TASK5_TEMP_OR_INTERNAL_DIRECTORY_COUNT=0
```

The final protected-file check preserved the concurrent root-notes state
exactly and reconfirmed the other protected hashes:

```text
notes.md               55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes.md length        19489 bytes
notes.md last write    2026-08-16T21:16:56.6985386Z
notes_experiment.md    AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json        C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```
