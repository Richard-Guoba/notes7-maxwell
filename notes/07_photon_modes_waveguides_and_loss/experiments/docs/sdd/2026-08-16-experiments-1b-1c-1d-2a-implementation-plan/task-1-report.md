# Task 1 report — frozen baseline contracts

## Implementation summary

- Added behavioral, table-driven baseline tests for 1B, 1C, 1D, and 2A.
- Frozen all approved input values while retaining `planned` status; no result values or artifacts were created.
- Added validation for finite numeric values, complex amplitudes, positive dimensions/wavelengths, core/cladding index ordering, implemented records with null quantities, and accepted bound-baseline PML/mesh-order rules.
- Updated the existing structural contract for approved solver version mappings and mesh-size controls.

## Files changed

- `experiments/common/parameter_schema.py`
- `experiments/common/test_common_structure.py`
- `experiments/common/test_baseline_parameters.py` (new)
- `experiments/ch01_single_waveguide/slab/baseline_parameters.json`
- `experiments/ch01_single_waveguide/rectangular/baseline_parameters.json`
- `experiments/ch01_single_waveguide/triangular/baseline_parameters.json`
- `experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json`
- `experiments/test_environment_structure.py` (necessary compatibility update: its previous regression hard-coded obsolete solver versions and numerical quantity inventories.)

## RED evidence

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_baseline_parameters.py' -v
```

Output:

```text
test_all_baselines_freeze_the_approved_input_values ... FAIL
  (experiment_id='1B') AssertionError: None != 0.0 : ('1B', 'source', 'relative_phase')
  (experiment_id='1C') AssertionError: None != 0.66 : ('1C', 'geometry', 'width')
  (experiment_id='1D') AssertionError: None != 0.8 : ('1D', 'geometry', 'base_width')
  (experiment_id='2A') AssertionError: None != '1C' : ('2A', 'geometry', 'guide_a_experiment')
test_frozen_baselines_have_no_unselected_values ... FAIL
  (experiment_id='1B') AssertionError: unexpectedly None : ('1B', 'materials', 'material_dispersion_model')
  (experiment_id='1C') AssertionError: unexpectedly None : ('1C', 'geometry', 'width')
  (experiment_id='1D') AssertionError: unexpectedly None : ('1D', 'geometry', 'base_width')
  (experiment_id='2A') AssertionError: unexpectedly None : ('2A', 'geometry', 'guide_a_experiment')
test_implemented_record_cannot_leave_a_baseline_quantity_unselected ... FAIL
  AssertionError: ParameterRecordError not raised
test_invalid_physical_or_solver_inputs_are_rejected ... FAIL
  (label='non-finite number') AssertionError: ParameterRecordError not raised
  (label='malformed Jones value') AssertionError: ParameterRecordError not raised
  (label='negative width') AssertionError: ParameterRecordError not raised
  (label='inverted indices') AssertionError: ParameterRecordError not raised
  (label='nonzero PML') AssertionError: ParameterRecordError not raised
  (label='unsupported mesh order') AssertionError: ParameterRecordError not raised

Ran 4 tests in 0.005s

FAILED (failures=15)
```

The RED run failed as intended: frozen values were null and prior validation accepted each invalid input.

## GREEN evidence

Focused command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_baseline_parameters.py' -v
```

Output:

```text
test_all_baselines_freeze_the_approved_input_values ... ok
test_frozen_baselines_have_no_unselected_values ... ok
test_implemented_record_cannot_leave_a_baseline_quantity_unselected ... ok
test_invalid_physical_or_solver_inputs_are_rejected ... ok

Ran 4 tests in 0.003s

OK
```

Additional checks: `py_compile: OK`; `JSON parse: 4/4 OK`.

## Full regression

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Output:

```text
...............................
----------------------------------------------------------------------
Ran 31 tests in 0.018s

OK
```

## Verification checkpoint

Fresh reload verification output:

```text
records: 4 loaded; statuses: planned, planned, planned, planned; null quantities: 0; accepted baseline physics: valid
```

The four source directories contain only `.gitkeep`, `README.md`, and `baseline_parameters.json`. The associated asset directories contain only `README.md`; no accepted result artifact was created. Protected root notes and Experiment 1A source/asset files were not edited. Fresh SHA-256 hashes:

```text
notes.md: 7F7D13AF8ED0F87F41C3F3C6249985290B6415719EB544EBA067653E81C7FF79
notes_experiment.md: AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py: 7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json: C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

## Self-review findings

- Complex amplitudes require a string or exact `{real, imag}` numeric mapping before `complex(...)`; non-finite components are rejected.
- Positive-value rules exclude valid zero-valued offsets, corner radii, phases, and PML thicknesses.
- The PML/mesh-order restriction is limited to 1C, 1D, and 2A, preserving future open-boundary records.
- Full discovery includes the existing 1A regressions and passed 31 tests.

## Concerns

None. The preproduction hash manifest referenced by the wider plan is absent, so the protected-file check records fresh hashes and confirms this task made no writes outside its allowed scope.

## Fix Round 1 — domain-dimension validation

### Files changed

- `experiments/common/test_baseline_parameters.py`
- `experiments/common/parameter_schema.py`
- `docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-1-report.md`

### Root cause and RED evidence

`POSITIVE_QUANTITY_NAMES` did not include `domain_width` or `domain_height`,
so the generic positive-dimension check never ran for either field. Added four
behavioral cases: zero and negative values for each dimension.

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_baseline_parameters.py' -v
```

Output:

```text
test_invalid_physical_or_solver_inputs_are_rejected ...
  (label='zero domain width') ... FAIL
  (label='negative domain width') ... FAIL
  (label='zero domain height') ... FAIL
  (label='negative domain height') ... FAIL

AssertionError: ParameterRecordError not raised

Ran 4 tests in 0.004s

FAILED (failures=4)
```

### GREEN evidence

Minimum implementation change: added `domain_width` and `domain_height` to
`POSITIVE_QUANTITY_NAMES`.

Focused command/output:

```text
Ran 4 tests in 0.003s

OK
```

Full Notes 7 discovery command/output:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'

...............................
----------------------------------------------------------------------
Ran 31 tests in 0.019s

OK
```

### Self-review

The added names use the existing generic finite-and-positive branch, so no
second validation path or experiment-specific exception was introduced. Zero
PML remains valid because `pml_thickness` is deliberately absent from this
positive-dimension set.
