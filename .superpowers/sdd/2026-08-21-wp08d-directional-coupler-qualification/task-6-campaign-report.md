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

The pinned interpreter resolved Pydantic `2.13.4` and `field_validator`.
Its asynchronous solver execution completed the exact official R10/R14/R18
triplet and sealed one convergence stage.  The same clean source identity was
bound to every raw bundle: commit `b1e7fd0a8c6b5ec8d75f609497a72b12de3902c9`,
solver-source digest
`2399f69a05d22aad5a1fe7e3a177b18dd92a9225feddd1fc6bf42e56c9e29d77`.

- R10 bundle `cccbae9c0008bda2742c71d27dea3c66d69b7148c881d61a327a3ac206789c1a`
  passed with imbalance `0.0011201230635607326` and absolute residual
  `0.013352794336072699`.
- R14 bundle `e7c15de208c7892144b3f2d0395a20702a9d35a0dbbc01ea084140c793ac8225`
  failed only the right-output imbalance: `0.0859115149198543`.
- R18 bundle `70357d0b861817af6bb3636fe1e8b26738434106e4d709e016ea85f97f2930ae`
  failed only the right-output imbalance: `0.11607717440581994`.

All three bundles had matching hashes for every manifest-listed artifact,
complete four-port/right-modal evidence, purity `1.0` at both right outputs,
accepted coverage, and no overshoot.  R14-to-R18 forward-transmission drift
was `0.000015421334850884705`, below `0.02`.  Nonetheless the convergence
classification is `rejected_convergence` because R14 and R18 exceed the
literal `0.02` imbalance gate.  The convergence summary is
`convergence/9d1984159c2622e0c43e/summary.json`, SHA-256
`89c5797c52f76bc09094cfb57ea5f410217f4a8ae1a5ce897a7d1c2b258e4092`.

The supported no-physical-call follow-up was published with:

```text
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-sensitivity-mpl \
/home/guoba/projects/summer-research/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py sensitivity \
  --output /home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/recovery-complete-preflight-v5
```

It sealed `not_run_parent_rejected`, with zero sensitivity records and parent
failure `right-output imbalance exceeds 0.02`.  Its summary is
`sensitivity/8c9ea99f421dd14f94cb/summary.json`, SHA-256
`b431cd5a3f19d970c514b3aeabc551218ddb3163f9101374ec331a51757c2990`.
No sensitivity raw bundle, declared delta, or physical sensitivity solver call
exists.

The v5 predecessor evidence and its 15 + 19 screening raw bundles remain
unchanged.  No fallback finalist, re-screening, geometry change, 3D work,
tests, dependency installation, or source-code edit was performed.

## Cleanup

The worktree was restored to branch `feature/wp-08d-directional-coupler` at
the prior report head `66ace1fc81aeaa3509059dc2a80039bbcf0de247` before this
report-only correction.
