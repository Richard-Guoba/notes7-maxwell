# Task 3 report: planned-parameter record contract

## Implementation

Added `experiments.common.parameter_schema` with the specified public
`ParameterRecordError`, `validate_parameter_record`, and
`load_parameter_record` interfaces. The validator accepts JSON-compatible
mappings and checks required sections, allowed status, solver identity,
quantity mappings and units, explicit handling for unselected null values,
and requested output names. The loader reads UTF-8 JSON and validates that
the document root is a mapping before applying the same contract.

## RED evidence

After schema tests were appended and before `parameter_schema.py` existed,
the required command was run from Notes 7:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'experiments\common\test_common_structure.py' -v
```

It failed as intended with `ModuleNotFoundError: No module named
'experiments.common.parameter_schema'` while importing the test module.

## GREEN evidence

The same focused command passed with 7/7 tests after implementation.
The Notes 7 full discovery suite also passed: 18/18 tests, no failures or
errors.

## Files changed

- Created `notes/07_photon_modes_waveguides_and_loss/experiments/common/parameter_schema.py`.
- Updated `notes/07_photon_modes_waveguides_and_loss/experiments/common/test_common_structure.py` with four schema-contract tests.
- Created this report.

## Self-review

The implementation matches the supplied contract, returns a shallow plain
dictionary copy after validation, and keeps all work inside Notes 7. It does
not alter root notes or Experiment 1A, install dependencies, or run/solve an
experiment.

## Concerns

No known concerns. The focused tests cover the required validation outcomes;
the JSON loader follows the supplied implementation contract and uses the
same validator.
