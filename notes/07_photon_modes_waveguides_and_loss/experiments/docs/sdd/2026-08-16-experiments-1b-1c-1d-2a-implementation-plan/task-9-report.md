# Task 9 implementation report — Experiment 2A

## Scope and files

Task 9 implements the uniform two-waveguide global-supermode, localized-basis,
and lossless transfer workflow without publishing production assets or changing
the frozen `planned` parameter record. The task files are:

```text
experiments/ch02_two_waveguides/__init__.py
experiments/ch02_two_waveguides/uniform_pair/__init__.py
experiments/ch02_two_waveguides/uniform_pair/run_2a.py
experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py
```

Recursive discovery demonstrated that both package markers were required. The
pre-existing scaffold inventory guard was modified only to allow these exact
three names inside `uniform_pair`:

```text
__init__.py
run_2a.py
test_run_2a.py
```

That narrow allowance is the only modification outside the two-waveguide
source tree:

```text
experiments/test_environment_structure.py
```

No shared scientific module, root note, 1A source/asset, 1B/1C/1D source,
frozen 2A record, README, or real 2A asset was edited.

## Strict RED evidence

The behavioral suite was created before `run_2a.py`. The exact focused command
first proved the discovery gap:

```text
python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test_run_2a.py -v

Ran 0 tests in 0.000s
NO TESTS RAN
```

Adding the leaf marker alone still produced zero discovered tests. Adding the
minimal `ch02_two_waveguides` marker made discovery reach the test and fail for
the intended absent implementation:

```text
ImportError: cannot import name 'run_2a' from
experiments.ch02_two_waveguides.uniform_pair

Ran 1 test in 0.000s
FAILED (errors=1)
```

The marker and test then made the scaffold guard fail on the new names:

```text
test_planned_directories_contain_only_declared_sources_and_remain_planned ... FAIL

relative paths included:
README.md, .gitkeep, baseline_parameters.json,
__init__.py, test_run_2a.py

Ran 12 tests in 0.021s
FAILED (failures=1)
```

After the narrow allowance, the same structure suite passed:

```text
Ran 12 tests in 0.018s
OK
```

The first real-FEM GREEN attempt deliberately exercised the actual solver and
exposed the initial parity operator rather than accepting an eigenvalue-order
fallback:

```text
ConvergenceError:
Experiment 2A could not identify an unambiguous quasi-TE even/odd supermode pair
```

Direct field diagnostics showed the real quasi-TE candidates had dominant
component mirror correlations of opposite sign, while an H(curl) coefficient
projection introduced basis-orientation signs. The corrected selector evaluates
all six physical field components on one symmetric coordinate grid, applies
polar-vector reflection to E and axial-vector reflection to H, normalizes E and
H correlations separately, and averages them. This preserves signed full-vector
parity without using eigenvalue order.

The first algebra run reached the intended specialized gate and failed:

```text
full_global_vs_reduced_discrepancy:
0.0072146232702639127 < 0.001
```

The root cause was using a measured-Gram correction to redefine the approved
coefficient transformation over a long propagation length. The approved
convention is exactly

```text
B_local = C^H diag(beta_plus, beta_minus) C.
```

The implementation now uses that exact matrix for evolution and retains the
shared Gram-aware projection as a separately exported diagnostic. The measured
Gram is independently gated. The resulting full-global versus reduced
discrepancy is `3.7123982485714836e-14`.

The artifact writer then rejected two extra top-level JSON members, proving the
shared exact schema was still enforced:

```text
ValueError: results JSON members differ:
missing=[], extra=['isolated_guides', 'localized_basis']
```

The records were placed under existing schema members (`inputs` and `source`),
not by weakening the shared schema. A final RED required explicit
`beta_plus_per_um`, `beta_minus_per_um`, `delta_beta_per_um`, and both complex
global-to-local and reduced evolution arrays. It failed first with:

```text
KeyError: 'delta_beta_per_um'
```

The minimal implementation added those named values to JSON and the two
evolution arrays to NPZ; the focused subtest then passed.

## Implemented scientific workflow

The external record is checked against an immutable embedded reviewed contract
before temporary work. Exact built-in integer controls are required for order,
requested candidates, and spectral samples. Unsupported guide identities,
offsets, orientation/height/index mismatch, material labels/models, anisotropy,
absorption, PML, solver tolerance, source guide/polarization, malformed source
amplitudes, changed units, status, solver declaration, and any other external
record change are rejected before meshing.

The pair inherits the reviewed 1C guide convention directly:

```text
guide width x height      0.66 x 0.30 um
core / cladding index     2.00 / 1.44
baseline edge gap         0.30 um
wavelength                1.55 um
isolated source waists    0.45 x 0.30 um
isolated source Jones     (1+0j, 0+0j)
pair domain               5 x 4 um (scaled by profile)
```

`reproduce_isolated_guides` creates two independent one-core meshes and real
FEMWELL solves. It does not copy one result into the other. Each case also
constructs the exact centred, quasi-TE, finite-window, unit-forward-power 1C
Gaussian source.

The global pair uses distinct `core_a`, `core_b`, and `cladding` material cells.
Bulk core and gap/interface targets are independent and the observed mesh-size
statistics are serialized. FEMWELL solves the requested candidate set and
phase-fixes every mode against `core_a`. The selector first requires bound,
positive-power, quasi-TE classification; then it requires signed normalized
full-vector mirror overlap. Missing or ambiguous parity raises instead of
falling back to beta order.

The localized transformation is the complete complex Hadamard map applied to
both E and H fields. The output includes:

```text
global Gram G
localized transformation C
localized Gram C^H G C
B_local = C^H diag(beta_plus,beta_minus) C
beta_A, beta_B, signed kappa, delta, nonnegative Omega
isolated-to-onsite discrepancy
two-state basis residual
global-to-local and reduced complex evolution
full-global versus reduced discrepancy
derived 50:50, peak-transfer, and full-transfer lengths
maximum transferable power
```

