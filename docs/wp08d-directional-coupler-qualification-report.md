# WP-08D directional-coupler qualification

Final classification: `rejected_convergence`. Qualified: `false`.

The only authoritative decision root is `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6`. All sibling attempts listed below are preserved but non-authoritative and were never selected.

## Decision

The candidate is rejected. The independently recomputed reasons are:

- R14: right-output imbalance exceeds 0.02
- R18: right-output imbalance exceeds 0.02

## Selected candidate

Fingerprint: `5987986e97f888a1368724066b3ff744bb82e315ff9a1cc74b39916f30a590df`. Factors: `{"coupling_length_um": 8.5, "gap_um": 0.4, "transition_length_um": 14.0}`.

## Official convergence (raw values)

| Grid | Incident | Active-left | Passive-left | Bar-right | Cross-right | Forward T | Total outgoing | Signed residual | Imbalance | Overshoot | Bar purity | Cross purity | Aggregate purity | Bar coverage | Cross coverage | Field decay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| R10 | 253.6417414242706 | 0.5329605912855124 | 0.05261619062664184 | 124.97449950927242 | 124.69483912480443 | 0.984338528950765 | 0.9866472056639273 | 0.013352794336072726 | 0.0011201230635607478 | 0.0 | 1.0 | 1.0 | 1.0 | 0.987856519216941 | 0.9895603742762645 | 0.00026671770259179564 |
| R14 | 246.78000518473627 | 0.1103332333955058 | 0.024553420753954516 | 132.9183989284269 | 111.88681236585973 | 0.9919977556975439 | 0.9925443423387448 | 0.007455657661255222 | 0.08591151491985427 | 0.0 | 1.0 | 1.0 | 1.0 | 0.9984176055894217 | 0.9989406599476394 | 0.00041396017904962723 |
| R18 | 244.12085876079433 | 0.03476539519347642 | 0.0023849973632820327 | 135.14082334868758 | 107.03028533048455 | 0.9920131770323948 | 0.9921653573612096 | 0.007834642638790412 | 0.11607717440581991 | 0.0 | 1.0 | 1.0 | 1.0 | 0.9963779595944363 | 0.9977112341064346 | 0.00026498694118258455 |

Raw R14-to-R18 forward-transmission drift: `1.5421334850884705e-05` (limit `0.02`). Values exactly equal to a limit pass; no value above is rounded or clipped before classification.

## Sensitivity

Classification: `not_run_parent_rejected`; physical calls/records: `0`. The zero-call skip is valid because an earlier parent gate failed; no sensitivity delta is claimed or selected.

## Source, environment, and exact commands

Producer commit: `b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9` (clean, descended from `b087b60d25f7b03df32a5f01bf76b634d4147372`).
Solver-source digest: `2399f69a05d22aad5a1fe7e3a177b18dd92a9225feddd1fc6bf42e56c9e29d77`.
Solver versions: `{"meep": "1.34.0", "mpich": "4.3.2", "numpy": "2.4.6", "python": "3.11.15"}`.
Focused-test environment: `{"MPLCONFIGDIR": "/tmp/wp08d-preflight-mpl", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "notes/07_photon_modes_waveguides_and_loss"}`.
Focused-test argv: `["/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python", "-m", "pytest", "-p", "no:cacheprovider", "tests/maxwell_device/test_wp08d_case.py", "tests/maxwell_device/test_wp08d_four_port.py", "tests/maxwell_device/test_wp08d_screening.py", "tests/maxwell_device/test_wp08d_campaign.py", "tests/maxwell_device/test_wp08b_identity.py", "tests/maxwell_device/test_wp08b_campaign.py", "tests/maxwell_device/test_wp08c_campaign.py", "tests/maxwell_device/test_wp08_power_accounting.py", "tests/maxwell_device/test_artifacts.py", "-q"]`.

Stage producer argv:
- `preflight`: `["scripts/run_wp08d_directional_coupler.py", "preflight", "--output", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6", "--focused-test-record", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6-inputs/focused-test-record.json", "--focused-test-log", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6-inputs/focused-tests.raw.log", "--prior-evidence-inventory", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6-inputs/prior-evidence-inventory.json"]`
- `screen-round1`: `["scripts/run_wp08d_directional_coupler.py", "screen-round1", "--output", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6"]`
- `screen-round2`: `["scripts/run_wp08d_directional_coupler.py", "screen-round2", "--output", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6"]`
- `convergence`: `["scripts/run_wp08d_directional_coupler.py", "converge", "--output", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6"]`
- `sensitivity`: `["scripts/run_wp08d_directional_coupler.py", "sensitivity", "--output", "/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6"]`

Verified `8` stage files, `259` raw bundle files, and `37` raw bundles. Every declared source file was also hashed from producer commit history.

## Permanent evidence lineage

| Path | Status | Reason |
|---|---|---|
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/captured-solver-output` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/execution-history` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/preflight` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-basin-selector-v3` | superseded/non-authoritative | superseded: incomplete preflight lineage |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v4-inputs` | superseded/non-authoritative | superseded: focused-test footer parser blocked preflight |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5` | superseded/non-authoritative | superseded/non-authoritative: convergence execution lineage is invalid |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5-inputs` | superseded/non-authoritative | superseded support package for invalid v5 lineage |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6` | authoritative | authoritative final decision root |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-lineage-v6-inputs` | supporting-input | authoritative v6 supporting preflight inputs; not a result root |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-native-epsilon-v2` | superseded/non-authoritative | superseded: basin selector blocked valid crossing refinement |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round1` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round2` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |
| `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/wp08d-directional-coupler` | superseded/non-authoritative | original blocked attempt: native-Meep isotropic material audit failure |

Exact selected result and plot paths are in `docs/qualification/wp08d/result-inventory.csv` and `docs/qualification/wp08d/plot-inventory.csv`. The machine-readable decision is `docs/qualification/wp08d/qualification-evidence.json`.

## Recommendation

Do not advance a WP-08D directional coupler to WP-09; retain this fixed-gate rejection and authorize a new study before changing geometry or gates.
