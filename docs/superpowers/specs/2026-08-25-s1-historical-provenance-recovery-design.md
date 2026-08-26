# S1 Historical Provenance Recovery Design

**Date:** 2026-08-25
**Status:** Approved
**Scope:** Progressive S1 cross-section campaign provenance and zero-solver recovery

## Context

The active S1 campaign was materialized and its anchor attempts were executed by
campaign code commit `c30b8dc9e560776220dcae15aee65e5f9b783d6c`.
Three anchor bundles were accepted. The fourth anchor attempt was interrupted,
has an immutable terminal finish, and cannot be retried under the preregistered
rules. The intended next path is therefore anchor analysis, early-terminal
complete analysis, finalization, and verification. None of those steps should
start an eigensolve.

A first analysis attempt exposed a manifest parser mismatch. That defect was
fixed in commits `9861f1c5d57ff54ac7bbec4c430ca26e730b9acb` and
`9f5fa1365756fdaef54b41d8e36ccd7adc5b7920`, with the S1 campaign, analysis,
and contract test suites passing. The next analysis attempt then failed before
publication with:

```text
campaign identity DAG invalid:
manifest-identity:campaign-code:scripts/progressive_s1_analysis.py;
manifest-identity:campaign-code:scripts/run_progressive_s1_cross_sections.py
```

No analysis was published and no solver was launched.

The failure is architectural. A repository `SourceRef` records a Git commit,
repository-relative path, byte count, and SHA-256 digest, but its validator
currently reopens that path in the mutable working tree. Consequently, a valid
historical campaign becomes invalid whenever the branch advances. Analysis
validation repeats the same error and additionally requires the recorded
analysis commit to equal the current HEAD. This conflates two different
questions:

1. Were these recorded source bytes present at the recorded historical commit?
2. Is the code executing a state-changing command exactly the code authorized
   for that command?

The design separates those questions.

## Goals

- Authenticate repository `SourceRef` records against Git objects at their
  recorded commits, independently of the current checkout.
- Preserve a strict live-code gate for every command that can authorize,
  reserve, execute, recover, retry, or terminate campaign work.
- Allow analysis and reporting code to advance without rewriting or copying
  the existing campaign, ledger, preflight, attempts, or accepted bundles.
- Keep analysis and report artifacts bound to the exact code that created them.
- Recover the current campaign through analysis, finalization, and verification
  without invoking the eigensolver.
- Fail closed on malformed paths, missing commits, non-blob tree entries,
  dirty runtime files, and byte or digest mismatches.

## Non-goals

- Changing the campaign ID, campaign budget, invocation plan, or authority
  rules.
- Retrying the interrupted anchor attempt.
- Editing any immutable campaign artifact already published.
- Relaxing bundle validation, numerical qualification gates, or early-terminal
  decision rules.
- Adding a compatibility escape hatch, command-line override, or manual
  provenance waiver.
- Making arbitrary external repositories trusted source bases.

## Chosen architecture

### 1. Historical repository authentication

Introduce an explicit historical repository authentication path for
`implementation-worktree` and `project-root` `SourceRef` records.

For each reference, the validator will:

1. Validate the closed schema, base role, 40-character lowercase commit ID,
   and safe relative path before invoking Git.
2. Confirm that the configured base is a Git working tree for the expected
   repository and that the recorded commit exists as a commit object there.
3. Resolve the exact path in that commit's tree without consulting the current
   filesystem contents.
4. Require one ordinary blob entry. Symlinks, submodules, directories, missing
   paths, ambiguous entries, and unexpected tree modes are rejected.
5. Read the resolved blob by object ID and compare its byte count and SHA-256
   digest with the `SourceRef`.

The implementation must use argument-vector subprocess calls and resolve the
tree entry to a blob object ID before reading it. It must not construct a shell
command or trust a user-controlled `commit:path` revision expression.

`results-root` references retain their existing filesystem semantics because
their immutable evidence is outside Git: the fixed results root, safe absolute
path, regular-file checks, byte count, and digest are all still required.

Existing manifest schemas and stored `SourceRef` records do not change.

### 2. Safe creation of repository SourceRefs

Historical validation must not allow dirty working-tree bytes to be described
as though they came from a clean commit. When creating a repository
`SourceRef`, the producer will:

- perform the current lexical, containment, symlink, and regular-file checks;
- read the selected blob from the supplied commit using the same historical
  Git-object path;
