# Task 11 final verification

Status: **PASS — Task 11 complete.** The original Task 11 reviewer approved
Fix Round 1 with no Critical, Important, or Minor findings, and the controller's
final fresh unfiltered canonical suite passed 183/183.

The original read-only Task 11 verification exposed two Important publication
defects and one Minor historical-status defect during independent review. The
approved owner fixes regenerated only 1C, 1D, and 2A, with independent review
approval for the final 2A amplitude-norm/order correction. This report now
records the current accepted artifacts, fresh independent recomputations, and
post-fix visual evidence. No production command was run by the Task 11
integration step; the owner reports contain the exact transactional production
records. Root `notes.md`, 1A, frozen baselines, and accepted scalar science
remain protected.

The original Task 11 reviewer re-reviewed the exact Fix Round 1 package and
returned `APPROVED — no Critical, Important, or Minor findings`. The controller
then performed the mandatory final canonical run recorded below.

## 1. Complete-suite status

Command, run from `D:\Desktop\summer research` in a new process:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' `
  -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_*.py'
```

Exact summary and wrapper evidence:

```text
TASK11_FINAL_CANONICAL_START=2026-08-17T13:11:31.8603774+01:00
----------------------------------------------------------------------
Ran 183 tests in 279.768s

OK
TASK11_FINAL_CANONICAL_END=2026-08-17T13:16:12.8408259+01:00
TASK11_FINAL_CANONICAL_DURATION_S=280.98
TASK11_FINAL_CANONICAL_EXIT_CODE=0
```

This was a new process and exact unfiltered discovery from the workspace root,
run only after independent Fix Round 1 approval. The count grew from the
pre-fix 173 to 183 because the fixes added ten behavioral regressions: four for
1C SI fields/convergence, two for 1D convergence, three for 2A convergence and
metric semantics, and one shared accepted-publication semantic contract. No
test was filtered or removed.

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

Fresh `rg --files . -g '!experiments/environment/.venv/**'` from Notes 7
enumerated 399 current files after the approved Fix Round 1 snapshots, owner
reports, and review packages. Every enumerated path remained beneath Notes 7,
and exactly 35 material generated artifacts remained confined to the four
accepted asset directories. The additional SDD evidence is the explicit
review trail for the routed defects, not a research result.

Fresh recursive checks found:

```text
paths resolving outside Notes 7       0
reparse points/junction escapes       0
.work-/.staging-/.backup-/task10/11   0
test-temp/task-fixture residue        0
PNG/NPZ/MSH/result JSON in sources    0
```

All research PNG/NPZ/MSH/result JSON files are under the four accepted asset
directories. The only MSH files outside assets are the clearly separated
environment smoke meshes under `experiments/environment/logs`.

## 4. Exact accepted artifact inventories

Fresh SHA-256 and byte sizes match the current shared accepted contract for all
35 generated artifacts. Including each asset README, the four directories
contain exactly 9/10/10/10 files and no subdirectories. The historical Task 10
table is explicitly superseded for regenerated 1C/1D/2A by this record.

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
1c_convergence.png         65,432  4DC7EFA97BA527D64E80C54113F8794324A73BA10FA842ADA21CE5A61AA7FFC2
1c_fields.npz           1,062,882  6A7DEF0C45A50F3E17ED304BD7F6599174274760DB12E8376D36C439159E7645
1c_geometry.png            33,148  ED007A4B49765E229A3B24D3D00E9D433B91098FA8A766C0F6F526C7A3877832
1c_intensity_poynting.png  51,606  67766253825589D0F21EA100C5A5699D6368DB0F9745DFAA6620199CD4A0733B
1c_mesh.msh               325,965  EDAAD5198B2846413D36C0ADC202B1DB3F58EF8EAA895838BDEF2B024C511012
1c_mode_components.png    192,744  C97046A9F92A393316BFF819A84872820948BF51F72D0FC5C61FAEEDC489A5DA
1c_parameter_sweeps.png   102,639  B8C301743DFEF650B0454046C1CE19552DC34C5D746C7B37BC284A5429A4B447
1c_photon_projection.png   55,968  B2213F49EC968C917CDC142C2F10037BFC45F590A6C1B4466172EAB26633D373
1c_results.json            28,385  EB52046D74956C1B11A83C2524B857FFD4A3F0306F65437D166147F3380BFD11
README.md                     178  8ACDA343FEE452488351AE27BB3231442217939C81E7A03E86F426C90306DD2A
```

### Experiment 1D — 10 files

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

### Experiment 2A — 10 files

