# Task 8 implementation report — Experiment 1D

> Fix Round 1 below supersedes the original numerical/unit evidence and the
> two original limitations at the end of this report.  The earlier sections
> are retained as an audit trail of the first implementation and review.

## Scope and files

Task 8 implements the triangular-guide and inward-corner workflow without
publishing production assets or changing the frozen `planned` parameter
record. The live task files are:

```text
experiments/ch01_single_waveguide/triangular/__init__.py
experiments/ch01_single_waveguide/triangular/run_1d.py
experiments/ch01_single_waveguide/triangular/test_run_1d.py
```

Recursive discovery required the minimal package marker. The pre-existing
scaffold inventory guard was changed only to allow those exact three names in
the triangular source directory. A demonstrated rounded-mesh compatibility
defect also required the separately snapshotted shared change described below:

```text
experiments/common/fem_geometry.py
experiments/common/test_fem_geometry.py
experiments/test_environment_structure.py
```

No 1A, 1B, 1C, root note, frozen record, real triangular asset, or other
shared scientific module was edited.

## Strict RED evidence

The behavioral integration test was written before `run_1d.py`. Recursive
discovery first proved the package gap:

```text
python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test_run_1d.py -v
Ran 0 tests in 0.000s
NO TESTS RAN
TASK8_DISCOVERY_RED_EXIT_CODE=5
```

After adding only `triangular/__init__.py`, the same command reached the test
and failed for the intended absent implementation:

```text
ImportError: cannot import name 'run_1d' from
experiments.ch01_single_waveguide.triangular
TASK8_IMPORT_RED_EXIT_CODE=1
```

The marker and behavioral test then made the existing scaffold guard fail on
the exact new names, establishing the need for its narrow triangular
allowance:

```text
test_planned_directories_contain_only_declared_sources_and_remain_planned ... FAIL
relative paths included __init__.py and test_run_1d.py
TASK8_SCAFFOLD_RED_EXIT_CODE=1
```

The first real-FEM run reached the independently rebuilt rounded case and
exposed the shared MSH compatibility defect rather than a fabricated solver
result:

```text
sharp radius 0.00: 882 triangles, area 0.2000000000000000 um^2, OK
radius 0.02: meshio Gmsh 4.1 reread KeyError(np.int32(1))
radius 0.05: meshio Gmsh 4.1 reread KeyError(np.int32(1))
```

Before the compatibility implementation, focused shared regressions failed
three times: the explicit `gmsh22` argument was absent for both rounded
radii, and an unknown format could not yet be rejected. After the first
format fix, a second focused RED caught scikit-fem's lossy fallback warning
for both radii:

```text
Unexpected logs found:
WARNING:skfem.io.meshio:Failure to parse tags from meshio.
TASK8_GMSH22_TAG_RED_EXIT_CODE=1
```

The final semantic mutation RED assigned numeric `propagation_loss=0.1` and
proved the validator still allowed a loss label that the lossless uniform
eigenproblem cannot support. The focused subtest failed with `ValueError not
raised` before the validator was tightened.

## Shared rounded-mesh compatibility change

The complete pre-change normalized shared source is at:

```text
snapshots/task-8-shared-fix-before/fem_geometry.py
```

It was verified character-for-character and byte-for-byte against the live
pre-change file. Both SHA-256 values were:

```text
64C54A65F7773A35DACE3F760FF0DC689AEBEA33977BE2972F4D63A4DAEC9C53
```

The isolated root cause and evidence are also recorded in
`task-8-shared-defect.md`. FEMWELL produced valid rounded polygons, positive
cells, and named physical groups, but meshio's Gmsh 4.1 rereader failed for
the many rounded boundary entities. The exact same in-memory mesh round-
tripped as Gmsh 2.2.

The minimal shared change adds a validated `gmsh_file_format` option to
`build_waveguide_mesh`, with the pre-existing `"gmsh"` default. Only 1D
requests `"gmsh22"`. For that explicit format, physical tags are reconstructed
as meshio cell sets before scikit-fem conversion, preserving named `core`,
`cladding`, and `core___cladding` groups without warnings. Tests prove:

```text
radius 0.02 and 0.05: nonempty named core/cladding cells and interface boundary
explicit gmsh22 output header: $MeshFormat / 2.2
default output header:          $MeshFormat / 4.1
unknown format: rejected before FEMWELL meshing

Ran 3 tests in 0.557s
OK
TASK8_SHARED_FINAL_GREEN_EXIT_CODE=0
```

The final shared source hash is:

```text
fem_geometry.py  3B5137F709DB23C436AE36B22CC72A94B181CF490044AD55E5F93C5870733F34
```

## Implemented scientific workflow

The driver preflights all external quantities before temporary work. The
three count controls require exact built-in integers at frozen values 1, 6,
and 9. Geometry vertices and the two recorded angles must be consistent with
base and height; changed supported base/height sweep records regenerate those
derived quantities. Nonuniform cladding, dispersion, absorption, nonzero PML,
and a changed residual tolerance are rejected explicitly.

The nominal sharp core uses exact vertices
`[[-0.4,-0.25],[0.4,-0.25],[0,0.25]] um`, area `0.200 um^2`, apex
`77.3196 deg`, sidewall/base `51.3402 deg`, and orientation/radius zero. The
result records the 1C rectangle area `0.198 um^2`, a
`1.010101010101011%` relative difference, and states that this is a near-area
shape comparison rather than equal geometry or direct CORNERSTONE
fabricability.

Every real solve retains all positive-power bound modes for the Gaussian
projection and probability ledger. The principal quasi-TE branch is tracked
separately. Cross-mesh tracking L2-projects the complete complex E/H pair to a
physically common basis and then applies the shared vector power-overlap
assignment. The numerical overlap itself must be at least `0.80`; a forged
`accepted=True` assignment at `0.79` is rejected before publication and
leaves a prior valid inventory byte-identical.

Base, height, orientation, and corner cases rebuild geometry, mesh, and
modes. Source offset and the reduced one-carrier spectral response reuse the
accepted basis. The reduced profile performs all three required corner cases
instead of omitting one to satisfy a generic two-point reduction. It records
rounded realized area, mesh/material counts, complex and signed corner
fields, corner maxima, and tracking separately from integrated modal
quantities. Its status is `not_claimed` for pointwise corner convergence and
its limitation explicitly calls all corner maxima mesh-dependent.

The production policy is implemented but was not executed or published:

```text
relative frequencies  [-5,-3.75,-2.5,-1.25,0,1.25,2.5,3.75,5]e-4 * omega_0
base widths           [0.70,0.80,0.90] um
heights               [0.40,0.50,0.60] um
orientations          [-10,0,10] deg
source x offsets      [-0.25,0,0.25] um
corner radii          [0,0.02,0.05] um
mesh scales           [1.50,1.00,0.75]
domain scales         [0.80,1.00,1.25]
accepted arrays       mesh 0.75, nominal domain 1.00
enlargement gate      domain 1.25
order check           order 2 versus order 1 at mesh/domain 1.00/1.00
```

## Final real-FEM evidence

The final isolated test-profile run used 14 real builds and 14 real mode
solves:

```text
accepted basis                         1
mesh convergence                       2
domain convergence                     2
base/height/orientation (2 each)        6
independent corner radii 0/.02/.05      3
source offset and one carrier           0 additional solves
total                                  14
```

The accepted sharp mesh used the explicit test resolution scale 2.0 and
domain scale 0.8:

```text
triangle count                  882
core material cells             216
cladding material cells         666
requested bulk size             0.16 um
applied corner/interface size   0.05 um
cladding maximum                0.40 um
domain bounds                   [-1.6,-1.6,1.6,1.6] um
```

Two positive-power bound modes were retained:

```text
role                 principal_quasi_te       retained_bound_mode
polarization         TE                       TM
mode index           0                        1
n_eff                1.5052339305504951       1.4884517433578595
power (W)            0.9999999999999999       1.0000000000000002
power error          1.1102230246251565e-16   2.220446049250313e-16
residual             1.3972679884984135e-14   1.4282898025170350e-14
TE fraction          0.9861403010355697       0.013450306695656044
effective area       1.271593691928495        1.5375685637242875 um^2
core confinement     0.40739839966823954      0.3167720625726365
```

The phase-reference integrals were respectively
`3.501582786305251 + 4.2882e-16j` and `3.003603730378331 + 0j`, demonstrating
the deterministic positive-real phase convention. Baseline source
amplitudes were `0.9393826206989014 + 1.1504e-16j` and
`-0.001815774028541983 + 0j`. The complete retained-bound ledger was:

```text
guided probability                    0.8824430051064589
radiation_or_unrepresented_probability 0.1175569948935411
numerical closure error                0.0
```

The latter is explicitly an unrepresented source channel, not propagation
loss; any `propagation_loss` member is rejected regardless of its value.

Rounded geometry and corner-field evidence:

```text
radius  area (um^2)          triangles  core/clad cells  overlap             |E| max             signed Ex           signed Sz
0.00    0.2000000000000000   882        216/666          1.0                 15.281902930867105   7.652496773497721   0.23333817556602002
0.02    0.19909011904469595  1354       311/1043         0.9970498629446325  15.128824198058663   7.3237509836213235  0.2242685490920058
0.05    0.19431324402934963  1586       432/1154         0.9966146033071612  16.25326908639053    8.887984146805715   0.29183115830925715
```

The full device-sweep minimum tracked overlap was
`0.9809977027631139`. All numerical gates passed:

```text
mesh n_eff drift            1.1154197918661346e-4 < 1e-3
domain n_eff drift          1.1193627735428535e-4 < 1e-3
maximum power error         4.440892098500626e-16 < 1e-6
maximum eigenpair residual  1.549552287839071e-13 < 1e-8
minimum tracked overlap     0.9809977027631139 >= 0.80
probability closure error   0.0 < 1e-3
```

## Exact isolated artifact inventory

Every file was nonempty and reopened by the common real-format validator:

```text
1d_geometry.png                  31,287 bytes
1d_mode_components.png          133,472 bytes
1d_intensity_poynting.png        43,089 bytes
1d_photon_projection.png         52,273 bytes
1d_corner_parameter_sweeps.png   58,373 bytes
1d_convergence.png               40,417 bytes
1d_results.json                  24,434 bytes
1d_fields.npz                   282,646 bytes
1d_mesh.msh                      35,065 bytes
```

The NPZ stores real/imaginary pairs for every field and response array. The
mode arrays include signed positive and negative E/H values. Every PNG has
Experiment 1D description metadata. The MSH 2.2 file reopens with named core,
cladding, and interface groups.

## Final verification

Fresh focused real-FEM verification:

```text
Ran 9 tests in 12.425s
OK
TASK8_FINAL_FOCUSED_EXIT_CODE=0
```

Fresh canonical Notes 7 discovery, including the three new shared geometry
regressions:

```text
Ran 131 tests in 26.726s
OK
TASK8_FINAL_CANONICAL_EXIT_CODE=0
```

Fresh compilation of the two 1D sources and the two changed shared geometry
sources:

```text
TASK8_FINAL_PYCOMPILE_EXIT_CODE=0
```

The narrow scaffold guard passed independently. The evidence temporary
directory was deleted successfully, and a final scan found zero `task8-*`,
`.work-1d-*`, `.staging-*`, or `.backup-*` directories.

## Preservation evidence

Protected hashes remained unchanged from the pre-task checkpoint:

```text
notes.md
55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440

notes_experiment.md
AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1

generate_1a_figures.py
7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50

1a_results.json
C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6

triangular/baseline_parameters.json
6BA5DC428CE6B50DF6BE6B2DB3E2FDE97A1BBED4C80251C847E6AA8AFD67448D

triangular source README.md
38284409F6AF45F4C6446D945FBD144387D5305CAA1A3DC555C1840976FFD1A2

real triangular asset README.md
CCA356A8604E3B6FABD49368EE2965475FDD0D9972E6411484E7D5B0AB956210
```

The frozen record still says `planned`, and the real triangular asset
inventory remains exactly `README.md` (178 bytes). No production calculation
or accepted asset was generated.

## Self-review and deferred limitations

The implementation covers exact geometry metadata, all-bound projection,
separate principal quasi-TE tracking, orthogonal bound-channel retention,
full complex/signed fields, exact grids and policies, all three independently
meshed corner radii, numerical overlap rejection, rollback preservation,
count-type preflight, unsupported-model rejection, loss terminology, exact
inventory, and protected-state preservation.

Two limitations remain explicit rather than silently converted into stronger
claims:

1. The shared mesher exposes one applied per-core resolution. Experiment 1D
   therefore applies the finer corner/interface value and records the bulk
   value as `requested_bulk_mesh_size_um`; it does not claim an independently
   realized bulk mesh control.
2. Cross-mesh E/H projection is used for the numerical overlap gate, but a
   separate projection-quality diagnostic is not serialized. The physical
   vector overlap itself is still required to be at least `0.80`.

Neither limitation changes a production acceptance claim because Task 8 ran
only the reduced real-solver test profile and published nothing.

## Fix Round 1 — independent-review findings

The independent review returned `CHANGES REQUIRED`, with no Critical
findings, five Important findings, and two Minor findings.  Before any fix,
exact normalized snapshots of every planned production, test, report, and
shared file were created with `apply_patch` under:

```text
snapshots/task-8-fix-1-before/run_1d.py
snapshots/task-8-fix-1-before/test_run_1d.py
snapshots/task-8-fix-1-before/task-8-report.md
snapshots/task-8-fix-1-before/modal_analysis.py
snapshots/task-8-fix-1-before/test_modal_analysis.py
snapshots/task-8-fix-1-before/fem_geometry.py
snapshots/task-8-fix-1-before/test_fem_geometry.py
```

Every normalized snapshot was independently compared equal to its live
pre-fix source.  Pre-fix SHA-256 values were:

```text
run_1d.py             C6F0949431C542259683760BDC643E650E12B3DA1BDCF439605BF2A1281C08C9
test_run_1d.py        F8D6B9976FD6C0C7697536796F2BAE141982C0ED956DBA4B15A386DC4641DCCB
task-8-report.md      4472037C4490EB6B1E7A79FAAEF6A5E4F0761C82467D09DBD1EA5D83C28F8CAB
modal_analysis.py     2DB0FECACFA6414DB00054C36B40364D8B74B7751DC49B87A2065D99242ACDCD
test_modal_analysis.py EDEF05B3F16D7CE18E50BF138BD0438C1668985231E0AA4F1887B0D068DCA3DB
fem_geometry.py       3B5137F709DB23C436AE36B22CC72A94B181CF490044AD55E5F93C5870733F34
test_fem_geometry.py  08E6B4B13C0CB9178E443DAC4F027BDB1A33D3C66DDB348104D847CF6D828F63
```

### Authentic RED evidence for all five Important findings

