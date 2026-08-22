# Task 7 report: independent assembly and final tracked evidence

## Outcome

Task 7 independently validates the permanent WP-08D v6 lineage and publishes a
fail-closed, machine-readable decision. The authoritative result is
`rejected_convergence`, not qualified, solely because the recomputed
right-output imbalance is above `0.02` at R14 and R18. All other convergence
gates and the R14-to-R18 drift gate pass. Sensitivity is correctly recorded as
`not_run_parent_rejected` with zero records and zero solver calls.

The assembler treats
`/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6`
as the only authoritative result root. It inventories every sibling attempt,
including the invalid v5 convergence lineage, as preserved and
superseded/non-authoritative; none is eligible for selection.

## RED evidence

The first report-test run failed during collection with
`ModuleNotFoundError: scripts.assemble_wp08d_directional_coupler_report`, before
the assembler existed. After the first implementation, two additional tests
were added for a tampered predecessor-summary hash and an incomplete seven-file
raw bundle; both failed before their validation was implemented. These failures
established that the new tests exercised missing behavior rather than merely
confirming existing code. The pre-commit whitespace gate then exposed the CSV
module's default CRLF line terminator. A dedicated LF-only inventory test failed
on the emitted `b"\r\n"` bytes before `lineterminator="\n"` was configured,
then passed after that single writer fix.

The RED suite covered wrong requested ancestry, dirty source identity, source
digest mismatch, incomplete preflight evidence, wrong/missing screening points,
extra rounds, the Round 2 25-call cap, unapproved factors, ambiguous finalists,
predecessor-summary tampering, incomplete raw bundles, manifest hash mismatch,
missing four-port evidence, signed flux and overshoot rejection, right modal
purity/coverage computed from operands, official-grid completeness, drift,
conditional sensitivity semantics, sensitivity deltas, and non-gating left
modal diagnostics.

## GREEN implementation

Created `assemble_wp08d(result_root: Path) -> dict[str, object]` and a CLI that
writes the normalized evidence JSON, result inventory, plot inventory, and
Markdown report. It independently:

- selects one manifest-backed stage per required phase and verifies declared
  file bytes and SHA-256 hashes;
- verifies predecessor-summary hashes, producer commit cleanliness, source
  digest, every declared source blob from Git history, and required ancestry;
- verifies complete preflight artifacts and prior-evidence inventory entries;
- reconstructs exactly 15 Round 1 and 19 Round 2 designs, exactly two screening
  rounds, the approved factor levels, the 25-call Round 2 cap, and one finalist;
- verifies every seven-file raw result bundle and recomputes all four signed
  physical ports, forward transmission, outgoing power, signed residual,
  overshoot, imbalance, right-output modal purity/coverage, and field decay;
- enforces R10/R14/R18 convergence, R14-to-R18 drift, and conditional six-point
  sensitivity or a valid zero-call early-rejection record without trusting
  upstream pass/fail booleans.

The assembler was added to `SOLVER_SOURCE_FILES`, with a regression assertion
that both WP-08D scripts remain pinned.

## Actual v6 decision

- Selected fingerprint:
  `5987986e97f888a1368724066b3ff744bb82e315ff9a1cc74b39916f30a590df`
- Selected factors: gap `0.4 um`, coupling length `8.5 um`, transition length
  `14.0 um`
- Screening: 15 Round 1 calls, 19 Round 2 calls, exactly two rounds
- R10 imbalance: `0.0011201230635607478` (passes)
- R14 imbalance: `0.08591151491985427` (fails)
- R18 imbalance: `0.11607717440581991` (fails)
- R14-to-R18 forward-transmission drift: `1.5421334850884705e-05` (passes)
- R10/R14/R18 forward transmission:
  `0.984338528950765`, `0.9919977556975439`, `0.9920131770323948`
- All three aggregate right-output purities: `1.0`; all right-output coverage
  values exceed `0.9878`; all field-decay ratios are below `0.000414`
- Sensitivity: `not_run_parent_rejected`, 0 records, 0 physical calls
- Verified inventory: 37 raw result bundles, 259 raw bundle files, 8 stage
  files, 37 result rows, and 74 plot rows

Raw signed fluxes and every other unclipped gate operand are retained in the
tracked JSON and Markdown report.

