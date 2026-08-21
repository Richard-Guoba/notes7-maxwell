# Task 4 report — source-pinned bundles, convergence, and sensitivity

## Implementation

- Added immutable result-bundle verification: canonical input, producer source identity, solver version/resolution, result fingerprint, required evidence files and hashes, and producer execution history must all match before reuse.
- Added a frozen-finalist convergence gate. It reconstructs the selected R10 candidate from its serialized factors, authenticates the screening fingerprint and geometry/source evidence, then executes only R10/R14/R18 and rejects all sensitivity work on any grid/audit/drift failure.
- Added exactly six R18 OFAT variants (PML, padding, and simultaneous four-port monitor displacement), exact structural-lineage validation, the declared raw comparison vector, inclusive 0.02 boundaries, and diagnostic-only preservation of left modal evidence.
- Added source-pinned five-argument `run_round` compatibility while retaining the existing three-argument screening contract, plus immutable stage-summary/preflight and argparse stage names with the required default result root.

## Test-first evidence

RED, before the corresponding production code existed:

```text
tests/maxwell_device/test_wp08d_campaign.py: 4 failures
AttributeError: module 'scripts.run_wp08d_directional_coupler' has no attribute 'run_convergence'
AttributeError: module 'scripts.run_wp08d_directional_coupler' has no attribute 'sensitivity_variants'
```

Commands and observed results:

```text
env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py::test_immutable_bundle_validation_rejects_stale_or_corrupt_reuse
1 passed in 4.68s

env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py::test_sensitivity_declares_every_raw_delta_and_rejects_missing_or_nonfinite_values
1 passed in 24.76s

env MPLCONFIGDIR=/tmp/wp08d-task4-mpl PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 /home/guoba/projects/summer-research/.environments/maxwell-device/bin/python -m pytest -q -p no:cacheprovider tests/maxwell_device/test_wp08d_campaign.py -k 'not sensitivity_declares'
4 passed, 1 deselected in 23.81s

git diff --check
exit 0
```

No simulations, result publishing, or writes below the permanent results root were performed.

## Files

- `scripts/run_wp08d_directional_coupler.py`
- `tests/maxwell_device/test_wp08d_campaign.py`

## Commit

Recorded after this report is added.

## Concerns

- The deliberately focused test run of one existing Task 3 screening test was interrupted by the execution harness's 30-second command limit after two selected tests had passed; it is not recorded as a passing suite.
- The wide compatibility matrix requested by the plan has not been run here, per the scoped no-repo-wide-test constraint and the task handoff time budget.
