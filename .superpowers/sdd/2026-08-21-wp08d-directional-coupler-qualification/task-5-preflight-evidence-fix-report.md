# WP-08D Task 5 preflight-evidence completeness fix report

## Outcome

The bounded preflight defect is fixed at implementation commit
`d95480c`.  WP-08D preflight now fails closed unless both the existing
geometry audit and a native-backend structural reference audit are present and
accepted.  It also requires, validates, retains, hashes, and manifests an
explicit focused-test log and prior-evidence inventory before any screening
stage can consume the preflight.

No geometry, gate, threshold, schedule, basin selection, finalist ordering,
physical solve path, or later-stage chain was changed.  No simulation or
permanent-result write was performed.

## Reproduced root cause

At clean base `187aa8cdab0ab5c41a8047304d9e9bcd1c1542fb`, a real preflight command
published `classification: preflight_ready` while its summary contained
`reference_audit: null`.  The corresponding immutable stage manifest covered
only `summary.json`; neither the focused producer-test output nor the retained
prior-evidence inventory existed in the stage root.

The source was the narrow preflight implementation: `_run_preflight_stage`
classified solely from `coupler_geometry_audit`, hard-coded the reference audit
to `None`, and accepted no evidence-file arguments.  The physical solve already
had the correct `_path_reference_structural_audit`, but there was no no-solve
entry point that constructed the actual reference/access objects and invoked
it.

## Implementation

- Added `path_reference_structural_audit(case, meep_module=...)` in the Meep
  backend.  It builds the native-Meep or FakeMeep path layout, measured ports,
  two-guide reference blocks, device access leads, and both cladding media,
  then invokes the same `_path_reference_structural_audit` used by a physical
  solve.  It never constructs a `Simulation` or calls a solve.
- The structural helper retains the complete material, cross-section, source
  plane, monitor plane, boundary, and cell audit.  Its `accepted` value is
  exactly the boolean `structural_equivalent` result.
- Passive-reference excitation is not invented during preflight.  The audit
  records `passive_reference_excitation_status: deferred_to_physical_solve`
  and serializes passive fluxes, ratios, and acceptance as `null`.
- `preflight` now requires `--focused-test-log FILE` and
  `--prior-evidence-inventory FILE`.  Inputs must be existing regular files
  with no symlink in the file or any existing path component.
- The inventory must be finite UTF-8 JSON with a nonempty `files` list.  Each
  entry requires a canonical relative POSIX path, an exact nonnegative integer
  byte count, and a lowercase 64-character SHA-256; duplicate/escaping paths
  and malformed optional aggregate hashes are rejected.
- Exact input bytes are copied as `focused-tests.log` and
  `prior-evidence-inventory.json` into the immutable preflight execution root
  before campaign-manifest assembly.  The preflight summary carries each
  artifact's relative path, byte count, and SHA-256, and the ordinary stage
  manifest independently covers both files.
- Preflight is ready only when the geometry mapping is non-null/accepted and
  the reference mapping is non-null with both `accepted` and
  `structural_equivalent` exactly true.  Missing or rejected audits publish a
  finite `preflight_rejected` summary and make zero solver calls.

## Test-first evidence

The initial backend RED contained two expected `AttributeError` failures
because `path_reference_structural_audit` did not exist.  The initial campaign
RED contained nine expected failures: argparse rejected the new arguments and
the campaign module lacked the audit helper.  Additional isolated RED cycles
proved that deferred passive flux/ratio fields were absent and that null
reference or geometry audits crashed instead of rejecting.

The focused GREEN set after implementation was:

```text
14 passed, 60 deselected in 8.94s
```

It covers real native Meep and FakeMeep constructors, an explicit guard against
simulation construction/solve calls, accepted/rejected/null audits, required
arguments, missing/non-file/symlink inputs, non-finite and malformed inventory,
exact byte retention, summary SHA/byte metadata, manifest inclusion/hashes, and
post-publication tamper rejection.

The strengthened native no-solve test was rerun after its final assertion:

```text
1 passed in 1.89s
```

Native Meep's MPI initialization is terminated by the filesystem/process
sandbox, so native-containing tests were run through the approved unsandboxed
test prefix.  They only instantiate geometry/material objects and do not run a
simulation.

## Prescribed compatibility matrix

