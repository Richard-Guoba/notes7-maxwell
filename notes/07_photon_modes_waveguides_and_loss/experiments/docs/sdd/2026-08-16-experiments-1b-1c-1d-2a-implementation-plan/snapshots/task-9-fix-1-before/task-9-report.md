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