- require the checked filesystem bytes to equal those blob bytes; and
- only then record the commit, path, byte count, and digest.

This keeps analysis and report inventories honest even if unrelated files in
the worktree are dirty. Runtime inventory members themselves may not be dirty.

### 3. Live campaign-runtime gate

Add one shared gate for commands that can alter campaign control state or
solver evidence. Given a validated campaign manifest, the gate requires:

- current implementation HEAD equals `campaign_code_commit`;
- every fixed runtime path is present, regular, and free of symlink traversal;
- the current runtime inventory exactly equals the frozen
  `campaign_code_inventory`; and
- the relevant runtime paths have no staged, unstaged, or untracked changes.

The gate runs while holding the campaign lock and before the first externally
visible write, claim reservation, staging mutation, or child-process spawn.
It applies to:

- `preflight` (through its existing lineage audit, refactored to share the same
  primitive where practical),
- `authorize`,
- `terminate`,
- `run-next`,
- `retry`, and
- `recover`.

`materialize` has no pre-existing campaign manifest. Its repository
`SourceRef` creation checks and current lineage construction provide its
equivalent creation-time gate.

This means the present campaign remains permanently tied to commit `c30b8dc`
for any further solver or ledger-control operation. Advancing the branch does
not silently grant newer code authority to mutate it.

### 4. Derived-artifact execution identities

`analyse` and `finalize` are derived-artifact operations. They validate all
parent repository references historically and record the runtime inventory at
the commit that creates the new child artifact:

- `analyse` records `analysis_code_inventory` at its current clean HEAD;
- `finalize` records `report_code_inventory` at its current clean HEAD.

Creating either inventory uses the safe repository `SourceRef` construction
described above. Validation requires the exact fixed runtime path set, a single
consistent commit for the set, the correct base role, and successful historical
blob authentication. It does **not** require that historical commit to equal
the validator's current HEAD.

This lets an analysis remain valid after reporting code advances, and lets the
original campaign remain valid after analysis code advances. Parent-child IDs
and inventories continue to bind every derived artifact to exact bytes.

`verify` is read-only and publishes no new artifact in the existing contract.
It historically authenticates campaign and analysis evidence, then requires
its current clean runtime inventory to equal the report's recorded
`report_code_inventory` before independently recomputing the report. Thus the
verification execution is reproducibly tied to the report implementation
without adding an untracked verifier identity or changing the report schema.

### 5. Validation API boundary

Separate the existing overloaded helper into conceptually distinct operations:

- filesystem authentication for `results-root` evidence;
- Git-object authentication for historical repository evidence; and
- current-runtime comparison for live command authority.

Callers that only need an authentication side effect must not depend on a
current filesystem `Path` for historical repository records. Callers that need
to open a results artifact continue to receive its checked filesystem path.
This boundary prevents a future caller from accidentally reintroducing
current-checkout semantics into historical validation.

## Command policy

| Command | Historical parent validation | Current execution identity | Solver/ledger authority |
|---|---|---|---|
| `materialize` | Inputs as applicable | New campaign inventory at clean HEAD | Creates authority boundary |
| `preflight` | Campaign and locked inputs | Must equal campaign code | May publish preflight only |
| `authorize` / `terminate` | Campaign and preflight | Must equal campaign code | May change campaign control state |
| `run-next` / `retry` / `recover` | All parents and evidence | Must equal campaign code | May write ledger or solver evidence |
| `analyse` | Campaign, ledger, bundles, parent analyses | Records clean analysis code | No solver authority |
| `finalize` | Campaign and complete analysis | Records clean report code | No solver authority |
| `verify` | Campaign, analyses, and report | Must equal report code | Read-only recomputation |

## Failure ordering and atomicity

- Historical source authentication occurs before semantic use of a referenced
  repository artifact.
- Live-runtime gates occur inside the campaign lock and before side effects.
- Analysis and report publication retain their quarantine, fsync, and
  no-replace rename behavior.
- A failed recovery attempt may emit an error to the caller but must not create
  an analysis directory, report directory, authority record, claim, spawn,
  finish, bundle, or solver process.
- Existing content-addressed IDs and canonical JSON rules remain unchanged.

## Test strategy

Tests will be written before implementation changes and will use temporary Git
repositories or the existing controlled repository fixture. No test will run a
real eigensolve.

### Historical SourceRef tests

