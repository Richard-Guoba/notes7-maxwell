# Task 5 report — physical R10 screening execution

## Producer and preflight

- Producer worktree: `/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler`
- Producer identity: clean detached commit `b24bde30865d99679d4d2e9b25e4d931c67b238f`.
- Source digest recorded in every stage: `f9c39bdb10b38d7da2039368fc9bb0b117124657321b727bc47c7dac08f37911`.
- Required focused test gate, run in the pinned Maxwell-device interpreter with `-p no:cacheprovider`: `196 passed in 796.24s (0:13:16)`.
- Preflight classification: `preflight_ready`; geometry audit accepted and no solver invocation was made.

## Immutable stage evidence

All listed manifests were independently rehashed against every file entry.

| Stage | Classification | R10 solver invocations | Evidence root | `summary.json` SHA-256 | `campaign-manifest.json` SHA-256 |
| --- | --- | ---: | --- | --- | --- |
| preflight | `preflight_ready` | 0 | `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/preflight/d03d003bd4570997bcff` | `00531a7d18632c92c321727e271afbf3ac62f9ee155c88cc552ae2c145d1a4bd` | `3980ba92954db1bcae29d4642825cd2ad299a518ba23845b11a801f9d8d1970b` |
| screen-round1 | `completed` | 15 | `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round1/e4d0304821344352d577` | `13e742745be787a3ca6d8b23405124230196ed8c5f31f2f47238972c9696ecde` | `d5435cb97ae2584126fe0064e7f83a5816c4d06eb8fb917f23f7582ee937b985` |
| screen-round2 | `not_run_no_valid_broad_bracket` | 0 | `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round2/8d1e94c93c509ace3cfe` | `6aa622f16332c4b34bb8ef1be36ebd152b36fee9dbf5f3c87befb7deb19e4fa6` | `52350cc60e9303b9b7445f08566e9cc26da34dee19e5f5115cc843c4b07e7058` |

The Round 1 manifest has exactly 15 completed factor keys and 15 records, covering only `(gap, coupling length, transition length)` = `0.2/0.4/0.6 um × 2/4/6/8/10 um × 12 um`. There were no failed invocations and no retries. The Round 2 summary has no records, no finalist, `finalist_selection.accepted == false`, and no physical solver invocation; it does not contain an out-of-design factor or a duplicated Round 1 solve.

Raw result bundles, solver logs, fields, ledgers, audits, and manifests are retained below `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/wp08d-directional-coupler/` and `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/captured-solver-output/`.

## Independent Round 1 recheck and decision

I independently read all 15 raw four-port flux sets, both right-output modal ledgers, each geometry/reference audit, and each candidate exclusion. Every geometry audit passed. Every right-output ledger had `search_complete`, `coverage_consistent`, and usable purity of `1.0`; all physical port values were finite and retained raw. Every record was nevertheless invalid because its native-solver `reference_equivalence_audit.accepted` was false.

The campaign-wide failure is not an honest physical device rejection:

- 15/15 records report both `actual_reference_geometry_complete == false` and `actual_device_access_geometry_complete == false`.
- 15/15 report null core and cladding epsilon values in both actual material contexts, hence `materials_equivalent == false` and `structural_equivalent == false`.
- The underlying implementation reads `block.material.epsilon` and `Medium.epsilon`; the native Meep objects used by these runs did not expose those attributes. The focused FakeMeep tests do expose them and therefore did not reproduce the native incompatibility.

Consequently there are zero valid broad points, even though the raw signed split errors at gap `0.4 um` change sign between length `8 um` (`+0.1195439250860536`) and `10 um` (`-0.10024690069018394`). Those endpoints are invalid and cannot define a legal basin. The required final-stage decision is therefore `not_run_no_valid_broad_bracket`.

## Finalist / rejection status

No finalist was frozen. No physical screening rejection is claimed: the all-record failure arises from an implementation/evidence-audit defect in the native runtime rather than a demonstrated device gate failure. Per task scope, I made no code edits, did not retry a physical record, did not run a combined refinement, and did not run convergence, sensitivity, any other topology, 3D simulation, dependency install, or repository-wide pytest.

## Concern for follow-up

The native-Meep material-introspection defect must be reproduced with a test against the actual object interface and repaired before a fresh, source-pinned screening campaign can establish a physical qualification or rejection. Existing permanent artifacts must remain immutable; no existing Round 1 record can be promoted after such a repair.