```text
2a_convergence.png             110,926  A2293C876C4D0A23AF414E498C6D1198E2768C5DE521A2231DE5FC5C360FEB19
2a_fields.npz                2,573,678  5BE52B222F62DB9302BB52DF9F43155D6761438C65D1FE8C25927F2B901D4774
2a_gap_wavelength_sweeps.png    64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                 31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png       195,612  B927350592054AEFD43C48902227C00FD2835598BDA67E84535E8A06C14B431B
2a_localized_basis.png         197,613  1028A94181CD98818384F4940ABD98849E14641D526B10F43E14433D4C5CC328
2a_mesh.msh                    274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                132,159  B29865A25FC90C1440C2EC96C34C5F09F8D0CEE53588D3053BB5CE2705B29F66
2a_transfer.png                 53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                          625  75493C8B52149E2E6A3F8F9D5C1675508E84A9B015551B8BAB09D92ADC78E9ED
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

The corrected 1C NPZ publishes modal electric fields in `V/m`, modal magnetic
fields in `A/m`, electric intensity in `(V/m)^2`, and signed longitudinal
Poynting density in `W/um^2`. Independent array recomputation requires
`|E|^2=|Ex|^2+|Ey|^2+|Ez|^2` and
`S_z=0.5 Re(Ex Hy* - Ey Hx*) × 1e-12 W/um^2`; both identities match the
serialized arrays at numerical precision. The 2A full/reduced quantity is
`max_z ||a_full-a_reduced||_2`, a dimensionless amplitude-state norm, not a
channel-power difference.

Every value marked “recomputed” was recalculated independently from the
accepted JSON/NPZ/MSH rather than copied from a stored `passed` flag.

| Experiment | Accepted discretization | Accepted mode `n_eff` | Max power error / FEM residual | Recomputed mesh / domain / order drift | Recomputed minimum tracking | Recomputed closure error |
| --- | --- | --- | --- | --- | --- | --- |
| 1B | analytic primary; independent 1D grid `0.0025 um`, half-domain `4 um`; no 2D mesh/order | TE0 `1.7979471001124276`; TM0 `1.7125472807422166` | `0` / `1.3136292933658674e-12` | `5.2310084592832595e-6` / `1.7985612998927536e-14` / n/a | `0.9980779449759468` | `0` |
| 1C | mesh scale `0.75`, domain `1.00`, order 1; **6,672** triangles; `core/cladding/interface` groups | principal TE `1.5129597347474173`; retained TM `1.4744575845746200` | `4.440892098500626e-16` / `2.2887788115794755e-13` | `4.379146193911332e-5` / `2.3588656848927414e-5` / `8.312615643646382e-5` | `0.9938062687575107` | `0` |
| 1D | mesh scale `0.75`, domain `1.00`, order 1; **4,628** triangles; `core/cladding/interface` groups | principal TE `1.5055011144291677`; retained TM `1.4885914803534228` | `4.440892098500626e-16` / `2.48550494894771e-13` | `2.0700750583468874e-4` / `3.909110936861637e-5` / `4.3794412491870993e-4` | `0.9849167982351072` | `0` |
| 2A | mesh scale `0.75`, domain `1.00`, order 1; **7,078** triangles; named `core_a/core_b/cladding/interfaces` | even `1.4763795150556496`; odd `1.542912410022457` | `4.440892098500626e-16` / `1.7836963127838194e-13` | `2.6464809956738833e-4` / `1.9784150529789102e-4` / max(even, odd) `5.884361415675610e-4` | `0.9167939224469102` | `0` |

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

For 1C, the principal coefficient is `0.9649105305820316+0j`, guided
probability is `0.9310523322653218`, and unrepresented probability is
`0.0689476677346782`. For 1D they are approximately
`0.9398660717859382+0j`, `0.8833489798980672`, and
`0.11665102010193285`. In both cases an independent
sum of all exported retained complex coefficient magnitudes squared equals
the stored guided probability, and all baseline/sweep ledgers close to one.

For the corrected 1C field publication, `max|source_Ex|` is
`3.512426254272831e7 V/m`, `max|principal_Ex|` is
`3.403810562336948e7 V/m`, `max|principal_Hx|` is
`1.06518558117465e4 A/m`, and `max |E|^2` is
`1.1585926537613525e15 (V/m)^2`. The signed Poynting array is finite from
`6.251813373949272e-7` through `2.854768692523508 W/um^2`. This independently
rules out the former mixed raw-FEM/SI scale.

### 1D corner evidence

The corner-radius grid is `[0, 0.02, 0.05] um`. Independent NPZ/JSON equality
checking gives realized core areas `[0.2, 0.19909011904469595,
0.19431324402934963] um^2`. The explicit pointwise corner-field convergence
status remains `not_claimed`; the production result does not overstate the
sharp-corner field.

### 2A localized-basis and transfer evidence

Independent NPZ recomputation gives:

```text
||G_global - I||_F                         1.0829476288325589e-6
||G_localized - I||_F                      6.652287734029534e-16
stored FEM two-state basis residual        1.7206090227547293e-8
max_z ||a_full-a_reduced||_2 from NPZ      7.857992953018227e-7
max channel-power difference (not plotted) 1.5315203569787883e-6
```

The two-state residual depends on the full FEM operator, which is not exported
to NPZ; its stored value is therefore reported as FEM evidence rather than
pretended to be independently reconstructed. The Gram and evolution
discrepancies were independently reconstructed from exported arrays and are
well below `1e-3`. The amplitude norm and channel-power difference are
deliberately distinguished; only the former is stored, gated, and plotted.

The exported localized propagation matrix is

```text
[[6.119603439269913,  0.13485113164506068],
 [0.13485113164506068, 6.119603439269913 ]] rad/um.
