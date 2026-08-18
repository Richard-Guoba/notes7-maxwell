# Notes 7 Maxwell operation manual

This manual is the practical path from a fresh checkout to a checked,
fingerprinted result. It assumes basic terminal use but no prior familiarity
with FEMWELL, DOLFINx, MPI, or the repository layout. Run every command from
the repository root unless the text says otherwise.

## Prerequisites

The qualified release platform is Ubuntu 24.04 under WSL2, on an x86-64 CPU
with the x86-64-v3 instruction baseline. The 2D bootstrap requires the Ubuntu
system interpreter at `/usr/bin/python3.12`. The 3D bootstrap requires Conda
with the `conda-forge` channel reachable. Git, Bash, standard build tools, and
enough free native-Linux disk space are also required.

Check the important host facts first:

```bash
cat /etc/os-release
uname -m
/usr/bin/python3.12 --version
conda --version
pwd
```

The supported working tree and all run outputs live on the native WSL/Linux
filesystem. For example, a checkout below your Linux home directory is safe.
For solver output, never use `/mnt` or a Windows-mounted descendant such as
`/mnt/c` or `/mnt/d`: filesystem semantics and performance there do not meet
the publication contract.

The 3D workflow can use several GiB of memory. Eight GiB or more available to
WSL is a practical floor for the locked cavity qualification. This project
does not edit `.wslconfig`, swap, MPI, UCX, or system settings for you.

## Bootstrap and verify

Both bootstraps consume committed locks. They do not require shell activation:

```bash
bash scripts/bootstrap_maxwell_2d.sh
bash scripts/bootstrap_maxwell_3d.sh
bin/notes7-maxwell verify-environment
```

The 2D bootstrap creates `.environments/maxwell-2d` from
`environments/requirements-linux-2d.lock`. The 3D bootstrap creates or
reconciles `.environments/maxwell-3d` against
`environments/maxwell-3d-explicit.lock.txt`. Its ready marker is valid only
when both the committed lock digest and the actual explicit Conda inventory
match. Verification performs a real serial assembly and an exact two-rank
MPICH probe.

To verify just one environment:

```bash
bin/notes7-maxwell verify-environment --environment maxwell-2d
bin/notes7-maxwell verify-environment --environment maxwell-3d
bin/notes7-maxwell list-backends --json
```

Do not run `source .../activate`. The `bin/notes7-maxwell` launcher selects the
repository-owned interpreter and sanitizes Python import state on every call.
Use `bash scripts/bootstrap_maxwell_3d.sh --refresh-lock` only when deliberately
maintaining the release lock; it is not normal setup and changes a committed
release input.

## Daily workflow

Use one of the seven checked-in cases as a template. Keep your editable copy
outside `notes/`, because that tree is a frozen reference snapshot:

```bash
mkdir -p work/cases runs plots
cp cases/1a_circular_analytic.json work/cases/my-analytic.json
${EDITOR:-vi} work/cases/my-analytic.json
bin/notes7-maxwell check work/cases/my-analytic.json
bin/notes7-maxwell solve work/cases/my-analytic.json --output "$PWD/runs"
```

Read the JSON printed by `solve`. Its `artifact_directory` is the exact result
directory. Regenerate plots into a separate native-Linux directory by copying
that value into this command:

```bash
bin/notes7-maxwell plot runs/CASE_ID/FINGERPRINT --output "$PWD/plots"
```

The normal loop is therefore copy, edit, `check`, `solve` or `converge`, inspect
`validation.json`, and `plot`. `check` does not mesh or solve; use it after
every edit. Never edit a published result to “fix” it. Change the case and run
again so the new input receives a new fingerprint.

## Case JSON

Every case has `schema_version: 1` and these top-level objects:
`geometry`, `materials`, `wavelength`, `boundary_conditions`, `source`,
`solver`, `outputs`, and `acceptance`. `analysis_type` chooses backend
ownership; `geometry.kind` chooses the backend's exact supported semantic
contract. Unknown nested keys are errors because silently ignored physics
would make a run misleading.

A real-valued physical quantity is explicit:

```json
"vacuum": {"value": 1.55, "unit": "um"}
```

Units are part of the backend contract. Checked-in examples use `1`, `um`,
`mm`, `GHz`, `rad`, `deg`, `label`, and `experiment-id` where appropriate.
Do not change `deg` to `rad` without converting both the value and the backend
contract; the triangular template deliberately declares its orientation in
degrees.

A complex value never uses an ambiguous string. It has finite real and
imaginary components:

```json
"jones_x": {"real": 1.0, "imag": 0.0}
```

Acceptance entries use an operator and finite limit:

```json
"eigenpair_residual": {"operator": "lt", "limit": 1e-8}
```

The checked-in acceptance policy is a locked minimum. Omitting a gate,
declaring an empty object, or weakening a limit produces
`computed-unaccepted`; an equal or stricter limit is allowed. For FEMWELL
templates, keep the checked-in `case_id` and accepted parameter SHA-256 fields:
they select and authenticate the frozen driver parameters.

