# Task 1: Freeze validated baseline contracts without claiming results

## Files

- Modify: `experiments/common/parameter_schema.py`
- Modify: `experiments/common/test_common_structure.py`
- Modify: `experiments/ch01_single_waveguide/slab/baseline_parameters.json`
- Modify: `experiments/ch01_single_waveguide/rectangular/baseline_parameters.json`
- Modify: `experiments/ch01_single_waveguide/triangular/baseline_parameters.json`
- Modify: `experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json`
- Create: `experiments/common/test_baseline_parameters.py`

## Interfaces

```text
quantity_value(record: Mapping[str, Any], section: str, name: str) -> Any
validate_parameter_record(record: Mapping[str, Any]) -> dict[str, Any]
validate_accepted_baseline_physics(record: Mapping[str, Any]) -> dict[str, Any]
load_parameter_record(path: Path) -> dict[str, Any]
```

`validate_parameter_record` must additionally reject non-finite numeric values, malformed complex amplitudes, non-positive dimensions/wavelengths, `n_core <= n_cladding`, and a status of `implemented` when required baseline quantities are null. An experiment-ID-specific `validate_accepted_baseline_physics` rule rejects nonzero PML and mesh orders outside `{1,2}` for 1C, 1D, and 2A; it must not impose the bound-mode restriction on future open-boundary experiments.

## Step 1: Write failing behavioral tests

Create table-driven tests that load all four files and assert these exact frozen values while status remains `planned`:

- 1B: `a=.25`, indices `2.0/1.44`, wavelength `1.55`, Gaussian width `.40`, phase `0`, bandwidth `1.215259e12`, domain half-width `4`, grid `.0025`, quadrature `8`, root tolerance `1e-12`, spectral samples `9`.
- 1C: rectangle `.66 x .30`, radius `0`, sidewall `90`, indices `2.0/1.44`, wavelength `1.55`, waists `.45/.30`, Jones strings `1+0j/0+0j`, phase `0`, bandwidth `1.215259e12`, order `1`, mesh `.06`, corner `.03`, cladding `.20`, domain `4 x 4`, PML `0`, search `1.70`, six modes, residual `1e-8`, nine samples.
- 1D: base `.80`, height `.50`, angles `77.3196/51.3402/0`, radius `0`, vertices `[[-.4,-.25],[.4,-.25],[0,.25]]`, same material/source values as 1C, bulk `.08`, corner `.025`, cladding `.20`, domain `4 x 4`, order `1`, PML `0`, search `1.70`, six modes, residual `1e-8`, nine samples.
- 2A: `guide_a_experiment=1C`, `guide_b_experiment=1C`, gap `.30`, all offsets/orientation/mismatches `0`, SiN/SiO2 labels, index mismatch `0`, wavelength `1.55`, excited guide `A`, amplitudes `1+0j/0+0j`, phase `0`, polarization `quasi-TE`, bandwidth `1.215259e12`, order `1`, core `.06`, gap `.03`, cladding `.20`, domain `5 x 4`, PML `0`, search `1.70`, eight modes, residual `1e-8`, nine samples.

Add negative tests for `NaN`, a malformed Jones value, negative width, inverted indices, PML `> 0`, mesh order `3`, and `implemented` with a null value.

## Step 2: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_baseline_parameters.py' -v
```

Expected: failures because values are still null and validation is not strict enough.

## Step 3: Implement the minimum contract changes

Parse complex amplitudes only with `complex(value)` after requiring a string or a two-number `{real, imag}` mapping. Keep all four records `planned`. Use the exact 1B solver declaration `{\"name\": \"analytic-and-scikit-fem\", \"version\": {\"scipy\": \"1.18.0\", \"scikit-fem\": \"12.0.2\"}}`; use `{\"name\": \"femwell\", \"version\": {\"femwell\": \"0.1.12\", \"scikit-fem\": \"12.0.2\", \"gmsh\": \"4.15.2\"}}` for 1C/1D/2A. Extend solver validation to accept either a nonempty version string or a nonempty string-to-string version mapping. Add `cladding_mesh_size` or `core_mesh_size` keys where the approved design requires them. Do not add result values to any parameter file.

## Step 4: Run GREEN and regression

Run the focused command from Step 2, then:

```powershell
& $python -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Expected: all tests pass; 1A tests remain green.

## Verification checkpoint

Reopen each JSON with `load_parameter_record`; assert no nulls remain in the accepted baseline fields, all four statuses are `planned`, and no output artifact has been created.
