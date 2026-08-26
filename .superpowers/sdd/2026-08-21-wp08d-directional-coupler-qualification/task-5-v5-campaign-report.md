# Task 5 v5 complete-preflight screening campaign

Producer: clean `b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9`.

## Preparation and preflight

The operator ran `prepare-preflight-evidence` once with the prescribed pinned
nine-file pytest argv and environment.  Its evidence package contains exactly
`focused-tests.raw.log`, `focused-test-record.json`, and
`prior-evidence-inventory.json`.

- Focused tests: `278 passed`, `0 failed`, `0 errors`, `0 warnings`; terminal
  Meep footer: `Elapsed run time = 699.1765 s`.
- Input hashes: raw log
  `ff36c5b11c63c7c31efe694fd29ce088ccddb235d80923451009db53febc5cb5`;
  test record
  `0d90df09dfeb04268f730711994000e2b2d3af9c4652e27e62dc90f81ef4fe38`;
  prior inventory
  `9a06741e023cf450259f5f855f154601c98f00bc907ef70c0e8e18e930a4447a`.
- The prior inventory named the exact eight required roots and had aggregate
  hash `9d0110472ef49e80c0948cc9d92cc9462e8b2327c0df79a354e23a08d99500cd`.
- Preflight classification: `preflight_ready`; both complete, non-null
  geometry and reference-structural audits were accepted.  Its summary hash
  is `f999c2bfcfaad5a805e24b9d40187d4310a60b92d34bf82e027e6e07b1886176`.
  The manifest retained and hashed all three input artifacts.

## Round 1

The one R10 broad round ran its exact 15 points, with 15 completed records and
15 solver invocations, no retry calls.  Its classification is `completed`;
summary hash is
`0dd2f9b65a91cc900cabb9f06d914f37af9c417770eb485e93034a38913216ba` and
manifest hash is
`7096e42b9605296a326fe30ad675142b4843c9f4f4c1006e28a36f5d1f54f145`.

Independent inspection covered every raw four-port flux, both right-port
modal ledgers, geometry/reference/scheduled-identity audits, and exclusions.
All records had verified bundles and complete, usable right-port ledgers.  The
only legal basin was gap `0.4 um`, bracketed by length `8.0 um` signed split
`+0.11954392508605116` and length `10.0 um` signed split
`-0.10024690069018394`; the interpolated crossing was
`9.087797224145802 um`.  Gap-0.2 lengths 4 and 8 were excluded from basin
eligibility by backend physical acceptance and residual failures.  No other
eligible adjacent pair changed sign.

## Round 2 and frozen selection

Exactly one combined local R10 round ran: 19 distinct factors, all within the
prescribed design, with no duplication of any Round 1 factor.  It made 19
solver invocations, no retries, satisfying the `<= 25` cap.  The stage has 19
records, classification `screening_candidate_selected`, summary hash
`0bebda70dae1b049472afac5c46199d3afa0f456bbbfa5ee72dbe10c487ee32c`, and
manifest hash
`cf9fd6199be762c9fc6ec2f390bb8e57891568067228f657e2b61db4b599e112`.

Independent recomputation of the accepted-record ordering finds one finalist:

- Factors: gap `0.4 um`, coupling length `8.5 um`, transition length `14.0 um`
- Candidate fingerprint:
  `5987986e97f888a1368724066b3ff744bb82e315ff9a1cc74b39916f30a590df`
- Condition: `round2-gap-0.4-length-8.5-transition-14.0`
- Imbalance: `0.0011201230635607326`; absolute signed residual:
  `0.013352794336072699`; forward transmission: `0.984338528950765`.

The runner's selection agreed with that independent ordering; the only other
accepted candidate, gap 0.4 / length 9.0 / transition 12.0, had worse leading
score (`0.006936652061526073` imbalance).  The producer stayed at the stated
clean commit throughout.  No convergence, sensitivity, code, geometry, 3D,
dependency, or repo-wide-test work was performed.
