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

## Fix round 3 — canonical physical identity and terminal evidence (2026-08-22)

Fix round 2 at `e3b20c9` remained **NEEDS FIXES** under re-review: two
Critical, three Important, and one Minor finding were reproduced against the
assembler and immutable v6 schema. The user then authorized completion of only
the preserved round-3 RED set. No further test cases or fix round were added.

### RED/GREEN record

The isolated round-3 selection initially reported:

```text
31 failed, 2 passed, 79 deselected in 159.20s (0:02:39)
```

The failures demonstrated self-consistent but noncanonical geometry/reference
rewrites, relocated execution operands, semantic-empty fields, trailing solver
fatal text, missing Round 1 audit authentication, loose Round 2/sensitivity
classifications, and ignored filesystem entries. The two passes were existing
fail-closed checks for invalid evanescent variants. After the minimum fixes, the
preserved round-3 selection passed:

```text
33 passed, 79 deselected in 160.08s (0:02:40)
```

Seven older fixtures affected by the new mandatory carriers were corrected
without adding tests. Their targeted verification completed as `6 passed, 105
deselected in 63.87s`, followed by the final sensitivity case at `1 passed in
40.87s`.

### Independent validation added

- The full three-factor physical geometry is independently reconstructed:
  exact high-level path defaults/sample counts, schema-versioned sorted
  canonical paths, every centerline point/tangent/width, every path polygon,
  and the empty arbitrary-polygon inventory. A coherently rehashed selected-R2
  plus all-convergence-descendant rewrite is rejected.
- Reference/device cross-sections, material context, source plane, monitor
  planes including sensitivity displacements, PML/padding, and cell size are
  bound to the canonical case rather than merely compared with each other.
- All 46 historical v6 execution records use the one literal authorized
  operand pair: cwd `/tmp/wp08d-v6-producer` and interpreter
  `/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python3.11`.
  Relative runner argv and source identity remain exact.
- Propagating modal operands retain all prior checks; canonical evanescent
  records retain the complete band identity with `None` non-direction operands
  and are excluded from power sums exactly as the evaluator specifies.
- NPZ grids are uniform and canonical-resolution-sized. Epsilon is finite,
  nonconstant, bounded by and contains both `2.0736` cladding and `4.0` core;
  Ez is finite and nonzero. Exactly two completed solves are required, followed
  only by canonical MPB mode-solver lines.
- Round 1 per-record and top-level candidate audits, exact successful Round 2
  classification, accepted-convergence sensitivity decisions, and unexpected
  bundle/history entries are authenticated fail-closed.

### Physical result, preservation, and limitations

Tracked outputs regenerated from the unchanged read-only v6 root are
byte-identical to their previous versions. The result remains
`rejected_convergence`, only because R14 imbalance is
`0.08591151491985427` and R18 imbalance is `0.11607717440581991`, above
`0.02`. R10 imbalance is `0.0011201230635607478`; R14-to-R18 forward
transmission drift is `1.5421334850884705e-05`. Sensitivity remains the honest
zero-call `not_run_parent_rejected` stage. No simulation or permanent-result
write occurred.

The five permanent summary hashes remain `be1924bc...`, `59d81cfb...`,
`2c08ffe...`, `e7327eed...`, and `5619daff...`. The tracked Markdown, JSON,
result CSV, and plot CSV hashes remain `d8ea783f...`, `91d044df...`,
`3ecbf94b...`, and `cf2c1eb1...`.

Known limitation: authoritative v6 contains no physical sensitivity runs
because convergence rejected first. Qualified and rejected-sensitivity
declaration behavior is therefore validated with the complete production-shaped
fixture, while the authoritative decision correctly selects no sensitivity
record.

Current pre-commit implementation hashes:

```text
assembler    b18711aa688a9cddc38b3b6adac16097e5dc9f8092a885d19c0be8c9352f1f44
report tests 6cfb54f62eac7d3ee281b83df9a4d709b445d863d18cedcaafe6e97a14cc1aef
```