The exact nine-file Task 5 matrix completed successfully with the pinned
Maxwell-device interpreter, explicit `PYTHONPATH`, `PYTHONDONTWRITEBYTECODE=1`,
an isolated `MPLCONFIGDIR`, and `-p no:cacheprovider`:

```text
238 passed in 797.12s (0:13:17)
```

The files were:

- `tests/maxwell_device/test_wp08d_case.py`
- `tests/maxwell_device/test_wp08d_four_port.py`
- `tests/maxwell_device/test_wp08d_screening.py`
- `tests/maxwell_device/test_wp08d_campaign.py`
- `tests/maxwell_device/test_wp08b_identity.py`
- `tests/maxwell_device/test_wp08b_campaign.py`
- `tests/maxwell_device/test_wp08c_campaign.py`
- `tests/maxwell_device/test_wp08_power_accounting.py`
- `tests/maxwell_device/test_artifacts.py`

`git diff --check` also exited zero before the implementation commit.  No
repository-wide pytest, campaign simulation, convergence run, sensitivity run,
or write below `maxwell-results` was performed.

## Review fix round 1 — operator workflow and source-bound test evidence

Review found that the first fix accepted arbitrary focused-log bytes and that
the authoritative Task 5 instructions still showed a preflight invocation
without the new evidence arguments.  The prior inventory also validated entry
shapes but did not bind a named root set to a recomputed aggregate.

The runner now exposes `prepare-preflight-evidence`.  Given one durable raw
pytest log, pytest's captured exit code, and one or more canonical
`NAME=PATH` prior roots, it creates a new three-file package:

- `focused-tests.raw.log`, copied byte-for-byte;
- `focused-test-record.json`, bound to the exact clean producer identity and
  identity SHA-256, the prescribed nine selected test files, the exact pinned
  command, exit code, parsed pass/fail/error counts, and raw-log bytes/hash;
- `prior-evidence-inventory.json`, containing the sorted named root set, every
  canonical relative file path with bytes/hash, and a recomputed aggregate
  over roots plus files.

Preparation rejects empty, arbitrary, non-UTF-8, failed, or errored pytest
logs before creating its destination.  Preflight independently revalidates the
structured record against the current clean producer and raw log, and
re-enumerates every named prior root to verify the exact file set, hashes, and
aggregate.  It retains and manifests the raw log, structured record, and
inventory.  A source, command, selected-file, outcome, byte count, hash, root,
file, or aggregate mismatch fails before native geometry audit or any solve.

Both authoritative operator sources now contain the same complete workflow:

- `docs/superpowers/plans/2026-08-21-wp08d-directional-coupler-qualification.md`;
- `.superpowers/sdd/2026-08-21-wp08d-directional-coupler-qualification/task-5-brief.md`.

They show the exact pinned nine-file command, durable `tee` capture,
`PIPESTATUS[0]` handling and mandatory stop on failure, canonical preparation
with the complete prior root set, and the preflight invocation with all three
explicit evidence arguments.

The isolated review RED produced 15 expected failures because the preparation
subcommand and structured-record argument did not exist.  Review GREEN and
focused regression evidence was:

```text
15 passed, 45 deselected in 3.25s
29 passed, 31 deselected in 6.48s
60 passed in 141.11s (0:02:21)
37 passed in 20.36s
31 passed, 66 deselected in 8.61s
```

The cases cover successful preparation, canonical root sorting and aggregate,
empty/arbitrary/non-UTF-8/failed preparation, successful three-artifact
preflight publication, mismatched source/files/command/outcome, tampered raw
logs, stale prior-root bytes, invalid aggregate, and existing backend/artifact
compatibility.  No simulation, permanent-result write, or repository-wide
pytest was performed.

## Review fix round 2 — self-executing tests and authoritative roots

Re-review identified two remaining trust-boundary bypasses. Preparation still
accepted caller-supplied log bytes and an exit code, while inventory validation
trusted whichever root set the inventory declared.

