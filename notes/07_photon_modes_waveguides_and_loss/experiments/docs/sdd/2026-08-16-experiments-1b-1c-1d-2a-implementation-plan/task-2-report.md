# Task 2 report — geometry, meshing, and analytic photon sources

## Summary

Implemented the shared, real FEM geometry/mesh primitives and analytic Gaussian
photon-source primitives for later 1B--2A work.  Geometry is created with
Shapely; meshing uses FEMWELL/Gmsh and writes a real `.msh` file; the returned
P0 basis contains named-subdomain relative permittivity.  Sources retain an
analytic callable for quadrature and normalize their finite-window forward
power in SI units without sampling a plotting grid.

## Files changed

- `experiments/common/fem_geometry.py` (new)
- `experiments/common/photon_sources.py` (new)
- `experiments/common/test_fem_geometry.py` (new)
- `experiments/common/test_photon_sources.py` (new)
- `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-2-report.md` (new)

## RED evidence

Commands run before either production module existed:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
```

Output (abridged only for Python's import traceback):

```text
experiments.common.test_fem_geometry ... ERROR
ModuleNotFoundError: No module named 'experiments.common.fem_geometry'
Ran 1 test in 0.000s
FAILED (errors=1)

experiments.common.test_photon_sources ... ERROR
ModuleNotFoundError: No module named 'experiments.common.photon_sources'
Ran 1 test in 0.000s
FAILED (errors=1)
```

This is the expected RED cause: each specified module had not yet been
implemented.  A subsequent test-only correction removed a duplicate keyword in
the nonpositive-resolution case; it was a test setup error, not an
implementation defect.

## GREEN evidence

Focused commands:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
```

Output:

```text
test_fem_geometry.py: Ran 12 tests in 0.345s
OK
test_photon_sources.py: Ran 5 tests in 0.001s
OK
```

Compilation also completed without output or error:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m py_compile `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\fem_geometry.py' `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\photon_sources.py'
```

## Full regression

Canonical command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Output:

```text
................................................
----------------------------------------------------------------------
Ran 48 tests in 0.361s

OK
```

## Mesh evidence

A fresh triangle-core mesh was written to a task-owned temporary directory
under Notes 7, read back with `meshio.read`, and inspected before cleanup:

```text
mesh exists before cleanup: True
triangle cells: 304
material cells: {'core': 14, 'cladding': 290}
meshio triangle cells: 304
temporary directory removed: True
```

The focused mesh tests additionally exercise rectangle, triangle, and
two-core pair meshes; each asserts a positive triangle count and a nonzero
cell count for every declared named material.

## Containment, reparse, and cleanup evidence

- `build_waveguide_mesh` resolves its output through
  `experiments.common.paths.require_within_notes` and rejects paths outside
  Notes 7 before Gmsh writes anything.
- It walks the un-resolved output path and rejects symlinks and Windows
  junctions/reparse points.  The test created a real directory junction with
  `mklink /J`, verified rejection, then removed the junction itself.
- Every mesh test creates a unique `TemporaryDirectory` directly beneath
  Notes 7.  The helper asserts that its own directory no longer exists after
  context cleanup; it never removes a shared parent or any accepted artifact.

## Self-review

- Core ordering is an `OrderedDict` with all cores before `cladding`, matching
  FEMWELL's tiling precedence.
- Rounded shapes use an inward buffer followed by a round buffer.  Their
  returned Polygon area is the realized area and is intentionally less than
  the sharp rectangle/triangle area; no sharp-area preservation is claimed.
- Material `epsilon_r` is populated from named mesh subdomains using an
  `ElementTriP0` basis.
- Gaussian power uses error-function integrals over the declared finite bounds
  and multiplies square micrometres by `1e-12` before applying the forward
  Poynting expression.  The magnetic field implements
  `H = (n/Z0) z-hat cross E` using `scipy.constants`.
- No source samples an integration grid; `electric_xy` and `magnetic_xy`
  remain vectorized analytic callables.

## Concerns

None.  The mesh is deliberately coarse only in tests; later experiments must
continue to take their mesh resolutions from their frozen baseline records.

## Fix Round 1 — independently derived bounds, actual source power, and all reparse attributes

### Files changed

- `experiments/common/fem_geometry.py`
- `experiments/common/photon_sources.py`
- `experiments/common/test_fem_geometry.py`
- `experiments/common/test_photon_sources.py`
- `experiments/docs/sdd/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan/task-2-report.md`

### RED evidence

Added these behavioral regressions before the implementation changes:

- `test_mesh_bounds_helper_uses_mesh_coordinates_not_requested_domain`
- `test_mesh_rejects_generic_windows_reparse_attribute`
- `test_normalization_recomputes_power_when_cached_metadata_is_stale`

Command:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
```