The single authorized final ten-file matrix was run exactly once on the final
tree and passed:

```text
391 passed in 1235.15s (0:20:35)
Elapsed run time = 1165.0271 s
```

Its command was:

```text
env PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-task7-fix3-matrix \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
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
  tests/maxwell_device/test_artifacts.py -q \
  --junitxml=/tmp/wp08d-task7-fix3-matrix.xml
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

## Fix round 1 — independent-evidence hardening (2026-08-22)

### Outcome

All review findings were addressed test-first without changing permanent
evidence or running a simulation. The assembler now treats producer booleans as
diagnostic and derives validity from canonical inputs, raw results, files,
histories, modal operands, and structural lineage. The authoritative v6
decision remains `rejected_convergence`: R14 imbalance is
`0.08591151491985427` and R18 imbalance is `0.11607717440581991`, both above
`0.02`. Drift is `1.5421334850884705e-05`; every other convergence gate passes.
Sensitivity remains a truthful zero-call `not_run_parent_rejected` stage.

### RED and GREEN evidence

Isolated coherent-rehash tests were first observed failing for:

- omitted or added source files after recomputing the source digest;
- tampered canonical input, result/manifest identities, solver log, NPZ, PNG,
  run metadata, execution ID/history, and exact command;
- incomplete or malformed modal bands, amplitudes, velocities, wavevectors,
  direction indices, powers, classifications, purity, and coverage;
- falsified Round 1 basins, invocation/retry/completion accounting, and the old
  Round 1 finalist fallback;
- altered convergence fingerprints and sensitivity OFAT/R18 lineage;
- coherently rewritten focused-test argv and prior-root inventory;
- honest no-basin screening rejection and sensitivity deltas above `0.02`.

The final Task 7 file passed `48 passed in 8.15s`. The strengthened report plus
source-identity selection passed `49 passed, 6 deselected in 9.17s`. The exact
ten-file matrix from the brief passed:

```text
327 passed in 778.99s (0:12:58)
Elapsed run time = 709.4766 s
```

The exact command was:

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
```

Two sandboxed attempts were infrastructure-terminated at approximately 60
seconds without a JUnit result or assertion. The identical read-only matrix was
then run outside that restrictive boundary and completed green as recorded
above.

### Independent validation added

The assembler now authenticates the exact historical `SOLVER_SOURCE_FILES`
declaration from the producer commit itself, while current source identity
continues to include both WP-08D scripts. It recomputes bundle and screening
fingerprints, convergence identities, execution IDs/history hashes, exact case
factors, fixed cell/PML/monitors/ports, solver completion, finite fields,
complete modal ledgers, Round 1 basin interpolation/ranking, strict invocation
and retry semantics, R2-only finalist ranking, exact six OFAT diffs, and R18
ancestry. It supports qualified, `rejected_sensitivity`,
`rejected_convergence`, and honest zero-call `rejected_screening` paths.

Fresh assembly into `/tmp/wp08d-task7-fix-assembly.VsdMJa` was byte-for-byte
identical to all four tracked artifacts. The result and plot CSV hashes remain
`3ecbf94b...` and `cf2c1eb1...`; final Git blob hashes are authoritative for
the expanded assembler, tests, Markdown, JSON, and this report.

### Preservation and concerns

All five v6 summary hashes remain exactly the Task 6 values
(`be1924bc...`, `59d81cfb...`, `2c08ffe...`, `e7327eed...`, `5619daff...`).
The invalid v5 lineage also remains byte-preserved, including convergence
summary `89c5797c...`; it is inventoried only as
superseded/non-authoritative. The final attempt inventory has 13 roots, with
only `recovery-lineage-v6` selected. No permanent result was written.

The historical v6 producer predates this assembler, so its authenticated
historical source set correctly contains the runner but not the later
assembler. This is not relaxed: the assembler parses the exact declaration
from that historical commit and rejects coherent omissions or additions. New
producer identities include both scripts through the current source ledger.

## Fix round 2 — full carrier, artifact, modal, and selection authentication (2026-08-22)

