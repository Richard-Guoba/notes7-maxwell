# Task 11 Fix Round 1 shared-file pre-edit manifest

Created through `apply_patch` before the controller-owned integration edits.
Each snapshot below was verified byte-for-byte against its live source.

| Live file | Snapshot | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `experiments/test_accepted_experiments.py` | `test_accepted_experiments.py` | 42,805 | `A88CD4C0E786668EA419028089E8A549F16016F34469C767B027A67023600CD5` |
| `final-verification.md` | `final-verification.md` | 22,961 | `30E04CFC871C893F686B60BABA5E88AE9B490B56415CD1B6B7EF04A2A51527E2` |
| `task-10-report.md` | `task-10-report.md` | 21,398 | `8BCF2EB9786FF1861865C3434E51C4768B0B8D75911E9809A50F75B78CFBE01C` |
| `progress.md` | `progress.md` | 14,198 | `19DDDB315A1FF3C7D54C4D99666C97755753600297FECE3DA2D2B5A1A40D3021` |

`progress.md` remained untouched until all owner Fix Round 1 tests and reviews
and the controller's focused 22/22 and compilation checks passed. It was then
snapshotted byte-for-byte immediately before adding the Task 11 state.