```

Thus `beta_A=beta_B=6.119603439269913 rad/um`, signed
`kappa=+0.13485113164506068 rad/um`, `delta=0 rad/um`, and
`Omega=0.13485113164506068 rad/um`. The signed coupling comes from the
reviewed projected full-FEM operator with deterministic guide phases; the NPZ
does not export that operator, so this report does not pretend to rederive it
from the transform alone. The 50:50 and complete transfer lengths are
`5.824186670266003 um` and `11.648373340532004 um`, and
they independently equal `pi/(4|kappa|)` and `pi/(2|kappa|)`.

The isolated-guide comparisons to the accepted 1C principal `n_eff` are
`-8.540017137415035e-5` for A and `-8.50642324552453e-5` for B; A minus B is
`-3.3593891890504324e-7`. All are below `1e-3` in magnitude.

Detuned real-device evidence correctly forbids an invented complete-transfer
length:

| Width mismatch | `kappa` (rad/um) | `delta` (rad/um) | `Omega` (rad/um) | Recomputed `P_max=(kappa/Omega)^2` | 50:50 length (um) | Full-transfer length |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `-0.04 um` | `0.14000816162884744` | `+0.016433722113444738` | `0.14096933193142183` | `0.9864099018026294` | `5.620279512188275` | `null` |
| `+0.04 um` | `0.12994854123627841` | `-0.01605356618815268` | `0.13093639813586652` | `0.984967809668147` | `6.056599034256063` | `null` |

## 6. Visual QA

Fresh Fix Round 1 Pillow reopening fully decoded all 24 current PNGs. Every
image is RGBA PNG with a
nonzero sensible size, nonconstant RGB extrema, and a `Description` beginning
with the correct `Experiment 1B/1C/1D/2A` tag. The original Task 11 pass had
manually viewed all 24 then-current images. After regeneration I manually
reopened the five required changed publications: all three corrected 1C
figures, 1D convergence, and final corrected 2A convergence. Owner review
packages supply the visual evidence for their other regenerated figures.

| Figure | Dimensions | Visual verdict |
| --- | ---: | --- |
| `1b_geometry.png` | 912x470 | Domain/core boundaries, x/y axes in um, and index legend are clear; no clipping. |
| `1b_allowed_modes.png` | 912x632 | Signed unit-L2 TE `E_y` and TM `H_y` curves, mode labels, axes, and tails are readable. |
| `1b_photon_projection.png` | 1416x604 | Complex coefficient probability/phase and guided/unrepresented ledger are legible and agree with JSON. |
| `1b_spatial_amplitude.png` | 1047x632 | Signed real source, guided reconstruction, and TE0 profile are distinct with units/legend. |
| `1b_parameter_sweeps.png` | 1098x632 | All six named parameter families and ordered JSON point tags are readable; baseline-centred trends agree with data. |
| `1b_convergence.png` | 996x688 | Mesh/domain drift sequences and `1e-3` threshold are clear; accepted final points lie below threshold. |
| `1c_geometry.png` | 881x688 | Rectangular core and finite domain are correctly overlaid; um axes and material/index legend are readable. |
| `1c_mode_components.png` | 1721x1402 | **Fix1 reopened:** signed/phase-resolved E and H panels, `V/m` and `A/m` labels, boundaries, um axes, and colorbars are readable and unclipped. The zero real longitudinal panels are paired with phase panels and nonzero NPZ imaginary fields. |
| `1c_intensity_poynting.png` | 1202x478 | **Fix1 reopened:** nonblank intensity and signed forward Poynting maps explicitly show `(V/m)^2` and `W/um^2`; core overlays, axes, and colorbars are clear. |
| `1c_photon_projection.png` | 1416x604 | Retained TE/TM complex phase markers and the probability ledger are legible and agree with accepted coefficients. |
| `1c_parameter_sweeps.png` | 926x632 | Five named sweep families, ordered-point caption, axes, and baseline crossing are readable. |
| `1c_convergence.png` | 1165x688 | **Fix1 reopened:** visible series are mesh delta `n_eff`, domain delta `n_eff`, and order-1-to-2 delta `n_eff` at medium/nominal; every series is dimensionless with its `1e-3` gate and all labels are unclipped. |
| `1d_geometry.png` | 863x688 | Exact triangular boundary, finite domain, um axes, and material/index legend are clear. |
| `1d_mode_components.png` | 1703x940 | Signed phase-fixed corner `Ex/Ey/Ez` panels, V/m scale, boundaries, axes, and colorbars are readable. `Re(Ez)=0` is the expected quadrature; NPZ confirms a nonzero imaginary longitudinal field. |
| `1d_intensity_poynting.png` | 1097x478 | Triangle overlay, electric intensity, signed forward Poynting flux, units, axes, and colorbars are clear. |
| `1d_photon_projection.png` | 1416x604 | Both retained-mode probabilities and distinct phase markers are visible; ledger closes visually and numerically. |
| `1d_corner_parameter_sweeps.png` | 1099x632 | Five geometry/source families, corner-radius tag, ordered points, axes, and trends are readable. |
| `1d_convergence.png` | 1292x688 | **Fix1 reopened:** comparison-case to family-reference mesh, domain, and order `Δn_eff [1]` series and all three `1e-3` gates are visible, readable, and below threshold. |
| `2a_geometry.png` | 877x688 | Separate named cores A/B, nonoverlap, finite domain, um axes, and index legend are clear. |
| `2a_global_supermodes.png` | 1737x1388 | Signed even/odd complex E/H fields, parity, units, boundaries, axes, and colorbars are present and decoded. |
| `2a_localized_basis.png` | 1737x1389 | Localized A/B complex E/H fields, signed colorbars, units, and core boundaries are present and decoded. |
| `2a_transfer.png` | 912x632 | Guide-A/B power exchange, z in um, legend, 50:50 crossings, and full transfer near `11.65 um` agree with accepted values. |
| `2a_gap_wavelength_sweeps.png` | 1416x604 | Signed `kappa` versus gap and maximum transferable power versus wavelength are labeled and readable. |
| `2a_convergence.png` | 2059x688 | **Fix1 reopened:** six visible accepted-metric series are mesh, domain, order=max(even, odd), global Gram, FEM two-state residual, and `full/reduced max ||Δa||_2`, all dimensionless with visible `1e-3` gates; title, axes, and legend are unclipped. |

No required reopened figure has clipped titles, axes, legends, or colorbars,
and none has an accidentally blank scientific panel. The uniform real
longitudinal quadrature panels are scientifically zero-valued and explicitly
paired with phase information; their nonzero imaginary fields were confirmed
from NPZ. Titles/legends carry the experiment and parameter/channel tags,
while exact numeric baselines and ordered sweep coordinates remain in JSON.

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

## 8. Fix Round 1 post-report focused self-check

After this report existed, the accepted-artifact, structure, and baseline
modules were run together from the Notes 7 root:

```powershell
& 'D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' `
  -m unittest -v `
  experiments.test_accepted_experiments `
  experiments.test_environment_structure `
  experiments.common.test_baseline_parameters
