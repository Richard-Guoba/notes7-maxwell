# Task 8: Address final system-review handoff gaps

Apply the final reviewer findings without beginning physical solving for
Experiments 1B--2A. Use TDD for setup/test changes and keep all generated
evidence beneath Notes 7.

## 1. Correct student-facing documentation

Update `experiments/README.md` and `experiments/environment/README.md` to
describe the environment as installed and smoke-verified, not future work.
Give commands that work from their stated directory. Document:

- ordinary setup/rerun using the local environment;
- default restoration from `requirements-win.lock` when it exists;
- explicit `-RefreshLock` use to resolve from `requirements-win.txt` and
  regenerate the lock;
- direct verifier rerun;
- locations/purposes of transcript, native-output log, lock, JSON, and mesh;
- recovery from network failure and an incomplete existing `.venv` without
  automatic deletion or global/`--user` installation;
- WSL is not invoked; 1B--2A remain planned with no physical results.

## 2. Retain native setup output and restore the lock by default

Modify `environment/setup_environment.ps1` safely:

- Accept `[switch]$RefreshLock`.
- Keep all existing containment, reparse-point, no-deletion, transcript, and
  exit-code safeguards.
- Create a unique GUID-bearing `setup-output-*.txt` under `environment/logs/`
  and reparse-check it before writing.
- Capture stdout/stderr and exit code for pip upgrade, dependency install,
  freeze, and verifier. Retain the native output in that UTF-8 setup-output
  log while still showing it to the caller. Log concise step labels; do not
  log secrets.
- When a non-empty lock exists and `-RefreshLock` is absent, install with the
  venv Python from `requirements-win.lock`. On first setup or when
  `-RefreshLock` is supplied, install from `requirements-win.txt`.
- After success, regenerate `requirements-win.lock` from `pip freeze`.
- Never install globally or with `--user`, never delete/recreate an existing
  `.venv`, and never invoke WSL/system/commercial tooling.

Strengthen the structural test to enforce these invariants. Add or factor a
small testable decision helper if useful. Run a RED test before implementation.
After GREEN, run setup once in default lock-restoration mode and verify the
new native-output log contains dependency-install and smoke-verifier output.

## 3. Reconcile planned records with the authoritative protocol

Update 1B `baseline_parameters.json`:

- `materials.absorption_imag_epsilon` is the known analytic baseline value
  `0.0` with unit `1` (no `selection_status`).
- Preserve existing outputs and add explicit protocol outputs for parity,
  cutoff, group index, spectral amplitude, radiation residual, material
  absorption, and reconstructed space-time amplitude. Prefer unambiguous
  snake_case names.

Update 2A `baseline_parameters.json` requested outputs so the contract also
includes: global-mode classification/propagation constants; Gram and projected
beta matrices; both onsite beta values; generalized Rabi frequency/Omega;
isolated-to-onsite discrepancy; basis-validity residual; localized-basis
transformation; group response/dispersion-bandwidth; and separately named
desired-guide, unwanted-guided, leaky/radiative, absorption, and numerical
residual channels. Preserve the existing planned/null inputs and outputs.

Do not add numerical results or change any record from `planned`.

## 4. Enforce experiment-specific fidelity and empty asset boundaries

Strengthen bootstrap-safe tests to assert, for all 1B/1C/1D/2A records:

- exact geometry/material/wavelength/source/numerical key-to-unit inventories
  required by the implementation plan (plus the corrected known 1B zero
  absorption value);
- required requested-output sets, including all new authoritative 1B/2A
  outputs;
- solver/status/ID expectations and no result fields;
- each planned asset directory recursively contains exactly its README and no
  result file or descendant directory.

Add regression fixtures demonstrating missing required record fields/outputs
and nested asset results are rejected by the tests/helpers. Keep temporary
fixtures out of the real planned source/asset directories.

Narrow the pre-existing fallback in `common/test_common_structure.py` so a
`ModuleNotFoundError` is handled only when the missing top-level module is
`experiments`; re-raise any other missing module.

## 5. Evidence and reporting

- Run the full venv discovery suite and unchanged 1A suite.
- Run the revised setup once in default lock mode; confirm its new output log
  is non-empty and contains dependency and smoke evidence.
- Inspect the newest JSON (`smoke-test`, `research_experiment: false`, positive
  triangles, bounded effective index).
- Write `task-8-final-review-fixes-report.md` with RED/GREEN evidence, exact
  files/paths, test counts, setup-output excerpts summarized (not copied at
  length), and the explicit statement that 1B--2A physical solving has not
  begun.
- Add a concise “Final review corrections” addendum to the implementation plan
  explaining the justified authoritative-protocol and reproducibility
  corrections; do not rewrite the root notes.

Do not initialize Git or change root notes/Experiment 1A source or accepted
assets.