Tests were written before each production fix and run against the snapshotted
implementation.

1. Modal-unit/Poynting RED:

   ```text
   python -m unittest experiments.common.test_modal_analysis.ModalAnalysisRealModeTest.test_classification_and_real_field_diagnostics_preserve_physical_bounds_and_sign -v
   ImportError: cannot import name 'FEMWELL_FIELD_TO_SI'
   TASK8_FIX1_FIELD_UNITS_SHARED_RED_EXIT_CODE=1
   ```

2. Common-basis projection-quality RED:

   ```text
   python -m unittest experiments.ch01_single_waveguide.triangular.test_run_1d.Run1DTest.test_point_seven_nine_projection_retained_power_is_rejected_before_publication -v
   AttributeError: run_1d has no attribute '_common_basis_self_power'
   TASK8_FIX1_PROJECTION_QUALITY_RED_EXIT_CODE=1
   ```

3. Separate mesh-control RED:

   ```text
   python -m unittest experiments.common.test_fem_geometry.MeshBuildTest.test_bulk_and_interface_controls_have_distinct_observed_mesh_statistics -v
   TypeError: build_waveguide_mesh() got an unexpected keyword argument 'interface_resolutions_um'
   TASK8_FIX1_SEPARATE_MESH_RED_EXIT_CODE=1
   ```

4. Strict-preflight RED:

   ```text
   python -m unittest \
     experiments.ch01_single_waveguide.triangular.test_run_1d.Run1DTest.test_complete_frozen_external_contract_is_rejected_before_any_work \
     experiments.ch01_single_waveguide.triangular.test_run_1d.Run1DTest.test_build_api_order_requires_an_exact_integer_before_meshing -v
   FAILED (failures=60); mutations reached TemporaryDirectory or meshing
   TASK8_FIX1_PREFLIGHT_RED_EXIT_CODE=1
   ```

5. Carrier-reuse RED:

   ```text
   python -m unittest experiments.ch01_single_waveguide.triangular.test_run_1d.SpectralExecutionTest.test_production_carrier_reuses_accepted_basis_and_only_eight_offsets_rebuild -v
   AttributeError: run_1d has no attribute '_execute_production_spectrum'
   TASK8_FIX1_CARRIER_REUSE_RED_EXIT_CODE=1
   ```

### Important 1 — explicit modal-field units and power convention

The shared convention is now explicit:

```text
SI_FIELD_TO_FEMWELL = 1e-6 / sqrt(2)
FEMWELL_FIELD_TO_SI = sqrt(2) * 1e6
```

FEMWELL's vector product omits the time-average factor one half and integrates
over square-micrometre coordinates.  Therefore `longitudinal_poynting` no
longer applies an erroneous additional factor `0.5`; its cross-section
integral now equals `mode.power_w`.  A real solved 1 W mode gave integrated
longitudinal power `1.0000000000000002 W` (principal) and `1.0 W` (retained
TM).  The shared regression also proves the conversion constants are exact
inverses and that the integrated signed Poynting is one watt.

All serialized and plotted 1D modal/corner E and H fields are converted by
`FEMWELL_FIELD_TO_SI`: E is `V/m`, H is `A/m`, and electric intensity is
`(V/m)^2`.  Analytic source E/H arrays already use SI and the NPZ now stores
`source_Ex`, `source_Ey`, `source_Hx`, and `source_Hy`, so source and modal
arrays have one consistent unit system.  The focused real artifact regression
observed modal E above `1e6 V/m`, H above `1e3 A/m`, and corner maxima between
`2.1197502665e7` and `2.2921862228e7 V/m`.

### Important 2 — normalized common-basis tracking and retained power

Cross-mesh E/H projections are now measured with the full vector self-product.
Every self-product must be finite, positive, and real within tolerance.
Common-basis copies are normalized by the square root of that measured power
before `track_modes`; the returned mode remains the original physical mode,
not the normalized projection copy.  Reference and assigned retained powers
must independently be at least `0.80` before publication.

Projection quality is serialized separately from normalized overlap.  The
radius `.05 um` case recorded:

```text
reference_retained_power    1.0000000000000004
assigned_retained_power     0.9861655836692949
normalized_reference_power 0.9999999999999998
normalized_assigned_power  0.9999999999999998
normalized overlap          0.9997835141374293
threshold/passed            0.80 / true
```

The mutation regression forces retained power `0.79`; it raises
`ConvergenceError` containing `projection_retained_power` before publication.

### Important 3 — independent bulk and interface/corner mesh controls

The shared mesher has a new explicit optional `interface_resolutions_um`
mapping.  The default remains absent, preserves all existing callers, and
continues to write Gmsh 4.1.  Only Experiment 1D opts into both the separate
interface control and `gmsh22` compatibility.

For the opt-in path, FEMWELL/Gmsh first creates a real material mesh using the
bulk core sizes.  Interface-adjacent real FEM triangles are then locally
refined until every core/cladding interface edge is at most `1.10` times its
independent target.  Material cells and interface facets are geometrically
reclassified after refinement, and the final MSH contains explicit physical
tags.  Observed statistics use triangle maximum-edge lengths for core bulk
and distant cladding and facet lengths for the interface.  If a very coarse
test mesh has no cell three target widths from the interface, only the
statistics zone falls back to the deepest interior quartile; mesh generation
and local refinement are unchanged.

The focused real regression held interface target `.025 um` and cladding
target `.40 um` while changing bulk `.08 -> .16 um`:

```text
bulk request       .08                  .16
triangles          1440                 1330
core-bulk median   .07457324195748306   .10454088025966846 um
interface median   .02000976324197764   .02000976324197764 um
interface maximum  .020009763241977684  .02000976324197767 um
```

Thus the bulk control observably changes the bulk mesh and triangle inventory
while the interface resolution remains fixed.  The disposable 1D test run
recorded `748` triangles, `194` core cells, `554` cladding cells, bulk request
`.16 um`, interface request `.05 um`, observed interface maximum
`.04001952648395533 um`, and all three nonempty observed-statistics families.

### Important 4 — strict external contract preflight

Before any temporary directory, builder, solver, or output action, the driver
now verifies the exact frozen title, `planned` status, FEMWELL solver/version
mapping, every quantity unit and `selection_status`, requested outputs, and
all external scientific values.  Counts require exact built-in integers;
booleans and floats are rejected.  The spectral bandwidth must be positive
and finite, and the finite complex Jones vector must have nonzero norm.
Existing detailed unsupported-physics errors still run before the exact
record comparison, preserving the established apex, sidewall, vertex,
dispersion, absorption, uniform-cladding, PML, and tolerance diagnostics.

The complete mutation regression covers solver/status/title, every unit, a
selection status, zero bandwidth/Jones vector, every geometry/source/material
value, both independent core mesh controls, cladding/domain controls, and the
eigenvalue search center.  Each case proves temporary work, case building,
mode solving, and output inventory are untouched.  The direct API also rejects
`True`, `False`, `1.0`, and `2.0` as FEM orders before meshing.

### Important 5 — accepted carrier reuse

The production spectral scheduler recognizes the exact zero relative offset
and reuses the accepted principal beta and accepted source projection.  Only
indices `0,1,2,3,5,6,7,8` rebuild, with exact tokens `spectral-{index}`.  Each
sample serializes `solve_token` and `basis_policy`; the production policy has
one `accepted_modal_basis_reused` carrier and eight
`mesh_and_modes_rebuilt` off-carrier cases.  The reduced real test record
observed `rebuilt_case_count=0`, `solve_tokens=["accepted"]`, and
`basis_policies=["accepted_modal_basis_reused"]`.  A callback-count regression
proves the production scheduler makes exactly eight off-carrier calls.

