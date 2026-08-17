# Task 10 report — production publication and documentation

## Historical Task 10 completion checkpoint

This paragraph records the Task 10 handoff state at the time it was written.
Task 10 production/publication and Fix Round 1 implementation were complete.
Experiments 1B, 1C, 1D, and 2A are independently validated, published with
exact 9/10/10/10-file material inventories, and transitioned to
`implemented` / `accepted`. The fresh final focused contract run is 21/21,
canonical discovery is 173/173, changed Python compiles, all 84 documentation
links resolved inside Notes 7, protected files were unchanged, and publication
residue was zero. At that checkpoint, independent Fix Round 1 re-review was
the remaining handoff gate. It was subsequently approved, allowing Task 11
final verification to begin. Task 11 later required narrowly scoped 1C/1D/2A
publication corrections; their current evidence is recorded in
[final-verification.md](final-verification.md).

## 1. Pre-production freeze

Fresh canonical discovery ran from
`2026-08-17T04:43:51.6580814+01:00` through
`2026-08-17T04:48:00.8060498+01:00`:

```text
Ran 153 tests in 247.876s
OK
TASK10_PREPRODUCTION_CANONICAL_DURATION_S=249.148
TASK10_PREPRODUCTION_CANONICAL_EXIT_CODE=0
```

All four target asset directories contained only their 178-byte `README.md`;
all four baselines were `planned`; no work, staging, or backup residue was
present. Apply-patch-created normalized source/document snapshots are under
`snapshots/task-10-before`. The machine-readable protected-file record is
`experiments/docs/1a-and-root-preproduction-hashes.json`.

Protected freeze hashes:

```text
notes.md                 55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md      AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py   7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json          C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

### Pre-freeze asset README evidence

The source-README hashes in `snapshots/task-10-before/manifest.md` are not
asset-README hashes. The following separate record resolves that distinction:

| Target | Pre-freeze asset README evidence | Current 178-byte SHA-256 |
| --- | --- | --- |
| 1B slab | Task 6 report recorded `README.md, 178 bytes` before Task 10, but did not record its hash. The unavailable independent pre-freeze hash is disclosed rather than reconstructed. | `C26B2E1BC607020AF79FF31547A3DBD3E80B6E2655E4D2B44C440F5D558511F0` |
| 1C rectangular | Independently recorded before 1C production in `task-7-report.md:359-360`; the current file is unchanged. | `8ACDA343FEE452488351AE27BB3231442217939C81E7A03E86F426C90306DD2A` |
| 1D triangular | Independently recorded before 1D production in `task-8-report.md:338-339`; the current file is unchanged. | `CCA356A8604E3B6FABD49368EE2965475FDD0D9972E6411484E7D5B0AB956210` |
| 2A uniform pair | Independently recorded before 2A production in `task-9-report.md:465-467`; the current file is unchanged. | `E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7` |

## 2. Serial production event log

No threshold, scientific input, or approved production command was relaxed.
Every direct-entry interruption stopped the serial sequence before numerical
work, preserved prior accepted targets, and resumed only after the responsible
driver task received a test-first repair, controller verification, and
independent review.

### 2.1 Experiment 1B

At `2026-08-17T04:51:50.1458933+01:00`, the exact direct-script command
stopped in 0.590 s with `ModuleNotFoundError: No module named 'experiments'`.
There was no scientific run or publication. Task 6 repaired the direct-entry
bootstrap; its independent review and fresh controller canonical passed
156/156 in 251.408 s. Approved driver hash:

```text
run_1b.py  1449DD4867FA96DDB7372989C6DEA010B7FC63F29D8DA9E7053A67036935EC1F
```

The exact retry ran from `2026-08-17T05:27:31.9652114+01:00` through
`2026-08-17T05:27:33.9159075+01:00` (1.951 s, exit 0). The common validator
reopened the exact eight new material artifacts, all 28 NPZ real/imaginary
members, exact sweeps, analytic targets, dependency mapping, and every gate.

```text
TE0 n_eff / beta                 1.7979471001124276 / 7.2882805177500325 rad/um
source amplitude / guided P     0.9719981326938862+0j / 0.9447803699604017
unrepresented P                 0.05521963003959829
analytic-numerical n_eff error  1.7436510122426085e-6
mesh/domain drift               5.23100845928326e-6 / 1.79856129989275e-14
max residual / min tracking     1.3136292933658674e-12 / 0.998077944975947
closure                         0
scientific parameter hash       18e6dfe7413baef4d8a32eeb84b3d2c339302738d16c3e38b558003d7bffe35e
```

Only after acceptance did the baseline transition from
`FD23BB...8435BF5` (`planned`) to
`5BF0CFBBDC4ED5FF57C221CE8CBF7C687DF5EC72A050D9B21D42954075828A7A`
(`implemented`).

### 2.2 Experiment 1C

At `2026-08-17T05:29:59.2881592+01:00`, the exact 1C command stopped in
0.606 s with the same direct-entry import error; 1D and 2A were not started.
Task 7's reviewed repair passed the fresh controller focused suite 12/12 in
18.677 s. Approved driver hash:

```text
run_1c.py  999B8D96814525CC668FA0703ECE7EBF1C36204F8BF12C097485328C99671620
```

The exact retry ran from `2026-08-17T05:45:47.9500704+01:00` through
`2026-08-17T05:51:21.9738625+01:00` (334.024 s, exit 0). Validation reopened
the exact nine new material artifacts, 36 NPZ real/imaginary members, mesh
groups `core`, `cladding`, and `core___cladding`, exact five sweep families,
versions, hashes, decisions, tracking, convergence, and channel closure.

```text
principal n_eff / beta          1.5129597347474177 / 6.133036371431807 rad/um
source amplitude / guided P     0.9649105305820311+0j / 0.9310523322653209
unrepresented P                 0.06894766773467909
mesh/domain/order drift         4.37914619384472e-5 / 2.35886568482613e-5 / 8.31261564362418e-5
max power error / residual      4.44089209850063e-16 / 2.31639263550543e-13
minimum tracked overlap         0.993806268757511
closure                         0
scientific parameter hash       ac8447b917e2666a7537d0ad50b3c92c2ed717e3600eccc6a567c8cdd3caf268
```

Only after acceptance did the baseline transition from
`50EF3D...CDD23D` to
`3E2FC8483D7919FB7CB9617E743B3F55FC6D0B9F656D5416DB68CF842CE2DC10`.

### 2.3 Experiment 1D

At `2026-08-17T05:53:05.2176828+01:00`, the exact 1D command stopped in
0.627 s with the same direct-entry import error; 2A was not started. Task 8's
reviewed repair passed the fresh controller focused suite 17/17 in 22.296 s.
The production-resume driver hash was
`A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34`.

The exact retry ran from `2026-08-17T06:08:55.5530770+01:00` through
`2026-08-17T06:11:55.1344794+01:00` (179.581 s, exit 0). Validation reopened
the exact nine new material artifacts, 48 NPZ real/imaginary members, named
mesh groups, exact grids, independent corner meshes and areas, projection
quality, tracking, carrier reuse, eight off-carrier rebuilds, convergence,
and the honest `pointwise_convergence_status=not_claimed`.

```text
principal n_eff / beta          1.5055011144291677 / 6.10280160137022 rad/um
source amplitude / guided P     0.9398660717859384+0j / 0.8833489798980676
unrepresented P                 0.1166510201019324
mesh/domain/order drift         2.07007505834911e-4 / 3.90911093679502e-5 / 4.37944124920042e-4
max power error / residual      4.44089209850063e-16 / 2.58080805525408e-13
minimum tracked overlap         0.984916798235107
closure                         0
scientific parameter hash       73564677919e63ad09be81c7e13d5dc63b0e9698d0a28b0cd1be406808b98b19
```

Only after acceptance did the baseline transition from
`6BA5DC...D67448D` to
`7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014`.

### 2.4 Experiment 2A

At `2026-08-17T06:13:59.3148849+01:00`, the exact 2A command stopped in
0.785 s with the same direct-entry import error. Task 9's reviewed repair
passed the fresh controller focused suite 19/19 in 223.883 s. The
production-resume driver hash was
`B7DF28C06C34852D0C805CFEE37254C5BA9C25231B117ACC0E961C1135CEE451`.

The exact retry ran from `2026-08-17T06:37:26.8787980+01:00` through
`2026-08-17T07:00:15.2714769+01:00` (1368.393 s, exit 0). Validation reopened
the exact nine new material artifacts, 80 NPZ real/imaginary members, all
named pair mesh groups, exact grids, Gram and full/reduced discrepancies,
isolated-guide/1C agreement, parity, transfer formulas, detuned evidence,
tracking, carrier reuse, eight off-carrier rebuilds, and every specialized
localized gate.

```text
even/odd n_eff                  1.4763795150556487 / 1.5429124100224565
beta A / beta B                6.119603439269914 / 6.1196034392699135 rad/um
kappa / delta / Omega          0.13485113164506213 / 4.44e-16 / 0.13485113164506213 rad/um
50:50 / full-transfer length   5.824186670265941 / 11.64837334053188 um
localized Gram deviation       1.0829476385133901e-6
FEM basis / NPZ discrepancy    1.72060903636825e-8 / 7.657598954153039e-7
mesh/domain/order drift        2.64648099567166e-4 / 1.97841505296781e-4 / 5.88436141568671e-4
max power error / residual     4.44089209850063e-16 / 1.70830154374131e-13
minimum tracked overlap        0.91679392244691
closure                        0
scientific parameter hash      0c0ab5e1825ccfcc0c215aed54521431832914fff3e5b8ccd15abb4152229ac4
```

Real detuned width-mismatch evidence is retained: at `-0.04 um`,
`delta=+0.01643372211344518 rad/um` and maximum transferable power is
`0.9864099018026289`; at `+0.04 um`,
`delta=-0.016053566188150015 rad/um` and maximum transferable power is
`0.9849678096681519`. Both full-transfer lengths are null, not invented.

Only after acceptance did the baseline transition from
`D13CC2...603E` to
`553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF`.

## 3. Accepted production artifact record

The hashes below are the historical Task 10 publication checkpoint and were
re-opened by the then-final accepted-artifact contract. The 1C, 1D, and 2A
records in this section were subsequently superseded by the narrowly scoped
Task 11 regenerations; use [final-verification.md](final-verification.md) for
their current accepted hashes and sizes. The unchanged 1B record remains
current.

```text
1B
1b_allowed_modes.png      47,267  765434B635FD9C3681AD0C2034FE72040A196A13D9ECF172DC8E42B0882F9447
1b_convergence.png        38,695  7C8CAB29FC011C574DC8268CF9DDF09989E0E910D411D0B4C83669944319AAAB
1b_fields.npz            674,254  AFA85532E8B656A773247829ED8F1316F712FA12120CB977335EFA039E6865B0
1b_geometry.png           23,605  D561432022A380FB74D52C38D984046398AD204CDEFD479A2559A2E89E12B915
1b_parameter_sweeps.png   94,432  9A4F8F2311EBF44DA34A36BA10F0C84F88BCCDE40C49FA88EDE7FD1762253E9D
1b_photon_projection.png  56,601  22D56238F90087D1B604F996844D74DCD64562A5EC4425142A12E7B5C2A2ABD6
1b_results.json           36,254  8557BB81A1F4F8038C3B93BE5E0D704B52ECCF805AB6EF2C2E9750306F86AC81
1b_spatial_amplitude.png  60,069  9D76D728C7C5B8C614B9C218E328AA2D550ECE24BF0738D5E17E93E51415A963