Output:

```text
experiments.common.test_fem_geometry ... ERROR
ImportError: cannot import name '_mesh_bounds_um' from
'experiments.common.fem_geometry'
Ran 1 test in 0.000s
FAILED (errors=1)

test_normalization_recomputes_power_when_cached_metadata_is_stale ... FAIL
AssertionError: 5.499999999999998 not less than 1e-12
Ran 6 tests in 0.001s
FAILED (failures=1)
```

The geometry module correctly went RED because the new pure mesh-coordinate
helper did not yet exist; this prevented both new geometry tests from loading.
The source regression independently recomputed the actual power after changing
`electric_scale` while retaining stale `power_w`: prior normalization trusted
that stale metadata and produced actual power 6.5 W instead of 1 W.

### GREEN evidence

Focused commands:

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_fem_geometry.py' -v
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_photon_sources.py' -v
```

Output:

```text
test_fem_geometry.py: Ran 14 tests in 0.380s
OK
test_photon_sources.py: Ran 6 tests in 0.001s
OK
```

The revised output path guard calls `stat(follow_symlinks=False)` for every
existing ancestor/target and rejects `FILE_ATTRIBUTE_REPARSE_POINT` (`0x400`)
in addition to ordinary symlinks and junctions.  The new generic-attribute
test uses a narrowly scoped `Path.stat` OS-boundary fake: its real temporary
directory is explicitly verified as neither a symlink nor a junction, while
the fake result supplies only the Windows reparse flag.

`MeshBuild.bounds_um` is now produced by `_mesh_bounds_um(mesh)`, which takes
minima/maxima from the read-back mesh coordinate matrix.  The test's
hand-built mesh has bounds `(-1.5, -3.0, 2.25, 4.0)`, deliberately unrelated
to any requested domain.  Real mesh tests independently compare the returned
bounds with extrema calculated directly from `built.mesh.p`.

`normalize_forward_power` now computes finite-bound forward power from the
source's widths, offsets, Jones norm, electric-scale magnitude, bounds, and
vacuum impedance each time.  It then recomputes the returned source power
after scaling; the regression independently derives that result and verifies
an error below `1e-12`.

### Full regression

```powershell
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m py_compile `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\fem_geometry.py' `
  'notes\07_photon_modes_waveguides_and_loss\experiments\common\photon_sources.py'
& 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\.venv\Scripts\python.exe' -m unittest discover -s 'notes\07_photon_modes_waveguides_and_loss' -p 'test_*.py'
```

Output:

```text
...................................................
----------------------------------------------------------------------
Ran 51 tests in 0.447s

OK
```

### Self-review

- The bounds helper consumes only `mesh.p`; it has no access to the requested
  domain, so copying domain bounds cannot satisfy its regression.
- The stale-power regression performs its error-function integral separately
  from production code and includes the final complex scale magnitude, so a
  cached `power_w` cannot satisfy it.
- The OS-boundary fake is limited to file-attribute reporting; the tested
  containment walk and all geometry validation remain real.
- No deferred minor finding was changed.