### Fix Round 1 GREEN verification

Shared modal-unit GREEN:

```text
Ran 1 test in 0.246s
OK
TASK8_FIX1_FIELD_UNITS_SHARED_GREEN_EXIT_CODE=0
```

Focused shared modal and geometry suites:

```text
python -m unittest experiments.common.test_modal_analysis experiments.common.test_fem_geometry -v
Ran 24 tests in 1.236s
OK
TASK8_FIX1_SHARED_GREEN_EXIT_CODE=0
```

Focused real 1D suite:

```text
python -m unittest experiments.ch01_single_waveguide.triangular.test_run_1d -v
Ran 13 tests in 10.601s
OK
TASK8_FIX1_1D_GREEN_EXIT_CODE=0
```

Canonical Notes 7 discovery:

```text
python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test*.py -v
Ran 136 tests in 25.767s
OK
TASK8_FIX1_CANONICAL_GREEN_EXIT_CODE=0
```

The final combined focused rerun after self-review covered all shared and 1D
fixes together:

```text
Ran 37 tests in 11.787s
OK
TASK8_FIX1_FINAL_COMBINED_FOCUSED_EXIT_CODE=0
```

Compilation of all six changed Python production/test sources:

```text
python -m py_compile experiments/common/modal_analysis.py \
  experiments/common/fem_geometry.py \
  experiments/ch01_single_waveguide/triangular/run_1d.py \
  experiments/common/test_modal_analysis.py \
  experiments/common/test_fem_geometry.py \
  experiments/ch01_single_waveguide/triangular/test_run_1d.py
TASK8_FIX1_PYCOMPILE_EXIT_CODE=0
```

The disposable full result contained the exact nine required nonempty and
reopenable files; it was removed immediately after evidence capture, and
`TEMP_EXISTS_AFTER_CLEANUP=False`.  A final scan found no `task8-*`,
`.work-1d-*`, `.staging-*`, or `.backup-*` work directories.

Current changed-source SHA-256 values before this report's final hash are:

```text
run_1d.py              62918CC15505CD49C9FAA63067670929BCC52282DC51D582446E7A789B380C42
test_run_1d.py         A3F021E6B3A41C0A53181B275395E0007CE1C9C107BB88FEBF54BAA6DB72DF39
modal_analysis.py      FCD97A0CE7B41D4F07C6F90863E53D0CF3514B578D7D4B8830E2CA7AFD9CAFFA
test_modal_analysis.py 37EBF919D9B5455BE796EA87DB5906357FA8AFD07C793D0D13B356E8B689910B
fem_geometry.py        BB5B34E93ED43088E10C12A7E88E181BCF025BDC21523B090AC2CAE43173ED39
test_fem_geometry.py   D4AABB75D809797EFC0A6CA618C430BEC15EB69B017E6FDB2958D59573FD6D08
```

Shared scientific changes are therefore independently auditable against the
snapshots and hashes above.  Canonical discovery also verifies compatibility
with the existing 1B, corrected 1C, and all common-module callers.

### Fix Round 1 preservation evidence

Protected hashes remain unchanged:

```text
notes.md                         55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md              AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py           7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json                  C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
triangular/baseline_parameters.json 6BA5DC428CE6B50DF6BE6B2DB3E2FDE97A1BBED4C80251C847E6AA8AFD67448D
triangular source README.md      38284409F6AF45F4C6446D945FBD144387D5305CAA1A3DC555C1840976FFD1A2
real triangular asset README.md  CCA356A8604E3B6FABD49368EE2965475FDD0D9972E6411484E7D5B0AB956210
```

The frozen 1D record is still `planned`; the real triangular asset inventory
is exactly `README.md` at 178 bytes.  No production calculation or real asset
was published.

### Deferred Minor findings — intentionally not fixed in this round

The two independent-review Minor findings are preserved verbatim for the
later ledger and were not changed by any Important fix:

1. `validate_1d_result_semantics` rejects only exact corner status `converged` and only a source-level `propagation_loss` key; tighter status vocabulary/global loss-label scan would better enforce semantics.
2. final MSH artifact validation reopens cells but does not directly assert named `core`, `cladding`, `core___cladding` physical tags; add artifact-level regression later.

No Important change required altering either behavior.  In particular, the
shared mesher continues to construct named materials/interfaces for the real
solve, but this round deliberately did not add the deferred final-artifact
physical-tag assertion to the inventory validator.

## Fix Round 2 — canonical-file trust boundary

Independent review found one remaining Important contract defect.  The Fix
Round 1 `_validate_frozen_external_record` loaded its expected value by
rereading the live `triangular/baseline_parameters.json`.  If that canonical
runtime file itself were directly mutated, the submitted record and its
supposed expected record would be the same bytes, so comparison was
tautological.

### Fix Round 2 pre-edit snapshots

Before production, test, or report edits, exact normalized snapshots were
created with `apply_patch` under:

```text
snapshots/task-8-fix-2-before/run_1d.py
snapshots/task-8-fix-2-before/test_run_1d.py
snapshots/task-8-fix-2-before/task-8-report.md
```

Normalized live/snapshot equality was `True` for every file.  Both sides had
these SHA-256 values:

```text
run_1d.py        62918CC15505CD49C9FAA63067670929BCC52282DC51D582446E7A789B380C42
test_run_1d.py   A3F021E6B3A41C0A53181B275395E0007CE1C9C107BB88FEBF54BAA6DB72DF39
task-8-report.md 79DDC1FC53748CC2050FB2F691557E02A33B40BA4CB045E3B05CFD88E7E1D01C
```

### Authentic RED

The new behavioral regression makes the runtime canonical-file read return
the same mutated record submitted to `run()`, leaving no separate pristine
live file for comparison.  It independently mutates title, status, solver,
core index, bulk size, wavelength, and source Jones data, and requires every
case to fail before temporary work, case building, solving, or output.

Against the snapshotted implementation all seven subcases reached the patched
`TemporaryDirectory` boundary:

```text
python -m unittest \
  experiments.ch01_single_waveguide.triangular.test_run_1d.FrozenContractIsolationTest.test_canonical_path_alias_cannot_redefine_the_approved_external_contract -v

FAILED (failures=7)
AssertionError: temporary work was reached
TASK8_FIX2_CANONICAL_ALIAS_RED_EXIT_CODE=1
```

This is the intended RED: it fails on the actual circular-trust behavior, not
on a missing symbol, a mocked validator result, or source-text inspection.

### Minimal immutable approved contract

`run_1d.py` now contains the complete approved planned Experiment 1D external
record as the immutable string constant `APPROVED_EXTERNAL_RECORD_JSON`.
It includes the exact experiment ID, title, `planned` status, solver/version
mapping, every quantity value/unit/selection status, exact count types through
the pre-existing count gates, and the ordered requested-output inventory.
`_validate_frozen_external_record` parses only this in-code approved contract;
it no longer reads any runtime filesystem path to derive expected values.

The approved contract intentionally remains `planned`.  Task 8 production
runs before any record-status transition, and the approved plan does not
authorize accepting a speculative future `implemented` input.

At `run()` entry, parameter schema loading, detailed unsupported-physics
checks, and this immutable complete-record comparison all finish before
`TemporaryDirectory`.  Internally constructed supported sweep records call
`build_1d_case` directly and therefore continue to use their existing
physics-consistency validation without being subjected to the frozen external
entry contract.