- A repository reference created at commit A remains valid after the worktree
  advances cleanly to commit B.
- Validation reads commit A's blob, not commit B's filesystem bytes.
- Creation rejects a dirty current file when its bytes differ from the supplied
  commit's blob.
- Validation rejects a missing commit, missing path, traversal path, wrong
  repository, symlink entry, submodule entry, directory entry, wrong size, and
  wrong digest.
- `results-root` validation retains its current fixed-root and filesystem
  behavior.

### Live-gate tests

- Each state-changing command rejects a later HEAD before its first write or
  process-spawn boundary.
- Each command rejects staged, unstaged, and untracked changes affecting a
  runtime inventory path.
- Exact campaign code continues to pass the gate.
- `recover` is covered even though it does not start a process, because it can
  append immutable ledger evidence and publish staged output.

### Derived-artifact tests

- `analyse` accepts a campaign created by an older commit and records its own
  newer clean commit.
- An existing analysis remains valid after current HEAD advances again.
- `finalize` accepts that historical analysis and records its own clean report
  commit.
- `verify` accepts historical campaign and analysis inventories when current
  runtime equals the report inventory, and rejects a different or dirty
  runtime before recomputation.
- Exact inventory membership, role, consistent-commit, hash, and path failures
  remain fail-closed.
- The anchor-terminal flow with three accepted bundles and one interrupted
  anchor produces anchor and complete analyses without invoking `Popen` or the
  eigensolver.

### Regression suites

Run the focused new tests first, then the complete S1 campaign, S1 analysis,
and S1 contract suites. Retain a solver-spawn sentinel around the recovery-flow
tests.

## Recovery procedure for the active campaign

After implementation, review, and full zero-solver verification:

1. Confirm the implementation worktree is clean at the reviewed repair commit.
2. Re-run `analyse --scope anchor` against the existing campaign and accepted
   preflight. Do not create or copy a replacement campaign.
3. Validate the published anchor decision. The interrupted fourth anchor must
   keep main execution disabled under the immutable early-terminal rule.
4. Run `analyse --scope complete` with the anchor analysis as its explicit
   parent.
5. Run `finalize` from that complete analysis.
6. Run `verify` at the exact report-code commit and audit the terminal authority,
   decision, inventories, campaign cleanliness, and absence of new claims or
   solver launches.

If any step produces a different eligibility result, attempts to schedule an
eigensolve, or requires mutation of pre-existing evidence, stop rather than
adding an override.

## Compatibility and migration

The change is schema-preserving and requires no migration of existing campaign,
analysis, or report JSON. It changes only how repository-backed evidence is
authenticated and where current-code equality is enforced.

Existing records that truthfully match their recorded Git blobs remain valid.
Records that only matched a mutable checkout, or that name an absent/non-blob
Git object, correctly become invalid. The active S1 campaign is expected to
validate because its campaign runtime files are present in commit `c30b8dc` and
their stored hashes were created from those bytes.

## Risks and mitigations

- **Risk: historical validation accidentally trusts another repository.**
  Validate the base as the expected Git worktree and resolve both commit and
  tree entry inside that repository.
- **Risk: shell or revision-expression injection.** Use subprocess argument
  vectors, safe relative-path validation, `--` path separation where supported,
  and blob-object reads after tree resolution.
- **Risk: newer code mutates the old campaign.** Centralize and test the live
  gate at every state-changing command boundary.
- **Risk: dirty code is recorded under a clean commit.** Require current bytes
  to equal the supplied commit blob during `SourceRef` creation.
- **Risk: verification drifts from report generation.** Require the verifier's
  current clean runtime inventory to equal `report_code_inventory`.
- **Risk: recovery launches an eigensolve.** Use mocked spawn sentinels, inspect
  the ledger before and after, and execute only `analyse`, `finalize`, and
  `verify` in the recovery phase.

## Acceptance criteria

- The new tests fail on the current implementation for the intended provenance
  reasons and pass after the change.
- All complete S1 test suites pass without a real eigensolve.
- The original campaign validates under historical Git-object authentication.
- Every state-changing campaign command still rejects code newer than
  `campaign_code_commit`.
- The active campaign publishes anchor analysis, early-terminal complete
  analysis, authoritative report, and a successful independent verification.
- The campaign gains no fifth claim, no anchor retry, and no new solver process.
- All pre-existing campaign files retain their original bytes and hashes.
