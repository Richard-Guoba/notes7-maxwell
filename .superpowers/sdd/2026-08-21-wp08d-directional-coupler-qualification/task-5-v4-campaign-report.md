# WP-08D Task 5 complete-preflight-v4 campaign report

## Outcome

The v4 campaign stopped at the mandatory preflight-evidence boundary.  No
preflight stage, Round 1 call, Round 2 call, convergence run, sensitivity run,
geometry alteration, retry, alternate geometry, or 3D run was made.

The one permitted `prepare-preflight-evidence` execution captured a successful
nine-file test matrix, but it did not publish the complete three-file evidence
package required before preflight.  Therefore no accepted geometry audit,
structural-reference audit, stage manifest, candidate selection, or finalist
exists for this campaign.  This is an infrastructure/publication defect, not a
physical screening rejection and not a frozen finalist.

## Producer and exact preparation command

- Worktree: `/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler`
- Clean producer commit: `29cbb73e4ac2e36f8259d173e1399a440d66fff5`
- Solver-source digest: `d226659b039d84fceaa0a78460b67654245301cc1dc893852ea8ce2cd4e70a3b`
- Pinned interpreter:
  `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python`
- Output root (absent both before and after preparation):
  `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v4`
- Evidence-input root (absent before preparation):
  `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v4-inputs`

The sole preparation process used the authoritative self-executing command:

```text
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py prepare-preflight-evidence \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v4 \
  --evidence-output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v4-inputs
```

The process launched the prescribed nine test files itself.  Its durable raw
capture has the complete terminal result:

```text
266 passed in 811.43s (0:13:31)
```

The raw capture is 383 bytes with SHA-256
`33db85b48a74c9ee6b833abe68bb653a9c8b1b2e8860bf942c3955f309648002`.

## Fail-closed stop condition

After the preparation process ended, the evidence-input directory contained
only `focused-tests.raw.log`.  It did not contain either required companion
artifact:

- `focused-test-record.json`
- `prior-evidence-inventory.json`

The v4 output root remained absent.  Consequently preflight could not receive
its three explicit evidence inputs and no preflight manifest could cover them.
The required non-null accepted geometry audit and structural reference audit
were not run or accepted.  Per Task 5, execution stopped here; neither
`preflight` nor either screening subcommand was invoked.

## Stage and selection audit

| Stage | Classification | Solver calls | Audit / manifest state |
| --- | --- | ---: | --- |
| evidence preparation | incomplete publication | 0 | raw test log only; required test record and prior inventory absent |
| preflight | not run | 0 | no output root, geometry audit, reference audit, summary, or manifest |
| screen-round1 | not run | 0 | no factor records or manifest |
| screen-round2 | not run | 0 | no basin decision, factors, or manifest |

There is no candidate fingerprint, no legal bracket determination, and no
finalist metric or fingerprint.  No physical failure was retried.

## Independent invariance rehash

I independently re-enumerated the fixed authoritative prior-root layout after
the stop, hashing every regular file and recomputing the canonical aggregate.
All eight roots remained present with 668 files in total and aggregate
SHA-256 `9d0110472ef49e80c0948cc9d92cc9462e8b2327c0df79a354e23a08d99500cd`.

| Prior root | Files |
| --- | ---: |
| original-captured | 15 |
| original-executions | 19 |
| original-preflight | 2 |
| original-results | 120 |
| original-round1 | 2 |
| original-round2 | 2 |
| recovery-v2 | 157 |
| recovery-v3 | 351 |

The producer was still clean at `29cbb73e4ac2e36f8259d173e1399a440d66fff5`
after the stop, and `git diff --check` remained clean.  No existing v1, v2, or
v3 numerical evidence was modified.
