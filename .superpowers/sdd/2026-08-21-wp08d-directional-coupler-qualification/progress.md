# SDD ledger — plan: docs/superpowers/plans/2026-08-21-wp08d-directional-coupler-qualification.md

## Preflight scan

| Tasks | Producer / consumer contract | Finding |
|---|---|---|
| 1 (self) | Case JSON, candidate generator, audit, focused RED/GREEN, commit | Consistent; static parent values and derived-factor behavior agree. |
| 2 (self) | Two-guide reference, explicit port metrics, right-only qualification, left diagnostics | Consistent; passive-reference ratio must use the existing `0.02` power tolerance. |
| 3 (self) | Exact 15-point Round 1, one combined Round 2, invocation cap, finalist | Consistent; physical failures are never retries and infrastructure retries count toward 25. |
| 4 (self) | Immutable stages, official convergence, OFAT sensitivity, CLI | Consistent; reuses qualified lineage helpers and keeps stages fail-closed. |
| 5 (self) | Execute only the two screening rounds from a clean producer | Consistent; permanent writes are explicitly authorized by the user and append-only. |
| 6 (self) | Convergence and sensitivity only when prior gates pass | Consistent; no fallback candidate or return to screening is allowed. |
| 7 (self) | Independent assembly, tracked report, focused final verification | Consistent; assembler recomputes gates rather than trusting upstream booleans. |
| 1 → 3 | `candidate_case`, `coupler_geometry_audit`, canonical parent | Interfaces and exact factors agree. |
| 1 → 4 | Shared runner module and frozen candidate reconstruction | Task 4 extends, rather than replaces, Task 1 interfaces. |
| 1 → 5 | Case/runner consumed by preflight and screening execution | Fixed cell and port positions remain unchanged during execution. |
| 2 → 3 | `physical_port_fluxes`, right output ledgers, left diagnostics | Task 3 gates exactly the required physical/right subsets. |
| 2 → 4 | Four-port metrics consumed by convergence/sensitivity | Sensitivity excludes left modal diagnostics but includes left signed flux. |
| 2 → 7 | Raw backend metrics consumed by independent assembler | Report contract preserves raw unclipped values. |
| 3 → 4 | Runner, artifacts source list, finalist record | Task 4 consumes the unique selected fingerprint and verified stage summaries. |
| 3 → 5 | Two round CLI and bounded schedules | Execution commands match the CLI stage names specified later. |
| 3 → 7 | Screening summaries and `artifacts.py` | Task 7 extends source coverage and independently validates both rounds. |
| 4 → 5 | Preflight/screen stage publication helpers | Task 5 performs no code edits unless a defect is reproduced test-first. |
| 4 → 6 | Convergence/sensitivity CLI and lineage | Task 6 consumes exact R18 parent identity and no other candidate. |
| 4 → 7 | Convergence/sensitivity summaries | Required/not-run combinations are fully specified. |
| 5 → 6 | Frozen finalist or screening rejection | Exactly one conditional branch; both outcomes are represented. |
| 5 → 7 | Permanent Round 1/Round 2 evidence | Assembler validates invocation count, factors, and selection. |
| 6 → 7 | Permanent convergence/sensitivity evidence | Assembler validates three grids, drift, six variants, or honest skips. |

Preflight result: no task contradiction requires a ruling before Task 1.

