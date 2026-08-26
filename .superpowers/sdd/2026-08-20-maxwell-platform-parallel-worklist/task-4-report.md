# WP-08 Task 4 — sensitivity and independent-equivalence report

## Final v3 outcome — supersedes every earlier verdict and classification table

**Zero cases are qualified.** The authoritative immutable campaign is
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-final-full-cell-v3`,
execution `f20218ab90ca1dd469b0`, produced from clean commit
`85120c26e61895e65a813f7df419c608980ec094` with solver-source digest
`5a727a01ee91b8cbec741ebc1f01a6d2bb521e4803256d0a2e04137c6418084c`.
Its campaign manifest SHA-256 is
`afc1f1877410ea168ab850b37de51e10a2b82ebb98971057ad10128f5452d4dd`.
It contains exactly 40 numerical records: eight straight records are
`accepted_screening_not_qualified`, 32 other records are rejected, and none
failed. Screening acceptance is not qualification, and the straight family is
still a sensitivity-unstable rejection.

| case | base | PML- | PML+ | pad- | pad+ | decay 1e-4 | ports toward | ports away | final conclusion |
|---|---|---|---|---|---|---|---|---|---|
| straight | A | A | A | A | A | A | A | A | sensitivity-unstable rejection |
| circular bend | R | R | R | R | R | R | R | R | convergence-failing rejection |
| conventional-v2 coupler | R | R | R | R | R | R | R | R | convergence-failing rejection |
| symmetric Y | R | R | R | R | R | R | R | R | convergence-failing rejection |
| 1x2 MMI | R | R | R | R | R | R | R | R | convergence-failing rejection |

The companion authoritative roots are
`straight-screening-final-full-cell-v3`, `bend-screening-final-full-cell-v4`,
and `multioutput-screening-final-full-cell-v3` (multioutput execution
`2da5425339ea3624b7c0`). The device/reference lead-equivalence claim in earlier
rounds was false: path leads stopped at the inner PML while the reference
crossed the full cell. V3 extends every typed lead beyond the outer cell and
plots the actual added blocks. Explicit active-input, unexcited-input-return,
and forward-output roles replace orientation inference; materially negative
outward flux fails acceptance. Every source-identity-less legacy bundle is
missing or unverified exact lineage and cannot pass the drift gate.

Everything below this notice is retained as historical audit narrative. Its
earlier verdicts, “current/final” tables, fix4 root, counts, numerical values,
and lead-equivalence statements are explicitly superseded by this v3 outcome.

## Verdict

No candidate is qualified.  The permanent campaign root is
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign`.
The authoritative 40-record machine table is
`campaign-summary-d0088616201375a72b7d.json` and its adjacent CSV; exact
variant inputs are `variant-inputs-c7c102bcf7e934d63ca0.json`.  Every published
bundle has `input.json`, result/manifest hashes, captured `solver.log`,
`run-metadata.log`, epsilon/Ez arrays and plots; each candidate has a
`sensitivity-<case>.png` plot.

The fixed R18 design is baseline, PML 0.75/1.25 um, padding 1.25/1.75 um,
decay 1e-4, and all-port toward/away 0.5-um moves.  Ports were re-anchored to
exact deterministic straight-lead samples (including the coupler's
`passive_left` return plane).  No old fingerprint was claimed as a new run;
the combined summary identifies `deduplicated_existing_bundle` where it used
the identical immutable bundle.

## 40-record classification table

`R` is rejected by the fixed gates; `F` is a preserved solver failure.

| case | base | PML- | PML+ | pad- | pad+ | decay | ports toward | ports away | candidate conclusion |
|---|---|---|---|---|---|---|---|---|---|
| straight | R | R | R | R | R | R | R | R | sensitivity-unstable rejection |
| circular bend | F | F | F | F | F | F | F | F | sensitivity-unstable rejection |
| conventional-v2 coupler | R | R | R | R | R | R | R | R | sensitivity-stable rejection |
| symmetric Y | R | R | R | R | R | R | R | R | sensitivity-unstable rejection |
| 1x2 MMI | R | R | R | R | R | R | R | R | sensitivity-stable rejection |

The bend failures all state `RuntimeError: path device requires at least one
forward output port`: the current frozen path-device solver only accepts an
output collinear with the driven input, whereas this exact 90-degree path case
has an orthogonal output.  This is recorded as a backend/case incompatibility,
not converted into a numerical result or silently substituted with an old
bundle.  It is not a gate change and no qualification inference is drawn.

