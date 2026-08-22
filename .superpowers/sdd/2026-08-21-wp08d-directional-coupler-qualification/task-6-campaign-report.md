# Task 6 v5 convergence/sensitivity campaign

Producer required by immutable v5 predecessor evidence:
`b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9`.

The campaign worktree began clean on report-only descendant
`c6c0f965955e174ee5a5fb1c958f1a78093ccf92`, then was switched to a clean
detached checkout at the exact required producer.  The authoritative v5
screening summary named one frozen finalist:

- candidate fingerprint:
  `5987986e97f888a1368724066b3ff744bb82e315ff9a1cc74b39916f30a590df`
- factors: gap `0.4 um`, coupling length `8.5 um`, transition length `14.0 um`

## Official call and outcome

Exactly one Task 6 CLI invocation was attempted:

```text
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-convergence-mpl \
python scripts/run_wp08d_directional_coupler.py converge \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5
```

It stopped before source identity validation, stage publication, or any solver
call because the pinned Python process imported a Pydantic build without
`field_validator`:

```text
ImportError: cannot import name 'field_validator' from 'pydantic'
```

This is an execution-environment defect, not a convergence classification.
No `convergence/` or `sensitivity/` stage directory was created, no raw R10,
R14, or R18 bundle exists, and no convergence metrics, R14-to-R18 drift, or
sensitivity deltas exist to validate.  Therefore sensitivity was not invoked:
the fail-closed CLI could not publish a zero-call not-run record without first
importing the same defective module, and the Task 6 stop-on-defect rule
prohibited a retry or environment substitution.

The v5 predecessor evidence and its 15 + 19 screening raw bundles remain
unchanged.  No fallback finalist, re-screening, geometry change, 3D work,
tests, dependency installation, or source-code edit was performed.

## Cleanup

The worktree was restored to branch `feature/wp-08d-directional-coupler` at
`c6c0f965955e174ee5a5fb1c958f1a78093ccf92` before this report-only change.