Detuned matrices report maximum transferable power and generalized Rabi
frequency. A full-transfer length is `null` when maximum transfer is below one;
it is never invented. A standalone exact synthetic test checks symmetric and
detuned `delta`, `Omega`, maximum-transfer, 50:50, and full-transfer formulas.
A separate deliberately perturbed Gram matrix is rejected.

The localized channel ledger reports only:

```text
desired guide power
unwanted guided power
leaky_or_radiative_probability
absorption
numerical residual
closure
```

Neither unrepresented probability nor a numerical residual is labelled as
propagation loss. The driver makes no 2B reflection, scattering, or insertion-
loss claim.

Cross-mesh branch tracking L2-projects the complete complex E/H fields onto a
physically common contained domain, measures and records retained self-power,
normalizes both sides, and calls the shared Hungarian full-vector overlap
assignment. Numerical overlap below `0.80` is rejected even if metadata says
`accepted=True`. Symmetric rebuilt points must also retain unambiguous signed
parity.

## Exact sampling and solve/reuse policy

The implemented production policy is:

```text
relative frequencies  [-5,-3.75,-2.5,-1.25,0,1.25,2.5,3.75,5]e-4
reported full span     1e-3
edge gaps              [0.25,0.30,0.40,0.60,0.80] um
guide-B width mismatch [-0.04,0,0.04] um
wavelengths            [1.50,1.55,1.60] um
relative phases        [0,pi/2,pi]
mesh scales            [1.50,1.00,0.75]
domain scales          [0.80,1.00,1.25]
accepted arrays        mesh 0.75, domain 1.00
enlargement gate       domain 1.25
order spot check       order 2 versus order 1 at 1.00 / 1.00
```

Every gap, mismatch, and wavelength point rebuilds geometry, mesh, and modes,
then tracks both branches. Phase points reuse the accepted global/localized
basis and use `(1, exp(i phase))/sqrt(2)`. Baseline, device, wavelength, and
spectral inputs use `(1,0)`. The production carrier reuses the accepted modes;
exactly eight nonzero frequency offsets rebuild.

The test profile uses the real solver, six internal candidates, order 1,
resolution scale `2.0`, domain scale `0.80`, one carrier, and one off-baseline
point in every sweep family. Its status is always `test`, never `accepted`.

## Independent real test-profile metrics

The final independent evidence run used a temporary Notes 7 output directory
and cleaned it afterward. The isolated solves were:

```text
guide A: n_eff 1.5120807107143086, beta 6.129473099890201 rad/um
         power error 0, residual 1.1085984963630034e-14
guide B: n_eff 1.5120807107143088, beta 6.129473099890202 rad/um
         power error 2.220446049250313e-16
         residual 1.1594306158037979e-14
absolute n_eff difference: 2.220446049250313e-16 < 1e-3
```

Each independent isolated mesh had 656 triangles, 136 core cells, and 520
cladding cells. Each Gaussian source reopened with unit power.

The accepted reduced pair mesh had:

```text
domain bounds              [-2.0,-1.6,2.0,1.6] um
triangles                  1122
core_a / core_b cells      136 / 136
cladding cells             850
measured edge gap          0.30 um
bulk target / observed p95 0.12 / 0.12429122134679156 um
interface target / max     0.06 / 0.055000000000000215 um
cladding target / p95      0.40 / 0.40966723281217 um
```

The selected full-vector branches were:

```text
physical-vector even:
  mode index 2
  n_eff 1.4739821519929925
  beta_plus 5.97503419383698 rad/um
  mirror overlap +0.9992489977050334
  power error 2.220446049250313e-16
  residual 1.3593801301739377e-14
  integrated signed longitudinal power 1.0000000000000002

physical-vector odd:
  mode index 0
  n_eff 1.542413509819938
  beta_minus 6.252432195158666 rad/um
  mirror overlap -0.9994239645830499
  power error 0
  residual 1.2803276654681356e-14
  integrated signed longitudinal power 1.0
```

Both reference-core phase integrals were positive real to numerical precision.
Because the parity label transforms E as a polar vector and H as an axial
vector, `beta_plus < beta_minus` here and the exported coupling is consistently
negative. No absolute value silently replaces its sign.

The measured complex matrices were:

```text
G = [[1.0000000000000002,
      -0.00016367486078483137 + 2.004438943610256e-20j],
     [-0.00016367486078483137 - 2.004438943610256e-20j,
      1.0]]

C = [[ 0.7071067811865475,  0.7071067811865475],
     [ 0.7071067811865475, -0.7071067811865475]]

G_local = [[0.999836325139215,
            8.273015976952466e-17 - 2.0044389436102553e-20j],
           [3.906100758273406e-17 + 2.0044389436102553e-20j,
            1.0001636748607847]]

B_local [rad/um] =
    [[6.113733194497822,   -0.13869900066084295],
     [-0.13869900066084295, 6.113733194497822]]
```

Derived baseline values were:

```text
beta_A = beta_B             6.113733194497822 rad/um
signed kappa                -0.13869900066084295 rad/um
delta                       0
Omega                       0.13869900066084295 rad/um
maximum transferable power 1.0
L_50_50                     5.662608668089557 um
full/peak transfer length   11.325217336179112 um
isolated-to-onsite delta    0.015739905392379683 rad/um
```

The isolated-to-onsite value is reported as a discrepancy, not a physical loss
or a gate that was never approved.

All final decisions passed:

```text
mesh n_eff drift                    4.901537442332238e-4 < 1e-3
domain n_eff drift                  8.860214579089476e-4 < 1e-3
maximum power error                 2.220446049250313e-16 < 1e-6
maximum eigenpair residual          3.359010928046271e-14 < 1e-8
minimum tracked overlap             0.996172396253967 >= 0.80
maximum closure error               0 < 1e-3
localized Gram deviation            2.3147120794144167e-4 < 1e-3
two-state basis residual            1.778802096446053e-16 < 1e-3
full-global/reduced discrepancy     3.7123982485714836e-14 < 1e-3
```

Sweep tracking and retained common-basis minima were:

```text
family                 tracking minimum       retained-power minimum
edge gap               0.996172396253967      0.994204621019956
width mismatch         0.9967867750003212     0.9963605848619672
wavelength             0.9979644656769411     0.9999999999999998
```

The initial channel ledger closed exactly:

```text
desired 1.0, unwanted 0.0, leaky/radiative 0.0,
absorption 0.0, numerical residual 0.0, closure 1.0
```

## Artifact and rollback evidence

The temporary real run produced and reopened this exact inventory:

```text
2a_geometry.png
2a_global_supermodes.png
2a_localized_basis.png
2a_transfer.png
2a_gap_wavelength_sweeps.png
2a_convergence.png
2a_results.json
2a_fields.npz
2a_mesh.msh
```

The evidence-run SHA-256 values were:

```text
2a_geometry.png                c6e853c504cf69685e3385d75c74644e4b4bcde074f4055ef1963c4c4ef65815
2a_global_supermodes.png       2f22c6ba58f635080209042e66c77fc34627fb8dd54d01279534a46d1264ccc2
2a_localized_basis.png         1f1fe09a6b0d6a8cc4fc0dac23ef0cb35f4e36a5158e8a437a32ef81282159d6
2a_transfer.png                7eadef28fd01c82fe0d731cd30a1f9205a1f00b8280f7fe8b6f28b480de54b77
2a_gap_wavelength_sweeps.png   92f02f5c7ad622e1929f3fd373ba7734848e23013c74c5f71c5108c8ecc84d03
2a_convergence.png             fcd465c994c23e7d1a7172471e58d6491f9b806032c789e491badf8ea1aaa240
2a_results.json                a95b779d2e6d5557d7192c240506586f285e80bb78ef49ab1937eca2c3a56c3a
2a_fields.npz                  b3070cc9e20b4839f62f699814708d160476c05565d81c71c58e1e66eafc7d9f
2a_mesh.msh                    64c2425de98e89e0fb14ba60a86b4853822dba61b8b2ccd141a3543240674b66
```

The failure-injection test copied this exact nine-file inventory to a second
temporary directory, forced the shared tracker to return `accepted=True` at
overlap `0.79`, and observed:

```text
ConvergenceError: tracked_overlap: 0.79 >= 0.8 required
```

Every pre-existing file hash remained identical. The directory contained only
the original nine names afterward; no `.work-*`, staging, or backup residue
remained. The successful temporary evidence directory was also cleaned.

The real 2A asset directory still contains exactly one file:

```text
assets/experiments/ch02/uniform_pair/README.md
```

No Task 9 test-profile or production artifact was published there.

## Fresh verification evidence

Final compilation:

```text
python -m py_compile \
  experiments/ch02_two_waveguides/__init__.py \
  experiments/ch02_two_waveguides/uniform_pair/__init__.py \
  experiments/ch02_two_waveguides/uniform_pair/run_2a.py \
  experiments/ch02_two_waveguides/uniform_pair/test_run_2a.py

exit code 0
```

Final focused command:

```text
python -m unittest discover \
  -s notes/07_photon_modes_waveguides_and_loss \
  -p test_run_2a.py -v

Ran 13 tests in 43.556s
OK
```

Final canonical Notes 7 discovery:

```text
python -m unittest discover \
  -s notes/07_photon_modes_waveguides_and_loss \
  -p test_*.py

Ran 150 tests in 69.030s
OK
```

## Preservation evidence

The final protected hashes are:

```text
notes.md                       55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md            AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py         7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
run_1b.py                      FDD870FAAE29D0FD8EF0E21E91279A1AA139B831A318AE199CBF003FFDDF0D1C
run_1c.py                      657C54F3C8C01F73246159E851A6DE3FD1D1811AADF8A5885123FD7132DA87BD
run_1d.py                      7A3540E55F846358BBFC832E53FD3D2C5D9A4961899FEB14EE8DC949AA0095EB
2A baseline_parameters.json    D13CC250C5CF48CAB9F6783F9331CAE907D89F65AB46B621654E35F3B972603E
2A real-asset README.md         E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7
```

The two root-note hashes match the earlier Task 8 preservation checkpoint.
The 1A generator hash also matches Task 8. The 2A baseline still reports:

```text
status = planned
```

## Limitations retained honestly

- These numbers are reduced real-solver test-profile evidence, not production
  accepted arrays or published results.
- The physical-vector parity convention is explicit; it is not interchangeable
  with inspecting only the dominant scalar Ex component.
- The finite retained two-supermode algebra is valid only after the recorded
  Gram, basis, evolution, tracking, convergence, and closure gates pass.
- Width-detuned points use the tracked two-branch Hadamard localized basis and
  report maximum transferable power; they do not claim complete transfer when
  detuning forbids it.
- This uniform cross-section calculation does not solve 2B, reflection,
  scattering, finite launch interfaces, insertion loss, material absorption,
  PML leakage, or a resolved radiation continuum.
- Production execution and real asset publication remain Task 10 work.

## Fix Round 1 — amended independent-review remediation (2026-08-17)

This appendix supersedes the earlier report's localized-basis construction,
width-mismatch interpretation, specialized-gate evidence, artifact hashes, and
verification counts. The frozen inputs, parity selection, meshing, tracking,
publication policy, and protected-file evidence above remain applicable.

### Review findings and pre-change snapshot

The independent review returned no Critical findings and three Important
findings:

1. Width mismatch used a fixed Hadamard transformation and baseline isolated
   betas, forcing zero detuning, unit maximum transfer, and an invented full-
   transfer length.
2. The prior basis and evolution checks were algebraic identities rather than
   independent physical checks.
3. Rebuilt gap, mismatch, and wavelength points discarded the specialized
   localized gates.

Before changing production, tests, or this report, exact snapshots were made
under `snapshots/task-9-fix-1-before`. The manifest records the source byte
hashes at the checkpoint and the apply-patch-normalized snapshot hashes:

