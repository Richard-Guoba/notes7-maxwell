# Notes 7 Maxwell solver

`notes7-maxwell` is a reproducible Linux/WSL command-line workflow for the
Maxwell examples in Notes 7. It exposes accepted SciPy analytic modes,
accepted two-dimensional FEMWELL waveguide modes, and a deliberately limited
DOLFINx three-dimensional PEC-cavity smoke benchmark through one versioned
case format.

New users should start with the [operation manual](docs/operation-manual.md),
which gives copy-paste setup, case-editing, solve, convergence, plotting, and
recovery recipes.

The imported Windows Notes 7 sources and accepted 1A–2A reference artifacts
are frozen regression inputs. Linux runs publish under
`assets/experiments/wsl_validation/`; they never write into the Windows
reference directories or back to `/mnt/d`.

## Bootstrap

The qualified host contract is **Ubuntu 24.04 under WSL2**, an
**x86-64-v3-capable** x86-64 CPU, and the system interpreter
**`/usr/bin/python3.12`**. Other Linux distributions and CPU baselines are not
claimed by this release. Build the independent environments from the
repository root:

```bash
bash scripts/bootstrap_maxwell_2d.sh
bash scripts/bootstrap_maxwell_3d.sh
```

The first environment pins FEMWELL 0.1.12 and the analytic/2D stack. The
second is a Conda environment with complex PETSc/SLEPc, MPICH, DOLFINx,
PyVista, and the 3D export stack. The committed lock files are
`environments/requirements-linux-2d.lock` and
`environments/maxwell-3d-explicit.lock.txt`.

Check both environments without activation:

```bash
bin/notes7-maxwell verify-environment
```

Use `--environment maxwell-2d`, `--environment maxwell-3d`, or
`--analysis-type ANALYSIS_TYPE` to select one explicitly.

## Commands

The launcher always selects a repository-owned interpreter; shell activation
is not required.

```bash
# Validate and materialize defaults without meshing or solving.
bin/notes7-maxwell check cases/1a_circular_analytic.json

# Solve, evaluate every declared gate, render, hash, and publish atomically.
bin/notes7-maxwell solve cases/1a_circular_analytic.json

# Run the convergence/comparison workflow declared by the case.
bin/notes7-maxwell converge cases/2a_uniform_pair.json

# Verify an immutable result, then write only regenerated PNGs to a new directory.
bin/notes7-maxwell plot assets/experiments/wsl_validation/CASE/FINGERPRINT

# Audit the isolated environments with their real smoke operations.
bin/notes7-maxwell verify-environment --environment maxwell-2d

# Inspect deterministic backend ownership and qualification level.
bin/notes7-maxwell list-backends --json
```

`solve` and `converge` accept `--output ROOT`. The default is
`assets/experiments/wsl_validation`. They also accept
`--profile production|test` for analytic and 2D cases. Production evidence
can become `accepted`; reduced test evidence can only become `smoke-test`.
`solve` and `converge` have distinct workflow-bound fingerprints. A
`converge` result also records the backend-declared levels (or the exact
analytic level) and every observed acceptance comparison.

Analytic and 2D fingerprints are workflow-bound and include their complete
local generating-source closure. **3D smoke fingerprints are workflow-neutral**:
`solve` and `converge` address the same locked TE101 smoke
evidence because the 3D qualifier itself always performs the full fixed
convergence and MPI protocol.

Example cases are:

- `cases/1a_circular_analytic.json` and `cases/1b_slab_analytic.json` —
  analytic scalar modes;
- `cases/1b_slab_fem.json`, `cases/1c_rectangular.json`, and
  `cases/1d_triangular.json` — FEMWELL waveguide modes;
- `cases/2a_uniform_pair.json` — coupled-waveguide supermodes; and
- `cases/3d_pec_cavity_te101.json` — the locked 3D PEC-cavity smoke benchmark.

## Artifacts and status

Accepted evidence is published as
`ROOT/{case_id}/{case_fingerprint}/`. Smoke-only evidence is isolated under
`ROOT/_smoke/`; failed numerical gates are preserved under
`ROOT/_unaccepted/` and return a nonzero status. An existing immutable result
is never replaced.

A normal run contains `input.json`, `result.json`, `validation.json`,
`environment.json`, `manifest.json`, `solver.log`, portable field data, and
the applicable plots. Every manifest entry has a SHA-256, byte size, format,
physical meaning, units, and case fingerprint. `plot` verifies this manifest
before reading fields and never changes the source directory. Its output must
be on the native Linux filesystem outside `/mnt` and cannot be the source
result directory or any descendant of it.

Statuses have these meanings:

- `planned` — declared work with no execution evidence;
- `implemented` — code exists, but no qualification decision is implied;
- `computed-unaccepted` — execution completed but one or more gates failed;
- `smoke-test` — bounded integration evidence, not a research result;
- `accepted` — the locked production gates passed; and
- `failed` — input, environment, backend, or orchestration failed.

## Limits

The 3D backend is smoke-only. It proves a non-cubic vacuum PEC TE101 cavity
against an analytic frequency, an independent algebraic residual, three mesh
levels, a real two-rank MPI equivalence run, and portable field export. It is
not a Notes 7 research-scale 3D device result and makes no claim about ports,
PML, radiation loss, scattering matrices, finite couplers, or production
device design.

On the qualification host the retained fine serial cavity solve took 15.567
seconds, while the required two-rank fine MPI audit took 823.128 seconds.
The full 3D pytest selection therefore commonly takes about 14–16 minutes.
The MPI comparison is evidence of equivalence, not a performance claim.

Pytest uses the declared marker `maxwell_3d` for DOLFINx-dependent tests.
Run those tests with the 3D interpreter. Marker filtering alone cannot make a
2D interpreter collect a module whose imports require DOLFINx, so the 2D
suite should exclude the four DOLFINx-importing modules by path.

See [the case schema](docs/maxwell-case-schema.md),
[the backend extension guide](docs/adding-a-backend.md),
[the environment audit](docs/reports/environment-audit.md), and
[the release verification](docs/reports/release-verification.md).

## Public GitHub handoff

This tree is ready for a public repository, but setup is intentionally local
and credential-free. After review, the maintainer can create a public
repository and then configure a remote with their normal authenticated GitHub
workflow. No token, username, remote URL, repository creation, or push is
performed by the release task.

Suggested publication metadata:

- repository: `notes7-maxwell`
- default branch: `main`
- release tag: `v0.1.0`
- description: `Reproducible analytic, FEMWELL 2D, and DOLFINx 3D Maxwell mode solver for Notes 7`

The project is licensed under the MIT License; see [LICENSE](LICENSE).
