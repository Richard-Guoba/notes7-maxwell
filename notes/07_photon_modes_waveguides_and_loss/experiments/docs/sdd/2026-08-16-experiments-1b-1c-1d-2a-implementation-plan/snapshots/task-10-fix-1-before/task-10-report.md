# Task 10 report — production publication and documentation

## Current status

Stopped at the first production command because the approved direct-script
entry point for Experiment 1B failed before any scientific calculation.
No production artifact, status transition, README edit, structural-test edit,
or `notes_experiment.md` edit was made. This report is not a completion claim.

## Pre-production freeze

Fresh canonical discovery began at
`2026-08-17T04:43:51.6580814+01:00` and ended at
`2026-08-17T04:48:00.8060498+01:00`:

```text
Ran 153 tests in 247.876s
OK
TASK10_PREPRODUCTION_CANONICAL_DURATION_S=249.148
TASK10_PREPRODUCTION_CANONICAL_EXIT_CODE=0
```

All four target asset directories contained only their 178-byte `README.md`.
No work, staging, or backup residue existed. Apply-patch-created normalized
pre-edit copies and their manifest are under `snapshots/task-10-before`.

Protected hashes at the freeze:

```text
notes.md                 55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md      AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
generate_1a_figures.py   7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json          C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

The required machine-readable record is
`experiments/docs/1a-and-root-preproduction-hashes.json`.

## Experiment 1B production-command failure

The exact approved direct-script command, using absolute workspace paths,
started at `2026-08-17T04:51:50.1458933+01:00` and ended at
`2026-08-17T04:51:50.7362757+01:00`:

```text
Traceback (most recent call last):
  File "D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\slab\run_1b.py", line 26, in <module>
    from experiments.common.convergence import (
ModuleNotFoundError: No module named 'experiments'
TASK10_1B_DURATION_S=0.590
TASK10_1B_EXIT_CODE=1
```

This is a CLI/package-path failure before numerical work, not a failed
scientific gate. The command was not replaced with a different invocation
because the approved Task 10 protocol requires the exact driver command.

Post-failure safety evidence:

```text
slab real inventory   README.md, 178 bytes
slab baseline status planned
work/staging/backup   none
notes.md SHA-256      55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
notes_experiment.md   AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1
```

The responsible earlier driver task needs a test-first direct-script CLI fix.
Task 10 must resume from the 1B production command only after that fix receives
fresh focused/canonical verification and independent review.

## Resume after reviewed Task 6 direct-entry repair

The Task 6 repair passed independent review. The controller then ran a fresh
canonical process:

```text
Ran 156 tests in 251.408s
OK
```

The approved repaired driver hash is:

```text
run_1b.py  1449DD4867FA96DDB7372989C6DEA010B7FC63F29D8DA9E7053A67036935EC1F
```

At resume, the four records remained `planned`, each target asset directory
remained README-only, no temporary publication residue existed, and every
protected hash above remained exact. Production therefore resumes from the
same 1B command without changing a threshold or scientific input.

## Experiment 1B accepted production publication

The reviewed exact direct-script retry began at
`2026-08-17T05:27:31.9652114+01:00` and ended at
`2026-08-17T05:27:33.9159075+01:00`:

```text
TASK10_1B_RETRY_DURATION_S=1.951
TASK10_1B_RETRY_EXIT_CODE=0
```

The common validator reopened the exact eight required material artifacts
while preserving the pre-existing asset `README.md`. Independent checks
recomputed the parameter hashes, reopened all 28 NPZ real/imaginary members,
verified every gate, verified every production sweep has three points, and
rechecked the analytic targets and solver-version mapping.

Major accepted evidence:

```text
V                                  1.4065702050570639
TE0 u / w                          0.8877591934710543 / 1.0910194114505452
TE0 n_eff                          1.7979471001124276
TE0 beta                           7.2882805177500325 rad/um
complex source amplitude           0.9719981326938862 + 0j
guided probability                 0.9447803699604017
unrepresented probability          0.05521963003959829
analytic/numerical n_eff difference 1.7436510122426085e-6
mesh drift                         5.23100845928326e-6
domain drift                       1.79856129989275e-14
maximum numerical residual         1.3136292933658674e-12
minimum tracked overlap            0.998077944975947
probability closure error          0
spectral group-index drift         3.39059624820948e-9
scientific parameter SHA-256       18e6dfe7413baef4d8a32eeb84b3d2c339302738d16c3e38b558003d7bffe35e
pre-acceptance input SHA-256        fd23bb77710f0e856b7e57362275ca7b3d1648e7b276a14f96b35ddbe8435bf5
```

Artifact hashes and sizes:

```text
1b_allowed_modes.png      47,267  765434B635FD9C3681AD0C2034FE72040A196A13D9ECF172DC8E42B0882F9447
1b_convergence.png        38,695  7C8CAB29FC011C574DC8268CF9DDF09989E0E910D411D0B4C83669944319AAAB
1b_fields.npz            674,254  AFA85532E8B656A773247829ED8F1316F712FA12120CB977335EFA039E6865B0
1b_geometry.png           23,605  D561432022A380FB74D52C38D984046398AD204CDEFD479A2559A2E89E12B915
1b_parameter_sweeps.png   94,432  9A4F8F2311EBF44DA34A36BA10F0C84F88BCCDE40C49FA88EDE7FD1762253E9D
1b_photon_projection.png  56,601  22D56238F90087D1B604F996844D74DCD64562A5EC4425142A12E7B5C2A2ABD6
1b_results.json           36,254  8557BB81A1F4F8038C3B93BE5E0D704B52ECCF805AB6EF2C2E9750306F86AC81
1b_spatial_amplitude.png  60,069  9D76D728C7C5B8C614B9C218E328AA2D550ECE24BF0738D5E17E93E51415A963
```

Only after those checks passed, the 1B parameter status changed from
`planned` to `implemented`. Its full-file SHA-256 changed from
`FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5`
to `5BF0CFBBDC4ED5FF57C221CE8CBF7C687DF5EC72A050D9B21D42954075828A7A`;
the scientific hash is unchanged because status is excluded. The three later
asset targets remained README-only, `notes.md` remained protected, and no
publication residue existed.

## Experiment 1C direct-entry stop

The next exact approved command started at
`2026-08-17T05:29:59.2881592+01:00` and stopped before numerical work at
`2026-08-17T05:29:59.8941748+01:00`:

```text
Traceback (most recent call last):
  File "D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\rectangular\run_1c.py", line 30, in <module>
    from experiments.common.convergence import (
ModuleNotFoundError: No module named 'experiments'
TASK10_1C_DURATION_S=0.606
TASK10_1C_EXIT_CODE=1
```

This is the same direct-script package-path class of failure, now in the Task 7
driver. Per the serial stop rule, 1D and 2A were not started. The accepted 1B
inventory/status remain in place; 1C remains `planned` and README-only; all
protected hashes still match; and no work/staging/backup residue exists. A
reviewed test-first Task 7 direct-entry repair is required before Task 10 can
resume from 1C.

## Resume after reviewed Task 7 direct-entry repair

The Task 7 repair passed independent review and the controller's fresh focused
verification:

```text
Ran 12 tests in 18.677s
OK
run_1c.py SHA-256 999B8D96814525CC668FA0703ECE7EBF1C36204F8BF12C097485328C99671620
```

The controller's canonical attempt reached only six known stale structural
assertions caused by the already-authorized 1B `planned -> implemented`
transition. Those assertions are explicitly replaced by Task 10's accepted-
artifact/implemented-state tests after all four numerical acceptances; no
scientific or direct-entry test failed.

Immediately before resuming, the common validator freshly reopened the exact
accepted 1B material inventory, its parameter status was `implemented`, its
result status was `accepted`, 1C remained `planned` and README-only, all
protected hashes remained exact, and no publication residue existed.

## Experiment 1D accepted production publication

The repaired exact direct-script command began at
`2026-08-17T06:08:55.5530770+01:00` and ended at
`2026-08-17T06:11:55.1344794+01:00`:

```text
TASK10_1D_RETRY_DURATION_S=179.581
TASK10_1D_RETRY_EXIT_CODE=0
```

The common validator reopened the exact nine material artifacts. Independent
checks recomputed both hashes, verified dependency versions and exact grids,
reopened 48 NPZ real/imaginary members, and required named mesh groups `core`,
`cladding`, and `core___cladding`. The three corner cases were valid,
independently meshed, had distinct realized areas, passed projection-quality
checks, and retained the honest `pointwise_convergence_status=not_claimed`.
Every acceptance decision passed.

Major accepted evidence:

```text
accepted mesh/domain/order          0.75 / 1.00 / 1
accepted triangles                  4,628
core/cladding cells                 678 / 3,950
sharp/rounded areas                 0.2 / 0.19909011904469595 / 0.19431324402934963 um^2
principal n_eff                     1.5055011144291677
principal beta                      6.10280160137022 rad/um
principal integrated power          0.9999999999999998 W
principal residual                  7.59773003697319e-14
principal TE fraction               0.9873625516830076
principal effective area            1.2804907019654288 um^2
principal source amplitude          0.9398660717859384 + 0j
retained guided probability         0.8833489798980676
unrepresented probability           0.1166510201019324
mesh drift                          2.07007505834911e-4
domain drift                        3.90911093679502e-5
order spot drift                    4.37944124920042e-4
maximum power error                 4.44089209850063e-16
maximum residual                    2.58080805525408e-13
minimum tracked overlap             0.984916798235107
closure error                       0
scientific parameter SHA-256        73564677919e63ad09be81c7e13d5dc63b0e9698d0a28b0cd1be406808b98b19
pre-acceptance input SHA-256         6ba5dc428ce6b50df6be6b2db3e2fde97a1bbed4c80251c847e6aa8afd67448d
```

Artifact hashes and sizes:

```text
1d_convergence.png              48,826    DD12DEB4C544442A59814E19FE14A8875146505AEE40C6376CD6CDA23F886B75
1d_corner_parameter_sweeps.png  90,058    5C365D7B497AF429069A96D4EA4236EFF2D91170E354909F87E9EACC4086FF43
1d_fields.npz                1,276,358    9E5FB1E6841A606018CEAD8BF7A340813C42B333ADB69CDC30D273AE37AFBD74
1d_geometry.png                 33,545    58EE65BDA5C8651E8E958286A5D6D284BD599C36D41259D78917CF0C48E3A2EA
1d_intensity_poynting.png       51,467    FBC73C589EAD63A7E210465B852108720E8D9304B87E2D206692012863A6C8B2
1d_mesh.msh                    180,483    11B2000F09C4A78C07E427B768D9E0A9CC60A9D834291695F90B2430D7946A4E
1d_mode_components.png         107,456    EF25328795A1C91A30A7A91F501BC89E2D534303D4C6699A83C1ACD933F57BE9
1d_photon_projection.png        52,413    3AC6F4DAF7C590B552FE073000079F25048593CFC33C874604F3220682DA7D7D
1d_results.json                 43,771    913B4713C86AD5C0E711D3D520E1FE41B2271C8185A087D8C671A0AE60430072
```

Only after validation, the 1D status changed to `implemented`; its full-file
SHA-256 changed from
`6BA5DC428CE6B50DF6BE6B2DB3E2FDE97A1BBED4C80251C847E6AA8AFD67448D`
to `7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014`.
The 2A target remained planned/README-only, protected notes were unchanged,
and no publication residue existed.

## Experiment 2A direct-entry stop

The final exact production command started at
`2026-08-17T06:13:59.3148849+01:00` and stopped before numerical work at
`2026-08-17T06:14:00.1000162+01:00`:

```text
Traceback (most recent call last):
  File "D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch02_two_waveguides\uniform_pair\run_2a.py", line 32, in <module>
    from experiments.common.convergence import (
ModuleNotFoundError: No module named 'experiments'
TASK10_2A_DURATION_S=0.785
TASK10_2A_EXIT_CODE=1
```

This is the same direct-script package-path defect, now in the Task 9 driver.
The exact accepted 1B/1C/1D inventories and implemented records remain intact;
2A remains `planned` and README-only; protected hashes remain exact; and no
publication residue exists. The numerical/documentation sequence must resume
from 2A only after an independently reviewed, test-first Task 9 direct-entry
repair. No README, root notes, or accepted-artifact test has been edited yet.

## Resume after reviewed Task 9 direct-entry repair

The Task 9 repair passed independent review and the controller's fresh focused
verification:

```text
Ran 19 tests in 223.883s
OK
run_2a.py SHA-256 B7DF28C06C34852D0C805CFEE37254C5BA9C25231B117ACC0E961C1135CEE451
```

The controller's canonical attempt had only known transient planned-state
assertion failures caused by the authorized implemented transitions for
1B/1C/1D. Those assertions are replaced by Task 10 after the final acceptance;
no Task 9 scientific or entry-point regression failed.

Immediately before resuming, the common validator freshly reopened all three
accepted material inventories and their implemented records, 2A remained
`planned` and README-only, protected hashes remained exact, and no publication
residue existed.

## Experiment 2A accepted production publication

The repaired exact direct-script command began at
`2026-08-17T06:37:26.8787980+01:00` and ended at
`2026-08-17T07:00:15.2714769+01:00`:

```text
TASK10_2A_RETRY_DURATION_S=1368.393
TASK10_2A_RETRY_EXIT_CODE=0
```

The common validator reopened the exact nine material artifacts. Independent
checks recomputed both hashes and version mappings, reopened all 80 NPZ
real/imaginary members, and required named `core_a`, `core_b`, cladding, and
both interface mesh groups. They independently recomputed Gram and full-versus-
reduced array discrepancies, isolated-guide/1C agreement, parity signs,
transfer-length formulas, detuned maximum-transfer formulas, and every
specialized gate at all device, wavelength, convergence, and spectral points.

Major accepted evidence:

```text
accepted mesh/domain/order             0.75 / 1.00 / 1
accepted triangles                     7,078
core A/core B/cladding cells            536 / 540 / 6,002
isolated n_eff A / B                    1.5128743345760431 / 1.5128746705149625
isolated A/B difference                 3.3593891934913245e-7
isolated-to-accepted-1C difference      8.540017137459444e-5
even/odd n_eff                          1.4763795150556487 / 1.5429124100224565
even/odd mirror overlap                 +0.9996668970401745 / -0.9998649820073944
beta A / beta B                         6.119603439269914 / 6.1196034392699135 rad/um
kappa / delta / Omega                   0.13485113164506213 / 4.44e-16 / 0.13485113164506213 rad/um
50:50 / full-transfer length            5.824186670265941 / 11.64837334053188 um
localized Gram deviation                1.0829476385133901e-6
two-state FEM basis residual             1.72060903636825e-8
stored full/reduced discrepancy          7.857993049551866e-7
independent NPZ array discrepancy        7.657598954153039e-7
mesh/domain/order drift                  2.64648099567166e-4 / 1.97841505296781e-4 / 5.88436141568671e-4
maximum power error                      4.44089209850063e-16
maximum residual                         1.70830154374131e-13
minimum tracked overlap                  0.91679392244691
closure error                            0
scientific parameter SHA-256             0c0ab5e1825ccfcc0c215aed54521431832914fff3e5b8ccd15abb4152229ac4
pre-acceptance input SHA-256              d13cc250c5cf48cab9f6783f9331cae907d89f65ab46b621654e35f3b972603e
```

The production width-mismatch cases retain real detuned evidence:

```text
mismatch -0.04 um: delta=+0.01643372211344518 rad/um,
  maximum transferable power=0.9864099018026289, full transfer=null
mismatch +0.04 um: delta=-0.016053566188150015 rad/um,
  maximum transferable power=0.9849678096681519, full transfer=null
```

All three localized gates pass at both detuned points; no full-transfer length
is invented.

Artifact hashes and sizes:

```text
2a_convergence.png              61,317    BAFF34982E0FFD22BD174B742B086265AF4F0C7061942C95E2B0CAA4F7851359
2a_fields.npz                2,573,678    6C166B4F217A4AB588AF79B8CB061F75ADE8BC109289882A3D44C8FC768CF2B1
2a_gap_wavelength_sweeps.png    64,410    92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                 31,002    153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png       115,504    BAAC39FFE8FF27EEAC7E916BA96A27E9DC8EBCE55325AB0DA92ABF2AB0AF7989
2a_localized_basis.png         123,152    3904AC05657EF394780121F2EF60F5AF2FEC587BCAA0FA18B4FD0EC079D94866
2a_mesh.msh                    274,460    FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                131,934    E0C169E6EFBC79BBC8BEEFB735400CC32E6A4CDA1810728ABAEECD2C7D76CEEC
2a_transfer.png                 53,359    08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
```

Only after validation, the 2A status changed to `implemented`; its full-file
SHA-256 changed from
`D13CC250C5CF48CAB9F6783F9331CAE907D89F65AB46B621654E35F3B972603E`
to `553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF`.
All four parameter records are now implemented and all four result records are
accepted. Protected notes and 1A files remain unchanged, and no publication
residue exists.

## Experiment 1C accepted production publication

The repaired exact direct-script command began at
`2026-08-17T05:45:47.9500704+01:00` and ended at
`2026-08-17T05:51:21.9738625+01:00`:

```text
TASK10_1C_RETRY_DURATION_S=334.024
TASK10_1C_RETRY_EXIT_CODE=0
```

The common validator reopened the exact nine material artifacts. Independent
checks recomputed both hashes, verified the FEMWELL/Gmsh/scikit-fem version
mapping, reopened 36 NPZ real/imaginary members, reopened the mesh, and
required physical groups `core`, `cladding`, and `core___cladding`. The five
production grids were exact and every stored decision passed.

Major accepted evidence:

```text
accepted mesh/domain/order           0.75 / 1.00 / 1
accepted triangles                   6,672
core/cladding cells                  1,088 / 5,584
principal n_eff                      1.5129597347474177
principal beta                       6.133036371431807 rad/um
principal power error                0
principal residual                   8.007260468247265e-14
principal TE fraction                0.9919128126615334
principal effective area             1.1341841185790327 um^2
principal core confinement           0.44963601625357397
principal complex source amplitude   0.9649105305820311 + 0j
retained guided probability          0.9310523322653209
unrepresented probability            0.06894766773467909
mesh drift                           4.37914619384472e-5
domain drift                         2.35886568482613e-5
order spot drift                     8.31261564362418e-5
maximum power error                  4.44089209850063e-16
maximum residual                     2.31639263550543e-13
minimum tracked overlap              0.993806268757511
closure error                        0
scientific parameter SHA-256         ac8447b917e2666a7537d0ad50b3c92c2ed717e3600eccc6a567c8cdd3caf268
pre-acceptance input SHA-256          50ef3ddf902dff53f1ee638bc6dcdb4983842f10e4d21041b32c985e17cdd23d
```

Artifact hashes and sizes:

```text
1c_convergence.png         47,442    B41F9D743DFCF42A77B1678ACFF10E38D1AA52C90EAE8449408D3AB76AB56A9D
1c_fields.npz           1,062,882    30535A265C31EE3855B71F3FB1CEE4E99AE891E4847F28E5C4623F52D9FD3FB2
1c_geometry.png            33,148    ED007A4B49765E229A3B24D3D00E9D433B91098FA8A766C0F6F526C7A3877832
1c_intensity_poynting.png  40,305    8BB2763E01F1CB474B49A6F42C08665ABC0C5BE6D9A9321E5E8ECCAC9A1C2B20
1c_mesh.msh               325,965    EDAAD5198B2846413D36C0ADC202B1DB3F58EF8EAA895838BDEF2B024C511012
1c_mode_components.png     82,333    3AF5EBAA0EF6EC5F6C2B3526A1CC5980391B749477E59E3712AD07F47C83D181
1c_parameter_sweeps.png   102,639    B8C301743DFEF650B0454046C1CE19552DC34C5D746C7B37BC284A5429A4B447
1c_photon_projection.png   54,454    AB17CC44635D9B6C37F27F5BA0B1146B571A04456C3DA41CD6F3D36701AA5966
1c_results.json            27,923    F12113DB550277187B0F104DC851FF3B589D9D44BFEF013112DE2B8ADB529F3E
```

Only after validation, the 1C status changed to `implemented`; its full-file
SHA-256 changed from
`50EF3DDF902DFF53F1EE638BC6DCDB4983842F10E4D21041B32C985E17CDD23D`
to `3E2FC8483D7919FB7CB9617E743B3F55FC6D0B9F656D5416DB68CF842CE2DC10`.
The 1D and 2A targets remained README-only, protected notes were unchanged,
and no publication residue existed.

## Accepted-artifact documentation RED checkpoint

After all four production targets were independently validated, published, and
transitioned to `implemented` / `accepted`, the accepted-artifact contract test
was added with `apply_patch` and run before any documentation or accepted-state
structural-test edit:

```text
python -m unittest discover -s notes\07_photon_modes_waveguides_and_loss -p test_accepted_experiments.py -v
Ran 3 tests in 0.629s
FAILED (failures=4)
```

The two non-documentation tests passed: they reopened every exact artifact,
recomputed the frozen hashes and numerical evidence, checked finite JSON and
NPZ data, verified PNG and Gmsh formats and physical groups, and rejected
publication residue.  The only four failures were the intentional 1B, 1C, 1D,
and 2A README documentation assertions: each still said `Status: planned`
instead of `Status: implemented`.  This is the required authentic RED state;
no scientific, numerical, inventory, provenance, or containment assertion
failed.

## Documentation GREEN and accepted-state structural GREEN

The four source READMEs and the matching `notes_experiment.md` sections were
updated with `apply_patch` from accepted JSON/NPZ evidence.  Each retains the
five required headings exactly once and in order, records implemented/
accepted status, gives the production inputs, modes, photon/channel ledger,
executed sweeps and gates, links every material artifact, provides the exact
driver reproduction command, and separates still-planned PML leakage,
material loss, interface reflection, and 2B scattering.

Fresh accepted-artifact GREEN:

```text
Ran 3 tests in 0.657s
OK
```

The structural test was narrowed to implemented parameter records and exact
accepted asset inventories while preserving the source-directory no-result
guard and explicit nested, extra-artifact, missing-field/output, and status-
regression rejection.  Its focused result was:

```text
Ran 14 tests in 0.022s
OK
```

## Accepted-state focused-test investigation

The fresh 1B combined analytic/driver suite first exposed two planned-state
assertions after 21 scientific/behavioral tests passed.  Only those test
expectations were changed to the exact implemented status and accepted
inventory; the rerun passed:

```text
Ran 23 tests in 7.602s
OK
```

The analogous 1C test-only state expectations were narrowed and its full real
FEM suite passed:

```text
Ran 12 tests in 18.484s
OK
```

The next 1D focused run stopped before FEM.  Both the direct CLI and class
fixture pass the now-implemented canonical parameter file to
`_validate_frozen_external_record`, but `run_1d.py` compares the entire record
to an immutable approved JSON literal whose status remains `planned`:

```text
ValueError: Experiment 1D external parameters must exactly match the frozen planned baseline
Ran 5 tests in 2.847s
FAILED (failures=1, errors=1)
```

Inspection found the same whole-record planned-status comparison in
`run_2a.py`.  This is a status-transition compatibility defect, not a
scientific or numerical-gate failure, but it also prevents the documented
post-acceptance reproduction commands from running.  Per scope, Task 10 did
not edit either reviewed production driver and requested controller routing
for test-first Task 8/9 fixes.

The independently reviewed Task 8 repair accepts only exact built-in string
statuses `planned` and `implemented`, normalizes that top-level lifecycle field
on a copy, and still compares every scientific field to the immutable in-code
contract.  Its review passed with zero findings.  Fresh Task 10 controller
verification then passed the complete 1D suite:

```text
Ran 19 tests in 21.895s
OK
```

The shared baseline contract also contained one stale planned-only assertion
for each accepted experiment.  After snapshotting that file with
`apply_patch`, the single assertion was narrowed to require `implemented`;
all frozen values, solver versions, invalid-input tests, and selected-value
guards remain unchanged:

```text
Ran 4 tests in 0.003s
OK
```

The corresponding 2A lifecycle repair remains separately routed for Task 9
review before Task 10 continues to the expensive 2A focused and canonical
runs.

## Experiment 1D direct-entry stop

The next exact command started at
`2026-08-17T05:53:05.2176828+01:00` and stopped before numerical work at
`2026-08-17T05:53:05.8447571+01:00`:

```text
Traceback (most recent call last):
  File "D:\Desktop\summer research\notes\07_photon_modes_waveguides_and_loss\experiments\ch01_single_waveguide\triangular\run_1d.py", line 30, in <module>
    from experiments.common.convergence import (
ModuleNotFoundError: No module named 'experiments'
TASK10_1D_DURATION_S=0.627
TASK10_1D_EXIT_CODE=1
```

This is the same direct-script package-path defect, now in the Task 8 driver.
Per the serial stop rule, 2A was not started. The exact 1B and 1C accepted
inventories remain published with implemented parameter records; 1D and 2A
remain `planned` and README-only; protected hashes remain exact; and no
publication residue exists. Task 10 must resume from 1D only after an
independently reviewed, test-first Task 8 direct-entry repair.

## Resume after reviewed Task 8 direct-entry repair

The Task 8 repair passed independent review and the controller's fresh focused
verification:

```text
Ran 17 tests in 22.296s
OK
run_1d.py SHA-256 A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34
```

The controller's canonical attempt had only ten known transient structural
failures caused by the authorized accepted-state transitions for 1B/1C. Those
planned-only assertions are replaced by Task 10 after all four acceptances; no
Task 8 scientific or direct-entry regression failed.

Immediately before resuming, the common validator freshly reopened the exact
accepted 1B/1C material inventories and their implemented records, 1D remained
`planned` and README-only, protected hashes remained exact, and no publication
residue existed.

## Final Task 10 verification and disposition

The separately routed Task 9 lifecycle repair passed independent review after
adding type-exact comparison of every non-status JSON leaf.  Exact built-in
string statuses `planned` and `implemented` share one immutable scientific
contract; invalid/missing/non-string status and any type or value drift reject
before temporary work, meshing, FEM, or output.  The final reviewed production
driver hashes are:

```text
run_1d.py  2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
run_2a.py  E5C19B151E339F27515ADC14C1310BC229E244F57DEC688FF848EB2A2F54C4AB
```

No production publication was rerun for those lifecycle-only fixes.  Fresh
Task 10 focused verification of every experiment completed as follows:

```text
1B analytic + driver     23/23   7.602s
1C full focused          12/12  18.484s
1D full focused          19/19  21.895s
2A full focused          20/20 231.281s
```

The final combined accepted-artifact, environment-structure, and shared-
baseline contract run passed after the focused suites:

```text
Ran 21 tests in 0.667s
OK
```

One first combined attempt observed a just-finished 2A test fixture's nested
`.work-2a-*` path while its owning Windows temporary-directory cleanup was
still completing.  The path disappeared through that fixture without any
manual delete; the immediate fresh rerun above passed and the final residue
scan was zero.

The final post-self-review canonical discovery began at
`2026-08-17T08:56:40.4510126+01:00`, ended at
`2026-08-17T09:01:16.9472644+01:00`, and passed every Notes 7 test:

```text
python -m unittest discover -s notes\07_photon_modes_waveguides_and_loss -p test*.py -v
Ran 173 tests in 275.229s
OK
```

Fresh `py_compile` returned exit 0 for the accepted-artifact test, structural
test, shared baseline test, Task 10's 1B/1C accepted-state driver-test edits,
and the reviewed 1D/2A lifecycle driver/test files.

Final implemented baseline hashes:

```text
1B 5BF0CFBBDC4ED5FF57C221CE8CBF7C687DF5EC72A050D9B21D42954075828A7A
1C 3E2FC8483D7919FB7CB9617E743B3F55FC6D0B9F656D5416DB68CF842CE2DC10
1D 7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
2A 553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

Final Task 10 documentation/test hashes and sizes:

```text
notes_experiment.md                 173975 456FA2DC7973CCCA2A4A710AF41FF140C75255D8343DAD5D43C341DCAB329A93
slab/README.md                        2757 4687920204E11F526509FBEC0AFA3105E937FBF73105691D796602C01EF56BF9
rectangular/README.md                 3020 464BD14C207F90AB43CC42FEEA19FDC9398D3195AFDAC3AA6B42B6DCBCD2DE7A
triangular/README.md                  3314 AF8AEC00FC9FEE9FE6303D6FACC22B5EDE95A14F8ACA718EC3F803BD2EBFE07E
uniform_pair/README.md                3725 7528EC26933A1D3431E7B7E50930D4D42C14AF99C1983069F2C7CE8DDE9DE6E3
test_accepted_experiments.py         24689 A3A14BB9F33837EE14CBC8EA99B7CA5968D2750AA5511841277F6CBB80C88198
test_environment_structure.py       19016 FCB6A3C61C35616A0A290512DCB35EA1E01FFCE28CFE0EC9125525E47126A268
common/test_baseline_parameters.py    7649 89E1A5CFE7A9A84E1BF9AD311DA610EA4B01C2F1A5FF4F7DD2F299C0B49762E0
slab/test_run_1b.py                  18235 4E5A527FA4199F257479D21BAB0F01712E4EDF7D405E652BAC1E603B99232490
rectangular/test_run_1c.py           27467 5A1A9702D006C80C10924B209D80010BE43869924C0750D002A9785A32C3190B
```

The final asset directories contain exactly 9/10/10/10 files for 1B/1C/1D/
2A respectively, including their preserved README and no nested entries.  All
expected PNG/JSON/NPZ/MSH link targets resolve beneath Notes 7.  Every result
remains `accepted`, every baseline remains `implemented`, and every stored
scientific, artifact, provenance, version, format, and gate assertion passes.

Protected hashes remain exact:

```text
notes.md                  55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440
generate_1a_figures.py    7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50
1a_results.json           C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6
```

Final work/staging/backup/task-fixture residue count is zero.  The honest
scientific limitations are unchanged: the accepted cases are lossless
uniform-guide eigenmode/projection calculations; they do not claim PML
leakage, material absorption, launch/interface reflection, insertion loss, or
finite-device 2B scattering, and 1D does not claim pointwise corner-field
convergence.

## Self-review corrections and final handoff evidence

The first independent self-review reported three Important evidence/protocol
gaps and no Critical findings.  Task 10 corrected them before handoff:

1. `test_accepted_experiments.py` now independently walks every 2A tracking
   assignment and channel ledger, derives the minimum tracked overlap and
   maximum closure error, checks each assignment/permutation and every numeric
   channel, and compares the derived values with the named acceptance gates.
   It also pins each experiment's exact complete runtime-version mapping,
   rather than checking only the solver-version subset.  A fresh accepted run
   passed 3/3 in `0.692s`; in-memory mutations setting closure to `0.5` or a
   tracking assignment to `accepted=False, overlap=0.0` were both rejected.
   The reviewer independently confirmed rejection of closure, tracking, and
   version corruptions and passed the accepted suite 3/3 in `0.661s`.
2. The contemporaneous Task 10 snapshot set had inadvertently omitted the
   existing 1B and 1C driver-test files before their narrow accepted-state
   edits.  This timing/protocol omission cannot be retroactively converted
   into a contemporaneous snapshot and is disclosed here.  Complete pre-edit
   copies were recovered by reversing only Task 10's recorded status,
   real-inventory, and explanatory-comment transitions.  Their byte hashes
   exactly match the independently recorded approved Task 6/7 pre-Task-10
   hashes:

   ```text
   ch01_single_waveguide__slab__test_run_1b.py
     FB36225541E17B802B5F3FBE1E01EE8D4E653645E54AABD5CC9DE3B73DD7EF20
   ch01_single_waveguide__rectangular__test_run_1c.py
     6F35E9D2CF00297FFBBEAB24190EA88C3E399D8219E76D4D1EF305A46B6B582E
   ```

   They were added with `apply_patch`; the snapshot manifest explicitly labels
   them exact recovered copies, not contemporaneous captures.
3. The accepted 1D/2A Stage 2/3 documentation now includes the previously
   omitted accepted complex coefficients, 2A global propagation constants,
   unit-power and algebraic-residual evidence, and the numeric full 2A channel
   ledger.  Stage-scoped documentation assertions pin those values in both
   source READMEs and `notes_experiment.md`.

After these corrections, the combined accepted-artifact, structural, and
shared-baseline suite passed 21/21 in `0.667s`; changed Python compiled with
exit 0; and the fresh canonical run above passed 173/173.  The final exact
asset inventories remain 9/10/10/10 files including the preserved READMEs,
all four baselines remain `implemented`, all result records remain `accepted`,
all expected artifact links resolve, protected root-note/1A hashes remain
exact, and the final residue count is zero.  The focused re-review found no
other Critical, Important, or Minor issue; its only remaining note was to
refresh this report, which this section and the corrected final hashes above
complete.  Task 10 is ready for independent review.
