# Task 8 Fix Round 1 independent re-review package

## Authority

- Original brief: `task-8-brief.md`
- Initial review: five Important findings summarized below
- Updated evidence: `task-8-report.md`, Fix Round 1 section
- Exact pre-fix files: `snapshots/task-8-fix-1-before/`

## Original Important findings

1. Raw FEM modal coefficients were labelled SI and shared longitudinal Poynting integrated to half the normalized mode power.
2. Cross-mesh projected modes were passed to the `.80` gate without normalizing their common-basis self-products.
3. Frozen bulk mesh size was only reported; the whole core used the corner/interface size.
4. Preflight allowed invalid/ignored source, spectral, solver, unit, bulk, and order inputs to reach work.
5. Production rebuilt the zero-offset carrier instead of reusing the accepted modal basis.

## Exact before/current pairs

Compare every current file in full against its same-named snapshot in `snapshots/task-8-fix-1-before/`:

- `experiments/ch01_single_waveguide/triangular/run_1d.py`
  - 62,299 bytes; 1,428 lines; SHA-256 `62918CC15505CD49C9FAA63067670929BCC52282DC51D582446E7A789B380C42`
- `experiments/ch01_single_waveguide/triangular/test_run_1d.py`
  - 31,888 bytes; 674 lines; SHA-256 `A3F021E6B3A41C0A53181B275395E0007CE1C9C107BB88FEBF54BAA6DB72DF39`
- `experiments/common/fem_geometry.py`
  - 18,359 bytes; 459 lines; SHA-256 `BB5B34E93ED43088E10C12A7E88E181BCF025BDC21523B090AC2CAE43173ED39`
- `experiments/common/test_fem_geometry.py`
  - 16,385 bytes; 367 lines; SHA-256 `D4AABB75D809797EFC0A6CA618C430BEC15EB69B017E6FDB2958D59573FD6D08`
- `experiments/common/modal_analysis.py`
  - 17,949 bytes; 476 lines; SHA-256 `FCD97A0CE7B41D4F07C6F90863E53D0CF3514B578D7D4B8830E2CA7AFD9CAFFA`
- `experiments/common/test_modal_analysis.py`
  - 16,837 bytes; 426 lines; SHA-256 `37EBF919D9B5455BE796EA87DB5906357FA8AFD07C793D0D13B356E8B689910B`
- `task-8-report.md`
  - 27,526 bytes; 668 lines; SHA-256 `79DDC1FC53748CC2050FB2F691557E02A33B40BA4CB045E3B05CFD88E7E1D01C`

No other file is declared changed in this fix round.

## Claimed closure evidence

- Explicit inverse source/FEM conversion `sqrt(2)*1e6`; SI serialization; signed Poynting cross-section integral equals 1 W.
- Common-basis vector self-products are finite/positive, projected E/H pairs are normalized before tracking, and retained-power/projection quality is serialized separately.
- Separate real bulk and interface/corner controls; changing requested bulk size changes observed bulk median while the interface remains near its target; realized statistics are serialized for core bulk, interface/corner, and cladding.
- Strict external contract rejects invalid solver/status/schema units/source/bandwidth/count/order/unsupported fields before temp/builder/solver/output.
- Carrier scheduler reuses accepted principal/projection at zero offset and rebuilds only eight off-carrier production points; basis policies/call tokens serialized.
- Focused combined 37/37, canonical 136/136, py_compile 0; disposable evidence cleaned; protected/planned/real assets unchanged.

## Required re-review

Review read-only. Inspect exact diffs and enough full context to verify all scientific and safety behavior. Focused/temp diagnostics are allowed; do not edit or run canonical discovery.

Pay special attention to:

1. Whether SI conversion applies coherently to every serialized/plotted modal and corner E/H quantity, while source projection remains in the FEM convention; check units and Poynting integral algebra.
2. Whether common-basis normalization uses the correct vector self-power product and cannot hide low projection retained power; confirm `.80` applies to normalized physical overlap and projection quality is separately gated/recorded.
3. Whether the large shared mesher delta is robust, safe, default-compatible, and genuinely distinguishes bulk/interface/cladding sizes without creating hanging nodes, invalid tags, wrong materials, path escape, reparse traversal, or unsupported order behavior. Check the realized-statistics definitions against actual mesh edges/regions.
4. Whether preflight covers the complete external 1D contract before any work and does not forbid the supported production sweeps by confusing baseline mutations with deliberate internally constructed sweep parameters.
5. Whether zero carrier reuse is exact and only eight nonzero production frequencies rebuild, while all frequency response entries remain correct and tracking/ledger policies are honest.
6. Existing exact inventory, rollback, all-bound projection, corner limitations, test status, no publication, and shared 1B/1C compatibility.

The two initial Minors remain deliberately deferred: result semantic status/loss-key scanning; direct artifact-level named MSH-tag assertion. Do not upgrade without new correctness/spec evidence.

Classify any finding Critical/Important/Minor with file/line evidence. `APPROVE` only if all five Important findings are closed and no new Critical/Important regression exists.