```text
source run_2a.py          32D12108585321E72FEE799E8607E8E009F906C7231B8363D42891B71404739D
snapshot run_2a.py        4A4FA664D1AEDD7C63768DFD15711604F1E32DD43C4577940C4250AB9EF21052
source test_run_2a.py     68445B3A728341D2D4D6D13F0A973625874C32307204EE44FCDB50AA763535D5
snapshot test_run_2a.py   AB195DE24730B714F59D35ABA7EA393CB3FB5D55DC7B2F9D76C8B7A251682797
source task-9-report.md    8B87D071279ED463568320F256ADCE1327F5BB9210EFB0C503E603074CF0CF87
snapshot task-9-report.md  6E9A1AEBB1B4F7E3979CDA9BA3168D1615CA7B0F0D4F4CED33F33E563A0365B3
```

The manifest also proves CRLF/LF-normalized content equality for every
snapshot.

### Authentic RED and amended feasibility evidence

The first Round 1 behavioral tests failed on the absent measured-target API:

```text
TypeError: localized_matrix_analysis() got an unexpected keyword argument
'fem_A'
TypeError: localized_matrix_analysis() got an unexpected keyword argument
'symmetric'

Ran 4 tests; 1 passed, 3 errors
```

The original direct isolated-target reconstruction gate then reached a genuine
real-FEM feasibility stop:

```text
physical_target_basis_residual  0.21481612083274293  (required < 0.001)
retained common-basis powers    [0.99189314, 0.99074174]
two-supermode captured powers   [0.98580093, 0.98573186]
per-guide residual powers       [0.01419907, 0.21481612]
projection condition            2.643353968813088
```

No threshold was weakened. The reviewer amended the remediation: isolated-
target retention, capture, fidelity, condition, and irreducible residual are
honest diagnostics, not acceptance gates. The independent FEM generalized-
operator residual is the approved basis gate.

A later focused RED exposed residual numerical asymmetry in the exactly
symmetric case:

```text
length_full_transfer_um = None
numerical delta ~= -5.4e-6 rad/um
Ran 16 tests in 221.275s; 15 passed, 1 error
```

The exact-symmetry K2 projection now applies guide-swap averaging and still
passes the independently reassembled FEM residual. Mismatched cases receive no
such averaging.

### Corrected physical localization and independent operator gate

Each pair case independently rebuilds and solves its actual isolated guide A
and guide B at that case's wavelength, material, domain, mesh scale, order, and
width. The isolated E/H targets are L2-projected to the pair's physical FEM
basis, and normalized full-vector power overlaps form `M`. With measured global
power Gram matrix `G`, the implementation uses symmetric Löwdin localization:

```text
P = G^-1 M
S = P^H G P
C = P S^-1/2
C^H G C = I
```

`S^-1/2` is the positive-Hermitian inverse square root with explicit finite-
rank and conditioning checks. The construction is order independent. Tests
prove covariance under global-mode permutation and that swapping target
columns only swaps guide labels. Exactly symmetric cases first average the two
measured target columns in their measured even/odd representation, including
the measured target-swap phase; the parity/Hadamard limit is recovered. No
Hadamard transformation is forced for a mismatch.

The basis residual is independently reassembled from FEMWELL's generalized
electric eigenproblem. The implementation reproduces the longitudinal scaling
used by `common.fem_modes` exactly, forms scaled global eigenvectors `X` and
localized vectors `Y=X C`, and computes:

```text
S_FE = Y^H B_FE Y
K2   = S_FE^-1 Y^H A_FE Y
r    = ||A_FE Y - B_FE Y K2||_F /
       (||A_FE Y||_F + ||B_FE Y K2||_F)
```

It validates the positive spectrum, lossless metric Hermiticity, and positive
matrix-square-root residual. `B_local` is obtained from the positive matrix
square root of `K2`, then expressed with a real signed-kappa convention. The
full path evolves global coefficients with `exp(i beta z)` and reprojects via
the measured Gram dual; the reduced path independently uses
`exp(i B_local z)`. Deterministic K2 and reduced-B perturbations each exceed
`1e-3` and fail their respective gates.

All mesh/domain/order points, every rebuilt gap/mismatch/wavelength point, and
every carrier/off-carrier spectral sample enforce and serialize exactly:

```text
localized_gram_deviation
two_state_basis_residual
full_global_vs_reduced_discrepancy
```

### Fresh real-FEM evidence

The accepted reduced test-profile case reports:

```text
global Gram deviation                   2.3147120794173116e-4
target projection condition             2.643353968813087
target captured powers                  [0.9858009341037792,
                                         0.9857318598773330]
target residual powers                  [0.06677695348057588,
                                         0.06766553800587716]
irreducible target diagnostic            0.06766553800587716 (not a gate)
two-state FEM basis residual             3.7713999985584812e-6
lossless metric-Hermitian residual       2.439783603227165e-5
positive square-root residual            1.2804215150236705e-15
full-global/reduced discrepancy          1.6827174942409359e-4
beta_A, beta_B                           6.113733194458043,
                                         6.113733194458047 rad/um
signed kappa                             +0.1386990024140468 rad/um
delta                                    -1.7763568394002505e-15 rad/um
Omega                                    0.1386990024140468 rad/um
maximum transferable power              1.0
L_50_50                                  5.662608596512204 um
full-transfer length                     11.325217193024406 um
```

The accepted isolated solves are genuinely separate meshes. Their principal
quasi-TE values are `1.5122787460212783` and `1.5122852501364867`; the absolute
`n_eff` difference is `6.5041152084e-6 < 1e-3`. Each mesh has 748 triangles,
136 core cells, and 612 cladding cells.

The required real `+0.04 um` width-mismatch regression reports:

```text
guide A / B widths                       0.66 / 0.70 um
isolated n_eff A / B                     1.5122787460212794 /
                                         1.5209046716266330
signed kappa                             +0.13359220274611033 rad/um
delta                                    -0.01587689030570605 rad/um
Omega                                    0.1345323465949259 rad/um
maximum transferable power              0.9860723625392792
L_50_50                                  5.890483563829241 um
full-transfer length                     null
target captured powers                  [0.9858910111316086,
                                         0.9887769122334318]
two-state FEM basis residual             1.3505434720969069e-14
full-global/reduced discrepancy          1.9458940401842183e-4
```