`prepare-preflight-evidence` now accepts only the exact v4 campaign output and
a new evidence-package directory. It executes the pinned nine-file pytest argv
itself through the current `sys.executable`, under an exact three-variable
environment, with combined stdout/stderr written directly to the package log
and flushed with `fsync`. Focused-test record schema v2 retains the actual
argv, exact environment, working directory, exit code, clean source identity,
selected files, parsed outcome, and raw-log bytes/hash. The round-2 parser
accepted only a complete final pytest summary line with a duration; exit zero,
at least one pass, and zero failures, errors, and warnings were mandatory.
Caller log, exit-code, and root arguments were removed. A subsequent real v4
preparation exposed one omitted valid form: Meep appended one empty separator
line and its canonical `Elapsed run time = 713.7601 s` atexit footer after
pytest's valid summary, so v4 correctly failed closed but could not publish
prepared evidence.

The fixed eight-root layout is now derived from the nearest complete campaign
root above the requested output. Both preparation and preflight require the
same exact named roots, recompute the live file inventory and aggregate, reject
omitted, extra, substituted, or stale inventory, and reject either the campaign
output or evidence-input directory when it overlaps any prior root. Preflight
also requires the three canonical evidence filenames in one input directory.

The plan and authoritative Task 5 brief now contain the same self-executing
preparation workflow, the exact internal nine-file argv/environment, the exact
v4 output, and the explicit three-input preflight invocation. There is no
external `tee`, `PIPESTATUS`, raw-log argument, exit-code argument, or root
selection.

The initial review RED was:

```text
19 failed, 7 passed, 47 deselected in 1.04s
```

After implementation, focused and affected-suite verification was:

```text
24 passed, 47 deselected in 0.65s
40 passed, 31 deselected in 7.07s
71 passed in 141.43s (0:02:21)
37 passed in 20.67s
```

An additional environment-bound RED/Green check failed once when the spawned
process inherited 65 unrelated variables, then passed after the runner switched
to the exact recorded environment (`1 passed in 0.47s`). The exact minimal
environment also ran all artifact tests successfully (`6 passed in 0.86s`).
The final combined campaign/backend/artifact verification passed all 108 tests
in 159.99 seconds. No simulation, permanent-result write, or repository-wide
pytest was performed during round-2 development verification. The later
authorized real v4 preparation wrote the durable v4 raw-log input before the
footer mismatch stopped preparation; that rejected v4 input is retained.

## Review fix round 3 — canonical Meep atexit footer

The retained real v4 raw log confirmed that pytest's valid terminal summary
was followed by exactly one empty separator line and one Meep atexit line:

```text
Elapsed run time = 713.7601 s
```

The round-3 parser accepted either the complete pytest summary as the final
line or that summary followed immediately by one canonical anchored Meep
footer whose decimal seconds were finite and nonnegative. It did not accept
the observed empty separator, so the real v4 form still failed closed. It did
not reverse-scan arbitrary earlier output.

Both authoritative Task 5 workflows now preserve the rejected
`recovery-complete-preflight-v4-inputs` raw evidence and use the new namespaces
`recovery-complete-preflight-v5-inputs` and
`recovery-complete-preflight-v5`. The eight prior roots, geometry, stage chain,
gates, schedules, and selection logic are unchanged.

The focused RED/Green and preflight verification was:

```text
1 failed, 14 passed, 64 deselected in 0.70s
15 passed, 64 deselected in 0.71s
48 passed, 31 deselected in 7.72s
```

No simulation, permanent-result write, full nine-file matrix, or repository-wide
pytest was performed for this round.

## Review fix round 4 — exact retained-v4 separator

Byte inspection of the retained v4 log established the exact terminal suffix:

```text
266 passed in 811.43s (0:13:31)

Elapsed run time = 713.7601 s
```

The preparation regression fixture now uses those exact terminal bytes. The
parser accepts the summary as final, the footer immediately after the summary,
or the footer after exactly one empty line as observed. Recognition remains
bounded to the last one, two, or three lines. Two or more empty lines,
whitespace on the separator, arbitrary intervening or trailing content,
multiple footers, and malformed footer values remain rejected; there is no
reverse scan.

The plan and authoritative Task 5 brief state the same corrected suffix
contract and continue to preserve v4 inputs while directing the next attempt
to the v5 namespaces. Inventory roots, geometry, stages, gates, schedules, and
selection were not changed.

Focused RED/Green and preflight verification was:

```text
2 failed, 17 passed, 64 deselected in 1.12s
19 passed, 64 deselected in 0.66s
49 passed, 34 deselected in 7.60s
```

No simulation, result write, full matrix, or repository-wide pytest was run.