A separate read-only audit confirmed the in-code contract was transcribed
without drift from the protected reviewed record:

```text
APPROVED_CONTRACT_MATCHES_PROTECTED_BASELINE=True
```

This equality is not the security gate; the canonical-alias regression proves
the runtime validator rejects mutations even when the live-file read is made
to agree with them.

### Fix Round 2 GREEN and compatibility evidence

Focused canonical-alias GREEN:

```text
Ran 1 test in 0.022s
OK
TASK8_FIX2_CANONICAL_ALIAS_GREEN_EXIT_CODE=0
```

Full real-FEM Experiment 1D suite:

```text
Ran 14 tests in 10.559s
OK
TASK8_FIX2_FOCUSED_1D_GREEN_EXIT_CODE=0
```

Shared modal/geometry plus corrected 1C and 1B compatibility suites:

```text
Ran 40 tests in 13.130s
OK
TASK8_FIX2_COMPAT_GREEN_EXIT_CODE=0
```

Canonical Notes 7 discovery:

```text
python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test*.py
Ran 137 tests in 25.350s
OK
TASK8_FIX2_CANONICAL_GREEN_EXIT_CODE=0
```

Compilation:

```text
python -m py_compile \
  experiments/ch01_single_waveguide/triangular/run_1d.py \
  experiments/ch01_single_waveguide/triangular/test_run_1d.py
TASK8_FIX2_PYCOMPILE_EXIT_CODE=0
```

Current changed-source hashes before this report's final hash are:

```text
run_1d.py      7A3540E55F846358BBFC832E53FD3D2C5D9A4961899FEB14EE8DC949AA0095EB
test_run_1d.py A98CB2F2AE2D1B7107484A66E1E27C812E9D2B9A2BB552C97F0660E658F7C3D8
```

The four Important Fix Round 1 corrections remain closed.  Their shared
source hashes are unchanged:

```text
modal_analysis.py FCD97A0CE7B41D4F07C6F90863E53D0CF3514B578D7D4B8830E2CA7AFD9CAFFA
fem_geometry.py   BB5B34E93ED43088E10C12A7E88E181BCF025BDC21523B090AC2CAE43173ED39
```

The real 1D suite continues to exercise SI modal fields/integrated Poynting,
normalized projection-quality gating, distinct bulk/interface mesh controls,
and accepted carrier reuse.  No implementation for those closed findings was
changed in Fix Round 2.

### Deferred Minors after Fix Round 2

All earlier and newly reported Minor findings remain deliberately deferred;
none was fixed incidentally:

1. `validate_1d_result_semantics` rejects only exact corner status `converged` and only a source-level `propagation_loss` key; tighter status vocabulary/global loss-label scan would better enforce semantics.
2. final MSH artifact validation reopens cells but does not directly assert named `core`, `cladding`, `core___cladding` physical tags; add artifact-level regression later.
3. tracking list has eight unlabeled entries while aligned arrays have nine.
4. requested bulk/cladding sizes are not realized hard maximums (observed max edges .1031 vs .08 and .2637 vs .20), so terminology could mislead.

Fix Round 2 changes only the external approved-record trust boundary and its
regression.  It does not relabel spectral tracking, reinterpret requested mesh
sizes as hard maxima, tighten the result semantic vocabulary, or extend final
artifact physical-tag validation.

## Production-entry fix — direct `run_1d.py` execution

Task 10's exact direct file-path launch of `run_1d.py` failed before numerical
work at line 30:

```text
ModuleNotFoundError: No module named 'experiments'
exit code 1
```

Package imports already worked.  The defect was limited to Python's direct
file execution rule: `sys.path[0]` was the `triangular` source directory, not
the Notes 7 root that contains the `experiments` package.

### Pre-edit snapshots

Before production, test, or report edits, exact normalized snapshots were
created with `apply_patch` under:

```text
snapshots/task-8-production-entry-fix-before/run_1d.py
snapshots/task-8-production-entry-fix-before/test_run_1d.py
snapshots/task-8-production-entry-fix-before/task-8-report.md
```

Normalized live/snapshot equality was `True` for all three files.  Both sides
had these SHA-256 values:

```text
run_1d.py        7A3540E55F846358BBFC832E53FD3D2C5D9A4961899FEB14EE8DC949AA0095EB
test_run_1d.py   A98CB2F2AE2D1B7107484A66E1E27C812E9D2B9A2BB552C97F0660E658F7C3D8
task-8-report.md B02CE64910A660688BB021E190E4FC0C5EFB3C7710579D21843A1EE7B3A2890F
```

### Strict RED evidence

Three behavioral regressions were written before the bootstrap.

Clean `PYTHONPATH` direct help:

```text
python run_1d.py --help
ModuleNotFoundError: No module named 'experiments'
TASK8_ENTRY_CLEAN_RED_EXIT_CODE=1
```

Shadow-first direct help, with a hostile `experiments/__init__.py` ahead of two
lexically equivalent Notes roots:

```text
RuntimeError: shadow experiments package imported
TASK8_ENTRY_SHADOW_RED_EXIT_CODE=1
```

Package/no-op, ancestry, marker, and lexical de-duplication contract:

```text
AttributeError: run_1d has no attribute '_bootstrap_direct_execution_imports'
TASK8_ENTRY_BOOTSTRAP_UNIT_RED_EXIT_CODE=1
```

These REDs exercise real subprocess import behavior and the direct-entry
contract.  They do not grep source or replace the project imports with mocks.

### Minimal direct-only bootstrap

The implementation copies the independently approved Task 6/Task 7 pattern
with the exact Experiment 1D ancestry substituted.  It runs before Matplotlib,
NumPy, FEMWELL, or any `experiments.*` import and does nothing when
`__package__` is populated.

For direct execution it:

1. resolves `__file__` and requires exact ancestors
   `triangular/ch01_single_waveguide/experiments/07_photon_modes_waveguides_and_loss/notes`;
2. requires the resolved file to equal the exact canonical
   `experiments/ch01_single_waveguide/triangular/run_1d.py` path;
3. requires the canonical `experiments/__init__.py` package marker;
4. computes only lexical normalized/case-normalized keys for absolute
   `sys.path` entries, without resolving or following arbitrary entries;
5. removes all lexically equivalent absolute Notes-root entries, inserts the
   validated canonical Notes root at `sys.path[0]`, and preserves the order of
   every relative or unrelated entry.

The result is independent of current working directory.  A hostile absolute
shadow root remains in its original relative order, but only after the
validated canonical Notes root, so it cannot win the `experiments` import.

### GREEN and real CLI evidence

Package/no-op and direct validation:

```text
Ran 1 test in 0.001s
OK
TASK8_ENTRY_BOOTSTRAP_UNIT_GREEN_EXIT_CODE=0
```

Shadow-first real subprocess:

```text
Ran 1 test in 0.907s
OK
TASK8_ENTRY_SHADOW_GREEN_EXIT_CODE=0
```

Clean-`PYTHONPATH` direct `--help` plus a temporary real FEM test-profile CLI:

```text
Ran 1 test in 10.648s
OK
TASK8_ENTRY_CLEAN_GREEN_EXIT_CODE=0
```

The latter invokes the absolute driver from the workspace root with no
`PYTHONPATH`, reopens the exact nine required artifacts, and verifies result
`status=test` with input `parameter_status=planned`.  Its temporary directory
is context-managed and removed; nothing is copied to the real asset directory.

Full focused Task 8 verification:

```text
Ran 17 tests in 22.767s
OK
TASK8_ENTRY_FOCUSED_GREEN_EXIT_CODE=0
```

Relevant approved-pattern compatibility produced five passing bootstrap tests.
The 1C direct real-CLI test reached and reopened its output but then expected
the obsolete `parameter_status=planned`; the protected 1C record is now
legitimately `implemented`, so that known Task 10 transient assertion failed:

```text
Ran 6 tests in 20.506s
FAILED (failures=1)
actual parameter_status='implemented', expected 'planned'
TASK8_ENTRY_BOOTSTRAP_COMPAT_EXIT_CODE=1
```

No 1B/1C test, status, asset, or source was changed to hide that unrelated
transient failure.

Current Task 8 source hashes before this report's final hash are:

```text
run_1d.py      A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34
test_run_1d.py F433D132CD1A7037BA26FA5BEB74408A6C9488C78A984BD37135DAEB9938302B
```

The scientific solver, immutable planned input contract, SI field/Poynting
convention, projection-quality gate, separate mesh controls, carrier reuse,
four deferred Minors, and README-only production state are unchanged by this
entrypoint-only fix.

### Canonical transition boundary

Fresh canonical discovery completed rather than being stopped at the known
Task 10 transition region:

```text
python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test*.py
Ran 162 tests in 272.478s
FAILED (failures=10)
TASK8_ENTRY_CANONICAL_EXIT_CODE=1
```

All ten failures are the stipulated Task 10 transients and none is in Task 8:

```text
1C test assertions expecting planned instead of implemented         2
1C old README-only asset assertion after accepted publication       1
1B test assertion expecting planned instead of implemented          1
1B old README-only asset assertion after accepted publication       1
common baseline planned-only assertions for implemented 1B/1C       2
environment planned-only status/inventory assertions                3
total                                                              10
```

The direct 1C bootstrap compatibility test itself reached valid output and
failed only on its stale status assertion.  No canonical Task 8 entry,
scientific, preservation, or inventory regression failed.  This task does not
alter accepted 1B/1C records/assets or their Task 10 controller tests.

### Independent child review

An exact filesystem review package was created under:

```text
snapshots/task-8-production-entry-review/review-manifest.md
snapshots/task-8-production-entry-review/run_1d.diff
snapshots/task-8-production-entry-review/test_run_1d.diff
snapshots/task-8-production-entry-review/task-8-report.diff
```

The manifest identifies the exact before snapshots, before/live/diff hashes,
scope exclusions, prior verification, and six explicit bootstrap review
questions.  The independent read-only child reviewer inspected the snapshots,
unified diffs, live files, and tests rather than trusting this report.

Verdict:

```text
Pass
Critical findings: 0
Important findings: 0
Minor findings: 0
```

The reviewer independently confirmed package-import no-op behavior, complete
pre-mutation ancestry/path/marker validation, lexical absolute-only
case-normalized de-duplication, unrelated/relative order preservation,
canonical root promotion, clean and hostile real subprocess coverage, and no
scientific/status/publication edits.  It additionally launched `--help` from
the system temporary directory with `PYTHONPATH` removed, independently
confirming current-working-directory independence.

Fresh child verification was:

```text
DirectEntryBootstrapTest  3/3 passed
full Task 8 focused       17/17 passed in 22.471s
live code/test hashes     matched review manifest exactly
temporary directory scan none
```

Final controller-handoff verification reran the complete direct-entry class
after review and compiled both changed Python files:

```text
DirectEntryBootstrapTest: Ran 3 tests in 11.339s, OK
TASK8_ENTRY_FINAL_DIRECT_TESTS_EXIT_CODE=0
TASK8_ENTRY_FINAL_PYCOMPILE_EXIT_CODE=0
```

The final preservation audit found no `task8-entry-*`, `.work-1d-*`,
`.staging-*`, or `.backup-*` directory.  The triangular real-asset inventory
remains exactly `README.md` at 178 bytes; the 1D parameter hash remains
`6BA5DC428CE6B50DF6BE6B2DB3E2FDE97A1BBED4C80251C847E6AA8AFD67448D`
and its status remains `planned`.  Root notes, 1A files, and the Fix Round 1
shared modal/geometry hashes remain identical to their recorded protected
values.  No real 1D output or status transition was published.

## Post-acceptance lifecycle-status contract correction

This section records a later, narrowly scoped correction after the independent
Task 10 controller legitimately accepted Experiment 1D, published its reviewed
production artifacts, and transitioned the canonical input record from
`planned` to `implemented`.  The earlier README-only inventories and `planned`
status statements above are historical evidence from their respective Task 8
boundaries; they do not describe the now-accepted workspace.  This correction
did not republish production results, edit the canonical record, or change any
accepted artifact.

### Before-edit snapshots

Before editing, normalized byte-equal copies were created with `apply_patch`
under:

```text
snapshots/task-8-post-acceptance-status-before/run_1d.py
snapshots/task-8-post-acceptance-status-before/test_run_1d.py
snapshots/task-8-post-acceptance-status-before/task-8-report.md
```

The live and snapshot SHA-256 values at that boundary were:

```text
run_1d.py        A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34
test_run_1d.py   F2348CE54D07E47F203064FD58BB6FD00BFFD4A0322CA322DD0F9413D413F7A7
task-8-report.md 558867660D7D5479A960027BFE7D53F7126F7A6602A0B797A0B29F9780FD845C
```

### Authentic RED

The lifecycle regressions were written before production code changed.  They
exercise the immutable validator directly for both exact lifecycle states and
exercise `run()` with patched tripwires to prove rejected inputs cannot create
temporary work, build a case, solve FEM, or write output.

```text
LifecycleStatusContractTest
exact planned record       passed
exact implemented record   ERROR: external parameters must exactly match the frozen planned baseline
invalid/missing status and scientific drift rejected before work  passed
Ran 2 tests in 0.148s
FAILED (errors=1)
TASK8_STATUS_CONTRACT_RED_EXIT_CODE=1
```

This isolates the defect: the immutable JSON correctly prevented circular
trust in the runtime file, but it incorrectly treated the pre-acceptance
lifecycle value as part of the immutable scientific fields.

### Minimal correction

`_validate_frozen_external_record` now requires the top-level status to have
exact built-in type `str` and value exactly `planned` or `implemented`.  It
then copies the caller's mapping, normalizes only that copied status to the
approved JSON's lifecycle value, and compares the complete remaining record
against the same immutable in-code contract.  The caller's record is not
mutated.  No scientific field, unit, nested structure, solver identity,
version, count, tolerance, source value, or mesh value is removed or relaxed.

The regression matrix proves that exact planned and implemented records pass;
`test`, `accepted`, `smoke-test`, an empty string, a non-string status, a
missing status, and non-status core-index drift all reject before temporary
work.  The pre-existing complete immutable mutation matrix additionally keeps
title, solver, bulk size, wavelength, source, and count/type drift guarded.

### GREEN and accepted-workspace compatibility

```text
LifecycleStatusContractTest: Ran 2 tests in 0.022s, OK
TASK8_STATUS_CONTRACT_TARGETED_GREEN_EXIT_CODE=0

full Task 8 focused: Ran 19 tests in 23.739s, OK
TASK8_STATUS_CONTRACT_FOCUSED_GREEN_EXIT_CODE=0

accepted artifact contract: Ran 3 tests in 0.606s, OK
TASK8_STATUS_CONTRACT_ACCEPTED_COMPAT_EXIT_CODE=0

environment structure: 14/14 passed
Python compilation: run_1d.py and test_run_1d.py, exit 0
TASK8_STATUS_CONTRACT_PYCOMPILE_EXIT_CODE=0
```