Baseline R18 numerical evidence (transmission, signed residual, desired-mode
fraction, applicable imbalance, terminal decay): straight
`0.954065, 0.0217905, 1.02972, n/a, 1.34670e-4`; coupler
`0.192606, 0.807184, 0.462341, 0.264021, 4.01939e-4`; Y
`0.927549, 0.0722389, 0.891064, 0.0251446, 9.17036e-4`; MMI
`0.789469, 0.208885, 0.541997, 2.96087e-10, 6.73399e-4`.  Thus all
completed baselines remain rejected; a stable rejection is not promoted.

## Fixed sensitivity deltas

The exact per-metric deltas are stored in the summary under each candidate's
`comparisons` object.  Coupler and MMI have all seven comparisons <=0.02 with
unchanged rejection.  Straight exceeds 0.02 for decay (`T=0.027713,
residual=0.025482`), padding-low (`T=0.030086, residual=0.035093`), and
padding-high (`residual=0.023152`); Y exceeds 0.02 for padding-low
(`T=0.026337, residual=0.026411`) and padding-high (`T=0.029801,
residual=0.029977`).  All reported deltas are absolute and separately preserve
transmission, signed residual, desired fraction, and applicable imbalance.

Prior R10/R14/R18 convergence evidence remains immutable under the prior
straight, bend and multioutput roots; this campaign intentionally executes R18
only.  For example the prior circular R18 fingerprint is
`1964a1f23a433d16252b9fb56782d395927dc2ae44d357689b1358f7a75df52b` in
`bend-screening-final-captured-logs/wp08-circular-bend-screening`; the current
campaign fingerprints and producer `c7c102bcf7e934d63ca0` are recorded in the
combined JSON.

## Independent-equivalence matrix

Any load-bearing mismatch rejects comparison; numerical difference is therefore
`null/not_applicable` throughout.

| WP-08 case vs WP-05 | geometry | materials | wavelength | dimensionality/polarization | boundaries + ports/reference | metric | ruling |
|---|---|---|---|---|---|---|---|
| circular vs BEND-01 | 4-um, 1-um circular vs 40/50-um partial-Euler, 0.7/0.68-um | eps 4/2.0736 vs SiN/SiO2 | 1.55 vs 0.85 um | 2D scalar Ez vs TM/TE-like stack | PML single-port normalization vs disclosed cascade/method controls | transmission vs dB/bend | reject; difference null/not_applicable |
| coupler vs DC-01 | 0.4-um gap, 6-um section vs cited GDS sweep | eps 4/2.0736 vs eps 12/oxide | 1.55 matched | scalar Ez vs EVEN_Y+ODD_Z convention | single-guide reference / incomplete 4x4 S matrix vs canonical modal S parameters | forward split vs S terms | reject; difference null/not_applicable |
| Y vs YJ-01 | smooth 10-um branches vs unavailable spline ordinates | eps 4/2.0736 vs SOI | 1.55 within source band | 2D Ez vs fabricated 3D fundamental mode | PML ports vs unspecified full source convention | split/loss | reject; difference null/not_applicable |
| MMI 1x2 vs MMI-01 | 8x4, 1x2 vs 11.15x4.9, 34-vertex 1x4 | eps 4/2.0736 vs Si/GaN/SiO2 | 1.55 matched | 2D Ez vs 3D symmetry mode | different ports/reference | 1x2 balance vs four-way loss | reject; difference null/not_applicable |

The WP-05 source is `docs/literature/benchmark-data/benchmarks.json` plus
`docs/literature/waveguide-benchmark-matrix.md`; their definitions explicitly
show the mismatches above.  Numerical uncertainty is limited to the measured
R18 sensitivity deltas and retained grid evidence.  Literature/model
disagreement is **not quantified** because every physical comparison is
rejected rather than comparable.

## Mounted Windows Notes7 audit

