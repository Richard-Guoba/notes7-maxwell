# Task 10 pre-edit snapshot manifest

Most snapshots in this directory were captured contemporaneously before the
corresponding production publication or status/document edit. All text
snapshots were created with `apply_patch`; their content matches the source
after CRLF/LF and terminal-newline normalization. The two driver-test copies
identified under **Post-review reconstruction** were reconstructed later from
independent pre-edit hashes and are not contemporaneous snapshots.

| Source | Pre-production SHA-256 |
| --- | --- |
| `experiments/ch01_single_waveguide/slab/baseline_parameters.json` | `FD23BB77710F0E856B7E57362275CA7B3D1648E7B276A14F96B35DDBE8435BF5` |
| `experiments/ch01_single_waveguide/slab/README.md` | `77B179ACC9254A8271ECF27E533ED8733D260C468E442356A9A762397F683E29` |
| `experiments/ch01_single_waveguide/rectangular/baseline_parameters.json` | `50EF3DDF902DFF53F1EE638BC6DCDB4983842F10E4D21041B32C985E17CDD23D` |
| `experiments/ch01_single_waveguide/rectangular/README.md` | `A39F628740F48BC7C683D8B42BF1A610BA733FFA9089B060E6B5EDD1FB724854` |
| `experiments/ch01_single_waveguide/triangular/baseline_parameters.json` | `6BA5DC428CE6B50DF6BE6B2DB3E2FDE97A1BBED4C80251C847E6AA8AFD67448D` |
| `experiments/ch01_single_waveguide/triangular/README.md` | `38284409F6AF45F4C6446D945FBD144387D5305CAA1A3DC555C1840976FFD1A2` |
| `experiments/ch02_two_waveguides/uniform_pair/baseline_parameters.json` | `D13CC250C5CF48CAB9F6783F9331CAE907D89F65AB46B621654E35F3B972603E` |
| `experiments/ch02_two_waveguides/uniform_pair/README.md` | `4428C8DA8C38A19126BC0C366680B383D543B651792CC9F69FA4D57AB5B563DC` |
| `experiments/test_environment_structure.py` | `1863E65F47F6CA96C7E279AF99BD55CD37ACD15EBB4D6DBC5646AA0A0990BA69` |
| `notes_experiment.md` | `AE7AE01976796090F7029B513F3373A8FF188F8A447E5FDC37F38571A4C7FCA1` |

Protected/no-edit hashes:

- `notes.md`: `55C532404461896E13FC202C9C6D49FDC2088944A84517A27A41BF87396F5440`
- `generate_1a_figures.py`: `7AD7F0C62425BE133F086074B215A7EF4807BE89C45999E3C0C0243ED4606E50`
- `1a_results.json`: `C6E8CEC5470CCA3719A01EDFCE9B9FF77550492474712B66D35D94D8814989F6`

Each target asset directory initially contained only its 178-byte `README.md`;
there was no work, staging, or backup residue.

## Reviewed direct-entry repair before production resume

The independently reviewed Task 6 repair changed only the direct-entry
bootstrap and its tests/report. The approved live driver hash at resume is:

```text
run_1b.py  1449DD4867FA96DDB7372989C6DEA010B7FC63F29D8DA9E7053A67036935EC1F
```

The controller's fresh post-repair canonical verification was:

```text
Ran 156 tests in 251.408s
OK
```

Immediately before resuming, all four baselines were still `planned`, all four
real target directories were still README-only, protected hashes still matched
this manifest, and no work/staging/backup residue existed.

## Additional accepted-state structural-test snapshot

Canonical verification after lifecycle transition exposed one additional
shared planned-only status assertion in
`experiments/common/test_baseline_parameters.py`.  Before Task 10 edited that
test, its complete content was snapshotted with `apply_patch` as
`07_photon_modes_waveguides_and_loss__experiments__common__test_baseline_parameters.py`.
The normalized snapshot is content-identical to its source at that point; the
source SHA-256 was
`837EF59CA06B39C2A0CB582B7DD209CFBF9D085277D294430BFE89C8D503ACF1`.
This later snapshot does not claim to be part of the pre-production set above.

## Post-review reconstruction of two omitted pre-edit test copies

Task 10's narrow accepted-state edits also changed the existing 1B and 1C
driver tests, but those two files were inadvertently omitted from the
contemporaneous snapshot set.  Self-review caught the omission.  The two files
below were reconstructed afterward by reversing only Task 10's recorded
status, real-inventory, and explanatory-comment transitions.  Their complete
byte hashes exactly match the approved pre-Task-10 hashes independently
recorded by Tasks 6 and 7:

| Reconstructed file | Verified pre-Task-10 SHA-256 |
| --- | --- |
| `ch01_single_waveguide__slab__test_run_1b.py` | `FB36225541E17B802B5F3FBE1E01EE8D4E653645E54AABD5CC9DE3B73DD7EF20` |
| `ch01_single_waveguide__rectangular__test_run_1c.py` | `6F35E9D2CF00297FFBBEAB24190EA88C3E399D8219E76D4D1EF305A46B6B582E` |

These are exact recovered pre-edit copies, but they are not represented as
contemporaneous snapshots; the timing/protocol omission remains disclosed in
the Task 10 report.
