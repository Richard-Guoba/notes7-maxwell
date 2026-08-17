# Task 11 1D convergence-publication pre-edit manifest

Created before any Task 11 review-fix edit.  Text snapshots in this directory
were created with `apply_patch`.  Accepted binary artifacts are recorded by
exact byte size and SHA-256 because `apply_patch` is text-only; the existing
transactional publisher remains responsible for preserving the prior set on
failure.

## Text and frozen-record hashes

```text
run_1d.py                 2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D
test_run_1d.py            BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B
source README.md          9AEB88ECAFCCC6B6633611B539921CC9C421A5CEF46C59337F88275AEC33F9B8
task-8-report.md          C4C57B8A3B95950B2593BAE390CF6DA767ABA024FB0B0A71E5BB52F275292541
baseline_parameters.json  7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014
```

The baseline status is `implemented`.

## Accepted 1D inventory before correction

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

The exact inventory is ten files and has no subdirectory.

## Defect boundary

The accepted JSON contains the two order points at matching medium mesh and
nominal domain, with order drift approximately `4.379441249200422e-4`, but
the accepted convergence PNG receives only mesh and domain drift series even
though its caption claims order evidence.  The intended fix is plotting-only;
accepted FEM solves, scalar gates, fields, projections, sweeps, units, and
loss limitations are not to change.
