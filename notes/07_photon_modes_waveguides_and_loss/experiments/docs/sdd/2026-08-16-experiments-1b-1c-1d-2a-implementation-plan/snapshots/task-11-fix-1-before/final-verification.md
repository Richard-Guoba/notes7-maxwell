# Task 11 final verification

Status: **PASS — Task 11 verification complete**. Every scientific,
preservation, artifact, smoke, visual, and post-report focused check below
passed without a production rerun or a source/test/artifact edit.

This is a read-only verification of the approved implementation plan and the
[Task 10 publication report](task-10-report.md). No production command was
rerun, and no source, test, baseline, README, note, accepted result, mesh, NPZ,
or PNG was edited. The only permitted new numerical outputs are the fresh
environment smoke report and its mesh.

## 1. Fresh complete suite

Command, run from `D:\Desktop\summer research` in a new process:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' `
  -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_*.py'
```

Exact summary and wrapper evidence:

```text
TASK11_CANONICAL_START=2026-08-17T10:17:17.2965531+01:00
----------------------------------------------------------------------
Ran 173 tests in 286.291s

OK
TASK11_CANONICAL_END=2026-08-17T10:22:04.8736341+01:00
TASK11_CANONICAL_DURATION_S=287.573
TASK11_CANONICAL_EXIT_CODE=0
```

This was unfiltered discovery. It includes the real FEM/FEMWELL experiment
tests and the accepted-artifact mutation probes; no cached or prior result is
being substituted for this run.

## 2. Fresh environment smoke

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' `
  'notes\07_photon_modes_waveguides_and_loss\experiments\environment\verify_environment.py'