1C
1c_convergence.png         47,442  B41F9D743DFCF42A77B1678ACFF10E38D1AA52C90EAE8449408D3AB76AB56A9D
1c_fields.npz           1,062,882  30535A265C31EE3855B71F3FB1CEE4E99AE891E4847F28E5C4623F52D9FD3FB2
1c_geometry.png            33,148  ED007A4B49765E229A3B24D3D00E9D433B91098FA8A766C0F6F526C7A3877832
1c_intensity_poynting.png  40,305  8BB2763E01F1CB474B49A6F42C08665ABC0C5BE6D9A9321E5E8ECCAC9A1C2B20
1c_mesh.msh               325,965  EDAAD5198B2846413D36C0ADC202B1DB3F58EF8EAA895838BDEF2B024C511012
1c_mode_components.png     82,333  3AF5EBAA0EF6EC5F6C2B3526A1CC5980391B749477E59E3712AD07F47C83D181
1c_parameter_sweeps.png   102,639  B8C301743DFEF650B0454046C1CE19552DC34C5D746C7B37BC284A5429A4B447
1c_photon_projection.png   54,454  AB17CC44635D9B6C37F27F5BA0B1146B571A04456C3DA41CD6F3D36701AA5966
1c_results.json            27,923  F12113DB550277187B0F104DC851FF3B589D9D44BFEF013112DE2B8ADB529F3E

