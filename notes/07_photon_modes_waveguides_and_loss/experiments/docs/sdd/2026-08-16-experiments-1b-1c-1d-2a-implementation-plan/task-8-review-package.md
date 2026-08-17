# Task 8 independent-review package

## Authority and scope

- Specification: `task-8-brief.md`
- Evidence: `task-8-report.md`
- Shared-defect note: `task-8-shared-defect.md`
- Review Task 8 production/tests plus the exact shared Gmsh compatibility change. This is a no-Git shared workspace.

## Complete live files to inspect

1. `experiments/ch01_single_waveguide/triangular/run_1d.py`
   - 54,528 bytes; 1,241 lines
   - SHA-256 `C6F0949431C542259683760BDC643E650E12B3DA1BDCF439605BF2A1281C08C9`
2. `experiments/ch01_single_waveguide/triangular/test_run_1d.py`
   - 20,641 bytes; 435 lines
   - SHA-256 `F8D6B9976FD6C0C7697536796F2BAE141982C0ED956DBA4B15A386DC4641DCCB`
3. `experiments/ch01_single_waveguide/triangular/__init__.py`
   - 57 bytes; SHA-256 `0DD39C00A383044B790D3188C875D7E9CF624A3CD73BC7BE4E2EE346A7466D9F`
4. `experiments/common/fem_geometry.py`
   - 9,577 bytes; 235 lines
   - SHA-256 `3B5137F709DB23C436AE36B22CC72A94B181CF490044AD55E5F93C5870733F34`
   - Exact pre-change snapshot: `snapshots/task-8-shared-fix-before/fem_geometry.py`, SHA-256 `64C54A65F7773A35DACE3F760FF0DC689AEBEA33977BE2972F4D63A4DAEC9C53`
5. `experiments/common/test_fem_geometry.py`
   - 13,774 bytes; 316 lines
   - SHA-256 `08E6B4B13C0CB9178E443DAC4F027BDB1A33D3C66DDB348104D847CF6D828F63`
6. `experiments/test_environment_structure.py`
   - 16,556 bytes; 315 lines
   - SHA-256 `E15B0DEA61A18D01C12FC522CAE83C2EAF2A00119D33CB1EC6E38AE36368340F`
7. `task-8-shared-defect.md`
   - 948 bytes; SHA-256 `598C74351DFA540CB82A5D346716D2B44B3170CDAF4E41B6BCCA0A7914BD62AD`

The first three files are complete additions. For `fem_geometry.py`, inspect the exact snapshot/current diff and full context. No reliable pre-Task-8 base copies exist for the two test/allowlist files; inspect their complete live forms and ensure additions are narrowly scoped.

## Claimed evidence

- Focused 1D real-FEM: 9/9; shared geometry compatibility: 3/3; canonical: 131/131; py_compile 0.
- Sharp accepted test mesh: 882 triangles, 216 core/666 cladding; two positive-power bound modes.
- Principal quasi-TE: `n_eff=1.5052339305504951`, power error `1.11e-16`, residual `1.40e-14`.
- All-bound guided probability `0.8824430051064589`, closure 0.
- Rounded areas at radius 0/.02/.05: `.2`, `.19909011904469595`, `.19431324402934963`; tracked overlaps `1`, `.9970498629446325`, `.9966146033071612`.
- Corner maxima are labelled mesh-dependent; pointwise convergence status is `not_claimed`.
- Exact nine temporary artifacts validate; `.79` injection preserves prior bytes; real assets remain README-only; baseline remains planned.

## High-risk review questions

1. Validate sharp/rounded geometry, inward rounding, exact metadata/angle consistency, realized areas, orientation transforms, and whether the mesher genuinely applies/evidences corner refinement rather than merely reporting requested sizes.
2. Validate all-bound positive-power projection, separate principal quasi-TE tracking, vector power overlap across independently rebuilt meshes, field units/complex scaling, phase convention, TE fraction, area, confinement, signed Poynting, and probability semantics.
3. Audit corner-field sampling/maxima and plots: signed/phase-sensitive data must be real, maxima must be kept separate from integrated convergence, and no pointwise convergence claim may be smuggled into acceptance.
4. Audit all exact grids, rebuild/reuse call policy, equal-scale order comparison, production accepted-scale policy, test status, and exact external input preflight (including types/unsupported models).
5. Audit the Gmsh compatibility delta: option validation must occur before meshing; default behavior/output must be unchanged; explicit `gmsh22` must preserve named core/cladding/interface physical groups without lossy tag inference; no caller except 1D should opt in; path/reparse safety must remain intact.
6. Audit artifact formats, transactionality, exact inventory, failure preservation, no propagation-loss misuse, no real publication, and protected-state evidence.

## Required verdict

Classify findings Critical/Important/Minor with file/line evidence and concrete corrections. Critical/Important/spec gaps block acceptance. State `APPROVE` only if none remain. Review read-only; focused/temp diagnostics are allowed, but do not edit or run the full canonical suite.