The full field reference is [the case schema](maxwell-case-schema.md).

## Analytic recipe

Use either analytic template:

```bash
bin/notes7-maxwell check cases/1a_circular_analytic.json
bin/notes7-maxwell solve cases/1a_circular_analytic.json --output "$PWD/runs"
bin/notes7-maxwell check cases/1b_slab_analytic.json
bin/notes7-maxwell converge cases/1b_slab_analytic.json --output "$PWD/runs"
```

`1a_circular_analytic.json` is the circular LP01 example;
`1b_slab_analytic.json` is the symmetric-slab TE example. Radius, indices,
wavelength, source width/phase, and supported solver controls are editable.
Analytic results usually complete in seconds and include portable field arrays
and line/field plots.

## Single 2D waveguide recipe

The verified single-waveguide templates are:

```bash
bin/notes7-maxwell check cases/1b_slab_fem.json
bin/notes7-maxwell check cases/1c_rectangular.json
bin/notes7-maxwell check cases/1d_triangular.json
bin/notes7-maxwell solve cases/1c_rectangular.json --profile test --output "$PWD/runs"
bin/notes7-maxwell solve cases/1c_rectangular.json --output "$PWD/runs"
```

Use `--profile test` for a bounded integration trial. It can publish only
`smoke-test`, never `accepted`, and its coarse physics may legitimately miss
production comparison gates. A production solve uses the frozen driver's full
mesh/domain studies. The slab, rectangular, and triangular cases support only
their declared geometry/material/source keys and units.

## Coupled 2D pair recipe

The coupled template reuses the accepted 1C guide model and solves even/odd
supermodes plus a localized two-state basis:

```bash
bin/notes7-maxwell check cases/2a_uniform_pair.json
bin/notes7-maxwell solve cases/2a_uniform_pair.json --profile test --output "$PWD/runs"
bin/notes7-maxwell converge cases/2a_uniform_pair.json --output "$PWD/runs"
```

Edit only supported pair quantities such as edge gap and declared offsets or
mismatches. Keep both guide experiment references and accepted parameter
digests intact. Production convergence includes mesh, domain, power,
residual, overlap, localized-Gram, two-state, and full-versus-reduced gates.

## Smoke-only 3D cavity recipe

The only 3D problem claimed by this release is the locked non-cubic vacuum PEC
TE101 cavity:

```bash
bin/notes7-maxwell check cases/3d_pec_cavity_te101.json
bin/notes7-maxwell verify-environment --environment maxwell-3d
bin/notes7-maxwell solve cases/3d_pec_cavity_te101.json --output "$PWD/runs"
```

There is no reduced 3D `--profile test`. The result status is always
`smoke-test`, even when all gates pass, because it is an integration benchmark
rather than a research-scale device claim. Its dimensions, TE101 target,
degree-one Nedelec discretization, PEC boundaries, three mesh levels, DOF cap,
and exact two-rank equivalence protocol are locked. Ports, PML, radiation
loss, S-parameters, anisotropy, dispersive media, and general 3D devices are
not supported.

## Convergence

`solve` and `converge` are distinct analytic/2D workflows and therefore have
different fingerprints:

```bash
bin/notes7-maxwell converge cases/1a_circular_analytic.json --output "$PWD/runs"
bin/notes7-maxwell converge cases/1c_rectangular.json --output "$PWD/runs"
```

Analytic convergence records the exact analytic level. FEMWELL convergence
records the frozen driver's mesh/domain families and every gate comparison.
For the 3D cavity, the source-bound smoke fingerprint is workflow-neutral:
both commands address the same qualifier, which always performs coarse,
medium, fine, and real two-rank work.

Inspect `result.json` for levels and metrics and `validation.json` for each
observed value, operator, limit, decision, and failure. A successful numerical
solve is not sufficient for acceptance if any policy or regression gate fails.

## Outputs, status, cache, and immutability

The default output root is `assets/experiments/wsl_validation`; using an
explicit native directory such as `--output "$PWD/runs"` through
`bin/notes7-maxwell` is convenient for personal experiments. Release-supported
output entry points reject `/mnt`, linked ancestors, and the frozen `notes/`
tree, so they never write into the Notes snapshot. The direct
`scripts.qualify_maxwell_3d` module is an internal maintenance entry point,
not a general custom-output interface. If you invoke it directly, omit
`--output-root` and keep its default validation root; use the launcher for a
personal custom output directory. Directory layout is:

```text
ROOT/CASE_ID/FINGERPRINT/              accepted production evidence
ROOT/_smoke/CASE_ID/FINGERPRINT/       reduced or smoke-only evidence
ROOT/_unaccepted/CASE_ID/FINGERPRINT/  completed evidence that failed gates
```

Important statuses are:

- `accepted`: locked production gates passed;
- `smoke-test`: bounded integration evidence, not a research result;
- `computed-unaccepted`: computation finished but policy or numerical gates
  failed; and
- `failed`: input, environment, backend, or orchestration did not complete.

