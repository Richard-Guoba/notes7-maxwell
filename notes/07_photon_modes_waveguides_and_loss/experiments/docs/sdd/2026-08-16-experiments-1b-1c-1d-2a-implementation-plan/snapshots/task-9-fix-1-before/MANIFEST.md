# Task 9 Fix Round 1 pre-change snapshot

All three snapshots were created with `apply_patch` before production, test,
or report edits. CRLF/LF-normalized contents compare exactly equal to their
live sources at the checkpoint.

```text
source run_2a.py          32D12108585321E72FEE799E8607E8E009F906C7231B8363D42891B71404739D
snapshot run_2a.py        4A4FA664D1AEDD7C63768DFD15711604F1E32DD43C4577940C4250AB9EF21052
source test_run_2a.py     68445B3A728341D2D4D6D13F0A973625874C32307204EE44FCDB50AA763535D5
snapshot test_run_2a.py   AB195DE24730B714F59D35ABA7EA393CB3FB5D55DC7B2F9D76C8B7A251682797
source task-9-report.md    8B87D071279ED463568320F256ADCE1327F5BB9210EFB0C503E603074CF0CF87
snapshot task-9-report.md  6E9A1AEBB1B4F7E3979CDA9BA3168D1615CA7B0F0D4F4CED33F33E563A0365B3
```

Byte hashes differ only because `apply_patch` normalized line endings and a
terminal newline; normalized character counts/equality were:

```text
run_2a.py       True  76109 / 76109 characters
test_run_2a.py  True  20904 / 20904 characters
task-9-report   True  17202 / 17202 characters
```