Its three serialized localized gates all pass. The overall real-run tracking
minimum is `0.996172396253967`. The accepted pair mesh remains 1122 triangles
with 136/136/850 core-A/core-B/cladding cells and measured `0.30 um` gap.

### Rollback, inventory, and fresh artifact evidence

Failure injection now covers all three specialized gates at the actual rebuilt
`+0.04 um` case. Each injection raises before staging and preserves every byte
of a prior exact nine-file inventory; no work, staging, or backup residue
remains. The fresh successful temporary-run hashes were:

```text
2a_geometry.png                c6e853c504cf69685e3385d75c74644e4b4bcde074f4055ef1963c4c4ef65815
2a_global_supermodes.png       2f22c6ba58f635080209042e66c77fc34627fb8dd54d01279534a46d1264ccc2
2a_localized_basis.png         b97a0cfb4e31cbd0cf06b2b626d83e18e1c9c80f8de8c1c4e73c162f3cceafca
2a_transfer.png                7eadef28fd01c82fe0d731cd30a1f9205a1f00b8280f7fe8b6f28b480de54b77
2a_gap_wavelength_sweeps.png   3aed48ad8d8847da7a56dcf86e43d724993e32f67a3932525706f35d42722886
2a_convergence.png             fcd465c994c23e7d1a7172471e58d6491f9b806032c789e491badf8ea1aaa240
2a_results.json                fff0e1f43cbb7e228fec0d0df5b3ec9a0a8c7698adbdff35bc79dd414c6a4d17
2a_fields.npz                  71ddd5b6ae15e8e8b15fa70889b4ec1c2e90f12a5f5d126af95e84540f6fcf12
2a_mesh.msh                    64c2425de98e89e0fb14ba60a86b4853822dba61b8b2ccd141a3543240674b66
```

The real asset directory remains README-only and the frozen 2A record remains
`planned`.

### Deferred Minor findings (verbatim)

The following independent-review Minor findings were explicitly deferred and
were not fixed in Round 1:

```text
(a) report says Gram-aware projected matrix is separately exported, but
`gram_metric_projected_B_local_per_um` and `B_local_raw_per_um` are internal
and omitted from JSON/NPZ; export later or correct report.

(b) `length_peak_transfer_um` remains finite when kappa=0 but detuning nonzero
although no transfer occurs.
```

The first statement in the earlier report is superseded: no claim is made here
that those internal matrices are separately exported.

### Verification status

Fresh focused verification after all scientific corrections:

```text
python -m unittest experiments.ch02_two_waveguides.uniform_pair.test_run_2a -v

Ran 16 tests in 221.991s
OK
```

Fresh canonical Notes 7 discovery:

```text
python -m unittest discover \
  -s notes/07_photon_modes_waveguides_and_loss \
  -p test_*.py

Ran 153 tests in 247.830s
OK
```

Fresh compilation of both package markers, `run_2a.py`, and `test_run_2a.py`
completed with exit code 0. Final preservation hashes remained identical to
the protected checkpoint values listed above; the real 2A asset directory
contained only `README.md`, and the frozen record still reported `planned`.

## Production-entry fix (2026-08-17)

Task 10's exact direct file-path command exposed a packaging defect before any
2A numerical work:

```text
run_2a.py line 32
ModuleNotFoundError: No module named 'experiments'
exit code 1
```

This fix changes only direct-script import bootstrapping and its Task 9 tests.
It does not change the 2A scientific calculation, frozen record, publication
status, shared modules, or real assets.

### Pre-change snapshots

Before production, test, or report edits, `apply_patch` created the exact
checkpoint `snapshots/task-9-production-entry-fix-before`. Source and snapshot
contents compared equal and had these SHA-256 values:

```text
run_2a.py       D562016380BD0AF2BE04F5059F12B7EFF626519D9B5F447530B1E749EEDEF44A
test_run_2a.py  765590637068D56A35551712766EBE403216137F659F523271598164019FE16E
task-9-report   7BA19731850880E7880F1A281F0278BE79797DB34053A2C0482FEE02005C974A
```

### Strict direct-entry RED

Three subprocess/bootstrap regressions were added before implementation. The
authentic RED was:

```text
clean PYTHONPATH direct --help:
  ModuleNotFoundError: No module named 'experiments'

shadow-first PYTHONPATH:
  RuntimeError: shadow experiments package imported

package-import/no-op test:
  AttributeError: no _bootstrap_direct_execution_imports

Ran 3 tests in 1.537s
FAILED (failures=2, errors=1)
```

The real test fixture was then routed through the exact direct subprocess so
the new process-level regression reuses the existing one-time FEM output
instead of adding a duplicate solver run.

### Minimal direct-only bootstrap

Before the first third-party or `experiments` import, direct execution now:

1. resolves `run_2a.py` and validates the exact ancestry
   `uniform_pair/ch02_two_waveguides/experiments/07_photon_modes_waveguides_and_loss/notes`;
2. validates the `experiments`, `ch02_two_waveguides`, and `uniform_pair`
   package markers;
3. calculates lexical keys only for absolute path entries with
   `normcase(normpath(...))`, without following caller paths;
4. removes every lexically equivalent Notes root, preserving unrelated
   relative and absolute entries in their original order; and
5. inserts the canonical validated Notes root at `sys.path[0]`.

Package imports return before inspecting ancestry or mutating `sys.path`.
Tests invoke the absolute driver from both the workspace and an unrelated
shadow directory, so the behavior does not depend on the current directory.

### Direct CLI and focused GREEN

The exact clean-`PYTHONPATH` real CLI used:

```text
python <absolute run_2a.py> \
  --parameters <absolute baseline_parameters.json> \
  --output-dir <temporary Notes 7 directory> \
  --profile test
```

It completed without mocking the eigensolver, produced and reopened the exact
nine-file 2A inventory, serialized top-level `status=test`, and retained
`inputs.parameter_status=planned`. The selected verification completed in
`62.557s`.

