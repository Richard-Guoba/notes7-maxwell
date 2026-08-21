# WP-08D Task 5 recovery native-epsilon-v2 campaign report

## Outcome

Physical execution stopped after a sealed, source-pinned Round 1 because an
implementation defect was found in the Round 1-to-Round 2 basin selector.
No Round 2, convergence, sensitivity, retry, alternate geometry, or 3D run
was performed.  This is neither a frozen finalist nor a physical rejection:
the completed broad screen contains a valid-by-spec sign-changing crossing
bracket, but the current selector would falsely classify it as absent.

## Producer and focused verification

- Worktree: `/home/guoba/projects/summer-research/.worktrees/wp08d-directional-coupler`
- Clean producer commit: `e35adde5deb3469b5ca3e58aad8afce5e7a2d398`.
- Recovery evidence root (new and absent before execution):
  `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-native-epsilon-v2`.
- Pinned interpreter:
  `/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python`.
- Required nine-file producer matrix, with `-p no:cacheprovider`: **212
  passed in 805.29s (13:25)**.  The files were `test_wp08d_case.py`,
  `test_wp08d_four_port.py`, `test_wp08d_screening.py`,
  `test_wp08d_campaign.py`, `test_wp08b_identity.py`,
  `test_wp08b_campaign.py`, `test_wp08c_campaign.py`,
  `test_wp08_power_accounting.py`, and `test_artifacts.py`.

The source identity recorded by the recovery evidence is clean at the same
commit and has solver-source digest
`7fde4b15bac58cacb232fceaa617a1b13092d86707f11ad33a62cc76076d2788`.

## Immutable recovery evidence

| Stage | Classification | Invocations | Execution ID | Summary SHA-256 | Manifest SHA-256 |
| --- | --- | ---: | --- | --- | --- |
| preflight | `preflight_ready` | 0 | `c7c40d14456bdf7692c6` | `5de977ef077e98789c54c517884bf787cdae95a135a033f08aff65b7d300169d` | `b743e808eaa6e9f72fe86954a0dd2e3438e95e7df14cb11a7e3d35fad1383fc4` |
| screen-round1 | `completed` | 15 | `6998d8d877b8ac7a03c9` | `dbee30b59656195d3c982b584d0cdb5ea4ce7241e37e7942d591e3b37830e943` | `1aaefb26b30d166209a0669298e43b9326fb5fdff4ee7805c40df62597219921` |
| screen-round2 | not run | 0 | — | — | — |

The preflight and Round 1 campaign manifests were independently checked for
every listed file's byte count and SHA-256.  Round 1 has exactly the required
15 completed factor keys (`0.2/0.4/0.6 um` gaps by `2/4/6/8/10 um` coupling
lengths, all at `12 um` transition), zero unresolved keys, and no failed or
infrastructure-retry invocations.  Its raw bundles are retained below
`wp08d-directional-coupler/`, with captured native output below
`captured-solver-output/` in the recovery root.

The original permanent campaign was protected: a before/after SHA-256
inventory of all 160 original evidence files, excluding this new recovery
root, was byte-identical.

## Independent physical/reference audit

I read all 15 raw `result.json` bundles and recomputed the split error from
their four raw physical port fluxes and incident flux.  For all 15 records:

- geometry audit accepted;
- native reference-equivalence audit accepted, including complete actual
  two-guide geometry, scalar core/cladding epsilon `4.0`/`2.0736`, and
  structural equivalence;
- all four physical-port fluxes were finite and present; and
- both right-output ledgers reported complete search, consistent coverage,
  and usable purity.

The native epsilon defect from the original campaign is therefore repaired.
The broad records remain individually non-finalists as expected: all 15 have
imbalance above `0.02`; two also have absolute signed residual above `0.02`
and backend physical acceptance false.  No physical failure was retried.

At gap `0.4 um`, the otherwise-valid broad neighbors are:

| Coupling length | Split error `P_bar - P_cross` | Exclusion |
| ---: | ---: | --- |
| `8 um` | `+0.11954392508605116` | right-output imbalance only |
| `10 um` | `-0.10024690069018394` | right-output imbalance only |

Their raw linear interpolation gives a zero crossing at
`9.087797224145802 um`.

## Stop condition: selector defect

The design expressly keeps a broad point above the `0.02` imbalance gate
rejected, while permitting two otherwise-valid neighboring broad points whose
signed split error changes sign to form the sole Round 2 basin.  However,
`select_crossing_basin` first keeps only records whose full
`coupler_record_audit(...)["accepted"]` is true.  That audit includes the
finalist imbalance gate.  Consequently every broad record is removed before
the sign-change check and the function returns no basin.

Running the current `screen-round2` CLI would therefore publish the false
classification `not_run_no_valid_broad_bracket`, even though the `0.4 um`,
`8–10 um` pair is the specified legal bracket.  Per the recovery authority,
execution stopped here rather than writing that incorrect Round 2 record.
No source code was changed in this campaign.

## Required follow-up

Repair and test the selector so basin eligibility enforces all broad-point
validity requirements except the deliberately non-waived individual imbalance
qualification result, then run a fresh append-only recovery campaign from a
clean source-pinned producer.  The existing recovery preflight and Round 1
bundles remain immutable evidence; they must not be rewritten or promoted.
