# Task 11 Experiment 2A convergence review package

This is a read-only snapshot-to-live package for the 2A portion of the Task 11
formal review fix. Review the four `.diff` files against `task-11-brief.md`,
`final-verification.md`, the controller verdict, the live accepted JSON/NPZ,
and the pre-change manifest in `../task-11-2a-convergence-before/manifest.md`.

## Required behavior

- Plot the accepted mesh, domain, and real order drifts plus global Gram, FEM
  two-state-basis, and conservative full-vs-reduced diagnostics.
- Give every series concise unambiguous labels, dimensionless units, and the
  existing strict `1e-3` threshold.
- Do not invent order evidence in the one-point reduced test profile.
- Preserve all solver, parity, tracking, localized-basis, coupling, and scalar
  science.
- Regenerate only the accepted 2A publication transactionally; require
  `status=accepted`, parameter status `implemented`, exactly nine generated
  artifacts plus README, and no residue.
- Do not edit shared accepted tests, Task 10 files/manifests, final verification,
  progress, shared plotting code, or 1B/1C/1D.

## Exact before/live hashes

```text
file             before                                                            live
run_2a.py        E5C19B151E339F27515ADC14C1310BC229E244F57DEC688FF848EB2A2F54C4AB  1FBBA6F49DDA9E73B53531CE6A76FBEE1150FF0D8377C9E00C035C52EEFCBF0F
test_run_2a.py   A547727C446A491E6DDE53C9CC224FA992B100643CAD21556AC67677C08CC76F  31D2F91E726C685F9AAFCE27169A930C18BD57072812081AF479B1B00FA947BD
task-9-report    4F1846A33814B9829E70485946B99F93E0FC64D134AC2026434DDFD51A884C0F  E94F43CB3AB27F42F41FB2B408C3944422A8B76435F3AE0D6B79511AC6063216
asset README     E7A3E4D1C64F03E203D438047B27717AA8FD8FA5171C01088B2171E0BDF10AF7  CD5CFFC502EB5BBCF8D3D1874129CB6EB68A540290AC75EC5D5E6ADD5CA398F3
baseline         553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF  553AC3F3EDD16A5521BD444B361CCA6CEED46878184F5BC730E010E437A48CFF
```

The apply-patch snapshots are byte-identical to the listed before hashes.

## Diff-file hashes

```text
asset-README.diff  1,497   1F30DC62D7C62ECE4CE4EBCFCC791B9A1FAF416BC8FAE069AECBCAE5F43CD7F4
run_2a.diff        6,479   A99494FCC627F39CCF1DD8044744B03E892638556D136A18357BA6A7F220E3A3
task-9-report.diff 12,500  3DD61E6E3BB999F829794F7F628895EE01C02E81884E8B8B0409D11C0CEDD307
test_run_2a.diff   11,353  2D436994744FE394935E0E7D6865546051FB55BAAD9CD82B77A0A1E74ACB2AF3
```

## TDD and verification evidence

```text
argument + rendered-content RED       2 failures / 2 tests / 0.136s
one-point order-truthfulness RED       1 failure  / 1 test  / 0.015s
new convergence GREEN                  3/3 / 0.209s
complete focused 2A                    23/23 / 229.325s
shared plotting + artifact publication 23/23 / 2.548s
final convergence rerun                3/3 / 0.318s
py_compile                              exit 0
production reproduction                 exit 0 / approximately 1,236s
```

Full canonical discovery was intentionally not run during the Task 11
transition, per controller instruction.

## Accepted 2A publication

```text
2a_convergence.png              111,213  D757992567ECFCA5D4341AAF1D0A626B8B9BF078A16C32451719CA5DDC8E5B90
2a_fields.npz                 2,573,678  666AB06D1E9228B4574FA0E0602C23EF66EF7DFC8E6A62ED12DBCDAFA5717FAA
2a_gap_wavelength_sweeps.png     64,410  92230D2306EB1DFD9D93605E4A05A79D0F0E478E4CCDF6425A9307D131FD196C
2a_geometry.png                  31,002  153D0913384A363687EC8DE67D1D73B7C7D092FC16843DEC33670A96E5902EF7
2a_global_supermodes.png        154,803  78F2BC0D39EC582551460D8800EC16DB8AF98922DA34C3E098425AC248F1EA26
2a_localized_basis.png          199,115  5BE3C053A3939E082A16CC00C6C69832884F9F3B4CBADEB69E2A2EDE260823BC
2a_mesh.msh                     274,460  FA1B1608F79EDDB4FC65165B8816FB783D2EE4616776506BB540043BE6EF8699
2a_results.json                 132,496  51AB8047B7A1FA07F79D61E61B246C9B8E07677C90466B35815BD517BD2983DE
2a_transfer.png                  53,359  08A05D84922102922ECF5262D98C47D5B938AF344B53C552C6B959A765E0E109
README.md                            585  CD5CFFC502EB5BBCF8D3D1874129CB6EB68A540290AC75EC5D5E6ADD5CA398F3
```

Exactly ten files, zero subdirectories, accepted result status, implemented
parameter status, and zero work/staging/backup/test residue were observed.

## Displayed accepted dimensionless metrics

```text
mesh Δn_eff                               2.6464809956694424e-4
domain Δn_eff                             1.9784150529722488e-4
order Δn_eff                              5.884361415671169e-4
global Gram ||G-I||_F                     1.0829476326634157e-6
FEM two-state basis residual              1.7206090316405357e-8
conservative full/reduced max ΔP           7.857993016129822e-7
strict gate                               1e-3
```

The final convergence PNG was actually viewed. It is a nonblank RGBA
`2059 x 688` image with all six labels, thresholds, axes, legend, and title
readable and unclipped.

## Protected checkpoint

The post-fix hashes still equal the pre-fix manifest for root notes, 1A,
`notes_experiment.md`, shared plotting source/tests, prohibited
`test_accepted_experiments.py`, Task 10 report, `final-verification.md`, and
`progress.md`. No 1B/1C/1D file was edited by this task.

## Reviewer decision requested

Return `APPROVED` only if there are no Critical or Important findings and the
plot/data/content tests are scientifically honest rather than tautological.
List any Minor finding separately. Verify scope, real accepted metrics,
visual legibility, exact inventory, preserved baseline/science, and residue.