Fresh bootstrap compatibility across the accepted 1B/1C/1D patterns and the
new 2A pattern passed:

```text
Ran 9 tests in 12.169s
OK
```

Fresh full Task 9 focused verification passed:

```text
python -m unittest \
  experiments.ch02_two_waveguides.uniform_pair.test_run_2a -v

Ran 19 tests in 225.701s
OK
```

Fresh `py_compile` of `run_2a.py` and `test_run_2a.py` exited 0.

### Canonical transition evidence

Canonical discovery was run rather than skipped:

```text
python -m unittest discover \
  -s notes/07_photon_modes_waveguides_and_loss \
  -p test_*.py

Ran 153 tests in 255.801s
FAILED (failures=12, errors=1)
```

The complete failure set is the controller-authorized Task 10 transition and
contains no 2A or Task 9 failure:

- 1B and 1C implementation-era tests still expect `planned` inputs and
  README-only asset directories after Task 10 accepted/published them;
- 1D implementation-era tests and setup still require its frozen `planned`
  record after Task 10 changed it to `implemented`;
- shared baseline/scaffold tests still require 1B/1C/1D to be `planned` and
  unpublished.

These Task 10-owned transient failures were documented and not altered by
Task 9.

### Independent review and preservation

An independent child review compared the exact snapshot/live diff and returned:

```text
APPROVED — no Critical, Important, or Minor findings.
```

The reviewer independently verified:

```text
DirectEntryBootstrapTest             3/3 passed in 1.944s
exact real direct CLI/inventory      1/1 passed in 65.282s
run_2a.py diff                       bootstrap only
test_run_2a.py diff                  subprocess/bootstrap tests and fixture route
task-9-report.md at review           byte-identical to its pre-fix snapshot
```

The review also confirmed the 2A record remains `planned`, the real 2A asset
directory remains the single 178-byte `README.md`, protected hashes match, and
no temporary work/staging/backup residue remains. Task 10 may resume 2A only
after its controller reruns the direct focused verification.

## Post-acceptance status-contract fix (2026-08-17)

After Task 10 validly published 2A, the canonical baseline lifecycle status
became `implemented`. The immutable external record embedded in `run_2a.py`
still included the historical `planned` value, so documented reproduction was
rejected before FEM. This fix separates only the lifecycle status from the
otherwise complete immutable scientific contract.

### Pre-change snapshots

Before status-fix production, test, or report edits, `apply_patch` created
`snapshots/task-9-status-contract-fix-before`. Source and snapshot contents
compared equal at the checkpoint:

```text
run_2a.py       B7DF28C06C34852D0C805CFEE37254C5BA9C25231B117ACC0E961C1135CEE451
test_run_2a.py  396BDF179C6D64956411AA98EB71EB17B5E7E4B1AD8B19A223EA5E19F1E45CF6
task-9-report   3F3FBD7165BF07A7C8038994467665642AD29A7D0FA31183674B699C26679AAC
```

### Strict status-contract RED

The first corrected behavioral run proved that the exact `planned` record
passed but the exact canonical `implemented` record failed:

```text
ValueError:
Experiment 2A external parameters must exactly match the frozen planned baseline

invalid/missing statuses and every ordinary non-status leaf mutation:
passed rejection-before-work checks

Ran 2 tests in 2.545s
FAILED (errors=1)
```

The initial minimal Task 8 pattern admitted only exact string statuses
`planned|implemented`, normalized that one key to the historical approved value,
and compared the remaining record. Targeted tests then passed.

Independent review found an Important Python-equality gap: mapping equality
treats JSON numeric values `0.0`, `0`, and `false` as equal. Fresh probes changed
the float `geometry.lateral_offset.value` to integer zero and Boolean false;
both incorrectly passed the scientific contract and reached temporary work.

Before correcting production again, the exhaustive regression was extended to
generate equality-equivalent numeric type substitutions for every Boolean,
integer, and integral-float non-status leaf. The authentic second RED was:

```text
12 integral-valued float leaves changed to integer values
all 12 reached the mocked temporary-work boundary

Ran 1 test in 1.023s
FAILED (failures=12)
```

### Final type-exact contract

The final validator:

1. runs the existing complete supported-physics checks;
2. requires `type(status) is str` and the exact value `planned` or
   `implemented`;
3. replaces only the comparable record's status with the historical approved
   status; and
4. compares the complete comparable and approved records through canonical
   JSON using `allow_nan=False`, compact separators, and sorted mapping keys.

Canonical JSON preserves scalar type distinctions (`0.0`, `0`, and `false`)
while remaining insensitive only to mapping key order. Tests cover both valid
statuses, invalid `test`, `accepted`, empty, non-string, and missing statuses,
ordinary mutation of every non-status leaf, and every equality-equivalent
numeric type substitution. The independent review counted 103 protected
non-status record leaves. Every rejection occurs before temporary work,
building, solving, or output.

### Real implemented-baseline and verification evidence

The existing clean-`PYTHONPATH`, direct file-path CLI fixture ran the authentic
real FEM test profile against the canonical implemented baseline. It produced
and reopened exactly nine temporary artifacts and serialized:

```text
top-level result status             test
inputs.parameter_status             implemented
```

Independent execution passed in `65.057s`; no eigensolver or algebra was
mocked.

Fresh final focused verification after the type-exact correction:

```text
python -m unittest \
  experiments.ch02_two_waveguides.uniform_pair.test_run_2a -v

Ran 20 tests in 226.144s
OK
```

The updated shared acceptance compatibility set also passed:

```text
common baseline contract
implemented environment/source/asset inventories
Task 8 lifecycle-status compatibility

Ran 20 tests in 0.078s
OK
```

Fresh final canonical discovery was fully clean:

```text
python -m unittest discover \
  -s notes/07_photon_modes_waveguides_and_loss \
  -p test_*.py

Ran 173 tests in 277.167s
OK
```

Fresh `py_compile` of `run_2a.py` and `test_run_2a.py` exited 0.

### Independent review and production preservation

After the type-exact fix, the independent reviewer returned:

```text
APPROVED — no remaining Critical, Important, or Minor findings.
```

The reviewer independently verified the previously accepted integer/Boolean
probes now reject, frozen-contract tests passed 4/4 in `0.549s`, the real direct
CLI passed, the full focused suite passed, snapshot hashes remained intact,
and the diff is limited to status-only normalization/type-exact comparison and
its regressions.

Task 9 did not republish production, change lifecycle status, edit shared
modules, or alter production assets. The implemented baseline remained:

```text
baseline_parameters.json
553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

The production asset hashes and timestamps remained unchanged throughout this
fix:

```text
2a_convergence.png              BAFF34982E0FFD22BD174B742B086265AF4F0C7061942C95E2B0CAA4F7851359
2a_fields.npz                   6C166B4F217A4AB588AF79B8CB061F75ADE8BC109289882A3D44C8FC768CF2B1
2a_gap_wavelength_sweeps.png    92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                 153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png        BAAC39FFE8FF27EEAC7E916BA96A27E9DC8EBCE55325AB0DA92ABF2AB0AF7989
2a_localized_basis.png          3904AC05657EF394780121F2EF60F5AF2FEC587BCAA0FA18B4FD0EC079D94866
2a_mesh.msh                     FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                 E0C169E6EFBC79BBC8BEEFB735400CC32E6A4CDA1810728ABAEECD2C7D76CEEC
2a_transfer.png                 08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                       E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7
```

All Task 9 temporary, work, staging, and backup directories were removed by
normal teardown. Task 10 may resume only after controller focused verification.

## Task 11 Experiment 2A convergence-publication review fix (2026-08-17)

The Task 11 formal review requested changes because the accepted
`2a_convergence.png` title claimed mesh, domain, order, and localized-gate
evidence while `_write_figures` passed only mesh and domain arrays to the
common convergence plotter. The omitted accepted values were the order drift,
global Gram deviation, FEM two-state-basis residual, and conservative
full-vs-reduced evolution discrepancy.

### Apply-patch snapshots and pre-change preservation

Before changing a candidate source, test, report, or README,
`snapshots/task-11-2a-convergence-before` was created entirely through
`apply_patch`. Normalized text equality and then byte SHA-256 equality were
both verified against the live checkpoint:

```text
run_2a.py       E5C19B151E339F27515ADC14C1310BC229E244F57DEC688FF848EB2A2F54C4AB
test_run_2a.py  A547727C446A491E6DDE53C9CC224FA992B100643CAD21556AC67677C08CC76F
task-9-report   4F1846A33814B9829E70485946B99F93E0FC64D134AC2026434DDFD51A884C0F
asset README    E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7
baseline        553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

The snapshot manifest also records the exact ten-file pre-fix publication,
all accepted coupling/gate scalars, and protected-file hashes.

### Strict behavioral RED

The argument test exercises the real 2A figure assembler and replaces only
the unrelated plotting calls. It requires explicit dimensionless mesh,
domain, order, global-Gram, FEM-basis, and full/reduced series, plus their
`1e-3` gates. The content test renders the real common convergence plotter and
reopens the PNG metadata. Against the old production call, both failed for the
intended omissions:

```text
expected levels       (accepted metric, ideal zero)
actual levels         (level 0, level 1, level 2)
expected metadata     explicit global Gram/FEM/full-reduced/units/threshold
actual metadata       generic mesh/domain/order/localized claim

Ran 2 tests in 0.136s
FAILED (failures=2)
```

A third reduced-profile test prevents inventing an order drift from the one
order point that profile intentionally computes. It also failed authentically
because the old caption still claimed order evidence:

```text
Ran 1 test in 0.015s
FAILED (failures=1)
```

### Minimal plotting correction and GREEN

No mesh, eigensolver, parity, tracking, localized algebra, coupled-mode
formula, sweep, scalar, or gate calculation was changed. The 2A figure
assembler now passes:

```text
mesh Δn_eff [1]
domain Δn_eff [1]
order Δn_eff [1]                  production only when two real order points exist
global Gram ||G-I||_F [1]
FEM two-state residual [1]
full/reduced max ||Δa||_2 [1]
```

Each accepted value is paired with an explicit ideal-zero reference and each
series uses its existing strict `1e-3` gate. Production metadata names all six
diagnostics and states that they are dimensionless. The reduced test profile
states that its order spot check was not run rather than drawing a fabricated
order value.

```text
ConvergenceFigureContractTest
Ran 3 tests in 0.209s
OK
```

The initial post-document rerun remained green in `0.318s`.

### Independent-review correction: amplitude norm and order-gate definition

Independent review identified one Important label defect in the first
publication fix. `full_global_vs_reduced_discrepancy` is calculated as

```text
max_z ||a_full(z) - a_reduced(z)||_2
```

for the complex localized amplitude-state vectors. It is not a channel-power
difference, so the initial `max ΔP` legend was false. A fix-round apply-patch
snapshot captured the then-current driver, tests, report, and README
byte-for-byte. The behavioral expectation was changed first to the truthful
`full/reduced max ||Δa||_2 [1]` label; the old production code then failed
authentically:

```text
actual legend      full/reduced max ΔP [1]
required legend    full/reduced max ||Δa||_2 [1]

Ran 1 test in 0.015s
FAILED (failures=1)
```

The label-only production correction made the complete convergence contract
green `3/3` in `0.214s` without changing the stored algebra metric.

Review also observed that the accepted order gate is defined as the maximum
of even- and odd-supermode order drift, while the first plotting correction
recomputed only the even drift. The current accepted case was not numerically
understated because even drift is larger, but a deterministic fixture made the
odd drift `8e-4` and the even drift `4e-4`. Before production correction, the
argument test failed with actual `4e-4` versus required `8e-4`. The figure
assembler now uses the same `max(even, odd)` definition as `_order_sensitivity`;
the convergence contract then passed `3/3` in `0.242s`.

Independent recomputation from the final accepted NPZ distinguishes the two
quantities explicitly:

```text
max_z ||a_full-a_reduced||_2                        7.857992953018227e-7
max_{z,channel} ||a_full|^2-|a_reduced|^2|         1.5315203569787883e-6
```

Only the first is the stored and gated diagnostic. No solver, FEM operator,
global/localized basis, propagation, coupling, or gate threshold changed.

### Transactional accepted 2A reproduction

Only Experiment 2A was reproduced, using the immutable implemented baseline
and the exact direct production command:

```powershell
& 'experiments\environment\.venv\Scripts\python.exe' `
  'experiments\ch02_two_waveguides\uniform_pair\run_2a.py' `
  --parameters 'experiments\ch02_two_waveguides\uniform_pair\baseline_parameters.json' `
  --output-dir 'assets\experiments\ch02\uniform_pair' `
  --profile production
```

The final corrected real-FEM reproduction ran from
`2026-08-17T12:11:28.0689158+01:00` through
`2026-08-17T12:34:11.6586551+01:00`, exactly `1,363.590s`, and exited 0.
The normal staged-publication transaction promoted exactly the nine
required generated artifacts only after every numerical gate and format check
passed. The separate README remained outside the numerical transaction and
was then corrected through `apply_patch` to remove its obsolete
environment-preparation statement.

The result reopens as `status=accepted` with
`inputs.parameter_status=implemented`. The asset directory contains exactly
ten files including README and zero subdirectories:

```text
2a_convergence.png              110,926  A2293C876C4D0A23AF414E498C6D1198E2768C5DE521A2231DE5FC5C360FEB19
2a_fields.npz                 2,573,678  5BE52B222F62DB9302BB52DF9F43155D6761438C65D1FE8C25927F2B901D4774
2a_gap_wavelength_sweeps.png     64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                  31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png        195,612  B927350592054AEFD43C48902227C00FD2835598BDA67E84535E8A06C14B431B
2a_localized_basis.png          197,613  1028A94181CD98818384F4940ABD98849E14641D526B10F43E14433D4C5CC328
2a_mesh.msh                     274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                 132,159  B29865A25FC90C1440C2EC96C34C5F09F8D0CEE53588D3053BB5CE2705B29F66
2a_transfer.png                  53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                            625  75493C8B52149E2E6A3F8F9D5C1675508E84A9B015551B8BAB09D92ADC78E9ED
```

The geometry, gap/wavelength, transfer, and mesh artifacts reproduced
byte-for-byte. The convergence figure changed intentionally; result metadata
now records the implemented lifecycle. The fresh fields/global/localized
artifacts contain the new authentic FEM solve. Their decision scalars agree
with the prior solve to numerical roundoff rather than being copied from the
old publication.

### Scientific invariants and every displayed accepted metric

```text
metric                                   accepted reproduction       absolute change from prior
even n_eff                               1.4763795150556496          8.881784197001252e-16
odd n_eff                                1.542912410022457           4.440892098500626e-16
order max(even, odd) Δn_eff              5.884361415675610e-4        1.110223024625157e-15
global Gram ||G-I||_F                    1.0829476288325589e-6       9.680831245485939e-15
FEM two-state basis residual             1.7206090227547293e-8       1.361352080746051e-16
full/reduced max ||Δa||_2                7.857992953018227e-7        9.653363978709732e-15
beta_A (rad/um)                          6.119603439269913           1.776356839400251e-15
beta_B (rad/um)                          6.119603439269913           8.881784197001252e-16
signed kappa (rad/um)                    0.13485113164506068         1.443289932012704e-15
delta (rad/um)                           0                             4.440892098500626e-16
Omega (rad/um)                           0.13485113164506068         1.443289932012704e-15
50:50 length (um)                        5.824186670266003           6.217248937900877e-14
full-transfer length (um)                11.648373340532004          1.243449787580175e-13
```

The complete accepted convergence values drawn in the new PNG are:

```text
mesh Δn_eff                              2.6464809956738833e-4
domain Δn_eff                            1.9784150529789102e-4
order max(even, odd) Δn_eff              5.884361415675610e-4
global Gram ||G-I||_F                    1.0829476288325589e-6
FEM two-state basis residual             1.7206090227547293e-8
full/reduced max ||Δa||_2                7.857992953018227e-7
shared strict threshold                  1e-3
```

All six are dimensionless and remain strictly below `1e-3`.

### Visual inspection

Pillow fully decoded the final RGBA PNG as `2059 x 688` with nonconstant RGB
extrema. Its Description is:

```text
Experiment 2A convergence — accepted final mesh, domain, order n_eff drift;
global Gram, FEM two-state, and full-vs-reduced diagnostics (dimensionless);
strict threshold 1e-3
```

Actual image viewing confirmed the accepted-metric and ideal-zero axes, all
six concise legend labels, all six `1e-3` threshold entries, nonblank curves,
and a readable unclipped title, axes, and legend.

### Focused, shared, compilation, and preservation evidence

The complete focused 2A module passed with its authentic real-FEM test-profile
solve, localized-gate perturbations, and transactional rollback probes:

```text
Ran 23 tests in 228.236s
OK
```

The shared plotting and artifact-inventory/publication modules passed:

```text
Ran 23 tests in 1.844s
OK
```

Fresh final `py_compile` of `run_2a.py` and `test_run_2a.py` exited 0. Per the
Task 11 routing instruction, full canonical discovery was not run during this
publication transition.

The baseline remains byte-identical and `status=implemented`:

```text
553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

Fresh hashes exactly match the pre-fix checkpoint for root notes, 1A,
`notes_experiment.md`, common plotting source/tests, `final-verification.md`,
and `progress.md`. During the coordinated Task 11 transition, the controller
updated the prohibited shared accepted test from `A88CD4C0...CD5` to
`934B8E96...DDB` and the Task 10 report from `8BCF2EB9...01C` to
`9E7CE4ED...115`; this Task 9 agent did not edit either file. No 1B, 1C, 1D,
shared scientific module, Task 10 manifest/report, final verification, or
progress file was edited by this fix. Normal teardown left no Task 11
temporary, work, staging, or backup directory. Independent review and
controller verification remain the final review steps.