```

The final Fix Round 1 run replaces the original pre-fix evidence in this
section. Exact wrapper times and summary are recorded after the report edit and
before the independent re-review package is frozen.

```text
TASK11_FIX1_FOCUSED_START=2026-08-17T12:55:48.7968107+01:00
----------------------------------------------------------------------
Ran 22 tests in 1.002s

OK
TASK11_FIX1_FOCUSED_END=2026-08-17T12:55:50.1170893+01:00
TASK11_FIX1_FOCUSED_DURATION_S=1.317
TASK11_FIX1_FOCUSED_EXIT_CODE=0
TASK11_FIX1_PYCOMPILE_TIME=2026-08-17T12:55:50.1243493+01:00
TASK11_FIX1_PYCOMPILE_EXIT_CODE=0
```

The 22 passes comprise four accepted-artifact/scientific/documentation checks,
all 14 structure/inventory/boundary checks, and all four frozen baseline/
negative-schema checks. Fresh `py_compile` of the shared accepted contract also
passed. The controller's subsequent final canonical discovery is recorded in
Section 1 and passed 183/183.

## 9. Final decision

The controller-owned Fix Round 1 accepted, structural, baseline, documentation,
compilation, visual, artifact, unit, and scientific checks passed. The original
Task 11 reviewer approved the exact package with no findings, and the mandatory
fresh full canonical suite passed 183/183. **PASS — Task 11 is complete.** No
blocking scientific, visual, structural, preservation, or test defect remains.
