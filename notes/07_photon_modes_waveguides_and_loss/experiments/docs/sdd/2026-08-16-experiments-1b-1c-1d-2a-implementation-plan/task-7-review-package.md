# Task 7 independent-review package

## Authority and scope

- Specification: `task-7-brief.md`
- Implementer evidence: `task-7-report.md`
- Review scope: Experiment 1C only, including the narrow discovery/scaffold compatibility change.
- This is a shared no-Git workspace. The three rectangular Python files were absent before Task 7 and are therefore complete additions. No reliable pre-Task-7 base copy exists for `experiments/test_environment_structure.py`; review its complete current form and limit acceptance to the declared rectangular allowlist addition.

## Complete production/test files to inspect

1. `experiments/ch01_single_waveguide/rectangular/run_1c.py`
   - 42,588 bytes; 1,070 lines
   - SHA-256 `2B5145C4C524880735B53E83F7C1AB660DF16879FBC42AF32CEC5A953B39BB36`
2. `experiments/ch01_single_waveguide/rectangular/test_run_1c.py`
   - 12,821 bytes; 301 lines
   - SHA-256 `F5B2BCC1883C3A4E82106366802F2C7BCA42BC513F1E5D50B81092B275B04713`
3. `experiments/ch01_single_waveguide/rectangular/__init__.py`
   - 58 bytes; 1 line
   - SHA-256 `13238CD1B43BD276CCA8666C15E3DF225153B3320993C62C263B2B640A756F29`
4. `experiments/test_environment_structure.py`
   - 16,256 bytes; 307 lines
   - SHA-256 `611CFEDE2EC1F70C1BDFE2173A70528D5FF1EF11E163A0B54E172A67E2BFAC8B`

Read those live files in full. Do not rely on the report's prose in place of source inspection.

## Claimed evidence to audit

- Focused Task 7 tests: 5/5 green.
- Canonical Notes 7 discovery: 115/115 green.
- Real FEMWELL solve, not mocked.
- Test-profile result stays `status="test"`; frozen input stays `planned`.
- Exactly nine temporary artifacts; no real asset publication.
- `.79` numerical tracking overlap rejected despite a forged accepted flag, with prior bytes unchanged.
- No residual probability is called propagation loss.
- Device sweeps rebuild; source-only sweeps reuse the accepted modal basis.

## High-risk scientific review questions

1. Verify `n_eff`, power normalization, eigenpair residual, phase convention, TE fraction, effective area, confinement, longitudinal Poynting flux, source amplitude, and probability closure are derived from real vector fields with compatible units.
2. Inspect the cross-mesh L2 projection used before `track_modes`. Confirm that both E and H components are projected onto a truly common physical mesh/basis, complex values and longitudinal scaling are preserved, and the resulting power-overlap is physically meaningful rather than an L2 field correlation disguised as a power overlap.
3. Verify mode tracking follows the principal physical branch for width, height, and wavelength rebuilds and that the numerical overlap gate cannot be bypassed by metadata.
4. Verify the test profile does not claim production acceptance and that encoded production arrays, fine-mesh acceptance, nominal-domain selection, 1.25-domain gate, order-2 spot check, and nine-frequency grid match the brief exactly.
5. Verify the requested mesh-size/corner-refinement/cladding controls are applied honestly. Flag any reported control that the mesher does not actually enforce.
6. Verify publication is transactional and limited to the caller's temporary output directory; inspect path-boundary and failure-preservation behavior.
7. Verify exact artifact inventory/format reopening and absence of writes to real assets, root notes, 1A, 1B, or frozen parameters.

## Required verdict format

Classify every finding as Critical, Important, or Minor. Critical/Important/specification gaps block acceptance and must include file/line evidence and a concrete required correction. Minor items may be deferred. State `APPROVE` only if no Critical or Important finding remains.