Used originals (SHA-256): `experiments/ch01_single_waveguide/slab/run_1b.py`
`1449dd4867fa96ddb7372989c6dea010b7fc63f29d8da9e7053a67036935ec1f`;
`rectangular/run_1c.py` `b9d4d272dec1739a4ff621ac2375ac9402cd5fd70b0837b83b1b2b87b8088bff`;
`triangular/run_1d.py` `34b7778fabaaad6ee025dddcd0e1133c45b73c71b5c0b568cd533eca70879ac2`;
`ch02_two_waveguides/uniform_pair/run_2a.py`
`f02adcf2a53aa60b146ad9309dd6a1c32664e36adb850a344ae2f08ac0e159e6`.
Associated baseline files were inspected and recorded in the command transcript.
These are eigenmode/coupled-mode objects, not completed finite bend/splitter
scattering artifacts.  No completed finite-scattering Experiment 2B artifact
was found; 2B remains planned.  Windows comparisons are consequently rejected,
with numerical difference `null/not_applicable`.

## Reproducibility, tests, and self-review

Run command: `PYTHONPATH=notes/07_photon_modes_waveguides_and_loss
.environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py
--output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign`.
Focused tests: `PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python
-m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08_sensitivity_campaign.py`
returned `3 passed`.  The implementation is in
`scripts/run_wp08_sensitivity_campaign.py`; no bulk artifacts are committed.
Self-review confirmed 5x8 records, all seven fixed variants, exact port anchors,
separate deltas, explicit failures, and no qualification or invented external
difference.

## Fix round 1