The focused direct-entry regression invokes clean-`PYTHONPATH` `--help` and a
temporary real-FEM `--profile test` CLI, reopens the exact nine-artifact
inventory, and verifies `inputs.parameter_status=implemented`.  It therefore
proves the accepted baseline reaches numerical work without republishing the
real production directory.

One out-of-scope shared test remains stale at this boundary:
`experiments.common.test_baseline_parameters` still asserts `status=planned`
for every baseline and consequently fails for the accepted implemented 1B,
1C, 1D, and 2A records (four subcases).  This Task 10 transition-test issue was
reported to the controller and was not edited here.  It does not represent a
Task 8 solver, lifecycle validator, asset, or environment-structure failure.

Current changed-file hashes before this report's final hash are:

```text
run_1d.py      2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
test_run_1d.py BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B
```

The accepted canonical 1D baseline remains byte-preserved at
`7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014`.
The accepted-artifact compatibility suite independently reopened the exact
production inventory, verified its recorded hashes and formats, and passed;
no production command or publication step was run by this correction.

Fresh canonical discovery after the correction produced:

```text
Ran 163 tests in 54.427s
FAILED (failures=4, errors=1)
TASK8_STATUS_CONTRACT_CANONICAL_EXIT_CODE=1
```

All 19 Task 8 tests passed inside canonical discovery.  The sole error is the
already-known 2A post-acceptance status-contract blocker: its real test-profile
setup rejects the implemented record against a planned-only immutable
comparison.  The four failures are the single stale shared baseline test's 1B,
1C, 1D, and 2A planned-only subcases described above.  No other canonical test
failed, and neither out-of-scope issue was altered here.

### Independent post-acceptance review

The read-only reviewer verified the exact snapshots, regenerated the production
and test diffs byte-for-byte, inspected the package and live additive canonical
evidence, and returned:

```text
Verdict: Pass
Critical findings: 0
Important findings: 0
Minor findings: 0
```

Fresh independent checks were:

```text
LifecycleStatusContractTest  2/2 passed
full Task 8 focused          19/19 passed in 22.312s
accepted-artifact contract   3/3 passed
environment structure       14/14 passed
caller non-mutation probe    2/2 passed
invalid/missing statuses     nine variants plus missing rejected
accepted 1D inventory        exact ten files; hashes unchanged
temporary residue            none
```

The reviewer confirmed that only exact built-in strings `planned` and
`implemented` pass; only a shallow copied top-level status is normalized; the
caller remains unchanged; the complete remaining record is checked against
immutable in-code JSON; every negative case stops before temp/build/FEM/output;
and Task 10's accepted-state assertions are preserved.  Reviewer-observed live
hashes before this verdict appendix were:

```text
run_1d.py                  2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
test_run_1d.py             BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B
task-8-report.md           1690366F64024791DFA283884BCF95ECCFDD0479A1D6BA80AED233C07353B744
canonical 1D baseline      7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
```

Final post-review controller-handoff verification produced:

```text
full Task 8 focused: Ran 19 tests in 22.148s, OK
TASK8_STATUS_CONTRACT_FINAL_FOCUSED_EXIT_CODE=0
py_compile run_1d.py test_run_1d.py: exit 0
TASK8_STATUS_CONTRACT_FINAL_PYCOMPILE_EXIT_CODE=0
temporary residue count: 0
baseline status: implemented
baseline SHA-256: 7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
```

The final production and test hashes remain exactly those reviewed above.  The
three Task 8 files are now released for independent controller verification.

## Task 11 review correction — 1D convergence publication

The formal Task 11 review returned `REQUEST CHANGES` with no Critical finding
and two Important publication findings.  This section addresses only the 1D
part of Important 2: the accepted `1d_convergence.png` caption claimed mesh,
domain, and order evidence, while `_write_figures` passed only mesh and domain
drift to the common convergence plotter.  The separate 1C field-unit and
1C/2A convergence findings were routed to other owners and are outside this
Task 8 correction.  The Task 10 report/manifests, `final-verification.md`,
`progress.md`, shared accepted test, 1C, and 2A were not edited here.

### Exact pre-edit boundary

Before editing, exact normalized text snapshots were created with
`apply_patch` and proved equal to their live sources under:

```text
snapshots/task-11-1d-convergence-before/run_1d.py
snapshots/task-11-1d-convergence-before/test_run_1d.py
snapshots/task-11-1d-convergence-before/source-README.md
snapshots/task-11-1d-convergence-before/task-8-report.md
snapshots/task-11-1d-convergence-before/manifest.md
```

The manifest records the complete ten-file accepted 1D inventory by byte size
and SHA-256 because `apply_patch` is text-only for the binary publication.  The
pre-edit hashes were:

```text
run_1d.py                 2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
test_run_1d.py            BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B
source README.md          9AEB88ECAFCCC6B6633611B539921CC9C421A5CEF46C59337F88275AEC33F9B8
task-8-report.md          C4C57B8A3B95950B2593BAE390CF6DA767ABA024FB0B0A71E5BB52F275292541
baseline_parameters.json  7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
old 1d_convergence.png     DD12DEB4C544442A59814E19FE14A8875146505AEE40C6376CD6CDA23F886B75
```

The baseline status was and remains `implemented`.

### Strict RED evidence

Two behavioral tests were written before the production fix.  The argument
test invokes the real 1D figure assembler with a hand-derived production-shape
fixture and inspects the boundary passed to the plotter.  The content test
uses the real common plotter, reopens its PNG with Pillow, and checks the
publication description.  Other plot families alone are patched because they
are unrelated to this figure and would require full field geometry.

```text
ConvergencePublicationTest
argument failure: actual levels ('level 0', 'level 1', 'level 2'); no order series
content failure: generic caption omitted 'order n_eff drift (dimensionless)'
                 and the strict 1e-3 threshold
Ran 2 tests in 0.117s
FAILED (failures=2)
TASK11_1D_CONVERGENCE_RED_EXIT_CODE=1
```

The failures reproduce the review defect rather than checking source text.
They prove that the generic title could not substitute for an order curve,
dimensionless units, or an explicit gate.

### Minimal plot-only correction

The figure now plots the actual accepted gate comparisons as two-point series:

```text
comparison case -> family reference
mesh   medium order-1 -> fine order-1
domain nominal        -> enlarged 1.25 domain
order  order-1        -> order-2 at matching medium/nominal discretization
```

Each curve is the absolute `n_eff` difference to its family reference, so its
second point is exactly zero.  This uses the common plotter's real shared
abscissa without padding, inventing a third order case, or repeating a scalar
across unrelated levels.  The three legend labels are concise and explicit:
`mesh Δn_eff [1]`, `domain Δn_eff [1]`, and `order Δn_eff [1]`; `[1]` is the
standard dimensionless unit.  Every curve receives the same existing strict
`1e-3` threshold.  The production caption spells out dimensionless mesh,
domain, and order `n_eff` drift and the gate.  The test profile has no order-2
solve and therefore honestly labels that spot check as not run rather than
plotting fictitious evidence.

The first GREEN used longer equivalent legend labels.  Actual image viewing
then exposed crowding at the legend's right edge, so a second strict TDD cycle
required the concise `[1]` labels:

```text
label RED: 1/2 failed because production still supplied the long labels
label GREEN: 2/2 passed in 0.139s
```