1D
1d_convergence.png              48,826  DD12DEB4C544442A59814E19FE14A8875146505AEE40C6376CD6CDA23F886B75
1d_corner_parameter_sweeps.png  90,058  5C365D7B497AF429069A96D4EA4236EFF2D91170E354909F87E9EACC4086FF43
1d_fields.npz                1,276,358  9E5FB1E6841A606018CEAD8BF7A340813C42B333ADB69CDC30D273AE37AFBD74
1d_geometry.png                 33,545  58EE65BDA5C8651E8E958286A5D6D284BD599C36D41259D78917CF0C48E3A2EA
1d_intensity_poynting.png       51,467  FBC73C589EAD63A7E210465B852108720E8D9304B87E2D206692012863A6C8B2
1d_mesh.msh                    180,483  11B2000F09C4A78C07E427B768D9E0A9CC60A9D834291695F90B2430D7946A4E
1d_mode_components.png         107,456  EF25328795A1C91A30A7A91F501BC89E2D534303D4C6699A83C1ACD933F57BE9
1d_photon_projection.png        52,413  3AC6F4DAF7C590B552FE073000079F25048593CFC33C874604F3220682DA7D7D
1d_results.json                 43,771  913B4713C86AD5C0E711D3D520E1FE41B2271C8185A087D8C671A0AE60430072