## Commands and verification

Focused Task 7 report matrix:

```text
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-task7-mpl \
  /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_report.py \
  tests/maxwell_device/test_artifacts.py \
  -k 'wp08d_report or wp08d_report_assembler'

24 passed, 6 deselected in 1.21s
```

Exact final focused matrix from the Task 7 brief (five WP-08D files plus every
touched regression file):

```text
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-task7-mpl \
  /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  -m pytest -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_case.py \
  tests/maxwell_device/test_wp08d_four_port.py \
  tests/maxwell_device/test_wp08d_screening.py \
  tests/maxwell_device/test_wp08d_campaign.py \
  tests/maxwell_device/test_wp08d_report.py \
  tests/maxwell_device/test_wp08b_identity.py \
  tests/maxwell_device/test_wp08b_campaign.py \
  tests/maxwell_device/test_wp08c_campaign.py \
  tests/maxwell_device/test_wp08_power_accounting.py \
  tests/maxwell_device/test_artifacts.py -q

302 passed in 790.04s (0:13:10)
Elapsed run time = 707.2738 s
```

Fresh read-only permanent assembly wrote only to a newly created `/tmp`
directory and returned:

```text
{"classification": "rejected_convergence", "qualified": false,
 "rejection_reasons": ["R14: right-output imbalance exceeds 0.02",
                       "R18: right-output imbalance exceeds 0.02"]}
```

The temporary assembly was byte-for-byte identical to all four tracked output
artifacts. `git diff --check` exited zero. The v6 summary hashes exactly matched
the hashes recorded in the Task 6 campaign report:

```text
preflight   be1924bc49abf586e6736bb4c4a85b6583cd49ac54ecd63989e6c34ecc4727c3
round 1     59d81cfb11544efbcaf5301ebca58927c2abff6fad2bf1d33d6ccc7b851a2e55
round 2     2c08ffe874701c7dc5464bec155739834d7c346d65b8018af187a71293dd3d43
convergence e7327eedd763f83055a4f0d33f414ba2f3d681768de25847d84df5e3a3eaa9d7
sensitivity 5619daff3a44bb119cb3ab78099c54712f2c7f1de2374590a19e8fdbede12061
```

The preserved v5 preflight, Round 1, Round 2, convergence, and sensitivity
summary hashes likewise exactly matched the Task 5/6 reports. No permanent
result file was written by Task 7; selected-manifest validation was read-only.

Tracked output SHA-256 values before commit:

```text
assembler       ce834a49fa35754914de14fc540b67663cacfc9039950dff7308b7136c2abcd3
Markdown report 4b60204fd501c62e95bd6f0e36ecb04818af644dcbf237d9979bd6db27877d8e
evidence JSON   ba6f12d238d8ffc0f8f0d0d61782da9ae272d53ad60dc34a427afd5ff8cf453e
result CSV      3ecbf94b1b35dac4196062a05162becda5d15a27986b560811a6837ed339d241
plot CSV        cf2c1eb1424ca2b0c5ccf6af9d3cce63254167717e6200b92eeb456bef2bd84b
```

## Files

- `scripts/assemble_wp08d_directional_coupler_report.py`
- `tests/maxwell_device/test_wp08d_report.py`
- `notes/07_photon_modes_waveguides_and_loss/experiments/maxwell_device/artifacts.py`
- `tests/maxwell_device/test_artifacts.py`
- `docs/wp08d-directional-coupler-qualification-report.md`
- `docs/qualification/wp08d/qualification-evidence.json`
- `docs/qualification/wp08d/result-inventory.csv`
- `docs/qualification/wp08d/plot-inventory.csv`
- `.superpowers/sdd/2026-08-21-wp08d-directional-coupler-qualification/task-7-report.md`

## Concerns and handoff

The authoritative v6 evidence was produced by its recorded clean historical
commit, so its source-file list correctly predates this Task 7 assembler. New
campaign source identities will include the assembler through the updated
`SOLVER_SOURCE_FILES`. Left-port modal diagnostics remain explicitly visible
and non-gating per the fixed design; right-output modal evidence is complete and
gating. The rejected geometry must not advance to WP-09 without a separately
authorized new study; this report does not relax gates or select any superseded
attempt.