Fix round 1 remains **NEEDS FIXES** under review `74e8e8d`: two Critical and
four Important findings were confirmed against the code and immutable v6
schema. Fix round 2 addresses those findings without modifying permanent
evidence, changing any physical gate, or running a simulation.

### RED/GREEN record

The first isolated round-2 selection exercised the missing behavior and
reported `21 failed, 4 passed, 48 deselected in 12.88s`. Failures included
right-ledger port/direction/amplitude and legacy fields, omitted raw identities,
negative runtime, metadata execution mismatch, a structurally valid but wrong
field grid, fragmented/trailing focused-test output, unauthenticated candidate
selection, and non-exact rejection parent failures. Subsequent isolated tests
covered a coherently rehashed full convergence parent, all exact PML/padding
variants, physical-failure finalist exclusion, and completed Round 2 with no
passing candidate. The final scoped report suite, including the four
schema-carrier omission regressions, passed:

```text
79 passed in 36.44s
```

The exact ten-file Task 7 matrix passed:

```text
358 passed in 809.81s (0:13:29)
Elapsed run time = 739.5796 s
```

### Independent validation added

- Convergence is now bound to the selected Round 2 canonical input with only
  `solver.resolution` removed. Physics, wavelength, material, source, complete
  path geometry, fixed boundaries, ports, path/sample identity, and
  monitor/PML clearances are recomputed rather than inferred from booleans.
- Every v6-declared source/stage/condition/candidate identity is mandatory and
  cross-bound across result, manifest, record, and execution history. Historical
  v6 campaign manifests do not declare aggregation/history fields; no fields
  are invented. Their authenticated substitutes are the enclosing wrapper's
  `aggregation_execution_id`, each non-preflight `summary.producer_execution`,
  and exact predecessor aggregation/history path and hash.
- Runtime and decay are finite and nonnegative; metadata execution and runtime
  match the result; solver completion lines are structurally valid; PNGs decode
  as nonempty PNG images; and NPZ coordinates/shapes match the canonical
  interior cell and resolution. True orphan bundles or histories are rejected.
- Right modal ledgers authenticate port names, outward direction semantics,
  amplitude/power equality, legacy ratio, minimum purity, invalidity fields,
  coverage, and usability/acceptance fields. Left ledgers remain diagnostic.
- Candidate audits, failure-class exclusion, tie-break ordering/evidence, and
  finalist selection are recomputed. Honest no-basin and completed-R2/no-pass
  rejections both require exact zero-call descendants.
- Convergence declarations and sensitivity `parent_failures` exactly equal the
  recomputed gates. Boundary sensitivity values are exactly `0.75/1.25 um` PML
  and `1.25/1.75 um` padding with their dependent cell changes.
- Focused-test logs require exactly one terminal pytest summary and permit only
  the canonical optional Meep elapsed-time footer.

Fresh assembly from unchanged permanent v6 evidence remained
`rejected_convergence`, with only `R14` and `R18` imbalance above `0.02` and
37 authenticated raw bundles. A fresh `/tmp` assembly was byte-identical to all
four tracked report outputs. Permanent summary hashes remain
`be1924bc...`, `59d81cfb...`, `2c08ffe...`, `e7327eed...`, and `5619daff...`.

Current tracked hashes before commit:

```text
assembler       78b2f63c9a81b2085a14f98323d977233304a40e3a500ab35f3e8de5114af155
report tests    1d61d76ee5f69ad2dee31494fb1f44e0eb1887dff3d4cde4337090ddceea8394
Markdown report d8ea783f4269983f11b2438f20faee53cec83e5914cc647984ae6b66cfa87df2
evidence JSON   91d044df6c4a749c39c134f400ad5417bd8d9e4917d30130bc4478edefccb073
result CSV      3ecbf94b1b35dac4196062a05162becda5d15a27986b560811a6837ed339d241
plot CSV        cf2c1eb1424ca2b0c5ccf6af9d3cce63254167717e6200b92eeb456bef2bd84b
```