2A
2a_convergence.png              61,317  BAFF34982E0FFD22BD174B742B086265AF4F0C7061942C95E2B0CAA4F7851359
2a_fields.npz                2,573,678  6C166B4F217A4AB588AF79B8CB061F75ADE8BC109289882A3D44C8FC768CF2B1
2a_gap_wavelength_sweeps.png    64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                 31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png       115,504  BAAC39FFE8FF27EEAC7E916BA96A27E9DC8EBCE55325AB0DA92ABF2AB0AF7989
2a_localized_basis.png         123,152  3904AC05657EF394780121F2EF60F5AF2FEC587BCAA0FA18B4FD0EC079D94866
2a_mesh.msh                    274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                131,934  E0C169E6EFBC79BBC8BEEFB735400CC32E6A4CDA1810728ABAEECD2C7D76CEEC
2a_transfer.png                 53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
```

## 4. Accepted RED, documentation GREEN, and lifecycle fixes

After all four numerical acceptances, the first accepted-artifact contract ran
before publication documentation was changed:

```text
Ran 3 tests in 0.629s
FAILED (failures=4)
```

The two scientific/inventory methods passed. The four intentional failures
were the source READMEs still saying `Status: planned`. The four READMEs and
matching `notes_experiment.md` sections were then updated exclusively from
accepted JSON/NPZ evidence. The accepted suite passed 3/3 in 0.657 s and the
narrowed structural suite passed 14/14 in 0.022 s.

Post-transition reproduction then exposed lifecycle-only comparisons against
the frozen `planned` record in 1D and 2A. Separately routed Task 8/9 fixes allow
only exact built-in-string `planned` or `implemented` status, normalize only
that copied top-level lifecycle field, and compare every non-status leaf with
type and value exactness. Independent reviews approved both. No production
publication was rerun. Final reviewed driver hashes are:

```text
run_1d.py  2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
run_2a.py  E5C19B151E339F27515ADC14C1310BC229E244F57DEC688FF848EB2A2F54C4AB
```

Task 10 also narrowed only the accepted-state assertions in the 1B/1C driver
tests, the shared baseline test, and the environment structure contract. The
complete earlier focused results were 1B 23/23 in 7.602 s, 1C 12/12 in
18.484 s, 1D 19/19 in 21.895 s, and 2A 20/20 in 231.281 s.

## 5. Independent review and Fix Round 1

The first independent Task 10 review found no Critical issue and four
Important gaps plus one overlapping Minor manifest statement:

1. accepted tests trusted stored flags/counts too heavily and did not pin all
   exact grids, mappings, convergence/tracking/closure derivations, carrier
   reuse, or scientifically relevant JSON↔NPZ values;
2. the four README Stage 1 sections omitted governing-equation, boundary,
   phase, power, and sign conventions, and Stage 3 omitted retained values;
3. Notes stated the wrong sign for the second 2A localized column;
4. the report status/ordering and asset-README freeze evidence were stale or
   incomplete;
5. the pre-edit manifest opening did not qualify two later reconstructed test
   snapshots.

Before Fix Round 1 edits, exact apply-patch-created copies of every affected
test, README, Notes file, report, and manifest were stored under
`snapshots/task-10-fix-1-before`; `snapshot-manifest.md` records their hashes.

### 5.1 Authentic RED evidence

Five corruptions were added before the scientific validators were changed:

- swapped 1C artifact values while preserving the key/value sets;
- 1C width-grid `0.60 -> 0.61`;
- 1C tracking `accepted=False, overlap=0.0`;
- 1D `rebuilt_case_count=9`;
- 1C JSON complex amplitude inconsistent with NPZ.

All five `assertRaises` checks failed authentically:

```text
Ran 3 tests in 2.061s
FAILED (failures=5)
```

Stage-scoped README/sign expectations were also added before documentation
changes. The intended RED was:

```text
Ran 1 test in 0.007s
FAILED (failures=5)
```

Those failures were the four missing Stage 1 convention records and the
artifact-derived 2A transform signature.

### 5.2 Scientific contract GREEN

The accepted contract now enforces exact key/value artifact mappings; every
1C/1D/2A grid and mesh/domain/order tuple; independently recomputed 1C/1D
mesh/domain/order drifts, tracking minima and accepted flags, and channel
closure; 1D/2A central-carrier reuse with exactly eight off-carrier rebuilds;
and JSON↔NPZ equality for all scientifically relevant arrays and complex
amplitudes. The embedded five-corruption probe rejects every case rather than
trusting a stored `passed` flag.

The four README Stage 1 sections now record governing equations, units,
geometry, materials, source, finite-domain/no-PML boundary, `exp(+i beta z)`,
phase fixation, forward Poynting normalization, and sign conventions as
applicable. Stage 3 records complete ledgers and retained coefficients,
including 1C quasi-TM `1.5402094977435963e-05+0j`.

Notes now derives the 2A convention from the accepted transform and coupling:

```text
u_A≈(+e_even+e_odd)/sqrt(2); u_B≈(-e_even+e_odd)/sqrt(2)
kappa=(beta_odd-beta_even)/2 = +0.13485113164506213 rad/um
```

The sign test loads the accepted JSON and NPZ transform, reconstructs the
localized beta matrix, requires positive signed kappa, and generates the Notes
signature from the stored coefficient signs. It is not a disconnected wording
literal. Focused Fix Round 1 accepted GREEN was 3/3 in 0.842 s.

## 6. Final verification

Fresh focused accepted-artifact, structure, and baseline verification after
all Fix Round 1 changes:

```text
Ran 21 tests in 0.863s
OK
```

This includes the stage-scoped documentation/sign test and all five mutation
rejections. Fresh canonical discovery, including the full real 2A FEM suite:

```text
python -m unittest discover -s . -p test*.py -v
Ran 173 tests in 314.730s
OK
```

Fresh `py_compile` returned exit 0 for all Task 10 changed tests and the final
reviewed 1D/2A lifecycle drivers/tests. A Markdown-path audit found 84 local
links across the four READMEs and `notes_experiment.md`, with zero missing and
zero escaping Notes 7. Final inventories are exactly 9/10/10/10 files with no
nested entries. Work/staging/backup/task-fixture residue count is zero.

Final lifecycle and protected-file evidence:

```text
1B baseline  implemented  5BF0CFBBDC4ED5FF57C221CE8CBF7C687DF5EC72A050D9B21D42954075828A7A
1C baseline  implemented  3E2FC8483D7919FB7CB9617E743B3F55FC6D0B9F656D5416DB68CF842CE2DC10
1D baseline  implemented  7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
2A baseline  implemented  553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF

1B/1C/1D/2A result status  accepted / accepted / accepted / accepted

notes.md                 55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
generate_1a_figures.py   7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json          C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Final Fix Round 1 documentation/test/manifest hashes:

```text
notes_experiment.md                         174,401  8F17D90D04B5EA620916D796B69ECF42AB8BD0D72604E37D0607CA1A25B7B386
slab/README.md                                3,292  AB54693E588ACDA7F04FBE81CDA6BD0DDB256776EA9AC1CCD562672472B0AD53
rectangular/README.md                         3,774  A60DB0BBD7CC4C6FDA496602BA3B9BBA0F730371C99F72E9D2A07F4D94A6AE18
triangular/README.md                          3,933  9AEB88ECAFCCC6B6633611B539921CC9C421A5CEF46C59337F88275AEC33F9B8
uniform_pair/README.md                        4,517  0A683FEA7700C1FCAAFCD4F1525DAA02CDA8F1CD7F9EF0F2C294E6E295552D9B
test_accepted_experiments.py                 42,805  A88CD4C0E786668EA419028089E8A549F16016F34469C767B027A67023600CD5
task-10-before/manifest.md                    4,545  F32BAFC006110F6B3C15106B133429E72697053786ADFC8420802DBB4C165ED3
task-10-fix-1-before/snapshot-manifest.md     1,306  206801AFBAA8F898329F62453F704EDEC4FE8FD8C5C55EC37F60F44A2D4634C0
```

The original pre-edit report is exactly recoverable as
`snapshots/task-10-fix-1-before/task-10-report.md` with SHA-256
`A5F21C05FA4101A6B272024D31022CAB728C4C959A280F0DE0CD7332D9F83E50`.
The older `task-10-before` snapshot set is qualified accurately: most copies
are contemporaneous, while the two driver-test copies under its
**Post-review reconstruction** heading were reconstructed later and
hash-verified against independently recorded Task 6/7 evidence.

The scientific limitations remain explicit: these are lossless uniform-guide
eigenmode/projection calculations, not PML leakage, material absorption,
launch/interface reflection, insertion loss, or finite-device 2B scattering;
1D does not claim pointwise corner-field convergence.