Task 1: review at `91ef668` — spec/quality needs fixes.
Task 1: minor (deferred): remove unused `_path()` helper in `scripts/run_wp08d_directional_coupler.py`.
Task 1: fix round 1/5 (3 addressed, 0 open; commit `c211438`).
Task 1: complete (commits `25b3162..c211438`, review clean).
Task 2: review at `b07e646` — spec/quality needs fixes.
Task 2: minor (deferred): validate passive-reference incident-flux denominator as finite and positive before division for cleaner diagnostics.
Task 2: fix round 1/5 (1 addressed, 0 open; commit `ce23fae`).
Task 2: complete (commits `c211438..ce23fae`, review clean).
Task 3: review at `cb76030` — spec/quality needs fixes (1 Critical, 4 Important).
Task 3: minor (deferred): broaden the Round 1 parent-invariance test beyond materials, source, and boundaries.
Task 3: fix round 1/5 re-review (2 addressed, 3 open; commit `fbe720f`; needs fixes).
Task 3: fix round 2/5 re-review (4 production findings addressed, 1 test-isolation finding open; commit `1552b12`; needs fixes).
Task 3: fix round 3/5 (1 addressed, 0 open; tests-only commit `5f634f2`).
Task 3: complete (commits `ce23fae..5f634f2`, review clean).
Task 4: review at `81857fc` — spec/quality needs fixes (3 Critical, 5 Important).
Task 4: minor (deferred): remove unused orchestration scaffolding after stage execution is fully wired.
Task 4: fix round 1/5 re-review (2 addressed, 6 open; commit `5a28c51`; needs fixes).
Task 4: fix round 2/5 re-review (2 addressed, 5 open; commit `f6d76be`; needs fixes).
Task 4: fix round 3/5 re-review (1 addressed, 4 open; commit `c3497bf`; full focused matrix 173 passed; needs fixes).
Task 4: fix round 4/5 re-review (1 addressed, 3 open plus 1 new truncation defect; commit `196d608`; focused matrix 174 passed; needs fixes).
Task 4: fix round 5/5 re-review (all execution, bundle identity, convergence-count, and recursive-lineage findings addressed; one Important stage-manifest symlink check remains; commit `6dacf5f`; focused matrix 195 passed; needs fixes).
Task 4: fix budget exhausted. Ruling required to authorize one exceptional tests-first closure patch rejecting a symlinked stage `campaign-manifest.json` and adding its regression test.
Task 4: user authorized one exceptional fix round 6/6, limited to the stage-level `campaign-manifest.json` symlink regression and pre-read rejection; stop on any additional issue.
Task 4: exceptional fix round 6/6 (1 addressed, 0 open; commit `b24bde3`; scoped re-review approved).
Task 4: complete (commits `5f634f2..b24bde3`, review clean; fresh affected suite 9 passed, 22 deselected).
Task 5: physical campaign at source `b24bde3` produced verified preflight and 15/15 Round 1 records, then zero-call `not_run_no_valid_broad_bracket`; commit `acbca8f` records the blocked evidence.
Task 5: review approved as an honest blocked campaign, not a physical rejection. Native Meep exposes scalar permittivity through `epsilon_diag`, while the audit interpreted numeric FakeMeep `.epsilon`; all 15 reference audits therefore failed uniformly.
Ruling: preserve the entire blocked campaign unchanged and repair only native-Meep isotropic material introspection test-first, then rerun the identical bounded campaign under `maxwell-results/wp08d-directional-coupler/recovery-native-epsilon-v2` — the spec requires complete modal/reference evidence, and the existing evidence cannot support either qualification or physical rejection — cost if wrong: one additional exact 15-point R10 screen, with all original evidence retained.
Native-Meep material fix: review at `4d0554d` needs fixes (1 Important: static magnetic media not rejected; Minor fail-closed/test coverage gaps).
Native-Meep material fix: fix round 1/5 addressed all findings; commits `1ffd5a9` and `e35adde`; scoped re-review approved.
Recovery campaign v2 at source `e35adde`: preflight and exact 15-call Round 1 sealed; report commit `9215741`; no Round 2 artifact/call. Review approved the stop as an honest implementation block.
Ruling: `select_crossing_basin` must use a basin-specific audit that relaxes only individual output imbalance while retaining every other gate; then rerun the identical Round 1 and bounded Round 2 under `recovery-basin-selector-v3` — the approved spec explicitly permits otherwise-valid imbalance-rejected neighboring endpoints to seed refinement — cost if wrong: another exact 15-point R10 screen, with v1/v2 evidence preserved.
Basin-selector fix: commit `14c160e` adds basin-specific eligibility and focused tests; independent review approved with no findings.
Campaign v3 at source `14c160e`: exact 15+19 screening calls selected fingerprint `07a4ce...dc170`; report commit `187aa8c`. Review verified all numerical screening evidence but found preflight `reference_audit: null` and missing permanent focused-test log/prior-evidence inventory artifacts; convergence remains blocked.
Ruling: preserve v3 and add a structural two-guide reference audit plus explicit focused-test-log/prior-inventory inputs to preflight publication, then rerun the exact bounded campaign in `recovery-complete-preflight-v4` — Task 5 requires fail-closed geometry/reference preflight and the spec explicitly lists focused-test logs as permanent evidence — cost if wrong: another source-pinned 15+19 R10 campaign, with all earlier evidence retained.
Complete-preflight fix: review at `db116a3` needs fixes because the Task 5 brief/plan command omits required evidence arguments and the focused-test log lacks fail-closed content/source validation.
Complete-preflight fix round 1: commit `c568c14`; command workflow addressed, but re-review found arbitrary pytest-summary text and caller-selected prior-root inventory bypasses.
Complete-preflight fix round 2: commit `29cbb73`; self-executing exact test capture and authoritative eight-root inventory close all review findings; scoped re-review approved.
Campaign v4 at source `29cbb73`: evidence preparation captured 266 passing tests but stopped before preflight because native Meep appended its canonical elapsed-time atexit footer after the pytest summary; only the raw log was written. Report commit `22f8c38`; reviewer approved the fail-closed stop.
Ruling: preserve v4 input evidence unchanged, allow exactly one canonical finite nonnegative Meep elapsed-time footer after an otherwise terminal valid pytest summary, reject all other suffixes, and retry under `recovery-complete-preflight-v5` — the real pinned environment deterministically emits this footer — cost if wrong: another captured producer matrix, with zero physical solves until accepted.
Canonical-footer fix at `ac8a0a5` needs one scoped correction: the retained native log uses exactly one blank separator between summary and footer; parser/report assumed immediate adjacency and would still reject v5.
Complete-preflight parser round 4: commit `b1e7fd0`; exact retained separator accepted; scoped review approved.
Campaign v5 at producer `b1e7fd0`: complete structured preflight, 15-call Round 1 and 19-call Round 2; report commit `c6c0f96`; unique finalist `5987986e...a590df` at gap `0.4`, length `8.5`, transition `14.0`; independent Task 5 review approved with no findings.
Ruling: execute Task 6 with the authorized worktree temporarily detached at clean v5 producer `b1e7fd0`, because immutable predecessor summaries bind that exact commit; restore branch `feature/wp-08d-directional-coupler` afterward before adding the report — using report-only head `c6c0f96` would correctly fail source identity — cost if wrong: temporary worktree state change only; all commits and permanent evidence remain intact.
Task 6 attempt 1: zero-call import failure because the CLI used system Python lacking Pydantic v2; report commit `ad93d35`. Ruling: retry the same unstarted stage with the pinned Maxwell-device interpreter; this is an infrastructure invocation correction and consumes no physical solve/retry budget.
Task 6 attempt 2: numerical convergence sealed but review found R14/R18 executed after the shared worktree restored to report commit `66ace1f`, while histories claimed detached `b1e7fd0`; permanent v5 convergence is retained as invalid-lineage evidence and sensitivity remains zero-call not-run.
Ruling: rerun the identical bounded campaign and convergence under `recovery-lineage-v6` from a dedicated temporary detached worktree pinned at `b1e7fd0`, never switching/removing it until every child process exits and all histories revalidate; this is the only way to produce truthful clean-commit lineage without overwriting v5 — cost if wrong: repeated exact 15+19+3 solves, no geometry/gate change.
Task 6 fix round 1/5: `recovery-lineage-v6` complete with 37 physical solves and truthful detached `b1e7fd0` lineage; report commit `56a78a7`; convergence rejects only R14/R18 imbalance, sensitivity zero-call not-run; scoped re-review approved with no findings.
Task 6: complete.
Task 7 review at `a18b455`: numerical v6 rejection accurate, but assembler needs fixes (2 Critical lineage/run-validity gaps; 5 Important modal/screening/rejection/preflight gaps).
Task 7 fix round 1/5 at `74e8e8d`: re-review found 2 Critical and 4 Important independent-authentication gaps; NEEDS FIXES.
Task 7 fix round 2/5: all six re-review findings addressed test-first; scoped report suite 79 passed; exact ten-file matrix 358 passed in 809.81s; unchanged v6 remains rejected only for R14/R18 imbalance; ready for re-review.
Task 7 fix round 3/5: preserved RED set is green (33 focused plus 7 corrected legacy fixtures); full canonical geometry/reference, literal v6 execution operands, evanescent semantics, meaningful artifacts/completion, exact audits/classifications, and unexpected-entry rejection implemented; unchanged v6 remains rejected only for R14/R18 imbalance; single authorized exact ten-file matrix passed 391 tests in 1235.15s; ready for re-review.
