# Task 8 production-entry independent-review package

## Scope

Review only the direct-file entry bootstrap added to Experiment 1D, its three
behavioral regression groups, and the appended implementation evidence.  No
scientific solver behavior, frozen parameter/status, real assets, shared
module, 1B, or 1C file is in scope for modification.

## Exact before snapshots

```text
../task-8-production-entry-fix-before/run_1d.py
../task-8-production-entry-fix-before/test_run_1d.py
../task-8-production-entry-fix-before/task-8-report.md
```

Before SHA-256:

```text
run_1d.py        7A3540E55F846358BBFC832E53FD3D2C5D9A4961899FEB14EE8DC949AA0095EB
test_run_1d.py   A98CB2F2AE2D1B7107484A66E1E27C812E9D2B9A2BB552C97F0660E658F7C3D8
task-8-report.md B02CE64910A660688BB021E190E4FC0C5EFB3C7710579D21843A1EE7B3A2890F
```

## Unified diffs

```text
run_1d.diff
test_run_1d.diff
task-8-report.diff
```

Diff SHA-256:

```text
run_1d.diff        34603ADB293D980E9988F37E71708698C01FE126EA77BDCDBF12F869945B33F8
test_run_1d.diff   296D9F58E3BFD8AB106E7E7DAD38395E1D2768045152BE2DEF6954A58E5A2CDD
task-8-report.diff D726DC4DF029F0016DF13C25E6538BA4CCEAE36E7BB27980BD901C76F656A336
```

Live SHA-256 at package creation:

```text
run_1d.py        A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34
test_run_1d.py   F433D132CD1A7037BA26FA5BEB74408A6C9488C78A984BD37135DAEB9938302B
task-8-report.md 37DA34783B72FA3AF45F5EE983A48990AE688BAE59DD14200ADC65F4BB1275E8
```

## Required review questions

1. Is package import a strict no-op?
2. Does direct execution validate the exact resolved triangular ancestry,
   canonical driver path, and `experiments/__init__.py` marker before editing
   `sys.path`?
3. Is de-duplication lexical, absolute-only, case-normalized, and free of
   resolution/following of arbitrary `sys.path` entries?
4. Is the canonical Notes root guaranteed at index zero while relative and
   unrelated entries retain order?
5. Do the subprocess tests independently prove clean-`PYTHONPATH`, hostile
   shadow ordering, `--help`, and real temporary nine-artifact test output?
6. Did any out-of-scope scientific/status/publication behavior change?

## Verification already captured

```text
new bootstrap unit          1/1 passed
new hostile-shadow process  1/1 passed
new clean direct real CLI    1/1 passed
full focused Task 8         17/17 passed
```

The six-test 1B/1C compatibility selection had five passes and one known Task
10 transient failure: 1C now returns legitimate `parameter_status=implemented`
while its old assertion still expects `planned`.  Reviewers must not request a
Task 8 change to hide that unrelated status-transition mismatch.