The original `sensitivity-campaign` root is preserved as superseded evidence.
The corrected immutable root is
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix1`,
whose combined summary is `campaign-summary-7ab8849adcc169f70701.json`: 40/40
numerical R18 records are rejected and none failed.  A RED/green focused test
now proves an orthogonal `(1,0)->(0,1)` output is forward transmission while
the opposing `(-1,0)` passive-left output remains a return channel.  The
backend correction classifies only exactly opposing normals as return, so
passive-left continues to be included in global power accounting.  Focused
verification after the correction: `4 passed` (orthogonal/return regression
plus campaign cases).  Record classification now uses each input's configured
decay threshold, including `0.0001`, and failed record families classify as
`unevaluated_due_to_failures` when they occur; campaign exit is nonzero on
failures.

## Fix round 1 completion evidence

Final corrected summary: `campaign-summary-58417a367737fc9c5621.json` (or the
latest immutable `campaign-summary-*.json` in `sensitivity-campaign-fix1`);
its campaign manifest covers unique summaries, inputs, captured producer logs,
fields, geometry/metric/delta plots, comparison inputs and audit transcript.
Strict reuse verifies canonical input/fingerprint/solver identity, required
manifest hashes and bytes, case/resolution, producer execution IDs,
run-metadata, immutable execution history and solver logs.  Legacy prior-grid
bundles are serialized as available legacy evidence when their older producer
schema lacks execution history rather than trusted as strict producers.

Prior R14→R18 drifts: straight `0.00824608` pass; circular `0.01548909` pass;
conventional-v2 coupler `0.02751785` **fail**; Y `0.00983798` pass; MMI
`0.00263415` pass.  Therefore the coupler is a `convergence-failing rejection`,
not qualification-relevant stable evidence.  Exact WP-05/Windows reproduction
paths and mounted search command transcript are in `comparison-inputs-*.json`
and `comparison-audit-*.txt`; all non-equivalent numerical differences remain
`null/not_applicable`.

## Fix round 2 — current verdict (supersedes every original eight-failure table)

**SUPERSEDED:** all tables and prose above describing the original
`sensitivity-campaign` eight circular failures are historical evidence only.
Current command:
`PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix2`.
Current IDs agree on execution `f35807edee4a129cd4b4`:
`campaign-summary-f35807edee4a129cd4b4.json`,
`campaign-manifest-f35807edee4a129cd4b4.json`,
`comparison-inputs-f35807edee4a129cd4b4.json`, and
`comparison-audit-f35807edee4a129cd4b4.txt`.

Fix2 has 40/40 numerical records, all rejected. Straight, circular, and Y are
sensitivity-unstable rejections; MMI is a stable rejection; the conventional
coupler is a convergence-failing rejection (0.0275178493 drift).  Circular,
Y, MMI and coupler exact legacy lineage records are serialized with their
paths/fingerprints; the straight legacy search records `missing_exact_lineage`
and thus fails convergence rather than inventing a match.  This does not alter
the no-qualification conclusion.  Every fix2 geometry/metric/delta plot uses
the execution ID; partial `--condition` runs report
`partial_execution_not_a_sensitivity_conclusion`.

## Fix round 3 — current immutable assembly

Current root is `sensitivity-campaign-fix3`; it supersedes fix2 for final
assembly only, preserving every earlier root. Current execution ID is
`9fd948fc19f39b9c9e49` across `campaign-summary-9fd948fc19f39b9c9e49.json`,
`campaign-manifest-9fd948fc19f39b9c9e49.json`,
`comparison-inputs-9fd948fc19f39b9c9e49.json`, and
`comparison-audit-9fd948fc19f39b9c9e49.txt`. The transcript contains a literal
shell-safe `find` command with captured stdout/stderr and exit status.

Literal focused command/output:
`PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python -m pytest -q
-p no:cacheprovider tests/maxwell_device/test_wp08_sensitivity_campaign.py
tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_artifacts.py`
returned `16 passed in 1.68s`. `rg -n '^def test_'
tests/maxwell_device/test_wp08_sensitivity_campaign.py` reports five actual
campaign test definitions; this count is recorded without overstating coverage.

## Fix round 4 — authoritative current evidence (supersedes every earlier current/failure table)

**SUPERSEDED:** every failure table, five-row status table, “current” root, and
“current” ID above is historical only.  The authoritative fix4 root is
`/home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4`.
No prior root was overwritten.  The literal campaign command was:

`PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08-fix4-mpl .environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-fix4`

It exited 0 and printed `Elapsed run time = 285.8993 s`.  Execution ID
`b480b110cfc76712f142` agrees internally and in all final filenames:
`variant-inputs-b480b110cfc76712f142.json`,
`campaign-summary-b480b110cfc76712f142.json` and adjacent CSV,
`comparison-inputs-b480b110cfc76712f142.json`,
`comparison-audit-b480b110cfc76712f142.txt`, and
`campaign-manifest-b480b110cfc76712f142.json`.

### Corrected current five-row table

All 40 records are numerical R18 rejections; none failed.  `R` means rejected
by the unchanged fixed gates.

| case | base | PML- | PML+ | pad- | pad+ | decay 1e-4 | ports toward | ports away | authoritative conclusion |
|---|---|---|---|---|---|---|---|---|---|
| straight | R | R | R | R | R | R | R | R | sensitivity-unstable rejection; exact prior lineage absent |
| circular bend | R | R | R | R | R | R | R | R | sensitivity-unstable rejection; exact legacy records are unverified |
| conventional-v2 coupler | R | R | R | R | R | R | R | R | convergence-failing rejection; R14→R18 drift 0.0275178493 |
| symmetric Y | R | R | R | R | R | R | R | R | sensitivity-unstable rejection |
| 1x2 MMI | R | R | R | R | R | R | R | R | sensitivity-stable rejection |

Reuse and prior convergence now enter the same strict validator.  It requires
the exact canonical input modulo only the requested declared resolution and
recorded historical solver provenance, recomputes the fingerprint, verifies
the fingerprint directory name, result identity, unique required manifest
entries and every byte count/hash, equal producer execution metadata in
result/manifest/run metadata, matching immutable execution history, and both
producer logs.  Missing history/provenance is
`unverified_exact_lineage`, never drift-accepted; missing-dimension arrays
contain only actual dimension names.  Consequently circular R10/R14/R18 are
unverified rather than accepted legacy evidence.  Coupler/Y/MMI have three
strict-valid lineage bundles; straight has no exact canonical prior match.

An expected same-fingerprint corrupt destination raises before solve,
publication, or result reload.  Deduplicated records carry separate
`aggregation_execution_id` and original `producer_execution_id`, producer
history, solver log, and run-metadata log paths.  Scoped `--case` or
`--condition` runs are partial non-conclusions; any failed family is
`unevaluated_due_to_failures` and makes campaign exit nonzero.

Each applicable absolute plot contains total transmission, signed residual
with ±0.02 lines, desired-mode purity, observed/configured decay, forward
modal imbalance, and named forward split ratios.  Delta plots contain
transmission, residual, purity, imbalance, and every named split delta.  Ten
final metric/delta plots and all 40 geometry plots use the final execution ID;
the final campaign manifest covers 416 files with checked byte counts and
SHA-256 values.

The final comparison JSON hashes 14 actually inspected inputs: both WP-05
sources plus mounted run_1b.py/run_1c.py/run_1d.py/run_2a.py, four baseline
records, and four result records.  Its literal shell-safe `find` and
`sha256sum` commands were both executed; command, stdout, stderr, and exit code
are captured in both machine JSON and transcript.  The mounted target
directories contained no manifest-named file, recorded explicitly as an empty
manifest-search result rather than an invented hash.  The source hashes remain
`1449dd4867fa96ddb7372989c6dea010b7fc63f29d8da9e7053a67036935ec1f`,
`b9d4d272dec1739a4ff621ac2375ac9402cd5fd70b0837b83b1b2b87b8088bff`,
`34b7778fabaaad6ee025dddcd0e1133c45b73c71b5c0b568cd533eca70879ac2`,
and `f02adcf2a53aa60b146ad9309dd6a1c32664e36adb850a344ae2f08ac0e159e6`;
the final comparison JSON and captured `sha256sum` stdout back each claim.
These remain non-equivalent modal/coupled-mode comparisons with numerical
difference `null/not_applicable`.

Literal focused verification command:

`PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08_sensitivity_campaign.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_artifacts.py`

Literal output: `....................................... [100%]` followed by
`39 passed in 7.32s`.  `rg -n '^def test_'
tests/maxwell_device/test_wp08_sensitivity_campaign.py` reports 15 actual test
definitions, expanding to 28 Task 4 pytest cases through parameterization.
They exercise configured 1e-4 decay, exact 5x8 construction, failed-family
exit semantics, all strict corruption dimensions, terminal corrupt
destinations, producer/dedup identity, partial semantics, full plot metrics,
strict lineage accept/reject, campaign-manifest coverage, and executable
comparison transcripts/hashes.  No gate or classification threshold changed,
and no candidate is qualified.

## Final v3 command and verification appendix

This appendix, together with the front-loaded v3 outcome, explicitly
supersedes every earlier failure/current table and fix-round appendix.

Literal authoritative campaign command:

```bash
env MPLCONFIGDIR=/tmp/wp08-mpl-final-v3 PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-device/bin/python scripts/run_wp08_sensitivity_campaign.py --output /home/guoba/projects/summer-research/maxwell-results/wp08-qualification/sensitivity-campaign-final-full-cell-v3
```

Literal terminal output: `Elapsed run time = 281.5389 s`; exit code `0`.
The complete execution ID is `f20218ab90ca1dd469b0`; the comparison JSON,
transcript, summary, and campaign manifest all carry that ID. The companion
multioutput execution ID is `2da5425339ea3624b7c0`. The straight root has no
separate aggregation ID; every result pins producer commit `85120c2` and the
same solver-source digest.

The final bend geometry-audit root was produced separately from clean commit
`d01caf908dc61fe079db1ea9f1db55107242e7c6`, solver-source digest
`6e4f878857c1589c18b0b901bb4612c448bfd38a3583b1e0348e67c9e6052a55`,
after aligning plotted centerlines to the same shifted coordinate system as
the actual added lead blocks. It completed with the expected screening exit
`1`, `Elapsed run time = 30.3964 s`, and zero failed records.

Literal focused plus configured-artifact verification command:

```bash
env MPLCONFIGDIR=/tmp/wp08-mpl-tests WP08_RUN_ARTIFACT_AUDIT=1 WP08_RESULT_ROOT=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification PYTHONDONTWRITEBYTECODE=1 .environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp06_meep_geometry_adapter.py tests/maxwell_device/test_wp08_power_accounting.py tests/maxwell_device/test_artifacts.py tests/maxwell_device/test_wp06_artifacts.py tests/maxwell_device/test_wp08_bend_screening_campaign.py tests/maxwell_device/test_wp08_multioutput_screening.py tests/maxwell_device/test_wp08_sensitivity_campaign.py tests/maxwell_device/test_wp08_qualification_report.py
```

Literal output:

```text
........................................................................ [ 87%]
..........                                                               [100%]
82 passed in 10.80s
```

Assembler command and output:

```bash
env MPLCONFIGDIR=/tmp/wp08-mpl-report WP08_RESULT_ROOT=/home/guoba/projects/summer-research/maxwell-results/wp08-qualification PYTHONPATH=notes/07_photon_modes_waveguides_and_loss .environments/maxwell-device/bin/python scripts/assemble_wp08_qualification_report.py --output docs/qualification/wp08
```

```text
qualified=0 grid_rejected=18 sensitivity_rejected=32 sensitivity_failed=0 plots=100
```

No unrestricted pytest was run. All earlier result roots, including the
unsuccessful first v2 sensitivity attempt, remain untouched.