The fingerprint binds the materialized case, backend versions, environment
lock, and generating-source identity. Analytic/2D fingerprints also bind
`solve` versus `converge`. A verified existing directory is a cache hit and is
reused without replacement. A stale lock, source, case, or workflow produces
a different fingerprint. Existing accepted and smoke directories are
immutable historical evidence: publication uses atomic rename-no-replace and
will report `already exists` instead of overwriting one.

`manifest.json` lists every artifact's relative path, SHA-256, byte size,
format, physical meaning, units, and case fingerprint. Analytic and 2D
manifests carry generating-source identity directly. In the frozen 3D bundle,
`result.json` and `environment.json` carry that identity and the manifest
hashes both records, so the identity is transitively manifest-bound rather
than duplicated at manifest top level. If hashes, inventory, status, or
identity do not verify, the directory is not a cache hit and `plot` refuses
to consume it.

## Plot and export files

Typical bundles contain `input.json`, `result.json`, `validation.json`,
`environment.json`, `manifest.json`, `solver.log`, one or more `.npz` or mesh
exports, and PNG plots. Common 2D plots include geometry, mesh, complex
electric/magnetic fields, intensity, phase, signed Poynting flux, source
projection, and normalized convergence utilization. The 3D smoke export adds
portable XDMF/HDF5 or VTK-compatible mesh/field data and topology-checked PNGs.

Plot regeneration verifies the source bundle and publishes a new directory;
it never changes the bundle:

```bash
bin/notes7-maxwell plot runs/CASE_ID/FINGERPRINT --output "$PWD/plots"
```

Open PNGs with your usual Linux image viewer. Use the portable mesh/field
files in ParaView or another compatible scientific viewer; do not infer nodal
vectors directly from raw Nedelec coefficients.

## Runtime and resources

`check` and backend listing normally return in about a second. The standalone
2D qualifier and the 3D workflow check their verified cache before numerical
work, so their valid cache hits are also normally about a second. Analytic
solves usually take seconds. The analytic/2D `solve` and `converge` launcher
paths currently solve and render before verifying a matching published
bundle, so an eventual reuse there still pays that computation cost. Single
FEMWELL test profiles are interactive, while production mesh/domain studies
take longer. The full four-case 1B–2A production qualification took about 40
minutes on the release WSL host; the coupled 2A case dominated with 27 solves.

In the retained 3D run, the serial fine solve took 15.567 seconds and the
mandatory two-rank fine equivalence probe took 823.128 seconds (about 13
minutes 43 seconds). Allow 14–16 minutes for a fresh 3D smoke qualification,
several GiB of peak memory, and additional time on a busy or smaller WSL
instance. A valid cache-first 3D reuse is much faster. These timings are
evidence from one host, not performance guarantees.

## Common errors and recovery

- `2D environment Python is missing`: run
  `bash scripts/bootstrap_maxwell_2d.sh`, then retry the launcher.
- `Conda executable not found`: install or expose Conda, or set `CONDA_EXE` to
  the executable before running `bash scripts/bootstrap_maxwell_3d.sh`.
- `explicit lock inventory drift`: do not delete a working prefix. Rerun the
  normal 3D bootstrap so it attempts exact-lock reconciliation. Use
  `--refresh-lock` only for deliberate release maintenance and review the lock
  diff afterward.
- `output root must not resolve under /mnt`: choose a native path, for example
  `--output "$PWD/runs"` from a checkout in the Linux filesystem.
- `unsupported backend field`, wrong unit, or wrong boundary: compare the
  edited section with its original checked-in template, fix it, and rerun
  `check`.
- `computed-unaccepted`: read all `failures` in `validation.json`. Restore an
  omitted/weakened gate, use production rather than a reduced profile where
  appropriate, or correct the physical input. Do not rename the directory or
  edit result JSON.
- `already exists`: the no-replace boundary protected prior evidence. Reuse
  the verified directory, or change the case/workflow so a new fingerprint is
  justified.
- MPI/UCX socket errors inside a restricted container: run the 3D verifier on
  the qualified WSL host where local MPICH processes may create sockets. Do
  not paper over the failure by claiming a singleton probe.
- Plot manifest/hash error: preserve the source bundle for diagnosis and plot
  from an untampered result. Re-solving is safer than hand-editing evidence.

For the exact release test selections, run:

```bash
bash scripts/verify_release.sh --2d
bash scripts/verify_release.sh --3d
```

The 3D selection includes the long fine two-rank work.

## Adding a future problem type

Do not overload an existing case with keys its backend ignores. A future
problem type plugs in through the registry, strict semantic schema,
environment/lock identity, solver adapter, canonical acceptance policy,
portable visualization, source-closure fingerprint, and atomic publication
boundary. Follow [the backend extension guide](adding-a-backend.md)
(`docs/adding-a-backend.md`) for the interface and required tests. New ports,
PML, scattering, or general 3D device support must earn its own explicit
backend capability and evidence; it is not enabled by editing this manual.
