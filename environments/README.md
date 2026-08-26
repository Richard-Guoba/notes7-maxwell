# Maxwell Runtime Profiles

The project uses isolated runtime profiles. Do not merge their dependencies or
install one solver into another profile.

| Profile | Location | Purpose | Main interface |
|---|---|---|---|
| `maxwell-2d` | `.environments/maxwell-2d` | Existing analytical and FEMWELL mode cases | `bin/notes7-maxwell` |
| `maxwell-3d` | `.environments/maxwell-3d` | Existing DOLFINx PEC-cavity benchmark | `bin/notes7-maxwell` |
| `maxwell-device` | `.environments/maxwell-device` | Meep finite-device propagation and scattering | Direct commands below; a device launcher will be added with the workflow |

## Profile ownership

- Use `maxwell-2d` and `maxwell-3d` only through the existing solver workflow.
- Use `maxwell-device` for bends, tapers, finite couplers, ports, PML, loss,
  scattering parameters, and field propagation.
- Keep case definitions and result artifacts outside environment directories.
- Never install research dependencies interactively into a profile. Change its
  source manifest, rebuild it, verify it, and refresh its explicit lock.
- Do not delete the existing solver profiles or their accepted artifacts.

## Meep profile files

| File | Role |
|---|---|
| `environments/maxwell-device.yml` | Human-maintained direct requirements |
| `environments/maxwell-device-explicit.lock.txt` | Exact resolved Conda inventory |
| `.environments/maxwell-device` | Local installed environment; not portable |

The selected package is the MPICH-enabled conda-forge PyMeep build. This keeps
serial and MPI calculations in one profile without mixing MPI implementations.

## Recreate from the exact lock

Run from the repository root:

```bash
conda create --yes \
  --prefix .environments/maxwell-device \
  --file environments/maxwell-device-explicit.lock.txt
```

Use the source manifest only when deliberately resolving a new package set:

```bash
conda env create --yes \
  --prefix .environments/maxwell-device \
  --file environments/maxwell-device.yml
```

After a deliberate re-resolution, repeat the serial and MPI environment checks
before replacing the explicit lock.

## Use without activation

Serial Python:

```bash
.environments/maxwell-device/bin/python path/to/device_script.py
```

Two-rank MPI Python:

```bash
.environments/maxwell-device/bin/mpirun -np 2 \
  .environments/maxwell-device/bin/python path/to/device_script.py
```

Package-integrity check:

```bash
.environments/maxwell-device/bin/python -m pip check
```

Version check:

```bash
.environments/maxwell-device/bin/python -c \
  'import meep as mp; print(mp.__version__, mp.count_processors())'
```

## Interactive activation

Activation is optional. From the repository root:

```bash
conda activate "$PWD/.environments/maxwell-device"
```

Deactivate after interactive work:

```bash
conda deactivate
```

## Program interface

The finite-device workflow provides one project launcher that selects this
profile automatically. Users do not need to activate Conda to validate,
solve, sweep, converge, or inspect a device case. The launcher must not invoke
the existing mode solver implicitly; cross-solver comparisons must be explicit
and recorded in result manifests.

## Activation-free WP-06 launchers

Run device commands with the isolated Meep profile:

```bash
bin/notes7-device info
bin/notes7-device check cases/device/circular_bend_pilot.json
bin/notes7-device solve CASE --output RESULT_ROOT
bin/notes7-device converge CASE --output RESULT_ROOT
bin/notes7-device sweep STUDY --output RESULT_ROOT
bin/notes7-device report STUDY --result-root RESULT_ROOT
```

Run cross-section commands separately with `maxwell-2d`:

```bash
bin/notes7-modes capabilities
bin/notes7-modes check CASE
bin/notes7-modes solve CASE --output RESULT_ROOT
bin/notes7-modes converge CASE --output RESULT_ROOT
```

The launchers do not call one another and neither environment contains the
other solver's dependencies. Do not install DOLFINx or Basix into these
profiles.
