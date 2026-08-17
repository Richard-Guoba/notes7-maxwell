# Task 8 post-acceptance status-contract review manifest

## Scope

Review only the post-acceptance lifecycle-status correction to Experiment 1D.
The canonical baseline and accepted production artifacts were transitioned by
the independent Task 10 controller before this fix and are not part of this
diff.  Do not edit files during review.

## Exact before/live/diff evidence

```text
file             before SHA-256                                                    live SHA-256                                                      diff SHA-256
run_1d.py        A5B60B9583A2825464A2A5238EA9B9BA6B5E357947864EF210CF7523E1610F34  2BC1B259203C25E9855327DF76B48ED9C470167BBA411507A6A2B9283AE1E79D  54D26EC79B9A8BE1FFEAFEEEF555E35BCCDB0B76A7ED155CC50407B728E6B2D1
test_run_1d.py   F2348CE54D07E47F203064FD58BB6FD00BFFD4A0322CA322DD0F9413D413F7A7  BEA8C7EBB54C3ED423B94204344742F358FABB8AD8F320395819F9F8F6BFF54B  1AF0987F18D0D0E185EF118D5F97AF26293AFFE42E1C6BDE8E8A2E83F5606117
task-8-report.md 558867660D7D5479A960027BFE7D53F7126F7A6602A0B797A0B29F9780FD845C  389ECD8B47DDAF1867E8B99998D9EB211991654045EB9C8A46FC2D71FD0E5910  40D11AF63B7BD718A329DC30D9EF3F795532EC64DC840F9BD87777D28A0CE778
```

The report live hash is the package-creation boundary; recording the review
verdict later will intentionally change it.

Before snapshots:

```text
../task-8-post-acceptance-status-before/run_1d.py
../task-8-post-acceptance-status-before/test_run_1d.py
../task-8-post-acceptance-status-before/task-8-report.md
```

Unified diffs:

```text
run_1d.diff
test_run_1d.diff
task-8-report.diff
```

## Review questions

1. Does the implementation accept exactly the complete approved scientific
   record with lifecycle status `planned` or `implemented`, and no other
   status?
2. Is status the only field normalized, on a copy, while the immutable in-code
   scientific record remains independent of runtime filesystem content?
3. Do invalid, missing, and non-string statuses plus non-status mutations fail
   at `run()` entry before temporary work, building, FEM solving, or output?
4. Do the tests exercise behavior rather than source text, and do they preserve
   the Task 10 accepted-state changes already present in the before snapshot?
5. Does the temporary real-FEM direct CLI continue to serialize
   `inputs.parameter_status=implemented` without touching the production asset
   directory?
6. Is any scientific, publication, canonical-record, shared-module, or
   accepted-artifact behavior changed outside this lifecycle correction?

## Verification supplied to reviewer

```text
LifecycleStatusContractTest: 2/2 passed
full Task 8 focused:          19/19 passed
accepted artifact contract:   3/3 passed
environment structure:       14/14 passed
py_compile:                   passed
```

The separate shared baseline suite currently has four stale planned-only
assertions for the already accepted 1B/1C/1D/2A records.  That Task 10 test
transition is outside this package and must not be hidden or repaired here.
