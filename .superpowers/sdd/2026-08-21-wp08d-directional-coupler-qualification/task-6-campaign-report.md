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

The initial Task 6 invocation used the system Python interpreter:

```text
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-convergence-mpl \
/home/guoba/anaconda3/bin/python scripts/run_wp08d_directional_coupler.py converge \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5
```

It stopped before source identity validation, stage publication, or any solver
call because that interpreter imported a Pydantic build without
`field_validator`:

```text
ImportError: cannot import name 'field_validator' from 'pydantic'
```

This initial zero-solver import defect is not a convergence classification.

## Pinned-interpreter retry correction

The zero-solver import failure was retried once under the subsequently supplied
required interpreter, again from a clean detached `b1e7fd0` producer:

```text
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-convergence-mpl \
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py converge \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5
```

The pinned interpreter resolved Pydantic `2.13.4` and `field_validator`, and
the attempt reached the official R10 setup.  It then ended without a solver
completion, result bundle, convergence summary, campaign manifest, or
`convergence/` stage directory.  The only new immutable artifacts are:

- execution history
  `execution-history/1bb0797f3e36f5bda30f.json`, SHA-256
  `d524a4ae8daf72f38fa72e95f17073a9465172a28e0caf3936c7cd5e7f9e3705`;
- truncated R10 captured log
  `captured-solver-output/1bb0797f3e36f5bda30f/convergence-convergence-r10-r10-cccbae9c0008.log`,
  107957 bytes / 3508 lines, SHA-256
  `454b9cdec50177cce74af122b65534b5e67ad6512aae85e51e6b96dd470c1e6c`.

Its last record is an MPB mode-solve line rather than a completed device result;
there is no bundle for fingerprint prefix `cccbae9c0008`.  This is a concrete
execution interruption, not a converged or rejected physical result.  No
`sensitivity/` stage directory exists and sensitivity was not invoked.  There
are consequently no complete R10/R14/R18 metrics, R14-to-R18 drift, or
sensitivity deltas to validate.  The Task 6 stop-on-defect rule prohibits a
retry after this started physical attempt.

The v5 predecessor evidence and its 15 + 19 screening raw bundles remain
unchanged.  No fallback finalist, re-screening, geometry change, 3D work,
tests, dependency installation, or source-code edit was performed.

## Cleanup

The worktree was restored to branch `feature/wp-08d-directional-coupler` at
the prior report head `ad93d35aea6c353f546394b6a28b08d9ef18120c` before this
report-only correction.