```

Exact output and wrapper evidence:

```text
TASK11_SMOKE_START=2026-08-17T10:22:29.0171479+01:00
D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\environment\logs\verify-20260817T092229166349Z.json
smoke-test passed: 1016 triangles, n_eff=1.687571
TASK11_SMOKE_END=2026-08-17T10:22:30.4705111+01:00
TASK11_SMOKE_DURATION_S=1.448
TASK11_SMOKE_EXIT_CODE=0
```

The [new JSON report](../../../environment/logs/verify-20260817T092229166349Z.json)
records `status=smoke-test`, `research_experiment=false`, 1,016 triangles, and
`n_eff=1.6875712301153194`, satisfying the strict bound
`1.44 < n_eff < 2.0`. The [new mesh](../../../environment/logs/smoke-20260817T092229166349Z/smoke_mesh.msh)
is a real 52,237-byte Gmsh file with 529 points, 1,016 triangles, physical
triangle/line data, and named `core`, `cladding`, and `core___cladding` groups.

| Fresh smoke output | Bytes | SHA-256 |
| --- | ---: | --- |
| `verify-20260817T092229166349Z.json` | 916 | `326338151C5A76DE75EECDD2445091CD5E6694F2108DBE2504888B13DBC2676F` |
| `smoke-20260817T092229166349Z/smoke_mesh.msh` | 52,237 | `17D7C9795FFAEA253F3BDC931880B3A5E28654627E43200152EFF2DCE998BD24` |

This is only a bootstrap dependency/mesh/mode smoke. It is not one of the four
research experiments and is not cited as an accepted research result.

## 3. Preservation, documentation scope, and path boundaries

### Protected hashes

The approved values come from
[`1a-and-root-preproduction-hashes.json`](../../1a-and-root-preproduction-hashes.json).

| File | Approved pre-production SHA-256 | Fresh SHA-256 | Verdict |
| --- | --- | --- | --- |
| root `notes.md` | `55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440` | `55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440` | exact |
| 1A `generate_1a_figures.py` | `7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50` | `7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50` | exact |
| accepted `1a_results.json` | `C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6` | `C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6` | exact |

The expected documentation transition is also explicit:

| `notes_experiment.md` record | SHA-256 |
| --- | --- |
| raw pre-production file recorded at `2026-08-17T04:43:51.6580814+01:00` | `AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1` |
| apply-patch snapshot after documented LF/terminal-newline normalization | `3C581B08A2F92F1866EC079A9660D77E43333B2C08ABD7F693DC7D48BAAAD0A6` |
| final accepted documentation | `8F17D90D04B5EA620916D796B69ECF42AB8BD0D72604E37D0607CA1A25B7B386` |

The [Task 10 snapshot manifest](snapshots/task-10-before/manifest.md) explains
the normalized snapshot and records the raw pre-production hash. A fresh
`git diff --no-index --stat/--numstat` between that snapshot and the final note
reported one Markdown file only, 292 insertions and 72 deletions. An
independent section audit removed the four 1B/1C/1D/2A spans from both texts;
everything outside those spans was byte-equivalent after the manifest's
documented terminal-newline normalization. Thus the note change is confined
to the four accepted experiment documentation sections.

### Boundary and residue audit

`rg --files notes\07_photon_modes_waveguides_and_loss -g
'!experiments/environment/.venv/**'` enumerated 360 pre-report files. It found
37 implementation/test Python files in the relevant common and experiment
trees, 47 pre-existing SDD reports/briefs/review packages, and exactly 35
material generated artifacts. Every enumerated path was beneath Notes 7.
This report is the single subsequent non-smoke file permitted by Task 11.

Fresh recursive checks found:

```text
paths resolving outside Notes 7       0
reparse points/junction escapes       0
.work-/.staging-/.backup-/task10-*    0
test-temp/task-fixture residue        0
PNG/NPZ/MSH/result JSON in sources    0
```

All research PNG/NPZ/MSH/result JSON files are under the four accepted asset
directories. The only MSH files outside assets are the clearly separated
environment smoke meshes under `experiments/environment/logs`.

## 4. Exact accepted artifact inventories

Fresh SHA-256 and byte sizes matched all 35 Task 10 publication records
exactly (`EXPECTED_RECORD_COUNT=35`, `ACTUAL_GENERATED_COUNT=35`,
`TASK10_HASH_SIZE_STATUS=PASS`). Including the pre-existing asset README, the
four directories contain exactly 9/10/10/10 files and no subdirectories.

### Experiment 1B — 9 files

```text
1b_allowed_modes.png      47,267  765434B635FD9C3681AD0C2034FE72040A196A13D9ECF172DC8E42B0882F9447
1b_convergence.png        38,695  7C8CAB29FC011C574DC8268CF9DDF09989E0E910D411D0B4C83669944319AAAB
1b_fields.npz            674,254  AFA85532E8B656A773247829ED8F1316F712FA12120CB977335EFA039E6865B0
1b_geometry.png           23,605  D561432022A380FB74D52C38D984046398AD204CDEFD479A2559A2E89E12B915
1b_parameter_sweeps.png   94,432  9A4F8F2311EBF44DA34A36BA10F0C84F88BCCDE40C49FA88EDE7FD1762253E9D
1b_photon_projection.png  56,601  22D56238F90087D1B604F996844D74DCD64562A5EC4425142A12E7B5C2A2ABD6
1b_results.json           36,254  8557BB81A1F4F8038C3B93BE5E0D704B52ECCF805AB6EF2C2E9750306F86AC81
1b_spatial_amplitude.png  60,069  9D76D728C7C5B8C614B9C218E328AA2D550ECE24BF0738D5E17E93E51415A963
README.md                    178  C26B2E1BC607020AF79FF31547A3DBD3E80B6E2655E4D2B44C440F5D558511F0
```

### Experiment 1C — 10 files

```text
1c_convergence.png         47,442  B41F9D743DFCF42A77B1678ACFF10E38D1AA52C90EAE8449408D3AB76AB56A9D
1c_fields.npz           1,062,882  30535A265C31EE3855B71F3FB1CEE4E99AE891E4847F28E5C4623F52D9FD3FB2
1c_geometry.png            33,148  ED007A4B49765E229A3B24D3D00E9D433B91098FA8A766C0F6F526C7A3877832
1c_intensity_poynting.png  40,305  8BB2763E01F1CB474B49A6F42C08665ABC0C5BE6D9A9321E5E8ECCAC9A1C2B20
1c_mesh.msh               325,965  EDAAD5198B2846413D36C0ADC202B1DB3F58EF8EAA895838BDEF2B024C511012
1c_mode_components.png     82,333  3AF5EBAA0EF6EC5F6C2B3526A1CC5980391B749477E59E3712AD07F47C83D181
1c_parameter_sweeps.png   102,639  B8C301743DFEF650B0454046C1CE19552DC34C5D746C7B37BC284A5429A4B447
1c_photon_projection.png   54,454  AB17CC44635D9B6C37F27F5BA0B1146B571A04456C3DA41CD6F3D36701AA5966
1c_results.json            27,923  F12113DB550277187B0F104DC851FF3B589D9D44BFEF013112DE2B8ADB529F3E
README.md                     178  8ACDA343FEE452488351AE27BB3231442217939C81E7A03E86F426C90306DD2A
```

### Experiment 1D — 10 files

```text
1d_convergence.png              48,826  DD12DEB4C544442A59814E19FE14A8875146505AEE40C6376CD6CDA23F886B75
1d_corner_parameter_sweeps.png  90,058  5C365D7B497AF429069A96D4EA4236EFF2D91170E354909F87E9EACC4086FF43
1d_fields.npz                1,276,358  9E5FB1E6841A606018CEAD8BF7A340813C42B333ADB69CDC30D273AE37AFBD74
1d_geometry.png                 33,545  58EE65BDA5C8651E8E958286A5D6D284BD599C36D41259D78917CF0C48E3A2EA
1d_intensity_poynting.png       51,467  FBC73C589EAD63A7E210465B852108720E8D9304B87E2D206692012863A6C8B2
1d_mesh.msh                    180,483  11B2000F09C4A78C07E427B768D9E0A9CC60A9D834291695F90B2430D7946A4E
1d_mode_components.png         107,456  EF25328795A1C91A30A7A91F501BC89E2D534303D4C6699A83C1ACD933F57BE9
1d_photon_projection.png        52,413  3AC6F4DAF7C590B552FE073000079F25048593CFC33C874604F3220682DA7D7D
1d_results.json                 43,771  913B4713C86AD5C0E711D3D520E1FE41B2271C8185A087D8C671A0AE60430072
README.md                          178  CCA356A8604E3B6FABD49368EE2965475FDD0D9972E6411484E7D5B0AB956210
```

### Experiment 2A — 10 files

```text
2a_convergence.png              61,317  BAFF34982E0FFD22BD174B742B086265AF4F0C7061942C95E2B0CAA4F7851359
2a_fields.npz                2,573,678  6C166B4F217A4AB588AF79B8CB061F75ADE8BC109289882A3D44C8FC768CF2B1
2a_gap_wavelength_sweeps.png    64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                 31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png       115,504  BAAC39FFE8FF27EEAC7E916BA96A27E9DC8EBCE55325AB0DA92ABF2AB0AF7989
2a_localized_basis.png         123,152  3904AC05657EF394780121F2EF60F5AF2FEC587BCAA0FA18B4FD0EC079D94866
2a_mesh.msh                    274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                131,934  E0C169E6EFBC79BBC8BEEFB735400CC32E6A4CDA1810728ABAEECD2C7D76CEEC
2a_transfer.png                 53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                          178  E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7
```

## 5. Accepted scientific decision table

Definitions: transverse geometry, wavelength, mesh spacing, and propagation
length use micrometres; `beta`, `kappa`, `delta`, and `Omega` use rad/um;
`n_eff`, overlap, probability, drift, Gram deviation, and normalized residuals
are dimensionless. The FEM modes are normalized to +1 W forward power. The
common strict gates are power error `<1e-6`, FEM residual `<1e-8`, last-two
mesh drift `<1e-3`, final nominal-to-1.25-domain drift `<1e-3`, order drift
`<1e-3`, tracked overlap `>=0.80`, and probability/channel closure error
`<1e-3`. The specialized 2A Gram, two-state, and full/reduced gates are each
`<1e-3`.

Every value marked “recomputed” was recalculated independently from the
accepted JSON/NPZ/MSH rather than copied from a stored `passed` flag.

| Experiment | Accepted discretization | Accepted mode `n_eff` | Max power error / FEM residual | Recomputed mesh / domain / order drift | Recomputed minimum tracking | Recomputed closure error |
| --- | --- | --- | --- | --- | --- | --- |
| 1B | analytic primary; independent 1D grid `0.0025 um`, half-domain `4 um`; no 2D mesh/order | TE0 `1.7979471001124276`; TM0 `1.7125472807422166` | `0` / `1.3136292933658674e-12` | `5.2310084592832595e-6` / `1.7985612998927536e-14` / n/a | `0.9980779449759468` | `0` |
| 1C | mesh scale `0.75`, domain `1.00`, order 1; **6,672** triangles; `core/cladding/interface` groups | principal TE `1.5129597347474177`; retained TM `1.4744575845746204` | `4.440892098500626e-16` / `2.31639263550543e-13` | `4.3791461938447185e-5` / `2.358865684826128e-5` / `8.312615643624177e-5` | `0.9938062687575109` | `0` |
| 1D | mesh scale `0.75`, domain `1.00`, order 1; **4,628** triangles; `core/cladding/interface` groups | principal TE `1.5055011144291677`; retained TM `1.4885914803534228` | `4.440892098500626e-16` / `2.5808080552540847e-13` | `2.070075058349108e-4` / `3.909110936795024e-5` / `4.379441249200422e-4` | `0.9849167982351068` | `0` |
| 2A | mesh scale `0.75`, domain `1.00`, order 1; **7,078** triangles; named `core_a/core_b/cladding/interfaces` | even `1.4763795150556487`; odd `1.5429124100224565` | `4.440892098500626e-16` / `1.7083015437413088e-13` | `2.646480995671663e-4` / `1.978415052967808e-4` / `5.884361415686712e-4` | `0.91679392244691` | `0` |

### 1B analytic and source cross-check

The accepted analytic targets are `V=1.4065702050570639`,
`u_TE0=0.8877591934710543`, `w_TE0=1.0910194114505452`,
`n_eff,TE0=1.7979471001124276`, source coefficient
`c_TE0=0.9719981326938862+0j`, and guided probability
`0.9447803699604017`. Each target deviation is below its `1e-5` gate. The
independent scikit-fem value differs from analytic `n_eff` by only
`1.7436510122426085e-6` (`<1e-3`). The unrepresented probability is
`0.05521963003959829`; guided plus unrepresented plus zero absorption closes
to one exactly. This unrepresented term is not called physical loss.

### 1C and 1D projections

For 1C, the principal coefficient is `0.9649105305820311+0j`, guided
probability is `0.9310523322653209`, and unrepresented probability is
`0.06894766773467909`. For 1D they are `0.9398660717859384+0j`,
`0.8833489798980676`, and `0.1166510201019324`. In both cases an independent
sum of all exported retained complex coefficient magnitudes squared equals
the stored guided probability, and all baseline/sweep ledgers close to one.

### 1D corner evidence

The corner-radius grid is `[0, 0.02, 0.05] um`. Independent NPZ/JSON equality
checking gives realized core areas `[0.2, 0.19909011904469595,
0.19431324402934963] um^2`. The explicit pointwise corner-field convergence
status remains `not_claimed`; the production result does not overstate the
sharp-corner field.

### 2A localized-basis and transfer evidence

Independent NPZ recomputation gives:

```text
||G_global - I||_F                         1.0829476385133901e-6
||G_localized - I||_F                      4.978143622278105e-16
stored FEM two-state basis residual        1.72060903636825e-8
max |full global - reduced| from NPZ       7.657598954153039e-7
conservative JSON full/reduced bound       7.857993049551866e-7
```

The two-state residual depends on the full FEM operator, which is not exported
to NPZ; its stored value is therefore reported as FEM evidence rather than
pretended to be independently reconstructed. The Gram and evolution
discrepancies were independently reconstructed from exported arrays and are
well below `1e-3`.

The exported localized propagation matrix is

```text
[[6.119603439269914,  0.13485113164506213],
 [0.13485113164506213, 6.1196034392699135 ]] rad/um.
