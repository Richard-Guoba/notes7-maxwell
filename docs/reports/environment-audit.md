# Maxwell environment audit

Audit date: 2026-08-18

Host: WSL2 Linux `6.6.87.2-microsoft-standard-WSL2`, x86_64

CPU: Intel Core i7-14650HX, 12 cores / 24 logical CPUs

Observed memory: 15 GiB RAM and 4 GiB swap

## Locked environments

| Environment | Python | Lock SHA-256 | Accepted audit SHA-256 |
| --- | --- | --- | --- |
| `maxwell-2d` | 3.12.3 | `5f4f42697ae09fd29f9d3b377bd1521658fe1808bf770f3f6f50a362d54bc98a` | `d3235088cfba974c1005c8b6094e00e0194bd3646b821499dafbe227aa7c37a4` |
| `maxwell-3d` | 3.12.13 | `67d889e805ad457655524c19cd57e8dc57f6275e3a8d6df560ccc075c9839b80` | `ab64793244fed6cfec666af1e36cb39ec78b0904473da70063b2978fbd11184c` |

The accepted audit records are `environments/linux-2d-audit.json` (verified
`2026-08-18T12:43:24.281930+00:00`) and
`environments/linux-3d-audit.json` (verified
`2026-08-18T12:43:44.776694+00:00`). Both have `status: accepted`.

The 2D verifier requires Python 3.12, FEMWELL 0.1.12, isolated import paths, a
nonempty real Gmsh triangular mesh, and a finite real FEMWELL effective index.
It records NumPy BLAS/LAPACK configuration, runtime OpenGL libraries, platform,
CPU, direct versions, module paths, and bootstrap logs.

The 3D verifier requires DOLFINx 0.11.0/0.11.0.post0, complex PETSc and SLEPc
with matching feature versions, MPICH without Open MPI packages, isolated
module paths, a real serial assembly, and a real two-rank MPI probe. The native
environment is retained even though the first native-resolution attempt is
also documented in `environments/linux-3d-native-failure.json` (SHA-256
`4e2065f83d19071d17b758d11a2a1949d81c7572cc692af7d9fb7dbc5885a097`).

The release CLI reruns the correct verifier using its explicit repository
interpreter:

```bash
bin/notes7-maxwell verify-environment --environment maxwell-2d
bin/notes7-maxwell verify-environment --environment maxwell-3d
bin/notes7-maxwell verify-environment
```

The no-argument form audits both. `--analysis-type` resolves through the
backend registry and verifies only that analysis environment.

## Source immutability audit

`manifests/windows-notes7-source.sha256.json` has SHA-256
`74d50f6da3806a19b2fc0adffef6fc3fcc7965767206668f81ba84217749949e`
and declares 349 regular source/reference files. On 2026-08-18 every entry was
rehash-checked twice:

- the frozen WSL copy under
  `notes/07_photon_modes_waveguides_and_loss`: 349 present, 0 changed; and
- the read-only Windows source rooted at the manifest's `/mnt/d` path:
  349 present, 0 changed.

Release-supported output entry points reject both `/mnt` and the frozen
`notes/` tree; they never write under either. Accepted Linux evidence remains
under `assets/experiments/wsl_validation`. The direct internal 3D qualifier is
supported with its default validation root, not as a general arbitrary-output
interface.

## Operational limits

The 3D environment is qualification infrastructure for one locked PEC-cavity
smoke benchmark, not a general research-scale solver claim. Its fine serial
solve is materially cheaper than the required real two-rank MPI equivalence
run. The current retained evidence measured 15.567 seconds for the serial fine
solve and 823.128 seconds for the two-rank fine MPI probe. Full 3D verification
must be scheduled accordingly and can require several GiB of resident memory.

The actual pytest marker is `maxwell_3d`. Earlier planning text used the stale
name `requires_3d`; no such marker is declared or used in this repository.
Additionally, four 3D test modules import DOLFINx/Basix during collection, so
`-m "not maxwell_3d"` under the 2D interpreter does not prevent their import.
The release verification uses explicit file selection for the 2D-only run and
the `maxwell_3d` marker with the 3D interpreter.