The source README now says that the accepted convergence figure contains the
dimensionless final mesh/domain/order `n_eff` drifts and their common `1e-3`
gate.  No Maxwell solve, modal choice, source, units, convergence decision,
threshold, projection, spectrum, sweep, corner limitation, or loss claim was
changed.

### Transactional 1D-only publication and visual verification

The exact documented production driver was run only against the 1D asset
directory.  It completed through the existing staged validator and atomic
publisher.  A first successful transaction was visually inspected; after the
legend-crowding RED/GREEN above, a final successful transaction published the
concise figure.  No 1C or 2A production command was run by this task.

Fresh independent reopening after the final transaction found:

```text
result status                 accepted
input parameter status        implemented
asset inventory               exactly 10 files, including README
asset subdirectories          0
PNG                           RGBA, 1292 x 688, nonconstant, decoded
PNG Description               final mesh/domain/order n_eff drift (dimensionless); strict threshold 1e-3
NPZ                           48 arrays, allow_pickle=False
MSH                           2,369 points; nonempty cells
MSH physical groups           cladding, core, core___cladding
temporary/staging residue     0
```

The final PNG was opened with the image viewer.  Its three colored curves and
three concise legend entries are fully visible, the order curve is the largest
accepted drift at about `4.38e-4`, all accepted comparison points lie below the
clearly drawn `1e-3` line, axes and labels are unclipped, and no panel is blank.

Final accepted 1D hashes and sizes are:

```text
1d_convergence.png              67,258  EA6BFD1B35F6F5E3A628518FED323AB3C05D99255D02B55719FC82FC83931FD9
1d_corner_parameter_sweeps.png  90,058  5C365D7B497AF429069A96D4EA4236EFF2D91170E354909F87E9EACC4086FF43
1d_fields.npz                1,276,358  75A1D5EA72F67B1371AF98D78D2F5570F0CB4CA037EA687D503173C2785455B8
1d_geometry.png                 33,545  58EE65BDA5C8651E8E958286A5D6D284BD599C36D41259D78917CF0C48E3A2EA
1d_intensity_poynting.png       51,467  FBC73C589EAD63A7E210465B852108720E8D9304B87E2D206692012863A6C8B2
1d_mesh.msh                    180,483  11B2000F09C4A78C07E427B768D9E0A9CC60A9D834291695F90B2430D7946A4E
1d_mode_components.png         143,805  88A46CB0D5584178477025D8B2427BC2107F852D165A1971D51DFB2B434A5539
1d_photon_projection.png        52,719  9235DB123D4E050741F3CA5DC1EA0F2E4D38973264AC4B80373D737CCEB6FCCF
1d_results.json                 44,393  F0B9F0F6B6B54A87DFFF1002929CBAD1BFEAAC48E6140421852EF7B0C11E2C01
README.md                          178  CCA356A8604E3B6FABD49368EE2965475FDD0D9972E6411484E7D5B0AB956210
```

The regenerated NPZ/JSON/other rendered hashes reflect a real accepted
production rerun, including fresh archive metadata and machine-roundoff FEM
diagnostics; they were not copied or mocked.  The scientific invariants remain
the accepted result:

| Quantity | Task 11 accepted value before | Regenerated value |
| --- | ---: | ---: |
| principal TE `n_eff` | `1.5055011144291677` | `1.5055011144291677` |
| retained TM `n_eff` | `1.4885914803534228` | `1.4885914803534228` |
| principal `beta` (rad/um) | `6.10280160137022` | `6.10280160137022` |
| guided probability | `0.8833489798980676` | `0.8833489798980672` |
| mesh drift | `2.070075058349108e-4` | `2.0700750583468874e-4` |
| domain drift | `3.909110936795024e-5` | `3.909110936861637e-5` |
| order drift | `4.379441249200422e-4` | `4.3794412491870993e-4` |
| minimum tracking | `0.9849167982351068` | `0.9849167982351072` |
| closure error | `0` | `0` |

All differences not exactly zero are at floating-point roundoff scale; all
seven gates remain passed.  The three realized corner areas remain exactly
`[0.2, 0.19909011904469595, 0.19431324402934963] um^2`, and pointwise corner
convergence remains explicitly `not_claimed`.

### Focused verification and parallel-transition boundary

```text
ConvergencePublicationTest: Ran 2 tests in 0.139s, OK
full Task 8 / 1D focused:    Ran 21 tests in 23.084s, OK
shared plot/artifact tests:  Ran 23 tests in 1.463s, OK
accepted science + README:   Ran 2 tests in 0.166s, OK
environment structure:       Ran 14 tests in 0.021s, OK
```

The full shared accepted module was also run.  Its scientific and README tests
passed, while its exact-format method retained two known parallel-transition
failures for 1C and 1D: regenerated accepted JSON truthfully records the
current `implemented` baseline file hash (`7AB580...` for 1D), but the
prohibited shared test still expects the pre-transition `planned` file hash
(`6BA5DC...` for 1D).  This is a controller-owned shared-test transition and
was not hidden by editing `test_accepted_experiments.py`.  Per instruction, no
full canonical run was started while 1C and 2A corrections were in flight.

Protected root/1A hashes remain exact:

```text
notes.md                         55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
generate_1a_figures.py           7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
accepted 1a_results.json         C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
1D baseline_parameters.json     7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
```

Fresh recursive audits found no `.work-*`, `.staging-*`, `.backup-*`, or
Task-11 1D test residue, and no PNG/NPZ/MSH/result JSON in the 1D source tree.
Current changed source hashes before this report's final hash are:

```text
run_1d.py       34B7778FABAAAD6EE025DDDCD0E1133C45B73C71B5C0B568CD533ECA70879AC2
test_run_1d.py  8EA2AEDDA8246B0AD429DC892CEE2DB937F5A1EB1EE04C050C9DE6CF0A9F10C7
source README   549303606CF026248385226D15D5403462531D8D342AB2E974D9E6FDDF2A3F69
```

Python compilation of the changed driver and test exited `0`.  An independent
child-review slot was requested after verification but the thread limit was
already occupied by the parallel review work.  Per the controller's fallback,
an exact read-only review package was therefore created at:

```text
snapshots/task-11-1d-convergence-review/review-manifest.md
snapshots/task-11-1d-convergence-review/run_1d.diff
snapshots/task-11-1d-convergence-review/test_run_1d.diff
snapshots/task-11-1d-convergence-review/source-README.diff
snapshots/task-11-1d-convergence-review/task-8-report.diff
```

The manifest records exact before/live/diff hashes, both asset inventories,
the frozen baseline hash, focused evidence, scope exclusions, and seven
scientific/visual/preservation questions for controller or later independent
review.  The package-creation live report hash was
`42477C67B6268FFD3A4471FFB2A056DB9FF7DDEA0649920F5EE470EEE778C3C4`;
this review-package appendix is the only later report addition.

Final post-package controller-handoff verification was fresh:

```text
full focused 1D: Ran 21 tests in 23.408s, OK
TASK11_1D_FINAL_FOCUSED_EXIT_CODE=0
py_compile run_1d.py test_run_1d.py: exit 0
TASK11_1D_FINAL_PYCOMPILE_EXIT_CODE=0
accepted asset count: 10; subdirectories: 0
temporary/staging residue: 0
result artifacts in source tree: 0
```

The final hashes remained identical to the review-package values for the
driver, test, source README, baseline, convergence PNG, and results JSON.  The
task is released for controller review; the shared accepted-hash transition
and later complete-suite decision remain controller-owned.