```

Thus `beta_A=6.119603439269914 rad/um`,
`beta_B=6.1196034392699135 rad/um`, signed
`kappa=+0.13485113164506213 rad/um`,
`delta=4.440892098500626e-16 rad/um`, and
`Omega=0.13485113164506213 rad/um`. Directly applying the exported transform
to the global betas independently produces positive off-diagonal coupling
`0.13485113164588605 rad/um`, agreeing within `1e-12`. The 50:50 and complete
transfer lengths are `5.824186670265941 um` and `11.64837334053188 um`, and
they independently equal `pi/(4|kappa|)` and `pi/(2|kappa|)`.

The isolated-guide comparisons to the accepted 1C principal `n_eff` are
`-8.540017137459444e-5` for A and `-8.50642324552453e-5` for B; A minus B is
`-3.3593891934913245e-7`. All are below `1e-3` in magnitude.

Detuned real-device evidence correctly forbids an invented complete-transfer
length:

| Width mismatch | `kappa` (rad/um) | `delta` (rad/um) | `Omega` (rad/um) | Recomputed `P_max=(kappa/Omega)^2` | 50:50 length (um) | Full-transfer length |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `-0.04 um` | `0.14000816162885088` | `+0.01643372211344518` | `0.14096933193142533` | `0.9864099018026289` | `5.6202795121881355` | `null` |
| `+0.04 um` | `0.12994854123627808` | `-0.016053566188150015` | `0.13093639813586586` | `0.9849678096681519` | `6.056599034256075` | `null` |

## 6. Visual QA

Pillow opened and fully decoded all 24 PNGs. Every image is RGBA PNG with a
nonzero sensible size, nonconstant RGB extrema, and a `Description` beginning
with the correct `Experiment 1B/1C/1D/2A` tag. I then opened and visually
inspected **all 24 images** with the image viewer, exceeding the required 16.

| Figure | Dimensions | Visual verdict |
| --- | ---: | --- |
| `1b_geometry.png` | 912x470 | Domain/core boundaries, x/y axes in um, and index legend are clear; no clipping. |
| `1b_allowed_modes.png` | 912x632 | Signed unit-L2 TE `E_y` and TM `H_y` curves, mode labels, axes, and tails are readable. |
| `1b_photon_projection.png` | 1416x604 | Complex coefficient probability/phase and guided/unrepresented ledger are legible and agree with JSON. |
| `1b_spatial_amplitude.png` | 1047x632 | Signed real source, guided reconstruction, and TE0 profile are distinct with units/legend. |
| `1b_parameter_sweeps.png` | 1098x632 | All six named parameter families and ordered JSON point tags are readable; baseline-centred trends agree with data. |
| `1b_convergence.png` | 996x688 | Mesh/domain drift sequences and `1e-3` threshold are clear; accepted final points lie below threshold. |
| `1c_geometry.png` | 881x688 | Rectangular core and finite domain are correctly overlaid; um axes and material/index legend are readable. |
| `1c_mode_components.png` | 1692x940 | Signed `Re(Ex)`, signed `Re(Ey)`, `Re(Ez)`, phase, boundaries, um axes, and colorbars are readable. `Re(Ez)` is intentionally zero under the fixed phase convention, not a failed render; NPZ independently confirms nonzero imaginary `Ez` with `max|Ez|=8.860721118416691`. |
| `1c_intensity_poynting.png` | 1085x478 | Intensity and forward longitudinal Poynting maps are nonblank, bounded by the core overlay, and have clear colorbars/um axes. |
| `1c_photon_projection.png` | 1416x604 | Retained TE/TM complex phase markers and the probability ledger are legible and agree with accepted coefficients. |
| `1c_parameter_sweeps.png` | 926x632 | Five named sweep families, ordered-point caption, axes, and baseline crossing are readable. |
| `1c_convergence.png` | 996x688 | Mesh/domain/order evidence and `1e-3` threshold are clear; final drifts agree with the accepted JSON. |
| `1d_geometry.png` | 863x688 | Exact triangular boundary, finite domain, um axes, and material/index legend are clear. |
| `1d_mode_components.png` | 1698x940 | Signed phase-fixed corner `Ex/Ey/Ez` panels, V/m scale, boundaries, axes, and colorbars are readable. `Re(Ez)=0` is the expected quadrature; NPZ confirms nonzero imaginary `Ez` with `max|Ez|=11969330.787568038`. |
| `1d_intensity_poynting.png` | 1097x478 | Triangle overlay, electric intensity, signed forward Poynting flux, units, axes, and colorbars are clear. |
| `1d_photon_projection.png` | 1416x604 | Both retained-mode probabilities and distinct phase markers are visible; ledger closes visually and numerically. |
| `1d_corner_parameter_sweeps.png` | 1099x632 | Five geometry/source families, corner-radius tag, ordered points, axes, and trends are readable. |
| `1d_convergence.png` | 996x688 | Mesh/domain/order convergence and threshold are legible; accepted final drifts match the table. |
| `2a_geometry.png` | 877x688 | Separate named cores A/B, nonoverlap, finite domain, um axes, and index legend are clear. |
| `2a_global_supermodes.png` | 1737x928 | Signed even/odd `Ex` and `Hy` fields, parity, units, boundaries, axes, and colorbars are clear. |
| `2a_localized_basis.png` | 1737x929 | Localized A/B E/H fields visibly concentrate in the correct guides; signed colorbars, units, and core boundaries are clear. |
| `2a_transfer.png` | 912x632 | Guide-A/B power exchange, z in um, legend, 50:50 crossings, and full transfer near `11.65 um` agree with accepted values. |
| `2a_gap_wavelength_sweeps.png` | 1416x604 | Signed `kappa` versus gap and maximum transferable power versus wavelength are labeled and readable. |
| `2a_convergence.png` | 996x688 | Mesh/domain/order/localized convergence title, threshold, and final accepted drifts are clear. The earlier coarse-domain point above threshold is correctly shown as pre-converged evidence; the required final 1.00-to-1.25 drift is below threshold. |

No figure has clipped titles, axes, legends, or colorbars. There is no
accidentally blank panel. The two uniform `Re(Ez)` quadrature panels are
scientifically zero-valued and explicitly paired with phase information;
their nonzero imaginary fields were confirmed from NPZ. Titles/legends carry
the experiment and parameter/channel tags, while the exact numeric baseline
and ordered sweep coordinates are retained in the accepted JSON as stated on
the sweep axes.

## 7. Explicit limitations and non-goals

These are lossless, uniform-guide eigenmode/projection and reduced coupled-mode
results. They do **not** claim:

- a PML leakage result;
- a material absorption result;
- an interface-reflection or insertion-loss result;
- a resolved radiation continuum (the unrepresented probability is a ledger
  remainder, not labelled physical loss);
- a finite-device Experiment 2B scattering result.

Experiment 1D also does not claim pointwise sharp-corner field convergence.

## 8. Post-report focused self-check

After this report existed, the accepted-artifact, structure, and baseline
modules were run together from the Notes 7 root:

```powershell
& 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' `
  -m unittest -v `
  experiments.test_accepted_experiments `
  experiments.test_environment_structure `
  experiments.common.test_baseline_parameters
```

Exact summary and wrapper evidence:

```text
TASK11_FOCUSED_START=2026-08-17T10:35:32.5036308+01:00
----------------------------------------------------------------------
Ran 21 tests in 0.857s

OK
TASK11_FOCUSED_END=2026-08-17T10:35:33.7291182+01:00
TASK11_FOCUSED_DURATION_S=1.221
TASK11_FOCUSED_EXIT_CODE=0
```

The 21 tests comprise all three accepted-artifact/scientific/documentation
checks, all 14 structure/inventory/boundary checks, and all four frozen
baseline/negative-schema checks. This final edit touches only this report,
which no test imports or inventories, so the already fresh canonical run is
not invalidated and was not redundantly repeated.

## 9. Decision

Every Task 11 gate passed. Experiments 1B, 1C, 1D, and 2A remain reproducible
and accepted under their stated lossless, finite-domain scope; protected 1A
and root Notes 7 files are preserved; all 35 generated artifacts are
byte-for-byte the reviewed publication; and every PNG passed metadata,
decode, and manual visual QA. No blocking defect was found.
