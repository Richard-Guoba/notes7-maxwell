# WP-08D Task 5 recovery basin-selector-v3 campaign report

## Outcome

One R10 screening finalist was selected: `gap_um=0.4`, `coupling_length_um=8.5`, `transition_length_um=14.0`, fingerprint `07a4ce9175b5e33c1c441b15597d4cd7dc459be72a86de0d9862a5555f4dc170`. Convergence and sensitivity were not run.

## Producer and verification

- Clean producer: `14c160e518afcee2df627a8efa886dd1986fa402`.
- Source digest: `d7883fae053f98f2078ca6eb8322df6e960b68d936ed9c1d3ce2741ab855788a`.
- Pinned nine-file matrix: `224 passed in 800.36s`.
- New append-only evidence root: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-basin-selector-v3`.

## Sealed stages

| Stage | Classification | Calls | Execution ID | Summary SHA-256 | Manifest SHA-256 |
| --- | --- | ---: | --- | --- | --- |
| preflight | `preflight_ready` | 0 | `66591ae88f82d1e201be` | `f2d4bebea390a4a0368a1294a30e6e22ae7cb492f46bebde276fc1c092dca411` | `86d240e1f62f64678cf4f93a31d9ced6f114aa0af52c3f2a6857e4295d480b15` |
| screen-round1 | `completed` | 15 | `488fb54012f03137688d` | `de2ac9e0c1a48207c8529d4d1cfa8ee7079b02b30264b13daa148fbfab0be83d` | `065c4baf885a71fd77edfa5c6af21eeed7018daade254efdc5b5d7572267c0ec` |
| screen-round2 | `screening_candidate_selected` | 19 | `7913947456f6798d830f` | `6cee5f62910839ac89e2a0a950264269c2de566a33fe06c41ca0116c0acc3ac2` | `5383931cffd6112830166ec963383001dd90a1a6296bf8490fb60c9b18b8e8b7` |

Preflight geometry accepted. Round 1 contains the exact 15 R10 factors (`0.2/0.4/0.6` gaps × `2/4/6/8/10` lengths, transition `12`); all raw bundles had pinned clean source, accepted reference equivalence, finite four-port fluxes, and complete/consistent/usable right-output ledgers.

Independent basin recomputation, relaxing only individual imbalance, found the sole legal bracket at gap `0.4`, lengths `8` and `10`: split errors `+0.11954392508605116` and `-0.10024690069018394`, interpolated crossing `9.087797224145802`. Round 2 used exactly the prescribed 19 unique factors (gaps `0.3/0.4/0.5`, lengths `8.5/9.0/9.5`, transitions `12/14/16` in the combined schedule), with 19 calls, no failure, retry, duplicate, or out-of-design factor.

## Finalist audit

Exactly two R10 records pass every fixed gate. Raw deterministic ordering selects `0.4/8.5/14`: imbalance `0.0011201230635607326`, absolute residual `0.013352794336072699`, forward transmission `0.984338528950765`, per-right and aggregate purity `1.0`. It outranks `0.4/9.0/12` (imbalance `0.006936652061526073`, residual `0.015843773927869294`, forward transmission `0.9834715688331883`). The selected raw bundle also has no power overshoot and accepted geometry/reference/right-ledger gates.

## Evidence invariance

Before execution, the 317 pre-existing evidence files outside the v3 root were captured in a SHA-256 inventory with aggregate `7f5bbdee835ea50ede675552cb8176431007c11b5c6749d08f86cbb163501fec`. After preflight this inventory was byte-identical. The campaign was append-only under the v3 root; original and v2 evidence were not rewritten.
