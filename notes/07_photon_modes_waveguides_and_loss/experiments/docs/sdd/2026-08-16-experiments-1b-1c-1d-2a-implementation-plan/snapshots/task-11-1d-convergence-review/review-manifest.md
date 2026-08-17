# Task 11 1D convergence-publication review manifest

Read-only review scope: only the Experiment 1D convergence-figure correction,
its behavioral tests, the 1D source README clarification, the Task 8 evidence
appendix, and the regenerated accepted 1D asset set.  Do not edit files or run
a production publication during review.

## Exact text before/live/diff hashes

```text
file              before SHA-256                                                    live SHA-256                                                      diff SHA-256
run_1d.py         2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D  34B7778FABAAAD6EE025DDDCD0E1133C45B73C71B5C0B568CD533ECA70879AC2  0FA4203553F76C82F21B42301B739E73AEEE30C751099CA32E016ED27DA4A5E0
test_run_1d.py    BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B  8EA2AEDDA8246B0AD429DC892CEE2DB937F5A1EB1EE04C050C9DE6CF0A9F10C7  884FCAFAA85F847C8DDE6A1C84DB0485BBBEC97FE54513B0F950646A533CAD2C
source README.md  9AEB88ECAFCCC6B6633611B539921CC9C421A5CEF46C59337F88275AEC33F9B8  549303606CF026248385226D15D5403462531D8D342AB2E974D9E6FDDF2A3F69  7BD5EB97B5289E3C72CA38E1E39F2CB8B9E61FC912EFA341DBE0AB1A465EC17B
task-8-report.md   C4C57B8A3B95950B2593BAE390CF6DA767ABA024FB0B0A71E5BB52F275292541  42477C67B6268FFD3A4471FFB2A056DB9FF7DDEA0649920F5EE470EEE778C3C4  74F88AB656CBDC9B38430677EB5CF31281377BDD51BE2847E0A466C0D8145171
```

The report live hash is the package-creation boundary.  A later independent
review verdict/final verification appendix may intentionally change it.

## Asset boundary

The complete pre-edit inventory/hashes are recorded in
`../task-11-1d-convergence-before/manifest.md`.  The final accepted inventory
is exactly:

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

The frozen baseline remains `implemented`, SHA-256
`7AB5802AAB680764BE5775BBD648F8C244CF62B41E49334FADCFE961109F4014`.

## Review questions

1. Does the 1D figure assembler pass the real final mesh, domain, and accepted
   order `n_eff` comparison series, rather than merely claiming order in a
   title?
2. Are the comparisons scientifically aligned with their actual gates, with no
   fabricated/padded order point, and is the reduced test profile honest?
3. Are `Δn_eff [1]` labels unambiguous, readable, and dimensionless, with the
   same existing `1e-3` threshold for all three series?
4. Do the tests exercise the real figure boundary/content and demonstrate the
   missing-order defect without source-text assertions or mocked-solver claims?
5. Does the final PNG visually show all three curves and gate without clipped
   legend/title/axes, and does its metadata state order, units, and threshold?
6. Did the production rerun preserve the accepted scalar science, status,
   exact ten-file inventory, corner limitation, baseline, root/1A hashes, and
   no-loss non-goals?
7. Are the prohibited Task 10/shared/Task 11/1C/2A files untouched by this diff,
   and are the reported shared pre-transition-hash failures classified rather
   than hidden?

## Fresh evidence supplied

```text
targeted convergence tests   2/2 passed
full focused 1D              21/21 passed
shared plot/artifact         23/23 passed
accepted science + README     2/2 passed
environment structure        14/14 passed
py_compile                    exit 0
format/inventory reopen       passed
visual image inspection       passed
temporary/staging residue     0
```

No full canonical run is permitted while the parallel 1C and 2A review fixes
are in flight.  The full shared accepted test currently has controller-owned
pre-transition input-file-hash expectations for regenerated 1C/1D JSON; do
not modify that shared test as part of this review.
